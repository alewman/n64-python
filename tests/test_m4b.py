# SPDX-License-Identifier: MIT
"""M4b unit tests: 1- and 2-cycle mode: the edge walker, attribute interpolation, the
perspective divide, texture sampling and filtering, the combiner, the blender, alpha compare,
dither, coverage and Z, the one-pixel lags of the hazards, the unsynced-attribute
corruption.

Evidence per test (docstrings): DOC is n64brew "Reality Display Processor/Commands",
"/Pipeline", "/Hazards" (pinned revisions); TEST ROM is nemu64-test's ``rdp`` group
(thelemmy/nemu64-test 9a8b9f7, MIT, ``src/tests/rdp/filled_triangle.rs``, run on consoles
by its author: its CPU model of the edge walker is restated here, because era3-28's runner
has not landed); OBSERVED marks arithmetic taken from parallel-rdp (MIT, tier 5) that the
test pins; HYPOTHESIS the model's chosen reading (decisions.md, "Chip-level choices made in
M4b"): such tests pin the model, they are not evidence.

Clean-room rewrite (era3-55, 2026-12-07): the tests were kept unchanged as expectations.
Every value tagged OBSERVED below (a rounding, an expansion, the divide's precision, the
clamp coverage of a full pixel, the dither rule) has no test ROM or n64brew value behind it:
each was re-measured from parallel-rdp run as a black box and holds there, so these tests
are HYPOTHESIS-backed as far as hardware goes (fidelity to a tier-5 detector).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from test_m4a import FB, TEX, Rig, cmd, color_image, set_scissor, texture_image  # noqa: E402

from n64_python.rdp import pixel, raster, texture, timing  # noqa: E402
from n64_python.rdp.pixel import COMBINE_FIELDS  # noqa: E402

ZB = 0x180000
SYNC_PIPE, SYNC_FULL, SYNC_LOAD = cmd(0x27), cmd(0x29), cmd(0x26)

# -- command builders (bit layouts: DOC, Commands) ------------------------------------------

#: othermode bits (DOC: Set Other Modes)
TWO_CYCLE = 1 << 52
PERSP = 1 << 51
TLUT_EN = 1 << 47
SAMPLE_BILINEAR = 1 << 45
MID_TEXEL = 1 << 44
BI_LERP_0, BI_LERP_1 = 1 << 43, 1 << 42
NO_DITHER = (3 << 38) | (3 << 36)
FORCE_BLEND = 1 << 14
IMAGE_READ = 1 << 6
Z_UPDATE, Z_COMPARE = 1 << 5, 1 << 4
AA = 1 << 3
ALPHA_COMPARE = 1 << 0


def modes(value: int) -> int:
    return cmd(0x2F, value)


def blender(cycle: int, p: int, a: int, m: int, b: int) -> int:
    """DOC: bl_m1a (P) 31:30 / 29:28, bl_m1b (A) 27:26 / 25:24, bl_m2a (M) 23:22 / 21:20,
    bl_m2b (B) 19:18 / 17:16, first cycle / second cycle."""
    s = 30 - 2 * cycle
    return (p << s) | (a << (s - 4)) | (m << (s - 8)) | (b << (s - 12))


def combine(**fields) -> int:
    word = 0x3C << 56
    for name, value in fields.items():
        shift, width = COMBINE_FIELDS[name]
        word |= (value & ((1 << width) - 1)) << shift
    return word


def one_cycle_combine(rgb, alpha) -> int:
    """A 1-cycle combiner (the second cycle's fields, DOC) from (a, b, c, d) tuples."""
    return combine(rgb_a1=rgb[0], rgb_b1=rgb[1], rgb_c1=rgb[2], rgb_d1=rgb[3],
                   alpha_a1=alpha[0], alpha_b1=alpha[1], alpha_c1=alpha[2],
                   alpha_d1=alpha[3])  # fmt: skip


#: combiner selectors (DOC: Set Combine Mode)
COMBINED, TEX0, TEX1, PRIM, SHADE, ENV, ONE = 0, 1, 2, 3, 4, 5, 6
ZERO_RGB_A, ZERO_C, ZERO_D = 8, 16, 7
SHADE_ONLY = one_cycle_combine((ZERO_RGB_A, ZERO_RGB_A, ZERO_C, SHADE), (7, 7, 7, SHADE))
PRIM_ONLY = one_cycle_combine((ZERO_RGB_A, ZERO_RGB_A, ZERO_C, PRIM), (7, 7, 7, PRIM))
TEX0_ONLY = one_cycle_combine((ZERO_RGB_A, ZERO_RGB_A, ZERO_C, TEX0), (7, 7, 7, TEX0))


def fx(v: float, frac: int) -> int:
    return int(round(v * (1 << frac)))


def triangle(
    yl,
    ym,
    yh,
    xl,
    xm,
    xh,
    dl=0.0,
    dm=0.0,
    dh=0.0,
    left_major=True,
    *,
    shade=None,
    tex=None,
    z=None,
    tile=0,
    raw=False,
) -> list[int]:
    """A triangle command (DOC: word 0 bit 55 left-major, yl/ym/yh s11.2; XL/XH/XM s11.16
    and slopes s13.16). Y in pixels (floats) unless ``raw`` (then s11.2 integers and X as
    16.16 integers). ``shade``: ((r, g, b, a), d/dx, d/de, d/dy) floats; ``tex``: ((s, t,
    w), d/dx, d/de, d/dy) in texels, W a fraction whose upper half is the divide's s1.15
    (OBSERVED: perspective.h, "s16 divided by s1.15"); ``z``: (z, dz/dx, dz/de, dz/dy)."""
    op = 0x08 | (4 if shade else 0) | (2 if tex else 0) | (1 if z else 0)
    if not raw:
        yl, ym, yh = fx(yl, 2), fx(ym, 2), fx(yh, 2)
        xl, xm, xh = fx(xl, 16), fx(xm, 16), fx(xh, 16)
        dl, dm, dh = fx(dl, 16), fx(dm, 16), fx(dh, 16)
    w0 = (op << 56) | (int(left_major) << 55) | (tile << 48)
    w0 |= ((yl & 0x3FFF) << 32) | ((ym & 0x3FFF) << 16) | (yh & 0x3FFF)
    m = 0xFFFFFFFF
    words = [w0, ((xl & m) << 32) | (dl & m), ((xh & m) << 32) | (dh & m),
             ((xm & m) << 32) | (dm & m)]  # fmt: skip

    def block(values, dx, de, dy):
        def f(v, hi):
            return (v >> 16) & 0xFFFF if hi else v & 0xFFFF

        def pack(vals, hi):
            return (
                (f(vals[0], hi) << 48)
                | (f(vals[1], hi) << 32)
                | (f(vals[2], hi) << 16)
                | f(vals[3], hi)
            )

        return [pack(values, 1), pack(dx, 1), pack(values, 0), pack(dx, 0), pack(de, 1),
                pack(dy, 1), pack(de, 0), pack(dy, 0)]  # fmt: skip

    if shade:
        words += block(*([fx(c, 16) for c in v] for v in shade))
    if tex:
        conv = [lambda v: fx(v, 21), lambda v: fx(v, 21), lambda v: fx(v, 31) & 0xFFFFFFFF]

        def stw(v):
            return [conv[0](v[0]), conv[1](v[1]), conv[2](v[2]), 0]

        words += block(*(stw(v) for v in tex))
    if z:
        zz, dzx, dze, dzy = (fx(v, 16) for v in z)
        words += [((zz & m) << 32) | (dzx & m), ((dze & m) << 32) | (dzy & m)]
    return words


def tex_rect(x0, y0, x1, y1, tile, s, t, dsdx, dtdy, flip=False) -> list[int]:
    """A texture rectangle (DOC): u10.2 corners from pixels, s/t s10.5 from texels, steps
    s5.10 from texels a pixel."""
    w0 = cmd(0x25 if flip else 0x24, (fx(x1, 2) << 44) | (fx(y1, 2) << 32) | (tile << 24)
             | (fx(x0, 2) << 12) | fx(y0, 2))  # fmt: skip
    w1 = ((fx(s, 5) & 0xFFFF) << 48) | ((fx(t, 5) & 0xFFFF) << 32)
    w1 |= ((fx(dsdx, 10) & 0xFFFF) << 16) | (fx(dtdy, 10) & 0xFFFF)
    return [w0, w1]


def fill_rect(x0, y0, x1, y1) -> int:
    return cmd(0x36, (fx(x1, 2) << 44) | (fx(y1, 2) << 32) | (fx(x0, 2) << 12) | fx(y0, 2))


def set_tile(
    index,
    fmt,
    size,
    line,
    addr=0,
    *,
    palette=0,
    clamp_s=0,
    mirror_s=0,
    mask_s=0,
    shift_s=0,
    clamp_t=0,
    mirror_t=0,
    mask_t=0,
    shift_t=0,
) -> int:
    return cmd(0x35, (fmt << 53) | (size << 51) | (line << 41) | (addr << 32) | (index << 24)
               | (palette << 20) | (clamp_t << 19) | (mirror_t << 18) | (mask_t << 14)
               | (shift_t << 10) | (clamp_s << 9) | (mirror_s << 8) | (mask_s << 4)
               | shift_s)  # fmt: skip


def tile_size(index, s0, t0, s1, t1) -> int:
    return cmd(0x32, (fx(s0, 2) << 44) | (fx(t0, 2) << 32) | (index << 24) | (fx(s1, 2) << 12)
               | fx(t1, 2))  # fmt: skip


def load_tile(index, s1, t1) -> int:
    return cmd(0x34, (index << 24) | ((s1 << 2) << 12) | (t1 << 2))


class Scene:
    """A board with a colour image (and a depth image) ready for 1-/2-cycle drawing."""

    def __init__(self, width=16, height=16, size=3, fill=0) -> None:
        self.r = Rig()
        self.width, self.height, self.size = width, height, size
        bpp = 4 if size == 3 else 2
        self.r.rdram.load(FB, (fill.to_bytes(bpp, "big")) * (width * height))
        self.base = [set_scissor(0, 0, width << 2, height << 2),
                     color_image(size, width, FB), cmd(0x3E, ZB)]  # fmt: skip

    def run(self, words: list[int]) -> None:
        self.r.run(self.base + words + [SYNC_PIPE, SYNC_FULL])

    def pixel(self, x: int, y: int) -> int:
        if self.size == 3:
            return self.r.u32(FB + 4 * (y * self.width + x))
        return self.r.u16(FB + 2 * (y * self.width + x))

    def image(self) -> list[list[int]]:
        return [[self.pixel(x, y) for x in range(self.width)] for y in range(self.height)]

    def texture16(self, words16: list[int], width: int, height: int, tile=0, **tile_args):
        """Loads a 16-bit RGBA texture into TMEM at 0 by LOAD_TILE (M4a) and sets tile
        ``tile`` to it (DOC: Set Tile, Load Tile)."""
        self.r.rdram.load(TEX, b"".join(w.to_bytes(2, "big") for w in words16))
        line = (width * 16 + 63) // 64
        return [texture_image(2, width, TEX), set_tile(7, 0, 2, line),
                load_tile(7, width - 1, height - 1), SYNC_LOAD,
                set_tile(tile, 0, 2, line, **tile_args),
                tile_size(tile, 0, 0, width - 1, height - 1)]  # fmt: skip


# -- the edge walker: nemu64-test's filled_triangle (TEST ROM) -------------------------------


def nemu64_cpu_model(yl, ym, yh, xl, xm, xh, dl, dm, dh, right_major, scissor, size=8):
    """nemu64-test's ``render_on_cpu`` (filled_triangle.rs, MIT) restated: the pixels a
    1-cycle triangle touches at any of its subpixels (X in quarter pixels, the right edge
    two eighths in), Y stepped in quarter lines, the scissor's top and left edges to the
    whole pixel and its right and bottom edges to the subpixel. Raw values: y s11.2, x and
    slopes 16.16. Returns the set of (x, y) drawn (coverage mode Zap: alpha 0xE0)."""
    left_s, top_s, right_s, bottom_s = scissor
    out = set()
    major_x, major_inc = xh << 2, dh
    y = yh
    for y_target, minor_x, minor_inc in ((ym, xm << 2, dm), (yl, xl << 2, dl)):
        while y < y_target:
            if (y >> 2) >= ((top_s + 3) >> 2):
                if y >= bottom_s:
                    break
                left, right = (major_x, minor_x) if right_major else (minor_x, major_x)
                if right >= left:
                    for x in range(left >> 16, ((right - (2 << 2)) >> 16) + 1):
                        if (x >> 2) < ((left_s + 3) >> 2):
                            continue
                        if x >= right_s:
                            break
                        if 0 <= y >> 2 < size and 0 <= x >> 2 < size:
                            out.add((x >> 2, y >> 2))
            y += 1
            major_x += major_inc
            minor_x += minor_inc
    return out


def nemu64_render(yl, ym, yh, xl, xm, xh, dl, dm, dh, right_major, scissor):
    """nemu64-test's ``render_on_rdp``: an 8x8 RGBA32 image cleared black by FILL, then the
    triangle in 1-cycle mode, coverage Zap (cvg_dest 2), the blender's first cycle P = blend
    colour, A = combined alpha, M = memory, B = 0 (blending not enabled, so P is taken)."""
    sc = Scene(8, 8, 3)
    sc.base[0] = set_scissor(*scissor)
    om = (2 << 8) | blender(0, 2, 0, 1, 3)
    sc.run([modes(3 << 52), cmd(0x37, 0), fill_rect(0, 0, 7, 7), SYNC_PIPE, modes(om),
            cmd(0x39, 0xFF0000FF),
            *triangle(yl, ym, yh, xl, xm, xh, dl, dm, dh, right_major, raw=True)])  # fmt: skip
    return {(x, y) for y in range(8) for x in range(8) if sc.pixel(x, y) == 0xFF0000E0}, sc


NEMU64_TRIANGLES = {
    # name: (yl, ym, yh) pixels, (xl, xm, xh) pixels, (dl, dm, dh) per line, right_major
    "degenerate as rectangle": ((5, 3, 1), (3, 5, 1), (0, 0, 0), True),
    "right major with flat top": ((5, 1, 1), (5, 5, 1), (-1, 0, 0), True),
    "right major": ((5, 1, 1), (4, 4, 6), (0, -1, 0), True),
    "with negative Y": ((5, 3, -2), (3, 5, 1), (0, 0, 0), True),
    "negative X": ((7, 7, 2), (-1, -1, 4), (0, 1, 0), False),
}  # fmt: skip


def _raw(tri):
    (yl, ym, yh), (xl, xm, xh), (dl, dm, dh), rm = tri
    return (yl << 2, ym << 2, yh << 2, xl << 16, xm << 16, xh << 16, dl << 16, dm << 16,
            dh << 16, rm)  # fmt: skip


@pytest.mark.parametrize("name", sorted(NEMU64_TRIANGLES))
def test_nemu64_filled_triangle(name):
    """TEST ROM: nemu64-test filled_triangle's named triangles, scissor (0, 0, 8, 8)."""
    args = _raw(NEMU64_TRIANGLES[name])
    sc = (0, 0, 8 << 2, 8 << 2)
    drawn, _ = nemu64_render(*args, sc)
    assert drawn == nemu64_cpu_model(*args, sc)


@pytest.mark.parametrize("edge, values", [
    ("left", range(12)), ("top", range(12)), ("right", range(32)), ("bottom", range(32)),
])  # fmt: skip
def test_nemu64_filled_triangle_scissor(edge, values):
    """TEST ROM: nemu64-test's scissor tests (left and top 0-11 quarter pixels, right and
    bottom 0-31, the subpixel-precision variants) on its flat-top triangle (the top test's
    triangle starts at y 0)."""
    yh = 0 if edge == "top" else 1
    args = _raw(((5, yh, yh), (5, 5, 1), (-1, 0, 0), True))
    for v in values:
        sc = {"left": (v, 0, 32, 32), "top": (0, v, 32, 32), "right": (0, 0, v, 32),
              "bottom": (0, 0, 32, v)}[edge]  # fmt: skip
        drawn, _ = nemu64_render(*args, sc)
        assert drawn == nemu64_cpu_model(*args, sc), (edge, v)


# -- rectangles and the edge walker in 1- and 2-cycle mode --------------------------------


def test_rectangle_lower_right_exclusive_in_1_cycle():
    """DOC (Texture Rectangle): "in 1-Cycle and 2-Cycle modes the lower-right bounds are
    exclusive": a fill rectangle from (2, 3) to (6, 5) draws x 2-5, y 3-4."""
    sc = Scene(8, 8, 3)
    sc.run([modes(NO_DITHER), PRIM_ONLY, cmd(0x3A, 0x11223344), fill_rect(2, 3, 6, 5)])
    drawn = {(x, y) for y in range(8) for x in range(8) if sc.pixel(x, y)}
    assert drawn == {(x, y) for x in range(2, 6) for y in range(3, 5)}
    assert sc.pixel(2, 3) == 0x112233E0  # cvg_dest clamp without blending: 8 - 1 (OBSERVED)


def test_triangle_slope_and_major_side():
    """DOC: XH steps by DxHDy along the major edge, the major edge is on the left when the
    flag is set; a right triangle with a vertical left edge at x 1 and a hypotenuse of slope
    1 from (1, 1) covers, on line y, the pixels 1 to y - 1 (the first sample of each)."""
    sc = Scene(8, 8, 3)
    sc.run([modes(NO_DITHER | (2 << 8)), PRIM_ONLY, cmd(0x3A, 0xFFFFFFFF),
            *triangle(7, 1, 1, 1, 1, 1, dl=1, dm=0, dh=0, left_major=True)])  # fmt: skip
    for y in range(8):
        row = [x for x in range(8) if sc.pixel(x, y)]
        assert row == (list(range(1, y)) if 1 <= y < 7 else []), (y, row)


def test_triangle_sloped_major_edge():
    """DOC: XH is the major edge's X at floor(yh), stepped by DxHDy each line: a left-major
    triangle whose major edge runs from (4, 0) down-left with slope -1 and whose minor edge
    is vertical at x 6 covers, on line y, the pixels 4 - y to 5 (each pixel's first sample
    at its line's top: x + 0, y + 0)."""
    sc = Scene(8, 8, 3)
    sc.run([modes(NO_DITHER | (2 << 8)), PRIM_ONLY, cmd(0x3A, 0xFFFFFFFF),
            *triangle(4, 4, 0, 6, 6, 4, dl=0, dm=0, dh=-1, left_major=True)])  # fmt: skip
    for y in range(8):
        row = [x for x in range(8) if sc.pixel(x, y)]
        assert row == (list(range(4 - y, 6)) if y < 4 else []), (y, row)


# -- attribute interpolation ---------------------------------------------------------------


def test_shade_interpolates_across_the_span():
    """DOC: shade starts at (xh, floor(yh)) and steps by d/dx along a line: red 16 + 8x
    at pixel x (a rectangle-shaped triangle, left major, vertical edges at 0 and 8)."""
    sc = Scene(8, 4, 3)
    sc.run([modes(NO_DITHER | (2 << 8)), SHADE_ONLY,
            *triangle(4, 0, 0, 8, 8, 0, shade=((16, 0, 0, 255), (8, 0, 0, 0), (0, 0, 0, 0),
                                               (0, 0, 0, 0)))])  # fmt: skip
    assert [sc.pixel(x, 1) >> 24 for x in range(8)] == [16 + 8 * x for x in range(8)]


def test_perspective_divide():
    """DOC (Pipeline): "Divides the (s,t) attributes of each pixel by the pixel's w": with W
    one half, S and T come out doubled (to the table's precision, OBSERVED)."""
    s, t, overflow = raster.perspective_divide(0x100, 0x80, 0x4000)
    assert (abs(s - 0x200) <= 1, abs(t - 0x100) <= 1, overflow) == (True, True, False)
    s, t, _ = raster.perspective_divide(0x100, 0x80, 0x7FFF)
    assert abs(s - 0x100) <= 1 and abs(t - 0x80) <= 1
    assert raster.perspective_divide(5, 5, 0)[:2] == (0x7FFF, 0x7FFF)  # W <= 0 (OBSERVED)


def _gradient_scene(extra_modes=0, w=1.0):
    """A 16x1 RGBA16 texture whose red is 8x (5-bit x), drawn by a textured triangle over a
    16x2 image with S = x + 0.5 at each pixel, T 0, W ``w`` (S and T pre-multiplied by W)."""
    sc = Scene(16, 2, 3)
    tex = [((x * 2) << 11) | 1 for x in range(16)]
    words = sc.texture16(tex, 16, 1, clamp_s=1, clamp_t=1)
    words += [modes(NO_DITHER | (2 << 8) | BI_LERP_0 | extra_modes), TEX0_ONLY,
              *triangle(2, 0, 0, 16, 16, 0, tex=((0.5 * w, 0, w), (1.0 * w, 0, 0), (0, 0, 0),
                                                 (0, 0, 0)))]  # fmt: skip
    sc.run(words)
    return [sc.pixel(x, 0) >> 24 for x in range(16)]


def test_textured_triangle_point_sampled():
    """DOC: point sampling takes the texel holding (S, T); the 5-bit red 2x expands to 8 bits
    as v << 3 | v >> 2 (OBSERVED)."""
    reds = _gradient_scene()
    assert reds == [((2 * x) << 3) | ((2 * x) >> 2) for x in range(16)]


def test_textured_triangle_perspective_corrected():
    """DOC: with persp_tex_en, S and T are divided by W: attributes multiplied by W = 0.25
    sample (nearly) the texels the unscaled ones sample without the divide, and without
    the divide they sample a quarter as far."""
    base = _gradient_scene()
    persp = _gradient_scene(PERSP, w=0.25)
    assert sum(a != b for a, b in zip(base, persp)) <= 2, (base, persp)
    unscaled = _gradient_scene(0, w=0.25)  # the same attributes without the divide
    assert unscaled[:8] == [base[x // 4] for x in range(8)]


# -- texture sampling and filters ----------------------------------------------------------


def _tile(fmt=0, size=2, line=1, **kw):
    from n64_python.rdp.core import Tile

    t = Tile()
    t.fmt, t.size, t.line = fmt, size, line
    for k, v in kw.items():
        setattr(t, k, v)
    return texture.TileView(t)


def _sampler_2x2(texels):
    """TMEM holding a 2x2 RGBA16 texture: line 0 (t00, t10), line 1 (t01, t11), the odd line
    stored with its 32-bit words swapped (DOC: Load Block/Load Tile)."""
    tmem = bytearray(4096)
    t00, t10, t01, t11 = texels
    tmem[0:4] = t00.to_bytes(2, "big") + t10.to_bytes(2, "big")
    tmem[8 + 4 : 8 + 8] = t01.to_bytes(2, "big") + t11.to_bytes(2, "big")
    return texture.Sampler(tmem)


def _red(v5):
    return (v5 << 11) | 1


def test_three_point_filter():
    """DOC (Set Other Modes: mid_texel 0 is "3-point"): in the lower-right half of the
    footprint the result pivots on t11; at (3/4, 3/4) with only t00 bright the result is 0
    (a 4-tap bilinear filter would give 1/16 of it)."""
    smp = _sampler_2x2([_red(31), 0, 0, 0])
    tile = _tile(sh=4, th=4, mask_s=1, mask_t=1)
    kw = dict(tlut=False, tlut_ia=False, bilinear=True, mid_texel=False, bilerp=True,
              convert_one=False, factors=(1, 1, 1, 1), prev=None)  # fmt: skip
    assert texture.sample(smp, tile, 24, 24, **kw)[0] == 0
    # upper-left half: t00 + fs (t10 - t00) + ft (t01 - t00), rounded (OBSERVED)
    assert texture.sample(smp, tile, 8, 8, **kw)[0] == 255 + ((-255 * 8 - 255 * 8 + 16) >> 5)
    # pivoted on t11, t10's weight is 1 - ft: with only t10 bright, 255 * 8/32 (rounded)
    smp = _sampler_2x2([0, _red(31), 0, 0])
    assert texture.sample(smp, tile, 24, 24, **kw)[0] == (255 * 8 + 16) >> 5


def test_mid_texel_average():
    """DOC: mid_texel 1 ("average mode"): at the footprint's centre the four texels are
    averaged (rounded, OBSERVED)."""
    smp = _sampler_2x2([_red(31), 0, 0, 0])
    tile = _tile(sh=4, th=4, mask_s=1, mask_t=1)
    kw = dict(tlut=False, tlut_ia=False, bilinear=True, bilerp=True, convert_one=False,
              factors=(1, 1, 1, 1), prev=None)  # fmt: skip
    assert texture.sample(smp, tile, 16, 16, mid_texel=True, **kw)[0] == (255 + 2) >> 2
    assert texture.sample(smp, tile, 16, 16, mid_texel=False, **kw)[0] != (255 + 2) >> 2


def test_clamp_mirror_mask():
    """DOC (Set Tile): clamp holds the last texel past the tile's size; mask wraps by a power
    of two; mirror flips every other repetition."""
    assert texture.clamp_and_shift(True, 40 << 5, 0, 15 << 2, 0) == 15 << 5
    assert texture.clamp_and_shift(True, -3 << 5, 0, 15 << 2, 0) == 0
    assert [texture.mask_coord(s, 2, 0) for s in range(9)] == [0, 1, 2, 3, 0, 1, 2, 3, 0]
    assert [texture.mask_coord(s, 2, 1) for s in range(9)] == [0, 1, 2, 3, 3, 2, 1, 0, 0]
    assert texture.clamp_and_shift(False, 8 << 5, 4 << 2, 0, 1) == (4 - 4) << 5  # shift 1


def test_texel_formats():
    """DOC/OBSERVED: IA16 gives (I, I, I, A); IA8 is I4A4 widened; I4 replicates the nibble."""
    tmem = bytearray(4096)
    tmem[0:2] = bytes([0x80, 0x40])
    smp = texture.Sampler(tmem)
    assert smp.texel(_tile(texture.IA, 2), 0, 0) == [0x80, 0x80, 0x80, 0x40]
    assert smp.texel(_tile(texture.IA, 1), 0, 0) == [0x88, 0x88, 0x88, 0x00]
    assert smp.texel(_tile(texture.INTENSITY, 0), 1, 0) == [0, 0, 0, 0]
    assert smp.texel(_tile(texture.INTENSITY, 0), 0, 0) == [0x88, 0x88, 0x88, 0x88]


# -- the combiner ------------------------------------------------------------------------------


def _combined_pixel(rgb, alpha, prim=0xC8643280, env=0x28140A00, size=3, extra=0):
    sc = Scene(4, 1, size)
    sc.run([modes(NO_DITHER | (2 << 8) | extra), cmd(0x3A, prim), cmd(0x3B, env),
            one_cycle_combine(rgb, alpha), fill_rect(0, 0, 4, 1)])  # fmt: skip
    return sc.pixel(1, 0)


def test_combiner_equation():
    """DOC: (A - B) * C + D: (PRIM - ENV) * PRIM_ALPHA + ENV with prim (200, 100, 50, 128)
    and env (40, 20, 10, 0): red (160 * 128 + 128 >> 8) + 40 = 120 (rounding OBSERVED)."""
    v = _combined_pixel((PRIM, ENV, 10, ENV), (7, 7, 7, PRIM))
    assert v >> 8 == (120 << 16) | (60 << 8) | 30


def test_combiner_one_is_256_and_overflow():
    """DOC: "The 1 input is valued at 256" and "Values between 256 and 383 saturate to 255
    while 384 to 511 overflow to 0": (1 - 0) * PRIM_ALPHA (128) = 128; (1 - 0) * 255/256
    + ENV (40) = 295 saturates to 255; + PRIM (200) = 455 overflows to 0."""
    assert _combined_pixel((ONE, ZERO_RGB_A, 10, 7), (7, 7, 7, PRIM)) >> 24 == 128
    full = 0xC86432FF
    assert _combined_pixel((ONE, ZERO_RGB_A, 10, ENV), (7, 7, 7, PRIM), prim=full) >> 24 == 255
    assert _combined_pixel((ONE, ZERO_RGB_A, 10, PRIM), (7, 7, 7, PRIM), prim=full) >> 24 == 0
    assert pixel.clamp9(400) == 0 and pixel.clamp9(300) == 255 and pixel.clamp9(-5) == 0


# -- blender, alpha compare, dither ---------------------------------------------------------


def test_blender_force_blend():
    """DOC: P * A + M * B; force_blend blends without dividing: P blend colour grey 200, A fog
    alpha 0x80 (5 bits: 16), M memory black, B 1 - A (15, plus one): 200 * 16 >> 5 = 100."""
    sc = Scene(4, 1, 3, fill=0x000000E0)
    om = NO_DITHER | FORCE_BLEND | IMAGE_READ | (2 << 8) | blender(0, 2, 1, 1, 0)
    sc.run([modes(om), cmd(0x39, 0xC8C8C8FF), cmd(0x38, 0x00000080), PRIM_ONLY,
            fill_rect(0, 0, 4, 1)])  # fmt: skip
    assert sc.pixel(0, 0) >> 8 == 0x646464


def test_alpha_compare():
    """DOC: with alpha_compare_en, pixels whose combiner alpha is below the blend colour's
    alpha are not written."""
    sc = Scene(4, 1, 3)
    sc.run([modes(NO_DITHER | ALPHA_COMPARE | (2 << 8)), cmd(0x39, 0x00000080), PRIM_ONLY,
            cmd(0x3A, 0xFFFFFF7F), fill_rect(0, 0, 2, 1), SYNC_PIPE, cmd(0x3A, 0x00FF0080),
            fill_rect(2, 0, 4, 1)])  # fmt: skip
    assert [sc.pixel(x, 0) for x in range(4)] == [0, 0, 0x00FF00E0, 0x00FF00E0]


def test_rgb_dither():
    """DOC: rgb_dither_sel 0 (magic square, 0 at (0, 0)) and 3 (off) on a 16-bit image: red
    0x87 is truncated to 16 (5 bits) with dither off; with the matrix's 0 the low bits round
    it up to 17 (OBSERVED: a channel whose low three bits exceed the matrix value)."""

    def red5(rgb_sel):
        sc = Scene(4, 4, 2)
        sc.run([modes((rgb_sel << 38) | (3 << 36) | (2 << 8)), PRIM_ONLY,
                cmd(0x3A, 0x870000FF), fill_rect(0, 0, 4, 4)])  # fmt: skip
        return sc.pixel(0, 0) >> 11

    assert red5(3) == 0x87 >> 3
    assert red5(0) == (0x87 >> 3) + 1


# -- coverage and Z ---------------------------------------------------------------------------


def test_coverage_counts_and_writes():
    """DOC: coverage is 0-8 from the 4x4 checkerboard; a rectangle whose left edge is at x
    2.5 covers half of pixel 2's samples (4) and all of pixel 3's; cvg_dest 1 (wrap) with
    memory coverage 7 (image_read off) writes (4 + 7) & 7 and (8 + 7) & 7 (AA on)."""
    sc = Scene(4, 1, 3)
    sc.run([modes(NO_DITHER | AA | (1 << 8)), PRIM_ONLY, cmd(0x3A, 0xFFFFFFFF),
            fill_rect(2.5, 0, 4, 1)])  # fmt: skip
    assert raster.coverage  # the unit under test
    assert (sc.pixel(2, 0) & 0xFF) >> 5 == (4 + 7) & 7
    assert (sc.pixel(3, 0) & 0xFF) >> 5 == (8 + 7) & 7


def test_z_compress_round_trip():
    """DOC: Z is stored in a compressed 14-bit floating form with more precision near the
    far plane; decompressing a compressed value returns it to the precision kept."""
    for z in (0, 1, 0x1234, 0x20000, 0x3F000, 0x3FFFF):
        c = pixel.z_compress(z)
        assert c < 0x4000
        back = pixel.z_decompress(c)
        assert back <= z and z - back < max(1, (0x40000 - z) >> 10) + 64


def test_depth_compare_and_update():
    """DOC: z_compare_en/z_update_en with the opaque mode: a nearer primitive (prim depth 50)
    replaces a farther one (100), and a farther one does not replace a nearer one; Z from
    the primitive depth register (z_source_sel)."""
    sc = Scene(4, 1, 2)
    sc.r.rdram.load(ZB, b"\xff\xfc" * 4)  # the far plane
    om = NO_DITHER | Z_COMPARE | Z_UPDATE | (1 << 2) | (2 << 8)
    sc.run([modes(om), PRIM_ONLY, cmd(0x3A, 0xFF0000FF), cmd(0x2E, (100 << 16) | 1),
            fill_rect(0, 0, 4, 1), SYNC_PIPE, cmd(0x3A, 0x00FF00FF), cmd(0x2E, (50 << 16) | 1),
            fill_rect(0, 0, 2, 1), SYNC_PIPE, cmd(0x3A, 0x0000FFFF),
            cmd(0x2E, (200 << 16) | 1), fill_rect(0, 0, 4, 1)])  # fmt: skip
    assert [sc.pixel(x, 0) >> 1 for x in range(4)] == [0x03E0, 0x03E0, 0x7C00, 0x7C00]


# the AA opaque surface's blender (P = IN, A = IN alpha, M = memory, B = memory coverage)
AA_OPA = AA | IMAGE_READ | (1 << 13) | blender(0, 0, 0, 1, 1) | blender(1, 0, 0, 1, 1)


def test_clamp_unblended_writes_own_coverage_less_one():
    """OBSERVED (ares, validation/rdp_probe.py, 2026-12-10): with cvg_dest clamp a pixel
    that is not blended (coverage + memory coverage >= 8) writes its own coverage less one,
    whatever the memory's: memory coverage 2 under a fully covered pixel becomes 7, and 5
    under a half-covered one (4 samples) becomes 3."""
    sc = Scene(4, 1, 3, fill=0x11223340)  # memory coverage 2
    sc.r.rdram.load(FB + 8, (0x112233A0).to_bytes(4, "big"))  # pixel 2: memory coverage 5
    sc.run([modes(NO_DITHER | AA_OPA), PRIM_ONLY, cmd(0x3A, 0xFFFFFFFF),
            fill_rect(0, 0, 2, 1), SYNC_PIPE, fill_rect(2.5, 0, 3, 1)])  # fmt: skip
    assert (sc.pixel(0, 0) & 0xFF) >> 5 == 7
    assert (sc.pixel(2, 0) & 0xFF) >> 5 == 3


def test_blending_needs_the_memory_depth_near():
    """OBSERVED (ares, validation/rdp_probe.py, 2026-12-10): with the depth compare on, a
    partly covered pixel that does not overflow blends only when its depth is near the
    memory's; far in front of it the pixel is written as it is."""
    def edge_pixel(prim_z):
        sc = Scene(4, 1, 3, fill=0x00000040)  # black, memory coverage 2
        sc.r.rdram.load(ZB, b"\xff\xfc" * 4)  # memory depth: the far plane
        om = NO_DITHER | AA_OPA | Z_COMPARE | (1 << 2)
        sc.run([modes(om), PRIM_ONLY, cmd(0x3A, 0xF0F0F0FF), cmd(0x2E, (prim_z << 16) | 1),
                fill_rect(2.5, 0, 3, 1)])  # fmt: skip
        return sc.pixel(2, 0) >> 8

    assert edge_pixel(0x10) == 0xF0F0F0  # far in front: not blended
    assert edge_pixel(0x7FFF) not in (0xF0F0F0, 0)  # near the far plane: blended


# -- noise (2026-12-10: Star Fox 64's lens-flare halo) ------------------------------------------


def test_noise_registers_follow_their_polynomials():
    """DOC (n64brew Set Combine Mode; Thar0/RDP-Noise's README, console captures): three
    LFSRs, x^29 + x^2 + 1, x^28 + x^3 + 1 and x^27 + x^5 + x^2 + x + 1, one step a cycle;
    NOISE reads abc100000. Every bit follows its register's recurrence, read forwards, after
    a jump and backwards alike."""
    doc = ((29, (2, 0)), (28, (3, 0)), (27, (5, 2, 1, 0)))  # the README's, not the module's
    for k, (deg, taps) in enumerate(doc):
        reg = pixel._NOISE[k]
        bits = [reg.bit(n) for n in range(5000, 5300)]
        for n in range(len(bits) - deg):
            want = 0
            for t in taps:
                want ^= bits[n + t]
            assert bits[n + deg] == want
        assert [reg.bit(n) for n in range(5299, 4999, -1)] == bits[::-1]  # jumps back
        assert [(pixel.noise_bits(n) >> (2 - k)) & 1 for n in range(5000, 5300)] == bits
    values = {pixel.noise_input(n) for n in range(1000, 1200)}
    assert values == {(v << 6) | 0x20 for v in range(8)}


NOISE_ALPHA, NOISE_RGB = 2 << 36, 2 << 38
#: Star Fox 64's flare: IN * IN alpha + MEM * (1 - alpha), force_blend, 16-bit image
FLARE = FORCE_BLEND | IMAGE_READ | (3 << 8) | blender(0, 0, 0, 1, 0)


def _noise_scene(size: int, fill: int = 0) -> Scene:
    """A scene whose RDP has run a million cycles (the registers well past their all-ones
    start, pixel.LFSRS)."""
    sc = Scene(32, 8, size, fill=fill)
    sc.r.core.now = 1 << 20
    return sc


def _flare_layer(alpha_dither: int):
    sc = _noise_scene(3, fill=0x000000E0)  # black, coverage 7
    sc.run([modes(FLARE | alpha_dither | (3 << 38)), PRIM_ONLY, cmd(0x3A, 0xFFFF4006),
            fill_rect(0, 0, 32, 8)])  # fmt: skip
    return [p >> 8 for row in sc.image() for p in row]


def test_alpha_noise_dither_shows_a_faint_layer():
    """DOC (Set Other Modes: alpha_dither_sel 2, random noise) with pixel.noise_bits
    (HYPOTHESIS for which bits): an alpha of 6 has no weight in the blender's five bits
    (6 >> 3 = 0), so without dither the layer leaves memory as it was; with noise, an alpha
    raised by 2-7 reaches 8 and three in four pixels take 1/32 of the colour. Star Fox 64
    (USA) draws its lens flare's rings and ghosts so (alphas 0x06-0x16): with the noise the
    board's replay of its list matches ares's picture (OBSERVED, docs/rdp.md "Noise")."""
    assert set(_flare_layer(3 << 36)) == {0}
    lit = _flare_layer(NOISE_ALPHA)
    assert set(lit) == {0, 0x070702}  # (255, 255, 64) * 1 >> 5
    assert 0.6 * 256 < sum(p != 0 for p in lit) < 0.9 * 256


def test_rgb_noise_dither_differs_per_channel():
    """DOC (Set Other Modes: rgb_dither_sel 2, random, "different per color channel"): a
    grey 0x84 (low bits 4) written to 16 bits rounds up where the channel's noise value is
    below 4, about half the pixels, and not in every channel at once; off, it truncates."""
    def grey(rgb_sel):
        sc = _noise_scene(2)
        sc.run([modes((rgb_sel << 38) | (3 << 36) | (2 << 8)), PRIM_ONLY,
                cmd(0x3A, 0x848484FF), fill_rect(0, 0, 32, 8)])  # fmt: skip
        return [((p >> 11) & 31, (p >> 6) & 31, (p >> 1) & 31) for row in sc.image() for p in row]

    assert set(grey(3)) == {(0x10, 0x10, 0x10)}
    noisy = grey(2)
    assert set(noisy) <= {(r, g, b) for r in (16, 17) for g in (16, 17) for b in (16, 17)}
    up = sum(r == 17 for r, _g, _b in noisy)
    assert 0.35 * 256 < up < 0.65 * 256
    assert sum(len({r, g, b}) > 1 for r, g, b in noisy) > 64


def test_dither_alpha_en_compares_with_a_random_threshold():
    """DOC (Set Other Modes: dither_alpha_en, the alpha compare's threshold "0 blend color
    register alpha, 1 random"); OBSERVED (ares, rdp_probe.py --family alphacmp, 2026-12-18):
    a flat alpha A passes on about (A + 1) of 256 dots, whatever the blend alpha; without
    it, all or none by the blend alpha."""
    def passed(alpha, dither_alpha, blend_alpha=0xFF):
        sc = _noise_scene(3)
        sc.run([modes(NO_DITHER | 1 | (2 if dither_alpha else 0)), PRIM_ONLY,
                cmd(0x39, 0xFFFFFF00 | blend_alpha), cmd(0x3A, 0xFFFFFF00 | alpha),
                fill_rect(0, 0, 32, 8)])  # fmt: skip
        return sum(p != 0 for row in sc.image() for p in row)

    assert passed(0x40, False) == 0
    assert passed(0x40, False, blend_alpha=0x40) == 256
    assert all(abs(passed(a, True) - (a + 1)) < 40 for a in (0x20, 0x80, 0xE0))
    assert passed(0x80, True, blend_alpha=0) < 200  # the blend alpha no longer decides
    assert {pixel.noise_threshold(n) for n in range(4000, 12000)} == set(range(256))


# -- the one-pixel lags (decision 4) ---------------------------------------------------------------


def _lag_scene(om, cmb, extra=(), rect=(0, 0, 8, 1)):
    sc = Scene(8, 1, 3)
    tex = [((x * 3) << 11) | 1 for x in range(8)]
    words = sc.texture16(tex, 8, 1, clamp_s=1, clamp_t=1)
    words += [set_tile(1, 0, 2, 2, clamp_s=1, clamp_t=1, shift_s=15),
              tile_size(1, 0, 0, 7, 0), modes(NO_DITHER | (2 << 8) | om), cmb,
              cmd(0x2A, 0x80), cmd(0x2B, 0x80), *extra,
              *tex_rect(*rect, 0, 0, 0, 1, 1)]  # fmt: skip
    sc.run(words)
    return [sc.pixel(x, 0) >> 24 for x in range(8)]


def _r(v5):
    return (v5 << 3) | (v5 >> 2)


def test_rh001_tex1_in_one_cycle_is_the_next_pixels_tex0():
    """DOC (RH#001): "TEX1 ... will contain the value of the next pixel in the same scanline";
    a left-major rectangle runs left to right, so pixel x shows texel x + 1."""
    reds = _lag_scene(
        BI_LERP_0 | BI_LERP_1,
        one_cycle_combine((ZERO_RGB_A, ZERO_RGB_A, ZERO_C, TEX1), (7, 7, 7, 6)),
    )
    assert reds[:7] == [_r(3 * (x + 1)) for x in range(7)]


def test_rh003_combined_in_the_first_cycle_is_the_previous_pixel():
    """DOC (RH#003): COMBINED in the only cycle of 1-cycle mode gives the previous pixel's
    combiner output: (TEX0 - 0) * SCALE(1/2) + COMBINED accumulates along the line."""
    cmb = one_cycle_combine((TEX0, ZERO_RGB_A, 6, COMBINED), (7, 7, 7, 6))
    reds = _lag_scene(BI_LERP_0, cmb)
    acc, want = 0, []
    for x in range(8):
        acc = min(255, ((_r(3 * x) * 0x80 + 0x80) >> 8) + acc)
        want.append(acc)
    assert reds[1:] == want[1:]


def test_rh003_two_cycle_combined_in_the_first_cycle():
    """DOC (RH#003), 2-cycle: the first cycle's COMBINED is the previous pixel's output; the
    second cycle passes the first's (COMBINED in the second cycle is the current pixel's)."""
    cmb = combine(rgb_a0=TEX0, rgb_b0=8, rgb_c0=6, rgb_d0=COMBINED, alpha_a0=7, alpha_b0=7,
                  alpha_c0=7, alpha_d0=6, rgb_a1=8, rgb_b1=8, rgb_c1=16, rgb_d1=COMBINED,
                  alpha_a1=7, alpha_b1=7, alpha_c1=7, alpha_d1=6)  # fmt: skip
    reds = _lag_scene(TWO_CYCLE | BI_LERP_0 | BI_LERP_1, cmb)
    acc, want = 0, []
    for x in range(8):
        acc = min(255, ((_r(3 * x) * 0x80 + 0x80) >> 8) + acc)
        want.append(acc)
    assert reds[1:] == want[1:]


def test_rh002_second_cycle_texture_inputs():
    """DOC (RH#002): in the second cycle TEX0 is the current pixel's second texture (tile
    1: here the texture with S shifted left once, so texel 2x) and TEX1 the next pixel's
    first texture."""
    cyc = dict(rgb_a0=8, rgb_b0=8, rgb_c0=16, rgb_d0=7, alpha_a0=7, alpha_b0=7, alpha_c0=7,
               alpha_d0=6, alpha_a1=7, alpha_b1=7, alpha_c1=7, alpha_d1=6)  # fmt: skip
    t0 = _lag_scene(
        TWO_CYCLE | BI_LERP_0 | BI_LERP_1,
        combine(rgb_a1=8, rgb_b1=8, rgb_c1=16, rgb_d1=TEX0, **cyc),
    )
    assert t0[:4] == [_r(3 * min(2 * x, 7)) for x in range(4)]
    t1 = _lag_scene(
        TWO_CYCLE | BI_LERP_0 | BI_LERP_1,
        combine(rgb_a1=8, rgb_b1=8, rgb_c1=16, rgb_d1=TEX1, **cyc),
    )
    assert t1[:7] == [_r(3 * (x + 1)) for x in range(7)]


def test_rh004_shade_on_a_rectangle():
    """DOC (RH#004): SHADE on a primitive without shade coefficients is garbage; the model
    gives 0 (HYPOTHESIS, as parallel-rdp's empty attributes)."""
    reds = _lag_scene(BI_LERP_0, SHADE_ONLY)
    assert reds == [0] * 8


def test_two_cycle_memory_colour_lag():
    """DOC (Set Other Modes, 2-cycle bug): "In the first cycle of 2-cycle mode, memory color
    is read from the previous pixel": a first blender cycle passing memory colour, a second
    passing its result, over an image whose red is 10x: pixel x gets pixel x - 1's red."""
    sc = Scene(8, 1, 3)
    for x in range(8):
        sc.r.rdram.load(FB + 4 * x, bytes([10 * x, 0, 0, 0xE0]))
    om = (TWO_CYCLE | NO_DITHER | IMAGE_READ | FORCE_BLEND | (2 << 8)
          | blender(0, 1, 3, 1, 3) | blender(1, 0, 3, 0, 2))  # fmt: skip
    # cycle 0: P = memory, A = 0, M = memory, B = 0 -> 0; use A = 0 and B = 1.0 for M:
    om = (om & ~(0xFFFF << 16)) | blender(0, 1, 3, 1, 2) | blender(1, 0, 3, 0, 2)
    sc.run([modes(om), PRIM_ONLY, fill_rect(0, 0, 8, 1)])
    reds = [sc.pixel(x, 0) >> 24 for x in range(8)]
    assert reds[1:] == [10 * (x - 1) for x in range(1, 8)]


def test_two_cycle_alpha_compare_uses_the_next_pixel():
    """DOC: "Alpha compare uses the output of the first combiner cycle of the next pixel":
    a first cycle whose alpha is TEX0's alpha bit (texel 3's cleared), threshold 0x80: pixel
    2 is not written, pixel 3 is."""
    sc = Scene(8, 1, 3)
    tex = [(0x1F << 11) | (0 if x == 3 else 1) for x in range(8)]
    words = sc.texture16(tex, 8, 1, clamp_s=1, clamp_t=1)
    cmb = combine(rgb_a0=8, rgb_b0=8, rgb_c0=16, rgb_d0=PRIM, alpha_a0=7, alpha_b0=7,
                  alpha_c0=7, alpha_d0=TEX0, rgb_a1=8, rgb_b1=8, rgb_c1=16, rgb_d1=COMBINED,
                  alpha_a1=7, alpha_b1=7, alpha_c1=7, alpha_d1=6)  # fmt: skip
    words += [
        modes(TWO_CYCLE | NO_DITHER | ALPHA_COMPARE | BI_LERP_0 | BI_LERP_1 | (2 << 8)),
        cmb,
        cmd(0x3A, 0xFFFFFFFF),
        cmd(0x39, 0x80),
        *tex_rect(0, 0, 8, 1, 0, 0, 0, 1, 1),
    ]
    sc.run(words)
    written = [x for x in range(8) if sc.pixel(x, 0)]
    assert 2 not in written and 3 in written


def test_lags_are_data():
    """Decision 4: the lags are a table (timing.LAG), each from the DOC row named."""
    assert timing.LAG == {"combined_cycle0": -1, "tex1_one_cycle": 1, "tex1_cycle1": 1,
                          "memory_cycle0": -1, "shade_alpha_cycle1": 1,
                          "alpha_compare_two_cycle": 1}  # fmt: skip


# -- unsynced attribute changes (the corruption table) ------------------------------------------


def _corruption_line(between):
    """A 40-pixel 1-cycle rectangle coloured by ENV, then ENV changed without a sync."""
    sc = Scene(40, 1, 3)
    env_only = one_cycle_combine((ZERO_RGB_A, ZERO_RGB_A, ZERO_C, ENV), (7, 7, 7, ENV))
    sc.run([modes(NO_DITHER | (2 << 8)), env_only, cmd(0x3B, 0xFF0000FF),
            fill_rect(0, 0, 40, 1), *between])  # fmt: skip
    return [sc.pixel(x, 0) >> 8 for x in range(40)]


def test_unsynced_combiner_input_corrupts_the_tail():
    """DOC (Pipeline, Synchronization): combiner inputs corrupt 24 cycles in 1-cycle mode;
    the snippet: set env green, a no-op, set env blue: two pixels green ("without the NOP
    this would corrupt just one pixel"), the rest of the window blue. Where the window
    starts (the cycle of the command after the dead cycle) is HYPOTHESIS."""
    red, green, blue = 0xFF0000, 0x00FF00, 0x0000FF
    line = _corruption_line([cmd(0x3B, 0x00FF00FF), cmd(0x00), cmd(0x3B, 0x0000FFFF)])
    first = line.index(green)
    assert line == [red] * first + [green] * 2 + [blue] * (40 - first - 2)
    assert 40 - first < 24  # the dead cycle and the window's alignment take the rest
    line = _corruption_line([cmd(0x3B, 0x00FF00FF), cmd(0x3B, 0x0000FFFF)])
    assert line.count(green) == 1
    line = _corruption_line([SYNC_PIPE, cmd(0x3B, 0x00FF00FF)])
    assert line == [red] * 40


def test_corruption_table_rows():
    """DOC: the table's rows (spot checks), TBC rows filled with a neighbour (HYPOTHESIS)."""
    c = timing.CORRUPTION
    assert c["persp_tex_en"] == (7, 4) and c["tile"] == (13, 10)
    assert c["combiner"] == (24, 22) and c["blender"] == (26, 24)
    assert c["alpha_compare_en"] == (29, 28) and c["color_image"] == (0, 0)
