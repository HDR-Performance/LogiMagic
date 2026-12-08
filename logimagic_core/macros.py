"""Macro definitions and playback, modelled on G HUB's macro modes.

A macro is JSON:

    {"name": "Rapid Fire", "mode": "held",
     "steps": [{"click": 1}, {"delay": 25}]}

Modes:
    once     play the steps once per press        (G HUB "No repeat")
    held     loop the steps while the trigger is held (G HUB "Repeat while holding")
    toggle   loop until the trigger is pressed again  (G HUB "Toggle")
    sequence play "press" steps on press, loop "hold" steps while held, and
             play "release" steps on release (G HUB "Sequence")

Steps:
    {"click": B}            mouse button B down and up (1 = primary)
    {"button": B, "down": true|false}
    {"key": K, "down": true|false}   Linux key code (KEY_A = 30)
    {"tap": K}              key down and up
    {"text": "hello"}       type text (US layout)
    {"delay": ms}
"""
import json
import threading
import time

from .uinput import MOUSE_BUTTONS

MODES = ("once", "held", "toggle", "sequence")
MIN_DELAY_MS = 1

# USB HID keyboard usage → Linux key code, for importing G HUB macros.
HID_TO_LINUX = {
    **{0x04 + i: code for i, code in enumerate(
        [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44])},
    **{0x1E + i: 2 + i for i in range(9)}, 0x27: 11,
    0x28: 28, 0x29: 1, 0x2A: 14, 0x2B: 15, 0x2C: 57, 0x2D: 12, 0x2E: 13, 0x2F: 26, 0x30: 27,
    0x31: 43, 0x33: 39, 0x34: 40, 0x35: 41, 0x36: 51, 0x37: 52, 0x38: 53, 0x39: 58,
    **{0x3A + i: 59 + i for i in range(10)}, 0x44: 87, 0x45: 88,
    0x46: 99, 0x47: 70, 0x48: 119, 0x49: 110, 0x4A: 102, 0x4B: 104, 0x4C: 111, 0x4D: 107,
    0x4E: 109, 0x4F: 106, 0x50: 105, 0x51: 108, 0x52: 103,
    0xE0: 29, 0xE1: 42, 0xE2: 56, 0xE3: 125, 0xE4: 97, 0xE5: 54, 0xE6: 100, 0xE7: 126,
}


# Characters a US keyboard can type: char → (Linux key code, needs shift).
TEXT_KEYS = {
    **{chr(ord("a") + i): (code, False) for i, code in enumerate(
        [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44])},
    **{str((i + 1) % 10): (2 + i, False) for i in range(10)},
    " ": (57, False), "\n": (28, False), "\t": (15, False), "-": (12, False), "=": (13, False),
    "[": (26, False), "]": (27, False), "\\": (43, False), ";": (39, False), "'": (40, False),
    "`": (41, False), ",": (51, False), ".": (52, False), "/": (53, False),
    "!": (2, True), "@": (3, True), "#": (4, True), "$": (5, True), "%": (6, True), "^": (7, True),
    "&": (8, True), "*": (9, True), "(": (10, True), ")": (11, True), "_": (12, True), "+": (13, True),
    "{": (26, True), "}": (27, True), "|": (43, True), ":": (39, True), '"': (40, True),
    "~": (41, True), "<": (51, True), ">": (52, True), "?": (53, True),
}
TEXT_KEYS.update({c.upper(): (code, True) for c, (code, _) in list(TEXT_KEYS.items()) if c.isalpha()})
KEY_LEFTSHIFT = 42
STEP_KINDS = ("click", "button", "key", "tap", "text", "delay")


class MacroError(ValueError):
    pass


def validate(macro):
    if macro.get("mode") not in MODES:
        raise MacroError(f"{macro.get('name')}: mode must be one of {MODES}")
    lists = ("press", "hold", "release") if macro["mode"] == "sequence" else ("steps",)
    for name in lists:
        for step in macro.get(name, []):
            if not any(k in step for k in STEP_KINDS):
                raise MacroError(f"{macro.get('name')}: unknown step {step}")
            if "text" in step and any(c not in TEXT_KEYS for c in step["text"]):
                raise MacroError(f"{macro.get('name')}: can't type {step['text']!r} yet")
    loops = macro["steps"] if macro["mode"] in ("held", "toggle") else macro.get("hold", [])
    if loops and not any("delay" in s for s in loops):
        raise MacroError(f"{macro['name']}: a looping macro needs at least one delay")
    return macro


