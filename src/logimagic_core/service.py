"""LogiMagic background service.

Owns the devices, macro playback and G502 button bindings, and answers
JSON requests on a Unix socket that only the current user can open:

    $XDG_RUNTIME_DIR/logimagic.sock

Each request is one line of JSON: {"id": 1, "method": "...", "params": {...}}.
Each reply is one line: {"id": 1, "result": ...} or {"id": 1, "error": "..."}.

The GUI and the MCP adapter are both clients. Anything that sends real input
(running a macro, a test click) needs "test input" to be allowed first, which
only a non-MCP client (the GUI or the CLI) can do. It switches itself off.
"""

import collections
import json
import os
import threading
import time
from pathlib import Path

from . import (
    animations,
    buttons,
    commands,
    desk_config,
    device_settings,
    game_mode,
    gkeys,
    hidpp,
    layouts,
    lighting,
    macros,
    profiles,
)
from .audio_visualizer import AudioAnimation, normalize_audio
from .color_layers import base_color
from .config import DEVICES, config_dir
from .config import socket_path as socket_path
from .hal.g515_keys import RippleInput
from .hal.keyboard_activity import KeyboardActivity
from .hal.playback_audio import PlaybackAudio
from .hal.uinput import KEY_CODES, REL_HWHEEL, VirtualInput, tap_chord
from .ipc import Client as Client
from .ipc import serve as serve
from .ripple import RippleAnimation

LIGHTING_SW_ID = 0x0C  # separate from the button thread so replies never cross
KEEPER_SW_ID = 0x0E
ANIMATION_SW_ID = 0x07  # software lighting animations
G512_BINDINGS_SW_ID = 0x08
DPI_SW_ID = 0x09
GAME_MODE_SW_ID = 0x0D

# What each G502 button does when nothing else is assigned. G1-G5 are the
# mouse's own clicks (native HID, always on). G6-G11 are inert in host mode,
# so LogiMagic performs the G HUB defaults for them while bindings run.
G502_DEFAULTS = {
    "G1": {"system": "primary_click"},
    "G2": {"system": "secondary_click"},
    "G3": {"system": "middle_click"},
    "G4": {"system": "back"},
    "G5": {"system": "forward"},
    "G6": {"system": "dpi_shift"},
    "G7": {"system": "dpi_down"},
    "G8": {"system": "none"},
    "G9": {"system": "dpi_up"},
    "G10": {"system": "scroll_right"},
    "G11": {"system": "scroll_left"},
}
NATIVE_BUTTONS = {"G1", "G2", "G3", "G4", "G5"}
SYSTEM_ACTIONS = {
    "none": "Not assigned",
    "primary_click": "Primary click",
    "secondary_click": "Secondary click",
    "middle_click": "Middle click",
    "back": "Back",
    "forward": "Forward",
    "scroll_left": "Scroll left",
    "scroll_right": "Scroll right",
    "dpi_up": "DPI up",
    "dpi_down": "DPI down",
    "dpi_cycle": "DPI cycle",
    "dpi_shift": "DPI shift",
    "dpi_default": "DPI default",
    "g_shift": "G-Shift",
}
# The System tab, grouped as in G HUB. Media, audio and editing entries are
# commands from commands.py.
SYSTEM_GROUPS = [
    {
        "name": "Mouse",
        "items": [
            {"system": a}
            for a in (
                "primary_click",
                "secondary_click",
                "middle_click",
                "back",
                "forward",
                "scroll_left",
                "scroll_right",
            )
        ],
    },
    {"name": "DPI", "items": [{"system": a} for a in ("dpi_up", "dpi_down", "dpi_cycle", "dpi_shift", "dpi_default")]},
    {"name": "G-Shift", "items": [{"system": "g_shift"}]},
    {"name": "Media", "items": [{"command": c} for c in ("play_pause", "next_track", "previous_track", "stop")]},
    {"name": "Audio", "items": [{"command": c} for c in ("volume_up", "volume_down", "mute", "mic_mute")]},
    {"name": "Editing", "items": [{"command": c} for c in ("copy", "cut", "paste", "undo", "redo")]},
    {"name": "Other", "items": [{"system": "none"}]},
]
LAYERS = {"base": "g502", "gshift": "g502_gshift", "g512": "g512"}
MAX_KEYS = 6
DEFAULT_SETTINGS = {
    "mcp": {"enabled": True},
    "g515": {"inactivity": None, "game_mode_extra_keys": None},
    "g502": {
        "dpi_levels": [1200, 1600, 2000],
        "dpi_default": 0,
        "dpi_shift": 2500,  # as in G HUB here
        "assignments_on_start": True,
    },
    # G512 Game Mode: keys the keyboard disables while its Game Mode key is on.
    "g512": {"game_mode_keys": list(game_mode.DEFAULT_KEYS), "game_mode_enabled": True},
}
ALLOW_INPUT_DEFAULT_S = 600
MAX_HOLD_MS = 10_000

KEY_NAMES = {
    0x110: "BTN_LEFT",
    0x111: "BTN_RIGHT",
    0x112: "BTN_MIDDLE",
    0x113: "BTN_SIDE",
    0x114: "BTN_EXTRA",
    1: "ESC",
    14: "BACKSPACE",
    15: "TAB",
    28: "ENTER",
    29: "LEFTCTRL",
    42: "LEFTSHIFT",
    56: "LEFTALT",
    57: "SPACE",
    125: "LEFTMETA",
    **{code: char.upper() for char, (code, shift) in macros.TEXT_KEYS.items() if not shift and (char.isalnum())},
}
for _code, _label in commands.KEY_LABELS.items():
    KEY_NAMES.setdefault(_code, _label.upper().replace(" ", "").replace("/", ""))


class EventLog:
    """Numbered ring buffer of what happened, for the GUI and MCP clients."""

    def __init__(self, size=5000):
        self.events = collections.deque(maxlen=size)
        self.seq = 0
        self.lock = threading.Lock()

    def add(self, kind, **data):
        with self.lock:
            self.seq += 1
            self.events.append({"seq": self.seq, "t": round(time.time(), 4), "type": kind, **data})

    def since(self, seq=0, kinds=None, limit=500):
        with self.lock:
            items = [e for e in self.events if e["seq"] > seq and (not kinds or e["type"] in kinds)]
        return {"last_seq": self.seq, "events": items[-limit:]}


class LoggedOutput:
    """Wraps the virtual device and records every event it sends."""

    def __init__(self, log):
        self.log = log
        self.device = None
        self.lock = threading.RLock()
        self.down = set()

    def emit(self, code, value):
        with self.lock:
            if self.device is None:
                self.device = VirtualInput()
            self.device.emit(code, value)
            (self.down.add if value else self.down.discard)(code)
            self.log.add("output", code=code, key=KEY_NAMES.get(code, str(code)), down=bool(value))

    def emit_chord(self, keys):
        with self.lock:
            tap_chord(self.emit, keys, self.down)

    def emit_rel(self, code, value, name=""):
        with self.lock:
            if self.device is None:
                self.device = VirtualInput()
            self.device.emit_rel(code, value)
            self.log.add("output", code=code, key=name or str(code), down=True)

    def close(self):
        with self.lock:
            if self.device:
                self.device.close()
                self.device = None
                self.down.clear()


