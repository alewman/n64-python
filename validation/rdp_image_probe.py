#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Black-box probe of the RDP's colour image writes and reads in 1-cycle mode (2-cycle
is not drawn) for every format and size, through ares, as validation/rdp_probe.py does for the depth test (its
helpers, its probe program and its rules are used here): what bytes, and what 9th bits, a
primitive leaves in a 4-, 8-, 16- or 32-bit image.

    NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages \\
        python3 validation/rdp_image_probe.py --out DIR [--seed 1]

280 cases, a cell of 32 bytes x 8 lines each in a test area (AREA, 640 bytes a line), its
colour image starting at the cell. The list first writes every cell as a 16-bit image (four
blocks, random colours and coverages, so the bytes and their 9th bits are the RDP's own on
both sides), then the case: one random rectangle or triangle in the case's format and size.
The left half shows the bytes that leaves; the right half, the same cases, is then read as a
16-bit image, each pixel's coverage turned into a grey level (the 9th bits). When the RDP is
done the probe's CPU code shows the area a byte a dot: red the byte, green its low four bits.

The detector is ares (OBSERVED, tier 5: paraLLEl-RDP inside it): it says where our rules and
its part, never which is the console's. Needs numpy and Pillow (system CPython) and the board
importable.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402,F401  (puts the board's src on the path)
import detectors  # noqa: E402
import vi_probe  # noqa: E402
from rdp_probe import (  # noqa: E402
    AA_EN, ALPHA_CVG_SEL, CODE_BYTES, COLOR_ON_CVG, COMBINE_PRIM, CTRL, CVG_X_ALPHA, DL, FB,
    FORCE_BLEND, HEIGHT, IMAGE_READ, LOAD, NO_DITHER, SCRATCH, T0, T1, WIDTH, Z_COMPARE, Z_SOURCE_PRIM, Z_UPDATE, ZB,
    blender, cmd, program, triangle,
)  # fmt: skip

AREA = ZB
AREA_LINE, CELL_BYTES, CELL_LINES, SIDE = 640, 32, 8, 10
IMAGE_ROWS = 28
CELL_PIXELS = (32, 32, 16, 8)  # by size: a 4-bit image's pixel is a byte (DOC: "as bytes")
LINE_PIXELS = (640, 640, 320, 160)
FORMATS = ("RGBA", "YUV", "CI", "IA", "I", "5", "6", "7")


def image_cases(seed: int):
    rng = random.Random(seed)
    out = []
    for i in range(SIDE * IMAGE_ROWS):
        size = (1, 1, 2, 3, 0)[i % 5]
        fmt = rng.randrange(5)
        modes = rng.randrange(4) << 8 | rng.choice((0, 1, 3, 3)) << 38 | 3 << 36
        if rng.random() < 0.7:
            modes |= IMAGE_READ
        if rng.random() < 0.5:
            modes |= FORCE_BLEND
        if rng.random() < 0.5:
            modes |= AA_EN
        if rng.random() < 0.2:
            modes |= CVG_X_ALPHA
        if rng.random() < 0.2:
            modes |= ALPHA_CVG_SEL
        if rng.random() < 0.15:
            modes |= COLOR_ON_CVG
        # IN * A + MEM * (1 - A), IN * A + MEM * memory coverage, or IN alone
        modes |= rng.choice((blender(0, 0, 1, 0), blender(0, 0, 1, 1), blender(0, 3, 0, 3)))
        wide = CELL_PIXELS[size]
        if rng.random() < 0.5:
            x0, y0 = rng.randrange(wide * 2), rng.randrange(CELL_LINES * 2)
            shape = ("rect", x0, y0, rng.randint(x0 + 1, wide * 4), rng.randint(y0 + 1, 32))
        else:
            shape = ("tri", [(rng.uniform(0, wide), rng.uniform(0, CELL_LINES)) for _ in "123"])
        out.append({"fmt": fmt, "size": size, "modes": modes, "shape": shape,
                    "colour": rng.randrange(1 << 32),
                    "before": [(rng.randrange(1 << 24), rng.randrange(8)) for _ in range(4)]})
    return out


def image_cell(i: int, half: int):
    return half * SIDE + i % SIDE, i // SIDE


def image_list(case_list, start=0):
    full = (AREA_LINE * 4) << 12 | (IMAGE_ROWS * CELL_LINES * 4)
    words = [cmd(0x3C, COMBINE_PRIM), cmd(0x38, 0xF8F8F8FF), cmd(0x39, 0), cmd(0x2D, full),
             cmd(0x3F, 2 << 51 | (LINE_PIXELS[2] - 1) << 32 | AREA)]

    def rect(x0, y0, x1, y1):  # quarter pixels
        return cmd(0x36, x1 << 44 | y1 << 32 | x0 << 12 | y0)

    for half in (0, 1):
        for i, case in enumerate(case_list):
            cx, cy = image_cell(i, half)
            for k, (colour, cvg) in enumerate(case["before"]):
                # coverage 8 x alpha = 32n / 256, then wrapped onto the full 7: n - 1
                x, y = cx * 16 + 8 * (k & 1), cy * CELL_LINES + 4 * (k >> 1)
                words += [cmd(0x27), cmd(0x2F, NO_DITHER | CVG_X_ALPHA | 1 << 8 | blender(0, 3, 0, 3)),
                          cmd(0x3A, colour << 8 | min(255, 32 * (cvg + 1))),
                          rect(x * 4, y * 4, (x + 8) * 4, (y + 4) * 4)]
    for half in (0, 1):
        for i, case in enumerate(case_list):
            cx, cy = image_cell(i, half)
            size = case["size"]
            base = AREA + cy * CELL_LINES * AREA_LINE + cx * CELL_BYTES + start
            words += [cmd(0x27),
                      cmd(0x3F, case["fmt"] << 53 | size << 51 | (LINE_PIXELS[size] - 1) << 32 | base),
                      cmd(0x2D, (CELL_PIXELS[size] * 4) << 12 | CELL_LINES * 4),
                      cmd(0x2F, case["modes"]), cmd(0x3A, case["colour"])]
            shape = case["shape"]
            words += [rect(*shape[1:])] if shape[0] == "rect" else triangle(0x08, shape[1])
    words += [cmd(0x27), cmd(0x3F, 2 << 51 | (LINE_PIXELS[2] - 1) << 32 | AREA), cmd(0x2D, full),
              cmd(0x2E, 0x8000),  # as rdp_probe's readout: the largest dz, no blend shift
              cmd(0x2F, NO_DITHER | IMAGE_READ | FORCE_BLEND | Z_SOURCE_PRIM | (3 << 8)
                  | blender(2, 3, 3, 1)),
              rect(SIDE * 16 * 4, 0, 2 * SIDE * 16 * 4, IMAGE_ROWS * CELL_LINES * 4), cmd(0x29)]
    return b"".join(struct.pack(">Q", w) for w in words), words


#: --family cvg: a shape covering n of a pixel's eight samples, n = 1-8 (quarter pixels, or
#: a triangle's points in pixels for 7, which no rectangle gives)
CVG_SHAPES = (
    ("rect", 0, 0, 1, 1), ("rect", 0, 0, 1, 4), ("rect", 0, 0, 3, 2), ("rect", 0, 0, 2, 4),
    ("rect", 0, 0, 3, 3), ("rect", 0, 0, 3, 4), ("tri", (1.0, -2), (-1.05, 3), (9, 3)),
    ("rect", 0, 0, 4, 4),
)  # fmt: skip
CVG_LEFT, CVG_TOP, CVG_WIDE = 8, 8, 128


def depth_list(case_list):
    """--family depth: each cell, as before (four random blocks), is a case's depth image at
    a start 0-3 bytes off the cell; the case draws 14 x 8 pixels (none reach the next cell) at a random primitive
    depth with z_update_en, half of them with z_compare_en, its colours going elsewhere. The
    bytes and 9th bits left say where depth is written and, by the pixels that failed, where
    it is read."""
    full = (AREA_LINE * 4) << 12 | (IMAGE_ROWS * CELL_LINES * 4)
    dl, words = image_list(case_list)
    first = words.index(cmd(0x27), 5 + 2 * 4 * 4 * len(case_list))  # the cases' first word
    last = len(words) - 7  # the readout's first word (``image_list``'s end)
    middle = []
    for half in (0, 1):
        for i, case in enumerate(case_list):
            cx, cy = image_cell(i, half)
            base = AREA + cy * CELL_LINES * AREA_LINE + cx * CELL_BYTES + i % 4
            z = case["colour"] >> 17  # 15 bits; the primitive's dz from the case too
            modes = NO_DITHER | FORCE_BLEND | Z_SOURCE_PRIM | Z_UPDATE | blender(0, 3, 0, 3)
            modes |= (Z_COMPARE if i & 4 else 0) | (case["modes"] & 0x300) << 2  # z_mode
            middle += [cmd(0x27), cmd(0x3F, 2 << 51 | (LINE_PIXELS[2] - 1) << 32 | SCRATCH),
                       cmd(0x3E, base), cmd(0x2D, full), cmd(0x2F, modes),
                       cmd(0x2E, z << 16 | 1 << (case["colour"] & 15)), cmd(0x3A, 0xFFFFFFFF),
                       cmd(0x36, (14 * 4) << 44 | (CELL_LINES * 4) << 32)]
    words = words[:first] + middle + words[last:]
    return b"".join(struct.pack(">Q", w) for w in words), words


def cvg_dot(cvg: int, alpha: int):
    return CVG_LEFT + alpha % CVG_WIDE, CVG_TOP + 2 * (cvg - 1) + alpha // CVG_WIDE


def cvg_list():
    """Every coverage with every alpha under cvg_x_alpha and alpha_cvg_select: a dot each of a
    32-bit image, white over black by the blender's alpha (IN * A + MEM * (1 - A)), so red
    shows that alpha's top five bits, and the coverage wrapped onto the full 7 shows less one
    in the alpha byte. A dot whose coverage came to 0 keeps the background, 0x01010100."""
    full = (LINE_PIXELS[3] * 4) << 12 | (IMAGE_ROWS * CELL_LINES * 4)
    words = [cmd(0x3C, COMBINE_PRIM), cmd(0x38, 0), cmd(0x39, 0), cmd(0x2D, full),
             cmd(0x3F, 3 << 51 | (LINE_PIXELS[3] - 1) << 32 | AREA),
             cmd(0x2F, 3 << 52), cmd(0x37, 0x01010100 << 32 | 0x01010100),
             cmd(0x36, (LINE_PIXELS[3] * 4) << 44 | (IMAGE_ROWS * CELL_LINES * 4) << 32),
             cmd(0x27), cmd(0x2F, NO_DITHER | AA_EN | FORCE_BLEND | CVG_X_ALPHA | ALPHA_CVG_SEL
                            | 1 << 8 | blender(0, 0, 1, 0))]
    for cvg, shape in enumerate(CVG_SHAPES, 1):
        for alpha in range(256):
            x, y = cvg_dot(cvg, alpha)
            words += [cmd(0x27), cmd(0x3A, 0xFFFFFF00 | alpha),
                      cmd(0x2D, x * 4 << 44 | y * 4 << 32 | (x + 1) * 4 << 12 | (y + 1) * 4)]
            if shape[0] == "rect":
                x0, y0, x1, y1 = shape[1:]
                words.append(cmd(0x36, (4 * x + x1) << 44 | (4 * y + y1) << 32
                                 | (4 * x + x0) << 12 | (4 * y + y0)))  # fmt: skip
            else:
                words += triangle(0x08, [(x + u, y + v) for u, v in shape[1:]])
    words += [cmd(0x27), cmd(0x29)]
    return b"".join(struct.pack(">Q", w) for w in words), words


def cvg_report(a, b, row0):
    """[coverage - 1][alpha] -> (red, the alpha byte) for ares (a) and the board (b)."""
    def value(p, cvg, alpha):
        x, y = cvg_dot(cvg, alpha)
        cells = [p[y - row0, 4 * x + k] for k in (0, 3)]
        return [int(c[0]) & 0xF0 | int(c[1]) >> 4 for c in cells]

    return [[[value(p, cvg, alpha) for alpha in range(256)] for cvg in range(1, 9)]
            for p in (a, b)]


def show_bytes_code() -> list[int]:
    """Wait for the RDP's interrupt (MI_INTERRUPT bit 5), then show the area."""
    lui, ori, sw, addiu = vi_probe.lui, vi_probe.ori, vi_probe.sw, vi_probe.addiu
    t2, t3, t4, t5 = 10, 11, 12, 13
    lines = IMAGE_ROWS * CELL_LINES * AREA_LINE
    words = [lui(T0, 0xA430),
             0x8C000000 | T0 << 21 | T1 << 16 | 0x08,  # lw t1, 8(t0)
             0,
             0x30000000 | T1 << 21 | T1 << 16 | 0x20,  # andi t1, t1, 0x20
             0x10000000 | T1 << 21 | 0xFFFC, 0]  # beq t1, zero, the lw; nop
    words += [lui(T0, 0xA000 | AREA >> 16), ori(T0, T0, AREA), lui(t2, 0xA000 | FB >> 16),
              ori(t2, t2, FB), lui(t3, (AREA + lines) >> 16 | 0xA000), ori(t3, t3, AREA + lines)]
    words += [0x90000000 | T0 << 21 | T1 << 16,  # lbu t1, 0(t0)
              addiu(T0, T0, 1),
              T1 << 16 | t4 << 11 | 24 << 6,  # sll t4, t1, 24
              0x30000000 | T1 << 21 | t5 << 16 | 15,  # andi t5, t1, 15
              t5 << 16 | t5 << 11 | 20 << 6,  # sll t5, t5, 20
              t4 << 21 | t5 << 16 | t4 << 11 | 0x25,  # or t4, t4, t5
              ori(t4, t4, 0xE0), sw(t4, 0, t2),
              0x14000000 | T0 << 21 | t3 << 16 | 0xFFF7,  # bne t0, t3, the lbu
              addiu(t2, t2, 4)]
    return words


def show_bytes(rdram) -> None:
    """``show_bytes_code``'s work, for the board's side (the CPU is not part of the probe)."""
    area = rdram.dump(AREA, IMAGE_ROWS * CELL_LINES * AREA_LINE)
    rdram.load(FB, b"".join(bytes((v, (v & 15) << 4, 0, 0xE0)) for v in area))


def image_report(case_list, a, b, row0):
    """Per case, the bytes (left) and coverages (right) that differ, by format and size."""
    rows, table = [], {}
    for i, case in enumerate(case_list):
        row = {k: case[k] for k in ("fmt", "size", "modes", "shape", "colour", "before")}
        row["case"] = i
        key = f"{FORMATS[case['fmt']]}{4 << case['size']}"
        entry = table.setdefault(key, [0, 0, 0])
        entry[2] += 1
        for half, name in enumerate(("bytes", "cvg")):
            cx, cy = image_cell(i, half)
            y0, x0 = cy * CELL_LINES - row0, cx * CELL_BYTES
            xs = slice(max(8, x0), min(WIDTH - 8, x0 + CELL_BYTES))  # ares shows 8-631
            ya = slice(max(0, y0), y0 + CELL_LINES)
            value = [(p[ya, xs, 0] & 0xF0) | (p[ya, xs, 1] >> 4) for p in (a, b)]
            row[name] = int((value[0] != value[1]).sum())
            row[f"ares_{name}"] = value[0].tolist()
            row[f"ours_{name}"] = value[1].tolist()
            entry[half] += row[name] == 0
        rows.append(row)
    return rows, table


def probe_program(dl_end: int) -> bytes:
    """rdp_probe's program with ``show_bytes_code`` before its last loop."""
    code = program(dl_end).rstrip(b"\0")
    words = [w for (w,) in struct.iter_unpack(">I", code + bytes(-len(code) % 4))]
    end = words.index(0x1000FFFF)
    words = words[:end] + show_bytes_code() + [0x1000FFFF, 0]
    code = b"".join(struct.pack(">I", w) for w in words)
    assert len(code) <= CODE_BYTES
    return code + bytes(CODE_BYTES - len(code))


def board_picture(blob: bytes, words) -> list:
    from n64_python import N64

    board = N64().board
    board.rdram.initialised()
    board.rdram.load(LOAD, blob)
    core = board.rdp.core
    for w in words:
        core.push(w)
    core.drain()
    show_bytes(board.rdram)
    vi = board.vi
    vi.regs[0], vi.regs[1] = CTRL, FB
    for offset, value in vi_probe.VI_REGS:
        vi.regs[offset >> 2] = value
    rows = []
    for y in range(HEIGHT - 1):
        line = vi.line_pixels(WIDTH, y << 10)
        rows.append([tuple(line[3 * x : 3 * x + 3]) for x in range(WIDTH)])
    return rows


def main() -> int:
    import numpy as np

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--start", type=int, default=0,
                        help="bytes every case's image is moved by (its alignment)")
    parser.add_argument("--family", choices=("images", "cvg", "depth"), default="images",
                        help="cvg: every coverage times every alpha (no seed); depth: depth "
                        "images at starts 0-3")
    parser.add_argument("--board-only", action="store_true", help="skip ares (reuse DIR/ares)")
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    case_list = image_cases(args.seed)
    if args.family == "cvg":
        dl, words = cvg_list()
    elif args.family == "depth":
        dl, words = depth_list(case_list)
    else:
        dl, words = image_list(case_list, args.start)
    blob = probe_program(DL + len(dl)) + bytes(DL - FB) + dl
    if not args.board_only:
        nust64 = os.environ.get("NUST64")
        if not nust64:
            detectors.missing("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)")
        (out / "probe.elf").write_bytes(vi_probe.elf(blob, 0x80000000 | LOAD))
        subprocess.run([nust64, "--elf", str(out / "probe.elf"), "-n", "RDP PROBE"],
                       check=True, stdout=subprocess.DEVNULL)  # fmt: skip
        rom = next(out.glob("probe*.z64"))
        detectors.run("ares", out / "ares", rom=rom, frames=60, frames_at=[60], audio=False)
    shots = detectors.load(out / "ares")
    theirs = np.asarray(detectors.read_rgb(shots.pictures[max(shots.pictures)])).astype(int)
    ours = np.array(board_picture(blob, words), dtype=int)
    best = None
    for dy in range(-4, 5):
        a = theirs[max(dy, 0) : max(dy, 0) + ours.shape[0] - max(-dy, 0)]
        b = ours[max(-dy, 0) : max(-dy, 0) + a.shape[0]]
        if a.shape[1] != b.shape[1] or not len(a):
            continue
        same = int((np.abs(a - b).max(2) == 0).sum())
        if best is None or same > best[0]:
            best = (same, dy, a, b)
    _same, dy, a, b = best
    if args.family == "cvg":
        theirs, ours = cvg_report(a, b, max(-dy, 0))
        (out / "report.json").write_text(
            json.dumps({"label": shots.label, "ares": theirs, "ours": ours}) + "\n",
            encoding="utf-8")  # fmt: skip
        for cvg, (row, own) in enumerate(zip(theirs, ours), 1):
            wrong = [alpha for alpha in range(256) if row[alpha] != own[alpha]]
            print(f"  coverage {cvg}: {256 - len(wrong)} / 256 alphas alike; apart {wrong}")
        # the fit: with coverage * alpha + K, the bounds each pair below alpha 255 puts on K
        low, high = -(1 << 30), 1 << 30
        for cvg, row in enumerate(theirs, 1):
            for alpha, (red, a_byte) in enumerate(row[:255]):
                left = 0 if (red, a_byte) == (1, 0) else (a_byte >> 5) + 1
                low = max(low, 256 * left - cvg * alpha)
                high = min(high, 256 * left + 255 - cvg * alpha)
        print(f"  coverage left = (coverage * alpha + K) >> 8 for alphas 0-254: K {low} to {high}")
        print("  alpha 255 leaves", [(row[255][1] >> 5) + 1 for row in theirs])
        print(shots.label)
        return 0
    rows, table = image_report(case_list, a, b, max(-dy, 0))
    (out / "report.json").write_text(
        json.dumps({"label": shots.label, "seed": args.seed, "dy": dy, "table": table,
                    "cases": rows}) + "\n", encoding="utf-8")  # fmt: skip
    if args.family == "depth":
        for key in (0, 1, 2, 3):
            group = [r for r in rows if r["case"] % 4 == key]
            print(f"  start {key}: bytes {sum(r['bytes'] == 0 for r in group)} / {len(group)}, "
                  f"9th bits {sum(r['cvg'] == 0 for r in group)} / {len(group)}")
        print(shots.label)
        return 0
    total = Counter()
    for key, (data, cvg, n) in sorted(table.items()):
        print(f"  {key:7} bytes {data} / {n}, 9th bits {cvg} / {n}")
        total.update({"bytes": data, "cvg": cvg, "n": n})
    print(f"seed {args.seed}: cases with the same bytes {total['bytes']} / {total['n']}, the "
          f"same 9th bits {total['cvg']} / {total['n']}; {shots.label}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
