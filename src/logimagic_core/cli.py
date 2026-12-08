"""Configure Logitech mice and keyboards on Linux."""

import argparse
import json
import sys
import time
from collections.abc import Sequence

from . import buttons, hidpp, lighting, service
from .cli_macros import bind, macro_import, macro_test, open_mouse, read_macros, run
from .cli_visualizer import add_visualizer_parser, run_visualizer
from .config import DEVICES
from .inventory import scan


def spy(seconds: float) -> int:
    """Print G502 button events until stopped."""
    with open_mouse() as dev, buttons.ButtonSpy(dev) as spy:
        print(
            f"device {dev.path}: {spy.button_count()} buttons. Press them now ({seconds} s). Ctrl+C stops.",
            file=sys.stderr,
            flush=True,
        )
        end = time.monotonic() + seconds
        try:
            while time.monotonic() < end:
                for button, pressed in spy.changes():
                    print(f"{time.time():.3f} G{button} {'down' if pressed else 'up'}", flush=True)
        except KeyboardInterrupt:
            pass
    print("button spy stopped, mouse restored", file=sys.stderr)
    return 0


def open_device(name: str) -> hidpp.Device:
    """Open a supported device through its HID++ interface."""
    product, index = DEVICES[name]
    nodes = hidpp.find_hidpp_node(product=product)
    if not nodes:
        raise SystemExit(f"logimagic: {name} not found.")
    return hidpp.Device(nodes[0], index)


def show_lighting(name: str) -> int:
    """Print lighting capabilities and available key colors."""
    with open_device(name) as dev:
        light = lighting.Lighting(dev)
        zones = [
            {"zone": z, "name": n, "effects": sorted(f"{e:#04x}" for e in effects)} for z, n, effects in light.zones()
        ]
        info = {"device": name, "zones": zones, "per_key": bool(light.key_feature or light.key_v2_feature)}
        if light.key_feature:
            info["keys"] = {f"{k:#04x}": v.hex() for k, v in light.read_keys().items()}
    print(json.dumps(info, indent=2))
    return 0


def set_color(args: argparse.Namespace) -> int:
    """Apply the requested lighting preset."""
    if args.device == "g515" and args.color in ("cycle", "breathing", "ripple"):
        try:
            client = service.Client()
        except OSError as error:
            raise SystemExit("G515 Cycle, Breathing, and Ripple presets need the LogiMagic service.") from error
        try:
            client.call(
                "set_color",
                {
                    "device": args.device,
                    "zone": args.zone,
                    "color": args.color,
                    "rgb": args.rgb,
                    "period": args.period,
                    "brightness": args.brightness,
                },
            )
        finally:
            client.close()
        return 0
    with open_device(args.device) as dev:
        light = lighting.Lighting(dev)
        if args.color == "onboard":
            light.release_control()
        elif args.color == "off":
            light.off(args.zone)
        elif args.color == "cycle":
            light.cycle(args.period, args.brightness, args.zone)
        elif args.color == "breathing":
            light.breathe(lighting.parse_color(args.rgb), args.period, args.brightness, args.zone)
        elif args.device == "g512" and args.color in lighting.G512_EFFECT_PRESETS:
            light.g512_preset(args.color, args.zone)
        else:
            light.fixed(lighting.parse_color(args.color), args.zone)
    return 0


