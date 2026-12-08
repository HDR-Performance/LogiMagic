"""Render overlapping key-triggered waves with a rotating palette."""

import math
from collections import deque
from collections.abc import Callable, Iterable
from typing import TypedDict

from .color_layers import over_base


class RippleKey(TypedDict):
    usage: int
    x: float
    y: float
    w: float
    h: float


class RippleAnimation:
    """Assign each new press the next palette color and draw its wave."""

    def __init__(
        self, keys: Iterable[RippleKey], palette: list[bytes], presses: Callable[[], list[int]], base: bytes = bytes(3)
    ) -> None:
        self.spec = {"effect": "ripple"}
        self.positions = {k["usage"]: (k["x"] + k["w"] / 2, k["y"] + k["h"] / 2) for k in keys}
        self.palette = palette
        self.base = base
        self.presses = presses
        self.next_color = 0
        self.waves: deque[tuple[float, float, float, bytes]] = deque(maxlen=16)

    def frame(self, elapsed: float) -> dict[int, bytes]:
        """Return the LEDs' current RGB colors."""
        while self.waves and elapsed - self.waves[0][0] >= 1.1:
            self.waves.popleft()
        for usage in self.presses():
            if usage in self.positions:
                x, y = self.positions[usage]
                self.waves.append((elapsed, x, y, self.palette[self.next_color]))
                self.next_color = (self.next_color + 1) % len(self.palette)

        frame = {}
        for usage, (x, y) in self.positions.items():
            rgb = [0, 0, 0]
            for start, origin_x, origin_y, color in self.waves:
                age = elapsed - start
                radius = 18 * age
                distance = math.hypot(x - origin_x, y - origin_y)
                strength = max(0.0, 1.0 - abs(distance - radius) / 2.2) * (1 - age / 1.1)
                rgb = [max(prior, round(channel * strength)) for prior, channel in zip(rgb, color)]
            frame[usage] = over_base(bytes(rgb), self.base)
        return frame
