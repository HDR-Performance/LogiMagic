"""Exercise CLI routing and the shared service bridge without hardware."""

import contextlib
import io
import unittest
from unittest.mock import patch

from logimagic_core import cli


class CliTest(unittest.TestCase):
    def test_g515_breathing_uses_the_service(self) -> None:
        with patch.object(cli.service, "Client") as client:
            self.assertEqual(cli.main(["color", "g515", "breathing", "--period", "5000"]), 0)
        client.return_value.call.assert_called_once_with(
            "set_color",
            {"device": "g515", "zone": "all", "color": "breathing", "rgb": "ffffff", "period": 5000, "brightness": 100},
        )
        client.return_value.close.assert_called_once()

    def test_help_does_not_open_hardware(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as result:
            cli.main(["--help"])
        self.assertEqual(result.exception.code, 0)
        self.assertIn("configure", output.getvalue().lower())
