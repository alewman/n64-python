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
| parallel-rdp (the commit in `scripts/pinned_repos.json`) `parallel-rdp/rdp_device.cpp` (triangle and attribute decoding, othermodes, combine, set tile, rectangles, convert, keys, `clear_hidden_rdram`), `rdp_renderer.cpp` (triangle fixups, span allocation, derived attributes, dz, combiner constants, convert, primitive depth, the combiner-use rules), `shaders/span_setup.comp`, `coverage.h`, `interpolation.h`, `perspective.h`, `clamping.h`, `combiner.h`, `texture.h`, `dither.h`, `blender.h`, `depth_test.h`, `z_encode.h`, `memory_interfacing.h`, `shading.h`, `depth_blend.comp`, `noise.h` | MIT | read for the arithmetic n64brew leaves open, each fact tagged OBSERVED with its file in `rdp/raster.py`, `texture.py`, `pixel.py`, `pipeline.py`; the perspective divide's 64-pair table is the one data table taken (with the notice); the code was written here in its own structure (spans as a whole, the lags as data, snapshots for the corruption), in the same session as the files were read: the arithmetic follows theirs step for step where it is a fact (bit widths, roundings, orders), which is the brief's "best-supported reading"; the blender's divider table (`luts.hpp`) was not read or used; its noise hash was not followed | cite (NOTICE.md) |
| parallel-rdp-standalone (388d70f), built outside the repository (M4a's build) | MIT | run as a black box by `validation/detect_parallel_rdp_m4b.py` | cite (NOTICE.md) |

parallel-rdp's authors state its arithmetic is bit-exact against angrylion-rdp-plus (MAME's
old non-commercial licence: a closed box here). The facts taken are facts (bit widths,
roundings, a reciprocal table), cited to the MIT source they were read in; no angrylion file
was opened, and the `angrylion-rdp-plus` submodule stays unchecked-out (checked 2026-12-07).
Whether facts whose origin is a non-commercial emulator need Aubrey's word is recorded for
him in the era3-47 report (the M4a precedent read parallel-rdp the same way).

## Author respect

No fact, constant, rule or verdict in M1, M2a, M2b, M4a or M4b comes through a set-aside lineage (furrtek and his
lineage: none of the N64 sources here derive from his work; checked against emulator-lineage
docs/sources.md "set aside (author's wishes)").

## Repository hygiene

- `reference/` is git-ignored; `reference/src/n64_pi_dma_test` (unlicensed) moved aside to
  `/data/backup/n64-python-reference-unlicensed-2026-12-04/` and its pin removed
  (LICENCE-ISSUES row 43); `reference/src/rsp-ruination` (unlicensed, rsp-python rung 4's
  detector) moved aside unopened to the same folder (`.../rsp-ruination`) by M2b (era3-42,
  2026-12-04; `mv`, never opened before or while moving) and its pin dropped
  (`Dillonb/rsp-ruination` `511b8385f922591b976122beeb95a210590d707e`, recorded in the
  commit message). It is run only from emu-tools-gpl `tools/rsp-ruination` (era3-44)
  through `$EMU_TOOLS_GPL`; this repository reads only that tool's documented outputs.
- `reference/build/nemu64-test-9a8b9f7.z64` (MIT, built here; libdragon's IPL3, Unlicense) is
  ignored, never committed.
- `provenance_check.py` (pcengine-python) was not run in M1: the repository stays local until
  M2 (decision 12); run it before any publishing.
