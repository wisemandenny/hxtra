"""src/m4/edit_keep.s, the HX Stomp's module, in unicorn: which block's added knobs each record of HX Edit's whole-preset write
takes, with the records applied in the stock loader's order (issue #488); its hooks in a build. The HX Stomp XL's module and what
the two share are in tests/test_edit_keep.py."""
import struct

import pytest

import features
import patch_menu as pm
import setting_ids
from features import edit_keep as ek
from firmware import branch_target, built_e0, reader

MODS = features.load()
IDS = setting_ids.by_name()

CODE, IMAGE, KIND, MODEL = 0x28e60000, 0x28600000, 0x28610000, 0x28449000
CONTEXT, BLOCK_INFO, PARAM_READ, MEMSET = (va for _, va, _, _ in ek.STOMP.called)
FLOAT, BOOL = 3, 1
FX_LOOP, NOISE_GATE = 141, 123
ENTRY, POSITIONS = 0x122, 20            # the decoded image the blocks are applied from: a record for each grid position
ROW_A, ROW_B = range(1, 9), range(11, 19)


def value(kind, v):
    """A record's value: {u8 type, u32 value}."""
    return bytes([kind]) + (struct.pack('<f', v) if kind == FLOAT else struct.pack('<I', int(v)))


def values(*vs):
    return [value(BOOL if isinstance(v, bool) else FLOAT, v) for v in vs]


def cell(position):
    """The cell the loader names a grid position by: 0..7 row A's, 8..15 row B's."""
    return position - 1 if position < 10 else position - 3


