"""API tests against a fake controller (no hardware needed)."""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from led_controller.app import create_app
from led_controller.config import DeviceConfig, DeviceStore, FritzStore
from led_controller.device import LightController
from led_controller.fritz import PlugController

from fakes import FakeBulb, FakeFritz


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


def test_without_plug_state_has_no_plug(ctx):
    client, _ = ctx
    assert client.get("/api/state").json()["plug"] is None
    assert client.post("/api/plug", json={"on": True}).status_code == 404


def test_smart_plug_switches_controller_power():
    """The FRITZ!DECT plug powers the controller: off cuts it, on brings it back."""
    fritz = FakeFritz(on=True)
    booting = {"left": 0}

    class PluggedBulb(FakeBulb):
        async def async_setup(self, cb):
            if booting["left"]:
                booting["left"] -= 1
                raise TimeoutError
            if not fritz.on:
                raise OSError("Host is down")
            await super().async_setup(cb)

        async def async_update(self, force=False):
            if fritz.on:
                await super().async_update(force)

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.6"),
        poll_interval=0.01,
        bulb_factory=PluggedBulb,
        discover_fn=no_discovery,
        rediscover=False,
        reply_timeout=0.05,
        plug=PlugController(fritz, poll_interval=0.01),
    )

    def wait_for(client, available: bool) -> dict:
        for _ in range(200):
            state = client.get("/api/state").json()
            if state["available"] is available:
                return state
            time.sleep(0.01)
        raise AssertionError(f"available never became {available}")

    with TestClient(create_app(controller)) as client:
        state = wait_for(client, True)
        assert state["plug"] == {
            "available": True, "on": True, "name": "LED strip", "temperature": 22.5, "error": None,
        }
        fritz.temperature = 23.0  # polled and pushed like the switch state
        for _ in range(200):
            if client.get("/api/state").json()["plug"]["temperature"] == 23.0:
                break
            time.sleep(0.01)
        else:
            raise AssertionError("temperature change not picked up")

        state = client.post("/api/plug", json={"on": False}).json()
        assert fritz.calls == [("set", False)]
        assert state["available"] is False and state["error_code"] == "plug_off"

        booting["left"] = 3  # the controller needs a while to join the WiFi
        state = client.post("/api/plug", json={"on": True}).json()
        assert state["plug"]["on"] is True
        assert state["available"] or state["error_code"] == "connecting"
        assert wait_for(client, True)["plug"]["on"] is True

        fritz.temperature = None  # no temperature sensor: the switch state still counts
        for _ in range(200):
            plug = client.get("/api/state").json()["plug"]
            if plug["temperature"] is None:
                break
            time.sleep(0.01)
        assert plug["available"] and plug["on"] is True

        fritz.reachable = False  # plug out of DECT range
        r = client.post("/api/plug", json={"on": False})
        assert r.status_code == 503  # "inval": nothing was switched
        assert r.json()["detail"].startswith("Smart plug unavailable")
        for _ in range(200):
            plug = client.get("/api/state").json()["plug"]
            if not plug["available"]:
                break
            time.sleep(0.01)
        assert plug["on"] is None and plug["temperature"] is None and plug["error"]


@pytest.fixture
def fritz_ctx(tmp_path):
    """App without a plug, with FRITZ!Box settings stored in tmp_path."""
    clients: list = []

    def plug_client(cfg):
        clients.append((cfg, FakeFritz(password=cfg.password)))
        return clients[-1][1]

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.7"), poll_interval=0.01, bulb_factory=FakeBulb,
        discover_fn=no_discovery, rediscover=False,
    )
    app = create_app(controller, fritz_store=FritzStore(tmp_path), plug_client=plug_client)
    with TestClient(app) as client:
        yield client, clients, tmp_path


def test_fritz_plugs_listed_and_selected(fritz_ctx):
    client, clients, tmp_path = fritz_ctx
    assert client.get("/api/fritz").json() == {
        "url": "http://fritz.box", "user": "", "password_set": False, "ain": None,
    }
    login = {"url": "https://fritz.example.net/", "user": "led", "password": "secret"}
    plugs = client.post("/api/fritz/plugs", json=login).json()["plugs"]
    assert [p["name"] for p in plugs] == ["LED strip"]
    assert client.get("/api/state").json()["plug"] is None  # listing changes nothing

    saved = client.post("/api/fritz", json={**login, "ain": plugs[0]["ain"]}).json()
    assert saved == {"url": "https://fritz.example.net", "user": "led", "password_set": True,
                     "ain": "087610000434"}
    assert "secret" not in client.get("/api/fritz").text
    stored = json.loads((tmp_path / "fritz.json").read_text())
    assert stored["password"] == "secret" and stored["ain"] == "087610000434"
    assert (tmp_path / "fritz.json").stat().st_mode & 0o077 == 0
    for _ in range(200):
        plug = client.get("/api/state").json()["plug"]
        if plug and plug["available"]:
            break
        time.sleep(0.01)
    assert plug["name"] == "LED strip"

    # empty password keeps the saved one for the same box and user ...
    client.post("/api/fritz/plugs", json={**login, "password": ""})
    assert clients[-1][0].password == "secret"
    # ... but is never sent to another box or user
    r = client.post("/api/fritz/plugs", json={**login, "url": "http://evil.example", "password": ""})
    assert r.status_code == 401 and clients[-1][0].password == ""
    r = client.post("/api/fritz/plugs", json={**login, "user": "other", "password": ""})
    assert r.status_code == 401 and clients[-1][0].password == ""

    # ain null removes the plug
    client.post("/api/fritz", json={**login, "password": "", "ain": None})
    assert client.get("/api/state").json()["plug"] is None
    assert json.loads((tmp_path / "fritz.json").read_text())["ain"] is None


