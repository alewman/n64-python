# SPDX-License-Identifier: MIT
"""Texture sampling for 1- and 2-cycle mode (M4b, clean-room rewrite of 2026-12-07): the
tile's coordinate shift, offset, clamp, mirror and mask; the texel fetch from TMEM for every
format and size, the TLUT; the filters (point, the 3-point bilinear, the mid-texel average,
the YUV step) and the LOD.

Evidence. n64brew "Reality Display Processor/Commands" (Set Tile, Set Other Modes, Set
Convert, Set Primitive Color, Load Block, Load Tile, Load TLUT) and "/Pipeline" (pinned
revisions, CC BY-SA 4.0, facts only, tier 3) give the stages and their order: shift, then
the tile's upper-left subtracted, then clamp, mirror and mask; four texels converted to
RGBA32; the 3-point or average filter; the YUV conversion matrix; TEX1 the next tile; the
LOD picking tiles by powers of two above min_level. The bits n64brew does not give were
found by probing parallel-rdp (MIT) as a black box (its source was not read) and are tagged
``OBSERVED (black box)``: fidelity to that implementation, not a console measurement.
"""

from __future__ import annotations

RGBA, YUV, CI, IA, INTENSITY = 0, 1, 2, 3, 4


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class TileView:
    """A tile descriptor as the sampler reads it (core.Tile's fields, DOC: Set Tile and Set
    Tile Size)."""

    __slots__ = ("fmt", "size", "line", "addr", "palette", "clamp_s", "mirror_s", "mask_s",
                 "shift_s", "clamp_t", "mirror_t", "mask_t", "shift_t", "sl", "tl", "sh",
                 "th")  # fmt: skip

    def __init__(self, tile) -> None:
        for name in TileView.__slots__:
            setattr(self, name, getattr(tile, name))


def shift_coord(coord: int, shift: int) -> int:
    """DOC (Set Tile): shift 1-10 shifts right, 11-15 shifts left by 16 - shift."""
    if shift == 0:
        return coord
    if shift <= 10:
        return coord >> shift
    return _s16(coord << (16 - shift))  # the coordinate stays 16 bits (OBSERVED (black box))


def clamp_and_shift(clamp: bool, coord: int, lo: int, hi: int, shift: int) -> int:
    """S or T (s10.5) for the tile: shifted, the tile's upper-left (u10.2) subtracted, then
    clamped when ``clamp`` (DOC: the order). OBSERVED (black box), point-sampled sweeps over
    fractional tile corners: below 0 it reads 0; at or past hi - lo (in quarter texels) it
    reads the whole texel (hi >> 2) - (lo >> 2), fraction 0."""
    v = shift_coord(_s16(coord), shift) - (lo << 3)
    if clamp:
        if v < 0:
            v = 0
        elif v >= (hi - lo) << 3:
            v = ((hi >> 2) - (lo >> 2)) << 5
    return v


def mask_coord(coord: int, mask: int, mirror: int) -> int:
    """DOC (Set Tile): mask keeps that many bits of the integer coordinate (0 keeps all);
    mirror flips every other repetition."""
    if not mask:
        return coord
    if mirror and (coord >> mask) & 1:
        coord = ~coord
    return coord & ((1 << mask) - 1)


def _expand5(v: int) -> int:
    v &= 31
    return (v << 3) | (v >> 2)


def rgba16(v: int) -> list[int]:
    """RGBA 5551 to RGBA32: each 5-bit channel as v << 3 | v >> 2, alpha 0 or 255 (DOC: all
    texels converted to RGBA32; the bit replication OBSERVED (black box))."""
    return [_expand5(v >> 11), _expand5(v >> 6), _expand5(v >> 1), 255 if v & 1 else 0]


def ia16(v: int) -> list[int]:
    i = v >> 8
    return [i, i, i, v & 0xFF]


