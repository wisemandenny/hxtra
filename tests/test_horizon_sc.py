"""Horizon detector sidechain against the actual stock detector and graph."""
import os

import pytest

import patch_amp as pa
import patch_sidechain as sc
import ssim
import visa_dis
from test_gate_sc import ctrl, dsp, f2u, input_block, writes
from test_gate import entries


@pytest.fixture(scope='module', params=['HX_STOMP_HXF', 'HX_STOMP_XL_HXF'])
def stock(request):
    path = os.environ.get(request.param)
    if not path:
        pytest.skip(f'{request.param} is not set')
    return visa_dis.load(path), pa.load_l6ia_from_any(path)[0]


def setup(s, state, signal, output, pm, offset=0):
    for k, v in enumerate((0.2, 0.6, 0.4, 1.0, 0.0, 1.0, 0.25)):
        s.wr(state + k, f2u(v))
    for k in range(17):
        s.wr(signal + k, f2u(0.03 + (k % 16) / 128))
    for k, v in enumerate((0.0, 0.0, 0.0)):
        s.wr(pm + k, f2u(v))
    s.wr(pm + 3, 0x7600)
    for a, v in ((0x9d5fc, 0x7800), (0x9d5fa, 0x7801),
                 (0x9d5f9, 0x7802), (0x9d5f8, 0x7900),
                 (0x7800, 16), (0x7801, 0), (0x7802, 0)):
        s.wr(a, v)
    s.u[0x10], s.u[0x11], s.u[0x12], s.u[0x18] = state, signal + offset, output, pm
    s.u[0x41] = signal
    s.strict_cbufen = True


@pytest.mark.firmware
@pytest.mark.parametrize('mode', [0, ssim.CBUFEN, ssim.CBUFEN | ssim.PEYEN,
                                  ssim.CBUFEN | ssim.PEYEN | ssim.BDCST1])
@pytest.mark.parametrize('active', [False, True])
@pytest.mark.parametrize('offset', [0, 15])
def test_real_detector_state_publisher_and_circular_registers(stock, mode, active, offset):
    image, _ = stock
    wrapped, sym = dsp(image)
    reference, _ = dsp(image)
    state, sig, out, pm = 0x7400, 0x7000, 0x7000, 0x8000
    ctrl(wrapped, sym, state, sc.SC_PID, f2u(active), entry='CTRL_23A4')
    key = [0.2 + k / 128 for k in range(16)]
    input_block(wrapped, sym, key, key)
    for s in (wrapped, reference):
        setup(s, state, sig, out, pm, offset)
        s.u[ssim.U_MODE1] = mode
    original = [wrapped.rd(sig + k) for k in range(17)]
    if active:
        # Reference runs the unchanged kernel on a ring containing the capture.
        for k, v in enumerate(key):
            reference.wr(sig + ((offset + k) % 16 if mode & ssim.CBUFEN else offset + k), f2u(v))
        if mode & ssim.CBUFEN:
            reference.wr(sig + 16, reference.rd(sig))
        reference.u[0x12] = 0x7200
    wrapped.call(sym['ENTRY_23A4'])
    reference.call(sc.HORIZON_ORIG)
    if active:
        assert [wrapped.rd(sig + k) for k in range(17)] == original
        assert [wrapped.rd(sym['SC_HOUT'] + k) for k in range(17)] == [
            reference.rd(0x7200 + k) for k in range(17)]
    else:
        assert [wrapped.rd(sig + k) for k in range(17)] == [reference.rd(sig + k) for k in range(17)]
    assert [wrapped.rd(pm + k) for k in range(4)] == [reference.rd(pm + k) for k in range(4)]
    assert [wrapped.rd(state + k) for k in range(7)] == [reference.rd(state + k) for k in range(7)]
    assert [wrapped.rd(0x7900 + k) for k in range(9)] == [reference.rd(0x7900 + k) for k in range(9)]
    assert wrapped.rd(0x7801) == reference.rd(0x7801) == 1
    assert wrapped.u[:16] == reference.u[:16]
    for reg in (0x11, 0x31, 0x32, 0x41, ssim.U_MODE1):
        assert wrapped.u[reg] == reference.u[reg]
    assert wrapped.u[0x12] == out + 16


