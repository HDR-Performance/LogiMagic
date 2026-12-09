"""Render linked and independent keyboard canvases from live stereo audio."""

import math
from collections.abc import Iterable
from functools import lru_cache

from .desk_dsp import CHANNELS as CHANNELS
from .desk_dsp import SAMPLE_RATE as SAMPLE_RATE
from .desk_dsp import AudioFrame, DeskAudio, Spectrum
from .layouts import layout

MODES = ("dual-link", "individual")
SPATIAL_MODES = ("desk-radial", "stereo-split", "continuous-sweep")
BOARD_NAMES = ("g515", "g512")
FLOOR = bytes.fromhex("060014")
WHITE = bytes.fromhex("ffffff")

Point = tuple[float, float]
Zone = tuple[str, int]
Positions = dict[str, dict[int, Point]]
Colors = dict[Zone, bytes]


def _coordinate_map() -> Positions:
    raw = {
        board: {key["usage"]: (key["x"] + key["w"] / 2, key["y"] + key["h"] / 2) for key in layout(board)}
        for board in BOARD_NAMES
    }
    offset = max(x for x, _ in raw["g515"].values()) + 2.25
    for usage, (x, y) in raw["g512"].items():
        raw["g512"][usage] = (x + offset, y)
    max_x = max(x for points in raw.values() for x, _ in points.values())
    return {
        board: {usage: (x / max_x, y / max_x) for usage, (x, y) in positions.items()}
        for board, positions in raw.items()
    }


def _center(points: Iterable[Point]) -> Point:
    selected = tuple(points)
    x, y = zip(*selected)
    return (sum(x) / len(x), sum(y) / len(y))


def _combine_floor(rgb: tuple[float, float, float]) -> bytes:
    return bytes(round(background + (255 - background) * min(1.0, signal)) for background, signal in zip(FLOOR, rgb))


def _bands(spectrum: Spectrum, sensitivity: float) -> tuple[float, float, float]:
    return (
        min(1.0, spectrum.energy(20, 80) * 12 * sensitivity),
        min(1.0, spectrum.energy(300, 3000) * 6 * sensitivity),
        min(1.0, spectrum.energy(8000, 20000) * 3.5 * sensitivity),
    )


def _radial(radius: float, energy: tuple[float, float, float], sparkle: float) -> bytes:
    low, mid, high = energy
    core = low * math.exp(-((radius / (0.20 + low * 0.26)) ** 2))
    ring = mid * math.exp(-(((radius - 0.35 - mid * 0.29) / 0.25) ** 2))
    edge = high * max(0.0, (radius - 0.56) / 0.44) * sparkle
    return _combine_floor((core + 0.12 * ring + 0.7 * edge, core * 0.16 + ring + 0.8 * edge, ring * 0.3 + edge))


def _sweep_color(index: int, count: int, spectrum: Spectrum, sensitivity: float) -> bytes:
    step = math.log(1000) / max(1, count - 1)
    following = 20 * math.exp(index * step)
    low, high = max(20.0, following * math.exp(-step / 2)), min(20000.0, following * math.exp(step / 2))
    level = min(1.0, spectrum.energy(low, high) * 10 * sensitivity)
    t = index / max(1, count - 1)
    return _combine_floor((level * (1 - t), level * (1 - abs(t * 2 - 1)), level * t))


