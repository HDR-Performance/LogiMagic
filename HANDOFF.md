# Handoff: continuing LogiMagic's G HUB parity work

Read this first, then `docs/TODO.md`, `docs/CLONE_SPEC.md`, `README.md`,
`re/protocol_specs/hidpp-protocol-notes.md` and
`re/binary_analysis/ghub-reverse-engineering.md`.

## State

- Branch `ghub-re-notes` (pushed to origin) holds TODO items 1 (mouse art) and
  7 (profiles). Work in this checkout.
- Items 2-6 were started in parallel on separate branches, each in its own
  worktree next to this checkout. They may still be getting commits when you
  start: before merging one, check that `git -C <worktree> status` is clean
  and that the branch ticks its item in `docs/TODO.md`. If a worktree has
  uncommitted work and nothing has changed for a while, review it and commit
  it on that branch.

  | Item | Branch | Worktree |
  | --- | --- | --- |
  | 2 G512 Game Mode | `feat/gamemode` | `../logimagic-gamemode` |
  | 3 Lighting effects and animations | `feat/effects` | `../logimagic-effects` |
  | 4 Macro editor | `feat/macro-editor` | `../logimagic-macros` |
  | 5 G502 assignment library and G-Shift | `feat/assign-library` | `../logimagic-assign` |
  | 6 G515 inactivity lighting and battery | `feat/g515-settings` | `../logimagic-g515` |

- All of them branched from `bc2379a`. Expect merge conflicts in
  `src/logimagic_core/service.py` (the `METHODS` dict, `DEFAULT_SETTINGS`,
  `restore_settings`), `src/logimagic_core/mcp_server.py` (`TOOLS`),
  `src/logimagic_gui/app.py`, `qml/DevicePage.qml`, `qml/LightingPanel.qml`,
  `qml/AssignmentsPanel.qml`, `README.md`, `docs/CLONE_SPEC.md` and `docs/TODO.md`.
  Keep both sides' additions.

## Item 8: what to do

1. Merge each finished `feat/*` branch into `ghub-re-notes` (`git merge
   --no-ff`), resolving conflicts by keeping both features.
2. After each merge: `python3 -m compileall -q src`, then render the screens offscreen and look at
   them (see "Checking the window").
3. Update `README.md`, `docs/CLONE_SPEC.md` and `docs/TODO.md`, commit, and push
   `ghub-re-notes`.
4. Then continue with the remaining parity gaps in `docs/CLONE_SPEC.md` (for
   example LIGHTSYNC across devices, DPI lighting, and the home grid/list
   toggle). The items in docs/TODO.md's "Blocked on captures" list need the
   person to pass a device through to the Windows VM. Ask before doing that.

## Checking the window

A LogiMagic window and its service normally run for the person on Hyprland
workspace 6. A window rule in the person's Hyprland config sends LogiMagic
there. Don't stop them unless you're restarting them on purpose, and
then only by exact PID. Check screens offscreen with a private runtime
and config folder:

```sh
T=$(mktemp -d); mkdir -m 700 $T/rt; cp -r ~/.config/logimagic $T/cfg-logimagic
mkdir $T/cfg; mv $T/cfg-logimagic $T/cfg/logimagic
XDG_RUNTIME_DIR=$T/rt XDG_CONFIG_HOME=$T/cfg LOGIMAGIC_DEVICE=g502 \
  LOGIMAGIC_SECTION=assignments LOGIMAGIC_SIZE=1440x900 LOGIMAGIC_SHOT_MS=4000 \
  QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  ./logimagic gui --screenshot /tmp/shot.png
```

`LOGIMAGIC_PAGE` can be `home`, `profiles`, `macrodev` or `settings`.
`LOGIMAGIC_SECTION` can be `sensitivity`, `assignments`, `lighting`,
`gamemode` or `settings`. `LOGIMAGIC_VIEW=2` shows the mouse side view.

## Rules that must hold

- The repo is public and MIT. Don't commit Logitech assets, screenshots,
  decrypted data, or Solaar (GPL) code.
- Don't commit or send personal information: usernames, home paths or
  emails.
- Commit on `ghub-re-notes` with short action-oriented subjects.
- Don't kill processes with `pkill` or `pgrep -f` patterns; use exact PIDs.
- Hardware is live and in use. Read a device's state before writing it,
  and put it back after tests. Never edit `~/.config/logimagic/*` from tests;
  use a copied config folder as shown above.
- Leave the 12 keyless encrypted shards under the G HUB target folder alone.
