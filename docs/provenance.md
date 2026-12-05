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

## Author respect

No fact, constant, rule or verdict in M1 comes through a set-aside lineage (furrtek and his
lineage: none of the N64 sources here derive from his work; checked against emulator-lineage
docs/sources.md "set aside (author's wishes)").

## Repository hygiene

- `reference/` is git-ignored; `reference/src/n64_pi_dma_test` (unlicensed) moved aside to
  `/data/backup/n64-python-reference-unlicensed-2026-12-04/` and its pin removed
  (LICENCE-ISSUES row 43); `reference/src/rsp-ruination` (unlicensed, M2's judge) is still
  on disk, unused by M1: M2 moves it to emu-tools-gpl the same way.
- `reference/build/nemu64-test-9a8b9f7.z64` (MIT, built here; libdragon's IPL3, Unlicense) is
  ignored, never committed.
- `provenance_check.py` (pcengine-python) was not run in M1: the repository stays local until
  M2 (decision 12); run it before any publishing.
