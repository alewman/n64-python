# SPDX-License-Identifier: MIT
"""Texture sampling in 1- and 2-cycle mode (M4b): the tile's shift, clamp, mirror and mask,
four texels fetched from TMEM and expanded to RGBA, the filters (point, 3-point bilinear,
the average of four at the mid texel), the YUV conversion step, the TLUT, the LOD.

Sources: n64brew "Reality Display Processor/Pipeline" (the order: perspective, shift, tile
offset, clamp/mirror/mask, sample four texels, filter), "/Commands" (Set Tile, Set Other
Modes: sample_type, mid_texel, bi_lerp, convert_one, tlut; Set Convert; Set Primitive
Color's min_level) (pinned revisions, CC BY-SA 4.0, facts only, tier 3): DOC. The
arithmetic n64brew leaves open was read from parallel-rdp (MIT, Copyright (c) 2020
Themaister, tier 5, notice in NOTICE.md) ``shaders/texture.h``; tagged OBSERVED with the
function; fidelity to that implementation, not to a console.

A texel is a list [r, g, b, a] of small signed integers (9 bits after the YUV step).
TMEM is the core's 4 KB ``bytearray`` in big-endian order (core.py): logical byte b is
``tmem[b]``; a 16-bit element e is bytes 2e and 2e + 1.
"""

from __future__ import annotations

from .raster import sext

RGBA, YUV, CI, IA, INTENSITY = 0, 1, 2, 3, 4  # DOC: Set Tile's formats


class TileView:
    """What sampling needs from a tile descriptor (core.Tile), with the implied clamp: a
    mask of 0 clamps whatever the clamp bit says, and masks above 10 act as 10 (OBSERVED:
    rdp_device.cpp ``op_set_tile``, lines 581-589; DOC: "if disabled, coordinates are
    brought into the tile range by wrapping based on the mask value")."""

    __slots__ = ("fmt", "size", "offset", "stride", "palette", "clamp_s", "clamp_t",
                 "mirror_s", "mirror_t", "mask_s", "mask_t", "shift_s", "shift_t",
                 "sl", "tl", "sh", "th")  # fmt: skip

    def __init__(self, tile) -> None:
        self.fmt = tile.fmt if tile.fmt < 4 else INTENSITY  # DOC: "Intensity (I) || 4+"
        self.size = tile.size
        self.offset = tile.addr * 8
        self.stride = tile.line * 8
        self.palette = tile.palette
        self.mask_s = min(tile.mask_s, 10)
        self.mask_t = min(tile.mask_t, 10)
        self.clamp_s = bool(tile.clamp_s) or tile.mask_s == 0
        self.clamp_t = bool(tile.clamp_t) or tile.mask_t == 0
        self.mirror_s, self.mirror_t = tile.mirror_s, tile.mirror_t
        self.shift_s, self.shift_t = tile.shift_s, tile.shift_t
        self.sl, self.tl, self.sh, self.th = tile.sl, tile.tl, tile.sh, tile.th


def clamp_and_shift(clamp: bool, coord: int, lo: int, hi: int, shift: int) -> int:
    """One coordinate (s10.5, 17 bits from the divide) to the tile: clamped to 16 bits, the
    tile's shift (DOC: 1-10 right, 11-15 left by 16 - shift), then the tile's upper-left
    corner subtracted (DOC: "between shift and clamp"); with clamping, past the lower-right
    corner gives the tile's width (whole texels), below the corner gives 0 (OBSERVED:
    texture.h ``clamp_and_shift_coord``). ``lo``/``hi`` are the tile size's u10.2."""
    coord = max(-0x8000, min(0x7FFF, coord))
    if shift < 11:
        coord >>= shift
    else:
        coord = sext(coord << (16 - shift), 16)
    if clamp:
        if (coord >> 3) >= hi:
            return (((hi >> 2) - (lo >> 2)) & 0x3FF) << 5
        return max(coord - (lo << 3), 0)
    return coord - (lo << 3)


