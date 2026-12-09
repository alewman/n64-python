# SPDX-License-Identifier: MIT
"""The bus responder: the physical memory map as the VR4300's SysAD requests meet it (M1).

Sources: n64brew: Memory map (revision pinned in scripts/pinned_wiki.json), SysAD
Interface, MIPS Interface, RDRAM Interface (CC BY-SA 4.0, facts only, tier 3); the table
and the rules are docs/memory-map.md's.

The core (vr4300-python ``bus.SysAD``) issues single reads and writes of 1-4 bytes within
a word, and blocks of 2, 4 or 8 words; the value of a single transfer is its bytes,
big-endian. This module answers each by region:

- **RDRAM** (0x00000000-0x03EFFFFF): every size; through the MI's mode: repeat mode
  turns the next write into a pattern of RepeatCount + 1 bytes (DOC), EBus mode reads and
  writes the 9th bits (DOC; layout HYPOTHESIS, below).
- **RDRAM registers** (0x03F00000-0x03FFFFFF): 32-bit (rdram.py).
- **RCP registers and SP memory**: the access size is ignored: a read returns the aligned
  32-bit word and the core takes its bytes from it; a write of 1 or 2 bytes writes the
  bus word to the aligned address whole (DOC: "SB of 0x12345678 to 0x04600011 writes
  0x56780000"); **a 64-bit read freezes the CPU** (the second word never comes); a
  64-bit write stores one word, the first (most significant) one here (C3, HYPOTHESIS:
  nemu64-test's memory tests decide).
  The bus word is the one the core says it drives (vr4300-python ``bus.drive``, from
  its 79e3c81 successor: the store's register shifted so its low byte sits in the last
  valid lane, the higher lanes carrying its next bytes; TEST ROM: nemu64-test
  ``cart_memory::write``), so the wiki's example is reproduced whole. The PI's direct
  writes take the same word (decisions.md, era3-28).
- **Unmapped RCP space** (0x040C0000-0x040FFFFF, 0x04900000-0x04FFFFFF), **cached
  accesses outside RDRAM** (a block read or write of 4 or 8 words: a cache line) and
  **reads at or above 0x80000000**: the RCP never answers and the CPU waits forever
  (DOC). The board raises ``Freeze``: the run is over, as on a console until a reset.
- **PI** (0x05000000-0x1FBFFFFF, 0x1FD00000-0x7FFFFFFF): direct I/O through pi.py.
- **PIF** (0x1FC00000-0x1FC007FF): the SI's direct accesses, 32-bit (pif.py, M5).
- **DPC** (0x04100000-0x041FFFFF): the RDP's interface (rdp/interface.py, M4a); the DPS
  span-buffer test registers (0x04200000) stay storage (regfiles.py).

Time: each request returns how many SClocks (= RCP cycles, 62.5 MHz) the CPU waits.
M6 fitted RDRAM reads (17 SClocks to the first word, 2 per further word, and the VI's
share while it scans out) to nemu64-test's timing rows, with vr4300-python's stall around
every uncached read and line fill (its decision 61): FITTED, constants below. Still
An RCP-space read takes 10 SClocks, FITTED to krom's TIMINGNTSC programs (M6, fifth
sitting). Still HYPOTHESIS: RCP register writes 4 SClocks (the wiki's unattributed "5-6
PClocks", U2), RDRAM writes 8 (U1), PI direct reads per pi.py, SI 4: no row of the pinned list measures
them. MAME (the rung-1 detector) counts one cycle an instruction.
"""

from __future__ import annotations

from . import rdram as rdram_mod
from . import vi as vi_mod
from .mi import MI
from .pi import PI
from .rdram import Rdram
from .pif import PIF, PIF_ROM_BASE, SI
from .regfiles import RegisterFile
from .sp import SPInterface
from .vi import VI

