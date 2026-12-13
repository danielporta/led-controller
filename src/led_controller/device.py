"""Connection to a single Magic Home controller via flux_led.

The controller keeps one TCP connection to the device, polls its state at a
fixed interval and notifies subscribers (Server-Sent Events) on every change.
If the device stops answering and its MAC is known, it is searched on the
network and reconnected under its new IP.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import replace
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from flux_led.aio import AIOWifiLedBulb

from .config import DeviceConfig, DeviceStore, parse_channels
from .discovery import Found, discover, normalize_mac

log = logging.getLogger(__name__)


class Bulb(Protocol):
    """The subset of flux_led's AIOWifiLedBulb used here (eases testing)."""

    @property
    def model(self) -> str: ...
    @property
    def version_num(self) -> int: ...
    @property
    def is_on(self) -> bool: ...
    @property
    def rgbww(self) -> tuple[int, int, int, int, int]: ...
    @property
    def rgb_unscaled(self) -> tuple[int, int, int]: ...
    @property
    def brightness(self) -> int: ...
    @property
    def color_temp(self) -> int: ...
    @property
    def min_temp(self) -> int: ...
    @property
    def max_temp(self) -> int: ...
    @property
    def effect(self) -> str | None: ...
    @property
    def effect_list(self) -> list[str]: ...
    @property
    def speed(self) -> int: ...
    # resolved by flux_led on every state reply, see _query_state
    _state_futures: list[asyncio.Future[Any]]

    async def async_setup(self, updated_callback: Callable[[], None]) -> None: ...
    async def async_stop(self) -> None: ...
    async def async_update(self, force: bool = False) -> None: ...
    async def async_turn_on(self) -> bool: ...
    async def async_turn_off(self) -> bool: ...
    async def async_set_levels(self, r=None, g=None, b=None, w=None, w2=None,
                               persist=True, brightness=None) -> None: ...
    async def async_set_white_temp(self, temperature: int, brightness: int,
                                   persist: bool = True) -> None: ...
    async def async_set_effect(self, effect: str, speed: int,
                               brightness: int = 100) -> None: ...


class DeviceUnavailable(RuntimeError):
    pass


def _pct_to_byte(pct: int) -> int:
    return round(max(0, min(100, pct)) * 255 / 100)


DiscoverFn = Callable[..., Awaitable[list[Found]]]

# A controller on the LAN answers within milliseconds. Short limits matter because
# the controller is often powered by a smart plug: when the power is cut, its TCP
# connection just goes silent, and after power-on it needs a while to join the WiFi.
CONNECT_TIMEOUT = 3.0  # per step of the connection setup (flux_led default: 7.5 s)
REPLY_TIMEOUT = 2.0  # wait this long for the answer to a state query


def default_bulb(host: str) -> Bulb:
    return AIOWifiLedBulb(host, timeout=CONNECT_TIMEOUT)


async def _query_state(bulb: Bulb, timeout: float) -> bool:
    """Send a state query and wait for the reply. True if it arrived in time.

    The update callback is no signal for this: flux_led calls it only when the
    state changed, so a steady device's identical reply would look like no reply.
    Instead wait on a future in `_state_futures`, which flux_led resolves on
    every state reply (private API, checked against flux_led 1.2).
    """
    reply: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
    bulb._state_futures.append(reply)
    await bulb.async_update(force=True)
    try:
        await asyncio.wait_for(reply, timeout)
    except TimeoutError:
        return False
    return True


