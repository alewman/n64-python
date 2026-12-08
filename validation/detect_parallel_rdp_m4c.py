#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""parallel-rdp as a detector for M4c (tier 5; detect_parallel_rdp.py has the detector, its
build and its standing): seeded random COPY-mode and FILL-mode triangles through this
board's RDP and through parallel-rdp run as a black box (its binary only), the colour images
compared. A difference is a finding to classify, never a failure (docs/rdp.md "M4c as
built").

Families. ``copy``: textured triangles in COPY mode, left- and right-major, random edges
(sloped, crossing, fractional), random S/T with every gradient, onto a 16-bit image, from
a 32x32 16-bit texture whose texel (s, t) is t << 8 | s. ``fill``: left-major FILL-mode
triangles with random scissors (right-major FILL triangles deadlock the RDP, DOC: not
compared). Each case draws into its own 32 x 12 colour image filled with 0xEEEE; the
scissor's right edge stays 4 pixels inside the image (pixels at x >= the image's width:
parallel-rdp does not write them, M4a's classified difference).

Chroma key is not compared: parallel-rdp shows no effect of key_en in any black-box probe
(docs/rdp.md "M4c as built").

    PARALLEL_RDP_RUN="$SCRATCH/prdp/build/prdp_run" python3 validation/detect_parallel_rdp_m4c.py \\
        --family copy --random 100 --seed 1
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "validation"))
sys.path.insert(0, str(ROOT / "tests"))

from detect_parallel_rdp import SYNC_FULL, Case, run_ours, run_theirs  # noqa: E402
from test_m4a import color_image, load_tile, other_modes, set_scissor, texture_image  # noqa: E402
from test_m4b import SYNC_LOAD, SYNC_PIPE, cmd, set_tile, tile_size, triangle  # noqa: E402

W, H = 32, 12
FB0, TEX0 = 0x100000, 0x300000
REGION = 0x400
TEXTURE = b"".join(((t << 8) | s).to_bytes(2, "big") for t in range(32) for s in range(32))


def random_case(rng: random.Random, family: str, n: int) -> Case:
    fb = FB0 + n * REGION
    yh = rng.uniform(0, 3)
    ym = rng.uniform(yh, 11)
    yl = rng.uniform(ym, 11.9)
    left = family == "fill" or rng.random() < 0.5
    if left:
        xh = rng.uniform(0, 12)
        xm, xl = rng.uniform(xh, 30), rng.uniform(xh, 30)
    else:
        xh = rng.uniform(18, 30)
        xm, xl = rng.uniform(2, xh), rng.uniform(2, xh)
    dh, dm, dl = rng.uniform(-1, 1), rng.uniform(-2, 2), rng.uniform(-2, 2)
    words = [texture_image(2, 32, TEX0), set_tile(7, 0, 2, 8, 0), SYNC_LOAD,
             load_tile(7, 0, 0, 31, 31), SYNC_LOAD, set_tile(0, 0, 2, 8, 0),
             tile_size(0, 0, 0, 31, 31), color_image(2, W, fb)]  # fmt: skip
    if family == "copy":
        words.append(set_scissor(0, 0, (W - 4) << 2, H << 2))
        tex = ((rng.uniform(0, 8), rng.uniform(0, 8), 0),
               (rng.choice([1, 4, rng.uniform(-4, 4)]), rng.uniform(-1, 1), 0),
               (rng.uniform(-2, 2), rng.uniform(-2, 2), 0),
               (rng.uniform(-2, 2), rng.uniform(-2, 2), 0))  # fmt: skip
        words += [other_modes(2), SYNC_PIPE,
                  *triangle(yl, ym, yh, xl, xm, xh, dl, dm, dh, left, tex=tex)]
    else:
        sc = (rng.randrange(0, 40), rng.randrange(0, 20), rng.randrange(40, (W - 4) << 2),
              rng.randrange(20, H << 2))  # fmt: skip
        words += [set_scissor(*sc), other_modes(3), cmd(0x37, rng.getrandbits(32)), SYNC_PIPE,
                  *triangle(yl, ym, yh, xl, xm, xh, dl, dm, dh, True)]
    words.append(SYNC_PIPE)
    return Case(f"{family} {n}", words, fb, 2 * W * H,
                {TEX0: TEXTURE, fb: b"\xee\xee" * (W * H)})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--family", choices=("copy", "fill"), default="copy")
    parser.add_argument("--random", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    binary = os.environ.get("PARALLEL_RDP_RUN")
    if not binary:
        print("detect_parallel_rdp_m4c: set PARALLEL_RDP_RUN to the built prdp_run")
        return 3
    rng = random.Random(args.seed)
    cases = [random_case(rng, args.family, n) for n in range(args.random)]
    ours, _ = run_ours(cases, [SYNC_FULL])
    theirs, _ = run_theirs(binary, cases, [SYNC_FULL])
    same = 0
    for case in cases:
        a = ours[case.fb : case.fb + case.length]
        b = theirs[case.fb : case.fb + case.length]
        if a == b:
            same += 1
        else:
            px = sum(a[i : i + 2] != b[i : i + 2] for i in range(0, case.length, 2))
            print(f"  {case.name}: {px} pixels differ")
    print(f"{args.family} seed {args.seed}: {same} / {len(cases)} cases identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