RCP_SCLOCKS = 4  # HYPOTHESIS (U2): RCP register writes, RDRAM-register and PIF accesses
#: A CPU read of RCP space (0x04000000-0x04FFFFFF: SP memory and registers, the DPC, MI,
#: VI, AI, PI, RI and SI registers): SClocks from the request to the word, inside
#: vr4300-python decision 61's stall (1 + 5 + the SClock wait + 1.5 x 10 + 1 PCycles).
#: FITTED (M6, 2026-12-09) to krom's CPUTest/CPU/TIMINGNTSC and CP1/TIMINGNTSC (TEST ROM,
#: tier 3: their check data are the author's console counts): each row counts iterations
#: of ``op; lw VI_V_CURRENT; sync; bne; addiu`` while the VI's half-line counter goes
#: from 0 to 0x200 (1,525,343 PCycles). The console's 56,091-56,095 for one-cycle ops
#: give 27.19 PCycles an iteration; 10 SClocks gives 27.0 (count 56,492-56,494: 0.7 %
#: high), 11 gives 28.5 (53,519: 4.6 % low), 4 (the wiki's unattributed "5-6 PClocks",
#: used until then) 18.0 (84,738). Every row of both programs is left 0.09-0.24 PCycles
#: an iteration faster than the console (MULT and the FPU's float-to-integer rows 0.52),
#: a residue a whole-SClock constant cannot give: HYPOTHESIS that it is the read waiting
#: now and then for the VI's scan-out fetches (the window is mostly active lines), which
#: a model of the VI's DMA would settle; status.md "M6, fifth sitting". Only VI_V_CURRENT
#: is measured; the other RCP registers and SP memory taking the same time is HYPOTHESIS.
RCP_READ_SCLOCKS = 10
#: RDRAM reads: SClocks from the request to the first word, and per further word of a
#: block. FITTED (M6, with vr4300-python decision 61's stall around every uncached read and
#: line fill) to nemu64-test 9a8b9f7 timing ``LoadFromUncachedVIDisabled`` (an uncached LW:
#: median 32, average 32.54 cycles) and ``LoadMissVIDisabled`` (a D-cache line fill: median
#: 41, average 42.5): 1 + 5 + the SClock wait + 1.5 x 17 + 1 = 32.5-33.5 and, with 3 more
#: words at 2, 41.5-42.5 PCycles. Tier 3 (its author's console runs).
RDRAM_READ_SCLOCKS = 17
RDRAM_WORD_SCLOCKS = 2
#: RDRAM writes (through the core's write buffer: they stall the CPU only when it is full or
#: a read must wait for it): HYPOTHESIS (U1); nemu64-test ``UncachedWriteBufferTest`` sees
#: only that four fit.
RDRAM_SCLOCKS = 8
#: The VI's share of RDRAM while it scans out (VI_CTRL's type not blank): a CPU line fill
#: waits 1 SClock more wherever it reads, a single read 2 more in the 1 MiB bank VI_ORIGIN
#: points into (none elsewhere). FITTED to nemu64-test timing ``LoadMissVIEnabled`` (both
#: banks: median 42, average 43.25 against 41 / 42.5 with the VI off) and
#: ``LoadFromUncachedVIEnabled`` (the VI's bank: median 36, average 36.3; another bank 32,
#: 32.5). A constant per access, not a model of the VI's fetches: the mechanism (bank or
#: row conflicts against the VI's DMA, its timing within a line) is HYPOTHESIS, and a
#: line fill paying in every bank while a single read pays only in the VI's is what the
#: rows say, unexplained (decisions.md, M6).
VI_BLOCK_SCLOCKS = 1
VI_BANK_SCLOCKS = 2


class Freeze(Exception):
    """The CPU waits forever on a request no one answers (DOC: Memory map)."""

    def __init__(self, reason: str, paddr: int) -> None:
        super().__init__(f"{reason} at {paddr:#010x}")
        self.reason = reason
        self.paddr = paddr


def _lanes(word: int, paddr: int, size: int) -> int:
    """The ``size`` bytes at ``paddr`` out of the aligned bus word (big-endian lanes)."""
    shift = 8 * (4 - (paddr & 3) - size)
    return (word >> shift) & ((1 << (8 * size)) - 1)


def _bus_word(value: int, paddr: int, size: int) -> int:
    """The bus word a single write of ``size`` bytes at ``paddr`` drives (other lanes 0)."""
    return (value << (8 * (4 - (paddr & 3) - size))) & 0xFFFFFFFF


