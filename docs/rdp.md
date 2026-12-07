<!-- SPDX-License-Identifier: MIT -->
# The RDP (Reality Display Processor)

Sources: n64brew: Reality Display Processor and its Commands, Pipeline, Interface and Hazards
subpages; Coverage Unit (CC BY-SA 4.0, facts only, tier 3); Nintendo's "Ultra64 RDP Command
Summary" and programming manual (leaked SGI/Nintendo documents listed on ultra64.ca, tier
2, facts only, **not fetched tonight**: the site hides its links behind scripts).
Comparators: parallel-rdp (MIT, tier 5, readable), ares (uses parallel-rdp), MAME (closed
box); angrylion-rdp-plus is under MAME's old non-commercial licence: closed box only, and
under the 2026-11-25 rule it is built, if ever, in emu-tools-gpl2, never here.

**Chip rule.** The RDP is a non-CPU chip used by one machine (the N64; the iQue Player and
the Aleck64 arcade board are the same RCP). It stays inside the board as a package
(`n64_python.rdp`), behind a pin-shaped interface (command words in, RDRAM transactions out,
the DP interrupt), so it could be extracted if a second user appeared. None is known.

## What it does

A fixed-function pipeline at the RCP clock (62.5 MHz), fed by 64-bit command words from
RDRAM or from the RSP's DMEM over the XBUS (DPC_STATUS bit 0), between DPC_START and
DPC_END; one pending transfer is double-buffered behind the active one.

Logical stages (n64brew: RDP Pipeline, which warns they overlap): rasterise (edge walking of
a triangle given as three edges with slopes; rectangles are left-major triangles with zero
slopes) with attribute interpolation and 4x4 subpixel coverage; perspective divide of S,T by
W; texture coordinate shift, tile offset, clamp/mirror/mask; **4 texels sampled from TMEM**
and expanded to RGBA32; texture filter (point, bilinear, the 3-point "median"); colour
combiner ((A-B)*C+D per RGB and alpha, two cycles in 2-cycle mode); chroma key; alpha fixups;
dither; memory colour read; Z compare; alpha compare; coverage reject; **blender**
(p*a + m*b, divided by a+b on antialiased edges); RGB dither to 5:5:5 for 16-bit targets;
the span buffers and the RDRAM write; Z write.

Cycle modes: 1-cycle (one pixel per clock), 2-cycle (one per two clocks, two texture /
combiner / blender passes), COPY (64 bits of texels per step, no filtering, a TLUT allowed),
FILL (64 bits of the fill colour per step, straight to RDRAM).

TMEM is 4 KB addressed in 64-bit words; TLUTs live in the high half, each entry stored four
times; loads past the end wrap; LOAD_BLOCK is limited to 2048 texels and swaps the 32-bit
words of odd lines by a u1.11 counter (too little precision misses swaps). TMEM's bank
organisation is not on the wiki (U).

## Commands (n64brew: RDP Commands)

Opcode in bits 61-56 of the first word; lengths in 64-bit words:

| Opcodes | Command | Words |
| --- | --- | --- |
| 0x08-0x0F | triangles: fill, +Z, +texture, +texture+Z, +shade, +shade+Z, +shade+texture, +all | 4 + shade 8 + texture 8 + Z 2 (4, 6, 12, 14, 12, 14, 20, 22) |
| 0x24, 0x25 | texture rectangle, flipped | 2 |
| 0x26-0x29 | SYNC_LOAD, SYNC_PIPE, SYNC_TILE, SYNC_FULL | 1 |
| 0x2A-0x2F | set key GB, key R, convert (YUV), scissor, primitive depth, other modes | 1 |
| 0x30, 0x32-0x37 | load TLUT, set tile size, load block, load tile, set tile, fill rectangle, set fill colour | 1 |
| 0x38-0x3F | set fog, blend, primitive, environment colour; set combine; set texture, depth, colour image | 1 |
| 0x00-0x07, 0x10-0x23, 0x31 | no-op ("TOVERIFY") | 1 |

