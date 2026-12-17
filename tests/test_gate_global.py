"""M4-only global sidechain transport; these tests do not prove DSP or XL init safety."""
import os
import struct

import pytest

import features
import patch_amp as pa
import patch_menu as pm
import setting_ids
from features import gate_sidechain as gs
from features import usb_monitor as um
from firmware import branch_target, reader

MOD, USB, STOCK = 0x28e60000, 0x28e62000, 0x28e70000
DATA = 0x30000000
CTX, APP, PCTX, INSTANCE, HANDLE = DATA, DATA + 0x100, DATA + 0x2000, 0x7777, 0x5150
IDS = setting_ids.by_name()
GLOBAL = IDS['gate_sidechain.global']


class Gate:
    def __init__(self, emu, profile, layout):
        self.profile, self.layout, self.emu = profile, layout, emu
        mods = features.load()
        code, self.sym = emu.assemble(gs.MODULE, mods, IDS, layout=layout,
                                     inc={'gate_global.inc': um.monitor_inc(profile)})
        self.m = emu.M4(code, MOD)
        self.m.map(DATA, 0x4000)
        self.m.u32(CTX + 0xc, PCTX - 4)
        self.m.u32(APP + 0xac8, INSTANCE)
        self.value, self.trim, self.kind = None, -12.5, 3
        self.has_param, self.result, self.words = True, 0, []
        self.m.stub(profile.get, self.get)
        self.m.stub(profile.find, self.find)
        self.m.stub(profile.param_send, self.send)

    def get(self, m):
        pid, out = m.reg('r0'), m.reg('r1')
        if pid == 0x99:
            if self.trim is None:
                m.reg('r0', -3)
                return
            m.write(out, struct.pack('<Bxxxf', self.kind, self.trim))
        elif pid == GLOBAL:
            if self.value is None:
                m.reg('r0', -3)
                return
            m.write(out, struct.pack('<II', 2, self.value))
        else:
            value = {IDS['usb_monitor.path_a']: 2, IDS['phones_block.monitor']: 4,
                     IDS['usb_monitor.usb34_trim']: um.T34_DB.index(0)}[pid]
            m.write(out, struct.pack('<II', 2, value))
        m.reg('r0', 0)

    def find(self, m):
        assert (m.reg('r0'), m.reg('r1'), m.reg('r2')) == (PCTX, INSTANCE, 4209)
        if self.has_param:
            m.u32(m.reg('r3'), HANDLE)
        m.reg('r0', 0 if self.has_param else -3)

    def send(self, m):
        assert (m.reg('r0'), m.reg('r1'), m.reg('r2')) == (PCTX, INSTANCE, HANDLE)
        assert m.reg('sp') % 8 == 0
        self.words.append(struct.unpack('<Bxxxf', m.read(m.reg('r3'), 8)))
        m.reg('r0', self.result)

    def call(self, name, *args):
        return self.m.call(MOD + self.sym[name], *args)

    def usb(self):
        inc = um.monitor_inc(self.profile) + '.equ UM_PHONES, 1\n'
        inc += f'.equ GATE_SEND, {MOD + self.sym["gate_send"] | 1:#x}\n'
        code, sym = self.emu.assemble('src/m4/usb_monitor.s', features.load(), IDS,
                                     layout=self.layout, inc={'usb_monitor.inc': inc})
        self.m.load(USB, code)
        self.m.stub(STOCK, lambda m: m.reg('r0', 0x55))
        return sym


@pytest.fixture(params=[(um.STOMP, pm.STOMP_MENU), (um.XL, pm.XL_MENU)], ids=['stomp', 'xl'])
def gate(request, m4emu):
    return Gate(m4emu, *request.param)


@pytest.mark.parametrize('value, code', [(None, 25), (0, 25), (1, 26), (2, 25)])
@pytest.mark.parametrize('trim', [-60, -12.5, 0, 18])
def test_sender_defaults_and_restores_current_trim(gate, value, code, trim):
    gate.value, gate.trim = value, trim
    gate.call('gate_dest_after', CTX, APP, 0, 1)
    assert gate.words == [(3, code * 1000 + trim), (3, trim)]
    assert gate.trim == trim, 'no write to the settings store or a block knob'


def test_failed_trim_lookup_aborts_and_retries_without_changing_gain(gate):
    gate.trim = None
    gate.call('gate_send', CTX, APP)
    assert not gate.words
    gate.trim = -6
    gate.call('gate_page', 0)
    assert gate.words == [(3, 24994), (3, -6)]


@pytest.mark.parametrize('trim, kind', [(26000, 3), (-61, 3), (19, 3),
                                       (float('nan'), 3), (float('inf'), 3), (-6, 2)])
def test_invalid_stored_trim_aborts_without_changing_gain(gate, trim, kind):
    gate.trim, gate.kind = trim, kind
    gate.call('gate_send', CTX, APP)
    assert not gate.words
    gate.trim, gate.kind = -6, 3
    gate.call('gate_page', 0)
    assert gate.words == [(3, 24994), (3, -6)], 'invalid data was not marked sent'


