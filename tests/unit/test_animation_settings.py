"""Exercise the settings exposed in each keyboard's Animations panel."""

import unittest

from logimagic_core import animations, layouts


class AnimationSettingsTest(unittest.TestCase):
    def test_effects_keep_changing_across_period_and_brightness_limits(self) -> None:
        for device in ("g512", "g515"):
            for effect in animations.EFFECTS:
                for period in (300, 2300, 46400, 60000):
                    for brightness in (1, 65, 100):
                        with self.subTest(device=device, effect=effect, period=period, brightness=brightness):
                            spec = animations.normalize({"effect": effect, "period": period, "brightness": brightness})
                            animation = animations.Animation(spec, layouts.layout(device), seed=1)
                            colors = {
                                tuple(animation.frame(period / 1000 * phase / 48).values()) for phase in range(96)
                            }
                            self.assertGreater(len(colors), 1)

    def test_wave_directions_generate_distinct_patterns(self) -> None:
        for device in ("g512", "g515"):
            patterns = {
                tuple(
                    animations.Animation(
                        animations.normalize({"effect": "wave", "direction": direction}), layouts.layout(device)
                    )
                    .frame(0.31)
                    .values()
                )
                for direction in animations.DIRECTIONS
            }
            self.assertEqual(len(patterns), len(animations.DIRECTIONS))
