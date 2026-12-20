"""HX Edit's Global Settings write (editor command 0x56), then VIEW: the UI listener lists checked through both, in unicorn."""
import collections
import struct

import msgpack
import pytest

import features
import numbox
import patch_amp as pa
import patch_menu as pm
import setting_ids
from features import gr, io_meter
from firmware import branch_target, menu_entry0, reader, stock_e0

pytestmark = pytest.mark.firmware

MODS = features.load()
EVERY_FEATURE = {flag: '1' for m in MODS for flag in features.flags(m)}
SETTINGS = {f'{features.name(m)}.{s.key}': s for m in MODS for s in getattr(m, 'SETTINGS', ())}
IDS = setting_ids.by_name()

# the UI event post (event) and its walk of the event's class's list; seven {next, prev} heads, one per class
POST, WALK, WALK_LOAD, WALK_CALL, WALK_NEXT = 0x28db8830, 0x28db8834, 0x28db884e, 0x28db8852, 0x28db885a
HEADS, CLASSES, MAX_NODES = 0x281f5d50, 7, 48
LIST_INIT, ROM_LIST_INIT = 0x28e24a08, 0x10001228          # the veneer the boot's list set-up calls, and its boot ROM code
OBJECTS = (0x28110000, 0x28200000)                          # every listener node is a field of a static object here
NODE_BYTES = 0x1c

CHORD = 0x2812d018                                          # boot main's chord listener, class 1
FS_OBJ = 0x28128a80                                         # the footswitch handler: its class-1 node, its class-3 tick's at +0x1c
FS_FUNCTIONS = 0x28128a74                                   # footswitch k's function byte at +2k; FS1..FS6's end at FS_OBJ
LIST_CODE = ((0x28db95e8, 0x28db96c8), (0x28db9c84, 0x28db9cec))  # register, unregister, unlink, insert, append
HOME = 0x2812a05c                                           # the Play view's bottom half: class-2 node at +8, class-1 at +0x24
HOME_NODE = HOME + 0x24
JOB_NODE, JOB_START = 0x2812d288, 0x28d973c8                # boot main's settings job, class 3, a setting every 5th tick
JOB_DONE, JOB_INDEX = 0x2812d284, 0x2812d2a4
READY = 0x28128a6d                                          # boot main sets it once the views are up; the job steps only then
NODES = {CHORD: 'chord listener', FS_OBJ: 'footswitch handler', HOME_NODE: 'Play view', JOB_NODE: 'boot settings job',
         FS_OBJ + 0x1c: 'footswitch tick', HOME + 8: 'Play view, class 2', HOME + 0x40: 'Play view tick'}

RECORDS, RECORD, MAIN_IDS, TEMPO = 0x2845ee9c, 40, 0x89, 15  # the main store: {type, value} at +8 of each 40-byte record
SETTER, RESET = 0x28e1f8f4, 0x28e20328
UPLOAD_CALL, UPLOAD_HOW, RX_BUFFER = 0x28e1bf22, 5, 0x28225170   # the 0x56 command's call of the handler, its how, its receive buffer
CONTEXT_PTR = 0x2823c0fc                                    # the DSP app context the setter takes for the I/O and 0xbe stores
PREP_TEMPO, WRITE_TEMPO = 85.57, 74.76
PREP = {'breathing_line.views': b'Both', 'io_meter.show': b'Both', 'io_meter.number': b'Live'}
WRITE = {'breathing_line.views': b'Home', 'io_meter.show': b'Off', 'io_meter.number': b'Off'}
TOUCHED = ('long_press.fs6_function', 'more_blocks.enabled', 'more_snapshots.bank_switch', 'gr.seg_size')  # 110, 112, 114, 115

VIEW_PRESS, TICK = bytes([1, 5, 0, 0, 1, 0, 0, 0]), bytes([3, 0, 0, 0, 0, 0, 0, 0])
EVENT, CONTEXT, APP = 0x28f40000, 0x28f41000, 0x28f42000
NOTE, RET0, RET0_CELL = 0x28f43000, 0x28f43080, 0x28f43084     # a notification; movs r0, #0; bx lr; a pointer to it
BOOT_JOB_ITEMS, TICKS_AFTER = 4, 10

