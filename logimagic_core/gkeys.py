"""Host diversion for the G512 function keys using HID++ REPORT_HID_USAGE."""
import fcntl
import os
from contextlib import contextmanager

from . import hidpp

FEATURE = 0x1BC0
PAGE = b"\x00\x07"
FUNCTION_KEYS = {f"F{number}": 0x39 + number for number in range(1, 13)}


@contextmanager
def diverted(device, index, usages, runtime):
    """Own the device's diversion list until the service stops or reloads."""
    with open(os.path.join(runtime, "logimagic-g512.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        feature = device.feature_index(FEATURE)
        if feature is None:
            raise LookupError("G512 does not expose REPORT_HID_USAGE")
        device.request(feature, 2)
        try:
            for usage in usages:
                device.request(feature, 1, b"\x03" + PAGE + usage.to_bytes(2, "big"))
            yield Reports(index, feature, usages)
        finally:
            device.request(feature, 2)


class Reports:
    """Track one active key because a zero usage does not identify its release."""

    def __init__(self, index, feature, usages):
        self.header = bytes([index, feature, 0]) + PAGE
        self.usages = set(usages)
        self.active = None

    def changes(self, report):
        if (len(report) < 8 or report[0] not in (hidpp.LONG, hidpp.VERY_LONG)
                or report[1:6] != self.header):
            return
        usage = int.from_bytes(report[6:8], "big")
        if usage and usage not in self.usages:
            return
        if usage == self.active:
            return
        previous, self.active = self.active, usage or None
        if previous is not None:
            yield previous, False
        if self.active is not None:
            yield self.active, True
