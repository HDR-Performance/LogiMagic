# Architecture

LogiMagic is a Linux application with a separate GUI, local daemon, and MCP
adapter. The GUI and MCP adapter call the daemon over its user-owned Unix
socket. The daemon coordinates device lifetimes, profile switches, and
assignment playback.

| Layer | Location | Responsibility |
| --- | --- | --- |
| CLI | `src/logimagic_core/cli.py`, `cli_macros.py` | Command dispatch, optional Solaar inventory, and standalone macro commands |
| IPC | `src/logimagic_core/ipc.py` | Line-delimited JSON transport and daemon lifecycle |
| Application core | `src/logimagic_core/` | Device settings coordination, profiles, macro playback, and lighting state |
| Protocol | `src/logimagic_core/protocol/` | HID++ serialization and feature commands |
| HAL | `src/logimagic_core/hal/` | Linux hidraw, evdev activity, and uinput |
| UI | `src/logimagic_gui/` | PySide6 bridge and QML views |
| Analysis | [re/](../re/README.md) | Static findings, protocol references, and capture provenance |

Device adapters implement the request interface used by protocol code.
Offline tests substitute fake devices and replay sanitized wire bytes.
User state lives under `XDG_CONFIG_HOME/logimagic`. The service socket lives
under `XDG_RUNTIME_DIR` on a desktop session.

Keep new feature code focused and typed. The existing service coordinator,
Qt backend, macro engine, profile store, and several other modules still
exceed the 300-line target. Split them by their feature boundaries as related
work is verified. Apply strict type checking to new standalone modules and
extend the checked module list as existing APIs are annotated.
