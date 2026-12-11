"""tools/features/setlists.py and src/m4/setlists.s: the handlers in unicorn (tests/m4emu.py) against stubbed firmware: the preset
load's current and explicit setlists, CC 32 and Program Change, the tick's poll of the Setlists and Setlist settings, the creation of
missing setlists, and the stock behaviour while Setlists is Off."""
import re
import struct

import pytest

import features
import image_store
import patch_menu as pm
import setting_ids
from features import bpm, setlists as sl
from firmware import stock_entry

MODS = features.load()
IDS = setting_ids.by_name()
ID = IDS['setlists.current']
EN_ID = IDS['setlists.enabled']
DOT_ID, FONT_ID = IDS['bpm.dot'], IDS['bpm.font']
EXTERNAL = 0x28d9685c                                     # the stock flag BPM Display adds " X" for
MOD = 0x28e60000
GET_VALUE, VIRT_SET, STOCK_LOAD = 0x28e1f844, 0x28700400, 0x28700600
CUR = 0x2822a2e4
LOCK, UNLOCK, LOAD_SETLIST, MEMSET, STRCPY = 0x28e24c00, 0x28e24bb0, 0x28df0dbc, 0x28e24b78, 0x28daad94
WRITE_FLAG, WRITE_SETLIST, INIT_TAIL = 0x28df331c, 0x28def69c, 0x28df0a18
GET_REF, BUSY, CRIT_IN, CRIT_OUT, KICK = 0x28df024c, 0x28d95fbc, 0x28e24a90, 0x28e249a8, 0x28d96800
PEND_SET, PEND_SLOT, PEND_FLAG = 0x281ccaf8, 0x281ccaf4, 0x281ccb7f
# the stock preset list functions past their moved prologues, as stubs
HOOKED = {'POPULATE': 0x28700700, 'LABELS': 0x28700710, 'TURN': 0x28700720, 'KEY': 0x28700730, 'VTICK': 0x28700740,
          'ACTION': 0x28700750, 'SAVE_KEY': 0x28700760}
INC = f'.equ STOCK_LOAD, {STOCK_LOAD | 1:#x}\n' + ''.join(f'.equ {k}_STOCK, {v | 1:#x}\n' for k, v in HOOKED.items())
NAME_GET, SAVE_PRESET, SWAP = 0x28df1248, 0x28df0470, 0x28df05c4
STRLEN, STRNCPY, MEMCPY = 0x28daad1c, 0x28daadb0, 0x28e24c78
WLOCK, WUNLOCK, LIST_TEXT, LIST_SEL, ROW_FMT = 0x28e24970, 0x28e24ae8, 0x28e24c88, 0x28e24a38, 0x28d968c4
RECT_VIS, IMG_VIS, TEXT_VIS, TEXT_SET, REDRAW = 0x28e24b00, 0x28e24a98, 0x28e24bc8, 0x28e24bc0, 0x28db8508
SET_VIEW, SET_PANEL, PANEL_IS, GET_CUR_REF = 0x28d96320, 0x28d9638c, 0x28d96148, 0x28df0248
RENAME_STOCK, WRITE_DIR, READ_FILE, PARSE_DIR = 0x28df11c4, 0x28def790, 0x28def62c, 0x28def588
SAVE_OK_TABLE, SAVE_OK_NONE, SAVE_OK_BACK = 0x28dcae7e, 0x28dcadec, 0x28dcaf7a
STOCK_NAME, SAVE_VIEW, VIEW = 0x2822a2ec, 0x2812be04, 0x28810000
LOC_TEXT, LOC_SET, NAME_SET = 0x28dd0454, 0x28dc5f20, 0x28dc5fb8
REPLY, SAME_PRESET = 0x28e15e6c, 0x28df0244
SAVE_STATE = 0x28830000                                   # the Save screen's key and turn listeners' state: [+0] the view
_code = {}


def cstr(m, va, n=64):
    return bytes(m.read(va, n)).split(b'\0')[0]


