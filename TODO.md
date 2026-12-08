# LogiMagic to-do: G HUB parity

Worked in order. Items 2-6 run in parallel on separate branches
(`feat/*` worktrees next to this checkout) and are merged into
`ghub-re-notes`. Status is also tracked per behaviour in `CLONE_SPEC.md`.

1. [x] Mouse artwork: layered vector G502-class drawing, top and side views.
2. [ ] G512 Game Mode (`4522`): choose keys to disable, on/off, saved and
       restored. Game Mode rail section with a keyboard you click. MCP tools.
3. [ ] Lighting effects:
       - Breathing on `8070` devices (G502 zones, G512), checked on the device.
       - Software animations for per-key keyboards (G515, G512): Breathing,
         Color cycle, Color wave, Starlight, as G HUB's presets and
         Animations tab. They stop on idle and resume on wake.
4. [ ] Macro editor in the window, following G HUB's workflow: name, type
       (No repeat, Repeat while holding, Toggle, Sequence), record keystrokes,
       text, delays, mouse clicks, standard or recorded delays; edit, delete.
       MCP tools to create and delete macros.
5. [ ] G502 assignment library like G HUB's: Commands (copy, paste and
       others), Keys (any key with modifiers), System (media, volume, OS),
       and the G-Shift layer.
6. [ ] G515 device settings: inactivity lighting (dim after, off after),
       battery time estimate.
7. [x] Profiles: Desktop default plus per-application profiles holding
       lighting, assignments and DPI; switch automatically on the focused
       Hyprland window; profile selector in the top bar; MCP tools.
7b. [x] Only one process at a time may run the G502 button spy: the lock is
       on the mouse's device node, not in `$XDG_RUNTIME_DIR` (test services
       with their own runtime folder used to stop the person's spy on exit).
8. [ ] Merge, test every screen offscreen, update README and CLONE_SPEC,
       push.

Blocked on captures from G HUB (need the device passed to the VM):

- G512 G-key assignments: the event sent when a diverted F-key is pressed.
- G515 KEYCONTROL remaps: the `1B05` table entry format.
- G515 Game Mode (`4523`).
- G512 Color wave and Ripple hardware parameters.
