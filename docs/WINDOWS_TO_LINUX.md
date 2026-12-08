# Windows to Linux mapping

| Observed G HUB capability | LogiMagic implementation |
| --- | --- |
| Electron renderer and native backend | Qt Quick frontend and Python service |
| Windows named pipe | User-owned Unix socket with LogiMagic's line-delimited JSON |
| Windows HID access | HID++ via Linux hidraw |
| Read keyboard activity | G515 receiver activity notifications or G512 evdev events |
| Macro output | Linux uinput |
| Foreground application profile | Hyprland compositor IPC; other Wayland compositors require an adapter |
| Windows Dynamic Lighting / LampArray | G HUB interoperability evidence. LogiMagic uses device-specific HID++ lighting commands |
| Windows audio pipeline | Audio Visualizer reads the default output monitor through PulseAudio or PipeWire Pulse |

See the [analysis notes](../re/binary_analysis/ghub-reverse-engineering.md)
for evidence and the [parity spec](CLONE_SPEC.md) for feature status.
