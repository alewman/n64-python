# SPDX-License-Identifier: MIT
"""The SP interface, the board's side of the RSP (M2a): DMEM and IMEM, the SP registers (to
the CPU at 0x04040000 and 0x04080000, to the RSP as COP0 c0-c7, with the DPC registers as
c8-c15), SP DMA, HALT/BROKE/single-step, the SP interrupt through the MI, and the RSP core
(rsp-python, pinned in pyproject.toml) stepped in the board's timeline.

Sources: n64brew "Reality Signal Processor/Interface" rev 5376 and "Memory map" (pinned
revisions, CC BY-SA 4.0, facts only, tier 3: DOC); nemu64-test ``src/tests/rsp`` (MIT,
9a8b9f7; programs run on consoles: TEST ROM, facts only) where it decides a rule; krom's
RSPTest ``DMAAlignment-SP`` (Unlicense; its expected values in the source and its picture:
TEST ROM, capture unverified, docs/validation.md).

- DMEM 0x04000000 and IMEM 0x04001000, 4 KiB each, mirrored over 0x04000000-0x0403FFFF
  (DOC). CPU accesses are 32-bit (the RCP rule, bus.py).
- SP_STATUS: written as set/clear pairs; both bits of a pair, or neither, leave the flag
  (DOC; TEST ROM: nemu64-test registers.rs, for the interrupt, INTBREAK, the signals and
  HALT). CLR_BROKE clears BROKE; SET_INTR and CLR_INTR raise and lower the MI's SP line.
- BREAK sets HALTED and BROKE, and raises the SP interrupt if INTBREAK is set (DOC). The RSP
  can halt itself by writing SET_HALT through c4, which leaves BROKE clear (TEST ROM:
  registers.rs, its lessons).
- SP_SEMAPHORE: a read returns the bit and sets it; any write clears it, whatever the value
  (TEST ROM: registers.rs ``SemaphoreRegisterCPUOnly``, writes of 0, 1 and 0xFFFFFFFF all
  read back 0 then 1; the wiki's "behaves normally on writes" read as DOC is overruled on
  this observable). The CPU and the RSP share it (TEST ROM: the same file).
- SP_PC (0x04080000) is the core's PC: written, the core takes bits 11-2 and discards its
  pending branch (DOC); read, the next instruction's address (DOC: garbage while running;
  here the core's PC, HYPOTHESIS). IBIST (0x04080004) reads 0 (HYPOTHESIS: M2b).
- **Single step** (SSTEP): the RSP halts itself after each instruction (DOC). The two bugs
  the wiki reports (branches sometimes wrong; MFC0 writing (PC+4)/4, MTC0 lost) are not
  modelled (HYPOTHESIS: no program we hold depends on them; a probe that single-steps an
  MFC0 would settle the second).
- **SP DMA** (DOC unless marked): RDLEN RDRAM to SP memory, WRLEN SP memory to RDRAM;
  8-byte units (the low 3 bits of addresses and lengths are not stored); ``COUNT + 1`` rows
  of ``LENGTH + 1`` bytes rounded up to 8, ``SKIP`` bytes between rows on the RDRAM side
  only; the SP side wraps within its 4 KiB bank (never crosses to the other bank); RDRAM
  addresses are 24 bits. SPADDR and RAMADDR are double-buffered: a written value waits
  until a length register starts a transfer, and reads give the current (or last) transfer's
  addresses (DOC; TEST ROM: krom DMAAlignment-SP-FROM, "If only RDRAM/SPMEM is written to,
  the values aren't visible when read", and its double write, which reuses the latched
  addresses). After a transfer the addresses read one past the last byte moved, with no
  SKIP after the last row (TEST ROM: DMAAlignment-SP-FROM, RAMADDR 0x20438 after three
  rows of 8 with SKIP 16 from 0x20400), and both length registers read the same value,
  ``0xFF8`` with COUNT 0 and SKIP kept (DOC; TEST ROM: nemu64-test
  ``SPRegisterReadAccessOnRSP`` reads 0xFF8 from both after a read transfer).
  **Timing**: a transfer is done at once, so DMA_BUSY, DMA_FULL and the queue of a second
  transfer are never seen (HYPOTHESIS for the timing, M6: "about 3.7 bytes per PClock" is
  DOC and not modelled yet). DMA past the installed RDRAM reads zeros and drops writes
  (rdram.py; DOC: nemu64-test's README on its IPL3).
- **The RSP in the timeline** (the order of record): the RSP runs at the RCP's clock,
  62.5 MHz (DOC), each instruction at the cycle rsp-python's pipeline gives it (since
  2026-12-13, its rung 6's first part: latencies, the branch bubble, the store-after-load
  stall, dual issue: DOC, its decisions P28-P33; until then one instruction a cycle,
  HYPOTHESIS, which Ocarina of Time's boot check overruled: decisions.md "The 6105 boot
  check and the PI's DMA time"). Board time is the VR4300's half-PClocks; one RCP cycle is 3
  of them (DOC: PClock 93.75 MHz = 1.5 x 62.5 MHz). ``sync(now)`` runs every RSP instruction
  that issues by ``now``; the machine calls it after every CPU instruction, and the bus before
  every CPU access to RCP space (SP memory and registers, MI, DP...), so the CPU sees the
  RSP's effects in time order. A CPU access to RDRAM is not a sync point: the RSP's DMA
  into RDRAM is seen at most one CPU instruction late (HYPOTHESIS that nothing depends on
  that; the -fast tiers' sync points come from this list: domains-and-speed.md).
- **CPU/RSP collisions in DMEM and IMEM** (M2b; the rule lives in ``BoardRSP`` and
  ``SPInterface.sync`` and nowhere else). DOC (Interface rev 5376, "DMEM and IMEM"): the
  memory is single-ported with no arbiter; when both processors access it at the same time
  "typically ... VR4300 wins the race, so the RSP write is lost, or the RSP read returns the
  same data read by the VR4300 (even if the address was different)". Here (HYPOTHESIS for
  every timing and width detail, chosen as the simplest reading): a CPU access to SP memory
  while the RSP runs happens at the CPU's time; the RSP instruction whose RCP cycle holds
  that time (the next one the board steps, since ``sync`` has run every one completed by
  then) collides if it uses the same bank: in DMEM, each of its byte writes is lost and each
  of its byte reads returns the CPU's word's byte in the same lane (``address & 3``); in
  IMEM, its fetch returns the CPU's word. The CPU's access proceeds as if alone. Only the
  CPU's last access in that cycle counts. Not modelled: the access's real cycle within the
  RSP's pipeline (rung 6), the CPU's bus timing (M6), a CPU access during an SP DMA moving
  the DMA's address (transfers are instantaneous here), the RDP's XBUS reads (M4). What
  would settle it: a console program that races a CPU store against an RSP loop of loads
  and stores at known cycles (nemu64-test ``sp_memory`` does not, as far as its sources
  show; no hardware here).
"""

