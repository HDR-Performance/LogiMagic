"""Standalone macro import, playback, and binding commands."""

import json
import os
import signal
import sys
import time
from collections.abc import Callable
from typing import Any, cast

from . import buttons, hidpp, macros
from .config import DEVICES, config_dir
from .hal.uinput import VirtualInput

CONFIG_DIR = config_dir()
MACROS_FILE = os.path.join(CONFIG_DIR, "macros.json")
BINDINGS_FILE = os.path.join(CONFIG_DIR, "bindings.json")
G502_PID = DEVICES["g502"][0]


def open_mouse() -> hidpp.Device:
    """Open the G502 used by the standalone binding commands."""
    nodes = hidpp.find_hidpp_node(product=G502_PID)
    if not nodes:
        raise SystemExit("logimagic: no G502 HID++ interface found.")
    return hidpp.Device(nodes[0])


def read_macros() -> list[dict[str, Any]]:
    """Read saved macros, or use an empty library on first run."""
    try:
        return cast(list[dict[str, Any]], macros.load(MACROS_FILE))
    except FileNotFoundError:
        return []


def write_macros(items: list[dict[str, Any]]) -> None:
    """Replace the saved library atomically."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = MACROS_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"macros": items}, f, indent=2)
    os.replace(tmp, MACROS_FILE)


def macro_import(path: str) -> int:
    """Import macro cards from a G HUB settings export."""
    with open(path) as f:
        data = json.load(f)
    cards = data.get("cards", {}).get("cards", [])
    found = {}
    for card in cards:
        if card.get("attribute") != "MACRO_PLAYBACK":
            continue
        try:
            found[card["name"]] = macros.from_ghub_card(card)  # later cards win
        except macros.MacroError as error:
            print(f"skipped: {error}", file=sys.stderr)
    existing = {m["name"]: m for m in read_macros()}
    existing.update(found)
    write_macros(list(existing.values()))
    print(f"imported {len(found)} macro(s) into {MACROS_FILE}: {', '.join(found)}")
    return 0


class PrintOutput:
    """Print macro events without injecting input or launching processes."""

    def __init__(self) -> None:
        self.start = time.monotonic()

    def emit(self, code: int, value: int) -> None:
        """Print one input event."""
        print(f"{(time.monotonic() - self.start) * 1000:7.1f} ms  code {code:#x} {'down' if value else 'up'}")

    def launch(self, argv: list[str]) -> None:
        """Print the command that would have been launched."""
        print(f"{(time.monotonic() - self.start) * 1000:7.1f} ms  launch {argv}")


def macro_test(name: str, hold_ms: float) -> int:
    """Dry-run a saved macro for the requested hold time."""
    macro = next((m for m in read_macros() if m["name"] == name), None)
    if macro is None:
        raise SystemExit(f"logimagic: no macro named {name!r}")
    player = macros.Player(macro, PrintOutput())
    player.press()
    time.sleep(hold_ms / 1000)
    player.release()
    if macro["mode"] == "once":
        player.wait()  # a No Repeat macro plays to the end after release
    player.stop()
    return 0


def read_bindings() -> dict[str, Any]:
    """Read the G502 default assignment layer."""
    try:
        with open(BINDINGS_FILE) as f:
            return cast(dict[str, Any], json.load(f).get("g502", {}))
    except FileNotFoundError:
        return {}


def bind(button: str, macro_name: str) -> int:
    """Update the standalone G502 binding file."""
    button = button.upper()
    if not button.startswith("G") or not button[1:].isdigit() or not 1 <= int(button[1:]) <= 11:
        raise SystemExit("logimagic: buttons are G1 to G11")
    if button in ("G1", "G2"):
        raise SystemExit("logimagic: binding the left or right button could lock you out of your mouse")
    bindings = read_bindings()
    if macro_name == "none":
        bindings.pop(button, None)
    else:
        if not any(m["name"] == macro_name for m in read_macros()):
            raise SystemExit(f"logimagic: no macro named {macro_name!r}")
        bindings[button] = macro_name
    os.makedirs(CONFIG_DIR, exist_ok=True)
    try:
        with open(BINDINGS_FILE) as f:
            data = json.load(f)  # keep the G-Shift layer and anything else saved
    except (FileNotFoundError, ValueError):
        data = {}
    data["g502"] = bindings
    with open(BINDINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)
    print(json.dumps(bindings, indent=2))
    return 0


class _CountingOutput:
    def __init__(self, emit: Callable[[int, int], None], launch: Callable[[list[str]], None]) -> None:
        self._emit = emit
        self.launch = launch
        self.presses = 0

    def emit(self, code: int, value: int) -> None:
        if value:
            self.presses += 1
        self._emit(code, value)


def run(dry_run: bool, seconds: float | None) -> int:
    """Play bound macros when their G502 buttons are pressed."""
    # Only macro bindings; the service runs commands, keys, system actions and G-Shift.
    bindings = {b: v for b, v in read_bindings().items() if isinstance(v, str)}
    library = {m["name"]: m for m in read_macros()}
    if not bindings:
        raise SystemExit('logimagic: nothing bound. Try: logimagic bind G8 "Rapid Fire"')
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(True))
    real_output = None if dry_run else VirtualInput()
    printer = PrintOutput()
    output = _CountingOutput(
        printer.emit if real_output is None else real_output.emit,
        printer.launch if real_output is None else macros.launch,
    )
    started = time.monotonic()
    players = {int(b[1:]): macros.Player(library[name], output) for b, name in bindings.items()}
    try:
        with open_mouse() as dev, buttons.ButtonSpy(dev) as spy:
            print(
                f"running: {', '.join(f'{b} -> {n}' for b, n in bindings.items())}"
                f"{' (dry run)' if dry_run else ''}. Ctrl+C stops.",
                file=sys.stderr,
                flush=True,
            )
            end = time.monotonic() + seconds if seconds else None
            while not stop and (end is None or time.monotonic() < end):
                for button, pressed in spy.changes():
                    if button in players:
                        if pressed:
                            output.presses, started = 0, time.monotonic()
                            players[button].press()
                        else:
                            players[button].release()
                            held = time.monotonic() - started
                            print(
                                f"G{button}: held {held:.2f} s, sent {output.presses} presses",
                                file=sys.stderr,
                                flush=True,
                            )
    except KeyboardInterrupt:
        pass
    finally:
        for player in players.values():
            player.stop()
        if real_output is not None:
            real_output.close()
        print("stopped, mouse restored", file=sys.stderr)
    return 0
