# SPDX-License-Identifier: MIT
"""RDRAM: the chips, their 9th bit, their registers, and the RI that fronts them (M1).

Sources: n64brew: RDRAM, RDRAM Interface, MIPS Interface (pinned revisions, CC BY-SA 4.0,
facts only, tier 3); libdragon's open IPL3 ``boot/rdram.c`` (Unlicense, e356bf3), read for
what an IPL3 asks of the chips (the register layouts and the enumeration protocol); ares
``ares/n64/rdram/hidden.hpp`` (ISC, 6e67c8b) for one OBSERVED rule (U18, below). Nothing
is copied from either; the notices are in NOTICE.md.

The model is the transaction level (docs/interfaces.md): who asks, at which address, for
how many bytes. The Rambus packets are not modelled; the registers an IPL3 writes are, as
far as an IPL3 can observe them, so that the cartridge's own IPL3 (run on the core, never
read) can enumerate and size the memory itself (decision 5 B).

The chips (DOC: RDRAM > Known RDRAM Console Chip Configurations; Expansion Pak):

- Each chip is 2 MiB of 9-bit bytes (an 18 Mbit part), with 2 banks of 512 rows of 2 KiB
  (DeviceType: BankBits 1, RowBits 9, ColumnBits 11, Bn 1). A 4 MiB console has two;
  the Expansion Pak adds two more ("4 MiB chips are two 2 MiB chips in one package",
  libdragon ``rdram.c``; DOC). A machine row picks 4 or 8 MiB.
- The manufacturer read back is NEC (0x0005): HYPOTHESIS, the census of retail boards
  names no maker for NTSC units; an IPL3 only chooses RAS timings from it.

The 9th bit: stored as a parallel ``hidden`` plane, one 0/1 entry per byte
(execution-architecture.md, "RDRAM and its 9th bit"). Only the RDP and VI use it (DOC);
the CPU reaches it in MI EBus mode. **U18** (what a normal-mode write does to it) is open:
provisional rule, OBSERVED in ares 6e67c8b (tier 5, not hardware): a normal-mode write
sets both 9th bits of each 16-bit halfword it covers to bit 0 of that halfword; a byte
write sets an odd byte's bit to its bit 0 and clears an even byte's. The experiment that
settles it: a CPU write, then an EBus-mode read, on a console (execution-architecture X7).
"""

from __future__ import annotations

CHIP_BYTES = 0x200000  # 2 MiB per chip (DOC)
MIB = 0x100000

#: Physical windows (DOC: Memory map; RDRAM Interface).
RDRAM_END = 0x03F00000  # memory space ends here; beyond: chip registers
REGS_BASE = 0x03F00000  # per-chip registers, 0x03F00000-0x03F7FFFF
BROADCAST_BASE = 0x03F80000  # broadcast register writes, 0x03F80000-0x03FFFFFF

# RDRAM register numbers (DOC: RDRAM > RDRAM registers).
DEVICE_TYPE, DEVICE_ID, DELAY, MODE = 0, 1, 2, 3
#: Delay's writable fields (AckWinDelay 29-27, ReadDelay 21-19, AckDelay 12-11, WriteDelay
#: 5-3) and its read-only field widths (AckWinBits 3, ReadBits 3, AckBits 2, WriteBits 3)
#: (DOC: RDRAM, "0x02 - Delay").
DELAY_WRITABLE, DELAY_BITS = 0x38381838, 0x03030203
REF_INTERVAL, REF_ROW, RAS_INTERVAL, MIN_INTERVAL = 4, 5, 6, 7
ADDRESS_SELECT, DEVICE_MANUFACTURER = 8, 9

#: DeviceType as the CPU reads it (the wiki's big-endian layout): ColumnBits 0xB (bits
#: 31-28), Bn 1 (bit 26: 9-bit bytes), En 0, BankBits 1 (23-20), RowBits 9 (19-16),
#: Version 1 (7-4: base RDRAM protocol), Type 0. DOC for the fields; the geometry is the
#: one libdragon's IPL3 accepts (2 MiB chips), DOC (Unlicense source).
DEVICE_TYPE_VALUE = 0xB4190010
#: DeviceManufacturer: Manufacture[7:0] in bits 15-8 (NEC = 0x0005), code 0. HYPOTHESIS.
MANUFACTURER_VALUE = 0x00000500

# Mode register bits, CPU-visible layout (DOC: RDRAM > Mode).
MODE_CE = 1 << 31  # current control: 1 auto, 0 manual
MODE_X2 = 1 << 30  # "should be 1; inverted when read"
MODE_DE = 1 << 25  # device enable
#: The CC value's six bits C0..C5 sit at bits 6, 14, 22, 7, 15, 23 (DOC).
CC_BITS = (6, 14, 22, 7, 15, 23)
#: Mode after a reset: CE, X2, AS set, CC all ones, DE clear (DOC: the register's "-n"
#: power-on values).
MODE_RESET = (1 << 31) | (1 << 30) | (1 << 26) | sum(1 << b for b in CC_BITS)