class Service:
    def __init__(self, allow_input_s=0):
        self.log = EventLog()
        self.output = LoggedOutput(self.log)
        self.allow_input_until = time.monotonic() + allow_input_s if allow_input_s else 0
        self.players = {}  # (layer, button number) → macro Player
        self.layers = {}  # layer → assignments, fixed while bindings run
        self.gshift_held = set()  # buttons holding G-Shift down
        self.pressed_with = {}  # button number → the assignment its press used
        self.held_codes = collections.Counter()
        self.button_thread = None
        self.button_stop = threading.Event()
        self.g512_stop = threading.Event()
        self.g512_reload = threading.Event()
        self.g512_error = ""
        self.g512_running = False
        self.lock = threading.Lock()
        self.assign_lock = threading.Lock()
        self.light_locks = {name: threading.Lock() for name in DEVICES}
        self.lighting_state = self._load_lighting()
        self.animators = {}  # device → animations.Animator
        self.animators_lock = threading.Lock()
        self.lighting_write_lock = threading.RLock()
        self.keeper_stop = threading.Event()
        self.desk_session = None
        self.desk_calibrating = threading.Event()
        self.desk_calibration_cancel = threading.Event()
        self.desk_calibration_done = threading.Event()
        self.desk_calibration_done.set()
        self.desk_calibration_output = None
        self._g515_battery_sample = None
        self.settings = self._load_settings()
        self.clients = {}
        self.clients_lock = threading.Lock()
        self.dpi_index = self.settings["g502"]["dpi_default"]
        self.dpi_shifted = False
        self._dpi_indicator_claimed = False
        self.profiles = profiles.Profiles(self, config_dir())

    # ----- lighting state ----------------------------------------------------
    def _lighting_file(self):
        return os.path.join(config_dir(), "lighting.json")

    def _load_lighting(self):
        try:
            with open(self._lighting_file()) as f:
                return json.load(f)
        except (FileNotFoundError, ValueError):
            return {}

    def _save_lighting(self):
        os.makedirs(config_dir(), exist_ok=True)
        tmp = self._lighting_file() + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.lighting_state, f, indent=1)
        os.replace(tmp, self._lighting_file())

    def _open_light(self, name, sw_id=LIGHTING_SW_ID):
        product, index = DEVICES[name]
        nodes = hidpp.find_hidpp_node(product=product)
        if not nodes:
            raise LookupError(f"{name} is not connected")
        return hidpp.Device(nodes[0], index, sw_id=sw_id)

    def restore_lighting(self, selected=None):
        """Re-apply saved lighting, since devices forget it when they lose power."""
        for name, state in list(self.lighting_state.items()):
            session = self.desk_session
            if selected is not None and name not in selected:
                continue
            if (session and name in session.devices()) or (name in layouts.LAYOUTS and self.desk_calibrating.is_set()):
                continue
            try:
                if state.get("mode") == "animation" and state.get("animation"):
                    self.set_effect({"device": name, **state["animation"]}, "restore")
                    continue
                if state.get("mode") == "freestyle" and state.get("frame"):
                    self.set_keys({"device": name, "frame": state["frame"]}, "restore")
                for zone, effect in state.get("zones", {}).items():
                    self.set_color({"device": name, "zone": zone, **effect}, "restore")
            except Exception as error:
                self.log.add("error", where=f"restore {name}", message=str(error))

    def desired_frame(self, name):
        """The full key frame a per-key device should show, from saved state."""
        session = self.desk_session
        if session and name in session.devices():
            return {str(key): rgb.hex() for key, rgb in session.frame(name).items()}
        state = self.lighting_state.get(name, {})
        if state.get("mode") == "animation" and state.get("animation"):
            # The frame on the keys now, or the animation's first frame when it isn't running.
            animator = self.animators.get(name)
            if animator:
                frame = animator.last_frame
            elif state["animation"].get("effect") == "audio":
                base = base_color(state["animation"].get("base_color", ""))
                keys = (
                    animations.MOUSE_AUDIO_ZONES.values()
                    if name == "g502"
                    else (key["usage"] for key in layouts.layout(name))
                )
                frame = dict.fromkeys(keys, base)
            else:
                frame = animations.Animation(animations.normalize(state["animation"]), layouts.layout(name)).frame(0.0)
            return {str(k): v.hex() for k, v in frame.items()}
        if state.get("mode") == "freestyle" and state.get("frame"):
            frame = dict.fromkeys((str(k["usage"]) for k in layouts.layout(name)), "000000")
            frame.update(state["frame"])
            return frame
        zones = state.get("zones", {})
        effect = zones.get("primary") if name == "g515" else None
        effect = effect or zones.get("all") or {}
        color = effect.get("color", "")
        if color == "breathing" and name == "g515":
            color = effect.get("rgb") or "ffffff"
        if color == "ripple" and (effect.get("palette") or effect.get("base_color")):
            animator = self.animators.get(name)
            if animator:
                return {str(key): rgb.hex() for key, rgb in animator.last_frame.items()}
            color = effect.get("base_color") or "000000"
        if color == "off":
            color = "000000"
        if len(color) != 6 or color == "ripple":
            return {}
        return {str(k["usage"]): color for k in layouts.layout(name)}

    def _reapply_8081(self, name, idle, reason, attempts=1) -> bool:
        """Repaint the saved frame and report whether the event was handled."""
        for attempt in range(attempts):
            try:
                with self.lighting_write_lock:
                    if self.desk_calibrating.is_set():
                        return True
                    if self.desk_session:
                        if not idle:
                            self.desk_session.output.reset(name)
                        return True
                    animator = self.animators.get(name)
                    if animator:
                        if idle and isinstance(animator.animation, AudioAnimation):
                            return True
                        if not idle:
                            animator.resume(select=True)
                            self.log.add(
                                "lighting",
                                device=name,
                                color=f"animation resumed ({reason})",
                                zone="keys",
                                source="keeper",
                            )
                            return True
                        animator.pause()

                    state = self.lighting_state.get(name, {})
                    zones = state.get("zones", {})
                    zone = "primary" if "primary" in zones else "all"
                    effect = zones.get(zone, {})
                    if (
                        name == "g515"
                        and state.get("mode") == "preset"
                        and effect.get("color") in ("breathing", "ripple")
                        and not effect.get("palette")
                    ):
                        if not idle:
                            self.set_color({"device": name, "zone": zone, **effect}, "restore")
                        return True

                    frame = self.desired_frame(name)
                    if not frame:
                        return True
                    colors = {int(key): bytes.fromhex(value) for key, value in frame.items()}
                    with self.light_locks[name], self._open_light(name) as dev:
                        light = lighting.Lighting(dev)
                        if idle:
                            light.repaint_8081(colors, idle=True)
                        else:
                            # After deep idle the firmware can be back in its own effect.
                            # An active keyboard can select per-key mode again safely.
                            light._keys_8081(colors, None)
                self.log.add("lighting", device=name, color=f"re-applied ({reason})", zone="keys", source="keeper")
                return True
            except (OSError, LookupError, ValueError, hidpp.HidppError, lighting.LightingError) as error:
                if attempt == attempts - 1:
                    self.log.add("error", where=f"keeper {name} {reason}", message=str(error))
                elif self.keeper_stop.wait(0.25):
                    return False
        return False

    def _keeper(self, name="g515"):
        """Process receiver events in order so a late idle repaint can't overwrite wake."""
        product, index = DEVICES[name]
        last_reconnect = float("-inf")
        while not self.keeper_stop.is_set():
            nodes = hidpp.find_hidpp_node(product=product)
            if not nodes:
                self.keeper_stop.wait(5)
                continue
            try:
                with hidpp.Device(nodes[0], index, sw_id=KEEPER_SW_ID) as dev:
                    rgb_index = None
                    last_handled = None
                    last_handled_at = float("-inf")
                    while not self.keeper_stop.is_set():
                        if rgb_index is None:
                            try:
                                rgb_index = dev.feature_index(lighting.RGB_EFFECTS)
                            except hidpp.HidppError:
                                pass  # still listen for the receiver's link notification
                        data = dev.notifications.pop(0) if dev.notifications else dev.read(1.0)
                        if data == b"":
                            raise OSError("receiver disconnected")
                        if not data or len(data) < 5 or data[1] != index:
                            continue
                        if (
                            data[0] in (hidpp.LONG, hidpp.VERY_LONG)
                            and data[2] == rgb_index
                            and data[3] == 0x10
                            and data[4] in (0, 1)
                        ):
                            event = "wake" if data[4] else "idle"
                            # Claiming control can emit the same event again immediately.
                            if event == last_handled and time.monotonic() - last_handled_at < 0.25:
                                continue
                            self.log.add("keeper", device=name, event=event)
                            last_handled = None
                            if self._reapply_8081(name, not data[4], event, attempts=2 if data[4] else 1):
                                last_handled = event
                                last_handled_at = time.monotonic()
                        elif data[0] == hidpp.SHORT and data[2] == 0x41:
                            last_handled = None
                            linked = not data[4] & 0x40
                            self.log.add("keeper", device=name, event="link up" if linked else "link down")
                            if not linked:
                                last_reconnect = float("-inf")
                            elif time.monotonic() - last_reconnect > 5:
                                last_reconnect = time.monotonic()
                                rgb_index = None
                                if self.keeper_stop.wait(1.5):
                                    return
                                self._reapply_8081(name, False, "reconnect", attempts=3)
                                self._restore_inactivity()
                                self._restore_g515_game_mode()
            except OSError:
                self.keeper_stop.wait(2)

    # ----- software animations -------------------------------------------------
    def _start_animation(self, name, spec):
        """Run a software animation on a per-key keyboard until something else is set."""

        def opener():
            return self._open_light(name, sw_id=ANIMATION_SW_ID)

        sink = {
            "g515": animations.Sink8081,
            "g512": animations.Sink8080,
            "g502": animations.MouseZoneSink,
        }[name](opener, self.light_locks[name])
        extra = sink.keys() if isinstance(sink, animations.Sink8080) else ()
        if spec["effect"] == "ripple":
            activity = RippleInput()
            animation = RippleAnimation(
                layouts.layout(name),
                [bytes.fromhex(color) for color in spec["palette"]],
                activity.presses,
                base_color(spec.get("base_color", "")),
            )
        elif spec["effect"] == "audio":
            activity = PlaybackAudio()
            mouse = name == "g502"
            keys = (
                [dict(usage=usage, x=usage * 2, y=0, w=1, h=1) for usage in animations.MOUSE_AUDIO_ZONES.values()]
                if mouse
                else layouts.layout(name)
            )
            animation = AudioAnimation(spec, keys, activity.samples, extra, two_zones=mouse)
        else:
            activity = KeyboardActivity(DEVICES[name][0]) if name == "g512" else None
            animation = animations.Animation(spec, layouts.layout(name), extra)

        def on_error(error):
            self.log.add("error", where=f"animation {name}", message=str(error))

        animator = animations.Animator(
            animation,
            sink,
            animations.FPS[name],
            on_error,
            activity=activity,
        )
        with self.animators_lock:
            self.animators[name] = animator
        animator.start()

    def _stop_animation(self, name):
        with self.animators_lock:
            animator = self.animators.pop(name, None)
        if animator:
            animator.stop()
            self.log.add("lighting", device=name, color="animation stopped", zone="keys", source="service")

    # ----- settings ----------------------------------------------------------
    def _settings_file(self):
        return os.path.join(config_dir(), "settings.json")

    def _load_settings(self):
        settings = json.loads(json.dumps(DEFAULT_SETTINGS))
        try:
            with open(self._settings_file()) as f:
                for section, values in json.load(f).items():
                    settings.setdefault(section, {}).update(values)
        except (FileNotFoundError, ValueError):
            pass
        return settings

    def _save_settings(self):
        os.makedirs(config_dir(), exist_ok=True)
        tmp = self._settings_file() + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.settings, f, indent=1)
        os.replace(tmp, self._settings_file())

    def _open(self, name, sw_id=DPI_SW_ID):
        product, index = DEVICES[name]
        nodes = hidpp.find_hidpp_node(product=product)
        if not nodes:
            raise LookupError(f"{name} is not connected")
        return hidpp.Device(nodes[0], index, sw_id=sw_id)

    def _apply_dpi(self):
        g502 = self.settings["g502"]
        levels = g502["dpi_levels"]
        self.dpi_index = max(0, min(self.dpi_index, len(levels) - 1))
        dpi = g502["dpi_shift"] if self.dpi_shifted else levels[self.dpi_index]
        with self.light_locks["g502"], self._open("g502") as dev:
            dpi = device_settings.set_dpi(dev, dpi)
            if not self.dpi_shifted:
                try:
                    if device_settings.get_onboard_mode(dev) == device_settings.ONBOARD_MODE_HOST:
                        if not device_settings.dpi_indicator_software_control(dev):
                            device_settings.set_dpi_indicator_software_control(dev, True)
                            self._dpi_indicator_claimed = True
                        device_settings.show_dpi_level(dev, self.dpi_index + 1)
                except (OSError, LookupError, hidpp.HidppError) as error:
                    self.log.add("error", where="g502 DPI indicator", message=str(error))
        self.log.add("dpi", device="g502", dpi=dpi, level=self.dpi_index, shifted=self.dpi_shifted)
        return dpi

    def restore_settings(self):
        """Put saved hardware settings back after the service starts."""
        self._restore_inactivity()
        try:
            self._apply_dpi()
            rate = self.settings["g502"].get("report_rate")
            if rate:
                with self._open("g502") as dev:
                    device_settings.set_report_rate(dev, rate)
        except Exception as error:
            self.log.add("error", where="restore g502", message=str(error))
        if self.settings["g502"].get("assignments_on_start"):
            try:
                self.start_bindings({}, "restore")
            except Exception as error:
                self.log.add("error", where="start assignments", message=str(error))
        self._restore_game_mode()
        self._restore_g515_game_mode()

    # ----- state -------------------------------------------------------------
    def _macros(self):
        try:
            return {m["name"]: m for m in macros.load(os.path.join(config_dir(), "macros.json"))}
        except FileNotFoundError:
            return {}

    def _bindings(self, layer="base"):
        """One layer's saved assignments from bindings.json. Each value is a macro
        name, {"system": id}, {"command": id} or {"keys": [codes]}."""
        try:
            with open(os.path.join(config_dir(), "bindings.json")) as f:
                return json.load(f).get(LAYERS[layer], {})
        except (FileNotFoundError, ValueError):
            return {}

    def _save_bindings(self, bindings, layer="base"):
        path = os.path.join(config_dir(), "bindings.json")
        try:
            with open(path) as f:
                data = json.load(f)
        except (FileNotFoundError, ValueError):
            data = {}
        if bindings or layer == "base":
            data[LAYERS[layer]] = bindings
        else:
            data.pop(LAYERS[layer], None)  # keep older files unchanged until G-Shift is used
        os.makedirs(config_dir(), exist_ok=True)
        with open(path + ".tmp", "w") as f:
            json.dump(data, f, indent=1)
        os.replace(path + ".tmp", path)

    @staticmethod
    def describe(value):
        """An assignment value with its label: {"command": "copy", "label": "Copy", ...}."""
        if isinstance(value, str):
            return {"macro": value, "label": value}
        if "command" in value:
            command = commands.COMMANDS.get(value["command"], {})
            return {
                "command": value["command"],
                "label": command.get("name", value["command"]),
                "shortcut": command.get("shortcut", ""),
            }
        if "keys" in value:
            keys = [int(k) for k in value["keys"]]
            return {"keys": keys, "label": commands.keys_label(keys)}
        return {"system": value.get("system"), "label": SYSTEM_ACTIONS.get(value.get("system"), "?")}

    def assignments(self, layer="base"):
        """Every G502 button with what it does now on a layer. On the base layer an
        unassigned button has its default; on G-Shift it does nothing ("unassigned"),
        and a button that holds G-Shift keeps it ("locked"). Native clicks still reach the OS."""
        bound = self._bindings(layer)
        base = self._bindings("base") if layer == "gshift" else bound
        result = {}
        for button, default in G502_DEFAULTS.items():
            value = bound.get(button)
            if layer == "gshift" and base.get(button) == {"system": "g_shift"}:
                entry = {"system": "g_shift", "label": "G-Shift", "custom": False, "locked": True}
            elif isinstance(value, (str, dict)):
                entry = {**self.describe(value), "custom": True}
            elif layer == "gshift":
                entry = {"system": "none", "label": "Not assigned", "custom": False, "unassigned": True}
            else:
                entry = {**default, "label": SYSTEM_ACTIONS[default["system"]], "custom": False}
            entry["native"] = button in NATIVE_BUTTONS
            result[button] = entry
        return result

    def _require_input(self):
        if time.monotonic() >= self.allow_input_until:
            raise PermissionError("test input is off; switch on 'Allow test input' in LogiMagic first")

    # ----- methods -----------------------------------------------------------
    def status(self, params, client):
        left = max(0, self.allow_input_until - time.monotonic())
        session = self.desk_session
        return {
            "devices": self.devices(params, client),
            "desk_linked": bool(session and session.settings["mode"] == "dual-link"),
            "bindings": self._bindings(),
            "assignments": self.assignments(),
            "gshift_assignments": self.assignments("gshift"),
            "g512_assignments_running": self.g512_running,
            "g512_assignment_error": self.g512_error,
            "bindings_running": bool(self.button_thread and self.button_thread.is_alive()),
            "test_input_allowed": left > 0,
            "test_input_seconds_left": round(left),
            "last_event_seq": self.log.seq,
        }

    def devices(self, params, client):
        found = {}
        for name, (product, _index) in DEVICES.items():
            found[name] = bool(hidpp.find_hidpp_node(product=product))
        return found

    def allow_input(self, params, client):
        if client == "mcp":
            raise PermissionError("only the LogiMagic window or CLI can allow test input")
        seconds = min(float(params.get("seconds", ALLOW_INPUT_DEFAULT_S)), 3600)
        self.allow_input_until = time.monotonic() + seconds if seconds > 0 else 0
        self.log.add("test_input", allowed=seconds > 0, seconds=seconds)
        return {"test_input_allowed": seconds > 0, "seconds": seconds}

    def list_macros(self, params, client):
        return list(self._macros().values())

    def run_macro(self, params, client):
        """Press a macro's trigger for hold_ms, release it, and report what was sent."""
        self._require_input()
        macro = self._macros().get(params.get("name"))
        if macro is None:
            raise KeyError(f"no macro named {params.get('name')!r}")
        hold_ms = min(float(params.get("hold_ms", 200)), MAX_HOLD_MS)
        start = self.log.seq
        player = macros.Player(macro, self.output)
        self.log.add("macro", name=macro["name"], action="press", source=client)
        player.press()
        time.sleep(hold_ms / 1000)
        player.release()
        if macro["mode"] == "once":
            player.wait()
        player.stop()
        self.log.add("macro", name=macro["name"], action="release", source=client)
        sent = [e for e in self.log.since(start, kinds=("output",))["events"]]
        return {
            "name": macro["name"],
            "mode": macro["mode"],
            "held_ms": hold_ms,
            "presses_sent": sum(1 for e in sent if e["down"]),
            "events": sent,
        }

    def send_click(self, params, client):
        self._require_input()
        button = int(params.get("button", 1))
        code = {1: 0x110, 2: 0x111, 3: 0x112}[button]
        for _ in range(min(int(params.get("count", 1)), 50)):
            self.output.emit(code, 1)
            self.output.emit(code, 0)
            time.sleep(0.02)
        return {"clicked": button}

    def type_text(self, params, client):
        self._require_input()
        text = str(params.get("text", ""))[:500]
        player = macros.Player({"name": "type", "mode": "once", "steps": [{"text": text}]}, self.output)
        player.press()
        player.wait()
        return {"typed": text}

    def start_bindings(self, params, client):
        with self.lock:
            if self.button_thread and self.button_thread.is_alive():
                return {"running": True}
            self._prepare_layers()
            self.button_stop.clear()
            self.button_thread = threading.Thread(target=self._button_loop, daemon=True)
            self.button_thread.start()
        return {"running": True, "assignments": self.assignments()}

    def stop_bindings(self, params, client):
        self.button_stop.set()
        if self.button_thread:
            self.button_thread.join(timeout=3)
        if self.dpi_shifted:
            self.dpi_shifted = False
            try:
                self._apply_dpi()
            except Exception:
                pass
        return {"running": False}

    def _prepare_layers(self):
        """Read both layers and make a macro player for each macro assignment."""
        library = self._macros()
        self.players, self.gshift_held, self.pressed_with = {}, set(), {}
        self.layers = {layer: self.assignments(layer) for layer in ("base", "gshift")}
        for layer, assigned in self.layers.items():
            for button, entry in assigned.items():
                if entry.get("macro") in library:
                    self.players[(layer, int(button[1:]))] = macros.Player(library[entry["macro"]], self.output)

    def _handle_button(self, button, pressed):
        """Run what a G502 button is assigned to, on press or release.

        The layer is chosen when the button goes down (G-Shift held or not), and
        its release goes to the same assignment even if G-Shift was let go first.
        """
        name = f"G{button}"
        if pressed:
            if button in self.pressed_with:
                return
            layer = "gshift" if self.gshift_held else "base"
            entry = self.layers.get(layer, {}).get(name, {})
            self.pressed_with[button] = (layer, entry)
        else:
            assignment = self.pressed_with.pop(button, None)
            if assignment is None:
                return
            layer, entry = assignment
        player = self.players.get((layer, button))
        if player:
            (player.press if pressed else player.release)()
            return
        if entry.get("system") == "g_shift":
            (self.gshift_held.add if pressed else self.gshift_held.discard)(button)
            return
        if entry.get("unassigned") or entry.get("locked"):
            return
        keys = self._assignment_keys(entry)
        if keys:
            # Held like a keyboard: modifiers then the key on press, reversed on release.
            for code in keys if pressed else reversed(keys):
                self._emit_assignment_key(code, pressed)
            return
        action = entry.get("system")
        # G1-G5 click natively; only act when they were reassigned.
        if action and (entry.get("custom") or not entry.get("native")):
            self._system_action(action, pressed)

    @staticmethod
    def _assignment_keys(entry):
        if "command" in entry:
            return commands.COMMANDS.get(entry["command"], {}).get("keys", ())
        return entry.get("keys", ())

    def _emit_assignment_key(self, code, pressed):
        """Hold a shared modifier or button until its last assignment releases it."""
        holders = self.held_codes[code]
        if pressed:
            if holders == 0:
                self.output.emit(code, 1)
            self.held_codes[code] += 1
        elif holders > 1:
            self.held_codes[code] -= 1
        elif holders == 1:
            self.output.emit(code, 0)
            del self.held_codes[code]

    def _system_action(self, action, pressed):
        """Perform a G HUB "System" assignment for a button press or release."""
        clicks = {
            "primary_click": 0x110,
            "secondary_click": 0x111,
            "middle_click": 0x112,
            "back": 0x113,
            "forward": 0x114,
        }
        if action in clicks:
            self._emit_assignment_key(clicks[action], pressed)
        elif action == "dpi_shift":
            self.dpi_shifted = pressed  # held: shift DPI; released: back to the level
            self._apply_dpi()
        elif not pressed:
            return
        elif action in ("scroll_left", "scroll_right"):
            self.output.emit_rel(REL_HWHEEL, 1 if action == "scroll_right" else -1, action.upper())
        elif action in ("dpi_up", "dpi_down", "dpi_cycle", "dpi_default"):
            count = len(self.settings["g502"]["dpi_levels"])
            if action == "dpi_up":
                self.dpi_index = min(self.dpi_index + 1, count - 1)
            elif action == "dpi_down":
                self.dpi_index = max(self.dpi_index - 1, 0)
            elif action == "dpi_cycle":
                self.dpi_index = (self.dpi_index + 1) % count
            else:
                self.dpi_index = self.settings["g502"]["dpi_default"]
            self._apply_dpi()

    def _button_loop(self):
        product, index = DEVICES["g502"]
        try:
            with hidpp.Device(hidpp.find_hidpp_node(product=product)[0], index) as dev, buttons.ButtonSpy(dev) as spy:
                self.log.add("bindings", running=True)
                while not self.button_stop.is_set():
                    for button, pressed in spy.changes():
                        name = f"G{button}"
                        self.log.add("button", device="g502", button=name, down=pressed)
                        try:
                            self._handle_button(button, pressed)
                        except Exception as error:
                            self.log.add("error", where=name, message=str(error))
        except Exception as error:  # report and stop rather than crash the service
            self.log.add("error", where="bindings", message=str(error))
        finally:
            for player in self.players.values():
                player.stop()
            self._release_held()
            self.log.add("bindings", running=False)

    def _release_held(self):
        """Let go of keys still held by buttons that were down when bindings stopped."""
        for button, (layer, _) in list(self.pressed_with.items()):
            if (layer, button) not in self.players:
                try:
                    self._handle_button(button, False)
                except Exception as error:
                    self.log.add("error", where=f"release G{button}", message=str(error))
        self.pressed_with.clear()
        self.gshift_held.clear()
        for code in reversed(self.held_codes):
            try:
                self.output.emit(code, 0)
            except Exception as error:
                self.log.add("error", where="release bindings", message=str(error))
        self.held_codes.clear()

    def _g512_bindings_loop(self):
        """Reapply G512 diverts after reconnects and release them on reload or exit."""
        product, index = DEVICES["g512"]
        while not self.g512_stop.is_set():
            self.g512_reload.clear()
            stored = self._bindings("g512")
            entries = {
                usage: self.describe(stored[key])
                for key, usage in gkeys.FUNCTION_KEYS.items()
                if key in stored and isinstance(stored[key], (str, dict))
            }
            if not entries:
                self.g512_error = ""
                self.g512_reload.wait(2)
                continue
            try:
                nodes = hidpp.find_hidpp_node(product=product)
                if not nodes:
                    self.g512_error = "G512 is disconnected"
                    self.g512_reload.wait(2)
                    continue
                self._run_g512_bindings(nodes[0], index, entries)
            except (OSError, LookupError, hidpp.HidppError, ValueError) as error:
                message = str(error)
                if message != self.g512_error:
                    self.log.add("error", where="G512 assignments", message=message)
                self.g512_error = message
                self.g512_reload.wait(2)

    def _run_g512_bindings(self, path, index, entries):
        library = self._macros()
        # A separate virtual keyboard keeps G512 cleanup from releasing G502 keys.
        output = LoggedOutput(self.log)
        players = {
            usage: macros.Player(library[entry["macro"]], output)
            for usage, entry in entries.items()
            if entry.get("macro") in library
        }
        names = {usage: key for key, usage in gkeys.FUNCTION_KEYS.items()}

        def dispatch(usage, pressed):
            self.log.add("button", device="g512", button=names[usage], down=pressed)
            if usage in players:
                if pressed:
                    players[usage].press()
                else:
                    players[usage].release(wait=False)
            else:
                keys = self._assignment_keys(entries[usage])
                for code in keys if pressed else reversed(keys):
                    output.emit(code, int(pressed))

        try:
            # Ensure key output is available before diverting native input.
            if players or any(self._assignment_keys(entry) for entry in entries.values()):
                output.device = VirtualInput()
            with (
                hidpp.Device(path, index, sw_id=G512_BINDINGS_SW_ID) as dev,
                gkeys.diverted(dev, index, entries, os.path.dirname(socket_path())) as reports,
            ):
                self.g512_error = ""
                self.g512_running = True
                try:
                    pending, dev.notifications = dev.notifications, []
                    while not self.g512_reload.is_set() and not self.g512_stop.is_set():
                        report = pending.pop(0) if pending else dev.read(0.2)
                        if report == b"":
                            raise OSError("G512 stopped reporting")
                        if report:
                            for usage, pressed in reports.changes(report):
                                dispatch(usage, pressed)
                finally:
                    if reports.active is not None and reports.active not in players:
                        dispatch(reports.active, False)
        finally:
            self.g512_running = False
            for player in players.values():
                player.stop()
            output.close()

    def events(self, params, client):
        kinds = params.get("types")
        return self.log.since(int(params.get("since", 0)), kinds, int(params.get("limit", 500)))

    def report_test_event(self, params, client):
        """The Macro Dev pads post what they received here."""
        self.log.add(
            "testpad",
            **{k: params[k] for k in params if k in ("pad", "kind", "key", "text", "button", "down", "x", "y")},
        )
        return {"ok": True}

    def clear_testpad(self, params, client):
        self.log.add("testpad", kind="cleared")
        return {"ok": True}

    def set_color(self, params, client):
        """Zone effect: color is RRGGBB (fixed), off, cycle, breathing (with rgb) or onboard.
        The G515 runs Cycle as a software animation."""
        with self.lighting_write_lock:
            name = params["device"]
            color, zone = params["color"], params.get("zone", "all")
            self._interrupt_desk(name, client)
            if name == "g515" and color == "cycle":
                if zone not in ("all", "primary"):
                    raise lighting.LightingError("G515 animations apply to the whole keyboard")
                return self.set_effect(
                    {
                        "device": name,
                        "effect": color,
                        "color": params.get("rgb"),
                        "period": params.get("period"),
                        "brightness": params.get("brightness"),
                        "lighting_tab": "presets",
                    },
                    client,
                )
            palette = None
            if "palette" in params:
                requested = params["palette"]
                if (
                    name != "g515"
                    or color != "ripple"
                    or zone not in ("all", "primary")
                    or not isinstance(requested, list)
                    or not 2 <= len(requested) <= 3
                ):
                    raise ValueError("Ripple palettes require two or three colors on the G515")
                if any(not isinstance(value, str) for value in requested):
                    raise ValueError("Ripple palette colors must be RGB hex strings")
                colors = [lighting.parse_color(value) for value in requested]
                if any(len(rgb) != 3 for rgb in colors):
                    raise ValueError("Ripple palette colors must contain three RGB bytes")
                palette = [rgb.hex() for rgb in colors]
            background = params.get("base_color", "")
            if background and (name != "g515" or color != "ripple" or zone not in ("all", "primary")):
                raise ValueError("A Ripple base color requires the G515")
            if background:
                background = base_color(background).hex()
            self._stop_animation(name)
            if palette or background:
                colors = palette or [lighting.parse_color(params.get("rgb") or "ffffff").hex()]
                self._start_animation(name, {"effect": "ripple", "palette": colors, "base_color": background})
            else:
                with self.light_locks[name], self._open_light(name) as dev:
                    light = lighting.Lighting(dev)
                    if color == "off":
                        light.off(zone)
                    elif color == "cycle":
                        light.cycle(int(params.get("period", 8000)), int(params.get("brightness", 100)), zone)
                    elif color == "breathing":
                        breathe = light.g515_breathe if name == "g515" else light.breathe
                        breathe(
                            lighting.parse_color(params.get("rgb") or "ffffff"),
                            int(params.get("period", 4000)),
                            int(params.get("brightness", 100)),
                            zone,
                        )
                    elif color == "onboard":
                        light.release_control()
                    elif name == "g515" and color == "ripple":
                        light.g515_ripple(lighting.parse_color(params.get("rgb") or "ffffff"), zone)
                    elif name == "g512" and color in lighting.G512_EFFECT_PRESETS:
                        light.g512_preset(color, zone)
                    else:
                        light.fixed(lighting.parse_color(color), zone)
            if client != "restore":
                state = self.lighting_state.setdefault(name, {})
                state["mode"] = "preset"
                effect = {k: params[k] for k in ("color", "rgb", "period", "brightness") if k in params}
                if palette:
                    effect["palette"] = palette
                if background:
                    effect["base_color"] = background
                zones = state.setdefault("zones", {})
                if zone == "all":
                    zones.clear()
                zones[zone] = effect
                self._save_lighting()
            self.log.add("lighting", device=name, color=color, zone=zone, source=client)
            return {"ok": True}

    def sync_lighting(self, params, client):
        """Apply a preset and its options to all connected devices."""
        color = params["color"]
        preset = {"zone": "all", "color": color}
        if color in ("cycle", "breathing"):
            effect = animations.normalize(
                {
                    "effect": color,
                    "color": params.get("rgb"),
                    "period": params.get("period"),
                    "brightness": params.get("brightness"),
                }
            )
            if effect["period"] < (1000 if color == "cycle" else 500):
                raise ValueError("Period is below the minimum for this hardware preset")
            preset.update(period=effect["period"], brightness=effect["brightness"])
            if color == "breathing":
                preset["rgb"] = effect["color"]
        elif color != "off":
            preset["color"] = lighting.parse_color(color).hex()
        applied, failed = {}, {}
        with self.profiles.lock, self.lighting_write_lock:
            for name, connected in self.devices({}, client).items():
                if not connected:
                    continue
                try:
                    self.set_color({"device": name, **preset}, client)
                except (OSError, LookupError, hidpp.HidppError, lighting.LightingError) as error:
                    failed[name] = str(error)
                else:
                    applied[name] = self.lighting_state.get(name, {})
        return {"applied": applied, "failed": failed}

    def get_lighting(self, params, client):
        """Zones, effects, key layout and current key colours for the editor."""
        name = params["device"]
        result = {
            "device": name,
            "zones": [],
            "per_key": False,
            "layout": [],
            "frame": {},
            "state": self.lighting_state.get(name, {}),
        }
        with self.light_locks[name], self._open_light(name) as dev:
            light = lighting.Lighting(dev)
            result["zones"] = [{"zone": z, "name": n, "effects": sorted(e)} for z, n, e in light.zones()]
            result["per_key"] = bool(light.key_feature or light.key_v2_feature)
            result["zone_effects"] = bool(light.zone_feature)  # 8070: cycle and breathing in hardware
            if light.key_feature:
                result["frame"] = {str(k): v.hex() for k, v in light.read_keys().items()}
        if result["per_key"]:
            result["layout"] = layouts.layout(name)
            result["animations"] = {e: animations.DEFAULTS[e] for e in animations.EFFECTS}
            if self.desk_session or result["state"].get("mode") == "animation" or not result["frame"]:
                result["frame"] = self.desired_frame(name)
        return result

    def set_keys(self, params, client):
        """Set a whole per-key frame: {"device": ..., "frame": {"41": "ff0000", ...}}."""
        with self.lighting_write_lock:
            name = params["device"]
            frame = {int(k): lighting.parse_color(v) for k, v in params["frame"].items()}
            self._interrupt_desk(name, client)
            self._stop_animation(name)
            with self.light_locks[name], self._open_light(name) as dev:
                light = lighting.Lighting(dev)
                if light.key_feature:
                    light.off("all")
                    current = light.read_keys()
                    current.update({k: v for k, v in frame.items() if k in current})
                    light.write_frame(current)
                    frame = current
                else:
                    # The G515 can't report its colours, so the service keeps the
                    # whole frame and always sends all of it.
                    full = {int(k): bytes.fromhex(v) for k, v in self.desired_frame(name).items()}
                    full.update(frame)
                    light.keys(full)
                    frame = full
            if client != "restore":
                self.lighting_state[name] = {"mode": "freestyle", "frame": {str(k): v.hex() for k, v in frame.items()}}
                self._save_lighting()
            self.log.add("lighting", device=name, color=f"{len(frame)} keys", zone="keys", source=client)
            return {"ok": True}

    def set_effect(self, params, client):
        """Software animation on a per-key keyboard: {"device": "g515", "effect": "wave",
        "period": 4000, "brightness": 100, "direction": "right"}. Effects: breathing
        (color), cycle, wave (direction), starlight (color, background)."""
        with self.lighting_write_lock:
            name = params["device"]
            if name not in layouts.LAYOUTS and (name != "g502" or params.get("effect") != "audio"):
                raise ValueError("Only Audio Visualizer is supported on the G502")
            spec = normalize_audio(params) if params.get("effect") == "audio" else animations.normalize(params)
            self._interrupt_desk(name, client)
            animator = self.animators.get(name)
            if animator and animator.animation.spec["effect"] not in ("audio", "ripple") and spec["effect"] != "audio":
                animator.update(animations.Animation(spec, layouts.layout(name), animator.animation.extra))
                if client != "restore":
                    if animator.activity:
                        animator.activity.mark_active()
                    if animator.paused:
                        animator.resume(select=True)
            else:
                self._stop_animation(name)
                self._start_animation(name, spec)
            if client != "restore":
                tab = (
                    "presets"
                    if name == "g515" and spec["effect"] == "cycle" and params.get("lighting_tab") == "presets"
                    else "animations"
                )
                self.lighting_state[name] = {"mode": "animation", "animation": spec, "lighting_tab": tab}
                self._save_lighting()
            self.log.add("lighting", device=name, color=f"animation {spec['effect']}", zone="keys", source=client)
            return {"ok": True, **spec}

    def lighting_frame(self, params, client):
        """Return the latest rendered colors without querying hardware."""
        return self.desired_frame(params["device"])

    def _interrupt_desk(self, name, client):
        if name in layouts.LAYOUTS and self.desk_calibrating.is_set():
            raise RuntimeError("Camera calibration is in progress")
        if client != "restore" and self.desk_session and name in self.desk_session.devices():
            devices = self.desk_session.devices()
            self._close_desk()
            self.restore_lighting(devices - {name})

    def _close_desk(self):
        session, self.desk_session = self.desk_session, None
        if session:
            session.close()

    def desk_status(self, params, client):
        """Report the current desk session and saved mode."""
        with self.lighting_write_lock:
            session = self.desk_session
            return {
                "running": session is not None,
                "connected": sorted(session.boards.intersection(session.devices()) if session else []),
                "settings": session.settings if session else desk_config.load_config(),
                "audio_error": session.error if session else "",
            }

    def desk_start(self, params, client):
        """Start or hot-switch the linked keyboard visualizer."""
        from .calibration_profile import load_profile
        from .desk_output import DeskOutput
        from .desk_session import DeskSession

        with self.lighting_write_lock:
            if self.desk_calibrating.is_set():
                raise RuntimeError("Camera calibration is in progress")
            changes = {key: params[key] for key in desk_config.DEFAULTS if key in params}
            settings = desk_config.normalize_config({**desk_config.load_config(), **changes})
            if params.get("profile"):
                path = Path(params["profile"]).expanduser()
            else:
                path = getattr(self.desk_session, "profile_path", None) or desk_config.calibration_path()
            calibration = load_profile(path) if params.get("profile") or path.exists() else None
            desk_config.save_config(settings)
            link_mouse = settings["mode"] == "dual-link"
            if self.desk_session:
                was_linked = "g502" in self.desk_session.devices()
                if link_mouse and not was_linked:
                    self._stop_animation("g502")
                self.desk_session.update(settings, calibration)
                if was_linked and not link_mouse:
                    self.restore_lighting({"g502"})
            else:
                devices = set(layouts.LAYOUTS)
                if link_mouse:
                    devices.add("g502")
                for name in devices:
                    self._stop_animation(name)
                output = DeskOutput(locks=self.light_locks)
                self.desk_session = DeskSession(
                    output,
                    settings,
                    calibration,
                    lambda error: self.log.add("error", where="desk visualizer", message=error),
                )
            self.desk_session.profile_path = path
            return self.desk_status({}, client)

    def desk_stop(self, params, client):
        """Stop the desk visualizer and recover the saved per-board lighting."""
        with self.lighting_write_lock:
            if self.desk_session:
                devices = self.desk_session.devices()
                self._close_desk()
                self.restore_lighting(devices)
            return self.desk_status({}, client)

    def desk_cancel_calibration(self, params, client):
        """Ask an active camera scan to stop at the next LED step."""
        self.desk_calibration_cancel.set()
        return {"cancelled": self.desk_calibrating.is_set()}

    def desk_calibrate(self, params, client):
        """Measure the connected keyboards and write a calibration profile."""
        from .calibration_profile import save_profile
        from .camera_calibration import calibrate
        from .desk_output import DeskOutput

        if client == "mcp":
            raise PermissionError("Run camera calibration with the local CLI")
        with self.lighting_write_lock:
            if self.desk_calibrating.is_set():
                raise RuntimeError("Camera calibration is already in progress")
            output = DeskOutput(locks=self.light_locks)
            connected = output.discover().intersection(layouts.LAYOUTS)
            if not connected:
                raise RuntimeError("No supported keyboards are connected")
            self.desk_calibration_cancel.clear()
            self.desk_calibrating.set()
            self.desk_calibration_done.clear()
            self.desk_calibration_output = output
            previous = self.desk_session
            self._close_desk()
            if previous and "g502" in previous.devices():
                self.restore_lighting({"g502"})
            for name in connected:
                self._stop_animation(name)

        def send(frames):
            if self.desk_calibration_cancel.is_set():
                raise RuntimeError("Camera calibration was cancelled")
            for board, frame in frames.items():
                output.send(board, frame)

        path = Path(params["profile"]).expanduser() if params.get("profile") else desk_config.calibration_path()
        try:
            keys = {name: [key["usage"] for key in layouts.layout(name)] for name in sorted(connected)}
            profile = calibrate(params.get("camera", 0), keys, send)
            save_profile(path, profile)
            return {"profile": str(path), "keys": {name: len(p) for name, p in profile.positions.items()}}
        finally:
            try:
                output.restore()
            finally:
                with self.lighting_write_lock:
                    self.desk_calibrating.clear()
                    self.desk_calibration_output = None
                    try:
                        if not self.keeper_stop.is_set():
                            if previous:
                                previous_settings = dict(previous.settings)
                                if previous.profile_path.exists():
                                    previous_settings["profile"] = str(previous.profile_path)
                                self.desk_start(previous_settings, client)
                            else:
                                self.restore_lighting(connected)
                    finally:
                        self.desk_calibration_done.set()

    def shutdown_desk(self):
        """Release visualizer resources during service shutdown."""
        self.desk_calibration_cancel.set()
        self.keeper_stop.set()
        if not self.desk_calibration_done.wait(4):
            output = self.desk_calibration_output
            if output:
                output.restore()
        with self.lighting_write_lock:
            self._close_desk()

    # ----- settings, clients and device settings -------------------------------
    def get_settings(self, params, client):
        return self.settings

    def set_setting(self, params, client):
        """{"section": "mcp", "key": "enabled", "value": true}"""
        section, key, value = params["section"], params["key"], params["value"]
        if client == "mcp" and section == "mcp":
            raise PermissionError("MCP clients can't change MCP access")
        if (section, key) == ("g515", "inactivity"):
            return {"inactivity": self.set_inactivity(value, client)}
        if (section, key) == ("g515", "game_mode_extra_keys"):
            return {key: self.set_game_mode({"device": "g515", "keys": value}, client)["keys"]}
        if section not in DEFAULT_SETTINGS or key not in DEFAULT_SETTINGS[section]:
            raise KeyError(f"unknown setting {section}.{key}")
        self.settings[section][key] = value
        self._save_settings()
        self.log.add("settings", section=section, key=key, value=value, source=client)
        return self.settings[section]

    def list_clients(self, params, client):
        with self.clients_lock:
            return [
                {
                    "kind": c["kind"],
                    "name": c["name"],
                    "connected": round(c["since"]),
                    "calls": c["calls"],
                    "last_call": c["last"],
                }
                for c in self.clients.values()
            ]

    def _restore_inactivity(self):
        timers = self.settings["g515"]["inactivity"]
        if timers is None or not self.devices({}, "restore")["g515"]:
            return
        try:
            self.set_inactivity(timers, "restore")
        except Exception as error:
            self.log.add("error", where="restore g515 inactivity", message=str(error))

    def set_inactivity(self, params, client):
        timers = {key: params[key] for key in ("dim_after", "off_after")}
        if any(type(value) is not int for value in timers.values()):
            raise ValueError("Inactivity timers must use whole seconds")
        with self.light_locks["g515"], self._open_light("g515") as dev:
            lighting.Lighting(dev).set_inactivity(**timers)
            if client != "restore":
                self.settings["g515"]["inactivity"] = timers
                self._save_settings()
        self.log.add("settings", section="g515", key="inactivity", value=timers, source=client)
        return timers

    def _add_battery_estimate(self, battery):
        percent = battery["percent"]
        now = time.monotonic()
        if battery["charging"] or not 0 <= percent <= 100:
            self._g515_battery_sample = None
            return
        sample = self._g515_battery_sample
        if sample is None or percent > sample[1]:
            self._g515_battery_sample = (now, percent)
            return
        elapsed, drop = now - sample[0], sample[1] - percent
        if elapsed >= 1800 and drop >= 2:
            battery["estimated_hours"] = round(elapsed * percent / (drop * 3600), 1)

    def device_info(self, params, client):
        name = params["device"]
        with self.light_locks[name], self._open(name) as dev:
            info = device_settings.read_all(dev)
            if name == "g502":
                try:
                    info["dpi_lighting_always_on"] = device_settings.dpi_lighting_always_on(dev)
                except (LookupError, ValueError, hidpp.HidppError):
                    pass
            if name in ("g512", "g515"):
                try:
                    info["startup_effect_enabled"] = lighting.Lighting(dev).startup_effect_enabled()
                except (OSError, hidpp.HidppError, lighting.LightingError) as error:
                    info.setdefault("errors", {})["startup_effect_enabled"] = str(error)
            if name == "g515":
                if "battery" in info:
                    self._add_battery_estimate(info["battery"])
                try:
                    info["inactivity"] = lighting.Lighting(dev).get_inactivity()
                except (OSError, hidpp.HidppError, lighting.LightingError) as error:
                    info.setdefault("errors", {})["inactivity"] = str(error)
        if "dpi_range" in info:
            info["dpi_range"] = list(info["dpi_range"])
        if name == "g502":
            info["dpi_levels"] = self.settings["g502"]
            info["dpi_index"] = self.dpi_index
        return info

    def set_startup_effect(self, params, client):
        name, enabled = params["device"], params["enabled"]
        if name not in ("g512", "g515"):
            raise ValueError("Startup effect is supported on the G512 and G515")
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        with self.light_locks[name], self._open(name) as dev:
            state = lighting.Lighting(dev).set_startup_effect(enabled)
        self.log.add("settings", section=name, key="startup_effect_enabled", value=state, source=client)
        return {"enabled": state}

    def set_dpi_lighting(self, params, client):
        enabled = params["enabled"]
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        with self.light_locks["g502"], self._open("g502") as dev:
            state = device_settings.set_dpi_lighting_always_on(dev, enabled)
        self.log.add("settings", section="g502", key="dpi_lighting_always_on", value=state, source=client)
        return {"enabled": state}

    def set_dpi_levels(self, params, client):
        """{"levels": [800, 1600], "default": 0, "shift": 400}; applies the default level."""
        levels = [int(v) for v in params.get("levels", self.settings["g502"]["dpi_levels"])]
        if not 1 <= len(levels) <= 5 or any(not 100 <= v <= 25600 for v in levels):
            raise ValueError("1 to 5 levels, each 100-25600 DPI")
        g502 = self.settings["g502"]
        g502["dpi_levels"] = levels
        g502["dpi_default"] = max(0, min(int(params.get("default", g502["dpi_default"])), len(levels) - 1))
        g502["dpi_shift"] = int(params.get("shift", g502["dpi_shift"]))
        self._save_settings()
        self.dpi_index, self.dpi_shifted = g502["dpi_default"], False
        return {"dpi": self._apply_dpi(), **g502}

    def set_dpi(self, params, client):
        """Set the current DPI level by index (as DPI up/down would)."""
        self.dpi_index = int(params["level"])
        self.dpi_shifted = False
        return {"dpi": self._apply_dpi(), "level": self.dpi_index}

    def set_report_rate(self, params, client):
        name, hz = params.get("device", "g502"), int(params["hz"])
        with self._open(name) as dev:
            hz = device_settings.set_report_rate(dev, hz)
        if name == "g502":
            self.settings["g502"]["report_rate"] = hz
            self._save_settings()
        self.log.add("settings", section=name, key="report_rate", value=hz, source=client)
        return {"report_rate": hz}

    def set_fn_inversion(self, params, client):
        with self._open("g512") as dev:
            device_settings.set_fn_inversion(dev, bool(params["enabled"]))
            return device_settings.get_fn_inversion(dev)

    def set_onboard_mode(self, params, client):
        """G502 on-board memory mode. On, the mouse runs its stored profile and
        LogiMagic's bindings, DPI levels and lighting stop applying."""
        on = bool(params["enabled"])
        if on:
            self.stop_bindings({}, client)
            self._release_dpi_indicator()
        with self._open("g502") as dev:
            device_settings.set_onboard_mode(
                dev, device_settings.ONBOARD_MODE_ONBOARD if on else device_settings.ONBOARD_MODE_HOST
            )
        if not on:
            self.restore_settings()
        return {"onboard": on}

    def _release_dpi_indicator(self):
        if not self._dpi_indicator_claimed:
            return
        try:
            with self.light_locks["g502"], self._open("g502") as dev:
                device_settings.set_dpi_indicator_software_control(dev, False)
                self._dpi_indicator_claimed = False
        except (OSError, LookupError, hidpp.HidppError) as error:
            self.log.add("error", where="release g502 DPI indicator", message=str(error))

    def _g512_assignments(self):
        saved = self._bindings("g512")
        return {
            key: (
                {**self.describe(saved[key]), "custom": True}
                if isinstance(saved.get(key), (str, dict))
                else {"label": key, "custom": False}
            )
            for key in gkeys.FUNCTION_KEYS
        }

    def get_assignments(self, params, client):
        """Mouse layers, keyboard assignments and libraries."""
        return {
            "buttons": self.assignments(),
            "gshift": self.assignments("gshift"),
            "g512": self._g512_assignments(),
            "actions": SYSTEM_ACTIONS,
            "system_groups": SYSTEM_GROUPS,
            "commands": commands.COMMANDS,
            "command_groups": commands.COMMAND_GROUPS,
            "key_names": {str(k): v for k, v in commands.KEY_LABELS.items()},
            "keyboard": commands.keyboard(),
            "macros": sorted(self._macros()),
        }

    def assign(self, params, client):
        """Assign a G502 button or a G512 function key."""
        device = params.get("device", "g502")
        if device not in ("g502", "g512"):
            raise ValueError("assignments support G502 and G512")
        with self._macro_file_lock, self.profiles.lock, self.assign_lock:
            button = str(params["button"]).upper()
            if device == "g512":
                return self._assign_g512(button, params, client)
            return self._assign(button, params, client)

    def _assignment_value(self, params):
        if params.get("default"):
            return None
        if "macro" in params:
            if params["macro"] not in self._macros():
                raise KeyError(f"no macro named {params['macro']!r}")
            return params["macro"]
        if "command" in params:
            if params["command"] not in commands.COMMANDS:
                raise KeyError(f"unknown command {params['command']!r}; see get_assignments")
            return {"command": params["command"]}
        if "keys" in params:
            keys = params["keys"]
            if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_KEYS:
                raise ValueError(f"keys is a list of 1 to {MAX_KEYS} Linux key codes")
            if any(type(k) is not int or k not in KEY_CODES for k in keys) or len(set(keys)) != len(keys):
                raise ValueError("keys must be different Linux key codes from 1 to 255")
            return {"keys": keys}
        if params.get("system") in SYSTEM_ACTIONS:
            return {"system": params["system"]}
        raise ValueError("give macro, command, keys, system or default")

    def _assign_g512(self, key, params, client):
        if key not in gkeys.FUNCTION_KEYS:
            raise ValueError("G512 assignments use F1–F12")
        if params.get("layer", "base") != "base":
            raise ValueError("G512 assignments support the Default layer")
        value = self._assignment_value(params)
        if isinstance(value, dict) and value.get("system", "none") != "none":
            raise ValueError("G512 accepts commands, keys, macros or Disable")
        bindings = self._bindings("g512")
        if value is None:
            bindings.pop(key, None)
        else:
            bindings[key] = value
        self._save_bindings(bindings, "g512")
        self.g512_reload.set()
        self.log.add("bindings", device="g512", running=self.g512_running, button=key, source=client)
        return self._g512_assignments()[key]

    def _assign(self, button, params, client):
        layer = params.get("layer", "base")
        if layer not in ("base", "gshift"):
            raise ValueError("layer is base or gshift")
        if button not in G502_DEFAULTS:
            raise KeyError("buttons are G1 to G11")
        bindings = self._bindings(layer)
        base = self._bindings("base")
        if layer == "gshift" and base.get(button) == {"system": "g_shift"} and not params.get("default"):
            raise ValueError(f"{button} holds G-Shift; change it on the Default layer first")
        value = self._assignment_value(params)
        if value is None:
            bindings.pop(button, None)
        if value == {"system": "g_shift"} and layer == "gshift":
            raise ValueError("G-Shift can only be assigned on the Default layer")
        if value is not None:
            if button in ("G1", "G2") and not (
                isinstance(value, dict) and "system" in value and value["system"] != "g_shift"
            ):
                raise ValueError("G1 and G2 keep their native clicks and accept additional System assignments")
            bindings[button] = value
        if layer == "base" and value == {"system": "g_shift"}:
            # One G-Shift button, as in G HUB: its old place is disabled.
            for other, old in list(bindings.items()):
                if other != button and old == {"system": "g_shift"}:
                    bindings[other] = {"system": "none"}
        self._save_bindings(bindings, layer)
        if layer == "base" and value == {"system": "g_shift"}:
            shifted = self._bindings("gshift")
            if shifted.pop(button, None) is not None:
                self._save_bindings(shifted, "gshift")
        self.log.add(
            "bindings",
            running=bool(self.button_thread and self.button_thread.is_alive()),
            button=button,
            layer=layer,
            source=client,
        )
        if self.button_thread and self.button_thread.is_alive():
            self.stop_bindings({}, client)
            self.start_bindings({}, client)
        return self.assignments(layer)[button]

    # ----- profiles -----------------------------------------------------------
    def get_profiles(self, params, client):
        return self.profiles.summary()

    def switch_profile(self, params, client):
        return self.profiles.switch(params["name"], client)

    def create_profile(self, params, client):
        return self.profiles.create(params["name"], params.get("apps", []), params.get("copy_from"))

    def delete_profile(self, params, client):
        return self.profiles.delete(params["name"])

    def rename_profile(self, params, client):
        return self.profiles.rename(params["name"], params["new_name"])

    def set_profile_apps(self, params, client):
        return self.profiles.set_apps(params["name"], params.get("apps", []))

    def set_profile_options(self, params, client):
        return self.profiles.set_options(params.get("auto_switch"), params.get("persistent"))

    def list_windows(self, params, client):
        return self.profiles.open_windows()

    def lighting_state(self, params, client):
        return self.lighting_state

    # ----- G512 Game Mode (4522) ------------------------------------------------
    # The keyboard keeps the disabled-key list; its own Game Mode key switches
    # the list on and off, and the host can neither read the list nor read or
    # set that switch. So LogiMagic saves the list and writes it whole.
    # "enabled" is LogiMagic's own switch: off, the keyboard gets an empty list.
    def _game_mode_device(self, params):
        name = params.get("device", "g512")
        if name not in ("g512", "g515"):
            raise ValueError("Game Mode is available on G512 and G515")
        return name

    def _restore_g515_game_mode(self):
        keys = self.settings["g515"]["game_mode_extra_keys"]
        if keys is None or not hidpp.find_hidpp_node(product=DEVICES["g515"][0]):
            return
        try:
            with self.light_locks["g515"], self._open("g515", sw_id=GAME_MODE_SW_ID) as dev:
                game_mode.apply_g515(dev, keys)
        except (LookupError, OSError, ValueError, hidpp.HidppError) as error:
            self.log.add("error", where="restore g515 game mode", message=str(error))

    def _write_game_mode(self, name):
        g512 = self.settings["g512"]
        keys = g512["game_mode_keys"] if g512["game_mode_enabled"] else []
        with self.light_locks[name], self._open(name, sw_id=GAME_MODE_SW_ID) as dev:
            game_mode.apply(dev, keys)
        self.log.add(
            "settings",
            section=name,
            key="game_mode",
            value=f"{len(keys)} keys disabled" if g512["game_mode_enabled"] else "off",
        )

    def _restore_game_mode(self):
        """The list is lost when the keyboard loses power, so write it at start."""
        if not hidpp.find_hidpp_node(product=DEVICES["g512"][0]):
            return
        try:
            self._write_game_mode("g512")
        except Exception as error:
            self.log.add("error", where="restore g512 game mode", message=str(error))

    def get_game_mode(self, params, client):
        name = self._game_mode_device(params)
        if name == "g515":
            return {
                "device": name,
                "keys": self.settings[name]["game_mode_extra_keys"] or [],
                "default_keys": [],
                "editable": list(game_mode.G515_EDITABLE),
                "locked_defaults": [0xE3, 0xE7, 0x65],
                "enabled": True,
                "connected": self.devices({}, client)[name],
            }
        g512 = self.settings["g512"]
        result = {
            "device": name,
            "keys": sorted(g512["game_mode_keys"]),
            "default_keys": list(game_mode.DEFAULT_KEYS),
            "enabled": g512["game_mode_enabled"],
            "max_keys": None,
            "connected": False,
            "note": "The keyboard's Game Mode key turns the list on and off; the host can't read or set that switch.",
        }
        try:
            with self.light_locks[name], self._open(name, sw_id=GAME_MODE_SW_ID) as dev:
                result["max_keys"] = game_mode.capabilities(dev)
            result["connected"] = True
        except Exception:
            pass
        return result

    def set_game_mode(self, params, client):
        """{"device": "g512", "keys": [0xE3, 0x39], "enabled": true} or {"default": true}.
        keys are HID keyboard usages (decimal or "0x.." strings); each part is optional."""
        name = self._game_mode_device(params)
        if name == "g515":
            if params.get("enabled") is False:
                raise ValueError("G515 keeps the default Game Mode controls")
            if "keys" not in params and not params.get("default"):
                return self.get_game_mode(params, client)
            keys = (
                []
                if params.get("default")
                else sorted({int(key, 0) if isinstance(key, str) else int(key) for key in params["keys"]})
            )
            if any(key not in game_mode.G515_EDITABLE for key in keys):
                raise ValueError("Only Caps Lock and F12 can currently be customized on G515")
            with self.light_locks[name], self._open(name, sw_id=GAME_MODE_SW_ID) as dev:
                game_mode.apply_g515(dev, keys)
                self.settings[name]["game_mode_extra_keys"] = keys
                self._save_settings()
            return self.get_game_mode(params, client)
        g512 = self.settings["g512"]
        if params.get("default"):
            g512["game_mode_keys"] = list(game_mode.DEFAULT_KEYS)
        elif "keys" in params:
            keys = sorted({int(k, 0) if isinstance(k, str) else int(k) for k in params["keys"]})
            bad = [k for k in keys if not game_mode.valid_usage(k)]
            if bad:
                raise ValueError(f"not keyboard usages (0x04-0xE7): {bad}")
            if len(keys) > 255:
                raise ValueError("at most 255 keys")
            g512["game_mode_keys"] = keys
        if "enabled" in params:
            g512["game_mode_enabled"] = bool(params["enabled"])
        self._save_settings()
        self._write_game_mode(name)
        return self.get_game_mode({"device": name}, client)

    # ----- end of G512 Game Mode -------------------------------------------------

    # ===== macro editor: save, rename, duplicate and delete macros =========
    # The window's macro editor and MCP clients write macros.json through
    # these methods. Bindings follow renames and deletes, and running
    # bindings reload so a saved macro takes effect at once.
    _macro_file_lock = threading.Lock()

    def _macro_file(self):
        return os.path.join(config_dir(), "macros.json")

    def _read_macro_list(self):
        try:
            with open(self._macro_file()) as f:
                return json.load(f).get("macros", [])
        except FileNotFoundError:
            return []

    def _reload_bindings(self, client):
        self.g512_reload.set()
        if self.button_thread and self.button_thread.is_alive():
            self.stop_bindings({}, client)
            self.start_bindings({}, client)

    def _rebind(self, old, new):
        """Update references in all live layers and saved profiles."""

        def rewrite(data):
            changed = set()
            for section in LAYERS.values():
                bindings = data.get(section, {})
                for button, value in tuple(bindings.items()):
                    if value == old:
                        if new is None:
                            del bindings[button]
                        else:
                            bindings[button] = new
                        changed.add(button)
            return changed

        return self.profiles.rewrite_bindings(rewrite)

    def save_macro(self, params, client):
        """{"macro": {...}, "old_name": "..."}: create or replace a macro.
        With old_name, the macro is renamed and its bindings follow."""
        macro = macros.check(params.get("macro"))
        old_name = params.get("old_name") or macro["name"]
        with self._macro_file_lock, self.profiles.lock:
            items = self._read_macro_list()
            names = [m.get("name") for m in items]
            previous = items[names.index(old_name)] if old_name in names else {}
            if client == "mcp" and macros.launches(macro) and macros.launches(macro) != macros.launches(previous):
                # A launch step runs a program on a button press: only the person adds one.
                raise PermissionError("agents can't add or change Launch application steps; use the LogiMagic window")
            if macro["name"] != old_name and macro["name"] in names:
                raise ValueError(f"a macro named {macro['name']!r} already exists")
            if old_name in names:
                items[names.index(old_name)] = macro
            else:
                items.append(macro)
            macros.save(self._macro_file(), items)
            rebound = self._rebind(old_name, macro["name"]) if old_name != macro["name"] else []
            self._reload_bindings(client)
        self.log.add("macro", name=macro["name"], action="saved", source=client)
        return {
            "saved": macro,
            "renamed_from": old_name if old_name != macro["name"] else None,
            "bindings_updated": rebound,
        }

    def delete_macro(self, params, client):
        """{"name": "..."}: delete a macro and unassign the buttons that played it."""
        name = params.get("name")
        with self._macro_file_lock, self.profiles.lock:
            items = self._read_macro_list()
            kept = [m for m in items if m.get("name") != name]
            if len(kept) == len(items):
                raise KeyError(f"no macro named {name!r}")
            macros.save(self._macro_file(), kept)
            unbound = self._rebind(name, None)
            self._reload_bindings(client)
        self.log.add("macro", name=name, action="deleted", source=client)
        return {"deleted": name, "buttons_unassigned": unbound}

    MACRO_EDITOR_METHODS = {"save_macro": save_macro, "delete_macro": delete_macro}
    # ===== end macro editor ================================================

    METHODS = {
        "status": status,
        "devices": devices,
        "allow_input": allow_input,
        "list_macros": list_macros,
        "run_macro": run_macro,
        "send_click": send_click,
        "type_text": type_text,
        "start_bindings": start_bindings,
        "stop_bindings": stop_bindings,
        "events": events,
        "report_test_event": report_test_event,
        "clear_testpad": clear_testpad,
        "set_color": set_color,
        "get_lighting": get_lighting,
        "set_keys": set_keys,
        "lighting_state": lighting_state,
        "sync_lighting": sync_lighting,
        "set_inactivity": set_inactivity,
        "set_effect": set_effect,
        "lighting_frame": lighting_frame,
        "desk_status": desk_status,
        "desk_start": desk_start,
        "desk_stop": desk_stop,
        "desk_calibrate": desk_calibrate,
        "desk_cancel_calibration": desk_cancel_calibration,
        "get_settings": get_settings,
        "set_setting": set_setting,
        "list_clients": list_clients,
        "device_info": device_info,
        "set_dpi_levels": set_dpi_levels,
        "set_dpi": set_dpi,
        "set_dpi_lighting": set_dpi_lighting,
        "set_startup_effect": set_startup_effect,
        "set_report_rate": set_report_rate,
        "set_fn_inversion": set_fn_inversion,
        "set_onboard_mode": set_onboard_mode,
        "get_assignments": get_assignments,
        "assign": assign,
        "get_profiles": get_profiles,
        "switch_profile": switch_profile,
        "create_profile": create_profile,
        "delete_profile": delete_profile,
        "rename_profile": rename_profile,
        "set_profile_apps": set_profile_apps,
        "set_profile_options": set_profile_options,
        "list_windows": list_windows,
        # G512 Game Mode
        "get_game_mode": get_game_mode,
        "set_game_mode": set_game_mode,
        **MACRO_EDITOR_METHODS,
    }

    def call(self, method, params, client):
        handler = self.METHODS.get(method)
        if handler is None:
            raise KeyError(f"unknown method {method!r}")
        return handler(self, params or {}, client)
