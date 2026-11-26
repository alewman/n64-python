<!-- SPDX-License-Identifier: MIT -->
# Validation: the board's oracles and its milestones

Tiers (Phase 0 rules): 1 hardware-captured > 2 manufacturer documents > 3 community documents
and tests that pass on real hardware > 4 HDL > 5 emulators. A detector is never a judge.

**No tier-1 oracle exists that we hold** for any part of the N64: no die models, no captures
of our own, no console. The nearest are hardware dumps published by others (rasky's PI DMA
dumps, n64brew's logic-analyser captures of the CIC exchange, krom's screen photographs):
tier 1 data, but taken by others, so we cite them as "MEASURED by their author".

| Oracle | Tier | Licence | Pin | Decides | Cannot decide |
| --- | --- | --- | --- | --- | --- |
| n64brew wiki (50 pages) | 3 | CC BY-SA 4.0: facts only | `scripts/pinned_wiki.json` revisions | register maps, protocols, errata it reports | its "?"/TOVERIFY items; uncited claims stay HYPOTHESIS |
| Nintendo/SGI SDK documents (RDP Command Summary, RSP Programmer's Guide, programming manual), on ultra64.ca | 2 | Nintendo's copyright, leaked: facts only, cite page | not fetched (links hidden behind scripts) | command formats as designed | hardware errata |
| n64_pi_dma_test (rasky) hardware dumps | 1 (others' capture) / 3 | none stated: run only, dumps read as data | `fea460b` | every PI DMA alignment/length/page case, timings | RDRAM-to-cart, page-size effects |
| nemu64-test (thelemmy), n64-systemtest (lemmy-64) | 3 | MIT | `9a8b9f7`, `196f542` | 1,125 tests; for the board: RSP 243, rsp_timing 4, sp_memory 23, cart_memory 23, pif_memory 9, rdram 10, mi 5, rdp 7, startup 2 | built from source only (not built tonight) |
| krom (PeterLemon/N64): RSPTest, RDPTest, RDRAMTest, Interrupt, PI DMA | 3 | Unlicense | `7085543` | results on screen, hardware photos | needs the VI picture |
| libdragon `tests/` and `boot/` | 3 | Unlicense | `e356bf3` | rdpq/RSP/joybus tests run on hardware by its developers; the open IPL3 | its expectations for corner cases are libdragon's |
| tex_sampling_rom, mimi, n64_controller_test, SaveTest-N64, n64memtest | 3 | MIT, MIT, MIT, Unlicense, Unlicense | see `scripts/pinned_repos.json` | texture sampling, controllers, save detection, RDRAM | |
| rsp-ruination (Dillonb) | 3 | none stated: run only | `511b838` | RSP vector torture | |
| Nintendo test programs in No-Intro ("Nintendo 64 Test Cartridge", "64GB Checker", controller testers) | 3 (Nintendo's own) | Nintendo's: run in place, never copied or read | `$NO_INTRO_DIR` | their screens' verdicts | |
| parallel-rdp | 5 | MIT | `1cecd04` | per-pixel RDP detector | nothing alone |
| ares `ares/n64` | 5 | ISC | `6e67c8b` | detector for every block | not independent of parallel-rdp for the RDP |
| cen64 (ai, pi, si, vi, ri, rsp, bus) | 5 | BSD-3-Clause; its `rdp/` (angrylion's) not fetched | `e0641c8` | detector | |
| MAME 0.285 `n64` | 5 | closed box | `/usr/games/mame` | register traces (vr4300-python mame-oracle.md) | timing (1 cycle per instruction) |
| angrylion-rdp-plus | 5 | MAME non-commercial licence: closed box, never fetched into an MIT repo | `9c8b9ed` (recorded only) | | |
| mupen64plus, gopher64, simple64, Project64, MiSTer N64 (tier 4), r64emu, dgb-n64 | 4-5 | GPL (or no licence: dgb-n64): closed boxes, never read | not pinned | | |

## Milestones, each with its exit test

| M | Content | Exit test |
| --- | --- | --- |
| M1 | the bus responder (memory-map.md, incl. freezes and open bus), RDRAM with the 9th bit, PI serving a ROM (DMA and direct, the measured corners), MI, a functional boot (HLE IPL1-2, real IPL3 or libdragon's), a frame-buffer reader | vr4300-python rungs 1-2 pass through it; n64_pi_dma_test's dumps reproduced exactly; nemu64-test `cart_memory`, `rdram`, `mi`, `startup` |
| M2 | SP interface, IMEM/DMEM, SP DMA; rsp-python's scalar then vector unit | krom RSPTest; nemu64-test `rsp` (243), `sp_memory`, `rsp_timing`; rsp-ruination |
| M3 | VI (scan-out with the filters) and AI | krom's VI-dependent tests against their photos; the VI errata as test cases |
| M4 | RDP: fill and copy first, then 1-cycle, 2-cycle, textures, coverage, Z | krom RDPTest photos; tex_sampling_rom; libdragon rdpq tests; nemu64-test `rdp`; parallel-rdp as detector on the same command lists |
| M5 | SI, PIF RAM, joybus: controllers, paks, EEPROM, RTC; FlashRAM and SRAM | mimi, n64_controller_test, SaveTest-N64; nemu64-test `pif_memory` |
| M6 | timing across domains: interrupt latency, DMA durations, RDP and RSP cycle counts | nemu64-test `timing`/`rsp_timing` and the `cycle` feature build; PI timing dumps |
| M7 | the real boot from a player-supplied PIF ROM; the CIC exchange; commercial cartridges as short slices from Rust save states | first frames of a curated set (pixel compare against the Rust tier and detectors) |

The **gate** before any Rust tier: every M1-M6 judge listed, plus a curated slice list (no
sweep) agreed when M7 begins.

## What no judge decides

The RCP's RDRAM arbitration order between simultaneous requesters (U1); the exact
cycle-level overlap inside the RDP pipeline beyond the wiki's tables; the 6105 challenge
algorithm without excluded sources (U10); the VI's analogue output and the AI's DAC.