#: The output current a chip needs, in manual mode, for its read data to arrive intact,
#: as the "inverted" CC value (0-63, proportional to the current, DOC). Below it every bit
#: read from the chip decays to 0, at or above it every bit arrives. HYPOTHESIS: a step
#: stands in for the real S-curve; no judge sees more than an IPL3 finishing its current
#: calibration with a non-zero value. The experiment: libdragon's IPL3 debug build prints
#: the per-level accuracy on a console.
MANUAL_CC_THRESHOLD = 16


def cc_field(raw: int) -> int:
    """The six CC bits of a Mode value as written (C0 in bit 0 of the result)."""
    return sum(((raw >> bit) & 1) << n for n, bit in enumerate(CC_BITS))


def with_cc_field(raw: int, cc: int) -> int:
    for n, bit in enumerate(CC_BITS):
        raw = (raw & ~(1 << bit)) | (((cc >> n) & 1) << bit)
    return raw


def device_id_mib(raw: int) -> int:
    """The IdField of a DeviceId value, in MiB units (address bit 20 up): IdField[25:20]
    in bits 31-26, [26] in bit 23, [34:27] in bits 15-8, [35] in bit 7 (DOC)."""
    return (
        ((raw >> 26) & 0x3F)
        | (((raw >> 23) & 1) << 6)
        | (((raw >> 8) & 0xFF) << 7)
        | (((raw >> 7) & 1) << 15)
    )


class Chip:
    """One 2 MiB RDRAM device: its bytes, their 9th bits and its registers."""

    def __init__(self) -> None:
        self.data = bytearray(CHIP_BYTES)
        self.hidden = bytearray(CHIP_BYTES)
        self.reset()

    def reset(self) -> None:
        """A reset through RI_MODE: the chip disabled and at device ID 0, Mode at its
        power-on value (DOC: RDRAM > Reset and initialization; libdragon ``rdram.c``'s
        comment "all chips are turned off (DE=0 in MODE), and mapped to device ID 0").
        Memory contents survive (HYPOTHESIS: a reset command does not clear the array)."""
        self.regs = [0] * 10
        self.regs[DEVICE_TYPE] = DEVICE_TYPE_VALUE
        self.regs[DEVICE_MANUFACTURER] = MANUFACTURER_VALUE
        self.regs[MODE] = MODE_RESET
        self.row = 0

    @property
    def enabled(self) -> bool:
        return bool(self.regs[MODE] & MODE_DE)

    @property
    def base_mib(self) -> int:
        """The chip's first MiB: a 2 MiB chip ignores IdField bit 20 (DOC: DeviceId)."""
        return device_id_mib(self.regs[DEVICE_ID]) & ~1

    def transmits(self) -> bool:
        """Whether read data leaves the chip intact (MANUAL_CC_THRESHOLD)."""
        mode = self.regs[MODE]
        if mode & MODE_CE:
            return True  # auto current control: calibrated (HYPOTHESIS, as above)
        return (cc_field(mode) ^ 0x3F) >= MANUAL_CC_THRESHOLD

    def read_reg(self, number: int) -> int:
        if number == MODE:
            # X2 and the CC field read inverted (DOC); in auto mode the CC read is "an
            # internally generated value": taken as the written target (HYPOTHESIS).
            mode = self.regs[MODE] ^ MODE_X2
            return with_cc_field(mode, cc_field(mode) ^ 0x3F)
        if number >= 10:
            return 0  # registers 10-15 read 0 (DOC)
        if number == DELAY:
            # the four delay fields as written, the read-only "Bits" fields 3, 3, 2, 3
            # beside them (DOC: RDRAM, Delay 0x02; TEST ROM: nemu64-test rdram_regs
            # "Read more" reads 0x2B3B1A0B after the IPL3's write; era3-28)
            return (self.regs[DELAY] & DELAY_WRITABLE) | DELAY_BITS
        return self.regs[number]

    def write_reg(self, number: int, value: int) -> None:
        if number in (DEVICE_TYPE, DEVICE_MANUFACTURER) or number >= 10:
            return  # read-only (DOC)
        if number == MIN_INTERVAL:
            return  # only SpecFunc is writable: commands (refresh, powerdown) not modelled
        self.regs[number] = value & 0xFFFFFFFF


