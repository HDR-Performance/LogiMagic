# LogiMagic to-do: G HUB parity

Worked in order. Items 2-6 run in parallel on separate branches
(`feat/*` worktrees next to this checkout) and are merged into
`ghub-re-notes`. Status is also tracked per behaviour in `CLONE_SPEC.md`.

1. [x] Mouse artwork: layered vector G502-class drawing, top and side views.
2. [x] G512 Game Mode (`4522`): choose keys to disable, on/off, saved and
       restored. Game Mode rail section with a keyboard you click. MCP tools.
3. [x] Lighting effects:
       - Breathing on `8070` devices (G502 zones, G512), checked on the device.
       - Software animations for per-key keyboards (G515, G512): Breathing,
         Color cycle, Color wave, Starlight, as G HUB's presets and
         Animations tab. They stop on idle and resume on wake.
4. [x] Macro editor in the window, following G HUB's workflow: name, type
       (No repeat, Repeat while holding, Toggle, Sequence), record keystrokes,
       text, delays, mouse clicks, standard or recorded delays; edit, delete.
       MCP tools to create and delete macros.
5. [x] G502 assignment library like G HUB's: Commands (copy, paste and
       others), Keys (any key with modifiers), System (media, volume, OS),
       and the G-Shift layer.
6. [x] G515 device settings: inactivity lighting (dim after, off after),
       battery time estimate.
7. [x] Profiles: Desktop default plus per-application profiles holding
       lighting, assignments and DPI; switch automatically on the focused
       Hyprland window; profile selector in the top bar; MCP tools.
7b. [x] Lock the G502 button spy on the mouse device node across runtimes.
8. [x] Merge features 2–6, check every screen offscreen, update README and
       CLONE_SPEC, and push the integration branch.

## Remaining parity

- [x] Capture and implement the G502 DPI indicator Always On setting.
- [x] Capture and implement G502 indicator updates for regular DPI levels.
- [ ] Capture the G502 DPI Shift indicator and verify LogiMagic playback.
- [ ] Confirm effect timing across devices and implement synchronized animation.
- [x] Implement G512 Default-layer G-key assignments using the captured
      `1BC0` press and release reports.
- [ ] Check G512 assignments on hardware and implement G-Shift.
- [ ] Exercise the G515 inactivity thresholds and G512 animation idle detection
      on hardware.
- [x] Read and toggle the G512 and G515 firmware startup-effect flag.
- [ ] Observe the startup effect on both keyboards during power-up.
- [ ] Capture G HUB changes to G512 onboard lighting and G515 PC-state
      lighting before implementing those controls.
- [x] Add stock and custom one-, two-, and three-color Ripple on the G515.
      Confirm two- and three-color frames are accepted after physical keypresses.
- [x] Add the optional playback Audio Visualizer for G512 and G515 with four
      display styles, custom palettes, and brightness. Verify the controls
      offscreen. Synthetic playback produced the expected three Spectrum
      zones in hardware commits on both keyboards.
- [x] Add G502 Primary and Logo support and an optional base color for Audio
      Visualizer and G515 Ripple. Live music produced changing Spectrum frames
      with the base on and off on every device. Camera footage showed the G515,
      part of the G512, and the mouse logo responding.
- [x] Add adjustable spacebar-origin direction for keyboard Audio Visualizer.
      Verified the 0° and 90° paths with quiet and loud test tones on both keyboards.
- [x] Add dual-link and individual desk visualization and optional webcam
      calibration. Calibration geometry and brightness matching are covered
      with synthetic OpenCV frames.
- [ ] Measure G515 USB-C streaming throughput and run a complete calibration
      with a camera view of all 191 keys.
- [ ] Observe the remaining Audio Visualizer styles and check G515 idle and
      wake while playback continues.
- [ ] Diagnose intermittent G515 lighting effects on the physical keyboard.
      The user still sees issues after the frame pacing and busy-retry fix.
      Effects reportedly freeze on a static frame after changing either the
      polling (report) rate or the effect speed from its default. When camera
      access is available, start from defaults, change one setting at a time,
      and compare the visible LEDs with service events. Check whether returning
      to the default restores motion, and test idle/wake separately.
      G HUB exposes a report-rate power readout but no rate selector on the
      tested LIGHTSPEED connection. Identify which rate control was changed
      before attempting that reproduction.
      The Breathing preset now uses the captured hardware command. Software
      playback keeps its phase when the period changes. Verify both visually.
      A live camera test of the software Breathing renderer showed repeated
      pulses at 4000 ms and after changing to 7000 ms. Its animation sink
      reported no errors. During the same test the service's independent idle
      keeper logged busy replies (`8081` function 7).
      A wider camera pass confirmed Fixed and Off after wake, native
      Breathing at 4000 and 7000 ms, all four software animations, a two-color
      Freestyle frame, and return to onboard lighting. An initial pass
      overlapping idle notifications left the prior blue frame visible
      during Off and native Breathing despite successful command replies.
      The normal keeper dimmed and restored blue on a physical wake. After
      the first successful idle repaint, an immediate repeat caused a busy
      commit. After suppressing repeats, a second camera run recorded one
      idle repaint and one wake repaint with no busy replies. The LEDs
      stayed dim into the configured lights-off window in the earlier
      run. Keep preset changes during idle and lights-off timing open.
      The actual Animations-tab Start button reproduced a separate freeze
      after the service paused playback on idle. All four settings requests
      were accepted while the paused renderer sent zero frames. Explicit
      Start now resumes the renderer. An OBSBOT retest confirmed physical
      animation for Breathing at 46400 ms, Cycle at 7000 ms and 58%,
      leftward Wave at 2300 ms and 65%, and Starlight at 3000 ms and 74%
      with custom star and background colors. Wave initially updated only
      three distinct frames in a 5.4-second sample from the in-process GUI
      harness. The G515 transport now groups five consecutive colors when
      that saves packets. The G512 transport stages a common fill before
      sparse overrides when possible, and explicit Start updates its
      existing worker and refreshes its activity window.
      In a separate-daemon GUI camera test, both keyboards ran all four
      effects at those settings. The G515 completed 54 distinct Wave
      frames in 6.2 seconds. The G512 completed 62 Wave commits in the
      same window. No transport errors were logged.

Blocked on captures from G HUB (need the device passed to the VM):

- G515 KEYCONTROL remaps: validate the `1B05` entry fields beyond the
  captured F12 → A and F11 → macro samples.
- G512 overlapping diverted key presses and releases.
- G515 Game Mode (`4523`): map the remaining control IDs to keys.
- G512 custom Color Wave and Ripple parameters. The hardware defaults are available.