class Setlists:
    def __init__(self, m4emu, current=0, slot=41, busy=0, missing=(), enabled=1, made=1, has_bpm=True):
        if has_bpm not in _code:
            _code[has_bpm] = m4emu.assemble('src/m4/setlists.s', MODS, IDS, virt_set=VIRT_SET, inc={
                'load.inc': INC, 'usb.inc': '.equ CMD, 0x64' + chr(10), 'place.inc': sl.place_inc(has_bpm)})
        code, self.sym = _code[has_bpm]
        self.m = m = m4emu.M4(code, MOD)
        self.value, self.missing, self.enabled = None, set(missing), enabled
        self.bpm, self.external = {}, 0                   # BPM Display's settings by ID (unset: its defaults), the " X" flag
        m.u32(self.at('sl_data') + 0xc, enabled)
        m.u32(self.at('sl_data') + 0x10, made)
        m.u32(CUR, current)
        m.stub(GET_VALUE, self._get)
        m.stub(VIRT_SET, lambda m: (setattr(self, 'value', m.reg('r1')), m.reg('r0', 0)))
        m.stub(STOCK_LOAD)
        m.stub(GET_REF, lambda m: (m.u32(m.reg('r0'), current), m.u32(m.reg('r0') + 4, slot), m.reg('r0', 0)))
        m.stub(BUSY, lambda m: m.reg('r0', busy))
        m.stub(EXTERNAL, lambda m: m.reg('r0', self.external))
        for fn in (CRIT_IN, CRIT_OUT, KICK, REPLY, SAME_PRESET, LOCK, UNLOCK, INIT_TAIL, NAME_GET, SAVE_PRESET, SWAP, WLOCK, WUNLOCK,
                   LIST_SEL, RECT_VIS, IMG_VIS, TEXT_VIS, REDRAW, SET_VIEW, SET_PANEL, RENAME_STOCK, WRITE_DIR,
                   PARSE_DIR, *HOOKED.values()):
            m.stub(fn)
        for fn in (SAVE_OK_TABLE, SAVE_OK_NONE, SAVE_OK_BACK):   # code in the Save screen's OK, which returns from it
            m.stub(fn, lambda m: m.reg('lr', m4emu.RETURN | 1))
        m.stub(MEMSET, lambda m: m.write(m.reg('r0'), bytes([m.reg('r1') & 0xff]) * m.reg('r2')))
        m.stub(MEMCPY, lambda m: m.write(m.reg('r0'), m.read(m.reg('r1'), m.reg('r2'))))
        m.stub(STRNCPY, lambda m: m.write(m.reg('r0'), cstr(m, m.reg('r1'))[:m.reg('r2')].ljust(m.reg('r2'), b'\0')))
        m.stub(STRLEN, lambda m: m.reg('r0', len(cstr(m, m.reg('r0')))))
        m.stub(ROW_FMT, lambda m: m.write(m.reg('r1'), cstr(m, m.reg('r0')) + b'\0'))
        self.texts = []
        m.stub(LIST_TEXT, lambda m: self.texts.append((m.reg('r0') - VIEW, m.reg('r1'), cstr(m, m.reg('r2')))))
        self.sets = []
        m.stub(TEXT_SET, lambda m: self.sets.append((m.reg('r0') - SAVE_VIEW, cstr(m, m.reg('r1'))[:m.reg('r2')])))
        m.write(0x28e3c000, b'12A\0')
        m.stub(LOC_TEXT, lambda m: m.reg('r0', 0x28e3c000))
        self.locs = []
        m.stub(NAME_SET, lambda m: self.locs.append(cstr(m, m.reg('r0'))))
        self.panel = 1
        m.stub(PANEL_IS, lambda m: m.reg('r0', self.panel))
        self.ref = 50
        m.stub(GET_CUR_REF, lambda m: m.u32(m.reg('r1'), self.ref))
        self.read = -7
        m.stub(READ_FILE, lambda m: m.reg('r0', self.read & 0xffffffff))
        m.stub(LOAD_SETLIST, lambda m: m.reg('r0', (-7 & 0xffffffff) if m.reg('r0') in self.missing else 0))
        m.stub(STRCPY, lambda m: m.write(m.reg('r0'), bytes(m.read(m.reg('r1'), 16)).split(b'\0')[0] + b'\0'))
        m.stub(WRITE_FLAG, lambda m: m.reg('r0', 0x5a))
        self.writes = []
        m.stub(WRITE_SETLIST, self._write)
        m.write(0x28e3a8a4, b'New Preset\0')

    def _get(self, m):
        if m.reg('r0') == EN_ID:
            m.write(m.reg('r1'), struct.pack('<BxxxI', 2, self.enabled))
            m.reg('r0', 0)
            return
        if m.reg('r0') in (DOT_ID, FONT_ID):
            value = self.bpm.get(m.reg('r0'))
            if value is None:
                m.reg('r0', -3 & 0xffffffff)
            else:
                m.write(m.reg('r1'), struct.pack('<BxxxI', 2, value))
                m.reg('r0', 0)
            return
        if self.value is None:
            m.reg('r0', -3 & 0xffffffff)
            return
        m.write(m.reg('r1'), struct.pack('<BxxxI', 2, self.value))
        m.reg('r0', 0)

    def _write(self, m):
        d = 0x2822d2d0
        first, last = m.u32(d), m.u32(d + 0x24 * 125)
        name = bytes(m.read(d + 4, 16)).split(b'\0')[0]
        self.writes.append((m.reg('r0'), m.reg('r1'), m.reg('r2'), m.reg('r3'), m.stack_args(5), first, last, name))

    def at(self, sym):
        return MOD + self.sym[sym]

    def data(self, i):
        return self.m.u32(self.at('sl_data') + 4 * i)

    def loads(self):
        return [(r[0], r[1]) for at, r in self.m.log if at == STOCK_LOAD]

    def ui(self):
        return tuple(self.m.read(self.at('sl_ui'), 4)) + (self.m.u32(self.at('sl_ui') + 4),)

    def set_ui(self, mode, sel, top, refresh=0, target=0):
        self.m.write(self.at('sl_ui'), bytes([mode, sel, top, refresh]))
        self.m.u32(self.at('sl_ui') + 4, target)

    def name(self, n, text):
        self.m.write(self.at('sl_names') + 0x24 * n + 4, text + b'\0')

    def event(self, control, kind, value=0):
        ev = 0x28820000
        self.m.write(ev, bytes([0, control, 0, 0]))
        self.m.u32(ev + 4, kind if value == 0 else value)
        return ev

    def queued(self):
        return self.m.u32(PEND_SET), self.m.u32(PEND_SLOT), self.m.read(PEND_FLAG, 1)[0]


def test_load_of_setlist_0_is_the_current_setlist(m4emu):
    s = Setlists(m4emu, current=3)
    s.m.call(s.at('sl_load'), 0, 5)
    assert s.loads() == [(3, 5)]
    assert s.data(2) == 0, 'not an explicit choice'


def test_explicit_load_is_that_setlist_and_is_noted(m4emu):
    s = Setlists(m4emu, current=3)
    s.m.call(s.at('sl_load'), 0x100, 7)
    s.m.call(s.at('sl_load'), 0x106, 8)
    assert s.loads() == [(0, 7), (6, 8)]
    assert s.data(2) == 7


def test_hx_edit_load_is_explicit_even_for_setlist_1(m4emu):
    s = Setlists(m4emu, current=3)
    sp = 0x28f00000
    s.m.u32(sp + 0x20, 0), s.m.u32(sp + 0x24, 9)
    s.m.call(s.at('sl_hx_edit'), 1, 2, 3, 4)
    assert s.m.calls(REPLY)[0][:4] == (1, 2, 3, 4), 'the reply as it was'
    assert s.m.u32(sp + 0x20) == 0x100 and s.m.u32(sp + 0x24) == 9
    s.m.call(s.at('sl_load'), 0x100, 9)
    assert s.loads() == [(0, 9)]
    assert s.data(2) == 1


def test_other_setlists_pass_through(m4emu):
    s = Setlists(m4emu, current=3)
    s.m.call(s.at('sl_load'), 5, 1)
    assert s.loads() == [(5, 1)] and s.data(2) == 0


def program_change(s, preset):
    """The stock Program Change's calls around its pending load: the current-preset test, then the write and CRIT_OUT."""
    s.m.call(s.at('sl_pc_same'), 0, preset)
    s.m.u32(PEND_SET, 0), s.m.u32(PEND_SLOT, preset)
    s.m.reg('r0', 0x77)
    s.m.call(s.at('sl_pc'), 0x77)
    assert s.m.calls(CRIT_OUT)[-1][0] == 0x77, 'CRIT_OUT keeps its r0'


