#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's CPUTest programs (PeterLemon/N64 7085543, Unlicense) through the whole board,
their verdicts read from the frame buffer: the CPU folder (45 ROMs, rung 1) and, with
``--folder CP0`` or ``--folder Exceptions``, the 2 + 17 programs of vr4300-python's rung 2;
with ``--folder CP1``, the 46 programs of its rung 3 (COP1FullMode and the FPUCompare
matrices print tables of values, so their verdict is the whole screen against the picture).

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
    python3 validation/run_krom.py --folder Exceptions --jobs 4

**The launcher's state (CP0 and Exceptions folders).** Those programs print CP0 registers
"before" anything happens and judge them, and their pictures show the state a console had
at the cartridge's entry after the author's launcher: Status 0x241000E0 (SR set: a soft
reset or NMI happened; KX, SX, UX set; CU0 clear), Cause 0xB000007C outside its IP bits,
EPC, ErrorEPC and BadVAddr 0xFFFFFFFF, Context 0x007FFFF0, EntryHi 0xDEF5E0AB (krom's
COP0Register expected table and pictures, the "before" column of the Exceptions
pictures; TEST ROM, tier 3). EntryHi's ASID matters: the TLB is never written by these
programs, and our cold reset's zeroed TLB maps VPN2 0 with ASID 0 (invalid entries), so
with ASID 0 a miss at address 0x10 would be a TLB Invalid instead. Neither our functional IPL1-2 nor
MAME 0.285 (Status 0x34000000 at the entry: scripts/mame_handover.py) leaves that state,
and KX decides the TLB-miss vector these programs judge. So at the entry point the runner
applies it (``launcher_state``; ``--no-launcher`` runs without it). It is a test-harness
input, named as such, not a claim about any boot path.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boot, krom_dir, parallel, run_to_entry  # noqa: E402

RED, GREEN = b"\xff\x00\x00", b"\x00\x80\x00"

#: The CP0 values the launcher state sets at the entry point (module docstring).
LAUNCHER_STATUS = 0x241000E0
LAUNCHER_CAUSE = 0xB000007C  # BD, CE = 3, ExcCode 31: outside IP7-IP0
LAUNCHER_EPC = 0xFFFFFFFFFFFFFFFF  # also ErrorEPC and BadVAddr
LAUNCHER_CONTEXT = 0x007FFFF0
LAUNCHER_ENTRYHI = 0xFFFFFFFFDEF5E0AB & 0xC00000FFFFFFE0FF
#: The first cell column of each folder's PASS/FAIL words (the .asm files: CPU x = 512,
#: Exceptions x = 340, COP0Cause x = 252; COP0Register prints them at x = 88 and 252 and
#: has no red labels).
VERDICT_COLUMN = {
    "CPU": 64,
    "Exceptions": 42,
    "CP0/COP0Cause": 31,
    "CP0/COP0Register": 0,
    "CP1": 64,
}
#: CP1 programs that print a table of values instead of PASS/FAIL words (COP1FullMode's
#: registers; FPUCompare's FCR31 after each compare, coloured red when C is 0 and green
#: when it is 1): their verdict is the whole screen against their picture.
TABLES = ("COP1FullMode", "FPUCompare-")


def launcher_state(cpu) -> None:
    cpu.cp0[12] = LAUNCHER_STATUS
    cpu.cp0[13] = (cpu.cp0[13] & 0xFF00) | LAUNCHER_CAUSE
    cpu.cp0[14] = cpu.cp0[30] = cpu.cp0[8] = LAUNCHER_EPC
    cpu.cp0[4] = LAUNCHER_CONTEXT
    cpu.cp0[10] = LAUNCHER_ENTRYHI