def mask_coord(coord: int, mask: int, mirror: int) -> int:
    """Mirror and mask (DOC: Set Tile: mask keeps that many bits of the integer coordinate,
    mirror flips the axis when the bit above them is set)."""
    if mask:
        if mirror and coord & (1 << mask):
            coord ^= (1 << mask) - 1
        coord &= (1 << mask) - 1
    return coord


def rgba16(word: int) -> list[int]:
    """RGBA 5551 to 8-bit channels: each 5-bit value v becomes v << 3 | v >> 2; alpha is
    0 or 255 (OBSERVED: texture.h ``convert_rgba16``)."""
    r, g, b = (word >> 11) & 31, (word >> 6) & 31, (word >> 1) & 31
    return [(r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2), 255 if word & 1 else 0]


def ia16(word: int) -> list[int]:
    """IA 88: intensity to r, g, b, alpha to a (DOC: tlut_type IA16)."""
    i = word >> 8
    return [i, i, i, word & 0xFF]


class Sampler:
    """The texel fetch from TMEM (``tmem``) for one tile."""

    def __init__(self, tmem: bytearray) -> None:
        self.tmem = tmem

    def _u16(self, element: int) -> int:
        t = self.tmem
        return (t[2 * element] << 8) | t[2 * element + 1]

    def texel(self, tile: TileView, s: int, t: int) -> list[int]:
        """One texel without a TLUT, by the tile's format and size (OBSERVED: texture.h,
        the ``sample_texel_*`` functions: odd lines read with their 32-bit words swapped,
        i.e. the byte address XOR 4 (DOC: Load Block's swap); 4-bit texels high nibble
        first; RGBA 4-bit and 8-bit and I read as intensity in all four channels; CI
        without a TLUT gives its index (with the palette for 4-bit); IA 4-bit is I3A1, IA
        8-bit I4A4; 16-bit CI, I and 32-bit IA, CI, I give the 16-bit word's bytes as
        (hi, lo, hi, lo); 32-bit RGBA reads red-green from low TMEM and blue-alpha from
        the same element in high TMEM; YUV: ``yuv`` below)."""
        fmt, size = tile.fmt, tile.size
        row = tile.offset + tile.stride * t
        swap = (t & 1) << 2
        tmem = self.tmem
        if size == 0:
            b = tmem[((row + (s >> 1)) & 0xFFF) ^ swap]
            v = (b >> 4) if not s & 1 else b & 0xF
            if fmt == CI:
                v |= tile.palette << 4
                return [v, v, v, v]
            if fmt == IA:
                i = v & 0xE
                i = (i << 4) | (i << 1) | (i >> 2)
                return [i, i, i, 255 if v & 1 else 0]
            if fmt == YUV:
                return self.yuv(tile, s, t, s >> 1)
            v |= v << 4
            return [v, v, v, v]
        if size == 1:
            if fmt == YUV:
                return self.yuv(tile, s, t, s >> 1)
            v = tmem[((row + s) & 0xFFF) ^ swap]
            if fmt == IA:
                i, a = v >> 4, v & 0xF
                return [i | (i << 4), i | (i << 4), i | (i << 4), a | (a << 4)]
            return [v, v, v, v]
        if fmt == YUV:
            return self.yuv(tile, s, t, s >> 1)
        if size == 2 and fmt in (RGBA, IA):
            w = self._u16((((row + 2 * s) & 0xFFF) >> 1) ^ (swap >> 1))
            return rgba16(w) if fmt == RGBA else ia16(w)
        if size == 3 and fmt == RGBA:
            e = (((row + 2 * s) & 0x7FF) >> 1) ^ (swap >> 1)
            lo, hi = self._u16(e), self._u16(e | 0x400)
            return [lo >> 8, lo & 0xFF, hi >> 8, hi & 0xFF]
        w = self._u16((((row + 2 * s) & 0xFFF) >> 1) ^ (swap >> 1))
        return [w >> 8, w & 0xFF, w >> 8, w & 0xFF]

    def yuv(self, tile: TileView, s: int, t: int, chroma_x: int) -> list[int]:
        """A YUV texel: luma from high TMEM, U and V from the 16-bit element of the texel
        pair in low TMEM (OBSERVED: texture.h ``sample_texel_yuv16``; only 16-bit YUV is
        meaningful there); returns [U - 128, V - 128, Y, Y]."""
        row = tile.offset + tile.stride * t
        swap = (t & 1) << 2
        luma = self.tmem[(((row + s) & 0x7FF) ^ swap) | 0x800]
        chroma = self._u16((((row + 2 * chroma_x) & 0x7FF) >> 1) ^ (swap >> 1))
        return [(chroma >> 8) - 0x80, (chroma & 0xFF) - 0x80, luma, luma]

    def tlut_texel(
        self, tile: TileView, s: int, t: int, copy: int, upper: bool, ia: bool
    ) -> list[int]:
        """A texel through the TLUT (DOC: the index from low TMEM, the entry from high
        TMEM, each entry stored four times; tlut_type RGBA16 or IA16). The index: a 4-bit
        texel with the tile's palette as its upper nibble, an 8-bit texel, or the upper
        byte of a 16- or 32-bit texel's element (OBSERVED: texture.h ``sample_texel_ci*_
        tlut``, addresses masked to low TMEM). Each of the four texels of a bilinear
        footprint reads its own copy of the entry, and in the upper triangle of the
        footprint the copies are read in the other bank order (OBSERVED: the copy number
        XOR 3)."""
        row = tile.offset + tile.stride * t
        swap = (t & 1) << 2
        tmem = self.tmem
        size = tile.size
        if size == 0:
            b = tmem[((row + (s >> 1)) & 0x7FF) ^ swap]
            index = ((b >> 4) if not s & 1 else b & 0xF) | (tile.palette << 4)
        elif size == 1:
            index = tmem[((row + s) & 0x7FF) ^ swap]
        else:
            index = self._u16((((row + 2 * s) & 0x7FF) >> 1) ^ (swap >> 1)) >> 8
        entry = ((index << 2) | copy) ^ (3 if upper else 0)
        word = self._u16(0x400 | (entry & 0x3FF))
        return ia16(word) if ia else rgba16(word)


