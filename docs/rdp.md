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
  top three alpha bits of a 32-bit one: TEST ROM, nemu64-test `filled_triangle` expects alpha
  0xE0 at full coverage; M4b) (C11: the 0-8 range against 3 bits).
- Z: 18 bits per pixel, a compressed floating format with a dz; the depth image uses the
  colour image's width; 64-byte alignment.
- Colour images: RGBA16 (5:5:5:1), RGBA32, I8; 4-bit targets write zeros and FILL to them
  crashes. What 1- and 2-cycle mode writes for each format and size: "The colour image
  write", at the end.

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
  era3-28's runner had not landed (it has since: 6 / 6 on the board, status.md); the six interface tests are restated in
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

## M4b as built (era3-47, 2026-12-07)

1- and 2-cycle mode, in four new modules of `src/n64_python/rdp/` and the core's dispatch
(the era3-47 modules described here were replaced on 2026-12-07 by the clean-room rewrite
below, with the same interface and the same parts; its internal structure is its own):

- `raster.py`: the triangle words decoded (edges, shade, texture, Z), rectangles as
  left-major triangles, the edge walker (`span`: a line's four quarter-line edges in eighths
  of a pixel, clipped by the scissor), 4x4 checkerboard coverage (8 samples), the attributes
  at each pixel (shade and Z corrected to the first covered sample), the perspective divide;
- `texture.py`: the tile's shift, clamp (implied by a mask of 0), mirror and mask; the texel
  fetch from TMEM for every format and size, the TLUT (RGBA16 or IA16 entries, each texel of
  a footprint reading its own copy), the 3-point filter, the mid-texel average, the YUV
  conversion step (when the cycle's bi_lerp is 0), convert_one, the LOD (tex_lod_en,
  sharpen, detail, min_level);
- `pixel.py`: the combiner ((A-B)*C+D, its 9-bit sign handling, 1 = 256, the clamp of the
  last cycle), the alpha fixups (cvg_x_alpha, alpha_cvg_select), the dither matrices and the
  RGB dither, the blender (both cycles, the force_blend shift, the divide on anti-aliased
  edges, the memory-coverage blend shifts), coverage writes (clamp, wrap, full, save), Z
  compression and dz, the four Z modes;
- `pipeline.py`: decision 4's model (below), the memory read, alpha compare, coverage
  rejection, the colour and depth writes for 32-bit RGBA, 16-bit RGBA and IA, 8-bit and
  4-bit images (the coverage in the 16-bit image's alpha bit and 9th bits, in a 32-bit
  image's alpha top bits). *From the clean-room rewrite of the same day until 2026-12-23
  only the 16-bit (always as RGBA) and 32-bit colour writes were there: an 8- or 4-bit
  image got its depth and no colour. "The colour image write", at the end, is what is
  built now;*
- `core.py`: triangles 0x08-0x0F and rectangles (fill, texture, flipped) in 1- and 2-cycle
  mode go to the pipeline; FILL-mode triangles fill their spans; COPY-mode triangles are
  read and counted (`undrawn`), not drawn.

**Decision 4: pixels, lags, corruption.** A primitive is rasterised into spans when its
command arrives; each pixel carries a snapshot of the attributes (`PipeState`) and the
cycle it entered the pipeline (`RDPCore.now`: commands' costs, a pixel's 1 or 2 cycles, a
dead cycle a line). A span is evaluated as a whole, in the RDP's order (left to right for
a left-major primitive, right to left otherwise), every pixel from its start to its end
whether covered or not, so the hazards' one-pixel lags fall out of reading a neighbour's
value (`timing.LAG`, data):

