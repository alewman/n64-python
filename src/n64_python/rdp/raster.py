# SPDX-License-Identifier: MIT
"""The RDP's rasteriser (M4b): a primitive given as three edges with slopes walked line by
line into spans, 4x4 subpixel coverage, and the attributes (shade, S/T/W, Z) interpolated
to each pixel.

Sources: n64brew "Reality Display Processor/Commands" (the triangle words and their fixed-
point formats, the texture rectangle as a left-major triangle) and "/Pipeline"
(rasterisation, coverage) (pinned revisions, CC BY-SA 4.0, facts only, tier 3): DOC below.
n64brew leaves the arithmetic open (which bits the walker keeps, where the attributes are
sampled); those facts were read from parallel-rdp (MIT, Copyright (c) 2020 Themaister,
tier 5, its notice in NOTICE.md; reference/src/parallel-rdp at the commit
scripts/pinned_repos.json names) and are tagged OBSERVED with file and line. They are
fidelity to that implementation, which its authors state is bit-exact against
angrylion-rdp-plus, an emulator: not a console measurement. The code is written here from
those facts (decisions.md, "Chip-level choices made in M4b").

Units. X coordinates and slopes are kept as parallel-rdp keeps them (OBSERVED:
``rdp_device.cpp`` ``decode_triangle_setup``, lines 268-294): X with 15 fractional bits
(the command's s11.16 shifted right once: "the lower bit is ignored"), slopes per quarter
line with 15 fractional bits (the command's s13.16 per line, its two low bits dropped, then
shifted once). Y is s11.2 (quarter lines, DOC). The attributes stay in the command's
16.16 (shade, Z) and 10.21 (S, T, W) formats as 32-bit two's-complement values.
"""

from __future__ import annotations


def s32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def sext(v: int, bits: int) -> int:
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class Setup:
    """A primitive's edges (DOC: Commands, Fill Triangle) and flags."""

    __slots__ = (
        "flip", "do_offset", "skip_xfrac", "tile", "level", "yl", "ym", "yh",
        "xl", "xm", "xh", "dxldy", "dxmdy", "dxhdy",
    )  # fmt: skip

    def __init__(self) -> None:
        self.flip = self.do_offset = self.skip_xfrac = False
        self.tile = self.level = 0
        self.yl = self.ym = self.yh = 0
        self.xl = self.xm = self.xh = 0
        self.dxldy = self.dxmdy = self.dxhdy = 0


class Attributes:
    """The interpolated attributes: value at (xh, floor(yh)), d/dx, d/de (along the major
    edge), d/dy, for shade (r, g, b, a) and for (s, t, z, w) (DOC: Commands)."""

    __slots__ = ("rgba", "drgba_dx", "drgba_de", "drgba_dy", "stzw", "dstzw_dx",
                 "dstzw_de", "dstzw_dy")  # fmt: skip

    def __init__(self) -> None:
        self.rgba = [0, 0, 0, 0]
        self.drgba_dx = [0, 0, 0, 0]
        self.drgba_de = [0, 0, 0, 0]
        self.drgba_dy = [0, 0, 0, 0]
        self.stzw = [0, 0, 0, 0]
        self.dstzw_dx = [0, 0, 0, 0]
        self.dstzw_de = [0, 0, 0, 0]
        self.dstzw_dy = [0, 0, 0, 0]


