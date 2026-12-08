"""Exercise calibrated geometry, color compensation and optional frame processing."""

import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from logimagic_core import layouts
from logimagic_core.calibration_profile import (
    CalibrationProfile,
    inverse_luminance_curve,
    load_profile,
    normalize_positions,
    save_profile,
)
from logimagic_core.camera_calibration import bright_centroid, calibrate

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None


class CalibrationProfileTest(unittest.TestCase):
    def test_normalization_uses_one_coordinate_space_and_preserves_aspect_ratio(self) -> None:
        positions = normalize_positions({"g515": {4: (0, 10), 5: (100, 35)}, "g512": {4: (200, 60)}})
        self.assertEqual(positions["g515"][4], (0, 0.375))
        self.assertEqual(positions["g515"][5], (0.5, 0.5))
        self.assertEqual(positions["g512"][4], (1, 0.625))

    def test_inverse_curve_profile_round_trip_and_rgb_matching(self) -> None:
        identity = tuple(range(256))
        corrected = inverse_luminance_curve([0, 128, 255], [0.0, 25.0, 100.0])
        self.assertGreater(corrected[64], 120)
        self.assertEqual(corrected[-1], 255)
        profile = CalibrationProfile(
            {"g512": {4: (0.25, 0.5)}},
            {"g512": (0.5, 1.0, 0.25)},
            {"g512": (identity, corrected, identity)},
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calibration_map.json"
            save_profile(path, profile)
            loaded = load_profile(path)
            self.assertEqual(loaded, profile)
            self.assertEqual(loaded.correct("g512", bytes((100, 64, 40))), bytes((50, corrected[64], 10)))
            self.assertEqual(loaded.correct("g515", b"abc"), b"abc")
            document = json.loads(path.read_text())
            document["rgb_gain"]["g512"] = [-1, 1, 1]
            path.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError, "gain"):
                load_profile(path)


@unittest.skipIf(cv2 is None, "Install the optional calibration dependencies for synthetic camera coverage")
class CameraCalibrationTest(unittest.TestCase):
    def test_subtraction_removes_ambient_glow_and_ignores_a_noise_pixel(self) -> None:
        ambient = np.full((80, 120, 3), 15, dtype=np.uint8)
        cv2.rectangle(ambient, (0, 0), (20, 25), (228, 214, 205), -1)
        lit = ambient.copy()
        cv2.circle(lit, (62, 40), 5, (240, 240, 240), -1)
        lit[5, 70] = 240
        x, y = bright_centroid(cv2, np, ambient, lit)
        self.assertAlmostEqual(x, 62, places=1)
        self.assertAlmostEqual(y, 40, places=1)

    def test_sequential_patterns_calibrate_geometry_and_match_brightness(self) -> None:
        points = {
            board: {
                key["usage"]: (20 + round(key["x"] * 13) + offset, 20 + round(key["y"] * 13))
                for key in layouts.layout(board)
            }
            for board, offset in (("g515", 0), ("g512", 265))
        }
        state = {}
        observations = []

        def send(frames):
            observations.append(frames)
            state.clear()
            state.update(frames)

        def capture():
            image = np.full((110, 570, 3), 12, dtype=np.uint8)
            for board, keys in state.items():
                brightness = 0.9 if board == "g515" else 0.6
                for key, rgb in keys.items():
                    camera_bgr = tuple(12 + round(brightness * 255 * (channel / 255) ** 1.5) for channel in rgb[::-1])
                    if any(rgb):
                        cv2.circle(image, points[board][key], 5, camera_bgr, -1)
            return image

        @contextmanager
        def camera(_source):
            yield cv2, np, capture

        with patch("logimagic_core.camera_calibration._camera", camera):
            profile = calibrate(0, {board: tuple(keys) for board, keys in points.items()}, send, settle=0)
        self.assertTrue(all(rgb == bytes(3) for keys in observations[0].values() for rgb in keys.values()))
        self.assertEqual({board: len(keys) for board, keys in profile.positions.items()}, {"g515": 87, "g512": 104})
        for board, keys in normalize_positions(points).items():
            for usage, (x, y) in keys.items():
                actual_x, actual_y = profile.positions[board][usage]
                self.assertAlmostEqual(actual_x, x, delta=0.003)
                self.assertAlmostEqual(actual_y, y, delta=0.003)
        self.assertGreater(profile.gamma_lut["g512"][0][128], 145)
        self.assertEqual(profile.rgb_gain["g512"], (1.0, 1.0, 1.0))
        self.assertAlmostEqual(profile.rgb_gain["g515"][0], 2 / 3, places=2)
