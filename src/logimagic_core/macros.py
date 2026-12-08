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
    {"command": "copy"}     a built-in shortcut from the assignment library
    {"text": "hello"}       type text (US layout)
    {"delay": ms}
    {"launch": ["prog", "arg"]}  start a program (no shell, not waited for)

Optional macro fields, written by the macro editor:
    "standard_delay": ms    G HUB's "Use standard delays": play this delay
                            after every action and skip the stored delays
                            (they are kept for when the option is turned off)
    "show_updown": bool     editor display option only
"""

import json
import os
import shlex
import subprocess
import threading

from . import commands
from .hal.uinput import MOUSE_BUTTONS, tap_chord

MODES = ("once", "held", "toggle", "sequence")
MIN_DELAY_MS = 1

# USB HID keyboard usage → Linux key code, for importing G HUB macros.
HID_TO_LINUX = {
    **{
        0x04 + i: code
        for i, code in enumerate(
            [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44]
        )
    },
    **{0x1E + i: 2 + i for i in range(9)},
    0x27: 11,
    0x28: 28,
    0x29: 1,
    0x2A: 14,
    0x2B: 15,
    0x2C: 57,
    0x2D: 12,
    0x2E: 13,
    0x2F: 26,
    0x30: 27,
    0x31: 43,
    0x33: 39,
    0x34: 40,
    0x35: 41,
    0x36: 51,
    0x37: 52,
    0x38: 53,
    0x39: 58,
    **{0x3A + i: 59 + i for i in range(10)},
    0x44: 87,
    0x45: 88,
    0x46: 99,
    0x47: 70,
    0x48: 119,
    0x49: 110,
    0x4A: 102,
    0x4B: 104,
    0x4C: 111,
    0x4D: 107,
    0x4E: 109,
    0x4F: 106,
    0x50: 105,
    0x51: 108,
    0x52: 103,
    0xE0: 29,
    0xE1: 42,
    0xE2: 56,
    0xE3: 125,
    0xE4: 97,
    0xE5: 54,
    0xE6: 100,
    0xE7: 126,
}


# Characters a US keyboard can type: char → (Linux key code, needs shift).
TEXT_KEYS = {
    **{
        chr(ord("a") + i): (code, False)
        for i, code in enumerate(
            [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44]
        )
    },
    **{str((i + 1) % 10): (2 + i, False) for i in range(10)},
    " ": (57, False),
    "\n": (28, False),
    "\t": (15, False),
    "-": (12, False),
    "=": (13, False),
    "[": (26, False),
    "]": (27, False),
    "\\": (43, False),
    ";": (39, False),
    "'": (40, False),
    "`": (41, False),
    ",": (51, False),
    ".": (52, False),
    "/": (53, False),
    "!": (2, True),
    "@": (3, True),
    "#": (4, True),
    "$": (5, True),
    "%": (6, True),
    "^": (7, True),
    "&": (8, True),
    "*": (9, True),
    "(": (10, True),
    ")": (11, True),
    "_": (12, True),
    "+": (13, True),
    "{": (26, True),
    "}": (27, True),
    "|": (43, True),
    ":": (39, True),
    '"': (40, True),
    "~": (41, True),
    "<": (51, True),
    ">": (52, True),
    "?": (53, True),
}
TEXT_KEYS.update({c.upper(): (code, True) for c, (code, _) in list(TEXT_KEYS.items()) if c.isalpha()})
KEY_LEFTSHIFT = 42
STEP_KINDS = ("click", "button", "key", "tap", "command", "text", "delay", "launch")
MAX_DELAY_MS = 600_000
MAX_NAME = 64

# Linux key code → name shown in the macro editor.
KEY_LABELS = {
    code: char.upper() for char, (code, shift) in TEXT_KEYS.items() if not shift and char.isprintable() and char != " "
}
KEY_LABELS.update(
    {
        1: "Esc",
        14: "Backspace",
        15: "Tab",
        28: "Enter",
        57: "Space",
        58: "Caps Lock",
        29: "Left Ctrl",
        97: "Right Ctrl",
        42: "Left Shift",
        54: "Right Shift",
        56: "Left Alt",
        100: "Right Alt",
        125: "Left Super",
        126: "Right Super",
        127: "Menu",
        **{59 + i: f"F{i + 1}" for i in range(10)},
        87: "F11",
        88: "F12",
        110: "Insert",
        111: "Delete",
        102: "Home",
        107: "End",
        104: "Page Up",
        109: "Page Down",
        103: "Up",
        108: "Down",
        105: "Left",
        106: "Right",
        99: "Print Screen",
        70: "Scroll Lock",
        119: "Pause",
        69: "Num Lock",
        96: "Keypad Enter",
    }
)
BUTTON_LABELS = {1: "Primary", 2: "Secondary", 3: "Middle", 4: "Back", 5: "Forward"}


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
            if "command" in step:
                check_step(macro.get("name"), step)
            if "text" in step and any(c not in TEXT_KEYS for c in step["text"]):
                raise MacroError(f"{macro.get('name')}: can't type {step['text']!r} yet")
            if "launch" in step and not (
                isinstance(step["launch"], list)
                and step["launch"]
                and all(isinstance(a, str) for a in step["launch"])
                and step["launch"][0]
            ):
                raise MacroError(f"{macro.get('name')}: launch needs a program and arguments as a list")
    standard = macro.get("standard_delay")
    if standard is not None and not (
        isinstance(standard, int) and not isinstance(standard, bool) and 1 <= standard <= MAX_DELAY_MS
    ):
        raise MacroError(f"{macro.get('name')}: standard_delay must be 1-{MAX_DELAY_MS} ms")
    loops = macro["steps"] if macro["mode"] in ("held", "toggle") else macro.get("hold", [])
    if loops and not any("delay" in s for s in playable(macro, loops)):
        raise MacroError(f"{macro['name']}: a looping macro needs at least one delay")
    return macro


def playable(macro, steps):
    """The steps as played: with standard delays, stored delays are replaced by
    the standard delay after every action (as G HUB does)."""
    standard = macro.get("standard_delay")
    if not standard:
        return steps
    return [part for step in steps if "delay" not in step for part in (step, {"delay": standard})]


def untypable(text):
    """Characters the virtual keyboard can't type yet (it types US layout)."""
    return sorted({c for c in text if c not in TEXT_KEYS})


