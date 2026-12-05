#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Dillon's n64-tests (26 ROMs, release zip SHA-256 28ee0af7..., run only, no licence:
decision 11) through the whole board: the functional boot, the cartridge's own 6102 IPL3
on the core, then the test.

Their convention (DOC: the repository's README, "Young emulators"): "If at any point the
value of r30 changes to a non-zero value, that means the tests have completed their run.
If the value is -1, the tests passed! If the value is positive, that will tell you the
test that failed." r30 is watched from the cartridge's entry point on: the IPL3 leaves its
own value there, so the verdict is the first non-zero r30 after the test has set it to 0.

    python3 validation/run_dillon.py                 # all 26, 6 jobs
    python3 validation/run_dillon.py --one addiu.z64 # one, in this process
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boot, dillon_dir, parallel, run_to_entry  # noqa: E402

M64 = (1 << 64) - 1


def one(path: Path, limit: int) -> str:
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{path.name} FAIL boot {why} {machine.frozen or ''}"
    mem_size = machine.board.rdram.read(0x318, 4)
    state = {"zero": False}

    def verdict(m) -> bool:
        r30 = m.cpu.gpr[30]
        if not state["zero"]:
            state["zero"] = r30 == 0
            return False
        return r30 != 0

    why = machine.run(limit, until=verdict)
    r30 = machine.cpu.gpr[30]
    if why == "until" and r30 == M64:
        result = "PASS"
    elif why == "until":
        result = f"FAIL test {r30}"
    else:
        result = f"FAIL {why} {machine.frozen or ''}"
    return f"{path.name} {result} (osMemSize {mem_size:#x}, {machine.instructions} instructions)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--limit", type=int, default=50_000_000)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(dillon_dir() / args.one, args.limit))
        return 0
    roms = sorted(dillon_dir().glob("*.z64"))
    if len(roms) != 26:
        print(f"expected 26 ROMs in {dillon_dir()}, found {len(roms)}")
        return 2
    argv = [[args.python, __file__, "--one", rom.name, "--limit", str(args.limit)] for rom in roms]
    results = parallel(argv, args.jobs, args.timeout)
    passed = 0
    for rom, (code, out, seconds) in zip(roms, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"{rom.name} FAIL exit {code}"
        passed += " PASS " in f" {line} "
        print(f"{line} [{seconds:.0f} s]")
    print(f"{passed} / {len(roms)} pass")
    return 0 if passed == len(roms) else 1


if __name__ == "__main__":
    sys.exit(main())