@pytest.mark.firmware
def test_instance_reuse_cannot_opt_in_another_model(stock):
    image, _ = stock
    init = [line.text for line in visa_dis.disasm(image.sw, sc.HORIZON_INIT, sc.HORIZON_INIT + 0x20)]
    assert 'R15 = PASS R4' in init and 'I4 = R15' in init and 'R4 = DM(I4,M5)' in init
    s, sym = dsp(image)
    state, other = 0x7400, 0x7440
    ctrl(s, sym, state, sc.SC_PID, f2u(1), entry='CTRL_23A4')
    ctrl(s, sym, other, sc.SC_PID, f2u(1), entry='CTRL_23A4')
    ctrl(s, sym, state, 1, 0, entry='CTRL_23A4')
    assert s.rd(sym['FAKE_CTRL']) == 0x888
    s.wr(0x6000, state)
    s.u[4], s.u[8], s.u[12], s.u[0x34] = 0x6000, 0x8888, 0x9999, 7
    s.u[ssim.U_MODE1] = ssim.PEYEN | ssim.BDCST9
    s.call(sym['INIT_23A4'])
    assert s.rd(sym['FAKE_CTRL']) == 0x6000
    assert (s.u[4], s.u[8], s.u[12], s.u[0x34], s.u[ssim.U_MODE1]) == (
        0x6000, 0x8888, 0x9999, 7, ssim.PEYEN | ssim.BDCST9)
    assert [s.rd(sym['SC_TAB'] + k * 4) for k in range(2)] == [0, other]
    input_block(s, sym, [0.8] * 16, [0.8] * 16)
    reference, _ = dsp(image)
    for sim in (s, reference):
        setup(sim, state, 0x7000, 0x7000, 0x8000)
        sim.u[ssim.U_MODE1] = ssim.CBUFEN
    s.call(sym['ENTRY_23A4'])
    reference.call(sc.HORIZON_ORIG)
    assert [s.rd(0x7000 + k) for k in range(16)] == [reference.rd(0x7000 + k) for k in range(16)]
    assert [s.rd(0x8000 + k) for k in range(4)] == [reference.rd(0x8000 + k) for k in range(4)]


@pytest.mark.firmware
def test_enabled_without_capture_executes_stock(stock):
    image, _ = stock
    s, sym = dsp(image)
    reference, _ = dsp(image)
    ctrl(s, sym, 0x7400, sc.SC_PID, f2u(1), entry='CTRL_23A4')
    for sim in (s, reference):
        setup(sim, 0x7400, 0x7000, 0x7000, 0x8000)
        sim.u[ssim.U_MODE1] = ssim.CBUFEN
    reference.u[:0x50] = s.u[:0x50]
    s.call(sym['ENTRY_23A4'])
    reference.call(sc.HORIZON_ORIG)
    assert [s.rd(0x7000 + k) for k in range(16)] == [reference.rd(0x7000 + k) for k in range(16)]
    assert [s.rd(0x8000 + k) for k in range(4)] == [reference.rd(0x8000 + k) for k in range(4)]
    assert s.u[:0x50] == reference.u[:0x50]


@pytest.mark.firmware
def test_global_force_preserves_horizon_block_selection(stock):
    image, _ = stock
    wrapped, sym = dsp(image)
    ctrl(wrapped, sym, 0x7400, sc.SC_PID, 0, entry='CTRL_23A4')
    for force in (1, 0):
        wrapped.wr(sym['SC_FORCE'], force)
        input_block(wrapped, sym, [0.8] * 16, [0.8] * 16)
        reference, _ = dsp(image)
        for sim in (wrapped, reference):
            setup(sim, 0x7400, 0x7000, 0x7100, 0x8000)
            sim.u[ssim.U_MODE1] = ssim.CBUFEN
        if force:
            for k in range(17):
                reference.wr(0x7000 + k, f2u(0.8))
        wrapped.call(sym['ENTRY_23A4'])
        reference.call(sc.HORIZON_ORIG)
        out = sym['SC_HOUT'] if force else 0x7100
        assert [wrapped.rd(out + k) for k in range(16)] == [reference.rd(0x7100 + k) for k in range(16)]
        assert wrapped.rd(sym['SC_TAB'] + 1) == 0


@pytest.mark.firmware
def test_two_instances_consume_capture_independently_then_fall_back(stock):
    image, _ = stock
    s, sym = dsp(image)
    states = (0x7400, 0x7440)
    for state in states:
        ctrl(s, sym, state, sc.SC_PID, f2u(1), entry='CTRL_23A4')
    input_block(s, sym, [0.8] * 16, [0.8] * 16)
    for state in states:
        reference, _ = dsp(image)
        for sim in (s, reference):
            setup(sim, state, 0x7000, 0x7100, 0x8000)
            sim.u[ssim.U_MODE1] = ssim.CBUFEN
        for k in range(17):
            reference.wr(0x7000 + k, f2u(0.8))
        s.call(sym['ENTRY_23A4'])
        reference.call(sc.HORIZON_ORIG)
        assert [s.rd(sym['SC_HOUT'] + k) for k in range(16)] == [reference.rd(0x7100 + k) for k in range(16)]
    reference, _ = dsp(image)
    for sim in (s, reference):
        setup(sim, states[0], 0x7000, 0x7100, 0x8000)
        sim.u[ssim.U_MODE1] = ssim.CBUFEN
    s.call(sym['ENTRY_23A4'])
    reference.call(sc.HORIZON_ORIG)
    assert [s.rd(0x7100 + k) for k in range(16)] == [reference.rd(0x7100 + k) for k in range(16)]


