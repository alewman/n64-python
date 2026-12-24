#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""How many dots does the VI leave black at the two ends of a line? The question for a console
of docs/console-questions.md, as a ROM of our own, with what the board and ares show.

    NUST64=.../nust64 [EMU_TOOLS=... N64_PIF_DIR=...] python3 validation/vi_edge_probe.py \\
        --out DIR [--ares] [--python .venv-pypy/bin/python]

The program is ours, MIPS words written here; nust64 and libdragon's open IPL3 make it a ROM.
The picture is a grey field in a window narrower than the usual one, so that a television
hides none of it, with a white staircase down each side: band c (8 lines, from the top) has one
white frame-buffer column, the c-th from the left end of the line, and one the c-th from the
right end. A band whose white column is missing says that the VI left it black, so the count of
missing steps is the count of blanked columns. The settings of ``SETTINGS`` follow one another,
as many white squares in the middle as the setting's number.

``DIR/vi-edge.z64``, for a console, holds each for 256 fields; the ROM for the board and ares
holds each for ``QUICK``. The board's side is this repository's.
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402,F401  (puts the board's src on the path)
import detectors  # noqa: E402
import vi_probe  # noqa: E402
from cic_probe import (  # noqa: E402
    S0, S1, T0, T1, T3, T4, Asm, addiu, andi, lui, lw, ori, sw,
)  # fmt: skip

LOAD, CODE_BYTES, HEIGHT = 0x400, 0x400, 240
BANDS, BAND = 16, 8  # steps a side, lines a step
TOP = 40  # the staircase's first line
QUICK = 12
WHITE, GREY = 0xFFFF, 0x2109 | 1
FIRST = 108  # the dot at the left of a detector's 640-dot picture (H_VIDEO's usual start)
#: name, VI_CTRL, X_SCALE, H_START, dots
SETTINGS = (
    ("one dot a column, no AA", 0x302, 0x400, 172, 512),
    ("one dot a column, AA", 0x102, 0x400, 172, 512),
    ("two dots a column, no AA", 0x302, 0x200, 172, 512),
    ("one dot a column, no AA, 13 dots later", 0x302, 0x400, 185, 480),
)


def buffer(number: int) -> bytes:
    _name, _ctrl, scale, _start, dots = SETTINGS[number]
    width = dots * scale >> 10
    rows = []
    for y in range(HEIGHT):
        row = [GREY] * width
        band = (y - TOP) // BAND
        if 0 <= band < BANDS:
            row[band] = row[width - 1 - band] = WHITE
        if 190 <= y < 206:
            for k in range(number + 1):
                x = width // 2 - 60 + 32 * k
                row[x : x + 16] = [WHITE] * 16
        rows.append(struct.pack(f">{width}H", *row))
    return b"".join(rows)


def blob(fields: int) -> bytes:
    a = Asm()

    def li(reg, value):
        a(lui(reg, value >> 16), ori(reg, reg, value))

    li(T0, 0xA4800000)  # the boot's end told to the PIF (command 0x08), as rdp_time_probe.py
    a.label("si")
    a(lw(T1, 0x18, T0), andi(T1, T1, 3))
    a.bne(T1, 0, "si")
    li(T0, 0xBFC007C0)
    a(addiu(T1, 0, 8), sw(T1, 0x3C, T0))
    li(S0, vi_probe.VI_BASE)
    buffers, at = b"", LOAD + CODE_BYTES
    a.label("again")
    for number, (_name, ctrl, scale, start, dots) in enumerate(SETTINGS):
        values = dict(vi_probe.VI_REGS)
        values |= {0x04: at + len(buffers), 0x08: dots * scale >> 10, 0x30: scale,
                   0x24: start << 16 | start + dots, 0x00: ctrl}  # fmt: skip
        buffers += buffer(number)
        for offset, value in values.items():
            li(T1, value)
            a(sw(T1, offset, S0))
        li(S1, fields)
        for step, op in (("in", "beq"), ("out", "bne")):  # a field: a line below the picture
            a.label(f"{step}{number}")
            a(lw(T3, 0x10, S0), andi(T3, T3, 0x3FE), addiu(T4, 0, 0x204))
            if op == "beq":
                a.bne(T3, T4, f"in{number}")
            else:
                a.beq(T3, T4, f"out{number}")
        a(addiu(S1, S1, -1))
        a.bne(S1, 0, f"in{number}")
    a.beq(0, 0, "again")
    code = a.code()
    assert len(code) <= CODE_BYTES, len(code)
    return code.ljust(CODE_BYTES, b"\0") + buffers


def make_rom(out: Path, stem: str, fields: int) -> Path:
    nust64 = os.environ.get("NUST64")
    if not nust64:
        raise SystemExit("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)")
    elf = out / f"{stem}.elf"
    elf.write_bytes(vi_probe.elf(blob(fields), 0x80000000 | LOAD))
    subprocess.run([nust64, "--elf", str(elf), "-n", "VI EDGE"], check=True,
                   stdout=subprocess.DEVNULL)  # fmt: skip
    return out / f"{stem}.z64"


#: the board's side, run by ``--python``: every whole picture with something in it, once
BOARD = """
import sys
from pathlib import Path
from n64_python import N64, Cartridge
rom, out, fields = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
machine = N64()
machine.boot(Cartridge(open(rom, "rb").read()))
vi = machine.board.vi
vi.render = True
seen = set()
for n in range(fields):
    at = vi.frames
    machine.run(20_000_000, until=lambda m: vi.frames > at, every=100)
    picture = vi.picture_rgb()
    if picture is None or not any(map(any, picture[2])):
        continue
    data = b"P6 %d %d 255\\n" % picture[:2] + b"".join(picture[2])
    if data not in seen:
        seen.add(data)
        (out / f"board-{len(seen)}.ppm").write_bytes(data)
"""


def missing(picture, left: int, dots: int) -> tuple[int, int, int] | None:
    """The setting shown (the squares counted) and the steps missing at each side."""
    bright = picture.max(2) > 200
    rows = bright.any(1).nonzero()[0]
    if not len(rows):
        return None
    marks = bright[rows[-1] - 4, :].astype(int)
    number = int((marks[1:] > marks[:-1]).sum())
    top = rows[-1] - (205 - TOP)  # the squares' last line is 205
    sides = []
    for part in (slice(left, left + dots // 2), slice(left + dots // 2, left + dots)):
        seen = [bool(bright[top + BAND * c + 4, part].any()) for c in range(BANDS)]
        sides.append(seen.count(False))
    return number, *sides


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ares", action="store_true", help="ask ares too")
    parser.add_argument("--python", default=sys.executable, help="runs the board (PyPy)")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    make_rom(args.out, "vi-edge", 256)
    rom = make_rom(args.out, "vi-edge-quick", QUICK)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(HERE.parent / "src"), env.get("PYTHONPATH", "")])
    for old in args.out.glob("board-*.ppm"):
        old.unlink()
    subprocess.run([args.python, "-c", BOARD, str(rom), str(args.out),
                    str(QUICK * len(SETTINGS) + 8)], env=env, check=True)  # fmt: skip
    found: dict = {"board": {}, "ares": {}}
    for path in args.out.glob("board-*.ppm"):
        picture = detectors.read_rgb(path)
        for _name, _ctrl, _scale, _start, dots in SETTINGS:
            if picture.shape[1] == dots and (r := missing(picture, 0, dots)):
                found["board"].setdefault(r[0], set()).add(r[1:])
    if args.ares:
        frames = list(range(60, 60 + QUICK * len(SETTINGS) + 8, 2))
        detectors.run("ares", args.out / "ares", rom=rom, frames=frames[-1], frames_at=frames,
                      audio=False)  # fmt: skip
        for path in detectors.load(args.out / "ares").pictures.values():
            picture = detectors.read_rgb(path)
            r = missing(picture, 0, picture.shape[1])
            if r and 1 <= r[0] <= len(SETTINGS):
                found["ares"].setdefault(r[0], set()).add(r[1:])
    print("steps missing (left, right), every distinct answer seen")
    for number, (name, *_rest) in enumerate(SETTINGS, 1):
        cells = [f"{side} {sorted(seen.get(number, ()))}" for side, seen in found.items() if seen]
        print(f"{number} {name:42s}", "   ".join(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
