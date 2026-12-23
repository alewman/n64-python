# SPDX-License-Identifier: MIT
"""Joybus devices: the controller and its paks (Controller Pak, Rumble Pak), the
cartridge's EEPROM (4 and 16 Kbit) and RTC (M5).

Sources (DOC unless marked): n64brew: Joybus Protocol, Controller, Controller Pak, Rumble
Pak (pinned revisions, CC BY-SA 4.0, facts only, tier 3); the button bit order (only an
image on the wiki: U11) from krom's ``Input/*/LIB/N64_INPUT.INC`` (PeterLemon/N64 7085543,
Unlicense; programs run on consoles by their author: TEST ROM, tier 3): A 0x8000, B 0x4000,
Z 0x2000, Start 0x1000, Up 0x0800, Down 0x0400, Left 0x0200, Right 0x0100, L 0x0020,
R 0x0010, C-Up 0x0008, C-Down 0x0004, C-Left 0x0002, C-Right 0x0001 in the first halfword;
RST is 0x0080 (DOC: the reset bit sits in the second byte's top bit; that 0x0040 is unused:
DOC "14 buttons" and the reset bit).

A device answers ``transact(tx: bytes, rx_len: int) -> bytes | None``: the reply bytes, or
None when it does not answer (unknown command: the PIF reports a timeout, DOC). A reply
shorter than ``rx_len`` is a timeout too; a longer one is cut (HYPOTHESIS: the PIF stops
reading at RX). ``reset()`` is the line reset (escape 0xFD or the TX reset flag; DOC: "the
exact behavior ... is currently unknown": here as command 0xFF's reset, HYPOTHESIS).

Saves are plain ``bytearray`` the host may load and keep (``data``).
"""

from __future__ import annotations

import time

BUTTONS = {
    "A": 0x8000, "B": 0x4000, "Z": 0x2000, "START": 0x1000,
    "UP": 0x0800, "DOWN": 0x0400, "LEFT": 0x0200, "RIGHT": 0x0100,
    "L": 0x0020, "R": 0x0010,
    "C_UP": 0x0008, "C_DOWN": 0x0004, "C_LEFT": 0x0002, "C_RIGHT": 0x0001,
}  # fmt: skip
RST = 0x0080

#: The address checksum's XOR values for address bits 15 down to 5 (DOC: Joybus Protocol,
#: "Address Checksum").
ADDRESS_XOR = (0x01, 0x1A, 0x0D, 0x1C, 0x0E, 0x07, 0x19, 0x16, 0x0B, 0x1F, 0x15)


def address_checksum(address: int) -> int:
    """The 5-bit checksum of the address's top 11 bits (DOC)."""
    checksum = 0
    for n, xor in enumerate(ADDRESS_XOR):
        if address & (1 << (15 - n)):
            checksum ^= xor
    return checksum


