"""MCP adapter for LogiMagic (stdio transport, JSON-RPC 2.0, standard library only).

Any MCP client can launch it with `logimagic mcp`. It forwards tool calls to
the LogiMagic service over its user-only Unix socket. It never listens on
the network.
"""

import json
import sys

from .service import Client

PROTOCOL_VERSION = "2025-06-18"

DEVICE = {"type": "string", "enum": ["g502", "g512", "g515"]}

# (tool name, service method, description, properties, required)
TOOLS = [
    ("status", "status", "Devices found, G502 button assignments, and whether test input is allowed.", {}, []),
    (
        "device_info",
        "device_info",
        "Read a device's firmware, battery, DPI, report rate, on-board mode and FN inversion.",
        {"device": DEVICE},
        ["device"],
    ),
    # lighting
    (
        "get_lighting",
        "get_lighting",
        "Lighting zones and effects, and for keyboards the key layout and every key's colour.",
        {"device": DEVICE},
        ["device"],
    ),
    (
        "set_color",
        "set_color",
        "Set a zone effect: color is RRGGBB (fixed), off, cycle (period ms, brightness %), breathing "
        "(rgb RRGGBB, period ms, brightness %), wave (G512), ripple (G512 default or G515 with rgb), or onboard (G515). "
        "The G502 and G512 run cycle and "
        "breathing in hardware. The G515 uses hardware Breathing and software Cycle (see set_effect).",
        {
            "device": DEVICE,
            "color": {"type": "string"},
            "zone": {"type": "string", "default": "all"},
            "rgb": {"type": "string", "description": "Breathing or single-color G515 Ripple, RRGGBB"},
            "base_color": {"type": "string", "description": "Optional RGB base color in RRGGBB"},
            "palette": {
                "type": "array",
                "items": {"type": "string", "pattern": "^[0-9a-fA-F]{6}$"},
                "minItems": 2,
                "maxItems": 3,
                "description": "G515 Ripple colors, used in order on successive presses.",
            },
            "period": {"type": "integer", "default": 8000},
            "brightness": {"type": "integer", "default": 100},
        },
        ["device", "color"],
    ),
    (
        "set_effect",
        "set_effect",
        "Software lighting animation on a per-key keyboard, saved and kept until another colour or "
        "key frame is set. Effects: breathing (color), cycle, wave (direction right/left/down/up/out/in), "
        "starlight (color = stars, background). period is the loop or twinkle time in ms (300-60000), "
        "brightness 1-100. Audio uses the default playback output and takes a style and RGB palette. "
        "Audio also supports the G502 Primary and Logo zones.",
        {
            "device": DEVICE,
            "effect": {"type": "string", "enum": ["breathing", "cycle", "wave", "starlight", "audio"]},
            "color": {"type": "string"},
            "background": {"type": "string"},
            "period": {"type": "integer"},
            "brightness": {"type": "integer", "default": 100},
            "style": {"type": "string", "enum": ["headroom", "spectrum", "thermal", "mono"]},
            "sensitivity": {
                "type": "integer",
                "minimum": 25,
                "maximum": 300,
                "description": "Spectrum input gain in percent",
            },
            "angle": {
                "type": "integer",
                "minimum": 0,
                "maximum": 359,
                "description": "Keyboard angle clockwise from up",
            },
            "base_color": {"type": "string", "description": "Optional RGB base color in RRGGBB"},
            "palette": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
            "direction": {"type": "string", "enum": ["right", "left", "down", "up", "out", "in"]},
        },
        ["device", "effect"],
    ),
    (
        "set_keys",
        "set_keys",
        'Per-key colours (Freestyle). frame maps HID usage (decimal string, e.g. "4" = A) to RRGGBB. '
        "Keys not listed keep their colour.",
        {
            "device": {"type": "string", "enum": ["g512", "g515"]},
            "frame": {"type": "object", "additionalProperties": {"type": "string"}},
        },
        ["device", "frame"],
    ),
    # host assignments
    (
        "get_assignments",
        "get_assignments",
        "What each G502 button (G1-G11) does on the Default layer (buttons) and the G-Shift layer "
        "(gshift), the G512 function keys (g512), and the library: commands (id, name, group, keys), system actions and their groups, "
        "Linux key code names for keys, and macro names.",
        {},
        [],
    ),
    (
        "assign",
        "assign",
        "Assign a G502 button (G1–G11) or a G512 function key (F1–F12). "
        "Give one of: macro (a macro name), command (a command id "
        "such as copy, paste, play_pause or volume_up), keys (Linux key codes held while the button "
        "is held, modifiers first, e.g. [29, 46] = Ctrl+C), system (an action id such as dpi_up or "
        "g_shift) or default=true. layer is base (Default) or gshift: G-Shift assignments apply while "
        "the button assigned g_shift is held. Unassigned G6–G11 do nothing on G-Shift. G1–G5 "
        "keep their native clicks, and G1–G2 accept additional system actions. "
        "G512 supports only the Default layer and its only system action is none (disable).",
        {
            "device": {"type": "string", "enum": ["g502", "g512"], "default": "g502"},
            "button": {"type": "string", "enum": [f"G{i}" for i in range(1, 12)] + [f"F{i}" for i in range(1, 13)]},
            "layer": {"type": "string", "enum": ["base", "gshift"], "default": "base"},
            "macro": {"type": "string"},
            "command": {"type": "string"},
            "keys": {
                "type": "array",
                "items": {"type": "integer", "minimum": 1, "maximum": 255},
                "minItems": 1,
                "maxItems": 6,
            },
            "system": {"type": "string"},
            "default": {"type": "boolean"},
        },
        ["button"],
    ),
    (
        "set_dpi_levels",
        "set_dpi_levels",
        "G502 sensitivity: 1-5 DPI levels (100-25600), the default level index, and the DPI-shift value.",
        {
            "levels": {"type": "array", "items": {"type": "integer"}},
            "default": {"type": "integer"},
            "shift": {"type": "integer"},
        },
        [],
    ),
    (
        "set_dpi",
        "set_dpi",
        "Switch the G502 to one of its DPI levels by index.",
        {"level": {"type": "integer"}},
        ["level"],
    ),
    (
        "set_dpi_lighting",
        "set_dpi_lighting",
        "Set whether the G502 DPI indicator stays lit.",
        {"enabled": {"type": "boolean"}},
        ["enabled"],
    ),
    (
        "set_startup_effect",
        "set_startup_effect",
        "Set whether the G512 or G515 plays its firmware startup effect.",
        {"device": {"type": "string", "enum": ["g512", "g515"]}, "enabled": {"type": "boolean"}},
        ["device", "enabled"],
    ),
    (
        "set_report_rate",
        "set_report_rate",
        "Set a device's report rate: 125, 250, 500 or 1000 Hz.",
        {"device": DEVICE, "hz": {"type": "integer", "enum": [125, 250, 500, 1000]}},
        ["hz"],
    ),
    (
        "set_fn_inversion",
        "set_fn_inversion",
        "G512: swap F1-F12 and their FN functions.",
        {"enabled": {"type": "boolean"}},
        ["enabled"],
    ),
    # Keyboard Game Mode
    (
        "get_game_mode",
        "get_game_mode",
        "Saved Game Mode keys (HID usages). G515 reports additional keys and the editable usages.",
        {"device": {"type": "string", "enum": ["g512", "g515"], "default": "g512"}},
        [],
    ),
    (
        "set_game_mode",
        "set_game_mode",
        "Set Game Mode keys (HID usages), or default=true to restore the defaults. "
        "On G512, enabled=false sends an empty list. On G515, only Caps Lock (57) and F12 (69) "
        "can be added to the default controls.",
        {
            "device": {"type": "string", "enum": ["g512", "g515"], "default": "g512"},
            "keys": {"type": "array", "items": {"type": "integer"}},
            "enabled": {"type": "boolean"},
            "default": {"type": "boolean"},
        },
        [],
    ),
    # macros and test input
    ("list_macros", "list_macros", "List saved macros with their mode and steps.", {}, []),
    (
        "save_macro",
        "save_macro",
        "Create or replace a macro in macros.json; give old_name to rename one (its button assignments "
        'follow). Running assignments reload. Macro JSON: {"name": str, "mode": "once" (No repeat) | '
        '"held" (Repeat while holding) | "toggle" | "sequence", "steps": [...] for once/held/toggle, '
        'or "press", "hold", "release": [...] for sequence, optional "standard_delay": ms (play this '
        "delay after every action instead of the delay steps, G HUB's 'Use standard delays'), optional "
        '"show_updown": bool (display only)}. Steps: {"key": Linux key code (KEY_A = 30), "down": bool}, '
        '{"tap": code}, {"text": "US keyboard characters"}, {"delay": ms}, {"click": 1-5} '
        '(1 primary, 2 secondary, 3 middle, 4 back, 5 forward), {"button": 1-5, "down": bool}. '
        "A repeating macro needs a delay. Launch application steps can only be added in the LogiMagic window.",
        {"macro": {"type": "object"}, "old_name": {"type": "string"}},
        ["macro"],
    ),
    (
        "delete_macro",
        "delete_macro",
        "Delete a macro by name. Buttons assigned to it go back to their default.",
        {"name": {"type": "string"}},
        ["name"],
    ),
    (
        "run_macro",
        "run_macro",
        "Press a macro's trigger for hold_ms, release it, and return every input event it sent. "
        "Needs test input allowed in LogiMagic. Input goes to the focused window.",
        {"name": {"type": "string"}, "hold_ms": {"type": "number", "default": 200}},
        ["name"],
    ),
    (
        "type_text",
        "type_text",
        "Type text into the focused window. Needs test input allowed.",
        {"text": {"type": "string"}},
        ["text"],
    ),
    (
        "send_click",
        "send_click",
        "Click a mouse button at the cursor. Needs test input allowed.",
        {"button": {"type": "integer", "enum": [1, 2, 3], "default": 1}, "count": {"type": "integer", "default": 1}},
        [],
    ),
    (
        "get_events",
        "events",
        "Events after sequence number `since`: physical button presses, macro output, Macro Dev "
        "test-pad input, lighting, DPI and settings changes, and errors. Filter with `types`.",
        {
            "since": {"type": "integer", "default": 0},
            "types": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "button",
                        "output",
                        "testpad",
                        "macro",
                        "lighting",
                        "bindings",
                        "error",
                        "test_input",
                        "dpi",
                        "settings",
                        "profile",
                        "keeper",
                    ],
                },
            },
            "limit": {"type": "integer", "default": 200},
        },
        [],
    ),
    ("start_bindings", "start_bindings", "Start G502 button assignments (macros, DPI and scroll buttons).", {}, []),
    ("stop_bindings", "stop_bindings", "Stop G502 button assignments.", {}, []),
    ("get_settings", "get_settings", "LogiMagic settings (read-only for MCP clients).", {}, []),
    # profiles
    (
        "get_profiles",
        "get_profiles",
        "Profiles (Desktop plus per-application), the active one, automatic switching, and the focused window class.",
        {},
        [],
    ),
    (
        "switch_profile",
        "switch_profile",
        "Activate a profile: saves the current lighting, assignments and DPI into the active profile and applies the target.",
        {"name": {"type": "string"}},
        ["name"],
    ),
    (
        "create_profile",
        "create_profile",
        "Create a profile, copied from the active one (or copy_from). apps are window classes (Hyprland), "
        "or 're:<regex>'.",
        {
            "name": {"type": "string"},
            "apps": {"type": "array", "items": {"type": "string"}},
            "copy_from": {"type": "string"},
        },
        ["name"],
    ),
    ("list_windows", "list_windows", "Open application windows (class and title), to tie profiles to apps.", {}, []),
    ("delete_profile", "delete_profile", "Delete a profile (not Desktop).", {"name": {"type": "string"}}, ["name"]),
    (
        "set_profile_apps",
        "set_profile_apps",
        "Set the window classes that activate a profile.",
        {"name": {"type": "string"}, "apps": {"type": "array", "items": {"type": "string"}}},
        ["name", "apps"],
    ),
    (
        "set_profile_options",
        "set_profile_options",
        "Automatic switching on/off, and a persistent profile ('' for none) that overrides it.",
        {"auto_switch": {"type": "boolean"}, "persistent": {"type": "string"}},
        [],
    ),
    ("list_clients", "list_clients", "Programs connected to LogiMagic right now.", {}, []),
]


