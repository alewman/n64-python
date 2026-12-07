# SPDX-License-Identifier: MIT
"""The RDP's per-pixel arithmetic after texturing (M4b): the colour combiner, the alpha
fixups, dither, the blender, coverage, Z compression and the depth test.

Sources: n64brew "Reality Display Processor/Commands" (Set Combine Mode's inputs and
equation, Set Other Modes' blender, dither, coverage and Z modes, the dither matrices),
"/Pipeline" (the stages' order) (pinned revisions, CC BY-SA 4.0, facts only, tier 3): DOC.
Where n64brew gives the operation but not its bits, the facts were read from parallel-rdp
(MIT, Copyright (c) 2020 Themaister, tier 5, notice in NOTICE.md) ``shaders/combiner.h``,
``clamping.h``, ``blender.h``, ``dither.h``, ``coverage.h``, ``depth_test.h``,
``z_encode.h``; tagged OBSERVED; fidelity to that implementation, not to a console.
"""

from __future__ import annotations

from .raster import sext

# -- the colour combiner -----------------------------------------------------------------

#: Set Combine Mode's fields (DOC), as (shift, width) in the command's 64-bit word
COMBINE_FIELDS = {
    "rgb_a0": (52, 4), "rgb_c0": (47, 5), "alpha_a0": (44, 3), "alpha_c0": (41, 3),
    "rgb_a1": (37, 4), "rgb_c1": (32, 5), "rgb_b0": (28, 4), "rgb_b1": (24, 4),
    "alpha_a1": (21, 3), "alpha_c1": (18, 3), "rgb_d0": (15, 3), "alpha_b0": (12, 3),
    "alpha_d0": (9, 3), "rgb_d1": (6, 3), "alpha_b1": (3, 3), "alpha_d1": (0, 3),
}  # fmt: skip


def combine_selectors(word: int, cycle: int) -> tuple:
    """(rgb a, b, c, d, alpha a, b, c, d) selectors of one cycle (DOC)."""
    f = COMBINE_FIELDS

    def get(name: str) -> int:
        shift, width = f[f"{name}{cycle}"]
        return (word >> shift) & ((1 << width) - 1)

    return (get("rgb_a"), get("rgb_b"), get("rgb_c"), get("rgb_d"),
            get("alpha_a"), get("alpha_b"), get("alpha_c"), get("alpha_d"))  # fmt: skip


class Inputs:
    """The combiner's inputs for one pixel and cycle. Colours are [r, g, b, a] lists of
    small integers (texels may be 9-bit after the YUV step)."""

    __slots__ = ("combined", "tex0", "tex1", "prim", "shade", "env", "noise", "lod_frac",
                 "prim_lod_frac", "key_center", "key_scale", "k4", "k5")  # fmt: skip


def _rgb_a(i: Inputs, sel: int):
    # DOC: 0 COMBINED, 1 TEX0, 2 TEX1, 3 PRIMITIVE, 4 SHADE, 5 ENVIRONMENT, 6 1, 7 NOISE, 8+ 0
    if sel == 0:
        return i.combined
    if sel == 1:
        return i.tex0
    if sel == 2:
        return i.tex1
    if sel == 3:
        return i.prim
    if sel == 4:
        return i.shade
    if sel == 5:
        return i.env
    if sel == 6:
        return (0x100, 0x100, 0x100)  # DOC: "The 1 input is valued at 256, not 255"
    if sel == 7:
        return (i.noise, i.noise, i.noise)
    return (0, 0, 0)


def _rgb_b(i: Inputs, sel: int):
    # DOC: ... 6 CENTER (chroma key), 7 K4, 8+ 0
    if sel < 6:
        return _rgb_a(i, sel)
    if sel == 6:
        return i.key_center
    if sel == 7:
        return (i.k4, i.k4, i.k4)
    return (0, 0, 0)


