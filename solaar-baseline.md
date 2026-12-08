# Solaar baseline for LogiMagic

## Observed on Linux

REA ran `/usr/bin/solaar show` with Solaar 1.1.20 (Arch package 1.1.20-2). The process exited with status 0. The capture hit its output limit, so the table records observations from the visible output.

| Device | Connection | Observed capabilities |
| --- | --- | --- |
| G515 LS TKL keyboard | LIGHTSPEED receiver (USB ID `046d:C547`) | HID++ 4.2, 34 features reported, 8 ms report interval, unified battery and RGB effects |
| G502 SE Hero Gaming Mouse | Direct device in the CLI output | HID++ 4.2, 19 features reported, 1 ms report interval |

The receiver reported one paired device out of two supported slots. Device and receiver serial numbers are omitted from this baseline.

REA evidence ID: `ev_815c2ecd6e1f102d73004f2587f4960205d3689d98d8cff01a20907c4fbf6da4`.

## How discovery works in Solaar

The installed Python code supplies the following context for the runtime capture.

- `logitech_receiver/base.py` enumerates matching HID interfaces. `solaar/cli/__init__.py` opens them as receivers or direct devices.
- `solaar/cli/show.py` traverses paired receiver slots, pings devices and enumerates features on responding devices.
- `logitech_receiver/settings_templates.py` maps HID++ features to candidate settings. A protocol feature and an available setting are separate data points. In particular, a feature can expose several controls or require an additional probe.

## First milestone

Build a read-only inventory command. Show model, device type, connection, reachability and reported protocol. Represent a receiver and its paired device as related records. Keep feature IDs and versions available for diagnostics and expose settings only where there is a verified mapping. Report permission errors and nonresponding devices explicitly.

Use the two devices above for an initial comparison with `solaar show`. Confirm that the keyboard appears under its receiver and that the mouse has its own entry. Compare model names, protocol versions and feature counts on the same hardware and firmware. Record which settings map to the features observed before adding any setting writes.

Bolt, Unifying, Bluetooth, offline devices and denied permissions remain untested.

## Feature trace for G515 RGB effects

The earlier REA capture observed HID++ feature `0x8071` at version 4 and one reported zone, Primary. The zone advertised six effects: Disabled, Static, Breathe, Cycle, Wave and Ripple. Solaar displayed `LED Control: False` and `LEDs Primary: None`. That output gives no confirmed active effect.

The installed Solaar 1.1.20 Python sources show this path:

| Step | Source | Behavior |
| --- | --- | --- |
| Discover compatible settings | `solaar/cli/show.py:228`, `logitech_receiver/settings_templates.py:4614` | The CLI calls `check_feature_settings`. The template check requires the feature to be present, meet the template's minimum version and be visible before building settings. |
| Discover zones and effects | `logitech_receiver/device.py:390`, `logitech_receiver/hidpp20.py:1393` | `Device.led_effects` supplies the lighting information. `RGBEffectsInfo` reads the zone count and creates a `LEDZoneInfo` for each zone. |
| Build the per-zone setting | `logitech_receiver/settings_templates.py:3267,3742` | `RGBEffectSetting.build` calls `LEDZoneSetting.setup` with no read function. The resulting setting uses the effects advertised by that zone. The UI choices are the subset Solaar recognizes. |
| Display capabilities and values | `solaar/cli/show.py:377,398` | The CLI lists the advertised effects, including unrecognized IDs, and displays associated settings. Its generic list of effect parameters can include fields, such as ramp and waveform, that the RGB setting template omits. |

REA inspected the installed CPython 3.14 cache artifacts without executing them. The tool inventories bytecode metadata. The call path above comes from reading the installed Python source.

- CLI cache evidence: `ev_81eee36b6c7cf17778f7a713c99641dfc13fdfc4c7dfdd14593369acfef2c53f`
- HID++ cache evidence: `ev_53e450ec372ecc1f038bbe24e25a335dfc4fddad71318779e05a60b768bb3872`

For LogiMagic's read-only baseline, show the feature ID and version, zone and advertised effects. Keep the active zone effect unknown unless firmware readback is verified. On the same keyboard and firmware, compare the inventory against Primary and the six effects above. No lighting changes were tested.
