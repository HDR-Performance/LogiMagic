"""Validated camera calibration profiles and per-board LED correction."""

import json
import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

Point = tuple[float, float]
Positions = dict[str, dict[int, Point]]
RGBGain = tuple[float, float, float]
GammaLUT = tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]
_BOARDS = {"g512", "g515"}


@dataclass(frozen=True)
class CalibrationProfile:
    """Normalized desk coordinates and per-channel device drive correction."""

    positions: Positions
    rgb_gain: dict[str, RGBGain]
    gamma_lut: dict[str, GammaLUT]

    def correct(self, board: str, rgb: bytes) -> bytes:
        """Apply color matching and gamma compensation for a board, when available."""
        gains, lut = self.rgb_gain.get(board), self.gamma_lut.get(board)
        if gains is None or lut is None:
            return rgb
        return bytes(lut[i][round(channel * gains[i])] for i, channel in enumerate(rgb))


def normalize_positions(positions: Mapping[str, Mapping[int, Point]]) -> Positions:
    """Normalize both boards to the same desk bounds while preserving aspect ratio."""
    points = [point for board in positions.values() for point in board.values()]
    if not points or any(not math.isfinite(axis) for point in points for axis in point):
        raise ValueError("Calibration requires finite keyboard coordinates")
    low_x, high_x = min(p[0] for p in points), max(p[0] for p in points)
    low_y, high_y = min(p[1] for p in points), max(p[1] for p in points)
    dx, dy = high_x - low_x, high_y - low_y
    scale = max(dx, dy)
    if scale <= 0:
        raise ValueError("Calibration points must cover distinct desk locations")
    offset_x, offset_y = (1 - dx / scale) / 2, (1 - dy / scale) / 2
    return {
        board: {
            key: ((x - low_x) / scale + offset_x, (y - low_y) / scale + offset_y) for key, (x, y) in locations.items()
        }
        for board, locations in positions.items()
    }


def inverse_luminance_curve(levels: Sequence[int], readings: Sequence[float]) -> tuple[int, ...]:
    """Build the monotonic inverse camera-response LUT from ordered test steps."""
    if (
        len(levels) != len(readings)
        or len(levels) < 2
        or levels[0] != 0
        or levels[-1] != 255
        or any(a >= b for a, b in zip(levels, levels[1:]))
        or any(not math.isfinite(value) or value < 0 for value in readings)
    ):
        raise ValueError("Invalid camera luminance curve")
    maxima = [min(value, 255.0) for value in readings]
    for i in range(1, len(maxima)):
        maxima[i] = max(maxima[i], maxima[i - 1])
    if maxima[-1] - maxima[0] < 2.0:
        raise ValueError("Calibration color response is too weak")
    measured = [(x - maxima[0]) / (maxima[-1] - maxima[0]) for x in maxima]
    lut = [0]
    index = 1
    for wanted in range(1, 256):
        target = wanted / 255
        while measured[index] < target:
            index += 1
        fraction = (target - measured[index - 1]) / (measured[index] - measured[index - 1])
        lut.append(round(levels[index - 1] + fraction * (levels[index] - levels[index - 1])))
    return tuple(lut)


def save_profile(path: Path, profile: CalibrationProfile) -> None:
    """Atomically save a profile containing geometry and color values only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "version": 1,
        "positions": profile.positions,
        "rgb_gain": profile.rgb_gain,
        "gamma_lut": profile.gamma_lut,
    }
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(document, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def load_profile(path: Path) -> CalibrationProfile:
    """Load and validate a previously recorded set of positions and corrections."""
    with path.open(encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ValueError("Unsupported calibration profile version")
    positions: Positions = {}
    gains: dict[str, RGBGain] = {}
    luts: dict[str, GammaLUT] = {}
    try:
        if not document["positions"] or not set(document["positions"]) <= _BOARDS:
            raise ValueError("Unknown or missing calibration boards")
        for board, entries in document["positions"].items():
            locations = {int(key): (float(x), float(y)) for key, (x, y) in entries.items()}
            if not locations or any(
                not 1 <= key <= 255 or not 0 <= x <= 1 or not 0 <= y <= 1 for key, (x, y) in locations.items()
            ):
                raise ValueError("Invalid calibrated key positions")
            red, green, blue = document["rgb_gain"][board]
            gain = float(red), float(green), float(blue)
            if any(not 0 < value <= 1 for value in gain):
                raise ValueError("Invalid calibration RGB gain")
            r_lut, g_lut, b_lut = document["gamma_lut"][board]
            lut = tuple(r_lut), tuple(g_lut), tuple(b_lut)
            if any(
                len(channel) != 256
                or channel[0] != 0
                or any(type(value) is not int or not 0 <= value <= 255 for value in channel)
                or any(a > b for a, b in zip(channel, channel[1:]))
                for channel in lut
            ):
                raise ValueError("Invalid calibration LUT values")
            positions[board], gains[board], luts[board] = locations, gain, lut
    except (AttributeError, KeyError, TypeError, OverflowError) as error:
        raise ValueError("Malformed calibration profile") from error
    return CalibrationProfile(positions, gains, luts)
