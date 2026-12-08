"""MCP adapter for LogiMagic (stdio transport, JSON-RPC 2.0, standard library only).

Any MCP client can launch it with `logimagic mcp`. It forwards tool calls to
the LogiMagic service over its user-only Unix socket. It never listens on
the network.
"""
import json
import sys

from .service import Client

PROTOCOL_VERSION = "2025-06-18"

TOOLS = [
    ("status", "status", "Devices found, button bindings, and whether test input is allowed.", {}),
    ("list_macros", "list_macros", "List saved macros with their mode and steps.", {}),
    ("run_macro", "run_macro",
     "Press a macro's trigger for hold_ms, release it, and return every input event it sent. "
     "Needs test input allowed in LogiMagic. Input goes to the focused window.",
     {"name": {"type": "string"}, "hold_ms": {"type": "number", "default": 200}}),
    ("type_text", "type_text", "Type text into the focused window. Needs test input allowed.",
     {"text": {"type": "string"}}),
    ("send_click", "send_click", "Click a mouse button at the cursor. Needs test input allowed.",
     {"button": {"type": "integer", "enum": [1, 2, 3], "default": 1},
      "count": {"type": "integer", "default": 1}}),
    ("get_events", "events",
     "Events after sequence number `since`: physical button presses, macro output, Macro Dev "
     "test-pad input, lighting changes and errors. Filter with `types`.",
     {"since": {"type": "integer", "default": 0},
      "types": {"type": "array", "items": {"type": "string",
                "enum": ["button", "output", "testpad", "macro", "lighting", "bindings", "error", "test_input"]}},
      "limit": {"type": "integer", "default": 200}}),
    ("start_bindings", "start_bindings", "Start playing bound macros when G502 buttons are pressed.", {}),
    ("stop_bindings", "stop_bindings", "Stop button bindings and give the mouse back.", {}),
    ("set_color", "set_color", "Set device lighting: RRGGBB, off, cycle, or onboard (G515).",
     {"device": {"type": "string", "enum": ["g502", "g512", "g515"]}, "color": {"type": "string"},
      "zone": {"type": "string", "default": "all"}}),
]
REQUIRED = {"run_macro": ["name"], "type_text": ["text"], "set_color": ["device", "color"]}


def tool_list():
    return [{"name": name, "description": desc,
             "inputSchema": {"type": "object", "properties": props, "required": REQUIRED.get(name, [])}}
            for name, _method, desc, props in TOOLS]


def main():
    methods = {name: method for name, method, _d, _p in TOOLS}
    client = None
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:
            continue  # notifications need no reply
        method, mid = msg.get("method"), msg["id"]
        if method == "initialize":
            result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL_VERSION),
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "logimagic", "version": "0.1"}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": tool_list()}
        elif method == "tools/call":
            name = msg["params"].get("name")
            try:
                if client is None:
                    client = Client(kind="mcp")
                data = client.call(methods[name], msg["params"].get("arguments") or {})
                result = {"content": [{"type": "text", "text": json.dumps(data, indent=1)}]}
            except (OSError, ConnectionError):
                client = None
                result = {"isError": True, "content": [{"type": "text", "text":
                          "LogiMagic service is not running. Start it with: logimagic service"}]}
            except Exception as error:
                result = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": mid,
                              "error": {"code": -32601, "message": f"unknown method {method}"}}), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}), flush=True)