class Bus:
    """The board's SysAD responder (vr4300_python.bus.SysAD). ``now`` is a callable giving
    the board time (the core's half-PClocks) for the devices' timed state."""

    def __init__(self, rdram: Rdram, mi: MI, pi: PI, sp: SPInterface, vi: VI, dpc, now,
                 ai=None, si=None) -> None:
        self.rdram = rdram
        self.mi = mi
        self.pi = pi
        self.sp = sp
        self.vi = vi
        self.now = now
        self.si = si if si is not None else SI(PIF(), rdram, mi)
        self.pif = self.si.pif
        self.ai = ai
        self.dpc = dpc  # the RDP's interface (rdp/interface.py, M4a)
        self.dps = RegisterFile("DPS", 4)
        self.log: list | None = None  # (kind, paddr, size, value) of non-RDRAM requests

    # -- RCP register space (0x04000000-0x04FFFFFF), word-granular -----------------------

    def _rcp_read(self, paddr: int) -> int:
        if paddr < 0x04040000:
            return self.sp.read_word(paddr)
        if paddr < 0x040C0000:
            return self.sp.read(paddr)
        if paddr < 0x04100000:
            raise Freeze("unmapped RCP space", paddr)
        if paddr < 0x04200000:
            return self.dpc.read(paddr & 0x1F)
        if paddr < 0x04300000:
            return self.dps.read(paddr & 0xF)
        if paddr < 0x04400000:
            return self.mi.read(paddr & 0xF)
        if paddr < 0x04500000:
            return self.vi.read(paddr & 0x3F, self.now())
        if paddr < 0x04600000:
            return self.ai.read(paddr & 0x1F, self.now())
        if paddr < 0x04700000:
            return self.pi.read(paddr & 0x3F, self.now())
        if paddr < 0x04800000:
            return self.rdram.ri.read(paddr & 0x1F)
        if paddr < 0x04900000:
            return self.si.read(paddr & 0x1F, self.now())
        raise Freeze("unmapped RCP space", paddr)

    def _rcp_write(self, paddr: int, word: int) -> None:
        if paddr < 0x04040000:
            self.sp.write_word(paddr, word)
        elif paddr < 0x040C0000:
            self.sp.write(paddr, word)
        elif paddr < 0x04100000:
            raise Freeze("unmapped RCP space", paddr)
        elif paddr < 0x04200000:
            self.dpc.write(paddr & 0x1F, word)
        elif paddr < 0x04300000:
            self.dps.write(paddr & 0xF, word)
        elif paddr < 0x04400000:
            self.mi.write(paddr & 0xF, word)
        elif paddr < 0x04500000:
            self.vi.write(paddr & 0x3F, word, self.now())
        elif paddr < 0x04600000:
            self.ai.write(paddr & 0x1F, word, self.now())
        elif paddr < 0x04700000:
            self.pi.write(paddr & 0x3F, word, self.now())
        elif paddr < 0x04800000:
            self.rdram.ri.write(paddr & 0x1F, word)
        elif paddr < 0x04900000:
            self.si.write(paddr & 0x1F, word, self.now())
        else:
            raise Freeze("unmapped RCP space", paddr)

    # -- the other non-RDRAM spaces, word-granular ------------------------------------------

    def _io_read(self, paddr: int) -> tuple[int, int]:
        """(aligned bus word, SClocks) for a read outside RDRAM memory."""
        if paddr < 0x04000000:
            upper = self.mi.upper
            return self.rdram.read_register(paddr & ~3, upper), RCP_SCLOCKS
        if paddr < 0x05000000:
            self.sp.sync(self.now())  # the RSP brought to the CPU's time (machine.py)
            return self._rcp_read(paddr & ~3), RCP_READ_SCLOCKS
        if PIF_ROM_BASE <= paddr < 0x1FD00000:
            if paddr < PIF_ROM_BASE + 0x800:
                return self.si.direct_read(paddr, self.now()), RCP_SCLOCKS
            return 0, RCP_SCLOCKS  # HYPOTHESIS: the window's mirrors are not decoded
        if paddr < 0x80000000:
            return self.pi.direct_read(paddr, self.now()), self.pi.direct_cost(paddr)
        raise Freeze("read above 0x80000000 (not decoded by the RCP)", paddr)

    def _io_write(self, paddr: int, word: int) -> int:
        if paddr < 0x04000000:
            if self.mi.repeat:
                # A register write in repeat mode is a burst the chip samples halfway
                # through, so it takes the word rotated by 16 bits (DOC: RDRAM, "Reset
                # Complications": the IPL3 writes 0x18082838 to mean 0x28381808 while
                # WriteDelay is still its reset value; TEST ROM: nemu64-test rdram_regs
                # "Read more"). For every repeat-mode register write: HYPOTHESIS (the
                # IPL3's Delay write is the only one any program we hold makes).
                word = ((word << 16) | (word >> 16)) & 0xFFFFFFFF
            self.rdram.write_register(paddr & ~3, word)
            if self.mi.repeat:
                self.mi.repeat_done()
            return RCP_SCLOCKS
        if paddr < 0x05000000:
            self.sp.sync(self.now())  # the RSP brought to the CPU's time (machine.py)
            self._rcp_write(paddr & ~3, word)
            return RCP_SCLOCKS
        if PIF_ROM_BASE <= paddr < 0x1FD00000:
            if paddr < PIF_ROM_BASE + 0x800:
                self.si.direct_write(paddr, word, self.now())
            return RCP_SCLOCKS
        if paddr < 0x80000000:
            self.pi.direct_write(paddr, word, self.now())
            return RCP_SCLOCKS  # posted (DOC)
        return RCP_SCLOCKS  # writes above 0x80000000 are ignored (DOC)

    # -- RDRAM memory -------------------------------------------------------------------

    def _ram_read(self, paddr: int, size: int) -> int:
        if self.mi.ebus:
            # EBus mode: the 9th bits of the four bytes of the word in its low four bits,
            # the first byte's in bit 3 (DOC: "the lower 4 bits of the 32bit word are
            # mapped onto 4 bits of EBus"; the order is HYPOTHESIS, as ares reads it)
            base = paddr & ~3
            nibble = sum(self.rdram.read_hidden(base + n) << (3 - n) for n in range(4))
            return _lanes(nibble, paddr, size)
        return self.rdram.read(paddr, size)

    def _ram_write(self, paddr: int, size: int, value: int, word: int | None) -> None:
        mi = self.mi
        if (mi.repeat or mi.ebus) and word is None:
            word = _bus_word(value, paddr, size)
        if mi.repeat:
            self._repeat_write(paddr, size, value, word)
            mi.repeat_done()
            return
        self.rdram.write(paddr, size, value)
        if mi.ebus:
            base = paddr & ~3
            for n in range(4):
                if base + n >= paddr and base + n < paddr + size:
                    self.rdram.write_hidden(base + n, (word >> (3 - n)) & 1)

    def _repeat_write(self, paddr: int, size: int, value: int, word: int | None) -> None:
        """MI repeat ("init") mode: the 64-bit pattern (a 32-bit write's word in both
        halves; a sub-word write's pre-shifted bus word, all four lanes as the core drives
        them) written from ``paddr`` up to the 8-byte-aligned start plus RepeatCount + 1
        bytes (so an unaligned start writes fewer bytes, none when the count does not
        reach past it), wrapping inside the 2 KiB block (TEST ROM: nemu64-test 9a8b9f7
        mi::repeat SB, SH, SW over every start 0-16 and length 1-128, and Wrap2KiB; era3-28.
        The wiki's "carry out of bit 2 lost" reading, used until then, wrote a byte too
        many in those cases)."""
        pattern = (word << 32 | word) if word is not None else value
        data = pattern.to_bytes(8, "big")
        start, offset = paddr & ~7, paddr & 7
        length = (self.mi.mode & 0x7F) + 1
        block = start & ~0x7FF
        for n in range(offset, length):
            self.rdram.write(block | ((start + n) & 0x7FF), 1, data[n & 7])

    def _vi_share(self, paddr: int, words: int) -> int:
        """The SClocks an RDRAM read waits for the VI's scan-out (VI_BLOCK_SCLOCKS,
        VI_BANK_SCLOCKS: FITTED)."""
        vi = self.vi.regs
        if not vi[vi_mod.CTRL] & vi_mod.TYPE_MASK:
            return 0
        if words > 2:
            return VI_BLOCK_SCLOCKS
        if (paddr ^ vi[vi_mod.ORIGIN]) & 0xF00000 == 0:
            return VI_BANK_SCLOCKS
        return 0

    # -- the SysAD protocol ---------------------------------------------------------------

    def read(self, paddr: int, size: int, kind: int) -> tuple[int, int]:
        if paddr < rdram_mod.RDRAM_END:
            return self._ram_read(paddr, size), RDRAM_READ_SCLOCKS + self._vi_share(paddr, 1)
        word, sclocks = self._io_read(paddr)
        if self.log is not None:
            self.log.append(("r", paddr, size, word))
        # PI: pi.direct_read fetched the halfwords at the address with bit 0 clear and
        # +2, and the CPU takes its bytes from that word by its own lanes, which gives the
        # wiki's quirk (DOC: a 16-bit read at 0x10000002 returns the halfword at
        # 0x10000004); sub-word PI reads other than that example: HYPOTHESIS.
        return _lanes(word, paddr, size), sclocks

    def write(self, paddr: int, size: int, value: int, kind: int, word: int | None = None) -> int:
        """A single write. ``word`` is the whole bus word the core drives (vr4300-python's
        SysAD.write); a caller that gives none (the board's own tests) drives the valid
        bytes with zeros on the other lanes."""
        if paddr < rdram_mod.RDRAM_END:
            self._ram_write(paddr, size, value, word)
            return RDRAM_SCLOCKS
        if word is None:
            word = _bus_word(value, paddr, size)
        if self.log is not None:
            self.log.append(("w", paddr, size, word))
        return self._io_write(paddr, word)

    def block_read(self, paddr: int, words: int, kind: int) -> tuple[tuple[int, ...], int]:
        base = paddr & ~(4 * words - 1)
        if base < rdram_mod.RDRAM_END:
            data = tuple(self._ram_read(base + 4 * n, 4) for n in range(words))
            sclocks = RDRAM_READ_SCLOCKS + RDRAM_WORD_SCLOCKS * (words - 1)
            return data, sclocks + self._vi_share(base, words)
        if words > 2 and base < 0x04000000:
            # A D-cache line fill from the RDRAM registers: word by word, as the 2-word
            # read below (TEST ROM: nemu64-test 9a8b9f7 rdram_regs ``Read00`` reads them
            # through kseg0 and expects the same values as through kseg1; reached once
            # vr4300-python's rung 4 cached kseg0). Other spaces: HYPOTHESIS, a freeze.
            data, sclocks = [], 0
            for n in range(words):
                word, cost = self._io_read(base + 4 * n)
                data.append(word)
                sclocks += cost
            return tuple(data), sclocks
        if words > 2:
            raise Freeze("cached access outside RDRAM", paddr)
        if 0x04000000 <= base < 0x05000000:
            raise Freeze("64-bit read of an RCP register", paddr)
        first, sclocks = self._io_read(base)
        second, more = self._io_read(base + 4)
        return (first, second), sclocks + more

    def block_write(self, paddr: int, data: tuple[int, ...], kind: int) -> int:
        base = paddr & ~(4 * len(data) - 1)
        if base < rdram_mod.RDRAM_END:
            if self.mi.repeat:
                self._repeat_write(base, 8, (data[0] << 32) | data[1], None)
                self.mi.repeat_done()
            else:
                for n, word in enumerate(data):
                    self._ram_write(base + 4 * n, 4, word, word)
            return RDRAM_SCLOCKS + RDRAM_WORD_SCLOCKS * (len(data) - 1)
        if len(data) > 2:
            raise Freeze("cached access outside RDRAM", paddr)
        return self._io_write(base, data[0])  # one word stored (C3, HYPOTHESIS)


__all__ = ["Bus", "Freeze"]
