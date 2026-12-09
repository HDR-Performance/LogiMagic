"""Exercise desk settings, mode switching and output using injected transports."""

import os
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import Mock, patch

from logimagic_core import cli, desk_config, service


class DeskWorkflowTest(unittest.TestCase):
    def test_cli_forwards_modes_and_calibration_camera(self) -> None:
        with patch("logimagic_core.cli_visualizer.Client") as factory:
            client = factory.return_value
            client.call.return_value = {}
            printer = patch("builtins.print")
            printer.start()
            self.addCleanup(printer.stop)
            self.assertEqual(
                cli.main(["visualizer", "--mode", "dual-link", "--spatial", "stereo-split", "--no-numpad-vu"]), 0
            )
            client.call.assert_called_once_with(
                "desk_start", {"mode": "dual-link", "spatial": "stereo-split", "numpad_vu": False}
            )
            client.reset_mock()
            self.assertEqual(cli.main(["visualizer", "--calibrate", "--camera", "2"]), 0)
            client.call.assert_called_once_with("desk_calibrate", {"camera": 2, "profile": None})

    def test_service_hot_switches_with_one_capture_and_restores(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}),
            patch("logimagic_core.desk_output.DeskOutput") as output_type,
            patch("logimagic_core.desk_session.PlaybackAudio") as audio_type,
        ):
            output = output_type.return_value
            output.discover.return_value = {"g515", "g512", "g502"}
            output.frame_rate.return_value = 60
            audio = audio_type.return_value
            audio.samples.return_value = bytes(4096)
            svc = service.Service()
            svc.restore_lighting = Mock()
            try:
                started = svc.call("desk_start", {"mode": "dual-link"}, "cli")
                self.assertTrue(started["running"])
                session = svc.desk_session
                self._wait(
                    lambda: (
                        len(session.frame("g515")) == 87
                        and len(session.frame("g512")) == 104
                        and len(session.frame("g502")) == 2
                    )
                )
                self.assertEqual(
                    svc.call("desk_start", {"mode": "individual"}, "cli")["settings"]["mode"], "individual"
                )
                self.assertIs(svc.desk_session, session)
                output.discover.return_value = {"g512"}
                self._wait(lambda: session.boards == {"g512"})
                self.assertEqual(session.frame("g515"), {})
                output.discover.return_value = {"g515", "g512", "g502"}
                self._wait(lambda: session.boards == {"g515", "g512", "g502"})
                self.assertEqual(len(session.frame("g512")), 104)
                audio_type.assert_called_once_with(sample_rate=48000, channels=2)
                self.assertTrue(Path(desk_config.configuration_path()).exists())
                self.assertEqual(desk_config.load_config()["mode"], "individual")
                self.assertFalse(svc.call("desk_stop", {}, "cli")["running"])
                self.assertEqual(output.restore.call_args_list, [unittest.mock.call("g502"), unittest.mock.call()])
                audio.close.assert_called_once()
                self.assertEqual(
                    svc.restore_lighting.call_args_list,
                    [unittest.mock.call({"g502"}), unittest.mock.call({"g515", "g512"})],
                )
            finally:
                svc.shutdown_desk()

    def _wait(self, predicate: Callable[[], bool]) -> None:
        deadline = time.monotonic() + 2
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for both lighting workers")
            time.sleep(0.01)
