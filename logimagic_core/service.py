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
import signal
import socket
import socketserver
import threading
import time

from . import buttons, hidpp, layouts, lighting, macros
from .uinput import VirtualInput

DEVICES = {"g502": (0xC08B, 0xFF), "g512": (0xC33C, 0xFF), "g515": (0xC547, 0x01)}
LIGHTING_SW_ID = 0x0C  # separate from the button thread so replies never cross
ALLOW_INPUT_DEFAULT_S = 600
MAX_HOLD_MS = 10_000

KEY_NAMES = {
    0x110: "BTN_LEFT", 0x111: "BTN_RIGHT", 0x112: "BTN_MIDDLE", 0x113: "BTN_SIDE", 0x114: "BTN_EXTRA",
    1: "ESC", 14: "BACKSPACE", 15: "TAB", 28: "ENTER", 29: "LEFTCTRL", 42: "LEFTSHIFT",
    56: "LEFTALT", 57: "SPACE", 125: "LEFTMETA",
    **{code: char.upper() for char, (code, shift) in macros.TEXT_KEYS.items()
       if not shift and (char.isalnum())},
}


def socket_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "logimagic.sock")


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, "logimagic")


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
        self.lock = threading.Lock()

    def emit(self, code, value):
        with self.lock:
            if self.device is None:
                self.device = VirtualInput()
            self.device.emit(code, value)
        self.log.add("output", code=code, key=KEY_NAMES.get(code, str(code)), down=bool(value))

    def close(self):
        with self.lock:
            if self.device:
                self.device.close()
                self.device = None


