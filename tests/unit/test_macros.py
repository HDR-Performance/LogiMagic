"""Macro model, editor session and playback checks (no devices, no real input).

Run from the checkout: python3 -m unittest discover -s tests
"""

import json
import os
import tempfile
import time
import unittest

from logimagic_core import macro_editor, macros, service
from logimagic_core.hal.uinput import BTN_LEFT


class FakeOutput:
    """Records what a Player sends instead of using /dev/uinput."""

    def __init__(self):
        self.events = []
        self.launched = []

    def emit(self, code, value):
        self.events.append((code, value))

    def launch(self, argv):
        self.launched.append(argv)


def play(macro, hold_ms=0):
    out = FakeOutput()
    player = macros.Player(macro, out)
    player.press()
    time.sleep(hold_ms / 1000)
    player.release()
    if macro["mode"] == "once":
        player.wait()
    player.stop()
    return out


class ModelTest(unittest.TestCase):
    def test_check_accepts_every_step_kind(self):
        macro = macros.check(
            {
                "name": " All ",
                "mode": "once",
                "standard_delay": 20,
                "extra": 1,
                "steps": [
                    {"key": 30, "down": True},
                    {"key": 30, "down": False},
                    {"tap": 28},
                    {"text": "Hi!"},
                    {"delay": 10},
                    {"click": 1},
                    {"button": 2, "down": True},
                    {"button": 2, "down": False},
                    {"launch": ["true", "--x"]},
                ],
            }
        )
        self.assertEqual(macro["name"], "All")
        self.assertNotIn("extra", macro)
        self.assertEqual(macro["standard_delay"], 20)

    def test_check_rejects_bad_macros(self):
        bad = [
            {"name": "", "mode": "once", "steps": [{"tap": 30}]},
            {"name": "x", "mode": "loop", "steps": [{"tap": 30}]},
            {"name": "x", "mode": "once", "steps": []},
            {"name": "x", "mode": "once", "steps": [{"delay": 5}]},
            {"name": "x", "mode": "once", "steps": [{"text": "smile 🙂"}]},
            {"name": "x", "mode": "once", "steps": [{"key": 30}]},
            {"name": "x", "mode": "once", "steps": [{"click": 9}]},
            {"name": "x", "mode": "once", "steps": [{"launch": "rm -rf /"}]},
            {"name": "x", "mode": "once", "steps": [{"tap": 30, "click": 1}]},
            {"name": "x", "mode": "held", "steps": [{"click": 1}]},  # loops need a delay
            {"name": "x", "mode": "once", "standard_delay": 0, "steps": [{"tap": 30}]},
        ]
        for macro in bad:
            with self.assertRaises(macros.MacroError, msg=macro):
                macros.check(macro)

    def test_command_is_one_validated_step_and_gets_one_standard_delay(self):
        macro = macros.check(
            {"name": "Shortcut", "mode": "held", "standard_delay": 25, "steps": [{"command": "redo"}, {"delay": 900}]}
        )
        self.assertEqual(macros.playable(macro, macro["steps"]), [{"command": "redo"}, {"delay": 25}])
        self.assertEqual(macros.step_label(macro["steps"][0]), ("command", "Redo", "Ctrl+Shift+Z"))
        for invalid in ("missing", ["copy"], {"command": "copy"}):
            with self.assertRaises(macros.MacroError):
                macros.check_step("Shortcut", {"command": invalid})

    def test_standard_delay_satisfies_loops_and_replaces_delays(self):
        macro = macros.check(
            {"name": "x", "mode": "held", "standard_delay": 30, "steps": [{"click": 1}, {"delay": 999}, {"tap": 30}]}
        )
        self.assertEqual(
            macros.playable(macro, macro["steps"]), [{"click": 1}, {"delay": 30}, {"tap": 30}, {"delay": 30}]
        )

    def test_save_keeps_format_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "logimagic", "macros.json")
            os.makedirs(os.path.dirname(path))
            with open(path, "w") as f:
                json.dump(
                    {
                        "macros": [{"name": "Rapid Fire", "mode": "held", "steps": [{"click": 1}, {"delay": 25}]}],
                        "note": "kept",
                    },
                    f,
                )
            items = macros.load(path) + [
                macros.check(
                    {
                        "name": "New",
                        "mode": "sequence",
                        "press": [{"tap": 30}],
                        "hold": [],
                        "release": [],
                        "standard_delay": 50,
                        "show_updown": True,
                    }
                )
            ]
            macros.save(path, items)
            with open(path) as f:
                data = json.load(f)
            self.assertEqual(data["note"], "kept")
            self.assertEqual([m["name"] for m in macros.load(path)], ["Rapid Fire", "New"])
            self.assertEqual(data["macros"][1]["standard_delay"], 50)

    def test_ghub_importer_unchanged(self):
        card = {
            "name": "Rapid Fire",
            "macro": {
                "type": "SEQUENCE",
                "sequence": {
                    "useRepeatActions": True,
                    "heldSequence": {
                        "components": [
                            {"mouseMacro": {"action": "BUTTON", "hidUsage": 1}},
                            {"delay": {"durationMs": 25}},
                        ]
                    },
                },
            },
        }
        self.assertEqual(
            macros.from_ghub_card(card), {"name": "Rapid Fire", "mode": "held", "steps": [{"click": 1}, {"delay": 25}]}
        )