class Keep:
    """edit_keep.s with the block model stubbed: blocks is {position: (preset ID, the first list's values)}, or with a third
    item, the values the read gives past that list when it follows a tempo pair (seen on a unit: one more)."""

    def __init__(self, m4emu, blocks):
        code, self.sym = m4emu.assemble(ek.STOMP.module, MODS, IDS, inc=ek.keep_inc(ek.STOMP))
        self.m = m = m4emu.M4(code, CODE)
        self.blocks = blocks
        self.read = []                  # (position, index) of each value read
        self.counts = {}                # {position: the info's count}, where it is not the list's
        m.stub(CONTEXT, lambda m: m.reg('r0', 0x1234))
        m.stub(MEMSET, lambda m: m.write(m.reg('r0'), bytes([m.reg('r1') & 0xff]) * m.reg('r2')))
        m.stub(BLOCK_INFO, self.info)
        m.stub(PARAM_READ, self.param)

    def info(self, m):
        block = self.blocks.get(m.reg('r1'))
        if block is None:
            return m.reg('r0', -1)
        m.write(m.reg('r2') + 1, struct.pack('<H', block[0]))
        m.write(m.reg('r2') + 0x1c, struct.pack('<I', self.counts.get(m.reg('r1'), len(block[1]))))    # the first list's, as a preset holds it
        m.reg('r0', 0)

    def param(self, m):
        request = m.reg('r2')
        assert m.u32(request) == 0xfffffffe and m.read(request + 8, 1) == b'\0', 'a parameter by its index, in the first list'
        assert m.read(request, 0x30)[8:] == bytes(0x28), 'the request is cleared'
        zero, zero2, follow, one = m.stack_args(4)
        assert (zero, zero2, one) == (0, 0, 1)
        block = self.blocks[m.reg('r1')]
        vals = block[1] + (block[2] if len(block) > 2 and follow else [])
        index = m.u32(request + 4)
        self.read.append((m.reg('r1'), index))
        if index >= len(vals):
            return m.reg('r0', -3)
        m.write(m.reg('r3'), vals[index])
        m.reg('r0', 0)

    def arm(self):
        self.m.call(CODE + self.sym['ek_arm'])

    def disarm(self):
        self.m.call(CODE + self.sym['ek_disarm'])

    def record(self, position):
        return IMAGE + 1 + ENTRY * position

    def image(self, records, plan=True):
        """The decoded image of a preset, {position: (preset ID, its first list's count, values)} or with a fourth item, the
        record's type; then ek_plan as the blocks section's apply is about to run."""
        self.m.write(IMAGE, b'\x5a' + b'\xee' * (ENTRY * POSITIONS))
        self.heads = {}
        for position, (pid, first, vals, *kind) in records.items():
            body = b''.join(vals)
            self.heads[position] = bytes(kind or [6]) + bytes(5) + struct.pack('<I', pid & 0xffffffff) + bytes(6)
            self.m.write(self.record(position), self.heads[position] + bytes([len(vals), first]) + body)
        if plan:
            before = self.m.read(IMAGE, 1 + ENTRY * POSITIONS)
            self.m.call(CODE + self.sym['ek_plan'], 0x1234, 0, IMAGE)
            assert self.m.read(IMAGE, 1 + ENTRY * POSITIONS) == before, 'the plan writes nothing into the image'

    def apply(self, position, kind=6, at=None):
        """The record at a grid position after ek_apply (the loader naming the cell of position at, its own unless given):
        (count, first, values)."""
        self.m.write(KIND, bytes([kind]) + b'\xee' * 3 + struct.pack('<I', cell(position if at is None else at)))
        before = self.m.read(IMAGE, 1 + ENTRY * POSITIONS)
        self.m.call(CODE + self.sym['ek_apply'], MODEL, KIND, self.record(position))
        after = self.m.read(IMAGE, 1 + ENTRY * POSITIONS)
        lo, hi = 1 + ENTRY * position, 1 + ENTRY * (position + 1)
        assert after[:lo] == before[:lo] and after[hi:] == before[hi:], 'no other record is written'
        raw = after[lo:hi]
        assert raw[:0x10] == self.heads[position], 'the record\'s head is kept'
        n = raw[0x10]
        assert raw[0x12 + 5 * n:] == b'\xee' * (ENTRY - 0x12 - 5 * n), 'nothing past the values is written'
        return n, raw[0x11], [raw[0x12 + 5 * i: 0x17 + 5 * i] for i in range(n)]

    def load(self, records):
        """A whole preset written, the records applied as the stock loader does (docs/research/features/edit-keep.md): row B's
        first, each at its own cell and, inside that apply, once more at row A's cell of its column; then row A's."""
        self.image(records)
        got = {}
        for position in sorted(p for p in records if p > 10):
            self.apply(position)
            self.apply(position, at=position - 10)
        for position in sorted(p for p in records if p < 10):
            self.apply(position)
        for position in records:
            lo = self.record(position)
            n, first = self.m.read(lo + 0x10, 2)
            got[position] = (n, first, [self.m.read(lo + 0x12 + 5 * i, 5) for i in range(n)])
        return got

    def write(self, records, order=None):
        """A whole preset written: the plan, then each record applied (in the grid's order, or the positions of order, which
        may repeat: the last result of each)."""
        self.image(records)
        return {position: self.apply(position) for position in (order or sorted(records))}


LOOP = values(0.0, 0.0, 1.0, True, -37.0, 0.3)          # Send, Return, Mix, Gate, Thresh, Decay; Trails is its second list
GATE = values(-41.0, 0.25, 0.0, True)                   # Threshold, Decay, Level, Input SC
TRAILS = values(False)
HX_LOOP = values(0.0, 0.0, 1.0) + TRAILS                # as HX Edit writes them: its own knobs only
HX_GATE = values(-41.0, 0.25, 0.0)


@pytest.fixture
def keep(m4emu):
    k = Keep(m4emu, {1: (FX_LOOP, LOOP), 2: (NOISE_GATE, GATE)})
    k.arm()
    return k


def gate(sc, threshold=-41.0):
    """A Noise Gate's four values as the unit holds them: Threshold, Decay, Level, Input SC."""
    return values(threshold, 0.25, 0.0, sc)