def from_ghub_card(card):
    """Convert a G HUB MACRO_PLAYBACK card to a LogiMagic macro."""
    if card.get("macro", {}).get("type") != "SEQUENCE" or "sequence" not in card["macro"]:
        raise MacroError(f"{card.get('name')}: macro type {card.get('macro', {}).get('type')} not supported yet")
    seq = card["macro"]["sequence"]
    default = seq.get("defaultDelay", 50)
    mode_for = {"simpleSequence": "once", "heldSequence": "held", "toggleSequence": "toggle"}

    def convert(components):
        steps = []
        for c in components:
            if "delay" in c:
                steps.append({"delay": c["delay"].get("durationMs", default)})
            elif "mouseMacro" in c:
                steps.append({"click": int(c["mouseMacro"]["hidUsage"])})
            elif "mouse" in c and "button" in c["mouse"]:
                b = c["mouse"]["button"]
                steps.append({"button": int(b["hidUsage"]), "down": bool(b.get("isDown"))})
            elif "textBlock" in c:
                steps.append({"text": c["textBlock"].get("text", "")})
            elif "keyboard" in c:
                k = c["keyboard"].get("key", c["keyboard"])
                usage = int(k.get("hidUsage", 0))
                if usage not in HID_TO_LINUX:
                    raise MacroError(f"{card['name']}: unsupported key usage {usage:#x}")
                steps.append({"key": HID_TO_LINUX[usage], "down": bool(k.get("isDown"))})
            else:
                raise MacroError(f"{card['name']}: unsupported step {list(c)}")
        return steps

    def section(field):
        steps = convert(seq.get(field, {}).get("components", []))
        if seq.get("useDefaultDelay") and steps:
            # Standard delays: every gap between actions is defaultDelay, with
            # stored delays replaced rather than added to.
            actions = [step for step in steps if "delay" not in step]
            steps = [part for step in actions for part in (step, {"delay": default})]
        return steps

    # The mode is chosen by a flag; heldSequence is shared by "repeat while
    # holding" and the Sequence type's "while holding" section.
    for flag, field, mode in (("useSimpleActions", "simpleSequence", "once"),
                              ("useRepeatActions", "heldSequence", "held"),
                              ("useToggleActions", "toggleSequence", "toggle")):
        if seq.get(flag):
            return validate({"name": card["name"], "mode": mode, "steps": section(field)})
    parts = {name: section(field) for name, field in
             (("press", "pressSequence"), ("hold", "heldSequence"), ("release", "releaseSequence"))}
    if any(parts.values()):
        return validate({"name": card["name"], "mode": "sequence", **parts})
    for field, mode in mode_for.items():  # older cards without a flag
        if seq.get(field, {}).get("components"):
            return validate({"name": card["name"], "mode": mode, "steps": section(field)})
    raise MacroError(f"{card['name']}: empty macro")


class Player:
    """Plays one macro on a VirtualInput in response to trigger presses."""

    def __init__(self, macro, output):
        self.macro = validate(macro)
        self.output = output
        self._stop = threading.Event()
        self._thread = None
        self._held = set()

    def _run(self, steps):
        for step in steps:
            if self._stop.is_set() and self.macro["mode"] != "once":
                break
            self._step(step)

    def _step(self, step):
        if "delay" in step:
            self._stop.wait(max(step["delay"], MIN_DELAY_MS) / 1000)
        elif "click" in step:
            code = MOUSE_BUTTONS[step["click"]]
            self.output.emit(code, 1)
            self.output.emit(code, 0)
        elif "button" in step:
            code = MOUSE_BUTTONS[step["button"]]
            self.output.emit(code, 1 if step["down"] else 0)
            (self._held.add if step["down"] else self._held.discard)(code)
        elif "tap" in step:
            self.output.emit(step["tap"], 1)
            self.output.emit(step["tap"], 0)
        elif "text" in step:
            for char in step["text"]:
                code, shift = TEXT_KEYS[char]
                if shift:
                    self.output.emit(KEY_LEFTSHIFT, 1)
                self.output.emit(code, 1)
                self.output.emit(code, 0)
                if shift:
                    self.output.emit(KEY_LEFTSHIFT, 0)
        elif "key" in step:
            self.output.emit(step["key"], 1 if step["down"] else 0)
            (self._held.add if step["down"] else self._held.discard)(step["key"])

    def _release_all(self):
        for code in list(self._held):
            self.output.emit(code, 0)
        self._held.clear()

    def _loop(self, steps=None):
        while not self._stop.is_set():
            self._run(steps if steps is not None else self.macro["steps"])
        self._release_all()

    def _start(self, target):
        self._stop.clear()
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def _halt(self):
        self._stop.set()
        if self._thread:
            self._thread.join()
            self._thread = None

    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def press(self):
        mode = self.macro["mode"]
        if mode == "once":
            if not self.running():
                self._start(lambda: (self._run(self.macro["steps"]), self._release_all()))
        elif mode == "held":
            if not self.running():
                self._start(self._loop)
        elif mode == "toggle":
            self._halt() if self.running() else self._start(self._loop)
        elif mode == "sequence" and not self.running():
            def press_then_hold():
                self._run(self.macro.get("press", []))
                if self.macro.get("hold"):
                    self._loop(self.macro["hold"])
            self._start(press_then_hold)

    def release(self):
        mode = self.macro["mode"]
        if mode == "held":
            self._halt()
        elif mode == "sequence":
            self._halt()
            self._stop.clear()
            self._run(self.macro.get("release", []))
            self._release_all()

    def wait(self):
        """Block until a running one-shot macro has finished."""
        if self._thread:
            self._thread.join()

    def stop(self):
        self._halt()
        self._release_all()


def load(path):
    with open(path) as f:
        data = json.load(f)
    return [validate(m) for m in data.get("macros", [])]
