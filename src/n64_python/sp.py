# SPDX-License-Identifier: MIT
"""The SP interface's board side, as much as M1 needs: DMEM and IMEM, the SP registers,
SP DMA (M2 completes it, with the RSP core).

Source: n64brew: Reality Signal Processor/Interface, Memory map (pinned revisions,
CC BY-SA 4.0, facts only, tier 3).

Why it is here before M2: every boot runs through it. IPL2 leaves IPL3 in DMEM and the
CPU runs it from there (DOC: Initial Program Load); IPL3s halt the RSP, clear its
interrupt and wipe DMEM/IMEM, and libdragon's open IPL3 does that with SP DMA (DOC:
nemu64-test's README, "the bootcode will run a RSP DMA ..."). The RSP itself does not run
in M1: it stays halted (SP_STATUS.HALTED set at power-on: HYPOTHESIS, MAME 0.285 reads
SP_STATUS 1 at the IPL3's entry, OBSERVED).

- DMEM 0x04000000 and IMEM 0x04001000, 4 KiB each, mirrored over 0x04000000-0x0403FFFF
  (DOC). CPU accesses are 32-bit (the RCP rule, bus.py).
- SP DMA: 8-byte aligned addresses and lengths (the low 3 bits ignored, DOC); RDLEN
  RDRAM to SP memory, WRLEN SP memory to RDRAM; ``count`` rows of ``length`` bytes with
  ``skip`` between rows on the RDRAM side; the SP side wraps within its 4 KiB bank (DOC).
  The transfer is done at once and the registers read as after it (HYPOTHESIS for the
  timing, M6: "about 3.7 bytes per PClock" is DOC and not modelled yet).
"""

from __future__ import annotations

from .mi import SP as MI_SP

DMEM, IMEM = 0, 1

STATUS_HALTED, STATUS_BROKE, STATUS_DMA_BUSY, STATUS_DMA_FULL = 1, 2, 4, 8
STATUS_IO_BUSY, STATUS_SSTEP, STATUS_INTBREAK = 16, 32, 64


class SPInterface:
    def __init__(self, rdram, mi) -> None:
        self.rdram = rdram
        self.mi = mi
        self.mem = (bytearray(0x1000), bytearray(0x1000))  # DMEM, IMEM
        self.status = STATUS_HALTED
        self.dma_spaddr = 0
        self.dma_ramaddr = 0
        self.dma_rdlen = 0
        self.dma_wrlen = 0
        self.semaphore = 0
        self.pc = 0

    # -- memory, from the CPU side ---------------------------------------------------------

    def read_word(self, paddr: int) -> int:
        bank = self.mem[(paddr >> 12) & 1]
        offset = paddr & 0xFFC
        return int.from_bytes(bank[offset : offset + 4], "big")

    def write_word(self, paddr: int, value: int) -> None:
        bank = self.mem[(paddr >> 12) & 1]
        offset = paddr & 0xFFC
        bank[offset : offset + 4] = (value & 0xFFFFFFFF).to_bytes(4, "big")

    # -- registers (0x04040000, mirror mask 0x7FFE0; SP_PC at 0x04080000) -----------------

    def read(self, paddr: int) -> int:
        if paddr & 0x40000 == 0 and paddr & 0x80000:  # 0x04080000: SP_PC (and IBIST)
            return self.pc if (paddr & 0x1C) == 0 else 0
        number = (paddr >> 2) & 7
        if number == 0:
            return self.dma_spaddr
        if number == 1:
            return self.dma_ramaddr
        if number == 2:
            return self.dma_rdlen
        if number == 3:
            return self.dma_wrlen
        if number == 4:
            return self.status
        if number in (5, 6):
            return 0  # DMA_FULL, DMA_BUSY: transfers complete at once (module notes)
        value = self.semaphore  # reading sets it (DOC)
        self.semaphore = 1
        return value

    def write(self, paddr: int, value: int) -> None:
        value &= 0xFFFFFFFF
        if paddr & 0x40000 == 0 and paddr & 0x80000:
            if (paddr & 0x1C) == 0:
                self.pc = value & 0xFFC
            return
        number = (paddr >> 2) & 7
        if number == 0:
            self.dma_spaddr = value & 0x1FF8  # bit 12 selects IMEM (DOC)
        elif number == 1:
            self.dma_ramaddr = value & 0xFFFFF8
        elif number == 2:
            self.dma_rdlen = value
            self._dma(value, to_sp=True)
        elif number == 3:
            self.dma_wrlen = value
            self._dma(value, to_sp=False)
        elif number == 4:
            self._write_status(value)
        elif number == 7:
            self.semaphore = 0  # writing releases it (DOC: "simply write 0")

    def _write_status(self, value: int) -> None:
        s = self.status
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
        if (value >> 3) & 1 and not (value >> 4) & 1:
            self.mi.lower(MI_SP)
        elif (value >> 4) & 1 and not (value >> 3) & 1:
            self.mi.raise_(MI_SP)

    def _dma(self, value: int, *, to_sp: bool) -> None:
        length = (value & 0xFF8) + 8
        count = ((value >> 12) & 0xFF) + 1
        skip = (value >> 20) & 0xFF8
        bank = self.mem[(self.dma_spaddr >> 12) & 1]
        sp = self.dma_spaddr & 0xFF8
        ram = self.dma_ramaddr
        for _ in range(count):
            for n in range(0, length, 8):
                if to_sp:
                    word = self.rdram.read(ram + n, 8)
                    bank[(sp + n) & 0xFF8 : ((sp + n) & 0xFF8) + 8] = word.to_bytes(8, "big")
                else:
                    offset = (sp + n) & 0xFF8
                    self.rdram.write(ram + n, 8, int.from_bytes(bank[offset : offset + 8], "big"))
            sp = (sp + length) & 0xFF8
            ram = (ram + length + skip) & 0xFFFFF8
        # registers after the transfer (DOC: they advance as the transfer progresses; the
        # length reads 0xFF8 after it: HYPOTHESIS)
        self.dma_spaddr = (self.dma_spaddr & 0x1000) | sp
        self.dma_ramaddr = ram
        final = 0xFF8 | (value & 0xFF800000) | ((0) << 12)
        if to_sp:
            self.dma_rdlen = final
        else:
            self.dma_wrlen = final


__all__ = ["SPInterface"]
