"""Check the Hum Filter model, controls, and boot-stream code in built images."""
import struct

import pytest

import block3
import entry4_blob
import kit_patch_amp as kit
import m4cache
import patch_hum_filter as hum
import visa_dis
from firmware import reader
from test_block3 import build, entry2_of, env_of
from test_click import browser, pmap


@pytest.mark.firmware
@pytest.mark.parametrize('stock_var, slots, extra', [
    ('HX_STOMP_HXF', 0, ()),
    ('HX_STOMP_XL_HXF', 0, ()),
    ('HX_STOMP_HXF', 2, ('HX_CLICK',)),
    ('HX_STOMP_XL_HXF', 2, ('HX_CLICK',)),
])
def test_build_registers_hum_filter(tmp_path, stock_var, slots, extra):
    flags = ' '.join((f'HX_NAM_SLOTS={slots}', *extra, hum.FLAG))
    stdout, out = build(tmp_path, flags, stock_var)
    assert 'ALL OK' in stdout
    got, want = entry2_of(out, flags)
    assert got == want <= block3.ENTRY2_MAX
    image = kit.load_l6ia_from_any(str(out))[0]
    model = kit.find_model(kit.parse_entry3_full(kit.get_entry_swapped(image, 3)), hum.NAME)
    name_idx = model['words'][2]
    assert (hum.DISPLAY, [(1, name_idx, hum.DISPLAY)]) in browser(image)[hum.FOLDER[0]]
    assert model['displayName'] == hum.DISPLAY
    assert [(p['name'], p['type']) for p in model['params']] == [('Mains', 1), ('Amount', 3), ('Learn', 1)]
    assert [model['params'][0]['meta'][key] for key in ('false', 'true')] == ['50 Hz', '60 Hz']

    e0 = kit.get_entry_swapped(image, 0)
    device = kit.e0_device(kit._parse_e0_segments(e0))
    read = reader(e0)
    addr, = struct.unpack('<I', read(device.TAB1_BASE_PTRS[0], 4))
    _, count = kit._decode_thumb_movw(read(device.TAB1_CNT_INSN, 4))
    rows = struct.iter_unpack('<IHHI', read(addr, 12 * count))
    assert [r for r in rows if r[1] == hum.PRESET_ID] == [(name_idx, 383, 0, hum.DSP_COST)]

    e4 = kit.get_entry_swapped(image, 4)
    words = struct.unpack(f'<{len(e4) // 4}I', e4)
    blob = entry4_blob.blob(words, model['blob_index'])
    _, nodes, edges, slots_map = pmap(blob)
    writers = {node[3][1]: k for k, node in nodes.items() if node[0] == 1}
    assert {src: dst for src, dst, _, _ in edges} == {slots_map[i]: writers[i + 4] for i in (1, 2, 3)}

    raw = next(e for e in kit.l6ia.parse(image) if e['index'] == 2)
    e2 = image[raw['payload_off']:raw['payload_off'] + raw['payload_len']]
    dsp = visa_dis.parse_entry2(e2)
    dm, pm = block3.place(hum.FLAG, env_of((hum.FLAG, *extra), slots))
    sections, syms = hum.assembled(dm, pm)
    for section in sections:
        memory = dsp.pm if section.kind == 'pm' else dsp.dm
        assert tuple(memory[section.addr + k] for k in range(len(section.words))) == tuple(section.words)
    hooked = [(pid, a) for pid, a in kit.UNUSED_SHARC_PRIMS if dsp.dm[a + 5] == syms['CUSTOM_AMP_ENTRY']]
    assert len(hooked) == 1
    assert hooked[0][0] not in (0x9c75, 0x0128)
    graph = entry4_blob.parse_composite(entry4_blob.blob(words, 0), entry4_blob.top_type(blob))
    assert [(m['flags'], m['n_in'], m['n_out']) for m in graph['members']] == [(4, 0, 1), (0, 1, 1), (8, 1, 0)]
    assert graph['members'][1]['type_id'] == hooked[0][0]


@pytest.mark.firmware
def test_stomp_build_with_every_web_option(tmp_path):
    flags = m4cache.web_flags() + m4cache.with_riders(m4cache.web_dsp()) + m4cache.web_options()
    stdout, out = build(tmp_path, ' '.join(('HX_NAM_SLOTS=0', *flags)))
    assert 'ALL OK' in stdout
    models = kit.parse_entry3_full(kit.get_entry_swapped(kit.load_l6ia_from_any(str(out))[0], 3))
    assert kit.find_model(models, hum.NAME)['displayName'] == hum.DISPLAY
