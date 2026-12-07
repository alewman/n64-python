#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's RSPTest programs (PeterLemon/N64 7085543, Unlicense) through the whole board: the
CPU uploads RSP code by SP DMA, starts the RSP, and prints what the RSP left in DMEM; their
verdicts are read from the frame buffer, as validation/run_krom.py reads CPUTest's.

The smoke list, 55 programs: RSPTest/CPU (all 14: ADD, ADDU, AND, NOR, OR, SUB, SUBU, XOR
and the six shifts; the RSP code uses only the scalar unit), RSPTest/MEM/IMEM (the PC
wrapping in IMEM, a delay slot across the wrap) and the two DMAAlignment-SP programs (SP DMA
only: no RSP code runs), era3-29's 17 (M2a); and RSPTest/CP2/LOADSTORE's LTV (LTV and STV),
LWV (LWV and SWV) and TransposeMatrix (LTV and SWV as the transpose idiom), era3-42's 3
(M2b, rsp-python rung 2); and RSPTest/CP2's VMULF (VMULF, VMULU), VMACF (VMACF, VMACU),
VMUDL (VMUDL, VMUDM), VMUDN (VMUDN, VMUDH), VMADL (VMADL, VMADM), VMADN (VMADN, VMADH)
and VSAR (VMADN, VSAR), era3-43's 7 (M2c, rsp-python rung 3); and the rest of RSPTest/CP2,
era3-45's 28 (M2d, rsp-python rungs 4-5): LOADSTORE/TransposeMatrixVMOV, VABS, VADD, VAND,
VCL, VCR, VEQ, VLT, VNOP, VOR, VSUB, VXOR, VRCP, VRCPH, VRCPL, SORT and the twelve RESERVED
programs (two undocumented or rung-3 rows each). Not run: XBUS (its RDP list needs M4b).
Programs whose verdict differs for a known reason are listed in ``CLASSIFIED`` with it.

Each program ends in ``Loop: j Loop; nop`` (their .asm files); the run stops the first time
the PC reaches it (run_krom.py's ``final_loop``), then reads the frame buffer at VI_ORIGIN.
Verdicts:

- our screen: the red (FAIL, 0xFF0000) and green (PASS, 0x008000) 8x8 text cells in the
  family's result area (the .asm files: CPU from x = 512, below the header line; IMEM from
  x = 256 on its two result lines, y = 32 and 56, since its red test titles reach past
  x = 256 on the lines above them; CP2 from x = 576, the "Test Result" column, from
  y = 24 below the header line; DMAAlignment from x = 536, the two verdict columns at
  SCREEN_X - 104 and SCREEN_X - 64, where a mismatching hash is printed in red); a
  program passes when the area has no red cell and at least one green;
- the picture beside each program (``RSPCPUADD.png`` ...): the same area's text in the
  picture against ours, as its sequence of distinct pixel lines (run_krom.py's
  ``result_column``: runs of identical lines collapsed, trailing blank lines dropped, so a
  picture that repeats a line and sits lower from there on, as RSPCPUADD.png does from
  y = 40 and RSPCPUOR.png from y = 120, still compares by its PASS and FAIL words), and
  the exact pixel match row by row. As for CPUTest (run_krom.py), the pictures are the
  author's expected screens, tier 3, capture unverified.

    python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python    # all 27, 4 jobs
    python3 validation/run_krom_rsp.py --one CPU/ADD/RSPCPUADD.N64 --png out.png

The ROMs are read in place from ``KROM_N64`` (default: this repository's git-ignored
``reference/src/krom-n64``, fetched by scripts/fetch_references.py; vr4300-python's copy
has no RSPTest).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, boot, parallel, run_to_entry  # noqa: E402
from run_krom import cells, final_loop  # noqa: E402