def decode_edges(words: list[int], skip_xfrac: bool) -> Setup:
    """The first four words of a triangle command (DOC: word 0 bit 55 the left-major flag,
    level 53:51, tile 50:48, yl 45:32, ym 29:16, yh 13:0 in s11.2; words 1-3 XL/XH/XM s11.16
    in bits 59:32 and their slopes s13.16 in bits 31:0).

    ``do_offset`` (OBSERVED: rdp_device.cpp:272-273, ``do_offset = flip == sign_dxhdy``):
    when the major edge leans the way the span runs, the attributes are latched at the last
    quarter line of the first line instead of the first ("for some reason"); applied in
    ``spans``. A YM above the first quarter line the walker visits is never observed and is
    moved out of reach (OBSERVED: rdp_renderer.cpp:1402-1409)."""
    w0, w1, w2, w3 = words[0], words[1], words[2], words[3]
    st = Setup()
    st.flip = bool((w0 >> 55) & 1)
    st.level = (w0 >> 51) & 7
    st.tile = (w0 >> 48) & 7
    st.yl = sext(w0 >> 32, 14)
    st.ym = sext(w0 >> 16, 14)
    st.yh = sext(w0, 14)
    st.xl = sext(w1 >> 32, 28) >> 1
    st.xh = sext(w2 >> 32, 28) >> 1
    st.xm = sext(w3 >> 32, 28) >> 1
    st.dxldy = sext((w1 & 0xFFFFFFFF) >> 2, 28) >> 1
    st.dxhdy = sext((w2 & 0xFFFFFFFF) >> 2, 28) >> 1
    st.dxmdy = sext((w3 & 0xFFFFFFFF) >> 2, 28) >> 1
    sign_dxhdy = bool(w2 & 0x80000000)
    st.do_offset = st.flip == sign_dxhdy
    st.skip_xfrac = skip_xfrac
    if st.ym < (st.yh & ~3):
        st.ym = 0x7FFF
    return st


def _hi_lo(hi: int, lo: int) -> int:
    """A 32-bit attribute from its upper and lower 16 bits."""
    return s32(((hi & 0xFFFF) << 16) | (lo & 0xFFFF))


def decode_shade(attr: Attributes, words: list[int]) -> None:
    """The 8 shade words (DOC: Commands, Optional Shading Properties): integer halves in
    words 0, 1, 4, 5, fractions in 2, 3, 6, 7; r, g, b, a in bits 63:48, 47:32, 31:16, 15:0."""
    for c, shift in enumerate((48, 32, 16, 0)):

        def f(k: int, _s: int = shift) -> int:
            return (words[k] >> _s) & 0xFFFF

        attr.rgba[c] = _hi_lo(f(0), f(2))
        attr.drgba_dx[c] = _hi_lo(f(1), f(3))
        attr.drgba_de[c] = _hi_lo(f(4), f(6))
        attr.drgba_dy[c] = _hi_lo(f(5), f(7))


def decode_texture(attr: Attributes, words: list[int]) -> None:
    """The 8 texture words (DOC: Commands, Optional Texturing Properties): s, t, w in bits
    63:48, 47:32, 31:16 (s10.21 split into halves); stored as stzw[0], [1], [3]."""
    for c, shift in ((0, 48), (1, 32), (3, 16)):

        def f(k: int, _s: int = shift) -> int:
            return (words[k] >> _s) & 0xFFFF

        attr.stzw[c] = _hi_lo(f(0), f(2))
        attr.dstzw_dx[c] = _hi_lo(f(1), f(3))
        attr.dstzw_de[c] = _hi_lo(f(4), f(6))
        attr.dstzw_dy[c] = _hi_lo(f(5), f(7))


def decode_depth(attr: Attributes, words: list[int]) -> None:
    """The 2 depth words (DOC: Commands, Optional Depth Properties): z and dz/dx in word 0,
    dz/de and dz/dy in word 1, each 16.16."""
    attr.stzw[2] = s32(words[0] >> 32)
    attr.dstzw_dx[2] = s32(words[0])
    attr.dstzw_de[2] = s32(words[1] >> 32)
    attr.dstzw_dy[2] = s32(words[1])


