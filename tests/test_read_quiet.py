"""A read of the edit buffer (HX Edit's 0x16, any editor's) or a save while snapshots 4 and up play flips to bank A and back through
stock select. Stock select raises the manager's select-under-way byte (+0x9a8) and the request its last call posts, {2, 0x0d, index},
lowers it (docs/research/m4/snapshots.md, Snapshot Edits: set at 0x28de2fe0, cleared at 0x28de21ca). While it is up, the manager's
handler writes no block's on/off into the snapshot's record. A flip that left it up lost every on/off change made after the read or
the save, until the next snapshot chosen."""
import pytest

from test_more_snapshots import CUR, GET_EDIT_BUFFER, MGR, PREV, RECS, REC, RESELECT, Manager

SELECTING = 0x9a8
CC_SEND = 135                       # Global Settings > Snapshot CC Send


class Unit(Manager):
    """The module's stand-in unit with the two things of stock's that this is about: select raises the byte, and the request its
    last call posts lowers it once it is delivered, after whatever was queued before it."""

    def _select(self, m):
        ran = not self.read_busy()
        super()._select(m)
        if ran and self.waiting is None:
            m.u8(MGR + SELECTING, 1)

    def deliver(self):
        """The queue's requests reach their handler: what snaps_cc69_out posted on its own, then what it passes on of each select's."""
        posted = list(self.cc69_out)
        posted += self.cc69_sent()
        self.cc69_out.clear()
        if posted:
            self.m.u8(MGR + SELECTING, 0)
        return posted

    def block(self, cell):
        return self.rec(self.cur())[cell]

    def turn(self, cell, state):
        """Stock's handler of a block turned on or off, on Snapshot Edits Recall (0x28de23fa): into the current snapshot's record, unless
        a select is under way."""
        if not self.m.read(MGR + SELECTING, 1)[0]:
            self.m.u8(MGR + RECS + REC * self.cur() + cell, state)


def read(u, how):
    u.save() if how == 'save' else u.m.call(GET_EDIT_BUFFER)


@pytest.mark.parametrize('how', ['save', 'HX Edit read'])
@pytest.mark.parametrize('cc_send', [0, 1])
@pytest.mark.parametrize('reselect', [0, 1])
def test_a_block_turned_after_a_read_in_bank_b_stays_in_its_snapshot(m4emu, how, cc_send, reselect):
    u = Unit(m4emu)
    u.settings.update({RESELECT: reselect, CC_SEND: cc_send})
    u.press(0)                          # the lit one again: bank B
    u.press(1)                          # and its second, snapshot 5
    u.deliver()
    was = u.m.read(MGR + CUR, 1)[0], u.m.read(MGR + PREV, 1)[0]
    read(u, how)
    u.deliver()
    assert u.m.read(MGR + SELECTING, 1)[0] == 0
    assert (u.m.read(MGR + CUR, 1)[0], u.m.read(MGR + PREV, 1)[0]) == was
    state = u.block(5) ^ 1
    u.turn(5, state)
    u.press(2)
    u.deliver()
    u.press(1)
    u.deliver()
    assert u.block(5) == state


@pytest.mark.parametrize('how', ['save', 'HX Edit read'])
def test_a_read_in_bank_b_sends_no_cc_69_out(m4emu, how):
    """With Snapshot CC Send on, nothing may go out for a read or a save; with it off the request is posted and sends nothing."""
    u = Unit(m4emu)
    u.settings[CC_SEND] = 1
    u.press(0)
    u.deliver()
    read(u, how)
    assert u.deliver() == []
    u.press(2)
    assert u.deliver() == [5]