class RowsTest(unittest.TestCase):
    STEPS = [
        {"key": 35, "down": True},
        {"delay": 27},
        {"key": 35, "down": False},
        {"delay": 291},
        {"click": 1},
        {"delay": 50},
    ]

    def test_grouped_and_ungrouped(self):
        grouped = macros.rows(self.STEPS)
        self.assertEqual(
            [(r["label"], r["indices"]) for r in grouped],
            [("H", [0, 1, 2]), ("291 ms", [3]), ("Primary click", [4]), ("50 ms", [5])],
        )
        self.assertEqual(grouped[0]["detail"], "held 27 ms")
        split = macros.rows(self.STEPS, show_updown=True)
        self.assertEqual([r["detail"] for r in split[:3]], ["down", "", "up"])

    def test_standard_hides_delays(self):
        rows = macros.rows(self.STEPS, standard=True)
        self.assertEqual([(r["label"], r["indices"]) for r in rows], [("H", [0, 1, 2, 3]), ("Primary click", [4, 5])])

    def test_move_and_delete(self):
        rows = macros.rows(self.STEPS, standard=True)
        moved = macros.move_row(self.STEPS, rows, 1, 0)
        self.assertEqual(moved[:2], [{"click": 1}, {"delay": 50}])
        self.assertEqual(macros.delete_row(self.STEPS, rows, 0), [{"click": 1}, {"delay": 50}])


class EditorTest(unittest.TestCase):
    def test_g_hub_workflow(self):
        s = macro_editor.EditSession(name="Greeting", mode="once")
        self.assertTrue(s.standard and s.standard_ms == 50)
        s.record_start("steps")
        s.record({"key": 35, "down": True}, 1000)
        s.record({"key": 35, "down": False}, 1042)
        s.record({"key": 23, "down": True}, 1100)
        s.record({"key": 23, "down": False}, 1130)
        s.record_stop()
        self.assertEqual(s.parts["steps"][1], {"delay": 42})
        self.assertEqual([r["label"] for r in s.sections()[0]["rows"]], ["H", "I"])  # standard: gaps hidden
        s.add_text("steps", "there")
        s.add("steps", {"click": 1})
        s.add_launch("steps", "notify-send 'hello world'")
        self.assertEqual(s.parts["steps"][-1], {"launch": ["notify-send", "hello world"]})
        s.add("steps", {"delay": 100})  # a delay switches to recorded delays
        self.assertFalse(s.standard)
        labels = [r["label"] for r in s.sections()[0]["rows"]]
        self.assertEqual(labels[:3], ["H", "58 ms", "I"])
        rows = s.sections()[0]["rows"]
        s.set_delay("steps", rows[1]["indices"][0], 10)
        s.move("steps", len(rows) - 1, 0)
        self.assertEqual(s.parts["steps"][0], {"delay": 100})
        s.delete("steps", 0)
        macro = macros.check(s.macro())
        self.assertNotIn("standard_delay", macro)
        self.assertTrue(s.dirty())
        s.saved()
        self.assertFalse(s.dirty())

    def test_type_switch_keeps_steps(self):
        s = macro_editor.EditSession(name="x", mode="once")
        s.add("steps", {"tap": 30})
        s.set_mode("sequence")
        self.assertEqual(s.macro()["press"], [{"tap": 30}])
        s.set_mode("toggle")
        self.assertEqual(s.macro()["steps"], [{"tap": 30}])
        with self.assertRaises(macros.MacroError):
            s.add("press", {"tap": 30})

    def test_linux_key(self):
        self.assertEqual(macro_editor.linux_key(0x41, 38, "a", "wayland"), 30)
        self.assertEqual(macro_editor.linux_key(0x41, 0, "a", "offscreen"), 30)
        self.assertEqual(macro_editor.linux_key(0x01000004), 28)
        self.assertEqual(macro_editor.linux_key(0x01000031), 60)  # F2
        self.assertEqual(macro_editor.linux_key(0x2F, 0, "/"), 53)
        self.assertEqual(macro_editor.linux_key(0x1F600, 0, "😀"), 0)


