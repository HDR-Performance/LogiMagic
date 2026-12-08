"""G502 host-mode button reporting through MOUSE_BUTTON_SPY (0x8110).

Each spy event is a function-0 notification whose first two parameter bytes
are a big-endian mask of the buttons held down: bit n is button G(n+1), so
0x0080 is G8. An all-zero mask means every button is up.
"""

import fcntl

from . import hidpp

SPY_MAPPING = bytes(range(1, 6))  # what G HUB writes with function 4


class ButtonSpy:
    """Context manager that turns on button reporting and restores the mouse after."""

    def __init__(self, device):
        self.dev = device
        self.onboard = device.feature_index(hidpp.ONBOARD_PROFILES)
        self.spy = device.feature_index(hidpp.MOUSE_BUTTON_SPY)
        if not self.onboard or not self.spy:
            raise hidpp.HidppError("this mouse lacks onboard profiles or button spy")
        self.previous_mode = None
        self.mask = 0

    def __enter__(self):
        # Lock the mouse's device node itself, so every LogiMagic process sees
        # the lock whatever its XDG_RUNTIME_DIR. A second spy would switch the
        # first one off when it exits (8110 function 2).
        self.lock = open(self.dev.path, "rb", buffering=0)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise hidpp.HidppError("another LogiMagic process is using the G502 buttons")
        self.previous_mode = self.dev.request(self.onboard, 2)[0]
        if self.previous_mode != 2:
            self.dev.request(self.onboard, 1, b"\x02")  # host mode
        self.dev.request(self.spy, 1)
        self.dev.request(self.spy, 4, SPY_MAPPING, long=True)
        return self

    def __exit__(self, *exc):
        try:
            self.dev.request(self.spy, 2)
            if self.previous_mode != 2:
                self.dev.request(self.onboard, 1, bytes([self.previous_mode]))
        finally:
            self.lock.close()

    def button_count(self):
        return self.dev.request(self.spy, 0)[0]

    def _decode(self, data):
        if (
            data
            and data[0] in (hidpp.SHORT, hidpp.LONG)
            and data[2] == self.spy
            and data[3] & 0xF0 == 0
            and data[3] & 0x0F == 0
        ):
            return (data[4] << 8) | data[5]
        return None

    def changes(self, timeout=0.2):
        """Yield (button_number, pressed) for each change seen within timeout."""
        reports = self.dev.notifications
        self.dev.notifications = []
        data = self.dev.read(timeout)
        if data:
            reports.append(data)
        for data in reports:
            mask = self._decode(data)
            if mask is None:
                continue
            changed, self.mask = mask ^ self.mask, mask
            for bit in range(16):
                if changed & (1 << bit):
                    yield bit + 1, bool(mask & (1 << bit))
