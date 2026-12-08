"""Shared device identifiers and XDG configuration paths."""

import os
from pathlib import Path

DEVICES = {"g502": (0xC08B, 0xFF), "g512": (0xC33C, 0xFF), "g515": (0xC547, 0x01)}


def config_dir() -> str:
    """Return the directory for user settings, macros and profiles."""
    base = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    return os.path.join(base, "logimagic")


def socket_path() -> str:
    """Return the Unix socket used by local application clients."""
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "logimagic.sock")
