# SPDX-License-Identifier: MIT
"""The RDP's interface (DPC, 0x04100000; the RSP's COP0 c8-c15): the command DMA from
RDRAM or from DMEM over the XBUS, its double-buffered pending transfer, DPC_STATUS, the
four counters, and the DP interrupt raised through the MI by SYNC_FULL (M4a).

Sources: n64brew "Reality Display Processor/Interface" (pinned revision, CC BY-SA 4.0,
facts only, tier 3), DOC below; nemu64-test ``src/tests/rdp/mod.rs`` and
``src/rdp/rdp.rs`` (thelemmy/nemu64-test 9a8b9f7, MIT, tier 3: a test ROM its author runs
on consoles; its expectations are restated in tests/test_m4a.py), TEST ROM below.

Registers (DOC; mirrored every 0x20 bytes over 0x04100000-0x041FFFFF):

- DPC_START (0x00), DPC_END (0x04): 24-bit addresses, the low 3 bits ignored (DOC; TEST
  ROM: a write reads back as ``value & 0xFFFFF8``). A START write latches the address and
  sets START_PENDING; while START_PENDING is set, further START writes are ignored (TEST
  ROM: nemu64-test "RSP STATUS: start-valid"; DOC says they update the pending value: the
  test ROM, run on consoles, is taken). An END write (DOC): with START_PENDING clear, an
  incremental transfer (the running or finished transfer continues to the new END); with
  START_PENDING set and no transfer running, the new transfer starts (CURRENT = START,
  START_PENDING clears; TEST ROM: so even while frozen); with a transfer running,
  END_PENDING is set and the new transfer waits for the current one. START and END read
  the last value accepted (the pending ones when pending, DOC).
- DPC_CURRENT (0x08, read-only): after the last word fetched (DOC). A transfer fetches
  while CURRENT < END: an END at or below CURRENT fetches nothing, never wrapping round
  the 24-bit space (TEST ROM: nemu64-test "Run from DMEM (overflowing dmem)": "the RDP is
  doing an internal START < END check"; DMEM addresses wrap at 4 KB while CURRENT and END
  keep their value).
- DPC_STATUS (0x0C), read: XBUS 0, FREEZE 1, FLUSH 2, GCLK 3, TMEM_BUSY 4, PIPE_BUSY 5,
  CMD_BUSY 6, CBUF_READY 7, DMA_BUSY 8, END_PENDING 9, START_PENDING 10 (DOC). Write: clear
  / set pairs for XBUS (0/1), FREEZE (2/3), FLUSH (4/5); bits 6-9 clear the TMEM, PIPE_BUSY,
  BUFBUSY counters and the CLOCK (DOC). A pair with both bits set changes nothing
  (HYPOTHESIS, as the MI's and the SP's pairs; nemu64-test lists it as untested).
- DPC_CLOCK (0x10): 24 bits at the RCP clock from power on, only CLR_CLOCK resets it,
  FREEZE does not stop it (DOC); writes do nothing (TEST ROM: "RDP Clock should be
  write-only", rsp_timing/mod.rs). It counts whether the RDP works or not, read the same by
  the CPU and the RSP (TEST ROM: rsp_timing "Clock CPU vs RDP", 4/3 of Count with the RDP
  frozen and given no commands, and "RSP Timing: SLL", the RSP's two MFC0s of c12 ten
  cycles apart around ten instructions, the RDP idle; OBSERVED: ares v148 gives Ocarina of
  Time's boot microcode a free-running c12, 2,982 reads, RDP idle and busy alike). The
  hypothesis that it counts only while the RDP works (docs/status.md, 2026-12-13 second
  sitting) is overruled; Ocarina of Time's crash was the 6105 boot check (decisions.md).
- DPC_BUFBUSY (0x14, n64brew's CMD_BUSY counter), DPC_PIPEBUSY (0x18), DPC_TMEM (0x1C):
  24-bit counters (DOC) of the cycles the command FIFO is busy, PIPE_BUSY is set, TMEM is
  loading; here fed by timing.py's table (HYPOTHESIS).

M4a's chip-level choices (decisions.md; each provisional):

- **Time**: a transfer's commands run in the RCP cycle of the write that starts or extends
  it (or of the FREEZE clear that releases it): fetch, decode and every RDRAM write at once.
  So CMD_BUSY, TMEM_BUSY and DMA_BUSY read 0 except that DMA_BUSY reads 1 for a transfer
  held by FREEZE; CBUF_READY always reads 1; GCLK reads PIPE_BUSY while not frozen
  (HYPOTHESIS for all four; TEST ROM: nemu64-test "Flags during a run" sees 0xA8 =
  CBUF_READY | PIPE_BUSY | GCLK between commands and 0x80 after SYNC_FULL).
- **PIPE_BUSY** is set when a transfer starts or is extended, even with no words (TEST ROM:
  0xA8 after START = END), and cleared by SYNC_FULL (DOC), which also raises the DP
  interrupt (DOC). Power-on: status 0x80 (CBUF_READY only), registers 0 (HYPOTHESIS).
- **FLUSH** drops the transfer in progress, the pending one and a partly fetched command;
  while it is set nothing is fetched (DOC: "all DMA transfers are instantly terminated";
  what CURRENT then reads is HYPOTHESIS: unchanged).
- **The SYNC_FULL hazards** (another command or transfer while one is in progress may hang
  the RDP, DOC) are not modelled.

M4c (decisions.md, "Chip-level choices made in M4c"): the work still happens in the
register write, but it now has a duration (timing.py's cycles, HYPOTHESIS): ``busy_until``
is the RCP cycle it ends (a transfer started while earlier work runs starts after it);
SYNC_FULL's effects come at the cycle its work ends (``syncs``, brought to time by
``update`` from the Board's run loop and before every register access); CMD_BUSY reads 1
until ``busy_until``.
"""

