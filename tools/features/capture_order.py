"""A save's capture of the snapshot takes what it needs before it starts, and waits for none of it while it holds another
(src/m4/capture_order.s). In every HX Stomp build, no setting: it changes no sound and no screen.

Stock's capture holds the footswitch manager's lock and takes D, the DSP model's lock, in it; a change of snapshot takes D and then
the manager's lock, so a save and a change in two tasks can leave the unit not answering. Found in the code and in the emulator;
an HX Stomp that saves while a change arrives by MIDI stops answering without this. The HX Stomp XL's calls were not looked for: left as it is. docs/research/features/capture-order.md."""
import patch_menu as pm

MODULE = 'src/m4/capture_order.s'
XL_PORTED = True                    # an HX Stomp XL build goes on without it: apply leaves that unit as it is
CAPTURE = 0x28de3924
CALLS = (0x28e1bdea, 0x28e1be0c, 0x28dcbc90)       # the editor's save commands (two paths), and the unit's own save


def apply(p):
    if getattr(p, 'layout', pm.STOMP_MENU).base == pm.XL_MENU.base:
        return
    m = p.module(MODULE)
    for site in CALLS:
        p.own_call(site, CAPTURE, "the save's capture of the snapshot", m['capture_locked'])
