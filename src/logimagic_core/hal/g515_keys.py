"""Read new presses from the paired G515 keyboard report for local lighting."""

import os
import time
from pathlib import Path

_KEYBOARD_DESCRIPTOR = bytes.fromhex("05010906a1018501050719e029e715002501750195088102957019042973")


def pressed_usages(report: bytes) -> set[int] | None:
    """Decode report 1's modifier and keyboard bitmaps."""
    if len(report) < 16 or report[0] != 1:
        return None
    usages = {0xE0 + i for i in range(8) if report[1] & (1 << i)}
    for i, value in enumerate(report[2:16]):
        usages.update(4 + 8 * i + bit for bit in range(8) if value & (1 << bit))
    return usages


class RippleInput:
    """Track new press transitions on the G515 without grabbing its input."""

    def __init__(self) -> None:
        self.fd: int | None = None
        self.held: set[int] = set()
        self.next_open = 0.0
        self._open()
        if self.fd is None:
            raise OSError("Multicolor Ripple needs the paired G515 keyboard interface")

    def _open(self) -> None:
        for path in sorted(Path("/sys/class/hidraw").glob("hidraw*")):
            device = path / "device"
            try:
                identity = (device / "uevent").read_text()
                if "HID_ID=0003:0000046D:000040B4" not in identity:
                    continue
                if not (device / "report_descriptor").read_bytes().startswith(_KEYBOARD_DESCRIPTOR):
                    continue
                self.fd = os.open("/dev/" + path.name, os.O_RDONLY | os.O_NONBLOCK)
                return
            except OSError:
                continue

    def active(self, now: float) -> bool:
        """Allow sampling whenever the G515 animation worker runs."""
        return True

    def mark_active(self) -> None:
        """Keep the shared animation activity interface."""

    def presses(self) -> list[int]:
        """Drain new presses in report order, keeping no input history."""
        if self.fd is None:
            now = time.monotonic()
            if now < self.next_open:
                return []
            self.next_open = now + 1
            self._open()
            if self.fd is None:
                return []
        result: list[int] = []
        for _ in range(64):
            try:
                report = os.read(self.fd, 64)
            except BlockingIOError:
                break
            except OSError:
                self.close()
                break
            if not report:
                self.close()
                break
            current = pressed_usages(report)
            if current is not None:
                result.extend(sorted(current - self.held))
                self.held = current
        return result

    def close(self) -> None:
        """Release the report interface."""
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self.held.clear()
