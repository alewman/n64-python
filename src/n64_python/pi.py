# SPDX-License-Identifier: MIT
"""The PI (Parallel Interface, 0x04600000): the cartridge bus, its DMA and direct I/O (M1).

Sources: n64brew: Parallel Interface (Peripheral Interface), Memory map (pinned revisions,
CC BY-SA 4.0, facts only, tier 3); rasky's n64_pi_dma_test hardware dumps (MEASURED by their
author on a console, read as data through ``$EMU_TOOLS_GPL``; validation/pi_dma_dumps.py
compares this module with every one of them).

The bus: 16-bit data, every access a 16-bit bus cycle; a direct 32-bit access is two
cycles, at the address with bit 0 clear and at +2 (DOC). A device that does not answer
leaves the address on the bus: open bus reads the low 16 bits of the address put on the
bus, in both halves for a direct read (DOC: 0x6666DCBA reads 0xDCBADCBA); a DMA from
nothing reads the address of the page being accessed, repeated until the page changes
(DOC: "the address returned is the address of the page being accessed").

**Cart to RDRAM DMA** (PI_WR_LEN), as the dumps show it (TEST ROM: n64_pi_dma_test, every
RDRAM misalignment, lengths 1-383, every distance to a 2 KiB RDRAM page end; the wiki's
"Internal process" is the same reading, DOC). An internal 128-byte buffer; blocks:

- The buffer is filled from index ``p``: the RDRAM misalignment (DRAM_ADDR & 7) at the
  start; it stays there, block after block, until a block's fill passes the buffer's
  first doubleword (p + size > 8); from then on ``p`` is 0. So a first block cut short by
  the RDRAM page within its first doubleword leaves the next block 128 - p long, with a
  hole of ``p`` bytes after it (TEST ROM: RDRAM offsets 0x7FA, 0x7FC, 0x7FE). A block is the smallest of the remaining length, 128 - p and
  the bytes left in the RDRAM page; the cart side reads whole halfwords, so an odd block
  fetches one byte more and the cart address advances by the even length.
- The first block's RDRAM write is masked to start at index ``p`` but its length is
  counted from the aligned doubleword (the wiki's counting bug), so it ends ``size`` bytes
  past DRAM_ADDR & ~7, one byte further when the block's halfword fetch reaches the
  buffer's last byte. Every later block writes what it fetched from DRAM_ADDR on, an odd
  block's extra byte included.
- After every block, DRAM_ADDR becomes (DRAM_ADDR & ~7) + size rounded up to 8: the
  length counted from the aligned doubleword again, whatever ``p`` is.
- PI_WR_LEN reads back 0x7F, or 0x7F minus the misalignment when the transfer was one
  block of at most 8 bytes (TEST ROM; the wiki says "smaller than 8 bytes": the dumps
  include 8). The dumps show nothing about lengths above 383 or other domains' timings.

The model's data rule above is FITTED to the dumps in the sense that the block
bookkeeping was chosen among readings of the wiki's text until all 64 x 383 cases matched
(validation/pi_dma_dumps.py, docs/validation.md); its parts are each the wiki's.

**RDRAM to cart DMA** (PI_RD_LEN): U4, untested on hardware (DOC: "expected ... similar");
here the same block arithmetic without the first-block quirks, writing halfwords to the
device: HYPOTHESIS.

**Timing**: a DMA occupies the bus for, per block, LAT+1 cycles from the address to the
first strobe and (PWD+1) + (RLS+1) cycles per halfword (DOC, the register definitions in
RCP cycles), plus a fixed cost per block and per transfer for the RDRAM side and the
bookkeeping: FITTED to the dumps' tick ranges (``BLOCK_OVERHEAD``, ``START_OVERHEAD``;
validation/pi_dma_dumps.py --timing reports the fit). Direct I/O costs the same as a
two-halfword block without the RDRAM side: HYPOTHESIS (U3). Writes are posted: the CPU is
free at once, IO busy stays set until the bus cycles end; a write while one is pending is
dropped; a read while one is pending returns the value being written (DOC).
"""

