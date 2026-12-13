#!/usr/bin/env python3
"""Find Magic Home controllers on the local network and read their state.

Read-only: sends the discovery broadcast (UDP 48899) and the state query
(TCP 5577, 0x81 0x8A 0x8B). Changes nothing on the device.
Uses only the standard library, so it runs without the project's dependencies.

    python3 scripts/discover.py              # broadcast discovery + state
    python3 scripts/discover.py 192.168.1.15 # state of one known IP only
"""

from __future__ import annotations

import argparse
import socket
import time

DISCOVERY_PORT = 48899
DISCOVERY_MSG = b"HF-A11ASSISTHREAD"
CONTROL_PORT = 5577


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def discover(timeout: float = 3.0, broadcast: str = "255.255.255.255") -> dict[str, str]:
    """Return {ip: 'ip,MAC,module'} for each responding controller."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.5)
    found: dict[str, str] = {}
    try:
        for _ in range(2):
            sock.sendto(DISCOVERY_MSG, (broadcast, DISCOVERY_PORT))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data, addr = sock.recvfrom(1024)
            except TimeoutError:
                continue
            if data != DISCOVERY_MSG:  # ignore our own broadcast echo
                found[addr[0]] = data.decode(errors="replace")
    finally:
        sock.close()
    return found


def query_state(ip: str, timeout: float = 3.0) -> bytes:
    msg = bytes([0x81, 0x8A, 0x8B])
    msg += bytes([checksum(msg)])
    with socket.create_connection((ip, CONTROL_PORT), timeout=timeout) as conn:
        conn.sendall(msg)
        buf = b""
        try:
            while len(buf) < 14:
                chunk = conn.recv(64)
                if not chunk:
                    break
                buf += chunk
        except TimeoutError:
            pass
    return buf


def describe_state(raw: bytes) -> str:
    """Decode a 14-byte LEDENET state reply."""
    if len(raw) < 14 or raw[0] != 0x81:
        return f"unbekannte Antwort: {raw.hex(' ')}"
    ok = checksum(raw[:13]) == raw[13]
    power = {0x23: "an", 0x24: "aus"}.get(raw[2], f"0x{raw[2]:02x}")
    return (
        f"Modell 0x{raw[1]:02x}, Firmware {raw[10]}, {power}, "
        f"Muster 0x{raw[3]:02x}, Geschwindigkeit {raw[5]}, "
        f"R={raw[6]} G={raw[7]} B={raw[8]} Warmweiß={raw[9]} Kaltweiß={raw[11]}, "
        f"Prüfsumme {'ok' if ok else 'FALSCH'}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ip", nargs="?", help="nur diese IP abfragen, ohne Broadcast")
    parser.add_argument("--timeout", type=float, default=3.0)
    parser.add_argument("--broadcast", default="255.255.255.255", help="Broadcast-Adresse, z. B. 192.168.1.255")
    parser.add_argument("--no-query", action="store_true", help="nur suchen, Zustand nicht abfragen")
    args = parser.parse_args()

    devices = {args.ip: "(direkt angegeben)"} if args.ip else discover(args.timeout, args.broadcast)
    if not devices:
        print("Keine Geräte gefunden.")
        return
    for ip, info in devices.items():
        print(f"{ip}: {info}")
        if args.no_query:
            continue
        try:
            raw = query_state(ip, args.timeout)
            print(f"  roh:     {raw.hex(' ')}")
            print(f"  Zustand: {describe_state(raw)}")
        except OSError as ex:
            print(f"  Zustand nicht abrufbar: {ex}")


if __name__ == "__main__":
    main()