class RI:
    """The RDRAM Interface's registers (0x04700000; DOC: RDRAM Interface).

    Stored as written; RI_MODE's OP_MODE 0 resets the chips (its "continuous packets"
    mode makes every module enter reset after 272 BusClk cycles: the delay is not
    modelled, HYPOTHESIS). Power-on values: 0 (HYPOTHESIS: the wiki gives "-?" for
    RI_SELECT; a console's cold boot runs IPL3's RDRAM initialisation, which needs
    RI_SELECT 0)."""

    MODE, CONFIG, CURRENT_LOAD, SELECT, REFRESH, LATENCY, ERROR, BANK_STATUS = range(8)

    def __init__(self, rdram: Rdram) -> None:
        self.rdram = rdram
        self.regs = [0] * 8

    def read(self, offset: int) -> int:
        number = (offset >> 2) & 7  # mirrored every 0x20 (DOC: Memory map, mask 0x1FFFE0)
        if number == self.CURRENT_LOAD:
            # "unintended" read: bit 0 RI_ERROR ack, bits 1-2 one, bit 3 STOP_R, bit 4
            # TSEL[0] (DOC, TOVERIFY on the wiki)
            r = self.regs
            return (
                (r[self.ERROR] & 1)
                | 6
                | (((r[self.MODE] >> 3) & 1) << 3)
                | (((r[self.SELECT] >> 4) & 1) << 4)
            )
        return self.regs[number]

    def write(self, offset: int, value: int) -> None:
        number = (offset >> 2) & 7
        if number == self.CURRENT_LOAD:
            return  # loads the RAC's current control: nothing observable modelled
        self.regs[number] = value & 0xFFFFFFFF
        if number == self.MODE and value & 3 == 0:
            for chip in self.rdram.chips:
                chip.reset()
            self.rdram.remap()


