import os
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

from logimagic_core import hidpp, service


class G515KeeperTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": temporary.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.svc = service.Service()
        self.svc.lighting_state = {
            "g515": {"mode": "preset", "zones": {
                "all": {"color": "113355"}, "primary": {"color": "2468ac"},
            }},
        }

    def test_idle_and_wake_restore_the_effective_primary_preset(self):
        light = Mock()
        self.svc._open_light = Mock(return_value=nullcontext(Mock()))
        with patch.object(service.lighting, "Lighting", return_value=light):
            self.svc._reapply_8081("g515", True, "idle")
            self.svc._reapply_8081("g515", False, "wake")

        dimmed = light.repaint_8081.call_args.args[0]
        active = light._keys_8081.call_args.args[0]
        self.assertTrue(dimmed)
        self.assertEqual(set(dimmed.values()), {bytes.fromhex("2468ac")})
        light.repaint_8081.assert_called_once_with(active, idle=True)
        light._keys_8081.assert_called_once_with(active, None)

    def test_wake_retries_a_transient_failure_and_reselects_per_key_mode(self):
        light = Mock()
        light._keys_8081.side_effect = [hidpp.HidppError("busy"), None]
        self.svc._open_light = Mock(return_value=nullcontext(Mock()))
        with patch.object(service.lighting, "Lighting", return_value=light), \
                patch.object(self.svc.keeper_stop, "wait", return_value=False):
            self.svc._reapply_8081("g515", False, "wake", attempts=2)
        self.assertEqual(light._keys_8081.call_count, 2)
        light.repaint_8081.assert_not_called()

    def test_animation_wake_reselects_per_key_mode(self):
        animator = Mock()
        self.svc.animators["g515"] = animator
        self.svc._reapply_8081("g515", False, "wake")
        animator.resume.assert_called_once_with(select=True)

    def test_keeper_processes_queued_idle_before_wake(self):
        receiver = Mock()
        receiver.notifications = [bytes.fromhex("11 01 09 10 00")]
        receiver.feature_index.return_value = 9
        events = []

        def read(_timeout):
            self.assertEqual(events, ["idle"])
            self.svc.keeper_stop.set()
            return bytes.fromhex("11 01 09 10 01")

        receiver.read.side_effect = read
        self.svc._reapply_8081 = lambda _name, _idle, event, **_extra: events.append(event)
        with patch.object(hidpp, "find_hidpp_node", return_value=["mock"]), \
                patch.object(hidpp, "Device", return_value=nullcontext(receiver)):
            self.svc._keeper()
        self.assertEqual(events, ["idle", "wake"])