#: family: (frame-buffer height, first result column in 8-pixel cells, first result row,
#: the result rows if only some rows below it hold results)
FAMILIES = {
    "CPU": (480, 64, 2, None),
    "MEM": (240, 32, 2, (4, 7)),
    "DMAAlignment-SP": (240, 67, 1, None),
    "CP2": (480, 72, 3, None),
}

#: RSPTest/CP2 programs whose RSP code the core runs: rsp-python rung 2 (moves, loads and
#: stores; LQV/SQV around them) and rung 3 (the multiplies and VSAR; each program's RSP
#: code is LQV, the two multiplies of its name, VSAR, SQV and CFC2). TransposeMatrixVMOV
#: waits for VMOV (rung 5); the other CP2 programs for rungs 4-5.
CP2_SMOKE = (
    "LOADSTORE/LTV", "LOADSTORE/LWV", "LOADSTORE/TransposeMatrix",
    "VMULF", "VMACF", "VMUDL", "VMUDN", "VMADL", "VMADN", "VSAR",
    "LOADSTORE/TransposeMatrixVMOV", "VABS", "VADD", "VAND", "VCL", "VCR", "VEQ", "VLT",
    "VNOP", "VOR", "VSUB", "VXOR", "VRCP", "VRCPH", "VRCPL", "SORT",
    "RESERVED/V056", "RESERVED/V073", "RESERVED/VACC", "RESERVED/VADDB", "RESERVED/VEXTN",
    "RESERVED/VEXTQ", "RESERVED/VEXTT", "RESERVED/VMULQ", "RESERVED/VRNDP", "RESERVED/VSAC",
    "RESERVED/VSUBB", "RESERVED/VSUT",
)  # fmt: skip


#: Programs whose verdict or picture differs from the core's run, each with its class
#: (docs/status.md, M2d; rsp-python decisions.md P5, P21). The core follows nemu64-test,
#: whose RSP tests assert the same rows' results on consoles; krom's pictures and check data
#: are the author's expected screens, capture unverified. A classified program counts as
#: classified, not as passed.
CLASSIFIED = {
    "CP2/RESERVED/VEXTT/": "krom-vs-nemu64: VINST's ACCUM_LO (VEXTT passes)",
    "CP2/RESERVED/VEXTQ/": "krom-vs-nemu64: VINSQ's ACCUM_LO (VEXTQ passes)",
    "CP2/RESERVED/VEXTN/": "krom-vs-nemu64: VINSN's ACCUM_LO (VEXTN passes)",
    "CP2/RESERVED/VSAC/": "krom-vs-nemu64: VSUM's ACCUM_LO (VSAC passes)",
    "CP2/RESERVED/VACC/": "krom-vs-nemu64: V30's and V31's ACCUM_LO (each picture shows the"
    " previous run's sum)",
    "CP2/RESERVED/V073/": "krom-vs-nemu64: VNULL's ACCUM_LO (V59 passes)",
    "CP2/RESERVED/VMULQ/": "picture-layout: the ROM's own checks pass; the picture's lines sit"
    " one to two pixels off from row 40 (another build), its values the same by eye",
}


def rsptest_dir() -> Path:
    return Path(os.environ.get("KROM_N64", ROOT / "reference/src/krom-n64")) / "RSPTest"


def smoke_list() -> list[str]:
    base = rsptest_dir()
    roms = sorted(str(p.relative_to(base)) for p in (base / "CPU").glob("**/*.N64"))
    roms += sorted(str(p.relative_to(base)) for p in (base / "MEM").glob("**/*.N64"))
    roms += sorted(str(p.relative_to(base)) for p in (base / "DMAAlignment-SP").glob("*.N64"))
    for name in CP2_SMOKE:
        roms += sorted(str(p.relative_to(base)) for p in (base / "CP2" / name).glob("*.N64"))
    return roms


