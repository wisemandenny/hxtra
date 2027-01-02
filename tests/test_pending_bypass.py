"""More snapshots and stock's pending bypass toggles: the locks of the listener that runs them.

An EXP on/off assignment driven back leaves its toggle pending (the controllers' lists 10..19), and the listener 0x28d9480c runs
it: CT (the controllers' lock), then D (the DSP model's) for the block. The controller setter and select take D first. A task
that holds D and wants CT while that listener runs deadlocks with it (seen on a unit with a diagnostic screen, 01/01/2027: a
save, whose flips select under D). Others take CT first and then D (the editor's assignment command 0x25), so no single order
suits both. The built listener waits only for D, holding none of the locks it takes, and takes CT and the settings' lock only
if free or its own; else it lets D go and runs the toggle on a later run.
Here the stock code and the built image run in unicorn as black boxes, with the ROM's mutex as two tasks share it."""
import struct

import pytest

pytest.importorskip('unicorn', reason='no unicorn (pip install unicorn)')
from unicorn import UC_HOOK_CODE, arm_const as A, Uc  # noqa: E402

import m4emu  # noqa: E402
import patch_amp as pa  # noqa: E402
from firmware import built_e0, reader, stock_e0  # noqa: E402

pytestmark = pytest.mark.firmware

LIT = 0x28d96d74                    # the listener's pointer, as the boot registers it
SETTER, EXP_CHECK = 0x28dde408, 0x28ddeb60          # stock's drive of a controller, and select's read of a block's under D
CTRLS, CT, MODEL = 0x28125d30, 0x28125d34, 0x28460000
D = MODEL + 8
SETTINGS = 0x2845ee88                               # the settings getter's and writers' lock
THREE, NAMES = (D, CT, SETTINGS), ('D', 'CT', 'settings')    # what stock's listener takes, in the built order
LISTENERS = 0x281f5d8c                              # the listeners' lock, held around a listener's call
SELF = 0x28e24b60                   # the ROM's current task, as the image reaches it
ROM_DATA = (0x10080000, 0x10000)
CURRENT_TASK, TCB = 0x1008107c, 0x28472000      # the ROM's pointer to the task running, and a task whose id is IDS['key']
IDS = {'key': 0x9d5e1088, 'save': 0x9d5e2088}
EDITOR, REQ = 0x28e1e004, 0x28471000        # the editor's command 0x25 and a request for it
WAITS_FOR_TIME = 0x30               # in an assignment's node: its toggle has a wait time
LOCK, UNLOCK, DSP_LOCK, DSP_UNLOCK = 0x28e24c00, 0x28e24bb0, 0x28e07844, 0x28e0785c
EVENT, BLOCK = 0x28470000, 3
STACKS = {'key': m4emu.STACK_TOP, 'save': m4emu.STACK_TOP - 0x8000}
SAVE = 0x28ef0000                   # a save as the screen showed it: D from above, then select's read of the block's controller


