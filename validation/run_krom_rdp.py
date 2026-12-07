#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's RDPTest programs (PeterLemon/N64 7085543, Unlicense) through the whole board, judged
by their pictures (M4a).

The smoke list, 2 programs:

- RDPTest/CPU/RDPTestCPU.N64: the CPU writes DPC_START/DPC_END for a command list in RDRAM
  (Set_Scissor, Set_Other_Modes FILL, Set_Color_Image RGBA32 320 wide, two Set_Fill_Color /
  Fill_Rectangle pairs, Sync_Full), then prints the eight DPC registers and checks four
  (START $0001B070, END and CURRENT $0001B0B0, STATUS $00000080);
- RDPTest/RSP/RDPTestRSP.N64: the same list in DMEM, XBUS set by the CPU, DPC_START/END
  written by the RSP's MTC0 c8/c9 (only scalar RSP code), then the same print-out (START
  0, END and CURRENT $40, STATUS $81).

Each program ends in ``Loop: j Loop; nop``; the run stops when the PC first reaches it
(run_krom.py's ``final_loop``) and reads the 320x240 frame buffer at VI_ORIGIN. Verdicts:

- the program's own checks: the result area (x >= 272, the TEST column; y 40-95, the four
  checked rows) shows four green PASS cells and no red;
- the picture beside the program (``RDPTestCPU.png``, 320x240): pixel by pixel, row by row;
  the differing rows are classified by the line of the print-out they fall in (``LINES``)
  and by whether they lie in the two filled rectangles' area. As for CPUTest (run_krom.py),
  the pictures are the author's expected screens, tier 3, capture unverified: both show 0
  in the CLOCK, BUFBUSY, PIPEBUSY and TMEM rows, where a console's DPC_CLOCK runs from
  power on (DOC: n64brew RDP Interface; TEST ROM: nemu64-test's rsp_timing tests read it
  advancing), so those rows are expected to differ: the counters' values are timing,
  HYPOTHESIS until M6 (rdp/timing.py).

A program passes when its own checks pass and every row outside the four counter lines is
pixel-identical to its picture.

    python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python      # both, 2 jobs
    python3 validation/run_krom_rdp.py --one CPU/RDPTestCPU.N64 --png out.png

The ROMs are read in place from ``KROM_N64`` (default: this repository's git-ignored
``reference/src/krom-n64``, scripts/fetch_references.py).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, boot, parallel, run_to_entry  # noqa: E402
from run_krom import cells, final_loop  # noqa: E402

SMOKE = ("CPU/RDPTestCPU.N64", "RSP/RDPTestRSP.N64", XBUS := "../RSPTest/XBUS/RSPXBUSRDP.N64")

#: the print-out's lines (their .asm files: PrintString y positions), 8 pixels high each
LINES = {
    8: "header", 16: "page break", 24: "DPC Register", 40: "START", 56: "END",
    72: "CURRENT", 88: "STATUS", 104: "CLOCK", 120: "BUFBUSY", 136: "PIPEBUSY",
    152: "TMEM", 224: "page break",
}  # fmt: skip
COUNTERS = ("CLOCK", "BUFBUSY", "PIPEBUSY", "TMEM")
#: the second fill rectangle, inclusive (the .asm: XL 312, YL 224, XH 192, YH 160)
RECT = (192, 160, 312, 224)


def rdptest_dir() -> Path:
    return Path(os.environ.get("KROM_N64", ROOT / "reference/src/krom-n64")) / "RDPTest"