def test_fritz_wrong_password_is_401(fritz_ctx):
    client, _, _ = fritz_ctx
    r = client.post("/api/fritz/plugs", json={"user": "led", "password": "wrong"})
    assert r.status_code == 401
    r = client.post("/api/fritz/plugs", json={"url": "file:///etc/passwd"})
    assert r.status_code == 422
    # saving checks the login and the plug first, so nothing wrong gets stored
    r = client.post("/api/fritz", json={"user": "led", "password": "wrong", "ain": "087610000434"})
    assert r.status_code == 401
    r = client.post("/api/fritz", json={"user": "led", "password": "secret", "ain": "999"})
    assert r.status_code == 422
    assert client.get("/api/fritz").json()["ain"] is None
    assert client.get("/api/state").json()["plug"] is None


def test_fritz_store_prefers_saved_settings(tmp_path):
    from led_controller.config import FritzConfig

    store = FritzStore(tmp_path)
    defaults = FritzConfig(url="http://fritz.box", user="env", password="envpw", ain="1")
    assert store.load(defaults) == defaults
    store.save(FritzConfig(url="http://192.168.178.1", user="ui", password="uipw", ain=None))
    assert store.load(defaults) == FritzConfig("http://192.168.178.1", "ui", "uipw", None)


@pytest.fixture
def plugged(tmp_path):
    """Controller behind a FakeFritz plug that is off; the controller boots switched off."""
    fritz = FakeFritz(on=False)
    bulbs: list[FakeBulb] = []

    class PluggedBulb(FakeBulb):
        async def async_setup(self, cb):
            if not fritz.on:
                raise OSError("Host is down")
            bulbs.append(self)
            await super().async_setup(cb)

        async def async_update(self, force=False):
            if fritz.on:
                await super().async_update(force)

    async def no_discovery(**_kw):
        return []

    controller = LightController(
        DeviceConfig(host="10.0.0.8"), poll_interval=0.01, bulb_factory=PluggedBulb,
        discover_fn=no_discovery, rediscover=False, reply_timeout=0.05,
        plug=PlugController(fritz, poll_interval=0.01),
    )
    with TestClient(create_app(controller)) as client:
        for _ in range(200):
            if client.get("/api/state").json().get("error_code") == "plug_off":
                break
            time.sleep(0.01)
        yield client, fritz, bulbs


def wait_state(client, pred, what):
    for _ in range(300):
        state = client.get("/api/state").json()
        if pred(state):
            return state
        time.sleep(0.01)
    raise AssertionError(f"never reached: {what}")


def test_plug_state_survives_stale_reports(plugged):
    """The FRITZ!Box may report "off" for a while after switching on; the UI must not flip back."""
    client, fritz, _ = plugged
    fritz.stale = 10  # ten polls with the old state
    client.post("/api/plug", json={"on": True})
    for _ in range(20):  # well past the stale polls
        state = client.get("/api/state").json()
        assert state["plug"]["on"] is True
        assert state.get("error_code") != "plug_off"
        time.sleep(0.01)
    wait_state(client, lambda s: s["available"], "controller connected")


def test_power_button_with_plug_off_turns_on_plug_and_light(plugged):
    client, fritz, bulbs = plugged
    state = client.post("/api/power", json={"on": True}).json()
    assert fritz.calls == [("set", True)]
    assert state["plug"]["on"] is True and state["error_code"] == "connecting"
    state = wait_state(client, lambda s: s["available"], "controller connected")
    assert state["on"] is True  # booted switched off, then turned on
    assert bulbs[-1].calls == [("on",)]


def test_power_button_with_unreachable_plug_is_503(plugged):
    client, fritz, _ = plugged
    fritz.reachable = False
    r = client.post("/api/power", json={"on": True})
    assert r.status_code == 503
    assert r.json()["detail"].startswith("Smart plug unavailable")


def test_power_button_retries_turn_on_after_a_reset(plugged, monkeypatch):
    """The first connection may reach a controller that is about to reset; retry on the next one."""
    client, _, bulbs = plugged
    original = FakeBulb.async_turn_on
    attempts = []

    async def flaky_turn_on(self):
        attempts.append(self)
        if len(attempts) == 1:  # dying controller: no confirmation
            return False
        return await original(self)

    monkeypatch.setattr(FakeBulb, "async_turn_on", flaky_turn_on)
    client.post("/api/power", json={"on": True})
    wait_state(client, lambda s: s["available"], "controller connected")

    async def no_answer(force=False):  # the controller resets: queries go unanswered
        return None

    bulbs[-1].async_update = no_answer
    state = wait_state(client, lambda s: s["available"] and len(bulbs) > 1, "reconnected")
    assert state["on"] is True
    assert len(attempts) == 2