def rectangle(
    xh: int,
    yh: int,
    xl: int,
    yl: int,
    tile: int,
    s: int,
    t: int,
    dsdx: int,
    dtdy: int,
    flip: bool,
    skip_xfrac: bool,
) -> tuple[Setup, Attributes]:
    """A rectangle as a left-major triangle (DOC: Texture Rectangle: "equivalent to a
    left-major triangle where dxhdy = dxmdy = dxldy = 0, yl = ym = lry, yh = uly, xl = xm =
    lrx, xh = ulx"). S, T s10.5 and the steps s5.10 into the 10.21 attribute format; the
    flipped form exchanges the steps' axes (dt/dx from dtdy, ds/de and ds/dy from dsdx;
    OBSERVED: rdp_device.cpp:735-822)."""
    st = Setup()
    st.flip = True
    st.do_offset = False
    st.skip_xfrac = skip_xfrac
    st.tile = tile
    st.xh = xh << 13
    st.xl = st.xm = xl << 13
    st.yh = yh
    st.ym = st.yl = yl
    attr = Attributes()
    attr.stzw[0] = s32(s << 16)
    attr.stzw[1] = s32(t << 16)
    if flip:
        attr.dstzw_dx[1] = s32(dtdy << 11)
        attr.dstzw_de[0] = attr.dstzw_dy[0] = s32(dsdx << 11)
    else:
        attr.dstzw_dx[0] = s32(dsdx << 11)
        attr.dstzw_de[1] = attr.dstzw_dy[1] = s32(dtdy << 11)
    return st, attr


class Span:
    """One line of a primitive: the four quarter lines' left and right edges in eighths of
    a pixel (clipped by the scissor; an empty quarter line has left 0xFFFF and right 0),
    the pixel range, and the attributes at the line's interpolation origin."""

    __slots__ = ("y", "xleft", "xright", "start_x", "end_x", "valid", "base_x", "rgba",
                 "stzw", "lodlength")  # fmt: skip


def _quantize(x: int) -> int:
    """15 fractional bits to 3 (eighths of a pixel), the lost bits sticky (OBSERVED:
    span_setup.comp ``quantize_x``)."""
    return (x >> 12) | (1 if x & 0xFFF else 0)


