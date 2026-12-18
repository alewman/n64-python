# SPDX-License-Identifier: MIT
"""The per-pixel units of 1- and 2-cycle mode (M4b, clean-room rewrite of 2026-12-07): the
colour combiner, the alpha fixups, the dither matrices, the blender, the coverage write, Z
compression and the depth test.

Evidence. n64brew "Reality Display Processor/Commands" (Set Combine Mode, Set Other Modes,
Set Primitive Depth, Set Convert, Set Key) and "/Pipeline" (pinned revisions, CC BY-SA 4.0,
facts only, tier 3) give the equations, the inputs and their order: (A - B) * C + D with the
1 input valued 256 and 256-383 saturating, 384-511 overflowing; the dither matrices; the
blender's p * a + m * b, divided by a + b on anti-aliased edges, alphas reduced to their top
5 bits; the coverage modes; the Z modes; Z as 18 bits stored in a 14-bit floating form with
a 4-bit dz. Bits n64brew does not give were found by probing parallel-rdp (MIT) as a black
box (its source was not read): tagged ``OBSERVED (black box)``, fidelity to that
implementation, not a console measurement.
"""

from __future__ import annotations

#: Set Combine Mode's fields: (shift, width) (DOC)
COMBINE_FIELDS = {
    "rgb_a0": (52, 4), "rgb_c0": (47, 5), "alpha_a0": (44, 3), "alpha_c0": (41, 3),
    "rgb_a1": (37, 4), "rgb_c1": (32, 5), "rgb_b0": (28, 4), "rgb_b1": (24, 4),
    "alpha_a1": (21, 3), "alpha_c1": (18, 3), "rgb_d0": (15, 3), "alpha_b0": (12, 3),
    "alpha_d0": (9, 3), "rgb_d1": (6, 3), "alpha_b1": (3, 3), "alpha_d1": (0, 3),
}  # fmt: skip


def combine_fields(word: int, cycle: int) -> tuple[int, int, int, int, int, int, int, int]:
    """One cycle's selectors: (rgb a, b, c, d, alpha a, b, c, d)."""
    out = []
    for name in ("rgb_a", "rgb_b", "rgb_c", "rgb_d", "alpha_a", "alpha_b", "alpha_c", "alpha_d"):
        shift, width = COMBINE_FIELDS[f"{name}{cycle}"]
        out.append((word >> shift) & ((1 << width) - 1))
    return tuple(out)


def sext9(v: int) -> int:
    """A 9-bit value as a C input reads it: two's complement (DOC: "sign-extension
    properties differ between the A,B,D and C inputs"; OBSERVED (black box): K5)."""
    v &= 0x1FF
    return v - 0x200 if v & 0x100 else v


def ext_abd(v: int) -> int:
    """A 9-bit value as an A, B or D input reads it: 0-383 positive, 384-511 negative, the
    split the combiner's clamp makes (OBSERVED (black box): (ONE - K4) * PRIM_ALPHA and
    (PRIM - K4) * PRIM_ALPHA swept over every K4)."""
    v &= 0x1FF
    return v - 0x200 if v >= 0x180 else v


def clamp9(v: int) -> int:
    """The combiner's last-cycle clamp (DOC): 0-255 kept, 256-383 saturate to 255, 384-511
    (negative as 9 bits) give 0."""
    v &= 0x1FF
    if v < 256:
        return v
    return 255 if v < 384 else 0


def combine(a: int, b: int, c: int, d: int) -> int:
    """(A - B) * C + D (DOC), rounded: ((A - B) * C + D * 256 + 128) >> 8, the result kept
    as 9 bits (OBSERVED (black box)); the inputs are integers (pipeline.py)."""
    return (((a - b) * c + (d << 8) + 0x80) >> 8) & 0x1FF


# -- dither ---------------------------------------------------------------------------------

#: DOC (Set Other Modes): the 4x4 matrices, indexed [y & 3][x & 3]
MAGIC_SQUARE = ((0, 6, 1, 7), (4, 2, 5, 3), (3, 5, 2, 4), (7, 1, 6, 0))
BAYER = ((0, 4, 1, 5), (4, 0, 5, 1), (3, 7, 2, 6), (7, 3, 6, 2))


# -- the noise source ----------------------------------------------------------------------------

#: The RDP's noise: three linear feedback shift registers, each giving one bit a clock cycle,
#: (degree, the exponents of the polynomial's lower terms). DOC: n64brew "Set Combine Mode"
#: (NOISE "a 9-bit value whose top 3 bits are random, while the bottom 6 are fixed to
#: 0b100000") and the study it links, Thar0/RDP-Noise's README (read 2026-12-10; found from
#: console captures of NOISE in 1-cycle mode, one LFSR step a pixel, a new line costing a
#: step): a(x) = x^29 + x^2 + 1, b(x) = x^28 + x^3 + 1, c(x) = x^27 + x^5 + x^2 + x + 1, the
#: bits a, b, c of "abc100000". HYPOTHESIS: their phase (each starts all ones at the RDP's
#: cycle 0 and steps with the RDP's cycles of work, ``RDPCore.now``, so a pixel's noise is a
#: function of the cycle it enters at), which way each sequence runs, and that the noise
#: dithers draw on the same three bits (n64brew says only "random noise"). No detector can
#: match these bits dot for dot (ares draws its own); judged by their statistics.
LFSRS = ((29, (2, 0)), (28, (3, 0)), (27, (5, 2, 1, 0)))


