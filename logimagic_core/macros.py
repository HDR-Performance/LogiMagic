"""Macro definitions and playback, modelled on G HUB's macro modes.

A macro is JSON:

    {"name": "Rapid Fire", "mode": "held",
     "steps": [{"click": 1}, {"delay": 25}]}

Modes:
    once     play the steps once per press        (G HUB "No repeat")
    held     loop the steps while the trigger is held (G HUB "Repeat while holding")
    toggle   loop until the trigger is pressed again  (G HUB "Toggle")
    sequence play "press" steps on press and "release" steps on release

Steps:
    {"click": B}            mouse button B down and up (1 = primary)
    {"button": B, "down": true|false}
    {"key": K, "down": true|false}   Linux key code (KEY_A = 30)
    {"tap": K}              key down and up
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


class MacroError(ValueError):
    pass


def validate(macro):
    if macro.get("mode") not in MODES:
        raise MacroError(f"{macro.get('name')}: mode must be one of {MODES}")
    lists = ("press", "release") if macro["mode"] == "sequence" else ("steps",)
    for name in lists:
        for step in macro.get(name, []):
            if not any(k in step for k in ("click", "button", "key", "tap", "delay")):
                raise MacroError(f"{macro.get('name')}: unknown step {step}")
    if macro["mode"] in ("held", "toggle") and not any("delay" in s for s in macro["steps"]):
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
            elif "keyboard" in c:
                k = c["keyboard"].get("key", c["keyboard"])
                usage = int(k.get("hidUsage", 0))
                if usage not in HID_TO_LINUX:
                    raise MacroError(f"{card['name']}: unsupported key usage {usage:#x}")
                steps.append({"key": HID_TO_LINUX[usage], "down": bool(k.get("isDown"))})
            else:
                raise MacroError(f"{card['name']}: unsupported step {list(c)}")
        return steps

    for field, mode in mode_for.items():
        comps = seq.get(field, {}).get("components")
        if comps:
            return validate({"name": card["name"], "mode": mode, "steps": convert(comps)})
    press = seq.get("pressSequence", {}).get("components")
    release = seq.get("releaseSequence", {}).get("components")
    if press or release:
        return validate({"name": card["name"], "mode": "sequence",
                         "press": convert(press or []), "release": convert(release or [])})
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
        elif "key" in step:
            self.output.emit(step["key"], 1 if step["down"] else 0)
            (self._held.add if step["down"] else self._held.discard)(step["key"])

    def _release_all(self):
        for code in list(self._held):
            self.output.emit(code, 0)
        self._held.clear()

    def _loop(self):
        while not self._stop.is_set():
            self._run(self.macro["steps"])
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
        elif mode == "sequence":
            self._run(self.macro["press"])

    def release(self):
        mode = self.macro["mode"]
        if mode == "held":
            self._halt()
        elif mode == "sequence":
            self._run(self.macro["release"])

    def stop(self):
        self._halt()
        self._release_all()


def load(path):
    with open(path) as f:
        data = json.load(f)
    return [validate(m) for m in data.get("macros", [])]
