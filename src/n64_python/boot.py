# SPDX-License-Identifier: MIT
"""The functional boot: what IPL1 and IPL2 leave behind, done directly (decision 5 B).

No Nintendo code is held, run or read here. The PIF ROM (IPL1 + IPL2) is replaced by its
observable effects; the cartridge's IPL3 is then executed by the core from DMEM, as on a
console, and is never inspected by the board (pif-cic-boot.md, "the firmware rule"). The
PIF boot (``N64.pif_boot``, R4: the player's PIF boot ROM run on the core) is this
module's judge: validation/run_pif_boot.py compares the two at the IPL3's first
instruction and at the game's. A 6105/7105 IPL3 needs ``ra`` as IPL2 leaves it (effect
6); with it, 6105 cartridges boot functionally too (Aubrey, 2026-12-12).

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
5. **The IPL3, cartridge bytes 0x40-0xFFF, at DMEM 0x40-0xFFF** (DOC: IPL2 "loads IPL3
   from the ROM (offsets 0x40-0x1000)", "proceeds reading the IPL3 into DMEM, one word at
   a time"). The board moves the words over the PI as IPL2 does; the IPL2 checksum check
   (the PIF halting a CPU whose IPL3 does not match its CIC) is modelled only in the PIF
   boot (``N64.pif_boot``, pif.py): HYPOTHESIS here that every cartridge run is genuine.
   The wiki also says the IPL3 page's "the first 0x1000 bytes"; until R4 the header was
   copied too (C15). Settled by the PIF boot (validation/run_pif_boot.py, 2026-12-12): the
   real IPL2 leaves DMEM 0x000-0x03F as it was (zero from power-on) on all eight cases,
   five CICs, and the states at the game's entry are equal either way (the IPL3 clears
   DMEM). OBSERVED, on this board running the player's PIF boot ROM.
6. **CPU state at the jump** (DOC for the meaning, OBSERVED in MAME 0.285 for the values):
   s3 = 0 (ROM type: cartridge), s4 = 1 (TV type: NTSC), s5 = 0 (reset type: cold),
   s6 = the IPL3 seed, s7 = 0 (version), sp = 0xA4001FF0 (the top of IMEM less 16),
   t3 = 0xA4000040 (the jump register); Status = 0x34000000 (CU0, CU1, FR); Config's
   writable bits from IPL1's 0x0006E463 (DOC: Initial Program Load, IPL1 segment 1: K0 = 3,
   kseg0 cached; BE; found by krom's COP0Register through vr4300-python rung 2). The other
   general registers hold what IPL2's code left in them (MAME shows checksum
   intermediates); they are 0 here, but ``ra``: HYPOTHESIS that no IPL3 reads the others
   before writing. The PC goes to 0xA4000040, the IPL3's first instruction in DMEM.

   ``ra`` (OBSERVED, 2026-12-12; Aubrey's ruling of that day lets this one IPL2 register
   enter the functional boot, as ``sp`` already had): a 6105/7105 IPL3 reads it before
   writing it (without it, a reserved-instruction exception at DMEM 0x84). Observed by
   running the player's PIF boot ROM on this board (``N64.pif_boot``; validation/
   run_pif_boot.py records it at the IPL3's first instruction), never by reading the ROM:
   with MAME's NTSC set (``n64.zip`` ``pifntsc.bin``) ``ra`` = 0xFFFFFFFFA4001550 on 15
   cartridges and test ROMs of every CIC (6101 Star Fox 64; 6102 Dillon's basic, krom's
   CPUADD, nemu64-test with libdragon's IPL3, Super Mario 64; 6103 Banjo-Kazooie,
   Excitebike 64, Kirby 64 (USA), Hoshi no Kirby 64 (Japan); 6105 Ocarina of Time,
   Majora's Mask, Banjo-Tooie, Donkey Kong 64, Jet Force Gemini (all USA); 6106 F-Zero X);
   MAME 0.285's own handover agrees on its six (tests/mame_traces: 6101, 6102, 6103,
   6105, 6106). With
   the PAL set (``n64pal.zip`` ``pifpal.bin``) ``ra`` = 0xFFFFFFFFA4001554 on 4 PAL
   cartridges (7105 Ocarina of Time, Majora's Mask, Banjo-Tooie (Europe); 7103 Excitebike
   64 (Europe)). So the value follows the console's region (its PIF ROM), not the CIC;
   it is set for every CIC (it is what IPL2 leaves for all). MPAL: no PIF ROM was run
   (none in MAME's sets), the NTSC value is taken (HYPOTHESIS).

**What the functional boot cannot give: IMEM as IPL1-IPL2 leave it** (DOC: Initial Program
Load, IPL1 "moves the remaining bytes of the PIF ROM, that is IPL2, into the RSP's IMEM").
Firmware bytes, so never placed here; IMEM stays zero. A 6105/7105 IPL3 starts the RSP on
what IMEM holds (OBSERVED on this board's PIF boot and in ares v148, never read: the RSP's
COP0 traffic and registers only), and the RSP leaves registers a game may check: Ocarina of
Time's boot microcode does (decisions.md, "The 6105 boot check and the PI's DMA time"), and
after a functional boot it fails the check and writes 8 bytes of DMEM over RDRAM about once
in 128 graphics tasks. **6105/7105 cartridges are run with the PIF boot** (``N64.pif_boot``,
validation/run_cart.py ``--pif-boot``).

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
#: ``ra`` as IPL2 leaves it, by the console's region (effect 6: OBSERVED on the PIF boot,
#: the same for every CIC; MPAL takes NTSC's, HYPOTHESIS)
RA_BOOT = {"NTSC": 0xFFFFFFFFA4001550, "PAL": 0xFFFFFFFFA4001554}

# GPR numbers (MIPS ABI names)
T3, S3, S4, S5, S6, S7, SP, RA = 11, 19, 20, 21, 22, 23, 29, 31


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
    # 5. the IPL3 (cartridge 0x40-0xFFF) into DMEM, word by word over the PI
    for offset in range(0x40, 0x1000, 4):
        board.sp.write_word(0x04000000 + offset, pi.direct_read(ROM_BASE + offset, now))
    # 6. CPU state
    cpu.gpr[S3] = 0
    cpu.gpr[S4] = tv_type
    cpu.gpr[S5] = 0
    cpu.gpr[S6] = cart.seed
    cpu.gpr[S7] = 0
    cpu.gpr[SP] = SP_BOOT
    cpu.gpr[T3] = IPL3_ENTRY
    cpu.gpr[RA] = RA_BOOT.get(machine.row.region, RA_BOOT["NTSC"])
    cpu.cp0[12] = STATUS_BOOT
    cpu.cp0[16] = (cpu.cp0[16] & ~CONFIG_WRITABLE) | (CONFIG_BOOT & CONFIG_WRITABLE)
    cpu.pc = IPL3_ENTRY
    if preinit_rdram:
        board.rdram.initialised()
        ri = board.rdram.ri.regs
        ri[0], ri[1], ri[3], ri[4] = 0x0E, 0x40, 0x14, 0x63634  # OBSERVED, MAME 0.285


__all__ = ["IPL3_ENTRY", "RA_BOOT", "functional_boot"]
