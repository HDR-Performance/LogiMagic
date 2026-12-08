# HID++ protocol notes from G HUB captures

Decoded from USB captures of G HUB 2026.8 talking to the G502 HERO and the
G515 LS TKL. QEMU's `usb-host` `pcap=` option recorded the traffic while each
device was passed through to the Windows VM on December 8, 2026. The captures
and their timestamp markers are in `~/Work/targets/ghub/captures/` and are not
committed. The decoder was a scratch script that pulls HID++ reports (IDs
`0x10` and `0x11`) out of usbmon-format pcap.

Message layout:

```
report_id  device_index  feature_index  (function << 4 | software_id)  params...
```

`device_index` is `0xff` for a directly connected device and the pairing slot
(`0x01`) behind a receiver. G HUB uses software ID `0xA`. Before every request
it sends a root ping (feature 0, function 1) carrying a random byte.

Feature indexes are per device. Read them from feature 0x0001 at runtime.

## G502 HERO (direct USB)

| Index | Feature |
| --- | --- |
| `02` | COLOR_LED_EFFECTS `8070` |
| `05` | LED_CONTROL `1300` |
| `0A` | ADJUSTABLE_DPI `2201` |
| `0B` | REPORT_RATE `8060` |
| `0C` | ONBOARD_PROFILES `8100` |
| `0D` | MOUSE_BUTTON_SPY `8110` |

### DPI indicator lighting (`1300`)