def test_initial_reload_changes_and_page_reset(gate):
    gate.call('gate_page', 0)
    assert not gate.words, 'no app yet'
    gate.value = 1
    gate.call('gate_dest_after', CTX, APP, 0, 1)
    gate.call('gate_dest_after', CTX, APP, 0, 1)
    assert gate.words == [(3, 25987.5), (3, -12.5)] * 2, 'preset reload resends unchanged preference'
    gate.words.clear()
    gate.call('gate_page', 0)
    gate.call('gate_changed', 0, 0x99)
    assert not gate.words
    gate.value = 0
    gate.call('gate_changed', 0, GLOBAL)
    assert gate.words == [(3, 24987.5), (3, -12.5)]
    gate.value = 1
    gate.call('gate_changed', 0, GLOBAL)
    gate.value = None
    gate.call('gate_page', 0)
    assert gate.words[-2:] == [(3, 24987.5), (3, -12.5)], 'reset resumes Per Blk'


@pytest.mark.parametrize('ctx, app, path', [(0, APP, 0), (CTX, 0, 0), (CTX, APP, 1)])
def test_no_app_or_other_path(gate, ctx, app, path):
    gate.call('gate_dest_after', ctx, app, path, 1)
    assert not gate.words and not gate.m.calls(gate.profile.find)


def test_missing_handle_retries_on_page(gate):
    gate.has_param = False
    gate.call('gate_send', CTX, APP)
    assert not gate.words
    gate.has_param = True
    gate.call('gate_page', 0)
    assert gate.words == [(3, 24987.5), (3, -12.5)]


def test_failed_send_still_restores_and_retries(gate):
    gate.result = -3
    gate.call('gate_send', CTX, APP)
    assert gate.words == [(3, 24987.5), (3, -12.5)]
    gate.result = 0
    gate.call('gate_page', 0)
    assert len(gate.words) == 4


@pytest.mark.parametrize('result', [0, 0xffffffeb])
def test_chain_preserves_stock_results_and_arguments(gate, result):
    gate.m.stub(STOCK, lambda m: (m.reg('r0', result), m.reg('r1', 0x12345)))
    chain = pm.chain_cave(USB, STOCK, [], [MOD + gate.sym['gate_dest_after']])
    gate.m.load(USB, chain)
    assert gate.m.call(USB, CTX, APP, 0, 1) == result
    assert gate.m.reg('r1') == 0x12345
    assert gate.m.calls(STOCK)[0] == (CTX, APP, 0, 1)
    assert gate.words == ([] if result else [(3, 24987.5), (3, -12.5)])


def test_usb_phones_and_gate_use_owned_path_send(gate):
    sym = gate.usb()
    gate.value = 1
    gate.m.reg('r12', STOCK | 1)
    assert gate.m.call(USB + sym['um_send'], CTX, APP, 0, 1) == 0x55
    assert gate.m.calls(STOCK)[0] == (CTX, APP, 0, 6)
    expected = [(3, 30000)] if gate.profile is um.STOMP else []
    assert gate.words == expected + [(3, 22987.5), (3, 25987.5), (3, -12.5)]
    gate.words.clear()
    gate.m.call(USB + sym['um_resend'])
    assert gate.words == expected + [(3, 22987.5), (3, 25987.5), (3, -12.5)]


def test_di_blend_carrier_does_not_poison_trim_restore(gate):
    gate.call('gate_send', CTX, APP)
    gate.trim = 130000.0             # competing carrier incorrectly copied into I/O store
    gate.value = 1
    gate.call('gate_changed', 0, GLOBAL)
    assert gate.words == [(3, 24987.5), (3, -12.5)], 'invalid competing carrier is not hidden by a gain change'


@pytest.mark.parametrize('trim, kind', [(26000, 3), (-61, 3), (19, 3), (float('nan'), 3), (-6, 2)])
def test_invalid_record_with_usb_monitor_adds_no_gate_or_restore(gate, trim, kind):
    sym = gate.usb()
    gate.trim, gate.kind = trim, kind
    gate.m.reg('r12', STOCK | 1)
    assert gate.m.call(USB + sym['um_send'], CTX, APP, 0, 1) == 0x55
    assert len(gate.words) == (2 if gate.profile is um.STOMP else 1), 'only existing USB monitor words'
    previous = len(gate.words)
    gate.value = 1
    gate.call('gate_changed', 0, GLOBAL)
    assert len(gate.words) == previous


def test_standalone_phones_chain_and_gate_change(m4emu):
    gate = Gate(m4emu, um.STOMP, pm.STOMP_MENU)
    code, ph = m4emu.assemble('src/m4/phones_block.s', features.load(), IDS,
                             inc={'phones_block.inc': '@ no USB monitoring\n'})
    gate.m.load(USB, code)
    gate.m.stub(STOCK, lambda m: m.reg('r0', 0x55))
    chain_at = 0x28e64000
    gate.m.load(chain_at, pm.chain_cave(chain_at, STOCK,
                [USB + ph['phones_block_dest_before']],
                [MOD + gate.sym['gate_dest_after'], USB + ph['phones_block_dest_after']]))
    assert gate.m.call(chain_at, CTX, APP, 0, 1) == 0x55
    assert gate.words == [(3, 24987.5), (3, -12.5), (3, 19987.5)]
    gate.value = 1
    gate.call('gate_changed', 0, GLOBAL)
    assert gate.words[-2:] == [(3, 25987.5), (3, -12.5)]