def convert(texel: list[int], factors: tuple[int, int, int, int]) -> list[int]:
    """The texture filter's YUV-to-RGB step (DOC: Set Convert: R = Y + K0 V, G = Y + K1 U +
    K2 V, B = Y + K3 U), with 9-bit sign-extended inputs, rounding by 0x80 and the factors
    stored as 2K + 1 (OBSERVED: texture.h ``texture_convert_factors``; rdp_renderer.cpp
    ``set_convert``). Applied to every texel when bi_lerp for the cycle is 0 (DOC:
    "Either YUV to RGB conversion (0) or bilinear filter (1)")."""
    u, v, y = sext(texel[0], 9), sext(texel[1], 9), sext(texel[2], 9)
    k0, k1, k2, k3 = factors
    return [y + ((k0 * v + 0x80) >> 8), y + ((k1 * u + k2 * v + 0x80) >> 8),
            y + ((k3 * u + 0x80) >> 8), y]  # fmt: skip


def sample(
    sampler: Sampler,
    tile: TileView,
    s: int,
    t: int,
    *,
    tlut: bool,
    tlut_ia: bool,
    bilinear: bool,
    mid_texel: bool,
    bilerp: bool,
    convert_one: bool,
    factors,
    prev: list[int] | None,
) -> list[int]:
    """One texture cycle (DOC: Pipeline: four texels sampled, combined by the filter).

    s and t are s10.5 after the divide. The fraction (5 bits) is kept for bilinear
    sampling and for any TLUT; the footprint is the texel (s0, t0), its right and lower
    neighbours, and (s1, t1). The filter is the **3-point** one (DOC: mid_texel 0 is
    "3-point"): in the upper-left triangle of the footprint (fs + ft < 1) the result is
    t00 + fs (t10 - t00) + ft (t01 - t00); in the lower-right one it is pivoted on t11
    with the complementary fractions; rounding by 1/2 in 1/32 units. With ``mid_texel``
    (DOC: "average mode") and the fraction at exactly (1/2, 1/2) the four texels are
    averaged. Without a bilinear filter the texel is t00 (point), and when the cycle's
    bi_lerp bit is 0 the result goes through the conversion step instead of the filter.
    The T coordinate keeps 8 bits (OBSERVED: texture.h ``sample_texture``, "very specific
    weird logic"). A TLUT without bilinear sampling samples the four TLUT banks of t00
    (OBSERVED). ``convert_one`` with bilinear sampling in the second cycle uses the first
    cycle's texel as dynamic factors (OBSERVED; DOC names the mode only)."""
    s = clamp_and_shift(tile.clamp_s, s, tile.sl, tile.sh, tile.shift_s)
    t = clamp_and_shift(tile.clamp_t, t, tile.tl, tile.th, tile.shift_t)
    fs, ft = (s & 31, t & 31) if (bilinear or tlut) else (0, 0)
    s >>= 5
    t >>= 5
    s0 = mask_coord(s, tile.mask_s, tile.mirror_s)
    t0 = mask_coord(t, tile.mask_t, tile.mirror_t)
    s1 = mask_coord(s + 1, tile.mask_s, tile.mirror_s)
    t1 = mask_coord(t + 1, tile.mask_t, tile.mirror_t)
    tdiff = max(t1 - t0, -255)
    t1 = (t0 & 0xFF) + tdiff
    t0 &= 0xFF
    sum_frac = fs + ft
    mid = mid_texel and bilerp and fs == 16 and ft == 16
    upper_lut = sum_frac >= 32
    if mid:
        sum_frac = 0
    upper = sum_frac >= 32
    yuv = tile.fmt == YUV
    t11 = None
    t10 = t01 = None
    if tlut:
        if not bilinear:
            s1, t1 = s0, t0
        bs, bt = (s1, t1) if upper else (s0, t0)
        if not bilinear:
            bs, bt = s0, t0
        tb = sampler.tlut_texel(tile, bs, bt, 3 if upper else 0, upper_lut, tlut_ia)
        if bilerp:
            t10 = sampler.tlut_texel(tile, s1, t0, 1, upper_lut, tlut_ia)
            t01 = sampler.tlut_texel(tile, s0, t1, 2, upper_lut, tlut_ia)
        if mid:
            t11 = sampler.tlut_texel(tile, s1, t1, 3, upper_lut, tlut_ia)
    elif yuv:
        cx0 = s0 >> 1
        cx1 = (s1 + (s1 - s0)) >> 1
        tb = sampler.yuv(tile, s0, t0, cx0)
        if bilinear:
            t10 = sampler.yuv(tile, s1, t0, cx1)
            t01 = sampler.yuv(tile, s0, t1, cx0)
            t11 = sampler.yuv(tile, s1, t1, cx1)
    else:
        bs, bt = (s1, t1) if upper else (s0, t0)
        tb = sampler.texel(tile, bs, bt)
        if bilinear:
            t10 = sampler.texel(tile, s1, t0)
            t01 = sampler.texel(tile, s0, t1)
        if mid:
            t11 = sampler.texel(tile, s1, t1)

    if convert_one:  # the second cycle's dynamic conversion (OBSERVED)
        p = [sext(c, 9) for c in prev]
        if not bilinear:
            return [p[2]] * 4
        chroma_frac = ((s0 & 1) << 4) | (fs >> 1)
        mid_rg = (mid_texel and chroma_frac == 16 and ft == 16) if yuv else mid
        upper_rg = ((chroma_frac + ft) >= 32 and not mid_rg) if yuv else upper
        out = [0, 0, 0, 0]
        for lo_c, up, m in ((0, upper_rg, mid_rg), (2, upper, mid)):
            fa, fb = (p[1], p[0]) if up else (p[0], p[1])
            for c in (lo_c, lo_c + 1):
                if m:
                    v = fa * (t01[c] - t11[c]) + fb * (t10[c] - t11[c]) + ((tb[c] - t11[c]) << 6)
                else:
                    base = t11[c] if (up and yuv) else tb[c]
                    v = fa * (t10[c] - base) + fb * (t01[c] - base)
                out[c] = ((v + 0x80) >> 8) + p[2]
        return out

    if yuv and bilinear:
        if bilerp:
            chroma_frac = ((s0 & 1) << 4) | (fs >> 1)
            mid_c = mid_texel and chroma_frac == 16 and ft == 16
            out = [0, 0, 0, 0]
            for chans, fx, fy, m in (((0, 1), chroma_frac, ft, mid_c), ((2, 3), fs, ft, mid)):
                for c in chans:
                    if m:
                        out[c] = (tb[c] + t10[c] + t11[c] + t01[c] + 2) >> 2
                    else:
                        out[c] = _three_point(tb[c], t10[c], t01[c], t11[c], fx, fy)
            acc = out
        else:
            luma = t11 if fs + ft >= 32 else tb
            chroma = t11 if ((((s0 & 1) << 4) | (fs >> 1)) + ft) >= 32 else tb
            acc = [chroma[0], chroma[1], luma[2], luma[3]]
    elif yuv:
        acc = tb
    elif mid:
        acc = [(tb[c] + t01[c] + t10[c] + t11[c] + 2) >> 2 for c in range(4)]
    elif bilerp and (bilinear or tlut):
        if sum_frac >= 32:  # the lower-right triangle of the footprint: pivot on t11
            fx, fy = 32 - ft, 32 - fs
        else:
            fx, fy = fs, ft
        acc = [tb[c] + (((t10[c] - tb[c]) * fx + (t01[c] - tb[c]) * fy + 0x10) >> 5)
               for c in range(4)]  # fmt: skip
    else:
        acc = tb
    if not bilerp:
        acc = convert(acc, factors)
    return acc


