#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Seeded one-line faults: each copied into a fresh copy of src/ (new timestamps), the M1
gate run against the copy (``N64_SRC``), and each must be caught (methodology: a gate that
cannot fail proves nothing).

    python3 scripts/seeded_faults.py --python .venv-pypy/bin/python

The gate per fault: the unit tests; the PI DMA dumps (needs ``EMU_TOOLS_GPL``, skipped with
a note when unset); Dillon's basic.z64 through the whole boot (the cartridge's IPL3 checks
1 MiB loaded by PI DMA); krom's RSPCPUADD and RSPIMEM through the board (M2a: SP DMA, the
RSP started and stepped, DMEM read back). Faults 1-5 are M1's, 6-13 M2a's, 14-18 M2b's (sp.py:
the collision rule and the RSP's accesses through the board), 19-24 M4a's (rdp/, caught by
tests/test_m4a.py), 25-32 M4b's (rdp/: 1- and 2-cycle mode, caught by tests/test_m4b.py); the
RSP core's own faults are rsp-python's scripts/seeded_faults.py. About ten minutes on PyPy;
``--first 25`` runs M4b's only.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAULTS = [
    (
        "PI DMA length off by one",
        "pi.py",
        "self._dma_from_cart((value & 0xFFFFFF) + 1, now)",
        "self._dma_from_cart((value & 0xFFFFFF) + 2, now)",
    ),
    (
        "9th bit dropped",
        "rdram.py",
        "return 0 if where is None else where[0].hidden[where[1]]",
        "return 0",
    ),
    (
        "MI interrupt mask inverted",
        "mi.py",
        "return bool(self.interrupt & self.mask)",
        "return bool(self.interrupt & ~self.mask & 0x3F)",
    ),
    (
        "PI DMA counting bug removed (first block written whole)",
        "pi.py",
        "count = base + end - start",
        "count = size",
    ),
    (
        "RDRAM: a disabled chip still answers",
        "rdram.py",
        "if not (chip.enabled and self._sin(index)):",
        "if not self._sin(index):",
    ),
    (
        "BREAK does not set HALT and BROKE",
        "sp.py",
        "self.status |= STATUS_HALTED | STATUS_BROKE",
        "self.status |= 0",
    ),
    (
        "BREAK raises the SP interrupt without INTBREAK",
        "sp.py",
        "        if self.status & STATUS_INTBREAK:\n            self.mi.raise_(MI_SP)",
        "        if True:\n            self.mi.raise_(MI_SP)",
    ),
    (
        "the RSP never runs (sync does nothing)",
        "sp.py",
        "        while t + RSP_CYCLE <= now:",
        "        while t + RSP_CYCLE <= now and False:",
    ),
    (
        "SP DMA skips after the last row too",
        "sp.py",
        "        self.dma_ramaddr = ram\n",
        "        self.dma_ramaddr = (ram + skip) & 0xFFFFF8 if count > 1 else ram\n",
    ),
    (
        "SP DMA addresses not latched (a written SPADDR reads back at once)",
        "sp.py",
        "            self.next_spaddr = value & 0x1FF8  # bit 12 selects IMEM (DOC)",
        "            self.next_spaddr = self.dma_spaddr = value & 0x1FF8",
    ),
    (
        "SP DMA crosses from DMEM into IMEM",
        "sp.py",
        "                sp = (sp + 8) & 0xFF8",
        "                sp = (sp + 8) & 0x1FF8",
    ),
    (
        "semaphore: a read does not set it",
        "sp.py",
        "        self.semaphore = 1\n        return value",
        "        return value",
    ),
    (
        "SP_STATUS: set and clear together set the flag",
        "sp.py",
        "            if t and not c:\n                s |= bit",
        "            if t:\n                s |= bit",
    ),
    # M2b (era3-42): the collision rule in SP memory, and the RSP's accesses through the board
    (
        "collision: the RSP's write is not lost",
        "sp.py",
        "            return  # the RSP's write is lost (DOC)\n",
        "            pass\n",
    ),
    (
        "collision: the RSP's read returns memory, not the CPU's data",
        "sp.py",
        "            return (c[3] >> (24 - 8 * (address & 3))) & 0xFF  # the CPU's data (DOC)",
        "            return self.dmem[address & 0xFFF]",
    ),
    (
        "collision: the RSP's fetch ignores the CPU's IMEM access",
        "sp.py",
        "            return c[3]  # the RSP's read returns the CPU's data (DOC)",
        "            pass",
    ),
    (
        "collision met one RSP instruction late",
        "sp.py",
        "                if t <= c[0] < t + RSP_CYCLE:",
        "                if t - RSP_CYCLE <= c[0] < t:",
    ),
    (
        "the RSP's memory accesses bypass the board (the plain core)",
        "sp.py",
        "        self.rsp = BoardRSP(self.dmem,",
        "        self.rsp = RSP(self.dmem,",
    ),
    # M4a (era3-46): the RDP's front end, FILL, COPY and the TMEM loads (rdp/)
    (
        "LOAD_BLOCK without the odd-line swap",
        "rdp/core.py",
        "            line = counter >> 11\n            swap = 4 if line & 1 else 0",
        "            line = counter >> 11\n            swap = 0",
    ),
    (
        "TLUT entries stored once, not four times",
        "rdp/core.py",
        "self._tmem_put((tile.addr + n) * 8, entry * 4, 0)",
        "self._tmem_put((tile.addr + n) * 8, entry, 0)",
    ),
    (
        "scissor ignored",
        "rdp/core.py",
        "sxh, syh, sxl, syl, field, odd = self.scissor",
        "sxh, syh, sxl, syl, field, odd = 0, 0, 0xFFFF, 0xFFFF, 0, 0",
    ),
    (
        "FILL writing 32 bits a step",
        "rdp/core.py",
        "stop = min((a & ~7) + 8, end)",
        "stop = min((a & ~3) + 4, end)",
    ),
    (
        "DP interrupt without SYNC_FULL (at the end of every transfer)",
        "rdp/interface.py",
        "        self._account()\n\n    def _flush",
        "        self._account()\n        self.mi.raise_(MI_DP)\n\n    def _flush",
    ),
    (
        "DPC_END below START wraps round the address space",
        "rdp/interface.py",
        "            while self.current < self.active_end and not core.hung:\n"
        "                word = self._fetch(self.current)\n"
        "                self.current += 8",
        "            while self.current != self.active_end and not core.hung:\n"
        "                word = self._fetch(self.current)\n"
        "                self.current = (self.current + 8) & 0xFFFFFF",
    ),
    # M4b (era3-47): 1- and 2-cycle mode (rdp/raster.py, texture.py, pixel.py, pipeline.py,
    # timing.py), each caught by tests/test_m4b.py
    (
        "edge slope sign flipped (DxHDy)",
        "rdp/raster.py",
        "st.dxhdy = sext((w2 & 0xFFFFFFFF) >> 2, 28) >> 1",
        "st.dxhdy = -(sext((w2 & 0xFFFFFFFF) >> 2, 28) >> 1)",
    ),
    (
        "perspective divide skipped",
        "rdp/pipeline.py",
        "                if dec.persp:",
        "                if False:",
    ),
    (
        "combiner inputs A and B swapped",
        "rdp/pixel.py",
        "ra, rb, rc, rd = _rgb_a(i, sel[0]), _rgb_b(i, sel[1]), _rgb_c(i, sel[2]), _rgb_d(i, sel[3])",
        "rb, ra, rc, rd = _rgb_a(i, sel[0]), _rgb_b(i, sel[1]), _rgb_c(i, sel[2]), _rgb_d(i, sel[3])",
    ),
    (
        "bilinear without the 3-point mode (never pivots on t11)",
        "rdp/texture.py",
        "        if sum_frac >= 32:  # the lower-right triangle of the footprint: pivot on t11",
        "        if False:  # the lower-right triangle of the footprint: pivot on t11",
    ),
    (
        "2-cycle COMBINED in the first cycle reading the current pixel",
        "rdp/timing.py",
        '    "combined_cycle0": -1,',
        '    "combined_cycle0": 0,',
    ),
    (
        "dither always on",
        "rdp/pipeline.py",
        "            if dec.rgb_dither != 3:",
        "            if True:",
    ),
    (
        "unsynced attribute changes never corrupt",
        "rdp/pipeline.py",
        "        n = timing.CORRUPTION[row][1 if two_cycle else 0]",
        "        n = 0",
    ),
    (
        "coverage: the AA-off rule ignores the first sample",
        "rdp/pipeline.py",
        "if cov_raw == 0 or (not dec.aa and not cov_raw & 1):",
        "if cov_raw == 0:",
    ),
]


