# SPDX-License-Identifier: MIT
"""The RDP's timing, as one table (M4a). Everything here is a count of RCP cycles
(62.5 MHz on the NTSC row) that feeds the DPC counters; none of it delays a pixel in M4a.

M4a's model of time (decisions.md, "Chip-level choices made in M4a"): the RDP performs a
transfer's commands in the RCP cycle of the register write that starts or extends the
transfer (DPC_END, or DPC_STATUS clearing FREEZE). Their RDRAM writes land at once; the
table's cycles are added to DPC_BUFBUSY (the command FIFO's busy counter), DPC_PIPEBUSY
and DPC_TMEM. Decision 4's pipeline model, where these cycles become pixel lags, is M4b's;
the costs themselves are measured nowhere we hold, so each row is HYPOTHESIS until M6
(nemu64-test ``rdp``/``timing``, a console) except where a row says DOC.

M4c: the same cycles now also place SYNC_FULL in board time (interface.py: the DP interrupt
and PIPE_BUSY's fall come when the work before it is done; CMD_BUSY reads 1 until then).

Sources: n64brew "Reality Display Processor/Commands" and "/Pipeline" (pinned revisions,
CC BY-SA 4.0, facts only, tier 3).
"""

from __future__ import annotations

#: cycles a command costs before its primitive's own work (rows below)
COMMAND = 1  # DOC: no-ops and attribute setters "execute in just 1 pipeline cycle"
SYNC_LOAD = 25  # DOC: "exactly 25 GCLK cycles" (method not given)
SYNC_PIPE = 50  # DOC: "exactly 50 GCLK cycles"
SYNC_TILE = 33  # DOC: "exactly 33 GCLK cycles"
SYNC_FULL = 1  # HYPOTHESIS: it waits for outstanding work, of which M4a has none left

#: FILL: one 64-bit word of the colour image a cycle (DOC: "Pixels are written out 64-bits
#: ... at a time"); one cycle a line for each line above the scissor (DOC: Set Scissor)
FILL_WORD = 1
LINE_ABOVE_SCISSOR = 1
#: COPY: one 64-bit step of texels a cycle (DOC: "Texels are sampled 64-bits at a time")
COPY_STEP = 1
#: loads: one 64-bit TMEM word a cycle (HYPOTHESIS), one TLUT entry a cycle (HYPOTHESIS)
LOAD_WORD = 1
TLUT_ENTRY = 1

# -- 1- and 2-cycle mode (M4b) --------------------------------------------------------------
#
# Decision 4: pixel by pixel, with the documented hazards modelled from their one-pixel lags
# and the unsynced-attribute corruption from the n64brew table. Time here is a count of RCP
# cycles kept by the core (``RDPCore.now``): each command adds its cost, each pixel of a
# span its cycles, each line a dead cycle; it places pixels relative to the commands that
# follow them, nothing more (no RDRAM write waits for it: decisions.md, M4a's "no time").

#: cycles a pixel takes (DOC: Pipeline: "1 cycle ... per pixel", "2 cycles ... per pixel")
PIXEL_CYCLES = {0: 1, 1: 2}
#: the dead cycle at the end of every line of a primitive (DOC: Pipeline, Synchronization:
#: "1 dead cycle at the end of every line ... This dead cycle counts as a pixel");
#: in 2-cycle mode a dead pixel's two cycles (HYPOTHESIS)
DEAD_PIXELS_PER_LINE = 1

#: The one-pixel lags (DOC unless marked): an input's value is taken from the pixel this
#: many places later in the span's processing order (-1 the previous pixel, +1 the next).
#: Before the first pixel of a span the stage's register keeps the last value it held
#: (HYPOTHESIS: "garbage on the first pixel of the scanline", RH#003); past the last pixel
#: the next pixel is the one after it on the same line, its S/T from the next line's start
#: when that line is long (OBSERVED: parallel-rdp shaders/shading.h, "peek into the next
#: pixel"; DOC: "garbage data on the last visible pixel on each scanline", RH#001).
LAG = {
    "combined_cycle0": -1,  # RH#003: COMBINED in the first (or only) cycle: previous pixel
    "tex1_one_cycle": +1,  # RH#001: TEX1 in 1-cycle mode: TEX0 of the next pixel
    "tex1_cycle1": +1,  # RH#002: TEX1 in the second cycle: the next pixel's first texture
    "memory_cycle0": -1,  # Commands: first cycle of 2-cycle mode: memory colour and coverage
    "shade_alpha_cycle1": +1,  # Commands: second cycle of 2-cycle mode: shade alpha
    "alpha_compare_two_cycle": +1,  # Commands: 2-cycle alpha compare: next pixel's cycle 0
}
#: RH#002: TEX0 in the second cycle is the current pixel's *second* texture (DOC)
TEX0_CYCLE1_IS_SECOND_TEXTURE = True