NO_OPS = {   # veneers into the boot ROM's RTOS: one task here, so locks, signals and sleeps do nothing
    0x28e249a0: 'recursive lock', 0x28e24a30: 'recursive unlock', 0x28e24a80: 'recursive mutex create',
    0x28e24c00: 'mutex lock', 0x28e24bb0: 'mutex unlock', 0x28e24af8: 'mutex create', 0x28e24ba8: 'semaphore create',
    0x28e24a90: 'critical section start', 0x28e249a8: 'critical section end', 0x28e24ac0: 'semaphore give',
    0x28e24960: 'semaphore give', 0x28e24c58: 'sleep'}
MEMCPY, MEMSET, CLOCK = 0x28e24c78, 0x28e24b78, 0x28da6458
PIN_WRITE = 0x28da35bc                                      # GPIO set/clear (port, pin, level): setting 2's re-apply drives a pin
APPLY, JOB_APPLY, JOB_HOOKUP = 0x28e04ea8, 0x28e04f04, 0x28e1eac0
FS_FN_OBJ, FS_FN_INIT_LIT, FS_FN_BOOT_LIT = FS_FUNCTIONS - 4, 0x28dd55b8, 0x28d96d30   # its handler at +0, as the init stores it
XL_SWITCHES = {0x81: 0, 0x82: 8, 0x83: 9}  # the HX Stomp XL's TAP, FS7, FS8 Function as the unit holds them; slots 7..9 here
TAIL_R0 = bytes.fromhex('03681847')                         # ldr r3, [r0]; bx r3: an object's handler, as the fan-out calls it
DSP_SET = 0x28e04a2c                                        # a main setting to the DSP model; it fails -0x2c unless the DSP app runs
DSP_PATHS = 0x28e001c0                                      # setting 30's value 0 walks the DSP app's paths; the fake context has none
APP_CALLS = (0x28df3550, 0x28df35e8, 0x28e02344)            # the DSP app's parameter lookup and sets, for the I/O and 0xbe stores
HOME_SHOW, HOME_PAINTS = 0x28dc9128, (0x28dc5964, 0x28dc58bc, 0x28db8554, 0x28d9615c, 0x28dc87cc)
CHORD_SPAN, FS_SPAN = (0x28d96b24, 0x28d96b4c), (0x28dd2816, 0x28dd2846)

# the paint variant: the boot ROM's widget library runs for real, all but its RTOS lock (lock, unlock, the lock's one-time set-up)
WIDGET_LOCKS = (0x10003478, 0x10003484, 0x10003490)
HOME_CTOR_CALL = 0x28d96c44                                 # boot main's Play view constructor call, with bpm's and gr's hooks
HOME_PAINT_LIT, STOCK_HOME_PAINT = 0x28d96e28, 0x28dc8d38   # the Play view's paint (fb, view) as registered, and the stock one
FB = 0x28d1ce98                                             # framebuffer 0: 320 columns of 240 pixels, bottom-up
PAINTS = 3


@pytest.fixture(scope='module')
def image():
    """Entry 0 with every feature, and its modules by path."""
    modules, real = {}, pm.Patch.module

    def module(self, path, inc=None):
        modules[path] = real(self, path, inc)
        return modules[path]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(pm.Patch, 'module', module)
        e0, _ = menu_entry0(stock_e0(), MODS, EVERY_FEATURE)
    return e0, modules