def check(macro):
    """Strict check for a macro written by the editor or an agent. Returns a
    clean copy holding only known fields."""
    if not isinstance(macro, dict):
        raise MacroError("a macro is a JSON object")
    name = macro.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME:
        raise MacroError(f"name must be 1-{MAX_NAME} characters")
    name = name.strip()
    mode = macro.get("mode")
    if mode not in MODES:
        raise MacroError(f"{name}: mode must be one of {', '.join(MODES)}")
    clean = {"name": name, "mode": mode}
    lists = ("press", "hold", "release") if mode == "sequence" else ("steps",)
    for part in lists:
        steps = macro.get(part, [])
        if not isinstance(steps, list):
            raise MacroError(f"{name}: {part} must be a list of steps")
        clean[part] = [check_step(name, step) for step in steps]
    if not any("delay" not in step for part in lists for step in clean[part]):
        raise MacroError(f"{name}: add at least one step")
    if macro.get("standard_delay") is not None:
        clean["standard_delay"] = macro["standard_delay"]
    if macro.get("show_updown"):
        clean["show_updown"] = True
    return validate(clean)


def _is_int(value, low, high):
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def check_step(name, step):
    if not isinstance(step, dict) or len([k for k in step if k in STEP_KINDS]) != 1:
        raise MacroError(f"{name}: each step has exactly one of {', '.join(STEP_KINDS)}: {step!r}")
    if "delay" in step:
        if not _is_int(step["delay"], 0, MAX_DELAY_MS):
            raise MacroError(f"{name}: delay must be 0-{MAX_DELAY_MS} ms")
        return {"delay": step["delay"]}
    if "click" in step:
        if step["click"] not in BUTTON_LABELS or isinstance(step["click"], bool):
            raise MacroError(f"{name}: mouse buttons are 1-5")
        return {"click": step["click"]}
    if "button" in step:
        if step["button"] not in BUTTON_LABELS or not isinstance(step.get("down"), bool):
            raise MacroError(f"{name}: a button step needs button 1-5 and down true or false")
        return {"button": step["button"], "down": step["down"]}
    if "key" in step:
        if not _is_int(step["key"], 1, 248) or not isinstance(step.get("down"), bool):
            raise MacroError(f"{name}: a key step needs a Linux key code 1-248 and down true or false")
        return {"key": step["key"], "down": step["down"]}
    if "tap" in step:
        if not _is_int(step["tap"], 1, 248):
            raise MacroError(f"{name}: tap needs a Linux key code 1-248")
        return {"tap": step["tap"]}
    if "command" in step:
        command = step["command"]
        if not isinstance(command, str) or command not in commands.COMMANDS:
            raise MacroError(f"{name}: unknown shortcut {command!r}")
        return {"command": command}
    if "text" in step:
        text = step["text"]
        if not isinstance(text, str) or not text or len(text) > 2000:
            raise MacroError(f"{name}: text must be 1-2000 characters")
        bad = untypable(text)
        if bad:
            raise MacroError(f"{name}: can't type {''.join(bad)!r} yet (US keyboard characters only)")
        return {"text": text}
    argv = step["launch"]
    if not (
        isinstance(argv, list) and argv and all(isinstance(a, str) and len(a) < 4096 for a in argv) and argv[0].strip()
    ):
        raise MacroError(f"{name}: launch needs a list: program, then arguments")
    return {"launch": list(argv)}