def _three_point(t00: int, t10: int, t01: int, t11: int, fs: int, ft: int) -> int:
    if fs + ft >= 32:
        base, fx, fy = t11, 32 - ft, 32 - fs
    else:
        base, fx, fy = t00, fs, ft
    return base + (((t10 - base) * fx + (t01 - base) * fy + 0x10) >> 5)


def lod(
    st,
    st_dx,
    st_dy,
    overflow: bool,
    max_level: int,
    min_lod: int,
    tex_lod: bool,
    sharpen: bool,
    detail: bool,
    tile0: int,
):
    """The level of detail (DOC: Set Primitive Color: "L = 32 * 2^(N - T_base)"; min_level
    bounds it; Set Other Modes: tex_lod_en, sharpen_tex_en, detail_tex_en): the larger of
    the pixel's S/T steps along the span and down a line picks the tile and the fraction
    (OBSERVED: texture.h ``compute_lod_2cycle``). Returns (tile0, tile1, lod_frac)."""
    magnify = distant = False
    offset = 0
    if overflow:
        distant = True
        frac = 0xFF
    else:
        dxs, dxt = st_dx[0] - st[0], st_dx[1] - st[1]
        dys, dyt = st_dy[0] - st[0], st_dy[1] - st[1]
        d = max(v ^ (v >> 31) if v >= 0 else ~v for v in (dxs, dxt, dys, dyt))
        if d >= 0x4000:
            distant = True
            frac = 0xFF
            offset = max_level
        elif d < 32:
            distant = max_level == 0
            magnify = True
            if not sharpen and not detail:
                frac = 0xFF if distant else 0
            else:
                frac = (max(min_lod, d) << 3) + (-0x100 if sharpen else 0)
        else:
            base = max((d >> 5).bit_length() - 1, 0)
            distant = base >= max_level
            if distant and not sharpen and not detail:
                frac = 0xFF
            else:
                frac = ((d << 3) >> base) & 0xFF
                offset = base
    tile1 = (tile0 + 1) & 7
    if tex_lod:
        if distant:
            offset = max_level
        if not detail:
            tile0 = (tile0 + offset) & 7
            tile1 = tile0 if (distant or (not sharpen and magnify)) else (tile0 + 1) & 7
        else:
            tile1 = (tile0 + offset + (1 if (distant or magnify) else 2)) & 7
            tile0 = (tile0 + offset + (0 if magnify else 1)) & 7
    return tile0, tile1, sext(frac, 16)