class _Lfsr:
    """One register's bit at any cycle: s[n + deg] is the XOR of s[n + k] over the lower
    exponents k, s[0 .. deg - 1] all ones. Steps forward from the last cycle asked
    (``chunk`` bits at a time) and jumps (x^n mod the polynomial) when asked further back or
    far ahead: a pure function of the cycle, so nothing here is console state."""

    __slots__ = ("deg", "taps", "poly", "chunk", "pos", "state")

    def __init__(self, deg: int, taps: tuple[int, ...]) -> None:
        self.deg, self.taps = deg, taps
        self.poly = (1 << deg) | sum(1 << t for t in taps)
        self.chunk = deg - max(taps)
        self.pos, self.state = 0, (1 << deg) - 1

    def _mulmod(self, a: int, b: int) -> int:
        product = 0
        while b:
            if b & 1:
                product ^= a
            a <<= 1
            b >>= 1
        deg, poly = self.deg, self.poly
        for bit in range(product.bit_length() - 1, deg - 1, -1):
            if (product >> bit) & 1:
                product ^= poly << (bit - deg)
        return product

    def _jump(self, n: int) -> None:
        r, base, e = 1, 2, n  # x^n mod the polynomial
        while e:
            if e & 1:
                r = self._mulmod(r, base)
            base = self._mulmod(base, base)
            e >>= 1
        deg, poly, seed, state = self.deg, self.poly, (1 << self.deg) - 1, 0
        for i in range(deg):  # s[n + i] = the parity of (x^(n + i) mod p) & s[0 .. deg - 1]
            state |= (bin(r & seed).count("1") & 1) << i
            r <<= 1
            if (r >> deg) & 1:
                r ^= poly
        self.pos, self.state = n, state

    def bit(self, n: int) -> int:
        if n < self.pos or n - self.pos > 1 << 16:
            self._jump(n)
        deg, taps, state = self.deg, self.taps, self.state
        left = n - self.pos
        while left:
            k = min(left, self.chunk)
            new = 0
            for t in taps:
                new ^= state >> t
            state = (state >> k) | ((new & ((1 << k) - 1)) << (deg - k))
            left -= k
        self.pos, self.state = n, state
        return state & 1


_NOISE = tuple(_Lfsr(deg, taps) for deg, taps in LFSRS)


def noise_bits(cycle: int) -> int:
    """The three noise bits a, b, c (as a << 2 | b << 1 | c) of the RDP's cycle ``cycle``."""
    a, b, c = _NOISE
    return (a.bit(cycle) << 2) | (b.bit(cycle) << 1) | c.bit(cycle)


def noise_input(cycle: int) -> int:
    """The combiner's NOISE input at ``cycle``: abc100000 (DOC)."""
    return (noise_bits(cycle) << 6) | 0x20


def noise_threshold(cycle: int) -> int:
    """The alpha compare's random threshold with dither_alpha_en (DOC: Set Other Modes,
    "0 blend color register alpha, 1 random"): an 8-bit value, uniform. OBSERVED (ares
    v148, ``validation/rdp_probe.py --family alphacmp``): a flat alpha A passes on (A + 1)
    of 256 dots in every cell, 1- and 2-cycle, whatever the alpha dither, so the threshold
    is uniform over 0-255 and compared as ``alpha >= threshold``. HYPOTHESIS: that it is
    the noise bits a, b, c of the pixel's cycle and the two after (abc abc ab, from the
    registers' contents: s[cycle], s[cycle + 1], s[cycle + 2]); no capture or detector
    shares our bits. One register's eight bits alone were tried first: a pixel's threshold
    is then its neighbour's shifted by one bit, and the counts of a flat cell spread
    1.6 times wider than ares's (rdp_probe.py seed 1)."""
    t = 0
    for reg in _NOISE:
        reg.bit(cycle)
    sa, sb, sc = (reg.state for reg in _NOISE)
    for k in range(3):
        t = (t << 3) | ((sa >> k) & 1) << 2 | ((sb >> k) & 1) << 1 | ((sc >> k) & 1)
    return t >> 1


def noise_dither(cycle: int) -> tuple[int, int, int]:
    """The noise dither's three values, red, green, blue (DOC: "the random sample is
    different per color channel"): abc, bca and cab (HYPOTHESIS: three registers give three
    bits a cycle; the channels take them in turn)."""
    v = noise_bits(cycle)
    return v, ((v << 1) | (v >> 2)) & 7, ((v << 2) | (v >> 1)) & 7


# -- Z ------------------------------------------------------------------------------------------

#: the 14-bit Z format: exponent = the leading ones of the 18-bit Z (up to 7), mantissa the
#: next 11 bits (DOC: 18-bit depth stored compressed; the layout OBSERVED (black box): Z
#: 0x3F900 is stored as 0x3900, 0x100 as 0x4, 0x20000 as 0x800)
Z_BASE = (0x00000, 0x20000, 0x30000, 0x38000, 0x3C000, 0x3E000, 0x3F000, 0x3F800)
Z_SHIFT = (6, 5, 4, 3, 2, 1, 0, 0)


def z_compress(z: int) -> int:
    z &= 0x3FFFF
    e = 0
    while e < 7 and (z >> (17 - e)) & 1:
        e += 1
    return (e << 11) | (((z - Z_BASE[e]) >> Z_SHIFT[e]) & 0x7FF)


def z_decompress(c: int) -> int:
    e, m = (c >> 11) & 7, c & 0x7FF
    return Z_BASE[e] + (m << Z_SHIFT[e])


def dz_compress(dz: int) -> int:
    """A 16-bit dz to its 4-bit code: the position of its highest set bit (DOC: "a cheap
    integer log2"; OBSERVED (black box))."""
    dz &= 0xFFFF
    return dz.bit_length() - 1 if dz else 0


__all__ = ["BAYER", "COMBINE_FIELDS", "MAGIC_SQUARE", "clamp9", "combine", "combine_fields",
           "dz_compress", "noise_bits", "noise_dither", "noise_input", "z_compress",
           "z_decompress"]  # fmt: skip
