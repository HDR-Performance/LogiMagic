# G HUB reverse-engineering notes

Static findings from Logitech G HUB 2026.8.1032159 as installed in the
My Book 2 Windows VM. They were gathered with REA and direct inspection of the
copied files. Nothing was launched. Use them as reference for LogiMagic's
design. Do not copy Logitech code, assets or device data into this repository.

## How the files were obtained

The VM has no shared folder. Its disk was read on the host without root and
without writing to it:

1. `qemu-storage-daemon` exports `~/.local/share/my-book-2-vm/windows.qcow2`
   read-only, with locking off, as a FUSE file.
2. C: is GPT partition 3, starting at sector 647168.
3. A Python script using `dissect.ntfs` copies directories and skips 8.3
   alias entries.

The copies are kept outside this repository in `~/Work/targets/ghub/`:

| Folder | Source in the VM |
| --- | --- |
| `program-files/` | `C:\Program Files\LGHUB` (locales skipped) |
| `programdata/` | `C:\ProgramData\LGHUB` (cache and builds skipped) |
| `user-local/` | `%LOCALAPPDATA%\LGHUB` (includes `settings.db`) |
| `app-asar/` | Extracted `program-files/resources/app.asar` |

## Architecture

| Component | Role |
| --- | --- |
| `lghub_agent.exe` | Native x86-64 service (101 MB). It owns the devices, loads the device database and decrypts encrypted shards with OpenSSL AES-GCM. LogiMagic replaces this component. |
| `lghub.exe` + `resources/app.asar` | Electron host and packaged UI. The main process opens the agent IPC connection and the renderer implements workflows for device settings, lighting, assignments and profiles. |
| `lghub_updater.exe`, `lghub_software_manager.exe` | Depot download and update. |
| `programdata/depots/894860/*` | Content depots: device database, per-device assets, firmware (DFU) and applets. |

## UI-to-agent IPC

Confirmed in `app-asar/main.js` (minified; the client class contains
`getAgentConfig`, `writeMessagePacket` and `processPayload`).

- Transport: Windows named pipe `\\.\pipe\e0c10619-60c9-5414-a4e8-5d9e19d4dedc`.
  On other platforms it is a Unix socket at `/tmp/e0c10619-60c9-5414-a4e8-5d9e19d4dedc`.
  The auxiliary GL connection uses `acdfb0c3-9176-504d-8116-544eabf9e165`.
  The PE product name of `lghub_gl.exe` identifies it as Logi Game Launcher.
- Frame, with all integers u32 little-endian:
  `total_len (= proto_len + msg_len + 8) | proto_len | proto ("json" or "protobuf") | msg_len | msg`.
- Message: `{msgId, verb, path, origin, result: {code, what}, payload}`.
  In protobuf, fields 1 to 6 are in that order.
  The verb enum is `INVALID=0, GET=1, SET=2, BROADCAST=3, REMOVE=4, SUBSCRIBE=5, UNSUBSCRIBE=6`.
  The agent sends `OPTIONS /` when ready and `REMOVE /` before shutdown.
  Setting `DISABLE_PROTOBUF=true` makes the UI send JSON.
- Paths include `/devices/list`, `/devices/state/changed`, `/devices/model/info`,
  `/devices/resources`, `/lighting/effect/info`, `/lighting/effect/presets`,
  `/profiles/update`, `/profiles/auto_switching`, `/input/gshift`,
  `/macros/validate` and `/updates/*`.

LogiMagic can use this model for its own daemon and GUI split. An agent that
speaks the same frames would also allow a captured G HUB session to be replayed
against LogiMagic for comparison.

## GUI

Sources: `app-asar/` (React bundle `app.min.js`, `app.min.css`,
`index.html`), `main.js`, the string table
`depots/894860/core/data/strings/common/en-US.yaml` (6,005 lines), and a
screenshot of the running app in the VM.

- **Stack:** React with Redux Toolkit and redux-saga, Sass, and three.js for
  3D device views. There is no URL router; screens are driven by Redux state.
  `app.min.js` ships without a source map. `dpi-tester.min.js.map` contains
  first-party source for the DPI tester.