from __future__ import annotations

from .mi import PI as MI_PI

# Register numbers (word offsets; the block mirrors with mask 0x1FFFC0: DOC, Memory map).
DRAM_ADDR, CART_ADDR, RD_LEN, WR_LEN, STATUS = 0, 1, 2, 3, 4
DOM1_LAT, DOM1_PWD, DOM1_PGS, DOM1_RLS = 5, 6, 7, 8
DOM2_LAT, DOM2_PWD, DOM2_PGS, DOM2_RLS = 9, 10, 11, 12

STATUS_DMA_BUSY, STATUS_IO_BUSY, STATUS_ERROR, STATUS_INTERRUPT = 1, 2, 4, 8

#: Half-PClocks (the board's time unit, the core's) per RCP cycle: the RCP runs at
#: MasterClock 62.5 MHz, the VR4300 at 93.75 MHz (DOC: Clock Timing): 3 half-PClocks.
HALF_PCLOCKS_PER_RCP = 3

#: FITTED to n64_pi_dma_test's tick ranges with the default domain-1 timing (LAT 0x40,
#: PWD 0x12, PGS 7, RLS 3), the only timing the dumps hold: RCP cycles per block beyond the
#: strobes, and per transfer. A grid over 0-158 (start) x 0-78 (block) cycles put 24,509
#: of the 24,512 cases inside the ROM's own tolerance at 50 and 0 (validation/
#: pi_dma_dumps.py --timing). The start cost includes the test's own measuring code (its
#: register writes and polling between the two Count reads), which the board cannot
#: separate from the PI: so it is a fit of what the ROM sees, not of the PI alone.
BLOCK_OVERHEAD = 0
START_OVERHEAD = 50

BUFFER = 128
RDRAM_PAGE = 0x800


