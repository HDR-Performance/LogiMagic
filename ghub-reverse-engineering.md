# G HUB reverse-engineering notes

Static findings from Logitech G HUB 2026.8.1032159 as installed in the
My Book 2 Windows VM. They were gathered with REA and direct inspection of the
copied files. Nothing was launched. Use them as reference for LogiMagic's
design. Do not copy Logitech code, assets or device data into this repository.

## How the files were obtained

The VM has no shared folder. Its disk was read on the host without root and
without writing to it:

1. `qemu-storage-daemon` exports `~/.local/share/my-book-2-vm/windows.qcow2`
   read-only, with locking off, as a FUSE file.
2. C: is GPT partition 3, starting at sector 647168.
3. A Python script using `dissect.ntfs` copies directories and skips 8.3
   alias entries.

The copies are kept outside this repository in `~/Work/targets/ghub/`:

| Folder | Source in the VM |
| --- | --- |
| `program-files/` | `C:\Program Files\LGHUB` (locales skipped) |
| `programdata/` | `C:\ProgramData\LGHUB` (cache and builds skipped) |
| `user-local/` | `%LOCALAPPDATA%\LGHUB` (includes `settings.db`) |
| `app-asar/` | Extracted `program-files/resources/app.asar` |

## Architecture

| Component | Role |
| --- | --- |
| `lghub_agent.exe` | Native x86-64 service (101 MB). It owns the devices, loads the device database and decrypts encrypted shards with OpenSSL AES-GCM. LogiMagic replaces this component. |
| `lghub.exe` + `resources/app.asar` | Electron UI (package.json `app-version` 43.2.0). It holds no device logic and only sends requests to the agent. |
| `lghub_updater.exe`, `lghub_software_manager.exe` | Depot download and update. |
| `programdata/depots/894860/*` | Content depots: device database, per-device assets, firmware (DFU) and applets. |

## UI-to-agent IPC

Confirmed in `app-asar/main.js` (minified; the client class contains
`getAgentConfig`, `writeMessagePacket` and `processPayload`).

- Transport: Windows named pipe `\\.\pipe\e0c10619-60c9-5414-a4e8-5d9e19d4dedc`.
  On other platforms it is a Unix socket at `/tmp/e0c10619-60c9-5414-a4e8-5d9e19d4dedc`.
  The G-series lighting service `lghub_gl` uses `acdfb0c3-9176-504d-8116-544eabf9e165`.
- Frame, with all integers u32 little-endian:
  `total_len (= proto_len + msg_len + 8) | proto_len | proto ("json" or "protobuf") | msg_len | msg`.
- Message: `{msgId, verb, path, origin, result: {code, what}, payload}`.
  In protobuf, fields 1 to 6 are in that order.
  The verb enum is `INVALID=0, GET=1, SET=2, BROADCAST=3, REMOVE=4, SUBSCRIBE=5, UNSUBSCRIBE=6`.
  The agent sends `OPTIONS /` when ready and `REMOVE /` before shutdown.
  Setting `DISABLE_PROTOBUF=true` makes the UI send JSON.
- Paths include `/devices/list`, `/devices/state/changed`, `/devices/model/info`,
  `/devices/resources`, `/lighting/effect/info`, `/lighting/effect/presets`,
  `/profiles/update`, `/profiles/auto_switching`, `/input/gshift`,
  `/macros/validate` and `/updates/*`.

LogiMagic can use this model for its own daemon and GUI split. An agent that
speaks the same frames would also allow a captured G HUB session to be replayed
against LogiMagic for comparison.

## Device database

`depots/894860/core/data/devices.json` and `receivers.json` list the shards
`devices/devices_NNNN.json` (79 files) and `receivers/receivers_NNNN.json`.

Plain shards are JSON. Each entry has `modelId`, `displayName`, `type`,
`depot`, `dfuDepot`, and `modes[].interfaces[]` with `type` (for example
`DEVIO`) and `id` (USB `vid_pid`, such as `046d_c08b` for the G502 HERO).
`derivatives` lists variants by `extendedModel`. `capabilities` describes
lighting zones and effects, `dpiLighting`, `onboardProfiles` and
`inputSupport` (categories and layers such as `LAYER_BASE` and `LAYER_G`).

Each per-device depot, such as `g502_hero/`, has `metadata.json` (button slot
IDs with image coordinates and lighting zone geometry) and
`default_configurations.json` (default button assignments per layer).

### Encrypted shards

70 shards, including most device files and receivers 2 to 5, use this
container:

```
21 05 21 20 | u32 LE header_len | JSON {"key-id": uuid, "file-sha": sha256} | payload
```

The payload begins with a u32 LE equal to `payload_len - 4`.
`programdata/keys.json` has 97 entries `{name, key (base64, 16 bytes), version, lastModified}`.
58 shards match a local key by `name == key-id`. The other 12 have no local key
and are probably unreleased products. Leave them alone.

AES-128-GCM with a 12-byte IV at the start of the payload, with or without the
length prefix, did **not** validate. The real layout or key derivation is in
`lghub_agent.exe` near the `file-sha` and `id-aes128-GCM` strings and needs a
decompiler.

The G515 LS TKL has no entry in the plain shards. It is probably in an
encrypted shard. Its firmware depot `g515_ls_tkl_keyboard_dfu`
(`g515_ls_tkl_v25_02_13.dfu`) and the C547 receiver depot are present.

## Open work

1. Decompile `lghub_agent.exe` after a provider is configured for REA (see
   below). Priorities:
   - shard decryption
   - HID++ feature handlers, compared with the [Solaar baseline](solaar-baseline.md)
   - onboard profile read and write (`0x8100`)
   - RGB effect encoding (`0x8070` and `0x8071`)
   - DPI and report rate
2. Run `analyze_javascript_application` on `app.min.js` with a larger
   `max_heap_mb` or `source_paths`. The default 1 GiB heap was exhausted.
3. Inspect `user-local/settings.db` for the stored profile schema.
4. Runtime capture in the VM: snapshot first, then pass the G515 and G502
   through via USB, capture the named-pipe traffic and the HID++ reports, and
   compare them with the static findings.

## REA status

`open_binary` on `lghub_agent.exe` succeeds, but no native provider is
available: Ghidra (`GHIDRA_INSTALL_DIR` unset), IDA, Hopper and Kuna are all
unconfigured. The REA User Guide requires Ghidra 12.2 or later with a 64-bit
JDK, followed by `rea doctor --provider ghidra --json` and an MCP restart.