def test_cc32_sets_the_setlist_of_the_next_program_change(m4emu):
    s = Setlists(m4emu, current=0, slot=41)
    s.m.call(s.at('sl_cc'), 32, 2)
    assert s.queued() == (0, 0, 0), 'no load of its own'
    program_change(s, 7)
    assert s.m.calls(SAME_PRESET)[-1][:2] == (2, 7), "tested against setlist 3's preset 8"
    assert s.queued()[:2] == (0x102, 7)
    program_change(s, 8)
    assert s.m.calls(SAME_PRESET)[-1][:2] == (0, 8) and s.queued()[:2] == (0, 8), 'once: the next one is the current setlist'


def test_program_change_alone_stays_in_the_current_setlist(m4emu):
    s = Setlists(m4emu, current=4)
    program_change(s, 3)
    assert s.m.calls(SAME_PRESET)[-1][:2] == (4, 3) and s.queued()[:2] == (0, 3)


def test_cc32_out_of_range_other_ccs_and_off_do_nothing(m4emu):
    for cc, val, enabled in ((32, 8, 1), (7, 1, 1), (69, 2, 1), (32, 1, 0)):
        s = Setlists(m4emu, enabled=enabled)
        s.m.call(s.at('sl_cc'), cc, val)
        assert s.data(5) == 0, (cc, val, enabled)


def test_tick_waits_then_polls(m4emu):
    s = Setlists(m4emu, current=0)
    s.value = 4
    for _ in range(10):
        s.m.call(s.at('sl_tick'))
    assert s.queued() == (0, 0, 0) and s.data(0) == 10
    s.m.u32(s.at('sl_data'), 3000 + 49)
    s.m.call(s.at('sl_tick'))
    assert s.queued() == (0x104, 41, 1), 'the saved setting is followed at the first poll'
    assert s.data(1) == 4 and s.data(0) == 3000


def test_poll_follows_a_changed_setting_once(m4emu):
    s = Setlists(m4emu, current=0)
    s.value = 0
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0, 0, 0) and s.data(1) == 0, 'setting 1 while in setlist 1: nothing to load'
    s.value = 5
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0x105, 41, 1)
    s.m.write(PEND_FLAG, b'\0')
    s.m.call(s.at('sl_poll'))
    assert s.queued()[2] == 0, 'followed once'


def test_poll_retries_while_busy(m4emu):
    s = Setlists(m4emu, current=0, busy=1)
    s.value = 2
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0, 0, 0) and s.data(1) == 0xff


def test_poll_stores_an_explicit_choice_in_the_setting(m4emu):
    s = Setlists(m4emu, current=0)
    s.value = 0
    s.m.call(s.at('sl_explicit'), 3, 9)
    s.m.call(s.at('sl_poll'))
    assert s.value == 3 and s.data(1) == 3 and s.data(2) == 0
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0, 0, 0), 'no load back to the old setting'


def test_the_first_explicit_load_while_on_creates_only_missing_setlists(m4emu):
    s = Setlists(m4emu, missing={1, 4, 7}, made=0)
    s.m.call(s.at('sl_boot'))
    assert s.writes == [], 'nothing at boot'
    s.m.log.clear()
    s.m.call(s.at('sl_load'), 0x100, 3)
    assert [w[4][0] for w in s.writes] == [1, 4, 7]
    for w in s.writes:
        n = w[4][0]
        assert w[:4] == (0x2822d2d0, 0, 126, 1)
        assert w[4][1:4] == [0x2822e508, 0x804, 0x5a] and w[4][4] == 0
        assert (w[5], w[6], w[7]) == (n * 126, n * 126 + 125, b'New Preset')
    assert s.m.u32(0x2822d2cc) == 0x7e
    tail = [at for at, _ in s.m.log]
    assert tail[0] == LOCK and tail[-2:] == [UNLOCK, STOCK_LOAD] and s.loads() == [(0, 3)]
    assert s.data(4) == 1
    s.writes.clear()
    s.m.call(s.at('sl_load'), 0x102, 3)
    assert s.writes == [] and s.m.calls(LOAD_SETLIST) and len(s.m.calls(LOAD_SETLIST)) == 7, 'once a boot'


def test_off_creates_nothing(m4emu):
    s = Setlists(m4emu, missing={1, 4, 7}, made=0, enabled=0)
    s.m.call(s.at('sl_explicit'), 0, 3)
    assert s.writes == [] and s.m.calls(LOAD_SETLIST) == []


def test_off_is_one_setlist(m4emu):
    s = Setlists(m4emu, current=0, enabled=0)
    assert s.m.call(s.at('sl_count')) == 1
    for setlist in (0, 0x100, 0x103, 5):
        s.m.call(s.at('sl_load'), setlist, 9)
    assert s.loads() == [(0, 9)] * 4 and s.data(2) == 0
    s.m.call(s.at('sl_open'), VIEW)
    assert s.ui()[0] == 0 and len(s.m.calls(SET_VIEW)) == 1, 'Home opens the stock preset list'
    s.m.call(s.at('sl_dname'), 0x28e3a8a4)
    assert s.locs == [b'New Preset'], 'no setlist before the name'
    save_screen(s)
    s.m.call(s.at('sl_save_key'), s.event(3, 1), SAVE_STATE)
    assert s.m.calls(HOOKED['SAVE_KEY']) and s.m.u32(s.at('sl_dest')) == 0
    s = Setlists(m4emu, enabled=1)
    assert s.m.call(s.at('sl_count')) == 8


def test_turning_on_loads_the_setting_and_off_goes_back_to_setlist_1(m4emu):
    s = Setlists(m4emu, current=0, slot=41, enabled=0)
    s.value = 0
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0, 0, 0), 'Off and in setlist 1: nothing'
    s.enabled = 1
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0, 0, 0) and s.data(3) == 1 and s.data(1) == 0, 'On in setlist 1, saved 1: no reload'
    s.m.u32(CUR, 2)
    s.enabled = 0
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0x100, 41, 1) and s.data(3) == 0
    s.m.call(s.at('sl_explicit'), 0, 41)
    s.m.call(s.at('sl_poll'))
    assert s.value == 0 and s.data(2) == 0, 'Off: an explicit load is not stored'


