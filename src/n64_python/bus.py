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
  The core hands the board only the bytes being stored (its SysAD value), not the whole
  shifted register the real CPU drives on the other lanes: so the "0x5678" part of the
  wiki's example cannot be reproduced and other lanes write as 0. Raised with
  vr4300-python as an open interface corner (docs/status.md).
- **Unmapped RCP space** (0x040C0000-0x040FFFFF, 0x04900000-0x04FFFFFF), **cached
  accesses outside RDRAM** (a block read or write of 4 or 8 words: a cache line) and
  **reads at or above 0x80000000**: the RCP never answers and the CPU waits forever
  (DOC). The board raises ``Freeze``: the run is over, as on a console until a reset.
- **PI** (0x05000000-0x1FBFFFFF, 0x1FD00000-0x7FFFFFFF): direct I/O through pi.py.
- **PIF** (0x1FC00000-0x1FC007FF): SI, 32-bit (regfiles.py).
- **DPC** (0x04100000-0x041FFFFF): the RDP's interface (rdp/interface.py, M4a); the DPS
  span-buffer test registers (0x04200000) stay storage (regfiles.py).

Time: each request returns how many SClocks (= RCP cycles, 62.5 MHz) the CPU waits.
The figures are placeholders until M6, each HYPOTHESIS: RCP register access 4 SClocks
(the wiki's unattributed "5-6 PClocks", U2), RDRAM 8 SClocks for a single word and 2 per
further word of a block (U1), PI direct reads per pi.py, SI 4. Nothing in M1's judges
measures them; MAME (the rung-1 detector) counts one cycle an instruction.
"""

from __future__ import annotations

from . import rdram as rdram_mod
from .mi import MI
from .pi import PI
from .rdram import Rdram
from .regfiles import PIF_RAM_BASE, PIF_ROM_BASE, RegisterFile, SIPif
from .sp import SPInterface
from .vi import VI

RCP_SCLOCKS = 4  # HYPOTHESIS (U2)
RDRAM_SCLOCKS = 8  # HYPOTHESIS (U1)
RDRAM_WORD_SCLOCKS = 2  # HYPOTHESIS (U1)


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

    def __init__(
        self, rdram: Rdram, mi: MI, pi: PI, sp: SPInterface, vi: VI, dpc, now
    ) -> None:
        self.rdram = rdram
        self.mi = mi
        self.pi = pi
        self.sp = sp
        self.vi = vi
        self.now = now
        self.pif = SIPif()
        self.ai = RegisterFile("AI", 8)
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
            return self.ai.read(paddr & 0x1F)
        if paddr < 0x04700000:
            return self.pi.read(paddr & 0x3F, self.now())
        if paddr < 0x04800000:
            return self.rdram.ri.read(paddr & 0x1F)
        if paddr < 0x04900000:
            return self.pif.si.read(paddr & 0x1F)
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
            self.ai.write(paddr & 0x1F, word)
        elif paddr < 0x04700000:
            self.pi.write(paddr & 0x3F, word, self.now())
        elif paddr < 0x04800000:
            self.rdram.ri.write(paddr & 0x1F, word)
        elif paddr < 0x04900000:
            self.pif.si.write(paddr & 0x1F, word)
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
            return self._rcp_read(paddr & ~3), RCP_SCLOCKS
        if PIF_ROM_BASE <= paddr < 0x1FD00000:
            if PIF_RAM_BASE <= paddr < PIF_RAM_BASE + 64:
                return self.pif.read_ram(paddr), RCP_SCLOCKS
            return 0, RCP_SCLOCKS  # no PIF ROM held; 0 after lockout (DOC)
        if paddr < 0x80000000:
            return self.pi.direct_read(paddr, self.now()), self.pi.direct_cost(paddr)
        raise Freeze("read above 0x80000000 (not decoded by the RCP)", paddr)

    def _io_write(self, paddr: int, word: int) -> int:
        if paddr < 0x04000000:
            self.rdram.write_register(paddr & ~3, word)
            if self.mi.repeat:
                self.mi.repeat_done()
            return RCP_SCLOCKS
        if paddr < 0x05000000:
            self.sp.sync(self.now())  # the RSP brought to the CPU's time (machine.py)
            self._rcp_write(paddr & ~3, word)
            return RCP_SCLOCKS
        if PIF_ROM_BASE <= paddr < 0x1FD00000:
            if PIF_RAM_BASE <= paddr < PIF_RAM_BASE + 64:
                self.pif.write_ram(paddr, word)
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

    def _ram_write(self, paddr: int, size: int, value: int) -> None:
        mi = self.mi
        if mi.repeat:
            self._repeat_write(paddr, size, value)
            mi.repeat_done()
            return
        self.rdram.write(paddr, size, value)
        if mi.ebus:
            base = paddr & ~3
            word = _bus_word(value, paddr, size)
            for n in range(4):
                if base + n >= paddr and base + n < paddr + size:
                    self.rdram.write_hidden(base + n, (word >> (3 - n)) & 1)

    def _repeat_write(self, paddr: int, size: int, value: int) -> None:
        """MI repeat ("init") mode: the 64-bit pattern (a 32-bit write's word in both
        halves; a sub-word write's pre-shifted word) written over RepeatCount + 1 bytes
        from ``paddr``, the count's carry out of bit 2 lost for an unaligned start (DOC:
        MIPS Interface > Repeat Mode)."""
        word = _bus_word(value, paddr, size) if size < 8 else None
        pattern = (word << 32 | word) if word is not None else value
        data = pattern.to_bytes(8, "big")
        start, offset = paddr & ~7, paddr & 7
        count = self.mi.mode & 0x7F
        end = (count & 0x78) | (((count & 7) + offset) & 7)  # DOC: the carry is lost
        for n in range(offset, end + 1):
            self.rdram.write(start + n, 1, data[n & 7])

    # -- the SysAD protocol ---------------------------------------------------------------

    def read(self, paddr: int, size: int, kind: int) -> tuple[int, int]:
        if paddr < rdram_mod.RDRAM_END:
            return self._ram_read(paddr, size), RDRAM_SCLOCKS
        word, sclocks = self._io_read(paddr)
        if self.log is not None:
            self.log.append(("r", paddr, size, word))
        # PI: pi.direct_read fetched the halfwords at the address with bit 0 clear and
        # +2, and the CPU takes its bytes from that word by its own lanes, which gives the
        # wiki's quirk (DOC: a 16-bit read at 0x10000002 returns the halfword at
        # 0x10000004); sub-word PI reads other than that example: HYPOTHESIS.
        return _lanes(word, paddr, size), sclocks

    def write(self, paddr: int, size: int, value: int, kind: int) -> int:
        if paddr < rdram_mod.RDRAM_END:
            self._ram_write(paddr, size, value)
            return RDRAM_SCLOCKS
        word = _bus_word(value, paddr, size)
        if self.log is not None:
            self.log.append(("w", paddr, size, word))
        return self._io_write(paddr, word)

    def block_read(self, paddr: int, words: int, kind: int) -> tuple[tuple[int, ...], int]:
        base = paddr & ~(4 * words - 1)
        if base < rdram_mod.RDRAM_END:
            data = tuple(self._ram_read(base + 4 * n, 4) for n in range(words))
            return data, RDRAM_SCLOCKS + RDRAM_WORD_SCLOCKS * (words - 1)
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
                self._repeat_write(base, 8, (data[0] << 32) | data[1])
                self.mi.repeat_done()
            else:
                for n, word in enumerate(data):
                    self._ram_write(base + 4 * n, 4, word)
            return RDRAM_SCLOCKS + RDRAM_WORD_SCLOCKS * (len(data) - 1)
        if len(data) > 2:
            raise Freeze("cached access outside RDRAM", paddr)
        return self._io_write(base, data[0])  # one word stored (C3, HYPOTHESIS)


__all__ = ["Bus", "Freeze"]
