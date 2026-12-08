"""Verify G515 keyboard reports and multicolor ripple rendering."""

import unittest

from logimagic_core.hal.g515_keys import pressed_usages
from logimagic_core.ripple import RippleAnimation


class RippleTest(unittest.TestCase):
    def test_keyboard_bitmap_decodes_modifier_and_letter(self) -> None:
        report = bytes([1, 2, 1, 8]) + bytes(12)
        self.assertEqual(pressed_usages(report), {0xE1, 4, 15})
        self.assertIsNone(pressed_usages(b"\x03" + bytes(15)))

    def test_palette_rotates_and_ripples_move_outward(self) -> None:
        presses = [[4], [], [4], [4], [4]]
        keys = [{"usage": key, "x": x, "y": 0, "w": 1, "h": 1} for key, x in ((4, 0), (5, 4))]
        red, green, blue = (bytes.fromhex(c) for c in ("ff0000", "00ff00", "0000ff"))
        ripple = RippleAnimation(keys, [red, green, blue], lambda: presses.pop(0))
        self.assertEqual(ripple.frame(0)[4], red)
        self.assertGreater(ripple.frame(4 / 18)[5][0], 150)
        self.assertEqual(ripple.frame(2)[4], green)
        self.assertEqual(ripple.frame(4)[4], blue)
        self.assertEqual(ripple.frame(6)[4], red)

    def test_base_is_visible_between_waves(self) -> None:
        key = {"usage": 4, "x": 0, "y": 0, "w": 1, "h": 1}
        presses = iter([[], [4], []])
        red = bytes.fromhex("ff0000")
        base = bytes.fromhex("203060")
        ripple = RippleAnimation([key], [red], lambda: next(presses), base)
        self.assertEqual(ripple.frame(0)[4], base)
        self.assertEqual(ripple.frame(0.5)[4], red)
        self.assertEqual(ripple.frame(2)[4], base)
