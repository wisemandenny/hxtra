"""Firmware I/O init while USB Input Trim briefly carries a global sidechain command."""
import os
import struct

import pytest

import features
import patch_amp as pa
import patch_menu as pm
import setting_ids
from firmware import built_e0
from test_usb_monitor import Built, FLOAT, MODS, SCTX, T34_HANDLE, TRIM_ID, _built, DATA, PCTX, INST
from features import gate_sidechain as gs
from features import usb_monitor as um


@pytest.mark.firmware
def test_stomp_gate_alone_init_does_not_store_carrier(m4emu, monkeypatch):
    e0 = built_e0({'HX_GATE_SC': '1'}, MODS)
    monkeypatch.setitem(_built, 'e0', e0)
    b = Built(m4emu)
    assert b.init() == 0
    b.put(TRIM_ID, FLOAT, -6.0)
    b.last[T34_HANDLE] = struct.pack('<f', 25994.0)
    assert b.m.call(um.IO_INIT, SCTX) == 0
    assert b.value(TRIM_ID) == (FLOAT, -6.0)


def test_standalone_chain_failed_stock_does_not_read_app(m4emu):
    profile = um.STOMP
    code, symbols = m4emu.assemble(gs.MODULE, features.load(), setting_ids.by_name(),
                                   inc={'gate_global.inc': um.monitor_inc(profile)})
    mod, chain, stock = 0x28e60000, 0x28e62000, 0x28e70000
    m = m4emu.M4(code, mod)
    m.stub(stock, lambda m: (m.reg('r0', -3), m.reg('r1', 0x1234)))
    m.load(chain, pm.chain_cave(chain, stock, [], [mod + symbols['gate_dest_after']]))
    assert m.call(chain, 0x30000000, 0x30000100, 0, 1) == 0xfffffffd
    assert m.reg('r1') == 0x1234


@pytest.mark.parametrize('profile, layout', [(um.STOMP, pm.STOMP_MENU), (um.XL, pm.XL_MENU)])
def test_missing_trim_sends_nothing_and_retries(m4emu, profile, layout):
    from test_gate_global import APP, CTX, Gate
    gate = Gate(m4emu, profile, layout)
    gate.trim = None
    gate.call('gate_send', CTX, APP)
    assert gate.words == []
    gate.trim = -6
    gate.call('gate_page', 0)
    assert gate.words == [(3, 24994), (3, -6)]


PROFILES = [
    ('HX_STOMP_HXF', pm.STOMP_MENU, 0x28e20368, 0x2845e98c, 0x28e24c00, 0x28e24bb0,
     0x100034bc, 0x100034d0, 0x28e24b78, 0x28e24c78, 0x28df3550, 0x28df356c, 0x28df3574, 0x28df35fc),
    ('HX_STOMP_XL_HXF', pm.XL_MENU, 0x28e26794, 0x28461144, 0x28e2ae80, 0x28e2aef8,
     0x10003574, 0x10003588, 0x28e2af50, 0x28e2af78, 0x28df9674, 0x28df9690, 0x28df9698, 0x28df9720),
]


