#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's CPUTest/CPU programs (PeterLemon/N64 7085543, Unlicense; 45 ROMs) through the
whole board, their verdicts read from the frame buffer.

Each program prints a table of cases, each ending in PASS (green) or FAIL (red), then
waits in its final ``Loop:`` (every CPUTest program ends ``Loop: ... j Loop; nop``: their
.asm files). The run stops the first time the PC reaches that loop (found as in
vr4300-python's rung-1 harness: the first backward ``j`` within 0x200 bytes with a ``nop``
in its slot and no other jump in its body), then reads the frame buffer where VI_ORIGIN
points (n64_python.framebuffer).

Verdicts:

- every ROM: the count of red (FAIL-coloured, 0xFF0000) and green (PASS, 0x008000) 8x8
  text cells on our screen; a ROM passes when it shows no red cell and at least one green;
- the 20 ROMs that have a picture beside them (``CPUADD.png`` ...): the picture's own
  PASS and FAIL words (the result column's lines, ``result_column``) against ours (the
  verdict text), and the exact pixel match row by row. Those pictures are clean 640x480 four-colour images with ImageMagick metadata
  dated 2018-11-03; krom's README says he tests "only ... with a real N64 using a 64drive",
  but nothing in the pictures shows a capture: they are the author's expected screens,
  tier 3, provenance of the pixels unverified.

    python3 validation/run_krom.py                     # all 45, 6 jobs
    python3 validation/run_krom.py --one ADD/CPUADD.N64 --png out.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boot, krom_dir, parallel, run_to_entry  # noqa: E402

RED, GREEN = b"\xff\x00\x00", b"\x00\x80\x00"


def final_loop(rom: bytes, entry: int) -> int:
    base = entry & 0xFFFFFFFF
    for offset in range(0x1000, min(len(rom), 0x101000) - 4, 4):
        word = int.from_bytes(rom[offset : offset + 4], "big")
        if word >> 26 != 2 or int.from_bytes(rom[offset + 4 : offset + 8], "big") != 0:
            continue
        address = base + offset - 0x1000
        target = (address & 0xF0000000) | ((word & 0x03FFFFFF) << 2)
        if not address - 0x200 <= target <= address:
            continue
        body = [
            int.from_bytes(rom[o : o + 4], "big")
            for o in range(offset - (address - target), offset, 4)
        ]
        if not any(w >> 26 in (2, 3) or (w >> 26 == 0 and w & 0x3E == 0x08) for w in body):
            return target
    raise SystemExit("no final loop found")


def result_column(rows: list[bytes]) -> list[bytes]:
    """The result column (x >= 512, below the header line) as its sequence of distinct
    lines: runs of identical lines collapsed, blank lines at the end dropped. Two screens
    with the same PASS and FAIL words in the same order give the same sequence even when
    one of them repeats a line: two of krom's pictures (CPUSB, CPUSH) repeat one line at
    y = 40 and are a line lower from there on, a capture's artefact, not a verdict."""
    out: list[bytes] = []
    for row in rows[16:]:
        part = row[512 * 3 :]
        if not out or out[-1] != part:
            out.append(part)
    while out and not any(out[-1]):
        out.pop()
    return out


def cells(rows: list[bytes]) -> dict[str, set[tuple[int, int]]]:
    """The 8x8 cells holding red or green pixels."""
    found: dict[str, set[tuple[int, int]]] = {"red": set(), "green": set()}
    for y, row in enumerate(rows):
        for x in range(0, len(row), 3):
            pixel = row[x : x + 3]
            if pixel == RED:
                found["red"].add((y // 8, x // 3 // 8))
            elif pixel == GREEN:
                found["green"].add((y // 8, x // 3 // 8))
    return found


def one(rel: str, png_out: str | None, limit: int) -> str:
    from n64_python.framebuffer import frame, read_png, write_png

    path = krom_dir() / "CPUTest" / "CPU" / rel
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{rel} FAIL boot {why} {machine.frozen or ''}"
    loop = final_loop(cart.rom, cart.header.entry)
    why = machine.run(limit, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == loop)
    if why != "until":
        return f"{rel} FAIL run {why} {machine.frozen or ''}"
    picture = path.with_suffix(".png")
    vi_width = machine.board.vi.regs[2] & 0xFFF
    height = 480 if vi_width >= 640 else 240
    width, height, rows = frame(machine, height)
    if png_out:
        write_png(png_out, width, height, rows)
    ours = cells(rows)
    # the result column: krom draws headers (top row) and instruction names (left) in red
    # too; PASS (green) and FAIL (red) sit right of x = 512, below y = 16 (the .asm files)
    results = {k: {c for c in v if c[0] >= 2 and c[1] >= 64} for k, v in ours.items()}
    verdict = "PASS" if results["green"] and not results["red"] else "FAIL"
    text = f"{rel} {verdict} result cells green {len(results['green'])} red {len(results['red'])}"
    if picture.exists():
        pw, ph, prow = read_png(picture)
        doubled = ph == height and all(prow[y] == prow[y + 1] for y in range(0, ph, 2))
        if doubled:
            # a 240-line frame buffer shown on 480 lines (the VI repeats each line: the
            # picture is the screen; our reader gives the buffer): compare line for line
            prow, ph = prow[::2], ph // 2
            rows = rows[:ph]
            ours = cells(rows)
            text += " (picture line-doubled)"
        theirs = cells(prow)
        same_text = result_column(prow) == result_column(rows)
        exact = sum(a == b for a, b in zip(prow, rows)) if pw == width else 0
        text += (
            f"; picture green {len(theirs['green'])} red {len(theirs['red'])}"
            f" verdict-text {'MATCH' if same_text else 'DIFFER'}; rows identical {exact}/{ph}"
        )
        if not same_text:
            text = text.replace(f"{rel} {verdict}", f"{rel} FAIL")
    return text + f" ({machine.instructions} instructions)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--png")
    parser.add_argument("--limit", type=int, default=400_000_000)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=5400)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.png, args.limit))
        return 0
    base = krom_dir() / "CPUTest" / "CPU"
    roms = sorted(str(p.relative_to(base)) for p in base.glob("*/*.N64"))
    roms += sorted(str(p.relative_to(base)) for p in base.glob("*/*/*.N64"))
    argv = [[args.python, __file__, "--one", rom, "--limit", str(args.limit)] for rom in roms]
    results = parallel(argv, args.jobs, args.timeout)
    passed = with_picture = matched = 0
    for rom, (code, out, seconds) in zip(roms, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"{rom} FAIL exit {code}"
        passed += f"{rom} PASS" in line
        with_picture += "picture" in line
        matched += "verdict-text MATCH" in line
        print(f"{line} [{seconds:.0f} s]")
    print(
        f"{passed} / {len(roms)} pass; {matched} / {with_picture} match their picture's verdict text"
    )
    return 0 if passed == len(roms) else 1


if __name__ == "__main__":
    sys.exit(main())
