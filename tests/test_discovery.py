"""Discovery, device selection and finding the controller again after an IP change."""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from fakes import FakeBulb
from led_controller.app import create_app
from led_controller.config import DeviceConfig, DeviceStore
from led_controller.device import LightController
from led_controller.discovery import DISCOVERY_MSG, Found, discover, parse_reply

# ---------------------------------------------------------------- discover()


class FakeControllers(asyncio.DatagramProtocol):
    """Answers the discovery broadcast like two controllers would."""

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data == DISCOVERY_MSG:
            self.transport.sendto(b"192.168.178.60,AABBCCDDEEFF,HF-LPB100-ZJ200", addr)
            self.transport.sendto(b"192.168.178.30,112233445566,AK001-ZJ2145", addr)


@pytest.fixture
async def responder():
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(FakeControllers, local_addr=("127.0.0.1", 0))
    yield transport.get_extra_info("sockname")[1]
    transport.close()


async def test_discover_collects_all_sorted(responder):
    found = await discover(timeout=0.3, broadcast="127.0.0.1", port=responder)
    assert found == [
        Found("192.168.178.30", "112233445566", "AK001-ZJ2145"),
        Found("192.168.178.60", "AABBCCDDEEFF", "HF-LPB100-ZJ200"),
    ]


async def test_discover_by_mac_returns_early(responder):
    start = time.monotonic()
    found = await discover(timeout=3, mac="aa:bb:cc:dd:ee:ff", broadcast="127.0.0.1", port=responder)
    assert time.monotonic() - start < 0.5
    assert Found("192.168.178.60", "AABBCCDDEEFF", "HF-LPB100-ZJ200") in found


def test_parse_reply():
    assert parse_reply(b"10.0.0.5,aabbccddeeff,HF-LPB100-ZJ200", "10.0.0.5") == Found(
        "10.0.0.5", "AABBCCDDEEFF", "HF-LPB100-ZJ200"
    )
    assert parse_reply(b"+ok=1.0", "10.0.0.5") is None
    assert parse_reply(b"\xff\xfe", "10.0.0.5") is None


# ---------------------------------------------------------------- controller


def factory_for(reachable: set[str]):
    class Bulb(FakeBulb):
        async def async_setup(self, cb):
            if self.host not in reachable:
                raise TimeoutError(f"{self.host} timeout")

    return Bulb