def f32(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


class Unit:
    """The image in unicorn with a task per name: the mutexes are recursive with an owner, and a task that would wait stops."""

    def __init__(self, e0, real_rom=False):
        uc = Uc(m4emu.unicorn.UC_ARCH_ARM, m4emu.unicorn.UC_MODE_THUMB | m4emu.unicorn.UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M4)
        for base, size in (m4emu.RAM, m4emu.ROM):
            uc.mem_map(base, size)
        uc.mem_map(0, 0x10000)
        if real_rom:
            uc.mem_map(*ROM_DATA)
        for _, poff, slen, dst, _ in pa._parse_e0_segments(e0):
            if m4emu.RAM[0] <= dst < sum(m4emu.RAM) or real_rom and m4emu.ROM[0] <= dst < sum(ROM_DATA):
                uc.mem_write(dst, e0[poff:poff + slen])
        uc.reg_write(A.UC_ARM_REG_C1_C0_2, 0xf << 20)
        uc.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        self.uc, self.owner, self.log, self.task, self.waits, self.parked = uc, {}, [], None, {}, {}
        self.stop_before, self.masked = None, []
        if real_rom:
            self.u32(CURRENT_TASK, TCB)
        else:
            # only the ROM's mutex is stood in for: stock's DSP lock and unlock run, and take the mutex their argument names
            for fn, f in ((LOCK, lambda: self._lock(self.reg('r0'))), (UNLOCK, lambda: self._unlock(self.reg('r0')))):
                uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, f: f(), f, begin=fn, end=fn)
            uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, d: self._return(IDS[self.task]), begin=SELF, end=SELF)
            uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, d: self._return(0), begin=0x10000000, end=0x1000ffff)
        self.u32(0x28449e78, MODEL)
        self.u32(0x2843ebb8, 2)
        self.u32(MODEL + 0x10, 2)
        code = struct.pack('<2H', 0xb510, 0x2000) + _bl(SAVE + 4, DSP_LOCK) + _mov32(SAVE + 8, 0, CTRLS) + struct.pack('<H', 0x2103) \
            + _bl(SAVE + 18, EXP_CHECK) + struct.pack('<H', 0x2000) + _bl(SAVE + 24, DSP_UNLOCK) + struct.pack('<H', 0xbd10)
        uc.mem_write(SAVE, code)

    def reg(self, n, value=None):
        r = getattr(A, f'UC_ARM_REG_{n.upper()}')
        if value is None:
            return self.uc.reg_read(r)
        self.uc.reg_write(r, value & 0xffffffff)

    def u32(self, va, value=None):
        if value is None:
            return struct.unpack('<I', self.uc.mem_read(va, 4))[0]
        self.uc.mem_write(va, struct.pack('<I', value))

    def _return(self, r0):
        self.reg('r0', r0)
        self.reg('pc', self.reg('lr'))

    def _lock(self, mutex):
        if mutex == self.stop_before:                       # not taken: the task is put aside just before
            self.stop_before = None
            self.uc.emu_stop()
            return
        owner, n = self.owner.get(mutex, (None, 0))
        if owner not in (None, self.task):
            self.waits[self.task] = mutex
            self.uc.emu_stop()
            return
        self._own(mutex, self.task, n + 1)
        self.log.append((self.task, 'lock', mutex))
        self.masked.append((mutex, self.reg('primask')))
        self._return(1)

    def _unlock(self, mutex):
        owner, n = self.owner.get(mutex, (None, 0))
        assert owner in (None, self.task), f'{self.task} lets go a lock of {owner}'
        if owner:                   # the setter lets CT go once more than this counted; of a free mutex it changes nothing here
            self._own(mutex, owner if n > 1 else None, n - 1)
        self._return(1)

    def _own(self, mutex, task, n):
        """The owner and the depth, in the words the ROM's mutex keeps them in too."""
        self.owner[mutex] = (task, n) if task else (None, 0)
        self.u32(mutex, IDS[task] if task else 0)
        self.u32(mutex + 4, n if task else 0)

    def hold(self, task, mutex):
        self._own(mutex, task, 1)

    def let_go(self, mutex):
        self._own(mutex, None, 0)

    def free(self):
        return all(owner is None for owner, _ in self.owner.values())

    def run(self, task, fn=None, args=(), until=None):
        """Starts fn in task, or resumes it; True when it returned, False when it waits or is about to take the mutex until."""
        self.task = task
        if fn is None:
            self.uc.context_restore(self.parked.pop(task))
            fn = self.reg('pc')
            self.waits.pop(task, None)
        else:
            for i, a in enumerate(args):
                self.reg(f'r{i}', a)
            self.reg('sp', STACKS[task])
            self.reg('lr', m4emu.RETURN | 1)
        self.stop_before = until
        self.uc.emu_start(fn | 1, m4emu.RETURN, count=m4emu.STEPS)
        if self.reg('pc') == m4emu.RETURN:
            return True
        self.parked[task] = self.uc.context_save()
        return False

    def assignment(self):
        """The controllers' lists, empty, and an on/off of block 3 on EXP 1."""
        for c in range(24):
            head = CTRLS + 0xc + 8 * c
            self.u32(head, head)
            self.u32(head + 4, head)
        for i in range(64):
            self.uc.mem_write(CTRLS + 0xac + 0x48 * i + 0x44, b'\x40')
        node, head = CTRLS + 0xac, CTRLS + 0xc + 8
        for off, v in ((0, head), (4, head), (0x10, 1), (0x2c, BLOCK)):
            self.u32(node + off, v)
        self.uc.mem_write(node + 0x28, b'\x02')
        self.uc.mem_write(node + 0x44, b'\x00')
        self.u32(head, node)
        self.u32(head + 4, node)

    def pending(self):
        return [c for c in range(10, 20) if self.u32(CTRLS + 0xc + 8 * c) != CTRLS + 0xc + 8 * c]

    def drive(self, task, x):
        return self.run(task, SETTER, (CTRLS, 1, 0, f32(x)))

    def listener(self):
        return self.u32(LIT) & ~1


def _mov32(_, rd, value):
    out = b''
    for op, v in ((0xf240, value & 0xffff), (0xf2c0, value >> 16)):         # movw, movt
        out += struct.pack('<2H', op | (v >> 11 & 1) << 10 | v >> 12, (v >> 8 & 7) << 12 | rd << 8 | v & 0xff)
    return out


def _bl(site, target):
    off = target - (site + 4)
    s = (off >> 24) & 1
    j1, j2 = (~((off >> 23) ^ s)) & 1, (~((off >> 22) ^ s)) & 1
    return struct.pack('<2H', 0xf000 | s << 10 | (off >> 12) & 0x3ff, 0xd000 | j1 << 13 | j2 << 11 | (off >> 1) & 0x7ff)


