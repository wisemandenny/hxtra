"""HX_LOAD_METER=1, the DSP side: the lines of src/sharc/overload_guard.asm that send the DSP's load for the DSP meter's total,
run in ssim as tests/test_overload_guard.py runs the guard. The M4 side: tests/test_dsp_meter.py."""
import re
import struct
from pathlib import Path

import pytest

import block3
import patch_overload as po
import test_overload_guard as guard
import visa_dis
from firmware import stock
from test_overload_guard import F0, IRPTEN, KEEP, MODE1, RUN, SLEEP, STEP, TAG, entry2, image       # noqa: F401 (image: a fixture)

pytestmark = pytest.mark.firmware

IDLE, LWORD, LTAG, LEVERY = 0xc2fd5, 249, 0x10AD0000, 64


@pytest.fixture
def wait(image, monkeypatch):
    """guard.wait() in a build with the load meter, with the stock load word and the blocks left until the next write."""
    monkeypatch.setenv('HX_LOAD_METER', '1')

    def run(bucket, idle, left, **kw):
        _, syms = po.assembled(guard.DM_AT, guard.PM_AT)

        class Loaded(guard.Clock):
            started = False

            def step(self):
                if not self.started:
                    self.started = True
                    self.wr(IDLE, struct.unpack('<I', struct.pack('<f', idle))[0])
                    self.wr(syms['AY_C'], left)
                    for k in range(2):
                        self.wr(F0 + k * STEP + LWORD, 0)
                return super().step()

        with monkeypatch.context() as m:
            m.setattr(guard, 'Clock', Loaded)
            return guard.wait(image, bucket, **kw)
    return run


def load_words(s):
    return [s.rd(F0 + k * STEP + LWORD) for k in range(2)]


def test_writes_the_idle_share_once_in_64_blocks(wait):
    s, syms = wait(1_280_000, idle=61.0, left=1)
    assert s.pc == RUN and load_words(s) == [LTAG | 61] * 2 and s.rd(syms['AY_C']) == LEVERY
    assert (s.u[guard.I7], s.u[guard.I6], s.u[MODE1]) == (0xc8000, 0xc8010, IRPTEN)
    assert [k for k in KEEP if s.u[k] != 0x9000 + k] == []
    writes = [m for a, v, m in s.log if a in (F0 + LWORD, F0 + STEP + LWORD) and v]
    assert len(writes) == 2 and not any(m & IRPTEN for m in writes)         # written with interrupts off
    s, syms = wait(1_280_000, idle=61.0, left=5)
    assert s.pc == RUN and load_words(s) == [0, 0] and s.rd(syms['AY_C']) == 4


@pytest.mark.parametrize('bucket', [0, -1, -500_000])
def test_says_100_while_the_bucket_is_spent(wait, bucket):
    """Past 100% the idle task does not run and the load word keeps what it last said: with the bucket at 0 or less (the tasks
    under the audio task are owed time) the idle share sent is 0."""
    s, _ = wait(bucket, idle=38.0, left=1)
    assert load_words(s) == [LTAG | 0] * 2
    assert s.rd(IDLE) == struct.unpack('<I', struct.pack('<f', 38.0))[0]        # the stock word is only read
    s, _ = wait(1, idle=38.0, left=1)
    assert load_words(s) == [LTAG | 38] * 2


def test_keeps_a_long_payloads_words_and_waits_for_the_link(wait):
    s, _ = wait(1_280_000, idle=61.0, left=1, lengths=(LWORD - 1, 10))
    assert load_words(s) == [0, LTAG | 61]
    s, _ = wait(1_280_000, idle=61.0, left=1, frame0=0)
    assert s.pc == RUN and load_words(s) == [0, 0]


def test_the_guard_still_drops_blocks(wait):
    s, syms = wait(-500_000, idle=3.0, left=1)
    assert s.pc == SLEEP and s.rd(syms['AY_N']) == 1 and load_words(s) == [LTAG | 0] * 2
    assert s.rd(F0 + po.WORD) == TAG | 1


def test_no_other_frame_word_is_the_load_meters():
    """The words of the frame's tail the repository's other DSP code writes: the GR meter's, the I/O meters', the guard's."""
    sharc = Path(po.ASM).parent
    words = {name: {int(n) for n in re.findall(r'^\s*DM\((\d+), I4\) = ', (sharc / f'{name}.asm').read_text(), re.M)
                    if int(n) >= 100} for name in ('gr', 'io_meter')}       # under 100: their own tables
    assert words == {'gr': {200, 216, 217, 218, 250, 251}, 'io_meter': set(range(219, 225))}
    assert LWORD not in words['gr'] | words['io_meter'] | {po.WORD}
    assert re.search(r'^\.equ LWORD,\s+%d\b' % LWORD, Path(po.ASM).read_text(), re.M)
    # no other DSP source finds the outgoing frames
    assert {p.name for p in sharc.glob('*.asm') if re.search(r'0xc4cc5|FRAME0|0xD00FECAF', p.read_text(), re.I)} == \
        {'gr.asm', 'io_meter.asm', 'overload_guard.asm'}


def test_left_out_without_its_flag_and_counted_by_block3(monkeypatch):
    monkeypatch.delenv('HX_LOAD_METER', raising=False)
    plain = po.dsp_size()
    assert 'AY_C' not in po.assembled(guard.DM_AT, guard.PM_AT)[1]
    monkeypatch.setenv('HX_LOAD_METER', '1')
    assert po.dsp_size() == block3.size(po.FLAG, option=True) == (plain[0] + 1, plain[1] + 33)
    assert block3.size(po.FLAG) == plain


def test_patch_puts_the_longer_code_where_block3_places_it(monkeypatch):
    monkeypatch.setenv(block3.VAR, '0')
    monkeypatch.setenv('HX_LOAD_METER', '1')
    out = po.patch_dsp(stock(), log=lambda *a: None)
    img = visa_dis.parse_entry2(entry2(out))
    secs, syms = po.assembled(*po.dsp_place())
    assert (img.sw[po.HOOK] << 16 | img.sw[po.HOOK + 1]) == syms['AY_WAIT']
    for sec in secs:
        mem = img.pm if sec.kind == 'pm' else img.dm
        assert [mem.get(sec.addr + k, 0) for k in range(len(sec.words))] == list(sec.words)
