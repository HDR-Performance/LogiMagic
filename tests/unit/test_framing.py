"""Replay sanitized HID++ request bytes through the production encoder."""

import json
import unittest
from pathlib import Path

from logimagic_core.protocol.framing import encode_request


class HidppFramingTest(unittest.TestCase):
    def test_packet_fixtures(self) -> None:
        fixtures = Path(__file__).parents[1] / "fixtures" / "hidpp_requests.json"
        for case in json.loads(fixtures.read_text(encoding="utf-8")):
            with self.subTest(name=case["name"]):
                actual = encode_request(
                    case["index"],
                    case["feature"],
                    case["function"],
                    case["software_id"],
                    bytes.fromhex(case["payload"]),
                )
                self.assertEqual(actual, bytes.fromhex(case["report"]))

    def test_report_boundaries(self) -> None:
        self.assertEqual(len(encode_request(1, 9, 1, 11, b"", force_long=True)), 20)
        self.assertEqual(len(encode_request(1, 9, 1, 11, bytes(16))), 20)
        self.assertEqual(len(encode_request(1, 9, 1, 11, bytes(17))), 64)
        with self.assertRaises(ValueError):
            encode_request(1, 9, 1, 11, bytes(61))
