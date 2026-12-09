"""Coordinate one playback stream and independent keyboard output workers."""

import threading
import time
from collections.abc import Callable
from typing import Any

from .calibration_profile import CalibrationProfile
from .desk_output import DeskOutput
from .desk_visualizer import DeskVisualizer
from .hal.hidpp import HidppError
from .hal.playback_audio import PlaybackAudio
from .protocol.lighting import LightingError

BOARDS = ("g515", "g512")
Frame = dict[int, bytes]


class BoardWorker:
    """Send the latest frame at the board's own pace."""

    def __init__(self, board: str, output: DeskOutput, report: Callable[[str], None]) -> None:
        self.board = board
        self.output = output
        self.report = report
        self.ready = threading.Condition()
        self.pending: Frame | None = None
        self.committed: Frame = {}
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name=f"desk-{board}")
        self.thread.start()

    def publish(self, frame: Frame) -> None:
        """Replace any queued frame that has not started sending."""
        with self.ready:
            self.pending = frame
            self.ready.notify()

    def _run(self) -> None:
        reporting = False
        while not self.stopped.is_set():
            with self.ready:
                self.ready.wait_for(lambda: self.pending is not None or self.stopped.is_set())
                frame, self.pending = self.pending, None
            if frame is None or self.stopped.is_set():
                continue
            started = time.monotonic()
            try:
                self.output.send(self.board, frame)
                self.committed = frame
                reporting = False
            except (OSError, LookupError, HidppError, LightingError) as error:
                if not reporting:
                    self.report(f"{self.board}: {error}")
                    reporting = True
                self.stopped.wait(0.5)
            delay = 1 / self.output.frame_rate(self.board) - (time.monotonic() - started)
            self.stopped.wait(max(0.0, delay))

    def close(self) -> None:
        """Wait for any current HID transaction to finish."""
        self.stopped.set()
        with self.ready:
            self.ready.notify()
        self.thread.join()


class DeskSession:
    """Run a shared stereo analysis loop and hot-switch its renderer."""

    def __init__(
        self,
        output: DeskOutput,
        settings: dict[str, Any],
        calibration: CalibrationProfile | None,
        report: Callable[[str], None],
    ) -> None:
        self.output = output
        self.report = report
        self.error = ""
        self.stop = threading.Event()
        self.configuration_lock = threading.Lock()
        self.boards = output.discover()
        self.workers = {board: BoardWorker(board, output, report) for board in BOARDS}
        self.update(settings, calibration)
        self.thread = threading.Thread(target=self._run, daemon=True, name="desk-audio")
        self.thread.start()

    def update(self, settings: dict[str, Any], calibration: CalibrationProfile | None) -> None:
        """Stage the mode and calibration for the next audio frame."""
        visualizer = DeskVisualizer(
            settings["mode"],
            settings["spatial"],
            calibration.positions if calibration else None,
            numpad_vu=settings["numpad_vu"],
            sensitivity=settings["sensitivity"],
        )
        with self.configuration_lock:
            mouse = settings["mode"] == "dual-link"
            if mouse and "g502" not in self.workers:
                self.workers["g502"] = BoardWorker("g502", self.output, self.report)
            elif not mouse and (worker := self.workers.pop("g502", None)):
                worker.close()
                self.output.restore("g502")
            self.rendering = visualizer, calibration
            self.settings = settings

    def devices(self) -> set[str]:
        """Return the device names whose lighting the session owns."""
        with self.configuration_lock:
            return set(self.workers)

    def _run(self) -> None:
        started = time.monotonic()
        next_probe = 0.0
        audio = None
        try:
            while not self.stop.is_set():
                now = time.monotonic()
                if now >= next_probe:
                    self.boards = self.output.discover()
                    next_probe = now + 0.8
                try:
                    if audio is None:
                        audio = PlaybackAudio(sample_rate=48000, channels=2)
                    pcm = audio.samples()
                    self.error = ""
                except OSError as error:
                    if self.error != str(error):
                        self.error = str(error)
                        self.report(self.error)
                    if audio:
                        audio.close()
                        audio = None
                    self.stop.wait(1.0)
                    continue
                with self.configuration_lock:
                    visualizer, calibration = self.rendering
                    frames = visualizer.frame(pcm, now - started, self.boards.intersection(self.workers))
                    for board, frame in frames.items():
                        if calibration:
                            frame = {key: calibration.correct(board, pixel) for key, pixel in frame.items()}
                        self.workers[board].publish(frame)
                self.stop.wait(max(0.0, 1 / 60 - (time.monotonic() - now)))
        finally:
            if audio:
                audio.close()

    def frame(self, board: str) -> Frame:
        """Return the most recent committed frame for preview."""
        with self.configuration_lock:
            worker = self.workers.get(board)
            return worker.committed if worker and board in self.boards else {}

    def close(self) -> None:
        """Stop sampling and leave attached boards dark."""
        self.stop.set()
        self.thread.join()
        for worker in self.workers.values():
            worker.close()
        self.output.restore()
