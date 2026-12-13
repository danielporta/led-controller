"""Configuration: environment variables plus the selected device in DATA_DIR."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    led_host: str | None
    led_mac: str | None
    led_channels: tuple[str, ...]
    poll_interval: float
    rediscover: bool
    data_dir: Path
    host: str
    port: int

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            led_host=os.environ.get("LED_HOST") or None,
            led_mac=os.environ.get("LED_MAC") or None,
            led_channels=parse_channels(os.environ.get("LED_CHANNELS", "")),
            poll_interval=float(os.environ.get("POLL_INTERVAL", "5")),
            rediscover=os.environ.get("REDISCOVER", "1").lower() not in ("0", "false", "no"),
            data_dir=Path(os.environ.get("DATA_DIR", "data")),
            host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "8080")),
        )


CHANNELS: tuple[str, ...] = ("r", "g", "b", "warm", "cold")


def parse_channels(value: object) -> tuple[str, ...]:
    """Normalise a channel list ("r,g,b,warm" or a list) to CHANNELS order; empty/invalid -> all."""
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list | tuple) else ()
    wanted = {str(c).strip().lower() for c in items}
    result = tuple(c for c in CHANNELS if c in wanted)
    return result or CHANNELS


@dataclass(frozen=True)
class DeviceConfig:
    """The controller the app talks to. Persisted as JSON so UI changes survive restarts.

    `channels` lists the outputs that actually have LEDs attached, e.g. an RGB +
    warm white strip leaves out "cold".
    """

    host: str | None = None
    mac: str | None = None
    channels: tuple[str, ...] = CHANNELS


class DeviceStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "device.json"

    def load(self, defaults: DeviceConfig) -> DeviceConfig:
        """Saved device wins over environment defaults (it was chosen in the UI)."""
        try:
            data = json.loads(self.path.read_text())
            return DeviceConfig(
                host=data.get("host") or defaults.host,
                mac=data.get("mac") or defaults.mac,
                channels=parse_channels(data["channels"]) if "channels" in data else defaults.channels,
            )
        except FileNotFoundError:
            return defaults
        except (OSError, ValueError) as ex:
            log.warning("Konnte %s nicht lesen: %s", self.path, ex)
            return defaults

    def save(self, cfg: DeviceConfig) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            data = {"host": cfg.host, "mac": cfg.mac, "channels": list(cfg.channels)}
            tmp.write_text(json.dumps(data, indent=2))
            tmp.replace(self.path)
        except OSError as ex:
            log.warning("Konnte %s nicht speichern: %s", self.path, ex)
