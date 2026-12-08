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
CONTROL_LIST = 0x1B10
DISABLE_CONTROLS = 0x4523

# G HUB disables both Windows keys by default.
DEFAULT_KEYS = [0xE3, 0xE7]
MAX_PER_REQUEST = 16  # usages that fit in one long HID++ report
G515_EDITABLE = {0x39: 0x010D, 0x45: 0x0150}  # Caps Lock and F12
G515_DEFAULT_CONTROLS = {0x004F, 0x018C, 0x0159, 0x018A}


def controls(dev):
    """Read G515 control IDs in bitmap order, eight per report."""
    feature = dev.feature_index(CONTROL_LIST)
    if feature is None:
        raise LookupError("device has no Game Mode control list (1B10)")
    count = dev.request(feature, 0)[0]
    if not 1 <= count <= 128:
        raise ValueError(f"unexpected control list length: {count}")
    result = {}
    for offset in range(0, count, 8):
        reply = dev.request(feature, 1, bytes([offset]))
        size = min(8, count - offset)
        if len(reply) < 2 * size:
            raise ValueError("incomplete Game Mode control list")
        for index in range(size):
            control = int.from_bytes(reply[index * 2 : index * 2 + 2], "big")
            if control:
                result[control] = offset + index
    return result


def apply_g515(dev, usages):
    """Write the captured defaults plus verified optional keys."""
    feature = dev.feature_index(DISABLE_CONTROLS)
    if feature is None:
        raise LookupError("device has no Game Mode feature (4523)")
    mapping = controls(dev)
    chosen = G515_DEFAULT_CONTROLS | {G515_EDITABLE[usage] for usage in usages}
    if not chosen <= mapping.keys():
        raise LookupError("Game Mode control IDs do not match this keyboard")
    bitmap = bytearray(16)
    for control in chosen:
        byte, bit = divmod(mapping[control], 8)
        bitmap[byte] |= 1 << bit
    dev.request(feature, 0, bytes(bitmap))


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
        dev.request(index, function, bytes(usages[start : start + MAX_PER_REQUEST]))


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
