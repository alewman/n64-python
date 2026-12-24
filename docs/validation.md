<!-- SPDX-License-Identifier: MIT -->
# Validation: the board's oracles and its milestones

What each check can and cannot decide, then each milestone's results as measured on its day.
The latest count of every check, with its commit and date, is the first table of
[status.md](status.md) ("Current state"); where a count here is older, that table is right.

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
| n64_pi_dma_test (rasky) hardware dumps | 1 (others' capture) / 3 | none stated: dumps read as data, from emu-tools-gpl `tools/n64-pi-dma-test` through `$EMU_TOOLS_GPL` (2026-12-04; no longer in `reference/`) | `fea460b` | every PI DMA alignment/length/page case, timings | RDRAM-to-cart, page-size effects |
| nemu64-test (thelemmy), n64-systemtest (lemmy-64) | 3 | MIT | `9a8b9f7`, `196f542` | 1,125 tests; for the board: RSP 243, rsp_timing 4, sp_memory 23, cart_memory 23, pif_memory 9, rdram 10, mi 5, rdp 7, startup 2 | built from source only (built 2026-12-04: decisions.md 10, and "nemu64-test build" below) |
| krom (PeterLemon/N64): RSPTest, RDPTest, RDRAMTest, Interrupt, PI DMA | 3 | Unlicense | `7085543` | results on screen; pictures beside many ROMs (clean 640x480 images with ImageMagick metadata, 2018-11-03: the author's expected screens; that they are console captures is not shown by the files: two of them, CPUSB and CPUSH, repeat a line as a capture would) | needs the VI picture for VI-dependent tests |
| libdragon `tests/` and `boot/` | 3 | Unlicense | `e356bf3` | rdpq/RSP/joybus tests run on hardware by its developers; the open IPL3 | its expectations for corner cases are libdragon's |
| tex_sampling_rom, mimi, n64_controller_test, SaveTest-N64, n64memtest | 3 | MIT, MIT, MIT, Unlicense, Unlicense | see `scripts/pinned_repos.json` | texture sampling, controllers, save detection, RDRAM | |
| rsp-ruination (Dillonb) | 3 | none stated: run only, from emu-tools-gpl `tools/rsp-ruination` (era3-44) through `$EMU_TOOLS_GPL`; not kept here (moved aside unopened 2026-12-04) | `511b838` | RSP vector torture | |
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
| M2 | SP interface, IMEM/DMEM, SP DMA; rsp-python's scalar then vector unit (M2a: the SP interface and the scalar unit, done 2026-12-04; M2b: the vector loads, stores and moves (rsp-python rung 2) and the CPU/RSP collision rule, done 2026-12-04; M2c on: the rest of the vector unit by rsp-python's rungs) | krom RSPTest; nemu64-test `rsp` (243), `sp_memory`, `rsp_timing`; rsp-ruination |
| M3 | VI (scan-out with the filters) and AI (built 2026-12-08: the counter, fields and interrupt rules, line-by-line scan-out, the AA, divot, dedither and gamma filters, the errata; the AI's double buffer and sample stream) | krom's VI-dependent tests against their pictures (none is a console photograph: below); the VI errata as test cases |
| M4 | RDP: fill and copy first, then 1-cycle, 2-cycle, textures, coverage, Z (M4a: the front end, FILL, COPY, rectangles and TMEM loads, done 2026-12-07; M4b: 1- and 2-cycle mode, the combiner, blender, coverage, Z and the pipeline's lags, done 2026-12-07; M4c: chroma key, COPY triangles, the RDP's time, the judges owed) | krom RDPTest photos; tex_sampling_rom; libdragon rdpq tests; nemu64-test `rdp`; parallel-rdp as detector on the same command lists |
| M5 | SI, PIF RAM, joybus: controllers, paks, EEPROM, RTC; FlashRAM and SRAM (built 2026-12-08) | mimi, n64_controller_test (owed: need a MIPS toolchain), SaveTest-N64; krom's Input programs; nemu64-test `pif_memory` |
| M6 | timing across domains: interrupt latency, DMA durations, RDP and RSP cycle counts | nemu64-test `timing`/`rsp_timing` and the `cycle` feature build; PI timing dumps |
| M7 | the real boot from a player-supplied PIF ROM; the CIC exchange (both built in R4, 2026-12-12: `validation/run_pif_boot.py`, below); commercial cartridges as short slices from Rust save states | first frames of a curated set (pixel compare against the Rust tier and detectors) |

The **gate** before any Rust tier: every M1-M6 judge listed, plus a curated slice list (no
sweep) agreed when M7 begins.

## What no judge decides

The RCP's RDRAM arbitration order between simultaneous requesters (U1); the exact
cycle-level overlap inside the RDP pipeline beyond the wiki's tables; whether the console's
6105 answers its challenge as ares does (U10, narrowed: ares's answers are matched, below);
the VI's analogue output and the AI's DAC.

## M1 results (2026-12-04, era3-12)

Measured at the commits named in [status.md](status.md), PyPy 7.3.23 (Python 3.11), 6 jobs,
`nice taskset -c 0-19,21-31`, on a shared machine.

| Judge | What runs | Result |
| --- | --- | --- |
| Dillon's n64-tests (26 ROMs, run only) | the functional boot, the cartridge's 6102 IPL3 on the core (RDRAM enumerated, calibrated and sized by the IPL3 itself: osMemSize 0x400000 in every run), 1 MiB by PI DMA, the IPL3's checksum, then the test to its r30 verdict | **26 / 26 PASS** (`validation/run_dillon.py`) |
| krom's CPUTest/CPU (45 ROMs) | the same boot, each program to its final `Loop:`, the frame buffer where VI_ORIGIN points | **44 / 45** show only PASS; **44 / 44** of those with a picture match its verdict text (41 pixel-identical, LL_LLD_SC_SCD's picture line-doubled, CPUSB and CPUSH a line lower from y = 40); CPUTIMINGNTSC shows FAIL on every row: classified, a timing program (instructions per VI line) that needs the I-cache (vr4300 rung 4) and the bus costs (M6), which M1 holds as HYPOTHESIS (`validation/run_krom.py`) |
| n64_pi_dma_test dumps (64 x 383 records) | the PI alone (`n64_python.pi`) with the test's procedure: data, PI_DRAM_ADDR, PI_CART_ADDR, PI_WR_LEN, the 8-byte follow-up | **24,512 / 24,512 identical**; timing **24,509 / 24,512** inside the ROM's own tolerance (two FITTED constants) (`validation/pi_dma_dumps.py --timing`) |
| nemu64-test `cart_memory`, `rdram`, `mi`, `startup` | built (below); booted on the board | not run at era3-12 (no FPU, no exception entry yet); **run at era3-28**, below |
| Seeded faults | `scripts/seeded_faults.py` | **5 / 5 caught** (PI DMA length off by one; 9th bit dropped; MI interrupt mask inverted; the PI's first-block counting bug removed; a disabled RDRAM chip answering) |

What the PI dumps settled, beyond the wiki's text (TEST ROM): DRAM_ADDR advances, after
every block, to the aligned base plus the block's size rounded up to 8; the buffer's start
index stays at the RDRAM misalignment until a block's fill passes the buffer's first
doubleword (a first block cut short by the RDRAM page inside its first doubleword leaves
the next block 128 - p long and a p-byte hole); only block 0 has the counting bug; the
"0x7F minus the misalignment" readback holds for one-block transfers of up to 8 bytes
(the wiki says "smaller than 8").

## M1 closed: nemu64-test (2026-12-07, era3-28)

`validation/run_nemu64.py` boots the pinned ROM (SHA-256 `f76f8bae...`) on the 8 MiB row
with a test-host ISViewer on the PI bus, reads the ROM's own text (each `Running <name>...`
and each `Test '<name>' ... failed` line) and pairs it with the pinned source's test list
(names and levels read from `reference/src/nemu64-test/src/tests`, MIT, tier 3). The ROM's
base build runs 1040 tests (4637 values) in one pass, about 5 minutes under PyPy.

| Judge | Result |
| --- | --- |
| M1's groups: `cart_memory`, `rdram`, `mi`, `startup` | **21 / 22, 10 / 10, 5 / 5, 2 / 2**; `DecayAfterSomeClockCycles` classified (timing: the I-cache, vr4300 rung 4, and the bus costs, M6) |
| vr4300 rungs 2-3: `cop0`, `tlb`, `tlb64`, `exception_instructions`, `traps`, `overflow_exception`, `address_error_exception`, `privilege`, `cop_unusable`, `cop1`, `arithmetic`, `jumps` | 29 / 38 (9 cache rows: rung 4), 46 / 46, 11 / 11, 24 / 24, 14 / 14, 15 / 15, 9 / 11 (2 CACHE rows: rung 4), 6 / 6, 26 / 26, 73 / 74 (FCR0 0x0B00 against the ROM's 0x0A00: vr4300 decision 30), 396 / 396, 19 / 19 |
| M2's `rsp` (227: scalar, loads/stores, moves, multiplies, `op_vector_arithmetic` 40, `op_vmov_vrcp` 21, registers), `sp_memory` (23); M4's `rdp` (6); M5's `pif_memory` (9) | **all pass** |
| Not ours yet | `cache` 10 / 47 (rung 4), `endian_re` 2 / 9 (Status.RE not modelled) |
| Not in this build | `rsp_timing`, `timing` (the `timing` feature, M6); `stresstests_div` and the other stress tests (one cargo feature each); the `poorly_understood_quirk`, `cycle`, `cop0hazard` levels |

On the way, ten core rules (vr4300-python decisions 33-42) and three board rules
(decisions.md, era3-28) were found and fixed, each with its unit test and seeded fault.
The run is a detector for its own rows only: "passes nemu64-test" is fidelity to its
author's console runs (tier 3), not to every console revision (the FCR0 row shows two
tier-3 sources disagreeing).

## M2a results (2026-12-04, era3-29)

Measured on the tree of `d8cb90d` ([status.md](status.md)), PyPy 7.3.23, 4 jobs. M2 is split:
**M2a** is the SP interface and rsp-python's scalar unit (its rung 1); M2b-M2e follow the
core's rungs 2-6 (vector unit, then the RSP's timing with M6).

| Judge | What runs | Result |
| --- | --- | --- |
| krom's RSPTest/CPU (14 ROMs) | the boot, then the CPU DMAs RSP code to IMEM, writes operands to DMEM, sets SP_PC, starts the RSP (CLR_HALT), and while it prints its labels the RSP computes, stores to DMEM and BREAKs; the CPU then reads DMEM and prints each result with PASS or FAIL | **14 / 14 PASS**; **14 / 14** match their picture's verdict text (`validation/run_krom_rsp.py`) |
| krom's RSPTest/MEM/IMEM | RSP code started at 0xFF8 (a J at 0xFFC whose delay slot is IMEM 0x000) and at 0xFFC (the PC wrapping to 0x000) | **PASS**, pixel-identical |
| krom's RSPTest/DMAAlignment-SP-FROM, -TO | SP DMA alone: unaligned SP and RDRAM addresses and lengths, latched addresses invisible until a length write, a second length write reusing them, COUNT and SKIP | **2 / 2 PASS**, pixel-identical (pictures line-doubled) |
| nemu64-test `rsp` (scalar), `sp_memory` | not run | no runner yet (era3-28); restated as unit tests (rsp-python `tests/test_scalar.py`, this repository's `tests/test_m2a.py`) |
| M1's judges | as M1 | unchanged: 26 / 26, 44 / 45, 24,512 / 24,512 |
| Seeded faults | `scripts/seeded_faults.py` | **13 / 13 caught** (8 new on the SP side; the RSP core's own 10 / 10 are rsp-python's) |

What these settled (TEST ROM unless marked): after an SP DMA of several rows, RAMADDR reads
one past the last byte of the last row, with no SKIP after it (DMAAlignment-SP-FROM, 0x20438
after three rows of 8 with SKIP 16 from 0x20400); SKIP's low three bits are not stored (its
SKIP 2 and SKIP 4 rows give the same data as SKIP 0); RDLEN and WRLEN read the same value
after a transfer, 0xFF8 with COUNT 0 and SKIP kept (DOC; DMAAlignment-SP's 0x01000FF8). What
they could not settle: anything about time. Every RSPTest/CPU program gives the RSP
thousands of cycles before the CPU reads DMEM, and RSPIMEM's two dozen CPU cycles are still
more than its five RSP instructions need under the board's placeholder bus costs; the DMA
programs poll DMA_BUSY, which the board never sets. The RSP's speed relative to the CPU
(one instruction per RCP cycle) and SP DMA's duration stay HYPOTHESIS until nemu64-test's
`rsp_timing` and `timing` groups run (M6).

## M2b results (2026-12-04, era3-42)

Measured on the tree of `2ea6983` ([status.md](status.md)), PyPy 7.3.23, 3 jobs,
shared machine. rsp-python pinned at `4d69e27` (its rung 2).

| Judge | What runs | Result |
| --- | --- | --- |
| krom's RSPTest/CP2/LOADSTORE/LTV | eight LTVs (elements 0-14, one per 16-byte row) into the register group v0-v7, stored by SQV; then eight STVs from the group back to DMEM | **PASS**, pixel-identical (480 / 480 rows) |
| krom's RSPTest/CP2/LOADSTORE/LWV | eight LWVs (no effect: the registers keep their LQV data) and eight SWVs at elements 0-14 (each row rotated) | **PASS**, pixel-identical |
| krom's RSPTest/CP2/LOADSTORE/TransposeMatrix | the transpose idioms: eight LTVs then eight SWVs; eight STVs then seven LTVs | **PASS**, pixel-identical |
| krom's RSPTest/CP2/LOADSTORE/TransposeMatrixVMOV | not run | its RSP code is VMOV (rsp-python rung 5) |
| M2a's 17 krom programs | as M2a | unchanged: 17 / 17, all matching their pictures' verdict text |
| nemu64-test `op_vector_loads`, `op_vector_stores`, `op_mfc2_mtc2`, `op_cfc2_ctc2`, the scalar `rsp` group | not run on the board | era3-28's `validation/run_nemu64.py` has not landed; their expectations are rsp-python's unit tests (`tests/test_loadstore.py`, `tests/test_scalar.py`) on the core |
| The collision rule | `tests/test_m2b.py` | the board's chosen reading pinned by unit tests (not hardware evidence); four seeded faults on it caught |

What these settled: the LOADSTORE programs judge the rung-2 instructions krom uses (LQV, SQV,
LTV, STV, LWV, SWV) end to end through SP DMA, the RSP in the timeline and the CPU reading
DMEM; their pictures agree with nemu64-test's models (rsp-python decisions.md P2, P4). They
cannot judge the collision rule: every CPU access to DMEM in them comes after the RSP has
halted. Nothing we hold races the CPU against the RSP in SP memory, so the rule's timing and
byte lanes stay HYPOTHESIS (decisions.md, "Chip-level choices made in M2b").

## M4a results (2026-12-07, era3-46)

Measured on the tree named in [status.md](status.md), PyPy 7.3.23, 4 jobs at most, shared
machine. The RDP's front end, FILL, COPY and the TMEM loads (rdp.md, "M4a as built").

| Judge | What runs | Result |
| --- | --- | --- |
| krom's RDPTest/CPU | the CPU points DPC_START/END at a list in RDRAM (scissor, FILL mode, a 320x240 RGBA32 colour image, two fills, SYNC_FULL), then prints the eight DPC registers and checks four | **PASS**: its four checks pass (START $0001B070, END and CURRENT $0001B0B0, STATUS $80); 222 / 240 rows pixel-identical to its picture, the 18 others all in the CLOCK, BUFBUSY and PIPEBUSY lines (the picture shows 0; classified: timing, rdp.md) (`validation/run_krom_rdp.py`) |
| krom's RDPTest/RSP | the same list in DMEM, XBUS set, DPC_START/END written by the RSP's MTC0 c8/c9 | **PASS**: START 0, END and CURRENT $40, STATUS $81; 222 / 240 rows identical, the same three lines differ |
| nemu64-test `rdp` (6 interface tests) | not run on the board at M4a; **6 / 6 at era3-28** (M1 closed, above) | era3-28's runner had not landed; restated in `tests/test_m4a.py` (masking, start-valid, flags during a run, three DMEM runs); `filled_triangle` is M4b's |
| tex_sampling_rom, libdragon rdpq tests | not run | M4b (1- and 2-cycle sampling and filtering): see M4b results |
| parallel-rdp (detector) | 13 named and 4 x 240 seeded random FILL/COPY/load cases through both (`validation/detect_parallel_rdp.py`, seeds 46, 1, 2, 3) | all COPY and load cases and the final TMEM identical; FILL identical except pixels at x at or beyond the image's width (parallel-rdp does not write them; DOC says the width has no effect); COPY to an 8-bit image differs in the second half of each 8-pixel step (ours HYPOTHESIS). Counts in status.md |
| Unit tests | `tests/test_m4a.py` | the rules above pinned; nemu64-test's facts restated |
| Seeded faults | `scripts/seeded_faults.py` | M4a's six (status.md) |

What these settled: the interface's register behaviour as nemu64-test and krom see it on
consoles (TEST ROM), FILL to a 32-bit image through both command paths (krom). What they
could not settle: anything about the RDP's time (the counters, CMD_BUSY, how a FILL races the
CPU), COPY on a console (no COPY judge with a hardware picture is held), the loads' corners.

## M4b results (2026-12-07, era3-47)

Measured on the tree named in [status.md](status.md), PyPy 7.3.23, 4 jobs at most, shared
machine (load 50-60). 1- and 2-cycle mode (rdp.md, "M4b as built").

| Judge | What runs | Result |
| --- | --- | --- |
| krom's RSPTest/XBUS | the RSP starts a DMEM list over the XBUS: FILL clears, then four 1-cycle fill rectangles with Z from the primitive depth, compare and update, overlapping by depth | **PASS**: distinct lines identical to its picture (5 / 5); 234 / 240 rows identical, the picture one line longer at three edges (repeated lines, as other RSPTest pictures) (`validation/run_krom_rdp.py`) |
| krom's RDPTest/CPU and RDPTest/RSP | as M4a | unchanged: **2 / 2** |
| nemu64-test `filled_triangle` | restated in `tests/test_m4b.py` (era3-28's runner had not landed; and these tests need the ROM's `experimental_rdp` feature build, not run) | its five named triangles and four scissor sweeps against its CPU model: **all pass**; its randomized test not adopted: 21 / 100 of its seed-0 trapezoids differ from its CPU model on fractional edges (rdp.md: finding, not settled) |
| tex_sampling_rom | not run | **owed**: no ROM shipped; needs libultra and a MIPS GCC (neither held, libultra not usable); an interactive demo without expected pictures |
| libdragon rdpq tests | not run | owed (M4c) |
| parallel-rdp (detector) | seeded random 1-/2-cycle triangles and rectangles (`validation/detect_parallel_rdp_m4b.py`) | `plain` 300 / 300 identical, `aa` 100 / 100, `extra` 99 / 100 (one LOD corner, classified), `lags` 77 / 100 with every difference attributed to the hazards' lags (`--their-lags`: 100 / 100) |
| Unit tests | `tests/test_m4b.py` | DOC rules, the lags, the corruption snippet, nemu64-test's triangles pinned |
| Seeded faults | `scripts/seeded_faults.py --first 25` | M4b's eight (status.md) |

What these settled: the edge walker against a hardware-run test's model on whole-pixel and
scissored triangles (TEST ROM), 1-cycle rectangles with the blender's first cycle and Z on
a 16-bit image (krom, tier 3). What they could not settle: everything else in 1- and 2-cycle
mode is judged only by DOC rules in unit tests and by fidelity to parallel-rdp (tier 5); no
picture we hold shows texturing, the combiner, anti-aliasing or a hazard on a console.

## M3 and M5 results (2026-12-08, work-queue w5-console-m1)

Measured on the tree named in [status.md](status.md), PyPy 7.3.23, at most 2 jobs, shared
machine. What was built: `vi.py` (M3), `ai.py` (M3), `pif.py`, `joybus.py`, `saves.py`,
`pif_rom.py` (M5); the machine's run loop now brings the VI, AI and SI to time when their
next event is due (`Board.timed`), so their interrupts reach the CPU without being polled.

**What krom's pictures are.** The brief asked for "krom's VI-dependent tests against their
photos". Read from the files: `RCP/VI/CoverageTest/CoverageTest.png` and `FB.png` are
320 x 237, the size of MAME's `n64` screen for these VI settings (the detectors section
below): MAME captures, so the one picture of the VI's filters is a **detector's output**
(tier 5). The FrameBuffer, Interrupt and Input pictures are 320 x 240 or 640 x 480 images
of the program's frame buffer (the 16-bit ones are even the 24-bit source image the
program's buffer was made from). None shows a television. So the VI's scan-out is judged
for geometry, timing and interrupts by TEST ROM behaviour and by DOC rules as unit tests;
its filters' arithmetic is DOC (the patent) where it can be and HYPOTHESIS elsewhere, with
MAME's picture as the only comparison.