def gate(src: Path, python: str) -> list[str]:
    """The checks that failed (empty: the fault was not caught)."""
    env = dict(os.environ, N64_SRC=str(src), PYPY_GC_NURSERY="1M")
    failed = []
    checks = [("unit tests", [python, "-m", "pytest", "-q", "-x", str(ROOT / "tests")])]
    if os.environ.get("EMU_TOOLS_GPL"):
        checks.append(("PI DMA dumps", [python, str(ROOT / "validation/pi_dma_dumps.py")]))
    checks.append(
        ("Dillon basic", [python, str(ROOT / "validation/run_dillon.py"), "--one", "basic.z64"])
    )
    for rom in ("CPU/ADD/RSPCPUADD.N64", "MEM/IMEM/RSPIMEM.N64"):
        checks.append(
            (f"krom {rom.split('/')[-1]}",
             [python, str(ROOT / "validation/run_krom_rsp.py"), "--one", rom])
        )  # fmt: skip
    for name, command in checks:
        done = subprocess.run(
            ["nice", "taskset", "-c", "0-19,21-31", "timeout", "600", *command],
            capture_output=True, text=True, env=env, cwd=ROOT, check=False,
        )  # fmt: skip
        if done.returncode or " FAIL" in done.stdout:
            failed.append(name)
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--first", type=int, default=1, help="run faults from this number on")
    args = parser.parse_args()
    clean = gate(ROOT / "src", args.python)
    if clean:
        print(f"the unmutated tree fails: {clean}")
        return 2
    if not os.environ.get("EMU_TOOLS_GPL"):
        print("note: EMU_TOOLS_GPL unset, the PI DMA dumps are not part of this run")
    caught = 0
    run = FAULTS[args.first - 1 :]
    for name, module, old, new in run:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "src", src, copy_function=shutil.copy)  # fresh timestamps
            path = src / "n64_python" / module
            text = path.read_text()
            if text.count(old) != 1:
                print(f"{name}: the line to mutate is not unique in {module}")
                return 2
            path.write_text(text.replace(old, new))
            failed = gate(src, args.python)
        caught += bool(failed)
        print(f"{'caught' if failed else 'MISSED'}: {name} ({', '.join(failed) or 'no check'})")
    print(f"{caught} / {len(run)} caught (faults {args.first}-{len(FAULTS)})")
    return 0 if caught == len(run) else 1


if __name__ == "__main__":
    sys.exit(main())
