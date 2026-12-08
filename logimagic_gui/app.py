"""LogiMagic window (PySide6 + Qt Quick).

The window is a client of the LogiMagic service. The Macro Dev tab records
what its keyboard and mouse pads receive and reports it to the service, so
the CLI and MCP clients can compare what a macro sent with what arrived.
"""
import collections
import datetime
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
from logimagic_core import layouts, service  # noqa: E402

QML_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "qml")
MOUSE_NAMES = {1: "Left", 2: "Right", 4: "Middle", 8: "Back", 16: "Forward"}
DEVICE_NAMES = {"g502": "G502 HERO", "g512": "G512", "g515": "G515 LS TKL"}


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
    else:
        text = f"{kind}: {event.get('message', '')}"
    return {"time": t, "type": kind, "text": text}


class Backend(QObject):
    changed = Signal()
    eventsChanged = Signal()
    padsChanged = Signal()
    runFinished = Signal(str)
    lightingChanged = Signal()
    _lightingLoaded = Signal("QVariant")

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
        self._light_status = ""
        self._saved_lighting = {}
        self._frame_lock = threading.Lock()
        self._frame_dirty = threading.Event()
        self._lightingLoaded.connect(self._on_lighting_loaded)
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
        self._child = subprocess.Popen([sys.executable, os.path.join(ROOT, "logimagic"), "service"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            self._status = status
            self._saved_lighting = self.call("lighting_state") or {}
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
        bindings = self._status.get("bindings", {})
        return ", ".join(f"{b} → {m}" for b, m in bindings.items()) or "No buttons bound"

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
        self.lightingChanged.emit()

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
        return [{"hex": c, "count": len(u), "usages": u}
                for c, u in sorted(groups.items(), key=lambda item: -len(item[1]))]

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
        if state.get("frame"):
            return state["frame"]
        color = (state.get("zones", {}).get("all") or {}).get("color", "")
        if len(color) == 6:
            return {str(k["usage"]): color for k in self.layoutFor(device)}
        return {}

    @Slot(str, str, result=str)
    def previewZone(self, device, zone):
        zones = self._saved_lighting.get(device, {}).get("zones", {})
        color = (zones.get(zone) or zones.get("all") or {}).get("color", "")
        return "#" + color if len(color) == 6 else ("#9a5cff" if color == "cycle" else "#30333b")

    @Slot(str, result=str)
    def zoneColor(self, zone):
        zones = self._light.get("state", {}).get("zones", {})
        effect = zones.get(zone) or zones.get("all") or {}
        color = effect.get("color", "")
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
        params = {"device": device, "zone": zone}
        if effect == "off":
            params["color"] = "off"
        elif effect == "cycle":
            params.update(color="cycle", period=period, brightness=brightness)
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
        state["zones"][zone] = {"color": params["color"]}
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
            self._burst = {"clicks": len(burst),
                           "rate": round((len(burst) - 1) / span, 1) if span > 0 else 0.0}
        self.call("report_test_event", {"pad": "mouse", "button": name, "down": down,
                                        "x": round(x), "y": round(y)})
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
        if os.environ.get("LOGIMAGIC_DEVICE"):
            backend.openDevice(os.environ["LOGIMAGIC_DEVICE"])

        def grab():
            window.grabWindow().save(screenshot)
            app.quit()
        QTimer.singleShot(int(os.environ.get('LOGIMAGIC_SHOT_MS', '1500')), grab)
    code = app.exec()
    backend.shutdown()
    return code
