"""Gate sidechain: Input Sidechain on Noise Gate, Hard Gate and Horizon Gate (issue #131), keying each by the input, as the Input
block's gate hears it, instead of by its own signal (tools/patch_sidechain.py, after the FX Loop gate and before the GR knobs).
A build with the FX Loop gate also adds the knob to FX Loop and Return.
A checkbox in the web page's DSP features (WEB 'dsp': its code takes Block 3 room, tools/block3.py) and HX_GATE_SC for build.py.
The knob's writers and the Input block's source marks reach a wrapper around the gate core (src/sharc/gate_sidechain.asm), and each
supported gate's DSP cost rises by patch_sidechain.SC_COST a core.

Global Settings > Ins/Outs > Input Sidechn defaults to Per Blk. Force In
keys eligible gates from Input at runtime without changing any saved block knob;
Per Blk resumes those values. gate_sidechain.s sends K25/26 through USB Input Trim
and immediately restores a valid current trim. This requires the DSP control
wrapper to consume those codes before every other wrapper and stock DSP.
USB monitoring owns the path send when enabled and calls this module itself;
otherwise a shared path-send hook covers boot and preset reload on Stomp/XL.
The trim guard snapshots and repairs under the stock I/O store mutex."""
import struct
from features import Setting
from features import usb_monitor as um
import patch_menu as pm

FLAG = 'HX_GATE_SC'
WEB = 'dsp'
XL_PORTED = True
MENU = 'Ins/Outs'
SETTINGS = (
    Setting('global', b'Sidechn\nInput', (b'Per Blk', b'Force In')),
)
MODULE = 'src/m4/gate_sidechain.s'
GUARDS = {
    um.STOMP.send: (0x28e20368, 0x2845e98c, 0x28e24c00, 0x28e24bb0, 0x28df35fc, 0x100034bd, 0x100034d1),
    um.XL.send: (0x28e26794, 0x28461144, 0x28e2ae80, 0x28e2aef8, 0x28df9720, 0x10003575, 0x10003589),
}


def guard_inc(profile):
    _, store, *_ = GUARDS[profile.send]
    return f'.equ TRIM_RECORD, {store + 3 * 0x2c:#x}\n'


def guard_hooks(p, profile, m, prefix):
    init, store, lock, unlock, get, lock_rom, unlock_rom = GUARDS[profile.send]
    p.expect(init, um.IO_INIT_STOCK, 'I/O init prologue')
    p.expect(init + 4, bytes.fromhex('8346 8bb0 3548 dff8 dc80'), 'I/O init lock argument')
    p.expect(init + 0xe0, struct.pack('<II', store + 0x4fc, store), 'I/O init lock and store')
    p.expect(init + 0xa6, bytes.fromhex('2269 a4f1 0803 2946 4846'), 'I/O init parameter read arguments')
    p.expect(init + 0xb4, bytes.fromhex('0028 e8db'), 'I/O init parameter read result')
    p.expect(init + 0xc0, bytes.fromhex('0190 0748'), 'I/O init unlock argument')
    p.expect(init + 0xc4, pm.bl(init + 0xc4, unlock), 'I/O init unlock')
    p.expect(lock, bytes.fromhex('5ff8 00f0') + struct.pack('<I', lock_rom), 'I/O mutex lock thunk')
    p.expect(unlock, bytes.fromhex('5ff8 00f0') + struct.pack('<I', unlock_rom), 'I/O mutex unlock thunk')
    p.expect(profile.get + 0xe, pm.bl(profile.get + 0xe, lock), 'settings getter lock')
    p.expect(profile.get + 0x30, pm.bl(profile.get + 0x30, unlock), 'settings getter unlock')
    p.chain_bl(init + 0x0e, lock, after=m[prefix + '_save'])
    p.chain_bl(init + 0xb0, get, after=m[prefix + '_read'])


def apply(p):
    profile = um.XL if getattr(p, 'layout', pm.STOMP_MENU).base == pm.XL_MENU.base else um.STOMP
    usb = 'usb_monitor' in p.values
    inc = um.monitor_inc(profile) + ('' if usb else guard_inc(profile))
    m = p.module(MODULE, inc={'gate_global.inc': inc})
    if not usb:
        guard_hooks(p, profile, m, 'gate_io')
        p.chain_entry(profile.send, um.SEND_FN_STOCK, after=m['gate_dest_after'])
    p.chain_entry(profile.changed, um.CHANGED_STOCK, after=m['gate_changed'])
    p.chain_entry(profile.page, um.PAGE_STOCK, after=m['gate_page'])
