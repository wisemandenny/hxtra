# Build info (`HX_BUILD_INFO=1`, `tools/features/build_info.py`, `src/m4/build_info.s`)

What a build has, for an editor to ask once instead of guessing. Read-only: the command changes nothing on the HX Stomp. Status tags as in [conventions.md](../conventions.md).

## Why

Features are chosen per build, and some cannot be told apart from stock by what the unit stores. NAM A2 Lite takes the Xenomorph Fuzz's model and its ten parameters, so a preset holding it reads back as that fuzz. A command a feature adds answers even while its Global Setting has the feature Off. An editor that asks this once knows both.

## The command [verified offline: tests/test_build_info.py; verified on unit, RAM run, 2026-12-10]

- HX Edit's editor service (service 6) gets command `0x50` (its line in `tools/usb_commands.py`). Stock HX Edit never sends it. The build chains `build_info_register` after the boot's call of the editor's command registrations (`0x28d96adc`, shared with the [screen mirror](screen-mirror.md) and [USB input](usb-input.md)). It registers `{build_info_cmd, 0x28e19205, 0}`: `build_info_cmd` does the work and replies, and the second call returns 0. How the dispatcher calls the two: [m4/usb-editor.md](../m4/usb-editor.md).
- **The request's params** are not read. Send nil.
- **The reply** goes through the stock sender `0x28e15b30` as `{0x66: seq, 0x67: 0, 0x68: result}`, `result` being this map:

| Key | Value |
| --- | --- |
| `0` | the format's version, `1` |
| `1` | an array of the features built in, by name (`tools/features/<name>.py`), sorted, e.g. `["more_snapshots", "setlists"]` |
| `2` | NAM A2 Lite's slots: `0` when the build has no NAM, else the count `block3.slots` gives |
| `3` | a map of every HXtra Global Setting of those features, `"<feature>.<key>"` (e.g. `"setlists.enabled"`) to its value now, a uint32 (`0xce`) |

- Strings are MessagePack fixstr or str8 and carry their NUL, as Line 6's strings do (editors built on HX Edit's protocol read them so). Maps and arrays are fix forms below 16 entries, else map16/array16.
- Keys `0`..`2` are fixed when the firmware is built: `tools/features/build_info.py` packs the whole reply into the module. Key `3`'s values are read when asked, each through `HXTRA_SETTING_GET` into its uint32 in place, so an editor sees a setting changed on the unit (Setlists turned Off, say). A setting that is unset or above its max reports its default.
- An editor should ignore keys it does not know: a later version may add some.

## Using it

- From a script: `hx_ctl.HxCtl(...).request(0x50)`, from a build with `HX_BUILD_INFO=1`. Close HX Edit: it uses the editor stream.
- A build without this feature answers `0x50` with the dispatcher's error reply (no such command), which an editor can take to mean stock or an older HXtra.
- Changing settings is not part of this command. An editor that needs to set HXtra settings would use a command of its own.