def theirs(had):
    """The records HX Edit writes for the blocks had {position: (preset ID, the unit's first list)}: their stock knobs only."""
    return {p: (pid, 3, vals[:3]) for p, (pid, vals) in had.items()}


def whole(had, second=()):
    """What each record of had holds after a write that kept everything, second being its second list."""
    return {p: (len(vals + list(second)), len(vals), vals + list(second)) for p, (_, vals) in had.items()}


def written(m4emu, had, to=None):
    """The blocks had, noted, then written whole: where they were, or each at to's position for it ({old: new})."""
    k = Keep(m4emu, had)
    k.arm()
    return k.load(theirs({(to or {}).get(p, p): block for p, block in had.items()}))


# ---- the table of issue #488: two gates with the same stock values, nothing moved

@pytest.mark.parametrize('a, b', [(2, 12), (2, 15), (6, 13)], ids=['one column', 'row B further right', 'row B further left'])
@pytest.mark.parametrize('sc_a, sc_b', [(True, False), (False, True), (True, True)], ids=['on-off', 'off-on', 'on-on'])
def test_two_gates_alike_one_on_each_path_keep_their_input_sc(m4emu, a, b, sc_a, sc_b):
    had = {a: (NOISE_GATE, gate(sc_a)), b: (NOISE_GATE, gate(sc_b))}
    assert written(m4emu, had) == whole(had)


@pytest.mark.parametrize('a, b', [(2, 5), (12, 15)], ids=['both on path A', 'both on path B'])
def test_two_gates_alike_on_one_path_keep_their_input_sc(m4emu, a, b):
    had = {a: (NOISE_GATE, gate(True)), b: (NOISE_GATE, gate(False))}
    assert written(m4emu, had) == whole(had)


def test_two_gates_of_different_thresholds_keep_their_input_sc(m4emu):
    had = {2: (NOISE_GATE, gate(True)), 12: (NOISE_GATE, gate(False, -20.0))}
    assert written(m4emu, had) == whole(had)


@pytest.mark.parametrize('sc', [(True, False, True), (False, True, False), (True, True, False)])
@pytest.mark.parametrize('cells', [(1, 4, 14), (3, 13, 16), (11, 13, 16)], ids=['two and one', 'one and two', 'three on path B'])
def test_three_gates_alike_keep_their_input_sc(m4emu, cells, sc):
    had = {p: (NOISE_GATE, gate(on)) for p, on in zip(cells, sc)}
    assert written(m4emu, had) == whole(had)


@pytest.mark.parametrize('on_a, on_b', [(True, False), (False, True), (True, True)], ids=['on-off', 'off-on', 'on-on'])
def test_two_fx_loops_alike_one_on_each_path_keep_their_gates(m4emu, on_a, on_b):
    """The FX Loop's added knobs sit before its second list, Trails. Only the matching is checked here: the unit does not take
    two of the same loop (a second FX Loop L was refused with error -306), so a person cannot meet this case."""
    had = {p: (FX_LOOP, values(0.0, 0.0, 1.0, on, -37.0 if on else -48.0, 0.3)) for p, on in ((3, on_a), (13, on_b))}
    k = Keep(m4emu, had)
    k.arm()
    assert k.load({p: (FX_LOOP, 3, HX_LOOP) for p in had}) == whole(had, TRAILS)


def test_blocks_alike_keep_theirs_when_another_is_dragged_in_front(m4emu):
    one, two = gate(True), gate(False)
    k = Keep(m4emu, {1: (NOISE_GATE, one), 2: (NOISE_GATE, two), 3: (FX_LOOP, LOOP)})
    k.arm()
    assert k.load({1: (FX_LOOP, 3, HX_LOOP), 2: (NOISE_GATE, 3, HX_GATE), 3: (NOISE_GATE, 3, HX_GATE)}) == {
        1: (7, 6, LOOP + TRAILS), 2: (4, 4, one), 3: (4, 4, two)}


