# SPDX-License-Identifier: MIT
"""The SI and the PIF's RAM side: SI DMA to and from PIF RAM, the SI interrupt, the
boot-mode command bits, and the joybus frame, parsed on command bit 0 and executed on a
64-byte read (M5; M1 kept PIF RAM as storage).

Sources (DOC unless marked): n64brew: Serial Interface, PIF-NUS ("RAM-based communication
protocol", "Joybus frame"), Memory map (pinned revisions, CC BY-SA 4.0, facts only, tier
3). The PIF's own SM5 firmware is Nintendo's and is never read (pif-cic-boot.md): this is
its observable behaviour as the wiki describes it.

- PIF ROM (0x000-0x7BF of the window): the player's PIF boot ROM when the machine was
  powered on with one (``N64.pif_boot``, R4; ``map_rom``), until the lockout command; 0
  otherwise (none held, and 0 after lockout: DOC). The bytes are run by the core and never
  inspected here (pif-cic-boot.md, "the firmware rule"). PIF RAM is the last 64 bytes,
  mirrored over the window (DOC: "they mirror across the whole area": the board answers
  only 0x1FC00000-0x1FC007FF, bus.py).
- SI_DRAM_ADDR; writing SI_PIF_AD_RD64B starts PIF RAM to RDRAM, the PIF first
  **executing** the parsed joybus frame; SI_PIF_AD_WR64B starts RDRAM to PIF RAM; after a
  DMA SI_DRAM_ADDR "points to the last word in RDRAM that was written to" (DOC: the
  start + 60, HYPOTHESIS for WR64B, which reads RDRAM); SI_STATUS: INTERRUPT (bit 12, a
  copy of the MI's), IO_BUSY (1, a direct write in progress), DMA_BUSY (0, a DMA or a direct
  write); any write to SI_STATUS acknowledges the interrupt. The SI interrupt fires when a
  DMA **or a direct write** finishes (DOC). WR4B and RD4B are "basically broken" (DOC):
  here they set the current-data latch, start a write (WR4B) of it to the last address
  read, and read as the latch (HYPOTHESIS beyond the wiki's sequence).
- The frame (DOC, PIF-NUS): command bit 0x01 seen after any write (DMA or direct) makes
  the PIF parse PIF RAM from byte 0: escape bytes 0x00 (skip a channel), 0xFD (reset the
  channel's line, then the next channel: the advance is HYPOTHESIS), 0xFE (end), 0xFF
  (nop); otherwise a handshake TX RX tt.. rr.. with TX and RX's low 6 bits, for channels
  0-4 in turn; a handshake that does not fit before the command byte ends parsing (that
  the command byte is the limit: HYPOTHESIS); bit 0x01 is then cleared. On RD64B each
  parsed handshake runs (TX bit 7: skip, nothing written; bit 6: reset the device first);
  RX's top bits are cleared, then set 0x80 when no device is on the channel and 0x40 on a
  timeout (no reply, or fewer bytes than RX); the reply is written over the RX space. The
  lengths are those in PIF RAM at that moment: a handshake the CPU has since made too long
  for the RAM is not run, and one with TX 0 sends nothing and times out (HYPOTHESIS, both).
  Channels 0-3 are the controller ports, 4 the cartridge (EEPROM, RTC).
- Boot mode (DOC: PIF-NUS > RAM-based communication protocol, R4): each bit is cleared
  when done. 0x08 terminate boot. 0x10 ROM lockout: the PIF ROM reads 0 from then on.
  0x20 acquire checksum: the 6 bytes at 0x32-0x37 are kept and cleared in PIF RAM, and bit
  0x80 is set ("set when the checksum has been read by PIF"). 0x40 run checksum: the kept
  bytes are compared with the checksum the CIC sent at power-on (``power_on``); a mismatch
  halts the CPU (DOC: "PIF simply halts the CPU", by the NMI line: here the machine
  freezes, ``halt``). With no checksum from a CIC (the functional boot, which performs
  IPL2's effects itself) 0x40 is only acknowledged. That the 6 bytes are compared in RAM
  order, most significant first as the table writes them, is HYPOTHESIS (every PIF boot in
  validation/run_pif_boot.py passes the check, which a wrong order would fail). Several
  bits at once are handled in the order 0x08, 0x10, 0x20, 0x40 (HYPOTHESIS).
- Run mode (DOC): 0x02, the CIC challenge: the 15 bytes at 0x30 are sent to the
  cartridge's CIC and its response written over them (cic.py: bit-inverted for every CIC
  but 6105/7105, whose answer is OBSERVED in ares: ``answer_6105``), and the bit cleared
  (HYPOTHESIS: the wiki does not say; ares leaves it set and answers again on every SI
  read). With no cartridge inserted the bit is left set (HYPOTHESIS).
- Power-on (DOC: PIF-NUS > Console startup; ``power_on``, the PIF boot only): the PIF
  receives the CIC's ID, seeds and checksum (cic.py), halts the CPU if the ID's region is
  not the console's, writes the boot information to 0x24-0x27 and leaves the command byte
  0. The boot word is 00 00 seed seed for a cold boot of a cartridge (the first two bytes
  OBSERVED in MAME 0.285, as boot.py; ares at ``6e67c8b`` puts its "os info" nibble in byte 0x25
  instead: the detectors disagree, HYPOTHESIS). The page says the PIF then sets bit 0x80 of
  the command byte "to signal VR4300 that the data is now available"; **not followed**: a
  PIF boot with 0x80 set at power-on never reaches the lockout (the CPU keeps reading the
  command byte, OBSERVED on this board running the player's ROM, 2026-12-12), MAME 0.285's
  first CPU read of the command word returns 0 (OBSERVED: its PIF RAM traffic, logged by
  its debugger's watchpoints), and ares's PIF (``6e67c8b``) writes the command byte 0 at this point
  (OBSERVED, ``ares/n64/pif/hle.cpp``, ISC). It is all done at once at power-on, before the
  CPU's first fetch (HYPOTHESIS: the page says IPL2 "assumes that the PIF has won the
  race"; the exchange's time on the wire is not modelled).

Timing (HYPOTHESIS, U5: no document gives an SI duration): the serial link runs at SI / 8
= 1.953125 MHz (DOC: Clock Timing), so a 64-byte transfer is 512 data bits plus 16 bits of
packet head, and a direct write 32 + 16 bits; a frame's execution adds, per handshake run,
4 us per bit sent and received ((TX + RX) x 8 bits plus the two stop bits) and 7 us between
them (DOC: the joybus bit times and the TX-to-RX delay of command flags 00). The data move
and the interrupt happen when the transfer ends; until then DMA_BUSY reads 1.
"""