- **Window:** frameless with a custom title bar, black background, default
  and minimum size 1024 × 768 (`main.js`, `BrowserWindow`). The plugin
  marketplace window is limited to 1186 × 840.
- **Top bar:** logo, then Devices · Games (Beta) · Community · Profiles on the
  left. On the right are the active profile selector ("Desktop: Default"),
  General Settings (gear) and account. The strings are under `NEW_NAVIGATION_*`.
- **Empty state:** "Connect Your Logitech Gear" when no device is present.
- **Device card states** (`HOME_DEVICE_*`): Connecting, Setting up, Loading
  resources, Initializing, Initializing profile, Inactive, Disabled,
  Firmware update available, Updating firmware, Driver blocked, Recover device.
- **Device page panels:**
  - *Sensitivity* (`ADVANCED_DPI_*`): curated and custom presets, search,
    rename, duplicate, reset and share. A per-profile lock switches between
    per-profile and persistent sensitivity, and a button saves the setting to
    onboard memory. Sensor calibration (`SENSOR_TUNING_*`) copies
    sensitivity from a source mouse to a destination mouse.
  - *Assignments* (`DEVICE_ASSIGNMENTS_*`): Default and G-Shift toggle;
    Commands, Keys, Macros and System tabs; Use default and Disable. Macro
    playback options are toggle, momentary, one shot, loop on hold and
    continuous loop.
  - *LIGHTSYNC* (`DEVICE_LIGHTING_*`): power on/off, overall brightness and
    per-zone effects. On mice the zones are Primary and Logo. Also active
    dimming, interactivity lighting, and the choice between onboard and
    G HUB-only effects.
  - *Macro editor* (`MACRO_EDITOR_*`): no repeat, repeat while holding or
    toggle. Steps can be recorded keystrokes, text and emoji, actions, launch
    application, system commands and delays.
  - *Device settings* (`DEVICE_SETTINGS_*`): battery, startup and shutdown
    effect, and others that depend on the device.
- **Design tokens** (`app.min.css`, `[data-theme=GHUB]`, `--dls-*`):

  | Token | Value |
  | --- | --- |
  | background | `#000` |
  | surface | `#212225` |
  | outline | white at 10% (high: 30%) |
  | on-surface text | white at 100% / 90% / 60% / 30% |
  | primary | `#1196ff` |
  | secondary | `#9e5dff` |
  | error | `#f54155` |

- **Fonts:** Brown Pro Bold and Regular, and Brown Logitech Pan. These are
  licensed fonts. Use an open look-alike.
- **Component library:** an internal "DLS" (`dls-button`, `dls-select`,
  `dls-slider`, `dls-switch`, `dls-tabs`, `dls-dialog`, `dls-chip`, and so on).
  LogiMagic needs equivalents.

### Observed live with the G502 (December 8, 2026)

The G502 was passed through to the VM for about 10 minutes. G HUB was only
browsed; no settings were applied. The screenshots are in
`~/Work/targets/ghub/screenshots/` and are not committed because they contain
Logitech artwork.

- **Home:** a promo banner and one card per device. In the grid view a card
  shows the name, active profile icon, render and two quick buttons: lighting
  and on-board memory mode. A grid/list toggle sits at the top right; the
  list view uses wide rows.
- **Device page:**
  - The header has a back arrow, the device name, the profile selector and
    account.
  - A left icon rail holds Sensitivity, Assignments and LIGHTSYNC, with
    device settings at the bottom.
  - A 310 px panel slides out next to the rail, and the canvas on the right
    shows the device render with labelled callouts.
  - Each panel title has a lock icon. Closed means the setting is
    per-profile; open means persistent.
  - **Esc navigates back.** It does not only close a dropdown.
- **Assignments:**
  - Five tabs: Commands (grouped shortcuts such as Editing → Ctrl+V Paste),
    Keys, Actions (integrations such as OBS and Discord), Macros (Create new
    macro; list shows macro name and its G-button) and System (Launch
    application; a Mouse group showing each function and its G-number).
  - Every tab has a search box, and items are assigned by dragging them onto
    a callout.
  - The canvas has View 1 (top) and View 2 (side). A Default/G-Shift switch
    turns red for G-Shift, where unassigned callouts are greyed out.
  - DPI functions are labelled in amber.
  - G502 button map: G1 Primary, G2 Secondary, G3 Middle, G4 Back,
    G5 Forward, G6 DPI Shift, G7 DPI Down, G8 (user macro), G9 DPI Up,
    G10 Scroll Right, G11 Scroll Left. Onboard ROM button index *i* is
    G(*i*+1); see [the Solaar baseline](solaar-baseline.md).