def test_real_di_sender_and_global_sender_share_transport(m4emu, monkeypatch):
    from test_di_blend_m4 import DI, APPS, CTX as DI_CTX, OUT_A
    value = [1]
    original_get = DI.get_value

    def get(self, m):
        if m.reg('r0') == GLOBAL:
            m.write(m.reg('r1'), struct.pack('<II', 2, value[0]))
            m.reg('r0', 0)
        elif m.reg('r0') == 0x99:
            m.write(m.reg('r1'), struct.pack('<If', 3, self.trim))
            m.reg('r0', 0)
        else:
            original_get(self, m)

    monkeypatch.setattr(DI, 'get_value', get)
    di = DI(m4emu)
    code, sym = m4emu.assemble(gs.MODULE, features.load(), IDS,
                              inc={'gate_global.inc': um.monitor_inc(um.STOMP)})
    di.m.load(USB, code)
    assert di.set(OUT_A, 3, -12) == 0
    di.m.call(USB + sym['gate_send'], DI_CTX, APPS)
    assert di.sent == [(1, 128800), (3, 25994), (3, -6)]
    assert di.set(OUT_A, 1, -3) == 0
    value[0] = 0
    di.m.call(USB + sym['gate_changed'], 0, GLOBAL)
    assert di.sent[-3:] == [(1, 128500), (3, 24994), (3, -6)]


@pytest.mark.parametrize('profile, layout', [(um.STOMP, pm.STOMP_MENU), (um.XL, pm.XL_MENU)])
@pytest.mark.parametrize('usb', [False, True])
def test_feature_hooks_without_conflicting_with_usb_owner(profile, layout, usb):
    class Patch:
        values = {'gate_sidechain': {}, **({'usb_monitor': {}} if usb else {})}
        modules = {}

        def module(self, path, inc):
            expected = um.monitor_inc(profile) + ('' if usb else gs.guard_inc(profile))
            assert path == gs.MODULE and inc['gate_global.inc'] == expected
            names = ('gate_dest_after', 'gate_changed', 'gate_page', 'gate_io_save', 'gate_io_read')
            return {name: i for i, name in enumerate(names)}

        def chain_entry(self, address, stock, **kw):
            self.hooks.append((address, stock, kw))

        def expect(self, address, data, description):
            self.expected.append((address, data, description))

        def chain_bl(self, address, stock, **kw):
            self.calls.append((address, stock, kw))

    p = Patch()
    p.layout, p.hooks, p.expected, p.calls = layout, [], [], []
    gs.apply(p)
    assert [address for address, _, _ in p.hooks] == ([] if usb else [profile.send]) + [profile.changed, profile.page]
    init, _, lock, _, get, *_ = gs.GUARDS[profile.send]
    assert [(address, stock) for address, stock, _ in p.calls] == (
        [] if usb else [(init + 0x0e, lock), (init + 0xb0, get)])
    assert bool(p.expected) is not usb


def test_persisted_field_does_not_overlap_other_features():
    assert not setting_ids.virtual_problems()
    assert setting_ids.packing()[GLOBAL] == (112, 15, 2)
    pm.check_setting('gate_sidechain', gs.SETTINGS[0])


@pytest.mark.firmware
@pytest.mark.parametrize('profile, layout, fixture', [
    (um.STOMP, pm.STOMP_MENU, 'HX_STOMP_HXF'),
    (um.XL, pm.XL_MENU, 'HX_STOMP_XL_HXF'),
])
@pytest.mark.parametrize('usb', [False, True])
def test_built_menu_setting_and_profile_hook_abi(profile, layout, fixture, usb):
    path = os.environ.get(fixture)
    if not path:
        pytest.skip(f'{fixture} is not set')
    archive = pa.load_l6ia_from_any(path)[0]
    load = lambda n: pa.get_entry_swapped(archive, n)
    stock = reader(load(0))
    assert stock(profile.send, 4) == um.SEND_FN_STOCK
    assert stock(profile.send + 0x4a, 4) == bytes.fromhex('d6f8c81a'), 'app instance +0xac8'
    assert branch_target(profile.send + 0x5a, stock(profile.send + 0x5a, 4)) == profile.param_send
    assert stock(profile.find, 6) == bytes.fromhex('084611461a46')
    env = {'HX_GATE_SC': '1', **({'HX_USB_MONITOR': '1'} if usb else {})}
    entries, enabled = pm.menu_entries(load, features.load(), env, IDS, layout=layout)
    assert gs in enabled and (um in enabled) == usb
    read = reader(entries[0])
    for address in (profile.send, profile.changed, profile.page):
        assert branch_target(address, read(address, 4)) >= layout.base
    assert struct.pack('<HBBBBB', GLOBAL, 112, 15, 2, 1, 0) in entries[0]
    assert gs.SETTINGS[0].label.ljust(pm.VIRTUAL_LABEL_LEN, b'\0') in entries[0]