class Service:
    def __init__(self, allow_input_s=0):
        self.log = EventLog()
        self.output = LoggedOutput(self.log)
        self.allow_input_until = time.monotonic() + allow_input_s if allow_input_s else 0
        self.players = {}
        self.button_thread = None
        self.button_stop = threading.Event()
        self.lock = threading.Lock()
        self.light_locks = {name: threading.Lock() for name in DEVICES}
        self.lighting_state = self._load_lighting()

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

    def _open_light(self, name):
        product, index = DEVICES[name]
        nodes = hidpp.find_hidpp_node(product=product)
        if not nodes:
            raise LookupError(f"{name} is not connected")
        return hidpp.Device(nodes[0], index, sw_id=LIGHTING_SW_ID)

    def restore_lighting(self):
        """Re-apply saved lighting, since devices forget it when they lose power."""
        for name, state in self.lighting_state.items():
            try:
                if state.get("mode") == "freestyle" and state.get("frame"):
                    self.set_keys({"device": name, "frame": state["frame"]}, "restore")
                for zone, effect in state.get("zones", {}).items():
                    self.set_color({"device": name, "zone": zone, **effect}, "restore")
            except Exception as error:
                self.log.add("error", where=f"restore {name}", message=str(error))

    # ----- state -------------------------------------------------------------
    def _macros(self):
        try:
            return {m["name"]: m for m in macros.load(os.path.join(config_dir(), "macros.json"))}
        except FileNotFoundError:
            return {}

    def _bindings(self):
        try:
            with open(os.path.join(config_dir(), "bindings.json")) as f:
                return json.load(f).get("g502", {})
        except FileNotFoundError:
            return {}

    def _require_input(self):
        if time.monotonic() >= self.allow_input_until:
            raise PermissionError("test input is off; switch on 'Allow test input' in LogiMagic first")

    # ----- methods -----------------------------------------------------------
    def status(self, params, client):
        left = max(0, self.allow_input_until - time.monotonic())
        return {
            "devices": self.devices(params, client),
            "bindings": self._bindings(),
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
        return {"name": macro["name"], "mode": macro["mode"], "held_ms": hold_ms,
                "presses_sent": sum(1 for e in sent if e["down"]), "events": sent}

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
            bindings, library = self._bindings(), self._macros()
            if not bindings:
                raise ValueError("no buttons bound; use 'logimagic bind G8 <macro>'")
            self.players = {int(b[1:]): macros.Player(library[n], self.output) for b, n in bindings.items()}
            self.button_stop.clear()
            self.button_thread = threading.Thread(target=self._button_loop, daemon=True)
            self.button_thread.start()
        return {"running": True, "bindings": bindings}

    def stop_bindings(self, params, client):
        self.button_stop.set()
        if self.button_thread:
            self.button_thread.join(timeout=3)
        return {"running": False}

    def _button_loop(self):
        product, index = DEVICES["g502"]
        try:
            with hidpp.Device(hidpp.find_hidpp_node(product=product)[0], index) as dev, \
                    buttons.ButtonSpy(dev) as spy:
                self.log.add("bindings", running=True)
                while not self.button_stop.is_set():
                    for button, pressed in spy.changes():
                        self.log.add("button", device="g502", button=f"G{button}", down=pressed)
                        player = self.players.get(button)
                        if player:
                            (player.press if pressed else player.release)()
        except Exception as error:  # report and stop rather than crash the service
            self.log.add("error", where="bindings", message=str(error))
        finally:
            for player in self.players.values():
                player.stop()
            self.log.add("bindings", running=False)

    def events(self, params, client):
        kinds = params.get("types")
        return self.log.since(int(params.get("since", 0)), kinds, int(params.get("limit", 500)))

    def report_test_event(self, params, client):
        """The Macro Dev pads post what they received here."""
        self.log.add("testpad", **{k: params[k] for k in params if k in
                                   ("pad", "kind", "key", "text", "button", "down", "x", "y")})
        return {"ok": True}

    def clear_testpad(self, params, client):
        self.log.add("testpad", kind="cleared")
        return {"ok": True}

    def set_color(self, params, client):
        name = params["device"]
        color, zone = params["color"], params.get("zone", "all")
        with self.light_locks[name], self._open_light(name) as dev:
            light = lighting.Lighting(dev)
            if color == "off":
                light.off(zone)
            elif color == "cycle":
                light.cycle(int(params.get("period", 8000)), int(params.get("brightness", 100)), zone)
            elif color == "onboard":
                light.release_control()
            else:
                light.fixed(lighting.parse_color(color), zone)
        if client != "restore":
            state = self.lighting_state.setdefault(name, {})
            state["mode"] = "preset"
            effect = {k: params[k] for k in ("color", "period", "brightness") if k in params}
            zones = state.setdefault("zones", {})
            if zone == "all":
                zones.clear()
            zones[zone] = effect
            self._save_lighting()
        self.log.add("lighting", device=name, color=color, zone=zone, source=client)
        return {"ok": True}

    def get_lighting(self, params, client):
        """Zones, effects, key layout and current key colours for the editor."""
        name = params["device"]
        result = {"device": name, "zones": [], "per_key": False, "layout": [], "frame": {},
                  "state": self.lighting_state.get(name, {})}
        with self.light_locks[name], self._open_light(name) as dev:
            light = lighting.Lighting(dev)
            result["zones"] = [{"zone": z, "name": n, "effects": sorted(e)} for z, n, e in light.zones()]
            result["per_key"] = bool(light.key_feature or light.key_v2_feature)
            if light.key_feature:
                result["frame"] = {str(k): v.hex() for k, v in light.read_keys().items()}
        if result["per_key"]:
            result["layout"] = layouts.layout(name)
            saved = result["state"].get("frame")
            if saved and not result["frame"]:
                result["frame"] = saved
        return result

    def set_keys(self, params, client):
        """Set a whole per-key frame: {"device": ..., "frame": {"41": "ff0000", ...}}."""
        name = params["device"]
        frame = {int(k): lighting.parse_color(v) for k, v in params["frame"].items()}
        with self.light_locks[name], self._open_light(name) as dev:
            light = lighting.Lighting(dev)
            if light.key_feature:
                light.off("all")
                current = light.read_keys()
                current.update({k: v for k, v in frame.items() if k in current})
                light.write_frame(current)
            else:
                light.keys(frame)
        if client != "restore":
            self.lighting_state[name] = {"mode": "freestyle",
                                         "frame": {str(k): v.hex() for k, v in frame.items()}}
            self._save_lighting()
        self.log.add("lighting", device=name, color=f"{len(frame)} keys", zone="keys", source=client)
        return {"ok": True}

    def lighting_state(self, params, client):
        return self.lighting_state

    METHODS = {
        "status": status, "devices": devices, "allow_input": allow_input,
        "list_macros": list_macros, "run_macro": run_macro, "send_click": send_click,
        "type_text": type_text, "start_bindings": start_bindings, "stop_bindings": stop_bindings,
        "events": events, "report_test_event": report_test_event, "clear_testpad": clear_testpad,
        "set_color": set_color, "get_lighting": get_lighting, "set_keys": set_keys,
        "lighting_state": lighting_state,
    }

    def call(self, method, params, client):
        handler = self.METHODS.get(method)
        if handler is None:
            raise KeyError(f"unknown method {method!r}")
        return handler(self, params or {}, client)


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        client = "cli"
        for line in self.rfile:
            try:
                request = json.loads(line)
            except ValueError:
                continue
            if request.get("method") == "hello":
                client = "mcp" if request.get("params", {}).get("client") == "mcp" else "gui"
                reply = {"id": request.get("id"), "result": {"client": client}}
            else:
                try:
                    result = self.server.service.call(request.get("method"), request.get("params"), client)
                    reply = {"id": request.get("id"), "result": result}
                except Exception as error:
                    reply = {"id": request.get("id"), "error": f"{type(error).__name__}: {error}"}
            self.wfile.write((json.dumps(reply) + "\n").encode())
            self.wfile.flush()


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve(allow_input_s=0):
    path = socket_path()
    if os.path.exists(path):
        try:
            socket.socket(socket.AF_UNIX).connect(path)
            raise SystemExit(f"logimagic: a service is already running on {path}")
        except ConnectionRefusedError:
            os.unlink(path)
    old_umask = os.umask(0o177)  # socket readable and writable by this user only
    try:
        server = _Server(path, _Handler)
    finally:
        os.umask(old_umask)
    server.service = Service(allow_input_s)
    threading.Thread(target=server.service.restore_lighting, daemon=True).start()

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    print(f"logimagic service listening on {path}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.service.stop_bindings({}, "cli")
        server.service.output.close()
        server.server_close()
        os.unlink(path)


class Client:
    """Line-JSON client for the service socket."""

    def __init__(self, kind="cli", path=None):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(path or socket_path())
        self.file = self.sock.makefile("rwb")
        self.next_id = 0
        if kind != "cli":
            self.call("hello", {"client": kind})

    def call(self, method, params=None):
        self.next_id += 1
        self.file.write((json.dumps({"id": self.next_id, "method": method, "params": params or {}}) + "\n").encode())
        self.file.flush()
        reply = json.loads(self.file.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply["result"]

    def close(self):
        self.sock.close()
