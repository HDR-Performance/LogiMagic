"""Lighting control for HID++ 2.0 devices, from the formats in hidpp-protocol-notes.md.

Supported features:
    8070 COLOR_LED_EFFECTS   zone effects (G502, G512)
    8071 RGB_EFFECTS         zone effects (G515)
    8080 PER_KEY_LIGHTING    per-key colours, HID usage key IDs (G512)
    8081 PER_KEY_LIGHTING_V2 per-key colour ranges, usage − 3 key IDs (G515)
"""

import time
from collections import Counter

from ..hal.hidpp import HidppBusy
from .rgb_frames import animation_packets

COLOR_LED_EFFECTS = 0x8070
RGB_EFFECTS = 0x8071
PER_KEY_LIGHTING = 0x8080
PER_KEY_LIGHTING_V2 = 0x8081

EFFECT_OFF, EFFECT_FIXED, EFFECT_CYCLE, EFFECT_BREATHING = 0x00, 0x01, 0x03, 0x0A
EFFECT_RIPPLE_S = 0x17
EFFECT_NAMES = {
    0x00: "off",
    0x01: "fixed",
    0x03: "cycle",
    0x04: "color wave",
    0x05: "unknown",
    0x0A: "breathing",
    0x0B: "ripple",
    EFFECT_RIPPLE_S: "ripple",
}
# Defaults observed on the G512. Custom settings need separate captures.
G512_EFFECT_PRESETS = {
    "wave": (0x04, bytes.fromhex("00 00 00 00 00 00 88 01 64 13")),
    "ripple": (0x0B, bytes.fromhex("5e 5e 5e 00 00 14 00 00 00 00")),
}
ZONE_NAMES = {1: "primary", 2: "logo"}
RAMP = 0x02  # G HUB sends this after the colour in every fixed effect

# 8081 key IDs (usage − 3) that exist on the G515 TKL, as G HUB paints them.
G515_KEY_RANGES = [(0x01, 0x2E), (0x30, 0x4F), (0x62, 0x62), (0x68, 0x6F)]

KEY_USAGES = {
    **{chr(ord("a") + i): 0x04 + i for i in range(26)},
    **{str((i + 1) % 10): 0x1E + i for i in range(10)},
    **{f"f{i + 1}": 0x3A + i for i in range(12)},
    "enter": 0x28,
    "esc": 0x29,
    "backspace": 0x2A,
    "tab": 0x2B,
    "space": 0x2C,
    "minus": 0x2D,
    "equal": 0x2E,
    "leftbrace": 0x2F,
    "rightbrace": 0x30,
    "backslash": 0x31,
    "semicolon": 0x33,
    "apostrophe": 0x34,
    "grave": 0x35,
    "comma": 0x36,
    "dot": 0x37,
    "slash": 0x38,
    "capslock": 0x39,
    "printscreen": 0x46,
    "scrolllock": 0x47,
    "pause": 0x48,
    "insert": 0x49,
    "home": 0x4A,
    "pageup": 0x4B,
    "delete": 0x4C,
    "end": 0x4D,
    "pagedown": 0x4E,
    "right": 0x4F,
    "left": 0x50,
    "down": 0x51,
    "up": 0x52,
    "lctrl": 0xE0,
    "lshift": 0xE1,
    "lalt": 0xE2,
    "lmeta": 0xE3,
    "rctrl": 0xE4,
    "rshift": 0xE5,
    "ralt": 0xE6,
    "rmeta": 0xE7,
}
GROUPS = {
    "wasd": ["w", "a", "s", "d"],
    "fkeys": [f"f{i}" for i in range(1, 13)],
    "numbers": [str(i) for i in range(10)],
    "arrows": ["up", "down", "left", "right"],
    "modifiers": ["lctrl", "lshift", "lalt", "lmeta", "rctrl", "rshift", "ralt", "rmeta"],
}


def g515_key_id(usage):
    """8081 key ID on the G515: usage − 3, with the modifiers E0–E7 at 0x68–0x6F."""
    return 0x68 + (usage - 0xE0) if usage >= 0xE0 else usage - 3


