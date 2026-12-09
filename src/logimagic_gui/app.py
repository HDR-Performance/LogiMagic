"""LogiMagic window (PySide6 + Qt Quick).

The window is a client of the LogiMagic service. The Macro Dev tab records
what its keyboard and mouse pads receive and reports it to the service, so
the CLI and MCP clients can compare what a macro sent with what arrived.
"""

import collections
import datetime
import json
import os
import shlex
import subprocess
import sys
import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from logimagic_core import animations, commands, layouts, lighting, macro_editor, macros, mcp_server, service
from logimagic_core.audio_visualizer import normalize_audio

QML_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "qml")
MOUSE_NAMES = {1: "Left", 2: "Right", 4: "Middle", 8: "Back", 16: "Forward"}
DEVICE_NAMES = {"g502": "G502 HERO", "g512": "G512", "g515": "G515 LS TKL"}


def _cli_command(command: str) -> list[str]:
    checkout = os.path.dirname(os.path.dirname(os.path.dirname(QML_DIR)))
    launcher = os.path.join(checkout, "logimagic")
    if os.path.isfile(launcher) and os.path.isfile(os.path.join(checkout, "pyproject.toml")):
        return [sys.executable, launcher, command]
    return [sys.executable, "-m", "logimagic_core.cli", command]


def describe(event):
    t = datetime.datetime.fromtimestamp(event["t"]).strftime("%H:%M:%S.%f")[:-3]
    kind = event["type"]
    if kind == "button":
        text = f"{event['device'].upper()} {event['button']} {'down' if event['down'] else 'up'}"
    elif kind == "output":
        text = f"sent {event['key']} {'down' if event['down'] else 'up'}"
    elif kind == "testpad":
        if event.get("kind") == "cleared":
            text = "test pads cleared"
        elif event.get("pad") == "keyboard":
            text = f"key pad got {event.get('key')} {'down' if event.get('down') else 'up'}"
        else:
            text = f"mouse pad got {event.get('button')} {'down' if event.get('down') else 'up'}"
    elif kind == "macro":
        text = f"macro {event['name']} {event['action']} ({event.get('source', '')})"
    elif kind == "test_input":
        text = "test input on" if event["allowed"] else "test input off"
    elif kind == "bindings":
        text = "button bindings running" if event["running"] else "button bindings stopped"
    elif kind == "lighting":
        text = f"{event['device']} lighting {event['color']}"
    elif kind == "keeper":
        text = f"{event['device']} reported {event['event']}"
    elif kind == "dpi":
        text = f"DPI {event['dpi']}" + (" (shift)" if event.get("shifted") else f" (level {event['level'] + 1})")
    elif kind == "settings":
        text = f"{event['section']} {event['key']} = {event['value']}"
    else:
        text = f"{kind}: {event.get('message', '')}"
    return {"time": t, "type": kind, "text": text}


