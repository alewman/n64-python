# SPDX-License-Identifier: MIT
"""Register blocks whose behaviour comes in later milestones, kept as plain storage in M1 so
that boot code and test programs can write and read them: the SI and PIF RAM (M5), the AI
(M3), the DPS span-buffer test registers (0x04200000; the DPC command registers are the
RDP's interface since M4a: rdp/interface.py).

Sources: n64brew: Serial Interface, PIF-NUS, Audio Interface, Reality Display Processor/
Interface (pinned revisions, CC BY-SA 4.0, facts only, tier 3). What each block does here
is named; everything else is HYPOTHESIS until its milestone.
"""

from __future__ import annotations

PIF_ROM_BASE = 0x1FC00000
PIF_RAM_BASE = 0x1FC007C0


class RegisterFile:
    """``count`` 32-bit registers mirrored over the block; reads give what was written."""

    def __init__(self, name: str, count: int, reset: dict[int, int] | None = None) -> None:
        self.name = name
        self.regs = [0] * count
        for number, value in (reset or {}).items():
            self.regs[number] = value

    def read(self, offset: int) -> int:
        return self.regs[(offset >> 2) % len(self.regs)]

    def write(self, offset: int, value: int) -> None:
        self.regs[(offset >> 2) % len(self.regs)] = value & 0xFFFFFFFF


class SIPif:
    """The SI's registers and the PIF's 64 bytes of RAM, as M1 needs them.

    - PIF ROM (0x1FC00000-0x1FC007BF) reads 0: the board holds no firmware, and a console
      reads 0 there after the boot's lockout too (DOC: Memory map). The functional boot
      (boot.py) takes the place of IPL1-IPL2.
    - PIF RAM is plain storage, plus the boot-mode command bits in byte 0x3F: terminate
      boot (0x08), ROM lockout (0x10), the checksum commands (0x20, 0x40) are acknowledged
      by clearing their bit at once (DOC: the PIF "turns off the bit" when done; the delay
      is HYPOTHESIS). The joybus frame (0x01) and the 6105 challenge (0x02) are M5 and M7.
    - SI DMA and the SI interrupt are M5.
    """

    ACK = 0x08 | 0x10 | 0x20 | 0x40

    def __init__(self) -> None:
        self.ram = bytearray(64)
        self.si = RegisterFile("SI", 8)
        self.boot_terminated = False

    def read_ram(self, paddr: int) -> int:
        offset = paddr & 0x3C
        return int.from_bytes(self.ram[offset : offset + 4], "big")

    def write_ram(self, paddr: int, value: int) -> None:
        offset = paddr & 0x3C
        self.ram[offset : offset + 4] = (value & 0xFFFFFFFF).to_bytes(4, "big")
        command = self.ram[0x3F]
        if command & 0x08:
            self.boot_terminated = True
        self.ram[0x3F] = command & ~self.ACK


__all__ = ["PIF_RAM_BASE", "PIF_ROM_BASE", "RegisterFile", "SIPif"]
