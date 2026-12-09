# Changelog

Notable changes to LogiMagic are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Fixed

- G512 and G515 animation changes keep the running renderer, and explicit
  Start resumes paused playback. The lighting panel remembers the tab used
  to start the animation.
- Retry busy G512 animation commits and skip duplicate frames.
- Reduce per-key lighting reports during software animations on both
  keyboards.

### Added

- Native G515 Ripple with a selectable color in LIGHTSYNC Presets.
- Two- and three-color palettes for successive G515 ripples.
- Optional desktop playback visualizer for G512, G515, and G502 with Headroom,
  Spectrum, Thermal, and Monochrome styles and customizable palettes.
- Optional steady base color for Audio Visualizer and G515 Ripple.
- Spacebar-origin keyboard Audio Visualizer with an adjustable travel angle.
- Linked stereo desk visualization for 191 keyboard zones plus both G502 LEDs,
  with independent two-keyboard rendering and a LIGHTSYNC Link all devices button.
- Optional OpenCV keyboard position and brightness calibration, saved as a reusable profile.
- Adjustable Spectrum input sensitivity on keyboards and mouse.
- Python wheel and source distribution, Linux CI, release verification
  scripts, and optional udev and systemd integration files.
- A sanitized HID++ framing fixture and a non-root CLI smoke check.

### Changed

- Separated Windows analysis, protocol notes, Linux source, and tests.
- Moved CLI and socket transport into focused Python modules while retaining
  the checkout launcher.

## [0.1.0]

### Added

- Linux device configuration for G502 HERO, G512, and G515 LIGHTSPEED TKL.
- Qt device settings, lighting, profiles, macro editing, and MCP integration.
- Firmware startup-lighting switches for G512 and G515.
