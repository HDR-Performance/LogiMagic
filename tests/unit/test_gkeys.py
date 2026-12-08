"""G512 assignment protocol and dispatch checks with a simulated keyboard."""

import os
import tempfile
import unittest
from unittest import mock

from logimagic_core import gkeys, service


def report(usage, header="11 ff 0f 00 00 07"):
    return bytes.fromhex(header) + usage.to_bytes(2, "big") + bytes(12)


class DivertTest(unittest.TestCase):
    def test_captured_event_and_overlap(self):
        keys = gkeys.Reports(0xFF, 0x0F, (0x3A, 0x3B))
        self.assertEqual(list(keys.changes(report(0x3A))), [(0x3A, True)])
        self.assertEqual(list(keys.changes(report(0x3A))), [])
        self.assertEqual(list(keys.changes(report(0x3B, "11 ff 0f 08 00 07"))), [])
        self.assertEqual(list(keys.changes(report(0x3B, "11 ff 0f 00 00 08"))), [])
        self.assertEqual(list(keys.changes(report(0x3C))), [])
        self.assertEqual(list(keys.changes(report(0x3B))), [(0x3A, False), (0x3B, True)])
        self.assertEqual(list(keys.changes(report(0))), [(0x3B, False)])
        self.assertEqual(list(keys.changes(report(0))), [])

    def test_configuration_and_cleanup(self):
        keyboard = mock.Mock()
        keyboard.feature_index.return_value = 0x0F
        with tempfile.TemporaryDirectory() as directory:
            with gkeys.diverted(keyboard, 0xFF, (0x3A, 0x45), directory):
                pass
        self.assertEqual(
            keyboard.request.call_args_list,
            [
                mock.call(0x0F, 2),
                mock.call(0x0F, 1, bytes.fromhex("03 00 07 00 3a")),
                mock.call(0x0F, 1, bytes.fromhex("03 00 07 00 45")),
                mock.call(0x0F, 2),
            ],
        )

    def test_partial_configuration_clears_diverts(self):
        keyboard = mock.Mock()
        keyboard.feature_index.return_value = 0x0F
        keyboard.request.side_effect = [b"", b"", OSError("write failure"), b""]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(OSError, "write failure"):
                with gkeys.diverted(keyboard, 0xFF, (0x3A, 0x45), directory):
                    self.fail("partially configured")
        self.assertEqual(keyboard.request.call_args_list[-1], mock.call(0x0F, 2))


class G512AssignmentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=self.tmp.name, XDG_CONFIG_HOME=self.tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.svc = service.Service()

    def test_api_separates_mouse_and_keyboard(self):
        self.svc.assign({"button": "G8", "command": "copy"}, "test")
        self.svc.assign({"device": "g512", "button": "F12", "keys": [29, 20]}, "test")
        assignments = self.svc.get_assignments({}, "test")
        self.assertEqual(assignments["buttons"]["G8"]["command"], "copy")
        self.assertEqual(assignments["g512"]["F12"]["keys"], [29, 20])
        self.assertTrue(self.svc.g512_reload.is_set())
        for params in ({"button": "G8"}, {"button": "F12", "layer": "gshift"}, {"button": "F1", "system": "dpi_up"}):
            with self.assertRaises(ValueError):
                self.svc.assign(
                    {"device": "g512", "command": "copy", **params}
                    if "system" not in params
                    else {"device": "g512", **params},
                    "test",
                )
        self.svc.assign({"device": "g512", "button": "F12", "default": True}, "test")
        self.assertEqual(self.svc._bindings("g512"), {})
        self.assertEqual(self.svc._bindings()["G8"], {"command": "copy"})

    def test_worker_dispatches_and_cleans_up_on_disconnect(self):
        keyboard = mock.MagicMock()
        keyboard.__enter__.return_value = keyboard
        keyboard.feature_index.return_value = 0x0F
        keyboard.notifications = []
        keyboard.read.side_effect = [report(0x3A), report(0), report(0x3A), b""]
        with (
            mock.patch.object(service.hidpp, "Device", return_value=keyboard),
            mock.patch.object(service, "VirtualInput") as output,
        ):
            with self.assertRaisesRegex(OSError, "stopped reporting"):
                self.svc._run_g512_bindings("mock", 0xFF, {0x3A: {"command": "copy"}})
        self.assertEqual(
            output.return_value.emit.call_args_list,
            [mock.call(29, 1), mock.call(46, 1), mock.call(46, 0), mock.call(29, 0)] * 2,
        )
        self.assertEqual(keyboard.request.call_args_list[-1], mock.call(0x0F, 2))
        self.assertFalse(self.svc.g512_running)