def test_turning_on_or_off_while_busy_retries(m4emu):
    s = Setlists(m4emu, current=2, busy=1, enabled=1)
    s.value = 2
    s.enabled = 0
    s.m.call(s.at('sl_poll'))
    assert s.data(3) == 1, 'still On: tried again next poll'
    s = Setlists(m4emu, busy=1, enabled=0)
    s.value = 2
    s.enabled = 1
    s.m.call(s.at('sl_poll'))
    assert s.data(3) == 1 and s.data(1) == 0xff, 'On, its load of setlist 3 tried again next poll'


def test_turning_on_with_another_saved_setlist_loads_it(m4emu):
    s = Setlists(m4emu, current=0, slot=41, enabled=0)
    s.value = 3
    s.enabled = 1
    s.m.call(s.at('sl_poll'))
    assert s.queued() == (0x103, 41, 1) and s.data(1) == 3


def test_the_ui_tick_creates_missing_setlists_once_while_on(m4emu):
    ev = 0x28820000
    s = Setlists(m4emu, missing={2, 5}, made=0, enabled=0)
    s.m.write(ev, bytes([3]))
    s.m.call(s.at('sl_post'), ev)
    assert s.writes == [], 'Off: nothing'
    s.m.u32(s.at('sl_data') + 0xc, 1)
    s.m.write(ev, bytes([1]))
    s.m.call(s.at('sl_post'), ev)
    assert s.writes == [], 'not a tick'
    s.m.write(ev, bytes([3]))
    assert s.m.call(s.at('sl_post'), ev) == ev, 'the event is kept for the stock post'
    assert [w[4][0] for w in s.writes] == [2, 5] and s.data(4) == 1 and s.loads() == []
    s.writes.clear()
    s.m.call(s.at('sl_post'), ev)
    assert s.writes == [] and len(s.m.calls(LOAD_SETLIST)) == 7, 'once a boot'


def test_sites_are_stock(m4emu):
    import firmware  # noqa: F401  (the stock checks run in the firmware tests)
    assert sl.LOAD_STOCK == bytes.fromhex('70b586b0')


def test_stock_ui_calls_take_the_current_setlist(m4emu):
    s = Setlists(m4emu, current=3)
    s.m.call(s.at('sl_name_cur'), 0, 5, 0x28e3a8a4)
    s.m.u32(0x28800000, 0), s.m.u32(0x28800004, 4), s.m.u32(0x28800010, 0), s.m.u32(0x28800014, 5)
    s.m.call(s.at('sl_swap_cur'), 0x28800000, 0x28800010)
    assert s.m.calls(NAME_GET) == [(3, 5, 0x28e3a8a4, s.m.calls(NAME_GET)[0][3])]
    assert [s.m.u32(a) for a in (0x28800000, 0x28800004, 0x28800010, 0x28800014)] == [3, 4, 3, 5]
    assert s.m.calls(SWAP)[0][:2] == (0x28800000, 0x28800010)


def test_home_press_opens_the_setlist_list_on_the_current_setlist(m4emu):
    for current, top in ((0, 0), (2, 1), (5, 4), (7, 4)):
        s = Setlists(m4emu, current=current)
        s.m.call(s.at('sl_open'), 8)
        assert s.m.calls(SET_VIEW)[0][0] == 8
        assert s.ui()[:4] == (1, current, top, 0), current


def test_the_list_shows_four_setlists_by_name(m4emu):
    s = Setlists(m4emu)
    s.m.write(STOCK_NAME, b'Rock\0')
    s.name(2, b'Jazz')
    s.set_ui(1, 2, 0)
    s.m.call(s.at('sl_populate'), VIEW)
    assert s.texts == [(0x84, 0, b'1'), (0xb4, 0, b'Rock'), (0x84, 1, b'2'), (0xb4, 1, b'Setlist 2'),
                     (0x84, 2, b'3'), (0xb4, 2, b'Jazz'), (0x84, 3, b'4'), (0xb4, 3, b'Setlist 4')]
    assert [(r[0] - VIEW, r[1]) for r in s.m.calls(LIST_SEL)] == [(0x84, 2), (0xb4, 2)]
    assert [r[2] for r in s.m.calls(ROW_FMT)] == [3, 3, 2, 3], 'the highlighted row'
    assert s.m.calls(HOOKED['POPULATE']) == []
    s.set_ui(0, 0, 0)
    s.m.call(s.at('sl_populate'), VIEW)
    assert len(s.m.calls(HOOKED['POPULATE'])) == 1, 'the preset list, in its own mode'


def test_upper_knob_turn_moves_and_scrolls(m4emu):
    s = Setlists(m4emu)
    s.set_ui(1, 3, 0)
    s.m.call(s.at('sl_turn'), s.event(3, 0, 1), VIEW)
    assert s.ui()[:3] == (1, 4, 1)
    assert s.m.calls(REDRAW)[0][:2] == (1, 0)
    s.set_ui(1, 7, 4)
    s.m.call(s.at('sl_turn'), s.event(3, 0, 1), VIEW)
    assert s.ui()[:3] == (1, 7, 4), 'no wrap past setlist 8'
    s.set_ui(1, 0, 0)
    s.m.call(s.at('sl_turn'), s.event(3, 0, -1), VIEW)
    assert s.ui()[:3] == (1, 0, 0), 'none before setlist 1'
    s.set_ui(1, 4, 4)
    s.m.call(s.at('sl_turn'), s.event(3, 0, -1), VIEW)
    assert s.ui()[:3] == (1, 3, 3)
    s.m.call(s.at('sl_turn'), s.event(0, 0, 1), VIEW)
    assert s.ui()[:3] == (1, 3, 3) and s.m.calls(HOOKED['TURN']) == [], 'Knob 1 (reorder) does nothing here'
    s.set_ui(0, 3, 3)
    s.m.call(s.at('sl_turn'), s.event(3, 0, 1), VIEW)
    assert len(s.m.calls(HOOKED['TURN'])) == 1