class LightingError(Exception):
    pass


def parse_color(text):
    text = text.lstrip("#")
    if len(text) != 6:
        raise LightingError(f"colour must be RRGGBB, got {text!r}")
    return bytes.fromhex(text)


def key_usage(name):
    name = name.lower()
    if name.startswith("0x"):
        return int(name, 16)
    if name not in KEY_USAGES:
        raise LightingError(f"unknown key {name!r}")
    return KEY_USAGES[name]


def expand_keys(names):
    usages = []
    for name in names:
        usages += [key_usage(k) for k in GROUPS.get(name.lower(), [name])]
    return usages


class Lighting:
    def __init__(self, device):
        self.dev = device
        self.zone_feature = device.feature_index(COLOR_LED_EFFECTS)
        self.rgb_feature = None if self.zone_feature else device.feature_index(RGB_EFFECTS)
        self.key_feature = device.feature_index(PER_KEY_LIGHTING)
        self.key_v2_feature = None if self.key_feature else device.feature_index(PER_KEY_LIGHTING_V2)
        if not (self.zone_feature or self.rgb_feature):
            raise LightingError("device has no supported lighting feature")

    def _effect_info(self, zone, index):
        feature = self.zone_feature or self.rgb_feature
        function = 2 if self.zone_feature else 0
        reply = self.dev.request(feature, function, bytes([zone, index]))
        return (reply[2] << 8) | reply[3]

    def zones(self):
        """Return [(zone, name, {effect_id: effect_index})]."""
        result = []
        if self.zone_feature:
            for zone in range(self.dev.request(self.zone_feature, 0)[0]):
                info = self.dev.request(self.zone_feature, 1, bytes([zone]))
                location = (info[1] << 8) | info[2]
                effects = {self._effect_info(zone, i): i for i in range(info[3])}
                result.append((zone, ZONE_NAMES.get(location, f"zone{zone}"), effects))
        else:
            # 8071 function 0 [zone][ff] returns the zone's effect count at byte 4.
            count = self.dev.request(self.rgb_feature, 0, b"\x00\xff")[4]
            effects = {self._effect_info(0, i): i for i in range(count)}
            result.append((0, "primary", effects))
        return result

    def _select(self, zone_name):
        zones = self.zones()
        chosen = [z for z in zones if zone_name in ("all", z[1])]
        if not chosen:
            names = ", ".join(z[1] for z in zones)
            raise LightingError(f"no zone {zone_name!r}; this device has: {names}")
        return chosen

    def take_control(self, idle=False):
        """8071 devices ignore effect writes until software takes control.

        G HUB sends [01 03 05] while the keyboard is active and [01 03 03]
        after the keyboard reports it went idle (8071 event 1, state 0).
        """
        if self.rgb_feature:
            self.dev.request(self.rgb_feature, 5, b"\x01\x03\x03" if idle else b"\x01\x03\x05")

    def get_inactivity(self):
        """Read the current 8071 inactivity thresholds in seconds."""
        if not self.rgb_feature:
            raise LightingError("device has no RGB_EFFECTS inactivity timers")
        reply = self.dev.request(self.rgb_feature, 7, bytes(7))
        if len(reply) < 7 or reply[0] != 0:
            raise LightingError("unexpected inactivity timer response")
        return {"dim_after": int.from_bytes(reply[3:5], "big"), "off_after": int.from_bytes(reply[5:7], "big")}

    def _startup_effect_config(self):
        if self.zone_feature:
            request = b"\x00\x01"
            reply = self.dev.request(self.zone_feature, 4, request)
            parameter_count = 2
        else:
            request = b"\x00\x00\x01"
            reply = self.dev.request(self.rgb_feature, 3, request)
            parameter_count = 6
        state = len(request)
        if len(reply) < state + 1 + parameter_count or reply[:state] != request or reply[state] not in (1, 2):
            raise LightingError("unexpected startup effect response")
        return reply[state] == 1, reply[state + 1 : state + 1 + parameter_count]

    def startup_effect_enabled(self):
        """Read the keyboard firmware's boot-effect flag."""
        return self._startup_effect_config()[0]

    def set_startup_effect(self, enabled):
        """Change the firmware flag while preserving the effect parameters."""
        current, parameters = self._startup_effect_config()
        if current == enabled:
            return current
        config = b"\x00\x01" + bytes([1 if enabled else 2]) + parameters
        if self.zone_feature:
            self.dev.request(self.zone_feature, 5, config)
        else:
            self.dev.request(self.rgb_feature, 3, b"\x01" + config)
        if self._startup_effect_config() != (enabled, parameters):
            raise LightingError("keyboard did not confirm the startup effect setting")
        return enabled

    def set_inactivity(self, dim_after, off_after):
        """Set the 8071 inactivity thresholds, in seconds from last activity."""
        if not 1 <= dim_after < off_after <= 65535:
            raise ValueError("Inactivity timers must satisfy 1 ≤ dim after < off after ≤ 65535 seconds")
        if not self.rgb_feature:
            raise LightingError("device has no RGB_EFFECTS inactivity timers")
        payload = b"\x01\x00\x00" + dim_after.to_bytes(2, "big") + off_after.to_bytes(2, "big")
        self.dev.request(self.rgb_feature, 7, payload)

    def release_control(self):
        """Hand an 8071 device's lighting back to its own (on-board) effect."""
        if not self.rgb_feature:
            raise LightingError("only 8071 devices have a software-control switch")
        self.dev.request(self.rgb_feature, 5, b"\x01\x00\x00")

    def _set_effect(self, zone, effects, effect_id, params):
        if effect_id not in effects:
            raise LightingError(f"zone {zone} does not support effect {effect_id:#x}")
        params = bytes(params).ljust(10, b"\x00")
        if self.zone_feature:
            self.dev.request(self.zone_feature, 3, bytes([zone, effects[effect_id]]) + params)
        else:
            # 8071 carries a 12th parameter byte that G HUB always sets to 1.
            self.take_control()
            payload = bytes([zone, effects[effect_id]]) + params + b"\x00\x00\x01"
            self.dev.request(self.rgb_feature, 1, payload)

    def fixed(self, color, zone="all"):
        if self.key_v2_feature:
            # The G515 accepts zone effects but doesn't show them; paint every key, as G HUB does.
            self._keys_8081({}, color)
            return
        for z, _name, effects in self._select(zone):
            self._set_effect(z, effects, EFFECT_FIXED, color + bytes([RAMP]))

    def write_zone_color(self, zone, effects, color):
        """Write a fixed RGB value using a cached zone effect inventory."""
        self._set_effect(zone, effects, EFFECT_FIXED, color + bytes([RAMP]))

    def off(self, zone="all"):
        if self.key_v2_feature:
            self._keys_8081({}, b"\x00\x00\x00")
            return
        for z, _name, effects in self._select(zone):
            self._set_effect(z, effects, EFFECT_OFF, b"")

    def cycle(self, period_ms=8000, brightness=100, zone="all"):
        if not self.zone_feature:
            raise LightingError("colour cycle is only decoded for 8070 devices so far")
        if not 1000 <= period_ms <= 65535 or not 1 <= brightness <= 100:
            raise LightingError("period must be 1000–65535 ms and brightness 1–100")
        params = bytes(5) + period_ms.to_bytes(2, "big") + bytes([brightness])
        for z, _name, effects in self._select(zone):
            self._set_effect(z, effects, EFFECT_CYCLE, params)

    def breathe(self, color, period_ms=3000, brightness=100, zone="all"):
        """Hardware breathing (effect 0x0a) on 8070 zones. Checked on the G502 and G512:
        params [R G B][period u16 BE][00][brightness %]."""
        if not self.zone_feature:
            raise LightingError(
                "hardware breathing is only decoded for 8070 devices; use the software animation on per-key keyboards"
            )
        if not 500 <= period_ms <= 65535 or not 1 <= brightness <= 100:
            raise LightingError("period must be 500–65535 ms and brightness 1–100")
        params = bytes(color) + period_ms.to_bytes(2, "big") + bytes([0, brightness])
        for z, _name, effects in self._select(zone):
            self._set_effect(z, effects, EFFECT_BREATHING, params)

    def g515_breathe(self, color, period_ms=4000, brightness=100, zone="all"):
        """Select the G515's native 8071 Breathing preset."""
        if not self.rgb_feature or not self.key_v2_feature:
            raise LightingError("G515 Breathing requires 8071 and 8081")
        if not 500 <= period_ms <= 65535 or not 1 <= brightness <= 100:
            raise LightingError("period must be 500–65535 ms and brightness 1–100")
        for index, _name, effects in self._select(zone):
            if EFFECT_BREATHING not in effects:
                raise LightingError("Breathing is unavailable in the selected zone")
            payload = (
                bytes([index, effects[EFFECT_BREATHING]])
                + bytes(color)
                + period_ms.to_bytes(2, "big")
                + bytes([0, brightness, 0, 0, 0, 1])
            )
            self.take_control()
            self.dev.request(self.rgb_feature, 1, payload)

    def g515_ripple(self, color: bytes, zone: str = "all") -> None:
        """Select the G515's key-triggered Ripple at its default rate."""
        if not self.rgb_feature or not self.key_v2_feature:
            raise LightingError("G515 Ripple requires 8071 and 8081")
        for index, _name, effects in self._select(zone):
            if EFFECT_RIPPLE_S not in effects:
                raise LightingError("Ripple is unavailable in the selected zone")
            params = color + bytes.fromhex("ff 00 00 00 32 00 00")
            self.take_control()
            self.dev.request(self.rgb_feature, 1, bytes([index, effects[EFFECT_RIPPLE_S]]) + params + b"\x01")

    def zone_color(self, zone):
        """The colour an 8070 zone shows right now (function 12), even mid-effect."""
        if not self.zone_feature:
            raise LightingError("reading the zone colour needs 8070")
        return bytes(self.dev.request(self.zone_feature, 12, bytes([zone]))[1:4])

    def g512_preset(self, preset, zone="all"):
        """Select a G512 hardware effect with its captured default parameters."""
        if not self.zone_feature:
            raise LightingError("this preset requires 8070 lighting")
        effect_id, params = G512_EFFECT_PRESETS[preset]
        chosen = self._select(zone)
        if any(effect_id not in effects for _, _, effects in chosen):
            raise LightingError(f"{preset} is unavailable in the selected zone")
        for index, _name, effects in chosen:
            self._set_effect(index, effects, effect_id, params)

    def keys(self, colors, base=None):
        """Set per-key colours. colors maps HID usage → RGB bytes."""
        if self.key_feature:
            self._keys_8080(colors, base)
        elif self.key_v2_feature:
            self._keys_8081(colors, base)
        else:
            raise LightingError("device has no per-key lighting")

    def _keys_8080(self, colors, base):
        # Each commit replaces the whole frame, so start from the current colours.
        frame = self.read_keys()
        if base is not None:
            frame = dict.fromkeys(frame, base)
        frame.update(colors)
        self.off(zone="all")  # G HUB switches the zone effect off before a frame
        self.write_frame(frame)

    def read_keys(self, page=1):
        """Return {key: RGB bytes} for a page of an 8080 device's current frame."""
        if not self.key_feature:
            raise LightingError("reading key colours needs 8080 per-key lighting")
        page_id = page.to_bytes(2, "big")
        frame = {}
        # Function 1's second field is not a reliable count, so read until the list ends.
        for offset in range(0, 256, 14):
            reply = self.dev.request(self.key_feature, 2, page_id + offset.to_bytes(2, "big"))
            entries = [reply[4 + 4 * i : 8 + 4 * i] for i in range(14)]
            for entry in entries:
                if len(entry) < 4 or entry[0] == 0:
                    return frame
                frame[entry[0]] = bytes(entry[1:4])
        return frame

    def write_frame(self, frame, page=1):
        """Write {key: RGB} with 64-byte reports (14 keys each), then commit."""
        self._stage_frame_8080(frame, page)
        self.dev.request(self.key_feature, 5)

    def write_animation_frame_8080(self, frame, page=1):
        """Stage a complete animation frame using a fill where it saves reports."""
        if not frame:
            return
        background, count = Counter(frame.values()).most_common(1)[0]
        if (len(frame) - count + 13) // 14 + 1 < (len(frame) + 13) // 14:
            self.dev.request(self.key_feature, 4, page.to_bytes(2, "big") + background)
            frame = {key: color for key, color in frame.items() if color != background}
        self._stage_frame_8080(frame, page)
        self._commit_with_retry(self.key_feature, 5)

    def _stage_frame_8080(self, frame, page):
        entries = list(frame.items())
        for start in range(0, len(entries), 14):
            chunk = entries[start : start + 14]
            payload = page.to_bytes(2, "big") + len(chunk).to_bytes(2, "big")
            payload += b"".join(bytes([key]) + rgb for key, rgb in chunk)
            if len(chunk) <= 3:
                payload = payload.ljust(17, b"\x00")  # force the 64-byte report like G HUB
            self.dev.request(self.key_feature, 3, payload)

    def repaint_8081(self, colors, idle=False):
        """Re-send a frame after the keyboard's idle or wake event, as G HUB does:
        control [01 03 03] and half brightness when idle, [01 03 05] and full
        brightness when active. No zone select; the keyboard is still in per-key mode."""
        self.take_control(idle)
        if idle:
            colors = {k: bytes(c // 2 for c in rgb) for k, rgb in colors.items()}
        self._send_ranges(colors, None, retry_busy=not idle)

    def send_ranges_8081(self, colors):
        """One animation frame on an 8081 keyboard: ranges and commit only. The
        caller takes control and selects per-key mode once, before the first frame."""
        self._send_animation_packets(colors)
        self._commit_frame_8081(retry_busy=True)

    def _send_animation_packets(self, colors):
        zones = {g515_key_id(usage): rgb for usage, rgb in colors.items()}
        for function, payload in animation_packets(zones):
            self.dev.request(self.key_v2_feature, function, payload)

    def _keys_8081(self, colors, base, idle=False):
        # Zone ff, effect index 1 (effect 0x13) hands the keys to software, as G HUB does.
        self.take_control(idle)
        self.dev.request(self.rgb_feature, 1, b"\xff\x01" + bytes(10) + b"\x00\x00\x01")
        if base is None and not idle:
            self.send_ranges_8081(colors)
        else:
            self._send_ranges(colors, base, retry_busy=not idle)

    def _send_ranges(self, colors, base, retry_busy=False):
        ranges = []
        if base is not None:
            ranges += [(first, last, base) for first, last in G515_KEY_RANGES]
        # Merge neighbouring key IDs that share a colour into one range.
        for key_id, rgb in sorted((g515_key_id(u), rgb) for u, rgb in colors.items()):
            if ranges and base is None and ranges[-1][1] == key_id - 1 and ranges[-1][2] == rgb:
                ranges[-1] = (ranges[-1][0], key_id, rgb)
            else:
                ranges.append((key_id, key_id, rgb))
        for start in range(0, len(ranges), 3):
            payload = b"".join(bytes([a, b]) + rgb for a, b, rgb in ranges[start : start + 3])
            self.dev.request(self.key_v2_feature, 5, payload)
        self._commit_frame_8081(retry_busy)

    def _commit_frame_8081(self, retry_busy):
        if retry_busy:
            self._commit_with_retry(self.key_v2_feature, 7)
        else:
            self.dev.request(self.key_v2_feature, 7)

    def _commit_with_retry(self, feature, function):
        for delay in (0.025, 0.05, 0.1, 0.2):
            try:
                self.dev.request(feature, function)
                return
            except HidppBusy:
                time.sleep(delay)
        self.dev.request(feature, function)
