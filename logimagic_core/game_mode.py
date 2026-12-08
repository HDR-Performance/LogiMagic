"""Game Mode key list through DISABLE_KEYS_BY_USAGE (0x4522), as on the G512.

The keyboard's own Game Mode key turns Game Mode on and off. While it is
on, the keys in this list do nothing. The host can only change the list; it
can't read the list back or read or set the on/off state (see the Game Mode
section of hidpp-protocol-notes.md).

Functions, checked on a G512 (feature version 0):
    0  capabilities: byte 0 is the most usages the list holds (0xFF)
    1  [usage...]  disable these keys while Game Mode is on
    2  [usage...]  enable these keys again
    3              clear the list (every key enabled)
Functions 4 and up answer error 7 (invalid function).
"""
DISABLE_KEYS_BY_USAGE = 0x4522

# G HUB disables both Windows keys by default.
DEFAULT_KEYS = [0xE3, 0xE7]
MAX_PER_REQUEST = 16  # usages that fit in one long HID++ report


def _index(dev):
    index = dev.feature_index(DISABLE_KEYS_BY_USAGE)
    if index is None:
        raise LookupError("device has no Game Mode feature (4522)")
    return index


def valid_usage(usage):
    """Keyboard-page usages a key can have: 0x04 (A) to 0xE7 (right GUI)."""
    return 0x04 <= usage <= 0xE7


def capabilities(dev):
    """The most keys the list can hold."""
    return dev.request(_index(dev), 0)[0]


def _send(dev, function, usages):
    index = _index(dev)
    usages = list(usages)
    for start in range(0, len(usages), MAX_PER_REQUEST):
        dev.request(index, function, bytes(usages[start:start + MAX_PER_REQUEST]))


def disable(dev, usages):
    _send(dev, 1, usages)


def enable(dev, usages):
    _send(dev, 2, usages)


def clear(dev):
    dev.request(_index(dev), 3)


def apply(dev, usages):
    """Replace the whole list: clear it, then disable the given keys."""
    clear(dev)
    if usages:
        disable(dev, sorted(set(usages)))
