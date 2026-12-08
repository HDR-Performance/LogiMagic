"""Profiles, like G HUB's: a Desktop default plus profiles tied to applications.

A profile is a snapshot of what LogiMagic applies to the devices: lighting
(lighting.json), button assignments (bindings.json) and the per-device
settings sections of settings.json (DPI levels, report rate, Game Mode
keys). Switching saves the live state into the active profile, writes the
target profile's snapshot back, and re-applies it to the devices.

With automatic switching on, the service follows the focused window through
Hyprland's event socket: a window whose class matches one of a profile's
applications activates that profile; any other window activates Desktop.
A persistent profile, as in G HUB, turns automatic switching off.

Stored in ~/.config/logimagic/profiles.json.
"""

import copy
import glob
import json
import os
import re
import socket
import threading
import time

DEFAULT = "Desktop"
# settings.json keys that are app-wide rather than per profile
GLOBAL_KEYS = {"mcp", "assignments_on_start", "inactivity", "game_mode_extra_keys"}
# What a device shows when a profile has no lighting saved for it: its own
# out-of-box effect (G502 and G512 cycle; the G515 runs its on-board effect).
DEFAULT_LIGHTING = {
    "g502": {"mode": "preset", "zones": {"all": {"color": "cycle", "period": 8000, "brightness": 100}}},
    "g512": {"mode": "preset", "zones": {"all": {"color": "cycle", "period": 8000, "brightness": 100}}},
    "g515": {"mode": "preset", "zones": {"all": {"color": "onboard"}}},
}


def hyprland_socket():
    base = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "hypr")
    if not os.path.isdir(base):
        base = f"/run/user/{os.getuid()}/hypr"
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if signature:
        path = os.path.join(base, signature, ".socket2.sock")
        if os.path.exists(path):
            return path
    found = sorted(glob.glob(os.path.join(base, "*", ".socket2.sock")), key=os.path.getmtime)
    return found[-1] if found else None