async def wait_for(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while not cond():
        assert time.monotonic() < end, "timed out"
        await asyncio.sleep(0.01)


async def test_rediscovers_new_ip_by_mac(tmp_path):
    calls = []

    async def fake_discover(**kw):
        calls.append(kw)
        return [Found("10.0.0.9", "AABBCCDDEEFF", "HF-LPB100-ZJ200")]

    store = DeviceStore(tmp_path)
    light = LightController(
        DeviceConfig(host="10.0.0.2", mac="AABBCCDDEEFF"),
        poll_interval=0.01,
        bulb_factory=factory_for({"10.0.0.9"}),
        store=store,
        discover_fn=fake_discover,
    )
    await light.start()
    try:
        await wait_for(lambda: light.snapshot()["available"])
    finally:
        await light.stop()

    assert light.host == "10.0.0.9"
    assert calls[0]["mac"] == "AABBCCDDEEFF"
    assert json.loads((tmp_path / "device.json").read_text()) == {"host": "10.0.0.9", "mac": "AABBCCDDEEFF", "channels": ["r", "g", "b", "warm", "cold"]}


async def test_rediscovery_is_rate_limited():
    calls = []

    async def fake_discover(**kw):
        calls.append(kw)
        return []

    light = LightController(
        DeviceConfig(host="10.0.0.2", mac="AABBCCDDEEFF"),
        poll_interval=0.01,
        bulb_factory=factory_for(set()),
        discover_fn=fake_discover,
        rediscover_interval=60,
    )
    await light.start()
    await asyncio.sleep(0.2)
    await light.stop()
    assert len(calls) == 1


async def test_learns_mac_after_connect(tmp_path):
    async def fake_discover(**kw):
        return [Found("10.0.0.2", "AABBCCDDEEFF", "HF-LPB100-ZJ200")]

    light = LightController(
        DeviceConfig(host="10.0.0.2"),
        poll_interval=0.01,
        bulb_factory=FakeBulb,
        store=DeviceStore(tmp_path),
        discover_fn=fake_discover,
    )
    await light.start()
    try:
        await wait_for(lambda: light.snapshot().get("mac") == "AABBCCDDEEFF")
    finally:
        await light.stop()
    assert json.loads((tmp_path / "device.json").read_text())["mac"] == "AABBCCDDEEFF"


async def test_no_host_configured():
    async def fake_discover(**kw):
        return []

    light = LightController(DeviceConfig(), poll_interval=0.01, bulb_factory=FakeBulb, discover_fn=fake_discover)
    await light.start()
    await asyncio.sleep(0.05)
    await light.stop()
    assert light.snapshot() == {
        "available": False,
        "host": None,
        "mac": None,
        "channels": ["r", "g", "b", "warm", "cold"],
        "error": "No controller selected",
        "error_code": "no_device",
        "plug": None,
    }


def test_store_prefers_saved_device(tmp_path):
    store = DeviceStore(tmp_path)
    defaults = DeviceConfig(host="192.168.178.50")
    assert store.load(defaults) == defaults
    store.save(DeviceConfig(host="192.168.178.60", mac="AABBCCDDEEFF"))
    assert store.load(defaults) == DeviceConfig(host="192.168.178.60", mac="AABBCCDDEEFF")


# ---------------------------------------------------------------- API


def test_api_discover_and_select(tmp_path):
    async def fake_discover(**kw):
        return [
            Found("10.0.0.2", "AABBCCDDEEFF", "HF-LPB100-ZJ200"),
            Found("10.0.0.7", "112233445566", "AK001-ZJ2145"),
        ]

    light = LightController(
        DeviceConfig(host="10.0.0.2", mac="AABBCCDDEEFF"),
        poll_interval=0.01,
        bulb_factory=FakeBulb,
        store=DeviceStore(tmp_path),
        discover_fn=fake_discover,
    )
    with TestClient(create_app(light)) as client:
        devices = client.post("/api/discover", json={"timeout": 1}).json()["devices"]
        assert [(d["ip"], d["current"]) for d in devices] == [("10.0.0.2", True), ("10.0.0.7", False)]

        s = client.post("/api/device", json={"host": "10.0.0.7", "mac": "11:22:33:44:55:66"}).json()
        assert s["host"] == "10.0.0.7"
        assert s["mac"] == "112233445566"
        for _ in range(200):
            if client.get("/api/state").json()["available"]:
                break
            time.sleep(0.01)
        assert client.get("/api/state").json()["available"] is True

    saved = json.loads((tmp_path / "device.json").read_text())
    assert saved == {"host": "10.0.0.7", "mac": "112233445566", "channels": ["r", "g", "b", "warm", "cold"]}


def test_api_device_validation():
    async def fake_discover(**kw):
        return []

    light = LightController(DeviceConfig(host="10.0.0.2"), bulb_factory=FakeBulb, discover_fn=fake_discover)
    with TestClient(create_app(light)) as client:
        assert client.post("/api/device", json={"host": "evil host; rm -rf"}).status_code == 422
        assert client.post("/api/discover", json={"timeout": 99}).status_code == 422


def test_store_channels_roundtrip_and_old_files(tmp_path):
    store = DeviceStore(tmp_path)
    defaults = DeviceConfig(host="192.168.178.50", channels=("r", "g", "b", "warm"))
    # device.json from an older version without "channels" keeps the default
    (tmp_path / "device.json").write_text(json.dumps({"host": "192.168.178.60", "mac": "AABBCCDDEEFF"}))
    assert store.load(defaults).channels == ("r", "g", "b", "warm")
    store.save(DeviceConfig(host="192.168.178.60", channels=("warm",)))
    assert store.load(defaults).channels == ("warm",)


def test_parse_channels():
    from led_controller.config import CHANNELS, parse_channels

    assert parse_channels("warm, R,g,b") == ("r", "g", "b", "warm")
    assert parse_channels("") == CHANNELS
    assert parse_channels(["uv"]) == CHANNELS
