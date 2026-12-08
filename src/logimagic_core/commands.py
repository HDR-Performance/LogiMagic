"""The assignment library: key names, built-in commands and the key picker layout.

Commands are shortcuts LogiMagic sends through its virtual input device as
Linux key codes (evdev KEY_*). A button with a command or a key holds the
keys down while the button is held and lets them go on release, the way a
keyboard would.
"""

# Modifiers, in the order they are pressed.
KEY_LEFTCTRL, KEY_LEFTSHIFT, KEY_LEFTALT, KEY_LEFTMETA = 29, 42, 56, 125
MODIFIERS = {KEY_LEFTCTRL: "Ctrl", KEY_LEFTSHIFT: "Shift", KEY_LEFTALT: "Alt", KEY_LEFTMETA: "Super"}

# Linux key code → label shown in the window.
KEY_LABELS = {
    1: "Esc",
    14: "Backspace",
    15: "Tab",
    28: "Enter",
    57: "Space",
    58: "Caps Lock",
    12: "-",
    13: "=",
    26: "[",
    27: "]",
    39: ";",
    40: "'",
    41: "`",
    43: "\\",
    51: ",",
    52: ".",
    53: "/",
    54: "Right Shift",
    97: "Right Ctrl",
    100: "Right Alt",
    126: "Right Super",
    127: "Menu",
    69: "Num Lock",
    70: "Scroll Lock",
    99: "Print",
    119: "Pause",
    102: "Home",
    103: "Up",
    104: "Page Up",
    105: "Left",
    106: "Right",
    107: "End",
    108: "Down",
    109: "Page Down",
    110: "Insert",
    111: "Delete",
    55: "Num *",
    74: "Num -",
    78: "Num +",
    83: "Num .",
    96: "Num Enter",
    98: "Num /",
    113: "Mute",
    114: "Volume Down",
    115: "Volume Up",
    248: "Mic Mute",
    163: "Next Track",
    164: "Play/Pause",
    165: "Previous Track",
    166: "Stop",
    140: "Calculator",
    152: "Screen Lock",
    155: "Mail",
    158: "Browser Back",
    159: "Browser Forward",
    172: "Home Page",
    173: "Refresh",
    217: "Search",
    224: "Brightness Down",
    225: "Brightness Up",
    **MODIFIERS,
    **{
        code: chr(ord("A") + i)
        for i, code in enumerate(
            [30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44]
        )
    },
    **{2 + i: str((i + 1) % 10) for i in range(10)},
    **{59 + i: f"F{i + 1}" for i in range(10)},
    87: "F11",
    88: "F12",
    **{183 + i: f"F{i + 13}" for i in range(12)},
    **{code: f"Num {n}" for n, code in zip(range(10), (82, 79, 80, 81, 75, 76, 77, 71, 72, 73))},
}


def keys_label(codes):
    """ "Ctrl+Shift+T" for a list of key codes."""
    return "+".join(KEY_LABELS.get(code, f"Key {code}") for code in codes)


