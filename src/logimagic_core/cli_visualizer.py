"""CLI controls for the running desk visualizer and camera calibration."""

from __future__ import annotations

import argparse
import json
import signal
from types import FrameType

from .desk_config import MODES, SPATIAL_MODES
from .ipc import Client


def add_visualizer_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register the desktop visualizer command and its operating options."""
    parser = commands.add_parser("visualizer", help="run, switch or calibrate the desk audio visualizer")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--status", action="store_true", help="show the active mode and detected boards")
    action.add_argument("--stop", action="store_true", help="stop the desk visualizer and restore lighting")
    action.add_argument("--calibrate", action="store_true", help="scan the connected boards with OpenCV")
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--spatial", choices=SPATIAL_MODES)
    parser.add_argument("--numpad-vu", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--sensitivity", type=int, metavar="PERCENT")
    parser.add_argument("--camera", default="0", help="OpenCV index or /dev/video path for calibration")
    parser.add_argument("--profile", help="calibration output path, or profile to use for playback")


def run_visualizer(args: argparse.Namespace) -> int:
    """Send one visualizer operation to the running service."""
    client = Client()
    previous = signal.getsignal(signal.SIGTERM)

    def interrupt(_signum: int, _frame: FrameType | None) -> None:
        raise KeyboardInterrupt

    if args.calibrate:
        signal.signal(signal.SIGTERM, interrupt)
    try:
        if args.status or args.stop:
            result = client.call("desk_stop" if args.stop else "desk_status")
        elif args.calibrate:
            camera = int(args.camera) if args.camera.isascii() and args.camera.isdecimal() else args.camera
            result = client.call("desk_calibrate", {"camera": camera, "profile": args.profile})
        else:
            params = {
                key: getattr(args, key)
                for key in ("mode", "spatial", "numpad_vu", "sensitivity", "profile")
                if getattr(args, key) is not None
            }
            result = client.call("desk_start", params)
        print(json.dumps(result, indent=2))
        return 0
    except KeyboardInterrupt:
        if args.calibrate:
            cancel = Client()
            try:
                cancel.call("desk_cancel_calibration")
            finally:
                cancel.close()
        return 130
    finally:
        if args.calibrate:
            signal.signal(signal.SIGTERM, previous)
        client.close()
