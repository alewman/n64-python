<!-- SPDX-License-Identifier: MIT -->
# Sources met in the N64 Phase 0: proposed rows for emulator-lineage's sources.md

sources.md belongs to its owner tonight (the sources agent); these rows are proposed, not
added. Licences checked 2026-11-25 by the repository's licence metadata and LICENSE file,
except where marked.

| Source | Terms | Proposed verdict | Notes |
| --- | --- | --- | --- |
| n64brew wiki (n64brew.dev, Miraheze) | CC BY-SA 4.0 (page footer) | facts only | like the NESdev wiki; pinned by revision id (n64-python, vr4300-python `scripts/pinned_wiki.json`). Its pages link firmware transcriptions (below): those parts stay out |
| NEC VR4300 User's Manual U10504EJ7V0UMJ1 | NEC, all rights reserved | facts only, cite page | from the wiki's file store |
| MIPS R4000/R4400 User's Manual, 2nd ed. (Heinrich) | MIPS, all rights reserved | facts only, cite page | MIT CSAIL mirror |
| Nintendo/SGI SDK documents on ultra64.ca (RDP Command Summary, RSP Programmer's Guide, programming manual, R4300 RISC Processor Specification) | Nintendo/SGI copyright, leaked | facts only, cite page | like the leaked YM2612 binder; not fetched yet |
| nemu64-test (thelemmy), n64-systemtest (lemmy-64) | MIT | code OK (with notice) | self-checking hardware test ROMs; the main CPU and RSP judges |
| PeterLemon/N64 (krom) | Unlicense (repository LICENSE) | code OK | **differs** from PeterLemon/SNES (no licence, row in sources.md); ROMs carry Nintendo's 6102 IPL3: run only, never shipped |
| libdragon | Unlicense | code OK | its `boot/` IPL3 is open: homebrew and test ROMs can boot with no Nintendo code |
| parallel-rdp (Themaister) | MIT | code OK (with notice), comparator | GPU compute RDP |
| ares (N64 parts) | ISC | code OK (with notice), comparator, tier 5 | **its repository carries `ares/System/Nintendo 64/pif.ntsc.rom`, `pif.pal.rom` (1,984 bytes each, the PIF boot ROM's size) and `mia/Firmware/Nintendo 64/cic.*.rom`, `pif.sm5.rom` (1 KiB, the SM5 firmware's size)**: provenance not established, never fetched; sparse checkouts must exclude those paths |
| cen64 | BSD-3-Clause | code OK (with notice), comparator | its `rdp/` directory (`n64video.c`) is angrylion's RDP under other terms: excluded |
| angrylion-rdp-plus | MAME's pre-2016 non-commercial licence (`MAME License.txt`) | closed box only, in emu-tools-gpl2 if ever built | non-commercial: incompatible with MIT |
| mupen64plus | GPL-2.0 (repository metadata not asserted; project states GPL) | closed box only | never read |
| gopher64 | GPL-3.0 | closed box only | |
| r64emu (rasky) | GPL-3.0 | closed box only | |
| MiSTer N64_MiSTer (Robert Peip) | GPL-3.0 | closed box only (tier 4) | |
| Dillonb/n64 (dgb-n64) | no licence file | excluded as source; closed box only | |
| Dillonb/n64-tests, Dillonb/rsp-ruination, rasky/n64_pi_dma_test, Mr-Wiseguy/N64-Cache-Emulation-Tests | no licence stated | run only, nothing committed; the source repositories are not kept in MIT repositories (rasky's and Dillonb's rsp-ruination moved aside 2026-12-04, run from emu-tools-gpl `tools/n64-pi-dma-test` and `tools/rsp-ruination`) | test ROMs (not emulators); n64_pi_dma_test's dumps are hardware measurements (facts) |
| bigbass1997/n64-tests | BSD-2-Clause | code OK (with notice) | |
| wermipls/mimi, Ryzee119/n64_controller_test, Mr-Wiseguy/tex_sampling_rom | MIT | code OK (with notice) | test ROMs |
| meeq/SaveTest-N64, rasky/n64memtest | Unlicense | code OK | test ROMs |
| Nintendo test programs in No-Intro N64 ("Nintendo 64 Test Cartridge", "64GB Checker", "Controller Kensa-ki", "Dolphin Controller Test", "3D Model RGB Test Program") | Nintendo's copyright | run in place as judges, never copied, committed, disassembled or read | like the GBA aging cartridges |
| GenericHeroGuy/pif-sm5-rom, UltraCIC_C (jago85), UltraPIF_MCU, jago85/PifChecksum, decompals N64-IPL | transcriptions or disassemblies of Nintendo firmware | excluded | the firmware rule (charter rule 9); the wiki's own IPL1 listing is excluded likewise |
| n64crc, rasky/chksum64 | not checked | not checked | the IPL3 checksum algorithm; check before use |
| MAME `n64.zip` (`pifntsc.bin`, `normpnt.rom`, `normslp.rom`) | Nintendo firmware; MAME-dumped RDP tables | run in place only | |

## Met in M1 (era3-12, 2026-12-04): proposed rows

| Source | Terms | Proposed verdict | Notes |
| --- | --- | --- | --- |
| nust64 0.4.1 (rust-n64/nust64, crates.io; Luke Stadem) | MIT (crate metadata and LICENSE) | code OK (with notice); a build tool | embeds libdragon's open IPL3 r7 binaries (Unlicense); used once to build nemu64-test |
| Rust nightly-2026-07-16 with rust-src, LLVM MIPS back end, rust-lld | MIT / Apache-2.0 (with LLVM exception) | build tools | nemu64-test's toolchain |
| rasky/n64_pi_dma_test | no licence stated | dumps as data, read only from emu-tools-gpl `tools/n64-pi-dma-test` (LICENCE-ISSUES row 43) | no longer kept in `reference/` |