def _rgb_c(i: Inputs, sel: int):
    # DOC: ... 6 SCALE, 7 COMBINED_ALPHA, 8 TEX0_ALPHA, 9 TEX1_ALPHA, 10 PRIMITIVE_ALPHA,
    # 11 SHADE_ALPHA, 12 ENVIRONMENT_ALPHA, 13 LOD_FRACTION, 14 PRIM_LOD_FRAC, 15 K5, 16+ 0
    if sel < 6:
        return _rgb_a(i, sel)
    if sel == 6:
        return i.key_scale
    if 7 <= sel <= 12:
        src = (i.combined, i.tex0, i.tex1, i.prim, i.shade, i.env)[sel - 7]
        return (src[3], src[3], src[3])
    if sel == 13:
        return (i.lod_frac, i.lod_frac, i.lod_frac)
    if sel == 14:
        return (i.prim_lod_frac, i.prim_lod_frac, i.prim_lod_frac)
    if sel == 15:
        return (i.k5, i.k5, i.k5)
    return (0, 0, 0)


def _rgb_d(i: Inputs, sel: int):
    # DOC: ... 6 1, 7 0
    if sel < 6:
        return _rgb_a(i, sel)
    if sel == 6:
        return (0x100, 0x100, 0x100)
    return (0, 0, 0)


def _alpha_abd(i: Inputs, sel: int) -> int:
    # DOC: 0 COMBINED, 1 TEX0, 2 TEX1, 3 PRIMITIVE, 4 SHADE, 5 ENVIRONMENT, 6 1, 7 0
    if sel == 6:
        return 0x100
    if sel == 7:
        return 0
    return (i.combined, i.tex0, i.tex1, i.prim, i.shade, i.env)[sel][3]


def _alpha_c(i: Inputs, sel: int) -> int:
    # DOC: 0 LOD_FRACTION, 1 TEX0, 2 TEX1, 3 PRIMITIVE, 4 SHADE, 5 ENVIRONMENT,
    # 6 PRIM_LOD_FRAC, 7 0
    if sel == 0:
        return i.lod_frac
    if sel == 6:
        return i.prim_lod_frac
    if sel == 7:
        return 0
    return (i.combined, i.tex0, i.tex1, i.prim, i.shade, i.env)[sel][3]


def _expand(v: int) -> int:
    """The A, B and D inputs' 9-bit sign handling (OBSERVED: combiner.h ``special_expand``;
    DOC: "Sign-extension properties differ between the A,B,D and C inputs")."""
    return sext(v - 0x80, 9) + 0x80


def equation(a: int, b: int, c: int, d: int) -> int:
    """(A - B) * C + D for one channel (DOC), C sign-extended from 9 bits, the product
    rounded by 0x80 and shifted 8 (OBSERVED: combiner.h ``combiner_equation``)."""
    v = (_expand(a) - _expand(b)) * sext(c, 9) + 0x80
    return sext((v >> 8) + _expand(d), 16)


def combine(i: Inputs, sel: tuple) -> list[int]:
    """One combiner cycle, unclamped (DOC: "no clamping occurring between combiner
    cycles" for the first; the last cycle's clamp is in ``alpha_fixup``)."""
    ra, rb, rc, rd = _rgb_a(i, sel[0]), _rgb_b(i, sel[1]), _rgb_c(i, sel[2]), _rgb_d(i, sel[3])
    out = [equation(ra[k], rb[k], rc[k], rd[k]) for k in range(3)]
    aa, ab = _alpha_abd(i, sel[4]), _alpha_abd(i, sel[5])
    out.append(equation(aa, ab, _alpha_c(i, sel[6]), _alpha_abd(i, sel[7])))
    return out


def clamp9(v: int) -> int:
    """9-bit to 0-255 (DOC: 256-383 saturate to 255, 384-511 overflow to 0; OBSERVED:
    clamping.h ``clamp_9bit_notrunc``)."""
    v = sext(v - 0x80, 9) + 0x80
    return 0 if v < 0 else 255 if v > 255 else v