class Sampler:
    """Texel reads from TMEM (4 KB, 64-bit words; texels packed by size; odd lines stored
    with their 32-bit words swapped, so a texel on an odd line is read at its byte address
    XOR 4: DOC, Load Block/Load Tile)."""

    def __init__(self, tmem: bytearray) -> None:
        self.tmem = tmem

    def _byte(self, addr: int) -> int:
        return self.tmem[addr & 0xFFF]

    def _half(self, addr: int) -> int:
        tmem = self.tmem
        addr &= 0xFFE
        return (tmem[addr] << 8) | tmem[addr + 1]

    def raw(self, tile: TileView, s: int, t: int):
        """The texel's bits at integer (s, t) (already masked): (value, size)."""
        size = tile.size
        base = tile.addr * 8 + t * tile.line * 8
        swap = 4 if t & 1 else 0
        if size == 0:
            a = base + (s >> 1)
            b = self._byte(a ^ swap)
            return (b >> 4) if not s & 1 else b & 0xF
        if size == 1:
            return self._byte((base + s) ^ swap)
        if size == 2:
            return self._half((base + 2 * s) ^ swap)
        # 32-bit: red-green in low TMEM, blue-alpha in the high half (Load Tile/Block split)
        a = ((base + 2 * s) ^ swap) & 0x7FF
        return (self._half(a) << 16) | self._half(a | 0x800)

    def yuv16(self, tile: TileView, s: int, t: int) -> list[int]:
        """A YUV texel (DOC: Set Tile's YUV format; Set Convert's matrix). OBSERVED (black
        box): the U-V pair shared by texels 2n and 2n + 1 is the 16-bit word at n in low
        TMEM, each byte with its top bit flipped; Y is the texel's byte in high TMEM; the
        texel reads (U, V, Y, Y)."""
        base = tile.addr * 8 + t * tile.line * 8
        swap = 4 if t & 1 else 0
        uv = self._half(((base + 2 * (s >> 1)) ^ swap) & 0x7FF)
        y = self.tmem[(((base + s) ^ swap) & 0x7FF) | 0x800]
        return [(uv >> 8) ^ 0x80, (uv & 0xFF) ^ 0x80, y, y]

    def texel(self, tile: TileView, s: int, t: int, tlut: bool = False, tlut_ia: bool = False):
        """The texel at integer (s, t) as [r, g, b, a] (DOC: formats; the expansions
        OBSERVED (black box))."""
        fmt, size = tile.fmt, tile.size
        v = self.raw(tile, s, t)
        if tlut:
            if size == 0:
                index = (tile.palette << 4) | v
            elif size == 1:
                index = v
            elif size == 2:
                index = v >> 8
            else:
                index = (v >> 24) & 0xFF
            entry = self._half(0x800 + index * 8)
            return ia16(entry) if tlut_ia else rgba16(entry)
        if size == 2:
            if fmt == IA:
                return ia16(v)
            if fmt == YUV:
                return self.yuv16(tile, s, t)
            return rgba16(v)
        if size == 3:
            return [(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF]
        if size == 1:
            if fmt == IA:
                i, a = (v >> 4) * 0x11, (v & 0xF) * 0x11
                return [i, i, i, a]
            return [v, v, v, v]
        if fmt == IA:
            i = ((v >> 1) << 5) | ((v >> 1) << 2) | ((v >> 1) >> 1)
            return [i, i, i, 255 if v & 1 else 0]
        if fmt == CI:
            # OBSERVED (black box): a CI4 texel read without a TLUT is its 8-bit index,
            # the tile's palette over the nibble, on every channel
            i = (tile.palette << 4) | v
            return [i, i, i, i]
        i = v * 0x11
        return [i, i, i, i]


def sample(smp: Sampler, tile: TileView, s: int, t: int, *, tlut: bool, tlut_ia: bool,
           bilinear: bool, mid_texel: bool, bilerp: bool, convert_one: bool, factors,
           prev) -> list[int]:
    """One cycle's texture sample at (s, t) (s10.5, already shifted, offset and clamped):
    point sampling takes the texel holding (s, t); bilinear takes the 2x2 footprint and
    filters it (DOC: 3-point, or the average at the footprint's centre with mid_texel)."""
    si, ti = s >> 5, t >> 5
    fs, ft = s & 31, t & 31
    s0 = mask_coord(si, tile.mask_s, tile.mirror_s)
    t0 = mask_coord(ti, tile.mask_t, tile.mirror_t)
    if not bilinear:
        tex = smp.texel(tile, s0, t0, tlut, tlut_ia)
        return tex if bilerp else convert(tex, factors)
    s1 = mask_coord(si + 1, tile.mask_s, tile.mirror_s)
    t1 = mask_coord(ti + 1, tile.mask_t, tile.mirror_t)
    t00 = smp.texel(tile, s0, t0, tlut, tlut_ia)
    t10 = smp.texel(tile, s1, t0, tlut, tlut_ia)
    t01 = smp.texel(tile, s0, t1, tlut, tlut_ia)
    t11 = smp.texel(tile, s1, t1, tlut, tlut_ia)
    if not bilerp:
        # the conversion step takes the 3-point filter's pivot texel, t00 in the upper-left
        # half of the footprint and t11 in the lower-right (OBSERVED (black box))
        return convert(t00 if fs + ft < 32 else t11, factors)
    if mid_texel and fs == 16 and ft == 16:
        out = [(t00[c] + t10[c] + t01[c] + t11[c] + 2) >> 2 for c in range(4)]
    elif fs + ft < 32:
        out = [t00[c] + ((fs * (t10[c] - t00[c]) + ft * (t01[c] - t00[c]) + 16) >> 5)
               for c in range(4)]  # fmt: skip
    else:
        out = [t11[c] + (((32 - fs) * (t01[c] - t11[c]) + (32 - ft) * (t10[c] - t11[c]) + 16)
                         >> 5) for c in range(4)]  # fmt: skip
    return out


def convert(texel, k) -> list[int]:
    """The filter's colour conversion when the cycle's bi_lerp is 0 (DOC: Set Convert: R = Y
    + K0 V, G = Y + K1 U + K2 V, B = Y + K3 U, A = Y). OBSERVED (black box), sweeps of every
    K and channel value and 65 random cases: U is the texel's first channel, V its second,
    Y its third; each term is ((2K + 1) * channel + 128) >> 8 (G's two terms in one sum),
    the result kept as 9 bits; the alpha is Y."""
    u, v, y = texel[0], texel[1], texel[2]
    r = y + (((2 * k[0] + 1) * v + 128) >> 8)
    g = y + (((2 * k[1] + 1) * u + (2 * k[2] + 1) * v + 128) >> 8)
    b = y + (((2 * k[3] + 1) * u + 128) >> 8)
    return [r & 0x1FF, g & 0x1FF, b & 0x1FF, y]


def lod_select(dec, base: int, max_level: int, lod: int):
    """The LOD (DOC: Set Primitive Color: tile N for LOD 32 * 2^(N - base), min_level
    bounding it from below; detail and sharpen). OBSERVED (black box), sweeps of the LOD,
    min_level, max level and the modes: the LOD (in s10.5, 32 a texel a pixel) is first
    raised to min_level (its low 5 bits); at 32 or more the level is floor(log2(lod)) - 5,
    TEX0 is base + level (+ 1 in detail mode) and TEX1 the next tile, the fraction (lod <<
    3 >> level) & 0xFF; at the triangle's maximum level both take the last tile and the
    fraction reads 0xFF. Below 32: TEX0 is the base tile, TEX1 the same tile, or the next
    in sharpen and detail mode; the fraction is 0, lod * 8 in detail mode, and lod * 8 -
    256 (as 9 bits) in sharpen mode. Returns (TEX0 tile, TEX1 tile, fraction)."""
    lod = max(min(lod, 0x7FFF), dec.min_level & 31)
    detail = 1 if dec.detail else 0
    if lod < 32:
        if dec.sharpen:
            frac = (lod * 8 - 256) & 0x1FF
        elif dec.detail:
            frac = lod * 8
        else:
            frac = 0
        nxt = 1 if (dec.sharpen or dec.detail) else 0
        return base & 7, (base + nxt) & 7, frac
    level = lod.bit_length() - 6
    if level >= max_level:
        t = (base + detail + max_level) & 7
        return t, t, 0xFF
    t0 = base + detail + level
    return t0 & 7, (t0 + 1) & 7, ((lod << 3) >> level) & 0xFF


__all__ = ["CI", "IA", "INTENSITY", "RGBA", "Sampler", "TileView", "YUV", "clamp_and_shift",
           "mask_coord", "sample"]  # fmt: skip
