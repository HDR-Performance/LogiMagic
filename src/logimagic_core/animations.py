"""Software lighting animations for per-key keyboards (G515 over 8081, G512 over 8080).

The keyboards have no hardware Color wave or Starlight that LogiMagic can
drive, and the G515 shows no zone effects at all, so the service renders the
frames itself and streams them, as G HUB's Animations do:

- Animation turns a spec and a key layout into a frame for any time t.
- Sink8081 / Sink8080 send a frame to one keyboard.
- Animator runs the loop on a thread and can pause while the keyboard idles.

A spec is a plain dict, saved as-is in lighting.json:
    {"effect": "breathing" | "cycle" | "wave" | "starlight",
     "color": "rrggbb", "background": "rrggbb", "period": ms,
     "brightness": 1-100, "direction": "right" | "left" | "down" | "up" | "out" | "in"}
"""

import colorsys
import math
import random
import threading
import time

from . import lighting

EFFECTS = ("breathing", "cycle", "wave", "starlight")
DIRECTIONS = ("right", "left", "down", "up", "out", "in")
DEFAULTS = {
    "breathing": {"color": "ff3030", "period": 4000, "brightness": 100},
    "cycle": {"period": 8000, "brightness": 100},
    "wave": {"period": 4000, "brightness": 100, "direction": "right"},
    "starlight": {"color": "ffffff", "background": "101040", "period": 1500, "brightness": 100},
}
FPS = {"g515": 12, "g512": 10, "g502": 10}  # Allow the G515 receiver time between frame commits.


def normalize(params):
    """Check an effect request and return the spec to run and save."""
    effect = str(params.get("effect", "")).lower()
    if effect not in EFFECTS:
        raise ValueError(f"effect must be one of {', '.join(EFFECTS)}")
    spec = {"effect": effect, **DEFAULTS[effect]}
    for key in spec:
        if key in params and params[key] not in (None, ""):
            spec[key] = params[key]
    for key in ("color", "background"):
        if key in spec:
            spec[key] = lighting.parse_color(str(spec[key])).hex()
    spec["period"] = int(spec["period"])
    spec["brightness"] = int(spec["brightness"])
    if not 300 <= spec["period"] <= 60000:
        raise ValueError("period must be 300-60000 ms")
    if not 1 <= spec["brightness"] <= 100:
        raise ValueError("brightness must be 1-100")
    if "direction" in spec and spec["direction"] not in DIRECTIONS:
        raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")
    return spec


def _rgb(r, g, b):
    return bytes(max(0, min(255, round(c * 255))) for c in (r, g, b))