class Rdram:
    """The chips in their Sin/Sout chain, mapped into the physical address space by their
    DeviceId, with the 9th-bit plane; the board's ``bus`` calls ``read``/``write``."""

    def __init__(self, size: int = 4 * MIB) -> None:
        if size not in (4 * MIB, 8 * MIB):
            raise ValueError("RDRAM is 4 or 8 MiB (machine row)")
        self.size = size
        self.chips = [Chip() for _ in range(size // CHIP_BYTES)]
        self.ri = RI(self)
        # page table: for each MiB below 0x03F00000, (chip, offset of that MiB in it) or None
        self.pages: list[tuple[Chip, int] | None] = [None] * (RDRAM_END // MIB)
        self.remap()

    # -- chain and mapping ---------------------------------------------------------------

    def _sin(self, index: int) -> bool:
        """A chip hears non-broadcast requests when every chip before it in the chain is
        enabled (DOC: "Only the closest device in the Sin/Sout chain will respond to a
        non-broadcast write. After each device has been enabled, the next device ...")."""
        return all(chip.enabled for chip in self.chips[:index])

    def remap(self) -> None:
        """Rebuild the page table: a MiB belongs to the first chip in chain order that
        hears requests, is enabled, and whose IdField matches (DOC: Id matching; the
        AddressSelect swap is not modelled: HYPOTHESIS, IPL3s leave it 0)."""
        pages: list[tuple[Chip, int] | None] = [None] * len(self.pages)
        for index, chip in enumerate(self.chips):
            if not (chip.enabled and self._sin(index)):
                continue
            base = chip.base_mib
            for half in (0, 1):
                mib = base + half
                if mib < len(pages) and pages[mib] is None:
                    pages[mib] = (chip, half * MIB)
        self.pages = pages

    def initialised(self) -> Rdram:
        """The state an IPL3 leaves (chips enabled at 0, 2, 4, 6 MiB, auto current control):
        for unit tests and harnesses that start after the boot, never for a boot."""
        for index, chip in enumerate(self.chips):
            chip.regs[DEVICE_ID] = (index * 2 & 0x3F) << 26
            chip.regs[MODE] = MODE_RESET | MODE_DE
        self.ri.regs[RI.SELECT] = 0x14  # DOC: IPL3 sets TSEL 1, RSEL 4
        self.remap()
        return self

    # -- memory --------------------------------------------------------------------------

    def locate(self, paddr: int) -> tuple[Chip, int] | None:
        """The chip and byte offset that answer ``paddr``, or None: no chip there (reads 0,
        writes ignored, no mirroring: DOC, RDRAM Interface > Accesses outside of mapped
        RDRAM chips)."""
        page = self.pages[paddr >> 20] if paddr < RDRAM_END else None
        if page is None:
            return None
        chip, base = page
        return chip, base + (paddr & (MIB - 1))

    def read(self, paddr: int, size: int) -> int:
        """``size`` bytes (1-8) as a big-endian integer. An access across a MiB edge, where
        another chip may answer, is split there: each chip gives the bytes at its own
        addresses (DOC: Id matching). The CPU and the DMA engines' aligned words never cross
        one; the AI's sample stream, a VI line, a PI DMA from a halfword address and an RDP
        pixel in a 32-bit image off a word address can."""
        room = MIB - (paddr & (MIB - 1))
        if size > room:
            rest = size - room
            return self.read(paddr, room) << (8 * rest) | self.read(paddr + room, rest)
        where = self.locate(paddr)
        if where is None:
            return 0
        chip, offset = where
        if not chip.transmits():
            return 0
        return int.from_bytes(chip.data[offset : offset + size], "big")

    def write(self, paddr: int, size: int, value: int) -> None:
        """A normal-mode write of ``size`` bytes, with the U18 rule for the 9th bits; split
        at a MiB edge as ``read`` (the edge is even: no halfword is parted)."""
        room = MIB - (paddr & (MIB - 1))
        if size > room:
            rest = size - room
            self.write(paddr, room, value >> (8 * rest))
            self.write(paddr + room, rest, value & ((1 << (8 * rest)) - 1))
            return
        where = self.locate(paddr)
        if where is None:
            return
        chip, offset = where
        data = value.to_bytes(size, "big")
        chip.data[offset : offset + size] = data
        hidden = chip.hidden
        for n in range(size):
            byte_offset = offset + n
            if byte_offset & 1:
                hidden[byte_offset] = data[n] & 1
            elif n + 1 < size:
                hidden[byte_offset] = data[n + 1] & 1  # the halfword's bit 0 (U18)
            else:
                hidden[byte_offset] = 0  # a lone even byte (U18)

    def read_hidden(self, paddr: int) -> int:
        where = self.locate(paddr)
        return 0 if where is None else where[0].hidden[where[1]]

    def write_hidden(self, paddr: int, bit: int) -> None:
        where = self.locate(paddr)
        if where is not None:
            where[0].hidden[where[1]] = bit & 1

    def load(self, paddr: int, data: bytes) -> None:
        """Bytes as a DMA would deposit them, through the chips' mapping (helpers and DMA
        engines; the 9th bits follow the normal-mode rule, halfword by halfword)."""
        for start in range(0, len(data), 8):
            chunk = data[start : start + 8]
            self.write(paddr + start, len(chunk), int.from_bytes(chunk, "big"))

    def dump(self, paddr: int, length: int) -> bytes:
        return b"".join(
            self.read(paddr + n, min(8, length - n)).to_bytes(min(8, length - n), "big")
            for n in range(0, length, 8)
        )

    # -- registers -----------------------------------------------------------------------

    def read_register(self, paddr: int, upper: bool) -> int:
        """A 32-bit read in the register window (0x03F00000-0x03F7FFFF). Odd registers need
        MI upper mode (DOC: "you need switch MI into Upper mode to correctly access odd
        registers"); without it the read returns 0 (HYPOTHESIS: the RCP takes the wrong
        half of the octbyte). Broadcast space is write-only: reads 0 (HYPOTHESIS)."""
        if paddr >= BROADCAST_BASE:
            return 0
        offset = paddr - REGS_BASE
        number = self._register_number(offset)
        if number & 1 and not upper and number < 128:
            return 0
        chip = self._addressed(offset, enabled_only=True)
        if chip is None:
            return 0
        if number == 128:
            return chip.row
        return chip.read_reg(number)

    def write_register(self, paddr: int, value: int) -> None:
        """A 32-bit write; writes reach odd registers in either mode (the 32-bit SysAD
        word is duplicated into both halves: DOC, MI_MODE's repeat table; libdragon's IPL3
        writes DeviceId, an odd register, in normal mode)."""
        if paddr >= BROADCAST_BASE:
            number = self._register_number(paddr - BROADCAST_BASE)
            for chip in self.chips:
                if number < 10:
                    chip.write_reg(number, value)
        else:
            offset = paddr - REGS_BASE
            number = self._register_number(offset)
            chip = self._addressed(offset, enabled_only=False)
            if chip is None or number >= 10:
                return
            chip.write_reg(number, value)
        self.remap()

    @staticmethod
    def _register_number(offset: int) -> int:
        """Registers mirror every 0x40 bytes; from 0x200 the Row register (DOC)."""
        within = offset & 0x3FF
        return 128 if within >= 0x200 else (within >> 2) & 0xF

    def _addressed(self, offset: int, *, enabled_only: bool) -> Chip | None:
        """The chip a non-broadcast register request reaches: the chip-id field is
        offset bits 19-10, in MiB (RCP version 2's 1 KiB stride: DOC, libdragon
        ``rdram.c``); writes reach a chip that hears requests even while disabled (that is
        how an IPL3 gives each chip its ID); reads need the chip enabled (DOC)."""
        mib = (offset >> 10) & 0x1FF
        for index, chip in enumerate(self.chips):
            if not self._sin(index):
                break
            if enabled_only and not chip.enabled:
                continue
            if device_id_mib(chip.regs[DEVICE_ID]) & ~1 == mib & ~1:
                return chip
        return None


__all__ = ["CHIP_BYTES", "Chip", "RI", "Rdram"]
