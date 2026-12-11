"""Setlists: eight setlists of 126 presets instead of one (src/m4/setlists.s). The Upper Knob's press on Home opens a list of the
eight setlists by name: turn to pick one, press to open its presets (the stock preset list, which the next press closes), ACTION
to rename it. The Save screen's Upper Knob press picks the setlist a preset is saved into (copying it there). The footswitches, the preset scroll and MIDI Program Change stay in the current setlist, as the stock does with its
one; HX Edit's preset load chooses one too, and MIDI CC 32 (0..7: setlist 1..8) the one the next Program Change loads from. The
unit keeps the current setlist over a power cycle (a setting on no menu page). While Setlists is On (from boot, or once turned On in the
menu) the 100 Hz tick creates setlists 2..8 that the unit has no file for, with 126 empty presets, as the stock creates
setlist 1, once a boot and with no preset load; turning it On loads a preset only when the saved setlist is not the current one. Setlist 1's name is the stock one (HX Edit shows it); 2..8 are kept in Globals file 6, which no stock code uses. Home
shows the current setlist as a page with its number, between the preset number and the snapshot camera (with BPM Display's dot at
Right: left of the preset number where the tempo leaves room, else none). Global Settings > Setlists (0xf9), Off by
default: Off, the unit has one setlist as stock (the count 1, setlist 1 loaded, no list, page icon or Save-screen choice, CC 32
ignored), and creates nothing. In every web page build; HX Stomp only (STOMP_ONLY: an HX Stomp XL build leaves it out)."""
import usb_commands
from features import Setting, bpm

FLAG = 'HX_SETLISTS'
TITLE = 'Setlists'
STOMP_ONLY = True
SETTINGS = (     # a label's last line shows on top
    Setting('enabled', b'Setlists', (b'Off', b'On')),
    Setting('current', b'Setlist', tuple(f'Setlist {n}'.encode() for n in range(1, 9)), shown=False),
)

# The setlist count (movs r0, #1; bx lr), read by the librarian and the setlist code: 8 while On, the setlist store's file slots.
COUNT, COUNT_STOCK = 0x28df11a8, bytes.fromhex('0120 7047')
# The count of 1 inlined as min(s, 0) (and.w rD, rN, rN, asr #31) where a setlist indexes its directory, file or current preset:
# ssat rD, #4, rN keeps 0..7. The two at 0x28df11b2 and 0x28df11d4 stay, as they index the one setlist-name record.
CLAMPS = (
    (0x28df1250, '00eae070', '00f30300'),
    (0x28df12c6, '04eae470', '04f30300'),
    (0x28df1478, '00eae070', '00f30300'),
    (0x28df197c, '03eae373', '03f30303'),
    (0x28df19e4, '03eae373', '03f30303'),
    (0x28df1a72, '03eae373', '03f30303'),
    (0x28df232e, '05eae570', '05f30300'),
    (0x28df23f4, '05eae570', '05f30300'),
    (0x28df25c2, '00eae070', '00f30300'),
    (0x28df260a, '06eae676', '06f30306'),
    (0x28df27c4, '00eae070', '00f30300'),
)
# The end of the setlist init (b.w to its tail): where the missing setlists are created, under the directory cache's lock.
INIT_END, INIT_TAIL = 0x28df1f7c, 0x28df0a18
# The preset load (setlist, preset): every footswitch, scroll, Program Change and pending-load caller passes setlist 0, the stock's
# only one; push {r4-r6,lr}; sub sp,#0x18. HX Edit's command 0x14 calls it at 0x28e1b308 with the setlist it was sent, [sp, #0x20],
# after its reply at HX_EDIT_REPLY, which marks it explicit (More Blocks owns the load's call).
LOAD, LOAD_STOCK = 0x28df02fc, bytes.fromhex('70b5 86b0')
HX_EDIT_REPLY, REPLY = 0x28e1b300, 0x28e15e6c
# The MIDI CC handler's call (cc, value): CC 32 goes to the stock default, which ignores it.
CC_CALL, CC_HANDLER = 0x28d9b926, 0x28d9b120
# The Program Change handler: its test of the preset it asks for against the current one (0, preset), then its write of the
# pending load (setlist 0, preset) ended by its CRIT_OUT call: a CC 32 before it sets the setlist of both.
PC_SAME_CALL, SAME_PRESET = 0x28d9b0dc, 0x28df0244
PC_PEND_CALL, CRIT_OUT = 0x28d9b0fa, 0x28e249a8
# Every UI event to its listeners (event), from the key-queue drain task: its 100 Hz tick (class 3) creates setlists 2..8 while On; push {r3-r7,lr}; mov r4,r0
POST, POST_STOCK = 0x28db8830, bytes.fromhex('f8b5 0446')
LED_TICK_CALL, LED_SLEEP = 0x28db7f44, 0x28e24c58                    # the LED task's 1 ms sleep: the setting's poll
NEW_PRESET, NEW_PRESET_TEXT = 0x28e3a8a4, b'New Preset\0'           # an empty preset's name