class Init:
    def __init__(self, m4emu, profile, usb):
        env, layout, self.init, self.store, lock, unlock, lock_rom, unlock_rom, memset, memcpy, app, count, desc, get = profile
        path = os.environ.get(env)
        if not path:
            pytest.skip(f'{env} is not set')
        archive = pa.load_l6ia_from_any(path)[0]
        load = lambda n: pa.get_entry_swapped(archive, n)
        flags = {'HX_GATE_SC': '1', **({'HX_USB_MONITOR': '1'} if usb else {})}
        entries, _ = pm.menu_entries(load, MODS, flags, setting_ids.by_name(), layout=layout)
        e0 = entries[0]
        segs = pa._parse_e0_segments(e0)
        _, off, size, base, _ = segs[6]
        self.m = m = m4emu.M4(e0[off:off + size], base)
        for _, off, size, base, _ in segs[4:6]:
            m.load(base, e0[off:off + size])
        e3 = load(3)
        model = pa.parse_entry3_full(e3)['models'][0]
        assert model['name'] == 'HelixStomp_App'
        n, table = model['words'][7], model['words'][11]
        params = [e3[table + 32 * i:table + 32 * (i + 1)] for i in range(n)]
        self.params, self.app_value, self.before_copy, self.get_result = params, -12.5, None, 0
        self.locked, self.at_unlock = False, []
        assert m.read(lock, 8) == bytes.fromhex('5ff800f0') + struct.pack('<I', lock_rom | 1)
        assert m.read(unlock, 8) == bytes.fromhex('5ff800f0') + struct.pack('<I', unlock_rom | 1)

        def lock_fn(m):
            assert m.reg('r0') == self.store + 0x4fc
            assert not self.locked
            self.locked = True

        def unlock_fn(m):
            assert m.reg('r0') == self.store + 0x4fc
            assert self.locked
            self.at_unlock.append(m.read(self.record, 8))
            self.locked = False

        def read_desc(m):
            i = m.reg('r3')
            m.write(m.reg('r2'), params[i])
            m.reg('r0', 0)

        def read_value(m):
            assert self.locked
            handle = m.reg('r2')
            record = next(p for p in params if struct.unpack_from('<I', p, 16)[0] == handle)
            kind = struct.unpack_from('<I', record, 12)[0]
            value = record[28:32]
            if struct.unpack_from('<I', record, 8)[0] == 4209:
                if self.before_copy:
                    self.before_copy()
                value = struct.pack('<f', self.app_value)
            m.write(m.reg('r3'), struct.pack('<B3x', kind) + value)
            m.reg('r0', self.get_result if struct.unpack_from('<I', record, 8)[0] == 4209 else 0)

        m.stub(lock_rom, lock_fn)
        m.stub(unlock_rom, unlock_fn)
        m.stub(memset, lambda m: m.write(m.reg('r0'), bytes([m.reg('r1') & 0xff]) * m.reg('r2')))
        m.stub(memcpy, lambda m: m.write(m.reg('r0'), m.read(m.reg('r1'), m.reg('r2'))))
        m.stub(app, lambda m: m.reg('r0', INST))
        m.stub(count, lambda m: m.reg('r0', n))
        m.stub(desc, read_desc)
        m.stub(get, read_value)
        m.u32(SCTX + 0xc, PCTX - 4)

    @property
    def record(self):
        return self.store + 3 * 0x2c + 4

    def run(self):
        result = self.m.call(self.init, SCTX)
        assert not self.locked
        return result


@pytest.mark.firmware
@pytest.mark.parametrize('profile', PROFILES, ids=['stomp', 'xl'])
@pytest.mark.parametrize('usb', [False, True])
@pytest.mark.parametrize('before', [struct.pack('<If', 3, -6.0), struct.pack('<II', 0, 0),
                                    struct.pack('<If', 3, 25000)])
def test_firmware_init_guards_carrier_under_lock(m4emu, profile, usb, before):
    b = Init(m4emu, profile, usb)
    assert b.run() == 0
    b.m.write(b.record, before)
    b.app_value = -6
    b.before_copy = lambda: setattr(b, 'app_value', 25994)
    assert b.run() == 0
    assert b.m.read(b.record, 8) == before
    assert b.at_unlock[-1] == before, 'carrier is removed before the store mutex is released'


@pytest.mark.firmware
@pytest.mark.parametrize('profile', PROFILES, ids=['stomp', 'xl'])
@pytest.mark.parametrize('usb', [False, True])
@pytest.mark.parametrize('app_value', [-60.0, 0.0, 18.0])
def test_firmware_init_preserves_stock_valid_app_copy(m4emu, profile, usb, app_value):
    b = Init(m4emu, profile, usb)
    assert b.run() == 0
    b.m.write(b.record, struct.pack('<If', 3, -6.0))
    b.app_value = app_value
    assert b.run() == 0
    assert b.m.read(b.record, 8) == struct.pack('<If', 3, app_value)
    assert b.at_unlock[-1] == struct.pack('<If', 3, app_value)


@pytest.mark.firmware
@pytest.mark.parametrize('profile', PROFILES, ids=['stomp', 'xl'])
@pytest.mark.parametrize('usb', [False, True])
def test_failing_parameter_read_keeps_stock_error_and_restores_record(m4emu, profile, usb):
    b = Init(m4emu, profile, usb)
    assert b.run() == 0
    before = struct.pack('<If', 3, -6.0)
    b.m.write(b.record, before)
    b.app_value, b.get_result = 25994, -3
    assert b.m.call(b.init, SCTX) == 0xfffffffd
    assert b.m.read(b.record, 8) == before
    assert b.locked, 'stock error exit does not unlock'
