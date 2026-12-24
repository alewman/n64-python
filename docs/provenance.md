<!-- SPDX-License-Identifier: MIT -->
# Provenance

Where the board's behaviour came from, M1 (2026-12-04, era3-12). Verdicts: **clean** (own
work from facts or permissive sources, cited), **cite** (clean, a notice owed: NOTICE.md).

## What was read while writing M1, and under what terms

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew wiki, pinned revisions (Memory map, Parallel Interface, MIPS Interface, RDRAM, RDRAM Interface, Reality Signal Processor/Interface, Video Interface, PIF-NUS, Initial Program Load prose) | CC BY-SA 4.0 | facts, cited per module, nothing copied | clean |
| libdragon `boot/rdram.c` (e356bf3) | Unlicense | read for the RDRAM register layouts and the enumeration protocol an IPL3 uses; the board's model is written from the wiki's register descriptions, checked against it | cite (NOTICE.md) |
| ares `ares/n64/rdram/hidden.hpp`, `rdram.hpp` (6e67c8b) | ISC | read for one rule (the 9th bits under normal-mode writes, U18), recorded as OBSERVED and provisional | cite (NOTICE.md) |
| rasky/n64_pi_dma_test (fea460b): README, the dumps, `pi_dma_test.c` | no licence stated | the dumps are read as data (hardware records) through `$EMU_TOOLS_GPL`; `pi_dma_test.c` was read once for the test's procedure and record layout (validation/pi_dma_dumps.py describes both in its own words); nothing copied | clean (data and facts) |
| Dillonb/n64-tests README | no licence stated | its pass/fail convention (r30) | clean (facts) |
| krom's CPUTest .asm files (PeterLemon/N64 7085543) | Unlicense | the screen layout (result column, final `Loop:`) | clean |
| nemu64-test README, `src/main.rs` (9a8b9f7) | MIT | how it boots and reports | clean |
| nust64 0.4.1 crate (README, CHANGELOG, LICENSE, `src/main.rs` listing of its IPL3 files) | MIT | licence check before the build; which IPL3 it embeds | clean |
| MAME 0.285 (`/usr/games/mame`), run as a closed box | GPL-2.0+/BSD-3 mix | a register snapshot at the IPL3's entry (`scripts/mame_handover.py`): register values, OBSERVED, tier 5; no source opened | clean |

**Firmware.** No Nintendo code was read, disassembled or copied. The IPL3s in the test ROMs
(the 6102 IPL3, CRC-32 0x90BB6CB5) run on the core from DMEM; the board identifies them by
CRC only and never inspects their bytes or traces their instructions (the bus log used while
bringing the boot up recorded addresses and values of non-RDRAM requests only). One
exception to report: while reading the pinned Initial Program Load page for its prose, the
last five lines of its IPL1 listing (the jump to IMEM and `sp = 0xA4001FF0`) were displayed;
nothing from them is used beyond `sp`, which MAME's register snapshot also shows (OBSERVED).

**No GPL, LGPL or other closed-box source was opened** during M1. No emulator source other
than ares's two RDRAM files (ISC) was open while code was written.

## What was read while writing M2a (2026-12-04, era3-29)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Signal Processor/Interface" rev 5376, "/CPU Core" rev 5539 (pinned in rsp-python) | CC BY-SA 4.0 | facts (SP_STATUS layouts, DMA rules, double buffering, SP_PC), cited in sp.py | clean |
| nemu64-test `src/tests/rsp/registers.rs`, `mod.rs` (PCRegMasking, ParallelRunning), `op_break.rs`, `src/tests/sp_memory/dma.rs` (9a8b9f7) | MIT | read for their expected values (facts from hardware-run programs), restated in `tests/test_m2a.py` in this repository's own form; nothing copied | cite (NOTICE.md) |
| krom's RSPTest .asm files (CPU, MEM/IMEM, DMAAlignment-SP, LIB/N64_RSP.INC) (PeterLemon/N64 7085543) | Unlicense | the programs' layout (result areas, final `Loop:`) and DMAAlignment-SP's expected register values | clean |
| rsp-python (sibling, MIT, same family) | MIT | pinned core | clean |

**Not opened:** `reference/src/rsp-ruination` (no licence; rsp-python rung 4's detector,
LICENCE-ISSUES row 43; moved aside unopened in M2b); ares and cen64 (permissive detectors, not needed); MAME; any GPL
emulator. No emulator source was open while M2a's code was written.

