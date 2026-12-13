"""Optional FRITZ!DECT smart plug in front of the LED controller.

Talks to the FRITZ!Box AHA HTTP interface (login_sid.lua + homeautoswitch.lua)
with the standard library only. The plug is polled at a fixed interval; on every
change the owner (LightController) is notified so the state reaches the browser.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from typing import Any, Protocol

log = logging.getLogger(__name__)

NO_SID = "0000000000000000"
HTTP_TIMEOUT = 5.0
SWITCH_SETTLE = 15.0  # after switching, the box may report the old state for a while
LOGIN_RETRY = 300.0  # after a failed login: retrying every poll would extend the box's login block


class PlugUnavailable(RuntimeError):
    pass


class FritzLoginFailed(PlugUnavailable):
    """Wrong user or password (or the login is blocked for a while)."""


def login_response(challenge: str, password: str) -> str:
    """Answer a login_sid.lua challenge: PBKDF2 (FRITZ!OS 7.24+) or MD5 (older)."""
    if challenge.startswith("2$"):
        _, iter1, salt1, iter2, salt2 = challenge.split("$")
        hash1 = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt1), int(iter1))
        hash2 = hashlib.pbkdf2_hmac("sha256", hash1, bytes.fromhex(salt2), int(iter2))
        return f"{salt2}${hash2.hex()}"
    digest = hashlib.md5(f"{challenge}-{password}".encode("utf-16le")).hexdigest()  # noqa: S324 - protocol
    return f"{challenge}-{digest}"


class PlugClient(Protocol):
    """What PlugController needs from the FRITZ!Box (eases testing)."""

    async def get_state(self) -> bool | None: ...
    async def set_state(self, on: bool) -> bool | None: ...
    async def get_name(self) -> str | None: ...
    async def get_temperature(self) -> float | None: ...


class FritzClient:
    """Minimal AHA HTTP client for one switchable FRITZ!DECT plug."""

    def __init__(self, url: str, user: str, password: str, ain: str) -> None:
        self.url = url.rstrip("/")
        self.user = user
        self.password = password
        self.ain = ain.replace(" ", "")
        self._sid = NO_SID
        self._lock = asyncio.Lock()

    def _get(self, path: str, params: dict[str, str], data: bool = False) -> tuple[int, str]:
        query = urllib.parse.urlencode(params)
        if data:
            req = urllib.request.Request(f"{self.url}{path}", data=query.encode())
        else:
            req = urllib.request.Request(f"{self.url}{path}?{query}")
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as res:  # noqa: S310 - configured URL
                return res.status, res.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as ex:
            return ex.code, ""
        except (OSError, ValueError) as ex:
            raise PlugUnavailable(f"FRITZ!Box unreachable: {ex}") from ex

    def _login(self) -> str:
        _, body = self._get("/login_sid.lua", {"version": "2"})
        info = ET.fromstring(body)
        sid = info.findtext("SID") or NO_SID
        if sid != NO_SID:
            return sid
        block = int(info.findtext("BlockTime") or 0)
        if block:
            raise FritzLoginFailed(f"FRITZ!Box login blocked for {block} s")
        challenge = info.findtext("Challenge") or ""
        params = {"username": self.user, "response": login_response(challenge, self.password)}
        _, body = self._get("/login_sid.lua", {"version": "2", **params}, data=True)
        sid = ET.fromstring(body).findtext("SID") or NO_SID
        if sid == NO_SID:
            raise FritzLoginFailed("FRITZ!Box login failed (user/password?)")
        return sid

    def _command_sync(self, cmd: str, with_ain: bool = True) -> str:
        for attempt in range(2):
            if self._sid == NO_SID:
                self._sid = self._login()
            params = {"switchcmd": cmd, "sid": self._sid}
            if with_ain:
                params["ain"] = self.ain
            status, body = self._get("/webservices/homeautoswitch.lua", params)
            if status == 403 and attempt == 0:  # session expired
                self._sid = NO_SID
                continue
            if status != 200:
                raise PlugUnavailable(f"FRITZ!Box answered HTTP {status} (wrong AIN?)")
            return body.strip()
        raise PlugUnavailable("FRITZ!Box rejected the session")

    async def _command(self, cmd: str, with_ain: bool = True) -> str:
        async with self._lock:
            try:
                return await asyncio.to_thread(self._command_sync, cmd, with_ain)
            except ET.ParseError as ex:
                raise PlugUnavailable(f"Unexpected answer from FRITZ!Box: {ex}") from ex

    @staticmethod
    def _bool(value: str) -> bool | None:
        """"1"/"0"; "inval" when the plug is not reachable via DECT."""
        return {"1": True, "0": False}.get(value)

    async def get_state(self) -> bool | None:
        return self._bool(await self._command("getswitchstate"))

    async def set_state(self, on: bool) -> bool | None:
        return self._bool(await self._command("setswitchon" if on else "setswitchoff"))

    async def get_name(self) -> str | None:
        return await self._command("getswitchname") or None

    async def get_temperature(self) -> float | None:
        """Temperature sensor of the plug in °C (FRITZ!Box offset applied)."""
        value = await self._command("gettemperature")
        try:
            return int(value) / 10
        except ValueError:  # "inval"
            return None


    async def list_plugs(self) -> list[dict[str, Any]]:
        """All switchable smart home devices of the FRITZ!Box (plugs)."""
        body = await self._command("getdevicelistinfos", with_ain=False)
        try:
            root = ET.fromstring(body)
        except ET.ParseError as ex:
            raise PlugUnavailable(f"Unexpected answer from FRITZ!Box: {ex}") from ex
        plugs = []
        for dev in root.iter("device"):
            switch = dev.find("switch")
            if switch is None:
                continue
            temp = dev.findtext("temperature/celsius")
            plugs.append({
                "ain": (dev.get("identifier") or "").replace(" ", ""),
                "name": dev.findtext("name") or "",
                "product": dev.get("productname") or "",
                "present": dev.findtext("present") == "1",
                "on": self._bool(switch.findtext("state") or ""),
                "temperature": int(temp) / 10 if temp and temp.lstrip("-").isdigit() else None,
            })
        return plugs


class PlugController:
    """Polls the plug and switches it. Never raises from the poll loop."""

    def __init__(
        self,
        client: PlugClient,
        poll_interval: float = 10.0,
        settle_time: float = SWITCH_SETTLE,
        on_change: Callable[[bool | None, bool | None], None] | None = None,
    ) -> None:
        self.client = client
        self.poll_interval = poll_interval
        self.settle_time = settle_time
        self.on_change = on_change  # (old_on, new_on), called on every state change
        self.on: bool | None = None
        self.name: str | None = None
        self.temperature: float | None = None
        self.error: str | None = "Not queried yet"
        self._last: tuple[Any, ...] = ()
        self._task: asyncio.Task[None] | None = None
        self._pending: tuple[bool, float] | None = None  # (switched to, until)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="plug-poll")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _run(self) -> None:
        while True:
            try:
                if self.name is None:
                    self.name = await self.client.get_name()
                on = self._settled(await self.client.get_state())
                self.temperature = await self._temperature()
                self._update(on, None)
            except asyncio.CancelledError:
                raise
            except FritzLoginFailed as ex:
                self._update(None, str(ex))
                await asyncio.sleep(max(self.poll_interval, LOGIN_RETRY))
                continue
            except Exception as ex:  # noqa: BLE001 - keep polling whatever happens
                self._update(None, str(ex) or type(ex).__name__)
            await asyncio.sleep(self.poll_interval)

    def _settled(self, polled: bool | None) -> bool | None:
        """Right after switching, the FRITZ!Box may still report the old state (the
        plug has not confirmed via DECT yet), or a poll sent before the command
        answers late. Keep the switched state until the box agrees or time is up."""
        if self._pending is None:
            return polled
        wanted, until = self._pending
        if polled == wanted or asyncio.get_running_loop().time() >= until:
            self._pending = None
            return polled
        return wanted

    async def _temperature(self) -> float | None:
        """Optional: a device without a temperature sensor must not hide the switch state."""
        try:
            return await self.client.get_temperature()
        except PlugUnavailable:
            return None

    def _update(self, on: bool | None, error: str | None) -> None:
        if on is None and error is None:
            error = "Plug not reachable via DECT"
        if error:
            self.temperature = None
        state = (on, error, self.temperature)
        old, changed = self.on, state != self._last
        self._last = state
        if error and error != self.error:
            log.warning("Smart plug unavailable: %s", error)
        self.on, self.error = on, error
        if changed and self.on_change:
            self.on_change(old, on)

    async def set_power(self, on: bool) -> None:
        try:
            result = await self.client.set_state(on)
        except PlugUnavailable as ex:
            self._update(None, str(ex))
            raise
        if result is None:  # "inval": the plug is out of DECT range, nothing was switched
            self._pending = None
            self._update(None, None)
            raise PlugUnavailable(self.error)
        self._pending = (result, asyncio.get_running_loop().time() + self.settle_time)
        self._update(result, None)

    def snapshot(self) -> dict[str, Any]:
        return {
            "available": self.error is None,
            "on": self.on,
            "name": self.name,
            "temperature": self.temperature,
            "error": self.error,
        }
