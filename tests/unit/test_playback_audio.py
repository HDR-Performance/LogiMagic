"""Verify playback-monitor discovery, reading and cleanup without an audio server."""

import subprocess
import unittest
from unittest.mock import MagicMock, call, patch

from logimagic_core.hal import playback_audio


class PlaybackAudioTest(unittest.TestCase):
    def setUp(self) -> None:
        self.process = MagicMock()
        self.process.stdout.fileno.return_value = 8
        self.process.poll.return_value = None
        discover = patch.object(playback_audio.subprocess, "check_output")
        self.addCleanup(discover.stop)
        self.discover = discover.start()
        self.discover.side_effect = ["test-sink\n", "7 other.monitor\n8 test-sink.monitor module\n"]
        spawn = patch.object(playback_audio.subprocess, "Popen", return_value=self.process)
        self.addCleanup(spawn.stop)
        self.spawn = spawn.start()
        set_blocking = patch.object(playback_audio.os, "set_blocking")
        self.addCleanup(set_blocking.stop)
        self.set_blocking = set_blocking.start()

    def test_opens_default_output_monitor_as_nonblocking_mono_pcm(self) -> None:
        playback_audio.PlaybackAudio()
        self.assertEqual(
            self.discover.call_args_list,
            [
                call(["pactl", "get-default-sink"], text=True, timeout=3),
                call(["pactl", "list", "short", "sources"], text=True, timeout=3),
            ],
        )
        self.spawn.assert_called_once_with(
            [
                "parec",
                "--device=test-sink.monitor",
                "--raw",
                "--format=s16le",
                "--rate=16000",
                "--channels=1",
                "--latency-msec=40",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self.set_blocking.assert_called_once_with(8, False)

    def test_monitor_discovery_error_does_not_start_capture(self) -> None:
        self.discover.side_effect = ["test-sink", "7 other.monitor"]
        with self.assertRaisesRegex(OSError, "no playback monitor"):
            playback_audio.PlaybackAudio()
        self.spawn.assert_not_called()

    def test_samples_return_latest_bytes_and_bound_drain(self) -> None:
        stream = playback_audio.PlaybackAudio()
        reads = [b"a" * 4096] * 11 + [b"b" * 4096]
        with patch.object(playback_audio.os, "read", side_effect=reads) as read:
            self.assertEqual(stream.samples(), reads[-1])
        self.assertEqual(read.call_count, 12)

    def test_samples_distinguish_waiting_from_process_exit(self) -> None:
        stream = playback_audio.PlaybackAudio()
        with patch.object(playback_audio.os, "read", side_effect=BlockingIOError):
            self.assertEqual(stream.samples(), b"")
        self.process.poll.return_value = 1
        with patch.object(playback_audio.os, "read", return_value=b""):
            with self.assertRaisesRegex(OSError, "monitor stopped"):
                stream.samples()

    def test_close_terminates_then_kills_a_stuck_monitor(self) -> None:
        stream = playback_audio.PlaybackAudio()
        self.process.wait.side_effect = [subprocess.TimeoutExpired("parec", 2), 0]
        stream.close()
        self.process.stdout.close.assert_called_once_with()
        self.process.terminate.assert_called_once_with()
        self.process.kill.assert_called_once_with()
        self.assertEqual(self.process.wait.call_args_list, [call(timeout=2), call()])

    def test_samples_keep_a_partial_sample_for_the_next_read(self) -> None:
        stream = playback_audio.PlaybackAudio()
        with patch.object(playback_audio.os, "read", side_effect=[b"abc", BlockingIOError, b"d", BlockingIOError]):
            self.assertEqual(stream.samples(), b"ab")
            self.assertEqual(stream.samples(), b"cd")

    def test_stereo_48khz_reads_4096_frames_and_keeps_partial_stereo_sample(self) -> None:
        stream = playback_audio.PlaybackAudio(sample_rate=48000, channels=2)
        arguments = self.spawn.call_args.args[0]
        self.assertIn("--rate=48000", arguments)
        self.assertIn("--channels=2", arguments)
        reads = [b"a" * 4096] * 5 + [b"xy", BlockingIOError, b"zw", BlockingIOError]
        with patch.object(playback_audio.os, "read", side_effect=reads):
            self.assertEqual(stream.samples(), b"a" * 16384)
            self.assertEqual(stream.samples(), b"xyzw")
