"""Route desk visualizer frames to the existing per-key HID++ transports."""

import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import animations, layouts
from .config import DEVICES
from .hal import hidpp
from .protocol.lighting import LightingError

WIRED_G515_PRODUCT = 0xC355
KEYBOARDS = ("g515", "g512")
DESK_DEVICES = (*KEYBOARDS, "g502")
_TRANSPORT_ERRORS = (OSError, LookupError, hidpp.HidppError, LightingError)


@dataclass(frozen=True)
class _Endpoint:
    path: str
    slot: int

    def open(self, features: tuple[int, ...], software_id: int) -> Any:
        device = hidpp.Device(self.path, self.slot, sw_id=software_id)
        try:
            if not all(device.feature_index(feature) for feature in features):
                raise LightingError(f"Required lighting feature is unavailable on {self.path}")
        except BaseException:
            device.close()
            raise
        return device


class DeskOutput:
    """Discover and drive either keyboard using a separate lock per device."""

    def __init__(self, *, locks: Mapping[str, Any] | None = None) -> None:
        self._locks = locks if locks is not None else {board: threading.Lock() for board in DESK_DEVICES}
        self._guards = {board: threading.RLock() for board in DESK_DEVICES}
        self._catalog_lock = threading.Lock()
        self._next_scan = 0.0
        self._retry_at: dict[str, float] = {}
        self._routes: dict[str, tuple[_Endpoint, ...]] = {}
        self._sinks: dict[str, tuple[_Endpoint, Any]] = {}
        self._selected_routes: dict[str, _Endpoint] = {}
        self._previous_candidates: dict[str, tuple[_Endpoint, ...]] = {}
        self._driven: set[str] = set()

    def discover(self) -> set[str]:
        """Refresh hidraw candidates periodically and return available board names."""
        with self._catalog_lock:
            now = time.monotonic()
            if now >= self._next_scan:
                routes = {
                    "g515": (
                        *self._endpoints(WIRED_G515_PRODUCT, 0xFF),
                        *(route for route in self._endpoints(*DEVICES["g515"]) if self._paired_g515(route)),
                    ),
                    "g512": self._endpoints(*DEVICES["g512"]),
                    "g502": self._endpoints(*DEVICES["g502"]),
                }
                for board, candidates in routes.items():
                    if self._routes.get(board) != candidates:
                        self._retry_at.pop(board, None)
                self._routes = routes
                self._next_scan = now + 0.75
            return {
                board
                for board, candidates in self._routes.items()
                if candidates and now >= self._retry_at.get(board, 0)
            }

    def frame_rate(self, board: str) -> int:
        """Return the transport's target update rate, subject to HID timing."""
        if board in ("g512", "g502"):
            return 10
        self.discover()
        with self._catalog_lock:
            selected = self._selected_routes.get(board)
            candidates = self._routes.get(board, ())
            route = selected if selected in candidates else next(iter(candidates), None)
        return 60 if route is not None and route.slot == 0xFF else 12

    @staticmethod
    def _paired_g515(route: _Endpoint) -> bool:
        # A receiver can stay plugged in with no G515 attached. The Linux
        # Logitech receiver driver exposes its paired keyboard as an HID child.
        receiver = Path("/sys/class/hidraw") / Path(route.path).name / "device"
        return next(receiver.glob("0003:046D:40B4.*"), None) is not None

    @staticmethod
    def _endpoints(product: int, slot: int) -> tuple[_Endpoint, ...]:
        return tuple(_Endpoint(path, slot) for path in hidpp.find_hidpp_node(product=product))

    def send(self, board: str, frame: dict[int, bytes]) -> None:
        """Send a single complete frame and retain a handle for the next frame."""
        with self._guards[board]:
            self.discover()
            with self._catalog_lock:
                candidates = self._routes.get(board, ())
            if not candidates:
                self.close(board)
                raise LookupError(f"{board} is disconnected")
            existing = self._sinks.get(board)
            previous_candidates = self._previous_candidates.get(board)
            self._previous_candidates[board] = candidates
            if existing and candidates == previous_candidates:
                # Stick to a working fallback until a new first-choice route is
                # discovered. A failed direct preference is demoted after probing.
                candidates = (existing[0], *(route for route in candidates if route != existing[0]))
            errors = []
            for route in candidates:
                previous = self._sinks.get(board)
                if previous and previous[0] == route:
                    sink = previous[1]
                else:
                    self.close(board)
                    if board == "g515":
                        sink = animations.Sink8081(lambda: route.open((0x8071, 0x8081), 0x07), self._locks[board])
                    elif board == "g502":
                        sink = animations.MouseZoneSink(lambda: route.open((0x8070,), 0x07), self._locks[board])
                    else:
                        sink = animations.Sink8080(lambda: route.open((0x8070, 0x8080), 0x0A), self._locks[board])
                    self._sinks[board] = (route, sink)
                try:
                    self._driven.add(board)
                    sink.send(frame)
                    with self._catalog_lock:
                        self._selected_routes[board] = route
                        self._retry_at.pop(board, None)
                    return
                except _TRANSPORT_ERRORS as error:
                    errors.append(error)
                    self.close(board)
            if errors:
                with self._catalog_lock:
                    self._retry_at[board] = time.monotonic() + 2
                raise OSError(str(errors[-1])) from errors[-1]

    def reset(self, board: str) -> None:
        """Ask the open sink to retake lighting control on its next frame."""
        with self._guards[board]:
            if board in self._sinks:
                self._sinks[board][1].reset()

    def close(self, board: str | None = None) -> None:
        """Release one board or all boards without painting another frame."""
        if board is None:
            for name in DESK_DEVICES:
                self.close(name)
            return
        with self._guards[board]:
            previous = self._sinks.pop(board, None)
            if previous:
                previous[1].close()
            with self._catalog_lock:
                self._selected_routes.pop(board, None)

    def restore(self, selected: str | None = None) -> None:
        """Paint a clean dark frame on driven devices and close the transports."""
        devices = (selected,) if selected else DESK_DEVICES
        for board in devices:
            with self._guards[board]:
                try:
                    if board in self._driven:
                        keys = (
                            list(animations.MOUSE_AUDIO_ZONES.values())
                            if board == "g502"
                            else [key["usage"] for key in layouts.layout(board)]
                        )
                        self.send(board, dict.fromkeys(keys, bytes(3)))
                except _TRANSPORT_ERRORS:
                    pass
                finally:
                    self.close(board)
                    self._driven.discard(board)