@pytest.fixture(scope='module', params=['stock', 'built'])
def image(request):
    return request.param, stock_e0() if request.param == 'stock' else built_e0({'HX_MORE_SNAPSHOTS': '1'})


def toggle_pending(e0):
    u = Unit(e0)
    u.assignment()
    assert u.drive('key', 1.0) and u.drive('key', 0.0)
    assert u.pending() == [11], 'driven back, the on/off waits in list 11'
    u.log.clear()
    return u


def two_tasks(u, other, args, about_to_take=CT):
    """The other task up to where it holds one lock and is about to take the next; then the listener; then each as it can.
    -> who still waits."""
    assert not u.run('save', other, args, until=about_to_take), 'put aside just before its second lock'
    assert u.owner.get(about_to_take, (None,))[0] is None and not u.free()
    done = {'key': u.run('key', u.listener(), (EVENT, EVENT))}
    done['save'] = u.run('save')
    if not done['key']:
        done['key'] = u.owner.get(u.waits['key'], (None,))[0] in (None, 'key') and u.run('key')
    return {t: u.waits[t] for t, ok in done.items() if not ok}


def tick(u):
    """A run of the listener by its own task, alone. -> the locks it took."""
    u.log.clear()
    assert u.run('key', u.listener(), (EVENT, EVENT))
    return [m for _, _, m in u.log]


@pytest.mark.parametrize('other, args', [(SAVE, ()), (SETTER, (CTRLS, 1, 0, f32(1.0)))], ids=['a save', 'a drive'])
def test_a_task_under_d_and_a_pending_toggle(image, other, args):
    kind, e0 = image
    u = toggle_pending(e0)
    waiting = two_tasks(u, other, args)
    if kind == 'stock':
        assert waiting == {'key': D, 'save': CT}, 'each holds what the other waits for'
    else:
        assert waiting == {} and u.free()
        tick(u)
        assert u.pending() == [] and u.free(), 'the toggle was run'


def request(u, source):
    """The editor's request to assign a controller (0x25) from a source."""
    u.uc.mem_write(REQ, bytes(0x80))
    for off, v in ((0x14, source), (0x18, 0xfffffffe)):
        u.u32(REQ + off, v)
    u.uc.mem_write(REQ + 0x31, b'\x01')
    return (EVENT + 0x2000, REQ)


@pytest.mark.parametrize('source', [0, 1, 2, 3, 8, 9])
def test_an_assignment_and_a_pending_toggle(image, source):
    """0x25 holds CT and is about to take D: the listener must hold nothing it can want."""
    _, e0 = image
    u = toggle_pending(e0)
    assert not u.run('save', EDITOR, request(u, source), until=D)
    assert u.owner.get(CT, (None,))[0] == 'save' and u.owner.get(D, (None,))[0] is None
    returned = u.run('key', u.listener(), (EVENT, EVENT))
    assert returned or u.waits['key'] == CT                        # built: let go and came back; stock: waits for CT
    assert 'key' not in {owner for owner, _ in u.owner.values()}, 'D is the assignment\'s to take'


@pytest.mark.parametrize('held', THREE[1:], ids=NAMES[1:])
def test_the_built_listener_waits_for_no_lock_while_it_holds_d(image, held):
    """CT or the settings' lock of another task, over many runs: each run lets D go again and returns."""
    kind, e0 = image
    if kind == 'stock':
        pytest.skip('stock waits')
    u = toggle_pending(e0)
    u.hold('save', held)
    for _ in range(50):
        tick(u)                                     # returns: it did not wait
        assert u.pending() == [11]
        assert {m: o for m, (o, _) in u.owner.items() if o} == {held: 'save'}, 'it gave back what it had'
    u.let_go(held)
    tick(u)
    assert u.pending() == [] and u.free()
    assert tick(u) == [], 'run once'


def test_the_built_listener_waits_for_d_holding_none_of_them(image):
    kind, e0 = image
    if kind == 'stock':
        pytest.skip('stock takes CT first')
    u = toggle_pending(e0)
    u.hold('save', D)
    assert not u.run('key', u.listener(), (EVENT, EVENT)) and u.waits['key'] == D
    assert {m: o for m, (o, _) in u.owner.items() if o} == {D: 'save'}
    u.let_go(D)
    assert u.run('key') and u.pending() == [] and u.free()


def test_the_built_listener_takes_ct_and_settings_masked_and_lets_them_go(image):
    kind, e0 = image
    if kind == 'stock':
        pytest.skip('stock masks nothing')
    u = toggle_pending(e0)
    u.masked.clear()
    assert u.run('key', u.listener(), (EVENT, EVENT))
    assert u.masked[:3] == [(D, 0), (CT, 1), (SETTINGS, 1)], 'between the look at a lock and the take no other task runs'
    assert all(mask == 0 for _, mask in u.masked[3:]) and u.reg('primask') == 0, 'stock runs unmasked'
    assert u.pending() == [] and u.free()