@pytest.mark.parametrize('a, b', [(1, 4), (2, 12)], ids=['on one path', 'one on each path'])
def test_two_gates_alike_that_trade_places_are_not_told_apart(m4emu, a, b):
    """The limit: HX Edit's write is then what it is with nothing moved, so the added knobs stay where they were."""
    had = {a: (NOISE_GATE, gate(True)), b: (NOISE_GATE, gate(False))}
    assert written(m4emu, had, to={a: b, b: a}) == {a: (4, 4, gate(True)), b: (4, 4, gate(False))}


def test_a_plan_starts_with_no_marks(m4emu):
    """A rebuild that applies its blocks again, or one that never reached its end, leaves no note given."""
    had = {1: (NOISE_GATE, gate(True)), 12: (NOISE_GATE, gate(False))}
    k = Keep(m4emu, had)
    k.arm()
    assert k.load(theirs({1: had[1]})) == {1: (4, 4, gate(True))}
    assert k.load(theirs(had)) == whole(had), 'the records planned a second time in one write'
    k.m.write(CODE + k.sym['ek_cells'], bytes(range(16)))
    assert k.load({5: (NOISE_GATE, 3, values(-1.0, 0.25, 0.0))}) == {5: (3, 3, values(-1.0, 0.25, 0.0))}, 'stale cells give nothing'
    assert k.load(theirs(had)) == whole(had)


def test_the_plan_and_apply_do_not_call_the_firmware(m4emu):
    """They run inside the parser, with the block model's lock held (and in a preset load the save lock): they call nothing,
    so they wait for no lock."""
    had = {1: (NOISE_GATE, gate(True)), 12: (NOISE_GATE, gate(False))}
    k = Keep(m4emu, had)
    k.arm()
    k.m.log.clear()
    k.load(theirs(had))
    assert k.m.log == []


def test_a_record_with_no_note_is_left_alone(m4emu):
    """A stock knob changed in the write, or a preset that is not the edit buffer's own: the load's defaults, as before."""
    had = {1: (FX_LOOP, LOOP), 2: (NOISE_GATE, GATE)}
    k = Keep(m4emu, had)
    k.arm()
    loop, threshold = values(0.0, 0.0, 0.5) + TRAILS, values(-12.0, 0.25, 0.0)
    assert k.load({1: (FX_LOOP, 3, loop), 2: (NOISE_GATE, 3, threshold)}) == {1: (4, 3, loop), 2: (3, 3, threshold)}


def test_hx_edits_fx_loop_gets_the_gates_knobs_before_its_second_list(keep):
    theirs = values(0.0, 0.0, 1.0) + values(True)       # Send, Return, Mix; Trails turned on in HX Edit
    assert keep.write({1: (FX_LOOP, 3, theirs)}) == {1: (7, 6, LOOP + values(True))}


def test_hx_edits_noise_gate_gets_input_sc(keep):
    assert keep.write({2: (NOISE_GATE, 3, HX_GATE)}) == {2: (4, 4, GATE)}


def test_a_record_no_note_holds_is_left_alone_when_its_cells_note_serves_another(keep):
    """The note serves its own block, which is at another cell now, and the record keeps the defaults the load gives it."""
    theirs = values(-12.0, 0.25, 0.0)
    assert keep.write({2: (NOISE_GATE, 3, theirs), 3: (NOISE_GATE, 3, HX_GATE)}) == {2: (3, 3, theirs), 3: (4, 4, GATE)}


def test_a_record_with_every_knob_is_left_alone(keep):
    theirs = values(-6.0, 0.5, 1.0, False)
    assert keep.write({2: (NOISE_GATE, 4, theirs)}) == {2: (4, 4, theirs)}


