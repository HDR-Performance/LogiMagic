import os
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, call, patch

from logimagic_core import animations, hidpp, lighting, service


class G515KeeperTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": temporary.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.svc = service.Service()
        self.svc.lighting_state = {
            "g515": {
                "mode": "preset",
                "zones": {
                    "all": {"color": "113355"},
                    "primary": {"color": "2468ac"},
                },
            },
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
        with (
            patch.object(service.lighting, "Lighting", return_value=light),
            patch.object(self.svc.keeper_stop, "wait", return_value=False),
        ):
            self.svc._reapply_8081("g515", False, "wake", attempts=2)
        self.assertEqual(light._keys_8081.call_count, 2)
        light.repaint_8081.assert_not_called()

    def test_animation_wake_reselects_per_key_mode(self):
        animator = Mock()
        self.svc.animators["g515"] = animator
        self.svc._reapply_8081("g515", False, "wake")
        animator.resume.assert_called_once_with(select=True)

    def test_native_breathing_reselects_the_preset_after_wake(self):
        light = Mock()
        self.svc._open_light = Mock(return_value=nullcontext(Mock()))
        with patch.object(service.lighting, "Lighting", return_value=light):
            self.svc.set_color(
                {"device": "g515", "zone": "primary", "color": "breathing", "rgb": "00ffff", "period": 13100}, "test"
            )
            self.svc._reapply_8081("g515", True, "idle")
            self.svc._reapply_8081("g515", False, "wake")

        preset = call(bytes.fromhex("00ffff"), 13100, 100, "primary")
        self.assertEqual(light.g515_breathe.call_args_list, [preset, preset])
        light.repaint_8081.assert_not_called()
        light._keys_8081.assert_not_called()

    def test_native_breathing_reports_match_ghub(self):
        device = Mock()
        device.feature_index.side_effect = {
            lighting.COLOR_LED_EFFECTS: None,
            lighting.RGB_EFFECTS: 9,
            lighting.PER_KEY_LIGHTING: None,
            lighting.PER_KEY_LIGHTING_V2: 10,
        }.__getitem__
        light = lighting.Lighting(device)
        with patch.object(light, "zones", return_value=[(0, "primary", {lighting.EFFECT_BREATHING: 2})]):
            for period in (5000, 13100):
                light.g515_breathe(bytes.fromhex("00ffff"), period)
        self.assertEqual(
            device.request.call_args_list,
            [
                call(9, 5, bytes.fromhex("01 03 05")),
                call(9, 1, bytes.fromhex("00 02 00 ff ff 13 88 00 64 00 00 00 01")),
                call(9, 5, bytes.fromhex("01 03 05")),
                call(9, 1, bytes.fromhex("00 02 00 ff ff 33 2c 00 64 00 00 00 01")),
            ],
        )

    def test_ripple_uses_advertised_index_and_default_period(self):
        device = Mock()
        device.feature_index.side_effect = {
            lighting.RGB_EFFECTS: 9,
            lighting.PER_KEY_LIGHTING_V2: 10,
        }.get
        light = lighting.Lighting(device)
        with patch.object(light, "zones", return_value=[(0, "primary", {lighting.EFFECT_RIPPLE_S: 5})]):
            light.g515_ripple(bytes.fromhex("ff2020"))
        self.assertEqual(
            device.request.call_args_list,
            [
                call(9, 5, bytes.fromhex("01 03 05")),
                call(9, 1, bytes.fromhex("00 05 ff 20 20 ff 00 00 00 32 00 00 01")),
            ],
        )

    def test_ripple_wake_restores_the_preset_without_an_invalid_key_frame(self):
        light = Mock()
        self.svc._open_light = Mock(return_value=nullcontext(Mock()))
        with patch.object(service.lighting, "Lighting", return_value=light):
            self.svc.set_color({"device": "g515", "color": "ripple", "rgb": "ff2020"}, "gui")
            self.assertEqual(self.svc.desired_frame("g515"), {})
            self.svc._reapply_8081("g515", True, "idle")
            self.svc._reapply_8081("g515", False, "wake")
        self.assertEqual(light.g515_ripple.call_args_list, [call(bytes.fromhex("ff2020"), "all")] * 2)
        light.repaint_8081.assert_not_called()

    def test_speed_change_keeps_g515_transport_phase_and_pause_state(self):
        keys = [{"usage": 4, "x": 0, "y": 0, "w": 1, "h": 1}]
        original = animations.Animation(animations.normalize({"effect": "breathing"}), keys)
        sink = Mock()
        with patch.object(animations.time, "monotonic", return_value=100.0):
            animator = animations.Animator(original, sink, fps=12)
        animator.pause()
        self.svc.animators["g515"] = animator
        with (
            patch.object(animations.time, "monotonic", return_value=101.0),
            patch.object(self.svc, "_stop_animation") as stop,
            patch.object(self.svc, "_start_animation") as start,
        ):
            result = self.svc.set_effect({"device": "g515", "effect": "breathing", "period": 8000}, "restore")
        self.assertEqual(result["period"], 8000)
        self.assertIs(self.svc.animators["g515"], animator)
        self.assertAlmostEqual((101.0 - animator.t0) / animator.animation.period, 0.25)
        self.assertTrue(animator.paused)
        self.assertEqual(sink.mock_calls, [])
        stop.assert_not_called()
        start.assert_not_called()

    def test_gui_start_resumes_a_paused_g515_animation(self):
        keys = [{"usage": 4, "x": 0, "y": 0, "w": 1, "h": 1}]
        original = animations.Animation(animations.normalize({"effect": "breathing"}), keys)
        sink = Mock()
        animator = animations.Animator(original, sink, fps=12)
        animator.pause()
        self.svc.animators["g515"] = animator

        self.svc.set_effect({"device": "g515", "effect": "breathing", "period": 46400}, "gui")

        self.assertEqual(animator.animation.spec["period"], 46400)
        self.assertFalse(animator.paused)
        sink.reset.assert_called_once_with(True)

    def test_g512_updates_existing_animation_and_refreshes_idle_window(self):
        keys = [{"usage": 4, "x": 0, "y": 0, "w": 1, "h": 1}]
        original = animations.Animation(animations.normalize({"effect": "breathing"}), keys, extra=[250])
        activity = Mock()
        animator = animations.Animator(original, Mock(), fps=10, activity=activity)
        self.svc.animators["g512"] = animator
        with patch.object(self.svc, "_open_light") as reopen:
            self.svc.set_effect({"device": "g512", "effect": "wave", "direction": "up"}, "gui")
        self.assertIs(self.svc.animators["g512"], animator)
        self.assertEqual(animator.animation.extra, [250])
        self.assertEqual(animator.animation.spec["direction"], "up")
        self.assertEqual(self.svc.lighting_state["g512"]["lighting_tab"], "animations")
        activity.mark_active.assert_called_once_with()
        reopen.assert_not_called()

    def test_g515_cycle_records_the_tab_it_was_started_from(self):
        with patch.object(self.svc, "_start_animation"):
            self.svc.set_color({"device": "g515", "color": "cycle"}, "gui")
            self.assertEqual(self.svc.lighting_state["g515"]["lighting_tab"], "presets")
            self.svc.set_effect({"device": "g515", "effect": "cycle"}, "gui")
            self.assertEqual(self.svc.lighting_state["g515"]["lighting_tab"], "animations")

    def test_starlight_speed_change_preserves_active_stars(self):
        keys = [{"usage": 4, "x": 0, "y": 0, "w": 1, "h": 1}]
        original = animations.Animation(animations.normalize({"effect": "starlight", "period": 1000}), keys)
        updated = animations.Animation(animations.normalize({"effect": "starlight", "period": 2000}), keys)
        with patch.object(animations.time, "monotonic", return_value=100.0):
            animator = animations.Animator(original, Mock(), fps=12)
        original.stars[4] = 2.5
        original.last_t = 3.0
        with patch.object(animations.time, "monotonic", return_value=103.0):
            animator.update(updated)
        self.assertEqual(updated.stars, {4: 5.0})
        self.assertEqual(updated.last_t, 6.0)
        self.assertEqual(updated.frame(103.0 - animator.t0), original.frame(3.0))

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
        with (
            patch.object(hidpp, "find_hidpp_node", return_value=["mock"]),
            patch.object(hidpp, "Device", return_value=nullcontext(receiver)),
        ):
            self.svc._keeper()
        self.assertEqual(events, ["idle", "wake"])

    def test_keeper_skips_a_duplicate_only_after_success(self):
        receiver = Mock()
        idle = bytes.fromhex("11 01 09 10 00")
        wake = bytes.fromhex("11 01 09 10 01")
        receiver.notifications = [idle, idle, idle, wake, wake, idle]
        receiver.feature_index.return_value = 9

        def stop(_timeout):
            self.svc.keeper_stop.set()
            return None

        receiver.read.side_effect = stop
        repaint = Mock(side_effect=[False, True, True, True])
        with (
            patch.object(self.svc, "_reapply_8081", repaint),
            patch.object(service.time, "monotonic", return_value=100.0),
            patch.object(hidpp, "find_hidpp_node", return_value=["mock"]),
            patch.object(hidpp, "Device", return_value=nullcontext(receiver)),
        ):
            self.svc._keeper()
        self.assertEqual(
            repaint.call_args_list,
            [
                call("g515", True, "idle", attempts=1),
                call("g515", True, "idle", attempts=1),
                call("g515", False, "wake", attempts=2),
                call("g515", True, "idle", attempts=1),
            ],
        )

    def test_busy_animation_commit_retries_without_reuploading_ranges(self):
        device = Mock()
        device.feature_index.side_effect = {
            lighting.COLOR_LED_EFFECTS: None,
            lighting.RGB_EFFECTS: 9,
            lighting.PER_KEY_LIGHTING: None,
            lighting.PER_KEY_LIGHTING_V2: 10,
        }.get
        light = lighting.Lighting(device)
        device.request.side_effect = [None, hidpp.HidppBusy("busy"), None]
        with patch.object(lighting.time, "sleep") as sleep:
            light.send_ranges_8081({4: bytes.fromhex("112233")})
        self.assertEqual(
            device.request.call_args_list, [call(10, 5, bytes.fromhex("0101112233")), call(10, 7), call(10, 7)]
        )
        sleep.assert_called_once_with(0.025)

    def test_error_reply_is_matched_to_the_request(self):
        device = hidpp.Device.__new__(hidpp.Device)
        device.index = 1
        device.sw_id = 7
        device._write = Mock()
        device.read = Mock(side_effect=[bytes.fromhex("11 01 ff 0a 7e 08"), bytes.fromhex("11 01 ff 0a 77 08")])
        with self.assertRaises(hidpp.HidppBusy):
            device.request(10, 7)
        self.assertEqual(device.read.call_count, 2)

    def test_device_info_reads_the_keyboard_timers_instead_of_saved_values(self):
        device = Mock()
        device.feature_index.side_effect = {
            lighting.COLOR_LED_EFFECTS: None,
            lighting.RGB_EFFECTS: 9,
            lighting.PER_KEY_LIGHTING: None,
            lighting.PER_KEY_LIGHTING_V2: 10,
        }.get
        device.request.side_effect = [
            bytes.fromhex("00 00 01 01 ff 00 81 80 aa ff"),
            bytes.fromhex("00 00 00 00 3c 01 2c") + bytes(9),
        ]
        self.svc.settings["g515"]["inactivity"] = {"dim_after": 40, "off_after": 120}
        with (
            patch.object(self.svc, "_open", return_value=nullcontext(device)),
            patch.object(service.device_settings, "read_all", return_value={}),
        ):
            info = self.svc.device_info({"device": "g515"}, "gui")
        self.assertEqual(info["inactivity"], {"dim_after": 60, "off_after": 300})
        self.assertIs(info["startup_effect_enabled"], True)
        self.assertEqual(
            device.request.call_args_list,
            [
                call(9, 3, bytes.fromhex("00 00 01")),
                call(9, 7, bytes(7)),
            ],
        )

    def test_startup_effect_write_preserves_parameters_and_skips_unchanged_state(self):
        for feature, functions, read_prefix, write_prefix, parameters in (
            (lighting.COLOR_LED_EFFECTS, (4, 5), "00 01", "00 01", "ab cd"),
            (lighting.RGB_EFFECTS, (3, 3), "00 00 01", "01 00 01", "ff 00 81 80 aa ff"),
        ):
            with self.subTest(feature=feature):
                device = Mock()
                device.feature_index.side_effect = {feature: 9}.get
                read = bytes.fromhex(read_prefix)
                values = bytes.fromhex(parameters)
                enabled = read + b"\x01" + values
                disabled = read + b"\x02" + values
                device.request.side_effect = [enabled, enabled, b"", disabled]
                light = lighting.Lighting(device)
                self.assertIs(light.set_startup_effect(True), True)
                self.assertIs(light.set_startup_effect(False), False)
                self.assertEqual(
                    device.request.call_args_list,
                    [
                        call(9, functions[0], read),
                        call(9, functions[0], read),
                        call(9, functions[1], bytes.fromhex(write_prefix) + b"\x02" + values),
                        call(9, functions[0], read),
                    ],
                )