## What was read while writing M2b (2026-12-04, era3-42)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Signal Processor/Interface" rev 5376, "DMEM and IMEM" | CC BY-SA 4.0 | the collision rule (facts), cited in sp.py and decisions.md | clean |
| krom's RSPTest/CP2/LOADSTORE .asm files (LTV, LWV, TransposeMatrix, TransposeMatrixVMOV) | Unlicense | the programs' RSP code and where their verdicts print (`validation/run_krom_rsp.py`'s CP2 family) | clean |
| rsp-python (sibling, MIT, same family) at `4d69e27` | MIT | pinned core; `BoardRSP` overrides its `_fetch` and `_dmem_*` methods | clean |

**Not opened:** rsp-ruination (moved aside unopened), ares, cen64, MAME, any GPL emulator.
No emulator source was open while M2b's code was written.

## What was read while writing M4a (2026-12-07, era3-46)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Display Processor", "/Interface", "/Commands", "/Pipeline", "/Hazards" (pinned revisions) | CC BY-SA 4.0 | the document: registers, command layouts, modes, loads, syncs; facts cited in `rdp/` | clean |
| nemu64-test `src/tests/rdp/mod.rs`, `src/rdp/rdp.rs`, `src/tests/rsp_timing/mod.rs` (clock tests) (9a8b9f7) | MIT | expected values of hardware-run tests, restated in `tests/test_m4a.py` and cited in `rdp/interface.py`; nothing copied | cite (NOTICE.md) |
| krom's RDPTest .asm files and LIB macros (CPU, RSP) (PeterLemon/N64 7085543) | Unlicense | the programs' command lists, checks and screen layout (`validation/run_krom_rdp.py`) | clean |
| libdragon `include/rdpq.h` (e356bf3): `rdpq_load_tile_fx`, `rdpq_load_tlut_raw`, `rdpq_load_block_fx`/`rdpq_load_block` | Unlicense | how a driver encodes the load commands' lower-right (inclusive) and dxt; the TLUT's quadrupled storage (agrees with DOC) | cite (NOTICE.md) |
| parallel-rdp (1cecd04) `parallel-rdp/rdp_device.cpp` 700-830, `shaders/texture.h` 40-80 and 355-480, `shaders/interpolation.h` 55-76, `shaders/memory_interfacing.h` 395-480, `shaders/tmem_update.comp` 25-400, the top-level `CMakeLists.txt` and `generate_standalone_codebase.sh` | MIT | read for facts the wiki does not give (the flipped rectangle's stepping, the COPY lane added to s, the odd-line XOR in sampling, the TLUT entry copy per lane, the 32-bit TMEM split, LOAD_BLOCK's TMEM stride), each tagged OBSERVED with file and line in `rdp/core.py`; read in the same session as `core.py` was written (the core is written in its own form from the wiki's rules; parallel-rdp's code was consulted for the listed facts only); nothing transcribed (its sampler's 8-bit replication corner was deliberately not followed) | cite (NOTICE.md) |
| parallel-rdp-standalone (388d70f), cloned and built outside the repository | MIT | run as a black box (the detector) through our driver `scripts/parallel_rdp/prdp_run.cpp`; its `config.mk` and `rdp_device.hpp`/`context.hpp` signatures read to write the driver; the fractional-edge rules for FILL/COPY rectangles come from black-box probes of its output (OBSERVED) | cite (NOTICE.md) |

`reference/src/parallel-rdp` has its two submodules (`angrylion-rdp-plus`, under MAME's old
non-commercial licence, and `Granite`) **not checked out** (empty directories, checked
2026-12-07): no angrylion source is kept here; the detector build uses parallel-rdp-
standalone, which carries no angrylion code (`alp-core` is only in parallel-rdp's own
top-level CMake file, which was not built). **Not opened:** angrylion-rdp-plus, ares, cen64,
MAME, any GPL emulator.

## What was read while writing M4b (2026-12-07, era3-47)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Display Processor/Commands", "/Pipeline", "/Hazards", "Color Combiner" (pinned revisions) | CC BY-SA 4.0 | the document: the triangle words, the combiner's inputs, othermodes, blender, dither matrices, coverage and Z modes, the hazards RH#001-004, the 2-cycle bugs, the corruption table; cited DOC in `rdp/` | clean |
| nemu64-test `src/tests/rdp/filled_triangle.rs`, `src/rdp/rdp_assembler.rs` (`TriangleBase`) (9a8b9f7) | MIT | the hardware-run test's triangles, scissors and its CPU model of the edge walker, restated in `tests/test_m4b.py` (`nemu64_cpu_model`, written here from the Rust); the oorandom PCG32 restated in a scratch script only (not committed) | cite (NOTICE.md) |
| nemu64-test `src/tests/**` (test names, levels, expectations: cart_memory, rdram, mi, startup, cop0, cop_unusable, exception_instructions, address_error_exception, jumps, tlb, tlb64), `src/tests/testlist.rs`, `src/isviewer.rs`, `src/text_out.rs`, `src/emux.rs`, `src/memory_map.rs`, `Cargo.toml` (9a8b9f7) | MIT | read for the runner (the test list and each test's `name()`/`level()` are parsed at run time from the git-ignored pinned checkout, nothing copied into the repository) and for the expected values behind era3-28's fixes, restated in this repository's and vr4300-python's own tests | cite (NOTICE.md) |
| krom's RSPTest/XBUS `RSPXBUSRDP.asm` and its picture (7085543) | Unlicense | the program's command list and layout (`validation/run_krom_rdp.py`) | clean |

**Superseded (2026-12-07, era3-55).** The rows that stood here listed the parallel-rdp files
read, and the facts and arithmetic taken from them, while era3-47 wrote `rdp/raster.py`,
`rdp/texture.py`, `rdp/pixel.py` and `rdp/pipeline.py` with that source open. Those four
modules were moved aside unread and written again clean-room (next section); the superseded
record is kept in git history (this file at `dbda0fb`, lines 82-90), not repeated here
because the clean-room writer was not to read it. The rows above (n64brew, nemu64-test,
krom) still describe what M4b's tests and runners were written from.

## Clean-room rewrite of M4b (2026-12-07, era3-55)

Aubrey's decision "C" (2026-12-07): facts may stay; code that followed another
implementation step by step is rewritten. M4b's four modules followed parallel-rdp's
arithmetic (parallel-rdp is MIT, but its authors describe it as bit-exact against
angrylion-rdp-plus, whose licence is non-commercial).

**Protocol kept.** In a worktree on branch `rdp-clean`, `raster.py`, `texture.py`,
`pixel.py` and `pipeline.py` were `git mv`ed to `aside/` without being opened and the folder
moved out to a backup folder outside the repository (`mv`), still unread (commit
`2c1da2f`). The writer did not open, grep, diff or `git show` those files at any commit, nor
parallel-rdp's source, nor angrylion, ares, cen64, MAME's RDP, mupen64plus plugins,
gopher64, simple64 or Dillon's n64. The `seeded_faults.py` entries for M4b (which quoted
lines of the old modules) were replaced by line number without being displayed. Two
exposures to report: listing NOTICE.md's headings showed the first 60 characters of two
lines of its parallel-rdp section (file names, no code), and this file's M4a paragraph
(lines 67-72) was skipped but its neighbours were read.

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Display Processor", "/Commands", "/Pipeline", "/Hazards", "Coverage Unit", "Color Combiner" (the pinned revisions in `reference/wiki`) | CC BY-SA 4.0 | the document: word layouts and formats, the stages and their order, the combiner's inputs and clamp, the blender equation, dither matrices, coverage and Z modes, the convert matrix, the LOD's tile rule, the hazards; cited DOC in the code | clean |
| the rest of n64-python: `rdp/core.py`, `rdp/interface.py`, `rdp/timing.py`, the tests (`tests/test_m4b.py` kept unchanged as the expectations), docs/rdp.md's behaviour descriptions, decisions.md, `validation/detect_parallel_rdp*.py`, `scripts/parallel_rdp/prdp_run.cpp` (our driver) | MIT (ours) | the public interface the new modules had to keep; the behaviours to reproduce | clean |
| parallel-rdp-standalone `388d70f`, built in scratch by `scripts/parallel_rdp/build.sh` and run as a black box (command words and RDRAM in, RDRAM out) | MIT | probes: every rule n64brew does not give was measured from its outputs and written in this repository's own arithmetic, tagged OBSERVED (black box) (list below) | clean (outputs only) |

**The black-box probes** (scratch scripts outside the repository, 2026-12-07,
not committed): coverage of one-subline triangles swept across a pixel (the checkerboard's
sample positions, the 15-bit X), random triangles with random slopes and scissors (the
walker: X >> 1 and slope >> 3 a quarter line, 27-bit wrap, subpixel scissor), AA-off
rejection by the first sample; shade, Z and S/T with random gradients and threshold
searches on the start value (the line start: 9 bits dropped, the edge fraction's 8 bits,
the `off` lines' three quarters of dV/de - dV/dy, 10 bits kept; the step's dropped bits;
the coverage correction at the first covered sample and its granularity per attribute);
the perspective divide swept over every 16-bit W from 0x1000 to 0x7FFF with four S and T
values (49,152 samples: the 64 knots and their straight lines, reproduced by the formula
2^20 / (64 + i) with knot 6 one lower, which is how the table is generated here; nothing
was copied); the combiner with constant shades and every K4 value (the shade's clamp, the
A/B/D and C sign rules); 800 blender probes and sweeps (the weights, the 255 alpha, the
3-bit memory-coverage path and its dz shifts), the divide; the alpha fixups, alpha dither
and RGB dither on both sizes; 1000 Z probes over the four modes, dz, coverage and memory
coverage; the dz code (read back through the blender's shift); texture clamp, shift wrap,
CI4 without a TLUT, the YUV conversion step (every K and channel value) and its texel in
bilinear mode, YUV texels in TMEM, the LOD's tile, fraction, detail, sharpen and
min_level. Each rule is tagged where it is used. The detector differences left were
classified by ablation: on each differing case, each othermode feature (and the combiner's
TEX1 input, the YUV format) was switched off in turn and both models rerun until their
outputs agreed (scratch `classify.py`, not committed).

**Facts carried over from docs/rdp.md** (allowed by the brief, re-measured where it
mattered): the rule names in rdp.md's "M4b as built" (15 fractional bits, the edge fraction,
"10 bits dropped", the off lines, the shade's correction) pointed the probes; every one of
them was re-derived from black-box outputs before use.

**What the writer brings.** The writer is a language model whose training may include
public RDP implementations' source; nothing was transcribed from memory, the structure is
this repository's own, and every bit-level rule above was fitted to black-box measurements
before it was kept. This is stated so the claim is not stronger than the evidence.

**The colour image formats (2026-12-23).** The rewrite left out the 8-bit, 4-bit and non-RGBA
16-bit colour writes that this repository's documents described. They were written again
from n64brew's "Set Color Image", those documents' sentence, and
`validation/rdp_image_probe.py`'s black-box outputs of ares v148. The old modules stay
unread: the git history was searched only through documents, tests and commit messages.

## What was read while writing M3 and M5 (2026-12-08, work-queue w5-console-m1)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Video Interface", "Video DAC", "Audio Interface", "Serial Interface", "PIF-NUS" (the RAM protocol and joybus frame sections), "Joybus Protocol", "Flash" (the pinned revisions in `reference/wiki`) | CC BY-SA 4.0 | facts: register layouts, the counter and V_INTR rules and errata, the scale registers, the AI's double buffer and delayed carry, the SI's packets and registers, the frame's parse and execution, joybus commands, checksums, FlashRAM commands and IDs; cited DOC in `vi.py`, `ai.py`, `pif.py`, `joybus.py`, `saves.py` | clean |
| US 5,742,277, "Antialiasing of silhouette edges" (Gossett and Van Hook, Silicon Graphics), the USPTO's image PDF, OCR'd in scratch (copy outside the repository) | US patent: a public record, facts only | the VI's AA method (FIG. 11's neighbourhood, the penultimate extremes, claims 6 and 7) and the divot filter, written in this repository's own form, cited DOC in `vi.py` | clean (facts) |
| krom's `RCP/VI/CoverageTest`, `Interrupt/VI`, `Interrupt/VIScrolling*`, `FrameBuffer/*`, `Input/*` .asm files and LIB macros (`N64_GFX.INC`'s `ScreenNTSC`, `N64_INPUT.INC`'s button constants and PIF frame) (PeterLemon/N64 7085543) | Unlicense | the programs' VI setup and checks (`validation/run_krom_vi.py`); the controller's button bit order (TEST ROM, U11) | clean |
| SaveTest-N64 `savetest.c` (`cart_detect_save_type`) (meeq 74235925) | Unlicense | what its screen means (`validation/run_savetest.py`) | clean |
| nemu64-test `src/tests/pif_memory/mod.rs` (9a8b9f7) | MIT | checked that the PIF RAM rules it tests are unchanged | clean (already cited) |
| emu-tools `tools/ares/README.md`, `run.py` (`read_pif`) | MIT (ours) | the PIF locator's names and order (`pif_rom.py`) | clean |

**Not opened:** any emulator's VI, AI, SI, PIF or joybus source (ares, cen64, parallel-rdp,
MAME, angrylion, mupen64plus, gopher64, simple64, Dillon's n64), the PIF-SM5 disassembly
the PIF-NUS page links (GenericHeroGuy/pif-sm5-rom: firmware transcription, excluded), the
PIF ROM, CIC or IPL3 code. No detector was run this sitting: the one detector comparison
(krom's `CoverageTest.png`, a MAME-sized picture) is a picture beside a test ROM.
**What the writer brings:** the writer is a language model whose training may include
emulators' VI code; nothing was transcribed from memory, and every filter rule is either
the patent's or marked HYPOTHESIS where it is a choice.

## What was read while writing M4c and the owed judges (2026-12-08, w5-console-m1)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew "Reality Display Processor/Commands" (Set Key GB/R, Fill Triangle's notes, Set Other Modes), "/Pipeline" (Copy, Fill, Synchronization), "/Hazards" (pinned revisions) | CC BY-SA 4.0 | facts: the key formula and fields, COPY's 64-bit steps, the FILL triangle deadlock, SYNC_FULL; cited DOC in `rdp/` | clean |
| parallel-rdp-standalone `388d70f`, the binary built in era3-55's scratch folder, run through our driver | MIT | black-box probes only (scratch scripts outside the repository, 2026-12-08, not committed): COPY triangles' steps, lanes, alignment and right-major walk; the FILL/COPY span's quarter-line rule and the scissor; chroma key (no effect found); written in this repository's arithmetic, tagged OBSERVED (black box) | clean (outputs only) |
| nemu64-test `src/tests/rdp/{mod.rs,filled_triangle.rs}`, `src/rdp/rdp.rs`, `rdp_assembler.rs` (set_blendcolor), `src/graphics/color.rs` (ARGB8888), `src/tests/rsp_timing/mod.rs`, `src/tests/cop0/compare.rs`, `src/tests/testlist.rs`, `src/tests/mod.rs`, `Cargo.toml` (9a8b9f7) | MIT | what the tests assert and how they wait; the features' levels; the colour model behind the filled-triangle expectations | clean |
| krom's `Sound/*` .asm files (7085543) | Unlicense | the AI setup and which file is the AI's buffer (`run_krom_sound.py`) | clean |
| emu-tools `tools/ares/README.md` (audio.wav is the DAC's samples, 1:1) | MIT (ours) | how to read ares's sound | clean |

**Not opened:** parallel-rdp's, ares's, MAME's, cen64's, angrylion's or any other emulator's
RDP, VI or AI source; the M4b modules moved aside in era3-55. ares and MAME were run as
programs only (detectors). **What the writer brings:** as for M4b's rewrite: nothing
transcribed from memory; every rule fitted to black-box outputs or DOC, or marked
HYPOTHESIS.

## What was read while writing M6's fifth sitting (2026-12-09)

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| krom's `CPUTest/CPU/TIMINGNTSC/CPUTIMINGNTSC.asm`, `CPUTest/CP1/TIMINGNTSC/CP1TIMINGNTSC.asm`, `LIB/N64_GFX.INC` (ScreenNTSC), `RCP/VI/CoverageTest/CoverageTest.asm` (7085543) | Unlicense | what the timing rows measure and their check data; krom's VI register values, reused as numbers in `validation/vi_probe.py` | clean |
| nemu64-test `src/tests/timing/` test names (9a8b9f7) | MIT | to confirm no row times an RCP register read | clean |
| nust64 0.4.1's README and `src/rom.rs` (section layout, entry, padding) | MIT | how to give it an ELF (`vi_probe.py` writes its own minimal ELF); nust64 is run as a tool, nothing copied | clean |
| n64brew "Video Interface" (DEDITHER_ENABLE), "ROM Header", "Clock Timing" (pinned revisions) | CC BY-SA 4.0 | facts, cited DOC | clean |
| emu-tools `tools/ares/README.md` | MIT (ours) | how to run ares | clean |

ares (v148 @ 0aafd85, via ares-n64-detector) ran as a program only, on krom's CoverageTest
and on our own probe ROMs (`validation/vi_probe.py`: MIPS words written here, libdragon's
open IPL3 through nust64, no Nintendo code); its pictures were read, its source was not
opened (nor parallel-rdp's, MAME's or any emulator's VI). **What the writer brings:** every
filter rule changed this sitting was fitted to those pictures, each named variant scored
against them, and is tagged OBSERVED.

### M6, sixth sitting (2026-12-10)

ares again ran as a program only, now on `validation/rdp_probe.py`'s probe ROMs (our MIPS
words and RDP command lists, libdragon's open IPL3 through nust64 0.4.1, installed with
`cargo install --locked` into a scratch folder) and on Super Mario 64, Mario Kart 64,
Star Fox 64 and Banjo-Kazooie (USA) from `NO_INTRO_DIR`, read in place; its pictures were
read, its source (and paraLLEl-RDP's) was not opened. Game code was not decoded. **What
the writer brings:** the candidate rules tried for the coverage write and the blend test
were the documented clamp, the wrap the code had, and "the pixel's own coverage less one";
the last is a rule the writer has met in emulator code before (general background, not
opened this sitting, nothing transcribed). It was kept only because the probes chose it:
every rule is scored against ares's pictures and tagged OBSERVED.

### M6, seventh sitting (2026-12-10): the RDP's noise

Read: n64brew's Set Combine Mode and Set Other Modes (the pinned pages in `reference/wiki`,
facts only); the README of Thar0/RDP-Noise (fetched as text through the GitHub API, not
cloned; the repository has no licence, so its README's facts only: the three LFSR
polynomials; its C and Python sources were never opened or fetched; sources.md row added).
ares (and MAME 0.285, once, for a second opinion that the halo exists: its pictures only)
ran as programs; their sources, and paraLLEl-RDP's, were not opened (the copies under
`reference/src` stayed unread). Star Fox 64's code was decoded in scratch only (a dozen
instructions around the store of the flare's primitive colour, to see that its alphas are
constants), never committed. **What the writer brings:** that the noise dithers were the
cause came from bisecting the game's own list in the replay and from a scratch run with
random noise, not from any emulator's code; the LFSR's word-at-a-time stepping and the
x^n mod p jump are textbook GF(2) arithmetic.

## R4: the PIF boot (2026-12-12)

Read: n64brew's PIF-NUS, CIC-NUS and Initial Program Load (the pinned pages in
`reference/wiki`, facts only; the IPL1 disassembly section of Initial Program Load was
**not** read, only its IPL2 and IPL3 prose); ares's `ares/n64/pif/pif.hpp`, `pif.cpp` and
`hle.cpp` at `6e67c8b` (ISC, code OK with notice per sources.md; read for facts, nothing
transcribed: the PIF's command byte at power-on, its descrambling of the CIC's nibbles four
times for the checksum, its boot word's os-info nibble); `ares/n64/cic/` was only searched
for a provenance comment (none), its 6105 challenge **not** opened (lineage not
established: U10 stays); libdragon's `boot/ipl3.c` and `entropy.c` (Unlicense, pinned) for
what its open IPL3 does with C0_COUNT and DMEM 0. MAME 0.285 ran as a closed box: its
handover registers (`scripts/mame_handover.py`) and, in scratch, its debugger's
watchpoints on PIF RAM (the CPU's reads and writes of 0x1FC007C0-0x1FC007FF: data and
cycle counts, no PC, nothing of the PIF ROM).

**The firmware rule kept.** The player's PIF boot ROM (MAME's `n64.zip`, member
`pifntsc.bin`, found through `MAME_ROMPATH`) was run on the core and never read, printed or
disassembled: the scratch observers logged I/O addresses and register values only, and
withheld every word moved to or from SP memory and cartridge ROM. The board keys nothing to
the ROM's words or addresses but one: the `ra` IPL2 leaves (0xFFFFFFFFA4001550 NTSC,
0xFFFFFFFFA4001554 PAL), which a 6105 IPL3 needs. It entered boot.py by Aubrey's ruling of
2026-12-12, tagged OBSERVED: a register value read at the IPL3's first instruction of the
board's PIF boot (19 cartridges and test ROMs, every CIC, both regions; MAME 0.285's
handover agrees on NTSC), never read from the ROM (status.md, "R4 addendum").

