<!-- SPDX-License-Identifier: MIT -->
# Start here: the Nintendo 64 as a board

Written in Phase 0, 2026-11-25, before the build; what is built since is in
[status.md](status.md). Evidence tags as the charter's; "n64brew: Page" means the pinned
revision of that wiki page (`scripts/pinned_wiki.json`, CC BY-SA 4.0, facts only, tier 3).

## The machine

| Part | What it is | Where it lives in the family |
| --- | --- | --- |
| VR4300 (NEC, MIPS III, 93.75 MHz) | the CPU, with caches, TLB, FPU | **vr4300-python** (core, pinned in `pyproject.toml`) |
| RCP (one chip, 62.5 MHz) | the RSP, the RDP and the interfaces | |
| - RSP | a MIPS-subset scalar unit plus an 8-lane 16-bit vector unit, 4 KB IMEM, 4 KB DMEM | **rsp-python** (core since 2026-12-04, pinned in `pyproject.toml`: it is a CPU) |
| - RDP | the rasteriser, texture unit, combiner, blender, 4 KB TMEM | board package `rdp` (one machine uses it) |
| - MI, PI, SI, AI, VI, RI | interrupt controller; cartridge bus; PIF link; audio DMA; video scan-out; RDRAM interface | board packages |
| RDRAM | 4 MiB (+4 MiB Expansion Pak), 9-bit bytes | board |
| PIF (Sharp SM5 MCU) + PIF ROM | boot ROM (IPL1, IPL2), joybus master, reset, the CIC partner | board (firmware never shipped: pif-cic-boot.md) |
| CIC (Sharp SM5, on the cartridge) | boot security; 6105 challenge | board (functional) |
| Cartridge | ROM (PI domain 1), SRAM/FlashRAM (domain 2), EEPROM/RTC (joybus) | board (`cartridge`, `saves`) |
| Controllers and paks | joybus devices | board (`joybus`) |
| Video DAC, audio DAC | analogue stages | not modelled (outputs are digital pixels and samples) |

Clocks (n64brew: Clock Timing, from datasheets and a schematic, DOC): crystal X2 =
14.7058823529 MHz; RCLK = x17 = 250 MHz (Rambus); MClock = RCLK/4 = **62.5 MHz** (RCP, RSP,
RDP, SysAD); VR4300 = MClock x 1.5 = **93.75 MHz**; SI = MClock/4; PIF/cartridge serial =
SI/8 = 1.953 MHz. Crystal X1 is per region (4 x the colour subcarrier) and gives the video
clock VCLK = X1 x 17/5 (NTSC 48.681818 MHz, MPAL 48.628322) or x 14/5 (PAL 49.656530).

**Two clock trees.** VI and AI run on VCLK, unrelated to MClock: the board keeps time in
MClock units for the digital side and converts VCLK events exactly (rational arithmetic on
the crystal ratio), so a frame's line timing does not drift.

## The machine table (rows, not modes)

NTSC (USA/Japan), PAL, MPAL (Brazil): differ in X1, VI timing registers, the PIF ROM, and the
CIC region. Memory: 4 MiB (Jumper Pak) or 8 MiB (Expansion Pak). Revisions: early VR4300
(PRId 0x0B10, the multiplication bug) or later (0x0B22); MI_VERSION 0x02020102 on most.
iQue Player, 64DD and Aleck64 are separate boards later, if ever (handoff Open decisions).

## Read next

1. [memory-map.md](memory-map.md): the physical map and how each region answers (freezes,
   open bus, posted writes).
2. [interfaces.md](interfaces.md): MI, PI, SI, AI, VI, RI/RDRAM.
3. [rsp.md](rsp.md) (and `../rsp-python/docs/`), [rdp.md](rdp.md).
4. [pif-cic-boot.md](pif-cic-boot.md), [controllers-saves.md](controllers-saves.md).
5. [domains-and-speed.md](domains-and-speed.md): the domains, the arithmetic, what Python
   can and cannot be here. **Read this before planning anything that runs a game.**
6. [census.md](census.md), [validation.md](validation.md), [mame-oracle.md](mame-oracle.md),
   [sources-n64.md](sources-n64.md).
7. [handoff-brief.md](handoff-brief.md).