def span(st: Setup, attr: Attributes, y: int, scissor, field: int, odd: int) -> Span:
    """Line ``y`` of the primitive (OBSERVED: span_setup.comp, ``main``, at scale 1).

    Edges: at each quarter line ys = 4y + k, XH and XM step from the first quarter line of
    YH's line, XL from YM; above YM the minor edge is XM (DOC: "rasterization swaps dxmdy for
    dxldy" at ym). Each X keeps 27 bits, is quantised to eighths, and the major edge is the
    left one when the left-major flag is set (DOC). A quarter line is empty when its left
    edge is right of its right edge (compared in quarters), above max(YH, the scissor's
    upper edge) or at or below min(YL, the scissor's lower edge) (the lower edges
    exclusive, DOC for 1- and 2-cycle mode); X is clamped to the scissor's left and right
    edges (u10.2, here in eighths). Field mode keeps even or odd lines (DOC).

    Attributes: at the major edge's X on this line, its fraction removed by subtracting
    xfrac * d/dx, the low 10 bits dropped (OBSERVED); with ``do_offset`` the line's value
    is taken three quarter lines down (OBSERVED: ``drgba_diff``)."""
    sxh, syh, sxl, syl = scissor
    sp = Span()
    sp.y = y
    yh = st.yh
    dy = y - (yh >> 2)
    xh = st.xh + dy * (st.dxhdy << 2)
    diff_rgba = (0, 0, 0, 0)
    diff_stzw = (0, 0, 0, 0)
    if st.do_offset:
        xh += 3 * st.dxhdy

        def offset(de: int, dyv: int) -> int:
            deh, dyh = de & ~0x1FF, dyv & ~0x1FF
            return deh - (deh >> 2) - dyh + (dyh >> 2)

        diff_rgba = tuple(offset(attr.drgba_de[c], attr.drgba_dy[c]) for c in range(4))
        diff_stzw = tuple(offset(attr.dstzw_de[c], attr.dstzw_dy[c]) for c in range(4))
    sp.base_x = xh >> 15
    xfrac = 0 if st.skip_xfrac else (xh >> 7) & 0xFF
    sp.rgba = [
        s32((s32(attr.rgba[c] + attr.drgba_de[c] * dy) & ~0x1FF) + diff_rgba[c]
            - ((attr.drgba_dx[c] >> 8) & ~1) * xfrac) & ~0x3FF
        for c in range(4)
    ]  # fmt: skip
    sp.stzw = [
        s32((s32(attr.stzw[c] + attr.dstzw_de[c] * dy) & ~0x1FF) + diff_stzw[c]
            - ((attr.dstzw_dx[c] >> 8) & ~1) * xfrac) & ~0x3FF
        for c in range(4)
    ]  # fmt: skip

    yh_base = yh & ~3
    ylo = max(yh, syh)
    yhi = min(st.yl, syl)
    lo_sc, hi_sc = sxh << 1, sxl << 1
    lefts, rights = [], []
    invalid_all = True
    all_over = all_under = True
    for k in range(4):
        ys = 4 * y + k
        exh = sext(st.xh + (ys - yh_base) * st.dxhdy, 27)
        if ys < st.ym:
            exl = sext(st.xm + (ys - yh_base) * st.dxmdy, 27)
        else:
            exl = sext(st.xl + (ys - st.ym) * st.dxldy, 27)
        qh, ql = _quantize(exh), _quantize(exl)
        left, right = (qh, ql) if st.flip else (ql, qh)
        invalid = (left >> 1) > (right >> 1)
        if min(left, right) < hi_sc:
            all_over = False
        if max(left, right) >= lo_sc:
            all_under = False
        left = min(max(left, lo_sc), hi_sc)
        right = min(max(right, lo_sc), hi_sc)
        if invalid or ys < ylo or ys >= yhi:
            left, right = 0xFFFF, 0
        else:
            invalid_all = False
        lefts.append(left)
        rights.append(right)
    sp.xleft, sp.xright = lefts, rights
    sp.start_x = min(lefts) >> 3
    sp.end_x = max(rights) >> 3
    sp.valid = not invalid_all and not all_over and not all_under
    if field and (y & 1) != odd:
        sp.valid = False
    sp.lodlength = (sp.end_x - sp.base_x) if st.flip else (sp.base_x - sp.start_x)
    return sp


def line_range(st: Setup, scissor) -> tuple[int, int]:
    """The lines the walker visits: from max(YH, the scissor's top) to min(YL, the scissor's
    bottom) - 1 quarter line, in whole lines (OBSERVED: rdp_renderer.cpp:1517-1525)."""
    top = max(st.yh, scissor[1]) >> 2
    bottom = min(st.yl - 1, scissor[3] - 1) >> 2
    return top, bottom


def coverage(sp: Span, x: int) -> int:
    """The pixel's 8 coverage samples, a 4x4 grid thinned to a checkerboard (DOC: Coverage
    Unit, 0-8): even quarter lines sample at x + 0 and x + 1/2, odd ones at x + 1/4 and
    x + 3/4; a sample is covered when left <= it < right. Bit order (OBSERVED:
    coverage.h ``compute_coverage``): quarter line k's two samples are bits 2k and 2k + 1."""
    base = x << 3
    cov = 0
    xl, xr = sp.xleft, sp.xright
    for k in range(4):
        a = base + (2 if k & 1 else 0)
        left, right = xl[k], xr[k]
        if left <= a < right:
            cov |= 1 << (2 * k)
        if left <= a + 4 < right:
            cov |= 2 << (2 * k)
    return cov


