# SPDX-License-Identifier: MIT
"""The RDP's timing, as one table (M4a). Everything here is a count of RCP cycles
(62.5 MHz on the NTSC row) that feeds the DPC counters; none of it delays a pixel in M4a.

M4a's model of time (decisions.md, "Chip-level choices made in M4a"): the RDP performs a
transfer's commands in the RCP cycle of the register write that starts or extends the
transfer (DPC_END, or DPC_STATUS clearing FREEZE). Their RDRAM writes land at once; the
table's cycles are added to DPC_BUFBUSY (the command FIFO's busy counter), DPC_PIPEBUSY
and DPC_TMEM. Decision 4's pipeline model, where these cycles become pixel lags, is M4b's;
the costs themselves are measured nowhere we hold, so each row is HYPOTHESIS until M6
(nemu64-test ``rdp``/``timing``, a console) except where a row says DOC.

Sources: n64brew "Reality Display Processor/Commands" and "/Pipeline" (pinned revisions,
CC BY-SA 4.0, facts only, tier 3).
"""

from __future__ import annotations

#: cycles a command costs before its primitive's own work (rows below)
COMMAND = 1  # DOC: no-ops and attribute setters "execute in just 1 pipeline cycle"
SYNC_LOAD = 25  # DOC: "exactly 25 GCLK cycles" (method not given)
SYNC_PIPE = 50  # DOC: "exactly 50 GCLK cycles"
SYNC_TILE = 33  # DOC: "exactly 33 GCLK cycles"
SYNC_FULL = 1  # HYPOTHESIS: it waits for outstanding work, of which M4a has none left

#: FILL: one 64-bit word of the colour image a cycle (DOC: "Pixels are written out 64-bits
#: ... at a time"); one cycle a line for each line above the scissor (DOC: Set Scissor)
FILL_WORD = 1
LINE_ABOVE_SCISSOR = 1
#: COPY: one 64-bit step of texels a cycle (DOC: "Texels are sampled 64-bits at a time")
COPY_STEP = 1
#: loads: one 64-bit TMEM word a cycle (HYPOTHESIS), one TLUT entry a cycle (HYPOTHESIS)
LOAD_WORD = 1
TLUT_ENTRY = 1
#: primitives M4a reads but does not draw (triangles; rectangles in 1- or 2-cycle mode):
#: their command cycles only (HYPOTHESIS, replaced by M4b)
UNDRAWN = 0

#: the sync stalls as data, by opcode
SYNC_STALL = {0x26: SYNC_LOAD, 0x27: SYNC_PIPE, 0x28: SYNC_TILE, 0x29: SYNC_FULL}


def rcp_cycles(half_pclocks: int) -> int:
    """Board time (the VR4300's half-PClocks, 187.5 MHz) in RCP cycles (62.5 MHz): 3 to 1
    (DOC: the clocks; the same ratio as the RSP's step in sp.py)."""
    return half_pclocks // 3


__all__ = ["SYNC_STALL", "rcp_cycles"]
