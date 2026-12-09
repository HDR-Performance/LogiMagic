"""Exercise desk mapping, stereo routing, and deterministic synthetic audio."""

import math
import struct
import unittest

from logimagic_core.desk_dsp import HIGH_WINDOW, LOW_WINDOW, SAMPLE_RATE, DeskAudio
from logimagic_core.desk_visualizer import FLOOR, WHITE, DeskVisualizer


def _signal(
    hz: float,
    left: float = 0.3,
    right: float = 0.3,
    count: int = LOW_WINDOW,
) -> bytes:
    data = bytearray()
    for index in range(count):
        wave = math.sin(2 * math.pi * hz * index / SAMPLE_RATE) * 32767
        data.extend(struct.pack("<hh", round(wave * left), round(wave * right)))
    return bytes(data)


class DeskVisualizerTest(unittest.TestCase):
    def test_connected_board_set_changes_keep_191_ansi_zones(self) -> None:
        visualizer = DeskVisualizer("dual-link", "desk-radial")
        linked = visualizer.frame(b"", 0, ["g512", "g515", "g502"])
        self.assertEqual({board: len(frame) for board, frame in linked.items()}, {"g512": 104, "g515": 87, "g502": 2})
        self.assertEqual({pixel for frame in linked.values() for pixel in frame.values()}, {FLOOR})
        self.assertEqual(set(visualizer.frame(b"", 0.1, ["g515"])), {"g515"})
        self.assertEqual(visualizer.frame(b"", 0.2, []), {})

    def test_individual_radial_bloom_centers_on_home_row(self) -> None:
        pcm = _signal(48)
        individual = DeskVisualizer("individual", "continuous-sweep", numpad_vu=False)
        frames = individual.frame(pcm, 1, ["g515", "g512"])
        for frame in frames.values():
            self.assertGreater(frame[0x0A][0], frame[0x29][0] + 15)
            self.assertGreater(frame[0x0B][0], frame[0x29][0] + 15)

    def test_linked_radial_origin_is_between_boards(self) -> None:
        linked = DeskVisualizer("dual-link", "desk-radial", numpad_vu=False)
        frames = linked.frame(_signal(48), 1, ["g515", "g512"])
        for board, frame in frames.items():
            bright_key = max(frame, key=lambda key: frame[key][0])
            near_x = linked.points[board][bright_key][0]
            home_x = linked.points[board][0x0A][0]
            if board == "g515":
                self.assertGreater(near_x, home_x)
            else:
                self.assertLess(near_x, home_x)

    def test_stereo_split_uses_camera_order_and_standalone_fallback(self) -> None:
        visualizer = DeskVisualizer("dual-link", "stereo-split")
        pcm = _signal(60, left=0.6, right=0)
        frames = visualizer.frame(pcm, 0.5, ["g515", "g512", "g502"])
        self.assertEqual(frames["g502"][1], FLOOR)
        self.assertGreater(frames["g502"][0][0], FLOOR[0])
        self.assertEqual(set(frames["g512"].values()), {FLOOR})
        self.assertGreater(max(color[0] for color in frames["g515"].values()), 70)
        # Swap the physical x coordinates to make the full-size board leftmost.
        swapped = {
            board: {key: (1 - x, y) for key, (x, y) in points.items()} for board, points in visualizer.points.items()
        }
        physical = DeskVisualizer("dual-link", "stereo-split", swapped)
        frames = physical.frame(pcm, 1, ["g515", "g512"])
        self.assertEqual(set(frames["g515"].values()), {FLOOR})
        standalone = physical.frame(pcm, 2, ["g515"])["g515"]
        self.assertGreater(max(color[0] for color in standalone.values()), 30)

    def test_sweep_moves_from_left_for_bass_to_right_for_treble(self) -> None:
        visualizer = DeskVisualizer("dual-link", "continuous-sweep")
        lows = visualizer.frame(_signal(44), 0, ["g515", "g512"])
        highs = visualizer.frame(_signal(14000, 0.08, 0.08), 1, ["g515", "g512"])
        self.assertEqual(set(lows["g512"].values()), {FLOOR})
        self.assertEqual(set(highs["g515"].values()), {FLOOR})
        self.assertGreater(max(value[0] for value in lows["g515"].values()), 25)
        self.assertGreater(max(value[2] for value in highs["g512"].values()), 45)

    def test_numpad_peak_meter_fills_bottom_to_top(self) -> None:
        visualizer = DeskVisualizer("individual", "desk-radial")
        medium = visualizer.frame(_signal(440, 0.5, 0.5), 0, ["g512"])["g512"]
        loud = visualizer.frame(_signal(440, 0.8, 0.8), 1, ["g512"])["g512"]
        self.assertEqual(medium[0x62], bytes.fromhex("26f540"))
        self.assertEqual(medium[0x53], FLOOR)
        self.assertEqual(loud[0x5F], bytes.fromhex("ffc400"))
        red = DeskVisualizer("individual", "desk-radial", sensitivity=130)
        peak = red.frame(_signal(440, 0.8, 0.8), 0, ["g512"])["g512"]
        self.assertEqual(peak[0x53], bytes.fromhex("ff2600"))

    def test_white_flash_expires_after_65ms_without_new_samples(self) -> None:
        visualizer = DeskVisualizer("individual", "desk-radial")
        frame = visualizer.frame(_signal(440, 0.99, 0.99), 1, ["g515"])
        self.assertEqual(set(frame["g515"].values()), {WHITE})
        self.assertEqual(set(visualizer.frame(b"", 1.064, ["g515"])["g515"].values()), {WHITE})
        self.assertNotEqual(set(visualizer.frame(b"", 1.066, ["g515"])["g515"].values()), {WHITE})

    def test_dsp_keeps_distinct_windows_and_applies_tilt(self) -> None:
        dsp = DeskAudio()
        bass = dsp.analyze(_signal(47, 0.1, 0.1), 0, False).spectra[0]
        treble = dsp.analyze(_signal(880, 0.1, 0.1), 1, False).spectra[0]
        self.assertEqual(len(bass.bass), LOW_WINDOW // 2 + 1)
        self.assertEqual(len(treble.rest), HIGH_WINDOW // 2 + 1)
        self.assertGreater(bass.energy(35, 60), bass.energy(80, 130) * 6)
        self.assertGreater(treble.energy(850, 920), bass.energy(35, 60) * 2)

    def test_paired_fft_keeps_antiphase_audio_in_the_shared_canvas(self) -> None:
        dsp = DeskAudio()
        mono = dsp.analyze(_signal(62, left=0.4, right=-0.4), 0, False)
        stereo = dsp.analyze(b"", 0.016, True)
        self.assertGreater(mono.spectra[0].energy(20, 80), 0.1)
        self.assertAlmostEqual(stereo.spectra[0].energy(20, 80), stereo.spectra[1].energy(20, 80))
        self.assertAlmostEqual(mono.spectra[0].energy(20, 80), stereo.spectra[0].energy(20, 80))

    def test_mouse_can_follow_without_keyboards_and_is_excluded_in_individual(self) -> None:
        linked = DeskVisualizer("dual-link", "desk-radial")
        frames = linked.frame(_signal(48), 0, ["g502"])
        self.assertEqual(set(frames["g502"]), {0, 1})
        self.assertNotEqual(frames["g502"][0], FLOOR)
        individual = DeskVisualizer("individual", "desk-radial")
        self.assertEqual(individual.frame(_signal(48), 0, ["g502"]), {})


if __name__ == "__main__":
    unittest.main()
