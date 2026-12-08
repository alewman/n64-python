# SPDX-License-Identifier: MIT
"""The RDP's rasteriser for 1- and 2-cycle mode (M4b, clean-room rewrite of 2026-12-07):
the triangle words decoded, rectangles as triangles, the edge walker, coverage, the
attributes at each pixel and the perspective divide.

Evidence. The document is n64brew "Reality Display Processor/Commands", "/Pipeline" and
"Coverage Unit" (pinned revisions, CC BY-SA 4.0, facts only, tier 3): the word layouts and
fixed-point formats, the walk in quarter scanlines from YH, the edges swapping at YM, the
4x4 grid counted through the 0xA5A5 checkerboard, the attributes defined at (XH, floor(YH))
with their d/dx, d/de and d/dy, shade and depth corrected by the coverage, S and T divided
by W. Where n64brew gives no bits, every rule below was found by probing parallel-rdp
(Themaister, MIT) as a black box (command words and RDRAM in, RDRAM out, through
scripts/parallel_rdp/prdp_run.cpp; its source was not read) and is tagged ``OBSERVED (black
box)``: fidelity to that implementation, which its authors describe as bit-exact against
angrylion-rdp-plus; not a console measurement. The arithmetic here is written from those
observations, in this module's own terms; docs/provenance.md lists the probes.
"""

from __future__ import annotations

#: the 4x4 grid's sample bits kept by the checkerboard (DOC: Coverage Unit, 0xA5A5): bit
#: 4 * subline + column; even sublines keep columns 0 and 2, odd sublines 1 and 3
#: (OBSERVED (black box): one-subline triangles with a left edge swept across a pixel)
FULL_MASK = 0xA5A5

#: the walker's X: 15 fractional bits, 27 bits in all, two's complement, wrapping
#: (OBSERVED (black box): coverage of triangles with slopes up to 2^13 pixels a line)
X_BITS = 27
QUARTER = 1 << 13  # a quarter pixel in the walker's units


def sext(value: int, bits: int) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value >> (bits - 1) else value


def _wrap_x(x: int) -> int:
    return sext(x, X_BITS)


class Setup:
    """A triangle's edges (DOC: Fill Triangle words 0-3): ``lmajor`` (bit 55: the major
    edge XH on the left, spans walked left to right), ``level``, ``tile``; YL, YM, YH s11.2;
    XL, XH, XM s11.16 (28 bits: bits 59:32, OBSERVED (black box) that bits 63:60 are
    ignored); the slopes s13.16 (30 bits, the same)."""

    __slots__ = ("lmajor", "level", "tile", "yl", "ym", "yh", "xl", "xm", "xh", "dxl",
                 "dxm", "dxh")  # fmt: skip

    def __init__(self) -> None:
        self.lmajor = True
        self.level = self.tile = 0
        self.yl = self.ym = self.yh = 0
        self.xl = self.xm = self.xh = 0
        self.dxl = self.dxm = self.dxh = 0


def decode_edges(words: list[int], skip_xfrac: bool = False) -> Setup:
    """Words 0-3 of a triangle (DOC: Fill Triangle). ``skip_xfrac`` is accepted for the
    core's call and has no effect: every X keeps its fraction."""
    w0, w1, w2, w3 = words[0], words[1], words[2], words[3]
    st = Setup()
    st.lmajor = bool((w0 >> 55) & 1)
    st.level = (w0 >> 51) & 7
    st.tile = (w0 >> 48) & 7
    st.yl = sext(w0 >> 32, 14)
    st.ym = sext(w0 >> 16, 14)
    st.yh = sext(w0, 14)
    st.xl, st.dxl = sext(w1 >> 32, 28), sext(w1, 30)
    st.xh, st.dxh = sext(w2 >> 32, 28), sext(w2, 30)
    st.xm, st.dxm = sext(w3 >> 32, 28), sext(w3, 30)
    return st


