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

## Macros (in progress)

LogiMagic plays macros through a virtual input device (`/dev/uinput`), the
same way G HUB plays them in host mode. It uses only the Python standard
library. Your desktop user needs write access to `/dev/uinput` and to the
mouse's `hidraw` node; on Omarchy both are granted to the logged-in user.

Macros live in `~/.config/logimagic/macros.json`. They follow G HUB's modes:
`once`, `held` (repeat while held), `toggle` and `sequence`
(press/release). See `logimagic_core/macros.py` for the step format.

```sh
./logimagic macro import settings.json     # G HUB settings JSON (from settings.db)
./logimagic macro list
./logimagic macro test "Rapid Fire" --hold-ms 1000   # dry run, prints events
```

Smoke check: importing a G HUB "Rapid Fire" macro (click, 25 ms, repeat while
held) and running `macro test "Rapid Fire" --hold-ms 1000` prints 40 button
downs.

Binding a macro to a mouse button is not finished. It needs the format of
the G502's host-mode button events, which this command logs:

```sh
./logimagic spy --seconds 40
```

It puts the G502 in host mode with button reporting on, just as G HUB does,
prints each HID++ event, and restores the previous state when it exits.

## License

[MIT](LICENSE).
