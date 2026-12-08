# Logitech G HUB suite investigation

This pass uses the native exploration, Electron and continuing-investigation
workflows from [REA-Prompts](https://github.com/JoasASantos/REA-Prompts).
It analyzes the preserved Windows installation for build `2026.8.1032159`.

## Artifact identity

- `resources/app.asar` has SHA-256
  `b0fba6acecfb5206cb8951006a1d01b1b1855bc10be7471e76c6e7b39d50157d`.
  All 276 members match the extracted tree byte for byte. The archive has
  no unpacked entries or links.
- `lghub_agent.exe` has SHA-256
  `fee879d9c091fd0d585e68dbb1b044ec9c35d3805b7e82978eda33cfa4bac9fc`.
  The x64 PE image base is `0x140000000` and its entry address is
  `0x142c640b8`. The PE exception directory contains 397,635 12-byte
  records. This is a size estimate for analysis, since runtime function
  records can cover portions of functions and omit leaf code.
- The Electron runtime is version `43.8.4`. The value `43.2.0` occurs in
  a packaging command in the ASAR's `package.json`.
- Executables for the agent, updater, software manager, SSO helper and
  system tray, and the ASAR itself, match the corresponding core depot
  files by hash. The UI executable matches the runtime depot. Logi Game
  Launcher executables match their separate GL depot. The saved snapshot
  establishes these identities.

## Code and coverage

| Area | Evidence | Coverage |
| --- | --- | --- |
| Electron main and preload | `package.json`, `main.js`, `preload.bundle.js` | The main process creates the window and loads the preload before the renderer. Preload exposes the Electron, agent network, GL network, store and plugin bridges. |
| Electron renderer | `index.html`, `app.min.js` | The 7,986,464-byte bundle parsed without syntax errors. The top-level factory table contains 771 modules. The route registry and individual feature paths have different tracing coverage. |
| Source maps | ASAR member inventory and map contents | The renderer references an absent `app.min.js.map`. All 38 DPI tester sources were extracted privately and verified. The map for chunk 858 contains 16 embedded Three.js sources. |
| Native agent | PE metadata and Ghidra | Ten routines decompiled in focused passes, including lighting command encoders. The REA bulk run is still in Ghidra discovery. Ghidra uses the x86-64 Windows compiler model and did not find a matching PDB locally. |
| Native companions | PE metadata and Ghidra | Launcher, updater, tray, SSO, legacy lighting SDK, audio and crash reporting images inventoried. Selected updater and launcher paths were decompiled, as was the x64 LED SDK's `LogiLedSetLighting` export. |
| Software manager | REA managed type and member metadata, ILSpy reconstructed C# | IL-only .NET Framework 4.7.2 assembly, entry token `0x060000f8`. Complete metadata inventory covers 1,895 types and 14,622 methods. ILSpy produced 1,230 C# files locally. REA user-string extraction is partial. |
| Windows drivers and SDKs | Depot manifests and PE resource directories | Virtual HID contains x64 and ARM64 variants of its driver components. LampArray contains x64 and ARM64 driver and service payloads. DirectInput force feedback, TRUEFORCE and wheel SDK installers contain x86 and x64 payloads. |
| Applets | Depot manifests and PE import/export tables | OBS ships a native module exposing `obs_module_*` hooks. Discord, Streamlabs and Overwolf applets install configuration. Several game applets use the LED SDK. |
| Firmware | DFU metadata and matching SHA-256 digests | G502 `127.03.10`, G515 `25.2.13` and C547 `4.2.9` images identified. Their container layout, architecture and code need further evidence. |

## Code references

- `main.js` parsed without syntax errors and contains 185 factories.
  Window/preload setup starts near byte 795483. The page load is near
  byte 798525 and the agent IPC bridge near byte 756321. REA's selected
  package, preload and companion source graph is
  `ev_2e61dab41d57c2d8468dc2e996dd92ce8ebe1163cf24598bf0fd875476237ff7`.
- The renderer factory table places route registry module 18680 at bytes
  `[1596343,1617327)`, lighting logic module 18344 at
  `[1391741,1426394)`, and software-effect editing module 83526 at
  `[1383435,1386160)`. These are byte offsets in the shipped bundle.
  The full REA graph worker terminated without a terminal result; the
  whole-file Babel parse and module table are structural evidence.
  Bounded REA passes completed for the route registry
  (`ev_3e0e4db09e69f98d92f7a9f7788b9ed2d48518fcfb24786f09de7040f8f4ba2f`),
  main IPC/window code
  (`ev_00c733e6136a685e90943510283873a9bd3ede28c7ba12342b1a1ea829412d4d`),
  lighting
  (`ev_e8acb2da776c3e7e2b76ce674b660e4c91545a7dcb056126ec44c123dbfc7f28`),
  profiles
  (`ev_3cd94251c19c1f68ec9d77e0bf9823863a69a57fe813139c08b8de6705cfcb78`),
  assignments
  (`ev_563f5e7fd0e4501863467981fefb4e939473fac1154be04c2c73dc15371d3654`),
  and device settings
  (`ev_6a1bb8b5c8536de82c6844525a33c842c813b8c0d0f865be19572424b269e167`).
- The DPI tester's recovered sources show that its active DPI hook reads
  the current sensitivity preset. Its statistics hook keeps 10 recent
  rounds and uses overshoot, undershoot and movement time to suggest a
  DPI change. REA selected-source evidence is
  `ev_da4bbb381d00d7b84eccbb2ca3dbb9208d93ceaef51c9eae1927073450b5f7df`.
- The software manager's `Logi.Installer.Install` at token
  `0x06000194` dispatches work through WPF Dispatcher. Its
  `Logi.Updater.UpdateProgress` at `0x0600025e` calls the progress
  delegate and processor. REA managed member evidence is
  `ev_18805a4700c1a10b2907a55d2df24ad5894a2cb8d8e80b7cc3e12260e1ddec16`.
  The private full member result records 57,005 CIL call edges and 30,280
  field accesses under
  `ev_a4018a929084f66bc22d615be16e5586b0523202ba1afc5ebb314d7f0665161e`.
  Privately reconstructed `Bootstrap.cs`, `Installer.cs` and
  `Updater.cs` agree with the selected CIL paths. The project includes
  two embedded x64 native DLLs, `logi_installer_shared.dll` and
  `logi_codecs_shared.dll`. At token `0x0600025b`, `Updater.Initialize`
  loads the installer DLL and resolves its update and status entry points.
- In the x64 legacy LED SDK, `LogiLedSetLighting` at
  `0x1800811e0` divides its three inputs by 100, sets the fourth color
  field to 1.0, and builds a queued `GlobalColor` message for the
  selected targets. REA pseudocode evidence is
  `ev_f29017314d6bb8cbe9bbe2789cefe56bdf983c02c2e30018c46bf1b2834ef712`.
- In the agent, the routine at `0x140020ed0` copies the 24-byte
  `/lighting/effect/presets` route into an allocated string buffer.
  The other focused routines initialize the effect-info, preset save,
  preset delete and model-info strings. The route handlers require
  separate references.
- The agent routine at `0x141fac610` references the
  `Feature8071RGBEffects::SetEffectByIndex_Async` diagnostic string.
  It copies two leading one-byte inputs followed by the supplied byte
  range and dispatches function 1. Its generic encoder leaves the
  individual preset parameter layout to callers. The routine at
  `0x141fb80e0` references the
  `Feature8081PerKeyLighting::SetRangeRgbZones_Async` diagnostic
  string, copies five-byte records and dispatches function 5. These
  observations agree with the lighting command captures.
- REA directory evidence for the Virtual HID and LampArray installers
  is `ev_c300e52ebf33445011654f57f280b4be13c7f46da205f9153f3c9de353380d45`
  and `ev_62980944afaf657e3b4d86e157eba21e1bec2b7efd30c48590d18a77e805c9ea`.
  The LampArray USB INF lists the G502 HERO (`c08b`), G512 under its
  G513 family name (`c33c`), wired G515 (`c355`) and LIGHTSPEED
  receiver (`c547`). These are installer bindings.
- The updater's imported functions include Windows HTTP, trust and
  service-management APIs. Its image has a startup string initializer at
  `0x140003cf0` that references `/updates/check_now` at `0x1414a5e50`.
  This establishes the string's initialization, with the handler still
  to be followed through its callees. The manual update handler at
  `[0x1407d1d70,0x1407d2438)` references its own diagnostic name and
  reports launch of the updater UI. A distinct scheduled check handler
  starts at `0x1408a5710`. REA import evidence is
  `ev_217f4d0b6fbda73c8ed5e0f57a9cb316585e02b48001c85db1837a391ad97c81`.
- Game Launcher's named-pipe server startup is in
  `[0x140097710,0x140097c0b)`. The route registration at
  `[0x1400a78b0,0x1400a8640)` references routes for game storage,
  detected sources and remote metadata. This confirms the game library
  role at the native code level.

## Remaining coverage

- Read the native bulk manifest after Ghidra finishes discovery and check
  the written, skipped and failed procedure counts. Inspect representative
  lighting, settings and assignment paths against existing USB captures.
- Follow renderer factories across imports for the remaining audio,
  camera, applet and profile branches. Record runtime tests separately
  when a static route is insufficient to confirm behavior.
- Inspect the remaining companion binaries and managed payloads by build.
  Driver and firmware coverage is currently an artifact inventory.

## Interpretation

All six shipped JavaScript bundles were formatted privately and passed
syntax checks. Source maps determine which bundles yield embedded
original source text. Native analysis produces
pseudocode with inferred types, names and control flow. Component coverage
records the tool output obtained for the exact build above.

See [G HUB reverse-engineering notes](ghub-reverse-engineering.md) for the
existing feature traces and [the HID++ notes](../protocol_specs/hidpp-protocol-notes.md) for
device captures that validate selected behavior.
