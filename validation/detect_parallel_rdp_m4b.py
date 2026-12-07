#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""parallel-rdp as a detector for M4b (tier 5; see detect_parallel_rdp.py for the detector,
its build and its standing): seeded random 1- and 2-cycle primitives through this board's
RDP and through parallel-rdp, the colour and depth images compared byte by byte. A
difference is a finding to classify, never a failure (docs/rdp.md, "M4b as built").

Each case draws one primitive into its own colour image (16- or 32-bit, 32x16, filled with
random bytes first so the blender's memory side and the coverage are exercised) and its own
depth image: a triangle (from three random vertices, with random shade, texture and Z
gradients) or a texture or fill rectangle; random othermodes, combiner, blender and
colours; a random 16x16 texture of a random format in TMEM.

Two families. ``plain``: nothing parallel-rdp leaves out on purpose: no noise (NOISE input,
noise dither, the random alpha threshold), no input the one-pixel lags change (COMBINED in
the first cycle, TEX1 in the second, memory colour or coverage in the first blender cycle
or shade alpha in the second of 2-cycle mode, alpha compare in 2-cycle mode), no chroma
key, no LOD, no YUV, no convert_one, no anti-aliased divide. ``lags``: the same with the
lag inputs allowed: these differ where this model follows n64brew's hazards and
parallel-rdp does not model them (its shading.h says so); ``--their-lags`` gives this model
parallel-rdp's reading of the lags, to attribute every such difference. ``aa``: plain with
anti-aliasing and the blender's divide. ``extra``: plain with the LOD (sharpen, detail),
convert_one and YUV textures, all eight tiles set.

Setup facts the comparison needs: parallel-rdp's hidden RDRAM (the 9th bits) starts as all
ones (rdp_device.cpp ``clear_hidden_rdram``), so ours is set so; a tile never set has no
implied clamp there, so every tile used is set.

    PARALLEL_RDP_RUN="$SCRATCH/prdp/build/prdp_run" python3 validation/detect_parallel_rdp_m4b.py \\
        --random 100 --seed 47 [--family plain|lags|aa|extra] [--their-lags]
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "validation"))

from detect_parallel_rdp import (  # noqa: E402
    RDRAM, SYNC_FULL, SYNC_LOAD, SYNC_PIPE, Case, Rig, color_image, load_tile, run_theirs,
    set_scissor, texture_image,
)  # fmt: skip

W, H = 32, 16
FB0, Z0, TEX0 = 0x100000, 0x1C0000, 0x200000  # under 4 MiB (the board's RDRAM)
REGION = 0x1000  # 32 x 16 x 4 bytes
ZREGION = 0x400
TEXSPAN = 0x200


def fx(v: float, frac: int) -> int:
    return int(round(v * (1 << frac)))