class Attributes:
    """The interpolated attributes, each channel a (value, d/dx, d/de, d/dy) tuple of
    signed 32-bit values (DOC: shade s15.16, S/T/W s10.21, Z s15.16): ``rgba`` (four
    channels) or None, ``stw`` (S, T, W) or None, ``z`` or None."""

    __slots__ = ("rgba", "stw", "z")

    def __init__(self) -> None:
        self.rgba = None
        self.stw = None
        self.z = None


def _block(words: list[int], lanes: int) -> list[tuple[int, int, int, int]]:
    """An 8-word attribute block (DOC: the shade and texture suffixes): integer halves in
    words 0, 1, 4, 5 and fractions in 2, 3, 6, 7, one 16-bit lane a channel."""
    out = []
    for lane in range(lanes):
        sh = 48 - 16 * lane

        def full(hi: int, lo: int) -> int:
            return sext((((hi >> sh) & 0xFFFF) << 16) | ((lo >> sh) & 0xFFFF), 32)

        out.append((full(words[0], words[2]), full(words[1], words[3]),
                    full(words[4], words[6]), full(words[5], words[7])))  # fmt: skip
    return out


def decode_shade(attr: Attributes, words: list[int]) -> None:
    attr.rgba = _block(words, 4)


def decode_texture(attr: Attributes, words: list[int]) -> None:
    attr.stw = _block(words, 3)


def decode_depth(attr: Attributes, words: list[int]) -> None:
    """The Z suffix (DOC): z and dz/dx in word 0, dz/de and dz/dy in word 1."""
    w0, w1 = words[0], words[1]
    attr.z = (sext(w0 >> 32, 32), sext(w0, 32), sext(w1 >> 32, 32), sext(w1, 32))


def rectangle(xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip, _unused=False):
    """A rectangle in 1- or 2-cycle mode (DOC: Texture Rectangle and Fill Rectangle: "a
    left-major triangle where dxhdy = dxmdy = dxldy = 0, yl = ym = lry, yh = uly, xl = xm =
    lrx, xh = ulx"; corners u10.2). Its texture coordinates: S and T (s10.5) at the
    rectangle's origin widened to s10.21, the steps (s5.10) widened the same; S steps along
    X and T along Y, the flipped form the other way round (DOC). No shade, no Z."""
    st = Setup()
    st.lmajor = True
    st.tile = tile
    st.yh = yh
    st.yl = st.ym = yl
    st.xh = xh << 14
    st.xl = st.xm = xl << 14
    attr = Attributes()
    s21, t21 = s << 16, t << 16
    ds, dt = dsdx << 11, dtdy << 11
    if flip:
        attr.stw = [(s21, 0, ds, ds), (t21, dt, 0, 0), (0, 0, 0, 0)]
    else:
        attr.stw = [(s21, ds, 0, 0), (t21, 0, dt, dt), (0, 0, 0, 0)]
    return st, attr


# -- the edge walker -----------------------------------------------------------------------


class Line:
    """One scanline of a primitive: ``y``; ``n`` lines below floor(YH); ``x0`` and ``fr8``
    (the pixel and the 8-bit fraction of the major edge where the attributes start);
    ``off`` (the attributes start on the line's fourth quarter line); ``masks`` {x: 16-bit
    coverage mask} for the pixels with any covered sample; ``xa``..``xb`` the span, in the
    order the RDP walks it (``step`` +1 or -1)."""

    __slots__ = ("y", "n", "x0", "fr8", "off", "masks", "first", "last", "step")


