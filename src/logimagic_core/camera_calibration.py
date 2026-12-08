"""Discover key coordinates and match keyboard LED response with optional OpenCV."""

import math
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from importlib import import_module
from typing import Any, Iterator

from .calibration_profile import (
    CalibrationProfile,
    GammaLUT,
    Point,
    RGBGain,
    inverse_luminance_curve,
    normalize_positions,
)

ApplyFrames = Callable[[dict[str, dict[int, bytes]]], None]
_LED_OFF = b"\x00\x00\x00"
_LED_WHITE = b"\xff\xff\xff"
_LEVELS = (0, 32, 64, 128, 192, 255)


@contextmanager
def _camera(source: int | str) -> Iterator[tuple[Any, Any, Callable[[], Any]]]:
    try:
        cv2 = import_module("cv2")
        np = import_module("numpy")
    except ImportError as error:
        raise RuntimeError("Camera calibration requires the optional calibration dependencies") from error

    if isinstance(source, str) and source.isdecimal():
        source = int(source)
    camera = cv2.VideoCapture(source, cv2.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise RuntimeError(f"Cannot open calibration camera {source!r}")
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        def capture() -> Any:
            frames = []
            for _ in range(4):
                if not camera.grab():
                    raise RuntimeError("Calibration camera stopped streaming")
                ok, frame = camera.retrieve()
                if ok:
                    frames.append(frame)
            if len(frames) < 3:
                raise RuntimeError("Calibration camera returned too few valid frames")
            a, b, c = frames[-3:]
            return cv2.max(cv2.min(a, b), cv2.min(cv2.max(a, b), c))

        yield cv2, np, capture
    finally:
        camera.release()


def bright_centroid(cv2: Any, np: Any, dark: Any, lit: Any) -> Point:
    """Find a key's luminance-weighted centroid in an ambient-subtracted image."""
    positive = cv2.subtract(lit, dark)
    luminance = cv2.cvtColor(positive, cv2.COLOR_BGR2GRAY)
    filtered = cv2.GaussianBlur(luminance, (3, 3), 0)
    peak = int(filtered.max())
    if peak < 10:
        raise ValueError("No visibly illuminated key")
    cutoff = max(6, round(peak * 0.35))
    binary = (filtered >= cutoff).astype(np.uint8)
    count, labels, stats, centers = cv2.connectedComponentsWithStats(binary, connectivity=8)
    components = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= 3]
    if not components:
        raise ValueError("Illumination was too small to identify a key")
    totals = {i: float(filtered[labels == i].sum()) for i in components}
    best = max(totals, key=totals.__getitem__)
    radius = max(5.0, min(filtered.shape[:2]) * 0.022)
    nearby = [i for i in components if math.dist(centers[i], centers[best]) <= radius]
    if any(i not in nearby and totals[i] > totals[best] * 0.75 for i in components):
        raise ValueError("Several bright areas changed; keep the camera and desk still")
    yy, xx = np.nonzero(np.isin(labels, nearby))
    weights = filtered[yy, xx]
    return float(np.average(xx, weights=weights)), float(np.average(yy, weights=weights))


def _sample_leds(np: Any, positive: Any, points: Mapping[int, Point], channel: int) -> float:
    height, width = positive.shape[:2]
    values = []
    for x, y in points.values():
        px, py = round(x), round(y)
        window = positive[max(0, py - 3) : min(height, py + 4), max(0, px - 3) : min(width, px + 4), 2 - channel]
        values.append(float(np.percentile(window, 85)))
    return float(np.median(values))


def _match_boards(
    cv2: Any,
    np: Any,
    capture: Callable[[], Any],
    apply: ApplyFrames,
    dark_frames: dict[str, dict[int, bytes]],
    detected: dict[str, dict[int, Point]],
) -> tuple[dict[str, RGBGain], dict[str, GammaLUT]]:
    measured: dict[str, RGBGain] = {}
    curves: dict[str, GammaLUT] = {}
    for board, points in detected.items():
        apply(dark_frames)
        ambient = capture()
        whites: list[list[float]] = [[] for _ in range(3)]
        primaries: list[list[float]] = [[] for _ in range(3)]
        for level in _LEVELS[1:]:
            for channel in (0, 1, 2, None):
                rgb = bytes(level if channel in (i, None) else 0 for i in range(3))
                apply({**dark_frames, board: dict.fromkeys(points, rgb)})
                positive = cv2.subtract(capture(), ambient)
                if channel is None:
                    for i in range(3):
                        whites[i].append(_sample_leds(np, positive, points, i))
                else:
                    primaries[channel].append(_sample_leds(np, positive, points, channel))
        luts = []
        strengths = []
        for primary, white in zip(primaries, whites):
            luts.append(inverse_luminance_curve(_LEVELS, [0.0, *primary]))
            # White includes cross-channel spill; use it to temper single-LED measurements.
            strengths.append(math.sqrt(max(primary) * max(white)))
        measured[board] = strengths[0], strengths[1], strengths[2]
        curves[board] = luts[0], luts[1], luts[2]
    common = tuple(min(values[i] for values in measured.values()) for i in range(3))
    if any(value < 2 for value in common):
        raise ValueError("Calibration white response is too weak")
    gains = {board: (common[0] / rgb[0], common[1] / rgb[1], common[2] / rgb[2]) for board, rgb in measured.items()}
    return gains, curves


def calibrate(
    camera: int | str,
    layouts: Mapping[str, Sequence[int]],
    set_frames: ApplyFrames,
    *,
    settle: float = 0.1,
) -> CalibrationProfile:
    """Measure one or both visible keyboards, leaving restoration to the caller."""
    if not layouts or not set(layouts) <= {"g512", "g515"} or any(not keys for keys in layouts.values()):
        raise ValueError("Calibration needs at least one supported keyboard with addressable keys")
    if not math.isfinite(settle) or not 0 <= settle <= 3:
        raise ValueError("Calibration settle time must be between zero and three seconds")
    dark_frames = {board: dict.fromkeys(keys, _LED_OFF) for board, keys in layouts.items()}
    detected: dict[str, dict[int, Point]] = {}

    def apply(frames: dict[str, dict[int, bytes]]) -> None:
        set_frames(frames)
        time.sleep(settle)

    with _camera(camera) as (cv2, np, capture):
        for board, keys in layouts.items():
            positions: dict[int, Point] = {}
            for index, key in enumerate(keys):
                if index % 8 == 0:
                    apply(dark_frames)
                    ambient = capture()
                apply({**dark_frames, board: {**dark_frames[board], key: _LED_WHITE}})
                try:
                    point = bright_centroid(cv2, np, ambient, capture())
                except ValueError as error:
                    raise ValueError(f"{board} key {key:#04x}: {error}") from error
                if any(
                    math.dist(point, other) < 2.0
                    for locations in (positions, *detected.values())
                    for other in locations.values()
                ):
                    raise ValueError(
                        f"{board} key {key:#04x}: duplicate centroid; check that both keyboards are visible"
                    )
                positions[key] = point
            detected[board] = positions
        gains, luts = _match_boards(cv2, np, capture, apply, dark_frames, detected)
    return CalibrationProfile(normalize_positions(detected), gains, luts)
