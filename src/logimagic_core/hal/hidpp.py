"""Minimal HID++ 2.0 access over /dev/hidraw.

Written from the protocol notes in hidpp-protocol-notes.md. Not derived from
Solaar's code.
"""

import glob
import os
import random
import re
import select
import time

from ..protocol.framing import LONG as LONG
from ..protocol.framing import SHORT as SHORT
from ..protocol.framing import VERY_LONG as VERY_LONG
from ..protocol.framing import encode_request

SW_ID = 0x0B  # distinct from G HUB (0xA) so replies are easy to tell apart

ROOT = 0x0000
FEATURE_SET = 0x0001
ONBOARD_PROFILES = 0x8100
MOUSE_BUTTON_SPY = 0x8110


class HidppError(Exception):
    pass


class HidppBusy(HidppError):
    pass


def find_hidpp_node(vendor=0x046D, product=None):
    """Return /dev/hidrawN paths of HID++ interfaces for a USB vendor/product."""
    nodes = []
    for path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(path, "device", "uevent")) as f:
                uevent = dict(line.strip().split("=", 1) for line in f if "=" in line)
            with open(os.path.join(path, "device", "report_descriptor"), "rb") as f:
                descriptor = f.read()
        except OSError:
            continue
        _bus, vid, pid = uevent.get("HID_ID", "0:0:0").split(":")
        if int(vid, 16) != vendor or (product is not None and int(pid, 16) != product):
            continue
        # HID++ interfaces declare a vendor usage page (0xFF00, or 0xFF43 on some
        # wired keyboards) and long report ID 0x11.
        if re.search(rb"\x06[\x00-\xff]\xff", descriptor) and b"\x85\x11" in descriptor:
            nodes.append("/dev/" + os.path.basename(path))
    return nodes


# Feature indexes are fixed by the firmware, so remember them across handles.
_FEATURE_CACHE = {}


class Device:
    def __init__(self, path, index=0xFF, sw_id=SW_ID):
        self.path = path
        self.index = index
        self.sw_id = sw_id
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.short_reports = True
        name = os.path.basename(path)
        endpoint = f"/sys/class/hidraw/{name}/device"
        try:
            with open(f"{endpoint}/report_descriptor", "rb") as f:
                self.short_reports = b"\x85\x10" in f.read()
        except OSError:
            pass
        # A newly attached keyboard may be assigned the same hidraw number.
        # The resolved HID device directory includes the enumeration instance.
        self._features = _FEATURE_CACHE.setdefault((os.path.realpath(endpoint), index), {})
        self.notifications = []

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _write(self, feature_index, function, params, long=False):
        frame = encode_request(
            self.index,
            feature_index,
            function,
            self.sw_id,
            bytes(params),
            force_long=long or not self.short_reports,
        )
        os.write(self.fd, frame)

    def read(self, timeout=1.0):
        ready, _, _ = select.select([self.fd], [], [], timeout)
        if not ready:
            return None
        return os.read(self.fd, 64)

    def request(self, feature_index, function, params=b"", long=False, timeout=2.0):
        self._write(feature_index, function, params, long)
        deadline = time.monotonic() + timeout
        request_id = (function << 4) | self.sw_id
        while (left := deadline - time.monotonic()) > 0:
            data = self.read(left)
            if not data or data[0] not in (SHORT, LONG, VERY_LONG) or data[1] != self.index:
                continue
            if data[2] == 0xFF and data[3] == feature_index and data[4] == request_id:
                error = HidppBusy if data[5] == 0x08 else HidppError
                raise error(f"feature {feature_index:#x} fn {function}: error {data[5]:#x}")
            if data[2] == feature_index and data[3] == request_id:
                return data[4:]
            if data[3] & 0x0F == 0:  # notification, keep for the caller
                self.notifications.append(data)
        raise HidppError(f"timeout on feature {feature_index:#x} fn {function}")

    def ping(self):
        token = random.randrange(256)
        reply = self.request(0, 1, bytes([0, 0, token]))
        return reply[0], reply[1]  # protocol major, minor

    def feature_index(self, feature_id):
        if feature_id not in self._features:
            reply = self.request(0, 0, bytes([feature_id >> 8, feature_id & 0xFF]))
            if not reply[0] and feature_id in (0x8070, 0x8071, 0x8080, 0x8081):
                return None  # don't cache a miss for lighting; a sleeping keyboard can answer 0
            self._features[feature_id] = reply[0] or None
        return self._features[feature_id]

    def features(self):
        index = self.feature_index(FEATURE_SET)
        count = self.request(index, 0)[0]
        result = []
        for i in range(count + 1):
            reply = self.request(index, 1, bytes([i]))
            result.append((i, (reply[0] << 8) | reply[1], reply[3]))
        return result
