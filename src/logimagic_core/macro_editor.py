"""Editing state for the window's macro editor, kept free of Qt so it can be
tested on its own. It follows G HUB's editor (see ghub-reverse-engineering.md,
"Macro model"): a name, a type, steps, "Use standard delays" and "Show key
down/up". The result is saved with the service's save_macro method.
"""

import copy
import shlex

from . import macros

TITLES = {"steps": "Steps", "press": "On press", "hold": "While holding", "release": "On release"}
DEFAULT_STANDARD_MS = 50

# Qt key → Linux key code, for platforms without native scan codes (offscreen).
_QT_KEYS = {
    0x01000000: 1,
    0x01000001: 15,
    0x01000002: 15,
    0x01000003: 14,
    0x01000004: 28,
    0x01000005: 96,
    0x01000006: 110,
    0x01000007: 111,
    0x01000008: 119,
    0x01000009: 99,
    0x01000010: 102,
    0x01000011: 107,
    0x01000012: 105,
    0x01000013: 103,
    0x01000014: 106,
    0x01000015: 108,
    0x01000016: 104,
    0x01000017: 109,
    0x01000020: 42,
    0x01000021: 29,
    0x01000022: 125,
    0x01000023: 56,
    0x01000024: 58,
    0x01000025: 69,
    0x01000026: 70,
    0x01000055: 127,
    0x01001103: 100,
    0x20: 57,
    **{0x01000030 + i: 59 + i for i in range(10)},
    0x0100003A: 87,
    0x0100003B: 88,
}
# Qt mouse buttons (Left, Right, Middle, Back, Forward) → HID button numbers.
QT_BUTTONS = {1: 1, 2: 2, 4: 3, 8: 4, 16: 5}


def linux_key(qt_key, scan_code=0, text="", platform=""):
    """The Linux key code for a Qt key event, or 0 if it can't be told."""
    if platform in ("xcb", "wayland") and 8 < scan_code < 256:
        return scan_code - 8  # XKB key codes are evdev codes + 8
    if qt_key in _QT_KEYS:
        return _QT_KEYS[qt_key]
    if 0x41 <= qt_key <= 0x5A:
        return macros.TEXT_KEYS[chr(qt_key).lower()][0]
    if 0x30 <= qt_key <= 0x39:
        return macros.TEXT_KEYS[chr(qt_key)][0]
    if text and text in macros.TEXT_KEYS:
        return macros.TEXT_KEYS[text][0]
    return 0


class EditSession:
    """One macro being edited. Every list is kept while editing, so switching
    the type and back loses nothing; only the lists of the final type are saved."""

    def __init__(self, macro=None, name="", mode="once"):
        if macro is None:
            macro = {"name": name, "mode": mode, "steps": [], "standard_delay": DEFAULT_STANDARD_MS}
            self.old_name = ""
        else:
            self.old_name = macro["name"]
        macro = copy.deepcopy(macro)
        self.name = macro["name"]
        self.mode = macro.get("mode", "once")
        self.parts = {key: list(macro.get(key, [])) for key in TITLES}
        self.standard = bool(macro.get("standard_delay"))
        self.standard_ms = macro.get("standard_delay") or DEFAULT_STANDARD_MS
        self.show_updown = bool(macro.get("show_updown"))
        self.recording = ""
        self._last_ms = None
        self._saved = self.macro()

    # ----- structure ---------------------------------------------------------
    def section_keys(self):
        return ("press", "hold", "release") if self.mode == "sequence" else ("steps",)

    def set_mode(self, mode):
        if mode not in macros.MODES:
            raise macros.MacroError(f"type must be one of {', '.join(macros.MODES)}")
        was_sequence, now_sequence = self.mode == "sequence", mode == "sequence"
        # Carry the steps across when the other list is still empty.
        if now_sequence and not was_sequence and not any(self.parts[k] for k in ("press", "hold", "release")):
            self.parts["press"], self.parts["steps"] = self.parts["steps"], []
        elif was_sequence and not now_sequence and not self.parts["steps"]:
            self.parts["steps"] = self.parts["press"] + self.parts["hold"] + self.parts["release"]
            self.parts["press"], self.parts["hold"], self.parts["release"] = [], [], []
        self.mode = mode

    def sections(self):
        return [
            {"key": key, "title": TITLES[key], "rows": macros.rows(self.parts[key], self.standard, self.show_updown)}
            for key in self.section_keys()
        ]

    def _section(self, key):
        if key not in self.section_keys():
            raise macros.MacroError(f"no {key!r} section in a {self.mode} macro")
        return self.parts[key]

    # ----- steps ---------------------------------------------------------------
    def add(self, key, step):
        steps = self._section(key)
        step = macros.check_step(self.name or "macro", step)
        if "delay" in step and self.standard:
            self.standard = False  # adding a delay switches to recorded delays, as in G HUB
        steps.append(step)

    def add_text(self, key, text):
        self.add(key, {"text": text})

    def add_launch(self, key, command):
        try:
            argv = shlex.split(command)
        except ValueError as error:
            raise macros.MacroError(f"command: {error}")
        if not argv:
            raise macros.MacroError("type the program to start, then its arguments")
        self.add(key, {"launch": argv})

    def move(self, key, row, to):
        steps = self._section(key)
        steps[:] = macros.move_row(steps, macros.rows(steps, self.standard, self.show_updown), row, to)

    def delete(self, key, row):
        steps = self._section(key)
        steps[:] = macros.delete_row(steps, macros.rows(steps, self.standard, self.show_updown), row)

    def set_delay(self, key, index, ms):
        steps = self._section(key)
        if not (0 <= index < len(steps) and "delay" in steps[index]):
            raise macros.MacroError("that step is not a delay")
        steps[index] = macros.check_step(self.name or "macro", {"delay": int(ms)})

    def set_standard(self, on, ms=None):
        if ms is not None:
            if not 1 <= int(ms) <= macros.MAX_DELAY_MS:
                raise macros.MacroError(f"standard delay must be 1-{macros.MAX_DELAY_MS} ms")
            self.standard_ms = int(ms)
        self.standard = bool(on)

    # ----- recording -------------------------------------------------------------
    def record_start(self, key):
        self._section(key)
        self.recording = key
        self._last_ms = None

    def record(self, step, t_ms):
        """Add a recorded key or button event at time t_ms, with the real gap
        since the previous one as a delay step."""
        if not self.recording:
            return
        steps = self.parts[self.recording]
        if self._last_ms is not None:
            steps.append({"delay": max(0, min(int(round(t_ms - self._last_ms)), macros.MAX_DELAY_MS))})
        steps.append(macros.check_step(self.name or "macro", step))
        self._last_ms = t_ms

    def record_stop(self):
        self.recording = ""
        self._last_ms = None

    # ----- result ---------------------------------------------------------------
    def macro(self):
        result = {"name": self.name.strip(), "mode": self.mode}
        for key in self.section_keys():
            result[key] = copy.deepcopy(self.parts[key])
        if self.standard:
            result["standard_delay"] = self.standard_ms
        if self.show_updown:
            result["show_updown"] = True
        return result

    def dirty(self):
        return self.macro() != self._saved or self.name.strip() != self.old_name

    def saved(self):
        """Call after a successful save."""
        self.old_name = self.name.strip()
        self._saved = self.macro()
