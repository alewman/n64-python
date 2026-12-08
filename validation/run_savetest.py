#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""SaveTest-N64 (meeq, 74235925, Unlicense; tier 3: it probes the cartridge the way games
do) through the whole board with each save type fitted (M5): it reports which save type it
detects on screen. The ROM is the repository's prebuilt ``savetest.z64`` (it carries
Nintendo's 6102 IPL3: run only, never copied; the board identifies it by CRC).

The verdict is read by eye from the saved pictures (the program draws its text with
libdragon's console; no picture of a console run is held): the runner saves one PNG per
save type and prints, for each, whether the screen changed between fitted types, so a
detection is at least distinguishable. The expected words per type are in the program's
source (``format_save_type``).

    python3 validation/run_savetest.py --python .venv-pypy/bin/python --out DIR
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, boot, parallel, run_to_entry  # noqa: E402

ROM = Path(os.environ.get("SAVETEST_N64", ROOT / "reference/src/SaveTest-N64/savetest.z64"))
TYPES = ("none", "eeprom4k", "eeprom16k", "sram256k", "flashram")


def one(kind: str, out: str, fields: int) -> str:
    from n64_python.framebuffer import write_png
    from n64_python.joybus import Eeprom
    from n64_python.saves import FlashRam, Sram

    machine, cart = boot(ROM)
    machine.board.vi.render = True
    if kind == "eeprom4k":
        machine.fit_saves(eeprom=Eeprom(4))
    elif kind == "eeprom16k":
        machine.fit_saves(eeprom=Eeprom(16))
    elif kind == "sram256k":
        machine.fit_saves(sram=Sram())
    elif kind == "flashram":
        machine.fit_saves(flash=FlashRam())
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{kind} FAIL boot {why}"
    vi = machine.board.vi
    target = vi.frames + fields
    why = machine.run(2_000_000_000, until=lambda m: vi.frames >= target, every=256)
    if why != "until":
        return f"{kind} FAIL run {why} {machine.frozen or ''} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
    picture = vi.picture_rgb()
    if picture is None:
        return f"{kind} FAIL no picture"
    width, height, rows = picture
    path = Path(out) / f"savetest-{kind}.png"
    write_png(path, width, height, rows)
    digest = hashlib.sha1(b"".join(rows)).hexdigest()[:12]
    return f"{kind} picture {path} sha1 {digest} ({machine.instructions} instructions)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--out", required=True)
    parser.add_argument("--fields", type=int, default=120)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.out, args.fields))
        return 0
    argv = [[args.python, __file__, "--one", t, "--out", args.out, "--fields", str(args.fields)]
            for t in TYPES]
    for kind, (code, out, seconds) in zip(TYPES, parallel(argv, args.jobs, 3600)):
        line = out.strip().splitlines()[-1] if out.strip() else f"{kind} FAIL exit {code}"
        print(f"{line} [{seconds:.0f} s]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
