# Linux setup and verification

## Install for development

Use Linux and Python 3.10 or newer with pip and venv.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[gui,dev]'
scripts/verify.sh
scripts/build-release.sh
```

Use `.[dev]` for headless development. The GUI uses the optional PySide6
dependency. The `scan` command uses Solaar from the distribution package
manager when installed. Audio Visualizer requires `pactl`, `parec`, and a
running PulseAudio or PipeWire Pulse session with an output monitor.

## Device access

Run LogiMagic as your desktop user. If the supported device nodes are
inaccessible, an administrator can install the restricted hidraw rules.
The rules grant access through systemd-logind to the active local session.

```sh
sudo install -m 644 packaging/udev/70-logimagic-hidraw.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

Reconnect the device to apply the rules. The optional uinput rule grants
the active desktop session access to virtual input for macros. Install
`packaging/udev/70-logimagic-uinput.rules` the same way if required. If the
kernel provides uinput as an unloaded module, load it with
`sudo modprobe uinput` first. G512 software-animation idle detection
also needs read access to that keyboard's evdev node.

## Run

```sh
logimagic gui
```

The GUI starts the service if needed. For headless use run
`logimagic service`. The optional systemd user unit is in
`packaging/systemd/` and assumes `%h/.local/bin/logimagic`; adjust its
`ExecStart` to match the installation if needed.

## Environment

| Variable | Purpose |
| --- | --- |
| `XDG_CONFIG_HOME` | Settings directory parent. Defaults to `~/.config`. |
| `XDG_RUNTIME_DIR` | Local socket and session paths. Uses `/tmp` if absent. Use an isolated directory when testing. |
| `HYPRLAND_INSTANCE_SIGNATURE` | Identifies the active compositor instance for profile switching. |
| `LOGIMAGIC_DEVICE`, `LOGIMAGIC_SECTION`, `LOGIMAGIC_PAGE` | Select the page when launching a GUI screenshot. |
| `LOGIMAGIC_SIZE`, `LOGIMAGIC_SHOT_MS` | Set screenshot dimensions and capture delay. |

See [HANDOFF.md](../HANDOFF.md) for the offscreen workflow with a private
copy of settings. Automated tests require no USB device or elevated rights.