class PI:
    """The PI's registers, its DMA engine and the devices on its bus.

    ``devices`` answer ``read16(address) -> int | None`` and ``write16(address, value)
    -> bool`` (the cartridge first; test hosts may add a debug device, never a console
    part). ``rdram`` is the board's Rdram; ``mi`` its MI (the PI interrupt)."""

    def __init__(self, rdram, mi) -> None:
        self.rdram = rdram
        self.mi = mi
        self.devices: list = []
        self.regs = [0] * 13
        self.len_readback = 0x7F
        self.dma_until = 0  # board time the running DMA ends at (0: none)
        self.io_until = 0  # board time the posted write's bus cycles end at
        self.io_pending: tuple[int, int] | None = None  # (address, value) being written
        # the board's scheduler (machine.py): a DMA's end raises the PI interrupt at its
        # time whether or not the CPU touches the PI meanwhile (DOC: the interrupt marks the
        # end of a DMA; until 2026-12-09 it was raised only at the next PI access, so a
        # program waiting on the interrupt alone, as libultra's PI manager does, waited
        # forever: found running Super Mario 64 (USA))
        self.wake = lambda when: None

    # -- the bus -------------------------------------------------------------------------

    def bus_read16(self, address: int) -> int | None:
        for device in self.devices:
            value = device.read16(address)
            if value is not None:
                return value
        return None

    def bus_write16(self, address: int, value: int) -> None:
        for device in self.devices:
            if device.write16(address, value):
                return

    def domain(self, address: int) -> int:
        """Domain 2 is the SRAM/FlashRAM window 0x08000000-0x0FFFFFFF (DOC: the 64DD's
        registers' domain is C1, open); everything else domain 1."""
        return 2 if 0x08000000 <= address < 0x10000000 else 1

    def _timing(self, address: int) -> tuple[int, int, int, int]:
        base = DOM2_LAT if self.domain(address) == 2 else DOM1_LAT
        lat, pwd, pgs, rls = self.regs[base : base + 4]
        return lat & 0xFF, pwd & 0xFF, pgs & 0xF, rls & 3

    def _block_cycles(self, address: int, halfwords: int) -> int:
        lat, pwd, _pgs, rls = self._timing(address)
        return (lat + 1) + halfwords * ((pwd + 1) + (rls + 1)) + BLOCK_OVERHEAD

    # -- status and completion -----------------------------------------------------------

    def update(self, now: int) -> None:
        """Retire what has finished by board time ``now``."""
        if self.dma_until and now >= self.dma_until:
            self.dma_until = 0
            self.regs[STATUS] |= STATUS_INTERRUPT
            self.mi.raise_(MI_PI)
        if self.io_pending is not None and now >= self.io_until:
            address, value = self.io_pending
            self.io_pending = None
            self.bus_write16(address, value >> 16)
            self.bus_write16(address + 2, value & 0xFFFF)

    def next_event(self) -> int:
        times = [t for t in (self.dma_until, self.io_until if self.io_pending else 0) if t]
        return min(times) if times else 0

    def busy(self, now: int) -> bool:
        self.update(now)
        return bool(self.dma_until or self.io_pending)

    # -- registers -----------------------------------------------------------------------

    def read(self, offset: int, now: int) -> int:
        self.update(now)
        number = (offset >> 2) & 0xF
        if number == STATUS:
            value = self.regs[STATUS] & STATUS_INTERRUPT
            if self.dma_until:
                value |= STATUS_DMA_BUSY
            if self.io_pending is not None:
                value |= STATUS_IO_BUSY
            return value
        if number in (RD_LEN, WR_LEN):
            return self.len_readback  # DOC / TEST ROM: 0x7F, see the module notes
        if number > DOM2_RLS:
            return 0  # 0x34-0x3C: nothing known; HYPOTHESIS
        return self.regs[number]

    def write(self, offset: int, value: int, now: int) -> None:
        self.update(now)
        number = (offset >> 2) & 0xF
        value &= 0xFFFFFFFF
        if number == DRAM_ADDR:
            self.regs[DRAM_ADDR] = value & 0x00FFFFFE  # DRAM_ADDR[23:1] (DOC)
        elif number == CART_ADDR:
            self.regs[CART_ADDR] = value & 0xFFFFFFFE  # CART_ADDR[31:1] (DOC)
        elif number == RD_LEN:
            self.regs[RD_LEN] = value & 0xFFFFFF
            self._dma_to_cart((value & 0xFFFFFF) + 1, now)
        elif number == WR_LEN:
            self.regs[WR_LEN] = value & 0xFFFFFF
            self._dma_from_cart((value & 0xFFFFFF) + 1, now)
        elif number == STATUS:
            if value & 1:  # reset the controller: stops the transfer (DOC)
                self.dma_until = 0
            if value & 2:  # clear the interrupt (DOC)
                self.regs[STATUS] &= ~STATUS_INTERRUPT
                self.mi.lower(MI_PI)
        elif DOM1_LAT <= number <= DOM2_RLS:
            widths = (0xFF, 0xFF, 0xF, 0x3)  # LAT, PWD 8 bits; PGS 4; RLS 2 (DOC)
            self.regs[number] = value & widths[(number - DOM1_LAT) % 4]

    # -- DMA -----------------------------------------------------------------------------

    def _dma_from_cart(self, length: int, now: int) -> None:
        """PI_WR_LEN: cart (PI bus) to RDRAM, as the module notes describe."""
        if self.dma_until:
            return  # a DMA while one runs: HYPOTHESIS, ignored (no judge)
        dram, cart = self.regs[DRAM_ADDR], self.regs[CART_ADDR]
        misalign = dram & 7
        p = misalign
        first = True
        blocks = 0
        cycles = START_OVERHEAD
        remaining = length
        while remaining > 0:
            size = min(remaining, BUFFER - p, RDRAM_PAGE - (dram & (RDRAM_PAGE - 1)))
            fetch = size + (size & 1)
            data = self._fetch(cart, fetch)
            base = dram & ~7
            if first:
                end = size + 1 if (size & 1 and p + fetch == BUFFER) else size
                # buffer index i lands at base + (i - p) + misalignment-of-dram
                start = dram
                count = base + end - start
                self._deposit(start, data[: max(0, count)])
            else:
                self._deposit(dram, data[:fetch])
            cycles += self._block_cycles(cart, fetch // 2)
            cart = (cart + fetch) & 0xFFFFFFFF
            dram = (base + size + 7) & ~7 & 0xFFFFFF  # counted from the aligned base too
            remaining -= size
            blocks += 1
            first = False
            if p + size > 8:
                p = 0
        self.regs[DRAM_ADDR], self.regs[CART_ADDR] = dram, cart
        self.len_readback = 0x7F - misalign if (blocks == 1 and length <= 8) else 0x7F
        self.dma_until = now + cycles * HALF_PCLOCKS_PER_RCP
        self.wake(self.dma_until)

    def _dma_to_cart(self, length: int, now: int) -> None:
        """PI_RD_LEN: RDRAM to the PI bus (U4: HYPOTHESIS, see the module notes)."""
        if self.dma_until:
            return
        dram, cart = self.regs[DRAM_ADDR], self.regs[CART_ADDR]
        cycles = START_OVERHEAD
        remaining = length
        while remaining > 0:
            size = min(remaining, BUFFER, RDRAM_PAGE - (dram & (RDRAM_PAGE - 1)))
            fetch = size + (size & 1)
            data = self.rdram.dump(dram, fetch)
            for n in range(0, fetch, 2):
                self.bus_write16(cart + n, (data[n] << 8) | data[n + 1])
            cycles += self._block_cycles(cart, fetch // 2)
            cart = (cart + fetch) & 0xFFFFFFFF
            dram = (dram + size + 7) & ~7 & 0xFFFFFF
            remaining -= size
        self.regs[DRAM_ADDR], self.regs[CART_ADDR] = dram, cart
        self.len_readback = 0x7F
        self.dma_until = now + cycles * HALF_PCLOCKS_PER_RCP
        self.wake(self.dma_until)

    def _fetch(self, cart: int, length: int) -> bytes:
        """``length`` (even) bytes from the PI bus; open bus within a page reads the page's
        address, low 16 bits (DOC)."""
        out = bytearray()
        page_mask = ~((1 << (self._timing(cart)[2] + 2)) - 1)  # pages of 2^(PGS+2) bytes
        for n in range(0, length, 2):
            address = (cart + n) & 0xFFFFFFFF
            value = self.bus_read16(address)
            if value is None:
                value = (address & page_mask) & 0xFFFF
            out += value.to_bytes(2, "big")
        return bytes(out)

    def _deposit(self, dram: int, data: bytes) -> None:
        for n, byte in enumerate(data):
            self.rdram.write((dram + n) & 0xFFFFFF, 1, byte)
        # the 9th bits: a DMA writes 8-bit data only; the halfword rule (rdram.py, U18)
        # is applied by Rdram.write per byte here (HYPOTHESIS for DMA writes, no judge)

    # -- direct I/O ----------------------------------------------------------------------

    def direct_read(self, address: int, now: int) -> int:
        """A direct 32-bit read: two halfword cycles at the address with bit 0 clear and
        +2 (DOC). A pending posted write: its value is returned (DOC)."""
        self.update(now)
        address &= ~1
        if self.io_pending is not None:
            return self.io_pending[1]
        high = self.bus_read16(address)
        low = self.bus_read16(address + 2)
        open_bus = address & 0xFFFF  # DOC: the low 16 bits of the address, both halves
        return ((open_bus if high is None else high) << 16) | (open_bus if low is None else low)

    def direct_write(self, address: int, value: int, now: int) -> None:
        """A posted 32-bit write: dropped if one is pending (DOC)."""
        self.update(now)
        if self.io_pending is not None:
            return
        self.io_pending = (address & ~1, value & 0xFFFFFFFF)
        self.io_until = now + self._block_cycles(address, 2) * HALF_PCLOCKS_PER_RCP
        self.regs[CART_ADDR] = ((address & ~1) + 4) & 0xFFFFFFFE  # DOC: after any transfer

    def direct_cost(self, address: int) -> int:
        """SClocks a direct read keeps the CPU waiting (HYPOTHESIS, U3)."""
        return self._block_cycles(address, 2)


__all__ = ["PI"]
