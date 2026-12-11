"""tools/features/build_info.py and src/m4/build_info.s: the reply an editor gets to command 0x50, packed when the firmware is
built, with each setting's value read when asked; the command's registration; and the build on the stock firmware."""
import os
import struct

import msgpack
import pytest

import features


def unpack(data):
    """The reply as an editor reads it: Line 6's strings, NUL-terminated, as text."""
    def clean(v):
        if isinstance(v, bytes):
            assert v.endswith(b'\0'), v
            return v[:-1].decode()
        if isinstance(v, list):
            return [clean(x) for x in v]
        if isinstance(v, dict):
            return {clean(k): clean(x) for k, x in v.items()}
        return v
    return clean(msgpack.unpackb(data, raw=True, strict_map_key=False))
import patch_amp as pa
import patch_menu as pm
import usb_commands
from features import build_info as bi

MOD = 0x28e60000
REGISTER, NO_PARAMS, USB_REPLY = 0x28e165f0, 0x28e19205, 0x28e15b30
STREAM, REQ = 0x28840000, 0x28841000
SETTINGS = [('setlists.enabled', 0xf9, 1, 0), ('tuner.activation', 0xe0, 1, 0), ('dsp_meter.total', 0xd3, 2, 0)]


def test_the_command_is_claimed():
    assert usb_commands.by_feature()['build_info'] == bi.usb_commands.by_feature()['build_info'] == 0x50
    assert 0x50 in usb_commands.FREE


@pytest.mark.parametrize('names', [[], ['bpm', 'setlists'], [f'feature_{n}' for n in range(20)]])
def test_the_packed_reply_is_messagepack_with_zero_values(names):
    data, slots = bi.reply(names, 3, SETTINGS)
    assert unpack(data) == \
        {0: bi.VERSION, 1: names, 2: 3, 3: {name: 0 for name, *_ in SETTINGS}}
    assert [(pid, top, default) for _, pid, top, default in slots] == [s[1:] for s in SETTINGS]
    assert all(data[o - 1] == 0xce for o, *_ in slots)


class Info:
    """build_info.s in the M4 with the settings getter and the reply writer modelled."""

    def __init__(self, m4emu, names, nam, settings, values):
        code, self.sym = m4emu.assemble('src/m4/build_info.s', features.load(), {},
                                        inc={'usb.inc': usb_commands.inc('build_info'), 'info.inc': bi.info_inc(names, nam, settings)})
        self.m = m = m4emu.M4(code, MOD)
        self.values, self.replies = values, []

        def get(m):
            pid = m.reg('r0')
            if pid in self.values:
                m.u32(m.reg('r1') + 4, self.values[pid])
                m.reg('r0', 0)
            else:
                m.reg('r0', 0xffffffff)

        def reply(m):
            self.replies.append((m.reg('r0'), m.reg('r1'), m.reg('r2'), bytes(m.read(m.reg('r3'), m.stack_args(1)[0]))))
            m.reg('r0', 0)

        m.stub(pm.STOMP_MENU.get, get)
        m.stub(USB_REPLY, reply)
        m.stub(REGISTER, lambda m: m.reg('r0', 0))

    def ask(self, seq=0x77):
        self.m.write(REQ + 0xc, struct.pack('<H', seq))
        self.replies.clear()
        self.m.call(MOD + self.sym['build_info_cmd'], STREAM, REQ)
        (stream, s, status, data), = self.replies
        assert (stream, s, status) == (STREAM, seq, 0)
        return unpack(data)


def test_register_adds_the_command_with_no_parameters(m4emu):
    info = Info(m4emu, [], 0, [], {})
    info.m.call(MOD + info.sym['build_info_register'])
    (cmd, desc, _, _), = info.m.calls(REGISTER)
    assert cmd == 0x50
    assert struct.unpack('<3I', info.m.read(desc, 12)) == (MOD + info.sym['build_info_cmd'] | 1, NO_PARAMS | 1, 0)


def test_the_reply_reads_each_setting_when_asked(m4emu):
    info = Info(m4emu, ['dsp_meter', 'setlists', 'tuner'], 2, SETTINGS, {0xf9: 1, 0xe0: 1, 0xd3: 2})
    assert info.ask() == {0: 1, 1: ['dsp_meter', 'setlists', 'tuner'], 2: 2,
                          3: {'setlists.enabled': 1, 'tuner.activation': 1, 'dsp_meter.total': 2}}
    info.values[0xf9] = 0
    assert info.ask(seq=0x78)[3]['setlists.enabled'] == 0, 'Setlists turned Off on the unit'


def test_an_unset_or_out_of_range_setting_reads_as_its_default(m4emu):
    info = Info(m4emu, ['dsp_meter'], 0, [('dsp_meter.total', 0xd3, 2, 1), ('tuner.activation', 0xe0, 1, 0)], {0xd3: 7})
    assert info.ask()[3] == {'dsp_meter.total': 1, 'tuner.activation': 0}


def test_no_settings_and_no_nam(m4emu):
    assert Info(m4emu, [], 0, [], {}).ask() == {0: 1, 1: [], 2: 0, 3: {}}


def test_build_lists_the_features_on_and_their_settings(monkeypatch):
    stock = os.environ.get('HX_STOMP_HXF')
    if not stock:
        pytest.skip('HX_STOMP_HXF is not set')
    archive = pa.load_l6ia_from_any(stock)[0]
    load = lambda index: pa.get_entry_swapped(archive, index)
    seen = {}
    real = bi.info_inc
    monkeypatch.setattr(bi, 'info_inc', lambda *a: seen.setdefault('args', a) and real(*a))
    monkeypatch.setenv('HX_NAM_SLOTS', '0')
    flags = {'HX_BUILD_INFO': '1', 'HX_DSP_METER': '1', 'HX_BPM': '1'}
    pm.menu_entry0(load(0), features.load(), flags, None, others=load)
    names, nam, settings = seen['args']
    assert names == ['bpm', 'build_info', 'dsp_meter', 'splash'] and nam == 0, 'splash has no flag: always built'
    assert [s[0] for s in settings if s[0].startswith('dsp_meter.')] == ['dsp_meter.browser', 'dsp_meter.blocks', 'dsp_meter.total']