| Judge | What runs | Result |
| --- | --- | --- |
| krom `Interrupt/VI/InterruptVI` | waits for 60 VI interrupts by polling MI_INTERRUPT, then increments and prints a counter (TEST ROM: once a second on a console) | **PASS**: the counter steps exactly 60 fields apart; every line but the counter's identical to the picture (232 / 232) (`validation/run_krom_vi.py`) |
| krom `CPUTest/Exceptions/VIIntr/ExceptionVIIntrDisabled` | the VI interrupt pending with IE off, then taken | **PASS** (was classified at M1: the VI interrupt) (`validation/run_krom.py --folder Exceptions`: 16 / 17, the one left ExceptionCompareDisabled, timing) |
| krom `Interrupt/VIScrollingBGDMA16BPP320X240`, `...32BPP...` | VI_ORIGIN moved one buffer line per VI interrupt | **2 / 2**: ORIGIN advances a line (0x280 and 0x500 bytes) per field |
| krom `FrameBuffer` (4: CPU and DMA, 16 bpp 320 x 240, 32 bpp 640 x 480) | the VI's scanned-out picture (AA_ALWAYS mode, X_SCALE 0x200 or 0x400, Y_SCALE 0x400 or 0x800) against the buffer picture | **4 / 4**: 32 bpp every pixel equal (the 640 x 480 program's even lines: one field); 16 bpp within the 5-bit quantisation of the source image (no channel off by more than 15) |
| krom `RCP/VI/CoverageTest` (a detector comparison) | a 32-bit buffer whose alpha holds every coverage value, AA mode 0 | our picture against `CoverageTest.png` (MAME, tier 5): **2,079 of 75,840 pixels differ, 728 by more than 4 levels**; the picture differs from the unfiltered `FB.png` in 2,149 (what MAME's filter changed), ours in 2,462. By eye: the same squares and digits blended at their edges; our blend reaches one pixel further outside each square's outline. Fidelity to a detector, never a verdict |
| VI errata (DOC) as unit tests | `tests/test_m3.py`: interlaced V_INTR odd and even (the odd field's early match, V_INTR = 0 on the even field's last line), progressive bit 0 ignored, no interrupt while TYPE is 0, the counter's values in both modes, REPLICATE + 16 bpp + X_SCALE 0x200 + H_START < 128 (64 pixels then garbage; X_SCALE 0x201 and H_START 128 clear of it), X_SCALE past the fetch budget, Y_SCALE > 0xC00, ORIGIN changed mid-frame keeping the running offset | **all pass** (22 tests with the filters' and the AI's) |
| AI (DOC) as unit tests | the interrupt at each buffer's start, FULL/BUSY/ENABLED, the third write dropped, LENGTH's countdown and the mirrors, the delayed carry, the sample stream | **all pass**; no test ROM with an AI verdict is held (krom's Sound programs have no pictures: owed, a detector comparison of their sound against MAME or ares) |

| M5 judge | What runs | Result |
| --- | --- | --- |
| SaveTest-N64 (`savetest.z64`, prebuilt, carries the 6102 IPL3: run only) | the cartridge probed for every save type, with none, EEPROM 4K, EEPROM 16K, SRAM 256K and FlashRAM fitted (`validation/run_savetest.py`, 60 fields each) | **5 / 5** read by eye from the pictures: none: every row NO; EEPROM 4K: "EEPROM 4KBIT YES"; EEPROM 16K: 4KBIT and 16KBIT YES (the program reports both for a 16K chip: its source); SRAM: "SRAM 256KBIT YES", the banked and contiguous larger sizes NO; FlashRAM: "FlashRAM 1MBIT YES: Matsushita MN63F81MPN" |
| krom `Input/CPU`, `Input/RDP`, `Input/CPU2Player` | a joybus frame (FF 01 04 01 per port) by SI WR64B, read each frame by RD64B, a dot moved by the D-pad | **2 PASS, 1 classified**: InputCPU and InputRDP identical to their pictures (240 / 240 rows); InputCPU2Player 238 / 240: both dots are on line 120 where the program starts them, the picture has them on line 122 (the author's two Down presses before the capture) |
| nemu64-test `pif_memory` | the whole base build (below) | **9 / 9** (unchanged) |
| Joybus, paks, saves as unit tests | `tests/test_m5.py`: SI DMA busy then the interrupt, the direct write's interrupt, Info and state through a frame, no-device and timeout flags, escape bytes and the skip flag, parse on bit 0, the address checksum and CRC-8, the Controller Pak's first-command rule, bad address, the Rumble Pak, the reset combination, EEPROM 4K/16K with busy, the RTC's blocks and protect bits, SRAM by direct I/O, FlashRAM ID, erase, program and word addressing, the PIF ROM locator | **all pass** (15 tests) |
| mimi, n64_controller_test | not run | **owed**: source only (MIT), they need a MIPS GCC and libdragon to build; no toolchain is held |

What these settled: the VI's interrupt timing as a program sees it (60 per second at NTSC
settings, polled through the MI), the VI showing the buffer where ORIGIN points with the
scale registers' geometry, the save chips as a game's probe sees them, the controller's
frame round trip. What they could not settle: any filter's arithmetic on a console (no
console picture is held), the AI's timing and sound, SI and joybus timing, the paks on a
console, the RTC.

## Whole-system detectors: ares and MAME (2026-12-07, work-queue w5-detectors)

`validation/detectors.py` runs a detector by name and reads its outputs back: **ares**
through `$EMU_TOOLS/tools/ares/run.py` (the tool contract; exit 3 naming `EMU_TOOLS` when
unset; the PIF boot ROM from `N64_PIF_DIR`, here MAME's `n64.zip` read in memory) and
**MAME 0.285**'s `n64` (Lua snapshots every frame). `match_picture` brings two pictures to
one size by whole factors (ares scans a 320-dot picture out 640 wide; the board's frame
buffer reader gives krom's 640 x 480 buffer where the VI shows one 240-line field) and
finds the frame and placement with the fewest dots more than 4 levels off: frames are
matched, never taken at equal numbers. `validation/detector_compare.py krom` and `carts` are
the two runs below. Every detector value is **OBSERVED (ares v148 @ 0aafd85, via
ares-n64-detector 0.1.0 @ 3480cd6)** or **OBSERVED (MAME 0.285)**: tier 5, a detector,
never a judge, and a split between the two is a lead for a test ROM, never a vote.

**The board and ares: krom's CPUTest/CPU programs** (the 21 at the folder's top level;
LOADSTORE's and SHIFT's sub-folders not run here), the board on this tree (`86f21f3`) through
`validation/run_krom.py --one --png`, ares from power-on through the cartridge's IPL3,
frames 150-200 (the screen final):

| Programs | Board's verdict | Board's buffer (even lines) against ares's field | ares against krom's own picture |
| --- | --- | --- | --- |
| ADD ADDU AND DADD DADDU DDIV DIV DMULT DSUB DSUBU MULT MULTU NOR OR SUB SUBU XOR (17) | PASS | **every dot equal** (152,960 of 152,960) | every dot equal |
| DDIVU, DIVU | PASS | every dot equal | krom's PNG not readable by Pillow (not compared) |
| DMULTU | PASS | 8 dots differ, all on one line of the field (row 119, x 2-637) | the same 8 dots (the board equals krom's picture there) |
| TIMINGNTSC | FAIL (timing, M6) | 816 dots differ, all in the result column (x 481-510): the measured cycle counts | no picture beside the ROM |

The one split, DMULTU's 8 dots, has the board and krom's expected screen on one side and
ares on the other: a lead to look at what ares draws on that line, not a board change.

**The detectors with each other: commercial cartridges** (`carts`; **the board cannot run
them yet**: no VI picture before M3, no commercial boot before M7). ares's picture at
frames 600, 900, 1,200 and 1,500 matched to MAME's every frame within 300 either way; the
classes are over MAME's 320 x 237 against every other column of ares's 640 x 240 (the VI's
own filters on ares, MAME's renderer as it is); sound: 10 ms loudness envelopes of the
whole runs lined up by cross-correlation.

| Cartridge | ares frame -> MAME frame | Pictures (within 4 levels or equal; mean difference) | Sound (r, MAME minus ares) |
| --- | --- | --- | --- |
| Super Mario 64 (USA) | 600 -> 410, 900 -> 636, 1,200 -> 836, 1,500 -> 1,038 | the same scenes (the head, PRESS START); 50-51 % within 4, mean 4.2-6.4 levels; MAME's sparkles drawn differently | r 0.46, -0.6 dB |
| Mario Kart 64 (USA) | 600 -> 397, 1,500 -> 1,230 (the title: **100 % within 4**, mean 0.5) | 900 and 1,200 matched to one MAME scene (43-44 % within 4): not the same moment | r 0.80, +0.5 dB |
| Star Fox 64 (USA) | 900 -> 776 (the Nintendo logo) | the same layout; **ares's background is grey (about 95 levels lighter), MAME's dark** | r 0.98, +0.05 dB |
| The Legend of Zelda: Ocarina of Time (USA) | 600 -> 501, 900 -> 798, 1,200 -> 1,104 (81-85 % within 4, mean 3-4) | 1,500, the title: **ares sharp (logo, Link on the horse), MAME blurred and ghosted** | r 0.99, -0.3 dB |

**Where they split, and the lead each gives:**

- **Frame pace.** MAME reaches each scene in fewer frames than ares, and the gap grows (Super
  Mario 64: 190 frames at ares's 600, 460 at 1,500; Mario Kart: 200, then 270). Both count a
  frame a VI field (ares's README; MAME's frame notifier), so one of them runs the game's
  logic faster per field: MAME's CPU timing is one cycle per instruction (vr4300-python
  mame-oracle.md), a candidate, HYPOTHESIS. Lead: a frame-counted console recording, or
  nemu64-test's timing group once M6 is reached on the board.
- **Star Fox 64's intro background** (grey on ares, dark on MAME) and **Ocarina's title**
  (sharp on ares, blurred and ghosted on MAME): blending or frame-buffer effects the two
  renderers do differently. Leads: krom's RDPTest pictures and the M4c judges on the board
  first; then a console capture of either screen. Neither is the board's question until M3
  and M7.

Commands (carts unpacked outside every repository for MAME; ares reads the No-Intro zip):

    EMU_TOOLS=... N64_PIF_DIR=... python3 validation/detector_compare.py krom --out RUNS \
        --python .venv-pypy/bin/python
    EMU_TOOLS=... N64_PIF_DIR=... MAME_ROMPATH=... NO_INTRO_DIR=... \
        python3 validation/detector_compare.py carts --out RUNS --unpacked DIR

### nemu64-test build (decision 10)

- Licences checked 2026-12-04: `nust64` 0.4.1 on crates.io is MIT (crate SHA-256
  `2c3a625f3bff9c51862221d1957de32e5eb15d6bf1793a8f8f51c0cd9c53ae6e`, Luke Stadem); it embeds
  libdragon's open IPL3 r7 (`src/ipl3/ipl3_{prod,dev,compat}.z64`; libdragon is Unlicense)
  and uses `prod` by default. The toolchain: Rust nightly-2026-07-16 (rustc 1.99.0-nightly
  d0babd8b6, MIT/Apache-2.0) with `rust-src` (build-std of core and alloc), LLVM's MIPS
  back end and rust-lld (Apache-2.0 with LLVM exception), nemu64-test's own JSON target.
  All permissive.
- Built once, in a scratch directory outside every repository, from a clone of the pinned
  `reference/src/nemu64-test` at `9a8b9f7d94ee2f6f57d7feed70c98c22cdc30e6c`, unmodified:

  ```sh
  export RUSTUP_HOME=<scratch>/rustup CARGO_HOME=<scratch>/cargo   # rustup-init, --profile minimal
  rustup-init -y --no-modify-path --profile minimal --default-toolchain nightly-2026-07-16 -c rust-src
  cargo +stable install nust64 --version 0.4.1 --locked --root <scratch>/nust64
  PATH=<scratch>/nust64/bin:$CARGO_HOME/bin:$PATH cargo run --release -j 1   # in the clone
  ```

  (1 min 37 s on one core.) Output `target/mips-nintendo64-none/release/n64-systemtest.z64`,
  kept as `reference/build/nemu64-test-9a8b9f7.z64` (git-ignored, never committed):
  2,608,848 bytes, **SHA-256 `f76f8baec9f9a4bf114e778858d802786d8f6b03a949ff6e7cf59caee2005ffe`**,
  IPL3 CRC-32 0xB531BDE6 (libdragon r7 `prod`), entry 0x8006A018.

### nemu64-test feature builds (2026-12-08)

Decision 10's recipe, unchanged, from a fresh clone of the pinned source at `9a8b9f7` in a
scratch folder outside every repository (the toolchain of era3-12's build reused), one
core each, then kept git-ignored in `reference/build/` (never committed):

    cargo run --release -j 1 --no-default-features --features timing
        -> nemu64-test-9a8b9f7-timing.z64, SHA-256 b0ec03c03c13585e97e5d966df0e2ef8e7e4e2e28d8fdc173bfdcb6266a21d33
    cargo run --release -j 1 --features experimental_rdp
        -> nemu64-test-9a8b9f7-base-experimental_rdp.z64, SHA-256 616f062323f62fda27c4b4b362c94c5afcba43cd881bbaa3f4b30f727e4000bd

    cargo run --release -j 1 --no-default-features --features cycle     (2026-12-08, fourth sitting)
        -> nemu64-test-9a8b9f7-cycle.z64, SHA-256 e4d66405d7c5129779e4de2f864664534ca4a3e51fbdc00860addcf34305917c

(`--no-default-features --features experimental_rdp` alone builds a ROM that runs nothing:
the filled-triangle tests are level RDPBasic, which only the `base` feature enables.) The
runner picks one with `--build timing|experimental_rdp`; the test list is read from the
pinned source with that build's levels (and the appended filled-triangle list).

## M4c and the owed M3 judges (2026-12-08, work-queue w5-console-m1, second sitting)

Commands and counts: status.md, "M4c, the owed judges, M6 started". In short:

| Judge | Tier | Result |
| --- | --- | --- |
| parallel-rdp on COPY and FILL triangles (`detect_parallel_rdp_m4c.py`) | 5 | 297 / 300 and 297 / 300 identical; six one-step / one-pixel rounding cases classified (rdp.md) |
| nemu64-test filled-triangle tests (`--build experimental_rdp`) | 3 | 1 / 12; ten failures are the test's colour model (pixel sets equal), the randomized one M4b's finding (rdp.md) |
| krom Sound: the AI stream against the program's own buffer | 3 (the program's data; DOC that the AI plays it) | PCM 16-bit mono and stereo: every pair equal |
| krom Sound against ares | 5 | four PCM programs every DAC sample equal; A-law and mu-law (decoded by the CPU) all but the first pair |
| krom Sound against MAME | 5 | r 0.982-0.998, within 0.16 dB (MAME resamples to 44.1 kHz) |
| krom CoverageTest: ares beside MAME and the board | 5 | ares and MAME agree (0 dots > 4 levels); the board differs in 1.3 % of dots: the board's AA arithmetic is the lead |

What these settled: the AI's DMA, pairing and rates as the programs and ares see them (the
sound judge M3 owed); COPY-mode triangles and the FILL/COPY span as the detector draws them.
What they could not settle: anything analogue (the DAC, the VI's output stage), chroma key
(no detector models it), the RDP's time beyond SYNC_FULL, the VI's filter arithmetic on a
console.

## M6 started (2026-12-08)

The `timing` build runs 26 Timing-level tests; on the board **3 finish**: cop0's `Random
(decrement)` and `Random (masking)` fail (Random reads 2 more than expected: the core
decrements it otherwise than once per instruction), and `Compare (signalling 2)`'s first
value fails its loop count (61 iterations where the console's I-cache gives 666) before its
offset-4 value waits for a Compare value already passed, so the run cannot reach
`rsp_timing` or `timing`. The ROM cannot skip tests. This blocks M6 on vr4300-python rung
4 (the caches) and the Random register's step, both upstream in the core with its gate.
`rsp_timing`'s two clock rows (DPC_CLOCK at 4/3 of Count; 24 bits, read-only) are restated
in tests/test_m6.py and pass.

## M6, fifth sitting (2026-12-09)

- `validation/run_krom.py` reads the TIMINGNTSC programs' counts (t0 at each COUNTWORD
  store) and prints them beside the check data: the timing judge for RCP register reads.
- `validation/vi_probe.py`: black-box probes of the VI's filters. A probe ROM of our own
  MIPS words (no assembler) in a minimal ELF, made a ROM by nust64 0.4.1 (MIT) with
  libdragon's open IPL3 (Unlicense): no Nintendo code. It points the VI at a random 32-bit
  buffer (640 x 240, 1:1 scale, a share of partially covered pixels) and loops; ares shows
  it, the board's `VI.line_pixels` filters the same buffer at the same address, and the
  interior dots (ares shows dots 8-631 and 237 rows) are compared. `NUST64` names the
  binary (built as for nemu64-test above). `--ramp` (2026-12-13) shows a grey ramp
  instead (every level 0-255, full coverage) and writes each level's outputs on both sides
  (`DIR/ramp.json`): the gamma curve's judge (status.md, "The gamma curve at the dark end").
- `validation/run_cart.py`: a commercial cartridge from `NO_INTRO_DIR` on the board, its VI
  pictures saved; matched against ares with `detectors.match_picture`.

Results: docs/status.md, "M6, fifth sitting".

## M6, sixth sitting (2026-12-10)

- `validation/rdp_probe.py`: black-box probes of the RDP's depth test and coverage write
  through ares (docs/rdp.md, "The depth test and coverage against ares"). The probe ROM is
  ours as vi_probe.py's; the board's side is `RDPCore` on the same memory and words, read
  through `VI.line_pixels`. `--board-only` reuses a run's ares pictures (to try a rule).

      NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages \
          python3 validation/rdp_probe.py --out DIR --seed S [--family zcvg|mixed]

- `validation/run_cart.py` takes a controller script (`--input`, the family tool contract's
  JSON Lines, the same form ares's detector takes) and a save chip (`--save`), and saves
  extra fields (`--at`). `validation/inputs/sm64-castle-{board,ares}.jsonl`: Super Mario 64
  from the title to the castle grounds (start, file A, the letter), one script per emulator
  (the two count fields from different starts: the board's presses are ares's less 75).

Results: docs/status.md, "M6, sixth sitting".

## M6, seventh sitting (2026-12-10)

- `validation/rdp_replay.py`: a game's own RDP frames, recorded on the board from a save
  state (`record`: the RDRAM as the frame's first command found it, every command's words,
  the VI registers of the field that shows it) and replayed through ares and the board's
  RDP (`replay`: a ROM of our own, vi_probe.py's MIPS words with nust64 and libdragon's open
  IPL3, the words at 0x400000 with ares's Expansion Pak; `report`: mean levels by block and
  dots apart). It splits a cartridge's difference into "the RDP draws it differently" (ares
  and the board part on the same list) and "the game sent something else" (they agree);
  `--upto N` bisects a frame. OBSERVED, tier 5, as every ares output. Limits: mid-frame
  CPU writes are not replayed (the RDRAM is a snapshot), nor the RDP state a frame inherits
  (TMEM, tiles: frames that load what they use are unaffected), and the 9th bits ares's
  IPL3 leaves are assumed equal to the board's DMA rule (HYPOTHESIS).
- `validation/run_cart.py --memory 8` fits the Expansion Pak (default 4 MiB; a state keeps its
  own size). Majora's Mask and Donkey Kong 64 need it.
- `validation/run_cart.py --state-at F,F` and `--from-state FILE` (savestate.py): reach a
  scene once, then work from it.

Results: docs/status.md, "M6, seventh sitting".

## R4: the PIF boot's gate (2026-12-12)

`validation/run_pif_boot.py` boots each case twice, functionally and through the player's
PIF boot ROM (`MAME_ROMPATH` only), records both at the IPL3's first instruction (the
handover) and at the game's first instruction (the entry), and compares: at the handover
the fields boot.py models (`MUST`), at the entry every field; what may differ is listed
with its reason (`CLASSIFIED`: time, Random, IPL2's leftover registers at the handover,
the command byte, the SI interrupt of IPL2's direct writes, IPL2 in IMEM). Memories are
compared by digest, never printed. `--mame` adds MAME 0.285's handover registers
(scripts/mame_handover.py, a closed box): every general register, Status, the PI, MI, SP,
VI and RI registers and the boot word must match the PIF boot's, but for MAME's own
power-on values, register widths, time, and its wrong IPL2 seed (classified in
`MAME_CLASSIFIED`). No closed-box detector of the GPL tool repositories boots an N64 (none
is built in emu-tools-gpl or emu-tools-gpl2), so MAME and ares are the detectors.

Where hardware cannot be compared: nothing here was run on a console. The PIF boot is
real firmware on the board's model, so it judges the functional boot's state, not the
board's timing (the PIF ROM's fetch cost and the CIC exchange's time are HYPOTHESIS). The
IPL3 handover's registers beyond boot.py's list are IPL2's leftovers; the IPL3 overwrites
them, except as libdragon's open IPL3 leaves them (its entropy, from C0_COUNT, differs with
the boot's time). Seeded faults: `scripts/seeded_faults.py --pif` (R4's 21). Since the R4
addendum (2026-12-12) the functional boot sets IPL2's `ra` itself (boot.py) and the gate
compares it at the handover (`MUST`); no case is handed the PIF boot's value any more.

## Cartridges into play (2026-12-13)

- `validation/cart_compare.py`: a board cartridge run (run_cart.py's pictures) matched
  picture by picture to a detector's run of the same presses, in a window around each field
  plus a lag; prints the dots more than 4 levels apart and the largest difference of
  40 x 24 block means (noise and dither, which no two generators draw dot for dot, leave it
  alone). OBSERVED, tier 5.
- `validation/inputs/mk64-race-{board,ares}.jsonl`, `sf64-corneria-{board,ares}.jsonl`: the
  presses, each emulator's at its own frames (ares's are the board's plus the lag at the
  title, 52 and 60: ares counting frames while the VI is off).

Results: docs/status.md, "Cartridges into play".

## The colour image formats (2026-12-23)

- `validation/rdp_image_probe.py`: black-box probes of what 1-cycle mode leaves in a
  4-, 8-, 16- or 32-bit colour image of each format, through ares, with rdp_probe.py's
  helpers. `--family cvg` (no seed) sweeps cvg_x_alpha instead: every coverage with every
  alpha; `--start N` moves every image N bytes off its alignment;
  `--family depth` does so with depth images, starts 0-3, written and compared. The default family: 280 random 1-cycle cases a seed (rectangles and triangles; coverage modes, blender
  inputs, dither, image read); the probe's CPU code shows the test area a byte a dot, and a
  second half of the area shows the 9th bits. OBSERVED, tier 5. 2-cycle mode and the
  RGB noise dither are not drawn.

      NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages \
          python3 validation/rdp_image_probe.py --out DIR --seed S

Results: docs/rdp.md, "The colour image write" and "Coverage times alpha".

## The RDP's time (2026-12-24)

- `validation/rdp_time_probe.py`: Count ticks from DPC_END to the DP interrupt for eight display
  lists, as a ROM for a console, the board and (`--ares`) ares. No judge until a console has
  run it: [console-questions.md](console-questions.md).

      NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... python3 validation/rdp_time_probe.py \
          --out DIR --ares --python .venv-pypy/bin/python

- `validation/vi_edge_probe.py` (the same variables and options): the dots the VI leaves black at
  the ends of a line, as a ROM for a console, the board and ares; the same page.

## The 6105 challenge (2026-12-23)

- `validation/cic_probe.py`: chosen challenges through ares's PIF and its 6105 (or, with
  `--pal`, its 7105), each answer compared with cic.py's `answer_6105`. The program runs
  behind the IPL3 of the player's own 6105 cartridge (`--cart`, Banjo-Tooie by default; never
  printed or committed). OBSERVED, tier 5: a detector's answers, not a console's.

      EMU_TOOLS=... N64_PIF_DIR=... NO_INTRO_DIR=... PYTHONPATH=src \
          python3 validation/cic_probe.py --out DIR --random 5000

Results (2026-12-23): `--structured` 1,070 / 1,070, `--random 5000` 5,000 / 5,000,
`--random 1000 --seed 7 --pal` 1,000 / 1,000; how the rule was found: pif-cic-boot.md,
"The 6105 challenge".