def audio_member(s, primitive, source, destination, state, pm):
    s.u[0x10] = s.u[0x40] = state
    s.u[0x11], s.u[0x12], s.u[0x18] = source, destination, pm
    if primitive == 0x102:
        s.wr(state + 8, f2u(1))
        s.call(0x8ce8a)
    else:
        s.wr(state, f2u(1))
        s.wr(pm, f2u(1))
        s.call(0x8d7f5)


@pytest.mark.firmware
def test_stereo_graph_stock_audio_members_overwrite_first_detector_buffer(stock):
    image, _ = stock
    wrapped, sym = dsp(image)
    reference, _ = dsp(image)
    ctrl(wrapped, sym, 0x7400, sc.SC_PID, f2u(1), entry='CTRL_23A4')
    input_block(wrapped, sym, [0.8] * 16, [0.8] * 16)
    for s in (wrapped, reference):
        setup(s, 0x7400, 0x7200, 0x7200, 0x8000)
        s.u[ssim.U_MODE1] = ssim.CBUFEN
        for k in range(17):
            s.wr(0x7000 + k, f2u(0.2 + k / 128))
            s.wr(0x7100 + k, f2u(0.4 + k / 128))
    wrapped.call(sym['ENTRY_23A4'])
    reference.call(sc.HORIZON_ORIG)
    assert [wrapped.rd(0x7200 + k) for k in range(16)] != [reference.rd(0x7200 + k) for k in range(16)]
    for s in (wrapped, reference):
        # Members 6..9 in the stock stereo graph.
        audio_member(s, 0x102, 0x7100, 0x7100, 0x7500, 0x8100)
        audio_member(s, 0x80, 0x7100, 0x7100, 0x7520, 0x8120)
        audio_member(s, 0x102, 0x7000, 0x7200, 0x7540, 0x8140)
        audio_member(s, 0x80, 0x7200, 0x7200, 0x7560, 0x8160)
    for buf in (0x7100, 0x7200):
        assert [wrapped.rd(buf + k) for k in range(16)] == [reference.rd(buf + k) for k in range(16)]
        assert any(wrapped.rd(buf + k) for k in range(16))


@pytest.mark.firmware
def test_stereo_graph_preserves_audio_branches(stock):
    _, archive = stock
    _, w4, b0 = entries(archive)
    for name in ('HD2_GateHorizonGateMono', 'HD2_GateHorizonGateStereo'):
        info = entries(archive)[0]
        model = pa.find_model(info, name)
        blob = pa.entry4_blob.blob(w4, model['blob_index'])
        graph = pa.entry4_blob.parse_composite(b0, pa.entry4_blob.top_type(blob))['members']
        connections = [(m['type_id'], tuple(b0[m['in_off']:m['in_off'] + m['n_in']]),
                        tuple(b0[m['out_off']:m['out_off'] + m['n_out']])) for m in graph]
        if 'Stereo' in name:
            assert connections[4:9] == [(0x23a4, (2,), (2,)), (0, (2,), ()),
                                       (0x102, (1,), (1,)), (0x80, (1,), (1,)),
                                       (0x102, (0,), (2,))]
            assert connections[15:17] == [(0x23a4, (0,), (0,)), (0, (0,), ())]
            assert connections[10:12] == [(0, (1,), (3,)), (0, (2, 3), ())]
        else:
            assert connections[7:9] == [(0x23a4, (0,), (0,)), (0, (0,), ())]
            assert connections[1:4] == [(0x102, (0,), (1,)), (0x80, (1,), (1,)), (0, (1,), ())]


@pytest.mark.firmware
def test_stock_models_do_not_write_the_opt_in_pid(stock):
    _, archive = stock
    info, w4, b0 = entries(archive)
    users = set()
    for model in info['models']:
        blob = pa.entry4_blob.blob(w4, model['blob_index'])
        comp = pa.entry4_blob.top_type(blob)
        if comp is None or not 0x600000 <= comp < 0x600000 + b0[15]:
            continue
        slots = sc.core_slots(b0, comp, sc.HORIZON_CORE)
        if slots:
            users.add(model['name'])
            assert not [(path, pid) for path, pid, _ in writes(blob, sc.SC_PID)
                        if len(path) == 1 and path[0] in slots and pid == sc.SC_PID]
    assert set(sc.MODELS[4:]) < users