def test_nothing_without_the_whole_preset_write(m4emu):
    k = Keep(m4emu, {1: (NOISE_GATE, GATE)})
    assert k.write({1: (NOISE_GATE, 3, HX_GATE)}) == {1: (3, 3, HX_GATE)}, 'a load that is not the whole-preset write'
    k.arm()
    k.disarm()
    assert k.write({1: (NOISE_GATE, 3, HX_GATE)}) == {1: (3, 3, HX_GATE)}, 'after the write'
    k.arm()
    k.image({1: (NOISE_GATE, 3, HX_GATE)}, plan=False)
    assert k.apply(1) == (3, 3, HX_GATE), 'a record applied before the blocks section\'s apply gave it a note'


def test_only_an_effects_record_of_a_model_that_was_there(keep):
    assert keep.write({2: (NOISE_GATE, 3, HX_GATE, 7)}) == {2: (3, 3, HX_GATE)}, 'a record that is not an effect\'s'
    assert keep.write({2: (122, 3, HX_GATE)}) == {2: (3, 3, HX_GATE)}
    assert keep.write({2: (-1, 3, HX_GATE)}) == {2: (3, 3, HX_GATE)}
    assert keep.write({2: (NOISE_GATE | 0x10000, 3, HX_GATE)}) == {2: (3, 3, HX_GATE)}
    keep.image({2: (NOISE_GATE, 3, HX_GATE)})
    assert keep.apply(2, kind=1) == (3, 3, HX_GATE), 'a record applied to what is not an effect\'s cell'
    assert keep.apply(2) == (4, 4, GATE)


def test_a_noted_block_serves_one_record(keep):
    assert keep.write({2: (NOISE_GATE, 3, HX_GATE), 5: (NOISE_GATE, 3, HX_GATE)}) == {2: (4, 4, GATE), 5: (3, 3, HX_GATE)}


def test_two_blocks_of_a_model_that_trade_places_keep_their_own(m4emu):
    first, second = values(-41.0, 0.25, 0.0, True), values(-20.0, 0.5, 0.0, False)
    k = Keep(m4emu, {1: (NOISE_GATE, first), 2: (NOISE_GATE, second)})
    k.arm()
    assert k.write({1: (NOISE_GATE, 3, second[:3]), 2: (NOISE_GATE, 3, first[:3])}) == {1: (4, 4, second), 2: (4, 4, first)}


def test_both_rows_positions_are_noted_and_an_empty_one_is_not(m4emu):
    other = values(-20.0, 0.5, 0.0, False)
    k = Keep(m4emu, {8: (FX_LOOP, LOOP), 11: (NOISE_GATE, GATE), 18: (NOISE_GATE, other)})
    k.arm()
    assert sorted(regs[1] for regs in k.m.calls(BLOCK_INFO)) == list(ROW_A) + list(ROW_B)
    assert k.write({8: (FX_LOOP, 3, HX_LOOP), 11: (NOISE_GATE, 3, other[:3]), 18: (NOISE_GATE, 3, HX_GATE), 3: (122, 3, HX_GATE)}) == {
        8: (7, 6, LOOP + TRAILS), 11: (4, 4, other), 18: (4, 4, GATE), 3: (3, 3, HX_GATE)}


def test_a_second_write_notes_the_blocks_again(keep):
    keep.write({2: (NOISE_GATE, 3, HX_GATE)})
    keep.blocks = {5: (NOISE_GATE, values(-9.0, 0.1, 0.0, False))}
    keep.arm()
    assert keep.write({5: (NOISE_GATE, 3, values(-9.0, 0.1, 0.0)), 1: (FX_LOOP, 3, HX_LOOP)}) == {
        5: (4, 4, values(-9.0, 0.1, 0.0, False)), 1: (4, 3, HX_LOOP)}


