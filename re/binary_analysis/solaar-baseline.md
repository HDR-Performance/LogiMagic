# Solaar baseline for LogiMagic

Observed on December 8, 2026 with Solaar 1.1.20. This is the stock Arch
package 1.1.20-2, and `pacman -Qkk solaar` reports no altered files. The
hardware is a G515 LS TKL on a LIGHTSPEED receiver and a G502 SE HERO
connected by USB. Serial numbers and unit IDs are omitted.

Solaar is GPL-2.0-or-later and LogiMagic is MIT. Use Solaar for protocol
facts and as a running reference. Do not copy its code. LogiMagic's
`./logimagic scan` calls `solaar show` as a separate process, which is fine.

## Reproduce

```sh
solaar show > show-full.txt                    # complete inventory, read-only
solaar profiles "G502" > g502-profiles.yaml    # onboard memory dump, read-only
```

The full output is 268 lines. The earlier REA capture stopped at its output
limit and missed the per-feature values recorded below. `solaar show` also
prints logging errors after the inventory. During interpreter shutdown,
`Device.__del__` calls `rgb_power.cleanup` (`rgb_power.py:333`), which builds
settings after gettext has been torn down. The inventory is unaffected.

## Devices

### LIGHTSPEED receiver `046d:c547`

Firmware 04.02.B0009, bootloader 02.09. One of two pairing slots is in use.

### G515 LS TKL (WPID `40B4`, HID++ 4.2, 8 ms)

Firmware: MPK 25.02.B0013, bootloader BL2 19.02.B0013. Battery 99%, discharging.

| Feature | ID | Ver | Observed value | Solaar implementation |
| --- | --- | --- | --- | --- |
| Unified battery | `1004` | 5 | 99% | `hidpp20.py:1902`, `notifications.py:273` |
| RGB effects | `8071` | 4 | 1 zone (Primary): Disabled `00`, Static `01`, Breathe `0a`, Cycle `15`, Wave `16`, Ripple `17` | `RGBControl` `settings_templates.py:3300`, `RGBEffectSetting` :3746, `rgb_power.py` |
| RGB idle effect / timeout | `8071` | 4 | Effect 128 at 50% intensity, idle 1 min | `RGBIdleEffect` :3441, `RGBIdleTimeout` :3400 |
| RGB sleep timeout | `8071` | 4 | 5 min | `RGBSleepTimeout` :3547 |
| Startup / shutdown animation | `8071` | 4 | Effect 1, colors `ff0081` → `80aaff` | `_RgbBootEffectSetting` :3643 |
| Per-key lighting v2 | `8081` | 0 | Write-only. There is no readback of the per-key buffer. | `PerKeyLighting` :3845 |
| Brightness control | `8040` | 0 | 100 | `BrightnessControl` :3136 |
| Profile management | `8101` | 0 | — | Used only to hand off LED control (:3334, `rgb_power.py:337`). No setting. |
| Full key customization | `1B05` | 1 | — | **Not implemented** |
| Logi modifiers | `8051` | 0 | — | **Not implemented** |
| Keyboard disable controls | `4523` | 1 | — | **Not implemented**. `DisableKeyboardKeys` :1208 targets the older `4521`. |
| Keyboard layout 2 | `4540` | 1 | — | Read only for layout detection (`hidpp20.py:2148`) |
| Control list | `1B10` | 0 | — | Not implemented |
| DFU | `00D0` | 3 | — | Not implemented (firmware updates out of scope) |
| Also present | `0000 0001 0003 0005 0007 0011 0020 1D4B 1802 1805 1E00 1602` | | | Infrastructure. 12 hidden or internal features (`18xx`, `1Exx`) are not documented. |

### G502 SE HERO (`046d:c08b`, HID++ 4.2, 1 ms)

Firmware: U1 27.03.B0010, BOT 81.00.B0002 (`aae6`). The device database lists
`046d_aae6` as a second mode of the same model. No battery.

