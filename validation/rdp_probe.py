#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Black-box probes of the RDP's depth test and coverage write through ares: random
1-cycle triangles over a memory image of our making, the colour and the coverage each
leaves, matched dot for dot against the board's RDP on the same image and list.

    NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages \\
        python3 validation/rdp_probe.py --out DIR [--seed 1] [--family zcvg]

The probe program is ours, MIPS words as validation/vi_probe.py writes them (no
assembler; nust64 and libdragon's open IPL3 make it a ROM): it sets the VI to show a
32-bit 640 x 240 image 1:1 with every filter off (VI_CTRL 0x303: no AA, no dither filter,
no gamma), clears DPC_STATUS's XBUS, FREEZE and FLUSH and points DPC_START and DPC_END at
a display list that follows the image and a 16-bit depth image in the ROM's segment.

The list: one cell of 16 x 16 pixels per case, each with its own other modes, primitive
colour and depth and one random triangle (``0x08``, the primitive depth; or ``0x09``, its
own Z coefficients), drawn twice: in the left half (dots 8-311), then read out, and in
the right half (dots 328-631) as it is. The readout is a 1-cycle rectangle over the left
half with the blender P = blend colour, A = 0, M = fog colour (0xF8F8F8), B = memory
coverage, force_blend and coverage save: each dot becomes 31 x (memory coverage + 1), so
the left half shows the coverage each case wrote and the right half its colour. The
memory image (colour, coverage in the alpha's top three bits) is random per case
(``frame_images``); the depth image is written by the list itself first (``depth_quadrants``:
four rectangles a cell from the primitive depth, their colour sent to a scratch image), so
its dz codes, half of them in the 9th bits, are the RDP's own on both sides.

The detector is ares (validation/detectors.py; OBSERVED, tier 5: paraLLEl-RDP inside
ares, the only RDP detector this repository runs; parallel-rdp itself is not in the GPL
tool repositories). The board's side is ``RDPCore`` on the same memory and words, read
through ``VI.line_pixels``. A detector, not a judge: it says where our rules and ares's
part, never which is the console's.

Needs numpy and Pillow (system CPython) and the board importable.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402,F401  (puts the board's src on the path)
import detectors  # noqa: E402
import vi_probe  # noqa: E402

WIDTH, HEIGHT = 640, 240
LOAD = vi_probe.LOAD_ADDRESS  # physical address of the program's first word
CODE_BYTES = 0x400
FB = LOAD + CODE_BYTES
ZB = FB + WIDTH * HEIGHT * 4
DL = ZB + WIDTH * HEIGHT * 2
SCRATCH = 0x200000  # a colour image for the depth pass's own colour writes
CTRL = 0x303  # 32-bit, AA mode 3 (replicate, no AA), no dither filter, no gamma
CELL = 16
COLS = 19  # cells across a half: dots 8 .. 8 + 19 * 16 = 312
ROWS = 14  # 14 * 16 = 224 of the 237 rows ares shows
HALF = 320
DPC_BASE = 0xA4100000
T0, T1 = 8, 9

# other modes bits (DOC: Set Other Modes)
FORCE_BLEND, ALPHA_CVG_SEL, CVG_X_ALPHA = 1 << 14, 1 << 13, 1 << 12
COLOR_ON_CVG, IMAGE_READ, Z_UPDATE, Z_COMPARE = 1 << 7, 1 << 6, 1 << 5, 1 << 4
AA_EN, Z_SOURCE_PRIM = 1 << 3, 1 << 2
NO_DITHER = (3 << 38) | (3 << 36)
#: combine: RGB and alpha both D = primitive, both cycles (pixel.COMBINE_FIELDS)
COMBINE_PRIM = (
    (15 << 52) | (31 << 47) | (7 << 44) | (7 << 41) | (15 << 37) | (31 << 32) | (15 << 28)
    | (15 << 24) | (7 << 21) | (7 << 18) | (3 << 15) | (7 << 12) | (3 << 9) | (3 << 6)
    | (7 << 3) | 3
)


def blender(p, a, m, b):
    """Both cycles' blender selectors, as Set Other Modes holds them (bits 31:16)."""
    word = 0
    for c in (0, 1):
        word |= p << (30 - 2 * c) | a << (26 - 2 * c) | m << (22 - 2 * c) | b << (18 - 2 * c)
    return word


def cmd(op, low=0):
    return (op << 56) | (low & 0x00FFFFFFFFFFFFFF)


def triangle(op, pts, z=None):
    """Words of a triangle through three points (pixels, floats) with the edge walker's
    setup (DOC: Fill Triangle): YH, YM, YL in quarter lines, XH and XM at YH's line, XL at
    YM, slopes s15.16. ``z``: (z, dz/dx, dz/dy) in s15.16 for opcode 0x09."""
    (x0, y0), (x1, y1), (x2, y2) = sorted(pts, key=lambda p: p[1])
    q = lambda v: int(round(v * 4))  # noqa: E731
    yh, ym, yl = q(y0), q(y1), q(y2)
    y0, y1, y2 = yh / 4, ym / 4, yl / 4

    def slope(xa, ya, xb, yb):
        return (xb - xa) / (yb - ya) if yb != ya else 0.0

    sh, sm, sl = slope(x0, y0, x2, y2), slope(x0, y0, x1, y1), slope(x1, y1, x2, y2)
    top = (yh & ~3) / 4
    xh = x0 + sh * (top - y0)
    xm = x0 + sm * (top - y0)
    xl = x1
    # the major edge on the left when the middle vertex lies right of it
    xmaj = x0 + sh * (y1 - y0)
    lmajor = x1 > xmaj
    f = lambda v: int(round(v * 65536)) & 0xFFFFFFFF  # noqa: E731
    w0 = cmd(op, (int(lmajor) << 55) | (yl & 0x3FFF) << 32 | (ym & 0x3FFF) << 16 | (yh & 0x3FFF))
    words = [w0, f(xl) << 32 | f(sl), f(xh) << 32 | f(sh), f(xm) << 32 | f(sm)]
    if z is not None:
        zv, dzdx, dzdy = z
        dzde = dzdy + dzdx * sh
        g = lambda v: int(round(v)) & 0xFFFFFFFF  # noqa: E731
        # z at the major edge of YH's line
        z_top = zv + dzdx * (xh - x0) + dzdy * (top - y0)
        words += [g(z_top) << 32 | g(dzdx), g(dzde) << 32 | g(dzdy)]
    return words


def cases(seed: int, family: str):
    """One random case a cell: (modes, prim colour, prim depth, triangle points relative
    to the cell, z or None, memory colour/coverage/depth generator seed)."""
    rng = random.Random(seed)
    out = []
    for _ in range(COLS * ROWS):
        z_mode = rng.randrange(4)
        if family == "zcorner":  # the classified corners: interpenetrating and decal only
            z_mode = rng.choice((1, 3))
        cvg_dest = rng.randrange(4)
        modes = NO_DITHER | IMAGE_READ | Z_COMPARE | AA_EN | ALPHA_CVG_SEL
        modes |= blender(0, 0, 1, 1)  # SM64's AA opaque surface: IN * A + MEM * memory cvg
        modes |= z_mode << 10 | cvg_dest << 8
        if rng.random() < 0.7:
            modes |= Z_UPDATE
        if family == "mixed":
            if rng.random() < 0.15:
                modes |= FORCE_BLEND
            if rng.random() < 0.15:
                modes |= COLOR_ON_CVG
            if rng.random() < 0.15:
                modes &= ~AA_EN
        prim_z = rng.randrange(0x7FFF)
        use_prim = rng.random() < 0.5
        if use_prim:
            modes |= Z_SOURCE_PRIM
        dz = rng.choice((0, 1, 2, 4, 16, 64, 256, 0x400, 0x1000))
        pts = [(rng.uniform(1, CELL - 1), rng.uniform(1, CELL - 1)) for _ in range(3)]
        z = None
        if not use_prim:
            z = (prim_z * 65536, rng.choice((0, 1, -1, 64, -64, 4096)) * 65536 / 8,
                 rng.choice((0, 1, -1, 64, -64, 4096)) * 65536 / 8)
        colour = tuple(rng.randrange(256) for _ in range(3))
        out.append({"modes": modes, "colour": colour, "prim_depth": (prim_z << 16) | dz,
                    "pts": pts, "z": z, "mem": rng.randrange(1 << 30)})
    return out


def frame_images(case_list):
    """The colour image (32-bit) before the list: per case's cell, random colours and
    coverages (half the cells all 7), in both halves alike. The depth image starts zero;
    the list writes it (``depth_quadrants``)."""
    fb = bytearray(WIDTH * HEIGHT * 4)
    zb = bytearray(WIDTH * HEIGHT * 2)
    for i, case in enumerate(case_list):
        rng = random.Random(case["mem"])
        full = rng.random() < 0.5
        cx, cy = 8 + (i % COLS) * CELL, (i // COLS) * CELL
        for y in range(cy, cy + CELL):
            for x in range(cx, cx + CELL):
                r, g, b = (rng.randrange(256) for _ in range(3))
                cvg = 7 if full or rng.random() < 0.3 else rng.randrange(8)
                for xx in (x, x + HALF):
                    struct.pack_into(">I", fb, 4 * (y * WIDTH + xx),
                                     r << 24 | g << 16 | b << 8 | cvg << 5)  # fmt: skip
    return bytes(fb), bytes(zb)


def depth_quadrants(case):
    """The depth image under a case's cell, four 8 x 8 quadrants each (primitive z, dz):
    z spread round the case's own depth, dz (so the stored dz code) random."""
    rng = random.Random(case["mem"] ^ 0x5A5A)
    z = case["prim_depth"] >> 16
    out = []
    for _ in range(4):
        spread = rng.choice((0, 1, 8, 64, 512))
        zq = max(0, min(0x7FFF, z + rng.randint(-spread, spread)))
        out.append((zq, rng.choice((1, 2, 4, 16, 64, 256, 0x400, 0x1000, 0x4000))))
    return out


def display_list(case_list):
    words = [
        cmd(0x3E, ZB),  # depth image
        cmd(0x2D, (0 << 44) | (0 << 32) | (WIDTH * 4) << 12 | (HEIGHT * 4)),  # scissor
        cmd(0x3C, COMBINE_PRIM),
        cmd(0x38, 0xF8F8F8FF),  # fog colour (the readout's M)
        cmd(0x39, 0x00000000),  # blend colour (the readout's P)
        # the depth image first, its colour writes sent to a scratch image (SCRATCH)
        cmd(0x3F, (3 << 51) | (WIDTH - 1) << 32 | SCRATCH),
        cmd(0x2F, NO_DITHER | Z_SOURCE_PRIM | Z_UPDATE | (3 << 8)),
    ]
    for i, case in enumerate(case_list):
        for half in (0, HALF):
            cx, cy = 8 + half + (i % COLS) * CELL, (i // COLS) * CELL
            for k, (zq, dz) in enumerate(depth_quadrants(case)):
                x0, y0 = cx + 8 * (k & 1), cy + 8 * (k >> 1)
                words += [cmd(0x2E, zq << 16 | dz),
                          cmd(0x36, (x0 + 8) * 4 << 44 | (y0 + 8) * 4 << 32 | x0 * 4 << 12 | y0 * 4)]
    words += [cmd(0x27), cmd(0x3F, (3 << 51) | (WIDTH - 1) << 32 | FB)]  # colour image RGBA32
    for half in (0, HALF):
        for i, case in enumerate(case_list):
            cx, cy = 8 + half + (i % COLS) * CELL, (i // COLS) * CELL
            r, g, b = case["colour"]
            words += [cmd(0x27), cmd(0x2F, case["modes"]),
                      cmd(0x3A, r << 24 | g << 16 | b << 8 | 0xFF),
                      cmd(0x2E, case["prim_depth"])]
            pts = [(cx + px, cy + py) for px, py in case["pts"]]
            words += triangle(0x09 if case["z"] else 0x08, pts, case["z"])
        if half == 0:
            # the readout over the left half: every dot 31 * (memory coverage + 1)
            words += [cmd(0x27), cmd(0x2F, NO_DITHER | IMAGE_READ | FORCE_BLEND | (3 << 8)
                                   | Z_SOURCE_PRIM | blender(2, 3, 3, 1)),
                      cmd(0x2E, 0x8000),
                      cmd(0x36, (8 + COLS * CELL) * 4 << 44 | (ROWS * CELL * 4) << 32 | (8 * 4) << 12)]
    words += [cmd(0x29)]  # SYNC_FULL
    return b"".join(struct.pack(">Q", w) for w in words), words


#: other modes bits for the alpha-compare family (DOC: Set Other Modes)
DITHER_ALPHA, ALPHA_COMPARE = 1 << 1, 1 << 0
TWO_CYCLE = 1 << 52


def alpha_cases(seed: int):
    """The ``alphacmp`` family: one flat 16 x 16 rectangle a cell, the combiner's alpha the
    primitive's (A, spread over 0-255 across the cells), alpha compare on, the blend
    colour's alpha (B) random; the left half with dither_alpha_en, the right half without
    (the control: pass when A >= B). ``alpha_dither``: Set Other Modes' alpha dither
    select (3 off; 2 noise), ``cycle2`` 2-cycle mode."""
    rng = random.Random(seed)
    n = COLS * ROWS
    out = []
    for i in range(n):
        out.append({"a": (i * 255) // (n - 1), "b": rng.randrange(256),
                    "alpha_dither": 3 if rng.random() < 0.75 else rng.randrange(3),
                    "cycle2": rng.random() < 0.25})
    return out


def alpha_list(case_list):
    """The family's list over a black 32-bit image: a white rectangle a cell, written as it
    is (blending off: no AA, no force_blend), so a dot is white where the compare passed."""
    words = [cmd(0x2D, (WIDTH * 4) << 12 | (HEIGHT * 4)), cmd(0x3C, COMBINE_PRIM),
             cmd(0x3F, (3 << 51) | (WIDTH - 1) << 32 | FB)]
    for half in (0, HALF):
        for i, case in enumerate(case_list):
            cx, cy = 8 + half + (i % COLS) * CELL, (i // COLS) * CELL
            modes = (3 << 38) | case["alpha_dither"] << 36 | ALPHA_COMPARE
            if half == 0:
                modes |= DITHER_ALPHA
            if case["cycle2"]:
                modes |= TWO_CYCLE
            words += [cmd(0x27), cmd(0x2F, modes),
                      cmd(0x39, 0xFFFFFF00 | case["b"]),
                      cmd(0x3A, 0xFFFFFF00 | case["a"]),
                      cmd(0x36, (cx + CELL) * 4 << 44 | (cy + CELL) * 4 << 32 | cx * 4 << 12 | cy * 4)]
    words += [cmd(0x29)]
    return b"".join(struct.pack(">Q", w) for w in words), words


def alpha_report(case_list, a, b, row0):
    """Per case, the dots that passed on each side (white: every channel above 128)."""
    rows = []
    tot = {"left": [0, 0], "right": [0, 0]}
    for i, case in enumerate(case_list):
        cx, cy = 8 + (i % COLS) * CELL, (i // COLS) * CELL - row0
        if cy < 0 or cy + CELL > a.shape[0]:
            continue
        row = dict(case, case=i)
        for side, off in (("left", 0), ("right", HALF)):
            sl = (slice(cy, cy + CELL), slice(cx + off, cx + off + CELL))
            row[f"ares_{side}"] = int((a[sl].min(2) > 128).sum())
            row[f"ours_{side}"] = int((b[sl].min(2) > 128).sum())
            tot[side][0] += row[f"ares_{side}"] == row[f"ours_{side}"]
            tot[side][1] += 1
        rows.append(row)
    return rows, tot


def program(dl_end: int) -> bytes:
    lui, ori, sw = vi_probe.lui, vi_probe.ori, vi_probe.sw
    words = [lui(T0, vi_probe.VI_BASE >> 16)]
    words += [lui(T1, FB >> 16), ori(T1, T1, FB), sw(T1, 0x04, T0)]
    for offset, value in vi_probe.VI_REGS:
        words += [lui(T1, value >> 16), ori(T1, T1, value), sw(T1, offset, T0)]
    words += [lui(T1, CTRL >> 16), ori(T1, T1, CTRL), sw(T1, 0x00, T0)]
    words += [lui(T0, DPC_BASE >> 16), ori(T1, 0, 0x15), sw(T1, 0x0C, T0)]
    words += [lui(T1, DL >> 16), ori(T1, T1, DL), sw(T1, 0x00, T0)]
    words += [lui(T1, dl_end >> 16), ori(T1, T1, dl_end), sw(T1, 0x04, T0)]
    words += [0x1000FFFF, 0]  # b . ; nop
    code = b"".join(struct.pack(">I", w) for w in words)
    assert len(code) <= CODE_BYTES
    return code + bytes(CODE_BYTES - len(code))


def board_picture(blob: bytes, words) -> list:
    from n64_python import N64

    machine = N64()
    board = machine.board
    board.rdram.initialised()
    board.rdram.load(LOAD, blob)
    core = board.rdp.core
    for w in words:
        core.push(w)
    core.drain()
    vi = board.vi
    vi.regs[0] = CTRL
    vi.regs[1] = FB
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
    parser.add_argument("--family", choices=("zcvg", "mixed", "zcorner", "alphacmp"),
                        default="zcvg")
    parser.add_argument("--board-only", action="store_true", help="skip ares (reuse DIR/ares)")
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    if args.family == "alphacmp":
        case_list = alpha_cases(args.seed)
        fb, zb = bytes(WIDTH * HEIGHT * 4), bytes(WIDTH * HEIGHT * 2)
        dl, words = alpha_list(case_list)
    else:
        case_list = cases(args.seed, args.family)
        fb, zb = frame_images(case_list)
        dl, words = display_list(case_list)
    blob = program(DL + len(dl)) + fb + zb + dl
    if not args.board_only:
        nust64 = os.environ.get("NUST64")
        if not nust64:
            detectors.missing("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)")
        (out / "probe.elf").write_bytes(vi_probe.elf(blob, 0x80000000 | LOAD))
        subprocess.run([nust64, "--elf", str(out / "probe.elf"), "-n", "RDP PROBE"],
                       check=True, stdout=subprocess.DEVNULL)  # fmt: skip
        rom = next(out.glob("probe*.z64"))
        detectors.run("ares", out / "ares", rom=rom, frames=40, frames_at=[40], audio=False)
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
    row0 = max(-dy, 0)
    if args.family == "alphacmp":
        rows, tot = alpha_report(case_list, a, b, row0)
        np.save(out / "ours.npy", b)
        np.save(out / "theirs.npy", a)
        (out / "report.json").write_text(json.dumps({"label": shots.label, "seed": args.seed,
                                                     "dy": dy, "totals": tot, "cases": rows},
                                                    indent=1) + "\n", encoding="utf-8")
        print(f"seed {args.seed} alphacmp: cells with the same passing count, dither_alpha_en "
              f"{tot['left'][0]} / {tot['left'][1]}, without {tot['right'][0]} / "
              f"{tot['right'][1]}; {shots.label}")
        return 0
    report = {"label": shots.label, "seed": args.seed, "family": args.family, "dy": dy,
              "cases": len(case_list), "cvg": [0, 0], "colour": [0, 0], "by_case": []}
    bad_cases = []
    for i, case in enumerate(case_list):
        cx, cy = 8 + (i % COLS) * CELL, (i // COLS) * CELL - row0
        if cy < 0 or cy + CELL > a.shape[0]:
            continue
        sl = (slice(cy, cy + CELL), slice(cx, cx + CELL))
        sr = (slice(cy, cy + CELL), slice(cx + HALF, cx + HALF + CELL))
        cv = int((np.abs(a[sl] - b[sl]).max(2) != 0).sum())
        co = int((np.abs(a[sr] - b[sr]).max(2) != 0).sum())
        report["cvg"][0] += CELL * CELL - cv
        report["cvg"][1] += CELL * CELL
        report["colour"][0] += CELL * CELL - co
        report["colour"][1] += CELL * CELL
        if cv or co:
            m = case["modes"]
            bad_cases.append({"case": i, "cvg_dots": cv, "colour_dots": co,
                              "z_mode": (m >> 10) & 3, "cvg_dest": (m >> 8) & 3,
                              "z_update": bool(m & Z_UPDATE), "prim_z": bool(m & Z_SOURCE_PRIM),
                              "force_blend": bool(m & FORCE_BLEND), "aa": bool(m & AA_EN),
                              "color_on_cvg": bool(m & COLOR_ON_CVG)})
    report["by_case"] = bad_cases
    np.save(out / "ours.npy", b)
    np.save(out / "theirs.npy", a)
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"seed {args.seed} {args.family}: cases {len(case_list) - len(bad_cases)} / {len(case_list)}"
          f" identical; coverage dots {report['cvg'][0]} / {report['cvg'][1]}, colour dots"
          f" {report['colour'][0]} / {report['colour'][1]}; {shots.label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