from __future__ import annotations

from .mi import SI as MI_SI

PIF_ROM_BASE = 0x1FC00000
PIF_RAM_BASE = 0x1FC007C0

DRAM_ADDR, RD64B, WR4B, _UNUSED, WR64B, RD4B, STATUS = range(7)
UNITS_PER_SECOND = 187_500_000  # board time: half-PClocks of 93.75 MHz (DOC: Clock Timing)
SERIAL_HZ = 1_953_125
NEVER = 1 << 62


def _bits(count: int) -> int:
    return -(-count * UNITS_PER_SECOND // SERIAL_HZ)


def _microseconds(us: float) -> int:
    return int(us * UNITS_PER_SECOND / 1_000_000)


class CartridgeChannel:
    """Channel 4: the cartridge's joybus chips (an EEPROM, an RTC, both or neither), each
    answering its own commands (DOC: "the RTC does not respond to command 0")."""

    def __init__(self, *chips) -> None:
        self.chips = [chip for chip in chips if chip is not None]

    def reset(self) -> None:
        for chip in self.chips:
            chip.reset()

    def transact(self, tx: bytes, rx_len: int) -> bytes | None:
        for chip in self.chips:
            reply = chip.transact(tx, rx_len)
            if reply is not None:
                return reply
        return None


class PIF:
    """PIF RAM, the boot-mode bits, the joybus frame and the five channels; the PIF ROM
    while it is mapped, and the CIC's boot exchange (R4)."""

    BOOT_ACK = 0x08 | 0x10 | 0x20 | 0x40
    ROM_SIZE = 0x7C0  # DOC: 1984 bytes, 0x1FC00000-0x1FC007BF

    def __init__(self) -> None:
        self.ram = bytearray(64)
        self.boot_terminated = False
        self.channels: list = [None] * 5
        self.handshakes: list[tuple[int, int, bool]] = []  # (channel, offset, reset first)
        self.clock = lambda: 0.0  # seconds of board time, for devices that keep time
        self.cic = None  # the cartridge's CIC (cic.CIC), wired by N64.insert
        self.rom: bytes | None = None  # the PIF ROM while mapped (until lockout)
        self.received = b""  # the IPL2 checksum the CIC sent, until command 0x40
        self.acquired = b""  # the checksum the CPU wrote, from command 0x20 to 0x40
        self.halt: str | None = None  # why the PIF halted the CPU, once it has

    def map_rom(self, image: bytes) -> None:
        """Map the player's PIF boot ROM (its first 1984 bytes) until lockout."""
        if len(image) < self.ROM_SIZE:
            raise ValueError(f"a PIF boot ROM is {self.ROM_SIZE} bytes, not {len(image)}")
        self.rom = bytes(image[: self.ROM_SIZE])

    def rom_word(self, offset: int) -> int:
        """The PIF ROM's word at ``offset`` (0 when none is mapped: after lockout)."""
        if self.rom is None:
            return 0
        offset &= 0x7FC
        return int.from_bytes(self.rom[offset : offset + 4], "big")

    def power_on(self, region: str) -> None:
        """The PIF's side of power-on (module docstring): the CIC's exchange, the region
        check, the boot word and bit 0x80."""
        from .cic import receive

        if self.cic is None:
            self._halt("PIF: no CIC answered at power-on")
            return
        ident, _ipl2_seed, ipl3_seed, checksum = receive(self.cic.boot_stream())
        if (ident >> 2) & 1 != (1 if region == "PAL" else 0):
            self._halt("PIF: the CIC's region is not the console's")
            return
        self.received = checksum
        self.ram[0x24:0x28] = bytes((0, 0, ipl3_seed, ipl3_seed))
        self.ram[0x3F] = 0  # not the page's 0x80 (module docstring)

    def _halt(self, reason: str) -> None:
        self.halt = reason

    def _halt_now(self, reason: str) -> None:
        """Halt the CPU inside the bus request that caused it."""
        from .bus import Freeze

        self.halt = reason
        raise Freeze(reason, PIF_RAM_BASE + 0x3C)

    def plug(self, port: int, device) -> None:
        self.channels[port] = device
        if hasattr(device, "clock"):
            device.clock = self.clock
        for chip in getattr(device, "chips", ()):
            if hasattr(chip, "clock"):
                chip.clock = self.clock

    def read_word(self, offset: int) -> int:
        offset &= 0x3C
        return int.from_bytes(self.ram[offset : offset + 4], "big")

    def write_word(self, offset: int, value: int) -> None:
        offset &= 0x3C
        self.ram[offset : offset + 4] = (value & 0xFFFFFFFF).to_bytes(4, "big")
        self.command()

    def write_block(self, data: bytes) -> None:
        self.ram[:] = data[:64].ljust(64, b"\0")
        self.command()

    def command(self) -> None:
        """React to the command byte (DOC: the PIF watches it and clears what it did)."""
        ram = self.ram
        command = ram[0x3F]
        if command & 0x08:
            self.boot_terminated = True
        if command & 0x10:
            self.rom = None  # lockout (DOC)
        if command & 0x20:  # acquire checksum (DOC)
            self.acquired = bytes(ram[0x32:0x38])
            ram[0x32:0x38] = bytes(6)
            command |= 0x80
        if command & 0x40:  # run checksum (DOC)
            acquired, self.acquired = self.acquired, b""
            received, self.received = self.received, b""
            if received and acquired != received:
                ram[0x3F] = command & ~self.BOOT_ACK
                self._halt_now("PIF: the IPL2 checksum is not the CIC's")
        if command & 0x01:
            self.parse()
            command &= ~0x01
        if command & 0x02 and self.cic is not None:  # the CIC challenge (DOC; cic.py)
            response = self.cic.challenge(bytes(ram[0x30:0x3F]))
            if response is not None:
                ram[0x30:0x3F] = response
                command &= ~0x02
        ram[0x3F] = command & ~self.BOOT_ACK

    def parse(self) -> None:
        ram = self.ram
        self.handshakes = []
        channel = 0
        p = 0
        while channel < 5 and p < 0x3F:
            byte = ram[p]
            if byte == 0x00:
                channel += 1
                p += 1
            elif byte == 0xFD:
                self.handshakes.append((channel, -1, True))
                channel += 1
                p += 1
            elif byte == 0xFE:
                break
            elif byte == 0xFF:
                p += 1
            else:
                if p + 1 >= 0x3F:
                    break
                tx, rx = byte & 0x3F, ram[p + 1] & 0x3F
                if p + 2 + tx + rx > 0x3F:
                    break
                self.handshakes.append((channel, p, False))
                channel += 1
                p += 2 + tx + rx

    def execute(self) -> int:
        """Run the parsed handshakes; the joybus time they took, in microseconds."""
        ram = self.ram
        spent = 0.0
        for channel, p, line_reset in reversed(self.handshakes):  # DOC: 4 down to 0
            device = self.channels[channel]
            if line_reset:
                if device is not None:
                    device.reset()
                spent += 1000.0  # DOC: the line held low for 1 ms
                continue
            tx_byte = ram[p]
            if tx_byte & 0x80:
                continue  # skip: nothing written (DOC)
            # the lengths are read again now, and the CPU may have rewritten them since the
            # parse (DOC: only the handshakes' addresses are kept). One that no longer fits
            # before the command byte is not run, as the parse would have dropped it (DOC
            # for the parse; HYPOTHESIS here): nothing is written past PIF RAM
            tx, rx = tx_byte & 0x3F, ram[p + 1] & 0x3F
            if p + 2 + tx + rx > 0x3F:
                continue
            if tx_byte & 0x40 and device is not None:
                device.reset()
            ram[p + 1] = rx  # top bits cleared, then the error flags (DOC)
            data = bytes(ram[p + 2 : p + 2 + tx])
            spent += 4.0 * (8 * tx + 1) + 7.0
            if device is None:
                ram[p + 1] |= 0x80
                continue
            # TX 0 (0x40: a reset and nothing sent; DOC gives 1-63 as the valid lengths): no
            # command reaches the device, so nothing answers (HYPOTHESIS: a timeout)
            reply = device.transact(data, rx) if tx else None
            if reply is None or len(reply) < rx:
                ram[p + 1] |= 0x40
                spent += 62.5  # DOC: the device's reply window
                continue
            reply = reply[:rx]
            ram[p + 2 + tx : p + 2 + tx + rx] = reply
            spent += 4.0 * (8 * rx + 1)
        return int(spent)


class SI:
    """The SI's registers and DMA (module docstring)."""

    def __init__(self, pif: PIF, rdram, mi) -> None:
        self.pif = pif
        self.rdram = rdram
        self.mi = mi
        self.dram_addr = 0
        self.latch = 0  # the "current data" word
        self.last_address = 0  # the "current address" (bits 10-2 of the last PIF access)
        self.pending = None  # (kind, end time)
        self.io_busy = False
        self.next_event = NEVER
        self.wake = lambda when: None  # the board's scheduler (machine.py)

    def busy(self, now: int) -> bool:
        self.update(now)
        return self.pending is not None

    def _begin(self, kind: str, duration: int, now: int) -> None:
        self.pending = (kind, now + duration)
        self.next_event = now + duration
        self.wake(self.next_event)

    def update(self, now: int) -> None:
        if self.pending is None or now < self.pending[1]:
            return
        self._finish()

    def _finish(self) -> None:
        kind, _ = self.pending
        self.pending = None
        self.io_busy = False
        self.next_event = NEVER
        if kind == "rd64b":
            self.rdram.load(self.dram_addr & 0xFFFFF8, bytes(self.pif.ram))
            self.dram_addr = (self.dram_addr + 60) & 0xFFFFFF
        elif kind == "wr64b":
            self.pif.write_block(self.rdram.dump(self.dram_addr & 0xFFFFF8, 64))
            self.dram_addr = (self.dram_addr + 60) & 0xFFFFFF
        self.mi.raise_(MI_SI)

    def read(self, offset: int, now: int) -> int:
        self.update(now)
        number = (offset >> 2) & 7
        if number == DRAM_ADDR:
            return self.dram_addr
        if number == STATUS:
            busy = self.pending is not None
            value = int(busy) | (int(self.io_busy) << 1)
            if self.mi.interrupt & MI_SI:
                value |= 1 << 12
            return value
        if number in (WR4B, RD4B):
            return self.latch
        return 0

    def write(self, offset: int, value: int, now: int) -> None:
        self.update(now)
        number = (offset >> 2) & 7
        if number == DRAM_ADDR:
            self.dram_addr = value & 0xFFFFFF
        elif number == RD64B:
            if self.pending is not None:
                return  # DOC: overlapping requests set DMA_ERROR (not modelled: HYPOTHESIS)
            spent = self.pif.execute()
            self._begin("rd64b", _bits(512 + 16) + _microseconds(spent), now)
        elif number == WR64B:
            if self.pending is not None:
                return
            self._begin("wr64b", _bits(512 + 16), now)
        elif number == WR4B:
            if self.pending is not None:
                self._finish()  # as a direct write: the transfer under way is not lost
            self.latch = value & 0xFFFFFFFF
            self.pif.write_word(self.last_address, self.latch)
            self._begin("io", _bits(32 + 16), now)
        elif number == RD4B:
            self.latch = self.pif.read_word(self.last_address)
        elif number == STATUS:
            self.mi.lower(MI_SI)  # DOC: any write acknowledges the interrupt

    # -- the CPU's direct accesses to the PIF window -------------------------------------

    def direct_read(self, paddr: int, now: int) -> int:
        self.update(now)
        self.last_address = paddr & 0x7FC
        if paddr & 0x7FF >= 0x7C0:
            self.latch = self.pif.read_word(paddr)
            return self.latch
        return self.pif.rom_word(paddr)  # PIF ROM: 0 when none is mapped, or after lockout

    def direct_write(self, paddr: int, value: int, now: int) -> None:
        self.update(now)
        self.last_address = paddr & 0x7FC
        self.latch = value & 0xFFFFFFFF
        if self.pending is not None:
            self._finish()  # HYPOTHESIS: a write during a transfer waits for it (not timed)
        if paddr & 0x7FF >= 0x7C0:
            self.pif.write_word(paddr, value)
        # a direct write is a serial packet that ends with the SI interrupt (DOC)
        self.io_busy = True
        self._begin("io", _bits(32 + 16), now)


__all__ = ["PIF", "PIF_RAM_BASE", "PIF_ROM_BASE", "SI", "CartridgeChannel"]
