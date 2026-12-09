# LogiMagic ↔ G HUB behaviour matrix

The goal is functional parity with G HUB for the G502 HERO, G512 and G515
LS TKL. It covers behaviour, not look: LogiMagic uses its own layout
artwork, names and colours.

Status per item:

- **PASS:** built and checked against the device. The check is listed.
- **PARTIAL:** some of the behaviour works. The gap is listed.
- **TODO:** not built. The evidence needed is listed.

Evidence key:

- **DB:** G HUB device database, `core/data/devices/devices_0002.json`.
  The G502 is `g502_hero`. The G512 reports USB ID `046d_c33c`, filed under
  the G513 model.
- **UI:** G HUB screens observed in `ghub-reverse-engineering.md`.
- **CAP:** USB captures decoded in [HID++ protocol notes](../re/protocol_specs/hidpp-protocol-notes.md).
- **CFG:** the user's `settings.db` JSON.

## G502 HERO

| # | Behaviour | Evidence | Status |
| --- | --- | --- | --- |
| M1 | Lighting zones Primary and Logo: Off, Fixed, Cycle, Breathing | DB `lightingSupport.zones`; CAP 8070 | PASS: software control of Off, Fixed, Cycle and Breathing; sampled live zone colors for Breathing through 8070 fn12 |
| M2 | DPI lighting (LED shows the DPI level on change) | DB `dpiLighting`; CAP 1300 | PARTIAL: Always On toggle, readback and host sensitivity level updates match the captured requests. DPI Shift indication and a live LogiMagic check remain open |
| M3 | Sensitivity: up to 5 DPI levels, default level, DPI Shift value | UI; feature 2201 | PASS: 2201 read and set on the mouse; levels saved and restored; G7/G9/G6 step and shift |
| M4 | Report rate 125/250/500/1000 Hz | CAP 8060 fn2 | PASS: list and current rate read; set from Sensitivity |
| M5 | Assignments for G1–G11 on base layer | DB `inputSupport`; CAP 8110 | PASS: Assignments page with callouts (View 1 and 2); runs at service start |
| M6 | G-Shift layer (`LAYER_G`) | DB `supportedLayers` | PARTIAL: held layer with separate assignments, tested with simulated button events. Native G1–G5 clicks still reach the OS |
| M7 | Assignment kinds: commands, keys, actions, macros, system (mouse clicks, DPI up/down/cycle/shift, media, audio, OS) | UI library tabs; CFG `KEYSTROKE` cards | PARTIAL: Commands, Keys, Macros and System (mouse, DPI, media, audio, OS) implemented and checked with simulated events. App integrations and native-click suppression remain open |
| M8 | Onboard memory mode on/off | DB `onboardProfiles`; CAP 8100 fn1 | PASS: switch in device settings; on-board (1) and host (2) set and read back on the device through the service, which restarts the button bindings on return to host mode |
| M9 | Macros: No Repeat, Repeat While Holding, Toggle, Sequence (press/hold/release), standard or recorded delays | CFG; UI | PASS: engine replays G HUB timings (`macro test`) |
| M10 | Macro editor (name → type → record keys, text, delay, system, launch) | UI | PARTIAL: editor and library support the four playback types, key and mouse recording, text, delays, mouse clicks, app launches, editing and deletion. System and commands adds editing, navigation, media, audio, display and desktop shortcuts; selection, save and dry-run playback exercised. Third-party actions and device-specific System steps remain open |

## G512 (046d:c33c)

| # | Behaviour | Evidence | Status |
| --- | --- | --- | --- |
| K1 | Per-key Freestyle with brush/select, colour picker, quick groups, colours on device | UI; CAP 8080 | PASS: editor writes and reads back all 111 keys |
| K2 | Zone effects: Off, Fixed, Cycle, Color Wave, Breathing, Ripple | DB zone `supportedEffects`; CAP 8070 | PARTIAL: Off, Fixed, Cycle and Breathing work. Color Wave and Ripple defaults use the captured G HUB requests; custom effect parameters remain open |
| K3 | Per-key Fixed persists on the device | DB `persistence.perKeyFixed` | PARTIAL: the service re-applies on start |
| K4 | FN key inversion | DB `fnInversion`; UI settings | PASS: 40A2 set on and off through the service and read back on the device |
| K5 | F1–F12 as G1–G12 assignments, base and G-Shift layers | DB `reportHidControls`, `inputSupport`; CAP 1BC0 | PARTIAL: Default-layer commands, key chords, macros and Disable. Press and release capture replay and offscreen checks passed. Live playback, overlapping keys and G-Shift remain open |
| K6 | Game Mode: disabled-key set | UI; CAP 4522 | PASS: Game Mode section, keys clicked on the keyboard, legend, Restore default settings (Windows keys); list written with 4522 fn3 + fn1, saved and re-sent at start; MCP tools. The keyboard can't report or switch Game Mode on/off, so that stays on its key |
| K7 | On-board lighting effect when G HUB isn't running | UI settings; CAP 8070 | PARTIAL: startup effect can be toggled in Settings. Write and readback verified on hardware. Selecting a stored effect and observing startup playback remain open |
| K8 | Animations tab (software effects) | UI | PARTIAL: Breathing, Cycle, Wave and Starlight with an animated preview, persistence and 8080 frames. Idle uses readable Linux input events. Offscreen and simulated-device checks passed |

