# SPDX-License-Identifier: MIT
"""The functional boot: what IPL1 and IPL2 leave behind, done directly (decision 5 B).

No Nintendo code is held, run or read here. The PIF ROM (IPL1 + IPL2) is replaced by its
observable effects; the cartridge's IPL3 is then executed by the core from DMEM, as on a
console, and is never inspected by the board (pif-cic-boot.md, "the firmware rule"). The
player-supplied PIF ROM path (``N64_PIF_ROM``) is M7 and becomes this module's judge.

The effects, each with its source:

1. **RCP quiet** (DOC: Initial Program Load, "IPL1 resets the console to a consistent
   reset state"; pif-cic-boot.md: "it stops the RSP, clears PI, VI and AI state"): the
   RSP halted, PI and VI as at power-on, the MI interrupts masked. In the board's
   power-on state these already hold (HYPOTHESIS that power-on and IPL1's reset agree).
2. **Boot information in PIF RAM 0x24-0x27** (DOC: PIF-NUS > Console startup, "PIF writes
   several booting information (including the two seeds) to the PIF-RAM word at offset
   0x24-0x27"): the bytes 00 00 seed seed for a cold boot of a CIC with IPL2 and IPL3 seed
   ``seed``. The layout of the first two bytes (reset type, version, 64DD) is OBSERVED in
   MAME 0.285 at the IPL3's entry (``scripts/mame_handover.py``: 0x00003F3F for 6102
   cartridges), tier 5.
3. **ROM lockout** (DOC: IPL2 "send command 0x10 to PIF, and PIF disables access to
   PIF-ROM"): PIF ROM reads 0 (the board has none to read in any case).
4. **PI domain 1 timing from header bytes 1-3** (DOC: IPL2 "reads the first 4 bytes of
   the header. Byte 1-3 in fact are expected to contain the (fastest) PI timings"):
   LAT = byte 3, PWD = byte 2, PGS = byte 1's low nibble, RLS = byte 1's bits 4-5. The
   split of byte 1 is OBSERVED (MAME 0.285 reads LAT 0x40, PWD 0x12, PGS 7, RLS 3 after
   IPL2 for the header 0x80371240), and matches the official values (DOC: LAT 0x40,
   PWD 0x12, PGS 7, RLS 3).
5. **The first 4 KiB of the cartridge in DMEM** (DOC: IPL3 "is executed out of RSP DMEM,
   which was loaded with the first 0x1000 bytes of the game cartridge"; IPL2 "proceeds
   reading the IPL3 into DMEM, one word at a time"). The board moves the words over the
   PI as IPL2 does; the IPL2 checksum check (the PIF halting a CPU whose IPL3 does not
   match its CIC) is not modelled: HYPOTHESIS that every cartridge run here is genuine.
   The wiki says both "offsets 0x40-0x1000" and "the first 0x1000 bytes": the header is
   copied too (C15, provisional).
6. **CPU state at the jump** (DOC for the meaning, OBSERVED in MAME 0.285 for the values):
   s3 = 0 (ROM type: cartridge), s4 = 1 (TV type: NTSC), s5 = 0 (reset type: cold),
   s6 = the IPL3 seed, s7 = 0 (version), sp = 0xA4001FF0 (the top of IMEM less 16),
   t3 = 0xA4000040 (the jump register); Status = 0x34000000 (CU0, CU1, FR); Config's
   writable bits from IPL1's 0x0006E463 (DOC: Initial Program Load, IPL1 segment 1: K0 = 3,
   kseg0 cached; BE; found by krom's COP0Register through vr4300-python rung 2). The other
   general registers hold what IPL2's code left in them (MAME shows checksum
   intermediates); they are 0 here: HYPOTHESIS that no IPL3 reads them before writing.
   The PC goes to 0xA4000040, the IPL3's first instruction in DMEM.

What is not done: RDRAM is left as at power-on (the chips disabled at ID 0, RI_SELECT 0),
because the IPL3 initialises it (DOC: RDRAM > Initialization Sequence). MAME 0.285 shows
RI_MODE 0x0E, RI_CONFIG 0x40, RI_SELECT 0x14 and RI_REFRESH 0x63634 at the IPL3's entry
(OBSERVED): its own power-on values, which make an IPL3 skip RDRAM initialisation; a
console's IPL1-2 is not known to write the RI (U9). ``preinit_rdram=True`` reproduces
MAME's state instead (a detector comparison mode, never the default).
"""

from __future__ import annotations

from .cartridge import ROM_BASE, Cartridge

IPL3_ENTRY = 0xFFFFFFFFA4000040
SP_BOOT = 0xFFFFFFFFA4001FF0
STATUS_BOOT = 0x34000000
CONFIG_BOOT = 0x0006E463  # IPL1's MTC0 Config (DOC); EC stays the core's (read-only)
CONFIG_WRITABLE = 0x0F00800F  # EP, BE, K0/CU (vr4300-python cp0.py)

# GPR numbers (MIPS ABI names)
T3, S3, S4, S5, S6, S7, SP = 11, 19, 20, 21, 22, 23, 29


def functional_boot(machine, cart: Cartridge, *, tv_type: int = 1, preinit_rdram: bool = False):
    """Leave ``machine`` (an ``N64``) as IPL1-IPL2 would, ready to run ``cart``'s IPL3."""
    board = machine.board
    cpu = machine.cpu
    # 2. boot information
    board.bus.pif.ram[0x24:0x28] = bytes((0, 0, cart.seed, cart.seed))
    # 4. PI domain 1 timing from the header
    pi = board.pi
    first = cart.header.pi_timing
    now = machine.now()
    pi.write(0x14, first & 0xFF, now)  # LAT: byte 3
    pi.write(0x18, (first >> 8) & 0xFF, now)  # PWD: byte 2
    pi.write(0x1C, (first >> 16) & 0xF, now)  # PGS: byte 1, low nibble
    pi.write(0x20, (first >> 20) & 0x3, now)  # RLS: byte 1, bits 4-5
    # 5. the cartridge's first 4 KiB into DMEM, word by word over the PI
    for offset in range(0, 0x1000, 4):
        board.sp.write_word(0x04000000 + offset, pi.direct_read(ROM_BASE + offset, now))
    # 6. CPU state
    cpu.gpr[S3] = 0
    cpu.gpr[S4] = tv_type
    cpu.gpr[S5] = 0
    cpu.gpr[S6] = cart.seed
    cpu.gpr[S7] = 0
    cpu.gpr[SP] = SP_BOOT
    cpu.gpr[T3] = IPL3_ENTRY
    cpu.cp0[12] = STATUS_BOOT
    cpu.cp0[16] = (cpu.cp0[16] & ~CONFIG_WRITABLE) | (CONFIG_BOOT & CONFIG_WRITABLE)
    cpu.pc = IPL3_ENTRY
    if preinit_rdram:
        board.rdram.initialised()
        ri = board.rdram.ri.regs
        ri[0], ri[1], ri[3], ri[4] = 0x0E, 0x40, 0x14, 0x63634  # OBSERVED, MAME 0.285


__all__ = ["IPL3_ENTRY", "functional_boot"]