def test_blocks_planned_a_second_time_in_one_write_get_their_notes_again(m4emu):
    """A second pass over a write's blocks starts from the notes, not from what the first pass gave: the same records come out,
    also with the blocks elsewhere, where a note still marked as given left the added knobs at their defaults."""
    k = Keep(m4emu, {1: (FX_LOOP, LOOP), 2: (NOISE_GATE, GATE)})
    k.arm()
    for loop, gate in ((1, 2), (1, 2), (4, 7)):
        assert k.write({loop: (FX_LOOP, 3, HX_LOOP), gate: (NOISE_GATE, 3, HX_GATE)}) == {
            loop: (7, 6, LOOP + TRAILS), gate: (4, 4, GATE)}
    assert k.write({2: (FX_LOOP, 3, HX_LOOP)}) == {2: (7, 6, LOOP + TRAILS)}, 'and no cell keeps a note of the pass before'
    assert k.write({1: (NOISE_GATE, 3, values(1.0, 2.0, 3.0))}) == {1: (3, 3, values(1.0, 2.0, 3.0))}


def test_a_record_that_would_grow_past_its_buffer_is_left_alone(m4emu):
    k = Keep(m4emu, {1: (NOISE_GATE, values(*[float(i) for i in range(24)]))})
    k.arm()
    theirs = values(*[float(i) for i in range(40)])
    assert k.write({1: (NOISE_GATE, 3, theirs)}) == {1: (40, 3, theirs)}


# ---- the loader's order: on a unit (2026-12-22) row B's cells are applied before row A's, and a row B record twice (the
# second time at row A's cell of its column)

def test_a_cell_applied_twice_keeps_its_values_and_takes_no_other_blocks_note(m4emu):
    """A second apply of a cell finds its record as the first left it, and the cell's note is still the cell's."""
    upper, lower = values(-41.0, 0.25, 0.0, True), values(-41.0, 0.25, 0.0, False)
    k = Keep(m4emu, {3: (NOISE_GATE, upper), 14: (NOISE_GATE, lower)})
    k.arm()
    assert k.write({3: (NOISE_GATE, 3, HX_GATE), 14: (NOISE_GATE, 3, HX_GATE)}, order=(14, 14, 3)) == {14: (4, 4, lower), 3: (4, 4, upper)}


def test_a_second_rows_block_keeps_its_knobs(m4emu):
    k = Keep(m4emu, {2: (NOISE_GATE, GATE), 14: (FX_LOOP, LOOP)})
    k.arm()
    assert k.write({2: (NOISE_GATE, 3, HX_GATE), 14: (FX_LOOP, 3, HX_LOOP)}, order=(14, 14, 2)) == {14: (7, 6, LOOP + TRAILS), 2: (4, 4, GATE)}


def test_a_second_rows_record_applied_at_its_columns_first_row_cell_is_left_alone(m4emu):
    """Seen on a unit: inside the apply of a second-row record the loader applies the same record at the first-row cell of its
    column (the call at 0x28e0cb66). Until 2026-12-22 that apply took the note of another block of the model, and a first-row
    block of the model of a second-row one lost its added knobs."""
    upper, lower = values(-41.0, 0.25, 0.0, True), values(-20.0, 0.5, 0.0, True)
    k = Keep(m4emu, {7: (NOISE_GATE, upper), 18: (NOISE_GATE, lower)})
    k.arm()
    k.image({7: (NOISE_GATE, 3, upper[:3]), 18: (NOISE_GATE, 3, lower[:3])})
    assert k.apply(18) == (4, 4, lower)
    assert k.apply(18, at=8) == (4, 4, lower)
    assert k.apply(7) == (4, 4, upper)


def test_a_record_with_no_note_takes_none_at_another_cell(m4emu):
    """Both rows of a column with a block of one model (More Blocks), the second row's with no note: its record applied at
    the first row's cell does not take the first row's."""
    k = Keep(m4emu, {4: (NOISE_GATE, GATE)})
    k.arm()
    k.image({4: (NOISE_GATE, 3, HX_GATE), 14: (NOISE_GATE, 3, values(-9.0, 0.25, 0.0))})
    assert k.apply(14) == (3, 3, values(-9.0, 0.25, 0.0))
    assert k.apply(14, at=4) == (3, 3, values(-9.0, 0.25, 0.0))
    assert k.apply(4) == (4, 4, GATE)


