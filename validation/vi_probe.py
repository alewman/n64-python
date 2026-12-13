#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Black-box probes of the VI's filters: a frame buffer of our own making shown by a
detector, matched dot for dot against the board's VI on the same buffer.

    NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... python3 validation/vi_probe.py \\
        --out DIR [--seed 1] [--ctrl 0x3] [--keep]

The probe program is ours, written here as MIPS words (no assembler): it finds its own
address (``bal``), points VI_ORIGIN at the frame buffer that follows it, writes the other
VI registers (krom's NTSC timing from his ``ScreenNTSC``, a 640-pixel line, X_SCALE and
Y_SCALE 1.0 so every dot is one frame-buffer pixel with no interpolation), and loops. It
is wrapped in a minimal ELF and made a ROM by nust64 (MIT; its default IPL3 is
libdragon's open one, Unlicense: no Nintendo code). The buffer is 32-bit (coverage in the
alpha's top 3 bits: no 9th bits), random colours with a share of partially covered pixels
and a share of flat regions, from ``--seed``.

The detector is ares (validation/detectors.py; OBSERVED, tier 5). The board's side is
``VI.line_pixels`` on the same buffer, so the comparison is of the filters alone, never
of the boot. Prints the counts of equal dots, by the pixel's coverage, and keeps the
differing dots with their neighbourhoods in ``DIR/diffs.json``. A detector, not a judge:
it says where our arithmetic and ares's part, never which is the console's.

Needs numpy and Pillow (system CPython) and the board importable (run from the
repository with ``.venv``'s site-packages on PYTHONPATH, as for detector_compare.py).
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

WIDTH, HEIGHT = 640, 240
FB_OFFSET = 0x400  # the frame buffer's offset from the program's first word
LOAD_ADDRESS = 0x400  # where the ELF's .boot lands (its vaddr 0x80000400)
VI_BASE = 0xA4400000
#: (register offset, value) in the order written; VI_ORIGIN (4) is written from t2. krom's
#: ScreenNTSC timing (V_SYNC 525: progressive, the DOC rule), a 640-dot active line
#: (H_VIDEO 108-748), 237 lines (V_VIDEO 37-511), X_SCALE and Y_SCALE 1.0.
VI_REGS = (
    (0x08, WIDTH),  # WIDTH
    (0x0C, 0x200),  # V_INTR
    (0x14, 0x03E52239),  # BURST
    (0x18, 0x20D),  # V_SYNC
    (0x1C, 0xC15),  # H_SYNC
    (0x20, 0x0C150C15),  # H_SYNC_LEAP
    (0x24, 0x006C02EC),  # H_VIDEO
    (0x28, 0x002501FF),  # V_VIDEO
    (0x2C, 0x000E0204),  # V_BURST
    (0x30, 0x400),  # X_SCALE
    (0x34, 0x400),  # Y_SCALE
)
T0, T1, T2, T3, RA = 8, 9, 10, 11, 31


def lui(rt, imm):
    return 0x3C000000 | rt << 16 | (imm & 0xFFFF)


def ori(rt, rs, imm):
    return 0x34000000 | rs << 21 | rt << 16 | (imm & 0xFFFF)


def sw(rt, offset, base):
    return 0xAC000000 | base << 21 | rt << 16 | (offset & 0xFFFF)


def addiu(rt, rs, imm):
    return 0x24000000 | rs << 21 | rt << 16 | (imm & 0xFFFF)


def and_(rd, rs, rt):
    return rs << 21 | rt << 16 | rd << 11 | 0x24


def program(ctrl: int) -> bytes:
    """The probe's code: VI_ORIGIN = its own address + FB_OFFSET (physical, 24 bits)."""
    words = [0x04110001, 0]  # bal +1 (ra = this + 8); nop
    words += [addiu(T2, RA, FB_OFFSET - 8), lui(T3, 0x00FF), ori(T3, T3, 0xFFFF)]
    words += [and_(T2, T2, T3), lui(T0, VI_BASE >> 16), sw(T2, 0x04, T0)]
    for offset, value in VI_REGS:
        words += [lui(T1, value >> 16), ori(T1, T1, value), sw(T1, offset, T0)]
    words += [lui(T1, ctrl >> 16), ori(T1, T1, ctrl), sw(T1, 0x00, T0)]
    words += [0x1000FFFF, 0]  # b . ; nop
    code = b"".join(struct.pack(">I", w) for w in words)
    assert len(code) <= FB_OFFSET
    return code + bytes(FB_OFFSET - len(code))


def elf(blob: bytes, vaddr: int = 0x80000400) -> bytes:
    """A minimal ELF32 (big-endian MIPS, executable) with one ``.boot`` section and one
    PT_LOAD segment holding ``blob`` at ``vaddr`` (nust64 lays sections out from .boot)."""
    shstr = b"\0.boot\0.shstrtab\0"
    ehsize, phsize, shsize = 52, 32, 40
    data_off = ehsize + phsize
    shstr_off = data_off + len(blob)
    sh_off = (shstr_off + len(shstr) + 3) & ~3
    header = b"\x7fELF" + bytes([1, 2, 1]) + bytes(9)
    header += struct.pack(">HHIIIIIHHHHHH", 2, 8, 1, vaddr, ehsize, sh_off, 0x1000,
                          ehsize, phsize, 1, shsize, 3, 2)  # fmt: skip
    ph = struct.pack(">IIIIIIII", 1, data_off, vaddr, vaddr, len(blob), len(blob), 7, 16)
    sections = bytes(shsize)
    sections += struct.pack(">IIIIIIIIII", 1, 1, 6, vaddr, data_off, len(blob), 0, 0, 16, 0)
    sections += struct.pack(">IIIIIIIIII", 7, 3, 0, 0, shstr_off, len(shstr), 0, 0, 1, 0)
    out = header + ph + blob + shstr
    out += bytes(sh_off - len(out))
    return out + sections


def frame_buffer(seed: int, partial: float = 0.3) -> bytes:
    """640 x 240 32-bit pixels: rows of random colours, rows of a few flat colours (so
    neighbours often agree), coverage 7 except on ``partial`` of the pixels (0-6)."""
    rng = random.Random(seed)
    out = bytearray()
    for y in range(HEIGHT):
        flat = (y // 8) % 2 == 1
        palette = [tuple(rng.randrange(256) for _ in range(3)) for _ in range(3)]
        for _x in range(WIDTH):
            r, g, b = rng.choice(palette) if flat else (rng.randrange(256) for _ in range(3))
            cvg = rng.randrange(7) if rng.random() < partial else 7
            out += bytes((r, g, b, cvg << 5 | rng.randrange(32)))
    return bytes(out)


def ramp_value(x: int, y: int) -> int:
    """The ramp's input level at dot (x, y): the row number on the left half, 128 more on
    the right (wrapping), so every level 0-255 is shown on 312 or more dots of a row."""
    return (y + (128 if x >= WIDTH // 2 else 0)) & 255


def ramp_buffer() -> bytes:
    """640 x 240 32-bit pixels, every channel at ``ramp_value``, coverage 7 everywhere:
    for the gamma curve and its dither, with no filter in the way."""
    out = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            v = ramp_value(x, y)
            out += bytes((v, v, v, 7 << 5))
    return bytes(out)


def ramp_table(a, b, row0: int, inner) -> dict:
    """{input level: {"ares": {output: count}, "board": {output: count}}} over the compared
    dots, every channel counted."""
    import numpy as np

    table: dict = {}
    for y, x in zip(*np.nonzero(inner)):
        v = ramp_value(int(x), int(y) + row0)
        entry = table.setdefault(v, {"ares": {}, "board": {}})
        for side, pic in (("ares", a), ("board", b)):
            for c in pic[y, x]:
                entry[side][int(c)] = entry[side].get(int(c), 0) + 1
    return {v: table[v] for v in sorted(table)}


def board_picture(blob: bytes, ctrl: int) -> list[list[tuple[int, int, int]]]:
    """The board's VI on the probe (program and buffer) where libdragon's IPL3 puts it,
    physical LOAD_ADDRESS (so the line above row 0 holds the program, as on the
    detector): ``line_pixels`` for each frame-buffer row."""
    from n64_python import N64

    machine = N64()
    vi = machine.board.vi
    machine.board.rdram.initialised()  # the chips as an IPL3 leaves them
    machine.board.rdram.load(LOAD_ADDRESS, blob)
    vi.regs[0] = ctrl
    vi.regs[1] = LOAD_ADDRESS + FB_OFFSET
    for offset, value in VI_REGS:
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
    parser.add_argument("--ctrl", type=lambda s: int(s, 0), default=0x3,
                        help="VI_CTRL (default 0x3: 32-bit, AA mode 0, no divot)")  # fmt: skip
    parser.add_argument("--partial", type=float, default=0.3)
    parser.add_argument("--ramp", action="store_true",
                        help="a grey ramp (every level 0-255, full coverage) instead of the "
                        "random buffer; writes DIR/ramp.json, each level's outputs")  # fmt: skip
    args = parser.parse_args()
    nust64 = os.environ.get("NUST64")
    if not nust64:
        detectors.missing("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    fb = ramp_buffer() if args.ramp else frame_buffer(args.seed, args.partial)
    blob = program(args.ctrl) + fb
    (out / "probe.elf").write_bytes(elf(blob, 0x80000000 | LOAD_ADDRESS))
    subprocess.run([nust64, "--elf", str(out / "probe.elf"), "-n", "VI PROBE"], check=True,
                   stdout=subprocess.DEVNULL)  # fmt: skip
    rom = next(out.glob("probe*.z64"))
    folder = detectors.run("ares", out / "ares", rom=rom, frames=40, frames_at=[30, 40],
                           audio=False)  # fmt: skip
    shots = detectors.load(folder)
    theirs = np.asarray(detectors.read_rgb(shots.pictures[max(shots.pictures)])).astype(int)
    ours = np.array(board_picture(blob, args.ctrl), dtype=int)
    # placement: the line offset with the most equal dots (ares's picture starts a line
    # before the buffer's first row on krom's timing: CoverageTest, 2026-12-09)
    best = None
    for dy in range(-4, 5):
        a = theirs[max(dy, 0) : max(dy, 0) + ours.shape[0] - max(-dy, 0)]
        b = ours[max(-dy, 0) : max(-dy, 0) + a.shape[0]]
        if a.shape[1] != b.shape[1] or not len(a):
            continue
        same = int((np.abs(a - b).max(2) == 0).sum())
        if best is None or same > best[0]:
            best = (same, dy, a, b)
    same, dy, a, b = best
    diff = np.abs(a - b).max(2)
    pixels = np.frombuffer(fb, np.uint8).reshape(HEIGHT, WIDTH, 4)
    row0 = max(-dy, 0)
    cvg = pixels[row0 : row0 + a.shape[0], :, 3] >> 5
    # ares shows dots 8-631 of the 640 and the buffer's first 237 rows (its picture is
    # black outside: OBSERVED on every probe): the comparison is of that interior
    inner = np.zeros(diff.shape, bool)
    inner[: min(diff.shape[0], 237 - row0), 8:WIDTH - 8] = True
    diff = np.where(inner, diff, 0)
    report = {"label": shots.label, "seed": args.seed, "ctrl": args.ctrl, "dy": dy,
              "dots": int(inner.sum()), "equal": int((inner & (diff == 0)).sum()),
              "within4": int(((diff > 0) & (diff <= 4)).sum()), "by_cvg": {}}  # fmt: skip
    for c in range(8):
        mask = (cvg == c) & inner
        report["by_cvg"][c] = [int(mask.sum()), int((mask & (diff == 0)).sum())]
    diffs = []
    for y, x in zip(*np.nonzero(diff)):
        fy = int(y) + row0
        hood = [[(list(map(int, pixels[yy, xx, :3])), int(pixels[yy, xx, 3] >> 5))
                 if 0 <= yy < HEIGHT and 0 <= xx < WIDTH else None
                 for xx in range(x - 2, x + 3)] for yy in (fy - 1, fy, fy + 1)]  # fmt: skip
        diffs.append({"y": fy, "x": int(x), "ours": list(map(int, b[y, x])),
                      "theirs": list(map(int, a[y, x])), "hood": hood})  # fmt: skip
    if args.ramp:
        table = ramp_table(a, b, row0, inner)
        (out / "ramp.json").write_text(json.dumps(table, indent=0) + "\n", encoding="utf-8")
        report["ramp_levels_equal"] = sum(t["ares"] == t["board"] for t in table.values())
        report["ramp_levels"] = len(table)
    (out / "diffs.json").write_text(json.dumps(diffs) + "\n", encoding="utf-8")
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"{report['equal']} / {report['dots']} dots equal ({report['within4']} within 4);"
          f" by coverage {report['by_cvg']}; {shots.label}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
