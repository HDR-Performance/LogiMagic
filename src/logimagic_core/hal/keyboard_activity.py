"""Monitor the supported keyboard through Linux evdev."""

import os
import time
from pathlib import Path


class KeyboardActivity:
    """G512 has no 8071 idle events. Observe its evdev activity when readable."""

    def __init__(self, product: int, timeout: float = 60) -> None:
        self.product = f"{product:04x}"
        self.timeout = timeout
        self.last_activity = 0.0
        self.next_scan = 0.0
        self.inputs: list[int] = []

    def _scan(self) -> None:
        for path in Path("/sys/class/input").glob("event*"):
            identity = path / "device" / "id"
            try:
                if (identity / "vendor").read_text().strip() == "046d" and (
                    identity / "product"
                ).read_text().strip() == self.product:
                    self.inputs.append(os.open("/dev/input/" + path.name, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:
                continue

    def active(self, now: float) -> bool:
        """Report whether the keyboard was recently active."""
        if not self.inputs and now >= self.next_scan:
            self.next_scan = now + 5
            self._scan()
            self.last_activity = now
        for fd in self.inputs[:]:
            try:
                if os.read(fd, 4096):
                    self.last_activity = now
            except BlockingIOError:
                pass
            except OSError:
                os.close(fd)
                self.inputs.remove(fd)
        return not self.inputs or now - self.last_activity < self.timeout

    def mark_active(self) -> None:
        """Give an explicit playback request its own inactivity window."""
        self.last_activity = time.monotonic()

    def close(self) -> None:
        """Release the monitored input nodes."""
        for fd in self.inputs:
            os.close(fd)
        self.inputs.clear()