def classify(y: int, ours: bytes, theirs: bytes) -> str:
    for top, name in LINES.items():
        if top <= y < top + 8:
            return name
    xs = [x // 3 for x in range(0, len(ours), 3) if ours[x : x + 3] != theirs[x : x + 3]]
    if RECT[1] <= y <= RECT[3]:
        inside = all(RECT[0] <= x <= RECT[2] for x in xs)
        return "rectangle" if inside else "rectangle row, outside it"
    return "background"


def xbus(rel: str, png_out: str | None, limit: int) -> str:
    """RSPTest/XBUS/RSPXBUSRDP.N64 (M4b): the CPU sets XBUS and starts the RSP, whose code
    writes DPC_START/END for a list in DMEM: FILL clears of a 16-bit depth image and colour
    image, then four 1-cycle fill rectangles (the blender's first cycle P = blend colour, Z
    from the primitive depth register, compare and update) overlapping by depth. The CPU
    reaches its final loop at once, so the run continues until the RSP has halted on its
    BREAK. Judged by its picture (``RSPXBUSRDP.png``, the author's expected screen, tier 3,
    capture unverified): as its sequence of distinct pixel lines (runs of identical lines
    collapsed, as run_krom_rsp.py compares the RSPTest pictures, several of which sit lower
    by repeated lines), and row by row for the record."""
    from n64_python.framebuffer import frame, read_png, write_png

    path = rdptest_dir() / rel
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"FAIL {rel} boot {why} {machine.frozen or ''}"
    loop = final_loop(cart.rom, cart.header.entry)
    why = machine.run(limit, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == loop)
    sp = machine.board.sp
    if why == "until":
        why = machine.run(limit, until=lambda m: (sp.status & 3) == 3)  # HALT and BROKE
    if why != "until":
        return f"FAIL {rel} run {why} {machine.frozen or ''}"
    width, height, rows = frame(machine, 240)
    if png_out:
        write_png(png_out, width, height, rows)
    pw, ph, prow = read_png(path.with_suffix(".png"))
    if (pw, ph) != (width, height):
        return f"FAIL {rel} picture {pw}x{ph} against {width}x{height}"
    same = sum(a == b for a, b in zip(prow, rows))

    def runs(lines):
        out = []
        for line in lines:
            if not out or out[-1][0] != line:
                out.append([line, 0])
            out[-1][1] += 1
        return out

    ours, theirs = runs(rows), runs(prow)
    distinct = [r[0] for r in ours] == [r[0] for r in theirs]
    lengths = "; run lengths ours " + " ".join(str(r[1]) for r in ours)
    lengths += ", picture " + " ".join(str(r[1]) for r in theirs)
    dpc = machine.board.rdp
    return (
        f"{'PASS' if distinct else 'FAIL'} {rel} distinct lines"
        f" {'MATCH' if distinct else 'DIFFER'} ({len(ours)} / {len(theirs)}), picture rows"
        f" identical {same}/{ph}{lengths}; DPC_STATUS {dpc.status:#x}, RDP pixels"
        f" {dpc.core.pipeline.pixels}, undrawn {dpc.core.undrawn}"
        f" ({machine.instructions} CPU instructions)"
    )


def one(rel: str, png_out: str | None, limit: int) -> str:
    from n64_python.framebuffer import frame, read_png, write_png

    if rel == XBUS:
        return xbus(rel, png_out, limit)
    path = rdptest_dir() / rel
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{rel} FAIL boot {why} {machine.frozen or ''}"
    loop = final_loop(cart.rom, cart.header.entry)
    why = machine.run(limit, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == loop)
    if why != "until":
        return f"{rel} FAIL run {why} {machine.frozen or ''}"
    width, height, rows = frame(machine, 240)
    if png_out:
        write_png(png_out, width, height, rows)
    found = cells(rows)
    area = {k: {c for c in v if 5 <= c[0] <= 11 and c[1] >= 34} for k, v in found.items()}
    own = len(area["green"]) >= 4 and not area["red"]
    dpc = machine.board.rdp
    text = (
        f"{rel} checks {'PASS' if own else 'FAIL'} (green {len(area['green'])}"
        f" red {len(area['red'])}; DPC_STATUS {dpc.status:#x}, MI_INTERRUPT"
        f" {machine.board.mi.interrupt:#x}, RDP undrawn {dpc.core.undrawn})"
    )
    verdict = own
    picture = path.with_suffix(".png")
    if picture.exists():
        pw, ph, prow = read_png(picture)
        if (pw, ph) != (width, height):
            return text + f"; picture {pw}x{ph} against {width}x{height} FAIL"
        differ: dict[str, int] = {}
        for y in range(ph):
            if prow[y] != rows[y]:
                kind = classify(y, rows[y], prow[y])
                differ[kind] = differ.get(kind, 0) + 1
        same = ph - sum(differ.values())
        unexplained = {k: v for k, v in differ.items() if k not in COUNTERS}
        verdict = own and not unexplained
        listed = ", ".join(f"{k} {v}" for k, v in differ.items()) or "none"
        text += f"; picture rows identical {same}/{ph}, differing rows by line: {listed}"
    return f"{'PASS' if verdict else 'FAIL'} {text} ({machine.instructions} CPU instructions)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--png")
    parser.add_argument("--limit", type=int, default=100_000_000)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.png, args.limit))
        return 0
    argv = [[args.python, __file__, "--one", rom, "--limit", str(args.limit)] for rom in SMOKE]
    results = parallel(argv, args.jobs, args.timeout)
    passed = 0
    for rom, (code, out, seconds) in zip(SMOKE, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"FAIL {rom} exit {code}"
        passed += line.startswith("PASS")
        print(f"{line} [{seconds:.0f} s]")
    print(f"{passed} / {len(SMOKE)} pass")
    return 0 if passed == len(SMOKE) else 1


if __name__ == "__main__":
    sys.exit(main())
