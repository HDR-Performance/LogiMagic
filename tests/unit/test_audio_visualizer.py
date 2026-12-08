"""Verify playback visualization from deterministic mono PCM."""

import math
import struct
import unittest
from unittest.mock import Mock

from logimagic_core.audio_visualizer import AudioAnimation, normalize_audio
from logimagic_core.hal.playback_audio import SAMPLE_RATE

KEYS = [{"usage": key, "x": x, "y": 0, "w": 1, "h": 1} for key, x in enumerate((0, 4, 8), start=4)]
DARK = dict.fromkeys((4, 5, 6), bytes(3))


class AudioVisualizerTest(unittest.TestCase):
    def test_normalization_validates_custom_palettes_and_brightness(self) -> None:
        self.assertEqual(
            normalize_audio({"palette": ["#FF3300"], "brightness": 60}),
            {
                "effect": "audio",
                "style": "spectrum",
                "palette": ["ff3300"],
                "brightness": 60,
            },
        )
        for params in (
            {"style": "unknown"},
            {"palette": []},
            {"palette": ["ffffff"] * 4},
            {"palette": [42]},
            {"brightness": 0},
            {"brightness": 101},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                normalize_audio(params)

    def test_mono_gain_and_stale_samples(self) -> None:
        read = Mock(side_effect=[b"", struct.pack("<h", 32767) * 1024, b"", b"", bytes(2048)])
        effect = AudioAnimation(normalize_audio({"style": "mono", "palette": ["fe8042"], "brightness": 50}), KEYS, read)
        self.assertEqual(effect.frame(0), DARK)
        lit = dict.fromkeys(DARK, bytes.fromhex("7f4021"))
        self.assertEqual(effect.frame(0.02), lit)
        self.assertEqual(effect.frame(0.10), lit)
        self.assertEqual(effect.frame(0.18), DARK)
        self.assertEqual(effect.frame(0.20), DARK)

    def test_spectrum_bands_light_the_matching_keyboard_zone(self) -> None:
        for expected, frequency in enumerate((145, 930, 5000), start=4):
            with self.subTest(frequency=frequency):
                samples = [
                    round(8192 * math.sin(sample * 2 * math.pi * frequency / SAMPLE_RATE)) for sample in range(1024)
                ]
                block = struct.pack("<1024h", *samples)
                effect = AudioAnimation(
                    normalize_audio({"palette": ["ffffff"]}), KEYS, lambda: block, extra=tuple(DARK)
                )
                frame = effect.frame(0)
                self.assertGreater(frame[expected][0], 180)
                self.assertLess(max(value[0] for key, value in frame.items() if key != expected), 45)

    def test_headroom_and_thermal_use_the_custom_palette(self) -> None:
        palette = ["ff0000", "00ff00", "0000ff"]
        for style, amplitudes in (("headroom", (2048, 20000, 32767)), ("thermal", (512, 3072, 16384))):
            for expected, amplitude in enumerate(amplitudes):
                with self.subTest(style=style, amplitude=amplitude):
                    block = struct.pack("<h", amplitude) * 1024
                    effect = AudioAnimation(normalize_audio({"style": style, "palette": palette}), KEYS, lambda: block)
                    pixel = effect.frame(0)[4]
                    self.assertGreater(pixel[expected], 0)
                    self.assertEqual(sum(bool(channel) for channel in pixel), 1)

    def test_silence_shows_base_when_enabled(self) -> None:
        spec = normalize_audio({"style": "mono", "base_color": "#204080", "brightness": 50})
        effect = AudioAnimation(spec, KEYS, lambda: bytes(2048))
        self.assertEqual(effect.frame(0), dict.fromkeys(DARK, bytes.fromhex("102040")))

    def test_mouse_spectrum_shows_midrange_on_both_zones(self) -> None:
        samples = [round(8192 * math.sin(sample * 2 * math.pi * 719 / SAMPLE_RATE)) for sample in range(1024)]
        block = struct.pack("<1024h", *samples)
        effect = AudioAnimation(normalize_audio({}), [KEYS[0], KEYS[2]], lambda: block, two_zones=True)
        frame = effect.frame(0)
        self.assertEqual(frame[4], frame[6])
        self.assertGreater(frame[4][1], 150)

    def test_spacebar_wave_starts_low_and_rotates_toward_the_right(self) -> None:
        from logimagic_core.audio_direction import spacebar_path

        keys = [{"usage": usage, "x": x, "y": y, "w": 1, "h": 1} for usage, x, y in ((44, 4, 5), (4, 4, 1), (5, 8, 5))]
        up, right = spacebar_path(keys, 0), spacebar_path(keys, 90)
        self.assertEqual(up[44], 0)
        self.assertEqual(right[44], 0)
        self.assertGreater(up[4], up[5])
        self.assertGreater(right[5], right[4])

        block = struct.pack("<h", 3000) * 1024
        animation = AudioAnimation(normalize_audio({"style": "mono", "angle": 0}), keys, lambda: block)
        first = animation.frame(0)
        self.assertGreater(max(first[44]), 0)
        self.assertEqual(first[4], bytes(3))
        animation.read_pcm = lambda: struct.pack("<h", 24000) * 1024
        self.assertGreater(max(animation.frame(0.15)[4]), 0)

    def test_invalid_angles_fail_validation(self) -> None:
        for angle in (-1, 360, 12.5, True):
            with self.subTest(angle=angle), self.assertRaisesRegex(ValueError, "Angle"):
                normalize_audio({"angle": angle})

    def test_spectrum_input_gain_changes_reactivity_without_changing_base(self) -> None:
        samples = [round(1000 * math.sin(sample * 2 * math.pi * 145 / SAMPLE_RATE)) for sample in range(1024)]
        block = struct.pack("<1024h", *samples)
        params = {"palette": ["ff0000"], "brightness": 40, "base_color": "000020"}
        low = AudioAnimation(normalize_audio({**params, "sensitivity": 25}), KEYS, lambda: block)
        high = AudioAnimation(normalize_audio({**params, "sensitivity": 300}), KEYS, lambda: block)
        self.assertGreater(high.frame(0)[4][0], low.frame(0)[4][0] * 5)
        self.assertEqual(high.frame(0.2), high.frame(0.3))
        low.read_pcm = high.read_pcm = lambda: bytes(2048)
        self.assertEqual(low.frame(1), high.frame(1))
        for invalid in (24, 301, True, 2.5):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "sensitivity"):
                normalize_audio({"sensitivity": invalid})