def tri_words(rng: random.Random, shade: bool, tex: bool, z: bool, tile: int) -> list[int]:
    """A triangle command from three random vertices: edges per n64brew's description of the
    words (yh/ym/yl in s11.2; XH and XM at floor(yh), XL at ym; slopes per line), random
    attribute values and gradients (d/de chosen along the major edge)."""
    while True:
        vs = sorted(((rng.uniform(-2, W + 2), rng.uniform(-1, H + 1)) for _ in range(3)),
                    key=lambda v: v[1])  # fmt: skip
        (x1, y1), (x2, y2), (x3, y3) = vs
        if y3 - y1 > 0.5:
            break
    yh, ym, yl = fx(y1, 2), fx(y2, 2), fx(y3, 2)
    dh = (x3 - x1) / (y3 - y1)
    dm = (x2 - x1) / (y2 - y1) if y2 - y1 > 1e-6 else 0.0
    dl = (x3 - x2) / (y3 - y2) if y3 - y2 > 1e-6 else 0.0
    fy = yh >> 2
    xh = x1 + dh * (fy - y1)
    xm = x1 + dm * (fy - y1)
    xl = x2 + dl * (ym / 4 - y2)
    cross = (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)
    left_major = cross > 0
    op = 0x08 | (4 if shade else 0) | (2 if tex else 0) | (1 if z else 0)
    w0 = (op << 56) | (int(left_major) << 55) | (tile << 48)
    w0 |= ((yl & 0x3FFF) << 32) | ((ym & 0x3FFF) << 16) | (yh & 0x3FFF)

    def edge(x, d):
        return ((fx(x, 16) & 0xFFFFFFFF) << 32) | (fx(d, 16) & 0xFFFFFFFF)

    words = [w0, edge(xl, dl), edge(xh, dh), edge(xm, dm)]

    def attr_block(values, dx, de, dy):
        """(value, d/dx, d/de, d/dy) 32-bit each, four channels, as the shade layout."""

        def hi(v):
            return (v >> 16) & 0xFFFF

        def lo(v):
            return v & 0xFFFF

        def pack(f, vals):
            return (f(vals[0]) << 48) | (f(vals[1]) << 32) | (f(vals[2]) << 16) | f(vals[3])

        return [pack(hi, values), pack(hi, dx), pack(lo, values), pack(lo, dx),
                pack(hi, de), pack(hi, dy), pack(lo, de), pack(lo, dy)]  # fmt: skip

    if shade:
        base = [fx(rng.uniform(0, 255), 16) for _ in range(4)]
        ddx = [fx(rng.uniform(-12, 12), 16) for _ in range(4)]
        dde = [fx(rng.uniform(-12, 12), 16) for _ in range(4)]
        ddy = [dde[c] - int(ddx[c] * dh) for c in range(4)]
        words += attr_block(base, ddx, dde, ddy)
    if tex:
        persp_w = rng.uniform(0.3, 0.95)
        base = [
            fx(rng.uniform(-4, 20) * persp_w, 21),
            fx(rng.uniform(-4, 20) * persp_w, 21),
            fx(persp_w, 31),
            0,
        ]  # W's upper half is s1.15 (perspective.h)
        ddx = [fx(rng.uniform(-2, 2), 21), fx(rng.uniform(-2, 2), 21),
               fx(rng.uniform(-0.02, 0.02), 31), 0]  # fmt: skip
        dde = [fx(rng.uniform(-2, 2), 21), fx(rng.uniform(-2, 2), 21),
               fx(rng.uniform(-0.02, 0.02), 31), 0]  # fmt: skip
        ddy = [dde[c] - int(ddx[c] * dh) for c in range(4)]
        words += attr_block(base, ddx, dde, ddy)
    if z:
        zz = fx(rng.uniform(0, 0x7FFF), 16)
        dzx = fx(rng.uniform(-300, 300), 16)
        dze = fx(rng.uniform(-300, 300), 16)
        dzy = dze - int(dzx * dh)
        m = 0xFFFFFFFF
        words += [((zz & m) << 32) | (dzx & m), ((dze & m) << 32) | (dzy & m)]
    return words


#: combiner selector ranges allowed per family (DOC tables); 7 in RGB A is NOISE
def random_combine(rng: random.Random, two_cycle: bool, lags: bool, lod: bool = False) -> int:
    def pick(choices):
        return rng.choice(choices)

    fields = {}
    for cycle in (0, 1):
        first = (cycle == 0) or not two_cycle
        no_comb = first and not lags
        tex1_ok = lags or not (two_cycle and cycle == 1)
        base = [1, 3, 4, 5, 6, 8] + ([] if no_comb else [0]) + ([2] if tex1_ok else [])
        fields[f"rgb_a{cycle}"] = pick(base)
        fields[f"rgb_b{cycle}"] = pick([b for b in base if b != 6] + [6, 7, 8])
        cbase = [1, 3, 4, 5, 6, 8, 10, 11, 12, 14, 15, 16] + ([] if no_comb else [0, 7])
        cbase += [2, 9] if tex1_ok else []
        cbase += [13] if lod else []
        fields[f"rgb_c{cycle}"] = pick(cbase)
        fields[f"rgb_d{cycle}"] = pick(
            [1, 3, 4, 5, 6, 7] + ([] if no_comb else [0]) + ([2] if tex1_ok else [])
        )
        abase = [1, 3, 4, 5, 6, 7] + ([] if no_comb else [0]) + ([2] if tex1_ok else [])
        fields[f"alpha_a{cycle}"] = pick(abase)
        fields[f"alpha_b{cycle}"] = pick(abase)
        fields[f"alpha_c{cycle}"] = pick(
            [1, 3, 4, 5, 6, 7] + ([2] if tex1_ok else []) + ([0] if lod else [])
        )
        fields[f"alpha_d{cycle}"] = pick(abase)
    from n64_python.rdp.pixel import COMBINE_FIELDS

    word = 0x3C << 56
    for name, value in fields.items():
        shift, width = COMBINE_FIELDS[name]
        word |= (value & ((1 << width) - 1)) << shift
    return word


