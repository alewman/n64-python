#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A commercial cartridge on the board, its VI picture saved every few fields.

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \\
        "Super Mario 64 (USA)" --fields 600 --every 30 --out DIR

The cartridge is read in memory from ``NO_INTRO_DIR`` (its "Nintendo - Nintendo 64
(BigEndian)" folder, the zip by No-Intro name; never copied). The machine boots as for the
test ROMs (the functional IPL1-IPL2, then the cartridge's own IPL3, run as a black box), a
controller in port 1 with no button held. ``DIR/field-NNNNN.png`` is the last whole field
the VI drew (a field the VI blanks has width 0 and is not saved). A run, not a judge: the
pictures are matched against a detector's with ``detectors.match_picture`` (OBSERVED;
docs/status.md, "M6, fifth sitting").
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402,F401  (puts the board's src on the path)


def main() -> int:
    from n64_python import Cartridge, N64
    from n64_python.framebuffer import write_png
    from n64_python.joybus import Controller

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("name", help="the No-Intro name, without .zip")
    parser.add_argument("--fields", type=int, default=600)
    parser.add_argument("--every", type=int, default=30)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = os.environ.get("NO_INTRO_DIR")
    if not root:
        print("set NO_INTRO_DIR", file=sys.stderr)
        return 3
    path = Path(root) / "Nintendo - Nintendo 64 (BigEndian)" / f"{args.name}.zip"
    with zipfile.ZipFile(path) as archive:
        member = next(n for n in archive.namelist() if n.lower().endswith((".z64", ".n64")))
        rom = archive.read(member)
    args.out.mkdir(parents=True, exist_ok=True)
    machine = N64()
    machine.boot(Cartridge(rom))
    machine.plug(0, Controller())
    vi = machine.board.vi
    vi.render = True
    start, seen = time.time(), -1
    while vi.frames < args.fields:
        why = machine.run(2_000_000, until=lambda m: vi.frames > seen, every=256)
        if why == "frozen":
            print(f"FROZEN {machine.frozen} at {machine.cpu.pc & 0xFFFFFFFF:08X}")
            return 1
        if vi.frames == seen:
            continue
        seen = vi.frames
        picture = vi.last_picture
        if seen % args.every == 0 and picture and picture[0]:
            write_png(str(args.out / f"field-{seen:05d}.png"), *picture)
        if seen % 30 == 0:
            print(f"field {seen}: {machine.instructions} instructions, pc"
                  f" {machine.cpu.pc & 0xFFFFFFFF:08X}, {time.time() - start:.0f} s", flush=True)
    print(f"{args.name}: {vi.frames} fields, {machine.instructions} instructions,"
          f" {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
