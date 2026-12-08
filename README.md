# LogiMagic

LogiMagic is an independent Linux project for configuring Logitech mice and keyboards.

The first milestone is to detect a connected device, identify its model and connection type, and show which settings it exposes. That gives us a way to verify hardware support before adding controls that change device settings.

## Run the inventory scan

From the LogiMagic checkout on Linux, install Python 3.8 or later and
[Solaar](https://pwr-solaar.github.io/Solaar/) through your distribution's
package manager. On Omarchy, run `omarchy pkg add solaar`. Solaar must be able
to access the devices as your desktop user.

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
[Solaar baseline](solaar-baseline.md). The G515's Primary zone lists six effects
and reports `null` for its active effect.

## Lighting

LogiMagic talks HID++ directly through `hidraw`, without Solaar. It has been
tested on a G502 HERO, a G512 and a G515 LS TKL.

```sh
./logimagic lighting g512                      # zones, effects, current key colours
./logimagic color g502 ff0000 --zone logo      # fixed colour (primary, logo or all)
./logimagic color g502 cycle --period 8000     # colour cycle (G502, G512)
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

## Macros (in progress)

LogiMagic plays macros through a virtual input device (`/dev/uinput`), the
same way G HUB plays them in host mode. It uses only the Python standard
library. Your desktop user needs write access to `/dev/uinput` and to the
mouse's `hidraw` node; on Omarchy both are granted to the logged-in user.

Macros live in `~/.config/logimagic/macros.json`. They follow G HUB's types:
`once` (No Repeat), `held` (Repeat While Holding), `toggle`, and `sequence`
(on press, while holding, on release). Steps are clicks, mouse buttons, keys,
typed text and delays. See `logimagic_core/macros.py` for the format.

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

The window connects to the LogiMagic service, or starts one for as long as
it's open. **Devices** shows each device with lighting presets. **Macro Dev**
is the test bench:

- the **Test input** switch (see below);
- **Mouse buttons:** start or stop the G502 bindings;
- **Run a macro:** "Type into key pad", or "Click in 3 s" while you hover
  over the mouse pad;
- the **keyboard pad** records every key it receives;
- the **mouse pad** counts clicks per button and shows the clicks per second
  of the last burst;
- **Live events** shows physical button presses, what macros sent, and what
  the pads received.

Smoke check: switch on Test input, choose `lm rep`, set 1000 ms and press
"Click in 3 s" with the cursor over the mouse pad. The pad shows about 10
clicks/s.

## Service and MCP (for testing with an agent)

`logimagic service` runs in the background. It owns the devices, plays
macros and runs button bindings. It accepts commands on a socket only your
user can open (`$XDG_RUNTIME_DIR/logimagic.sock`) and keeps an event log:
physical button presses, every key and click a macro sends, test-pad input
and lighting changes.

`logimagic mcp` is an MCP server on stdio that forwards to the service, so
any MCP client on this computer can attach. It never listens on the network.
For Claude Code:

```sh
claude mcp add logimagic -- /path/to/logimagic mcp
```

Tools: `status`, `list_macros`, `run_macro`, `type_text`, `send_click`,
`get_events`, `start_bindings`, `stop_bindings` and `set_color`.

Anything that types or clicks needs **test input** switched on, and only you
can do that, from the LogiMagic window or with `logimagic allow-input 600`.
An MCP client can't switch it on. It turns off by itself after the time you
give (10 minutes by default). Input goes to the focused window, so click
into the Macro Dev test pad first.

Smoke check: start `logimagic service`. Through `logimagic mcp`, the
`status` tool lists the devices, and `run_macro` fails with "test input is
off".

## License

[MIT](LICENSE).
