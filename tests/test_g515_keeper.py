import os
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, call, patch

from logimagic_core import hidpp, lighting, service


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

    def test_busy_animation_commit_retries_without_reuploading_ranges(self):
        device = Mock()
        device.feature_index.side_effect = {lighting.COLOR_LED_EFFECTS: None,
                                            lighting.RGB_EFFECTS: 9,
                                            lighting.PER_KEY_LIGHTING: None,
                                            lighting.PER_KEY_LIGHTING_V2: 10}.get
        light = lighting.Lighting(device)
        device.request.side_effect = [None, hidpp.HidppBusy("busy"), None]
        with patch.object(lighting.time, "sleep") as sleep:
            light.send_ranges_8081({4: bytes.fromhex("112233")})
        self.assertEqual(device.request.call_args_list,
                         [call(10, 5, bytes.fromhex("0101112233")), call(10, 7), call(10, 7)])
        sleep.assert_called_once_with(0.025)

    def test_error_reply_is_matched_to_the_request(self):
        device = hidpp.Device.__new__(hidpp.Device)
        device.index = 1
        device.sw_id = 7
        device._write = Mock()
        device.read = Mock(side_effect=[bytes.fromhex("11 01 ff 0a 7e 08"),
                                        bytes.fromhex("11 01 ff 0a 77 08")])
        with self.assertRaises(hidpp.HidppBusy):
            device.request(10, 7)
        self.assertEqual(device.read.call_count, 2)

    def test_device_info_reads_the_keyboard_timers_instead_of_saved_values(self):
        device = Mock()
        device.feature_index.side_effect = {lighting.COLOR_LED_EFFECTS: None,
                                            lighting.RGB_EFFECTS: 9,
                                            lighting.PER_KEY_LIGHTING: None,
                                            lighting.PER_KEY_LIGHTING_V2: 10}.get
        device.request.return_value = bytes.fromhex("00 00 00 00 3c 01 2c") + bytes(9)
        self.svc.settings["g515"]["inactivity"] = {"dim_after": 40, "off_after": 120}
        with patch.object(self.svc, "_open", return_value=nullcontext(device)), \
                patch.object(service.device_settings, "read_all", return_value={}):
            info = self.svc.device_info({"device": "g515"}, "gui")
        self.assertEqual(info["inactivity"], {"dim_after": 60, "off_after": 300})
        device.request.assert_called_once_with(9, 7, bytes(7))