**What the writer brings:** the PIF's and CIC's models are the wiki's descriptions; the
command byte at power-on (0, not the page's 0x80) was found by watching the board's run
(the CPU kept reading the command byte), MAME's PIF RAM traffic and ares's state machine;
the 6105 gap by giving the functional boot one PIF-booted handover register at a time.

## The libdragon test ROMs (2026-12-12)

No `src/` change. Read for the runner `validation/run_libdragon.py` (what the programs print
and which buttons they take): libdragon's `tests/testrom.c`, `test_cache.c`, `test_ticks.c`,
`include/dragonfs.h`, `src/dma.c` (`e356bf3`, Unlicense); mimi's `src/` (`7dcf057`, MIT) and
n64_controller_test's `main.c` (`5cba2c2`, MIT), in emu-tools-gpl's checkouts of them. Nothing
copied: the scripts, the verdict parser and the edge filter are ours. The ROMs are emu-tools-gpl
`tools/n64-testroms`' outputs (its README: libdragon's host tools are GPL, so it is built there;
the ROMs hold no GPL or Nintendo code: libdragon's open IPL3), read in place by SHA-1, never
copied here. ares ran as a program (emu-tools `tools/ares` 0.2.0): its pictures and ISViewer
text were read; for the tool's ISViewer option ares's ISC `cartridge/isviewer.cpp` and its
tracer headers were read in emu-tools (code OK with notice), nothing of them in this repository.

## Cartridges into play (2026-12-13 to 2026-12-20)

Gathered from docs/status.md's sittings of these dates (2026-12-21, the public-readiness
pass); each sitting's own section has the detail.