from __future__ import annotations

from ..mi import DP as MI_DP
from . import timing
from .core import RDPCore

XBUS, FREEZE, FLUSH, GCLK = 1 << 0, 1 << 1, 1 << 2, 1 << 3
TMEM_BUSY, PIPE_BUSY, CMD_BUSY, CBUF_READY = 1 << 4, 1 << 5, 1 << 6, 1 << 7
DMA_BUSY, END_PENDING, START_PENDING = 1 << 8, 1 << 9, 1 << 10

ADDRESS_MASK = 0xFFFFF8
COUNTER_MASK = 0xFFFFFF


class DPC:
    """The DPC registers and the command DMA, feeding an ``RDPCore``. ``rdram`` answers
    the core's RDRAM port and the DMA's RDRAM fetches; ``dmem`` is the RSP's DMEM (the
    XBUS); ``now`` gives board time (half-PClocks) for register accesses with no time."""

    def __init__(self, rdram, mi, dmem: bytearray, now) -> None:
        self.rdram = rdram
        self.mi = mi
        self.dmem = dmem
        self.now = now
        self.core = RDPCore(
            self._rdram_read, rdram.write, self._sync_full, rdram.read_hidden, rdram.write_hidden
        )
        self.start = 0
        self.end = 0  # what END reads: the last value accepted
        self.current = 0
        self.active_end = 0  # the running (or last) transfer's end
        self.pending_end = 0
        self.flags = 0  # XBUS, FREEZE, FLUSH
        self.start_pending = False
        self.end_pending = False
        self.pipe_busy = False
        # counters, in RCP cycles
        self.clock_base = 0
        self.cmd_count = 0
        self.tmem_count = 0
        self.pipe_count = 0
        self.pipe_since = 0  # RCP cycle when PIPE_BUSY last rose
        self.pipe_work = 0  # the table's cycles since then
        self.cycles_seen = 0  # core.cycles already counted
        self.tmem_seen = 0
        self._at = 0  # the RCP cycle of the register access being served
        # the RDP's time (M4c): the RCP cycle its work so far ends, the SYNC_FULLs still to
        # complete (their RCP cycles), and the board's event hooks (machine.Board.timed)
        self.busy_until = 0
        self._run_base = 0  # RCP cycle the work of the current _run starts from
        self._run_mark = 0  # core.now at that start
        self.syncs: list[int] = []
        self.next_event = 1 << 62  # board time (half-PClocks) of the next SYNC_FULL
        self.wake = lambda when: None

    # -- the core's pins ---------------------------------------------------------------------

    def _rdram_read(self, addr: int, size: int) -> int:
        return self.rdram.read(addr, size)

    def _sync_full(self) -> None:
        """SYNC_FULL reached by the command processor. Its effects (PIPE_BUSY falls, the DP
        interrupt rises in the MI: DOC) come when the RDP's work up to it is done: the
        RCP cycle the run started from plus the core's cycles since (M4c; the cycles are
        timing.py's table, HYPOTHESIS). The pixels themselves have already landed (M4a's
        choice, kept)."""
        self._account()
        due = self._run_base + (self.core.now - self._run_mark)
        self.syncs.append(due)
        when = 3 * due  # RCP cycles to board time (timing.rcp_cycles)
        if when < self.next_event:
            self.next_event = when
            self.wake(when)

    def update(self, now: int) -> None:
        """Brings the RDP's time to board time ``now``: completes every SYNC_FULL due."""
        at = timing.rcp_cycles(now)
        while self.syncs and self.syncs[0] <= at:
            due = self.syncs.pop(0)
            if self.pipe_busy and not self.syncs:
                self.pipe_count += self.pipe_work + max(0, due - self.pipe_since)
                self.pipe_busy = False
            self.mi.raise_(MI_DP)
        self.next_event = 3 * self.syncs[0] if self.syncs else 1 << 62

    def _account(self) -> None:
        """Move the core's new table cycles into the counters."""
        core = self.core
        new = core.cycles - self.cycles_seen
        self.cycles_seen = core.cycles
        self.cmd_count += new
        if self.pipe_busy:
            self.pipe_work += new
        self.tmem_count += core.tmem_cycles - self.tmem_seen
        self.tmem_seen = core.tmem_cycles

    # -- the command DMA ---------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self.current < self.active_end

    def _fetch(self, address: int) -> int:
        if self.flags & XBUS:  # DMEM over the XBUS, wrapping at 4 KB (TEST ROM)
            offset = address & 0xFF8
            return int.from_bytes(self.dmem[offset : offset + 8], "big")
        return self.rdram.read(address & ADDRESS_MASK, 8)

    def _pipe_on(self) -> None:
        if not self.pipe_busy:
            self.pipe_busy = True
            self.pipe_since = self._at
            self.pipe_work = 0

    def _run(self) -> None:
        """Fetch and execute until the transfer (and a pending one) is done, unless frozen
        or flushed (module notes: all in this RCP cycle)."""
        core = self.core
        self._run_base = max(self._at, self.busy_until)  # the RDP is busy until then
        self._run_mark = core.now
        while not self.flags & (FREEZE | FLUSH):
            while self.current < self.active_end and not core.hung:
                word = self._fetch(self.current)
                self.current += 8
                core.push(word)
            if core.hung:
                break
            core.drain()
            if self.end_pending:  # the pending transfer starts when the current ends (DOC)
                self.end_pending = self.start_pending = False
                self.current = self.start
                self.active_end = self.pending_end
                self._pipe_on()
                continue
            break
        self._account()
        self.busy_until = self._run_base + (core.now - self._run_mark)

    def _flush(self) -> None:
        self.active_end = self.current
        self.start_pending = self.end_pending = False
        self.core.words = []

    # -- registers -------------------------------------------------------------------------

    def read(self, offset: int, now: int | None = None) -> int:
        board_now = self.now() if now is None else now
        self._at = timing.rcp_cycles(board_now)
        if self.syncs:
            self.update(board_now)
        number = (offset >> 2) & 7
        if number == 0:
            return self.start
        if number == 1:
            return self.end
        if number == 2:
            return self.current
        if number == 3:
            return self.status
        if number == 4:
            return (self._at - self.clock_base) & COUNTER_MASK
        if number == 5:
            return self.cmd_count & COUNTER_MASK
        if number == 6:
            count = self.pipe_count
            if self.pipe_busy:
                count += self.pipe_work + max(0, self._at - self.pipe_since)
            return count & COUNTER_MASK
        return self.tmem_count & COUNTER_MASK

    @property
    def status(self) -> int:
        value = self.flags | CBUF_READY
        if self.pipe_busy:
            value |= PIPE_BUSY
            if not self.flags & FREEZE:
                value |= GCLK
        if self.core.hung or self._at < self.busy_until:
            # M4c: busy while its work is not done (HYPOTHESIS: CMD_BUSY as the RDP's own
            # busy signal, its time timing.py's table); a crashed RDP looks busy for ever
            value |= CMD_BUSY
        if self.running:
            value |= DMA_BUSY
        if self.end_pending:
            value |= END_PENDING
        if self.start_pending:
            value |= START_PENDING
        return value

    def write(self, offset: int, value: int, now: int | None = None) -> None:
        board_now = self.now() if now is None else now
        self._at = timing.rcp_cycles(board_now)
        if self.syncs:
            self.update(board_now)
        number = (offset >> 2) & 7
        value &= 0xFFFFFFFF
        if number == 0:
            if not self.start_pending:  # TEST ROM: ignored while START_PENDING
                self.start = value & ADDRESS_MASK
                self.start_pending = True
        elif number == 1:
            self._write_end(value & ADDRESS_MASK)
        elif number == 3:
            self._write_status(value)
        # CURRENT and the counters are read-only (DOC; TEST ROM for CLOCK)

    def _write_end(self, end: int) -> None:
        self.end = end
        if not self.start_pending:  # an incremental transfer (DOC)
            self.active_end = end
        elif self.running:  # pending behind the running transfer (DOC)
            self.end_pending = True
            self.pending_end = end
            return
        else:  # a new transfer starts (DOC; TEST ROM: also while frozen)
            self.start_pending = False
            self.current = self.start
            self.active_end = end
        if self.flags & FLUSH:
            self._flush()
            return
        self._pipe_on()
        self._run()

    def _write_status(self, value: int) -> None:
        flags = self.flags
        for clear, set_, bit in ((0, 1, XBUS), (2, 3, FREEZE), (4, 5, FLUSH)):
            c, s = (value >> clear) & 1, (value >> set_) & 1
            if s and not c:
                flags |= bit
            elif c and not s:
                flags &= ~bit
        released = self.flags & FREEZE and not flags & FREEZE
        self.flags = flags
        self._account()
        if value & (1 << 6):
            self.tmem_count = 0
        if value & (1 << 7):
            self.pipe_count = 0
            self.pipe_work = 0
            self.pipe_since = self._at
        if value & (1 << 8):
            self.cmd_count = 0
        if value & (1 << 9):
            self.clock_base = self._at
        if flags & FLUSH:
            self._flush()
        elif released:
            self._run()


__all__ = ["DPC"]
