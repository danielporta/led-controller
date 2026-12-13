"""Fake flux_led bulb for tests (no hardware needed)."""

from __future__ import annotations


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

    async def async_stop(self):
        pass

    async def async_update(self, force=False):
        if force:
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