| Source | Licence | How it was used | Verdict |
| --- | --- | --- | --- |
| n64brew VI_H_VIDEO, Video DAC, Video Interface (gamma), Set Other Modes, Joybus Protocol (pinned revisions) | CC BY-SA 4.0 | facts, cited DOC: the left blank, the gamma's square root and 7-bit DAC, the random alpha threshold's existence, the stick bytes | clean |
| ares `ares/n64/rdp/io.cpp`, `rdp.cpp`; `ares/n64/rsp/rsp.hpp`; `ares/n64/pi/dma.cpp` (v148 `0aafd85`, 2026-12-13) | ISC | facts only, tagged OBSERVED: DPC_CLOCK's counting; a taken branch's bubble and a store-after-load stall (recorded in rsp-python); 28 RCP cycles per 128-byte PI buffer, one witness of pi.py's FITTED value; NOTICE.md | clean (notice kept) |
| ares `ares/n64/cpu/dcache.cpp`, `cpu.hpp`, `memory.cpp` (2026-12-16) | ISC | facts only: what ares charges a cached load and store, to explain a timing split; no `src/` change | clean |
| ares `ares/n64/rdp/render.cpp` `syncFull` (2026-12-19) | ISC | one fact: ares raises the DP interrupt at SYNC_FULL with no RDP time; no `src/` change; NOTICE.md | clean (notice kept) |
| nust64 0.4.1 | MIT | run as a tool (installed in scratch with `cargo install --locked`) to build our probe ROMs | clean |

