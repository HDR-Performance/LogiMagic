"""Parse and report the device inventory exposed by Solaar."""

import json
import os
import re
import subprocess
import sys
from typing import Any

PAIRED = re.compile(r"  (\d+|None): (.+)")
FIELD = re.compile(r" {2,5}(Device path|USB id|WPID|Kind|Protocol|Report Rate) *: (.+)")
COUNT = re.compile(r" {5}Supports (\d+) HID\+\+ 2\.0 features:")
FEATURE = re.compile(r" {8,9}(\d+): (.+?) +\{([0-9A-Fa-f]{4})\}(?: V(\d+))?.*")
ZONE = re.compile(r" +Zone (\d+) \((.+?)\): \d+ effect\(s\)")
EFFECT = re.compile(r" +\[\d+\] (0x[0-9a-fA-F]+) (.+?) +caps\b.*")


def parse_inventory(output: str) -> list[dict[str, Any]]:
    """Parse the supported device and lighting records from Solaar output."""
    lines = output.splitlines()
    devices: list[dict[str, Any]] = []
    receiver: dict[str, Any] | None = None
    device: dict[str, Any] | None = None
    feature: dict[str, Any] | None = None
    zone: dict[str, Any] | None = None

    for index, line in enumerate(lines):
        next_line = lines[index + 1] if index + 1 < len(lines) else ""
        paired = PAIRED.fullmatch(line)
        if paired:
            slot, name = paired.groups()
            device = {
                "name": None if name == "Device not found" else name,
                "connection": "receiver" if receiver else "unknown",
                "receiver": receiver,
                "slot": int(slot) if slot.isdigit() else None,
                "features": [],
            }
            devices.append(device)
        elif line and not line[0].isspace() and not line.startswith("solaar version "):
            receiver = device = None
            if next_line.startswith("  Device path"):
                receiver = {"name": line}
            elif next_line.startswith(("     Device path", "     Device is offline.")):
                device = {"name": line, "connection": "direct", "features": []}
                devices.append(device)
        elif match := FIELD.fullmatch(line):
            label, value = match.groups()
            target = receiver if not line.startswith("   ") else device
            if target is not None:
                target[label.lower().replace(" ", "_")] = None if value == "None" else value
        elif device is not None:
            if line.startswith("     Device is offline.") or device["name"] is None:
                device["status"] = "unreachable"
            elif match := COUNT.fullmatch(line):
                device["reported_feature_count"] = int(match[1])
            elif match := FEATURE.fullmatch(line):
                position, name, feature_id, version = match.groups()
                feature = {
                    "index": int(position),
                    "id": feature_id.upper(),
                    "name": name,
                    "version": int(version) if version is not None else None,
                }
                device["features"].append(feature)
                zone = None
            elif feature and feature["id"] in {"8070", "8071"}:
                if match := ZONE.fullmatch(line):
                    zone = {"index": int(match[1]), "name": match[2], "active_effect": None, "effects": []}
                    feature.setdefault("zones", []).append(zone)
                elif zone is not None and (match := EFFECT.fullmatch(line)):
                    zone["effects"].append({"id": match[1], "name": match[2]})
        else:
            continue

        if paired or (line and not line[0].isspace()):
            feature = zone = None

    for device in devices:
        device.setdefault("status", "unreachable" if device["name"] is None else "unknown")
        if device.get("protocol") and not device["protocol"].startswith("unknown"):
            device["status"] = "online"
    return devices


def scan() -> int:
    """Run the optional Solaar inventory command."""
    try:
        result = subprocess.run(
            ["solaar", "show"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            env={**os.environ, "LC_ALL": "C"},
        )
    except FileNotFoundError:
        print("logimagic: install Solaar to scan for devices.", file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("logimagic: Solaar did not finish within 30 seconds.", file=sys.stderr)
        return 1

    messages = result.stderr + result.stdout
    if result.returncode and "No supported device found." not in messages:
        print(result.stderr.strip() or "logimagic: Solaar scan failed.", file=sys.stderr)
        return 1
    devices = parse_inventory(result.stdout)
    if "No supported device found." in messages and "permission denied" in messages.lower():
        print("logimagic: Solaar could not access a device. Check its hidraw permissions.", file=sys.stderr)
        return 1
    if not devices and result.returncode == 0:
        print("logimagic: Solaar returned no recognizable device records.", file=sys.stderr)
        return 1
    print(json.dumps({"devices": devices}, indent=2))
    return 0