class PlayerTest(unittest.TestCase):
    def test_command_preserves_modifier_held_by_recorded_step(self):
        out = play(
            {
                "name": "Copy",
                "mode": "once",
                "steps": [
                    {"key": 29, "down": True},
                    {"command": "copy"},
                    {"key": 29, "down": False},
                    {"command": "volume_up"},
                ],
            }
        )
        self.assertEqual(out.events, [(29, 1), (46, 1), (46, 0), (29, 0), (115, 1), (115, 0)])

    def test_command_preserves_modifier_held_on_shared_output(self):
        out = service.LoggedOutput(service.EventLog())
        out.device = FakeOutput()
        out.emit(29, 1)
        player = macros.Player({"name": "Redo", "mode": "once", "steps": [{"command": "redo"}]}, out)
        player.press()
        player.wait()
        self.assertEqual(out.device.events, [(29, 1), (42, 1), (44, 1), (44, 0), (42, 0)])
        self.assertEqual(out.down, {29})

    def test_once_with_standard_delays(self):
        macro = macros.check(
            {
                "name": "x",
                "mode": "once",
                "standard_delay": 5,
                "steps": [
                    {"key": 35, "down": True},
                    {"delay": 900},
                    {"key": 35, "down": False},
                    {"text": "A"},
                    {"click": 1},
                    {"launch": ["prog", "arg"]},
                ],
            }
        )
        start = time.monotonic()
        out = play(macro)
        self.assertLess(time.monotonic() - start, 0.5)  # the stored 900 ms delay is skipped
        self.assertEqual(
            out.events, [(35, 1), (35, 0), (42, 1), (30, 1), (30, 0), (42, 0), (BTN_LEFT, 1), (BTN_LEFT, 0)]
        )
        self.assertEqual(out.launched, [["prog", "arg"]])

    def test_recorded_delays_and_held(self):
        macro = macros.check({"name": "x", "mode": "held", "steps": [{"click": 1}, {"delay": 20}]})
        out = play(macro, hold_ms=210)
        downs = sum(1 for _, v in out.events if v)
        self.assertTrue(8 <= downs <= 12, downs)

    def test_sequence_parts(self):
        macro = macros.check(
            {
                "name": "x",
                "mode": "sequence",
                "standard_delay": 10,
                "press": [{"tap": 30}],
                "hold": [{"tap": 48}],
                "release": [{"tap": 46}],
            }
        )
        out = play(macro, hold_ms=100)
        codes = [c for c, v in out.events if v]
        self.assertEqual(codes[0], 30)
        self.assertEqual(codes[-1], 46)
        self.assertGreater(codes.count(48), 3)

    def test_toggle(self):
        macro = macros.check({"name": "x", "mode": "toggle", "steps": [{"tap": 30}, {"delay": 10}]})
        out = FakeOutput()
        player = macros.Player(macro, out)
        player.press()
        player.release()
        time.sleep(0.1)
        player.press()  # second press stops it
        count = len(out.events)
        time.sleep(0.05)
        self.assertEqual(len(out.events), count)
        self.assertGreater(count, 4)


if __name__ == "__main__":
    unittest.main()