def data_crc(data: bytes) -> int:
    """CRC-8, polynomial 0x85, initial 0 (DOC: "a standard CRC8 function"), MSB first,
    no reflection and no final XOR (HYPOTHESIS: the conventions of "standard")."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x85) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


class ControllerPak:
    """32 KiB of battery SRAM at 0x0000-0x7FFF; writes above are ignored and reads give 0
    there (DOC: Controller Pak, OEM paks). The filesystem is software."""

    def __init__(self, data: bytes | None = None) -> None:
        self.data = bytearray(data or bytes(0x8000))

    def read32(self, address: int) -> bytes:
        if address < 0x8000:
            return bytes(self.data[address : address + 32])
        return bytes(32)

    def write32(self, address: int, block: bytes) -> None:
        if address < 0x8000:
            self.data[address : address + 32] = block


class RumblePak:
    """Writing 0x80 to 0x8000-0xBFFF unlocks it (reads 0x80 when unlocked, HYPOTHESIS: 0
    before); writes to 0xC000-0xFFFF start the motor with an odd value and stop it with an
    even one (DOC: Rumble Pak; the Joybus page places the motor elsewhere: C10, the Rumble
    Pak page taken, provisional)."""

    def __init__(self) -> None:
        self.unlocked = False
        self.motor = False

    def read32(self, address: int) -> bytes:
        if 0x8000 <= address < 0xC000:
            return bytes([0x80 if self.unlocked else 0] * 32)
        return bytes(32)

    def write32(self, address: int, block: bytes) -> None:
        if 0x8000 <= address < 0xC000:
            self.unlocked = block[-1] == 0x80
        elif address >= 0xC000:
            self.motor = bool(block[-1] & 1)


class Controller:
    """The standard controller: 14 buttons, RST and the stick (DOC: Joybus Protocol, 0x01),
    with an optional pak on its port."""

    IDENT = 0x0500

    def __init__(self, pak=None) -> None:
        self.buttons = 0
        self.x = 0
        self.y = 0
        self.pak = pak
        self._pak_new = pak is not None  # status 3 until the next Info (DOC)
        self._crc_error = False

    def insert(self, pak) -> None:
        self.pak = pak
        self._pak_new = pak is not None

    def press(self, *names: str) -> None:
        for name in names:
            self.buttons |= BUTTONS[name]

    def release(self, *names: str) -> None:
        for name in names:
            self.buttons &= ~BUTTONS[name]

    def reset(self) -> None:
        self.x = self.y = 0  # DOC: 0xFF recentres the stick

    def _status(self) -> int:
        if self.pak is None:
            value = 2
        elif self._pak_new:
            value = 3
            self._pak_new = False
        else:
            value = 1
        return value | (4 if self._crc_error else 0)

    def transact(self, tx: bytes, rx_len: int) -> bytes | None:
        command = tx[0]
        if command in (0x00, 0xFF):
            if command == 0xFF:
                self.reset()
            return bytes((self.IDENT >> 8, self.IDENT & 0xFF, self._status()))
        if command == 0x01:
            buttons = self.buttons
            x, y = self.x, self.y
            if buttons & BUTTONS["L"] and buttons & BUTTONS["R"] and buttons & BUTTONS["START"]:
                # DOC: L + R + Start sets RST, clears Start and recentres the stick
                buttons = (buttons & ~BUTTONS["START"]) | RST
                self.x = self.y = x = y = 0
            return bytes((buttons >> 8, buttons & 0xFF, x & 0xFF, y & 0xFF))
        if command in (0x02, 0x03) and len(tx) >= 3:
            word = (tx[1] << 8) | tx[2]
            address = word & 0xFFE0
            valid = address_checksum(address) == word & 0x1F
            self._crc_error = not valid  # HYPOTHESIS: the status bit tracks the address check
            usable = valid and self.pak is not None and not self._pak_new
            if command == 0x02:
                block = self.pak.read32(address) if usable else bytes(32)
                crc = data_crc(block)
                return block + bytes((crc if usable else crc ^ 0xFF,))
            block = bytes(tx[3:35]).ljust(32, b"\0")
            if usable:
                self.pak.write32(address, block)
            crc = data_crc(block)
            return bytes((crc if usable else crc ^ 0xFF,))
        return None


class Eeprom:
    """4 Kbit (64 blocks of 8) or 16 Kbit (256 blocks) EEPROM on the cartridge channel
    (DOC: Joybus Protocol 0x00, 0x04, 0x05). A 4 Kbit chip ignores the block number's top
    two bits (DOC). Writes finish in the background, up to 6 ms (DOC): the busy time here is
    the full 6 ms of joybus time (``now`` in seconds from the PIF; HYPOTHESIS: the exact
    duration), during which Info's status shows 0x80 and a write answers 0x80 and is
    dropped (DOC: "reply with 0x80 (busy)"; the drop: HYPOTHESIS)."""

    WRITE_SECONDS = 0.006

    def __init__(self, kbits: int = 4, data: bytes | None = None) -> None:
        if kbits not in (4, 16):
            raise ValueError("EEPROM is 4 or 16 Kbit")
        self.kbits = kbits
        self.size = 512 if kbits == 4 else 2048
        self.data = bytearray(data or bytes(self.size))
        self.busy_until = 0.0
        self.clock = lambda: 0.0  # the PIF sets it to the board's time in seconds

    def reset(self) -> None:
        pass

    def transact(self, tx: bytes, rx_len: int) -> bytes | None:
        command = tx[0]
        now = self.clock()
        busy = now < self.busy_until
        if command in (0x00, 0xFF):
            ident = 0x0080 if self.kbits == 4 else 0x00C0
            return bytes((ident >> 8, ident & 0xFF, 0x80 if busy else 0))
        if command == 0x04 and len(tx) >= 2:
            block = tx[1] & (0x3F if self.kbits == 4 else 0xFF)
            return bytes(self.data[8 * block : 8 * block + 8])
        if command == 0x05 and len(tx) >= 10:
            if busy:
                return b"\x80"
            block = tx[1] & (0x3F if self.kbits == 4 else 0xFF)
            self.data[8 * block : 8 * block + 8] = tx[2:10]
            self.busy_until = now + self.WRITE_SECONDS
            return b"\x00"
        return None


def _bcd(value: int) -> int:
    return ((value // 10) << 4) | (value % 10)


class Rtc:
    """The Animal Forest RTC (DOC: Joybus Protocol 0x06-0x08): ident 0x0010 and a status
    byte (0x80 stopped); block 0 control (write protect bits, stop bits), block 1 eight
    bytes of SRAM, block 2 the date and time in BCD, block 3 zeros; block numbers wrap
    within four. The time comes from the host's clock (``now`` returns a struct_time-like
    tuple; the board's default is a fixed date, so runs repeat: HYPOTHESIS-free host
    policy, not hardware); a write to block 2 (its write protection off) replaces the time
    with the eight bytes written, which then **stand still**: DOC says the block "updates
    once per second" while neither stop bit is set, so a console's clock would run on from
    them. Open (decisions.md, "The small N64 items"): a clock that runs on needs the host
    time of the write in the save state, a new format version. Which bits of block 0 read
    back is DOC (bytes 2, 3, 6, 7 read 0; byte 0 bits 7-2 read 0; byte 1 bits 6-3 and 0
    read 0)."""

    def __init__(self, now=None) -> None:
        self.control = bytearray(8)
        self.control[0] = 0x03  # write-protected after power-on (HYPOTHESIS)
        self.sram = bytearray(8)
        self.now = now or (lambda: (2001, 1, 1, 0, 0, 0, 1))  # year, month, day, h, m, s, weekday
        self.offset = None  # a time written: its eight bytes, kept as they are

    def stopped(self) -> bool:
        return bool(self.control[1] & 0x06)

    def status(self) -> int:
        return 0x80 if self.stopped() else 0

    def reset(self) -> None:
        pass

    def _time_block(self) -> bytes:
        if self.offset is not None:
            return bytes(self.offset)
        year, month, day, hour, minute, second, weekday = self.now()
        return bytes((_bcd(second), _bcd(minute), _bcd(hour) | 0x80, _bcd(day), weekday,
                      _bcd(month), _bcd(year % 100), 1 if year >= 2000 else 0))  # fmt: skip

    def transact(self, tx: bytes, rx_len: int) -> bytes | None:
        command = tx[0]
        if command == 0x06:
            return bytes((0x00, 0x10, self.status()))
        if command == 0x07 and len(tx) >= 2:
            block = tx[1] & 3
            if block == 0:
                data = bytes(self.control)
            elif block == 1:
                data = bytes(self.sram)
            elif block == 2:
                data = self._time_block()
            else:
                data = bytes(8)
            return data + bytes((self.status(),))
        if command == 0x08 and len(tx) >= 10:
            block = tx[1] & 3
            data = bytes(tx[2:10])
            if block == 0:
                c = bytearray(8)
                c[0] = data[0] & 0x03
                c[1] = data[1] & 0x86
                c[4] = data[4] & 0x7F
                c[5] = data[5] & 0x3F
                self.control = c
            elif block == 1 and not self.control[0] & 0x01:
                self.sram[:] = data
            elif block == 2 and not self.control[0] & 0x02:
                self.offset = data
            return bytes((self.status(),))
        return None


def host_clock():
    """The host's local time in the RTC's field order (for players; tests keep the default)."""
    t = time.localtime()
    return (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, (t.tm_wday + 1) % 7)


__all__ = [
    "BUTTONS", "Controller", "ControllerPak", "Eeprom", "Rtc", "RumblePak",
    "address_checksum", "data_crc", "host_clock",
]  # fmt: skip