# The stock UI's other calls with setlist 0 for its one setlist, given the current one. HX Edit's calls of the same functions
# (0x28e1a4a0, 0x28e2110c, 0x28e1bdf4) pass the setlist it asks for and are left alone.
NAME_GET = 0x28df0200                                                 # (setlist, preset, default): b.w 0x28df1248
NAME_CALLS = (0x28dc9a9e, 0x28dc9ab4, 0x28dc9bb0, 0x28dc9bf0,         # the top view's preset names
              0x28dcfc5a)                                             # the preset list's rows
SAVE_NAME_CALLS = (0x28dcac92, 0x28dcacb2, 0x28dcb188)                # the Save screen's, of its chosen setlist
SAVE_CALL, SAVE_PRESET = 0x28dcbc9e, 0x28df0470                       # the Save screen's save, a tail call
# The Save screen (mode 0) saves into a setlist its Upper Knob's press picks (its key listener, which ignores that key), shown in
# front of the name at its location ("S2 New Preset"); it starts as the current one at the screen's enter (its call of the current preset's reference).
SAVE_KEY, SAVE_KEY_STOCK = 0x28dcaddc, bytes.fromhex('30b54368')      # push {r4, r5, lr}; ldr r3, [r0, #4]
SAVE_ENTER_CALL, GET_CUR_REF = 0x28dcb2a2, 0x28df0248
DNAME_CALLS, NAME_SET = (0x28dcacc6, 0x28dcb18c), 0x28dc5fb8       # the text of the name at its location
# The save then loads the preset it saved (0x28df15a4): of the setlist it was given, not the current one.
SAVED_LOAD_CALL = 0x28df15cc
SWAP_CALLS, SWAP_PRESETS = (0x28dcfdbc, 0x28dcff16), 0x28df05c4       # the preset list's Knob 1 reorder

# The preset list (view 8, object 0x2812b42c), which opens as the setlist list: the Home view's request for it, its rows, knob
# labels, turn, key and tick listeners, and its panel's listener (ACTION); each prologue is movable.
OPEN_CALL, SET_VIEW = 0x28dc865c, 0x28d96320
POPULATE, POPULATE_STOCK = 0x28dcfc30, bytes.fromhex('2de9f047')      # push.w {r4-r10, lr}
LABELS, LABELS_STOCK = 0x28dcfa3c, bytes.fromhex('f0b583b0')          # push {r4-r7, lr}; sub sp, #0xc
TURN, TURN_STOCK = 0x28dcfd5c, bytes.fromhex('f0b54768')              # push {r4-r7, lr}; ldr r7, [r0, #4]
KEY, KEY_STOCK = 0x28dcfa00, bytes.fromhex('4268012a')                # ldr r2, [r0, #4]; cmp r2, #1
VTICK, VTICK_STOCK = 0x28dcf9e4, bytes.fromhex('91f85a09')            # ldrb.w r0, [r1, #0x95a]
ACTION, ACTION_STOCK = 0x28dd0338, bytes.fromhex('30b54368')          # push {r4, r5, lr}; ldr r3, [r0, #4]
# HX Edit's editor service: command usb_commands' 'setlists' reads the eight names, or renames one (src/m4/setlists.s).
REGISTER_ALL_CALL, REGISTER_ALL = 0x28d96adc, 0x28e1661c       # the boot's call of the editor's command registrations
CMD = usb_commands.by_feature()['setlists']
# The Save screen's OK: cmp r3, #3; bhi (no stock mode above 3), then the modes' table; mode 4 renames a setlist.
SAVE_OK, SAVE_OK_STOCK = 0x28dcae7a, bytes.fromhex('032bb6d8')
TOP_PAINT_LIT, TOP_PAINT = 0x28d96d90, 0x28dca359                     # the top view's paint: the setlist page icon (a sheet with its digit)
# BPM Display's dot at Right takes the icon's place: left of the preset number where the tempo leaves room, else hidden (sl_where)
BPM_MODULE = 'src/m4/bpm.s'
LEFT_FITS, LEFT_FITS_NO_X = (b'S', b'Off'), (b'M', b'L')


