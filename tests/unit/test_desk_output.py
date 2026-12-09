"""Exercise desk transport routing and byte-level HID++ framing with mock devices."""

import unittest
from unittest.mock import patch

from logimagic_core.desk_output import DeskOutput
from logimagic_core.hal.hidpp import Device


class WireDevice:
    """Use the real hidraw serializer with synthetic HID++ replies."""

    _write = Device._write

    def __init__(self, path: str, index: int, sw_id: int) -> None:
        self.path = path
        self.index = index
        self.sw_id = sw_id
        self.short_reports = False
        self.fd = len(path)
        self.closed = False

    def feature_index(self, feature: int) -> int | None:
        if self.path == "/dev/g512":
            return {0x8070: 0x0D, 0x8080: 0x0C}.get(feature)
        return {0x8071: 0x09, 0x8081: 0x0A}.get(feature)

    def request(self, feature: int, function: int, payload: bytes = b"") -> bytes:
        self._write(feature, function, payload)
        if (feature, function) == (0x0D, 0):
            return b"\x01"
        if (feature, function) == (0x0D, 1):
            return b"\x00\x00\x01\x01"
        return bytes(16)

    def close(self) -> None:
        self.closed = True


class DeskOutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.output = DeskOutput()
        self.addCleanup(self.output.close)

    def test_stages_both_protocols_and_darks_outputs_on_restore(self) -> None:
        paths = {0xC355: ["/dev/g515-wired"], 0xC33C: ["/dev/g512"], 0xC547: ["/dev/receiver"]}
        wires: dict[int, list[bytes]] = {}
        devices = []

        def open_device(path: str, slot: int, sw_id: int) -> WireDevice:
            device = WireDevice(path, slot, sw_id)
            devices.append(device)
            return device

        def write_report(fd: int, report: bytes) -> int:
            wires.setdefault(fd, []).append(report)
            return len(report)

        with (
            patch("logimagic_core.hal.hidpp.find_hidpp_node", side_effect=lambda *, product: paths.get(product, [])),
            patch("logimagic_core.hal.hidpp.Device", side_effect=open_device),
            patch("logimagic_core.hal.hidpp.os.write", side_effect=write_report),
        ):
            self.assertEqual(self.output.discover(), {"g512", "g515"})
            self.output.send("g515", {0x29: b"\x01\x02\x03"})
            self.output.send("g512", {0x29: b"\x04\x05\x06"})
            wired, g512 = devices
            g515_capture, g512_capture = wires[wired.fd], wires[g512.fd]
            self.assertEqual(wired.path, "/dev/g515-wired")
            self.assertEqual(g515_capture[0][:7], bytes.fromhex("11 ff 09 57 01 03 05"))
            self.assertEqual(g515_capture[-2][:9], bytes.fromhex("11 ff 0a 57 26 26 01 02 03"))
            self.assertEqual(g515_capture[-1][:4], bytes.fromhex("11 ff 0a 77"))
            self.assertEqual(g512_capture[-2][:12], bytes.fromhex("12 ff 0c 3a 00 01 00 01 29 04 05 06"))
            self.assertEqual(len(g512_capture[-2]), 64)
            self.assertEqual(g512_capture[-1][:4], bytes.fromhex("11 ff 0c 5a"))
            self.assertEqual(len(g512_capture[-1]), 20)
            counts = (len(g515_capture), len(g512_capture))
            self.output.send("g515", {0x29: b"\x01\x02\x03"})
            self.output.send("g512", {0x29: b"\x04\x05\x06"})
            self.assertEqual((len(g515_capture), len(g512_capture)), counts)
            self.output.restore()
            self.assertGreater(len(g515_capture), counts[0])
            self.assertGreater(len(g512_capture), counts[1])
            self.assertTrue(all(device.closed for device in devices))

    def test_restores_link_route_when_wired_board_appears(self) -> None:
        paths = {0xC355: [], 0xC33C: [], 0xC547: ["/dev/receiver"]}
        with (
            patch("logimagic_core.desk_output.time.monotonic", side_effect=[0.0, 0.1, 1.0, 1.1]),
            patch.object(DeskOutput, "_paired_g515", return_value=True),
            patch("logimagic_core.hal.hidpp.find_hidpp_node", side_effect=lambda *, product: paths.get(product, [])),
            patch("logimagic_core.hal.hidpp.Device", side_effect=WireDevice) as device,
            patch("logimagic_core.hal.hidpp.os.write"),
        ):
            self.assertEqual(self.output.discover(), {"g515"})
            self.output.send("g515", {0x29: bytes(3)})
            device.assert_called_once_with("/dev/receiver", 1, sw_id=7)
            paths[0xC355] = ["/dev/g515-wired"]
            self.output.send("g515", {0x29: bytes(3)})
            device.assert_called_with("/dev/g515-wired", 0xFF, sw_id=7)
            paths[0xC355] = paths[0xC547] = []
            with patch("logimagic_core.desk_output.time.monotonic", return_value=2.0):
                self.assertEqual(self.output.discover(), set())
                with self.assertRaises(LookupError):
                    self.output.send("g515", {0x29: bytes(3)})

    def test_receiver_without_paired_keyboard_is_not_a_board(self) -> None:
        with (
            patch(
                "logimagic_core.hal.hidpp.find_hidpp_node",
                side_effect=lambda *, product: ["/dev/receiver"] if product == 0xC547 else [],
            ),
            patch.object(DeskOutput, "_paired_g515", return_value=False),
            patch("logimagic_core.hal.hidpp.Device") as device,
        ):
            self.assertEqual(self.output.discover(), set())
            device.assert_not_called()

    def test_failed_endpoint_is_quarantined_and_retried(self) -> None:
        with (
            patch("logimagic_core.desk_output.time.monotonic", return_value=0.0) as clock,
            patch(
                "logimagic_core.hal.hidpp.find_hidpp_node",
                side_effect=lambda *, product: ["/dev/g512"] if product == 0xC33C else [],
            ),
            patch("logimagic_core.hal.hidpp.Device", side_effect=OSError("unplugged")),
        ):
            self.assertEqual(self.output.discover(), {"g512"})
            with self.assertRaisesRegex(OSError, "unplugged"):
                self.output.send("g512", {0x29: bytes(3)})
            self.assertEqual(self.output.discover(), set())
            clock.return_value = 2.0
            self.assertEqual(self.output.discover(), {"g512"})

    def test_reused_hidraw_number_does_not_reuse_feature_indexes(self) -> None:
        with (
            patch("logimagic_core.hal.hidpp.os.open", return_value=3),
            patch("logimagic_core.hal.hidpp.os.close"),
            patch(
                "logimagic_core.hal.hidpp.os.path.realpath", side_effect=["/test/hid/g512.001", "/test/hid/g512.002"]
            ),
            patch("builtins.open", side_effect=OSError),
            patch.object(Device, "request", side_effect=[b"\x0c", b"\x12"]),
        ):
            with Device("/dev/hidraw99") as first:
                self.assertEqual(first.feature_index(0x8080), 0x0C)
            with Device("/dev/hidraw99") as second:
                self.assertEqual(second.feature_index(0x8080), 0x12)
