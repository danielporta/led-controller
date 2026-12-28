"""API tests against a fake controller (no hardware needed)."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from led_controller.app import create_app
from led_controller.config import DeviceConfig, DeviceStore
from led_controller.device import LightController

from fakes import FakeBulb


@pytest.fixture
def ctx():
    bulbs: list[FakeBulb] = []

    def factory(host: str) -> FakeBulb:
        bulbs.append(FakeBulb(host))
        return bulbs[-1]

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.2", mac="AABBCCDDEEFF"),
        poll_interval=0.01,
        bulb_factory=factory,
        discover_fn=no_discovery,
    )
    with TestClient(create_app(controller)) as client:
        # wait for the background task to connect
        for _ in range(100):
            if client.get("/api/state").json()["available"]:
                break
        yield client, bulbs[0]


def test_state(ctx):
    client, _ = ctx
    s = client.get("/api/state").json()
    assert s["available"] is True
    assert s["mode"] == "white"
    assert s["levels"] == {"r": 0, "g": 0, "b": 0, "warm": 255, "cold": 255}


def test_color_turns_on_and_clears_white(ctx):
    client, bulb = ctx
    s = client.post("/api/color", json={"r": 255, "g": 0, "b": 0, "brightness": 50}).json()
    assert bulb.calls[0] == ("on",)
    assert bulb.calls[1] == ("levels", 255, 0, 0, 0, 0, 128)
    assert s["on"] is True
    assert s["mode"] == "color"


def test_white_clamps_kelvin(ctx):
    client, bulb = ctx
    client.post("/api/white", json={"kelvin": 9000, "brightness": 100})
    assert bulb.calls[-1] == ("white", 6500, 255)


def test_power_off(ctx):
    client, bulb = ctx
    client.post("/api/power", json={"on": True})
    s = client.post("/api/power", json={"on": False}).json()
    assert s["on"] is False
    assert bulb.calls[-1] == ("off",)


def test_effect(ctx):
    client, bulb = ctx
    s = client.post("/api/effect", json={"name": "colorloop", "speed": 70}).json()
    assert s["mode"] == "effect"
    assert bulb.calls[-1] == ("effect", "colorloop", 70, 100)


def test_unknown_effect_rejected_without_side_effects(ctx):
    client, bulb = ctx
    r = client.post("/api/effect", json={"name": "nope"})
    assert r.status_code == 422
    assert bulb.calls == []
    assert client.get("/api/state").json()["available"] is True


def test_validation(ctx):
    client, _ = ctx
    assert client.post("/api/color", json={"r": 300, "g": 0, "b": 0}).status_code == 422


def test_unavailable_returns_503():
    class Broken(FakeBulb):
        async def async_setup(self, cb):
            raise TimeoutError("timeout")

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.3"), poll_interval=0.01, bulb_factory=Broken, discover_fn=no_discovery
    )
    with TestClient(create_app(controller)) as client:
        assert client.get("/api/state").json()["available"] is False
        assert client.post("/api/power", json={"on": True}).status_code == 503
        for _ in range(100):
            state = client.get("/api/state").json()
            if state["error_code"] != "connecting":
                break
            time.sleep(0.01)
        assert state["error_code"] == "unreachable"
        assert state["error"] == "timeout"


def test_static_ui(ctx):
    client, _ = ctx
    r = client.get("/")
    assert r.status_code == 200
    assert "LED Control" in r.text


def test_levels_sets_all_five_channels(ctx):
    client, bulb = ctx
    s = client.post("/api/levels", json={"r": 36, "g": 0, "b": 10, "warm": 255, "cold": 128}).json()
    assert bulb.calls[-1] == ("levels", 36, 0, 10, 255, 128, None)
    assert s["levels"] == {"r": 36, "g": 0, "b": 10, "warm": 255, "cold": 128}
    assert s["mode"] == "mixed"
    assert client.post("/api/levels", json={"r": 0, "g": 0, "b": 0, "warm": 256, "cold": 0}).status_code == 422


@pytest.fixture
def rgbw_ctx(tmp_path):
    """Strip with RGB + warm white only (no cold white), like the real one."""
    bulbs: list[FakeBulb] = []

    def factory(host: str) -> FakeBulb:
        bulbs.append(FakeBulb(host))
        return bulbs[-1]

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.2", mac="AABBCCDDEEFF", channels=("r", "g", "b", "warm")),
        poll_interval=0.01,
        bulb_factory=factory,
        store=DeviceStore(tmp_path),
        discover_fn=no_discovery,
    )
    with TestClient(create_app(controller)) as client:
        for _ in range(100):
            if client.get("/api/state").json()["available"]:
                break
        yield client, bulbs[0], tmp_path


def test_white_with_warm_only_ignores_kelvin(rgbw_ctx):
    client, bulb, _ = rgbw_ctx
    client.post("/api/white", json={"kelvin": 6500, "brightness": 40})
    assert bulb.calls[-1] == ("levels", 0, 0, 0, 102, 0, None)


def test_levels_zero_disabled_channels(rgbw_ctx):
    client, bulb, _ = rgbw_ctx
    s = client.post("/api/levels", json={"r": 10, "g": 20, "b": 30, "warm": 40, "cold": 50}).json()
    assert bulb.calls[-1] == ("levels", 10, 20, 30, 40, 0, None)
    assert s["channels"] == ["r", "g", "b", "warm"]


def test_set_channels_persists_and_sends_nothing(rgbw_ctx):
    client, bulb, tmp_path = rgbw_ctx
    s = client.post("/api/channels", json={"channels": ["warm", "r", "g", "b", "cold"]}).json()
    assert s["channels"] == ["r", "g", "b", "warm", "cold"]
    assert bulb.calls == []
    saved = json.loads((tmp_path / "device.json").read_text())
    assert saved["channels"] == ["r", "g", "b", "warm", "cold"]


def test_set_channels_validation(rgbw_ctx):
    client, _, _ = rgbw_ctx
    assert client.post("/api/channels", json={"channels": []}).status_code == 422
    assert client.post("/api/channels", json={"channels": ["uv"]}).status_code == 422


def test_white_without_white_channels_is_rejected(rgbw_ctx):
    client, bulb, _ = rgbw_ctx
    client.post("/api/channels", json={"channels": ["r", "g", "b"]})
    r = client.post("/api/white", json={"kelvin": 3000})
    assert r.status_code == 422
    assert bulb.calls == []


def test_power_cut_is_detected_and_reconnects():
    """Smart plug off: the controller goes silent; plug on: it answers again."""
    power = {"on": True}

    class PluggedBulb(FakeBulb):
        async def async_setup(self, cb):
            if not power["on"]:
                raise OSError("Host is down")
            await super().async_setup(cb)

        async def async_update(self, force=False):
            if power["on"]:  # without power, queries get no answer at all
                await super().async_update(force)

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.4"),
        poll_interval=0.01,
        bulb_factory=PluggedBulb,
        discover_fn=no_discovery,
        rediscover=False,
        reply_timeout=0.05,
    )

    def wait_for(client, available: bool) -> dict:
        for _ in range(200):
            state = client.get("/api/state").json()
            if state["available"] is available:
                return state
            time.sleep(0.01)
        raise AssertionError(f"available never became {available}")

    with TestClient(create_app(controller)) as client:
        wait_for(client, True)
        power["on"] = False
        state = wait_for(client, False)
        assert state["error_code"] == "unreachable"
        assert client.post("/api/power", json={"on": True}).status_code == 503
        power["on"] = True
        wait_for(client, True)


def test_steady_controller_stays_available():
    """Identical state replies (no change callback) still count as an answer."""

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.5"),
        poll_interval=0.01,
        bulb_factory=FakeBulb,
        discover_fn=no_discovery,
        rediscover=False,
        reply_timeout=0.05,
    )
    with TestClient(create_app(controller)) as client:
        for _ in range(100):
            if client.get("/api/state").json()["available"]:
                break
            time.sleep(0.01)
        for _ in range(30):  # many polls, each well past the reply timeout
            assert client.get("/api/state").json()["available"] is True
            time.sleep(0.01)