def f32(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def value_of(kind, word):
    """A record's {type, value} as the MessagePack value the handler types back into it (0x28de8ff4)."""
    if kind == 0:
        return None
    if kind == 1:
        return bool(word)
    if kind == 2:
        return struct.unpack('<i', struct.pack('<I', word))[0]
    return struct.unpack('<f', struct.pack('<I', word))[0]


class Unit:
    """The image in unicorn as boot leaves it at Home; the lists are audited after every step and their bytes watched."""

    def __init__(self, m4emu, image):
        e0, self.modules = image
        self.emu, self.read = m4emu, reader(e0)
        segments = pa._parse_e0_segments(e0)
        _, poff, slen, va, _ = segments[6]
        self.m = m = m4emu.M4(e0[poff:poff + slen], va)
        self.code = [(va, va + slen)]
        self.mapped = [(m4emu.RAM[0], sum(m4emu.RAM)), (m4emu.ROM[0], sum(m4emu.ROM))]
        for _, poff, slen, va, _ in segments[:6]:
            self._place(va, e0[poff:poff + slen])
            if va <= ROM_LIST_INIT < va + slen:
                self.code.append((va, va + slen))
                self.rom = (va, e0[poff:poff + slen])
        m.load(ROM_LIST_INIT, self.read(ROM_LIST_INIT, 6))
        self.regions = []
        self.phase, self.setting, self.failure, self.stopped = 'set-up', None, None, False
        self.pins, self.failures, self.fs_writes, self.fs_armed = [], [], [], False
        self.writes, self.calls, self.applied, self.job_items, self.us = [], [], [], 0, 0
        self.blocks, self.unmapped, self.watching = collections.deque(maxlen=12), None, False
        uc, const = m.uc, m4emu.unicorn
        uc.hook_add(const.UC_HOOK_BLOCK, lambda uc, addr, size, _: self.blocks.append(addr))
        uc.hook_add(const.UC_HOOK_MEM_UNMAPPED, self._unmapped_access)
        for lo, hi in self.watched():
            uc.hook_add(const.UC_HOOK_MEM_WRITE, self._written, begin=lo, end=hi - 1)
        uc.hook_add(const.UC_HOOK_CODE, self._walk_load, begin=WALK_LOAD, end=WALK_LOAD)
        uc.hook_add(const.UC_HOOK_CODE, self._walk_call, begin=WALK_CALL, end=WALK_CALL)
        uc.hook_add(const.UC_HOOK_CODE, self._setter, begin=SETTER, end=SETTER)
        uc.hook_add(const.UC_HOOK_MEM_WRITE, self._fs_written, begin=FS_FUNCTIONS, end=FS_OBJ + NODE_BYTES - 1)
        for fn in NO_OPS:
            m.stub(fn, lambda m: m.reg('r0', 0))
        m.stub(MEMCPY, lambda m: m.write(m.reg('r0'), m.read(m.reg('r1'), m.reg('r2'))))
        m.stub(MEMSET, lambda m: m.write(m.reg('r0'), bytes([m.reg('r1') & 0xff]) * m.reg('r2')))
        m.stub(CLOCK, self._clock)
        m.stub(PIN_WRITE, lambda m: self.pins.append((m.reg('r0'), m.reg('r1'), m.reg('r2'))))
        m.load(RET0, bytes.fromhex('00207047'))
        m.u32(RET0_CELL, RET0 | 1)
        m.stub(APPLY, self._notify, code=TAIL_R0)
        m.stub(DSP_SET, lambda m: (self.applied.append(m.reg('r1')), m.reg('r0', 0)))
        m.stub(DSP_PATHS, lambda m: (self.applied.append(self.setting), m.reg('r0', 0)))
        m.stub(JOB_APPLY, self._job_apply)
        m.stub(JOB_HOOKUP)
        for fn in APP_CALLS + HOME_PAINTS:
            m.stub(fn, lambda m: m.reg('r0', 0))
        m.u32(CONTEXT_PTR, CONTEXT)
        m.u32(CONTEXT + 0xc, APP)

    def _place(self, va, data):
        for page in range(va & ~0xfff, va + len(data), 0x1000):
            if not any(lo <= page < hi for lo, hi in self.mapped):
                self.m.map(page, 0x1000)
                self.mapped.append((page, page + 0x1000))
        self.m.write(va, data)

    def _clock(self, m):
        self.us += 10_000
        m.reg('r0', self.us)

    def _job_apply(self, m):
        self.job_items += 1
        m.reg('r0', 0 if self.job_items <= BOOT_JOB_ITEMS else -1)

    def _unmapped_access(self, uc, access, addr, size, value, _):
        self.unmapped = (access, addr, self.m.reg('pc'))
        return False

    def _written(self, uc, access, addr, size, value, _):
        if self.watching:
            self.writes.append((self.doing(), addr, size, value, self.m.reg('pc'), self.m.reg('lr')))

    def doing(self):
        if self.phase != 'upload':
            return self.phase
        return f're-applying setting {self.setting:#x}' if self.setting is not None else "in the handler's copy"

    def _walk_load(self, uc, addr, size, _):
        self.calls.append(self.m.reg('r3'))

    def _walk_call(self, uc, addr, size, _):
        callback = self.m.reg('r3')
        if not self.is_code(callback):
            self.fail(f'the walk called {callback:#x} (arg {self.m.reg("r1"):#x}) from {self.name(self.calls[-1])}')
            self.stopped = True
            uc.emu_stop()

    def _setter(self, uc, addr, size, _):
        if self.phase == 'upload':
            done = f'after setting {self.setting:#x}' if self.setting is not None else "after the handler's copy"
            self.audit(f'{done}, before the re-apply of setting {self.m.reg("r1"):#x}')
            self.setting = self.m.reg('r1')

    def watched(self):
        return [(HEADS, HEADS + 8 * CLASSES)] + [(n, n + NODE_BYTES) for n in NODES]

    def snapshot(self):
        return [self.m.read(lo, hi - lo) for lo, hi in self.watched()]

    def is_code(self, fn):
        return bool(fn & 1) and any(lo <= fn & ~1 < hi for lo, hi in self.code)

    def name(self, node):
        if node in NODES:
            return f'node {node:#x} ({NODES[node]})'
        inside = next((f'{label} +{node - lo:#x}' for lo, hi, label in self.regions if lo <= node < hi), None)
        return f'node {node:#x} ({inside})' if inside else f'node {node:#x}'

    def fail(self, what):
        self.failures.append(f'{self.phase}: {what} (boot job index {self.m.u32(JOB_INDEX)})')
        self.failure = self.failure or self.failures[-1]

    def _notify(self, m):
        """The notify (setter, ID, record): its queue and fan-out cut to the fan-out's call at 0x28d94f52, the footswitch functions'
        handler with the message 0x28e05574 builds; only during the upload, as the unit's lists were whole before it."""
        pid, rec = m.reg('r1'), m.reg('r2')
        self.applied.append(pid)
        if self.phase != 'upload':
            m.reg('r0', RET0_CELL)
            return
        kind, word = struct.unpack('<BxxxI', m.read(rec, 8))
        value = word if kind in (2, 3) else word & 0xff if kind == 1 else 0
        m.write(NOTE, struct.pack('<IHHHBI', 0, 0x1909, 0, pid, kind, value).ljust(0x58, b'\0'))
        m.reg('r0', FS_FN_OBJ)
        m.reg('r1', NOTE)

    def _fs_written(self, uc, access, addr, size, value, _):
        """After boot, every footswitch function store; one into the footswitch handler's node fails unless list code made it."""
        if not self.fs_armed:
            return
        m = self.m
        pc, lr, old = m.reg('pc'), m.reg('lr'), int.from_bytes(m.read(addr, size), 'little')
        self.fs_writes.append((self.doing(), addr, size, value, old, pc, lr))
        if addr + size > FS_OBJ and not any(lo <= pc < hi for lo, hi in LIST_CODE):
            self.fail(f'a store past the footswitch functions: {self.name(FS_OBJ)} +{addr - FS_OBJ:#x} = {value:#x} over {old:#x} '
                      f'({size} B, slot {(addr - FS_FUNCTIONS) // 2}) at pc {pc:#x}, lr {lr:#x}, {self.doing()}')

    def broken(self):
        """The first fault in the seven lists, or None."""
        m = self.m
        for c in range(CLASSES):
            head = HEADS + 8 * c
            prev, node = head, m.u32(head)
            for i in range(MAX_NODES + 1):
                if node == head:
                    break
                at = f'list {c}, {self.name(node)} at {i}'
                if i == MAX_NODES:
                    return f'list {c}: more than {MAX_NODES} nodes, a loop'
                if not OBJECTS[0] <= node < OBJECTS[1]:
                    return f'{at}: outside the static objects, reached from {self.name(prev)}'
                nxt, back, callback, klass = m.u32(node), m.u32(node + 4), m.u32(node + 8), m.read(node + 0x10, 1)[0]
                if back != prev:
                    return f'{at}: prev {back:#x}, not {prev:#x}'
                if nxt == 0:
                    return f'{at}: next is 0, unlinked but still reached from {self.name(prev)}'
                if klass != c:
                    return f'{at}: class byte {klass}'
                if not self.is_code(callback):
                    return f'{at}: callback {callback:#x}, arg {m.u32(node + 0xc):#x}, not code'
                prev, node = node, nxt
            if m.u32(head + 4) != prev:
                return f'list {c}: head.prev {m.u32(head + 4):#x}, not its last node {prev:#x}'
        return None

    def audit(self, where):
        fault = self.broken()
        if fault:
            self.fail(f'{where}: {fault}')

    def members(self, c):
        out, node = [], self.m.u32(HEADS + 8 * c)
        while node != HEADS + 8 * c and len(out) < MAX_NODES and OBJECTS[0] <= node < OBJECTS[1]:
            out.append(node)
            node = self.m.u32(node)
        return out

    def context(self, what, error):
        m, trail = self.m, ' '.join(f'{a:#x}' for a in self.blocks)
        where = f'{self.phase}, {what}: pc {m.reg("pc"):#x}, lr {m.reg("lr"):#x}'
        if self.unmapped:
            access, addr, pc = self.unmapped
            where += f', unmapped access {access} of {addr:#x} at {pc:#x}'
        return f'{where}; last blocks {trail}; {error}'

    def walked_through_zero(self):
        """The walk's read of a next pointer that was 0 (address 0 is unmapped here; the unit read the M4's shadow area)."""
        last = self.blocks[-1] if self.blocks else None
        if self.unmapped and self.unmapped[1] < 0x10 and WALK_NEXT in (self.unmapped[2], last):
            self.fail(f'the walk went on from {self.name(self.calls[-1])}, whose next was 0: unlinked during its call or before')
            return True
        return False

    def guarded(self, what, fn, *args):
        """fn(args) with the listener heads and nodes watched: a write to them fails the test, with where it came from."""
        before, self.writes, self.watching = self.snapshot(), [], True
        r0 = self.call(what, fn, *args)
        self.watching = False
        if self.snapshot() != before or self.writes:
            self.fail(f'{what} wrote listener memory: ' + '; '.join(
                f'[{a:#x}] = {v:#x} ({n} B) at pc {pc:#x}, lr {lr:#x}, {w}' for w, a, n, v, pc, lr in self.writes))
        return r0

    def call(self, what, fn, *args):
        self.unmapped, self.stopped = None, False
        try:
            return self.m.call(fn, *args)
        except (AssertionError, self.emu.unicorn.UcError) as e:
            if self.stopped or self.walked_through_zero():
                return None
            if self.failure:
                self.fail(self.context(what, e))
                return None
            raise AssertionError(self.context(what, e)) from None

    def _emulate(self, what, start, end):
        m = self.m
        m.stray, self.unmapped, self.stopped = None, None, False
        try:
            m.uc.emu_start(start | 1, end, count=self.emu.STEPS)
        except self.emu.unicorn.UcError as e:
            if self.walked_through_zero():
                return
            if self.failure:
                self.fail(self.context(what, e))
                self.stopped = True
                return
            raise AssertionError(self.context(what, e)) from None
        if self.stopped:
            return
        assert m.stray is None, self.context(what, f'ran {m.stray:#x}, outside the code and the stubs')
        assert m.reg('pc') == end, self.context(what, 'did not get to its end: a loop?')

    def span(self, what, start, end, **regs):
        """Stock code from start to end, with the registers the boot code around it gives it."""
        assert self.read(start, end - start) == reader(stock_e0())(start, end - start), f'{what}: not the stock code'
        for r, v in regs.items():
            self.m.reg(r, v)
        self.m.reg('sp', self.emu.STACK_TOP - 0x100)
        self._emulate(what, start, end)

    def tick(self):
        """A class-3 event through the walk, entered as the post's trampoline enters it (push {r3-r7, lr}; mov r4, r0)."""
        m, top = self.m, self.emu.STACK_TOP
        self.calls = []
        m.write(EVENT, TICK)
        m.write(top - 24, struct.pack('<6I', 0, 0x1004, 0x1005, 0x1006, 0x1007, self.emu.RETURN | 1))
        m.reg('sp', top - 24)
        m.reg('r0', EVENT)
        m.reg('r4', EVENT)
        self._emulate('a class-3 tick', WALK, self.emu.RETURN)
        assert self.stopped or self.failure or m.reg('sp') == top, self.context('a class-3 tick', 'the stack is not balanced')

    def boot(self):
        """The lists at Home after boot: the heads; the chord listener, the footswitch handler and the Play view; the settings job."""
        m = self.m
        for c in range(CLASSES):
            self.call('list set-up', LIST_INIT, HEADS + 8 * c)
        assert m.u32(FS_FN_BOOT_LIT) == FS_FN_OBJ, "boot main's footswitch functions"
        m.u32(FS_FN_OBJ, m.u32(FS_FN_INIT_LIT))     # the init's slot set-up reads controllers this harness leaves empty
        self.span("boot main's chord listener", *CHORD_SPAN, r4=0)
        self.construct()
        self.span('the footswitch handler turned on', *FS_SPAN, r4=FS_OBJ)
        m.stub(m.u32(FS_OBJ + 0x24))
        self.call('the Play view shown', HOME_SHOW, 0, 1, HOME)
        m.u8(READY, 1)
        self.call("boot main's settings job started", JOB_START)
        self.phase = 'boot settings job'
        for n in range(1, 200):
            self.tick()
            self.audit(f'after class-3 tick {n}')
            if m.read(JOB_DONE, 1)[0] == 1 or self.failure:
                break
        else:
            raise AssertionError(f'the settings job never ended: {self.job_items} items, index {m.u32(JOB_INDEX)}')
        self.fs_armed = True

    def construct(self):
        """The Play view's constructor, which ends by adding its tick (class 3): not run here, as its show's paints are stubs."""

    def record(self, pid):
        return struct.unpack('<BxxxI', self.m.read(RECORDS + RECORD * pid + 8, 8))

    def virt_set(self, name, label):
        value = SETTINGS[name].values.index(label) if isinstance(label, bytes) else label
        assert self.call(f'set {name}', self.modules['src/m4/virtual_settings.s']['virt_set'], IDS[name], value) == 0, name

    def prep(self):
        """Global Settings before the write, from the firmware's own defaults -> (the write's MessagePack, its main records)."""
        m = self.m
        self.phase = 'prep'
        assert self.call('the Global Settings reset', RESET) < 0x80000000
        for pid, value in XL_SWITCHES.items():
            m.u32(RECORDS + RECORD * pid + 12, value)
        for name in TOUCHED:
            self.virt_set(name, SETTINGS[name].default)
        for name, label in PREP.items():
            self.virt_set(name, label)
        m.write(RECORDS + RECORD * TEMPO + 8, struct.pack('<BxxxI', 3, f32(PREP_TEMPO)))
        before = m.read(RECORDS, RECORD * MAIN_IDS)
        for name, label in WRITE.items():
            self.virt_set(name, label)
        records = {pid: self.record(pid) for pid in range(MAIN_IDS)}
        records[TEMPO] = (3, f32(WRITE_TEMPO))
        m.write(RECORDS, before)
        main = [{pid: value_of(*rec)} for pid, rec in records.items() if rec[0] <= 3]     # the types the handler takes
        return msgpack.packb({2: main}, use_single_float=True), records

    def upload(self, blob):
        """The 0x56 handler as the command calls it once the whole write is in, through virt_globals; then a few class-3 ticks."""
        m = self.m
        target = branch_target(UPLOAD_CALL, self.read(UPLOAD_CALL, 4))
        assert target == self.modules['src/m4/virtual_settings.s']['virt_globals'] & ~1, 'the call goes to virt_globals'
        m.write(RX_BUFFER, blob)
        self.phase, self.setting = 'upload', None
        r0 = self.guarded('the upload', target, RX_BUFFER, len(blob), UPLOAD_HOW)
        self.audit('after the upload')
        self.phase = 'after the upload'
        for n in range(1, TICKS_AFTER + 1):
            self.tick()
            self.audit(f'after class-3 tick {n}')
        return r0

    def press_view(self):
        self.phase, self.calls = 'VIEW press', []
        self.m.write(EVENT, VIEW_PRESS)
        self.call('the VIEW press', POST, EVENT)
        self.audit('after the VIEW press')

    def report(self):
        walked = ', '.join(self.name(n) for n in self.calls[-8:])
        then = ''.join(f'; then {f}' for f in self.failures[1:4])
        stores = ', '.join(f'[{a:#x}] {o:#x}->{v:#x} at pc {pc:#x} ({w})' for w, a, n, v, o, pc, lr in self.fs_writes[:12])
        return (f'{self.failure}{then}; list 1: {[self.name(n) for n in self.members(1)]}; the last walk called: {walked}; '
                f'footswitch function stores: {stores or "none"}; {len(self.applied)} settings went to the DSP model')


class Painted(Unit):
    """Unit with the Play view constructed and painted through every HXtra hook on its paint, numbox.s and the boot ROM's widget
    library running for real; the boxes' headers are watched outside the paints, and the lists after each paint."""

    def __init__(self, m4emu, image):
        super().__init__(m4emu, image)
        m = self.m
        m.load(*self.rom)
        for fn in WIDGET_LOCKS:
            m.stub(fn, lambda m: m.reg('r0', 0))
        m.stub(STOCK_HOME_PAINT)
        io_box, size = self.modules[io_meter.MODULE]['nbox'], numbox.size(*io_meter.NUM_BOX)
        self.boxes = {'I/O Number input box': io_box, 'I/O Number output box': io_box + size,
                      'GR box': self.modules[gr.MODULE]['nbox']}
        self.shapes, self.box_writes, self.painting = {}, [], False
        for label, box in self.boxes.items():
            self.shapes[box] = m.read(box + numbox.FIELDS['W'], 8)
            w, h = struct.unpack('<2I', self.shapes[box])
            self.regions.append((box, box + numbox.size(w, h), label))
            m.uc.hook_add(m4emu.unicorn.UC_HOOK_MEM_WRITE, self._box_written, begin=box, end=box + numbox.HEAD - 1)

    def _box_written(self, uc, access, addr, size, value, _):
        if not self.painting:
            self.box_writes.append((self.doing(), addr, size, value, self.m.reg('pc'), self.m.reg('lr')))

    def construct(self):
        target = branch_target(HOME_CTOR_CALL, self.read(HOME_CTOR_CALL, 4))
        self.call("the Play view's constructor, as boot main calls it", target, HOME)

    def paint(self, label):
        self.phase, self.painting = label, True
        self.guarded('the Home paint', self.m.u32(HOME_PAINT_LIT), FB, HOME)
        self.painting = False
        self.audit(f'after {label}')
        self.check_boxes(f'after {label}')

    def check_boxes(self, where):
        """Each box keeps its size and, once made, its widget's pointer to its own state at +0x5c; only a paint writes a header."""
        m = self.m
        for label, box in self.boxes.items():
            state = m.u32(box + numbox.FIELDS['WIDGET'] + 0x2c)
            if m.read(box + numbox.FIELDS['W'], 8) != self.shapes[box]:
                self.fail(f'{where}: the {label} at {box:#x} has another size')
            elif m.u32(box + numbox.FIELDS['MADE']) and state != box + numbox.FIELDS['NODE']:
                self.fail(f"{where}: the {label}'s widget points at {state:#x}, not its own state {box + numbox.FIELDS['NODE']:#x}")
        for w, a, n, v, pc, lr in self.box_writes[:1]:
            self.fail(f'{where}: {self.name(a)} written outside a paint: {v:#x} ({n} B) at pc {pc:#x}, lr {lr:#x}, {w}')

    def box_state(self, label):
        box = self.boxes[label]
        return self.m.u32(box + numbox.FIELDS['MADE']), self.m.u32(box + numbox.FIELDS['DRAWN'])


def test_freeze56_the_class3_job_is_boot_mains_and_gates_the_write():
    """The class-3 settings job is boot main's; the 0x56 command calls the handler only once that job has ended."""
    read = reader(stock_e0())

    def word(at):
        return struct.unpack('<I', read(at, 4))[0]
    assert branch_target(0x28d97098, read(0x28d97098, 4)) == JOB_START, 'boot main starts the job'
    assert (word(0x28d973f4), word(0x28d97400)) == (JOB_NODE, 0x28d9734d), 'its node and step'
    assert word(0x28d973ac) == word(0x28d973c4) == JOB_DONE, 'the step sets the flag the check reads'
    assert branch_target(0x28e1bebe, read(0x28e1bebe, 4)) == 0x28d973b4, 'the command checks that the job has ended'
    assert read(0x28e1bec2, 2) == bytes.fromhex('58bb'), 'cbnz r0: only then to the handler call'
    assert branch_target(UPLOAD_CALL, read(UPLOAD_CALL, 4)) == 0x28dea09c


def test_freeze56_view_press_walks_the_home_listeners(m4emu, image):
    """Without a write, list 1 at Home holds the chord listener, the footswitch handler and the Play view, and VIEW calls each."""
    u = Unit(m4emu, image)
    u.boot()
    assert u.failure is None, u.report()
    assert u.members(1) == [CHORD, FS_OBJ, HOME_NODE], u.report()
    assert u.m.read(JOB_NODE, 8) == bytes(8), 'the job unlinked itself'
    u.press_view()
    assert u.failure is None, u.report()
    assert u.calls == [CHORD, FS_OBJ, HOME_NODE], u.report()


def test_freeze56_globals_write_then_view_press(m4emu, image, monkeypatch):
    """The write the unit took (tempo, Breathing Line Views Both -> Home, I/O Meters and Number -> Off; 129..131 as it holds them),
    then VIEW."""
    monkeypatch.setattr(m4emu, 'STEPS', 20_000_000)
    u = Unit(m4emu, image)
    u.boot()
    assert u.failure is None, u.report()
    blob, records = u.prep()
    r0 = u.upload(blob)
    u.press_view()
    assert u.failure is None, u.report()
    assert r0 == 0, f'the handler returned {r0:#x}: not the write the unit took'
    for pid in (TEMPO, 109, 113):
        assert u.record(pid) == records[pid], f'setting {pid} as the write has it'
    assert u.calls == [CHORD, FS_OBJ, HOME_NODE], u.report()


def test_freeze56_numbox_paints_around_the_write_then_view_press(m4emu, image, monkeypatch):
    """Home paints with I/O Meters Both and Number Live make and draw the two number boxes; the write turns both Off, and the
    Home paints after it give the boxes back; then VIEW. Every HXtra hook on the Play view's paint runs, the stock paint does not."""
    monkeypatch.setattr(m4emu, 'STEPS', 20_000_000)
    u = Painted(m4emu, image)
    u.boot()
    assert u.failure is None, u.report()
    blob, _ = u.prep()
    for n in range(1, PAINTS + 1):
        u.paint(f'Home paint {n} before the write')
    assert u.failure is None, u.report()
    numbers = ('I/O Number input box', 'I/O Number output box')
    assert [u.box_state(b) for b in numbers] == [(1, 1), (1, 1)], 'both boxes made and drawn before the write'
    u.upload(blob)
    for n in range(1, PAINTS + 1):
        u.paint(f'Home paint {n} after the write')
    assert u.failure is None, u.report()
    assert [u.box_state(b) for b in numbers] == [(1, 0), (1, 0)], 'both boxes given back after it'
    u.press_view()
    u.check_boxes('after the VIEW press')
    assert u.failure is None, u.report()
    assert u.calls == [CHORD, FS_OBJ, HOME_NODE], u.report()