| Lag | Rule | Evidence |
| --- | --- | --- |
| COMBINED in the first (or only) cycle | the previous pixel's combiner output | DOC (RH#003); "garbage on the first pixel of the scanline": the register's last value (HYPOTHESIS) |
| TEX1 in 1-cycle mode | the next pixel's sample of the TEX0 tile, through the second cycle's filter settings | DOC (RH#001) for the pixel; the filter OBSERVED (black box, era3-55) |
| TEX0, TEX1 in the second cycle | TEX0 the current pixel's second texture, TEX1 the next pixel's first texture | DOC (RH#002) |
| memory colour and coverage, first blender cycle (2-cycle) | the previous pixel's | DOC (Set Other Modes, 2-cycle bugs) |
| shade alpha, second blender cycle (2-cycle) | the next pixel's | DOC |
| alpha compare (2-cycle) | the next pixel's first-cycle alpha | DOC |
| past a line's last pixel | the next pixel on the line | HYPOTHESIS (era3-55); DOC: "garbage data on the last visible pixel" |

A command that changes an attribute without a sync rewrites that attribute in the snapshots
of the pending pixels that entered within its row's count of cycles (`timing.CORRUPTION`:
n64brew's table, 1-cycle and 2-cycle columns; each TBC row takes a neighbouring row's value,
HYPOTHESIS, named in the table; othermode fields by bit mask, Set Tile but not Set Tile
Size, the combiner's inputs but not the primitive colour, the blender's inputs). The window's
alignment (the command after the primitive executes one cycle after the line's dead cycle)
is HYPOTHESIS; the relative counts are DOC: n64brew's snippet (set env green, a no-op, set env
blue) corrupts two pixels green, one without the no-op (`tests/test_m4b.py`). Spans are
evaluated once no command can reach them, before any TMEM load or FILL/COPY rectangle (which
write by their own paths), at SYNC_FULL, and when the command FIFO runs dry (HYPOTHESIS: a
later transfer no longer reaches them).

**Arithmetic.** Rewritten clean-room on 2026-12-07 (era3-55, below): the bit-level rules
now come from black-box probes of parallel-rdp, not from its source. The description of the
era3-47 arithmetic that stood here is superseded by "Clean-room rewrite of M4b".

### Judges (2026-12-07, status.md for the commands and the commit)

- **krom's RSPTest/XBUS** (`validation/run_krom_rdp.py`, now 3 programs): the RSP's MTC0
  starts a list in DMEM over the XBUS: FILL clears of a 16-bit depth and colour image, then
  four 1-cycle fill rectangles (blender P = blend colour, Z from the primitive depth, compare
  and update) that overlap by depth. **PASS**: its distinct lines match its picture's
  exactly (5 / 5); 234 / 240 rows are identical, the picture's runs of identical lines being
  one line longer at each of three edges (16 17 113 81 13 against our 16 16 112 80 16), the
  repeated-line layout several RSPTest pictures show (status.md, M2a). Read as tier 3, capture
  unverified: the 1-cycle rectangles' exclusive lower edge (DOC) gives our runs.
- **nemu64-test `filled_triangle`** (TEST ROM), restated in `tests/test_m4b.py` because
  era3-28's runner has not landed: its five named triangles and its four scissor sweeps
  (left and top 0-11 quarter pixels, right and bottom 0-31) against its CPU model: **all
  pass**. Its randomized test (oorandom seed 0, 100 trapezoids with zero slopes) was not
  adopted: on those triangles (oorandom's PCG32 restated here, unverified against the
  crate) the model differs from the CPU model in 21 / 100, all where an edge has a fraction:
  the CPU model draws any pixel touched at a quarter-pixel step, the model (and parallel-rdp)
  rejects a pixel whose first coverage sample is uncovered when antialias_en is off (DOC:
  Pipeline, "Coverage Pixel Rejection"); with an "any sample" rule 12 still differ (some
  with YM below YH or YL). Whether the console passes that test is not known here:
  **finding, not settled** (a console run of nemu64-test's `rdp` group, or its author's
  log, would settle it).
- **tex_sampling_rom** (MIT): **owed**. No ROM is shipped; it builds against libultra
  (Nintendo's SDK, `/etc/n64/usr/include` in its Makefile) with a MIPS GCC, neither on this
  machine, and libultra is not a toolchain the family may use; it is an interactive demo
  with no expected pictures or verdicts. An open build (libdragon or the open ultralib) and
  console captures would make it a judge.
- **parallel-rdp, detector** (tier 5, `validation/detect_parallel_rdp_m4b.py`): seeded random
  1- and 2-cycle triangles and texture rectangles (random edges, shade, texture and Z
  gradients, othermodes, combiner, blender, colours, a random texture format in TMEM, 16- or
  32-bit images filled with random bytes) through both, colour and depth images compared:
  - `plain` (nothing either model leaves out on purpose): **300 / 300** identical (seeds 1, 2, 3);
  - `aa` (anti-aliasing, the blender's divide): **100 / 100** (seed 3);
  - `extra` (the LOD with sharpen and detail, convert_one, YUV textures): **99 / 100** (seed
    5); the one: 1-cycle TEX1 with the LOD on, 3 pixels where the next pixel's LOD picks
    another tile (parallel-rdp samples the next pixel's S/T with the current pixel's tile;
    the model with the next pixel's: HYPOTHESIS either way);
  - `lags` (the lag inputs allowed): **77 / 100**; with `--their-lags` (this model given
    parallel-rdp's reading: no lag but RH#001's) **100 / 100**, so every difference is the
    hazards' lags, which parallel-rdp does not model (its shading.h says so).
  Detector setup facts: parallel-rdp's hidden RDRAM starts as all ones (its
  `clear_hidden_rdram`), and a tile descriptor never set has no implied clamp there, so the
  detector sets every tile it uses.
- M4a's two RDPTest programs: unchanged, **2 / 2**.

The era3-47 counts above were measured on the modules written with parallel-rdp's source
open; those modules were moved aside unread and rewritten (next section), whose counts
replace these.

## Clean-room rewrite of M4b (era3-55, 2026-12-07)

Aubrey's decision "C": facts stay, code that followed parallel-rdp's arithmetic step by step
is rewritten. `raster.py`, `texture.py`, `pixel.py` and `pipeline.py` were moved aside
unread (to a backup folder outside the repository) and written again from n64brew, the
tests and this document's behaviour descriptions, with every rule n64brew does not give
measured from parallel-rdp run as a black box (docs/provenance.md lists the probes). The
public interface is unchanged; `core.py`, `interface.py`, `timing.py` and the tests are as
they were. What the probes found, in this repository's own terms (each tagged in the code):

| Part | Rule (OBSERVED (black box) unless marked) |
| --- | --- |
| Walker | each edge's X at quarter line q is (X >> 1) + (dX >> 3) * q in 15 fractional bits, 27 bits wrapping; X fields 28 bits, slopes 30; a sample at quarter column c is covered when left <= c < right; the scissor clips samples on both axes to the quarter pixel |
| Coverage | the 0xA5A5 checkerboard (DOC): columns 0 and 2 on even sublines, 1 and 3 on odd; with antialias_en off a pixel needs its first sample |
| Attributes | the line start: (V + dV/de * n) with 9 bits dropped, minus ceil((dV/dx >> 9) * fr8 / 256) for the major edge's 8 fraction bits, plus three quarters of (dV/de - dV/dy) on lines where the major edge leans away from the span (the attributes then start on the fourth quarter line), kept with 10 bits dropped; the step along the span drops 5 bits of d/dx for shade and S/T, none for Z; shade and Z move to the first covered sample of a partly covered pixel at granularity 2^14 and 2^10, S/T do not (DOC: RGBA and depth correction); shade clamps as the combiner does; Z is bits 30:13 with a saturating top |
| Perspective | W's top 16 bits normalised; 64 knots 2^20 / (64 + i) (knot 6 one lower) with straight lines between, measured over every W; s * 4r >> (15 - k), clamped; W <= 0 gives 0x7FFF |
| Texture | shift within 16 bits; clamp at or past hi - lo to the whole texel (hi >> 2) - (lo >> 2); 5551 bits replicated; CI4 without a TLUT is palette:index; YUV texels from low (U, V) and high (Y) TMEM; the conversion step ((2K + 1) * c + 128) >> 8 on the 3-point pivot texel; LOD tiles, fraction, detail, sharpen, min_level's low 5 bits |
| Combiner | A, B, D read 9-bit values 384-511 as negative, C two's complement; K4 an A/B/D read, K5 a C read; ((A - B) * C + D * 256 + 128) >> 8, 9 bits |
| Blender | (P * a + M * (b + 1)) >> 5, wrapping; a combiner alpha of 255 with B = 1 - A gives P in the last cycle; B = memory coverage uses 3-bit weights shifted by the dz codes' difference; the divide (sum >> 2) // ((a >> 2) + (b >> 2) + 1) (a plain quotient: HYPOTHESIS beyond the sweeps); an edge is coverage + memory coverage < 8 |
| Pixel | coverage x alpha via p = cvg * a + 4, an alpha of 255 counting as 256 (2026-12-23; was cvg * (a + 1) + 3); alpha dither min(255, a + d), 7 - d inverse, reaching the blender; RGB dither on 16- and 32-bit images; 16-bit memory reads c << 3; the clamp coverage mode wraps on unblended pixels; color_on_cvg writes M |
| Depth | front z < zmem; near |z - zmem| <= 8 * max(16, 2 << code, dz); opaque, interpenetrating (scaling coverage by the distance when it overflows), transparent, decal; dz = ((|dz/dx| >> 16) + (|dz/dy| >> 16)) << 1 rounded down to a power of two (the primitive's dz stored through a cheap log2) |

Lags (decision 4, unchanged in shape): the lag table is the same (`timing.LAG`); RH#001's
TEX1 is the next slot's coordinates sampled with the primitive's base tile through the
second cycle's filter settings; past a line's last pixel the next pixel is the one after it on the
same line (HYPOTHESIS; the era3-47 next-line rule came from parallel-rdp's source and was not
carried over). The span is the pixels from the first to the last covered pixel.

### Judges after the rewrite (2026-12-07, status.md for the commands)

- krom RDPTest/CPU, RDPTest/RSP, RSPTest/XBUS: **3 / 3**, every row as before.
- nemu64-test through the board: `rdp` **6 / 6**, every other group unchanged (983 / 1040).
- Unit tests **122 / 122** (CPython and PyPy), `tests/test_m4b.py` unchanged.
- Seeded faults: M4b's ten (25-34) re-done against the new code, **10 / 10 caught**.
- parallel-rdp detector (tier 5), against the era3-47 counts: `plain` seeds 1-3 **291 / 300**
  (was 300); `aa` seed 3 **84 / 100** (100); `extra` seed 5 **83 / 100** (99); `lags` seed 3
  **76 / 100** (77) and **95 / 100** with `--their-lags` (100). Every differing case was
  attributed by ablation (each othermode feature switched off in turn until the outputs
  agree; status.md lists them): the alpha fixups with alpha compare (alpha_cvg_select,
  cvg_x_alpha), the depth test's coverage-dependent corners (interpenetrating mode with
  partial coverage, primitives without Z coefficients compared per pixel), RH#001 at a
  line's last pixel with the LOD or the perspective divide, YUV texels under the bilinear
  filter, convert_one, the blend-enable/clamp interplay with anti-aliasing, and a few cases
  no single switch explains. These are black-box rules the probes have not yet found:
  fidelity to a detector, not hardware claims; none touches a test ROM judge.

### Left for M4c

- COPY-mode triangles; FILL-mode triangles' hazards (non-left-major deadlocks, the scissor
  patterns: n64brew calls them not understood); chroma key (key_en: the key's centre and
  scale reach the combiner, the keying stage after it is not built); the span buffers and
  atomic_prim; the RDP's time for its RDRAM writes (pixels still land at once, M4a's choice);
  the SYNC_FULL hang hazards.
- The corners the judges do not reach: the blender's divide table, the noise generator,
  the corruption window's alignment and its TBC rows, RH#003's first pixel of a line, the
  next pixel's tile in 1-cycle TEX1 with the LOD, the lane order of the 9th bits, the 8-bit
  image's odd-address channel (OBSERVED only), the 9th bits a 4-bit write leaves (the same).
- Judges: tex_sampling_rom (an open build and captures), libdragon's rdpq tests, nemu64-test's
  `rdp` group through era3-28's runner (and the randomized `filled_triangle` finding above),
  M3's VI for any picture that depends on the VI's filters.

## M4c as built (2026-12-08, work-queue w5-console-m1)

Written from n64brew and black-box probes of parallel-rdp-standalone `388d70f` (its built
binary run as a program through `scripts/parallel_rdp/prdp_run.cpp`; its source not read:
docs/provenance.md, "M4c"). Each rule is tagged in the code.

| Part | Rule | Evidence |
| --- | --- | --- |
| COPY-mode triangles (`core._copy_triangle`) | texels copied along each line; S and T start at the major edge stepped down the line (V + dV/de * n, no correction for the edge's fraction; three quarters of dV/de - dV/dy added on lines where the major edge leans away, as 1-cycle mode's `off` lines); dS/dx and dT/dx added once per 64-bit step, not per pixel (subtracted for right-major triangles, walked right to left); each pixel adds its lane, in walking order, to S; the texel, TLUT and alpha compare as COPY rectangles; 32-bit images not written | DOC (Pipeline, Copy: "texture coordinates are interpolated", "64-bits at a time"); OBSERVED (black box) for the rest |
| The FILL/COPY triangle span (`raster.copy_spans`) | per quarter line inside [YH, YL) and the scissor's rows, the walker's major and minor X compared at quarter-pixel resolution; quarter lines in order count; the span runs from the floor of the leftmost major X to the floor of the rightmost minor X over them, both inclusive; the scissor's columns applied in quarter pixels as for COPY/FILL rectangles (nothing when the clipped left passes the right, or the left reaches the scissor's right edge) | DOC: no coverage in these modes; OBSERVED (black box) for the rule; DOC calls FILL triangles' scissor patterns "not properly understood" |
| FILL-mode triangles not left-major | the RDP hangs (CMD_BUSY for ever, nothing more processed) | DOC: "a high likelihood of deadlocking"; "every time" HYPOTHESIS |
| Chroma key (`pipeline.chroma_key`) | with key_en, per channel clamp(width - abs(the combiner's signed 9-bit result), 0, 255) in 1/256 units (width 4.8); the smallest of the three replaces the combiner's alpha for the alpha fixups, alpha compare and blender | DOC for the formula; the rest HYPOTHESIS. No detector: parallel-rdp shows **no effect of key_en** in any probe (64 random rows x 6 variants: AA, alpha compare at threshold 0 and 0x80, cvg_x_alpha, alpha_cvg_select, image read with wrap; small and large widths), so it is not compared |
| The RDP's time (`interface.py`) | pixels still land in the register write's cycle (M4a); SYNC_FULL's effects (PIPE_BUSY falling, the DP interrupt) come when the work before it is done: the run's start (or the end of earlier work still running) plus timing.py's cycles; CMD_BUSY reads 1 until then; the Board brings the DPC to time as it does the VI, AI and SI | DOC (SYNC_FULL waits for all work); the cycles timing.py's table, HYPOTHESIS |

### Judges (2026-12-08; status.md for the commands and the commit)

- **parallel-rdp, detector** (`validation/detect_parallel_rdp_m4c.py`, seeded random cases):
  `copy` (COPY triangles, left- and right-major, random edges and S/T gradients) seeds 1-3:
  **297 / 300** identical; the three: four pixels (one step) whose S is one texel apart,
  each where S lands within a few units of a texel boundary (a rounding the probes have not
  pinned). `fill` (left-major FILL triangles, random scissors) seeds 1-3: **297 / 300**;
  the three: one pixel each at the scissor's left edge where the minor edge lies within
  rounding of a quarter pixel. Fidelity to a detector, never a hardware claim.
- **nemu64-test's `experimental_rdp` build** (the base list plus its 12 filled-triangle
  tests, `validation/run_nemu64.py --build experimental_rdp`): the base list unchanged
  (`rdp` 6 / 6 of the base tests); the filled-triangle tests **1 / 12** pass ("right
  major"); **in all ten named failures the pixel set is the ROM's own CPU model's**: the
  difference is the colour, the board writing the blend colour register's bytes as DOC
  says (R in bits 31:24, so RED.with_alpha(255) = 0xFFFF0000 writes 0xFFFF00E0) where the
  test's CPU model expects the ARGB8888 value with the coverage as its alpha (0xE0FF0000);
  parallel-rdp writes what the board writes. The ROM reports only the first failing value
  of each test, so its scissor sweeps are judged here only by their first scissor (the
  sweeps pass as M4b's unit tests restate them). The randomized test differs in its pixel
  set, as M4b's finding. The author marks these tests "not stable on hardware yet": read
  as a finding about the test's colour model, not a board change.
- krom's RDPTest/CPU, RDPTest/RSP, RSPTest/XBUS: **3 / 3**, every row as before; XBUS now
  ends with DPC_STATUS 0xE9 (the program stops while the RDP's last work is still running
  in board time).

## The depth test and coverage against ares (2026-12-10, M6's sixth sitting)

Found from Super Mario 64 (USA)'s title screen: the dark speckles inside Mario's head
(status.md, "M6, sixth sitting") were edge pixels between two of the head's triangles left
showing the background. Recorded per pixel on the board (a scratch hook on
`_write_pixel`), they were of three kinds: the second triangle failing the depth test
behind and overflowing (191 of 657), the interpenetrating mode's scaled coverage reaching 0
in front (67), and pixels blended toward the background (the rest). Behind all three, the
background's own pixels kept the stale coverage of the buffer's last frame: fully covered
and not blended, they wrote (8 + memory coverage) & 7, the memory's value back.

`validation/rdp_probe.py` (new) probes the depth test and the coverage write through ares,
the only RDP detector run here now (parallel-rdp itself is not in the GPL tool
repositories; ares draws with paraLLEl-RDP, so this is the same lineage of detector, a
newer build). A probe ROM of our own MIPS words (as vi_probe.py) points the VI at a 32-bit
image with every filter off and the DPC at a list: 266 cells of 16 x 16, each over random
memory colours and coverages (half the cells all 7) and a depth image the RDP writes first
(four quadrants a cell, random z near the case's and random dz codes), then one random
1-cycle triangle with SM64's AA opaque blender, random z mode, coverage destination, Z
update and depth source; drawn twice, the left copy read out as coverage (a rectangle with
B = memory coverage writes 31 x (coverage + 1)) and the right kept as colour. OBSERVED
(tier 5): a detector, never a console fact.

| Rule (pipeline.py) | Before | After | Evidence |
| --- | --- | --- | --- |
| cvg_dest clamp, a pixel not blended: writes its own coverage - 1 (the memory's not added) | (coverage + memory coverage) & 7 | (coverage - 1) & 7 | OBSERVED (ares, probes above): identical where memory coverage is 7, so the earlier probes (parallel-rdp, memory at 7) could not tell them apart |
| The blender's edge test with the depth compare on: coverage + memory coverage < 8 **and near** the memory's depth (the depth test's tolerance) | coverage + memory coverage < 8 | and near | OBSERVED (ares): a partly covered pixel far in front is written as it is (the VI's filter, not the blender, softens a surface over another) |

| Probe set | Cases identical before | After |
| --- | --- | --- |
| `--family zcvg` seeds 1, 2 (532 cases) | 425 | **481** |
| `--family mixed` seeds 3, 4 (force_blend, color_on_cvg and AA off mixed in; held out while choosing) | 466 | **498** |

Ablation over the seeds 1-2 (each candidate alone, then together): the edge test alone +33
cases, the clamp rule alone +16; a tolerance of 8 x max(dz, 1 << code) without the floor of
16, and every variant of the interpenetrating mode below, each lose cases.

Left, classified, not changed (each a corner where ares and these rules part, none a
hardware claim):

- **Interpenetrating, in front, near and overflowing**: where this rule's scaled coverage
  floors to 0 and fails, ares writes the pixel; where it does not fail, ares's coverage
  reads one more than this floor. Yet a ceiling, a floor plus one, and no failure each
  match fewer cases (462 of 532 against 481): ares also rejects some such pixels this rule
  passes (for example far-tolerance cases with a large memory dz code). Not settled.
- **Decal with overflow**: ares rejects some decal pixels near and overflowing (front and
  behind), passes others.
- A few blended values differ by the weights (the dz-code shift of the memory-coverage
  blend).

## Noise (2026-12-10, M6's seventh sitting)

Found from Star Fox 64 (USA)'s intro: the sun's lens flare lost its large halo ring and
ghosts on the board, and its picture sat about 10 levels darker than ares's. The cause, by
elimination:

1. `validation/rdp_replay.py` (new) recorded the game's own RDP frames on the board (from a
   save state at field 880) and replayed one, its RDRAM and its 1,617 command words, through
   ares and through the board's RDP. **ares drew the rings from the board's list** (mean
   114.4 against the board's 102.2), so the game had sent them: the RDP draws them
   differently. (A first replay showed neither drawing them; it had pointed the VI at the
   previous frame's buffer. The VI now shows the frame's own colour image.)
2. Bisecting the list with `--upto`: the difference grows only where the flare is drawn:
   textured triangles (IA 16-bit ring and glow textures, combiner TEX0 * PRIM, force_blend,
   IN * IN alpha + MEM * (1 - alpha), a 16-bit image) with primitive alphas 0x06-0x16, under
   other modes 0x082CA0...: **RGB and alpha dither both "noise"** (sel 2), which the board
   left out. With an alpha of 6-12 the blender's five-bit weight is 0 or 1; with the alpha
   noise dither it reaches 1-2 in most pixels, and the rings show.
3. With noise of any kind (a scratch run with random values) the board's replay matched
   ares's block for block; RGB noise alone gave 109.8, alpha noise alone 107.7, both 114.9.

The model (rdp/pixel.py, decisions.md "M6's seventh sitting"): the noise source as three
LFSRs (DOC: n64brew's NOISE input and Thar0/RDP-Noise's README, console captures), stepped
with the RDP's cycles, a pixel's noise that of the cycle it enters at; NOISE = abc100000;
the alpha noise dither adds abc, the RGB noise dither compares red, green and blue with abc,
bca and cab (HYPOTHESIS for which bits and the phase). No detector shares our bits, so this
is judged by statistics and pictures, never dot for dot.

| Judge | Before | After |
| --- | --- | --- |
| Star Fox 64's frame drawn in field 883 (`rdp_replay.py record` from a state at field 880, `replay ... 0`, `report`), board against ares | mean 92.8 against 103.5; 147,628 of 151,680 dots more than 4 apart; the rings and ghosts missing | mean 104.0 against 103.5; the 40 x 24 blocks within 1.5 levels; 3,003 dots equal, 95,584 within 4, 53,093 further (the noise itself: no two generators agree dot for dot) |
| The game run on from the state, fields 900-1080 matched to ares's frames (`detectors.match_picture`) | field 900 / frame 1050: 147,557 dots more than 4 apart, mean difference 14.0, the picture's mean 92.8 against ares's 103 | field 900 / frame 960: 62,269, mean difference 4.0, the picture's mean 104.0; the halo and ghosts drawn as ares draws them (seen by eye, fields 900-1080); the board now runs 60 fields behind ares, steadily |

The scratch numbers of the first replays (114.9 against 114.4, the scratch tool showing the
frame through the VI registers of an earlier field) agree in kind.

## The alpha compare's random threshold and the depth corners (2026-12-18)

**dither_alpha_en.** `rdp_probe.py --family alphacmp` (new): one flat white 16 x 16
rectangle a cell over a black 32-bit image, the combiner's alpha the primitive's (A, 0-255
across the 266 cells), alpha compare on, a random blend alpha (B), a quarter of the cells
in 2-cycle mode and a quarter with an alpha dither; the left half with dither_alpha_en, the
right without. ares (OBSERVED): without it every cell passes whole or not at all as A >= B
(265 / 266 and 266 / 266 cells as the board; the one other a noise-dithered cell, 142
against 128 dots); with it **a cell passes on about A + 1 of its 256 dots**, whatever B,
the cycle mode or the alpha dither: a uniform 8-bit random threshold. The board ignored the
bit (the blend alpha always); it now draws the threshold from the noise registers
(`pixel.noise_threshold`, bits HYPOTHESIS): the cells' spread about A + 1, rms, against
ares's:

| Seed | ares | board, one register's eight bits (tried first) | board, abc abc ab (kept) |
| --- | --- | --- | --- |
| 1 | 7.08 | 11.46 | 7.03 |
| 2 | 6.95 | | 6.67 |

Cells with the same count dot for dot are not expected (11 and 14 of 266). Cell 0, drawn at
the RDP's first cycles, passes 34 of 256 at alpha 0 (ares 1): the registers' all-ones
start (the phase's HYPOTHESIS, noise above). COPY mode's 8-bit compare keeps the blend alpha.

**The depth corners, per pixel (no change).** `--family zcorner` (new) is `zcvg` with the
z mode drawn from interpenetrating and decal only; seeds 11 and 12 give 232 and 225 of 266
cases identical. A scratch hook on `_write_pixel` and `_depth_test` (not kept) logged every
pixel's inputs on the board, and each was read against ares's colour and coverage
(12,762 pixels the triangles reached):

| Class (the board's reading) | Pixels | Board and ares part |
| --- | --- | --- |
| interpenetrating, in front, near, overflowing | 1,423 | 258: 159 written by ares and failed here, 3 the other way, 96 coverage values apart where both write |
| decal, near, overflowing (in front and behind) | 4,388 | 46, each rejected by ares and written here |
| decal, near, not overflowing | 629 | 12 (8 rejected by ares, 1 the other way, 3 coverage values) |
| interpenetrating, near, not overflowing | 661 | 12 (5 behind rejected by ares; in front 6 written by ares, 1 coverage value) |
| interpenetrating, behind, near, overflowing; every far class | 5,661 | 0 |

For the interpenetrating corner, rules "write when cvg x (zmem - z) x K >= D" were fitted
over D in {max(16, 2 << code, dz), max(2 << code, dz), max(1 << code, dz), 2 << code, dz,
max(16, dz), (2 << code) + dz} and K from 1/64 to 16: the board's rule (D the first, K 1/8)
matches 1,261 of 1,423; the best, max(2 << code, dz) without the floor of 16 at K 1/8,
1,312. No rule of this family reaches all; ares writes some pixels at a scaled coverage of
0.06 and rejects others at 1.2, so its decision is not a function of this ratio alone
(ares's compressed depth, the stored dz's rounding, are candidates). The sixth sitting's
ablation (dropping the floor loses cases over the whole zcvg set) still stands, so the
rule stays and the corners stay classified. A console probe of interpenetrating and decal
pixels at known depth differences is what would settle it.

## The colour image write (2026-12-23)

What 1- and 2-cycle mode stores for a pixel, by the image's size and format (`addr` is Set
Color Image's address, `width` its width; "coverage" is the 3-bit value the coverage mode
chose):

| Image | Address | Data | 9th bits |
| --- | --- | --- | --- |
| 4-bit, any format | addr + y * width + x | a zero byte (DOC) | left as they were |
| 8-bit, any format | addr + y * width + x | the pixel's red at an even address, its green at an odd one | an odd address: the byte's bit 0 in both of its halfword; an even one: left as they were |
| 16-bit RGBA | addr + 2 * (y * width + x) | 5:5:5 and the coverage's top bit | the coverage's low two bits |
| 16-bit, any other format | the same | red (8 bits), then the coverage in bits 7-5 | 0 |
| 32-bit, any format | addr + 4 * (y * width + x) | 8:8:8 and the coverage in alpha's top three bits (TEST ROM) | each halfword's bit 0 in both of its own: green's bit 0, then 0 |

A 16-bit image starts at its address with bit 0 dropped, a 32-bit one with bits 1-0 dropped
(OBSERVED). DOC asks for 64-byte alignment and says nothing of what happens otherwise. The
depth image's address drops bit 0 in the same way (OBSERVED: `--family depth`, starts 0-3, 551 of
560 cases byte for byte; the other nine, start 0 among them, are the decal mode's compare, a
corner open since the rewrite). FILL and COPY keep their own rules: not probed.

The memory colour of a 16-bit image that is not RGBA is its high byte as a grey, its
coverage bits 7-5. The RGB dither rounds up to a multiple of 8 in every row but 16-bit
RGBA's, where it cuts to 5 bits (DOC).

**Evidence.** DOC (n64brew, Set Color Image) names three valid targets (RGBA32, RGBA16, I8),
says that 4-bit modes only write zeros, that all 8-bit modes behave identically, and that the
16- and 32-bit RGBA modes differ from the other modes, without saying how. The rest is
OBSERVED: `validation/rdp_image_probe.py` against ares v148, seeds 1-4, 1,120 random 1-cycle
cases over every format and size: the bytes and the 9th bits agree in all 1,120. (In the first
run four cases missed, all with cvg_x_alpha on: the coverage product, next section.) With every image moved by 1,
2 and 3 bytes (`--start`, seed 1) all 280 cases agree each time, bytes and 9th bits, so the
byte's address, not x, picks the 8-bit channel. The probe draws 1-cycle mode only: that 2-cycle
mode writes as 1-cycle mode does is HYPOTHESIS.

**What was wrong.** From the rewrite of 2026-12-07 to this day the code wrote depth but no
colour to 8- and 4-bit images, and treated every 16-bit image as RGBA, while this document
and decisions.md said otherwise.

## Coverage times alpha (2026-12-23)

With cvg_x_alpha the pixel's coverage (0-8 samples) is multiplied by its alpha (DOC, Set Other
Modes, without the arithmetic). The rule, OBSERVED against ares v148:

    p = coverage * (256 if alpha == 255 else alpha) + 4      (FITTED to the sweep below)
    coverage = p >> 8;  with alpha_cvg_select, the blender's alpha = min(255, p >> 3)

`validation/rdp_image_probe.py --family cvg` draws every coverage 1-8 with every alpha 0-255,
a pixel each, and reads back the coverage left and the top five bits of the blender's alpha:
2,048 of 2,048 pairs agree. **Its source is that fit**: with coverage * alpha + K, the pairs with
an alpha of 0-254 leave one K, 4 (the probe prints the bounds), and an alpha of 255 leaves the
coverage whole, which only 256 in its place gives. The rule before, coverage * (alpha + 1) + 3, was FITTED on fewer
points and missed 81 of them, at coverages 3 and 5-8, each time one step too high (at coverage 8:
every alpha of 31, 39, 47 ... 247, and 254). Of the products tried, coverage times (alpha, or
alpha + 1, or alpha + (alpha >> 7), or alpha with 255 as 256) plus 0-15, only this one agrees
everywhere. The nearest, alpha + (alpha >> 7), also fits seeds 1-4 and misses 16 coverages of
the sweep (169 at coverage 3 is one). What the sweep does not show: the low three bits of the blender's alpha.
What would settle it for the hardware: the same sweep on a console.
