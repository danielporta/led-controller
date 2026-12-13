"""FastAPI app: REST API, Server-Sent Events and the static web UI."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import DeviceConfig, DeviceStore, Settings
from .device import DeviceUnavailable, LightController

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


def create_app(controller: LightController | None = None) -> FastAPI:
    settings = Settings.from_env()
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
            raise HTTPException(503, f"Controller nicht erreichbar: {ex}") from ex
        except ValueError as ex:
            raise HTTPException(422, str(ex)) from ex

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return light.snapshot()

    @app.post("/api/power")
    async def power(body: PowerIn) -> dict[str, Any]:
        return await run(light.set_power(body.on))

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
            raise HTTPException(500, f"Suche fehlgeschlagen: {ex}") from ex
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
