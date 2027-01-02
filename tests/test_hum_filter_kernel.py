"""Run the mono Hum Filter's assembled instructions on the SHARC simulator."""
import numpy as np
import pytest

import patch_hum_filter as hum
import ssim

B, FS = 16, 48000
SECTIONS, SYMS = hum.assembled(0xc0000, 0x8c200)


class Kernel:
    def __init__(self, mains=50, share=None):
        self.sim = share.sim if share else ssim.Sim()
        self.base = 0xb3000 + (0x200 if share else 0)
        if not share:
            self.sim.strict_cbufen = True
            self.sim.load(SECTIONS)
        self.set('MAINS', int(mains == 60))
        self.set('AMOUNT', ssim.f2b(1.0))
        self.set('LEARN', 0)
        self.block(np.zeros(B))

    def set(self, key, value):
        self.sim.wr(self.base + SYMS[key], value)

    def get(self, key):
        return self.sim.rd(self.base + SYMS[key])

    def block_words(self, words, in_place=False):
        sim = self.sim
        bi, bo = 0xb8000, 0xb8100
        if in_place:
            bo = bi
        for k, word in enumerate(words):
            sim.wr(bi + k, int(word))
        for reg, val in ((0x10, self.base), (0x11, bi), (0x12, bo)):
            sim.set(reg, val)
        sim.call(SYMS['CUSTOM_AMP_ENTRY'])
        return [sim.rd(bo + k) for k in range(B)]

    def block(self, x):
        return [ssim.b2f(w) for w in self.block_words(map(ssim.f2b, x))]

    def run(self, x):
        return np.array([self.block(x[k:k + B]) for k in range(0, len(x), B)]).ravel()


def tone(hz, seconds, amplitude=0.02):
    return amplitude * np.sin(2 * np.pi * hz / FS * np.arange(round(FS * seconds)))


@pytest.mark.parametrize('mains', (50, 60))
def test_four_second_profile_and_selective_filtering(mains):
    k = Kernel(mains)
    harmonic, absent = (3, 2) if mains == 50 else (2, 3)
    profile = 1 | (1 << (harmonic - 1))
    frequencies = (mains + 0.1, harmonic * (mains + 0.1), absent * mains, 82.41, 123.47)
    capture = tone(frequencies[0], 4) + tone(frequencies[1], 4)
    k.set('LEARN', 1)
    assert np.array_equal(k.run(capture[:-B]), capture[:-B].astype('f'))
    assert k.get('LEFT') == 1 and k.get('RESULT') == SYMS['LEARNING']
    assert np.array_equal(k.block(capture[-B:]), capture[-B:].astype('f'))
    assert k.get('LEFT') == 0 and k.get('RESULT') == SYMS['READY']
    assert k.get('PROFILE') == profile

    # 123.47 Hz is B2, only 3.47 Hz from the 60 Hz profile's second notch.
    play = sum(tone(hz, 1, amp) for hz, amp in zip(frequencies, (0.02, 0.02, 0.02, 0.1, 0.08)))
    y = k.run(play)
    assert k.get('RESULT') == SYMS['READY'] and k.get('PROFILE') == profile
    # Fit the tones together so energy from B2 does not leak into the estimate.
    p = 2 * np.pi / FS * np.arange(len(y) // 2)[:, None] * frequencies
    basis = np.column_stack((np.cos(p), np.sin(p)))
    fitted = np.linalg.lstsq(basis, y[len(y) // 2:], rcond=None)[0]
    magnitudes = np.hypot(*fitted.reshape(2, -1))
    assert all(magnitudes[:2] < 0.004)
    assert magnitudes[2] == pytest.approx(0.02, rel=0.015)
    assert magnitudes[3] == pytest.approx(0.1, rel=0.015)
    assert magnitudes[4] == pytest.approx(0.08, rel=0.10)

    # After the hum decays, a fast attack remains close to dry on and across a block edge.
    k.run(np.zeros(FS))
    attack = np.zeros(B * 8)
    attack[B - 1] = 0.75
    hit = k.run(attack)
    assert np.max(np.abs(hit - attack)) < 0.001
    assert np.max(np.abs(np.diff(hit - attack))) < 0.001

    k.set('AMOUNT', 0)
    words = [0x80000000, 0, ssim.f2b(-0.4), ssim.f2b(0.7)] * 4
    assert k.block_words(words, in_place=True) == words

    other = Kernel(mains, share=k)
    assert other.block_words(words) == words
    assert other.get('PROFILE') == 0 and k.get('PROFILE') == profile
    k.set('MAINS', int(mains == 50))
    assert k.block_words(words) == words
    assert k.get('RESULT') == SYMS['IDLE']


@pytest.mark.parametrize('invalid', ('silence', 'first-half-only', 'off-frequency'))
def test_invalid_capture_retrigger_and_no_learning_on_load(invalid):
    k = Kernel()
    k.set('SEEN', 0)
    k.set('LEARN', 1)
    zero = np.zeros(B)
    k.block(zero)
    assert k.get('RESULT') == SYMS['IDLE']
    k.set('LEARN', 0)
    k.block(zero)
    k.set('LEARN', 1)
    k.run(tone(50, 0.02))
    assert k.get('LEFT') == SYMS['CALLS'] - 60
    k.set('LEARN', 0)
    k.block(zero)
    k.set('LEARN', 1)
    k.block(zero)
    assert k.get('LEFT') == SYMS['CALLS'] - 1
    remaining = np.zeros(4 * FS)
    if invalid == 'first-half-only':
        remaining[:FS] = tone(50, 1)
    elif invalid == 'off-frequency':
        remaining = tone(82.41, 4)
    k.run(remaining[B:])
    assert k.get('LEFT') == 0 and k.get('RESULT') == SYMS['NO_HUM']
    x = tone(50, 0.1)
    assert np.array_equal(k.run(x), x.astype('f'))
    assert k.get('PROFILE') == 0
