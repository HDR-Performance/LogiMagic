"""G502 assignment storage and button dispatch, without devices or /dev/uinput.

Run from the checkout: python3 -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from logimagic_core import service  # noqa: E402

CTRL, SHIFT, T, C = 29, 42, 20, 46


class FakeOutput:
    """Records what would be sent instead of opening /dev/uinput."""

    def __init__(self):
        self.sent = []

    def emit(self, code, value):
        self.sent.append((code, value))

    def emit_rel(self, code, value, name=""):
        self.sent.append(("rel", code, value))


class AssignmentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "XDG_RUNTIME_DIR")}
        os.environ["XDG_CONFIG_HOME"] = self.tmp.name
        os.environ["XDG_RUNTIME_DIR"] = self.tmp.name
        self.config = os.path.join(self.tmp.name, "logimagic")
        os.makedirs(self.config)
        with open(os.path.join(self.config, "bindings.json"), "w") as f:
            json.dump({"g502": {"G8": "Example", "G9": {"system": "dpi_up"}}}, f)  # an older file
        with open(os.path.join(self.config, "macros.json"), "w") as f:
            json.dump({"macros": [{"name": "Example", "mode": "once", "steps": [{"tap": 30}]}]}, f)
        self.svc = service.Service()
        self.out = FakeOutput()
        self.svc.output = self.out
        self.dpi = []
        self.svc._apply_dpi = lambda: self.dpi.append((self.svc.dpi_index, self.svc.dpi_shifted))

    def tearDown(self):
        for key, value in self.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def press(self, button, down=True):
        self.svc._handle_button(button, down)

    def file(self):
        with open(os.path.join(self.config, "bindings.json")) as f:
            return json.load(f)

    def test_old_file_still_reads(self):
        a = self.svc.assignments()
        self.assertEqual(a["G8"]["macro"], "Example")
        self.assertEqual(a["G9"]["label"], "DPI up")
        self.assertTrue(all(v["unassigned"] for v in self.svc.assignments("gshift").values()))

    def test_command_and_keys_are_held(self):
        self.svc.assign({"button": "G4", "command": "copy"}, "test")
        self.svc.assign({"button": "G5", "keys": [CTRL, SHIFT, T]}, "test")
        self.assertEqual(self.svc.assignments()["G5"]["label"], "Ctrl+Shift+T")
        self.svc._prepare_layers()
        self.press(4)
        self.assertEqual(self.out.sent, [(CTRL, 1), (C, 1)])
        self.press(4, False)
        self.press(5)
        self.press(5, False)
        self.assertEqual(self.out.sent[2:], [(C, 0), (CTRL, 0), (CTRL, 1), (SHIFT, 1), (T, 1),
                                             (T, 0), (SHIFT, 0), (CTRL, 0)])
        self.assertEqual(self.file()["g502"]["G4"], {"command": "copy"})
        self.assertNotIn("g502_gshift", self.file())

    def test_media_key(self):
        self.svc.assign({"button": "G10", "command": "play_pause"}, "test")
        self.svc._prepare_layers()
        self.press(10)
        self.press(10, False)
        self.assertEqual(self.out.sent, [(164, 1), (164, 0)])

    def test_gshift_layer(self):
        self.svc.assign({"button": "G6", "system": "g_shift"}, "test")
        self.svc.assign({"button": "G9", "layer": "gshift", "command": "volume_up"}, "test")
        self.assertEqual(self.file()["g502_gshift"], {"G9": {"command": "volume_up"}})
        self.assertTrue(self.svc.assignments("gshift")["G6"]["locked"])
        self.svc._prepare_layers()
        self.press(9)                     # base layer: DPI up
        self.press(9, False)
        self.assertEqual(self.dpi, [(1, False)])
        self.press(6)                     # hold G-Shift
        self.press(9)
        self.press(6, False)              # let go of G-Shift before G9
        self.press(9, False)              # release still goes to the G-Shift assignment
        self.assertEqual(self.out.sent, [(115, 1), (115, 0)])
        self.press(6)
        self.press(7)                     # unassigned on G-Shift: nothing, no DPI down
        self.press(7, False)
        self.press(6, False)
        self.assertEqual(len(self.out.sent), 2)
        self.assertEqual(self.dpi, [(1, False)])

    def test_gshift_rules(self):
        with self.assertRaises(ValueError):
            self.svc.assign({"button": "G7", "layer": "gshift", "system": "g_shift"}, "test")
        with self.assertRaises(ValueError):
            self.svc.assign({"button": "G1", "command": "copy"}, "test")
        self.svc.assign({"button": "G6", "system": "g_shift"}, "test")
        with self.assertRaises(ValueError):
            self.svc.assign({"button": "G6", "layer": "gshift", "command": "copy"}, "test")
        self.svc.assign({"button": "G7", "system": "g_shift"}, "test")   # moves G-Shift
        self.assertEqual(self.svc.assignments()["G6"]["system"], "none")
        for bad_key in (999, True, 1.5):
            with self.assertRaises(ValueError):
                self.svc.assign({"button": "G8", "keys": [bad_key]}, "test")

    def test_gshift_macro_and_default(self):
        self.svc.assign({"button": "G11", "system": "g_shift"}, "test")
        self.svc.assign({"button": "G4", "layer": "gshift", "macro": "Example"}, "test")
        self.svc._prepare_layers()
        self.press(11)
        self.press(4)
        self.svc.players[("gshift", 4)].wait()
        self.press(4, False)
        self.press(11, False)
        self.assertEqual(self.out.sent, [(30, 1), (30, 0)])
        self.svc.assign({"button": "G4", "layer": "gshift", "default": True}, "test")
        self.assertNotIn("g502_gshift", self.file())
        self.assertEqual(self.file()["g502"]["G8"], "Example")

    def test_overlapping_chords_share_modifier(self):
        self.svc.assign({"button": "G8", "command": "copy"}, "test")
        self.svc.assign({"button": "G10", "keys": [CTRL, T]}, "test")
        self.svc._prepare_layers()
        self.press(8)
        self.press(10)
        self.press(8, False)
        self.press(10, False)
        self.assertEqual(self.out.sent, [(CTRL, 1), (C, 1), (T, 1),
                                         (C, 0), (T, 0), (CTRL, 0)])

    def test_stop_releases_held_mouse_assignment(self):
        self.svc.assign({"button": "G8", "system": "primary_click"}, "test")
        self.svc._prepare_layers()
        self.press(8)
        self.svc._release_held()
        self.assertEqual(self.out.sent, [(0x110, 1), (0x110, 0)])

    def test_stop_releases_held_keys(self):
        self.svc.assign({"button": "G5", "keys": [CTRL, T]}, "test")
        self.svc._prepare_layers()
        self.press(5)
        self.svc._release_held()
        self.assertEqual(self.out.sent, [(CTRL, 1), (T, 1), (T, 0), (CTRL, 0)])


if __name__ == "__main__":
    unittest.main()
