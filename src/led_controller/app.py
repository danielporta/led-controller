"""FastAPI app: REST API, Server-Sent Events and the static web UI."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import DeviceConfig, DeviceStore, FritzConfig, FritzStore, Settings
from .device import DeviceUnavailable, LightController
from .fritz import FritzClient, FritzLoginFailed, PlugController, PlugUnavailable

STATIC_DIR = Path(__file__).parent / "static"

Byte = Field(ge=0, le=255)
Percent = Field(ge=0, le=100)


class PowerIn(BaseModel):
    on: bool


class ColorIn(BaseModel):
    r: int = Byte
    g: int = Byte
    b: int = Byte
    brightness: int = Field(default=100, ge=0, le=100)


class WhiteIn(BaseModel):
    kelvin: int = Field(ge=1000, le=10000)
    brightness: int = Field(default=100, ge=0, le=100)


class LevelsIn(BaseModel):
    r: int = Byte
    g: int = Byte
    b: int = Byte
    warm: int = Byte
    cold: int = Byte


class PlugIn(BaseModel):
    on: bool


FritzUrl = Field(default="http://fritz.box", pattern=r"^https?://[A-Za-z0-9.\-:\[\]]{1,260}/?$")


class FritzLoginIn(BaseModel):
    url: str = FritzUrl
    user: str = Field(default="", max_length=64)
    # None or "": keep the saved password
    password: str | None = Field(default=None, max_length=128)


class FritzIn(FritzLoginIn):
    ain: str | None = Field(default=None, pattern=r"^[0-9A-Za-z\- ]{1,32}$")


class DeviceIn(BaseModel):
    host: str = Field(pattern=r"^[A-Za-z0-9.\-]{1,253}$")
    mac: str | None = Field(default=None, pattern=r"^[0-9A-Fa-f:\-]{12,17}$")


class ChannelsIn(BaseModel):
    channels: list[Literal["r", "g", "b", "warm", "cold"]] = Field(min_length=1)


class DiscoverIn(BaseModel):
    timeout: float = Field(default=3.0, ge=0.5, le=15)


class EffectIn(BaseModel):
    name: str
    speed: int = Field(default=50, ge=0, le=100)
    brightness: int = Field(default=100, ge=0, le=100)


PlugClientFactory = Callable[[FritzConfig], Any]


def default_plug_client(cfg: FritzConfig) -> FritzClient:
    return FritzClient(cfg.url, cfg.user, cfg.password, cfg.ain or "")


def create_app(
    controller: LightController | None = None,
    fritz_store: FritzStore | None = None,
    plug_client: PlugClientFactory = default_plug_client,
) -> FastAPI:
    """`controller`/`fritz_store` are injected by tests; by default both come from the environment."""
    settings = Settings.from_env()
    plug_poll = max(settings.poll_interval, 10.0)
    fritz_defaults = FritzConfig(
        settings.fritz_url, settings.fritz_user, settings.fritz_password, settings.fritz_ain
    )
    if controller is None and fritz_store is None:
        fritz_store = FritzStore(settings.data_dir)
    fritz = fritz_store.load(fritz_defaults) if fritz_store else fritz_defaults

    def make_plug(cfg: FritzConfig) -> PlugController | None:
        return PlugController(plug_client(cfg), poll_interval=plug_poll) if cfg.ain else None

    if controller is None:
        store = DeviceStore(settings.data_dir)
        device = store.load(
            DeviceConfig(host=settings.led_host, mac=settings.led_mac, channels=settings.led_channels)
        )
        controller = LightController(
            device,
            poll_interval=settings.poll_interval,
            store=store,
            rediscover=settings.rediscover,
            plug=make_plug(fritz),
        )
    light = controller

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await light.start()
        try:
            yield
        finally:
            await light.stop()

    app = FastAPI(title="LED Controller", lifespan=lifespan)

    async def run(coro: Any) -> dict[str, Any]:
        try:
            return await coro
        except DeviceUnavailable as ex:
            raise HTTPException(503, f"Controller unavailable: {ex}") from ex
        except PlugUnavailable as ex:  # power button with the plug off
            raise HTTPException(503, f"Smart plug unavailable: {ex}") from ex
        except ValueError as ex:
            raise HTTPException(422, str(ex)) from ex

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return light.snapshot()

    @app.post("/api/power")
    async def power(body: PowerIn) -> dict[str, Any]:
        return await run(light.set_power(body.on))

    @app.post("/api/plug")
    async def plug_power(body: PlugIn) -> dict[str, Any]:
        """Switch the smart plug that powers the controller (if configured)."""
        if light.plug is None:
            raise HTTPException(404, "No smart plug configured (FRITZ_AIN)")
        try:
            return await light.set_plug(body.on)
        except PlugUnavailable as ex:
            raise HTTPException(503, f"Smart plug unavailable: {ex}") from ex

    def fritz_public(cfg: FritzConfig) -> dict[str, Any]:
        """FRITZ!Box settings for the UI. The password never leaves the server."""
        return {"url": cfg.url, "user": cfg.user, "password_set": bool(cfg.password), "ain": cfg.ain}

    def merged(body: FritzLoginIn, ain: str | None) -> FritzConfig:
        url = body.url.rstrip("/")
        # Reuse the saved password only for the same box and user. Otherwise anyone on
        # the network could point the app at their own server and get a login response
        # computed from the saved password, to crack it offline.
        same = (url, body.user) == (fritz.url.rstrip("/"), fritz.user)
        password = body.password or (fritz.password if same else "")
        return FritzConfig(url=url, user=body.user, password=password, ain=ain)

    async def fritz_call(coro: Any) -> Any:
        try:
            return await coro
        except FritzLoginFailed as ex:
            raise HTTPException(401, str(ex)) from ex
        except PlugUnavailable as ex:
            raise HTTPException(503, str(ex)) from ex

    @app.get("/api/fritz")
    async def get_fritz() -> dict[str, Any]:
        return fritz_public(fritz)

    @app.post("/api/fritz/plugs")
    async def list_plugs(body: FritzLoginIn) -> dict[str, Any]:
        """Log in with these settings and list the switchable plugs (changes nothing)."""
        return {"plugs": await fritz_call(plug_client(merged(body, None)).list_plugs())}

    @app.post("/api/fritz")
    async def set_fritz(body: FritzIn) -> dict[str, Any]:
        """Save the FRITZ!Box settings and the selected plug (`ain` null: no plug)."""
        nonlocal fritz
        ain = body.ain.replace(" ", "") if body.ain else None
        cfg = merged(body, ain)
        if ain:  # check login and plug first: a wrong password would be retried forever
            plugs = await fritz_call(plug_client(cfg).list_plugs())
            if ain not in {p["ain"] for p in plugs}:
                raise HTTPException(422, f"No switchable plug with AIN {ain}")
        fritz = cfg
        if fritz_store:
            fritz_store.save(fritz)
        await light.set_plug_controller(make_plug(fritz))
        return fritz_public(fritz)

    @app.post("/api/color")
    async def color(body: ColorIn) -> dict[str, Any]:
        return await run(light.set_color(body.r, body.g, body.b, body.brightness))

    @app.post("/api/white")
    async def white(body: WhiteIn) -> dict[str, Any]:
        return await run(light.set_white(body.kelvin, body.brightness))

    @app.post("/api/levels")
    async def levels(body: LevelsIn) -> dict[str, Any]:
        return await run(light.set_levels(body.r, body.g, body.b, body.warm, body.cold))

    @app.post("/api/effect")
    async def effect(body: EffectIn) -> dict[str, Any]:
        return await run(light.set_effect(body.name, body.speed, body.brightness))

    @app.post("/api/discover")
    async def discover_devices(body: DiscoverIn | None = None) -> dict[str, Any]:
        """Search the local network for controllers (takes `timeout` seconds)."""
        try:
            devices = await light.scan((body or DiscoverIn()).timeout)
        except OSError as ex:
            raise HTTPException(500, f"Discovery failed: {ex}") from ex
        return {"devices": devices}

    @app.post("/api/device")
    async def select_device(body: DeviceIn) -> dict[str, Any]:
        """Use another controller; the choice is saved in DATA_DIR."""
        return await light.set_device(body.host, body.mac)

    @app.post("/api/channels")
    async def select_channels(body: ChannelsIn) -> dict[str, Any]:
        """Which outputs have LEDs attached (e.g. no cold white); saved in DATA_DIR."""
        return await light.set_channels(body.channels)

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        """Push state changes to the browser (Server-Sent Events)."""
        queue = light.subscribe()

        async def stream() -> AsyncIterator[str]:
            try:
                yield f"data: {json.dumps(light.snapshot())}\n\n"
                while not await request.is_disconnected():
                    try:
                        state = await asyncio.wait_for(queue.get(), timeout=15)
                        yield f"data: {json.dumps(state)}\n\n"
                    except TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                light.unsubscribe(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/healthz")
    async def healthz() -> dict[str, bool]:
        return {"ok": True}

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app
