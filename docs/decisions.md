<!-- SPDX-License-Identifier: MIT -->
# Decisions

Where each open decision at the end of [handoff-brief.md](handoff-brief.md) stands, recorded
2026-12-04 (work-queue task era3-12, M1) so the build never stops to ask. The brief stays
the Phase 0's record; this file is the current status.

- **taken (provisional)**: a structural or chip-level choice taken by default under
  Aubrey's rule of 2026-11-12 (take the Phase 0's recommendation, mark it provisional);
  the row says what would change it.
- **Aubrey**: a policy question only Aubrey answers; the build proceeds on the stated
  fallback.

Counts: 10 taken (provisional), 3 Aubrey. Chip-level choices per milestone below.

| # | Decision | Status | What the build does |
| --- | --- | --- | --- |
| 1 | Names | taken (provisional) | Repository `n64-python`, package `n64_python`, class `N64` with a `MachineRow(region, memory_mib, vr4300_prid, mi_version)` (machine.py); cores `vr4300-python` and `rsp-python`. |
| 2 | The RSP as its own core | taken (provisional) | `rsp-python` exists (rung 0 at `0725d26`): it is a CPU (the chip rule's CPU exception). The board keeps the SP interface (`sp.py`: DMEM, IMEM, the SP registers, SP DMA) and gives the core a memory object at M2. |
| 3 | The RDP in the board | taken (provisional) | A board package from M4 (no second user in the family: the chip rule). Built in M4a (era3-46): `n64_python.rdp` (`interface.DPC`, `core.RDPCore`, `timing`), pin-shaped: command words in, an RDRAM port out, a SYNC_FULL pin. |
| 4 | The RDP's modelling level | taken (provisional, M4) | Pixel by pixel with the documented hazards modelled from their one-pixel lags; the corruption tables as data; every "TBC" row HYPOTHESIS. M4a builds the modes that need no pipeline (FILL, COPY, loads) with no time (below); M4b (era3-47) builds the pipeline: spans evaluated in the RDP's order with the lags as a table (`rdp/timing.py` `LAG`), each pixel carrying its attribute snapshot, n64brew's corruption table applied to the pending pixels (`CORRUPTION`); rdp.md, "M4b as built". |
| 5 | Boot | taken (provisional) | **Functional boot first** (B): `boot.py` performs IPL1-IPL2's observable effects; the cartridge's own IPL3 then runs on the core, never read or copied. The player's PIF ROM through `N64_PIF_ROM` (read in place) becomes its judge in M7. A functional IPL3 only later, for speed, in the Rust tiers. **R4 (2026-12-12):** the PIF boot built (`N64.pif_boot`, the ROM from `MAME_ROMPATH`) and judging the functional boot (validation/run_pif_boot.py: 8 / 8, five CICs); the functional boot stays the default ("R4" below). |
| 6 | The 6105 challenge | taken (provisional, M7) | Deferred to M7: look for a clean-room description first; else the player-supplied path, else a named concession. R4 (2026-12-12): the 6105 boot exchange (seed 0x91, the IPL2 checksum) works through the PIF boot; the run-mode challenge stays unanswered (U10: the wiki does not describe the algorithm; ares implements it without naming a source, so it was not opened). Other CICs answer it bit-inverted (DOC). **2026-12-23: answered by observation.** ares run as a closed box (its `ares/n64/cic/` still unopened; sources.md row of ares's PIF) answered challenges of our choosing; the rule was found from 1,070 of them and answered 11,000 unseen random ones as ares did (5,000 predicted in a file first) (cic.py `answer_6105`, pif-cic-boot.md "The 6105 challenge"). OBSERVED (ares), not the console's: U10 narrowed to that. **Open: publication waits for the owner.** This is none of the three paths above: it is the owner's word on using ares's answers, which the line below reserved, and no record of that word is here yet. |
| 7 | Gate without sweeps | taken for this board | Test ROMs plus curated slices started from Rust-tier save states; no library sweep in Python, ever (the board's gate; recorded in docs/validation.md). Whether it becomes an era-3 methodology rule is Aubrey's (the methodology is his document): proposed in the era3-12 report. |
| 8 | Save-type metadata | taken (provisional, M5) | ares's per-game table with its notice, `SPDX-License-Identifier: MIT AND ISC` on that one data file, the notice in NOTICE.md. Nothing built in M1. |
| 9 | Transfer Pak | taken (provisional) | After M5, pinning gameboy-python for the GB cartridge. |
| 10 | nemu64-test build | taken (done 2026-12-04) | Built once in a scratch directory outside every repository (docs/validation.md, "nemu64-test build": the exact command, the toolchain, the ROM's SHA-256); `nust64` 0.4.1 is MIT on crates.io and embeds libdragon's open IPL3 r7 (Unlicense); the toolchain (Rust nightly-2026-07-16, rust-src, LLVM's MIPS back end) is MIT/Apache-2.0. The ROM is kept in git-ignored `reference/build/`, never committed. |
| 11 | Unlicensed test-ROM repositories in `reference/` | **Aubrey** | Fallback in force: run only, nothing committed. Since 2026-12-04 the family rule (CLAUDE.md; LICENCE-ISSUES row 43) is read as covering unlicensed *source* repositories: rasky's n64_pi_dma_test, which M1 needs, moved to emu-tools-gpl (`tools/n64-pi-dma-test`, read through `$EMU_TOOLS_GPL`); `reference/src/rsp-ruination` (no licence, rsp-python rung 4's detector) was moved aside unopened on 2026-12-04 by M2b (era3-42) to a backup folder outside the repository, its pin dropped from `scripts/pinned_repos.json` (`Dillonb/rsp-ruination` `511b8385f922591b976122beeb95a210590d707e`); it is run only from emu-tools-gpl `tools/rsp-ruination` (era3-44) through `$EMU_TOOLS_GPL`, and this repository reads only that tool's documented outputs. Dillon's n64-tests release zip (binaries, no licence) is read in place from vr4300-python's ignored `reference/test-roms/`: whether unlicensed test-ROM *binaries* fall under the rule is the open half of this question. |
| 12 | Local until M2, then public | **Aubrey** | A **private** remote since 2026-12-08 (`git@github.com:alewman/n64-python.git`, created by work-queue w5-console-m1 after a history check: no blob over 300 KB, no ROM, firmware or binary ever committed). Going public: a provenance check (provenance.md) and the family's minimal CI, then his call. **Public on GitHub** by 2026-12-22 (`gh repo view`), after the public-readiness check of 2026-12-21 (provenance.md); no CI workflow is in the tree yet. |
| 13 | iQue Player, 64DD, Aleck64 | **Aubrey** (later) | Separate boards that pin n64-python, after M7, 64DD first if any. Nothing built. |

## Decisions taken in advance by the M1 brief

- RDRAM 4 MiB (Jumper Pak) by default; 8 MiB is a machine row (`MachineRow(memory_mib=8)`).
- PI timing: the measured corners of n64_pi_dma_test first (MEASURED by their author), FITTED
  where they stop (pi.py: two constants fitted to the dumps' tick ranges).
- The board's sync points as the handoff brief lists them: every non-RDRAM SysAD
  transaction brings the board's parts to the CPU's time (machine.py, "Order of record").

## Chip-level choices made in M1 (each provisional, each in its module)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| U18: a normal-mode write sets both 9th bits of each halfword to its bit 0 | rdram.py | OBSERVED (ares 6e67c8b) | a CPU write then an EBus read on a console |
| RDRAM chips: 2 MiB each, NEC, read data lost in manual current mode below inverted CC 16 | rdram.py | DOC (geometry), HYPOTHESIS (maker, threshold) | libdragon IPL3's debug build on a console prints the per-level accuracy |
| An odd RDRAM register read without MI upper mode returns 0 | rdram.py | HYPOTHESIS | nemu64-test `rdram` |
| A 64-bit write to an RCP register stores the first (MSB) word | bus.py | TEST ROM for the PI (nemu64-test cart_memory: "for 64 bit writes, only the upper ... are used", passing since era3-28); HYPOTHESIS for the RCP registers (C3) | a 64-bit write to an RCP register read back |
| RCP / bus latencies (4 SClocks a register, 8 a RDRAM word) | bus.py | HYPOTHESIS (U1, U2). M6: RDRAM reads replaced (decisions "M6" below); RCP registers and RDRAM writes unchanged | nemu64-test `timing`, M6 |
| The VI counts lines from the moment it is turned on; FIELD stays 0 | vi.py | HYPOTHESIS | krom's VI tests, M3 |
| IPL2's other general registers are 0 at the IPL3's entry | boot.py | HYPOTHESIS (MAME shows checksum intermediates) | the player-supplied PIF ROM run (M7) |
| The PIF's command bits are acknowledged at once | regfiles.py | HYPOTHESIS | M5's joybus judges |
| SP DMA completes at once; RSP halted at power-on | sp.py | HYPOTHESIS / OBSERVED (MAME) | M2 (still open after M2a: below) |

## Chip-level choices made in M2a (each provisional, each in sp.py)

| Choice | Evidence | What would settle it |
| --- | --- | --- |
| The RSP executes one instruction per RCP cycle (3 half-PClocks), from the time of the CLR_HALT write | DOC (the RCP clock), HYPOTHESIS (one a cycle: rsp-python rung 6 adds dual issue and stalls) | nemu64-test `rsp_timing`; M6 |
| The RSP is brought to the CPU's time after every CPU instruction and before every CPU access to RCP space, not before RDRAM accesses | design (the order of record); HYPOTHESIS that no program sees the RSP's DMA into RDRAM one CPU instruction late | a program racing the CPU against an RSP DMA into RDRAM |
| SP DMA completes at once: DMA_BUSY and DMA_FULL never set, no second transfer queued | HYPOTHESIS ("about 3.7 bytes per PClock" is DOC, not modelled) | nemu64-test `timing`; M6 |
| After a multi-row DMA, RAMADDR has no SKIP added after the last row | TEST ROM (krom DMAAlignment-SP-FROM's expected value; capture unverified) | the same program on a console |
| The semaphore clears on any write, whatever the value | TEST ROM (nemu64-test registers.rs) over DOC ("behaves normally on writes") | settled for the programs we hold |
| COP0 c16-c31 alias c0-c15 | HYPOTHESIS (rsp-python decisions.md P7) | a program that reads c16-c31 on a console |
| Single step halts after each instruction; its two reported bugs (branches, MFC0 writing (PC+4)/4, MTC0 lost) are not modelled | DOC for the mode; the bugs DOC but unattributed | a single-step probe program |
| SP_PC reads the core's PC even while the RSP runs (DOC: garbage); IBIST reads 0 | HYPOTHESIS | not needed by any judge |
| ~~CPU and RSP accesses to SP memory never collide~~ (replaced in M2b: below) | | |

## Chip-level choices made in M2b (each provisional, each in sp.py)

The collision rule lives in one place: `BoardRSP` (the core's fetch and DMEM methods,
overridden) and `SPInterface.sync` (which RSP instruction meets the CPU's access); the CPU
side records its access in `read_word`/`write_word`.

| Choice | Evidence | What would settle it |
| --- | --- | --- |
| **What a collision does**: the CPU's access proceeds as if alone; the RSP's DMEM write is lost; the RSP's DMEM read, and its IMEM fetch, return the CPU's data (the word the CPU read or wrote) | DOC (n64brew "Reality Signal Processor/Interface" rev 5376, "DMEM and IMEM": "typically what happens is that VR4300 wins the race, so the RSP write is lost, or the RSP read returns the same data read by the VR4300 (even if the address was different)"); "typically" makes it DOC with a caveat, unattributed to a named test | a console program racing a CPU store against an RSP loop of loads and stores at known cycles, then dumping DMEM and the registers |
| **When**: the CPU's SP memory access at board time T collides with the RSP instruction whose RCP cycle [t, t + 3) holds T (the next instruction the board steps after `sync(T)`), if that instruction uses the same bank (DMEM: a scalar or vector load or store; IMEM: every fetch); only the CPU's last access in a cycle counts; nothing collides while the RSP is halted | HYPOTHESIS (the simplest reading of "at the same time" under one RSP instruction per RCP cycle; the RSP's real memory stage is rung 6's, the CPU's real bus cycle M6's) | the same probe, at several offsets |
| **Byte lanes**: each byte of a colliding RSP DMEM read returns the CPU word's byte in lane `address & 3`; a colliding vector load gets the CPU's word in every 4-byte group | HYPOTHESIS (rsp-python P13 makes vector accesses byte by byte; the real DMEM width and lane mapping are not on the pages we hold) | the same probe with LQV |
| **Not modelled**: a CPU access during an SP DMA moving the DMA's address (DOC: "the address of the memory access performed by VR4300 becomes the current address of the DMA transfer"); the RDP's XBUS reads | DMA completes at once here (M2a's choice), so no CPU access can fall inside one; XBUS is M4 | M6 (DMA timing, nemu64-test `timing`); M4 |

## Chip-level choices made in M4a (each provisional, each in `rdp/`)

| Choice | Evidence | What would settle it |
| --- | --- | --- |
| **No time**: a transfer's commands run inside the register write that starts or extends it (DPC_END, or the FREEZE clear that releases it); every RDRAM write lands at once; CMD_BUSY, TMEM_BUSY read 0, DMA_BUSY only for a transfer FREEZE holds, CBUF_READY always 1, GCLK = PIPE_BUSY while not frozen | HYPOTHESIS; TEST ROM agrees at rest (nemu64-test "Flags during a run": 0xA8, 0x80); krom's RDPTest pictures fit it (rdp.md) | nemu64-test `timing`, a console program polling DPC_STATUS/CURRENT during a long FILL; M4b's pipeline and M6 |
| **The timing table** (`rdp/timing.py`): 1 cycle a command; the syncs 25/50/33 (DOC); FILL one cycle a 64-bit word (DOC: 64 bits at a time); COPY one a step; loads one a TMEM word or TLUT entry; a line above the scissor one (DOC); SYNC_FULL 1 | HYPOTHESIS except the DOC rows; feeds only DPC_BUFBUSY, DPC_PIPEBUSY, DPC_TMEM | M6 (nemu64-test `timing`, the counters read on a console) |
| START writes while START_PENDING is set are ignored | TEST ROM (nemu64-test "start-valid") over DOC ("will update the pending value") | settled for this program; a console run of the wiki's case |
| A transfer fetches while CURRENT < END; never wraps | TEST ROM (nemu64-test's "internal START < END check") | settled for DMEM; an RDRAM END below START on a console |
| PIPE_BUSY rises when a transfer starts or is extended, even with no words (also while frozen); power-on DPC_STATUS 0x80 | TEST ROM (0xA8 after START = END); power-on HYPOTHESIS | a console read of DPC_STATUS at the IPL3's entry |
| FLUSH drops the running and pending transfers and a partly fetched command; CURRENT stays | DOC ("instantly terminated"), the rest HYPOTHESIS | a console FLUSH during a frozen transfer |
| A set/clear pair with both bits set changes nothing (XBUS, FREEZE, FLUSH) | HYPOTHESIS (as the MI's and the SP's pairs; nemu64-test lists it as a TODO) | the test nemu64-test proposes |
| FILL to a 4-bit image: the RDP hangs (nothing more processed, CMD_BUSY reads 1) | DOC (crash), the observable state HYPOTHESIS | a console (risky: a hard reset) |
| FILL/COPY fractional edges: quarter-pixel rules in `core.py` `_rows_and_columns` | OBSERVED (parallel-rdp black-box probes; n64brew: "TODO understand this better") | a console test of fractional scissors in FILL mode |
| Pixels at x at or beyond the colour image's width are written (on the next line) | DOC ("the color image width has no effect"); parallel-rdp does not write them (detector finding) | a console FILL wider than its image |
| COPY: attributes stepped from the rectangle's corner, not the scissor's; the flipped form steps s a line and t a step with the lane on s; each pixel of a step reads its own TLUT copy | OBSERVED (parallel-rdp, rdp.md) and HYPOTHESIS | tex_sampling_rom (M4b) and libdragon's rdpq tests on the board |
| COPY corners: 8-bit images (a 4-bit tile's nibble times 0x11, a 16-bit tile's upper byte, a TLUT entry's upper byte), 4- or 8-bit tiles into 16-bit images, 32-bit images (nothing written), 32-bit tiles; the random `dither_alpha_en` threshold (the blend alpha used) | HYPOTHESIS (DOC: most are invalid combinations); parallel-rdp differs on 8-bit images (detector finding) | M4b's judges |
| TMEM: 32-bit texels split red-green low, blue-alpha high; LOAD_BLOCK adds the tile's `line` to the TMEM address once a line; the first word of a block is on line 0; LOAD_TILE writes only the texels' bytes; a multi-line LOAD_TLUT continues in TMEM | OBSERVED (parallel-rdp) for the first two, HYPOTHESIS for the rest | tex_sampling_rom; libdragon `test_rdpq_tex` on the board |
| The RDP's 9th-bit writes: RDRAM's normal-mode rule (each halfword's bit 0, U18) | HYPOTHESIS (agrees with parallel-rdp's coverage for 5551 pixels, alpha bit times 7) | M4b (coverage), a console EBus read after a FILL |

## Chip-level choices made in M4b (each provisional, each in `rdp/`)

**Superseded in part (2026-12-07, era3-55).** The four M4b modules were rewritten
clean-room; the arithmetic rows below describe the era3-47 code and its source. The rewrite's
choices are in the next section; the lag table, the corruption window and the image-format
rows below still hold as choices (the rewrite kept them), with their parallel-rdp evidence
replaced by black-box probes where noted there.

Arithmetic marked OBSERVED is parallel-rdp's (MIT, tier 5, read for facts with its notice);
it is fidelity to that implementation, which its authors state is bit-exact against
angrylion-rdp-plus, not a console measurement. The detector agrees with all of it on the
`plain`, `aa` and `extra` families (rdp.md), which shows the transcription of facts is
faithful, not that the facts are the hardware's.

| Choice | Evidence | What would settle it |
| --- | --- | --- |
| The edge walker's bits: X with 15 fractional bits, slopes per quarter line, 27-bit X, quantised to eighths with a sticky bit; do_offset; YM above the first quarter line ignored; the attributes at the major edge with xfrac removed and the low 10 bits dropped | OBSERVED (`span_setup.comp`, `rdp_device.cpp`); nemu64-test's named triangles and scissor sweeps agree (TEST ROM) | nemu64-test `rdp` on a console through era3-28's runner |
| Coverage: 8 samples (a checkerboard of the 4x4 grid), shade and Z at the first covered sample; with antialias_en off a pixel is drawn only when its first sample is covered | DOC (0-8; "If antialias_en unset and LSB of coverage is 0, discard"); the sample layout OBSERVED; nemu64-test's randomized CPU model disagrees on fractional edges (rdp.md finding) | the randomized `filled_triangle` on a console |
| An uncovered pixel inside a span still runs through the combiner and the image read (its centroid at the pixel's corner) | HYPOTHESIS (the lags need every pipeline slot's value) | a console program reading COMBINED across a span with a hole |
| The lag table (`timing.LAG`) | DOC for each row; RH#003's first pixel of a line and the past-the-end pixel HYPOTHESIS / OBSERVED | console captures of RH#001-003 (libdragon's validator names them; Monster Truck Madness shows RH#002) |
| 1-cycle TEX1 through the second cycle's filter settings, with the next pixel's own LOD tile | OBSERVED for the filter (parallel-rdp); the tile HYPOTHESIS (parallel-rdp uses the current pixel's: 3 pixels in 100 cases differ) | a console capture of TEX1 in 1-cycle mode with bi_lerp_0 != bi_lerp_1 |
| RH#004: SHADE on a primitive without shade coefficients reads 0 | HYPOTHESIS (DOC: "garbage"; parallel-rdp's empty attributes) | a console rectangle reading SHADE after a shaded triangle |
| LOD_FRACTION in 1-cycle mode reads 0 unless tex_lod_en computes the LOD | DOC ("not valid", TOVERIFY); OBSERVED that parallel-rdp counts combiner use only in 2-cycle mode | a console program reading LOD_FRACTION in 1-cycle mode |
| The corruption table's window: a pixel entered at cycle t is reached by a command at cycle T when T - t < n; the command after a primitive runs one cycle after its last line's dead cycle; a 2-cycle pixel and dead slot take two cycles; the TBC rows take a neighbour's value (named in `timing.CORRUPTION`); cycle_type and atomic_prim are not corrupted | DOC for the counts and the snippet's 2-versus-1 pixels; the rest HYPOTHESIS | console captures of unsynced changes at known counts (n64brew's own method) |
| Pending pixels land before TMEM loads and FILL/COPY rectangles, at SYNC_FULL, and when the FIFO runs dry | HYPOTHESIS (programs must sync there; a later transfer no longer reaches them) | a console program changing an attribute in a second transfer right after a primitive |
| The blender's divide on anti-aliased edges: an integer quotient of the 11-bit sum by (a0 >> 2) + (a1 >> 2) + 1 | HYPOTHESIS (DOC gives the division; parallel-rdp uses a table for edge cases; the detector's `aa` family agrees in 100 / 100 cases) | console captures of anti-aliased edges with interpenetrating Z shifts |
| The noise source (NOISE input, noise dither, the random alpha threshold): a fixed hash of the pixel and the primitive | HYPOTHESIS (DOC: random) | none needed for pixel judges: such programs are judged by eye |
| The RGB dither applied whatever the image's size (32-bit images too) | OBSERVED (parallel-rdp applies it when rgb_dither_sel is not 3); DOC describes it for 16-bit images | a console 32-bit image drawn with dither on |
| Image formats: 16-bit coverage in the alpha bit and the two 9th bits (the even byte's the higher), 32-bit in the alpha's top three bits, 8-bit images write red at even and green at odd addresses, 4-bit images write a zero byte at the pixel's 8-bit address, IA 16-bit holds coverage in its alpha. *The last three were lost in the clean-room rewrite of 2026-12-07 and are in the code again since 2026-12-23 ("The accuracy sitting of 2026-12-23", which also has their 9th bits)* | TEST ROM for the 32-bit alpha (nemu64-test); DOC for the 4-bit zeros; the rest OBSERVED, the 9th-bit lane order HYPOTHESIS | an EBus read after a 16-bit draw; console captures of 8-bit and 4-bit images |
| Chroma key not applied (the key's centre and scale reach the combiner); COPY-mode triangles not drawn | not built (M4c) | |

## Chip-level choices made in the clean-room rewrite of M4b (era3-55; each provisional, each in `rdp/`)

Every bit-level rule is OBSERVED (black box): parallel-rdp-standalone `388d70f` run as a
program, its source unread (docs/provenance.md); fidelity to that detector, not a console
measurement. The table names the choices a probe could not settle.

| Choice | Evidence | What would settle it |
| --- | --- | --- |
| The rules in docs/rdp.md "Clean-room rewrite of M4b" (walker, coverage, attribute start and step, centroid granularity, perspective knots, texture clamp and shift, YUV and conversion, LOD, combiner sign rules, blender weights and paths, alpha fixups and dithers, depth modes and dz) | OBSERVED (black box), each fitted to every probe of its kind | console captures (tex_sampling_rom with an open build; a Z and AA probe ROM) |
| The perspective table generated as 2^20 / (64 + i) with knot 6 = 14979 | OBSERVED (black box): all 64 knots and their lines measured; the formula is ours | a console sweep of W through the divide |
| The anti-aliased divide as a plain quotient (sum >> 2) // ((a >> 2) + (b >> 2) + 1) | OBSERVED for B = 1 - A, B = memory coverage and some weights; HYPOTHESIS elsewhere (the black box departs for some B = 1 / B = 0 weights) | probes of every weight pair; console captures |
| RH#001 past a line's last pixel: the next pixel on the same line; TEX1 sampled with the primitive's base tile even under the LOD | HYPOTHESIS (the era3-47 next-line rule came from parallel-rdp's source and was dropped) | console captures of TEX1 in 1-cycle mode at line ends |
| A primitive without texture coefficients samples at S = T = W = 0; without Z coefficients its per-pixel Z is 0 and its dz 0 | OBSERVED for the texels; HYPOTHESIS for Z (DOC: undefined) | console captures |
| The span the lags walk: first to last covered pixel | HYPOTHESIS (unchanged in spirit from era3-47) | console captures of COMBINED across a hole |
| Noise (NOISE input, noise dithers) not modelled: NOISE reads 0x20 | HYPOTHESIS (DOC: random top 3 bits) | none needed for pixel judges |
| The remaining detector differences (rdp.md, status.md: alpha fixups with alpha compare, coverage-dependent depth corners, RH#001 with LOD or perspective at line ends, YUV under bilinear, convert_one, blend-enable with AA) | unexplained rules of the black box; classified, not fixed | more probes, or console captures |

## Chip-level choices made in era3-28 (M1 closed; each provisional, each in its module)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| A single write's whole bus word comes from the core (vr4300-python's `SysAD.write(..., word)`, from `492d6b9`): RCP registers and the PI latch it whole; RDRAM takes only the valid bytes. C3 settled for sub-word writes: the register shifted to its lane, higher lanes its next bytes, lower lanes zero (the Memory map page's reading, not the SysAD page's "aligned and repeated") | bus.py; vr4300-python bus.py (its decision 33) | TEST ROM: nemu64-test cart_memory "Write8 (with offset), Read32" (0x56BA0000); DOC: Memory map's 0x56780000 example; HYPOTHESIS for SWL/SWR/SDL/SDR | a partial store to an RCP register on a console |
| MI repeat writes from the start up to the 8-byte-aligned start + RepeatCount + 1 bytes, wrapping inside the 2 KiB block | bus.py `_repeat_write` | TEST ROM: nemu64-test mi::repeat (SB, SH, SW over every start 0-16 and length 1-128; Wrap2KiB). The wiki's carry rule, used before, wrote a byte too many | settled by the TEST ROM |
| A RDRAM register write in repeat mode is taken rotated by 16 bits; Delay reads back its read-only Bits fields (3, 3, 2, 3) | bus.py, rdram.py | DOC: RDRAM ("Reset Complications", "0x02 - Delay"); TEST ROM: nemu64-test rdram_regs "Read more" (0x2B3B1A0B). The rotation for repeat-mode writes other than the IPL3's Delay: HYPOTHESIS | a second repeat-mode register write read back |
| nemu64-test runs on the 8 MiB row | validation/run_nemu64.py | the ROM's own memory map (HEAP_END 7 MiB, its TLB tests map there) | settled by the ROM |
| The ISViewer is a test-host device on the PI bus (64 KiB at 0x13FF0000, read back as written; a write of the length's low halfword emits the text), added by the runner, never part of the console | validation/run_nemu64.py (`pi.devices`) | nemu64-test `src/isviewer.rs` (its detection and protocol, MIT); no retail console has one | none needed: a host convention |
| The cart write's decay time (posted value visible for some 70 loop iterations) not reproduced | pi.py | TEST ROM: nemu64-test cart_memory `DecayAfterSomeClockCycles` (classified: timing) | vr4300 rung 4 (I-cache) and M6's bus costs |

## Chip-level choices made in M3 and M5 (2026-12-08; each provisional, each in its module)

Taken as the brief's defaults (technical decisions: take the recommendation, mark it
provisional). DOC means n64brew's pinned pages unless named; US 5,742,277 is the SGI patent
on the VI's anti-aliasing (tier 2, a design document).

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| The VI's line counter in VCLK, exact on the crystal ratio (357 / 1375 VCLK per board unit), lines of H_TOTAL + 1 VCLK, the field's second line lengthened by LEAP_A/B when longer; the counter starts at line 0 when TYPE leaves 0 | vi.py | DOC for the units, fields, V_CURRENT values and leap; HYPOTHESIS for the start and for LEAP below H_TOTAL | nemu64-test `timing` (M6); a console probe of V_CURRENT after turning the VI on |
| V_INTR: progressive ignores bit 0; interlaced with bit 0 clear fires a line early in the odd field, V_INTR = 0 on the even field's last line | vi.py | DOC (the wiki's erratum, its own examples restated in tests/test_m3.py) | settled by DOC for the cases it gives |
| Scan-out draws each active line when it starts, from the registers then; V_VIDEO latched at the field's start; Y offset accumulates from Y_OFFSET by Y_SCALE, X from X_OFFSET by X_SCALE | vi.py | DOC | settled by DOC; mid-line changes not modelled (DOC: unsafe) |
| The filters run on frame-buffer pixels before the resampler; gamma after | vi.py | HYPOTHESIS (the patent puts AA before display; the order of the rest is not documented) | console captures of an AA edge under resampling |
| Resampling is bilinear with 5-bit fractions of the 2.10 steps | vi.py | HYPOTHESIS (the widths) | a console capture of a gradient scaled by a non-integer X_SCALE |
| 16-bit pixels expand as c << 3 | vi.py | HYPOTHESIS (as the RDP reads 16-bit memory; dedither restores the low bits) | a console capture of a flat 16-bit colour without dedither |
| AA: the six neighbours of the patent's FIG. 11, partial neighbours rejected, penultimate extremes, background max(fg, pmax) + min(fg, pmin) - fg, output fg + (bg - fg) (7 - cvg) / 8 rounded down; with one or two full neighbours their own extremes, with none the pixel unchanged | vi.py | DOC (US 5,742,277) for the method; HYPOTHESIS for the eighths, the rounding and the few-neighbour cases | console captures of krom's CoverageTest (its picture is MAME-sized: a detector) |
| Divot: per-component median of x - 1, x, x + 1 where any of the three is partially covered | vi.py | DOC (patent, wiki) for the median and the edge rule; per-component: HYPOTHESIS | a console capture with overlapping silhouettes |
| Dedither: 8c + (neighbours above c) - (neighbours below c), on fully covered pixels, in AA_ALWAYS and REPLICATE only; the other modes' streaks not modelled | vi.py | DOC for where it applies; the arithmetic HYPOTHESIS | a console capture of a magic-square dithered flat colour |
| Gamma: isqrt(255 c); gamma dither adds 0 or 1 before the curve from a fixed LCG (**superseded 2026-12-13**: "The gamma curve at the dark end") | vi.py | DOC ("square roots"); the rounding and the noise HYPOTHESIS | console captures; the noise cannot be matched bit for bit without its generator |
| Errata as modelled: REPLICATE + 16 bpp + X_SCALE <= 0x200 + H_START < 128 shows 64 frame-buffer pixels then 64 of garbage (0) repeating; X_SCALE beyond 0x800 / 0xE00 gives garbage (0) past the fetch budget; Y_SCALE > 0xC00 steps 3 x (0x1000 - Y_SCALE) | vi.py | DOC for the conditions; the garbage's value and the budget's form HYPOTHESIS | console captures (libdragon issues #159, #759 describe them) |
| Not modelled: the RESAMPLE + WIDTH < 8 crash, WIDTH < 8 crashes, the blanked pixels after H_START, the line-buffer test registers' contents | vi.py | DOC says they exist; timing-dependent | console probes |
| The VI's register masks follow the wiki's tables (undefined bits read 0) | vi.py | DOC for the writable bits; that undefined bits read 0: HYPOTHESIS | a console read-back of 0xFFFFFFFF written to each register |
| AI: a buffer queued while DMA is disabled waits for CONTROL; a third LENGTH write while FULL is dropped; LENGTH reads remaining bytes at whole samples; COUNT counts from DACRATE / 2 from the DACRATE write; WC and BC read 0; DACRATE changed mid-buffer recomputes its end | ai.py | DOC for the double buffer, the interrupt at a start, the mirror reads and the delayed carry; the rest HYPOTHESIS | nemu64-test-style AI probes (none in the base build); MAME/ares as detectors on krom's Sound programs |
| SI DMA lasts 528 serial bits at 1.953125 MHz (about 270 us), a direct PIF write 48 bits; a frame's execution adds 4 us per joybus bit, 7 us between TX and RX, 62.5 us per timeout, 1 ms per line reset; the data move and the interrupt at the end | pif.py | DOC for the clocks and joybus bit times; the sum HYPOTHESIS (U5) | nemu64-test `timing`; an SI DMA timing probe |
| The joybus frame is executed when RD64B is written (its RAM image ready for the CPU's direct reads at once); RDRAM receives it when the DMA ends | pif.py | DOC for parse/execute; the moment HYPOTHESIS (krom's Input programs read PIF RAM directly right after starting RD64B: on a console the read waits) | a probe reading PIF RAM directly during an RD64B |
| A direct PIF write raises the SI interrupt when its packet ends; a write during a DMA finishes the DMA first (not timed) | pif.py | DOC for the interrupt; the overlap HYPOTHESIS | a console probe |
| Escape 0xFD resets the current channel's device and advances; a handshake must end before the command byte | pif.py | HYPOTHESIS (the wiki: "the exact behavior ... is currently unknown") | a console probe of 0xFD then a handshake |
| Controller: the address check failing sets the Info status's checksum-error bit; a pak's first command before an Info answers as absent | joybus.py | DOC for the absent answer; the status bit's trigger HYPOTHESIS | mimi / n64_controller_test (owed: no MIPS toolchain held) |
| Rumble Pak: the Rumble Pak page's motor range (0xC000-0xFFFF), not the Joybus page's (C10); reads 0x80 when unlocked, 0 before | joybus.py | DOC (one of two pages); the locked read HYPOTHESIS | n64_controller_test |
| EEPROM: a write busy for 6 ms of board time; a write while busy answers 0x80 and is dropped | joybus.py | DOC ("up to 6 milliseconds", the 0x80 reply); the duration and the drop HYPOTHESIS | SaveTest-N64 timing; a console probe |
| RTC: power-on write-protected, the time from the host's clock (a fixed date by default so runs repeat), a block-2 write while unprotected replaces it | joybus.py | DOC for the blocks and bits; the power-on state and the clock policy HYPOTHESIS | Animal Forest (M7, not a Python gate) |
| SRAM answers 32 KiB at 0x08000000 only; the 768 Kbit banked part not modelled (U14) | saves.py | DOC (plain memory); the mirrors HYPOTHESIS | SaveTest-N64 on a banked cartridge's metadata |
| FlashRAM: MN63F8MPN by default; operations finish at once with READY and the OK bit; a CIR write acts on its second halfword; the Macronix double-write quirk, open-bus reads, the 256-page DMA wrap, AND-only page writes and the clear-status rule not modelled | saves.py | DOC for the commands, modes and IDs; the rest HYPOTHESIS (the wiki calls the page WIP) | SaveTest-N64 per chip; a console probe of status during an erase |
| The save type and chip are host metadata (`N64.fit_saves`), never probed | machine.py | controllers-saves.md (the cartridge does not say) | handoff decision 8 (ares's database with notice) |
| `N64_PIF_ROM` (a file) and `N64_PIF_DIR` (a folder, emu-tools ares's names and order, MAME's `n64.zip` read in memory) both locate the player's PIF boot ROM; the file wins | pif_rom.py | Aubrey 2026-12-07 (the detector's PIF from MAME's set) | a policy, not a chip question |

## Chip-level choices made in M4c (2026-12-08; each provisional, each in its module)

Taken as defaults (technical decisions: take the recommendation, mark it provisional).
OBSERVED (black box) means parallel-rdp-standalone `388d70f` run as a program, its source
unread: fidelity to a tier-5 detector, never a console measurement.

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| COPY-mode triangles copy texels: S and T start at the major edge stepped down the line (V + dV/de * n, no edge-fraction correction, the `off` lines' three quarters of dV/de - dV/dy), advance by dS/dx and dT/dx once per 64-bit step (negated walking right to left), each pixel adding its lane to S; texel, TLUT and alpha compare as COPY rectangles | rdp/core.py `_copy_triangle` | DOC (Pipeline, Copy: coordinates interpolated, 64 bits a step); OBSERVED (black box) for the rest, 297 / 300 random cases identical (the three: S one texel off at a rounding boundary) | console captures of a COPY triangle |
| The FILL/COPY triangle span: per quarter line inside [YH, YL) and the scissor's rows, edges in order at quarter-pixel resolution; floor of the leftmost major X to the floor of the rightmost minor X, both inclusive; the scissor's columns in quarter pixels as COPY/FILL rectangles' | rdp/raster.py `copy_spans` | OBSERVED (black box): FILL 297 / 300 random cases with random scissors (the three: one pixel at a scissor edge, an edge within rounding of the quarter); DOC calls FILL triangles' scissor interaction "not properly understood" | console captures (FILL triangles against the scissor) |
| A FILL-mode triangle that is not left-major hangs the RDP every time (as FILL to a 4-bit image) | rdp/core.py `triangle` | DOC: "a high likelihood of deadlocking"; "every time" HYPOTHESIS | none wanted (a game that does this crashes) |
| Chroma key: per channel clamp(width - abs(signed 9-bit combiner result), 0, 255) in 1/256 units, the smallest of the three replaces the combiner's alpha for everything after it (fixups, compare, blender) | rdp/pipeline.py `chroma_key` | DOC for the formula; the combination, units and destination HYPOTHESIS (the Pipeline page lists the stage as TODO); no detector (parallel-rdp shows no effect of key_en in any probe) and no test ROM | a console capture of a keyed sprite; the SGI programming manual (tier 2, not fetched) |
| The RDP's time: pixels still land in the register write's cycle (M4a), but SYNC_FULL's effects (PIPE_BUSY falling, the DP interrupt) come at the RCP cycle the work before it ends (the run's start, or the end of earlier work still running, plus timing.py's cycles); CMD_BUSY reads 1 until then; the Board brings the DPC to time as the VI, AI and SI | rdp/interface.py, machine.py | DOC for SYNC_FULL waiting for the work; the cycle costs timing.py's table, HYPOTHESIS; CMD_BUSY as "busy" HYPOTHESIS | nemu64-test `timing`-level RDP probes (none in the pinned list); a console probe of DPC_STATUS and MI_INTR after a long FILL |
| DPC_CURRENT, DMA_BUSY and the counters keep M4a's at-once values | rdp/interface.py | HYPOTHESIS (unchanged) | as above |

## Chip-level choices made in M6 (2026-12-08; each provisional, each in its module)

Taken as defaults. The judge is nemu64-test 9a8b9f7's `timing` build (tier 3: its author's
console runs, not ours), with vr4300-python at its rung 5 (the pipeline's time) and its
decision 61 (an uncached read has a miss's stall around the board's answer).

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| An RDRAM read answers in 17 SClocks to the first word, 2 per further word of a block (a D-cache line fill 23, an I-cache fill 31) | bus.py `RDRAM_READ_SCLOCKS`, `RDRAM_WORD_SCLOCKS` | FITTED to `LoadFromUncachedVIDisabled` (median 32, average 32.54) and `LoadMissVIDisabled` (median 41, average 42.5) together with vr4300 decision 61; the per-word 2 was the M1 placeholder and fits the difference (9-10 PCycles for 3 words); the split between the core's share and this one HYPOTHESIS | an RDRAM read probe at several row/bank states; RCP documentation of the RI's timing |
| While the VI scans out, an RDRAM line fill waits 1 SClock more anywhere, a single read 2 more in VI_ORIGIN's 1 MiB bank | bus.py `VI_BLOCK_SCLOCKS`, `VI_BANK_SCLOCKS`, `_vi_share` | FITTED to `LoadMissVIEnabled` (both banks: 42 / 43.25) and `LoadFromUncachedVIEnabled` (VI's bank 36 / 36.3, another 32 / 32.5); a constant per access, not the VI's fetches in time: the mechanism HYPOTHESIS, the fill paying in every bank while a single read does not unexplained | a probe sweeping an access's position within a scan line; the RDRAM arbitration order (U1) |
| RDRAM writes keep 8 SClocks; RCP register reads and writes keep 4; PI direct reads keep pi.py's cycles | bus.py, pi.py | HYPOTHESIS (U1, U2, U3): no timing row of the pinned list measures them (`UncachedWriteBufferTest` sees only that four writes fit the buffer). RCP reads replaced in the fifth sitting (below) | a timing probe of an RCP register read (the wiki's unattributed "5-6 PClocks, MI about 2") |
| DMA durations (SP, SI, AI) and the RSP's and RDP's cycle counts are not changed in M6 | sp.py, pif.py, ai.py, rdp/ | no test-ROM row of the pinned list times them (rsp_timing's four rows pass: the clock ratio, its width); rsp-python rung 6 owns the RSP's pipeline | nemu64-test rows or console probes for each DMA's length-to-time curve |

## Chip-level choices made in M6's fifth sitting (2026-12-09; each provisional, each in its module)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| A CPU read of RCP space (0x04000000-0x04FFFFFF) answers in 10 SClocks (inside vr4300 decision 61's stall: an iteration of krom's `op; lw VI_V_CURRENT; sync; bne; addiu` takes 27.0 PCycles for a one-cycle op) | bus.py `RCP_READ_SCLOCKS` | FITTED to krom's CPUTest/CPU/TIMINGNTSC and CP1/TIMINGNTSC (TEST ROM, tier 3: the check data are the author's console counts over 1,525,343 PCycles): the console's 56,091-56,095 give 27.19 PCycles; 10 gives 56,492-56,494 (+0.7 %), 11 gives 53,519 (-4.6 %), the old 4 gave 84,738 (+51 %). Only VI_V_CURRENT is measured; every other RCP register and SP memory taking the same time is HYPOTHESIS. RCP writes, RDRAM registers and the PIF keep 4 (HYPOTHESIS) | a timing probe reading MI, SP and DPC registers and DMEM in the same loop; the VI's fetches in time (below) |
| The rows' residue (every row 0.09-0.24 PCycles an iteration faster than the console; MULT, MULTU and the FPU's float-to-integer rows 0.52; the long FPU ops 0.05 more than the one-cycle rows) is left unmodelled | bus.py | HYPOTHESIS: the read now and then waiting for the VI's scan-out fetches (the window is mostly active lines); a whole-SClock constant cannot give a fraction, and fitting a share per access would fit noise (the console's own counts jitter by 4 between identical loops) | a model of the VI's DMA in time; the same program with the VI blanked |
| The AA filter's arithmetic: weights rounded to nearest ((bg - fg)(7 - c) + 4) >> 3; fewer than two fully covered neighbours leave the pixel; the penultimate values literally the second smallest and second largest (with two neighbours they swap) | vi.py `_antialias` | OBSERVED (ares v148 @ 0aafd85, via ares-n64-detector 0.1.0; tier 5) by black-box probes: krom's CoverageTest and `validation/vi_probe.py` seeds 1-4 every interior dot identical; MAME 0.285 agrees with ares on CoverageTest. Replaces M3's HYPOTHESIS (rounded down; one or two neighbours' own extremes) | a console picture of CoverageTest or of a probe buffer |
| The line above a buffer's first row is the memory before VI_ORIGIN, fetched as any line (24-bit wrap) | vi.py `_filtered_row`, `_dump_wrapped` | OBSERVED (ares: a probe's row 0 takes its code's words as neighbours); the wrap HYPOTHESIS | a console picture with a known line before the buffer |
| Dedither compares 5-bit values (an 8-bit component's top five bits) and restores 8c + (count above) - (count below), the neighbours' coverage not looked at | vi.py `_dedither` | OBSERVED (ares) on a 32-bit probe: 102,303 / 102,303 fully covered pixels; the same arithmetic as M3's HYPOTHESIS for 16-bit buffers, now also for 32-bit | a console picture with dedither on a 32-bit buffer |
| A PI DMA's end, and its interrupt, happen at their time on the board's timeline (`Board.timed`, the PI's `wake`), not at the next PI register access | pi.py, machine.py | DOC (the PI interrupt marks a DMA's end); a scheduling fix, the DMA's duration unchanged (FITTED, M1). Found running Super Mario 64 (USA): libultra's PI manager waits on the interrupt alone, and the board raised it only when the PI was next touched, so the game idled before its first picture | — |
| Gamma dither stays off unless gamma is on | vi.py | HYPOTHESIS over two tier-3 notes that differ (krom's N64_GFX.INC "Requires: Gamma Enable"; n64brew does not say so) and OBSERVED (ares adds LSB noise with gamma off: Super Mario 64's title, half of its dots one level above ours); noise cannot be matched dot by dot | a console capture of a flat colour with dither on and gamma off |
| Dedither stays off in AA modes 1 and 2 | vi.py `_filtered_row` | DOC (n64brew: only AA_ALWAYS and REPLICATE work; the others give "vertical streaks") over OBSERVED (ares dedithers in modes 1 and 2 with ordinary neighbours, every pixel in mode 2): a tier-3 document outranks a tier-5 detector; the streaks themselves are not modelled (HYPOTHESIS) | a console picture with dedither in AA mode 1 or 2 |

## Chip-level choices made in M6's sixth sitting (2026-12-10; each provisional, each in its module)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| cvg_dest clamp: a pixel not blended writes its own coverage less one, (coverage - 1) & 7, the memory's coverage not added | rdp/pipeline.py `_write_pixel` | OBSERVED (ares v148 @ 0aafd85, paraLLEl-RDP inside; `validation/rdp_probe.py`, random memory coverage): replaces "(coverage + memory coverage) & 7", which the earlier parallel-rdp probes could not tell from it (their memory coverage was 7). Found from Super Mario 64's title: its background, drawn fully covered and not blended, kept the buffer's stale coverage, and the head's shared edges then overflowed (the dark speckles) | a console capture of a clamp-mode pixel over memory coverage below 7 |
| The blender's AA edge test needs the pixel near the memory's depth (the depth test's tolerance) when the depth compare is on; far in front, a partly covered pixel is written as it is | rdp/pipeline.py `_write_pixel`, `_depth_test` | OBSERVED (ares, rdp_probe.py): 33 more of 532 probe cases identical with it; DOC calls the blend "on edges" without saying what an edge is | a console capture of a partly covered pixel far in front of a different surface |
| The interpenetrating mode's scaled coverage, failing at 0, and decal's tolerance kept as the clean-room M4b found them, though ares parts from both (rdp.md: never failing, one more than the floor; some decal pixels near and overflowing rejected) | rdp/pipeline.py `_depth_test` | OBSERVED: no variant tried (a ceiling, the floor plus one, no failure; the tolerance without its floor) matches more probe cases | a console probe of interpenetrating pixels at known depth differences |
| Gamma dither stays off with gamma off (unchanged) | vi.py | the controlled probe now made: ares adds 0 or 1 to each channel (57 % ones) of a flat 32-bit buffer with VI_CTRL 0x307 (`vi_probe.py --ctrl 0x307 --partial 0`, seed 5: 18,818 / 147,888 dots equal, every other within 1), OBSERVED, tier 5; krom's N64_GFX.INC ("Requires: Gamma Enable", tier 3) still outranks it | a console capture of a flat colour with dither on and gamma off |
| The CIC of the other retail IPL3 groups: 6101, 6103, 6105, 6106 by the census's CRC-32 of bytes 0x40-0xFFF | cartridge.py `IPL3_CIC` | FITTED labels (census.md: an anchor title per group); the seeds from the PIF-NUS table (DOC) as before. 6105's challenge stays unanswered (U10) | each group's anchor title booting on the board |

## Chip-level choices made in M6's seventh sitting (2026-12-10: the RDP's noise; each provisional, in rdp/pixel.py and rdp/pipeline.py)

Replaces two earlier rows: "The noise source ...: a fixed hash of the pixel and the
primitive" (era3-47) and "Noise (NOISE input, noise dithers) not modelled: NOISE reads 0x20"
(the clean-room M4b); the noise is now modelled as below.

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| The noise source: three LFSRs, x^29 + x^2 + 1, x^28 + x^3 + 1, x^27 + x^5 + x^2 + x + 1, one bit each a cycle; NOISE = abc100000 | rdp/pixel.py `LFSRS`, `noise_input` | DOC: n64brew Set Combine Mode (NOISE's form) and the study it links, Thar0/RDP-Noise's README (console captures; README read only, the repository has no licence: sources.md) | — |
| Their phase: each register all ones at the RDP's cycle 0, stepping with the RDP's cycles of work (`RDPCore.now`), so a pixel's noise is that of the cycle it enters at (a new line costs a cycle, as the README found); the second of two combiner cycles one cycle later; sequences run in recurrence order | rdp/pixel.py, rdp/pipeline.py | HYPOTHESIS: no capture fixes the phase against the RDP's work, and no detector shares our bits (ares draws its own). Chosen because it needs no new console state (the noise is a function of `now`, already saved) | a console capture of NOISE after a known command sequence from reset |
| The noise dithers draw on the same bits: alpha_dither_sel 2 adds abc to the alpha; rgb_dither_sel 2 compares each channel's low three bits with abc, bca and cab (red, green, blue) as the matrices' values are compared | rdp/pipeline.py `_dither_value`, `_alpha_dither_value`; rdp/pixel.py `noise_dither` | DOC for the dithers' existence ("random noise", "different per color channel"); which bits, HYPOTHESIS. OBSERVED (ares, a replay of Star Fox 64 (USA)'s own command list, docs/rdp.md "Noise"): with them the replay's picture matches ares's block for block (mean 114.9 against 114.4; 102.2 without), the lens flare's rings and ghosts drawn | a console capture of a flat colour with each noise dither |
| NOISE read as A reads any 9-bit value (pixel.ext_abd: 0x1A0 and 0x1E0 negative) | rdp/pipeline.py `_combiner_cycle` | HYPOTHESIS (the README's capture used NOISE * 255 but does not say how large values came out) | a console capture of NOISE with a = b = 1 |

## R3: the save-state format (2026-12-10; each provisional, each in savestate.py)

Format choices, not hardware ones: a save state is judged only by continuing identically
(docs/savestate.md). Requested by n64-rust (its docs/requests.md R3), whose proposal this
adopts with the amendments below.

| Choice | Why | What would change it |
| --- | --- | --- |
| The census is the specification: one `Record` per class, ordered fields with widths, every other attribute declared not state with a category and reason; the bytes follow from it | R3's proposal 1; it lets n64-rust transcribe a table instead of inventing a layout, and lets one test (`census_problems`) catch any attribute nobody classified | — |
| R3's container adopted: `N64STATE`, a u16 version, tagged chunks with u32 lengths, big-endian throughout | proposal 2; chunks keep a part's bytes together for debugging and let a reader name the part it refuses | — |
| Amended: chunks in one fixed order, every one present, no optional chunk (R3 allowed `HOST` to be absent) | a fixed order is simpler for both tiers and leaves no room for a lenient reader; the test host's ISViewer became a PI device kind (0x80) in `PIDV` instead of its own chunk, so nothing is optional | a host device that does not sit on the PI bus |
| Amended: fields positional inside a chunk (no field names or per-field tags), with the payload consumed exactly | the version names the layout; self-describing fields invite readers that skip what they do not know, which R3's rule 4 forbids | a need to read old versions (a converter per version, never a lenient reader) |
| Added: an `END ` chunk with the CRC-32 of the file before it | a damaged file is refused rather than loaded as garbage; CRC-32 because zlib (Python) and every Rust crate have it | — |
| Amended: the joybus channels in one chunk `JOYB` (five device slots) and the PI's devices in one chunk `PIDV` in bus order (R3: `JOY0`-`JOY4`, `PISV`, `CART`, `HOST`) | the PI's order matters to the bus (the first device that answers wins), so the cartridge, the save chips and a host device are one ordered list; `CART` keeps only the image's CRC-32 and size | — |
| Battery contents (EEPROM, SRAM, FlashRAM, Controller Pak) are in the state | R3's first question: a load never depends on the host's save files matching; the host keeps its own save files for power cycles | a host that wants states without its battery data (a separate export, not the state) |
| A device's kind and a chip's capacity are wiring: loading needs the same device kind on every joybus channel, the same chips on channel 4, the same PI devices in order, the same EEPROM capacity and SRAM size; paks are made anew from the state | the console is the host's (it keeps its hands on its controllers and chips: R3's `restore_into`); a pak is swapped by the player at run time, so it is state | — |
| Everything is checked before anything is written | a refused state leaves the console untouched (n64-rust's `restore_into` could leave it part-written) | — |
| Derived attributes are rebuilt, not written: the RDRAM page table (`remap()`), the RDP's attribute snapshot (`_snap`), the EEPROM's byte size | fewer bytes to agree; `remap()` is what every register write already calls | a derived attribute that is not a pure function of state (the census test would not see it: the round trips would) |
| The RDP pipeline's waiting spans are transient (the writer refuses a non-empty pipeline); `last_combined`, `last_mem` and `pixels` are state | R3's second question: the DPC drains the pipeline at the end of every transfer, so it is empty between steps unless the RDP froze, flushed or hung mid-transfer (HYPOTHESIS that no host needs to save there) | a game that saves (rewinds) while the RDP is frozen mid-transfer: the spans' census (each span's primitive, attribute snapshot and line state) |
| The host's switches `VI.render` and `AI.capture` and what they produced (`VI.picture`, `last_picture`, `AI.samples`) are in the state | a run continues identically by default; a host may change the switches after loading | a host that wants smaller states: `AI.samples` grows while capture is on |
| RDRAM's 9th bits are written one byte per byte (0 or 1), not packed | the board and n64-rust both hold them that way; a host compresses states anyway | the state's size mattering to a target (8.4 MB at 4 MiB of RDRAM, about 16.8 MB at 8 MiB) |
| Integers at their census widths, refused (never truncated) when they do not fit; the CPU's `delay_target` (-1 or an address) as `option<u64>` | R3's proposal 2; the width refusal is a check of its own (a value outside what the specification allows shows at once), and `option<u64>` is vr4300-rust's `Option<u64>` | a field found wider in a run (the writer says which) |
| Version 1, and only version 1 is read | nothing to migrate yet | the first change to any census: version 2 and a converter from 1 |

## R4: the PIF boot (2026-12-12; each provisional, each in its module)

Requested by n64-rust (its docs/requests.md R4). The functional boot stays the default
(`N64.boot`); the PIF boot is `N64.pif_boot(cart, pif_rom)`, its judge
(validation/run_pif_boot.py; status.md, "R4").

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| The PIF ROM found through `MAME_ROMPATH` (MAME's `n64.zip`, member `pifntsc.bin`; PAL `n64pal.zip`, `pifpal.bin`), its first 1984 bytes mapped at 0x1FC00000 until command 0x10; `find_pif_rom` tries it after `N64_PIF_ROM` and `N64_PIF_DIR`, the gate uses it alone | pif_rom.py, pif.py | Aubrey 2026-12-07 (the PIF boot ROM from the player's MAME set); DOC for the size and the lockout | — |
| The CIC's boot exchange as nibbles: ID, the seeds (B5 seed seed, the page's byte scramble), the entropy prefix (fixed 0x3FDF) and the checksum (the scramble on nibbles, four times over) | cic.py | DOC (CIC-NUS) for the content and the seed example; FITTED to the page's checksum example, OBSERVED in ares `6e67c8b`; the entropy HYPOTHESIS (discarded by the PIF) | none needed: the CPU sees only the boot word and 0x40's verdict |
| Power-on leaves the command byte 0, not the page's 0x80 | pif.py `power_on` | OBSERVED: a board PIF boot with 0x80 never reaches lockout; MAME 0.285's first CPU read of the command word returns 0; ares's PIF writes 0 | a console's PIF RAM read at IPL2's start (the probe would need the boot itself) |
| The boot word 00 00 seed seed for every CIC | pif.py | OBSERVED (MAME 0.285 for 6102: 0x00003F3F); MAME writes 0x04 in byte 0x25 for 6101 and 0x3F as the IPL2 seed for every CIC (the latter wrong per DOC's footnote: the board's IPL2 run with the documented seed passes the PIF's compare); ares sets an os-info nibble in byte 0x25 for every CIC | a console's boot word, read by a cartridge's IPL3 replacement before it changes anything |
| 0x20 keeps and clears 0x32-0x37 and sets 0x80; 0x40 compares with the CIC's checksum and halts (the machine freezes) on a mismatch; each bit cleared when done | pif.py | DOC; that 0x40 is cleared at once is DOC's general rule (MAME and ares both still show 0xC0 at the IPL3's first instruction: their PIF acting later) | — |
| The run-mode challenge 0x02: bit-inverted for every CIC but 6105/7105 (DOC, CIC-NUS); 6105/7105 by `answer_6105`, and the PIF clears the bit when the CIC answers | cic.py, pif.py | the 6105/7105 rule OBSERVED in ares as a closed box (validation/cic_probe.py: 14,140 answers counting repeats, 11,000 random ones unseen by the fit, 5,000 of those predicted in a file first; pif-cic-boot.md "The 6105 challenge"). The bit cleared: HYPOTHESIS, as the board clears 0x01 and the other CICs' 0x02 (the wiki does not say; ares leaves 0x02 set and answers again on every SI read, OBSERVED; validation/cic_probe.py reads once for that reason) | a console's answers, or a dumped 6105's run (U10 narrowed); a console's command byte after the answer; **open: publication waits for the owner** (the owner's word on using ares's answers, reserved here before: decision 6) |
| The cartridge's CIC wired by `insert` in both boots (identity in the census), with the PAL part for a PAL header | machine.py, savestate.py `restore` | DOC (CIC-NUS > Variants) | — |
| The new PIF attributes are transient or identity: the save-state format's bytes are unchanged and it stays version 1 (a state cannot be taken from power-on to the checksum's end, while the ROM is mapped) | savestate.py | a format choice | a host that saves during IPL1-2 |
| **C15 settled**: the functional boot copies cartridge 0x40-0xFFF to DMEM 0x40-0xFFF, not the header | boot.py | OBSERVED: after the real IPL2 DMEM 0x000-0x03F is as at power-on on all eight gate cases (the states at the game's entry are equal either way) | — |
| The functional boot sets `ra` as IPL2 leaves it, by the console's region (NTSC 0xFFFFFFFFA4001550, PAL 0xFFFFFFFFA4001554; MPAL takes NTSC's, HYPOTHESIS), for every CIC: a 6105 IPL3 reads it (Aubrey's ruling, 2026-12-12: settled; until then 6105 booted through the PIF boot only) | boot.py `RA_BOOT` | OBSERVED: the PIF boot's handover on 15 NTSC and 4 PAL cartridges and test ROMs of every CIC (status.md, "R4 addendum"); MAME 0.285's handover agrees on its six NTSC cases; without it the 6105 IPL3 takes a reserved-instruction exception at DMEM 0x84 | an MPAL PIF ROM's run; a console's register dump |

## Cartridges into play (2026-12-13; each provisional, each in its module)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| The first 8 screen pixels of every active line, from H_START, are black; the X position advances under them (the line is not shifted). Applied in the scan-out (`_scan_line`), not in `line_pixels`, which the probes use as the filters' own output | vi.py `LEFT_BLANK` | DOC (n64brew, VI_H_VIDEO: "the screen remains blanked for several pixels afterwards, while the VI loads values from RAM for filtering, even if AA_MODE is set to REPLICATE"); the count and the unshifted line OBSERVED (ares v148 / paraLLEl-RDP: Mario Kart 64, Star Fox 64, every vi_probe.py buffer, all at H_VIDEO 108-748) | a console capture of a line with H_START moved, X_SCALE varied and each AA mode |
| Gamma unchanged (`isqrt(255 c)` on 8 bits, dither 0 or 1 before it), though Star Fox 64's near-black noisy backgrounds come out 1.4 levels darker than ares's, whose dark outputs (every even level 0-22) need a wider input | vi.py (unchanged) | HYPOTHESIS as in M3; ares OBSERVED otherwise; not probed yet | `vi_probe.py` with gamma and dither on over a dark ramp (against ares); a console capture (**superseded the same day**: next section) |
| The last 7 screen pixels before H_END are shown, though ares leaves them black | vi.py (unchanged) | DOC (H_END is "the first black pixel"); ares OBSERVED otherwise: kept as a classified difference (237 x 7 = 1,659 dots of every picture) | the same capture |

## The gamma curve at the dark end (2026-12-13, second sitting; provisional, in vi.py)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| **Gamma takes 14 bits**: each channel's 8 bits over 6 bits of the gamma dither's noise (0 with the dither off), out = isqrt(c << 6 \| n) << 1, the 7-bit root shown doubled. Replaces `isqrt(255 c)` on 8 bits with 0 or 1 of noise | vi.py `_gamma_table`, `GAMMA_DITHER_BITS`, `_scan_line` | DOC (n64brew Video Interface: "square roots the linear color space", noise "in the least significant bits"; n64brew Video DAC: 7 bits per channel); the input width, the floor, the doubling and the 6 bits OBSERVED (ares v148 / paraLLEl-RDP, `vi_probe.py --ramp`: gamma alone (VI_CTRL 0x330B) all 256 levels identical, 147,888 / 147,888 dots; with the dither (0x330F) every level's set of outputs identical and its proportions within 0.053 (total variation) | a console capture of a dark ramp with gamma on, dither off and on |
| The dither's noise is drawn apart for each channel, uniform over 0-63; the generator (three steps of a 31-bit LCG, the top 6 bits each) is HYPOTHESIS | vi.py `_scan_line` | OBSERVED (ares: on a grey, red and green agree on 14.5 % of the black row's dots, as independent draws would); the generator cannot be matched dot for dot | a console capture (the noise's period or pattern) |

## DPC_CLOCK and the RSP boot code (2026-12-13, second sitting; settled third sitting: unchanged)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| DPC_CLOCK (c12) stays a free-running 24-bit count of RCP clocks, read the same by the CPU and the RSP, the RDP idle or busy. The second sitting's hypothesis (it counts only while the RDP works) is overruled: the boot microcode's DMA was never meant to run (next section) | rdp/interface.py (unchanged) | DOC (a clock counter, CLR_CLOCK resets it); TEST ROM (nemu64-test rsp_timing: "Clock CPU vs RDP", 4/3 of Count with the RDP frozen and idle; "RSP Timing: SLL", the RSP's MFC0s of c12 around ten instructions, RDP idle); OBSERVED (ares v148 `rdp.cpp`, `io.cpp`: free-running; a traced ares run gives the boot microcode's read 2,982 times, RDP idle (DPC_STATUS 0x080) and busy (0x0E8), low 7 bits 0 on 34 of them, and SIG7 set on all 2,982, so the DMA never runs) | a console read of c12 from the RSP with the RDP idle for a long time (nemu64-test's SLL test with a longer gap) |

## The 6105 boot check and the PI's DMA time (2026-12-13, third sitting; provisional)

Ocarina of Time's boot microcode (the one the OS loads before every task) checks four RSP
registers left from the IPL3's RSP program (r4, r5, r6, r11 at IMEM 0x044-0x07C; game code
decoded in scratch only, not kept). It sets SIG7 when they pass and clears it when they fail;
with SIG7 clear it later runs the DMEM-to-RDRAM DMA of c12's value (the scribble). The
IPL3's RSP program polls the semaphore in a loop of four instructions counting down r5 from
about 2^21 while the CPU's 1 MiB PI DMA (cart 0x10001000 to RDRAM) runs; the game accepts
r5 >> 12 in 0x4C-0x4F. That description is OBSERVED from traces, never from the IPL3's
instructions (which are not read): the poll is the RSP's read of COP0 c7 repeated at one PC in
ares's and the board's COP0 traces; the loop's length is the board's PC histogram of a
PIF-boot run (PCs and counts, no decoding: IMEM 0x1E8-0x1F4 run equally often, 1,778,582
times each, the only hot PCs; re-run 2026-12-21; with one instruction a cycle the run's steps
were 4.00 a poll); r5's start is its traced value at the semaphore's release plus the number
of passes (0x4DC6A + 1,778,582 = 2^21). That is a check of the PI DMA's time against the RSP loop's speed. Values
OBSERVED in ares v148 (traced, registers only): r4 0x03A04820, r5 0x4DC87, r6 0x25290004,
r11 0x3D8. The board after this sitting: r5 0x4DC6A, r6 0x25290004, SIG7 set at field 22.

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| **6105/7105 cartridges run with the PIF boot**: the IPL3's RSP program runs on what IPL1/IPL2 leave in IMEM, which the functional boot cannot give (firmware bytes, never placed) | boot.py, validation/run_cart.py `--pif-boot` | DOC (Initial Program Load: IPL1 moves IPL2 into IMEM); OBSERVED (functional boot: IMEM zero, the registers stay 0, the check fails, the scribble about once in 128 tasks) | none needed |
| **The RSP steps by its pipeline's cycles** (rsp-python rung 6's first part: latencies, the taken branch's bubble, the store-after-load stall, dual issue), not one instruction a cycle | sp.py `sync` | DOC (rsp-python decisions P28-P33); FITTED: with the DOC's PI costs only 7 cycles a poll lands r5 in the window (6 and 8 miss by far); OBSERVED: ares's pipeline gives 7 | rsp-python's open items (a console timing of an MFC0 poll loop) |
| **The PI DMA's time**: per PI page entered (2^(PGS+2) bytes) ADDRESS_SETUP 14 + LAT + 1; per halfword (PWD + 1) + (RLS + 1); per 128-byte buffer BLOCK_WRITEBACK 28; START_OVERHEAD 33 once. 1 MiB with the 6105 header's timing: 12,449,825 RCP cycles; the window at 7 cycles a poll is 12,386,311-12,500,992 | pi.py | DOC (the address once a page; ALE_L high at least 14 cycles; the strobe widths); FITTED (the write-back: the window allows 20.2-34.2 a buffer, rasky's PI dumps alone 20-38 (least squares 38); 28 is near the window's middle and is the value ares v148 `pi/dma.cpp` uses, OBSERVED); FITTED (33: the dumps); validation/pi_dma_dumps.py --timing 24,512 / 24,512 within tolerance (was 24,509) | a console measurement of a 1 MiB PI DMA's time (Count before the write to PI_WR_LEN and at the interrupt), and of 128-byte and 512-byte-crossing DMAs to split page and buffer costs |
| The previous reading (LAT + 1 per 128-byte block, no 14, no write-back) is overruled: 12,591,154 cycles, 1.1 % slow, r5 run to 0xFFFFFFFF (2,097,154 polls) | pi.py | as above | settled with the row above |

## The alpha compare's random threshold (2026-12-18; provisional, in rdp/pixel.py and rdp/pipeline.py)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| With dither_alpha_en the 1- and 2-cycle alpha compare takes a random 8-bit threshold, uniform over 0-255, passing when the alpha is at least it; the blend colour's alpha is not used | rdp/pipeline.py `_write_pixel` | DOC (n64brew Set Other Modes: "0 blend color register alpha, 1 random"); OBSERVED (ares v148 / paraLLEl-RDP, `validation/rdp_probe.py --family alphacmp`, seeds 1 and 2: a flat alpha A passes on (A + 1) of 256 dots in every cell, 1- and 2-cycle, every alpha dither, the blend alpha random; the cells' spread about A + 1 rms 7.1 and 7.0, as independent draws give) | a console capture of a flat alpha with dither_alpha_en |
| Its bits: the noise registers' a, b, c of the pixel's cycle and the two after, abc abc ab (`pixel.noise_threshold`) | rdp/pixel.py | HYPOTHESIS (no capture or detector shares our bits); chosen over one register's eight bits, which make a pixel's threshold its neighbour's shifted by one bit and spread a cell's count 1.6 times wider than ares's (rms 11.5 against 7.1); with the three registers the spread is ares's (rms 7.0 and 6.7). At the RDP's first cycles the registers' all-ones start gives a run of low thresholds (probe cell 0: 34 of 256 pass at alpha 0, ares 1): the phase's HYPOTHESIS, unchanged | the same capture, and NOISE read beside it |
| COPY mode's 8-bit-image compare with dither_alpha_en still uses the blend alpha (unchanged) | rdp/core.py | HYPOTHESIS; parallel-rdp differs on 8-bit COPY images anyway (decisions M4a) | a console capture |

## The accuracy sitting of 2026-12-23 (each provisional, each in its module)

An independent review's findings. The RDP's image formats:

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| 1-cycle writes (and 2-cycle, not probed: HYPOTHESIS) to an **8-bit image**, any format: the byte at an even address is the pixel's red, at an odd address its green; the byte's address decides, not x | rdp/pipeline.py `_write_pixel` | DOC (Set Color Image: "all 8-bit modes behave identically"); OBSERVED (ares v148, `validation/rdp_image_probe.py`, seeds 1-4: 448 / 448 random cases byte for byte); the address rather than x also where the image starts at an odd address (`--start 1` and `3`) | a console capture of a two-colour rectangle in an I8 image |
| Their **9th bits**: a write at an odd address puts the byte's bit 0 in both 9th bits of its halfword, one at an even address leaves them; the coverage is not kept | as above | OBSERVED (the same cases, the area read back as a 16-bit image: 448 / 448) | an EBus read after such a draw |
| **4-bit images**: a zero byte at the pixel's 8-bit address, any format; the 9th bits left alone | as above | DOC ("4-bit modes only write 0s as bytes"); a byte a pixel and the 9th bits OBSERVED (224 / 224) | the same |
| **16-bit images that are not RGBA** (all four formats alike): red, all 8 bits, in the high byte, the coverage in the low byte's top three bits, both 9th bits 0; read back as a grey and that coverage | `_write_pixel`, `_read_memory` | DOC ("16-bit and 32-bit RGBA modes differ from other modes": that they differ, not how); OBSERVED (172 / 172 cases) | a console capture of an IA16 colour image |
| **32-bit images** write alike in every format | unchanged | OBSERVED (ares: no difference seen); the DOC sentence above says the 32-bit RGBA mode differs too: open, the document gives no rule | a console capture of a 32-bit image that is not RGBA |
| The RGB dither acts on 8 bits (up to the next multiple of 8) in every image but 16-bit RGBA, where it cuts to 5 | `_write_pixel` | DOC (the cut to 5 bits "if targeting a 16-bit color image"); the rest OBSERVED | as above |
| The depth image's start drops address bit 0 | rdp/core.py `snapshot` | OBSERVED (ares, `rdp_image_probe.py --family depth`, seeds 1 and 2: 551 of 560 cases over starts 0-3, written and compared; before, starts 1 and 3 agreed in 4 of 140; the nine left are all decal-mode compares, at every start) | as the next row |
| A 16-bit image's start drops address bit 0, a 32-bit one's bits 1-0, for writes and memory reads in 1- and 2-cycle mode | rdp/core.py `snapshot` | OBSERVED (ares, `rdp_image_probe.py --start 1`, `2`, `3`, seed 1: 280 / 280 each, 1-cycle); DOC only asks for 64-byte alignment | a console draw to an image off its alignment |
| cvg_x_alpha's product: coverage x alpha + 4, an alpha of 255 counting as 256 (was coverage x (alpha + 1) + 3) | rdp/pipeline.py `_write_pixel` | FITTED to OBSERVED data (ares v148, `rdp_image_probe.py --family cvg`: all 2,048 pairs of coverage and alpha; the four cases of seeds 1-4 that missed now agree). alpha + (alpha >> 7) in place of the 255 rule fits seeds 1-4 too and misses 16 pairs of the sweep | the same sweep on a console |

The PIF, RDRAM and the RSP's plan:

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| A joybus handshake's lengths are read when it runs; one that no longer fits before the command byte (the CPU rewrote PIF RAM since the parse) is not run and changes nothing | pif.py `execute` | DOC (the parse keeps "the pointers to the beginning of each channel's handshakes", and ignores a handshake that "does not fully fit"); that the run applies the parse's rule HYPOTHESIS. Before, PIF RAM grew past 64 bytes | a console run of such a frame |
| A handshake with TX 0 (0x40 with the reset flag): the reset, nothing sent, a timeout | pif.py `execute` | DOC (valid lengths are 0x01-0x3F, so undefined); HYPOTHESIS. Before, the device model raised a host error | the same |
| An RDRAM access across a chip edge is **split** there, not refused | rdram.py `read`, `write` | DOC (each chip answers the addresses of its own ID). Split because ordinary programs can reach it: the AI's sample stream after an odd count of samples, a VI line, a PI DMA to the cartridge from a halfword address. (An RDP pixel cannot: its image starts on its own size.) The CPU cannot: its accesses are aligned | - |
| The RSP's issue plan follows IMEM's words (rsp-python decision P34), so a console restored from a save state times a rewritten instruction as the running one does | rsp-python core.py | HYPOTHESIS (rsp-python's row) | rsp-python's row |
| An IMEM word the CPU rewrites (a store or a DMA) while the RSP waits on a stall issues in the RSP cycle after the write, never at or before it. With P34 alone it could issue up to two cycles before (found by review; a store 6-11 half-PClocks after the start of a load and its user gave an issue at 6), and the collision rule was passed by | sp.py `_imem_written` | HYPOTHESIS (cause before effect; a console may have latched the old word) | a console program that rewrites the word an RSP stall is waiting on |

The small N64 items:

| Item | State | Evidence |
| --- | --- | --- |
| SI_PIF_AD_WR4B while a transfer is under way finishes it first; before, the transfer was lost | fixed, pif.py | HYPOTHESIS, the rule a direct write already had (DOC: the register is "basically broken"). It also ends a 4-byte packet under way, so two WR4Bs close together raise two interrupts where one came before |
| A posted PI write reaches the cartridge when its bus cycles end, not at the next PI access | fixed, pi.py, machine.py | DOC (Parallel Interface: /WR's rising edge writes the latched location; nothing there waits for another access). Both halfwords landing together at the end of the bus cycles: HYPOTHESIS, the model's choice |
| AI_DACRATE written while a buffer plays: the samples already sent stay sent, the rest play at the new rate, the end and its interrupt move with them; before, the new rate applied from the buffer's start and the end's event stayed where it was | fixed, ai.py | HYPOTHESIS (that past samples are not timed again needs no source; the sample under way starting again is a choice) |
| A read of MI_INTERRUPT brings up only the RSP first, so an interrupt raised within the reading instruction shows one instruction late | open; machine.py's note claimed otherwise and is corrected | HYPOTHESIS that no program can tell |
| The RTC's time stands still once written | open; joybus.py's note claimed an offset and is corrected | DOC: the block "updates once per second". A clock that runs on needs the host time of the write in the save state (a format version 3), for one cartridge, Animal Forest |
| The VR4300's ERET loads the reserved registers' latch, exception entry does not | open | vr4300-python decision 64 |

## Dedither in AA modes 1 and 2 (2026-12-18; provisional, in vi.py)

| Choice | Module | Evidence | What would settle it |
| --- | --- | --- | --- |
| Dedither (VI_CTRL bit 16) runs in AA_NEEDED and RESAMPLE as in AA_ALWAYS and REPLICATE: on fully covered pixels with AA (mode 1), on every pixel without (mode 2), with the lines above and below. Replaces "off in modes 1 and 2" | vi.py `_filtered_row` | DOC (n64brew VI_CTRL: the filter "only works correctly" in modes 0 and 3; in the others "the image becomes corrupted by vertical streaks", photographs in a libdragon issue); OBSERVED (ares v148, `vi_probe.py --ctrl 0x10103`, `0x10203`: 103,446 / 103,470 and 147,848 / 147,888 dots as dedithered with the normal neighbours; same rows, the two lines above, the two below each match under 10 %; with the change the probes give 147,886 and 147,884 of 147,888 dots equal, were 44,441 and 28). The streaks are not modelled: neither the old "off" nor ares draws them | a console capture of a dithered 16-bit image in modes 1 and 2 with dedither on |