def launches(macro):
    """Every launch step's command, in order."""
    return [
        step["launch"]
        for part in ("steps", "press", "hold", "release")
        for step in macro.get(part, [])
        if "launch" in step
    ]


def launch(argv):
    """Start a program without a shell and without waiting for it."""
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    threading.Thread(target=proc.wait, daemon=True).start()  # reap it when it exits
    return proc


def step_label(step):
    """(kind, label, detail) for showing a step in the editor."""
    if "delay" in step:
        return "delay", f"{step['delay']} ms", ""
    if "click" in step:
        return "mouse", f"{BUTTON_LABELS.get(step['click'], step['click'])} click", ""
    if "button" in step:
        return "mouse", f"{BUTTON_LABELS.get(step['button'], step['button'])} button", "down" if step["down"] else "up"
    if "key" in step:
        return "key", KEY_LABELS.get(step["key"], f"Key {step['key']}"), "down" if step["down"] else "up"
    if "tap" in step:
        return "key", KEY_LABELS.get(step["tap"], f"Key {step['tap']}"), ""
    if "command" in step:
        command = commands.COMMANDS[step["command"]]
        return "command", command["name"], command["shortcut"]
    if "text" in step:
        return "text", step["text"], ""
    if "launch" in step:
        return "launch", shlex.join(step["launch"]), ""
    return "?", str(step), ""