def test_press_on_another_setlist_loads_its_first_preset(m4emu):
    s = Setlists(m4emu, current=1)
    s.set_ui(1, 4, 1)
    s.m.call(s.at('sl_key'), s.event(3, 1), VIEW)
    assert s.queued() == (0x104, 0, 1)
    assert s.ui() == (0, 4, 1, 1, 4), 'back to presets, which follow once setlist 5 loads'
    assert s.m.u32(VIEW + 0x95c) == 0 and s.m.read(VIEW + 0x958, 2) == b'\0\0'
    assert [r[0] for r in s.m.calls(HOOKED['POPULATE'])] == [VIEW]
    assert [r[0] for r in s.m.calls(HOOKED['LABELS'])] == [VIEW]


def test_press_on_the_current_setlist_shows_its_presets(m4emu):
    s = Setlists(m4emu, current=4)
    s.ref = 50
    s.set_ui(1, 4, 1)
    s.m.call(s.at('sl_key'), s.event(4, 1), VIEW)
    assert s.queued() == (0, 0, 0)
    assert s.ui()[0] == 0 and s.ui()[3] == 0
    assert s.m.u32(VIEW + 0x95c) == 50 and tuple(s.m.read(VIEW + 0x958, 2)) == (2, 48)


def test_press_while_a_load_is_queued_keeps_the_list(m4emu):
    s = Setlists(m4emu, current=1, busy=1)
    s.set_ui(1, 4, 1)
    s.m.call(s.at('sl_key'), s.event(3, 1), VIEW)
    assert s.ui()[0] == 1 and s.m.calls(HOOKED['POPULATE']) == []


def test_presets_follow_the_chosen_setlist_once_loaded(m4emu):
    s = Setlists(m4emu, current=1)
    s.set_ui(0, 4, 1, refresh=1, target=4)
    s.m.call(s.at('sl_vtick'), 0, VIEW)
    assert s.m.calls(HOOKED['POPULATE']) == [] and len(s.m.calls(HOOKED['VTICK'])) == 1
    s.m.u32(CUR, 4)
    s.ref = 0
    s.m.call(s.at('sl_vtick'), 0, VIEW)
    assert [r[0] for r in s.m.calls(HOOKED['POPULATE'])] == [VIEW] and s.ui()[3] == 0
    assert s.m.calls(HOOKED['VTICK'])[-1][1] == VIEW, 'the stock tick still runs, with its view'


def test_action_renames_the_highlighted_setlist_in_the_save_screen(m4emu):
    s = Setlists(m4emu)
    s.name(2, b'Jazz')
    s.set_ui(1, 2, 0)
    s.m.call(s.at('sl_action'), s.event(6, 1), 0x28830000)
    assert s.m.calls(SET_VIEW) == [], 'on the release'
    s.m.call(s.at('sl_action'), s.event(6, 2), 0x28830000)
    assert s.m.read(SAVE_VIEW + 0x24, 1)[0] == 4 and s.m.read(SAVE_VIEW + 0x28, 1)[0] == 2
    assert s.m.read(SAVE_VIEW + 0x624, 16) == b'Jazz'.ljust(16, b'\0')
    sets = s.sets
    assert sets[0] == (0x4c, b'Rename Setlist')
    assert sets[1:5] == [(0xa4, b'J'), (0xd4, b'a'), (0x104, b'z'), (0x134, b'z')] and len(sets) == 17
    assert s.m.calls(SET_VIEW)[0][0] == 4 and s.m.calls(SET_PANEL)[0][0] == 6
    s.set_ui(0, 2, 0)
    s.m.call(s.at('sl_action'), s.event(6, 2), 0x28830000)
    assert len(s.m.calls(HOOKED['ACTION'])) == 1


def test_ok_saves_the_name_of_setlists_2_to_8_in_their_file(m4emu):
    s = Setlists(m4emu)
    s.m.write(SAVE_VIEW + 0x24, bytes([4]))
    s.m.write(SAVE_VIEW + 0x28, bytes([3]))
    s.m.write(SAVE_VIEW + 0x624, b'Ballads  '.ljust(16, b' '))
    s.m.reg('r3', 4)
    s.m.call(s.at('sl_save_ok'), SAVE_VIEW, 0, 0)
    w = s.m.calls(WRITE_DIR)
    assert w and w[0][:4] == (s.at('sl_names'), 8, 0, 6)
    entry = s.at('sl_names') + 3 * 0x24
    assert s.m.u32(entry) == 3 and cstr(s.m, entry + 4) == b'Ballads'
    assert len(s.m.calls(SAVE_OK_BACK)) == 1 and s.m.calls(RENAME_STOCK) == []


def test_ok_renames_setlist_1_in_the_stock_record(m4emu):
    s = Setlists(m4emu)
    s.m.write(SAVE_VIEW + 0x28, bytes([0]))
    s.m.write(SAVE_VIEW + 0x624, b'Main Set'.ljust(16, b' '))
    s.m.stub(RENAME_STOCK, lambda m: setattr(s, 'renamed', (m.reg('r0'), cstr(m, m.reg('r1')))))
    s.m.reg('r3', 4)
    s.m.call(s.at('sl_save_ok'), SAVE_VIEW, 0, 0)
    assert s.renamed == (0, b'Main Set') and s.m.calls(WRITE_DIR) == []


def test_ok_of_the_stock_modes_is_stock(m4emu):
    for mode, to in ((0, SAVE_OK_TABLE), (3, SAVE_OK_TABLE), (5, SAVE_OK_NONE)):
        s = Setlists(m4emu)
        s.m.reg('r3', mode)
        s.m.call(s.at('sl_save_ok'), SAVE_VIEW, 0, 0)
        assert len(s.m.calls(to)) == 1 and s.m.calls(WRITE_DIR) == [], mode


def test_boot_reads_the_names_file(m4emu):
    s = Setlists(m4emu)
    s.read = 0x40
    s.m.call(s.at('sl_boot'))
    r = s.m.calls(READ_FILE)
    assert r and r[0][:4] == (0, 6, 0x2822a2bc, 0x10)
    p = s.m.calls(PARSE_DIR)
    assert p and p[0][:3] == (s.at('sl_rbuf'), 0x200, 0x28df0c0d)
    assert [s.m.u32(s.at('sl_names') + 0x24 * i) for i in range(9)] == list(range(9))
    s = Setlists(m4emu)
    s.m.call(s.at('sl_boot'))
    assert s.m.calls(PARSE_DIR) == [], 'no file yet: the default names'