def centroid(cov: int) -> tuple[int, int]:
    """The subpixel where shade and Z are sampled: the first covered sample in scan order
    (OBSERVED: interpolation.h ``interpolate_rgba``: x offset in quarters, y in quarter
    lines). An uncovered pixel (still processed by the pipeline: decision 4) is sampled at
    the pixel's corner (HYPOTHESIS)."""
    if not cov:
        return 0, 0
    first = (cov & -cov).bit_length() - 1
    yoff = first >> 1
    xoff = ((first & 1) << 1) + (yoff & 1)
    return xoff, yoff


def clamp_9bit(v: int) -> int:
    """A 9-bit colour clamped to 0-255: -128..-1 to 0 and 256..383 to 255 (OBSERVED:
    clamping.h; DOC: "values between 256 and 383 saturate to 255 while 384 to 511
    overflow to 0")."""
    v = sext(v - 0x80, 9) + 0x80
    return 0 if v < 0 else 255 if v > 255 else v


def clamp_z(z: int) -> int:
    """18-bit depth with one bit of headroom each way (OBSERVED: clamping.h ``clamp_z``)."""
    z = sext(z - (1 << 17), 19) + (1 << 17)
    return 0 if z < 0 else 0x3FFFF if z > 0x3FFFF else z


def shade_at(sp: Span, attr: Attributes, dx: int, cov: int) -> tuple[int, int, int, int]:
    """Shade at the pixel dx from the span's origin, corrected to its centroid (OBSERVED:
    interpolation.h ``interpolate_rgba``: 16-bit arithmetic, two fractional bits kept, then
    four)."""
    xoff, yoff = centroid(cov)
    out = []
    for c in range(4):
        v = s32(sp.rgba[c] + (attr.drgba_dx[c] & ~0x1F) * dx)
        snapped = s16(v >> 14)
        snapped = s16(snapped << 2)
        snapped = s16(snapped + xoff * s16(attr.drgba_dx[c] >> 14)
                      + yoff * s16(attr.drgba_dy[c] >> 14))  # fmt: skip
        out.append(clamp_9bit(snapped >> 4))
    return out[0], out[1], out[2], out[3]


def stw_at(sp: Span, attr: Attributes, dx: int) -> tuple[int, int, int]:
    """S, T, W at the pixel as 32-bit 10.21 values, not centroid-corrected (OBSERVED:
    interpolation.h ``interpolate_stz``); their upper halves (``>> 16``) are s10.5."""
    d = attr.dstzw_dx
    return (s32(sp.stzw[0] + (d[0] & ~0x1F) * dx), s32(sp.stzw[1] + (d[1] & ~0x1F) * dx),
            s32(sp.stzw[3] + (d[3] & ~0x1F) * dx))  # fmt: skip


def stw_neighbours(stw, attr: Attributes, direction: int):
    """S, T, W one pixel along the span and one line down, for the LOD (OBSERVED:
    interpolation.h ``interpolate_stz``: the line step keeps only d/dy's bits above 15)."""
    d, e = attr.dstzw_dx, attr.dstzw_dy
    along = (s32(stw[0] + direction * (d[0] & ~0x1F)), s32(stw[1] + direction * (d[1] & ~0x1F)),
             s32(stw[2] + direction * (d[3] & ~0x1F)))  # fmt: skip
    down = (s32(stw[0] + (e[0] & ~0x7FFF)), s32(stw[1] + (e[1] & ~0x7FFF)),
            s32(stw[2] + (e[3] & ~0x7FFF)))  # fmt: skip
    return along, down


def z_at(sp: Span, attr: Attributes, dx: int, cov: int) -> int:
    """Z at the pixel, centroid-corrected, 18 bits (OBSERVED: interpolation.h)."""
    xoff, yoff = centroid(cov)
    z = s32(sp.stzw[2] + attr.dstzw_dx[2] * dx)
    snapped = z >> 10
    snapped <<= 2
    snapped += xoff * (attr.dstzw_dx[2] >> 10) + yoff * (attr.dstzw_dy[2] >> 10)
    return clamp_z(snapped >> 5)