from __future__ import annotations

from rsp_python import RSP

from .mi import SP as MI_SP

DMEM, IMEM = 0, 1

STATUS_HALTED, STATUS_BROKE, STATUS_DMA_BUSY, STATUS_DMA_FULL = 1, 2, 4, 8
STATUS_IO_BUSY, STATUS_SSTEP, STATUS_INTBREAK = 16, 32, 64

#: Half-PClocks per RCP cycle (DOC), the unit of the RSP's pipeline cycles (rsp-python
#: ``RSP.cycle``, ``next_issue``).
RSP_CYCLE = 3


class BoardRSP(RSP):
    """The RSP core with its instruction fetch and DMEM accesses taken by the board, for
    the collision rule (module notes). ``collision`` is ``None``, or the colliding CPU
    access ``(time, bank, offset, word)`` while the board steps the instruction it meets."""

    def __init__(self, dmem, imem, cop0_read, cop0_write, on_break) -> None:
        super().__init__(dmem, imem, cop0_read, cop0_write, on_break)
        self.collision = None

    def _fetch(self, pc: int) -> int:
        c = self.collision
        if c is not None and c[1] == IMEM:
            return c[3]  # the RSP's read returns the CPU's data (DOC)
        imem = self.imem
        return (imem[pc] << 24) | (imem[pc + 1] << 16) | (imem[pc + 2] << 8) | imem[pc + 3]

    def _dmem_read8(self, address: int) -> int:
        c = self.collision
        if c is not None and c[1] == DMEM:
            return (c[3] >> (24 - 8 * (address & 3))) & 0xFF  # the CPU's data (DOC)
        return self.dmem[address & 0xFFF]

    def _dmem_read16(self, address: int) -> int:
        return (self._dmem_read8(address) << 8) | self._dmem_read8(address + 1)

    def _dmem_read32(self, address: int) -> int:
        return (self._dmem_read16(address) << 16) | self._dmem_read16(address + 2)

    def _dmem_write8(self, address: int, value: int) -> None:
        c = self.collision
        if c is not None and c[1] == DMEM:
            return  # the RSP's write is lost (DOC)
        self.dmem[address & 0xFFF] = value & 0xFF

    def _dmem_write16(self, address: int, value: int) -> None:
        self._dmem_write8(address, value >> 8)
        self._dmem_write8(address + 1, value)

    def _dmem_write32(self, address: int, value: int) -> None:
        self._dmem_write16(address, value >> 16)
        self._dmem_write16(address + 2, value)


