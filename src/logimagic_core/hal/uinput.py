"""Virtual input device through /dev/uinput (Linux), standard library only."""

import fcntl
import os
import struct
import time

EV_SYN, EV_KEY, EV_REL = 0x00, 0x01, 0x02
REL_HWHEEL, REL_WHEEL = 0x06, 0x08
SYN_REPORT = 0

BTN_LEFT, BTN_RIGHT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA = 0x110, 0x111, 0x112, 0x113, 0x114

# G HUB stores mouse buttons as HID button usages (1 = primary).
MOUSE_BUTTONS = {1: BTN_LEFT, 2: BTN_RIGHT, 3: BTN_MIDDLE, 4: BTN_SIDE, 5: BTN_EXTRA}

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

EVENT = struct.Struct("llHHi")

# Keyboard keys the virtual device offers: the standard and multimedia block
# (KEY_ESC to KEY_MICMUTE and beyond, which includes play/pause, next and
# previous track, volume, mute, brightness and the browser keys) plus F13-F24.
KEY_CODES = frozenset(range(1, 256))


def tap_chord(emit, keys, held):
    """Press a shortcut and release just the keys it pressed, in reverse order."""
    pressed = []
    try:
        for code in keys:
            if code not in held:
                emit(code, 1)
                pressed.append(code)
    finally:
        for code in reversed(pressed):
            emit(code, 0)


class VirtualInput:
    """A virtual mouse and keyboard that plays macro output."""

    def __init__(self, name="LogiMagic virtual input", keys=KEY_CODES):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        for code in sorted(keys) + list(MOUSE_BUTTONS.values()):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, code)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
        for code in (REL_HWHEEL, REL_WHEEL):
            fcntl.ioctl(self.fd, UI_SET_RELBIT, code)
        # Legacy uinput_user_dev: name[80], input_id (4 x u16), ff_effects_max,
        # absmax/absmin/absfuzz/absflat[64].
        user_dev = struct.pack("80sHHHHi", name.encode()[:79], 0x06, 0x1D50, 0x4C4D, 1, 0)
        user_dev += b"\x00" * (4 * 64 * 4)
        os.write(self.fd, user_dev)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.05)  # let the compositor pick up the new device

    def emit(self, code, value, kind=EV_KEY):
        now = time.time()
        sec, usec = int(now), int((now % 1) * 1_000_000)
        os.write(self.fd, EVENT.pack(sec, usec, kind, code, value))
        os.write(self.fd, EVENT.pack(sec, usec, EV_SYN, SYN_REPORT, 0))

    def emit_rel(self, code, value):
        self.emit(code, value, EV_REL)

    def close(self):
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        finally:
            os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