class LightController:
    def __init__(
        self,
        device: DeviceConfig,
        poll_interval: float = 5.0,
        bulb_factory: Callable[[str], Bulb] = default_bulb,
        store: DeviceStore | None = None,
        discover_fn: DiscoverFn = discover,
        rediscover: bool = True,
        rediscover_interval: float = 30.0,
        reply_timeout: float = REPLY_TIMEOUT,
    ) -> None:
        self.device = device
        self.poll_interval = poll_interval
        self._bulb_factory = bulb_factory
        self._store = store
        self._discover = discover_fn
        self._rediscover_enabled = rediscover
        self._rediscover_interval = rediscover_interval
        self._reply_timeout = reply_timeout
        self._last_rediscover = float("-inf")
        self._bulb: Bulb | None = None
        self._ready = False
        self._error: str | None = "Not connected yet"
        self._error_code: str | None = "connecting"
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._background: set[asyncio.Task[Any]] = set()
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    @property
    def host(self) -> str | None:
        return self.device.host

    # ---------------------------------------------------------------- lifecycle

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="light-poll")

    async def stop(self) -> None:
        for task in [self._task, *self._background]:
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await self._close_bulb()

    async def _run(self) -> None:
        while True:
            self._wake.clear()
            try:
                async with self._lock:
                    if not self.device.host:
                        self._set_unavailable("No controller selected", "no_device")
                    elif not self._ready:
                        await self._connect()
                    else:
                        await self._check_alive(self._bulb)  # type: ignore[arg-type]
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # noqa: BLE001 - keep polling whatever happens
                self._mark_unavailable(ex)
                if await self._rediscover():
                    continue  # found under a new IP: reconnect right away
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self.poll_interval)

    async def _check_alive(self, bulb: Bulb) -> None:
        """Query the state and require an answer. Caller holds self._lock.

        Without force, flux_led skips queries for up to 90 s when the device
        pushes its state, and it only gives up after four unanswered queries.
        A controller whose power was cut would then look available for minutes.
        """
        if not await _query_state(bulb, self._reply_timeout):
            raise DeviceUnavailable(f"No answer within {self._reply_timeout:g} s")

    async def _connect(self) -> None:
        """Connect to self.device.host. Caller holds self._lock."""
        await self._close_bulb()
        bulb = self._bulb_factory(self.device.host)  # type: ignore[arg-type]
        await bulb.async_setup(self._on_update)
        self._bulb = bulb
        self._ready = True
        self._error = None
        self._error_code = None
        log.info("Connected to %s (%s)", self.device.host, bulb.model)
        self._publish()
        if not self.device.mac and self._rediscover_enabled:
            self._spawn(self._learn_mac())

    async def _close_bulb(self) -> None:
        bulb, self._bulb = self._bulb, None
        self._ready = False
        if bulb:
            with contextlib.suppress(Exception):
                await bulb.async_stop()

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    def _set_unavailable(self, msg: str, code: str = "unreachable") -> None:
        if self._ready or self._error != msg:
            log.warning("Controller %s unavailable: %s", self.device.host, msg)
        self._ready = False
        self._error = msg
        self._error_code = code
        self._publish()

    def _mark_unavailable(self, ex: Exception) -> None:
        self._set_unavailable(str(ex) or type(ex).__name__)

    def _save(self) -> None:
        if self._store:
            self._store.save(self.device)

    # ------------------------------------------------------------- discovery

    async def _learn_mac(self) -> None:
        """Remember the MAC of the configured IP, so the device can be found again later."""
        host = self.device.host
        try:
            found = await self._discover(timeout=3.0)
        except OSError as ex:
            log.info("Could not determine MAC address: %s", ex)
            return
        match = next((d for d in found if d.ip == host), None)
        if match and self.device.host == host and not self.device.mac:
            self.device = replace(self.device, mac=match.mac)
            self._save()
            log.info("MAC address of %s: %s", host, match.mac)
            self._publish()

    async def _rediscover(self) -> bool:
        """Search the known MAC after a failure. True if it now has another IP."""
        mac = self.device.mac
        if not (self._rediscover_enabled and mac):
            return False
        now = asyncio.get_running_loop().time()
        if now - self._last_rediscover < self._rediscover_interval:
            return False
        self._last_rediscover = now
        try:
            found = await self._discover(timeout=3.0, mac=mac)
        except OSError as ex:
            log.info("Search for %s failed: %s", mac, ex)
            return False
        match = next((d for d in found if d.mac == mac), None)
        if match is None or match.ip == self.device.host or self.device.mac != mac:
            return False
        log.info("Found controller %s at new IP %s (was %s)", mac, match.ip, self.device.host)
        self.device = replace(self.device, host=match.ip)
        self._save()
        return True

    async def scan(self, timeout: float = 3.0) -> list[dict[str, Any]]:
        """Search the network; marks the controller currently in use."""
        found = await self._discover(timeout=timeout)
        current = self.device
        if not current.mac:
            match = next((d for d in found if d.ip == current.host), None)
            if match:
                self.device = replace(current, mac=match.mac)
                self._save()
        return [
            {**d.to_dict(), "current": d.mac == self.device.mac or d.ip == self.device.host}
            for d in found
        ]

    async def set_device(self, host: str, mac: str | None = None) -> dict[str, Any]:
        """Switch to another controller and persist the choice."""
        async with self._lock:
            if mac is None and host == self.device.host:
                mac = self.device.mac
            self.device = replace(self.device, host=host, mac=normalize_mac(mac) if mac else None)
            self._save()
            await self._close_bulb()
            self._error = "Connecting"
            self._error_code = "connecting"
            self._last_rediscover = float("-inf")
        self._publish()
        self._wake.set()
        return self.snapshot()

    # ------------------------------------------------------------------ state

    def _on_update(self) -> None:
        self._publish()

    async def _refresh(self, bulb: Bulb, timeout: float = 1.0) -> None:
        """Query the device right after a command, so mode/effect are current.

        flux_led only updates the effect state from a state reply (channel
        values it predicts itself), so without this the reply to an effect
        command would still show the previous mode until the next poll.
        """
        await _query_state(bulb, timeout)

    def _publish(self) -> None:
        state = self.snapshot()
        for queue in self._subscribers:
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            queue.put_nowait(state)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def snapshot(self) -> dict[str, Any]:
        bulb = self._bulb
        if not self._ready or bulb is None:
            return {
                "available": False,
                "host": self.device.host,
                "mac": self.device.mac,
                "channels": list(self.device.channels),
                "error": self._error,
                # Stable code for the UI to translate: no_device, connecting, unreachable.
                "error_code": self._error_code,
            }

        r, g, b, warm, cold = bulb.rgbww
        has_rgb = any((r, g, b))
        has_white = any((warm, cold))
        if bulb.effect:
            mode = "effect"
        elif has_white and not has_rgb:
            mode = "white"
        elif has_rgb and not has_white:
            mode = "color"
        else:
            mode = "mixed"

        return {
            "available": True,
            "host": self.device.host,
            "mac": self.device.mac,
            "channels": list(self.device.channels),
            "model": bulb.model,
            "firmware": bulb.version_num,
            "on": bulb.is_on,
            "mode": mode,
            "levels": {"r": r, "g": g, "b": b, "warm": warm, "cold": cold},
            "hue_rgb": list(bulb.rgb_unscaled),
            "brightness": round(bulb.brightness * 100 / 255),
            "color_temp": bulb.color_temp,
            "min_temp": bulb.min_temp,
            "max_temp": bulb.max_temp,
            "effect": bulb.effect,
            "effect_list": bulb.effect_list,
            "speed": bulb.speed,
        }

    # --------------------------------------------------------------- commands

    def _require_bulb(self) -> Bulb:
        if not self._ready or self._bulb is None:
            raise DeviceUnavailable(self._error or "Controller not connected")
        return self._bulb

    async def _command(self, action: Callable[[Bulb], Any], turn_on: bool = True) -> dict[str, Any]:
        async with self._lock:
            bulb = self._require_bulb()
            try:
                if turn_on and not bulb.is_on:
                    await bulb.async_turn_on()
                await action(bulb)
                await self._refresh(bulb)
            except ValueError:
                raise
            except Exception as ex:
                self._mark_unavailable(ex)
                raise DeviceUnavailable(self._error) from ex
        self._publish()
        return self.snapshot()

    async def set_power(self, on: bool) -> dict[str, Any]:
        async def action(bulb: Bulb) -> None:
            await (bulb.async_turn_on() if on else bulb.async_turn_off())

        return await self._command(action, turn_on=False)

    def _mask(self, **levels: int) -> dict[str, int]:
        """Zero every channel that has no LEDs attached."""
        return {ch: (v if ch in self.device.channels else 0) for ch, v in levels.items()}

    async def set_color(self, r: int, g: int, b: int, brightness: int) -> dict[str, Any]:
        """RGB colour, white channels off. Brightness in percent."""
        m = self._mask(r=r, g=g, b=b)

        async def action(bulb: Bulb) -> None:
            await bulb.async_set_levels(m["r"], m["g"], m["b"], 0, 0, brightness=_pct_to_byte(brightness))

        return await self._command(action)

    async def set_white(self, kelvin: int, brightness: int) -> dict[str, Any]:
        """White, RGB off. With both white channels the colour temperature sets
        the warm/cold mix; with only one, kelvin is ignored."""
        channels = self.device.channels
        level = _pct_to_byte(brightness)
        if "warm" in channels and "cold" in channels:

            async def action(bulb: Bulb) -> None:
                k = max(bulb.min_temp, min(bulb.max_temp, kelvin))
                await bulb.async_set_white_temp(k, level)

        elif "warm" in channels or "cold" in channels:
            warm, cold = (level, 0) if "warm" in channels else (0, level)

            async def action(bulb: Bulb) -> None:
                await bulb.async_set_levels(0, 0, 0, warm, cold)

        else:
            raise ValueError("No white channels enabled")

        return await self._command(action)

    async def set_levels(self, r: int, g: int, b: int, warm: int, cold: int) -> dict[str, Any]:
        """Raw values for all five channels (0-255); channels without LEDs stay 0."""
        m = self._mask(r=r, g=g, b=b, warm=warm, cold=cold)

        async def action(bulb: Bulb) -> None:
            await bulb.async_set_levels(m["r"], m["g"], m["b"], m["warm"], m["cold"])

        return await self._command(action)

    async def set_channels(self, channels: list[str]) -> dict[str, Any]:
        """Remember which outputs have LEDs attached. Sends nothing to the device."""
        self.device = replace(self.device, channels=parse_channels(channels))
        self._save()
        self._publish()
        return self.snapshot()

    async def set_effect(self, name: str, speed: int, brightness: int) -> dict[str, Any]:
        if name not in self._require_bulb().effect_list:
            raise ValueError(f"Unknown effect: {name}")

        async def action(bulb: Bulb) -> None:
            await bulb.async_set_effect(name, speed, brightness)

        return await self._command(action)