Fixed-point formats: Y edges s11.2, X and slopes s.16, shade and texture s15.16, Z 16.16;
texture rectangle S,T s10.5 and steps s5.10; scissor u10.2 (and it cannot be disabled).

## Syncs and hazards (where the specification must be exact about wrong programs)

- SYNC_LOAD, SYNC_PIPE, SYNC_TILE stall a fixed 25, 50 and 33 GCLK cycles (the wiki states
  these as exact counts, method not given); SYNC_FULL waits for all work and raises the DP
  interrupt; nothing may be sent until busy clears "or the RDP can crash".
- Without a sync the tail pixels of the previous primitive see the new state; the wiki
  tabulates how many cycles are corrupted per attribute (combiner 24/22, blender 26/24,
  tile 13/10, and so on; several TBC).
- Hazards RH#001-004 (libdragon's validator detects them; "not emulated by ares"): TEX1 in
  1-cycle mode gives the next pixel's value; 2-cycle TEX0/TEX1 cross-talk (Monster Truck
  Madness shows it); COMBINED in the first cycle gives the previous pixel; SHADE on unshaded
  primitives is garbage.
- 2-cycle bugs listed on the Commands page: first-cycle memory colour and coverage from the
  previous pixel; second-cycle shade alpha from the next pixel.

A software RDP that is "correct" for correct programs and undefined for wrong ones does not
match the hardware on games that break the rules (the hazards are seen in shipped games).
The specification models the pipeline's timing in pixels and cycles so that these effects
fall out of it, where the evidence says how; where it does not (TBC rows), the choice is a
marked HYPOTHESIS. This is a modelling-level decision (handoff-brief Open decision 4).

## Coverage, Z and formats

- Coverage: a 4x4 subpixel mask counted through the checkerboard 0xA5A5, so 0-8; memory
  coverage is 3 bits ("full" is 7) in the hidden 9th bits of a 16-bit colour buffer (and the
  low alpha bits of a 32-bit one) (C11: the 0-8 range against 3 bits).
- Z: 18 bits per pixel, a compressed floating format with a dz; the depth image uses the
  colour image's width; 64-byte alignment.
- Colour images: RGBA16 (5:5:5:1), RGBA32, I8; 4-bit targets write zeros and FILL to them
  crashes.

## Judges for the RDP

There is **no tier-1 RDP judge we hold**, and no die model. In order:

1. **Hardware-run test ROMs with pictures**: krom's `RDPTest` (Unlicense, PNG photos beside
   many tests), `tex_sampling_rom` (MIT), libdragon's `tests/` rdpq tests (Unlicense, run on
   hardware by its developers; self-checking against expected framebuffers in some cases),
   nemu64-test `rdp` (7 tests).
2. **parallel-rdp** (MIT, tier 5): bit-exact against angrylion by its authors' account; a
   detector of differences, readable, and the source of facts with its notice if used.
3. MAME (closed box), ares (ISC, uses parallel-rdp, so not independent of 2).

Rung exit tests are pixel-exact against (1), and differences against (2) are listed as
detector findings, never as failures.

## M4a as built (era3-46, 2026-12-07)

`src/n64_python/rdp/` (decision 3: a board package): `interface.py` (the DPC registers and
the command DMA), `core.py` (the command processor), `timing.py` (the RDP's timing as one
table). The pin-shaped interface: the core takes 64-bit command words (`push`) and drives an
RDRAM port (`read(addr, size)`, `write(addr, size, value)`, 24-bit physical addresses) and a
SYNC_FULL pin; the front end feeds it from RDRAM or DMEM (XBUS) and raises the DP interrupt
through the MI. The board wires the same `DPC` object to the CPU's 0x04100000 and to the
RSP's COP0 c8-c15 (the RSP's accesses carry its own time). The DPS registers (0x04200000:
span-buffer test access) stay storage.

**Built, with its evidence** (each rule is tagged in the code):