# Built-in commands: id → (group, name, key codes). The groups follow G HUB's
# Commands tab; the shortcuts are the common Linux desktop ones.
_COMMANDS = [
    ("Editing", "copy", "Copy", [KEY_LEFTCTRL, 46]),
    ("Editing", "cut", "Cut", [KEY_LEFTCTRL, 45]),
    ("Editing", "paste", "Paste", [KEY_LEFTCTRL, 47]),
    ("Editing", "undo", "Undo", [KEY_LEFTCTRL, 44]),
    ("Editing", "redo", "Redo", [KEY_LEFTCTRL, KEY_LEFTSHIFT, 44]),
    ("Editing", "select_all", "Select all", [KEY_LEFTCTRL, 30]),
    ("Editing", "save", "Save", [KEY_LEFTCTRL, 31]),
    ("Editing", "find", "Find", [KEY_LEFTCTRL, 33]),
    ("Editing", "print", "Print", [KEY_LEFTCTRL, 25]),
    ("Editing", "delete", "Delete", [111]),
    ("Navigation", "nav_back", "Back", [KEY_LEFTALT, 105]),
    ("Navigation", "nav_forward", "Forward", [KEY_LEFTALT, 106]),
    ("Navigation", "reload", "Reload", [KEY_LEFTCTRL, 19]),
    ("Navigation", "new_tab", "New tab", [KEY_LEFTCTRL, 20]),
    ("Navigation", "close_tab", "Close tab", [KEY_LEFTCTRL, 17]),
    ("Navigation", "reopen_tab", "Reopen closed tab", [KEY_LEFTCTRL, KEY_LEFTSHIFT, 20]),
    ("Navigation", "next_tab", "Next tab", [KEY_LEFTCTRL, 15]),
    ("Navigation", "previous_tab", "Previous tab", [KEY_LEFTCTRL, KEY_LEFTSHIFT, 15]),
    ("Navigation", "zoom_in", "Zoom in", [KEY_LEFTCTRL, 13]),
    ("Navigation", "zoom_out", "Zoom out", [KEY_LEFTCTRL, 12]),
    ("Navigation", "zoom_reset", "Reset zoom", [KEY_LEFTCTRL, 11]),
    ("Navigation", "switch_window", "Switch window", [KEY_LEFTALT, 15]),
    ("Navigation", "show_desktop", "Show desktop", [KEY_LEFTMETA, 32]),
    ("Media", "play_pause", "Play/Pause", [164]),
    ("Media", "next_track", "Next track", [163]),
    ("Media", "previous_track", "Previous track", [165]),
    ("Media", "stop", "Stop", [166]),
    ("Audio", "volume_up", "Volume up", [115]),
    ("Audio", "volume_down", "Volume down", [114]),
    ("Audio", "mute", "Mute", [113]),
    ("Audio", "mic_mute", "Mute microphone", [248]),
    ("Display and system", "brightness_up", "Brightness up", [225]),
    ("Display and system", "brightness_down", "Brightness down", [224]),
    ("Display and system", "screenshot", "Screenshot", [99]),
    ("Display and system", "lock_screen", "Lock screen", [152]),
    ("Display and system", "launcher", "Super (app launcher)", [KEY_LEFTMETA]),
    ("Display and system", "calculator", "Calculator", [140]),
    ("Display and system", "search", "Search", [217]),
]
COMMANDS = {
    cid: {"group": group, "name": name, "keys": keys, "shortcut": keys_label(keys) + (" key" if len(keys) == 1 else "")}
    for group, cid, name, keys in _COMMANDS
}
# [{"name": "Editing", "ids": ["copy", ...]}, ...] in display order.
COMMAND_GROUPS = [
    {"name": g, "ids": [cid for group, cid, *_ in _COMMANDS if group == g]}
    for g in dict.fromkeys(group for group, *_ in _COMMANDS)
]

# The key picker: rows of (code, width in key units). 15 units per row. Keys
# not on it (Pause, Scroll Lock, F13-F24) can still be pressed in the capture box.
KEYBOARD_ROWS = [
    [(1, 1.5)] + [(59 + i, 1) for i in range(10)] + [(87, 1), (88, 1), (99, 1.5)],
    [(41, 1)] + [(2 + i, 1) for i in range(10)] + [(12, 1), (13, 1), (14, 2)],
    [(15, 1.5)] + [(c, 1) for c in (16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27)] + [(43, 1.5)],
    [(58, 1.75)] + [(c, 1) for c in (30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40)] + [(28, 2.25)],
    [(KEY_LEFTSHIFT, 2.25)] + [(c, 1) for c in (44, 45, 46, 47, 48, 49, 50, 51, 52, 53)] + [(54, 2.75)],
    [(KEY_LEFTCTRL, 1.5), (KEY_LEFTMETA, 1.5), (KEY_LEFTALT, 1.5), (57, 6), (100, 1.5), (127, 1.5), (97, 1.5)],
    [
        (110, 1.5),
        (102, 1.5),
        (104, 1.5),
        (111, 1.5),
        (107, 1.5),
        (109, 1.5),
        (105, 1.5),
        (103, 1.5),
        (108, 1.5),
        (106, 1.5),
    ],
    [
        (164, 1.5),
        (165, 1.5),
        (163, 1.5),
        (166, 1.5),
        (113, 1.5),
        (114, 1.5),
        (115, 1.5),
        (248, 1.5),
        (224, 1.5),
        (225, 1.5),
    ],
]
# Short labels for the small picker keys.
SHORT_LABELS = {
    1: "Esc",
    14: "⌫",
    15: "Tab",
    28: "Enter",
    57: "Space",
    58: "Caps",
    54: "Shift",
    97: "Ctrl",
    100: "Alt",
    127: "Menu",
    99: "Prt",
    110: "Ins",
    102: "Home",
    104: "PgUp",
    111: "Del",
    107: "End",
    109: "PgDn",
    105: "←",
    103: "↑",
    108: "↓",
    106: "→",
    119: "Pause",
    70: "ScrL",
    164: "Play",
    165: "Prev",
    163: "Next",
    166: "Stop",
    113: "Mute",
    114: "Vol-",
    115: "Vol+",
    248: "Mic",
    224: "Bri-",
    225: "Bri+",
    KEY_LEFTMETA: "Super",
}


def keyboard():
    """The key picker layout for the window."""
    return [
        [
            {
                "code": code,
                "width": width,
                "label": SHORT_LABELS.get(code, KEY_LABELS.get(code, str(code))),
                "name": KEY_LABELS.get(code, str(code)),
            }
            for code, width in row
        ]
        for row in KEYBOARD_ROWS
    ]