def set_keys(args: argparse.Namespace) -> int:
    """Apply colors to the requested keys or key groups."""
    colors = {}
    for item in args.keys:
        names, _, color = item.partition("=")
        rgb = lighting.parse_color(color)
        for usage in lighting.expand_keys(names.split(",")):
            colors[usage] = rgb
    base = lighting.parse_color(args.base) if args.base else None
    with open_device(args.device) as dev:
        lighting.Lighting(dev).keys(colors, base)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse and execute a LogiMagic command."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("scan", help="list devices and capabilities as JSON")
    add_visualizer_parser(commands)
    p = commands.add_parser("spy", help="log G502 button events in host mode (diagnostic)")
    p.add_argument("--seconds", type=float, default=30)
    p = commands.add_parser("lighting", help="show lighting zones, effects and key colours")
    p.add_argument("device", choices=DEVICES)
    p = commands.add_parser("color", help="set a fixed colour, cycle, breathing or off")
    p.add_argument("device", choices=DEVICES)
    p.add_argument("color", help="RRGGBB, cycle, breathing, off, wave (G512), ripple (G512/G515), or onboard (G515)")
    p.add_argument("--zone", default="all", help="primary, logo or all")
    p.add_argument("--period", type=int, default=8000, help="cycle or breathing period in ms")
    p.add_argument("--brightness", type=int, default=100, help="cycle or breathing brightness in percent")
    p.add_argument("--rgb", default="ffffff", help="effect colour, RRGGBB")
    p = commands.add_parser("keys", help="set per-key colours, e.g. esc=ff0000 wasd=00ff00")
    p.add_argument("device", choices=["g512", "g515"])
    p.add_argument("keys", nargs="+", metavar="KEYS=RRGGBB")
    p.add_argument("--base", help="colour for every other key")
    p = commands.add_parser("bind", help="bind a macro to a G502 button (G3-G11), or none")
    p.add_argument("button")
    p.add_argument("macro")
    p = commands.add_parser("run", help="play bound macros when their buttons are pressed")
    p.add_argument("--dry-run", action="store_true", help="print macro output instead of clicking")
    p.add_argument("--seconds", type=float, default=0, help="stop after this long (0 = until Ctrl+C)")
    p = commands.add_parser("service", help="run the background service (devices, macros, bindings)")
    p.add_argument(
        "--allow-test-input",
        type=float,
        default=0,
        metavar="SECONDS",
        help="let clients send test input for this long (the Macro Dev switch)",
    )
    p = commands.add_parser("gui", help="open the LogiMagic window")
    p.add_argument("--screenshot", help=argparse.SUPPRESS)
    commands.add_parser("mcp", help="MCP server on stdio; forwards to the running service")
    p = commands.add_parser("allow-input", help="allow test input through the service for N seconds (0 = off)")
    p.add_argument("seconds", type=float, nargs="?", default=600)
    m = commands.add_parser("macro", help="manage macros").add_subparsers(dest="action", required=True)
    p = m.add_parser("import", help="import macros from a G HUB settings JSON export")
    p.add_argument("path")
    m.add_parser("list", help="list macros")
    p = m.add_parser("test", help="dry-run a macro and print the events it would send")
    p.add_argument("name")
    p.add_argument("--hold-ms", type=float, default=200)
    args = parser.parse_args(argv)
    try:
        if args.command == "visualizer":
            return run_visualizer(args)
        if args.command == "lighting":
            return show_lighting(args.device)
        if args.command == "color":
            return set_color(args)
        if args.command == "keys":
            return set_keys(args)
        if args.command == "run":
            return run(args.dry_run, args.seconds)
        if args.command == "spy":
            return spy(args.seconds)
    except (lighting.LightingError, hidpp.HidppError, RuntimeError, OSError) as error:
        print(f"logimagic: {error}", file=sys.stderr)
        return 1
    if args.command == "service":
        service.serve(args.allow_test_input)
        return 0
    if args.command == "gui":
        from logimagic_gui import app

        return int(app.main(args.screenshot))
    if args.command == "mcp":
        from logimagic_core import mcp_server

        mcp_server.main()
        return 0
    if args.command == "allow-input":
        print(json.dumps(service.Client().call("allow_input", {"seconds": args.seconds})))
        return 0
    if args.command == "bind":
        return bind(args.button, args.macro)
    if args.command == "macro":
        if args.action == "import":
            return macro_import(args.path)
        if args.action == "list":
            print(json.dumps(read_macros(), indent=2))
            return 0
        return macro_test(args.name, args.hold_ms)
    return scan()


if __name__ == "__main__":
    sys.exit(main())