class Profiles:
    def __init__(self, service, config_dir):
        self.service = service
        self.path = os.path.join(config_dir, "profiles.json")
        self.lock = threading.RLock()
        self.data = self._load()
        self.window = {"class": "", "title": ""}
        self.stop = threading.Event()

    # ----- storage ---------------------------------------------------------
    def _load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (FileNotFoundError, ValueError):
            data = {}
        data.setdefault("active", DEFAULT)
        data.setdefault("auto_switch", True)
        data.setdefault("persistent", "")
        data.setdefault("profiles", {})
        data["profiles"].setdefault(DEFAULT, {"apps": []})
        return data

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.data, f, indent=1)
        os.replace(self.path + ".tmp", self.path)

    # ----- snapshots --------------------------------------------------------
    def _bindings_file(self):
        return os.path.join(os.path.dirname(self.path), "bindings.json")

    def rewrite_bindings(self, rewrite):
        """Update the live bindings and every saved snapshot under the profile lock."""
        with self.lock:
            path = self._bindings_file()
            try:
                with open(path) as f:
                    bindings = json.load(f)
            except FileNotFoundError:
                bindings = {}
            active_changes = rewrite(bindings)
            if active_changes:
                self._write_bindings(bindings)

            changed = False
            for profile in self.data["profiles"].values():
                snapshot = profile.get("snapshot", {})
                if rewrite(snapshot.get("bindings", {})):
                    changed = True
            if changed:
                self._save()
            return sorted(active_changes)

    def _write_bindings(self, bindings):
        path = self._bindings_file()
        with open(path + ".tmp", "w") as f:
            json.dump(bindings, f, indent=1)
        os.replace(path + ".tmp", path)

    def capture(self):
        """The live state that belongs to a profile."""
        svc = self.service
        try:
            with open(self._bindings_file()) as f:
                bindings = json.load(f)
        except (FileNotFoundError, ValueError):
            bindings = {}
        settings = {
            section: {k: v for k, v in values.items() if k not in GLOBAL_KEYS}
            for section, values in svc.settings.items()
            if section not in GLOBAL_KEYS
        }
        return {"lighting": copy.deepcopy(svc.lighting_state), "bindings": bindings, "settings": settings}

    def apply(self, snapshot):
        """Write a snapshot back and send it to the devices."""
        svc = self.service
        if "lighting" in snapshot:
            lighting = copy.deepcopy(snapshot["lighting"])
            # A device lit by the previous profile but not by this one goes back
            # to its default; devices nobody configured are left alone.
            for device in svc.lighting_state:
                if device not in lighting and device in DEFAULT_LIGHTING:
                    lighting[device] = copy.deepcopy(DEFAULT_LIGHTING[device])
            for device in tuple(svc.animators):
                svc._stop_animation(device)
            svc.lighting_state.clear()
            svc.lighting_state.update(lighting)
            svc._save_lighting()
        if "bindings" in snapshot:
            self._write_bindings(snapshot["bindings"])
            svc.g512_reload.set()
        for section, values in snapshot.get("settings", {}).items():
            svc.settings.setdefault(section, {}).update(values)
        svc._save_settings()
        running = bool(svc.button_thread and svc.button_thread.is_alive())
        if running:
            svc.stop_bindings({}, "profile")
        svc.restore_lighting()
        svc.dpi_index = svc.settings.get("g502", {}).get("dpi_default", 0)
        svc.dpi_shifted = False
        try:
            svc._apply_dpi()
        except Exception as error:
            svc.log.add("error", where="profile dpi", message=str(error))
        if running:
            svc.start_bindings({}, "profile")

    # ----- operations ----------------------------------------------------------
    def summary(self):
        with self.lock:
            return {
                "active": self.data["active"],
                "auto_switch": self.data["auto_switch"],
                "persistent": self.data["persistent"],
                "window": self.window,
                "profiles": [
                    {"name": n, "apps": p.get("apps", []), "default": n == DEFAULT}
                    for n, p in self.data["profiles"].items()
                ],
            }

    def switch(self, name, reason="manual"):
        with self.lock:
            if name not in self.data["profiles"]:
                raise KeyError(f"no profile named {name!r}")
            current = self.data["active"]
            if name == current:
                return self.summary()
            self.data["profiles"][current]["snapshot"] = self.capture()
            target = self.data["profiles"][name]
            if "snapshot" not in target:  # a new profile starts as a copy of the current one
                target["snapshot"] = copy.deepcopy(self.data["profiles"][current]["snapshot"])
            self.data["active"] = name
            self._save()
            self.apply(target["snapshot"])
        self.service.log.add("profile", name=name, previous=current, reason=reason)
        return self.summary()

    def create(self, name, apps=(), copy_from=None):
        name = str(name).strip()
        if not name or len(name) > 60:
            raise ValueError("give a profile name of 1-60 characters")
        with self.lock:
            if name in self.data["profiles"]:
                raise ValueError(f"profile {name!r} already exists")
            source = copy_from or self.data["active"]
            if source not in self.data["profiles"]:
                raise KeyError(f"no profile named {source!r}")
            snapshot = (
                self.capture()
                if source == self.data["active"]
                else copy.deepcopy(self.data["profiles"][source].get("snapshot") or self.capture())
            )
            self.data["profiles"][name] = {"apps": [str(a) for a in apps], "snapshot": snapshot}
            self._save()
        return self.summary()

    def delete(self, name):
        with self.lock:
            if name == DEFAULT:
                raise ValueError("the Desktop profile can't be deleted")
            if name not in self.data["profiles"]:
                raise KeyError(f"no profile named {name!r}")
            was_active = self.data["active"] == name
            if self.data["persistent"] == name:
                self.data["persistent"] = ""
        if was_active:
            self.switch(DEFAULT, "deleted")
        with self.lock:
            del self.data["profiles"][name]
            self._save()
        return self.summary()

    def rename(self, name, new_name):
        new_name = str(new_name).strip()
        with self.lock:
            if name == DEFAULT:
                raise ValueError("the Desktop profile can't be renamed")
            if name not in self.data["profiles"] or not new_name or new_name in self.data["profiles"]:
                raise ValueError("can't rename to that name")
            self.data["profiles"] = {(new_name if n == name else n): p for n, p in self.data["profiles"].items()}
            for key in ("active", "persistent"):
                if self.data[key] == name:
                    self.data[key] = new_name
            self._save()
        return self.summary()

    def set_apps(self, name, apps):
        with self.lock:
            if name == DEFAULT:
                raise ValueError("Desktop is used for every other application")
            self.data["profiles"][name]["apps"] = [str(a).strip() for a in apps if str(a).strip()]
            self._save()
        return self.summary()

    def set_options(self, auto_switch=None, persistent=None):
        with self.lock:
            if auto_switch is not None:
                self.data["auto_switch"] = bool(auto_switch)
            if persistent is not None:
                if persistent and persistent not in self.data["profiles"]:
                    raise KeyError(f"no profile named {persistent!r}")
                self.data["persistent"] = persistent
            self._save()
        if persistent:
            self.switch(persistent, "persistent")
        return self.summary()

    # ----- automatic switching ---------------------------------------------------
    def profile_for(self, window_class):
        wanted = window_class.lower()
        for name, profile in self.data["profiles"].items():
            for app in profile.get("apps", []):
                app = app.lower()
                if app == wanted or (app.startswith("re:") and re.search(app[3:], wanted)):
                    return name
        return DEFAULT

    def on_focus(self, window_class, title):
        self.window = {"class": window_class, "title": title[:120]}
        with self.lock:
            if not self.data["auto_switch"] or self.data["persistent"] or not window_class:
                return
            target = self.profile_for(window_class)
        # Desktop follows any app without a profile, like G HUB.
        if target != self.data["active"]:
            try:
                self.switch(target, f"focus {window_class}")
            except Exception as error:
                self.service.log.add("error", where="profile switch", message=str(error))

    def open_windows(self):
        """Classes and titles of the open windows (j/clients), for "Add app"."""
        path = hyprland_socket()
        if not path:
            return []
        try:
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(2)
                sock.connect(os.path.join(os.path.dirname(path), ".socket.sock"))
                sock.sendall(b"j/clients")
                reply = b""
                while chunk := sock.recv(65536):
                    reply += chunk
            seen = {}
            for client in json.loads(reply or b"[]"):
                cls = client.get("class", "")
                if cls and cls not in seen:
                    seen[cls] = client.get("title", "")[:80]
            return [{"class": c, "title": t} for c, t in sorted(seen.items())]
        except (OSError, ValueError):
            return []

    def _ask_active_window(self, path):
        """Ask Hyprland's request socket for the focused window (j/activewindow)."""
        try:
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(2)
                sock.connect(os.path.join(os.path.dirname(path), ".socket.sock"))
                sock.sendall(b"j/activewindow")
                reply = b""
                while chunk := sock.recv(65536):
                    reply += chunk
            info = json.loads(reply or b"{}")
            self.window = {"class": info.get("class", ""), "title": info.get("title", "")[:120]}
        except (OSError, ValueError):
            pass

    def watch(self):
        """Follow Hyprland's activewindow events until stopped; reconnect if needed."""
        path = hyprland_socket()
        if path:
            self._ask_active_window(path)
        while not self.stop.is_set():
            path = hyprland_socket()
            if not path:
                self.stop.wait(10)
                continue
            try:
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.connect(path)
                    sock.settimeout(1.0)
                    buffer = b""
                    while not self.stop.is_set():
                        try:
                            chunk = sock.recv(4096)
                        except socket.timeout:
                            continue
                        if not chunk:
                            break
                        buffer += chunk
                        *lines, buffer = buffer.split(b"\n")
                        for line in lines:
                            event, _, data = line.decode("utf-8", "replace").partition(">>")
                            if event == "activewindow":
                                window_class, _, title = data.partition(",")
                                self.on_focus(window_class, title)
            except OSError:
                pass
            time.sleep(2)