def save_screen(s, mode=0, page=0, slot=7):
    s.m.u32(SAVE_STATE, SAVE_VIEW)
    s.m.write(SAVE_STATE + 0xa, bytes([page]))
    s.m.u32(SAVE_STATE + 0x14, slot)
    s.m.write(SAVE_VIEW + 0x24, bytes([mode]))


def test_save_screen_saves_into_the_current_setlist_until_a_press(m4emu):
    s = Setlists(m4emu, current=2)
    s.m.call(s.at('sl_save_enter'), 0, 0x28800000, 0)
    assert s.m.calls(GET_CUR_REF)[0][:3] == (0, 0x28800000, 0)
    s.m.call(s.at('sl_name_dest'), 0, 5, 0x28e3a8a4)
    s.m.call(s.at('sl_save_dest'), 0, 7, 0x28800100)
    assert s.m.calls(NAME_GET)[0][:2] == (2, 5)
    assert s.m.calls(SAVE_PRESET)[0][:3] == (2, 7, 0x28800100)
    s.m.write(0x28800200, b'Big Mad\0')
    s.m.call(s.at('sl_dname'), 0x28800200)
    assert s.locs == [b'S3 Big Mad']


def test_upper_knob_press_picks_the_next_setlist_and_wraps(m4emu):
    s = Setlists(m4emu, current=6)
    s.m.call(s.at('sl_save_enter'), 0, 0x28800000, 0)
    save_screen(s)
    s.m.stub(NAME_GET, lambda m: m.reg('r0', 0x28e3a8a4))
    for _ in range(3):
        s.m.call(s.at('sl_save_key'), s.event(3, 1), SAVE_STATE)
    assert s.locs == [b'S8 New Preset', b'S1 New Preset', b'S2 New Preset']
    got = [c[:2] for c in s.m.calls(NAME_GET)]
    assert [c for i, c in enumerate(got) if i == 0 or got[i - 1] != c] == [(7, 7), (0, 7), (1, 7)]
    assert s.m.calls(HOOKED['SAVE_KEY']) == [] and len(s.m.calls(REDRAW)) == 3
    s.m.call(s.at('sl_save_dest'), 0, 7, 0x28800100)
    assert s.m.calls(SAVE_PRESET)[0][:2] == (1, 7)
    s.m.call(s.at('sl_save_enter'), 0, 0x28800000, 0)
    s.m.call(s.at('sl_save_dest'), 0, 7, 0x28800100)
    assert s.m.calls(SAVE_PRESET)[1][:2] == (6, 7), 'a new Save screen starts on the current setlist'


def test_other_save_screen_keys_and_modes_are_stock(m4emu):
    s = Setlists(m4emu, current=0)
    s.m.call(s.at('sl_save_enter'), 0, 0x28800000, 0)
    for mode, page, control, kind in ((0, 0, 3, 2), (0, 0, 2, 1), (0, 1, 3, 1), (1, 0, 3, 1), (4, 0, 3, 1)):
        save_screen(s, mode, page)
        s.m.call(s.at('sl_save_key'), s.event(control, kind), SAVE_STATE)
    assert len(s.m.calls(HOOKED['SAVE_KEY'])) == 5 and s.locs == []
    s.m.call(s.at('sl_save_dest'), 0, 7, 0x28800100)
    assert s.m.calls(SAVE_PRESET)[0][:2] == (0, 7)


def test_the_saved_preset_loads_from_its_setlist(m4emu):
    s = Setlists(m4emu, current=3)
    s.m.call(s.at('sl_load_exact'), 0, 9)
    assert s.loads() == [(0, 9)] and s.data(2) == 1, 'setlist 1, noted for the setting'


USB_REGISTER, USB_REPLY = 0x28e165f0, 0x28e15b30
STREAM, REQ, REQ_BYTES = 0x28840000, 0x28841000, 0x28842000


def usb(s, params, seq=0x1234):
    """Run the names command with these params (the MessagePack bytes after the request's 0x65 key); -> (r0, reply or None)."""
    import msgpack
    body = msgpack.packb({0x66: seq, 0x64: 0x64}, use_bin_type=False)[:-0] + b'\x65'
    head = bytes([0x83]) + body[1:]
    blob = head + params
    s.m.write(REQ_BYTES, blob)
    s.m.u32(REQ, REQ_BYTES)
    s.m.u32(REQ + 4, len(blob))
    s.m.u32(REQ + 8, len(head))
    s.m.write(REQ + 0xc, struct.pack('<H', seq))
    if not hasattr(s, 'replies'):
        s.replies = []
        s.m.stub(USB_REPLY, lambda m: (s.replies.append((m.reg('r0'), m.reg('r1'), m.reg('r2'),
                                                         bytes(m.read(m.reg('r3'), m.stack_args(1)[0])))), m.reg('r0', 0)))
    replies = s.replies
    del replies[:]
    r0 = s.m.call(s.at('sl_usb_cmd'), STREAM, REQ)
    return (r0 if r0 < 0x80000000 else r0 - (1 << 32)), (replies[0] if replies else None)


def names_of(reply):
    import msgpack
    assert reply[:3] == (STREAM, 0x1234, 0)
    return msgpack.unpackb(reply[3], raw=True)


def test_usb_names_command_registers_at_boot(m4emu):
    s = Setlists(m4emu)
    s.m.stub(USB_REGISTER)
    s.m.call(s.at('sl_usb_register'))
    cmd, row = s.m.calls(USB_REGISTER)[0][:2]
    assert cmd == 0x64


def test_usb_read_returns_all_eight_names(m4emu):
    s = Setlists(m4emu)
    s.m.write(STOCK_NAME, b'PRESETS\0')
    s.name(2, b'Gig Set')
    s.name(7, b'X' * 32)
    for params in (b'\xc0', b'\x80', b'\x81\x6b\x02'):
        r0, rep = usb(s, params)
        assert r0 == 0
        assert names_of(rep) == [b'PRESETS', b'', b'Gig Set', b'', b'', b'', b'', b'X' * 32]
    r0, rep = usb(s, b'')
    assert names_of(rep)[0] == b'PRESETS', 'no params at all'