- **Sensitivity (DPI):**
  - Up to 5 levels shown as numbers with the current one underlined, plus
    one DPI-shift level (amber diamond). This profile has 1200, 1600 and
    2000, with a shift of 2500. The onboard ROM holds 1200, 2400, 3200 and
    6400.
  - The slider is non-linear: ticks at 100, 1000, 2000, 3000 and 4000, then
    compressed up to 14800 and 25600.
  - Click the slider to add a level, drag a level off to delete it, and click
    a number to type a value.
  - Report rate is a radio row: 1000, 500, 250 or 125.
  - Also "Assign these to your mouse" and "Restore default settings".
- **LIGHTSYNC:**
  - Windows Dynamic Lighting toggle and Primary/Logo zone tabs.
  - Effect dropdown: Off, Fixed, Cycle, Breathing, Screen Sampler and Audio
    Visualizer. The last two are software-driven.
  - Effect rate in ms and effect brightness in %.
  - "Sync lighting zones" and "Sync lighting options".
- **Device settings** (full page):
  - Firmware version, shown as "127.3.10" where Solaar shows
    `U1 27.03.B0010`, and its update status.
  - DPI lighting (always on) and device startup effect checkboxes.
  - On-board memory mode toggle with slots 1-5 and "Restore all profile
    slots to default".
- **Profiles tab:**
  - Sidebar filter (All, Active, Disabled, with counts).
  - Profile switching options: enable automatic switching and a persistent
    profile selector.
  - App cards (Desktop plus detected games) and "Add games & apps".
- **Profile selector:** a dropdown of `App: Profile` entries plus
  Manage profiles.
- **General Settings:**
  - Sidebar: General, Updates, Share Feedback, Beta Features, Analytics,
    About.
  - Toggle rows with a title and subtitle: launch on login, automatically
    disable lighting, game lighting control, system notifications and
    recommendations.
  - Persistent profile, language, reset guides, and the device pairing tool.

### Observed live with the G515 (December 8, 2026)

- **Home card:** name ("G515 LIGHTSPEED TKL"), battery with an icon, keyboard
  render, and three quick buttons: key assignments, lighting and on-board
  memory.
- **Device rail:** LIGHTSYNC, Assignments (KEYCONTROL) and Game Mode, with
  device settings at the bottom. Battery level and approximate hours are shown
  at the top right of the canvas.
- **LIGHTSYNC:**
  - A Windows Dynamic Lighting toggle. While it is on, the panel is locked
    and reads "To configure LIGHTSYNC, disable Windows Settings above".
  - Tabs: Presets, Freestyle and Animations.
  - Freestyle has a selection mode (select or paint brush), the current
    colour, and "Colors on device" groups listing each colour with its key
    count (for example "105 keys" and "1 key").
  - Quick groups: WASD, Numbers, F-keys, Modifier, Arrow keys, Keys only.
  - The colour picker adds an eyedropper.
- **KEYCONTROL:**
  - The first visit shows a six-slide introduction: remap keys, assign
    multiple commands (up to five extra per key), modifiers and event types,
    enable/disable custom assignments, and layers. Each slide has Skip, Back
    and Next.
  - The main screen has layer tabs Base, FN and G-Shift; curated and custom
    presets; and a toolbar with rename, reset, share, duplicate and delete.
    The canvas marks the toggle key, and an Enabled/Disabled switch shows its
    shortcut (FN+F1).
  - Clicking a key gives Remap, Use Default, Remap to G-Shift and Disable.
    Editing a curated preset silently creates "New Mapping Preset N".
  - The Remap dialog reads `[Modifier: None/Alt/Ctrl/Shift] + [Event:
    Standard/Press/Hold/Release] [key] = [Assignment]`, with a reset button
    and "+ Additional remapping".