def alpha_fixup(
    color: list[int], coverage: int, cvg_x_alpha: bool, alpha_cvg_sel: bool, alpha_dither: int
) -> tuple[list[int], int]:
    """The last cycle's clamp and the alpha fixups (DOC: Pipeline, "Alpha Fixup": with
    cvg_x_alpha coverage is multiplied by the combiner's alpha and becomes the coverage
    later stages see; with alpha_cvg_select the coverage (times alpha) replaces the alpha;
    otherwise the alpha dither is added). The arithmetic (OBSERVED: combiner.h
    ``combiner_cycle1``): alpha 255 counts as 256; coverage 0-8 is alpha / 32. Returns
    (colour clamped, coverage)."""
    out = [clamp9(color[0]), clamp9(color[1]), clamp9(color[2]), clamp9(color[3])]
    a = out[3]
    ea = a + ((a + 1) >> 8)
    if cvg_x_alpha:
        mod = (ea * coverage + 4) >> 3
        coverage = mod >> 5
    else:
        mod = coverage << 5
    ea = mod if alpha_cvg_sel else ea + alpha_dither
    out[3] = 0 if ea < 0 else 255 if ea > 255 else ea
    return out, coverage


def alpha_reference_cycle0(
    color: list[int], coverage: int, cvg_x_alpha: bool, alpha_cvg_sel: bool, alpha_dither: int
) -> int:
    """The alpha a 2-cycle pixel's alpha compare uses: the first cycle's alpha, clamped and
    fixed up as the second's would be (DOC: "Alpha compare uses the output of the first
    combiner cycle"; the arithmetic OBSERVED: combiner.h ``combiner_cycle0``)."""
    a = clamp9(color[3])
    ea = a + ((a + 1) >> 8)
    if alpha_cvg_sel:
        ea = (ea * coverage + 4) >> 3 if cvg_x_alpha else coverage << 5
    else:
        ea += alpha_dither
    return 0 if ea < 0 else 255 if ea > 255 else ea


# -- dither -------------------------------------------------------------------------------

#: DOC: Set Other Modes, the two 4x4 matrices indexed by (y & 3) * 4 + (x & 3)
MAGIC_SQUARE = (0, 6, 1, 7, 4, 2, 5, 3, 3, 5, 2, 4, 7, 1, 6, 0)
BAYER = (0, 4, 1, 5, 4, 0, 5, 1, 3, 7, 2, 6, 7, 3, 6, 2)


def dither_values(x: int, y: int, rgb_sel: int, alpha_sel: int, noise: int) -> tuple[int, int]:
    """(rgb dither, alpha dither) for the pixel (DOC: RGB 0 magic square, 1 Bayer, 2 noise
    (a different sample per channel), 3 off; alpha 0 the RGB pattern (magic square when RGB
    is noise, Bayer when it is off), 1 its inverse, 2 noise, 3 off). The RGB value carries
    three 3-bit values, one per channel (OBSERVED: dither.h ``dither_coefficients``)."""
    k = ((y & 3) << 2) | (x & 3)
    if rgb_sel < 2:
        rgb = (MAGIC_SQUARE, BAYER)[rgb_sel][k] * 0b001001001
    elif rgb_sel == 2:
        rgb = noise & 0x1FF
    else:
        rgb = 0
    if alpha_sel == 3:
        alpha = 0
    elif alpha_sel == 2:
        alpha = noise & 7
    else:
        alpha = (MAGIC_SQUARE, BAYER)[rgb_sel & 1][k] if rgb_sel >= 2 else rgb & 7
        if alpha_sel == 1:
            alpha = ~alpha & 7
    return rgb, alpha