def place_inc(has_bpm):
    """place.inc: SL_BPM; with BPM Display, Dot Position's Right, the Font Size masks and the stock " X" flag's getter."""
    if not has_bpm:
        return '.equ SL_BPM, 0\n'
    values = {s.key: s.values for s in bpm.SETTINGS}
    left, no_x = (sum(1 << values['font'].index(v) for v in sizes) for sizes in (LEFT_FITS, LEFT_FITS_NO_X))
    return (f'.equ SL_BPM, 1\n.equ SL_DOT_RIGHT, {values["dot"].index(b"Right")}\n.equ SL_FONTS_LEFT, {left:#x}\n'
            f'.equ SL_FONTS_LEFT_NO_X, {no_x:#x}\n.equ SL_EXTERNAL, {bpm.STOMP.external:#x}\n')


def apply(p):
    count = p.own_entry(COUNT, COUNT_STOCK, 'the setlist count')
    for va, stock, new in CLAMPS:
        p.expect(va, bytes.fromhex(stock), 'a setlist clamp')
        p.put(va, bytes.fromhex(new), 'a setlist clamp')
    p.expect(NEW_PRESET, NEW_PRESET_TEXT, 'the empty preset name')
    hook = p.own_entry(LOAD, LOAD_STOCK, 'the preset load')
    hooks = {name: p.own_entry(fn, stock, what) for name, fn, stock, what in (
        ('POPULATE', POPULATE, POPULATE_STOCK, "the preset list's rows"),
        ('LABELS', LABELS, LABELS_STOCK, "the preset list's knob labels"),
        ('TURN', TURN, TURN_STOCK, "the preset list's turn listener"),
        ('KEY', KEY, KEY_STOCK, "the preset list's key listener"),
        ('VTICK', VTICK, VTICK_STOCK, "the preset list's tick listener"),
        ('ACTION', ACTION, ACTION_STOCK, "the preset list panel's listener"),
        ('SAVE_KEY', SAVE_KEY, SAVE_KEY_STOCK, "the Save screen's key listener"))}
    save_ok = p.own_entry(SAVE_OK, SAVE_OK_STOCK, "the Save screen's OK")
    inc = f'.equ STOCK_LOAD, {hook.stock | 1:#x}\n' + ''.join(
        f'.equ {name}_STOCK, {h.stock | 1:#x}\n' for name, h in hooks.items())
    m = p.module('src/m4/setlists.s', inc={'load.inc': inc, 'usb.inc': usb_commands.inc('setlists'),
                                           'place.inc': place_inc(BPM_MODULE in p.modules)})
    hook.to(m['sl_load'])
    count.to(m['sl_count'])
    p.own_call(HX_EDIT_REPLY, REPLY, "HX Edit's preset select reply", m['sl_hx_edit'])
    p.own_call(PC_SAME_CALL, SAME_PRESET, "Program Change's current-preset test", m['sl_pc_same'])
    p.own_call(PC_PEND_CALL, CRIT_OUT, "Program Change's pending load", m['sl_pc'])
    p.own_call(INIT_END, INIT_TAIL, 'the end of the setlist init', m['sl_boot'])
    p.chain_bl(CC_CALL, CC_HANDLER, before=m['sl_cc'])
    p.chain_entry(POST, POST_STOCK, before=m['sl_post'])
    p.chain_bl(LED_TICK_CALL, LED_SLEEP, after=m['sl_tick'])
    for site in NAME_CALLS:
        p.own_call(site, NAME_GET, 'a preset name of the current setlist', m['sl_name_cur'])
    for site in SAVE_NAME_CALLS:
        p.own_call(site, NAME_GET, "a preset name of the Save screen's setlist", m['sl_name_dest'])
    p.own_call(SAVE_CALL, SAVE_PRESET, "the Save screen's save", m['sl_save_dest'])
    p.own_call(SAVE_ENTER_CALL, GET_CUR_REF, "the Save screen's enter", m['sl_save_enter'])
    for site in DNAME_CALLS:
        p.own_call(site, NAME_SET, "the Save screen's name at its location", m['sl_dname'])
    p.own_call(SAVED_LOAD_CALL, LOAD, 'the load of a saved preset', m['sl_load_exact'])
    for site in SWAP_CALLS:
        p.own_call(site, SWAP_PRESETS, "the preset list's reorder", m['sl_swap_cur'])
    p.own_call(OPEN_CALL, SET_VIEW, "Home's Upper Knob press", m['sl_open'])
    for name, sym in (('POPULATE', 'sl_populate'), ('LABELS', 'sl_labels'), ('TURN', 'sl_turn'), ('KEY', 'sl_key'),
                      ('VTICK', 'sl_vtick'), ('ACTION', 'sl_action'), ('SAVE_KEY', 'sl_save_key')):
        hooks[name].to(m[sym])
    save_ok.to(m['sl_save_ok'])
    p.chain_bl(REGISTER_ALL_CALL, REGISTER_ALL, after=m['sl_usb_register'])
    p.chain_ptr(TOP_PAINT_LIT, TOP_PAINT, after=m['sl_top'])
