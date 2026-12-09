# LogiMagic

LogiMagic is an independent Linux project for configuring Logitech mice and keyboards.

LogiMagic supports the G502 HERO, G512, and G515 LIGHTSPEED TKL. It talks
HID++ through Linux hidraw and provides a Qt desktop app, a local daemon,
and a CLI. See the [feature matrix](docs/CLONE_SPEC.md) for verification status.

## Quickstart

Use Linux and Python 3.10 or newer. Install in a virtual environment from
the checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[gui]'
logimagic gui
```

The source launcher remains available as `./logimagic`. See
[Linux setup](docs/SETUP.md) for udev, optional uinput, environment variables,
and development commands. The [architecture](docs/ARCHITECTURE.md) describes
the service and hardware boundary. Windows findings live under
[re/](re/README.md).

## Run the inventory scan

Install [Solaar](https://pwr-solaar.github.io/Solaar/) through your
distribution's package manager to use the optional inventory command.

Connect a Logitech device and run:

```sh
./logimagic scan
```

The command runs `solaar show` and returns JSON with device identity, receiver
association, HID++ capabilities, and advertised lighting effects when the
device exposes them. The scanner uses the output format verified with
Solaar 1.1.20. Device paths and addresses can change between connections.

For a hardware smoke check, use a G515 LS TKL paired with a LIGHTSPEED receiver
and a directly connected G502 SE Hero. Expect the G515 to appear with a receiver
and the G502 as a direct device. Compare the reported feature counts with the
[Solaar baseline](re/binary_analysis/solaar-baseline.md). The G515's Primary zone lists six effects
and reports `null` for its active effect.

## Lighting

LogiMagic talks HID++ directly through `hidraw`, without Solaar. It has been
tested on a G502 HERO, a G512 and a G515 LS TKL.

```sh
./logimagic lighting g512                      # zones, effects, current key colours
./logimagic color g502 ff0000 --zone logo      # fixed colour (primary, logo or all)
./logimagic color g502 cycle --period 8000     # hardware colour cycle
./logimagic color g502 breathing --rgb 0088ff --period 4000
./logimagic color g512 off
./logimagic keys g512 esc=ff0000 wasd=00ff00   # per-key; other keys keep their colour
./logimagic keys g515 fkeys=0000ff --base 202020
./logimagic color g515 onboard                 # give the G515's lights back to the keyboard
```

Key names are lowercase (`esc`, `a`, `f1`, `space`, `lctrl`, ...), a HID usage
like `0x29`, or a group: `wasd`, `fkeys`, `numbers`, `arrows`, `modifiers`.
Settings are not saved to the device's memory and reset when it loses power.

Smoke check: `./logimagic keys g512 esc=ff0000`, then `./logimagic lighting
g512` reports `"0x29": "ff0000"` and the other keys unchanged.

## Macros

LogiMagic plays macros through a virtual input device (`/dev/uinput`), the
same way G HUB plays them in host mode. It uses only the Python standard
library. Your desktop user needs write access to `/dev/uinput` and to the
mouse's `hidraw` node; on Omarchy both are granted to the logged-in user.

Macros live in `~/.config/logimagic/macros.json`. They follow G HUB's types:
`once` (No Repeat), `held` (Repeat While Holding), `toggle`, and `sequence`
(on press, while holding, on release). Steps are clicks, mouse buttons, keys,
typed text and delays. See `src/logimagic_core/macros.py` for the format.

```sh
./logimagic macro import settings.json     # G HUB settings JSON (from settings.db)
./logimagic macro list
./logimagic macro test "Rapid Fire" --hold-ms 1000   # dry run, prints events
```

Smoke check: importing a G HUB "Rapid Fire" macro (click, 25 ms, repeat while
held) and running `macro test "Rapid Fire" --hold-ms 1000` prints 40 button
downs.

Bind a macro to a G502 button (G3 to G11) and run it:

```sh
./logimagic bind G8 Kettle
./logimagic run --dry-run      # print what would be sent
./logimagic run                # play macros through the virtual device
./logimagic spy --seconds 40   # log raw button presses
```

`run` turns on the G502's host-mode button reporting, as G HUB does, and
restores it when it exits. Only one LogiMagic process can use the buttons
at a time.

## Window

Needs PySide6 (`pacman -S pyside6` on Arch and Omarchy).

```sh
./logimagic gui
```

The window follows G HUB's layout, with LogiMagic's own artwork and icons.
It connects to the LogiMagic service, or starts one for as long as it's
open.

- **Devices:** a card per device with a preview in its current colours.
  Use Grid or List to change the layout. Click a device or one of its
  quick buttons to open it.
- **Device page:** a left rail, a side panel and the device canvas.
  - **Sensitivity** (G502): up to 5 DPI levels, a default level, and DPI
    shift in amber. The slider is linear to 4000 DPI and compressed above,
    like G HUB's. Also the report rate.
  - **Assignments** (G502): select a button or callout in View 1 or View 2.
    Choose a shortcut in Commands, a key or chord in Keys, a saved macro in
    Macros, or a mouse, DPI, media, audio, or desktop action in System.
    Assign **G-Shift** in System on the **Default** layer, switch the editor
    to **G-Shift**, then choose the assignments used while that button is held.
    G1–G5 continue sending their native clicks. Additional assignments on
    those buttons run alongside the click, and G1–G2 accept System assignments.
  - **Assignments** (G512): select F1–F12 on the keyboard and choose a
    command, key chord, macro or Disable. The service applies Default-layer
    assignments from the active profile. Only one diverted key is tracked at
    a time because the captured release report does not identify the key.
  - **LIGHTSYNC:** Presets (Fixed, Cycle, Breathing, Off), Freestyle
    (paint or select per key), and Animations on the G512 and G515
    (Breathing, Color cycle, Color wave, Starlight). The G502 and G512
    run the Cycle and Breathing presets in hardware. The G515 uses its
    native Breathing preset and runs Cycle in the service. Software
    animation speed changes on the G515 keep the current playback phase.
    Animation frames pause on the G515's idle
    event. On the G512, they pause after 60 seconds without input when
    the service has read access to the keyboard's Linux input event node.
    On G512, Presets also offers the hardware Color Wave and Ripple defaults.
    In Presets, **Apply to all devices** shares the selected preset and its
    options with all connected devices and saves them in the active profile.
    Device Settings can enable or disable the firmware startup effect on
    the G512 and G515 while preserving the stored effect parameters.
    The G515 Ripple preset supports Stock, one custom color, and palettes
    of two or three colors. In a palette, each keypress starts a ripple in
    the next color. Multicolor mode uses the paired G515 keyboard report
    interface for local lighting triggers. Enable **Base color** for a
    steady color between ripples. A base color uses the software Ripple
    renderer, including when Stock or one custom ripple color is selected.
    On the G512, G515, or G502, choose **Animations → Audio Visualizer** and press
    **Start visualizer** to react to the default playback output. **Headroom**
    shows normal, strong, and near-full-scale signal levels. **Spectrum**
    colors the wave from bass at its origin through mids and highs. On the
    keyboards, the effect starts at the spacebar and reaches farther as the
    music gets louder. Use **Angle** to set the direction clockwise from up
    (0° up, 90° right). On the
    G502, bass lights Primary, treble lights Logo, and mids contribute to both.
    **Thermal** maps quiet-to-loud energy to a heat palette.
    Spectrum **Input sensitivity** sets the response to quiet or loud input
    (25–300%, with 100% as the default). **Brightness** controls LED output.
    Choose one to three effect colors, or one color in **Monochrome**.
    Enable **Base color** for one steady color in the background. When it is
    off, silent output leaves the LEDs dark. Selecting another effect stops
    monitoring for that device.
    The visualizer uses `pactl` and `parec` with PulseAudio or PipeWire's Pulse server.
  - **Game mode** (G512): click keys on the keyboard to disable them while
    the keyboard's Game Mode key is on. Red keys are yours, amber ones are
    the defaults (both Windows keys); **Restore default settings** goes back
    to those. The list is saved and sent again when the service starts. The
    keyboard can't report whether Game Mode is on; its key light shows it.
    On G515, Caps Lock and F12 can be added to the default blocked keys.
  - **Settings** (gear at the bottom): firmware, battery, report rate, FN
    inversion (G512), on-board memory mode and start-up behaviour (G502).
    On G502, the indicator follows regular host-mode DPI level changes.
    **DPI indicator always on** controls whether it stays lit between changes.
    On G515, read and set the keyboard's inactivity dim and off thresholds
    in seconds. An
    estimated battery runtime appears after readings at least 30 minutes
    apart show a drop of at least two percentage points. Reopen the
    device page to take a new reading.
- **Profiles** (and the selector at the top right): Desktop plus
  profiles tied to applications. Each holds its own lighting, assignments
  and DPI. With automatic switching on, LogiMagic follows the focused
  Hyprland window; a persistent profile overrides that. "Add games & apps"
  lists the open windows, or takes a window class (`re:<regex>` works).
- **Macros:** create, edit, duplicate or delete macros. Choose a playback
  type and add keystrokes, mouse clicks, text, delays or an application
  launch. **System and commands** adds editing and navigation shortcuts,
  media controls, volume, brightness, and desktop actions from the Linux
  assignment library. Recording captures keys and clicks inside the editor. Use a
  standard delay or keep the recorded timings. Use **Create macro** in
  G502 Assignments to open the editor from the device.
- **Macro Dev:** the test bench.
  - The **Test input** switch (see below).
  - **Mouse buttons:** start or stop the G502 assignments.
  - **Run a macro:** "Type into key pad", or "Click in 3 s" while you hover
    over the mouse pad.
  - The **keyboard pad** records every key it receives.
  - The **mouse pad** counts clicks per button and the clicks per second of
    the last burst.
  - **Live events** shows button presses, macro output, pad input, and
    lighting, DPI and keeper events.
- **Settings** (gear, top right):
  - **General:** start the service at login (a systemd user service), and
    run G502 assignments when it starts.
  - **MCP & agents:** everything needed to connect an agent: a switch for
    MCP access, the test-input switch, commands to copy for Claude Code and
    Codex, a JSON config for any MCP client, a **Test connection** button,
    the programs connected now, and every tool an agent can use.
  - **About.**

Esc goes back, as in G HUB.

Smoke check (G512 Game Mode): open the G512's Game mode section and click
Caps Lock. It turns red and the count goes up by one. Press the keyboard's
Game Mode key: Caps Lock does nothing until you press it again. Click Caps
Lock again to enable it.

Smoke check: switch on Test input, choose `lm rep`, set 1000 ms and press
"Click in 3 s" with the cursor over the mouse pad. The pad shows about 10
clicks/s.

## Linked desk visualizer

Run LogiMagic's GUI or `./logimagic service` first. The desk visualizer uses
one 48 kHz stereo playback stream for the G515, G512, and G502. Dual-Link
drives 191 keyboard keys and both G502 LEDs when all three devices are present.
In the app, open **LIGHTSYNC → Animations → Audio Visualizer** and click
**Link all devices**. Use the CLI to select the shared effect or switch modes:

```sh
./logimagic visualizer --mode dual-link --spatial desk-radial
./logimagic visualizer --mode dual-link --spatial stereo-split
./logimagic visualizer --mode dual-link --spatial continuous-sweep
./logimagic visualizer --mode individual --no-numpad-vu
./logimagic visualizer --status
./logimagic visualizer --stop
```

Desk Radial expands from the midpoint, and can display the master peak on the
G512 numpad. Stereo Split assigns playback channels using the boards' left-to-right
positions and maps the same channels to the mouse Primary and Logo LEDs.
In Desk Radial and Continuous Sweep, the mouse echoes colors from both sides
of the calibrated keyboard layout. Continuous Sweep maps logarithmic bands from 20 Hz to 20 kHz across
the desk. Individual renders separate G/H-centered canvases. You can set the
input gain with `--sensitivity 25..300` and the meter with `--numpad-vu` or
`--no-numpad-vu`. The defaults are `individual`, `desk-radial`, a meter enabled,
and 100% sensitivity.

Install the optional `.[calibration]` extra in the environment that starts
the LogiMagic service. Point a stationary camera at both keyboards from above
and keep every key visible while the LEDs run through the scan. Close any app
using that camera, then run:

```sh
./logimagic visualizer --calibrate --camera /dev/video0
```

Calibration saves key positions, RGB gains, and gamma lookup tables to
`$XDG_CONFIG_HOME/logimagic/calibration_map.json` (defaults to
`~/.config/logimagic/calibration_map.json`). Use `--profile PATH` to save or load
a different map. Without a map, the G515 is assumed to be left of the G512.
Mode, spatial layout, meter, and sensitivity are stored as `mode`, `spatial`,
`numpad_vu`, and `sensitivity` in `visualizer.json` in the same directory.
Stopping the visualizer restores saved lighting. Service shutdown darkens
boards the visualizer drove. The device report cadence can affect how long
a rendered 65 ms peak flash is visible.

## Lighting that stays on

The G515 doesn't keep software lighting on its own. When it goes idle it
reports so, and G HUB answers by re-sending the frame at half brightness;
on the next keypress it re-sends it at full brightness (see
[HID++ protocol notes](re/protocol_specs/hidpp-protocol-notes.md)). LogiMagic processes these events in order and
reselects per-key lighting before restoring the full frame on wake or
reconnect. Its events show as
"g515 reported idle" or "wake" followed by "re-applied".

The service also keeps the whole G515 frame, because the keyboard can't
report its colours. It re-applies every device's lighting, the G502 DPI and
the report rate when it starts.

## Service and MCP (for agents)

`logimagic service` runs in the background. It owns the devices, keeps
their lighting, runs the G502 assignments and plays macros. It accepts
commands on a socket only your user can open
(`$XDG_RUNTIME_DIR/logimagic.sock`) and keeps an event log.

`logimagic mcp` is an MCP server on stdio that forwards to the service, so
any MCP client on this computer can attach. It never listens on the
network. The **Settings → MCP & agents** page shows the exact commands for
this computer. For Claude Code:

```sh
claude mcp add logimagic -- /path/to/logimagic mcp
```

Tools: `status`, `device_info`, `get_lighting`, `set_color`, `set_effect`, `set_keys`,
`get_assignments`, `assign`, `set_dpi_levels`, `set_dpi`, `set_report_rate`,
`set_fn_inversion`, `get_game_mode`, `set_game_mode`, `list_macros`, `save_macro`, `delete_macro`, `run_macro`,
`type_text`, `send_click`, `get_events`, `start_bindings`, `stop_bindings`,
`get_settings`, `list_clients`, `get_profiles`, `switch_profile`,
`create_profile`, `delete_profile`, `set_profile_apps`, `set_profile_options` and
`list_windows`.

What you control:

- **MCP access:** off, every agent request fails. Agents can't change this
  setting.
- **Test input:** anything that types or clicks needs it switched on. Only
  you can do that, in the window or with `logimagic allow-input 600`. It
  turns off by itself after 10 minutes. Input goes to the focused window.

Settings live in `~/.config/logimagic/`: `macros.json`, `bindings.json`,
`lighting.json`, `settings.json` and `profiles.json`.

Smoke check: in **Settings → MCP & agents**, press **Test connection**. It
reports 22 tools and the connected devices. From a terminal, the `status`
tool lists the devices, and `run_macro` fails with "test input is off".

## License

[MIT](LICENSE).