class Animation:
    """Renders a spec over a key layout ([{usage, x, y, w, h}]). Keys in
    `extra` (lights without a place in the layout) follow the first key."""

    def __init__(self, spec, layout, extra=(), seed=None):
        self.spec = spec
        self.usages = [k["usage"] for k in layout]
        known = set(self.usages)
        self.extra = [u for u in extra if u not in known]
        width = max((k["x"] + k["w"] for k in layout), default=1)
        height = max((k["y"] + k["h"] for k in layout), default=1)
        self.pos = {k["usage"]: ((k["x"] + k["w"] / 2) / width, (k["y"] + k["h"] / 2) / height) for k in layout}
        self.color = bytes.fromhex(spec.get("color", "ffffff"))
        self.background = bytes.fromhex(spec.get("background", "000000"))
        self.level = spec["brightness"] / 100
        self.period = spec["period"] / 1000
        self.random = random.Random(seed)
        self.stars = {}  # usage → start time
        self.last_t = 0.0

    def _phase(self, usage):
        x, y = self.pos.get(usage, (0.0, 0.0))
        return {
            "right": -x,
            "left": x,
            "down": -y,
            "up": y,
            "out": -math.hypot(x - 0.5, (y - 0.5) * 0.4),
            "in": math.hypot(x - 0.5, (y - 0.5) * 0.4),
        }[self.spec.get("direction", "right")]

    def frame(self, t):
        """{usage: RGB bytes} at t seconds."""
        effect = self.spec["effect"]
        if effect == "breathing":
            level = (1 - math.cos(2 * math.pi * t / self.period)) / 2 * self.level
            rgb = bytes(round(c * level) for c in self.color)
            frame = dict.fromkeys(self.usages, rgb)
        elif effect == "cycle":
            rgb = _rgb(*colorsys.hsv_to_rgb((t / self.period) % 1.0, 1, self.level))
            frame = dict.fromkeys(self.usages, rgb)
        elif effect == "wave":
            # Neighbouring keys often share a colour after rounding the hue to
            # 1/48 turns, so the G515 can send them as one range.
            frame = {
                u: _rgb(
                    *colorsys.hsv_to_rgb(round(((t / self.period + self._phase(u)) % 1.0) * 48) / 48, 1, self.level)
                )
                for u in self.usages
            }
        else:
            frame = self._starlight(t)
        if self.extra and self.usages:
            first = frame[self.usages[0]]
            frame.update(dict.fromkeys(self.extra, first))
        return frame

    def _starlight(self, t):
        life = self.period
        dt = max(0.0, t - self.last_t)
        self.last_t = t
        # About one key in eight is lit at any time.
        expected = dt * len(self.usages) / 8 / life
        count = int(expected) + (self.random.random() < expected % 1)
        idle = [u for u in self.usages if u not in self.stars]
        for usage in self.random.sample(idle, min(count, len(idle))):
            self.stars[usage] = t
        back = bytes(round(c * self.level) for c in self.background)
        frame = dict.fromkeys(self.usages, back)
        for usage, start in list(self.stars.items()):
            age = (t - start) / life
            if age >= 1:
                del self.stars[usage]
                continue
            mix = math.sin(math.pi * age)
            frame[usage] = bytes(round((b + (s - b) * mix) * self.level) for b, s in zip(self.background, self.color))
        return frame


class Sink8081:
    """Streams frames to an 8081 keyboard (G515): take control and select
    per-key mode once, then only ranges and a commit per frame (no zone select,
    which fails with "busy" while the keyboard is idle)."""

    def __init__(self, open_device, lock):
        self.open_device = open_device
        self.lock = lock
        self.dev = None
        self.light = None
        self.need_select = True
        self.need_control = False
        self.last_frame = None

    def send(self, frame):
        with self.lock:
            if self.dev is None:
                self.dev = self.open_device()
                self.light = lighting.Lighting(self.dev)
                self.need_select = True
            if self.need_select:
                self.light._keys_8081(frame, None)
                self.need_select = self.need_control = False
                self.last_frame = frame
                return
            if self.need_control:
                self.light.take_control()
                self.need_control = False
                self.last_frame = None
            if frame != self.last_frame:
                self.light.send_ranges_8081(frame)
                self.last_frame = frame

    def reset(self, select=True):
        """Renew control before the next frame, reselecting per-key mode if requested."""
        with self.lock:
            if select:
                self.need_select = True
            else:
                self.need_control = True

    def close(self):
        with self.lock:
            if self.dev:
                self.dev.close()
            self.dev = self.light = self.last_frame = None


class Sink8080:
    """Streams frames to an 8080 keyboard (G512): zone effect off once, then a
    whole frame per commit (keys left out of a commit go dark)."""

    def __init__(self, open_device, lock):
        self.open_device = open_device
        self.lock = lock
        self.dev = None
        self.light = None
        self.need_select = True
        self.last_frame = None

    def keys(self):
        """Every light the keyboard reports, so the animation covers them all."""
        with self.lock:
            self._open()
            return list(self.light.read_keys())

    def _open(self):
        if self.dev is None:
            self.dev = self.open_device()
            self.light = lighting.Lighting(self.dev)
            self.need_select = True
            self.last_frame = None

    def send(self, frame):
        with self.lock:
            self._open()
            if self.need_select:
                self.light.off("all")
                self.need_select = False
            if frame != self.last_frame:
                self.light.write_animation_frame_8080(frame)
                self.last_frame = frame

    def reset(self, select=True):
        with self.lock:
            self.need_select = True
            self.last_frame = None

    def close(self):
        with self.lock:
            if self.dev:
                self.dev.close()
            self.dev = self.light = None


