"""Fake flux_led bulb for tests (no hardware needed)."""

from __future__ import annotations

from led_controller.fritz import FritzLoginFailed, PlugUnavailable


class FakeBulb:
    model = "Controller RGB/WW/CW (0x25)"
    version_num = 1
    min_temp = 2700
    max_temp = 6500
    effect_list = ["colorloop", "red_fade"]

    def __init__(self, host: str) -> None:
        self.host = host
        self.is_on = False
        self.rgbww = (0, 0, 0, 255, 255)
        self.effect: str | None = None
        self.speed = 50
        self.calls: list[tuple] = []

    @property
    def rgb_unscaled(self):
        r, g, b, *_ = self.rgbww
        m = max(r, g, b) or 1
        return tuple(round(x * 255 / m) for x in (r, g, b))

    @property
    def brightness(self) -> int:
        return max(self.rgbww)

    @property
    def color_temp(self) -> int:
        return 4600

    async def async_setup(self, cb):
        self.cb = cb
        self._state_futures = []
        self._reported = self._state()

    def _state(self):
        return (self.is_on, self.rgbww, self.effect, self.speed)

    async def async_stop(self):
        pass

    async def async_update(self, force=False):
        """Like flux_led: every reply resolves the state futures, but the
        callback only runs when the state changed since the last reply."""
        if not force:
            return
        for future in self._state_futures:
            if not future.done():
                future.set_result(None)
        self._state_futures.clear()
        if self._state() != self._reported:
            self._reported = self._state()
            self.cb()

    async def async_turn_on(self):
        self.calls.append(("on",))
        self.is_on = True
        return True

    async def async_turn_off(self):
        self.calls.append(("off",))
        self.is_on = False
        return True

    async def async_set_levels(self, r=None, g=None, b=None, w=None, w2=None, persist=True, brightness=None):
        self.calls.append(("levels", r, g, b, w, w2, brightness))
        self.rgbww = (r or 0, g or 0, b or 0, w or 0, w2 or 0)
        self.effect = None

    async def async_set_white_temp(self, temperature, brightness, persist=True):
        self.calls.append(("white", temperature, brightness))
        self.rgbww = (0, 0, 0, brightness, brightness)
        self.effect = None

    async def async_set_effect(self, effect, speed, brightness=100):
        self.calls.append(("effect", effect, speed, brightness))
        self.effect = effect


class FakeFritz:
    """Fake FRITZ!Box AHA client for one smart plug (see led_controller.fritz)."""

    def __init__(self, on: bool = True, password: str = "secret") -> None:
        self.password = password  # list_plugs fails unless it is "secret"
        self.on = on
        self.reachable = True  # False: plug not reachable via DECT ("inval")
        self.temperature = 22.5
        self.stale = 0  # report the old state for this many polls after switching
        self._reported_on = on
        self.calls: list[tuple] = []

    async def get_state(self):
        """Like the FRITZ!Box: right after switching it may still report the old state."""
        if not self.reachable:
            return None
        if self.stale:
            self.stale -= 1
            return self._reported_on
        self._reported_on = self.on
        return self.on

    async def set_state(self, on: bool):
        self.calls.append(("set", on))
        if not self.reachable:
            return None
        self.on = on
        return on

    async def get_name(self):
        return "LED strip"

    async def get_temperature(self):
        if self.temperature is None:  # no sensor: the FRITZ!Box answers HTTP 400
            raise PlugUnavailable("FRITZ!Box answered HTTP 400 (wrong AIN?)")
        return self.temperature if self.reachable else None

    async def list_plugs(self):
        if self.password != "secret":
            raise FritzLoginFailed("FRITZ!Box login failed (user/password?)")
        return [
            {"ain": "087610000434", "name": "LED strip", "product": "FRITZ!Smart Energy 200",
             "present": True, "on": self.on, "temperature": self.temperature},
        ]