- **Game Mode:** presets of disabled keys, with a legend for keys disabled by
  you, keys disabled by default, and keys that can't be modified.
- **Device settings:**
  - Battery, with a power breakdown (system, report rate and lighting in mW)
    and estimated hours.
  - Firmware for the keyboard and the receiver.
  - PC-state LIGHTSYNC and startup effect.
  - Inactivity lighting: effect, brightness, start after, all lights off
    after.
  - On-board memory mode with storage used, slot, defragment and restore.
  - Effect on device, and the custom-assignments shortcut.

### Observed live with the G512 (December 8, 2026)

- **Home card:** a single lighting button, with no on-board memory button.
- **Device rail:** LIGHTSYNC, Assignments and Game Mode.
- **LIGHTSYNC:** the same Windows Settings lock as the G515. Presets use
  Fixed with a colour picker; Freestyle has the select/brush modes and quick
  groups.
- **Assignments:** a command library with tabs Commands, Keys, Actions,
  Macros and System, plus search and "Show command lighting". Commands are
  dragged onto callouts for F1–F12, which act as G-keys. F12 is labelled G12
  in the library. Clicking a callout offers Use Default and Disable. A
  Default/G-Shift switch sits under the keyboard.
- **Game Mode:** click keys to disable them, with the same legend as the
  G515 and Restore Default Settings.
- **Settings:** firmware version, On-board lighting (enable and choose an
  effect) and FN key inversion.

## Macro model

Read from the user's `settings.db` (`data` table, a JSON blob) after building
four test macros in G HUB's editor on December 8, 2026.

### Editor workflow

1. **Name:** a full-screen "Name this macro" prompt.
2. **Type:** No Repeat, Repeat While Holding, Toggle or Sequence. The type
   can be changed later from icons under the name.
3. **Steps:** "Start now" or "+" opens the step menu:
   - Record Keystrokes records keys and mouse clicks as down/up pairs.
   - Text & Emojis: a text box with an emoji picker.
   - Action: integrations (Overwolf, Streamlabs Desktop, Discord, OBS).
   - Launch Application: a saved list of launchers, with "Create new".
   - System: Mouse, Device, Audio, Editing, OS, Lighting, Media and G HUB
     commands. The Mouse list has Primary, Secondary and Middle Click,
     Back, Scroll Left/Right and DPI Up/Down.
   - Delay.
4. **Options:**
   - "Use standard delays", 50 ms by default and editable. Adding a delay
     step switches to recorded delays, where each recorded gap becomes an
     editable millisecond field.
   - "Show key down/key up" changes only the display.
   - Macro colour.
5. **Save / Reset.** Saved macros appear in Assignments → Macros. Drag one
   onto a key or button to assign it.

Sequence macros have three sections: On Press, While Holding and On
Release.

### Stored format

Each macro is a "card" with `attribute: "MACRO_PLAYBACK"`, a `name`, and
`macro.type: "SEQUENCE"`. Other types are not macros you build:
`KEYSTROKE` cards are built-in shortcuts, and `ACTION` cards are
integrations. `macro.sequence` contains:

| Field | Meaning |
| --- | --- |
| `simpleSequence`, `heldSequence`, `toggleSequence` | Steps for No Repeat, Repeat While Holding and Toggle |
| `pressSequence`, `heldSequence`, `releaseSequence` | Sequence type: on press, while holding, on release |
| `useSimpleActions` / `useRepeatActions` / `useToggleActions` | The macro type. With no flag, it's a Sequence. |
| `useDefaultDelay`, `defaultDelay` | Standard delays: `defaultDelay` ms between every action, including between repeats |
| `showUpDown` | Display option only |

`heldSequence` means "repeat while holding" or "while holding", depending
on the flag, so importers must read the flag.

Step components:

```json
{"keyboard": {"hidUsage": "11", "displayName": "H", "isDown": true}}
{"keyboard": {"hidUsage": "11", "displayName": "H"}}
{"delay": {"durationMs": 27}}
{"textBlock": {"text": "there"}}
{"mouseMacro": {"action": "BUTTON", "hidUsage": 1}, "name": "PRIMARY_CLICK", "type": "MOUSE"}
{"mouse": {"button": {"hidUsage": "1", "isDown": true}}}
```

