"""Read live output-monitor PCM from PulseAudio or PipeWire's Pulse server."""

import os
import subprocess
from typing import BinaryIO, cast

SAMPLE_RATE = 16000


class PlaybackAudio:
    """Sample the default output monitor, without writing audio to disk."""

    def __init__(self) -> None:
        try:
            output = subprocess.check_output(["pactl", "get-default-sink"], text=True, timeout=3).strip()
            sources = subprocess.check_output(["pactl", "list", "short", "sources"], text=True, timeout=3)
            monitor = output + ".monitor"
            if not output or not any(
                len(fields := line.split()) > 1 and fields[1] == monitor for line in sources.splitlines()
            ):
                raise OSError("The default audio output has no playback monitor")
            self.process = subprocess.Popen(
                [
                    "parec",
                    f"--device={monitor}",
                    "--raw",
                    "--format=s16le",
                    f"--rate={SAMPLE_RATE}",
                    "--channels=1",
                    "--latency-msec=40",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.SubprocessError) as error:
            raise OSError(
                "Audio Visualizer needs pactl, parec, and a running PulseAudio or PipeWire audio session"
            ) from error
        self.stream = cast(BinaryIO, self.process.stdout)
        os.set_blocking(self.stream.fileno(), False)
        self.remainder = b""

    def samples(self) -> bytes:
        """Read a bounded block of the most recent mono PCM samples."""
        data = bytearray(self.remainder)
        for _ in range(12):
            try:
                chunk = os.read(self.stream.fileno(), 4096)
            except BlockingIOError:
                break
            if not chunk:
                if self.process.poll() is not None:
                    raise OSError("The playback audio monitor stopped")
                break
            data.extend(chunk)
        end = len(data) & ~1
        self.remainder = bytes(data[end:])
        return bytes(data[max(0, end - 4096) : end])

    def active(self, now: float) -> bool:
        """Keep monitoring while the selected visualizer is running."""
        return True

    def close(self) -> None:
        """Stop the monitor stream and release its pipe."""
        self.stream.close()
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
