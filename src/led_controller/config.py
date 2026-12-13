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
    fritz_url: str = "http://fritz.box"
    fritz_user: str = ""
    fritz_password: str = ""
    fritz_ain: str | None = None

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
            fritz_url=os.environ.get("FRITZ_URL") or "http://fritz.box",
            fritz_user=os.environ.get("FRITZ_USER", ""),
            fritz_password=os.environ.get("FRITZ_PASSWORD", ""),
            fritz_ain=os.environ.get("FRITZ_AIN") or None,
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
            log.warning("Could not read %s: %s", self.path, ex)
            return defaults

    def save(self, cfg: DeviceConfig) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            data = {"host": cfg.host, "mac": cfg.mac, "channels": list(cfg.channels)}
            tmp.write_text(json.dumps(data, indent=2))
            tmp.replace(self.path)
        except OSError as ex:
            log.warning("Could not save %s: %s", self.path, ex)


@dataclass(frozen=True)
class FritzConfig:
    """FRITZ!Box access and the smart plug powering the controller (`ain` None: no plug)."""

    url: str = "http://fritz.box"
    user: str = ""
    password: str = ""
    ain: str | None = None


class FritzStore:
    """Persists FritzConfig in DATA_DIR/fritz.json, readable by the service user only."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "fritz.json"

    def load(self, defaults: FritzConfig) -> FritzConfig:
        """Saved settings win over environment defaults (they were made in the UI)."""
        try:
            data = json.loads(self.path.read_text())
            return FritzConfig(
                url=data.get("url") or defaults.url,
                user=data.get("user", defaults.user),
                password=data.get("password", defaults.password),
                ain=data.get("ain"),
            )
        except FileNotFoundError:
            return defaults
        except (OSError, ValueError) as ex:
            log.warning("Could not read %s: %s", self.path, ex)
            return defaults

    def save(self, cfg: FritzConfig) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.touch(mode=0o600)
            tmp.chmod(0o600)
            data = {"url": cfg.url, "user": cfg.user, "password": cfg.password, "ain": cfg.ain}
            tmp.write_text(json.dumps(data, indent=2))
            tmp.replace(self.path)
        except OSError as ex:
            log.warning("Could not save %s: %s", self.path, ex)