The G502 HERO uses three LEDs to show five DPI levels, as diagrammed in
the [Logitech setup guide](https://www.logitech.com/assets/65517/5/g502-hero.pdf#page=10).
In the existing G HUB capture, function 0 reports two logical LED groups.
Function 1 reports `00 02 03 00 03 07` for group 0 (DPI) and
`01 03 03 00 03 00` for group 1 (profile). Both have three physical LEDs.
After selecting host mode, G HUB sends function 5 to group 0 with mode
`0002`. The captured parameters begin with `00 00` or `00 01`.
For DPI lighting Always On, function 7 writes `00 02` when checked and
`00 04` when unchecked. Function 6 with `00` reads back the same flag
in byte 1. G HUB re-applies the current indicator with function 5 on
both toggles. After changing the host DPI through `2201` function 3,
G HUB writes `00 00 02 00 [one-based level] 00 00 00 00` with `1300`
function 5. The capture shows 1200, 1600 and 2000 DPI lighting levels
`01`, `02` and `03` in a three-level profile. DPI Shift was not exercised.

### Report rate (`8060`)

- Function 2 sets the rate: `[ms]`. `01` = 1000 Hz, `02` = 500 Hz.
- Function 0 returns a bitmask of supported rates (`8b`).

### Zone effects (`8070` function 3)

Payload: `[zone][effect][params × 8][persist]`.

| Effect | Bytes after zone | Example |
| --- | --- | --- |
| Static `01` | `01 R G B 02 …` | `00 01 f8 2f 25 02` = Primary red |
| Cycle `03` | `03 00 00 00 00 00 [period u16 BE] [brightness %]` | `1f 40 64` = 8000 ms, 100% |
| Breathing `0a` | `[R G B][period u16 BE][00][brightness %]` | `00 88 ff 0f a0 00 64` = blue, 4000 ms, 100% |

Resolve each requested effect ID to its device-specific index using function 2.
Function 12 `[zone]` returns the displayed RGB at bytes 1–3, which varies
through the breathing cycle. The breathing payload was checked on the G502
zones and G512.

Zone `00` is Primary and `01` is Logo. With Cycle, the device sends an
unsolicited `8070` function 0 report roughly one third of a period after
setting the effect and once per period thereafter. G HUB sometimes
answers with function 13 `[zone][correction i16 BE]`.
The next report arrives approximately one period minus the correction
in milliseconds. In the G502 capture, a correction of `+2579` ms on an
8000 ms cycle produced a 5424 ms interval. A correction of `-3938` ms
produced an 11935 ms interval. One 5000 ms sample corrected by `+1792` ms
arrived after 3327 ms instead of 3208 ms, consistent with a firmware
limit near one third of the period. The correction bounds and event
timing on the G512 still need verification.

### Host-mode takeover

This is the sequence G HUB sends when it switches on-board memory mode off:

1. `8100` function 1 `[02]`: host mode. `[01]` returns to on-board mode.
2. `8110` function 1: start the button spy.
3. `8110` function 4 `[01 02 03 04 05]`: set the spy mapping.
   - Function 0 reports 11 buttons.
   - Function 3 reads the current mapping.
4. `1300` function 3 `[01]`: software LED control. `[00]` hands it back to
   the device.
5. Re-apply report rate, DPI and both zone effects.

Switching to on-board mode reverses steps 1 to 4. G HUB then reads the
profile directory and the active profile with `8100` function 5, about
160 reads, and **does not write flash**. Writing happens only when a profile
is assigned to a slot.

**Open:** the `8110` event format when a button is pressed in host mode. It
is not documented publicly. It needs a capture of physical presses of G4 to
G11.

## G515 LS TKL (LIGHTSPEED receiver, slot 1)

| Index | Feature |
| --- | --- |
| `09` | RGB_EFFECTS `8071` |
| `0A` | PER_KEY_LIGHTING_V2 `8081` |
| `0B` | CONTROL_LIST `1B10` |
| `0C` | DISABLE_CONTROLS `4523` |
| `0F` | PROFILE_MANAGEMENT `8101` |
| `10` | FULL_KEY_CUSTOMIZATION `1B05` |

### Per-key lighting (`8081`)

- Function 5 sets ranges: up to three `[first_key][last_key][R][G][B]` per
  message. Unused ranges are zero.
- Function 2 stages five consecutive zones in one 16-byte payload
  `[first_key][RGB0][RGB1][RGB2][RGB3][RGB4]`. Color order follows ascending
  zone ID. This layout was checked on the G515 receiver with leftward
  Color Wave. Use function 5 for shorter runs and shared colors. See the
  [8081 wire-format reference](https://openlogi.org/hidpp/features/x8081-per-key-lighting).
- Function 7 commits the frame.
- Key ID = USB HID keyboard usage − 3. `0x01` is A (usage `0x04`) and `0x26`
  is Escape (usage `0x29`).

Examples:

```
0a 5a 26 26 00 ff ff ...   Escape → cyan
0a 5a 01 2e b7 de 16 30 4f b7 de 16 68 6f b7 de 16   three ranges → b7de16
0a 7a                      commit
```

`8071` (RGB_EFFECTS):

- Function 0 `[zone][index]` returns an effect ID at bytes 2–3, and
  `[zone][ff]` returns the zone's effect count at byte 4. Zone 0 has Off,
  Fixed, Breathing (`0a`) and `15`–`17`. Zone `ff` index 1 is effect `13`,
  per-key mode.
- Function 5 is the software-control switch. `[00 00 00]` reads it, and
  `[01 03 05]` takes control; effect writes fail with error 5 until then.
  `[01 00 00]` hands the lights back to the keyboard's own effect, and the
  read then returns `00 00 00` as before.
- Function 1 sets an effect: `[zone][index][params × 10][00 00 01]`.
  Example: `00 01 R G B 02 …` sets Fixed. Before painting keys, G HUB
  selects zone `ff` index 1 with zero params.
- G HUB sends the G515 Breathing preset to zone 0, index 2 (effect
  `0a`). Its function 1 payload is
  `[00 02][R G B][period u16 BE][00][brightness %][00 00 00 01]`
  before zero padding. Cyan at 100% used
  `00 02 00 ff ff 13 88 00 64 00 00 00 01` at 5000 ms and
  `00 02 00 ff ff 33 2c 00 64 00 00 00 01` at 13100 ms.
- The G515 advertises Ripple S (`17`) and reports a 50 ms default. Its
  ten effect parameter bytes are `[R G B][saturation][startup][00][period
  u16 BE][00 00]`. LogiMagic uses full saturation and the default startup
  behavior. The function 1 request ends with `01` for volatile playback.
  The G515 receiver acknowledged a red Ripple request and the camera
  showed the selected color. A key-triggered wave still needs an
  observed press.
  See the [8071 effect parameter reference](https://github.com/mevdschee/logirgb/blob/main/research/8071-rgb-effects.md#effect-parameters-spec).
- Function 7 `[01 00 00 00 3c 01 2c]` sets the inactivity timers: dim after
  60 s, off after 300 s. This matches the device settings page.
- Function 7 with seven zero bytes reads the current timers. One G515
  session returned `00 00 00 00 3c 01 2c` before G HUB wrote 60/270 s.
  Reply bytes 3–4 and 5–6 hold the dim and off thresholds in seconds,
  each as a big-endian u16.

### Keeping the lighting: idle, wake and reconnect

The keyboard doesn't keep software lighting by itself. It reports activity
with an unsolicited `8071` event (function 1, software ID 0):
`11 01 09 10 [state]`, where `00` means it went idle and `01` means it is
active again. G HUB answers every event (capture `g515-session1`, t = 63,
121 and 204 s):

| Event | G HUB sends |
| --- | --- |
| `10 00` idle | `8071` fn5 `[01 03 03]`, then the whole frame at half brightness (`b7de16` becomes `5b6f0b`), then `8081` fn7 |
| `10 01` active | `8071` fn5 `[01 03 05]`, then the whole frame at full brightness, then `8081` fn7 |

Neither reply selects zone `ff` again. When LogiMagic did, the commit
failed with error 8 (busy) while the keyboard was idle. So G HUB does the
dimming itself; the keyboard only reports the state.

When the keyboard reconnects, the receiver sends a HID++ 1.0 `0x41`
notification for slot 1 (bit 6 of the first parameter clear = link up).
LogiMagic then repeats the full sequence, including the zone `ff` select.
LogiMagic also selects zone `ff` on an active wake event to recover if
the keyboard reverted to its own effect while idle. The idle path still
repaints without selecting the zone.

The `8081` frame can't be read back, so the software must keep the whole
frame. Sending only the changed keys loses the rest.

### Device information

- `0003` function 1 `[entity]` returns `[type][3-letter name][major BCD][minor BCD][build u16]`.
  Entity 2 (type 0, application) is `MPK 25.02 build 0013`, which matches
  `g515_ls_tkl_v25_02_13.dfu`.
- `1004` (UNIFIED_BATTERY) function 1 returns `[percent][level][charging]`:
  `61 08 00` is 97%, full (`08`), not charging.

### Key customization (`1B05`, stored through `8101`)

Remaps are stored as files on the keyboard, not set key by key:

1. `8101` function 2 `[00][len u16 BE]` opens a write of `len` bytes.
2. `8101` function 3 sends the data, in chunks of up to 16 bytes.
3. `8101` function 9 commits:
   `[feature u16 = 1b05][table][02][00 00][len u8][CRC-32 BE]`.
   The CRC is standard CRC-32 (zlib) over the data.
4. `1B05` function 1 returns the enable state, and function 3 returns `01 01`.

G HUB writes tables `01`, `02` and `03`, probably the Base, FN and G-Shift
layers. An empty table is `00 00` (CRC `41d912ff`). With F12 disabled, table 1
was the 13 bytes `00 01 | 06 01 00 80 00 00 00 80 00 00 00` (CRC `2dc49871`):
the count is 1, and the 11-byte entry layout is not decoded yet.

With F12 remapped to A (standard event, no modifiers), G HUB wrote
`00 01 | 06 01 00 80 00 00 00 80 02 00 04`. The final byte is A's
keyboard usage. Adding an existing test macro to F11 appended
`15 01 01 00 00 80 00 80 00 00 00` and raised the entry count to 2.
The macro reference and the routing fields need more varied captures.

### Game Mode (`4523`)

Function 0 writes a 16-byte bitmap. A control's index comes from `1B10`:
function 0 returns the total count and function 1 `[offset]` reads up to
eight control IDs as big-endian u16s. In the bitmap, control index `i`
uses bit `i % 8` of byte `i // 8`.

The default bitmap sets indices 76, 88, 98 and 113 (IDs `004f`, `018c`,
`0159` and `018a`). Adding Caps Lock sets index 40 (ID `010d`) and adding
F12 sets index 6 (ID `0150`). G HUB restored the baseline bitmap when
returning to the default preset.

## G502 settings (`046d:c08b`)

Read and written by `logimagic_core/device_settings.py`, verified on the mouse:

| Feature | Index | Request | Answer |
| --- | --- | --- | --- |
| `2201` ADJUSTABLE_DPI | `0A` | fn1 `[sensor]` DPI list | `0064 e032 6400`: 100 to 25600 in steps of 50 (`e000\|step`) |
| | | fn2 `[sensor]` | `00 04b0 03e8`: current 1200, default 1000 |
| | | fn3 `[sensor][dpi u16]` | sets the DPI |
| `8060` REPORT_RATE | `0B` | fn0 | `8b`: bit *n* is an interval of *n*+1 ms, so 1, 2, 4 and 8 ms |
| | | fn1 / fn2 `[ms]` | reads / sets the interval |
| `8100` ONBOARD_PROFILES | `0C` | fn2 | `02`: host mode |
| `0003` FIRMWARE | `03` | fn1 `[0]` | `U1 27.03 build 0010` |

In host mode the mouse doesn't act on G6 to G11. The `8110` spy reports
them, and LogiMagic performs the G HUB defaults: G6 DPI shift (held), G7
DPI down, G9 DPI up, G10 and G11 horizontal scroll.

## G512 RGB (wired USB, `046d:c33c`)

Also: `40A2` (FN inversion) at index `11`; function 0 returns
`[enabled][default]` and function 1 `[enabled]` sets it. `8060` at index `08`
has the same rates as the G502. Firmware: `U1 19.01 build 0014`.

Firmware 119.1.14. Captured on December 8, 2026. It uses older or different
features than the G515:

| Index | Feature |
| --- | --- |
| `03` | DISABLE_KEYS_BY_USAGE `4522` (Game Mode) |
| `08` | REPORT_RATE `8060` |
| `0C` | PER_KEY_LIGHTING `8080` (v1) |
| `0D` | COLOR_LED_EFFECTS `8070` |
| `0F` | REPORT_HID_USAGE `1BC0` |
| `11` | FN_INVERSION `40A2` |
| `12` | REPROG_CONTROLS_V4 `1B04` |

### Keyboard startup effect

The G512 reads capability `0001` via `8070` function 4 with payload
`00 01`. The G515 reads it via `8071` function 3 with payload
`00 00 01`. Both replies echo the request before the state byte.
Both live queries returned `01` (enabled). State `02` means disabled.
The G512 writes via `8070` function 5 with `[00 01][state][two existing
parameter bytes]`. The G515 writes via `8071` function 3 with
`[01 00 01][state][six existing color bytes]`. Both writes were verified
by toggling the flag, reading it back and restoring the original state.
G HUB routes G515 PC-state lighting through a separate setting.

### Fixed colour (`8070` function 3)

The G512 uses the same format as the G502:
`00 01 00 dc ff 02` sets zone 0 to static `#00DCFF`. G HUB then calls `1BC0`
function 2.

### Color Wave and Ripple defaults (`8070` function 3)

Effect inventory (function 2) maps Color Wave ID `04` to index `04`
and Ripple ID `0b` to index `06`. G HUB sent and the G512 acknowledged
these zone-0 requests when selecting each preset:

| Preset | Payload before report padding |
| --- | --- |
| Color Wave | `00 04 00 00 00 00 00 00 88 01 64 13` |
| Ripple | `00 06 5e 5e 5e 00 00 14 00 00 00 00` |

Capture changes to individual controls before assigning meanings to the
preset parameter bytes.

### Per-key lighting (`8080`)

- Function 1 `[page u16]` returns the key count for that page:
  - page `0001` has `0x68` (104) keys;
  - page `0040` has 3 extra lights.
- Function 2 `[page][offset u16]` reads back that page's **current
  colours**: 14 entries of `[key][R G B]` per 64-byte reply.
- Function 3 sets colours: `[page u16][count u16]` followed by `count`
  entries of `[key][R G B]`.
  - On page `0001`, `key` is the **HID usage itself**, so Esc is `0x29`.
    This differs from the G515's usage − 3 numbering.
  - Example: `00 01 00 01 29 00 ff ff` sets Esc to cyan.
- The Windows agent's SetAllKeysToColor implementation writes function 4
  with a five-byte payload `[page u16 BE][R G B]`. The payload construction
  is at `0x141fb2f18` through `0x141fb2fa4` in build `2026.8.1032159`.
  Live G512 testing confirmed uniform fills and a fill followed by sparse
  function 3 overrides, with the result shown after a function 5 commit.
- Function 5 commits the frame. A commit replaces the whole frame, so keys
  that weren't written turn black; LogiMagic writes the full frame each time.
  Key `0x88` reads back a colour but ignores writes.
- G HUB sends whole frames in 64-byte HID++ reports (ID `0x12`). The
  capture decoder doesn't parse those yet.

### Key assignments (`1BC0`)

The G512 stores no remaps. G HUB assigns a command to a key by asking the
keyboard to report that key to the software:

- Function 1 `[03][usage page u16 = 0007][usage u16]` diverts the key.
  Example: `03 00 07 00 45` diverts F12, which G HUB then turns into
  Ctrl+C.
- Function 2 clears all diverts. G HUB sends it before every change and on
  Use Default.

A Linux implementation can take the same approach: divert the key, read the
HID++ events, and send the assigned action through uinput.

Three physical taps of diverted F1 produced unsolicited function 0,
software ID 0 reports. The payload is `[page u16 BE][usage u16 BE]`:
`00 07 00 3a` on press and `00 07 00 00` on release. The release retains
the keyboard page and clears the usage. Overlapping diverted presses
still need a capture to establish how their releases are reported.

### Game Mode (`4522`)

Feature version 0. The keyboard's Game Mode key turns Game Mode on and off;
while it is on, the keys in a disabled-key list do nothing. Keys are HID
keyboard usages, as in `8080`.

| Function | Request | Answer (G512, probed December 8, 2026) |
| --- | --- | --- |
| 0 | none | `ff`: the most keys the list holds (255). The same before and after changes. |
| 1 | `[usage...]` | empty. Disables those keys. `39` is Caps Lock, `e3`/`e7` the Windows keys. |
| 2 | `[usage...]` | empty. Enables those keys again. With no parameters it also answers empty. |
| 3 | none | empty. Clears the list. |
| 4 and up | | error `07` (invalid function) |

- Nothing reads the list back, and function 0 doesn't change with it.
- No function reads or sets the on/off state, and no notification arrived
  while the list changed. Whether the Game Mode key sends one is not checked:
  it needs a person to press it.
- A long report carries up to 16 usages; LogiMagic sends longer lists in
  several function 1 requests (checked with 20 usages).
- G HUB's default list is both Windows keys.

LogiMagic keeps the list in `settings.json` and writes it whole (function 3,
then function 1) when it changes and when the service starts.

## Captures to take next

- G502: physical presses of G4 to G11 in host mode, for the `8110` events.
- G515: a remap to a different key and a macro assignment, to decode `1B05`
  entries. Also a Game Mode key set (`4523`).
- G512: the divert event format when a diverted key is pressed, and FN
  inversion (`40A2`).

## HID++ request framing

The outgoing header is four unsigned bytes in wire order. Byte 0 is the
report ID, byte 1 is the device or receiver slot, byte 2 is the feature
index, and byte 3 is the function in the high nibble and host software
ID in the low nibble. The request payload follows the header and the
report is zero-padded to its fixed size.

| Report ID | Total bytes | Payload bytes |
| --- | --- | --- |
| `10` | 7 | up to 3 |
| `11` | 20 | up to 16 |
| `12` | 64 | up to 60 |

The smallest eligible report is selected by payload length and the
interface's support for short reports. LogiMagic can force a long
report where the feature requires it. The packet fixture uses synthetic
software and feature IDs with the captured G515 5000 ms Breathing
payload.

### G515 Ripple palette input

The paired G515 (`046d:40b4`) exposes keyboard input report `01` on
a separate hidraw node. Its descriptor places eight modifier bits
(usages `e0` through `e7`) immediately after the report ID, followed by
112 bits for usages `04` through `73`. Both fields use least-significant
bit first within each byte. Compare consecutive reports to detect new
presses. Multicolor Ripple uses these transitions as local triggers
and sends per-key color frames with `8081`. The firmware Ripple preset
continues to accept a single RGB value.

### Dual-keyboard visualizer transport

The desk visualizer uses the device-discovered feature indices. On the tested
G512, full writes stage fourteen `[usage][R][G][B]` tuples per 64-byte
`0x12` report where possible. The short commit begins `11 ff 0c 5a` when
`8080` resolves to index `0c` and the desk worker uses software ID `0a`.
Some frames use the verified fill command followed by sparse overrides.

The G515 uses `8071` for setup and `8081` for streaming. The desk worker
prefers USB-C product `046d:c355` (direct slot `ff`) and falls back to a
paired G515 on the LIGHTSPEED receiver. The wired identity comes from the
installer inventory, and feature probing precedes writes. The target pacing
is 60 FPS over USB-C, 12 FPS through the receiver, and 10 FPS for G512.
Measured wired throughput remains open.