class Backend(QObject):
    changed = Signal()
    eventsChanged = Signal()
    padsChanged = Signal()
    runFinished = Signal(str)
    lightingChanged = Signal()
    lightingLoaded = Signal()
    _lightingLoaded = Signal("QVariant")
    infoChanged = Signal()
    assignChanged = Signal()
    settingsChanged = Signal()
    mcpTestChanged = Signal()
    profilesChanged = Signal()
    windowsChanged = Signal()
    gameModeChanged = Signal()
    _done = Signal(str, "QVariant")
    editorChanged = Signal()
    macroEditorRequested = Signal(str)

    def __init__(self):
        super().__init__()
        self._status = {}
        self._events = collections.deque(maxlen=300)
        self._seq = 0
        self._key_text = ""
        self._key_count = 0
        self._mouse_counts = {name: 0 for name in MOUSE_NAMES.values()}
        self._press_times = collections.deque(maxlen=400)
        self._burst = {"clicks": 0, "rate": 0.0}
        self._run_state = ""
        self._macros = []
        self._child = None
        self._lock = threading.Lock()
        self._light = {"device": "", "zones": [], "per_key": False, "layout": [], "frame": {}, "state": {}}
        self._animation_preview = None
        self._light_status = ""
        self._syncing_lighting = False
        self._saved_lighting = {}
        self._frame_lock = threading.Lock()
        self._frame_dirty = threading.Event()
        self._lightingLoaded.connect(self._on_lighting_loaded)
        self._done.connect(self._on_done)
        self._info = {}
        self._info_seq = 0
        self._startup_pending = set()
        self._startup_errors = {}
        self._assign = {"buttons": {}, "actions": {}}
        self._assign_error = ""
        self._settings = {}
        self._clients = []
        self._mcp_test = ""
        self._profiles = {"active": "Desktop", "profiles": [], "auto_switch": True, "persistent": ""}
        self._windows = []
        self._game = {}
        self._game_seq = 0
        self._edit = None
        self._edit_error = ""
        threading.Thread(target=self._frame_writer, daemon=True).start()
        self.client = self._connect()
        self.refresh_status()
        self.refresh_macros()
        self._poll = QTimer(self, interval=150, timeout=self.poll_events)
        self._poll.start()
        self._slow = QTimer(self, interval=1000, timeout=self.refresh_status)
        self._slow.start()

    # ----- service connection ---------------------------------------------
    def _connect(self):
        try:
            return service.Client(kind="gui")
        except OSError:
            pass
        # No service yet: start one for this window and stop it on exit.
        self._child = subprocess.Popen(_cli_command("service"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            time.sleep(0.05)
            try:
                return service.Client(kind="gui")
            except OSError:
                continue
        return None

    def call(self, method, params=None):
        if self.client is None:
            return None
        with self._lock:
            try:
                return self.client.call(method, params)
            except RuntimeError as error:
                self._run_state = str(error).split(": ", 1)[-1]
                self.changed.emit()
            except OSError:
                self.client = None
                self.changed.emit()
        return None

    def shutdown(self):
        if self._child:
            self._child.terminate()
            self._child.wait(timeout=5)

    # ----- polling ---------------------------------------------------------
    @Slot()
    def refresh_status(self):
        status = self.call("status")
        if status is not None:
            link_changed = self.deskLinked != bool(status.get("desk_linked"))
            self._status = status
            if link_changed:
                self.lightingChanged.emit()
            self._saved_lighting = self.call("lighting_state") or {}
            clients = self.call("list_clients") or []
            if clients != self._clients:
                self._clients = clients
            profiles = self.call("get_profiles") or self._profiles
            if profiles != self._profiles:
                if profiles.get("active") != self._profiles.get("active") and self._light["device"]:
                    self.openDevice(self._light["device"])  # show the new profile's settings
                self._profiles = profiles
                self.profilesChanged.emit()
            settings = self.call("get_settings") or {}
            if settings != self._settings:
                self._settings = settings
                self.settingsChanged.emit()
        self.changed.emit()

    @Slot()
    def refresh_macros(self):
        self._macros = self.call("list_macros") or []
        self.changed.emit()

    @Slot()
    def poll_events(self):
        result = self.call("events", {"since": self._seq, "limit": 300})
        if not result:
            return
        self._seq = result["last_seq"]
        if result["events"]:
            for event in result["events"]:
                self._events.appendleft(describe(event))
                if event["type"] == "dpi" and self._info:
                    self._info["dpi_index"] = event["level"]
                    self._info.setdefault("dpi", {})["current"] = event["dpi"]
                    self.infoChanged.emit()
                elif event["type"] == "settings" and event.get("key") == "report_rate" and self._info:
                    self._info["report_rate"] = event["value"]
                    self.infoChanged.emit()
                elif event["type"] == "bindings" and event.get("button"):
                    self._load_assignments()
            self.eventsChanged.emit()

    # ----- properties ------------------------------------------------------
    @Property(bool, notify=changed)
    def connected(self):
        return self.client is not None

    @Property(bool, notify=changed)
    def testInput(self):
        return bool(self._status.get("test_input_allowed"))

    @Property(int, notify=changed)
    def testInputLeft(self):
        return int(self._status.get("test_input_seconds_left", 0))

    @Property(bool, notify=changed)
    def bindingsRunning(self):
        return bool(self._status.get("bindings_running"))

    @Property(str, notify=changed)
    def bindingsText(self):
        bindings = self._status.get("assignments", {})
        custom = [f"{b} → {a['label']}" for b, a in bindings.items() if a.get("custom")]
        return ", ".join(custom) or "Default assignments"

    @Property("QVariantList", notify=changed)
    def devices(self):
        found = self._status.get("devices", {})
        return [{"id": k, "name": DEVICE_NAMES[k], "connected": v} for k, v in found.items()]

    @Property("QVariantList", notify=changed)
    def macros(self):
        return [{"name": m["name"], "mode": m["mode"]} for m in self._macros]

    @Property(str, notify=changed)
    def runState(self):
        return self._run_state

    @Property("QVariantList", notify=eventsChanged)
    def events(self):
        return list(self._events)

    @Property(str, notify=padsChanged)
    def keyText(self):
        return self._key_text

    @Property(int, notify=padsChanged)
    def keyCount(self):
        return self._key_count

    @Property("QVariantMap", notify=padsChanged)
    def mouseCounts(self):
        return dict(self._mouse_counts)

    @Property(int, notify=padsChanged)
    def burstClicks(self):
        return self._burst["clicks"]

    @Property(float, notify=padsChanged)
    def burstRate(self):
        return self._burst["rate"]

    # ----- actions ---------------------------------------------------------
    @Slot(int)
    def allowInput(self, seconds):
        self.call("allow_input", {"seconds": seconds})
        self.refresh_status()

    @Slot()
    def startBindings(self):
        self.call("start_bindings")
        self.refresh_status()

    @Slot()
    def stopBindings(self):
        self.call("stop_bindings")
        self.refresh_status()

    @Slot(str, str)
    def setColor(self, device, color):
        self.call("set_color", {"device": device, "color": color})

    @Slot(str, int, int)
    def runMacro(self, name, hold_ms, delay_ms):
        """Run a macro after delay_ms, on its own connection so polling continues."""

        def work():
            time.sleep(delay_ms / 1000)
            try:
                client = service.Client(kind="gui")
                result = client.call("run_macro", {"name": name, "hold_ms": hold_ms})
                client.close()
                message = f"{name}: sent {result['presses_sent']} presses in {result['held_ms']:.0f} ms hold"
            except Exception as error:
                message = str(error).split(": ", 1)[-1]
            self.runFinished.emit(message)

        self._run_state = f"Running {name}…" if not delay_ms else f"{name} starts in {delay_ms // 1000} s"
        self.changed.emit()
        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def _on_run_finished(self, message):
        self._run_state = message
        self.changed.emit()

    # ----- lighting editor ---------------------------------------------------
    @Slot(str)
    def openDevice(self, device):
        self._light = {"device": device, "zones": [], "per_key": False, "layout": [], "frame": {}, "state": {}}
        self._light_status = "Reading lighting…"
        self._info = {}
        self.lightingChanged.emit()
        self.infoChanged.emit()
        self._read_device_info()
        self._load_assignments()
        self._game = {}
        self._game_seq += 1
        self.gameModeChanged.emit()
        if device in ("g512", "g515"):
            self._async(f"gamemode:{self._game_seq}", "get_game_mode", {"device": device})

        def work():
            try:
                client = service.Client(kind="gui")
                info = client.call("get_lighting", {"device": device})
                client.close()
            except Exception as error:
                info = {"device": device, "error": str(error).split(": ", 1)[-1]}
            self._lightingLoaded.emit(info)

        threading.Thread(target=work, daemon=True).start()

    @Slot("QVariant")
    def _on_lighting_loaded(self, info):
        if info.get("device") != self._light["device"]:
            return
        if "error" in info:
            self._light_status = info["error"]
        else:
            self._light = info
            self._light_status = ""
        self.lightingChanged.emit()
        self.lightingLoaded.emit()

    @Slot()
    def closeDevice(self):
        self._light["device"] = ""
        self.lightingChanged.emit()

    @Property(str, notify=lightingChanged)
    def lightDevice(self):
        return self._light["device"]

    @Property(str, notify=lightingChanged)
    def lightName(self):
        return DEVICE_NAMES.get(self._light["device"], "")

    @Property(str, notify=lightingChanged)
    def lightStatus(self):
        return self._light_status

    @Property("QVariantList", notify=lightingChanged)
    def lightZones(self):
        return self._light["zones"]

    @Property(bool, notify=lightingChanged)
    def perKey(self):
        return bool(self._light["per_key"])

    @Property("QVariantList", notify=lightingChanged)
    def layoutKeys(self):
        return self._light["layout"]

    @Property("QVariantMap", notify=lightingChanged)
    def keyColors(self):
        return dict(self._light["frame"])

    @Property("QVariantList", notify=lightingChanged)
    def colorsOnDevice(self):
        shown = {str(k["usage"]) for k in self._light["layout"]}
        groups = {}
        for usage, color in self._light["frame"].items():
            if usage in shown:
                groups.setdefault(color, []).append(int(usage))
        return [
            {"hex": c, "count": len(u), "usages": u} for c, u in sorted(groups.items(), key=lambda item: -len(item[1]))
        ]

    @Property("QVariant", notify=lightingChanged)
    def lightAnimation(self):
        """The effect the keyboard canvas should animate, or None for still colours.
        Software animations and the G512's hardware cycle and breathing both animate."""
        if self.deskLinked:
            return {"effect": "desk-link"}
        state = self._light.get("state", {})
        if state.get("mode") == "animation":
            return state.get("animation")
        if not self._light["per_key"]:
            return None
        if state.get("mode") == "freestyle":
            return None
        effect = state.get("zones", {}).get("all") or {}
        if effect.get("color") == "ripple" and (effect.get("palette") or effect.get("base_color")):
            return {"effect": "ripple"}
        if effect.get("color") == "breathing":
            return {
                "effect": "breathing",
                "color": effect.get("rgb", "ffffff"),
                "period": effect.get("period", 4000),
                "brightness": effect.get("brightness", 100),
            }
        if effect.get("color") == "cycle":
            return {
                "effect": "cycle",
                "period": effect.get("period", 8000),
                "brightness": effect.get("brightness", 100),
            }
        return None

    @Property("QVariantMap", notify=lightingChanged)
    def lightEffect(self):
        """The saved effect and its settings, so the panel opens on what is running."""
        state = self._light.get("state", {})
        if state.get("mode") == "animation":
            return {**(state.get("animation") or {}), "software": True, "tab": state.get("lighting_tab", "")}
        if state.get("mode") == "freestyle":
            return {"effect": "freestyle"}
        zones = state.get("zones", {})
        effect = zones.get("all") or (next(iter(zones.values())) if zones else {})
        color = effect.get("color", "")
        if color in ("off", "cycle", "breathing", "wave", "ripple"):
            return {
                "effect": color,
                "color": effect.get("rgb", ""),
                "palette": effect.get("palette", []),
                "base_color": effect.get("base_color", ""),
                "period": effect.get("period", 0),
                "brightness": effect.get("brightness", 100),
            }
        return {"effect": "fixed", "color": color} if len(color) == 6 else {}

    @Slot(result="QVariantMap")
    def animationPreview(self):
        spec = self.lightAnimation
        if not spec:
            self._animation_preview = None
            return {}
        device = self._light["device"]
        if spec["effect"] in ("audio", "ripple", "desk-link"):
            return self.call("lighting_frame", {"device": device}) or {}
        if self._animation_preview is None or self._animation_preview[:2] != (device, spec):
            animation = animations.Animation(animations.normalize(spec), self._light["layout"])
            self._animation_preview = (device, spec, animation, time.monotonic())
        _, _, animation, started = self._animation_preview
        return {str(usage): rgb.hex() for usage, rgb in animation.frame(time.monotonic() - started).items()}

    @Property("QVariantList", constant=True)
    def quickGroups(self):
        return [{"name": name, "usages": usages} for name, usages in layouts.GROUPS.items()]

    @Slot(str, result="QVariantList")
    def layoutFor(self, device):
        return layouts.layout(device) if device in layouts.LAYOUTS else []

    @Slot(str, result="QVariantMap")
    def previewColors(self, device):
        """Key colours for a home-screen preview, from the saved lighting."""
        state = self._saved_lighting.get(device, {})
        if state.get("mode") == "animation" and state.get("animation") and device in layouts.LAYOUTS:
            if state["animation"].get("effect") == "audio":
                return {}
            try:
                spec = animations.normalize(state["animation"])
                frame = animations.Animation(spec, layouts.layout(device), seed=1).frame(spec["period"] / 4000)
                return {str(k): v.hex() for k, v in frame.items()}
            except (ValueError, lighting.LightingError):
                return {}
        if state.get("mode") == "freestyle" and state.get("frame"):
            return state["frame"]
        color = (state.get("zones", {}).get("all") or {}).get("color", "")
        if len(color) == 6 and color != "ripple":
            return {str(k["usage"]): color for k in self.layoutFor(device)}
        return {}

    @Slot(str, str, result=str)
    def previewZone(self, device, zone):
        zones = self._saved_lighting.get(device, {}).get("zones", {})
        effect = zones.get(zone) or zones.get("all") or {}
        color = effect.get("rgb", "") if effect.get("color") == "breathing" else effect.get("color", "")
        return "#" + color if len(color) == 6 and color != "ripple" else ("#9a5cff" if color == "cycle" else "#30333b")

    @Slot(str, result=str)
    def zoneColor(self, zone):
        zones = self._light.get("state", {}).get("zones", {})
        effect = zones.get(zone) or zones.get("all") or {}
        color = effect.get("rgb", "") if effect.get("color") == "breathing" else effect.get("color", "")
        if color in ("", "off"):
            return "#30333b"
        if color == "cycle":
            return "#9a5cff"
        return "#" + color

    @Slot("QVariantList", str)
    def paintKeys(self, usages, color):
        """Colour keys on screen now, and queue the frame for the device."""
        with self._frame_lock:
            for usage in usages:
                self._light["frame"][str(int(usage))] = color.lower()
        self._light.setdefault("state", {})["mode"] = "freestyle"
        self.lightingChanged.emit()
        self._frame_dirty.set()

    def _frame_writer(self):
        """Send only the newest frame, so dragging the brush never queues up."""
        while True:
            self._frame_dirty.wait()
            self._frame_dirty.clear()
            with self._frame_lock:
                device = self._light["device"]
                shown = {str(k["usage"]) for k in self._light["layout"]}
                frame = {u: c for u, c in self._light["frame"].items() if u in shown}
            if not device or not frame:
                continue
            try:
                client = service.Client(kind="gui")
                client.call("set_keys", {"device": device, "frame": frame})
                client.close()
            except Exception as error:
                self._light_status = str(error).split(": ", 1)[-1]
                self.lightingChanged.emit()

    @Slot(str, str, str, int, int)
    def applyEffect(self, zone, effect, color, period, brightness):
        device = self._light["device"]
        if device == "g515" and effect == "cycle":
            self._apply_animation(effect, color, "", period, brightness, "", "presets")
            return
        params = {"device": device, "zone": zone}
        if effect == "off":
            params["color"] = "off"
            if self._light["per_key"]:
                with self._frame_lock:
                    self._light["frame"] = {str(k["usage"]): "000000" for k in self._light["layout"]}
        elif effect == "cycle":
            params.update(color="cycle", period=period, brightness=brightness)
        elif effect == "breathing":
            params.update(color="breathing", rgb=color, period=period, brightness=brightness)
        elif device == "g515" and effect == "ripple":
            params.update(color="ripple", rgb=color)
        elif effect in lighting.G512_EFFECT_PRESETS:
            params["color"] = effect
        else:
            params["color"] = color
            if self._light["per_key"]:
                # A fixed colour on a per-key keyboard is every key in that colour.
                with self._frame_lock:
                    for k in self._light["layout"]:
                        self._light["frame"][str(k["usage"])] = color
        state = self._light.setdefault("state", {})
        state["mode"] = "preset"
        state.setdefault("zones", {})
        if zone == "all":
            state["zones"].clear()
        state["zones"][zone] = {k: params[k] for k in ("color", "rgb", "period", "brightness") if k in params}
        state.pop("animation", None)
        self.lightingChanged.emit()

        def work():
            try:
                client = service.Client(kind="gui")
                client.call("set_color", params)
                client.close()
            except Exception as error:
                self._light_status = str(error).split(": ", 1)[-1]
                self.lightingChanged.emit()

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, "QVariantList", str)
    def applyRipple(self, zone, colors, background):
        """Apply the selected stock, single-color, or multicolor G515 Ripple."""
        if self._light["device"] != "g515":
            return
        preset = {"color": "ripple"}
        if background:
            preset["base_color"] = background
        if len(colors) == 1:
            preset["rgb"] = colors[0]
        elif colors:
            preset["palette"] = list(colors)
        state = self._light.setdefault("state", {})
        state["mode"] = "preset"
        zones = state.setdefault("zones", {})
        if zone == "all":
            zones.clear()
        zones[zone] = preset
        self.lightingChanged.emit()
        self._async("ripple", "set_color", {"device": "g515", "zone": zone, **preset})

    @Property(bool, notify=lightingChanged)
    def syncingLighting(self):
        return self._syncing_lighting

    @Slot(str, str, int, int)
    def syncLighting(self, effect, color, period, brightness):
        if self._syncing_lighting:
            return
        self._syncing_lighting = True
        self._light_status = "Applying lighting…"
        self.lightingChanged.emit()
        self._async(
            "sync_lighting",
            "sync_lighting",
            {
                "color": color if effect == "fixed" else effect,
                "rgb": color,
                "period": period,
                "brightness": brightness,
            },
        )

    @Property(bool, notify=changed)
    def deskLinked(self):
        """Whether the shared desk visualizer is active."""
        return bool(self._status.get("desk_linked"))

    @Slot()
    def toggleDeskLink(self):
        """Toggle shared audio lighting on the supported desk devices."""
        if self.deskLinked:
            self._async("desk-link", "desk_stop")
        else:
            self._async("desk-link", "desk_start", {"mode": "dual-link"})

    @Slot(str, "QVariantList", int, str, int, int)
    def applyAudio(self, style, colors, brightness, background, angle, sensitivity):
        """Start the selected playback visualizer for the open keyboard."""
        device = self._light["device"]
        params = {
            "device": device,
            "effect": "audio",
            "style": style,
            "palette": list(colors),
            "brightness": brightness,
        }
        if device != "g502":
            params["angle"] = angle
        if style == "spectrum":
            params["sensitivity"] = sensitivity
        if background:
            params["base_color"] = background
        try:
            normalize_audio(params)
        except (ValueError, lighting.LightingError) as error:
            self._light_status = str(error)
            self.lightingChanged.emit()
            return
        self._async(f"audio:{device}", "set_effect", params)

    @Slot(str, str, str, int, int, str)
    def applyAnimation(self, effect, color, background, period, brightness, direction):
        """Start a software animation on the open keyboard (see animations.py)."""
        self._apply_animation(effect, color, background, period, brightness, direction, "animations")

    def _apply_animation(self, effect, color, background, period, brightness, direction, tab):
        params = {
            "device": self._light["device"],
            "effect": effect,
            "color": color,
            "background": background,
            "period": period,
            "brightness": brightness,
            "direction": direction,
            "lighting_tab": tab,
        }
        params = {k: v for k, v in params.items() if v not in ("", 0)}
        try:
            spec = animations.normalize(params)
        except (ValueError, lighting.LightingError) as error:
            self._light_status = str(error)
            self.lightingChanged.emit()
            return
        self._light["state"] = {"mode": "animation", "animation": spec, "lighting_tab": tab}
        self.lightingChanged.emit()

        def work():
            try:
                client = service.Client(kind="gui")
                client.call("set_effect", params)
                client.close()
            except Exception as error:
                self._light_status = str(error).split(": ", 1)[-1]
                self.lightingChanged.emit()

        threading.Thread(target=work, daemon=True).start()

    # ----- device info, assignments, settings --------------------------------
    def _read_device_info(self):
        self._info_seq += 1
        self._async(f"info:{self._info_seq}", "device_info", {"device": self._light["device"]})

    def _async(self, tag, method, params=None):
        """Call the service on a worker thread; the result arrives in _on_done."""

        def work():
            try:
                client = service.Client(kind="gui")
                result = client.call(method, params or {})
                client.close()
            except Exception as error:
                result = {"error": str(error).split(": ", 1)[-1]}
            self._done.emit(tag, result)

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, "QVariant")
    def _on_done(self, tag, result):
        error = result.get("error") if isinstance(result, dict) else None
        if tag.startswith("info:") and tag != f"info:{self._info_seq}":
            return
        if tag == "desk-link":
            self._light_status = error or ""
            if not error:
                self._status["desk_linked"] = result.get("running", False)
            self.changed.emit()
            self.lightingChanged.emit()
            return
        if tag.startswith("audio:"):
            device = tag.split(":", 1)[1]
            if device == self._light["device"]:
                self._light_status = error or ""
                if not error:
                    self._light["state"] = {
                        "mode": "animation",
                        "animation": {k: v for k, v in result.items() if k != "ok"},
                        "lighting_tab": "animations",
                    }
                self.lightingChanged.emit()
            return
        if tag.startswith("startup:"):
            device = tag.split(":", 1)[1]
            self._startup_pending.discard(device)
            self._startup_errors[device] = error or ""
            if device == self._light["device"]:
                if not error:
                    self._info["startup_effect_enabled"] = result["enabled"]
                self._read_device_info()
                self.infoChanged.emit()
            return
        if tag == "sync_lighting":
            self._syncing_lighting = False
            if error:
                self._light_status = error
            else:
                applied = result["applied"]
                if self._light["device"] in applied:
                    state = applied[self._light["device"]]
                    color = state.get("zones", {}).get("all", {}).get("color")
                    with self._frame_lock:
                        self._light["state"] = state
                        if color == "off" or (color and len(color) == 6):
                            self._light["frame"] = {
                                str(key["usage"]): "000000" if color == "off" else color
                                for key in self._light["layout"]
                            }
                    self.lightingLoaded.emit()
                self._light_status = (
                    "Applied to " + ", ".join(DEVICE_NAMES[name] for name in applied)
                    if applied
                    else "Lighting was not applied"
                )
                if result["failed"]:
                    failed = ", ".join(DEVICE_NAMES[name] for name in result["failed"])
                    self._light_status += f" · Failed: {failed}"
            self.lightingChanged.emit()
            return
        if tag in ("assigned", "assign"):
            self._assign_error = error or ""
            if error:
                self.assignChanged.emit()
                return
        if error:
            if tag == f"gamemode:{self._game_seq}" and self._game.get("pending"):
                self._game["pending"] = False
                self.gameModeChanged.emit()
                self._async(tag, "get_game_mode", {"device": self._light["device"]})
            self._light_status = error
            self.lightingChanged.emit()
            return
        if tag == f"info:{self._info_seq}":
            if self._light["device"]:
                self._info = result
                self.infoChanged.emit()
        elif tag == "assign":
            self._assign = result
            self.assignChanged.emit()
        elif tag == "dpi":
            if self._info:
                self._info["dpi_levels"] = {
                    k: result[k] for k in ("dpi_levels", "dpi_default", "dpi_shift") if k in result
                }
                self.infoChanged.emit()
        elif tag == "refresh":
            if self._light["device"]:
                self._read_device_info()
        elif tag == "assigned":
            self._load_assignments()
        elif tag == "profiles":
            self._profiles = result
            self.profilesChanged.emit()
            if self._light["device"]:
                self.openDevice(self._light["device"])
        elif tag == "windows":
            self._windows = result
            self.windowsChanged.emit()
        elif tag.startswith("gamemode"):
            # Keep only the answer to the newest change, so quick clicks can't go back in time.
            if tag == f"gamemode:{self._game_seq}":
                self._game = result
                self.gameModeChanged.emit()

    def _load_assignments(self):
        self._async("assign", "get_assignments")

    @Property("QVariantMap", notify=infoChanged)
    def deviceInfo(self):
        return self._info

    @Property(str, notify=infoChanged)
    def startupEffectStatus(self):
        device = self._light["device"]
        if device in self._startup_pending:
            return "Saving to keyboard…"
        return self._startup_errors.get(device, "")

    @Property(bool, notify=infoChanged)
    def startupEffectSaving(self):
        return self._light["device"] in self._startup_pending

    @Slot(str, bool)
    def setStartupEffect(self, device, enabled):
        if device in self._startup_pending or device != self._light["device"]:
            return
        self._startup_pending.add(device)
        self.infoChanged.emit()
        self._async(f"startup:{device}", "set_startup_effect", {"device": device, "enabled": enabled})

    @Property("QVariantMap", notify=assignChanged)
    def assignments(self):
        return self._assign.get("buttons", {})

    @Property("QVariantMap", notify=assignChanged)
    def gshiftAssignments(self):
        return self._assign.get("gshift", {})

    @Property("QVariantMap", notify=assignChanged)
    def g512Assignments(self):
        return self._assign.get("g512", {})

    @Property(str, notify=changed)
    def g512AssignmentError(self):
        return self._status.get("g512_assignment_error", "")

    @Property("QVariantMap", notify=assignChanged)
    def systemActions(self):
        return self._assign.get("actions", {})

    @Property("QVariantList", notify=assignChanged)
    def systemGroups(self):
        return self._assign.get("system_groups", [])

    @Property("QVariantMap", notify=assignChanged)
    def commands(self):
        return self._assign.get("commands", {})

    @Property("QVariantList", notify=assignChanged)
    def commandGroups(self):
        return self._assign.get("command_groups", [])

    @Property("QVariantMap", notify=assignChanged)
    def keyNames(self):
        return self._assign.get("key_names", {})

    @Property("QVariantList", notify=assignChanged)
    def keyPicker(self):
        return self._assign.get("keyboard", [])

    @Slot(str, str, str)
    def assign(self, button, kind, value):
        self.assignOn("base", button, kind, value)

    @Slot(str, str, str, str)
    def assignOn(self, layer, button, kind, value):
        """kind: default, macro, command or system."""
        device = "g512" if button.startswith("F") else "g502"
        params = {"device": device, "button": button, "layer": layer}
        params.update({"default": True} if kind == "default" else {kind: value})
        self._async("assigned", "assign", params)

    @Slot(str, str, "QVariantList")
    def assignKeys(self, layer, button, codes):
        device = "g512" if button.startswith("F") else "g502"
        self._async(
            "assigned", "assign", {"device": device, "button": button, "layer": layer, "keys": [int(c) for c in codes]}
        )

    @Property(str, notify=assignChanged)
    def assignError(self):
        return self._assign_error

    @Slot("QVariantList", int, int)
    def setDpiLevels(self, levels, default, shift):
        self._async("dpi", "set_dpi_levels", {"levels": [int(v) for v in levels], "default": default, "shift": shift})

    @Slot(int, int)
    def setInactivity(self, dim_after, off_after):
        self._async("refresh", "set_inactivity", {"dim_after": dim_after, "off_after": off_after})

    @Slot(str, int)
    def setReportRate(self, device, hz):
        self._async("refresh", "set_report_rate", {"device": device, "hz": hz})

    @Slot(bool)
    def setFnInversion(self, enabled):
        self._async("refresh", "set_fn_inversion", {"enabled": enabled})

    @Slot(bool)
    def setOnboardMode(self, enabled):
        self._async("refresh", "set_onboard_mode", {"enabled": enabled})

    @Slot(bool)
    def setDpiLighting(self, enabled):
        self._async("refresh", "set_dpi_lighting", {"enabled": enabled})

    # ----- G512 Game Mode ---------------------------------------------------------
    @Property("QVariantMap", notify=gameModeChanged)
    def gameMode(self):
        return self._game

    @Property("QVariantMap", notify=gameModeChanged)
    def gameModeMarks(self):
        """usage → "user" (disabled by you) or "default" (disabled by default)."""
        defaults = set(self._game.get("default_keys", []))
        marks = {str(k): "default" if k in defaults else "user" for k in self._game.get("keys", [])}
        marks.update({str(k): "default" for k in self._game.get("locked_defaults", [])})
        return marks

    def _set_game_mode(self, params):
        self._game_seq += 1
        if self._light["device"] == "g515":
            self._game["pending"] = True
        self.gameModeChanged.emit()
        self._async(f"gamemode:{self._game_seq}", "set_game_mode", {"device": self._light["device"], **params})

    @Slot(int, bool)
    def setGameKey(self, usage, disabled):
        editable = self._game.get("editable")
        if not self._game or self._game.get("pending") or (editable is not None and usage not in editable):
            return
        keys = set(self._game.get("keys", []))
        if (usage in keys) == disabled:
            return
        keys = sorted(keys | {usage} if disabled else keys - {usage})
        self._game = {**self._game, "keys": keys}
        self._set_game_mode({"keys": keys})

    @Slot(bool)
    def setGameModeEnabled(self, enabled):
        self._game = {**self._game, "enabled": enabled}
        self._set_game_mode({"enabled": enabled})

    @Slot()
    def restoreGameModeDefaults(self):
        if self._game.get("pending"):
            return
        self._game = {**self._game, "keys": list(self._game.get("default_keys", [])), "enabled": True}
        self._set_game_mode({"default": True, "enabled": True})

    # ----- end of G512 Game Mode ------------------------------------------------------

    @Property("QVariantMap", notify=settingsChanged)
    def settings(self):
        return self._settings

    @Slot(str, str, "QVariant")
    def setSetting(self, section, key, value):
        result = self.call("set_setting", {"section": section, "key": key, "value": value})
        if result is not None:
            self._settings.setdefault(section, {}).update(result)
            self.settingsChanged.emit()

    @Property("QVariantList", notify=changed)
    def clients(self):
        return self._clients

    @Property(int, notify=changed)
    def mcpClientCount(self):
        return sum(1 for c in self._clients if c["kind"] == "mcp")

    @Property("QVariantList", constant=True)
    def mcpTools(self):
        return [{"name": t["name"], "description": t["description"]} for t in mcp_server.tool_list()]

    @Slot(str, result=str)
    def mcpCommand(self, kind):
        executable, *args = _cli_command("mcp")
        if kind in ("claude", "codex"):
            return shlex.join([kind, "mcp", "add", "logimagic", "--", executable, *args])
        return json.dumps({"mcpServers": {"logimagic": {"command": executable, "args": args}}}, indent=2)

    @Property(str, constant=True)
    def configDir(self):
        return service.config_dir()

    @Slot(str)
    def copyText(self, text):
        QGuiApplication.clipboard().setText(text)

    @Property(str, notify=mcpTestChanged)
    def mcpTestResult(self):
        return self._mcp_test

    @Slot()
    def testMcp(self):
        """Start `logimagic mcp` like an agent would, and list its tools."""
        self._mcp_test = "Testing…"
        self.mcpTestChanged.emit()

        def work():
            try:
                proc = subprocess.Popen(_cli_command("mcp"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                requests = [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-06-18",
                            "clientInfo": {"name": "LogiMagic connection test", "version": "1"},
                        },
                    },
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "status", "arguments": {}}},
                ]
                out, _ = proc.communicate("\n".join(json.dumps(r) for r in requests) + "\n", timeout=20)
                replies = [json.loads(line) for line in out.splitlines() if line.strip()]
                tools = len(replies[1]["result"]["tools"])
                status = replies[2]["result"]
                if status.get("isError"):
                    message = "The MCP server started, but the service refused: " + status["content"][0]["text"]
                else:
                    found = json.loads(status["content"][0]["text"])["devices"]
                    message = f"OK: an agent sees {tools} tools and {sum(found.values())} connected devices."
            except Exception as error:
                message = f"Failed: {error}"
            self._mcp_test = message
            self.mcpTestChanged.emit()

        threading.Thread(target=work, daemon=True).start()

    # ----- profiles -------------------------------------------------------------
    @Property("QVariantMap", notify=profilesChanged)
    def profiles(self):
        return self._profiles

    @Property(str, notify=profilesChanged)
    def activeProfile(self):
        return self._profiles.get("active", "Desktop")

    @Slot(str)
    def switchProfile(self, name):
        self._async("profiles", "switch_profile", {"name": name})

    @Slot(str, "QVariantList")
    def createProfile(self, name, apps):
        self._async("profiles", "create_profile", {"name": name, "apps": list(apps)})

    @Slot(str)
    def deleteProfile(self, name):
        self._async("profiles", "delete_profile", {"name": name})

    @Slot(str, str)
    def renameProfile(self, name, new_name):
        self._async("profiles", "rename_profile", {"name": name, "new_name": new_name})

    @Slot(str, "QVariantList")
    def setProfileApps(self, name, apps):
        self._async("profiles", "set_profile_apps", {"name": name, "apps": list(apps)})

    @Slot(bool)
    def setAutoSwitch(self, enabled):
        self._async("profiles", "set_profile_options", {"auto_switch": enabled})

    @Slot(str)
    def setPersistentProfile(self, name):
        self._async("profiles", "set_profile_options", {"persistent": name})

    @Property("QVariantList", notify=windowsChanged)
    def openWindows(self):
        return self._windows

    @Slot()
    def refreshWindows(self):
        self._async("windows", "list_windows")

    # ----- start at login (systemd user service) ------------------------------
    UNIT = os.path.join(os.path.dirname(service.config_dir()), "systemd", "user", "logimagic.service")

    @Property(bool, notify=settingsChanged)
    def loginService(self):
        return (
            subprocess.run(
                ["systemctl", "--user", "is-enabled", "--quiet", "logimagic.service"], capture_output=True
            ).returncode
            == 0
        )

    @Slot(bool)
    def setLoginService(self, enabled):
        if enabled:
            os.makedirs(os.path.dirname(self.UNIT), exist_ok=True)
            command = " ".join(
                json.dumps(arg.replace("%", "%%").replace("$", "$$"), ensure_ascii=False)
                for arg in _cli_command("service")
            )
            with open(self.UNIT, "w") as f:
                f.write(
                    "[Unit]\nDescription=LogiMagic device service\n\n"
                    f"[Service]\nExecStart={command}\n"
                    "Restart=on-failure\n\n[Install]\nWantedBy=default.target\n"
                )
            subprocess.run(["systemctl", "--user", "daemon-reload"])
            subprocess.run(["systemctl", "--user", "enable", "logimagic.service"])
        else:
            subprocess.run(["systemctl", "--user", "disable", "logimagic.service"])
        self.settingsChanged.emit()

    # ===== macro editor (G HUB's workflow; logic in macro_editor) ==========
    def _editor_call(self, method, params):
        """Call the service and return (result, error message)."""
        if self.client is None:
            return None, "The LogiMagic service is not running"
        with self._lock:
            try:
                return self.client.call(method, params), ""
            except RuntimeError as error:
                return None, str(error).split(": ", 1)[-1]
            except OSError:
                self.client = None
                self.changed.emit()
                return None, "Lost the connection to the service"

    def _edit_do(self, action):
        """Run an edit and show its error, if any, in the editor."""
        if self._edit is None:
            return False
        try:
            action()
            self._edit_error = ""
            ok = True
        except (macros.MacroError, ValueError, TypeError) as error:
            self._edit_error = str(error)
            ok = False
        self.editorChanged.emit()
        return ok

    @Property("QVariantMap", notify=editorChanged)
    def macroEditor(self):
        e = self._edit
        if e is None:
            return {"open": False, "error": self._edit_error}
        return {
            "open": True,
            "name": e.name,
            "oldName": e.old_name,
            "isNew": not e.old_name,
            "mode": e.mode,
            "standard": e.standard,
            "standardMs": e.standard_ms,
            "showUpDown": e.show_updown,
            "sections": e.sections(),
            "recording": e.recording,
            "dirty": e.dirty(),
            "error": self._edit_error,
        }

    @Slot(str)
    def showMacroEditor(self, name):
        """Open the full-page editor: a macro by name, "" for the library, "+new" to create one."""
        self.macroEditorRequested.emit(name)

    @Slot(str, result=str)
    def macroNameProblem(self, name):
        name = name.strip()
        if not name:
            return "Type a name"
        if len(name) > macros.MAX_NAME:
            return f"Use at most {macros.MAX_NAME} characters"
        if any(m["name"] == name for m in self._macros) and (self._edit is None or name != self._edit.old_name):
            return "A macro with this name already exists"
        return ""

    @Slot(str, str)
    def editNew(self, name, mode):
        self._edit = macro_editor.EditSession(name=name.strip(), mode=mode)
        self._edit_error = ""
        self.editorChanged.emit()

    @Slot(str)
    def editOpen(self, name):
        macro = next((m for m in self._macros if m["name"] == name), None)
        self._edit = macro_editor.EditSession(macro) if macro else None
        self._edit_error = "" if macro else f"No macro named {name!r}"
        self.editorChanged.emit()

    @Slot()
    def editClose(self):
        self._edit = None
        self._edit_error = ""
        self.editorChanged.emit()

    @Slot(str)
    def editSetName(self, name):
        self._edit_do(lambda: setattr(self._edit, "name", name))

    @Slot(str)
    def editSetMode(self, mode):
        self._edit_do(lambda: self._edit.set_mode(mode))

    @Slot(str, str, result=bool)
    def editAddText(self, section, text):
        return self._edit_do(lambda: self._edit.add_text(section, text))

    @Slot(str, int, result=bool)
    def editAddDelay(self, section, ms):
        return self._edit_do(lambda: self._edit.add(section, {"delay": ms}))

    @Slot(str, int, str, result=bool)
    def editAddMouse(self, section, button, action):
        step = {"click": button} if action == "click" else {"button": button, "down": action == "down"}
        return self._edit_do(lambda: self._edit.add(section, step))

    @Property("QVariantList", constant=True)
    def macroCommandGroups(self):
        return [
            {
                "name": group["name"],
                "items": [{"id": command_id, **commands.COMMANDS[command_id]} for command_id in group["ids"]],
            }
            for group in commands.COMMAND_GROUPS
        ]

    @Slot(str, str, result=bool)
    def editAddCommand(self, section, command):
        return self._edit_do(lambda: self._edit.add(section, {"command": command}))

    @Slot(str, str, result=bool)
    def editAddLaunch(self, section, command):
        return self._edit_do(lambda: self._edit.add_launch(section, command))

    @Slot(str, int, int)
    def editMove(self, section, row, to):
        self._edit_do(lambda: self._edit.move(section, row, to))

    @Slot(str, int)
    def editDelete(self, section, row):
        self._edit_do(lambda: self._edit.delete(section, row))

    @Slot(str, int, int)
    def editSetDelay(self, section, index, ms):
        self._edit_do(lambda: self._edit.set_delay(section, index, ms))

    @Slot(bool, int)
    def editSetStandard(self, on, ms):
        self._edit_do(lambda: self._edit.set_standard(on, ms))

    @Slot(bool)
    def editShowUpDown(self, on):
        self._edit_do(lambda: setattr(self._edit, "show_updown", bool(on)))

    @Slot(str, result=str)
    def textProblem(self, text):
        bad = macros.untypable(text)
        return (
            (
                "Can't type " + " ".join(bad) + " yet: the virtual keyboard types US keyboard characters "
                "(no emoji or accents)."
            )
            if bad
            else ""
        )

    # Recording: the capture area in the editor sends every key and click here.
    @Slot(str)
    def editRecordStart(self, section):
        self._edit_do(lambda: self._edit.record_start(section))

    @Slot()
    def editRecordStop(self):
        self._edit_do(lambda: self._edit.record_stop())

    @Slot(int, int, str, bool, bool)
    def recordKey(self, key, scan_code, text, down, auto_repeat):
        if self._edit is None or not self._edit.recording or auto_repeat:
            return
        code = macro_editor.linux_key(key, scan_code, text, QGuiApplication.platformName())
        if code:
            self._edit_do(lambda: self._edit.record({"key": code, "down": down}, time.monotonic() * 1000))

    @Slot(int, bool)
    def recordMouse(self, qt_button, down):
        button = macro_editor.QT_BUTTONS.get(qt_button)
        if self._edit is None or not self._edit.recording or button is None:
            return
        self._edit_do(lambda: self._edit.record({"button": button, "down": down}, time.monotonic() * 1000))

    @Slot(result=bool)
    def editSave(self):
        if self._edit is None:
            return False
        e = self._edit
        e.record_stop()
        params = {"macro": e.macro()}
        if e.old_name:
            params["old_name"] = e.old_name
        result, error = self._editor_call("save_macro", params)
        if error:
            self._edit_error = error
        else:
            e.saved()
            self._edit_error = ""
            self.refresh_macros()
            self._load_assignments()
        self.editorChanged.emit()
        return not error

    @Slot()
    def editReset(self):
        if self._edit is not None and self._edit.old_name:
            self.editOpen(self._edit.old_name)
        elif self._edit is not None:
            self.editNew(self._edit.name, self._edit.mode)

    @Slot(str, result=str)
    def macroDuplicate(self, name):
        """Save a copy as "<name> copy" and return the copy's name ("" on error)."""
        macro = next((m for m in self._macros if m["name"] == name), None)
        if macro is None:
            return ""
        names = {m["name"] for m in self._macros}
        suffix = " copy"
        copy_name = name[: macros.MAX_NAME - len(suffix)] + suffix
        n = 2
        while copy_name in names:
            suffix = f" copy {n}"
            copy_name = name[: macros.MAX_NAME - len(suffix)] + suffix
            n += 1
        _, error = self._editor_call("save_macro", {"macro": {**macro, "name": copy_name}})
        self._edit_error = error
        self.refresh_macros()
        self.editorChanged.emit()
        return "" if error else copy_name

    @Slot(str, result=bool)
    def macroDelete(self, name):
        _, error = self._editor_call("delete_macro", {"name": name})
        self._edit_error = error
        if not error:
            if self._edit is not None and self._edit.old_name == name:
                self._edit = None
            self.refresh_macros()
            self._load_assignments()
        self.editorChanged.emit()
        return not error

    # ===== end macro editor ===============================================

    # ----- test pads -------------------------------------------------------
    @Slot(int, str, bool, bool)
    def keyEvent(self, key, text, down, auto_repeat):
        name = QKeySequence(key).toString() or text or str(key)
        if down and not auto_repeat:
            self._key_count += 1
            if key in (0x01000003,):  # Backspace
                self._key_text = self._key_text[:-1]
            elif key in (0x01000004, 0x01000005):  # Return, Enter
                self._key_text += "\n"
            elif text and text.isprintable():
                self._key_text += text
        if not auto_repeat:
            self.call("report_test_event", {"pad": "keyboard", "key": name, "text": text, "down": down})
        self.padsChanged.emit()

    @Slot(int, bool, float, float)
    def mouseEvent(self, button, down, x, y):
        name = MOUSE_NAMES.get(button, str(button))
        if down:
            self._mouse_counts[name] = self._mouse_counts.get(name, 0) + 1
            now = time.monotonic()
            self._press_times.append(now)
            # A burst is presses less than 0.5 s apart; report its size and rate.
            burst = [now]
            for t in reversed(list(self._press_times)[:-1]):
                if burst[-1] - t > 0.5:
                    break
                burst.append(t)
            span = burst[0] - burst[-1]
            self._burst = {"clicks": len(burst), "rate": round((len(burst) - 1) / span, 1) if span > 0 else 0.0}
        self.call("report_test_event", {"pad": "mouse", "button": name, "down": down, "x": round(x), "y": round(y)})
        self.padsChanged.emit()

    @Slot()
    def clearPads(self):
        self._key_text, self._key_count = "", 0
        self._mouse_counts = {name: 0 for name in MOUSE_NAMES.values()}
        self._press_times.clear()
        self._burst = {"clicks": 0, "rate": 0.0}
        self.call("clear_testpad")
        self.padsChanged.emit()