## G515 LS TKL (LIGHTSPEED)

| # | Behaviour | Evidence | Status |
| --- | --- | --- | --- |
| T1 | Per-key Freestyle | UI; CAP 8081 | PASS: writes ranges, including modifiers at 0x68–0x6F |
| T2 | Presets: Fixed, Off, Breathing, Cycle and Ripple | UI; 8071 effect inventory and G HUB capture | PARTIAL: Fixed and Off paint keys. Breathing and single-color Ripple use native G515 effects. Cycle and multicolor Ripple run in the service. Preset changes during idle remain open |
| T2b | Lighting kept through idle, wake and reconnect | CAP 8071 event 1, receiver 0x41 | PARTIAL: idle seen live. Ordered idle/wake handling, per-key takeover and retry after a busy response verified with simulated hardware. Deep-idle wake still needs a live check |
| T3 | KEYCONTROL remaps: Base, FN and G-Shift layers, modifiers and event types, up to 5 extra actions | UI; CAP 1B05 tables | TODO: captured F12 → A and F11 → macro samples. General row encoding and macro references still need validation |
| T4 | Game Mode | UI; CAP 4523 | PARTIAL: add Caps Lock and F12 to the default bitmap and restore defaults. Request checked against capture. Full control-to-key mapping and live LogiMagic checks remain open |
| T5 | Battery level and estimated hours | UI | PARTIAL: 1004 level and discharge-based hours in the canvas and settings; estimate checked with simulated readings |
| T6 | Inactivity lighting: dim after, off after | UI; CAP 8071 fn7 | PARTIAL: settings show the keyboard's current thresholds. Read and write layouts verified against G HUB traffic; hardware timing remains to be checked |
| T7 | Startup effect, PC-state lighting | UI; CAP 8071 | PARTIAL: startup effect can be toggled in Settings. Write and readback verified on hardware. Visual startup playback and the separate PC-state lighting control remain open |

## Application

| # | Behaviour | Evidence | Status |
| --- | --- | --- | --- |
| A1 | Profiles: Desktop default plus per-game/app profiles | UI profile selector; CFG | PASS: create, switch, delete, apps; lighting, assignments and DPI per profile; switch tested with a config copy |
| A2 | Auto-switch profile on the active application | UI | PASS: Hyprland activewindow events and a persistent profile; focused class read live |
| A3 | LIGHTSYNC across devices (one effect on all) | DB `syncable` | PARTIAL: apply Fixed, Off, Cycle or Breathing with shared options. Routing and failure reporting checked with simulated devices. Animation phase sync remains open |
| A4 | Import G HUB macros | CFG | PASS: `macro import` |
| A5 | Agent test bench (LogiMagic-only) | — | PASS: Macro Dev tab and MCP |
| A6 | Window layout: top bar, device cards, rail + panel + canvas, Esc goes back, General Settings | UI | PASS: rendered offscreen and on screen; rechecked offscreen with the integrated Game Mode, effects, macros, assignments and G515 settings |
| A7 | MCP settings inside LogiMagic (LogiMagic-only) | — | PASS: access switch, commands to copy, connection test, client list, tool list |
| A8 | Device firmware shown | UI settings; feature 0003 | PASS: all three devices |
| A9 | Home grid/list toggle | UI | PASS: both layouts rendered offscreen at 1024 × 768; opening a device and returning with Esc checked |

## LogiMagic extensions

The optional Audio Visualizer reads the Linux playback monitor and drives the
G512 and G515 key LEDs and the G502 Primary and Logo zones. Headroom, Spectrum,
Thermal, and Monochrome support a selectable base color. G515 Ripple also supports
a base color through its software renderer. Keyboard audio effects radiate from
the spacebar along a user-selected angle.

The desk visualizer adds linked radial, stereo split, and continuous sweep
effects for the 191 ANSI positions on the G515 and G512, plus independent
per-board rendering. Linked effects also drive the Primary and Logo zones on
the G502 from the same audio stream. Optional camera calibration maps physical key positions
and corrects LED output per board.