#: the perspective divide's reciprocal table: 64 (base, slope) pairs, the slope times 4
#: (OBSERVED: parallel-rdp shaders/perspective.h ``perspective_table``; the same values
#: are the classic N64 divide table)
PERSPECTIVE_TABLE = (
    (0x4000, -252),
    (0x3F04, -244),
    (0x3E10, -238),
    (0x3D22, -230),
    (0x3C3C, -223),
    (0x3B5D, -218),
    (0x3A83, -210),
    (0x39B1, -205),
    (0x38E4, -200),
    (0x381C, -194),
    (0x375A, -189),
    (0x369D, -184),
    (0x35E5, -179),
    (0x3532, -175),
    (0x3483, -170),
    (0x33D9, -166),
    (0x3333, -162),
    (0x3291, -157),
    (0x31F4, -155),
    (0x3159, -150),
    (0x30C3, -147),
    (0x3030, -143),
    (0x2FA1, -140),
    (0x2F15, -137),
    (0x2E8C, -134),
    (0x2E06, -131),
    (0x2D83, -128),
    (0x2D03, -125),
    (0x2C86, -123),
    (0x2C0B, -120),
    (0x2B93, -117),
    (0x2B1E, -115),
    (0x2AAB, -113),
    (0x2A3A, -110),
    (0x29CC, -108),
    (0x2960, -106),
    (0x28F6, -104),
    (0x288E, -102),
    (0x2828, -100),
    (0x27C4, -98),
    (0x2762, -96),
    (0x2702, -94),
    (0x26A4, -92),
    (0x2648, -91),
    (0x25ED, -89),
    (0x2594, -87),
    (0x253D, -86),
    (0x24E7, -85),
    (0x2492, -83),
    (0x243F, -81),
    (0x23EE, -80),
    (0x239E, -79),
    (0x234F, -77),
    (0x2302, -76),
    (0x22B6, -74),
    (0x226C, -74),
    (0x2222, -72),
    (0x21DA, -71),
    (0x2193, -70),
    (0x214D, -69),
    (0x2108, -67),
    (0x20C5, -67),
    (0x2082, -65),
    (0x2041, -65),
)


def perspective_divide(s: int, t: int, w: int) -> tuple[int, int, bool]:
    """S and T divided by W (DOC: Pipeline: "Divides the (s,t) attributes of each pixel by
    the pixel's w attribute"), as the RDP approximates it (OBSERVED: perspective.h
    ``perspective_divide``): W normalised to 15 bits, a reciprocal from the table with
    linear interpolation on the low 8 bits, the product shifted back; out-of-range results
    saturate to 0x7FFF / -0x8000; W <= 0 gives 0x7FFF. Returns (s, t, overflow); the
    result is a 17-bit signed coordinate."""
    carry = w <= 0
    w &= 0x7FFF
    shift = min(14 - (w.bit_length() - 1), 14) if w else 14
    norm = (w << shift) & 0x3FFF
    base, slope = PERSPECTIVE_TABLE[norm >> 8]
    rcp = ((slope * 4 * (norm & 0xFF)) >> 10) + base
    overflow = False
    mask = ((1 << 30) - 1) & -((1 << 29) >> shift)
    out = []
    for v in (s, t):
        prod = s32(v * rcp)
        oob = prod & mask
        if shift != 14:
            prod = r = prod >> (13 - shift)
        else:
            r = s32(prod << 1)
        if oob and oob != mask:  # the sign is read from the shifted product (OBSERVED)
            r = 0x7FFF if not prod & (1 << 29) else -0x8000
            overflow = True
        out.append(r)
    if carry:
        out = [0x7FFF, 0x7FFF]
        overflow = True
    s_out = max(-0x10000, min(0xFFFF, out[0]))
    t_out = max(-0x10000, min(0xFFFF, out[1]))
    return s_out, t_out, overflow
