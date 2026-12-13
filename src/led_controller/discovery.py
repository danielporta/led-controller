"""Find Magic Home controllers on the local network (UDP broadcast, port 48899).

Each controller answers "HF-A11ASSISTHREAD" with "ip,MAC,module". The search
waits for the whole timeout, unless a MAC is given: then it stops as soon as
that controller has answered (usually within a few milliseconds).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
from dataclasses import asdict, dataclass

log = logging.getLogger(__name__)

DISCOVERY_PORT = 48899
DISCOVERY_MSG = b"HF-A11ASSISTHREAD"
RESEND_INTERVAL = 1.0


@dataclass(frozen=True)
class Found:
    ip: str
    mac: str
    module: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def normalize_mac(mac: str) -> str:
    return mac.replace(":", "").replace("-", "").upper()


def parse_reply(data: bytes, sender_ip: str) -> Found | None:
    try:
        text = data.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    parts = text.split(",")
    if len(parts) < 3 or not parts[1]:
        return None
    return Found(ip=parts[0] or sender_ip, mac=normalize_mac(parts[1]), module=parts[2])


class _Collector(asyncio.DatagramProtocol):
    def __init__(self, want_mac: str | None) -> None:
        self.found: dict[str, Found] = {}
        self.want_mac = want_mac
        self.done: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if data == DISCOVERY_MSG:  # our own broadcast echo
            return
        device = parse_reply(data, addr[0])
        if device is None:
            return
        self.found[device.mac] = device
        if self.want_mac and device.mac == self.want_mac and not self.done.done():
            self.done.set_result(None)

    def error_received(self, exc: Exception) -> None:
        log.debug("Discovery-Fehler: %s", exc)


async def discover(
    timeout: float = 3.0,
    mac: str | None = None,
    broadcast: str = "255.255.255.255",
    port: int = DISCOVERY_PORT,
) -> list[Found]:
    """Return all controllers that answered, sorted by IP."""
    loop = asyncio.get_running_loop()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind(("", 0))
    sock.setblocking(False)
    transport, proto = await loop.create_datagram_endpoint(
        lambda: _Collector(normalize_mac(mac) if mac else None), sock=sock
    )
    try:
        deadline = loop.time() + timeout
        while (remaining := deadline - loop.time()) > 0:
            transport.sendto(DISCOVERY_MSG, (broadcast, port))
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(proto.done), min(RESEND_INTERVAL, remaining))
                break
    finally:
        transport.close()
    return sorted(proto.found.values(), key=lambda d: tuple(int(p) for p in d.ip.split(".")))