def final_loop(rom: bytes, entry: int) -> int:
    """The final ``Loop:`` (module docstring); COP0Register's loop redraws the whole
    screen, longer than 0x200 bytes: then the longest backward ``j`` with a ``nop`` slot."""
    try:
        return _final_loop(rom, entry)
    except SystemExit:
        base = entry & 0xFFFFFFFF
        best = None
        for offset in range(0x1000, min(len(rom), 0x101000) - 4, 4):
            word = int.from_bytes(rom[offset : offset + 4], "big")
            if word >> 26 != 2 or int.from_bytes(rom[offset + 4 : offset + 8], "big") != 0:
                continue
            address = base + offset - 0x1000
            target = (address & 0xF0000000) | ((word & 0x03FFFFFF) << 2)
            if address - 0x10000 <= target <= address and (
                best is None or address - target > best[0]
            ):
                best = (address - target, target)
        if best is None:
            raise
        return best[1]


def _final_loop(rom: bytes, entry: int) -> int:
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


#: ``sw t0,0(t1)``: the TIMINGNTSC programs' store of each row's count to COUNTWORD.
COUNT_STORE = 0xAD280000


def timing_rows(path, rom: bytes, entry: int) -> tuple[list[tuple[str, int]], set[int]]:
    """The TIMINGNTSC programs (CPU, CP1): each row's name and check count from the .asm
    beside the ROM (``NAMEWAITEND:`` loops in order, ``NAMECOUNT: dw $....``), and the
    addresses of the COUNTWORD stores, where the runner reads each row's count from t0.
    Each row counts iterations of ``op; lw VI_V_CURRENT; sync; bne; addiu`` while the VI's
    half-line counter goes from 0 to 0x200; the check data are the author's console's
    counts (TEST ROM, tier 3), which jitter by up to 4 between rows whose loops take the
    same time on any model (ADD 0xDB1C, ADDU 0xDB1B, DADDU 0xDB1F)."""
    import re

    asm = path.with_suffix(".asm").read_text()
    expected = dict(re.findall(r"^(\w+)COUNT:\s*\n\s*dw \$([0-9A-Fa-f]+)", asm, re.M))
    names = re.findall(r"^  (\w+?)WAITEND:", asm, re.M)
    base = entry & 0xFFFFFFFF
    stores = {
        base + offset - 0x1000
        for offset in range(0x1000, min(len(rom), 0x101000), 4)
        if int.from_bytes(rom[offset : offset + 4], "big") == COUNT_STORE
    }
    return [(name, int(expected[name], 16)) for name in names], stores


def result_column(rows: list[bytes], x0: int = 512) -> list[bytes]:
    """The result column (x >= 512, below the header line) as its sequence of distinct
    lines: runs of identical lines collapsed, blank lines at the end dropped. Two screens
    with the same PASS and FAIL words in the same order give the same sequence even when
    one of them repeats a line: two of krom's pictures (CPUSB, CPUSH) repeat one line at
    y = 40 and are a line lower from there on, a capture's artefact, not a verdict."""
    out: list[bytes] = []
    for row in rows[16:]:
        part = row[x0 * 3 :]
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