| Part | What | Evidence |
| --- | --- | --- |
| DPC_START/END | 24-bit, low 3 bits read 0; START latches and sets START_PENDING; START writes while it is set are ignored; END: incremental, new transfer, or pending behind a running one | DOC; TEST ROM (nemu64-test `rdp`: masking, start-valid; the ignored second START write is the test ROM's, where the wiki says it updates the pending value) |
| DPC_CURRENT | after the last word fetched; a transfer fetches while CURRENT < END, never wrapping | DOC; TEST ROM ("Run from DMEM (overflowing dmem)") |
| XBUS | DMEM fetches wrap at 4 KB, CURRENT and END keep their value | DOC; TEST ROM |
| DPC_STATUS | the eleven read bits and the write pairs; 0xA8 between commands, 0x80 after SYNC_FULL, 0x81 with XBUS | DOC; TEST ROM ("Flags during a run"); krom RDPTest (0x80, 0x81) |
| The pending transfer, FREEZE, FLUSH | double buffering; FREEZE holds a transfer (DMA_BUSY); FLUSH drops transfers | DOC; behaviour under FLUSH HYPOTHESIS |
| SYNC_FULL | PIPE_BUSY falls, the DP interrupt rises | DOC |
| Counters | CLOCK at the RCP clock from power on, reset only by CLR_CLOCK, writes ignored; BUFBUSY, PIPEBUSY, TMEM from the timing table | DOC; TEST ROM (CLOCK write-only); the table HYPOTHESIS |
| Command lengths | triangles 4/6/12/14/12/14/20/22, texture rectangles 2, all else 1; no-ops 0x00-0x07, 0x10-0x23, 0x31; a command cut by END waits for its rest | DOC |
| Sync stalls | SYNC_LOAD 25, SYNC_PIPE 50, SYNC_TILE 33 cycles, as data | DOC (method not given) |
| State | colour/depth/texture images, scissor (with field and odd), other modes stored whole, fill and blend colours, eight tiles, set tile size; fog, primitive, environment, combine, keys, convert, primitive depth stored for M4b | DOC |
| TMEM | 4 KB; loads wrap; LOAD_BLOCK (2048 texels at most, the odd-line word swap by the u1.11 counter, the tile's size set to (sl, tl, sh, dxt)); LOAD_TILE (odd lines swapped, the tile's size set); LOAD_TLUT (each entry stored four times, the tile's size set); 32-bit texels split red-green low, blue-alpha high | DOC; the split OBSERVED (parallel-rdp `shaders/tmem_update.comp:121`); LOAD_BLOCK's per-line TMEM stride OBSERVED (`tmem_update.comp:153-155`), HYPOTHESIS |
| FILL | Fill Rectangle, and Texture Rectangle in FILL mode: the fill colour's byte `address & 3`, any colour-image size, one 64-bit word a cycle; a 4-bit image hangs the RDP | DOC (the hang's observable state HYPOTHESIS) |
| COPY | Texture Rectangle and Flip, and Fill Rectangle in COPY mode (all texture attributes 0); s10.5/s5.10 stepping 64 bits of texels a step; shift, tile origin, mirror, mask, no clamp; odd lines through the swap; TLUT (CI4 with the palette nibble, CI8) with each pixel of a step reading its own copy of the entry; alpha compare by the colour image's size; 32-bit images not written; 4-bit images written 0 | DOC; the flipped stepping and the TLUT lane OBSERVED (parallel-rdp `rdp_device.cpp:806-809`, `shaders/texture.h:416, 438-443`); attributes stepped from the rectangle's own corner HYPOTHESIS |
| Rasterising FILL and COPY rectangles | lower-right inclusive; scissor inclusive right, exclusive bottom; fractional edges by the quarter-pixel rule in `core.py` `_rows_and_columns` | DOC for whole pixels; fractional edges HYPOTHESIS, OBSERVED as parallel-rdp's output in black-box probes (below) |

**Time** (decisions.md, "Chip-level choices made in M4a"): a transfer's commands run inside
the register write that starts or extends it; every RDRAM write lands at once. The table's
cycles feed only the counters. Decision 4's pipeline model, with the one-pixel lags of the
hazards and the cycles as time, is M4b's.

**Not built** (M4b): triangles (read by their length and skipped) and every rectangle in 1-
or 2-cycle mode (read and skipped; `RDPCore.undrawn` counts them): the combiner, blender,
dither, coverage, Z and the texture filter; the SYNC_FULL hang hazards; the random alpha
threshold of `dither_alpha_en` in COPY mode (the blend alpha is used); the span buffers.

### Judges (2026-12-07, status.md for the commands and the commit)

- krom's RDPTest/CPU and RDPTest/RSP through the board (`validation/run_krom_rdp.py`): both
  pass their own checks (START, END, CURRENT, STATUS), and every row of their pictures is
  pixel-identical except the CLOCK, BUFBUSY and PIPEBUSY lines (222 / 240 rows identical
  each). The pictures show 0 in all four counters; a console's DPC_CLOCK runs from power on
  (DOC; TEST ROM: nemu64-test's `rsp_timing` reads it advancing), so the pictures' counter
  values do not look like a capture's (krom's pictures are expected screens, capture
  unverified); our BUFBUSY and PIPEBUSY are the timing table's (HYPOTHESIS). TMEM reads 0 in
  both (no loads). Both pictures also show the whole header text: on a console the 76,800-
  pixel FILL (about 600 µs at 64 bits a cycle) would still be running while the CPU prints
  its first line and would reach the header's lines about 20-40 µs after the DPC_END
  write, so the pictures fit an RDP that completes at once, like M4a's, better than a
  console (an inference from DOC rates, not a measurement).
- nemu64-test's `rdp` group (7 tests: the six interface tests and `filled_triangle`):
  era3-28's runner has not landed; the six interface tests are restated in
  `tests/test_m4a.py`; `filled_triangle` (a 1-cycle triangle) is M4b's.
- **Detector: parallel-rdp** (MIT, tier 5), built headless outside the repository with
  `scripts/parallel_rdp/build.sh` (parallel-rdp-standalone `388d70f`, the same parallel-rdp
  commit as `reference/src/parallel-rdp`; Vulkan on Mesa's lavapipe) and run as a black box
  through our driver `scripts/parallel_rdp/prdp_run.cpp`. `validation/detect_parallel_rdp.py`
  runs 13 named FILL/COPY/load cases and seeded random ones (FILL of every size with
  fractional rectangles and scissors and field mode; COPY of random textures with random
  shift, mask, mirror, s, t, dsdx, dtdy, flipped or not, CI4/CI8 through a TLUT) through both,
  comparing the colour images and the final TMEM. Findings, classified:
  - the fractional-edge rules for FILL/COPY rectangles were taken from black-box probes of
    parallel-rdp (the wiki lists FILL-mode scissoring as not understood): HYPOTHESIS,
    fidelity to the detector;
  - pixels at x at or beyond the colour image's width (they land on the next line):
    parallel-rdp does not write them; we do, as DOC says "the color image width has no
    effect" on what is drawn (2 cases in about 1,000 random FILLs);
  - COPY to an 8-bit colour image: the second half of each 8-pixel step differs
    (parallel-rdp replicates texels there); ours is HYPOTHESIS, left for M4b's judges.
  Everything else identical: every random COPY (about 600, flips, masks, mirrors, shifts and
  TLUTs among them), every load case and the final TMEM.

Read for facts with their notice (NOTICE.md): parallel-rdp (MIT) `parallel-rdp/rdp_device.cpp`
(texture rectangle setup, lines 713-830), `parallel-rdp/shaders/texture.h` (lines 40-80,
355-480: the copy sampler), `interpolation.h` (55-76), `memory_interfacing.h` (395-480),
`tmem_update.comp` (25-400). The specification was written from n64brew and nemu64-test; the
facts taken from parallel-rdp are tagged OBSERVED where used.