@pytest.mark.parametrize('order', [(1, 2, 13), (13, 13, 1, 2), (2, 13, 1), (13, 2, 1, 13, 2, 1)])
def test_the_order_the_cells_are_applied_in_changes_nothing(m4emu, order):
    one, two, three = values(-41.0, 0.25, 0.0, True), values(-41.0, 0.25, 0.0, False), values(-9.0, 0.25, 0.0, True)
    k = Keep(m4emu, {1: (NOISE_GATE, one), 2: (NOISE_GATE, two), 13: (NOISE_GATE, three)})
    k.arm()
    theirs = {1: (NOISE_GATE, 3, one[:3]), 2: (NOISE_GATE, 3, two[:3]), 13: (NOISE_GATE, 3, three[:3])}
    assert k.write(theirs, order=order) == {1: (4, 4, one), 2: (4, 4, two), 13: (4, 4, three)}


def test_sixteen_blocks_each_keep_their_own(m4emu):
    """Both rows full (More Blocks takes such a write over such a preset): sixteen gates of the same stock values, every second
    with Input SC on, in the loader's order: row B's cells, each also at row A's of its column, then row A's."""
    had = {p: (NOISE_GATE, gate(k % 2 == 0)) for k, p in enumerate([*ROW_A, *ROW_B])}
    assert written(m4emu, had) == whole(had)


def test_a_block_whose_values_changed_takes_no_other_blocks(m4emu):
    one, two = values(-41.0, 0.25, 0.0, True), values(-20.0, 0.5, 0.0, False)
    k = Keep(m4emu, {1: (NOISE_GATE, one), 2: (NOISE_GATE, two)})
    k.arm()
    theirs = values(-1.0, 0.25, 0.0)
    assert k.write({4: (NOISE_GATE, 3, theirs), 5: (NOISE_GATE, 3, one[:3])}) == {4: (3, 3, theirs), 5: (4, 4, one)}


# ---- where a block's first list ends

DELAY = values(0.375, 0.48, True, 0.28, 0.2, 0.0, 1.0, 0.272, 0.1, 3.0, 5.0, True)     # a delay's twelve; Trails is its second list
DELAY_ID = 86


def test_the_read_is_asked_not_to_follow_a_tempo_pair_and_ends_with_the_list(m4emu):
    """A unit's own preset written back whole (2026-12-22): the read that follows a tempo pair gave a delay's thirteenth
    value, the record's twelve looked short, one was put in, and the loader dropped the whole preset."""
    k = Keep(m4emu, {13: (DELAY_ID, DELAY, values(False))})
    k.arm()
    assert k.read == [(13, i) for i in range(12)], 'as many reads as the info counts'
    theirs = DELAY + values(False)
    assert k.write({13: (DELAY_ID, 12, theirs)}) == {13: (13, 12, theirs)}


def test_the_added_knobs_are_kept_where_the_read_goes_on_too(m4emu):
    k = Keep(m4emu, {4: (FX_LOOP, LOOP + TRAILS), 5: (DELAY_ID, DELAY + values(False))})
    k.counts.update({4: 6, 5: 12})
    k.arm()
    theirs = DELAY + values(True)
    assert k.write({4: (FX_LOOP, 3, values(0.0, 0.0, 1.0) + values(True)), 5: (DELAY_ID, 12, theirs)}) == {
        4: (7, 6, LOOP + values(True)), 5: (13, 12, theirs)}


def test_a_read_that_fails_before_the_infos_count_ends_the_note(m4emu):
    k = Keep(m4emu, {1: (NOISE_GATE, GATE)})
    k.counts[1] = 9
    k.arm()
    assert k.read == [(1, i) for i in range(5)]
    assert k.write({1: (NOISE_GATE, 3, HX_GATE)}) == {1: (4, 4, GATE)}


