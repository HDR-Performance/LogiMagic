"""Convert desktop playback PCM into keyboard lighting frames."""

import cmath
import math
import struct
from collections.abc import Callable, Iterable
from typing import Any

from .audio_direction import spacebar_path
from .color_layers import base_color, over_base
from .hal.playback_audio import SAMPLE_RATE
from .protocol.lighting import parse_color
from .ripple import RippleKey

PALETTES = {
    "headroom": ["22d653", "ffc447", "ff3030"],
    "spectrum": ["ff4730", "a5eb38", "4389ff"],
    "thermal": ["33148c", "f14036", "fff589"],
    "mono": ["45f5c6"],
}
_WINDOW_SIZE = 1024
_STAGES = _WINDOW_SIZE.bit_length() - 1
_HANN = tuple(0.5 - 0.5 * math.cos(2 * math.pi * i / _WINDOW_SIZE) for i in range(_WINDOW_SIZE))
_REVERSED = tuple(int(f"{i:0{_STAGES}b}"[::-1], 2) for i in range(_WINDOW_SIZE))
_TWIDDLES = tuple(
    tuple(cmath.exp(-2j * math.pi * i / size) for i in range(size // 2))
    for size in (2**stage for stage in range(1, _STAGES + 1))
)
_BAND_BINS = tuple(int(hz * _WINDOW_SIZE / SAMPLE_RATE) for hz in (30, 300, 2000, 8000))


def normalize_audio(params: dict[str, Any]) -> dict[str, Any]:
    """Validate an Audio Visualizer mode, palette, and brightness."""
    style = params.get("style", "spectrum")
    if not isinstance(style, str) or style not in PALETTES:
        raise ValueError("Audio Visualizer style must be headroom, spectrum, thermal, or mono")
    requested = params.get("palette", PALETTES[style])
    if (
        not isinstance(requested, list)
        or not 1 <= len(requested) <= 3
        or not all(isinstance(c, str) for c in requested)
    ):
        raise ValueError("Audio Visualizer takes one to three RGB colors")
    colors = [parse_color(c) for c in requested]
    if any(len(color) != 3 for color in colors):
        raise ValueError("Audio Visualizer colors must contain three RGB bytes")
    brightness = int(params.get("brightness", 100))
    if not 1 <= brightness <= 100:
        raise ValueError("Brightness must be 1–100")
    spec = {"effect": "audio", "style": style, "palette": [color.hex() for color in colors], "brightness": brightness}
    if style == "spectrum" and "sensitivity" in params:
        sensitivity = params["sensitivity"]
        if type(sensitivity) is not int or not 25 <= sensitivity <= 300:
            raise ValueError("Input sensitivity must be a whole percentage from 25 to 300")
        spec["sensitivity"] = sensitivity
    if "angle" in params:
        angle = params["angle"]
        if type(angle) is not int or not 0 <= angle < 360:
            raise ValueError("Angle must be a whole number from 0 to 359")
        spec["angle"] = angle
    if params.get("base_color"):
        spec["base_color"] = base_color(params["base_color"]).hex()
    return spec


def _spectrum(samples: list[float], gain: float) -> list[float]:
    padded = [0.0] * (_WINDOW_SIZE - len(samples)) + samples
    bins = [complex(padded[i] * _HANN[i]) for i in _REVERSED]
    for twiddles in _TWIDDLES:
        half = len(twiddles)
        for start in range(0, _WINDOW_SIZE, half * 2):
            for i, twiddle in enumerate(twiddles, start):
                left = bins[i]
                right = bins[i + half] * twiddle
                bins[i], bins[i + half] = left + right, left - right
    return [
        min(1.0, 10 * gain * math.sqrt(sum(abs(value) ** 2 for value in bins[start:end])) / _WINDOW_SIZE)
        for start, end in zip(_BAND_BINS, _BAND_BINS[1:])
    ]


class AudioAnimation:
    """Paint volume, frequency bands, or energy from a live monitor stream."""

    def __init__(
        self,
        spec: dict[str, Any],
        keys: Iterable[RippleKey],
        read_pcm: Callable[[], bytes],
        extra: Iterable[int] = (),
        two_zones: bool = False,
    ) -> None:
        self.spec = spec
        self.read_pcm = read_pcm
        self.palette = [bytes.fromhex(color) for color in spec["palette"]]
        self.gain = spec["brightness"] / 100
        self.style = spec["style"]
        self.input_gain = spec.get("sensitivity", 100) / 100 if self.style == "spectrum" else 1.0
        self.base = bytes(round(channel * self.gain) for channel in base_color(spec.get("base_color", "")))
        self.two_zones = two_zones
        keys = tuple(keys)
        self.path = spacebar_path(keys, spec.get("angle", 0))
        positions = {k["usage"]: k["x"] + k["w"] / 2 for k in keys}
        width = max(positions.values(), default=0) + 0.1
        self.zones = {key: min(2, int(x * 3 / width)) for key, x in positions.items()}
        if self.path:
            self.zones = {key: min(2, int(distance * 3)) for key, distance in self.path.items()}
        self.reach = 0.0
        self.last_frame_at = 0.0
        for usage in extra:
            self.zones.setdefault(usage, 0)
        self.window: list[float] = []
        self.last_audio = -1.0

    def _color(self, index: int, level: float) -> bytes:
        color = self.palette[round(index * (len(self.palette) - 1) / 2)]
        return bytes(round(channel * self.gain * level) for channel in color)

    def frame(self, elapsed: float) -> dict[int, bytes]:
        """Render current playback, returning to the selected base in silence."""
        pcm = self.read_pcm()
        if pcm:
            self.window.extend(value / 32768 for (value,) in struct.iter_unpack("<h", pcm))
            self.window = self.window[-_WINDOW_SIZE:]
            self.last_audio = elapsed
        samples = self.window
        if not samples or elapsed - self.last_audio > 0.15:
            self.reach = 0.0
            self.last_frame_at = elapsed
            return dict.fromkeys(self.zones, self.base)
        rms = math.sqrt(sum(s * s for s in samples) / len(samples))
        if rms < 0.001:
            self.reach = 0.0
            self.last_frame_at = elapsed
            return dict.fromkeys(self.zones, self.base)
        rms *= self.input_gain
        level = min(1.0, math.sqrt(rms * 4))
        if self.style == "spectrum":
            colors = [self._color(i, energy) for i, energy in enumerate(_spectrum(samples, self.input_gain))]
            if self.path:
                # Carry a little of each band through the wave, so bright treble can
                # still start the wave at the spacebar during a quiet passage.
                bleed = [max(color[channel] for color in colors) // 5 for channel in range(3)]
                colors = [bytes(max(channel, b) for channel, b in zip(color, bleed)) for color in colors]
        elif self.style == "headroom":
            peak = max(map(abs, samples))
            colors = [self._color(2 if peak >= 0.995 else 1 if peak >= 0.5 else 0, level)] * 3
        elif self.style == "thermal":
            colors = [self._color(2 if level > 0.8 else 1 if level > 0.35 else 0, level)] * 3
        else:
            colors = [self._color(0, level)] * 3
        if self.two_zones and self.style == "spectrum":
            colors = [
                bytes(max(a, b) for a, b in zip(colors[0], colors[1])),
                colors[1],
                bytes(max(a, b) for a, b in zip(colors[1], colors[2])),
            ]
        if not self.path:
            return {key: over_base(colors[zone], self.base) for key, zone in self.zones.items()}
        target = min(1.0, max(level, rms**0.25))
        dt = max(0.0, elapsed - self.last_frame_at)
        self.last_frame_at = elapsed
        response = 0.035 if target >= self.reach else 0.18
        self.reach += (target - self.reach) * (1 - math.exp(-dt / response))
        frame = {}
        for key, zone in self.zones.items():
            distance = self.path.get(key, 0.0)
            gain = max(0.0, min(1.0, (self.reach - distance + 0.18) / 0.22))
            color = bytes(round(channel * gain) for channel in colors[zone])
            frame[key] = over_base(color, self.base)
        return frame