def main(screenshot=None):
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("LogiMagic")
    app.setDesktopFileName("logimagic")
    backend = Backend()
    backend.runFinished.connect(backend._on_run_finished)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        backend.shutdown()
        return 1
    if screenshot:
        window = engine.rootObjects()[0]
        if os.environ.get("LOGIMAGIC_TAB"):
            window.setProperty("currentTab", int(os.environ["LOGIMAGIC_TAB"]))
        if os.environ.get("LOGIMAGIC_SIZE"):
            w, h = map(int, os.environ["LOGIMAGIC_SIZE"].split("x"))
            window.setProperty("width", w)
            window.setProperty("height", h)
        if os.environ.get("LOGIMAGIC_PAGE"):
            window.setProperty("page", os.environ["LOGIMAGIC_PAGE"])
        if os.environ.get("LOGIMAGIC_VIEW"):
            QTimer.singleShot(
                1500,
                lambda: window.findChild(QObject, "devicePage").setProperty(
                    "mouseView", int(os.environ["LOGIMAGIC_VIEW"])
                ),
            )
        if os.environ.get("LOGIMAGIC_PAGE_PROPS"):  # e.g. button=G4,layer=gshift,assignTab=1

            def page_props():
                page = window.findChild(QObject, "devicePage")
                for pair in os.environ["LOGIMAGIC_PAGE_PROPS"].split(","):
                    key, value = pair.split("=", 1)
                    page.setProperty(key, int(value) if value.isdigit() else value)

            QTimer.singleShot(1500, page_props)
        if os.environ.get("LOGIMAGIC_DEVICE"):
            from PySide6.QtCore import Q_ARG, QMetaObject

            QMetaObject.invokeMethod(
                window,
                "openDevice",
                Q_ARG("QVariant", os.environ["LOGIMAGIC_DEVICE"]),
                Q_ARG("QVariant", os.environ.get("LOGIMAGIC_SECTION", "")),
            )

        if os.environ.get("LOGIMAGIC_MACRO") is not None:
            # "" library, "+new" name prompt, "+type" type choice, or a macro name;
            # LOGIMAGIC_MACRO_RECORD=1 starts recording into its first section.
            def open_editor():
                backend.showMacroEditor(os.environ["LOGIMAGIC_MACRO"])
                if os.environ.get("LOGIMAGIC_MACRO_RECORD") and backend._edit is not None:
                    backend.editRecordStart(backend._edit.section_keys()[0])

            QTimer.singleShot(800, open_editor)

        def grab():
            window.grabWindow().save(screenshot)
            app.quit()

        QTimer.singleShot(int(os.environ.get("LOGIMAGIC_SHOT_MS", "1500")), grab)
    code = app.exec()
    backend.shutdown()
    return code