def test_a_note_holds_the_first_list_up_to_its_cap(m4emu):
    long = values(*[float(i) for i in range(30)])
    k = Keep(m4emu, {1: (NOISE_GATE, long)})
    k.arm()
    assert k.read == [(1, i) for i in range(24)]
    assert k.write({1: (NOISE_GATE, 20, long[:20])}) == {1: (24, 24, long[:24])}


@pytest.mark.parametrize('extra, grows', [(24, True), (25, False)])
def test_a_record_grows_to_48_values_and_no_further(m4emu, extra, grows):
    note = values(*[float(i) for i in range(24)])
    k = Keep(m4emu, {1: (NOISE_GATE, note)})
    k.arm()
    second = values(*[100.0 + i for i in range(extra)])
    theirs = note[:3] + second
    assert k.write({1: (NOISE_GATE, 3, theirs)}) == {1: (48, 24, note + second) if grows else (len(theirs), 3, theirs)}


# ---- the hooks in a build

@pytest.mark.firmware
@pytest.mark.parametrize('result', [0, -44])
def test_the_notes_are_taken_and_dropped_under_the_block_models_lock(result):
    """The stock 0x28df2038 of a build, run in unicorn: the lock, the notes (a look at each of the 16 cells), the rebuild, and
    the lock given back, with the rebuild's result whether it went through or not, and the caller's registers and stack."""
    pytest.importorskip('unicorn')
    from test_more_blocks import Emu
    e, log, held = Emu(built_e0({})), [], []
    e.stub(CONTEXT, lambda e: e.setreg('r0', 0x1234))
    e.stub(MEMSET, lambda e: None)
    e.stub(BLOCK_INFO, lambda e: (log.append(('look', len(held), e.reg('sp') % 8)), e.setreg('r0', -1)))
    e.stub(0x28e0eb9c, lambda e: held.append(1))
    e.stub(0x28e0eba0, lambda e: held.pop())
    e.stub(ek.STOMP.rebuild, lambda e: (log.append(('rebuild', len(held), e.reg('r0'), e.reg('r1'))), e.setreg('r0', result)))
    kept = {f'r{i}': 0x1000 + i for i in range(4, 12)}
    assert e.call(0x28df2038, 0x28f00000, 0x456, regs=dict(kept)) == result & 0xffffffff
    assert log == [('look', 1, 0)] * 16 + [('rebuild', 1, 0x28f00000, 0x456)] and not held
    assert {r: e.reg(r) for r in kept} == kept


@pytest.mark.firmware
@pytest.mark.parametrize('env', [{}, {'HX_MORE_BLOCKS': '1'}], ids=['alone', 'with More Blocks'])
def test_the_plan_leaves_the_blocks_apply_its_arguments(env):
    """The built call at 0x28deb1d4, which More Blocks chains too: armed, the plan runs before it, and the blocks section's
    apply still gets its four arguments, an aligned stack and the caller's registers."""
    pytest.importorskip('unicorn')
    from test_more_blocks import Emu
    e0 = built_e0(env)
    e, seen = Emu(e0), []
    image = 0x28600000
    e.uc.mem_write(image, bytes(1 + ENTRY * POSITIONS))
    e.stub(ek.STOMP.blocks, lambda e: (seen.append((e.reg('r0'), e.reg('r1'), e.reg('r2'), e.reg('r3'), e.reg('sp') % 8)),
                                      e.setreg('r0', 7)))
    stub = branch_target(ek.STOMP.blocks_call, reader(e0)(ek.STOMP.blocks_call, 4))
    assert stub != ek.STOMP.blocks
    kept = {f'r{i}': 0x1000 + i for i in range(4, 12)}
    assert e.call(stub, 0x28a00000, 1, image, 0x16a9, regs=dict(kept)) == 7
    assert seen == [(0x28a00000, 1, image, 0x16a9, 0)]
    assert {r: e.reg(r) for r in kept} == kept