def test_usb_rename_setlist_then_read(m4emu):
    s = Setlists(m4emu)
    s.m.write(STOCK_NAME, b'PRESETS\0')
    import msgpack
    r0, rep = usb(s, msgpack.packb({0x6b: 3, 0x6d: 'Sunday Worship Set!'}, use_bin_type=False))
    assert r0 == 0
    assert names_of(rep)[3] == b'Sunday Worship S', '16 characters kept'
    w = s.m.calls(WRITE_DIR)
    assert len(w) == 1 and w[0][1:4] == (8, 0, 6)
    r0, rep = usb(s, msgpack.packb({0x6d: '', 0x6b: 3}, use_bin_type=False))
    assert names_of(rep)[3] == b'', 'cleared, keys in any order'


def test_usb_rename_setlist_1_uses_the_stock_record(m4emu):
    s = Setlists(m4emu)
    import msgpack
    r0, rep = usb(s, msgpack.packb({0x6b: 0, 0x6d: 'Main'}, use_bin_type=False))
    assert r0 == 0
    assert s.m.calls(RENAME_STOCK)[0][0] == 0
    assert cstr(s.m, s.m.calls(RENAME_STOCK)[0][1]) == b'Main'


def test_usb_bad_requests_get_the_error_reply(m4emu):
    s = Setlists(m4emu)
    import msgpack
    for params in (msgpack.packb({0x6b: 8, 0x6d: 'x'}), msgpack.packb({0x6d: 'x'}), b'\x92\x01\x02',
                   b'\x82\x6b\x01\x6d\xa5ab'):
        r0, rep = usb(s, params)
        assert r0 == -3 and rep is None, params
    assert s.m.calls(WRITE_DIR) == [] and s.m.calls(RENAME_STOCK) == []


# ---- the setlist tag left of the preset number (sl_top, after the top view's paint)
PNUM, FILL, DRAW_TEXT, FB = 0x2812ab10, 0x100017e8, 0x28db7aa4, 0x28850000


def top(s, width, visible=1, top_y=237, height=35):
    m = s.m
    m.write(PNUM + 0x2a, bytes([visible]))
    m.u32(PNUM + 0xc, top_y)
    m.u32(PNUM + 0x10, width)
    m.u32(PNUM + 0x14, height)
    if not hasattr(s, 'drawn'):
        s.drawn = []
        m.stub(FILL, lambda m: s.drawn.append(('fill', m.reg('r1'), m.reg('r2'), m.reg('r3'), *m.stack_args(3))))
        m.stub(DRAW_TEXT, lambda m: s.drawn.append(('text', cstr(m, m.reg('r1')), m.reg('r2'), m.reg('r3'), *m.stack_args(5))))
    del s.drawn[:]
    m.call(s.at('sl_top'), FB, 0x2812aae0)
    assert all(c[0] == FB for at, c in m.log if at in (FILL, DRAW_TEXT))
    return list(s.drawn)


SHEET_X = 210                       # the sheet's left: centred between the preset number and the snapshot camera


def sheet(digit, x=None, y=202, X=SHEET_X):
    """What sl_top draws for setlist digit at left X: erased, the sheet's grey edge and black inside, its top right corner folded, the digit."""
    g, top, fx = 0x838583, y + 34, X + 32
    x = X + 13 if x is None else x
    fold = []
    for k in range(8):
        fold.append(('fill', fx + k, top - k, 1, 1, g, 0))
        if k < 7:
            fold.append(('fill', fx + k + 1, top - k, 7 - k, 1, 0, 0))
    return [('fill', X, y, 40, 35, 0, 0), ('fill', X, y, 40, 35, g, 0), ('fill', X + 1, y + 1, 38, 33, 0, 0), *fold,
            ('fill', fx, y + 27, 1, 8, g, 0), ('fill', fx, y + 27, 8, 1, g, 0),
            ('text', digit, 1, x, y + 2, 2, 0xffffff, 0, 1)]


def test_tag_is_a_sheet_with_the_setlist_right_of_the_preset_number_level_with_it(m4emu):
    s = Setlists(m4emu, current=3)
    # at x 210 whatever the number's width, clear of BPM Display's tempo at the left; its bottom the number's, 237 - 35; the digit's ink rows 3..18 of the sheet
    assert top(s, 60) == sheet(b'4')
    assert top(s, 80) == sheet(b'4')


def test_tag_follows_the_current_setlist(m4emu):
    s = Setlists(m4emu, current=7)
    assert top(s, 60)[-1][1] == b'8'
    s.m.u32(CUR, 0)
    assert top(s, 60) == sheet(b'1', x=SHEET_X + 16), 'a 1 is 8 px wide, centred too'


def test_no_tag_while_the_number_is_hidden(m4emu):
    s = Setlists(m4emu, current=1)
    top(s, 60)
    assert top(s, 60, visible=0) == [('fill', SHEET_X, 202, 40, 35, 0, 0)]
    assert top(s, 60, visible=0) == []
    assert top(s, 60)[-1][1] == b'2'


# ---- the tag's place with BPM Display's dot (sl_where): Dot Position Right takes x 210, so the tag goes left of the preset number
LEFT_X = 70                         # 5 px past the widest tempo that leaves room (L "200" inks to x 64), 6 px before the number (x 116)
BPM = {s.key: s.values for s in bpm.SETTINGS}
DOT = {v: i for i, v in enumerate(BPM['dot'])}
FONT = {v: i for i, v in enumerate(BPM['font'])}


def with_bpm(s, dot, font=None, external=0):
    s.bpm = {DOT_ID: DOT[dot]}
    if font is not None:
        s.bpm[FONT_ID] = FONT[font]
    s.external = external


def test_tag_stays_at_210_with_the_dot_left_off_or_both(m4emu):
    s = Setlists(m4emu, current=3)
    assert top(s, 60) == sheet(b'4'), 'the defaults: dot Left'
    for dot in (b'Left', b'Off', b'Both'):  # Both: until it is removed
        with_bpm(s, dot, b'XL', external=1)
        assert top(s, 60) == sheet(b'4'), dot


def test_tag_goes_left_with_the_dot_right_where_the_tempo_leaves_room(m4emu):
    for font, external in ((b'S', 0), (b'S', 1), (b'Off', 1), (b'M', 0), (b'L', 0)):
        s = Setlists(m4emu, current=3)
        with_bpm(s, b'Right', font, external)
        assert top(s, 60) == sheet(b'4', X=LEFT_X), (font, external)
        assert s.m.u32(s.at('sl_tag') + 20) == 0, 'nothing erased: no Home paint owed'


