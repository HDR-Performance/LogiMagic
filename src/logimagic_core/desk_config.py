"""Persistent preferences for the multi-keyboard visualizer."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .config import config_dir

MODES = ("dual-link", "individual")
SPATIAL_MODES = ("desk-radial", "stereo-split", "continuous-sweep")
DEFAULTS = {"mode": "individual", "spatial": "desk-radial", "numpad_vu": True, "sensitivity": 100}


def configuration_path() -> Path:
    """Return the desktop visualizer preferences file."""
    return Path(config_dir()) / "visualizer.json"


def calibration_path() -> Path:
    """Return the default per-desk camera calibration."""
    return Path(config_dir()) / "calibration_map.json"


def normalize_config(settings: dict[str, Any]) -> dict[str, Any]:
    """Validate and fill the optional visualizer preferences."""
    result = {**DEFAULTS, **settings}
    if result["mode"] not in MODES:
        raise ValueError("Mode must be dual-link or individual")
    if result["spatial"] not in SPATIAL_MODES:
        raise ValueError("Unknown spatial mode")
    if type(result["numpad_vu"]) is not bool:
        raise ValueError("numpad_vu must be a boolean")
    gain = result["sensitivity"]
    if type(gain) is not int or not 25 <= gain <= 300:
        raise ValueError("Sensitivity must be a whole percentage from 25 to 300")
    return {key: result[key] for key in DEFAULTS}


def load_config() -> dict[str, Any]:
    """Load saved preferences, using defaults when no file exists."""
    try:
        raw = json.loads(configuration_path().read_text())
    except FileNotFoundError:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("visualizer.json must contain a settings object")
    return normalize_config(raw)


def save_config(settings: dict[str, Any]) -> None:
    """Atomically replace the saved desk preferences."""
    path = configuration_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(normalize_config(settings), stream, indent=2)
            stream.flush()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
