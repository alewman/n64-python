#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""parallel-rdp as a detector for M4a (tier 5: its authors state bit-exactness against
angrylion's software RDP, itself an emulator): the same command lists through this board's
RDP and through parallel-rdp, the colour images (and, for the load cases, TMEM) compared
byte by byte. A difference is a detector finding to classify, never a failure: the judges
are the test ROMs (docs/rdp.md, "Judges for the RDP").

parallel-rdp (Themaister, MIT) runs as a black box through a small headless driver of ours
(scripts/parallel_rdp/prdp_run.cpp, MIT), built outside every repository from
parallel-rdp-standalone at the commit scripts/parallel_rdp/build.sh names, on Vulkan
through Mesa's software rasteriser (lavapipe) where no GPU is present. The binary is found
through ``PARALLEL_RDP_RUN`` (never a machine path in this repository):

    sh scripts/parallel_rdp/build.sh "$SCRATCH/prdp"          # clones and builds there
    PARALLEL_RDP_RUN="$SCRATCH/prdp/build/prdp_run" python3 validation/detect_parallel_rdp.py

The cases: every FILL and COPY case of tests/test_m4a.py's kind, written out here (named
cases), and seeded random rectangles (``--random N``): FILL with any colour-image size,
fractional coordinates and scissors, field mode; COPY of a random 16-bit texture with random
tile shift, mask and mirror, s, t, dsdx and dtdy, flipped or not, and CI4/CI8 with a TLUT.
Each case draws into its own region of RDRAM, so one parallel-rdp run takes them all.
"""

from __future__ import annotations

import argparse
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from test_m4a import (  # noqa: E402
    Rig, color_image, fill_color, load_block, load_tile, load_tlut, other_modes, set_scissor,
    set_tile, tex_rect, texture_image,
)  # fmt: skip

RDRAM = 8 << 20
REGION = 0x2000  # bytes of colour image a case owns
FB0 = 0x100000
TEX0 = 0x300000
TEXSPAN = 0x1000
SYNC_PIPE, SYNC_LOAD, SYNC_TILE, SYNC_FULL = 0x27 << 56, 0x26 << 56, 0x28 << 56, 0x29 << 56


def fill_rect_fx(xh, yh, xl, yl) -> int:
    """u10.2 coordinates as given (fractions allowed)."""
    return (0x36 << 56) | (xl << 44) | (yl << 32) | (xh << 12) | yh


def tex_rect_fx(xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip=False) -> list[int]:
    w0 = ((0x25 if flip else 0x24) << 56) | (xl << 44) | (yl << 32) | (tile << 24)
    w0 |= (xh << 12) | yh
    w1 = ((s & 0xFFFF) << 48) | ((t & 0xFFFF) << 32) | ((dsdx & 0xFFFF) << 16) | (dtdy & 0xFFFF)
    return [w0, w1]


class Case:
    def __init__(self, name: str, words: list[int], fb: int, length: int, tex: dict) -> None:
        self.name, self.words, self.fb, self.length, self.tex = name, words, fb, length, tex


def named_cases() -> list[Case]:
    cases = []
    n = 0

    def add(name, build, tex=None):
        nonlocal n
        fb, texaddr = FB0 + n * REGION, TEX0 + n * TEXSPAN
        words = build(fb, texaddr)
        cases.append(Case(name, words, fb, REGION, {texaddr: tex} if tex else {}))
        n += 1

    tex16 = b"".join(((y << 8) | (x << 1) | 1).to_bytes(2, "big") for y in range(8)
                     for x in range(8))  # fmt: skip
    for size, color in ((3, 0x11223344), (2, 0xAAAA5555), (1, 0x01020304)):
        add(
            f"fill {8 << (size - 1)}-bit",
            lambda fb, tx, size=size, color=color: [
                set_scissor(0, 0, 32 << 2, 16 << 2),
                other_modes(3),
                color_image(size, 32, fb),
                fill_color(color),
                fill_rect_fx(1 << 2, 1 << 2, 13 << 2, 3 << 2),
                SYNC_PIPE,
            ],
        )
    add(
        "fill scissor",
        lambda fb, tx: [
            set_scissor(2 << 2, 1 << 2, 5 << 2, 3 << 2),
            other_modes(3),
            color_image(2, 16, fb),
            fill_color(0xFFFFFFFF),
            fill_rect_fx(0, 0, 7 << 2, 7 << 2),
            SYNC_PIPE,
        ],
    )
    add(
        "fill field odd",
        lambda fb, tx: [
            set_scissor(0, 0, 16 << 2, 8 << 2, 1, 1),
            other_modes(3),
            color_image(2, 16, fb),
            fill_color(0xFFFFFFFF),
            fill_rect_fx(0, 0, 3 << 2, 5 << 2),
            SYNC_PIPE,
        ],
    )
    add(
        "fill fractional",
        lambda fb, tx: [
            set_scissor(0, 0, 32 << 2, 16 << 2),
            other_modes(3),
            color_image(2, 32, fb),
            fill_color(0x12345678),
            fill_rect_fx(5, 6, 30, 23),
            SYNC_PIPE,
        ],
    )

    def copy16(fb, tx, rect, extra=0):
        return [set_scissor(0, 0, 16 << 2, 16 << 2), other_modes(2, extra),
                color_image(2, 16, fb), texture_image(2, 8, tx), set_tile(0, 2, 2, 0),
                load_tile(0, 0, 0, 7, 7), SYNC_LOAD, *rect, SYNC_PIPE]  # fmt: skip

    add("copy 16-bit", lambda fb, tx: copy16(fb, tx, tex_rect(0, 0, 7, 7, 0, 0, 0, 4 << 10,
                                                             1 << 10)), tex16)  # fmt: skip
    add(
        "copy formats",
        lambda fb, tx: copy16(
            fb,
            tx,
            [
                *tex_rect(0, 0, 3, 3, 0, 2 << 5, 0, 4 << 10, 1 << 9),
                *tex_rect(4, 0, 7, 1, 0, 0, 3 << 5, 4 << 10, -(1 << 10)),
            ],
        ),
        tex16,
    )
    add(
        "copy flipped",
        lambda fb, tx: copy16(fb, tx, tex_rect(0, 0, 7, 1, 0, 0, 0, 1 << 10, 1 << 10, flip=True)),
        tex16,
    )
    add("copy alpha compare", lambda fb, tx: copy16(fb, tx, tex_rect(0, 0, 7, 3, 0, 0, 0,
                                                    4 << 10, 1 << 10), extra=1),
        bytes.fromhex("1111222233334444") * 16)  # fmt: skip
    palette = b"".join((0x1000 + i).to_bytes(2, "big") for i in range(32))
    add(
        "copy tlut ci8 ci4",
        lambda fb, tx: [
            set_scissor(0, 0, 16 << 2, 16 << 2),
            other_modes(2, 1 << 47),
            color_image(2, 16, fb),
            texture_image(2, 32, tx),
            set_tile(7, 0, 0, 0x100),
            load_tlut(7, 0, 31),
            SYNC_LOAD,
            texture_image(1, 8, tx + 0x100),
            set_tile(0, 1, 1, 0),
            load_tile(0, 0, 0, 7, 0),
            texture_image(1, 4, tx + 0x200),
            set_tile(1, 0, 1, 2, fmt=2, palette=1),
            load_tile(1, 0, 0, 3, 0),
            SYNC_TILE,
            set_tile(1, 0, 1, 2, fmt=2, palette=1),
            *tex_rect(0, 0, 7, 0, 0, 0, 0, 4 << 10, 0),
            *tex_rect(0, 1, 7, 1, 1, 0, 0, 4 << 10, 0),
            SYNC_PIPE,
        ],
        palette
        + bytes(0x100 - len(palette))
        + bytes([3, 1, 4, 1, 5, 9, 2, 6])
        + bytes(0xF8)
        + bytes([0x01, 0x23, 0x45, 0x67]),
    )
    add(
        "copy 8-bit image",
        lambda fb, tx: [
            set_scissor(0, 0, 32 << 2, 16 << 2),
            other_modes(2),
            color_image(1, 32, fb),
            texture_image(1, 16, tx),
            set_tile(0, 1, 2, 0),
            load_tile(0, 0, 0, 15, 3),
            SYNC_LOAD,
            *tex_rect(0, 0, 15, 3, 0, 0, 0, 8 << 10, 1 << 10),
            SYNC_PIPE,
        ],
        bytes(range(64)),
    )
    add(
        "copy block-loaded 16-bit",
        lambda fb, tx: [
            set_scissor(0, 0, 16 << 2, 16 << 2),
            other_modes(2),
            color_image(2, 16, fb),
            texture_image(2, 8, tx),
            set_tile(0, 2, 0, 0),
            load_block(0, 0, 0, 63, 1024),
            SYNC_LOAD,
            set_tile(0, 2, 2, 0),
            *tex_rect(0, 0, 7, 7, 0, 0, 0, 4 << 10, 1 << 10),
            SYNC_PIPE,
        ],
        tex16,
    )
    return cases


def random_cases(count: int, seed: int, first: int) -> list[Case]:
    rng = random.Random(seed)
    cases = []
    for i in range(count):
        n = first + i
        fb, tx = FB0 + n * REGION, TEX0 + n * TEXSPAN
        if rng.random() < 0.4:  # FILL
            size = rng.choice((1, 2, 3))
            width = 32
            sc = sorted(rng.randrange(0, 33 << 2) for _ in range(2))
            sy = sorted(rng.randrange(0, 17 << 2) for _ in range(2))
            field = rng.random() < 0.2
            xs = sorted(rng.randrange(0, 34 << 2) for _ in range(2))
            ys = sorted(rng.randrange(0, 18 << 2) for _ in range(2))
            words = [set_scissor(sc[0], sy[0], sc[1], sy[1], int(field), rng.randrange(2)),
                     other_modes(3), color_image(size, width, fb),
                     fill_color(rng.getrandbits(32)), fill_rect_fx(xs[0], ys[0], xs[1], ys[1]),
                     SYNC_PIPE]  # fmt: skip
            name = f"random fill {n} (size {size})"
            tex = {}
        else:  # COPY of a 16x16 16-bit texture, or CI with a TLUT
            tlut = rng.random() < 0.3
            texture = bytes(rng.getrandbits(8) for _ in range(512))
            mask_s, mask_t = rng.choice((0, 0, 2, 3, 4)), rng.choice((0, 0, 2, 3, 4))
            mirror_s, mirror_t = rng.randrange(2), rng.randrange(2)
            shift_s, shift_t = rng.choice((0, 0, 1, 15)), rng.choice((0, 0, 1, 15))
            tile_word = (0x35 << 56) | (2 << 51) | (4 << 41) | (0 << 32) | (0 << 24)
            tile_word |= (mirror_t << 18) | (mask_t << 14) | (shift_t << 10)
            tile_word |= (mirror_s << 8) | (mask_s << 4) | shift_s
            words = [set_scissor(0, 0, 32 << 2, 16 << 2), other_modes(2, (1 << 47) if tlut
                     else 0), color_image(2, 32, fb), texture_image(2, 16, tx),
                     set_tile(0, 2, 4, 0), load_tile(0, 0, 0, 15, 15), SYNC_LOAD]  # fmt: skip
            if tlut:
                ci4 = rng.random() < 0.5
                words += [texture_image(2, 256, tx), set_tile(7, 0, 0, 0x100),
                          load_tlut(7, 0, 255), SYNC_LOAD]  # fmt: skip
                tile_word = (tile_word & ~(3 << 51)) | ((0 if ci4 else 1) << 51) | (2 << 53)
                tile_word |= rng.randrange(16) << 20
            words.append(tile_word)
            x0, y0 = rng.randrange(0, 24), rng.randrange(0, 12)
            x1, y1 = rng.randrange(x0, 32), rng.randrange(y0, 16)
            s, t = rng.randrange(-64, 640), rng.randrange(-64, 640)
            dsdx = rng.choice((4 << 10, 4 << 10, rng.randrange(-8192, 8192)))
            dtdy = rng.choice((1 << 10, rng.randrange(-4096, 4096)))
            words += [*tex_rect_fx(x0 << 2, y0 << 2, x1 << 2, y1 << 2, 0, s, t, dsdx, dtdy,
                                   flip=rng.random() < 0.3), SYNC_PIPE]  # fmt: skip
            name = f"random copy {n}" + (" tlut" if tlut else "")
            tex = {tx: texture}
        cases.append(Case(name, words, fb, REGION, tex))
    return cases


def run_ours(cases: list[Case], extra: list[int]) -> tuple[bytes, bytes]:
    r = Rig()
    for case in cases:
        for addr, data in case.tex.items():
            r.rdram.load(addr, data)
    r.run([w for case in cases for w in case.words] + extra, 0x20000)
    image = bytes(r.rdram.dump(0, 4 << 20)) + bytes(RDRAM - (4 << 20))
    return image, bytes(r.core.tmem)


def run_theirs(binary: str, cases: list[Case], extra: list[int]) -> tuple[bytes, bytes]:
    image = bytearray(RDRAM)
    for case in cases:
        for addr, data in case.tex.items():
            image[addr : addr + len(data)] = data
    words = [w for case in cases for w in case.words] + extra
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / name for name in ("in.bin", "cmd.bin", "out.bin", "tmem.bin")]
        paths[0].write_bytes(image)
        paths[1].write_bytes(b"".join(w.to_bytes(8, "big") for w in words))
        subprocess.run([binary, *map(str, paths)], check=True, capture_output=True)
        return paths[2].read_bytes(), paths[3].read_bytes()


def compare(cases: list[Case], ours: bytes, theirs: bytes) -> list[str]:
    lines = []
    for case in cases:
        a = ours[case.fb : case.fb + case.length]
        b = theirs[case.fb : case.fb + case.length]
        diff = [i for i in range(case.length) if a[i] != b[i]]
        if diff:
            lines.append(f"DIFFER {case.name}: {len(diff)} bytes, first at +{diff[0]:#x}"
                         f" ours {a[diff[0]:diff[0] + 8].hex()} theirs"
                         f" {b[diff[0]:diff[0] + 8].hex()}")  # fmt: skip
        else:
            lines.append(f"same   {case.name}")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--random", type=int, default=200)
    parser.add_argument("--seed", type=int, default=46, help="random cases' seed")
    args = parser.parse_args()
    binary = os.environ.get("PARALLEL_RDP_RUN")
    if not binary:
        print("PARALLEL_RDP_RUN is not set: build the detector first (module notes)")
        return 2
    cases = named_cases()
    if FB0 + (len(cases) + args.random) * REGION > TEX0:
        print(f"at most {(TEX0 - FB0) // REGION - len(cases)} random cases a run (RDRAM layout)")
        return 2
    cases += random_cases(args.random, args.seed, len(cases))
    extra = [SYNC_FULL]
    ours, ours_tmem = run_ours(cases, extra)
    theirs, theirs_tmem = run_theirs(binary, cases, extra)
    lines = compare(cases, ours, theirs)
    for line in lines:
        print(line)
    same = sum(line.startswith("same") for line in lines)
    tmem_same = ours_tmem == theirs_tmem
    print(
        f"{same} / {len(cases)} cases identical; final TMEM {'identical' if tmem_same else 'DIFFERS'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