class SPInterface:
    def __init__(self, rdram, mi, now=lambda: 0) -> None:
        self.rdram = rdram
        self.mi = mi
        self.now = now
        self.dmem = bytearray(0x1000)
        self.imem = bytearray(0x1000)
        self.mem = (self.dmem, self.imem)
        self.status = STATUS_HALTED  # HYPOTHESIS: MAME 0.285 reads 1 at IPL3's entry
        # DMA: the latched (written) addresses, and the current/last transfer's registers
        self.next_spaddr = 0
        self.next_ramaddr = 0
        self.dma_spaddr = 0
        self.dma_ramaddr = 0
        self.dma_length = 0  # what RDLEN and WRLEN both read
        self.semaphore = 0
        self.dpc = None  # the RDP's DPC registers (c8-c15), wired by the board
        self.time = 0  # the RSP's time, in half-PClocks
        self.cpu_access = None  # the CPU's last SP memory access while the RSP ran (M2b)
        self.rsp = BoardRSP(self.dmem, self.imem, self.cop0_read, self.cop0_write, self.on_break)

    # -- the RSP in the timeline -------------------------------------------------------------

    def sync(self, now: int) -> None:
        """Run the RSP until ``now``: every instruction that completes by then."""
        if self.status & STATUS_HALTED:
            self.time = now
            return
        rsp = self.rsp
        t = self.time
        while True:
            # the next instruction's cycle (rsp-python rung 6: 0 more as a pair's second,
            # 1 more, or more after a stall), RSP_CYCLE half-PClocks each
            nxt = t + (rsp.next_issue() - rsp.cycle) * RSP_CYCLE
            if nxt > now:
                break
            c = self.cpu_access
            if c is not None:  # the collision rule (module notes): in this cycle or never
                self.cpu_access = None
                if nxt - RSP_CYCLE <= c[0] < nxt:
                    rsp.collision = c
            t = nxt
            self.time = t
            rsp.step()
            rsp.collision = None
            if self.status & STATUS_HALTED:
                break
            if self.status & STATUS_SSTEP:  # single step: halt after one instruction (DOC)
                self.status |= STATUS_HALTED
                break
        if self.status & STATUS_HALTED:
            self.time = now

    def _imem_written(self, now: int) -> None:
        """The CPU changed IMEM at ``now`` with the RSP running. The core makes the next
        instruction's plan again for the new words (rsp-python P34); where the old word was
        waiting on a stall and the new one is not, that plan lies at or before the write. No
        instruction issues before the write that made it: the RSP's cycle and time come up
        to the write's (the cycles were spent waiting), and it issues in the next one
        (HYPOTHESIS: a console may have latched the old word)."""
        rsp = self.rsp
        if self.status & STATUS_HALTED:
            return
        if self.time + (rsp.next_issue() - rsp.cycle) * RSP_CYCLE <= now:
            waited = (now - self.time) // RSP_CYCLE
            self.time += waited * RSP_CYCLE
            rsp.cycle += waited
            rsp._plan = None  # made from the cycle before

    def on_break(self) -> None:
        """BREAK (DOC): HALTED and BROKE, and the SP interrupt if INTBREAK is set."""
        self.status |= STATUS_HALTED | STATUS_BROKE
        if self.status & STATUS_INTBREAK:
            self.mi.raise_(MI_SP)

    # -- memory, from the CPU side ---------------------------------------------------------

    def read_word(self, paddr: int) -> int:
        now = self.now()
        self.sync(now)
        which = (paddr >> 12) & 1
        bank = self.mem[which]
        offset = paddr & 0xFFC
        value = int.from_bytes(bank[offset : offset + 4], "big")
        if not self.status & STATUS_HALTED:
            self.cpu_access = (now, which, offset, value)  # the collision rule
        return value

    def write_word(self, paddr: int, value: int) -> None:
        now = self.now()
        self.sync(now)
        which = (paddr >> 12) & 1
        bank = self.mem[which]
        offset = paddr & 0xFFC
        value &= 0xFFFFFFFF
        bank[offset : offset + 4] = value.to_bytes(4, "big")
        if which == IMEM:
            self._imem_written(now)
        if not self.status & STATUS_HALTED:
            self.cpu_access = (now, which, offset, value)  # the collision rule

    # -- registers from the CPU (0x04040000, mirror mask 0x7FFE0; SP_PC at 0x04080000) ----

    def read(self, paddr: int) -> int:
        now = self.now()
        self.sync(now)
        if paddr & 0x40000 == 0 and paddr & 0x80000:  # 0x04080000: SP_PC (and IBIST)
            return self.rsp.pc if (paddr & 0x1C) == 0 else 0
        return self.register(paddr >> 2 & 7)

    def write(self, paddr: int, value: int) -> None:
        now = self.now()
        self.sync(now)
        value &= 0xFFFFFFFF
        if paddr & 0x40000 == 0 and paddr & 0x80000:
            if (paddr & 0x1C) == 0:
                self.rsp.set_pc(value)
            return
        self.set_register(paddr >> 2 & 7, value, now)
        if paddr >> 2 & 7 == 2 and self.dma_spaddr & 0x1000:  # a DMA into IMEM
            self._imem_written(now)

    # -- the same registers as the RSP's COP0 ---------------------------------------------

    def cop0_read(self, number: int) -> int:
        """MFC0: c0-c7 the SP registers, c8-c15 the DPC registers (DOC). c16-c31 alias
        c0-c15 (HYPOTHESIS, rsp-python decisions.md P7: the RSP decodes 5 bits, the
        register file has 16; a program reading c16 on a console would settle it)."""
        number &= 15
        if number < 8:
            return self.register(number)
        return self.dpc.read((number - 8) << 2, self.time)

    def cop0_write(self, number: int, value: int) -> None:
        """MTC0: as ``cop0_read``. The DPC registers are the RDP's interface (M4a), written
        at the RSP's time."""
        number &= 15
        if number < 8:
            self.set_register(number, value, self.time)
        else:
            self.dpc.write((number - 8) << 2, value, self.time)

    # -- the register file, shared by both sides -------------------------------------------

    def register(self, number: int) -> int:
        if number == 0:
            return self.dma_spaddr
        if number == 1:
            return self.dma_ramaddr
        if number in (2, 3):
            return self.dma_length  # RDLEN and WRLEN read the same (DOC)
        if number == 4:
            return self.status
        if number in (5, 6):
            return 0  # DMA_FULL, DMA_BUSY: transfers complete at once (module notes)
        value = self.semaphore  # reading sets it (DOC)
        self.semaphore = 1
        return value

    def set_register(self, number: int, value: int, now: int) -> None:
        if number == 0:
            self.next_spaddr = value & 0x1FF8  # bit 12 selects IMEM (DOC)
        elif number == 1:
            self.next_ramaddr = value & 0xFFFFF8
        elif number == 2:
            self._dma(value, to_sp=True)
        elif number == 3:
            self._dma(value, to_sp=False)
        elif number == 4:
            self._write_status(value, now)
        elif number == 7:
            self.semaphore = 0  # any write releases it (TEST ROM: registers.rs)
        # DMA_FULL and DMA_BUSY are read-only (DOC)

    def _write_status(self, value: int, now: int) -> None:
        s = self.status
        was_halted = s & STATUS_HALTED
        pairs = (  # (clear bit, set bit, status bit)  DOC: SP_STATUS write layout
            (0, 1, STATUS_HALTED),
            (5, 6, STATUS_SSTEP),
            (7, 8, STATUS_INTBREAK),
        )
        for clear, set_, bit in pairs:
            c, t = (value >> clear) & 1, (value >> set_) & 1
            if t and not c:
                s |= bit
            elif c and not t:
                s &= ~bit
        if value & (1 << 2):
            s &= ~STATUS_BROKE
        for n in range(8):  # SIG0-7: clear in bit 9+2n, set in bit 10+2n
            c, t = (value >> (9 + 2 * n)) & 1, (value >> (10 + 2 * n)) & 1
            if t and not c:
                s |= 1 << (7 + n)
            elif c and not t:
                s &= ~(1 << (7 + n))
        self.status = s
        if was_halted and not s & STATUS_HALTED:
            self.time = now  # the RSP starts from the time of the write
        if (value >> 3) & 1 and not (value >> 4) & 1:
            self.mi.lower(MI_SP)
        elif (value >> 4) & 1 and not (value >> 3) & 1:
            self.mi.raise_(MI_SP)

    def _dma(self, value: int, *, to_sp: bool) -> None:
        """One transfer, at once (module notes): the latched addresses become the current
        ones, ``count`` rows of ``length`` bytes move, the registers read as after it."""
        self.dma_spaddr = self.next_spaddr
        self.dma_ramaddr = self.next_ramaddr
        length = (value & 0xFF8) + 8
        count = ((value >> 12) & 0xFF) + 1
        skip = (value >> 20) & 0xFF8
        bank = self.mem[(self.dma_spaddr >> 12) & 1]
        sp = self.dma_spaddr & 0xFF8
        ram = self.dma_ramaddr
        rdram = self.rdram
        for row in range(count):
            if row:
                ram = (ram + skip) & 0xFFFFF8  # SKIP between rows only (TEST ROM, notes)
            for _ in range(0, length, 8):
                if to_sp:
                    bank[sp : sp + 8] = rdram.read(ram, 8).to_bytes(8, "big")
                else:
                    rdram.write(ram, 8, int.from_bytes(bank[sp : sp + 8], "big"))
                sp = (sp + 8) & 0xFF8
                ram = (ram + 8) & 0xFFFFF8
        self.dma_spaddr = (self.dma_spaddr & 0x1000) | sp
        self.dma_ramaddr = ram
        self.dma_length = 0xFF8 | (value & 0xFF800000)  # COUNT 0, SKIP kept (DOC)


__all__ = ["RSP_CYCLE", "BoardRSP", "SPInterface"]