def rows(steps, standard=False, show_updown=False):
    """Group steps into the editor's rows. Each row lists the step indices it
    covers, so moving or deleting a row moves or deletes them together.

    - With standard delays the stored delays are hidden: each joins the row
      before it (or the first row).
    - Without "show key down/up", a key or button down followed by its up
      (with at most one delay between) shows as one row.
    """
    result = []
    i = 0
    while i < len(steps):
        step = steps[i]
        if "delay" in step and standard:
            if result:
                result[-1]["indices"].append(i)
            else:
                result.append({"kind": "hidden", "label": "", "detail": "", "indices": [i]})
            i += 1
            continue
        kind, label, detail = step_label(step)
        row = {"kind": kind, "label": label, "detail": detail, "indices": [i]}
        if "delay" in step:
            row["delay"] = step["delay"]
        pair = "key" if "key" in step else "button" if "button" in step else None
        if pair and step["down"] and not show_updown:
            for j in (i + 1, i + 2):
                if j >= len(steps) or (j == i + 2 and "delay" not in steps[i + 1]):
                    break
                other = steps[j]
                if other.get(pair) == step[pair] and other.get("down") is False:
                    row["indices"] = list(range(i, j + 1))
                    row["detail"] = ""
                    if pair == "button":
                        row["label"] = f"{BUTTON_LABELS.get(step['button'], step['button'])} click"
                    if j == i + 2 and not standard:
                        row["detail"] = f"held {steps[i + 1]['delay']} ms"
                    break
        if result and result[-1]["kind"] == "hidden":
            row["indices"] = result.pop()["indices"] + row["indices"]
        result.append(row)
        i = row["indices"][-1] + 1
    return result


def move_row(steps, groups, index, to):
    """Move row `index` to position `to` (rows as returned by rows())."""
    if not (0 <= index < len(groups) and 0 <= to < len(groups)) or index == to:
        return list(steps)
    blocks = [[steps[i] for i in row["indices"]] for row in groups]
    block = blocks.pop(index)
    blocks.insert(to, block)
    return [step for b in blocks for step in b]


def delete_row(steps, groups, index):
    drop = set(groups[index]["indices"]) if 0 <= index < len(groups) else set()
    return [step for i, step in enumerate(steps) if i not in drop]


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
    for flag, field, mode in (
        ("useSimpleActions", "simpleSequence", "once"),
        ("useRepeatActions", "heldSequence", "held"),
        ("useToggleActions", "toggleSequence", "toggle"),
    ):
        if seq.get(flag):
            return validate({"name": card["name"], "mode": mode, "steps": section(field)})
    parts = {
        name: section(field)
        for name, field in (("press", "pressSequence"), ("hold", "heldSequence"), ("release", "releaseSequence"))
    }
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
        # Outputs that can't start programs for real (dry runs, tests) provide launch().
        self.launch = getattr(output, "launch", None) or launch
        self.parts = {
            name: playable(self.macro, self.macro.get(name, [])) for name in ("steps", "press", "hold", "release")
        }
        self._stop = threading.Event()
        self._thread = None
        self._held = set()

    def _run(self, steps):
        for step in steps:
            if self._stop.is_set() and self.macro["mode"] != "once":
                break
            self._step(step)

    def _step(self, step):
        if "launch" in step:
            try:
                self.launch(list(step["launch"]))
            except OSError:
                pass  # a missing program must not stop the macro
            return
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
        elif "command" in step:
            keys = commands.COMMANDS[step["command"]]["keys"]
            emit_chord = getattr(self.output, "emit_chord", None)
            if emit_chord:
                emit_chord(keys)
            else:
                tap_chord(self.output.emit, keys, self._held)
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
        steps = steps if steps is not None else self.parts["steps"]
        while not self._stop.is_set():
            if not steps:
                self._stop.wait()  # nothing to repeat: wait for the release
                break
            self._run(steps)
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
                self._start(lambda: (self._run(self.parts["steps"]), self._release_all()))
        elif mode == "held":
            if not self.running():
                self._start(self._loop)
        elif mode == "toggle":
            self._halt() if self.running() else self._start(self._loop)
        elif mode == "sequence" and not self.running():

            def press_then_hold():
                self._run(self.parts["press"])
                if self.parts["hold"]:
                    self._loop(self.parts["hold"])

            self._start(press_then_hold)

    def release(self, wait=True):
        mode = self.macro["mode"]
        if mode == "held":
            self._halt()
        elif mode == "sequence":
            self._halt()

            def run_release():
                self._run(self.parts["release"])
                self._release_all()

            if wait:
                self._stop.clear()
                run_release()
            else:
                self._start(run_release)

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


def save(path, items):
    """Write the macro list, keeping any other top-level fields of the file."""
    try:
        with open(path) as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        data = {}
    data["macros"] = items
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)
