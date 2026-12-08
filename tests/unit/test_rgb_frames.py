"""Replay optimized 8081 staging plans as exact per-zone color maps."""

import unittest

from logimagic_core.protocol.rgb_frames import animation_packets


def replay(packets: list[tuple[int, bytes]]) -> dict[int, bytes]:
    zones: dict[int, bytes] = {}
    for function, payload in packets:
        if function == 2:
            for index in range(5):
                start = 1 + index * 3
                zones[payload[0] + index] = payload[start : start + 3]
        else:
            for offset in range(0, len(payload), 5):
                start, end = payload[offset : offset + 2]
                zones.update(dict.fromkeys(range(start, end + 1), payload[offset + 2 : offset + 5]))
    return zones


class RgbFrameTest(unittest.TestCase):
    def test_five_consecutive_zones_match_wire_fixture(self) -> None:
        zones = {i: bytes([i, i + 1, i + 2]) for i in range(1, 6)}
        self.assertEqual(
            animation_packets(zones),
            [(2, bytes.fromhex("01 01 02 03 02 03 04 03 04 05 04 05 06 05 06 07"))],
        )

    def test_fragmented_wave_with_holes_does_not_paint_unlisted_keys(self) -> None:
        zones = {i: bytes([i, 0, 255 - i]) for i in range(1, 28) if i not in (6, 14)}
        packets = animation_packets(zones)
        self.assertLess(len(packets), len(animation_packets(zones, consecutive=False)))
        self.assertEqual(replay(packets), zones)

    def test_starlight_common_background_and_overlays(self) -> None:
        zones = {i: b"\x10\x10\x40" if i % 4 else b"\xff\x80\x00" for i in range(1, 32)}
        packets = animation_packets(zones, consecutive=False)
        self.assertLess(len(packets), 6)
        self.assertEqual(replay(packets), zones)


class G512FrameTest(unittest.TestCase):
    def test_8080_fill_stages_sparse_overrides_before_committing(self) -> None:
        from unittest.mock import Mock, call

        from logimagic_core import lighting

        dev = Mock()
        dev.feature_index.side_effect = {lighting.COLOR_LED_EFFECTS: 13, lighting.PER_KEY_LIGHTING: 12}.get
        light = lighting.Lighting(dev)
        frame = dict.fromkeys(range(4, 50), b"\x10\x10\x40")
        frame[9] = b"\xff\x80\x00"
        light.write_animation_frame_8080(frame)

        update = bytes.fromhex("00 01 00 01 09 ff 80 00").ljust(17, b"\0")
        self.assertEqual(
            dev.request.call_args_list,
            [
                call(12, 4, bytes.fromhex("00 01 10 10 40")),
                call(12, 3, update),
                call(12, 5),
            ],
        )

    def test_8080_busy_commit_does_not_restage_the_frame(self) -> None:
        from unittest.mock import Mock, call, patch

        from logimagic_core import lighting
        from logimagic_core.hal.hidpp import HidppBusy

        dev = Mock()
        dev.feature_index.side_effect = {lighting.COLOR_LED_EFFECTS: 13, lighting.PER_KEY_LIGHTING: 12}.get
        light = lighting.Lighting(dev)
        dev.request.side_effect = [None, HidppBusy("commit busy"), None]
        with patch("logimagic_core.protocol.lighting.time.sleep") as sleep:
            light.write_animation_frame_8080({4: bytes.fromhex("ff0000")})
        self.assertEqual(dev.request.call_args_list[-2:], [call(12, 5)] * 2)
        self.assertEqual(dev.request.call_count, 3)
        sleep.assert_called_once_with(0.025)