def rgb_dither(rgb: list[int], dith: int) -> list[int]:
    """Dither an 8-bit colour toward 5 bits (DOC: Pipeline, "RGB Dither"): a channel whose
    low three bits exceed its dither value rounds up to the next multiple of 8 (255 at the
    top) (OBSERVED: dither.h ``rgb_dither``)."""
    out = []
    for c, v in enumerate(rgb):
        d = (dith >> (3 * c)) & 7
        up = 255 if v > 247 else (v & 0xF8) + 8
        out.append(up & 0xFF if (v & 7) > d else v)
    return out


def noise_value(x: int, y: int, salt: int) -> int:
    """The RDP's noise source (DOC: the NOISE input's top 3 bits are random; noise dither;
    the random alpha threshold). The console's generator is not known here: a fixed hash
    of the pixel and the primitive stands in (HYPOTHESIS; no program depending on the
    values can be judged pixel by pixel)."""
    v = (x * 73856093) ^ (y * 19349663) ^ (salt * 83492791)
    v = (v ^ (v >> 13)) * 0x5BD1E995
    return (v >> 8) & 0xFFFF


# -- the blender --------------------------------------------------------------------------


def blend(
    p,
    a_sel,
    m,
    b_sel,
    pixel_alpha,
    fog_alpha,
    shade_alpha,
    memory_alpha,
    blend_shift: tuple[int, int],
    final: bool,
    divide: bool,
) -> list[int]:
    """One blender cycle: P * A + M * B (DOC: Set Other Modes, "Blender Configuration"),
    divided by A + B when ``divide`` (DOC: anti-aliased edge pixels without force_blend).
    The alphas are cut to 5 bits (DOC: "reduced to 5 bits by taking the most significant
    5 bits"); B is used plus one; a memory-alpha B input (memory coverage) is adjusted by
    the Z blend shifts (OBSERVED: blender.h ``blender``). Without the divide the sum is
    shifted 5 (OBSERVED). The divide: n64brew does not give its arithmetic; parallel-rdp
    uses a table for edge cases; here a plain integer quotient (HYPOTHESIS)."""
    a0 = (pixel_alpha, fog_alpha, shade_alpha, 0)[a_sel]
    a1 = ((~a0 & 0xFF), memory_alpha, 0xFF, 0)[b_sel]
    a0 >>= 3
    a1 >>= 3
    if b_sel == 1:
        a0 = (a0 >> blend_shift[0]) & 0x3C
        a1 = (a1 >> blend_shift[1]) | 3
    out = []
    for c in range(3):
        v = p[c] * a0 + m[c] * (a1 + 1)
        if not final or not divide:
            out.append((v >> 5) & 0xFF)
        else:
            total = (a0 >> 2) + (a1 >> 2) + 1
            out.append(min(255, ((v >> 2) & 0x7FF) // total) & 0xFF)
    return out


# -- coverage ---------------------------------------------------------------------------


def coverage_out(coverage: int, memory: int, blend_en: bool, mode: int) -> int:
    """The coverage written (DOC: cvg_dest 0 clamp: the sum of new and old, full if it
    overflows; 1 wrap: the sum modulo 8; 2 full; 3 save: the old). Clamp without blending
    writes coverage - 1 (OBSERVED: coverage.h ``blend_coverage``)."""
    if mode == 0:
        return min(7, memory + coverage) if blend_en else (coverage - 1) & 7
    if mode == 1:
        return (coverage + memory) & 7
    if mode == 2:
        return 7
    return memory


# -- Z ---------------------------------------------------------------------------------


def z_decompress(z: int) -> int:
    """14-bit stored Z to 18 bits: a 3-bit exponent and 11-bit mantissa, more precision near
    the far plane (DOC: "a compressed floating format"; OBSERVED: z_encode.h)."""
    exponent = z >> 11
    mantissa = z & 0x7FF
    shift = max(6 - exponent, 0)
    return (mantissa << shift) + 0x40000 - (0x40000 >> exponent)


def z_compress(z: int) -> int:
    """18-bit Z to the 14-bit stored form (OBSERVED: z_encode.h ``z_compress``)."""
    inv = max(0x3FFFF - z, 1)
    exponent = min(max(17 - (inv.bit_length() - 1), 0), 7)
    shift = max(6 - exponent, 0)
    return (exponent << 11) + ((z >> shift) & 0x7FF)


def dz_compress(dz: int) -> int:
    """A power-of-two dz to its 4-bit log2, by the cheap bit test the hardware uses (DOC:
    Set Primitive Depth: "only guaranteed to produce correct results when the input is a
    power of 2"; OBSERVED: rdp_renderer.cpp ``dz_compress``)."""
    v = 0
    if dz & 0xFF00:
        v |= 8
    if dz & 0xF0F0:
        v |= 4
    if dz & 0xCCCC:
        v |= 2
    if dz & 0xAAAA:
        v |= 1
    return v


def primitive_dz(dzdx: int, dzdy: int) -> int:
    """A primitive's dz: |dz/dx| + |dz/dy| (integer parts, one's complement for negative),
    rounded up to a power of two, at most 0x8000 (OBSERVED: rdp_renderer.cpp
    ``build_derived_attributes``, ``normalize_dzpix``)."""
    dx, dy = dzdx >> 16, dzdy >> 16
    d = ((~dx & 0x7FFF) if dx < 0 else dx) + ((~dy & 0x7FFF) if dy < 0 else dy)
    if d >= 0x8000:
        return 0x8000
    if d == 0:
        return 1
    return 1 << d.bit_length()


def depth_test(
    z: int,
    dz: int,
    dz_c: int,
    mem_z14: int,
    mem_dz_c: int,
    coverage: int,
    mem_coverage: int,
    compare: bool,
    z_mode: int,
    force_blend: bool,
    aa: bool,
):
    """The depth compare and blend enable (DOC: Set Other Modes, the Z modes: opaque,
    interpenetrating, transparent, decal; Pipeline: blending is enabled by force_blend, or
    by antialias_en on an edge pixel). The rules (OBSERVED: depth_test.h ``depth_test``):
    memory dz grows at low precision; a pixel is "farther" when z plus the combined dz
    reaches memory Z; coverage overflows when the new and memory coverage reach 8.
    Returns (pass, blend_en, coverage_wrap, blend_shift, coverage)."""
    overflow = coverage + mem_coverage >= 8
    if not compare:
        shift = (0, min(0xF - dz_c, 4))
        return True, force_blend or (not overflow and aa), overflow, shift, coverage
    mem_z = z_decompress(mem_z14)
    mem_dz = 1 << mem_dz_c
    precision = (mem_z14 >> 11) & 0xF
    coplanar = False
    shift = (max(0, min(dz_c - mem_dz_c, 4)), max(0, min(mem_dz_c - dz_c, 4)))
    if precision < 3:
        if mem_dz != 0x8000:
            mem_dz = max(mem_dz << 1, 16 >> precision)
        else:
            coplanar = True
            mem_dz = 0xFFFF
    combined = dz | mem_dz
    combined = 1 << (combined.bit_length() - 1) if combined else 0
    interpenetrate = combined
    combined <<= 3
    farther = coplanar or (z + combined) >= mem_z
    blend_en = force_blend or (not overflow and aa and farther)
    max_z = mem_z == 0x3FFFF
    front = z < mem_z
    nearer = coplanar or (z - combined) <= mem_z
    if z_mode == 0:
        ok = max_z or (front if overflow else nearer)
    elif z_mode == 1:
        if not front or not farther or not overflow:
            ok = max_z or (front if overflow else nearer)
        else:
            k = max((interpenetrate & 0xFFFF).bit_length() - 1, 0)
            coeff = ((mem_z >> k) - (z >> k)) & 0xF
            coverage = min((coeff * coverage) >> 3, 8)
            ok = True
    elif z_mode == 2:
        ok = front or max_z
    else:
        ok = farther and nearer and not max_z
    return ok, blend_en, overflow, shift, coverage
