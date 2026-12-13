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
            poll_interval=float(os.environ.get("POLL_INTERVAL", "5")),
            rediscover=os.environ.get("REDISCOVER", "1").lower() not in ("0", "false", "no"),
            data_dir=Path(os.environ.get("DATA_DIR", "data")),
            host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "8080")),
        )


@dataclass
class DeviceConfig:
    """The controller the app talks to. Persisted as JSON so UI changes survive restarts."""

    host: str | None = None
    mac: str | None = None


class DeviceStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "device.json"

    def load(self, defaults: DeviceConfig) -> DeviceConfig:
        """Saved device wins over environment defaults (it was chosen in the UI)."""
        try:
            data = json.loads(self.path.read_text())
            return DeviceConfig(host=data.get("host") or defaults.host, mac=data.get("mac") or defaults.mac)
        except FileNotFoundError:
            return defaults
        except (OSError, ValueError) as ex:
            log.warning("Konnte %s nicht lesen: %s", self.path, ex)
            return defaults

    def save(self, cfg: DeviceConfig) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"host": cfg.host, "mac": cfg.mac}, indent=2))
            tmp.replace(self.path)
        except OSError as ex:
            log.warning("Konnte %s nicht speichern: %s", self.path, ex)
