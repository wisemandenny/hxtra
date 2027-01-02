#!/usr/bin/env python3
"""Add the mono Hum Filter to an HX Stomp or HX Stomp XL image."""
import argparse
import math
from pathlib import Path

import block3
import fx_block
import kit_patch_amp as kit

FLAG = 'HX_HUM_FILTER'
ASM = Path(__file__).resolve().parents[1] / 'src' / 'sharc' / 'hum_filter.asm'
NAME, DISPLAY = 'HD2_EQHumFilterMono', 'Hum Filter'
FOLDER = (4, 'Hum Filter')
PRESET_ID = 383                     # Presets store this ID.
DSP_COST = 200
PARAMS = [
    fx_block.param(1, 'Mains', 5, 1, 0, 0, 0, [('false', '50 Hz'), ('true', '60 Hz')]),
    fx_block.param(2, 'Amount', 6, 3, 0.0, 1.0, 1.0),
    fx_block.param(3, 'Learn', 7, 1, 0, 0, 0, [('false', 'Off'), ('true', 'On')]),
]


def coefficients(mains):
    for rate in (3000, 48000):
        for harmonic in (1, 2, 3):
            hz = mains * harmonic
            g = math.tan(math.pi * hz / rate)
            k = 3 / hz
            a1 = 1 / (1 + g * (g + k))
            yield from (a1, g * a1, g * g * a1, k)


def dsp_asm(dm):
    src = ASM.read_text().replace('HUM_DM_BASE', hex(dm))
    for mains in (50, 60):
        words = ', '.join(hex(fx_block.f32(v)) for v in coefficients(mains))
        src = src.replace(f'HUM_COEFFS_{mains}', words)
    return src


def assembled(dm, pm):
    return kit.sasm.assemble(dsp_asm(dm).replace('KIT_PM_BASE', hex(pm)), ASM.name)


def dsp_size():
    sections, _ = assembled(0xc0000, 0x8c200)
    return tuple(sum(len(s.words) for s in sections if s.kind == kind) for kind in ('dm', 'pm'))


def add_hum_filter(image):
    dm, pm = block3.place(FLAG)
    return fx_block.add_block(image, NAME, DISPLAY, FOLDER, PRESET_ID, DSP_COST, PARAMS,
                              dsp_asm(dm), ASM.name, pm)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input')
    parser.add_argument('output')
    parser.add_argument('--donor', help='stock HXF when converting raw L6IA to HXF')
    args = parser.parse_args()
    image, is_hxf = kit.load_l6ia_from_any(args.input)
    out, _ = add_hum_filter(image)
    kit.save_l6ia_to_any(out, args.output, donor_hxf=args.input if is_hxf else args.donor)


if __name__ == '__main__':
    main()