def walk(st: Setup, scissor) -> list[Line]:
    """The primitive's lines (DOC: quarter scanlines from YH to YL, the minor edge XM above
    YM and XL from YM; the scissor, exclusive on the right and bottom in 1- and 2-cycle
    mode; field mode keeps the even or odd lines).

    The walker (OBSERVED (black box), probes of edges, coverage and attributes): each edge's
    X at quarter line q, in the walker's 15 fractional bits, is (X >> 1) + (dX >> 3) times
    the quarter lines from floor(YH) (from YM for XL), wrapped to 27 bits. A sample at
    quarter column c of pixel x is covered when left <= 4x + c < right (in quarter pixels,
    both edges in the walker's units) and it lies inside the scissor's quarter pixels on
    both axes (both edges subpixel: OBSERVED (black box), random scissors).

    The attributes start at the major edge of the line's first quarter line, or of its
    fourth when the major edge leans away from the span (left-major with dXH < 0, right-major
    with dXH > 0: ``off``): its pixel ``x0`` and the 8 fraction bits below it (OBSERVED
    (black box))."""
    sxh, syh, sxl, syl, field, odd = scissor
    yh, ym, yl = st.yh, st.ym, st.yl
    y0 = yh & ~3
    xh15, xm15, xl15 = st.xh >> 1, st.xm >> 1, st.xl >> 1
    dh3, dm3, dl3 = st.dxh >> 3, st.dxm >> 3, st.dxl >> 3
    lmajor = st.lmajor
    off = st.dxh < 0 if lmajor else st.dxh > 0
    first_q = max(yh, syh)
    last_q = min(yl, syl)  # exclusive
    lines: list[Line] = []
    if first_q >= last_q:
        return lines
    for y in range(first_q >> 2, ((last_q - 1) >> 2) + 1):
        if field and (y & 1) != odd:
            continue
        masks: dict[int, int] = {}
        for k in range(4):
            q = 4 * y + k
            if q < first_q or q >= last_q:
                continue
            major = _wrap_x(xh15 + dh3 * (q - y0))
            if q < ym:
                minor = _wrap_x(xm15 + dm3 * (q - y0))
            else:
                minor = _wrap_x(xl15 + dl3 * (q - ym))
            left, right = (major, minor) if lmajor else (minor, major)
            # quarter columns c with left <= c * QUARTER < right
            qa = max(-(-left // QUARTER), sxh)
            qb = min(-(-right // QUARTER), sxl)
            if qa < 0:
                qa = 0
            if (qa & 1) != (k & 1):
                qa += 1
            base = 4 * k
            for c in range(qa, qb, 2):
                x = c >> 2
                masks[x] = masks.get(x, 0) | (1 << (base + (c & 3)))
        if not masks:
            continue
        n = y - (yh >> 2)
        xa15 = _wrap_x(xh15 + dh3 * (4 * n + (3 if off else 0)))
        line = Line()
        line.y, line.n, line.off = y, n, off
        line.x0 = xa15 >> 15
        line.fr8 = (xa15 >> 7) & 0xFF
        line.masks = masks
        lo, hi = min(masks), max(masks)
        if lmajor:
            line.first, line.last, line.step = lo, hi, 1
        else:
            line.first, line.last, line.step = hi, lo, -1
        lines.append(line)
    return lines


def copy_spans(st: Setup, scissor) -> list[Line]:
    """A COPY- or FILL-mode triangle's lines (M4c): no coverage (DOC: Pipeline, Fill: "no
    coverage is computed"). OBSERVED (black box), probes of sloped, crossing and fractional
    edges and random scissors: of the line's quarter lines inside [YH, YL) and the
    scissor's rows, those whose major and minor X (the walker's, above) are in order at
    quarter-pixel resolution (X >> 13 in the walker's units) count; the line's pixels run
    from the floor of the leftmost major X to the floor of the rightmost minor X over them,
    both ends inclusive (an edge at exactly 22.0 draws pixel 22, as COPY and FILL
    rectangles' lower-right is inclusive, DOC), clipped to the scissor's columns by their
    integer parts, inclusive. Right-major lines mirror it, walked right to left. ``n``
    counts lines from floor(YH); ``masks`` is empty."""
    sxh, syh, sxl, syl, field, odd = scissor
    yh, ym, yl = st.yh, st.ym, st.yl
    y0 = yh & ~3
    xh15, xm15, xl15 = st.xh >> 1, st.xm >> 1, st.xl >> 1
    dh3, dm3, dl3 = st.dxh >> 3, st.dxm >> 3, st.dxl >> 3
    first_q, last_q = max(yh, syh), min(yl, syl)
    lines: list[Line] = []
    if first_q >= last_q:
        return lines
    for y in range(first_q >> 2, ((last_q - 1) >> 2) + 1):
        if field and (y & 1) != odd:
            continue
        majors, minors = [], []
        for k in range(4):
            q = 4 * y + k
            if q < first_q or q >= last_q:
                continue
            major = _wrap_x(xh15 + dh3 * (q - y0))
            if q < ym:
                minor = _wrap_x(xm15 + dm3 * (q - y0))
            else:
                minor = _wrap_x(xl15 + dl3 * (q - ym))
            major, minor = major >> 13, minor >> 13  # quarter pixels
            if (major <= minor) if st.lmajor else (major >= minor):
                majors.append(major)
                minors.append(minor)
        if not majors:
            continue
        # the scissor in quarter pixels, as COPY/FILL rectangles (core._rows_and_columns)
        if st.lmajor:
            lq, rq = min(majors), max(minors)
        else:
            lq, rq = min(minors), max(majors)
        qa = max(lq, sxh)
        if qa > rq or lq >= sxl:
            continue
        a, b = qa >> 2, min(rq, sxl) >> 2
        if st.lmajor:
            first, last, step = a, b, 1
        else:
            first, last, step = b, a, -1
        line = Line()
        line.y, line.n, line.off = y, y - (yh >> 2), False
        line.x0, line.fr8, line.masks = first, 0, {}
        line.first, line.last, line.step = first, last, step
        lines.append(line)
    return lines


def coverage(mask: int) -> int:
    """Covered samples, 0-8 (DOC: Coverage Unit; the mask holds only checkerboard bits)."""
    return bin(mask).count("1")


def first_sample(mask: int) -> tuple[int, int]:
    """The (subline, column) of the first covered sample, sublines first, columns left to
    right: where shade and Z are evaluated in a partly covered pixel (DOC: Pipeline, "RGBA
    and Depth Correction"; the sample's order OBSERVED (black box))."""
    b = (mask & -mask).bit_length() - 1
    return b >> 2, b & 3


# -- attributes at a pixel -------------------------------------------------------------------


def line_start(chan: tuple[int, int, int, int], line: Line) -> int:
    """A channel's value at pixel ``line.x0`` of the line (OBSERVED (black box), probes of
    shade, Z and S/T with gradients, threshold searches on the start value): the value
    stepped down the major edge, V + dV/de * n, kept with its low 9 bits dropped; the edge's
    fraction removed as ceil((dV/dx >> 9) * fr8 / 256) in the same units; on an ``off``
    line, three quarters of (dV/de - dV/dy) added (each >> 9) in the same floor; the sum
    then kept with its low 10 bits dropped."""
    v, dx, de, dy = chan
    e9 = (v + de * line.n) >> 9
    acc = -(dx >> 9) * line.fr8
    if line.off:
        acc += 192 * ((de >> 9) - (dy >> 9))
    return ((e9 + (acc >> 8)) >> 1) << 10


#: per channel kind: the bits dropped from d/dx for the step along the span, and the
#: granularity of the coverage correction (OBSERVED (black box)); Z keeps its whole step
#: (its low 3 bits are invisible at 18 bits: HYPOTHESIS for those)
STEP_DROP = {"shade": 5, "st": 5, "z": 0}
CORRECTION = {"shade": 14, "z": 10, "st": None}  # S, T, W are not corrected (DOC)


def at_pixel(chan, start: int, line: Line, x: int, mask: int, kind: str) -> int:
    """A channel's value at pixel ``x``: the line's start plus the stepped d/dx, plus, for
    shade and Z in a partly covered pixel, the move to its first covered sample: (dV/dx >>
    g) * column + (dV/dy >> g) * subline, in quarters, floored, kept at granularity g."""
    dx = chan[1]
    drop = STEP_DROP[kind]
    value = start + ((dx >> drop) << drop) * (x - line.x0)
    g = CORRECTION[kind]
    if g is not None and mask != FULL_MASK and mask:
        k, c = first_sample(mask)
        value += ((((dx >> g) * c) + ((chan[3] >> g) * k)) >> 2) << g
    return value


def shade_channel(value: int) -> int:
    """The shade a combiner input takes: bits 24:16 clamped as the combiner clamps, 0-255
    kept, 256-383 to 255, 384-511 to 0 (OBSERVED (black box): constant shades through
    (SHADE - 0) * PRIM, (PRIM - 0) * SHADE and D = SHADE: 300 reads as 255, 400 as 0, 513 as
    1)."""
    v = (value >> 16) & 0x1FF
    if v < 256:
        return v
    return 255 if v < 384 else 0


def depth_value(value: int) -> int:
    """The 18-bit depth of a pixel: bits 30:13 of the s15.16 value, 0 when bits 31:30 say
    negative, 0x3FFFF past the top (OBSERVED (black box): z of -5 << 13 writes 0, 0x40000 <<
    13 writes the largest code)."""
    value &= 0xFFFFFFFF
    top = value >> 30
    if top == 3:
        return 0
    if top == 2:
        return 0x3FFFF
    z = value >> 13
    return 0x3FFFF if z > 0x3FFFF else z


def depth_slope(chan) -> int:
    """A triangle's dz: ((|dz/dx| >> 16) + (|dz/dy| >> 16)) << 1, kept to 16 bits
    (OBSERVED (black box): the dz code read back through the blender's memory-coverage
    shift, 210 random gradients, and the stored code's upper bits, 200 more)."""
    v = ((abs(chan[1]) >> 16) + (abs(chan[3]) >> 16)) << 1
    return min(v, 0xFFFF)


# -- the perspective divide --------------------------------------------------------------------


def _reciprocal_table() -> list[int]:
    """The reciprocal's 65 knots, 2^20 / (64 + i), i = 0-64, rounded to nearest, entry 6 one
    lower (14979, not 14980). Measured, not copied: every knot and the straight lines
    between them were read off parallel-rdp run as a black box (OBSERVED (black box)), by
    sweeping W's top 16 bits over 0x1000-0x7FFF one step at a time with S and T at four
    values (49,152 samples, all reproduced); the formula is ours, fitted to that table."""
    table = [(2**21 + 64 + i) // (2 * (64 + i)) for i in range(65)]
    table[6] = 14979
    return table


RECIPROCAL = _reciprocal_table()


def perspective_divide(s16: int, t16: int, w16: int) -> tuple[int, int, bool]:
    """S and T (s10.5, the attributes' top 16 bits) divided by W (its top 16 bits, s1.15)
    (DOC: Pipeline, "Divides the (s,t) attributes of each pixel by the pixel's w").

    OBSERVED (black box): W of 0 or with bit 15 set gives 0x7FFF for both; otherwise W is
    normalised to 0x4000-0x7FFF (shift left by k), its next 6 bits pick a knot and the 8
    below interpolate to the next knot (floored), and the quotient is s * 4r >> (15 - k),
    clamped to s16. ``overflow`` says the result was clamped or W unusable."""
    w16 &= 0xFFFF
    if w16 == 0 or w16 & 0x8000:
        return 0x7FFF, 0x7FFF, True
    k = 0
    wn = w16
    while not wn & 0x4000:
        wn <<= 1
        k += 1
    i, f = (wn >> 8) & 63, wn & 0xFF
    r = RECIPROCAL[i] + ((-(RECIPROCAL[i] - RECIPROCAL[i + 1]) * f) >> 8)
    over = False
    out = []
    for v in (s16, t16):
        q = (sext(v, 16) * 4 * r) >> (15 - k)
        if q > 0x7FFF:
            q, over = 0x7FFF, True
        elif q < -0x8000:
            q, over = -0x8000, True
        out.append(q)
    return out[0], out[1], over


__all__ = ["Attributes", "Line", "Setup", "coverage", "decode_depth", "decode_edges",
           "decode_shade", "decode_texture", "perspective_divide", "rectangle", "walk"]  # fmt: skip