class DeskVisualizer:
    """Drive the two standard ANSI boards in a calibrated or fallback layout."""

    def __init__(
        self,
        mode: str,
        spatial: str,
        points: Positions | None = None,
        *,
        numpad_vu: bool = True,
        sensitivity: int = 100,
    ) -> None:
        if mode not in MODES or spatial not in SPATIAL_MODES:
            raise ValueError("Unknown desk visualizer mode")
        if type(sensitivity) is not int or not 25 <= sensitivity <= 300:
            raise ValueError("Desk visualizer sensitivity must be 25–300")
        self.mode = mode
        self.spatial = spatial
        self.numpad_vu = numpad_vu
        self.sensitivity = sensitivity / 100
        self.points = _coordinate_map()
        if points:
            for board, defaults in self.points.items():
                detected = points.get(board, {})
                if detected.keys() >= defaults.keys():
                    self.points[board] = {usage: detected[usage] for usage in defaults}
        self.audio = DeskAudio()
        rows = {int(key["usage"]): float(key["y"]) for key in layout("g512") if 0x53 <= key["usage"] <= 0x63}
        bottom, top = max(rows.values()), min(rows.values())
        self._vu = {usage: (bottom - height) / (bottom - top) for usage, height in rows.items()}

    @lru_cache(maxsize=8)
    def _geometry(
        self, boards: tuple[str, ...], independent: bool
    ) -> tuple[dict[Zone, Point], dict[Zone, float], dict[Zone, tuple[tuple[Zone, float], ...]]]:
        all_points = {(board, usage): point for board in boards for usage, point in self.points[board].items()}
        groups = [{zone: point for zone, point in all_points.items() if zone[0] == board} for board in boards]
        smoothing_groups = groups if independent or self.spatial == "stereo-split" else [all_points]
        radial_groups = groups if independent else [all_points]
        radii = {}
        for points in radial_groups:
            if independent:
                radius_center = _center(points[zone] for zone in points if zone[1] in (0x0A, 0x0B))
            else:
                radius_center = _center(_center(self.points[board].values()) for board in boards)
            distances = {zone: math.dist(point, radius_center) for zone, point in points.items()}
            edge = max(distances.values(), default=1.0) or 1.0
            radii.update({zone: distance / edge for zone, distance in distances.items()})
        neighbors = {}
        for points in smoothing_groups:
            if len(points) <= 1:
                continue
            closest = sorted(
                min(math.dist(origin, other) for key, other in points.items() if key != zone)
                for zone, origin in points.items()
            )
            sigma = max(1e-6, closest[len(closest) // 2] * 1.15)
            for zone, origin in points.items():
                adjacent = [
                    (key, math.exp(-0.5 * (distance / sigma) ** 2))
                    for key, point in points.items()
                    if (distance := math.dist(origin, point)) <= sigma * 2.5
                ]
                total = sum(weight for _, weight in adjacent)
                neighbors[zone] = tuple((key, weight / total) for key, weight in adjacent)
        return all_points, radii, neighbors

    def _paint(self, boards: tuple[str, ...], audio: AudioFrame, elapsed: float, independent: bool) -> Colors:
        points, radii, neighbors = self._geometry(boards, independent)
        if self.spatial == "continuous-sweep" and not independent:
            ordered = sorted(points, key=lambda key: (*points[key], key))
            colors = {
                zone: _sweep_color(index, len(ordered), audio.spectra[0], self.sensitivity)
                for index, zone in enumerate(ordered)
            }
        else:
            stereo = len(audio.spectra) == 2
            channels = {board: 0 for board in boards}
            if stereo:
                channels = {
                    board: channel
                    for channel, board in enumerate(
                        sorted(boards, key=lambda board: _center(self.points[board].values())[0])
                    )
                }
            band_energies = [_bands(spectrum, self.sensitivity) for spectrum in audio.spectra]
            colors = {
                zone: _radial(
                    radii[zone],
                    band_energies[channels[zone[0]]],
                    0.4 + 0.6 * (0.5 + 0.5 * math.sin(elapsed * 22 + zone[1] * 2.399)),
                )
                for zone in points
            }
        result = {
            zone: bytes(
                round(value * 0.55 + 0.45 * sum(colors[key][channel] * weight for key, weight in neighbors[zone]))
                for channel, value in enumerate(rgb)
            )
            for zone, rgb in colors.items()
        }
        if self.numpad_vu and "g512" in boards and (independent or self.spatial == "desk-radial"):
            peak = min(1.0, max(audio.peak) * self.sensitivity)
            for usage, height in self._vu.items():
                result["g512", usage] = (
                    FLOOR
                    if peak <= 0.025 or peak < height * 0.91 + 0.025
                    else bytes.fromhex("ff2600" if height >= 0.9 else "ffc400" if height >= 0.6 else "26f540")
                )
        return result

    def _mouse(self, frames: dict[str, dict[int, bytes]], audio: AudioFrame) -> dict[int, bytes]:
        if audio.flash:
            return {0: WHITE, 1: WHITE}
        if self.spatial == "stereo-split":
            return {
                index: _combine_floor(_bands(spectrum, self.sensitivity))
                for index, spectrum in enumerate(audio.spectra)
            }
        lit_keys = sorted(
            (self.points[board][usage][0], rgb)
            for board, frame in frames.items()
            for usage, rgb in frame.items()
            if board != "g512" or usage not in self._vu
        )
        if not lit_keys:
            energy = _bands(audio.spectra[0], self.sensitivity)
            return {0: _radial(0.25, energy, 1.0), 1: _radial(0.65, energy, 1.0)}
        middle = (len(lit_keys) + 1) // 2
        return {
            index: max((rgb for _, rgb in group), key=sum, default=FLOOR)
            for index, group in enumerate((lit_keys[:middle], lit_keys[middle:]))
        }

    def frame(self, pcm: bytes, elapsed: float, boards: Iterable[str]) -> dict[str, dict[int, bytes]]:
        """Render each connected device, falling back to a standalone canvas when one remains."""
        connected = set(boards)
        mouse = self.mode == "dual-link" and "g502" in connected
        active = tuple(sorted(connected.intersection(BOARD_NAMES)))
        independent = self.mode == "individual" or len(active) < 2
        audio = self.audio.analyze(pcm, elapsed, (mouse or not independent) and self.spatial == "stereo-split")
        if not active:
            return {"g502": self._mouse({}, audio)} if mouse else {}
        colors = (
            {(board, usage): WHITE for board in active for usage in self.points[board]}
            if audio.flash
            else self._paint(active, audio, elapsed, independent)
        )
        frames = {board: {usage: colors[board, usage] for usage in self.points[board]} for board in active}
        if mouse:
            frames["g502"] = self._mouse(frames, audio)
        return frames
