# SPDX-License-Identifier: MIT
"""The cartridge's PI-bus saves: SRAM and FlashRAM in PI domain 2 at 0x08000000 (M5). The
joybus saves (EEPROM, RTC) are in joybus.py.

Sources (DOC unless marked): n64brew: Cart Backup Hardware, Flash, Parallel Interface
(pinned revisions, CC BY-SA 4.0, facts only, tier 3). Both are PI devices
(``read16(address) -> int | None``, ``write16(address, value) -> bool``, pi.py).

The save type is cartridge metadata from the host (controllers-saves.md: the cartridge
does not say which it has); the board never guesses it.
"""

from __future__ import annotations

SAVE_BASE = 0x08000000


class Sram:
    """256 Kbit (32 KiB) battery SRAM, plain memory on the PI bus (DOC). Mirrors above
    32 KiB inside the domain-2 window: HYPOTHESIS (none: the device answers 32 KiB only;
    the 768 Kbit banked part, U14, is not modelled)."""

    def __init__(self, data: bytes | None = None, size: int = 0x8000) -> None:
        self.data = bytearray(data or bytes(size))

    def _offset(self, address: int) -> int | None:
        offset = (address & ~1) - SAVE_BASE
        return offset if 0 <= offset < len(self.data) else None

    def read16(self, address: int) -> int | None:
        offset = self._offset(address)
        if offset is None:
            return None
        return (self.data[offset] << 8) | self.data[offset + 1]

    def write16(self, address: int, value: int) -> bool:
        offset = self._offset(address)
        if offset is None:
            return False
        self.data[offset] = (value >> 8) & 0xFF
        self.data[offset + 1] = value & 0xFF
        return True


#: (manufacturer, device, word-addressed) per chip (DOC: Flash, Silicon ID table).
FLASH_CHIPS = {
    "MX29L0000": (0x00C2, 0x0000, True),
    "MX29L0001": (0x00C2, 0x0001, True),
    "MX29L1100": (0x00C2, 0x001E, True),
    "MX29L1101_A": (0x00C2, 0x001D, False),
    "MX29L1101_B": (0x00C2, 0x0084, False),
    "MX29L1101_C": (0x00C2, 0x008E, False),
    "MN63F8MPN": (0x0032, 0x00F1, False),
}

READ_ARRAY, STATUS, SILICON_ID, LOAD_PAGE = range(4)
WSM_READY, ERASE_OK, PROGRAM_OK, ERASE_BUSY, PROGRAM_BUSY = 0x80, 0x08, 0x04, 0x02, 0x01


class FlashRam:
    """1 Mbit FlashRAM: 8 sectors x 128 pages x 128 bytes; the command register (CIR) at
    flash offset 0x10000, written as 32 bits (DOC: Flash). Modes: read array (power-on),
    status, silicon ID, load page (the 128-byte page buffer, 0xFF after power-on and after
    each program). Commands: 0x3C chip erase setup, 0x4B sector erase setup (page in bits
    9-0), 0x78 erase (after a setup; ignored otherwise), 0xA5 program page (bits 9-0),
    0xB4 load page, 0xD2 status, 0xE1 silicon ID, 0xF0 read array. Erase and program
    switch to status mode (DOC).

    The default chip is the MN63F8MPN (byte-addressed, needs no double command writes:
    DOC), provisional. Not modelled (HYPOTHESIS, each a chip quirk the
    wiki gives as "WIP"): operation times (erase and program finish at once, status shows
    READY with the OK bit set), the double-write quirk of the Macronix parts, open-bus reads
    above offset 0x10000 in status and ID modes, the DMA wrap at a 256-page boundary, the
    MN63F8MPN's AND-only page-buffer writes (writes here store), the "clear status by
    writing 0" rule (the OK bits stay until the next operation).

    The PI moves halfwords: a CIR write arrives as two halfword writes at 0x08010000 and
    0x08010002; the command acts on the second (HYPOTHESIS: the PI's direct write is
    upper half then lower, pi.py)."""

    SIZE = 0x20000

    def __init__(self, data: bytes | None = None, chip: str = "MN63F8MPN") -> None:
        self.data = bytearray(data or b"\xff" * self.SIZE)
        self.manufacturer, self.device, self.word_addressed = FLASH_CHIPS[chip]
        self.mode = READ_ARRAY
        self.status = WSM_READY
        self.page = bytearray(b"\xff" * 128)
        self.erase_setup: tuple[str, int] | None = None
        self._cir_high = 0

    def _command(self, word: int) -> None:
        op = word >> 24
        page = word & 0x3FF
        if op == 0x3C:
            self.erase_setup = ("chip", 0)
        elif op == 0x4B:
            self.erase_setup = ("sector", page >> 7)
        elif op == 0x78:
            if self.erase_setup is not None:
                kind, sector = self.erase_setup
                if kind == "chip":
                    self.data[:] = b"\xff" * self.SIZE
                else:
                    self.data[sector * 0x4000 : (sector + 1) * 0x4000] = b"\xff" * 0x4000
                self.erase_setup = None
                self.status = WSM_READY | ERASE_OK
                self.mode = STATUS
        elif op == 0xA5:
            base = page * 128
            for n in range(128):
                self.data[base + n] &= self.page[n]  # programming clears bits (DOC)
            self.page[:] = b"\xff" * 128
            self.status = WSM_READY | PROGRAM_OK
            self.mode = STATUS
        elif op == 0xB4:
            self.mode = LOAD_PAGE
        elif op == 0xD2:
            self.mode = STATUS
        elif op == 0xE1:
            self.mode = SILICON_ID
        elif op == 0xF0:
            self.mode = READ_ARRAY

    def read16(self, address: int) -> int | None:
        offset = address - SAVE_BASE
        if not 0 <= offset < 0x20000:
            return None
        offset &= ~1
        if self.mode == READ_ARRAY:
            byte = offset * 2 if self.word_addressed else offset
            byte &= self.SIZE - 1
            return (self.data[byte] << 8) | self.data[byte + 1]
        if self.mode == STATUS:
            return self.status  # DOC: "00 ss" repeated
        if self.mode == SILICON_ID:
            ident = (0x11118001 << 32) | (self.manufacturer << 16) | self.device
            shift = 48 - 16 * ((offset >> 1) & 3)
            return (ident >> shift) & 0xFFFF
        if self.mode == LOAD_PAGE:
            n = offset & 0x7F
            return (self.page[n] << 8) | self.page[n + 1]
        return None

    def write16(self, address: int, value: int) -> bool:
        offset = address - SAVE_BASE
        if not 0 <= offset < 0x20000:
            return False
        if offset == 0x10000:
            self._cir_high = value & 0xFFFF
        elif offset == 0x10002:
            self._command((self._cir_high << 16) | (value & 0xFFFF))
        elif self.mode == LOAD_PAGE and offset < 0x10000:
            n = offset & 0x7E
            self.page[n] = (value >> 8) & 0xFF
            self.page[n + 1] = value & 0xFF
        return True


__all__ = ["FLASH_CHIPS", "FlashRam", "SAVE_BASE", "Sram"]