def text_lines(rows: list[bytes], column: int, row: int) -> list[bytes]:
    """The result area's distinct pixel lines (run_krom.py, ``result_column``)."""
    out: list[bytes] = []
    for line in rows[8 * row :]:
        part = line[8 * column * 3 :]
        if not out or out[-1] != part:
            out.append(part)
    while out and not any(out[-1]):
        out.pop()
    return out


def area(found: dict[str, set[tuple[int, int]]], column: int, row: int, only) -> dict[str, set]:
    return {
        k: {c for c in v if c[0] >= row and c[1] >= column and (only is None or c[0] in only)}
        for k, v in found.items()
    }


def one(rel: str, png_out: str | None, limit: int) -> str:
    from n64_python.framebuffer import frame, read_png, write_png

    path = rsptest_dir() / rel
    height, column, row, only = FAMILIES[rel.split("/")[0]]
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{rel} FAIL boot {why} {machine.frozen or ''}"
    loop = final_loop(cart.rom, cart.header.entry)
    why = machine.run(limit, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == loop)
    if why != "until":
        return f"{rel} FAIL run {why} {machine.frozen or ''}"
    width, height, rows = frame(machine, height)
    if png_out:
        write_png(png_out, width, height, rows)
    ours = area(cells(rows), column, row, only)
    verdict = "PASS" if ours["green"] and not ours["red"] else "FAIL"
    sp = machine.board.sp
    text = (
        f"{rel} {verdict} result cells green {len(ours['green'])} red {len(ours['red'])}"
        f" (RSP {sp.rsp.instructions} instructions, SP_STATUS {sp.status:#x})"
    )
    picture = path.with_suffix(".png")
    if picture.exists():
        pw, ph, prow = read_png(picture)
        if ph == 2 * height and all(prow[y] == prow[y + 1] for y in range(0, ph, 2)):
            prow, ph = prow[::2], ph // 2  # a 240-line buffer shown on 480 lines
            text += " (picture line-doubled)"
        theirs = area(cells(prow), column, row, only)
        same = text_lines(prow, column, row) == text_lines(rows, column, row)
        exact = sum(a == b for a, b in zip(prow, rows)) if pw == width else 0
        text += (
            f"; picture green {len(theirs['green'])} red {len(theirs['red'])}"
            f" verdict-text {'MATCH' if same else 'DIFFER'}; rows identical {exact}/{ph}"
        )
        if not same:
            text = text.replace(f"{rel} {verdict}", f"{rel} FAIL")
        elif verdict == "FAIL" and not ours["green"] and not ours["red"] and exact == ph:
            # no verdict cells where the family prints them (SORT draws a 320-pixel screen
            # of its own), but every row equals the picture's: the picture is the verdict
            text = text.replace(f"{rel} FAIL", f"{rel} PASS (picture-identical, no cells)")
    for prefix, why in CLASSIFIED.items():
        if rel.startswith(prefix) and " PASS" not in text.split(";")[0]:
            text = text.replace(f"{rel} FAIL", f"{rel} CLASSIFIED [{why}]", 1)
    return text + f" ({machine.instructions} CPU instructions)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--png")
    parser.add_argument("--limit", type=int, default=400_000_000)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.png, args.limit))
        return 0
    roms = smoke_list()
    argv = [[args.python, __file__, "--one", rom, "--limit", str(args.limit)] for rom in roms]
    results = parallel(argv, args.jobs, args.timeout)
    passed = with_picture = matched = classified = 0
    for rom, (code, out, seconds) in zip(roms, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"{rom} FAIL exit {code}"
        passed += f"{rom} PASS" in line
        classified += f"{rom} CLASSIFIED" in line
        with_picture += "picture" in line
        matched += "verdict-text MATCH" in line
        print(f"{line} [{seconds:.0f} s]")
    print(f"{passed} / {len(roms)} pass, {classified} classified; {matched} / {with_picture}"
          " match their pictures' text")  # fmt: skip
    return 0 if passed + classified == len(roms) else 1


if __name__ == "__main__":
    sys.exit(main())
