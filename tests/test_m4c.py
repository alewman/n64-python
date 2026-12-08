# SPDX-License-Identifier: MIT
"""M4c unit tests: COPY-mode triangles, the FILL/COPY triangle span, the non-left-major FILL
triangle's deadlock, chroma key, and the RDP's time as the DPC registers show it.

Evidence per test (docstrings): DOC is n64brew "Reality Display Processor/Commands",
"/Pipeline", "/Interface" (pinned revisions); OBSERVED (black box) is parallel-rdp-standalone
388d70f run as a program, its source unread (docs/rdp.md "M4c as built"): fidelity to a
tier-5 detector, not a console; HYPOTHESIS the model's chosen reading (decisions.md,
"Chip-level choices made in M4c"): such tests pin the model, they are not evidence.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from test_m4a import (  # noqa: E402
    FB, LIST, STATUS, TEX, Rig, cmd, color_image, load_tile, other_modes, set_scissor,
    texture_image,
)  # fmt: skip
from test_m4b import (  # noqa: E402
    ALPHA_COMPARE, NO_DITHER, PRIM, SYNC_FULL, SYNC_LOAD, SYNC_PIPE, Scene, blender,
    one_cycle_combine, set_tile, tile_size, triangle,
)  # fmt: skip

from n64_python.mi import DP as MI_DP  # noqa: E402
from n64_python.rdp import raster, timing  # noqa: E402
from n64_python.rdp.interface import CBUF_READY, CMD_BUSY, PIPE_BUSY  # noqa: E402
from n64_python.rdp.pipeline import Decoded, PipeState, chroma_key  # noqa: E402

W = 32
EMPTY = 0xEEEE


def copy_scene(tri: list[int], width: int = W, height: int = 12) -> Rig:
    """A 32x32 16-bit texture whose texel (s, t) holds t << 8 | s, in TMEM at 0 by LOAD_TILE,
    tile 0 over it; a 16-bit colour image of 0xEEEE; COPY mode; then ``tri``."""
    r = Rig()
    tex = b"".join(((t << 8) | s).to_bytes(2, "big") for t in range(32) for s in range(32))
    r.rdram.load(TEX, tex)
    r.rdram.load(FB, b"\xEE\xEE" * (width * height))
    r.run([set_scissor(0, 0, (width - 4) << 2, height << 2), texture_image(2, 32, TEX),
           set_tile(7, 0, 2, 8, 0), SYNC_LOAD, load_tile(7, 0, 0, 31, 31), SYNC_LOAD,
           set_tile(0, 0, 2, 8, 0), tile_size(0, 0, 0, 31, 31), color_image(2, width, FB),
           other_modes(2), SYNC_PIPE, *tri, SYNC_FULL])  # fmt: skip
    return r


def row(r: Rig, y: int, width: int = W) -> list[int]:
    return [r.u16(FB + 2 * (y * width + x)) for x in range(width)]


def test_copy_triangle_steps_s_once_per_64_bit_step():
    """OBSERVED (black box): a COPY-mode triangle writes texels along the walker's lines; S
    advances by dS/dx once per 64-bit step (four 16-bit pixels), each pixel adding its lane,
    as a texture rectangle's dsdx is per step (DOC: Texture Rectangle; Pipeline, Copy: "Texels
    are sampled 64-bits at a time"); T by dT/de a line. Right edge at exactly 22.0: pixel 22
    drawn (inclusive)."""
    r = copy_scene(triangle(4, 4, 1, 22, 22, 4, tex=((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 1, 0))))
    got = row(r, 2)
    expect = [EMPTY] * 4 + [0x0100 + (i // 4) + (i % 4) for i in range(19)] + [EMPTY] * 9
    assert got == expect
    r = copy_scene(triangle(4, 4, 1, 22, 22, 5, tex=((0, 0, 0), (4, 0, 0), (0, 1, 0), (0, 1, 0))))
    assert row(r, 1)[4:8] == [EMPTY, 0x0000, 0x0001, 0x0002]  # steps from the line's first pixel


def test_copy_triangle_right_major_steps_backwards():
    """OBSERVED (black box): a right-major COPY triangle is walked right to left: the lanes
    count in walking order and S moves by -dS/dx a step."""
    r = copy_scene(triangle(4, 4, 1, 4, 4, 20, left_major=False,
                            tex=((0, 0, 0), (4, 0, 0), (0, 1, 0), (0, 1, 0))))  # fmt: skip
    got = row(r, 2)
    assert got[17:21] == [0x0103, 0x0102, 0x0101, 0x0100]  # x = 20 is lane 0
    assert got[21] == EMPTY
    # the next step back: S = -4 + lane, read from TMEM's previous line (row 0's), an odd
    # line, so with its words swapped (OBSERVED (black box), and the M4a texel rule)
    assert got[13:17] == [0x001D, 0x001C, 0x001F, 0x001E]


def test_copy_and_fill_span_by_quarter_lines():
    """OBSERVED (black box): a FILL/COPY triangle line spans from the floor of the leftmost
    major X to the floor of the rightmost minor X over the quarter lines whose edges are in
    order at quarter-pixel resolution; crossed quarter lines count for nothing."""
    st = raster.decode_edges(triangle(3, 3, 1, 10.6, 10.6, 4.3))
    (a, b) = raster.copy_spans(st, (0, 0, 64 << 2, 64 << 2, 0, 0))[:2]
    assert (a.first, a.last, b.first, b.last) == (4, 10, 4, 10)
    # crossed at quarter resolution (major 8.80, minor 8.48): no pixel
    crossed = raster.decode_edges(triangle(2, 2, 1, 8.48, 8.48, 8.80))
    assert raster.copy_spans(crossed, (0, 0, 64 << 2, 64 << 2, 0, 0)) == []
    # in order at quarter resolution although major > minor (8.70 vs 8.54): one pixel
    near = raster.decode_edges(triangle(2, 2, 1, 8.54, 8.54, 8.70))
    (line,) = raster.copy_spans(near, (0, 0, 64 << 2, 64 << 2, 0, 0))
    assert (line.first, line.last) == (8, 8)
    # quarter lines 0-1 crossed (major 5.9, 6.15 against minor 5.0), 2-3 in order (major 6.4,
    # 6.65 against 10.0): the line starts at pixel 6, not 5
    mixed = raster.decode_edges(triangle(2, 0.5, 0, 10.0, 5.0, 5.9, dh=1.0))
    first = raster.copy_spans(mixed, (0, 0, 64 << 2, 64 << 2, 0, 0))[0]
    assert (first.first, first.last) == (6, 10)


def test_fill_triangle_uses_the_copy_span():
    """OBSERVED (black box): FILL-mode triangles fill the same span (both ends inclusive);
    the fill colour's halves alternate by pixel as FILL rectangles' (DOC)."""
    sc = Scene(16, 4, 2, fill=0xEEEE)
    sc.run([other_modes(3), cmd(0x37, 0x12345678), *triangle(3, 3, 1, 10.0, 10.0, 4.5)])
    assert [sc.pixel(x, 1) for x in range(3, 12)] == [
        0xEEEE, 0x1234, 0x5678, 0x1234, 0x5678, 0x1234, 0x5678, 0x1234, 0xEEEE]


def test_fill_triangle_not_left_major_hangs():
    """DOC (Fill Triangle): "rendering a triangle primitive with the left-major flag unset
    has a high likelihood of deadlocking the RDP": modelled as a hang (HYPOTHESIS: every
    time); nothing after it is processed and CMD_BUSY stays set."""
    sc = Scene(16, 4, 2, fill=0)
    sc.run([other_modes(3), cmd(0x37, 0xFFFFFFFF),
            *triangle(3, 3, 1, 4.0, 4.0, 10.0, left_major=False)])
    assert sc.r.core.hung and sc.pixel(6, 1) == 0
    assert sc.r.reg(STATUS) & CMD_BUSY


def _decoded(key_gb: int, key_r: int) -> Decoded:
    st = PipeState()
    st.key_gb, st.key_r = key_gb, key_r
    return Decoded(st)


def test_chroma_key_alpha_is_the_window_test():
    """DOC (Set Key GB): key_alpha = clamp(Width - |Combined|, 0, 1); read per channel in
    1/256 units, the smallest of the three (HYPOTHESIS: the combination and units)."""
    # widths: R 0x040, G 0x100, B 0x200 (4.8); centres and scales unused here
    dec = _decoded((0x100 << 44) | (0x200 << 32), 0x040 << 16)
    assert chroma_key(dec, [0, 0, 0]) == 0x40  # R's width is the smallest
    assert chroma_key(dec, [0x20, 0, 0]) == 0x20
    assert chroma_key(dec, [0x1F0, 0, 0]) == 0x30  # -16 in 9 bits: |C| = 16
    assert chroma_key(dec, [0x50, 0, 0]) == 0  # outside R's window
    wide = _decoded((0xFFF << 44) | (0xFFF << 32), 0xFFF << 16)
    assert chroma_key(wide, [0x10, 0x20, 0x30]) == 255  # clamped to 1.0


def test_chroma_key_replaces_the_alpha_the_compare_sees():
    """HYPOTHESIS: with key_en the key alpha replaces the combiner's alpha downstream; a
    pixel outside the window fails an alpha compare against blend alpha 1; inside it
    passes. The combiner computes (PRIM - CENTER) * SCALE (DOC: the expected setup)."""
    def draw(prim: int) -> int:
        sc = Scene(4, 1, 3, fill=0x11223344)
        key = one_cycle_combine((PRIM, 6, 6, 7), (7, 7, 7, PRIM))
        modes = (1 << 40) | NO_DITHER | ALPHA_COMPARE | blender(0, 0, 0, 1, 0)
        sc.run([key, cmd(0x39, 0x00000001), cmd(0x3A, prim),
                cmd(0x2B, (0x020 << 16) | (0x80 << 8) | 0xFF),  # R: width 0x20, centre 0x80, scale ~1
                cmd(0x2A, (0xFFF << 44) | (0xFFF << 32) | (0x00 << 24) | (0x01 << 16) | 0x01),
                other_modes(0, modes), cmd(0x36, (1 << 46) | (1 << 34))])  # fmt: skip
        return sc.pixel(0, 0)

    assert draw(0x88000000) != 0x11223344  # |0x88 - 0x80| = 8 < 0x20: keyed alpha 0x18
    assert draw(0xC0000000) == 0x11223344  # 0x40 outside the window: alpha 0, rejected


def test_sync_full_completes_after_the_rdps_work():
    """The RDP's time (M4c, HYPOTHESIS for the cycles: timing.py's table; DOC that SYNC_FULL
    raises the DP interrupt once the work before it is done): after a FILL of 8 x 8 16-bit
    pixels (16 words, a cycle each) the DP interrupt and PIPE_BUSY's fall come that many
    cycles later; CMD_BUSY reads 1 until then."""
    r = Rig()
    r.run([set_scissor(0, 0, 8 << 2, 8 << 2), other_modes(3), color_image(2, 8, FB),
           cmd(0x37, 0x00010001), cmd(0x36, (7 << 46) | (7 << 34)), SYNC_FULL])  # fmt: skip
    status = r.reg(STATUS)
    assert status & CMD_BUSY and status & PIPE_BUSY
    assert not r.board.mi.interrupt & MI_DP
    work = 5 * timing.COMMAND + 16 * timing.FILL_WORD + timing.SYNC_FULL
    assert r.dpc.busy_until - timing.rcp_cycles(r.m.cpu.time) == work
    r.wait(work - 1)
    assert not r.board.mi.interrupt & MI_DP
    r.wait(1)
    assert r.board.mi.interrupt & MI_DP
    assert r.reg(STATUS) == CBUF_READY
    assert r.u16(FB + 2 * 63) == 0x0001  # the pixels landed at once (M4a's choice, kept)


def test_a_second_transfer_queues_behind_the_busy_rdp():
    """HYPOTHESIS (M4c): a transfer started while the RDP is still busy starts its work when
    the earlier work ends, so its SYNC_FULL comes after both."""
    r = Rig()
    first = [set_scissor(0, 0, 8 << 2, 8 << 2), other_modes(3), color_image(2, 8, FB),
             cmd(0x37, 0), cmd(0x36, (7 << 46) | (7 << 34))]  # fmt: skip
    r.run(first)
    busy = r.dpc.busy_until
    r.run([SYNC_FULL], LIST + 0x200)
    assert r.dpc.syncs == [busy + timing.SYNC_FULL]