ares v148 (emu-tools `tools/ares` 0.2.0-0.3.0) otherwise ran as a program:
their pictures, ISViewer text and register traces were read (a patched ares in scratch for
the RSP's COP0 traffic, registers only). The cartridges were the player's own, read in place
from `NO_INTRO_DIR`, and n64-rust-fast's `play` was used as a tool for long runs (its
states byte-identical to this board's by its ladder). Game code was decoded in scratch only,
never committed: Ocarina of Time's boot microcode (its check of the RSP registers the 6105
IPL3's RSP program leaves) and Super Smash Bros.'s two random generators. Controller
scripts in `validation/inputs/` are our own button and stick presses, no game data.
**What the writer brings:** the gamma rule and the alpha threshold's bits were fitted to
black-box probes (`validation/vi_probe.py`, `validation/rdp_probe.py`) and are tagged
OBSERVED or HYPOTHESIS; the timing explanations (GoldenEye 007, Super Smash Bros., the
cached load and store) are measurements and counterfactual runs, no rule taken from ares.

**The sitting of 2026-12-22** (six cartridges into play under the stick; docs/status.md):
no new outside source and no `src/` change. ares v148 ran as a program through emu-tools
`tools/ares` 0.3.0 (pictures compared, OBSERVED), n64-rust-fast as a tool for the long runs;
the controller scripts added to `validation/inputs/` are our own presses. Nothing in it comes
through a set-aside lineage (noted by the documents audit of 2026-12-22).

## The 6105 challenge (2026-12-23)

cic.py's `answer_6105` was found from answers, not from a description: ares v148 ran as a
closed box through emu-tools `tools/ares` (ISC; a program), sent challenges of our own
choosing by `validation/cic_probe.py`, and the rule was fitted to the answers hypothesis by
hypothesis (pif-cic-boot.md, "The 6105 challenge", has the batches and the hypotheses).
Only H1, H7 and H8 were written before their batch was run; H2 to H6 were formed and tested
on batch 1 after it had been seen (a fit); batch 0's hypothesis is not in the notebook. ares's `ares/n64/cic/` was **not** opened (sources.md: its
algorithm's lineage is not established). UltraCIC_C and the other CIC and PIF firmware
transcriptions stay excluded and unread. The probe runs behind the IPL3 of the player's own
6105 cartridge, read from the romset in memory and passed to the run, never printed, read
for content or committed; the probe ROM stays in the run's scratch folder. The header check
in `cic_probe.py` (`CHECK`) is a value that IPL3, run on the board, computes over our
program; no IPL3 bytes are in it.

**Memory disclosed.** The agent that did the work said, before the first batch, that it
recalled the general shape of a published form of this algorithm (a nibble at a time, a
small key, two sixteen-entry tables, a multiply-add) and parts of it; after the two tables
were fitted it found them familiar, and cannot say how much of that is recall and how much
is recognition. Both halves hold at once: the evidence is the batches' recorded answers,
and the hypotheses tested on them were chosen by an agent who recalled the shape. No line
was written from memory; the rule's form (an affine step of 5 and a key from two tables
chosen by one bit, set from the answer two places back) can be reached from the records by
dependency tests alone, and an independent reviewer, who also recalls a published form, did
so and reached the same rule. Neither memory was checked against any source. The evidence: 14,140
answers counting repeats, 11,000 of them random challenges the fit had not seen (5,000
predicted in a file before they were asked, 6,000 compared with the rule in code). Tagged OBSERVED (ares): it is ares's behaviour, not a console measurement.

## The public-readiness check (2026-12-21)

- pcengine-python's `scripts/provenance_check.py` run over this tree against
  `reference/src` (1,019 files: ares's N64 parts, parallel-rdp, cen64 without `rdp/`,
  libdragon, krom, nemu64-test, n64-systemtest, n64memtest, mimi, n64_controller_test,
  SaveTest-N64, tex_sampling_rom, all permissive): 209 file pairs with hits, every one read.
  Most are NOTICE.md's licence texts. The rest are facts with their sources named: the
  CIC seeds and IPL2 checksums in `cic.py` (DOC: n64brew PIF-NUS's table, which ares's
  `cic.cpp` also holds), COP0 register names in `validation/run_pif_boot.py`, RDRAM
  register values in `rdram.py` (libdragon's open IPL3, credited), the DPC register names
  in `validation/run_krom_rdp.py` (krom's, Unlicense), the RDP commands' names, lengths and
  bit-field positions in tests, `scripts/parallel_rdp/prdp_run.cpp` and rdp.md (DOC: n64brew),
  RGBA5551 packing in `framebuffer.py` and a test, and game titles in the census (No-Intro's
  names, which ares's game database also holds). No transcription found.
- A scan of the tracked tree: no machine paths or e-mail addresses (the git history keeps a
  few scratch-folder paths in docs from before 2a4f039, removed from the tree since); no
  firmware or cartridge bytes (the PIF tests use n64brew's scramble examples and a counting
  pattern; `tests/detectors/census-nointro-n64.txt` holds No-Intro names, sizes, CRC-32s of
  IPL3 regions, header game codes and the BIOS files' SHA-1s, no bytes); SPDX headers on
  every source file (JSON, JSONL and the generated census are data, without comments).

## Author respect

No fact, constant, rule or verdict in this repository (M1 to M6, R3, R4 and the cartridge
sittings to 2026-12-20) comes through a set-aside lineage (furrtek and his lineage: none of
the N64 sources here derive from his work; checked again 2026-12-21 against
emulator-lineage docs/sources.md "set aside (author's wishes)").

## Repository hygiene

- `reference/` is git-ignored; `reference/src/n64_pi_dma_test` (unlicensed) moved aside to
  a backup folder outside the repository and its pin removed
  (LICENCE-ISSUES row 43); `reference/src/rsp-ruination` (unlicensed, rsp-python rung 4's
  detector) moved aside unopened to the same folder (`.../rsp-ruination`) by M2b (era3-42,
  2026-12-04; `mv`, never opened before or while moving) and its pin dropped
  (`Dillonb/rsp-ruination` `511b8385f922591b976122beeb95a210590d707e`, recorded in the
  commit message). It is run only from emu-tools-gpl `tools/rsp-ruination` (era3-44)
  through `$EMU_TOOLS_GPL`; this repository reads only that tool's documented outputs.
- `reference/build/nemu64-test-9a8b9f7.z64` (MIT, built here; libdragon's IPL3, Unlicense) is
  ignored, never committed.
- `provenance_check.py` (pcengine-python) was not run in M1 (the repository was local then);
  it was run before publishing, 2026-12-21 ("The public-readiness check" above).