#: The unsynced-attribute corruption table (DOC: Pipeline, "Effect of unsynced attribute
#: changes"): cycles of the pipeline still using an attribute when a command changing it
#: arrives without a sync, in 1-cycle and 2-cycle mode. "TBC" rows take a neighbouring
#: row's value (HYPOTHESIS, named in each comment); rows of 0 are not corrupted.
#: Keys: an othermode field name (by its bits), or a command's group.
CORRUPTION = {
    "depth_image": (0, 0),  # TBC both: HYPOTHESIS 0, as z_update_en
    "color_image": (0, 0),
    "image_read_en": (0, 0),
    "z_compare_en": (0, 0),
    "z_update_en": (0, 0),
    "convert_one": (0, 18),  # N/A in 1-cycle; TBC in 2-cycle: HYPOTHESIS 18, as mid_texel
    "persp_tex_en": (7, 4),
    "tile": (13, 10),  # any tile setting but its size
    "tex_lod_en": (13, 12),
    "detail_tex_en": (13, 12),  # TBC both: HYPOTHESIS, as tex_lod_en
    "sharpen_tex_en": (13, 12),  # TBC both: HYPOTHESIS, as tex_lod_en
    "sample_type": (17, 14),
    "tlut_en": (18, 16),
    "tlut_type": (20, 18),
    "mid_texel": (21, 18),
    "bi_lerp_0": (21, 18),  # 2-cycle TBC: HYPOTHESIS 18, as mid_texel
    "bi_lerp_1": (21, 18),  # 2-cycle TBC: HYPOTHESIS 18, as mid_texel
    "combiner": (24, 22),  # Set Combine, and its inputs but the primitive colour
    "convert": (24, 22),
    "key": (24, 22),  # chroma key parameters; 2-cycle TBC: HYPOTHESIS 22, as the combiner
    "alpha_cvg_select": (25, 24),
    "cvg_x_alpha": (25, 24),
    "key_en": (25, 24),
    "z_source_sel": (25, 24),
    "alpha_dither_sel": (25, 24),
    "blender": (26, 24),  # blender modes, and its inputs (fog, blend colour)
    "dither_alpha_en": (26, 26),
    "z_mode": (27, 26),
    "force_blend": (27, 26),
    "antialias_en": (27, 26),
    "cvg_dest": (28, 28),
    "color_on_cvg": (28, 28),
    "rgb_dither_sel": (29, 28),
    "alpha_compare_en": (29, 28),
}
#: the othermode fields by bit mask (DOC: Set Other Modes); fields not named here
#: (cycle_type, atomic_prim, the unused bits) are not in the table: HYPOTHESIS 0
OTHERMODE_FIELDS = {
    "persp_tex_en": 1 << 51, "detail_tex_en": 1 << 50, "sharpen_tex_en": 1 << 49,
    "tex_lod_en": 1 << 48, "tlut_en": 1 << 47, "tlut_type": 1 << 46, "sample_type": 1 << 45,
    "mid_texel": 1 << 44, "bi_lerp_0": 1 << 43, "bi_lerp_1": 1 << 42, "convert_one": 1 << 41,
    "key_en": 1 << 40, "rgb_dither_sel": 3 << 38, "alpha_dither_sel": 3 << 36,
    "blender": 0xFFFF << 16, "force_blend": 1 << 14, "alpha_cvg_select": 1 << 13,
    "cvg_x_alpha": 1 << 12, "z_mode": 3 << 10, "cvg_dest": 3 << 8, "color_on_cvg": 1 << 7,
    "image_read_en": 1 << 6, "z_update_en": 1 << 5, "z_compare_en": 1 << 4,
    "antialias_en": 1 << 3, "z_source_sel": 1 << 2, "dither_alpha_en": 1 << 1,
    "alpha_compare_en": 1 << 0,
}  # fmt: skip
#: no pixel is still exposed this many cycles after it entered the pipeline
CORRUPTION_HORIZON = 1 + max(max(v) for v in CORRUPTION.values())

#: the sync stalls as data, by opcode
SYNC_STALL = {0x26: SYNC_LOAD, 0x27: SYNC_PIPE, 0x28: SYNC_TILE, 0x29: SYNC_FULL}


def rcp_cycles(half_pclocks: int) -> int:
    """Board time (the VR4300's half-PClocks, 187.5 MHz) in RCP cycles (62.5 MHz): 3 to 1
    (DOC: the clocks; the same ratio as the RSP's step in sp.py)."""
    return half_pclocks // 3


__all__ = ["SYNC_STALL", "rcp_cycles"]