def tool_list():
    return [
        {
            "name": name,
            "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required},
        }
        for name, _method, desc, props, required in TOOLS
    ]


def main():
    methods = {name: method for name, method, _d, _p, _r in TOOLS}
    client = None
    client_name = ""
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:
            continue  # notifications need no reply
        method, mid = msg.get("method"), msg["id"]
        if method == "initialize":
            info = msg.get("params", {}).get("clientInfo", {})
            client_name = f"{info.get('name', '')} {info.get('version', '')}".strip()
            result = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "logimagic", "version": "0.1"},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tool_list()}
        elif method == "tools/call":
            name = msg["params"].get("name")
            if name not in methods:
                print(
                    json.dumps(
                        {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
                    ),
                    flush=True,
                )
                continue
            try:
                if client is None:
                    client = Client(kind="mcp", name=client_name)
                data = client.call(methods[name], msg["params"].get("arguments") or {})
                result = {"content": [{"type": "text", "text": json.dumps(data, indent=1)}]}
            except (OSError, ConnectionError):
                client = None
                result = {
                    "isError": True,
                    "content": [
                        {"type": "text", "text": "LogiMagic service is not running. Start it with: logimagic service"}
                    ],
                }
            except Exception as error:
                result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        else:
            print(
                json.dumps(
                    {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}
                ),
                flush=True,
            )
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}), flush=True)