@pytest.mark.parametrize('held', THREE, ids=NAMES)
def test_a_lock_the_listener_s_own_task_holds_counts_as_free(image, held):
    _, e0 = image
    u = toggle_pending(e0)
    u.hold('key', held)
    tick(u)
    assert u.pending() == [] and u.owner[held] == ('key', 1)


def test_a_toggle_with_a_wait_time_leaves_no_lock_held(image):
    _, e0 = image
    u = toggle_pending(e0)
    u.uc.mem_write(CTRLS + 0xac + WAITS_FOR_TIME, b'\x01')
    for _ in range(3):
        tick(u)
        assert u.pending() == [11] and u.free()


def test_alone_the_listener_runs_the_toggle(image):
    _, e0 = image
    u = toggle_pending(e0)
    assert u.run('key', u.listener(), (EVENT, EVENT))
    assert u.pending() == [] and (('key', 'lock', D) in u.log) and u.free()


def test_nothing_pending_takes_no_lock(image):
    _, e0 = image
    u = Unit(e0)
    u.assignment()
    assert u.run('key', u.listener(), (EVENT, EVENT)) and u.log == []


@pytest.mark.parametrize('hold', [1, 5, 9, 11, 19])
def test_how_late_a_toggle_runs_under_a_cross_every_20_ms(image, hold):
    """The listener's run, taken as every 10 ms, against another task holding D for `hold` ms of every 20, as a CC 69 every
    20 ms would, at each phase: how many runs pass a pending toggle by. The times are stated here, not measured on a unit."""
    kind, e0 = image
    if kind == 'stock':
        pytest.skip('stock waits')
    passed_by = []
    for phase in range(10):
        u = toggle_pending(e0)
        passed = 0
        for ms in range(phase, phase + 200, 10):
            if ms % 20 < hold:
                u.hold('save', D)
            if not u.run('key', u.listener(), (EVENT, EVENT)):       # waits for D: it gets it when the cross ends
                u.let_go(D)
                assert u.run('key')
            elif u.owner.get(D, (None,))[0] == 'save':
                u.let_go(D)
            if not u.pending():
                break
            passed += 1
        passed_by.append(None if u.pending() else passed)           # None: still waiting after 200 ms
    assert passed_by == [0] * 10, 'D is waited for: a toggle runs at its first run, as late as D is held at most'



@pytest.mark.parametrize('fn, args', [(0x28de2f90, (0x2812c630, 1)), (SETTER, (CTRLS, 1, 0, f32(0.5)))], ids=['select', 'setter'])
def test_no_task_under_d_wants_the_listeners_lock(image, fn, args):
    """The listener waits for D with the listeners' lock held, as stock's does: a holder of D that wanted that lock would
    deadlock with either. Stock's select and setter, run to their end here, take D and not it; the saves and loads do not
    run far enough in this model (docs/research/features/more-snapshots.md)."""
    _, e0 = image
    u = Unit(e0)
    u.uc.mem_write(0, b'\x70\x47')                  # bx lr: this model has no callbacks
    u.assignment()
    assert u.run('key', fn, args)
    taken = [m for _, _, m in u.log]
    assert D in taken and LISTENERS not in taken


@pytest.mark.parametrize('held, by', [(None, None)] + [(m, t) for m in THREE for t in ('key', 'save') if (m, t) != (D, 'save')],
                         ids=['all free', 'D, own', 'CT, own', 'CT, another\'s', 'settings, own', 'settings, another\'s'])
def test_with_the_rom_s_own_mutex(image, held, by):
    """Lock and unlock are the ROM's: a take of another task's lock would not come back, and the words show what was left."""
    kind, e0 = image
    if kind == 'stock':
        pytest.skip('stock waits')
    u = Unit(e0, real_rom=True)
    u.assignment()
    u.u32(CURRENT_TASK, TCB)
    for m in THREE:
        u.uc.mem_write(m, bytes(16))
    u.task = 'key'
    assert u.run('key', SETTER, (CTRLS, 1, 0, f32(1.0))) and u.run('key', SETTER, (CTRLS, 1, 0, f32(0.0)))
    assert u.pending() == [11]
    if held:
        u.u32(held, IDS[by])
        u.u32(held + 4, 1)
    assert u.run('key', u.listener(), (EVENT, EVENT))
    assert u.pending() == ([11] if by == 'save' else [])
    assert {m: (u.u32(m), u.u32(m + 4)) for m in THREE} == {m: (IDS[by], 1) if m == held else (0, 0) for m in THREE}
    assert u.reg('primask') == 0