def test_tag_hides_with_the_dot_right_where_the_tempo_reaches_it(m4emu):
    for font, external in ((b'XL', 0), (b'XL', 1), (b'M', 1), (b'L', 1)):
        s = Setlists(m4emu, current=3)
        with_bpm(s, b'Right', font, external)
        assert top(s, 60) == [], (font, external)


def test_without_bpm_display_the_tag_stays_at_210(m4emu):
    s = Setlists(m4emu, current=3, has_bpm=False)
    with_bpm(s, b'Right', b'XL', external=1)
    assert top(s, 60) == sheet(b'4')
    assert s.m.calls(EXTERNAL) == [] and not [r for r in s.m.calls(GET_VALUE) if r[0] in (DOT_ID, FONT_ID)]


def test_a_moved_tag_erases_its_old_place_first(m4emu):
    s = Setlists(m4emu, current=3)
    top(s, 60)
    with_bpm(s, b'Right', b'L')
    assert top(s, 60) == [('fill', SHEET_X, 202, 40, 35, 0, 0), *sheet(b'4', X=LEFT_X)]
    assert s.m.u32(s.at('sl_tag') + 20) == 0, 'the erase at 210 is clear of the tempo'
    with_bpm(s, b'Left')
    assert top(s, 60) == [('fill', LEFT_X, 202, 40, 35, 0, 0), *sheet(b'4')]
    assert s.m.u32(s.at('sl_tag') + 20) == 1, 'the erase on the left may cut the tempo: a Home paint owed'


def test_x_appearing_hides_the_left_tag_and_the_tempo_is_repainted(m4emu):
    s = Setlists(m4emu, current=3)
    with_bpm(s, b'Right', b'L')
    top(s, 60)
    s.m.call(s.at('sl_follow'))
    assert s.m.calls(REDRAW) == [], 'the place unchanged: no repaint'
    s.external = 1
    s.m.call(s.at('sl_follow'))
    assert [r[:2] for r in s.m.calls(REDRAW)] == [(1, 1)], 'no top view paint follows " X": both lists, the tempo first'
    s.m.call(s.at('sl_follow'))
    assert len(s.m.calls(REDRAW)) == 1, 'asked once'
    assert top(s, 60) == [('fill', LEFT_X, 202, 40, 35, 0, 0)]
    s.m.log.clear()
    s.m.call(s.at('sl_follow'))
    assert [r[:2] for r in s.m.calls(REDRAW)] == [(0, 1)], 'the Home paint the erase owes the tempo'
    s.m.log.clear()
    s.m.call(s.at('sl_follow'))
    assert s.m.calls(REDRAW) == []


def test_x_going_brings_the_left_tag_back(m4emu):
    s = Setlists(m4emu, current=3)
    with_bpm(s, b'Right', b'M', external=1)
    assert top(s, 60) == []
    s.external = 0
    s.m.call(s.at('sl_follow'))
    assert [r[:2] for r in s.m.calls(REDRAW)] == [(1, 1)], 'the tempo without " X" painted before the tag'
    assert top(s, 60) == sheet(b'4', X=LEFT_X)


def test_nothing_to_follow_while_the_number_hides_the_tag_or_before_a_paint(m4emu):
    s = Setlists(m4emu, current=3)
    with_bpm(s, b'Right', b'L')
    s.m.call(s.at('sl_follow'))
    top(s, 60, visible=0)
    s.external = 1
    s.m.call(s.at('sl_follow'))
    assert s.m.calls(REDRAW) == []


def test_the_poll_follows_the_tag(m4emu):
    s = Setlists(m4emu, current=3)
    with_bpm(s, b'Right', b'L')
    top(s, 60)
    s.external = 1
    s.m.u32(s.at('sl_data'), 3000 + 49)
    s.m.call(s.at('sl_tick'))
    assert [r[:2] for r in s.m.calls(REDRAW)][:1] == [(1, 1)]


def ink(e7, e8, font, text):
    """The last column of text's ink, from its left edge: glyph widths and the font's spacing, as the text widget measures."""
    count, table = image_store.font(e7, font)
    spacing = struct.unpack_from('<I', e7, image_store.record(e7, font) + 20)[0]
    x, last = 0, None
    for c in text:
        h, w, item = image_store.glyph(e7, table, ord(c))
        off, _ = image_store.item(e8, item)
        px = struct.unpack_from(f'<{w * h}H', e8, off)
        cols = [i for i in range(w) if any(px[i * h:(i + 1) * h])]
        last = x + cols[-1] if cols else last
        x += w + spacing
    return last


@pytest.mark.firmware
def test_left_x_clears_the_tempo_and_the_preset_number():
    e7, e8 = stock_entry(7), stock_entry(8)
    names = (b'hx21_boldFont', b'hx21_regularFont', b'hx28_boldFont', b'hx28_lightFont', b'hx35_boldFont', b'hx41_lightFont')
    numbers = re.search(r'bpm_fonts:.*\n\s*\.byte ([\d, ]+)', open(f'{pm.ROOT}/src/m4/bpm.s').read()).group(1)
    fonts = [int(n) for n in numbers.split(',')]                  # Font Size's values as font numbers; 0: Off
    tempos = [str(t) for t in range(20, 241)]
    for size, number in zip(BPM['font'], fonts):
        if number == 0:
            continue
        plain = max(ink(e7, e8, names[number], t) for t in tempos)
        x = plain if number == 4 else max(ink(e7, e8, names[number], t + ' X') for t in tempos)   # 35 Bold has no " X"
        right = 2 + (plain if size in sl.LEFT_FITS_NO_X else x)   # the tempo widget's left at x 2
        if size in sl.LEFT_FITS + sl.LEFT_FITS_NO_X:
            assert right + 1 < LEFT_X, (size, right)
            if size in sl.LEFT_FITS_NO_X:
                assert 2 + x + 1 >= LEFT_X, (size, 'needs no " X" only when " X" reaches the tag')
        else:
            assert 2 + plain + 1 >= LEFT_X, (size, 'hidden only when the tempo reaches the tag')
    presets = [f'{b:02d}{c}' for b in range(1, 43) for c in 'ABC'] + [f'{n:03d}' for n in range(126)]
    left = min(160 - (ink(e7, e8, names[4], n) + 2) // 2 for n in presets)  # anchor 7 centres it on x 160; either rounding
    assert LEFT_X + 40 < left, left
