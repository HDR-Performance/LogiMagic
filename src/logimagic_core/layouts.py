"""Keyboard layouts for the lighting editor, in key units (1 u = one alpha key).

Each key is (label, HID usage, x, y, width, height). These describe the
standard ANSI layout; they are not taken from any vendor's artwork.
"""

GAP = 0.25


def _row(y, items, x=0.0):
    """items: (label, usage, width) or (None, None, gap_width)."""
    keys = []
    for label, usage, width, *rest in items:
        if label is not None:
            keys.append((label, usage, x, y, width, rest[0] if rest else 1.0))
        x += width
    return keys


def _f_row():
    f = [(f"F{i + 1}", 0x3A + i, 1.0) for i in range(12)]
    return _row(
        0,
        [
            ("Esc", 0x29, 1.0),
            (None, None, 1.0),
            *f[0:4],
            (None, None, 0.5),
            *f[4:8],
            (None, None, 0.5),
            *f[8:12],
            (None, None, GAP),
            ("PrtSc", 0x46, 1.0),
            ("ScrLk", 0x47, 1.0),
            ("Pause", 0x48, 1.0),
        ],
    )


def _main_block():
    y1, y2, y3, y4, y5 = 1.25, 2.25, 3.25, 4.25, 5.25
    digits = [(str((i + 1) % 10), 0x1E + i, 1.0) for i in range(10)]
    top = [(c, u, 1.0) for c, u in zip("QWERTYUIOP", [0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13])]
    home = [(c, u, 1.0) for c, u in zip("ASDFGHJKL", [0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F])]
    bottom = [(c, u, 1.0) for c, u in zip("ZXCVBNM", [0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10])]
    keys = []
    keys += _row(y1, [("`", 0x35, 1.0), *digits, ("-", 0x2D, 1.0), ("=", 0x2E, 1.0), ("Backspace", 0x2A, 2.0)])
    keys += _row(y2, [("Tab", 0x2B, 1.5), *top, ("[", 0x2F, 1.0), ("]", 0x30, 1.0), ("\\", 0x31, 1.5)])
    keys += _row(y3, [("Caps", 0x39, 1.75), *home, (";", 0x33, 1.0), ("'", 0x34, 1.0), ("Enter", 0x28, 2.25)])
    keys += _row(
        y4,
        [("Shift", 0xE1, 2.25), *bottom, (",", 0x36, 1.0), (".", 0x37, 1.0), ("/", 0x38, 1.0), ("Shift", 0xE5, 2.75)],
    )
    keys += _row(
        y5,
        [
            ("Ctrl", 0xE0, 1.25),
            ("Win", 0xE3, 1.25),
            ("Alt", 0xE2, 1.25),
            ("", 0x2C, 6.25),
            ("Alt", 0xE6, 1.25),
            ("Win", 0xE7, 1.25),
            ("Menu", 0x65, 1.25),
            ("Ctrl", 0xE4, 1.25),
        ],
    )
    return keys


def _nav_block(x):
    keys = []
    keys += _row(1.25, [("Ins", 0x49, 1.0), ("Home", 0x4A, 1.0), ("PgUp", 0x4B, 1.0)], x)
    keys += _row(2.25, [("Del", 0x4C, 1.0), ("End", 0x4D, 1.0), ("PgDn", 0x4E, 1.0)], x)
    keys += _row(4.25, [("↑", 0x52, 1.0)], x + 1)
    keys += _row(5.25, [("←", 0x50, 1.0), ("↓", 0x51, 1.0), ("→", 0x4F, 1.0)], x)
    return keys


def _numpad(x):
    keys = []
    keys += _row(1.25, [("Num", 0x53, 1.0), ("/", 0x54, 1.0), ("*", 0x55, 1.0), ("-", 0x56, 1.0)], x)
    keys += _row(2.25, [("7", 0x5F, 1.0), ("8", 0x60, 1.0), ("9", 0x61, 1.0), ("+", 0x57, 1.0, 2.0)], x)
    keys += _row(3.25, [("4", 0x5C, 1.0), ("5", 0x5D, 1.0), ("6", 0x5E, 1.0)], x)
    keys += _row(4.25, [("1", 0x59, 1.0), ("2", 0x5A, 1.0), ("3", 0x5B, 1.0), ("Enter", 0x58, 1.0, 2.0)], x)
    keys += _row(5.25, [("0", 0x62, 2.0), (".", 0x63, 1.0)], x)
    return keys


def full_size():
    return _f_row() + _main_block() + _nav_block(15.25) + _numpad(18.5)


def tenkeyless():
    return _f_row() + _main_block() + _nav_block(15.25)


LAYOUTS = {"g512": full_size, "g515": tenkeyless}

GROUPS = {
    "WASD": [0x1A, 0x04, 0x16, 0x07],
    "Numbers": [0x1E + i for i in range(10)],
    "F-keys": [0x3A + i for i in range(12)],
    "Modifiers": [0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7],
    "Arrow keys": [0x4F, 0x50, 0x51, 0x52],
    "Letters": [0x04 + i for i in range(26)],
}


def layout(device):
    return [
        {"label": label, "usage": usage, "x": x, "y": y, "w": w, "h": h}
        for label, usage, x, y, w, h in LAYOUTS[device]()
    ]
