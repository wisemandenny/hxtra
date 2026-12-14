# Setlists (`HX_SETLISTS=1`, `tools/features/setlists.py`, `src/m4/setlists.s`)

Eight setlists of 126 presets instead of one. Status tags as in [conventions.md](../conventions.md).

## On and Off [verified offline: tests/test_setlists.py; not yet on the unit]

- Built into every web page build, HX Stomp only (`STOMP_ONLY`: an HX Stomp XL build leaves it out).
- **Global Settings > Setlists** (`setlists.enabled`, virtual `0xf9`, container 114 bits 8..9), Off by default. The LED tick's poll copies it into `sl_data` every 50 ms; every hook reads that copy.
- **Off** behaves as the stock: the setlist count (`0x28df11a8`, owned) is 1, every load is of setlist 1 (`min(setlist, 0)`, as the stock), Home's press opens the stock preset list, the Save screen has no setlist choice or `S1` prefix, Home has no page icon, CC 32 is ignored, and nothing is created.
- **Turning it Off** loads setlist 1 at the current preset number when the unit was elsewhere. The Setlist setting keeps its value, so turning it On again goes back there.
- **Turning it On** (in the menu, or On at boot) follows the Setlist setting as at boot: it loads a preset only when the saved setlist is not the current one, so unsaved edits stay. While On, the 100 Hz tick (class-3 events, which the key-queue drain task `0x28db88a0` hands to the event post `0x28db8830`; `sl_post` is a `chain_entry` before that post, [m4/footswitches.md](../m4/footswitches.md)) creates any of setlists 2–8 that has no file (`sl_create`), once a boot, under the directory cache's lock and on the drain task's 4 KB stack (`0x281f5df4`; the LED task's is too small for file writes). An explicit load before that tick creates them first. Nothing is created at boot itself.
- The current setlist (`setlists.current`) is now virtual `0xf8` (container 114 bits 4..7; `0xf5` is More Blocks'). It is a `Setting(shown=False)`: kept, with its ID and limits, on no menu page.

## On the unit [verified on unit, RAM runs, 2026-12-08]

- **Picking a setlist:**
  - On Home, press the Upper Knob to see the eight setlists by name.
  - Turn to pick one, then press to open its presets. Opening another setlist loads its first preset.
  - Press again to go Home.
  - ACTION renames the highlighted setlist on the stock Save screen (mode 4, 16 characters).
- **No wraparound:** the footswitches, the preset scroll and MIDI Program Change stay inside the current setlist.
- **MIDI CC 32**, values 0–7, picks setlist 1–8 for the next Program Change (changed after the RAM runs: see below).
- **Saving into any setlist:** on the Save screen (mode 0), pressing the Upper Knob steps through setlists 1–8. The setlist is shown in front of the destination preset's name ("1A  S3 New Preset"), and turning the knob still picks the slot.
  - After saving, the unit is on the copy, the same as when stock saves to a different slot.
  - Checked over USB: a copy from setlist 1 into setlist 3 landed in setlist 3, and setlists 1 and 2 were unchanged.
- **Creating setlists:** any of setlists 2–8 that has no file is created with 126 "New Preset"s (at boot in these runs; now from the 100 Hz tick while Setlists is On, see above).
- **Remembering the current setlist** across power cycles uses `setlists.current` (now `0xf8`). This needs an install to verify.

## MIDI and HX Edit [verified offline: tests/test_setlists.py; not yet on the unit]

- **CC 32** (0–7, while On) only notes a setlist (`sl_data` +0x14); it loads nothing. The next Program Change uses it once:
  - its test of whether the preset is already current (`bl 0x28df0244` at `0x28d9b0dc`, owned) is given that setlist instead of 0;
  - after it writes the pending load (setlist 0, preset), its `CRIT_OUT` call at `0x28d9b0fa` (owned) goes to `sl_pc`, which rewrites the pending setlist to that one | `EXPLICIT`, still inside the critical section, keeping `CRIT_OUT`'s r0.
  - So a CC 32 sent right before a Program Change can no longer be overwritten by it in the one pending-load slot, which is how it landed in the old setlist.
- A Program Change alone tests and loads in the current setlist.
- **HX Edit's preset select** (command 0x14, `0x28e1b2d8`): its reply at `0x28e1b300` (owned) goes to `sl_hx_edit`, which ORs `EXPLICIT` into the setlist the request carried (`[sp, #0x20]`) before the stock call at `0x28e1b308` reads it. [More blocks](https://github.com/wisemandenny/hxtra/pull/270) owns that call. The preset load hook then treats it as an explicit choice, setlist 1 too.


## The setlist on Home [verified offline: tests/test_setlists.py; seen on the unit, RAM run, 2026-12-10, with BPM Display at its defaults]

- While Setlists is On, Home shows the current setlist as a page icon with its digit (`1`–`8`) between the preset number and the snapshot camera, e.g. `11A [4] (3)`. It is always shown, including `1`.
- `sl_top` runs after the top view's paint (`chain_ptr` on the literal `0x28d96d90`, paint `0x28dca359`, shared with [more snapshots](more-snapshots.md)'s camera digits). It draws straight into the framebuffer, as that feature does. The next paint's GPDMA copy keeps those pixels, so the icon is redrawn after every top-view paint.
- **Placement:**
  - The preset number is the text widget at `0x2812ab10` (top view `0x2812aae0` + 0x30): hx35_boldFont, white, anchor 7 at (160, 237). On the unit it ends at x 196; the camera starts at x 262.
  - The icon is 40×35 at x 210..249, centred in that gap, as tall as the camera (rows 202..236). Its bottom is the number's (`237 - height`).
  - Its 1 px edge is the camera's grey (`0x838583`), its top right corner folded down 8 px; the digit is hx28_boldFont, white, centred.
  - It stays clear of [BPM Display](bpm.md)'s tempo, which is drawn at the top left (anchor 6 at (2, 238)). An earlier version had the icon at x 6..45; with BPM Display on, the tempo text covered it completely [seen on the unit, RAM run, 2026-12-10].
- **Erasing:**
  - Each paint fills the icon's 40×35 box black before drawing it.
  - While the number is hidden there is no icon, and the last one is erased. A moved icon's old place is erased the same way.
- **BPM Display's dot** (`sl_where`, read through the settings getter in builds with BPM Display only):
  - Dot Position Left (the default, x 69..99), Off, or no BPM Display: the icon stays at x 210.
  - Dot Position Right (x 221..250) takes that place, so the icon moves left of the preset number, to x 70..109, where the tempo leaves room. Measured from the stock fonts, tempos 20..240 (rightmost ink, x), against the preset number's leftmost ink at x 115 (02A..09A) or 116 (38C, 42C, 000):
    - S (21 Reg): 37, with " X" 55. Shown.
    - M (28 Bold): 50, with " X" 75. Shown without " X".
    - L (41 Lite): 64, with " X" 94. Shown without " X".
    - XL (35 Bold, digits only): 89. Hidden.
    - Font Size Off: no tempo. Shown.
  - " X" is BPM Display's mark for an external clock: the stock flag `0x28d9685c()` (byte `0x2812bd90`), which `sl_where` reads too.
  - Dot Position Both: the icon stays at x 210, under the right dot. This case goes when Both is removed.
  - Global Settings changes the dot and font; the return to Home repaints the whole screen. " X" comes and goes with no top-view paint, so the 50 ms poll (`sl_follow`) compares `sl_where` with the last place `sl_top` chose and asks for a repaint of both lists (`0x28db8508(1, 1)`), once. The Home view (list A) paints first, so the tempo is drawn before the icon goes over it or is erased.
  - Erasing the icon at x 70 can cut the tempo, which only a Home paint redraws: `sl_top` notes it, and the next poll asks for list A (`(0, 1)`). The gap lasts one poll at most (50 ms).
  - Not covered: a clock change in the microseconds between the two lists' paints of one pass could leave the icon over an " X" until the next top-view paint.
- **Offline preview:** rendered from the stock firmware's own glyphs and camera icons by a script outside this tree.

## Names

- Setlist 1's name is the stock SetlistDirectory record at `0x2822a2ec`. Stock HX Edit shows it.
- The names of setlists 2–8 are kept in Globals file 6, which no stock code uses:
  - Written as 8 entries of `{u32 id, char name[32]}`; entry N is setlist N+1, and entry 0 is unused.
  - Read at boot (`sl_read_names`).
  - Written with `0x28def790(entries, 8, 0, 6; [0x2822a2bc, 0x10])`.

## USB: command `0x64`, the setlist names [verified offline: tests/test_setlists.py; verified on unit, RAM run, 2026-12-08]

HX Edit's editor service (service 6) gets one more command. It claims its line in `tools/usb_commands.py`, and stock HX Edit never sends it. It is registered at boot by a `chain_bl` after `0x28d96adc`, like the [screen mirror](screen-mirror.md). The framing is in `tools/hx_ctl.py`'s docstring; the service is described in [m4/usb-editor.md](../m4/usb-editor.md).

| Request params (key `0x65`) | Action |
| --- | --- |
| nil, `{}`, or a map without `0x6d` | read |
| `{0x6b: setlist 0..7, 0x6d: name}` | rename that setlist, then read |

Rename details:
- Only the first 16 bytes of the name are kept.
- `""` clears a name, so the list shows "Setlist N" again.
- Setlist 0 (setlist 1) is renamed through the stock rename, so HX Edit sees the change.
- Keys may come in any order.
- Values may be a positive fixint or uint8 for `0x6b`, and str (fixstr or str8) or bin8 for `0x6d`.

Reply:
- `{0x66: seq, 0x67: 0, 0x68: [8 x str]}`, setlist 1 first. Each name is a str8 of up to 32 bytes, and an unnamed setlist is `""`.
- A bad request gets the service's error reply, status 255 with `{0x6f: -3}`. That covers a setlist outside 0..7, a name without a setlist, params that aren't a map, or a value that runs past the request.

Example (`tools/hx_ctl.py`):

```
hx_ctl.py setlist-names                 # 1  PRESETS / 2  Gig / 3  ...
hx_ctl.py setlist-names --set 2 Sunday  # rename setlist 3, then list
```

```python
from hx_ctl import HxCtl
with HxCtl() as hx:
    names = hx.setlist_names()          # ['PRESETS', '', 'Gig', '', '', '', '', '']
    hx.rename_setlist(2, 'Sunday')      # -> the 8 names
```

Raw, on the editor stream:
- Request: `{0x66: seq, 0x64: 0x64, 0x65: nil}`, or `0x65: {0x6b: 2, 0x6d: "Sunday"}`.
- `0x65` must be the last key; `hx_ctl` packs it that way.

## What stays untested

- An installed build: whether names and the current setlist survive a power cycle. A RAM run keeps every write in RAM.
- Whether HX Edit backups (.hxb) include setlists 2–8. Names 2–8 are not in them.