| Feature | ID | Ver | Observed value | Solaar implementation |
| --- | --- | --- | --- | --- |
| Color LED effects | `8070` | 3 | 2 zones (Primary, Logo): Disabled `00`, Static `01`, Breathe `0a`, Cycle `03` | `LEDControl` :3208, `LEDZoneSetting` :3232 |
| Adjustable DPI | `2201` | 1 | 1200 | `AdjustableDpi` :1061 |
| Report rate | `8060` | 0 | 1 ms | `ReportRate` :592 |
| Onboard profiles | `8100` | 0 | Device mode Host, onboard profiles disabled | `OnboardProfiles` :547, format in `hidpp20.py:1532` |
| Mouse button spy | `8110` | 0 | — | **Not implemented** (G HUB likely uses it for button capture in host mode) |
| LED control | `1300` | 0 | — | Not implemented |
| Config device props | `1806` | 5 | — | Not implemented |
| DFU control signed | `00C2` | 0 | — | Not implemented |

## G502 onboard memory

Format from `hidpp20.py:1532-1720`. Facts only, not code.

`0x8100` function 0 returns memory type, profile format and macro format.
It also returns profile count, OOB count, button count, sector count,
sector size and a shift flag. G-shift buttons exist when `shift & 3 == 2`.
Function 5 (`0x50`) reads 16-byte chunks at `(sector, offset)`. The profile
directory is sector 0. When that sector is blank, the ROM copy at page `0x01`
is used. Each directory entry is `sector u16 BE, enabled u8, 0x00`, ending
with `ff ff`.

Profile sector layout (little-endian):

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 1 | report rate (ms) |
| 1 / 2 | 1 / 1 | default DPI index / shift DPI index |
| 3 | 5 × u16 | DPI table (0 = unused) |
| 13 | 3 | RGB (legacy color) |
| 16 / 17 | 1 / 1 | power mode / angle snap |
| 18 | u16 | write count |
| 28 / 30 | u16 / u16 | ps / po timeouts |
| 32 | 16 × 4 | button bindings |
| 96 | 16 × 4 | G-shift bindings |
| 160 | 48 | name, UTF-16LE |
| 208 | 4 × 11 | lighting effects (zone settings) |
| end − 2 | u16 | CRC-16 |

A button binding's behavior is one of `8` (send) or `9` (function). With
send, the type selects mouse button, modifier and key, or consumer key. With
function, the values are 0 none, 1/2 tilt left/right, 3/4 next/previous DPI,
5 cycle DPI, 6 default DPI, 7 DPI shift, 8/9/10 profile next/previous/cycle,
11 G-shift, 12 battery, 13 profile select, 14 mode switch, 15 host button,
and 16/17 scroll down/up. Macros are not handled by Solaar.

Observed on this mouse: 5 profiles, 11 buttons, 11 G-shift buttons. All five
are the factory ROM copy (sector 1, write count `0xffff`, name
`PROFILE_NAME_DEFAULT`), so user onboard memory has not been written. The
defaults are:

- DPI 1200 / 2400 / 3200 / 6400, default index 0, report rate 1 ms.
- Buttons 1-5 send mouse buttons 1, 2, 3, 4 and 5.
- Buttons 6-11 are functions: DPI shift, previous DPI, none, cycle profile,
  tilt right and tilt left.
- Both zones run Cycle (`03`) with an 8000 ms period at 100% intensity.

## What G HUB offers that Solaar does not

Compare with [the G HUB notes](ghub-reverse-engineering.md).

- **Assignments:** G HUB has Default and G-Shift layers with keys, commands,
  macros and system actions. Solaar edits onboard bindings only through raw
  YAML and does not handle macros or the keyboard's `1B05` key customization.
- **Sensitivity:** G HUB offers up to 5 DPI levels with a shift DPI,
  presets, and per-profile or persistent mode. Solaar exposes a single DPI
  value in host mode.
- **Lighting:** G HUB has per-zone effects with color and speed, per-key
  painting, and lighting sync across devices. Solaar has zone effects and
  write-only per-key paint.
- **Profiles:** G HUB switches profiles automatically per application.
  Solaar has no per-application profiles. Its rules engine can act on key
  presses but cannot see the active process on Wayland outside GNOME.

## LogiMagic next steps

1. Extend `scan` with the per-feature values above. Keep it read-only.
2. Read G502 onboard memory directly (`0x8100` function 0 and `0x50` reads)
   and check it against the factory values above.
3. Writes come only after reads are verified. Start with DPI and report rate
   in host mode (`2201`, `8060`), which can be undone without touching
   onboard memory.
4. Get the `1B05`, `8051`, `4523` and `8110` formats from G HUB's agent once
   a decompiler is available, or from captured G HUB traffic.

Bolt, Unifying, Bluetooth, offline devices and denied permissions remain untested.