- `hidUsage` for keys is a decimal string holding the USB HID usage
  (11 = `0x0B` = H). A missing `isDown` means release.
- `mouseMacro` with `BUTTON` is a full click.
- Assignments are per profile: `{"slotId": "g502hero_g8_m1", "cardId":
  <card id>}`. For the G512, F1 shows as G1 in the library.

The user's two macros:

- **Kettle:** on G8 in Desktop: Default. A held sequence: button 1 down,
  50 ms, button 1 up. That is a 50 ms auto-click.
- **Rapid Fire:** a held sequence: primary click, then 25 ms, repeated
  (about 40 clicks/s).

For LogiMagic, match the layout, navigation, panel set and workflows. Use our
own icons, fonts, wording, branding and device art. Logitech's assets,
string text and trade dress must not ship in this MIT repository.

## Device database

`depots/894860/core/data/devices.json` and `receivers.json` list the shards
`devices/devices_NNNN.json` (79 files) and `receivers/receivers_NNNN.json`.

Plain shards are JSON. Each entry has `modelId`, `displayName`, `type`,
`depot`, `dfuDepot`, and `modes[].interfaces[]` with `type` (for example
`DEVIO`) and `id` (USB `vid_pid`, such as `046d_c08b` for the G502 HERO).
`derivatives` lists variants by `extendedModel`. `capabilities` describes
lighting zones and effects, `dpiLighting`, `onboardProfiles` and
`inputSupport` (categories and layers such as `LAYER_BASE` and `LAYER_G`).

Each per-device depot, such as `g502_hero/`, has `metadata.json` (button slot
IDs with image coordinates and lighting zone geometry) and
`default_configurations.json` (default button assignments per layer).

### Encrypted shards

70 shards, including most device files and receivers 2 to 5, use this
container:

```
21 05 21 20 | u32 LE header_len | JSON {"key-id": uuid, "file-sha": sha256} | payload
```

The payload begins with a u32 LE equal to `payload_len - 4`.
`programdata/keys.json` has 97 entries `{name, key (base64, 16 bytes), version, lastModified}`.
58 shards match a local key by `name == key-id`. The other 12 have no local key
and are probably unreleased products. Leave them alone.

AES-128-GCM with a 12-byte IV at the start of the payload, with or without the
length prefix, did **not** validate. The real layout or key derivation is in
`lghub_agent.exe` near the `file-sha` and `id-aes128-GCM` strings and needs a
decompiler.

The G515 LS TKL has no entry in the plain shards. It is probably in an
encrypted shard. Its firmware depot `g515_ls_tkl_keyboard_dfu`
(`g515_ls_tkl_v25_02_13.dfu`) and the C547 receiver depot are present.

## Open work

1. Continue native `lghub_agent.exe` analysis. Priorities:
   - HID++ feature handlers, compared with the [Solaar baseline](solaar-baseline.md)
   - onboard profile read and write (`0x8100`)
   - RGB effect encoding (`0x8070` and `0x8071`)
   - DPI and report rate
2. Continue mapping the active animation playback path in the native agent.
   The renderer's factory inventory and selected REA traces are recorded
   in the suite investigation.
3. Inspect `user-local/settings.db` for the stored profile schema.
4. Runtime capture in the VM: snapshot first, then pass the G515 and G502
   through via USB, capture the named-pipe traffic and the HID++ reports, and
   compare them with the static findings.

## REA status

The connected MCP process opened the agent's PE metadata with no native
provider bound. A separate REA CLI process can start Ghidra 12.2 with a
64-bit JDK by setting `GHIDRA_INSTALL_DIR` and `JAVA_HOME` for that process.
Native analysis coverage is tracked in
[the suite investigation](ghub-suite-investigation.md).

The REA-Prompts feature-tracing workflow identified two renderer paths.
Releasing the preset Rate slider commits `periodInMs`. Releasing the
keyframe Speed slider saves a unitless value in the active profile's
animation metadata. The editor preview has a separate stop and restart
path. The renderer evidence leaves active playback phase behavior open.
Windows USB capture confirmed the native G515 Breathing period field.
See [the HID++ notes](../protocol_specs/hidpp-protocol-notes.md#per-key-lighting-8081).