def random_case(rng: random.Random, n: int, family: str) -> Case:
    fb, zb, tx = FB0 + n * REGION, Z0 + n * ZREGION, TEX0 + n * TEXSPAN
    lags = family == "lags"
    extra = family == "extra"
    two = rng.random() < 0.5
    size = rng.choice((2, 2, 3))
    modes = (1 if two else 0) << 52
    persp = rng.random() < 0.5
    modes |= int(persp) << 51
    tlut = rng.random() < 0.2
    modes |= int(tlut) << 47 | (rng.randrange(2) << 46)
    modes |= rng.randrange(2) << 45  # sample_type
    modes |= rng.randrange(2) << 44  # mid_texel
    modes |= (1 if rng.random() < 0.85 else 0) << 43  # bi_lerp_0
    modes |= (1 if rng.random() < 0.85 else 0) << 42  # bi_lerp_1
    modes |= rng.choice((0, 1, 3, 3)) << 38  # rgb dither: no noise
    modes |= rng.choice((0, 1, 3, 3)) << 36  # alpha dither: no noise
    for cycle in (0, 1):
        p, a, m, b = (rng.randrange(4) for _ in range(4))
        if not lags and (cycle == 0 and two):
            p = p if p != 1 else 0
            m = m if m != 1 else 2
            b = b if b != 1 else 0
        if not lags and two and cycle == 1 and a == 2:
            a = 0
        shift0 = 30 - 2 * cycle
        modes |= (p << shift0) | (a << (shift0 - 4)) | (m << (shift0 - 8)) | (b << (shift0 - 12))
    aa = family == "aa"
    force = 1 if not aa else rng.randrange(2)
    modes |= force << 14
    modes |= rng.randrange(2) << 13 | rng.randrange(2) << 12
    modes |= rng.randrange(4) << 10  # z_mode
    modes |= rng.randrange(4) << 8  # cvg_dest
    modes |= rng.randrange(2) << 7  # color_on_cvg
    modes |= rng.randrange(2) << 6  # image_read_en
    zc = rng.random() < 0.5
    modes |= rng.randrange(2) << 5 | int(zc) << 4
    modes |= int(aa) << 3
    modes |= rng.randrange(2) << 2  # z_source_sel
    if lags or not two:
        modes |= 1 if rng.random() < 0.3 else 0  # alpha compare (not 2-cycle in plain)
    words = [set_scissor(0, 0, W << 2, H << 2), (0x2F << 56) | modes,
             random_combine(rng, two, lags), color_image(size, W, fb, 0),
             (0x3E << 56) | zb]  # fmt: skip
    words += [(0x3A << 56) | (rng.getrandbits(8) << 32) | rng.getrandbits(32),
              (0x3B << 56) | rng.getrandbits(32), (0x39 << 56) | rng.getrandbits(32),
              (0x38 << 56) | rng.getrandbits(32),
              (0x2E << 56) | (rng.getrandbits(15) << 16) | (1 << rng.randrange(16)),
              (0x2C << 56) | rng.getrandbits(54), (0x2A << 56) | rng.getrandbits(56),
              (0x2B << 56) | rng.getrandbits(28)]  # fmt: skip
    # a 16x16 texture: random format
    if extra:  # the LOD with sharpen and detail, convert_one (2-cycle), YUV textures
        modes |= rng.randrange(2) << 48 | rng.randrange(2) << 49 | rng.randrange(2) << 50
        modes |= (rng.randrange(2) << 41) if two else 0
        words[1] = (0x2F << 56) | modes
        words[2] = random_combine(rng, two, False, lod=True)
    fmt, tsize = rng.choice(((0, 2), (0, 2), (3, 2), (0, 3), (2, 1), (2, 0), (4, 1), (4, 0),
                             (3, 1), (3, 0)))  # fmt: skip
    if extra and rng.random() < 0.3:
        fmt, tsize = 1, 2  # YUV
    texture = bytes(rng.getrandbits(8) for _ in range(512))
    words += [texture_image(2, 16, tx), (0x35 << 56) | (2 << 51) | (4 << 41) | (7 << 24),
              load_tile(7, 0, 0, 15, 15), SYNC_LOAD]  # fmt: skip
    if tlut:
        words += [texture_image(2, 64, tx), (0x35 << 56) | (0x100 << 32) | (6 << 24),
                  (0x30 << 56) | (6 << 24) | ((63 << 2) << 12), SYNC_LOAD]  # fmt: skip
    line = max(1, (16 << tsize) // 16)
    for tile in range(8) if extra else (0, 1):
        tw = (0x35 << 56) | (fmt << 53) | (tsize << 51) | (line << 41) | (tile << 24)
        tw |= rng.randrange(16) << 20  # palette
        tw |= rng.randrange(2) << 19 | rng.randrange(2) << 18 | rng.choice((0, 3, 4)) << 14
        tw |= rng.choice((0, 0, 1, 15)) << 10
        tw |= rng.randrange(2) << 9 | rng.randrange(2) << 8 | rng.choice((0, 3, 4)) << 4
        tw |= rng.choice((0, 0, 1, 15))
        words.append(tw)
        words.append(
            (0x32 << 56)
            | (rng.randrange(8) << 44)
            | (rng.randrange(8) << 32)
            | (tile << 24)
            | ((60 + rng.randrange(8)) << 12)
            | (60 + rng.randrange(8))
        )
    kind = rng.random()
    if kind < 0.7:
        words += tri_words(rng, rng.random() < 0.8, rng.random() < 0.8, rng.random() < 0.7, 0)
        name = f"{family} triangle {n}"
    else:
        x0, y0 = rng.randrange(-8, W * 4), rng.randrange(-8, H * 4)
        x1, y1 = rng.randrange(x0, W * 4 + 8), rng.randrange(y0, H * 4 + 8)
        x0, y0 = max(x0, 0), max(y0, 0)
        w0 = (0x24 << 56) | (x1 << 44) | (y1 << 32) | (x0 << 12) | y0
        w1 = (rng.randrange(-256, 512) & 0xFFFF) << 48 | (rng.randrange(-256, 512) & 0xFFFF) << 32
        w1 |= (rng.randrange(-2048, 2048) & 0xFFFF) << 16 | (rng.randrange(-2048, 2048) & 0xFFFF)
        words += [w0, w1]
        name = f"{family} texrect {n}"
    words.append(SYNC_PIPE)
    data = {
        fb: bytes(rng.getrandbits(8) for _ in range(REGION)),
        zb: bytes(rng.getrandbits(8) for _ in range(ZREGION)),
        tx: texture,
    }
    case = Case(name, words, fb, W * H * (2 if size == 2 else 4), data)
    case.zb = zb
    return case


def run_ours(cases):
    r = Rig()
    for case in cases:
        for addr, data in case.tex.items():
            r.rdram.load(addr, data)
            for i in range(len(data)):  # parallel-rdp's hidden RDRAM starts as all ones
                r.rdram.write_hidden(addr + i, 1)  # (rdp_device.cpp clear_hidden_rdram)
    r.run([w for case in cases for w in case.words] + [SYNC_FULL], 0x20000)
    return bytes(r.rdram.dump(0, 4 << 20)) + bytes(RDRAM - (4 << 20))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--random", type=int, default=100)
    parser.add_argument("--seed", type=int, default=47)
    parser.add_argument("--family", choices=("plain", "lags", "aa", "extra"), default="plain")
    parser.add_argument(
        "--show", type=int, default=0, help="print the first N differing cases' words"
    )
    parser.add_argument(
        "--their-lags",
        action="store_true",
        help="run this model with parallel-rdp's reading of the lags (none but RH#001's), to"
        " attribute the lags family's differences to the lags",
    )
    args = parser.parse_args()
    binary = os.environ.get("PARALLEL_RDP_RUN")
    if not binary:
        print("PARALLEL_RDP_RUN is not set: build the detector first (detect_parallel_rdp.py)")
        return 2
    rng = random.Random(args.seed)
    cases = [random_case(rng, n, args.family) for n in range(args.random)]
    if args.their_lags:
        from n64_python.rdp import timing

        # parallel-rdp shading.h/depth_blend.comp: COMBINED in the first cycle reads 0 (the
        # lag 0 reads the not yet computed output, 0 here), the second cycle's TEX1 is the
        # current pixel's first texture, memory, shade alpha and the alpha compare current
        timing.LAG.update(combined_cycle0=0, tex1_cycle1=0, memory_cycle0=0,
                          shade_alpha_cycle1=0, alpha_compare_two_cycle=0)  # fmt: skip
    ours = run_ours(cases)
    theirs, _ = run_theirs(binary, cases, [SYNC_FULL])
    same = 0
    shown = 0
    for case in cases:
        a = ours[case.fb : case.fb + case.length]
        b = theirs[case.fb : case.fb + case.length]
        za = ours[case.zb : case.zb + W * H * 2]
        zb = theirs[case.zb : case.zb + W * H * 2]
        bpp = 2 if case.length == W * H * 2 else 4
        diff = sorted({i // bpp for i in range(case.length) if a[i] != b[i]})
        zdiff = sorted({i // 2 for i in range(len(za)) if za[i] != zb[i]})
        if not diff and not zdiff:
            same += 1
            print(f"same   {case.name}")
            continue
        first = diff[0] if diff else None
        detail = ""
        if first is not None:
            detail = (f" first pixel ({first % W},{first // W}) ours "
                      f"{a[first * bpp:(first + 1) * bpp].hex()} theirs "
                      f"{b[first * bpp:(first + 1) * bpp].hex()}")  # fmt: skip
        print(f"DIFFER {case.name}: {len(diff)} pixels, {len(zdiff)} depth{detail}")
        if shown < args.show:
            shown += 1
            print("   words:", " ".join(f"{w:016x}" for w in case.words))
    print(f"{same} / {len(cases)} cases identical ({args.family}, seed {args.seed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