def one(
    rel: str, png_out: str | None, limit: int, folder: str = "CPU", launcher: bool = True
) -> str:
    from n64_python.framebuffer import frame, read_png, write_png

    path = krom_dir() / "CPUTest" / folder / rel
    machine, cart = boot(path)
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{rel} FAIL boot {why} {machine.frozen or ''}"
    if launcher and folder != "CPU":
        launcher_state(machine.cpu)
    loop = final_loop(cart.rom, cart.header.entry)
    # COP0Register draws its screen inside the loop: stop at the loop's second arrival
    arrivals = [2 if rel.startswith("COP0Register") else 1]
    rows_expected, stores, counts = [], set(), []
    if "TIMINGNTSC" in rel:
        rows_expected, stores = timing_rows(path, cart.rom, cart.header.entry)

    def at_loop(m) -> bool:
        pc = m.cpu.pc & 0xFFFFFFFF
        if pc in stores:
            counts.append(m.cpu.gpr[8] & 0xFFFFFFFF)
        if pc == loop:
            arrivals[0] -= 1
        return arrivals[0] == 0

    why = machine.run(limit, until=at_loop)
    if why != "until":
        return f"{rel} FAIL run {why} {machine.frozen or ''} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
    key = folder if folder != "CP0" else f"CP0/{rel.split('/')[0]}"
    column = VERDICT_COLUMN[key]
    picture = path.with_suffix(".png")
    if not picture.exists():  # COP0Register: two pictures, its first screen is "before"
        picture = path.with_name(f"{path.stem} - before overflow.png")
    vi_width = machine.board.vi.regs[2] & 0xFFF
    height = 480 if vi_width >= 640 else 240
    width, height, rows = frame(machine, height)
    if png_out:
        write_png(png_out, width, height, rows)
    ours = cells(rows)
    # the result column: krom draws headers (top row) and instruction names (left) in red
    # too; PASS (green) and FAIL (red) sit right of x = 512, below y = 16 (the .asm files)
    results = {k: {c for c in v if c[0] >= 2 and c[1] >= column} for k, v in ours.items()}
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
        same_text = result_column(prow, column * 8) == result_column(rows, column * 8)
        if column == 0:
            # COP0Register prints register values (Count, Random...) on the verdict
            # lines: compare where the PASS and FAIL words are instead
            mine = {k: {c for c in v if c[0] >= 2} for k, v in cells(rows).items()}
            same_text = mine == {k: {c for c in v if c[0] >= 2} for k, v in theirs.items()}
        exact = sum(a == b for a, b in zip(prow, rows)) if pw == width else 0
        text += (
            f"; picture green {len(theirs['green'])} red {len(theirs['red'])}"
            f" verdict-text {'MATCH' if same_text else 'DIFFER'}; rows identical {exact}/{ph}"
        )
        table = folder == "CP1" and any(t in rel for t in TABLES)
        if table:
            # a table of values (TABLES): every line of the screen against the picture
            same_text = pw == width and exact == ph
            text = text.replace(f"{rel} {verdict}", f"{rel} {'PASS' if same_text else 'FAIL'}")
            text += " (table: whole screen)"
        if not same_text:
            text = text.replace(f"{rel} {verdict}", f"{rel} FAIL")
    text += f" ({machine.instructions} instructions)"
    if rows_expected:
        # the counts beside the check data, one line a row (the last line stays the
        # verdict, which the parallel runner reads), and their spread in the verdict line
        lines, deviations = [], []
        for (name, want), got in zip(rows_expected, counts):
            deviations.append((got - want) / want * 100)
            lines.append(
                f"  {name:8s} {got:6d} (0x{got:04X}) check {want:6d} (0x{want:04X})"
                f" {got - want:+6d} {deviations[-1]:+6.2f} %"
            )
        exact = sum(got == want for (_, want), got in zip(rows_expected, counts))
        text += (
            f"; counts {len(counts)} / {len(rows_expected)} read, {exact} exact,"
            f" deviation {min(deviations):+.2f} % to {max(deviations):+.2f} %"
        )
        text = "\n".join(lines + [text])
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--png")
    parser.add_argument("--limit", type=int, default=400_000_000)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=5400)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--folder", default="CPU", choices=("CPU", "CP0", "Exceptions", "CP1"))
    parser.add_argument(
        "--no-launcher", action="store_true", help="CP0/Exceptions: no launcher state"
    )
    parser.add_argument("--only", nargs="*", help="ROMs whose path contains one of these")
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.png, args.limit, args.folder, not args.no_launcher))
        return 0
    base = krom_dir() / "CPUTest" / args.folder
    roms = sorted(str(p.relative_to(base)) for p in base.glob("*/*.[Nn]64"))
    roms += sorted(str(p.relative_to(base)) for p in base.glob("*/*/*.[Nn]64"))
    if args.only:
        roms = [r for r in roms if any(o in r for o in args.only)]
    extra = ["--folder", args.folder] + (["--no-launcher"] if args.no_launcher else [])
    argv = [
        [args.python, __file__, "--one", rom, "--limit", str(args.limit), *extra] for rom in roms
    ]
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