MOUSE_AUDIO_ZONES = {"primary": 0, "logo": 1}


class MouseZoneSink:
    """Stream changed colors to the G502 Primary and Logo LEDs."""

    def __init__(self, opener, lock):
        self.opener = opener
        self.lock = lock
        self.dev = None
        self.light = None
        self.zones = []
        self.colors = {}

    def send(self, frame):
        with self.lock:
            if self.dev is None:
                self.dev = self.opener()
                self.light = lighting.Lighting(self.dev)
                self.zones = self.light.zones()
            for zone, name, effects in self.zones:
                key = MOUSE_AUDIO_ZONES.get(name)
                if key is not None and key in frame and self.colors.get(key) != frame[key]:
                    self.light.write_zone_color(zone, effects, frame[key])
                    self.colors[key] = frame[key]

    def close(self):
        with self.lock:
            if self.dev:
                self.dev.close()
            self.dev = self.light = None
            self.colors.clear()


class Animator:
    """Runs an Animation into a sink at a fixed frame rate on its own thread."""

    def __init__(self, animation, sink, fps, on_error=None, activity=None):
        self.animation = animation
        self.sink = sink
        self.interval = 1 / fps
        self.on_error = on_error
        self.activity = activity
        self.last_frame = animation.frame(0.0)
        self._animation_lock = threading.Lock()
        self._stop = threading.Event()
        self._running = threading.Event()  # cleared while paused
        self._running.set()
        self._idle = threading.Event()  # set while the loop isn't sending
        self._idle.set()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.t0 = time.monotonic()

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._running.set()
        if self.thread.is_alive() and self.thread is not threading.current_thread():
            self.thread.join(timeout=3)
        self.sink.close()
        if self.activity:
            self.activity.close()

    def pause(self):
        """Stop sending and wait for a frame in flight to finish."""
        self._running.clear()
        self._idle.wait(timeout=2)

    def resume(self, select=False):
        self.sink.reset(select)
        self._running.set()

    def update(self, animation):
        """Change the running effect without reopening its lighting transport."""
        with self._animation_lock:
            now = time.monotonic()
            previous = self.animation
            if animation.spec["effect"] == previous.spec["effect"]:
                scale = animation.period / previous.period
                elapsed = now - self.t0
                if animation.spec["effect"] == "starlight":
                    animation.stars = {usage: start * scale for usage, start in previous.stars.items()}
                    animation.last_t = previous.last_t * scale
                    animation.random.setstate(previous.random.getstate())
                else:
                    elapsed %= previous.period
                self.t0 = now - elapsed * scale
            else:
                self.t0 = now
            self.animation = animation

    @property
    def paused(self):
        return not self._running.is_set()

    def _loop(self):
        failures = 0
        while not self._stop.is_set():
            self._running.wait()
            if self._stop.is_set():
                break
            started = time.monotonic()
            if self.activity and not self.activity.active(started):
                self._stop.wait(0.25)
                continue
            self._idle.clear()
            try:
                if self._running.is_set():
                    with self._animation_lock:
                        frame = self.animation.frame(max(0.0, started - self.t0))
                    self.sink.send(frame)
                    self.last_frame = frame
                    failures = 0
            except Exception as error:  # keyboard asleep, unplugged or busy
                failures += 1
                self.sink.close()
                if failures == 1 and self.on_error:
                    self.on_error(error)
                self._idle.set()
                self._stop.wait(min(10, 2 * failures))
                continue
            finally:
                self._idle.set()
            self._stop.wait(max(0.0, self.interval - (time.monotonic() - started)))
