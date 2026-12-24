#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""How long does the RDP work? The question for a console of docs/console-questions.md, as a
ROM of our own, with what the board and ares answer.

    NUST64=.../nust64 [EMU_TOOLS=... N64_PIF_DIR=...] python3 validation/rdp_time_probe.py \\
        --out DIR [--ares] [--python .venv-pypy/bin/python]

The program is ours, MIPS words written here (cic_probe.py's small assembler); nust64 and
libdragon's open IPL3 make it a ROM, so nothing of Nintendo's is in it. For each display list
of ``CASES``, each ended by SYNC_FULL, it waits for line 0x40 of the picture, clears the DP
interrupt, writes DPC_START, reads CP0 Count, writes DPC_END, polls MI_INTERRUPT for the DP
bit and reads Count again. The whole set is read twice. Then it shows the ticks (46.875 MHz,
three to every four RCP cycles) as hexadecimal, a row a case, a column a pass, and stops.

``DIR/rdp-time.z64`` is the ROM for a console. ``--ares`` runs a second one that also sends
the numbers to the IS-Viewer, which no console has. The board's side is this repository's.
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
import rdp_probe as rdp  # noqa: E402
import vi_probe  # noqa: E402
from cic_probe import (  # noqa: E402
    S0, S1, S2, S3, S4, S5, S6, S7, T0, T1, T2, T3, T4, T5, Asm, addiu, andi, lbu, lui, lw, ori, sw,
)  # fmt: skip

WIDTH, HEIGHT = 320, 240
LOAD = 0x400
CODE_BYTES = 0x800
FONT = LOAD + CODE_BYTES
TABLE = FONT + 16 * 8  # start and end of each list, then the lists
SCREEN, IMAGE, DEPTH, RESULTS = 0x100000, 0x140000, 0x180000, 0x200000
PASSES = 2
LINE = 0x40  # VI_CURRENT at each start: the VI is fetching the picture
#: 5 x 7 digits, drawn for this program: a row a byte, bit 4 the left dot
DIGITS = """
0E11131519110E 040C040404040E 0E11010204081F 1F02040201110E 02060A121F0202 1F101E0101110E
0608101E11110E 1F010204080808 0E11110E11110E 0E11110F01020C 0E11111F111111 1E11111E11111E
0E11101010110E 1C12111111121C 1F10101E10101F 1F10101E101010
""".split()


def rectangle() -> int:
    return rdp.cmd(0x36, (WIDTH * 4) << 44 | (HEIGHT * 4) << 32)


def fill_modes(cycle: int, low: int = 0) -> int:
    return rdp.cmd(0x2F, cycle << 52 | rdp.NO_DITHER | low)


#: blended with memory: P primitive x A fog alpha + M memory x B (1 - A), force_blend
READ = rdp.IMAGE_READ | rdp.FORCE_BLEND | rdp.blender(0, 1, 1, 0)
DEPTH_TEST = rdp.Z_SOURCE_PRIM | rdp.Z_COMPARE | rdp.Z_UPDATE
#: name, the other modes, the colour image's size (2: 16-bit, 3: 32-bit), rectangles; None: no
#: rectangle. Every rectangle is 320 x 240.
CASES = (
    ("SYNC_FULL alone", None, 2, 0),
    ("FILL, 16-bit", fill_modes(3), 2, 1),
    ("1-cycle, 16-bit", fill_modes(0), 2, 1),
    ("2-cycle, 16-bit", fill_modes(1), 2, 1),
    ("2-cycle, 16-bit, reads memory", fill_modes(1, READ), 2, 1),
    ("1-cycle, 16-bit, depth test and write", fill_modes(0, DEPTH_TEST), 2, 1),
    ("1-cycle, 32-bit", fill_modes(0), 3, 1),
    ("1-cycle, 16-bit, twice", fill_modes(0), 2, 2),
)


def display_list(modes, size: int, count: int) -> bytes:
    words = [rdp.cmd(0x3F, size << 51 | (WIDTH - 1) << 32 | IMAGE), rdp.cmd(0x3E, DEPTH),
             rdp.cmd(0x2D, (WIDTH * 4) << 12 | HEIGHT * 4), rdp.cmd(0x3C, rdp.COMBINE_PRIM),
             rdp.cmd(0x37, 0x00010001), rdp.cmd(0x38, 0x80), rdp.cmd(0x3A, 0x4080C0FF),
             rdp.cmd(0x2E, 0x10000000)]  # fmt: skip
    if modes is not None:
        words += [modes] + [rectangle()] * count
    return b"".join(struct.pack(">Q", w) for w in words + [rdp.cmd(0x29)])


def program(isviewer: bool) -> bytes:
    a, names = Asm(), iter(range(1000))

    def li(reg, value):
        a(lui(reg, value >> 16), ori(reg, reg, value))

    def count(reg):
        a(0x40000000 | reg << 16 | 9 << 11)

    li(T0, 0xA4800000)  # the SI; then the boot's end told to the PIF (command 0x08), which
    a.label("si")  # stops a console some seconds after power-on otherwise (DOC)
    a(lw(T1, 0x18, T0), andi(T1, T1, 3))
    a.bne(T1, 0, "si")
    li(T0, 0xBFC007C0)
    a(addiu(T1, 0, 8), sw(T1, 0x3C, T0))
    li(T0, 0xA0000000 | SCREEN)  # black, but for the 5551 alpha bit
    li(T1, 0xA0000000 | SCREEN + WIDTH * HEIGHT * 2)
    li(T2, 0x00010001)
    a.label("clear")
    a(sw(T2, 0, T0), addiu(T0, T0, 4))
    a.bne(T0, T1, "clear")
    li(T0, vi_probe.VI_BASE)
    li(T1, SCREEN)
    a(sw(T1, 4, T0))
    for offset, value in vi_probe.VI_REGS:
        li(T1, {0x08: WIDTH, 0x30: 0x200}.get(offset, value))
        a(sw(T1, offset, T0))
    li(T1, 0x302)  # 16-bit, no AA, no filter
    a(sw(T1, 0, T0))
    li(S0, vi_probe.VI_BASE)
    li(S1, 0xA4300000)  # the MI
    li(S2, rdp.DPC_BASE)
    li(S4, 0xA0000000 | RESULTS)
    a(ori(T1, 0, 0x15), sw(T1, 0x0C, S2))  # XBUS, FREEZE and FLUSH off
    li(S5, 0xA0000000 | RESULTS + 4 * PASSES * len(CASES))
    a.label("pass")
    li(S3, 0xA0000000 | TABLE)
    li(S6, 0xA0000000 | TABLE + 8 * len(CASES))
    a.label("case")
    a(lw(T1, 0, S3), lw(T2, 4, S3))
    for wanted in ("bne", "beq"):  # leave the line, then meet it: its start
        name = f"line{next(names)}"
        a.label(name)
        a(lw(T3, 0x10, S0), andi(T3, T3, 0x3FE), addiu(T4, 0, LINE))
        getattr(a, "beq" if wanted == "bne" else "bne")(T3, T4, name)
    a(ori(T3, 0, 0x800), sw(T3, 0, S1))  # the DP interrupt cleared
    a(sw(T1, 0, S2))
    count(T4)
    a(sw(T2, 4, S2))
    a.label("poll")
    a(lw(T3, 8, S1), 0, andi(T3, T3, 0x20))
    a.beq(T3, 0, "poll")
    count(T5)
    a(T5 << 21 | T4 << 16 | T5 << 11 | 0x23, sw(T5, 0, S4))  # subu t5, t5, t4
    a(addiu(S4, S4, 4), addiu(S3, S3, 8))
    a.bne(S3, S6, "case")
    a.bne(S4, S5, "pass")
    if isviewer:
        li(S4, 0xA0000000 | RESULTS)
        li(S0, 0xA4600000)
        li(S1, 0xB3FF0000)
    for k in range(PASSES * len(CASES)):  # eight digits a reading
        row, column = k % len(CASES), k // len(CASES)
        li(S4, 0xA0000000 | RESULTS + 4 * k)
        li(S2, 0xA0000000 | SCREEN + 2 * (WIDTH * (32 + 20 * row) + 40 + 120 * column))
        a.branch(1, 0, 17, "show")  # bal
    if isviewer:
        for k in range(PASSES * len(CASES)):
            li(S4, 0xA0000000 | RESULTS + 4 * k)
            name = f"pi{next(names)}"
            a(lw(T1, 0, S4))
            a.label(name)
            a(lw(T0, 0x10, S0), andi(T0, T0, 3))
            a.bne(T0, 0, name)
            a(sw(T1, 0x20 + 4 * k, S1))
        a.label("pi")
        a(lw(T0, 0x10, S0), andi(T0, T0, 3))
        a.bne(T0, 0, "pi")
        a(addiu(T0, 0, 4 * PASSES * len(CASES)), sw(T0, 0x14, S1))
    a.label("end")
    a.beq(0, 0, "end")
    a.label("show")  # the word at s4 as eight digits at s2
    a(lw(S5, 0, S4), addiu(S6, 0, 8))
    li(S7, 0xA0000000 | FONT)
    a.label("digit")
    a(S5 << 16 | T0 << 11 | 28 << 6 | 2, S5 << 16 | S5 << 11 | 4 << 6)  # srl t0; sll s5
    a(T0 << 16 | T0 << 11 | 3 << 6, T0 << 21 | S7 << 16 | T0 << 11 | 0x21)  # sll; addu
    a(addiu(T1, 0, 8), addiu(T5, S2, 0))
    a.label("row")
    a(lbu(T2, 0, T0), addiu(T3, 0, 8), 0)
    a.label("dot")
    a(T2 << 16 | T4 << 11 | 7 << 6 | 2, andi(T4, T4, 1))  # srl t4, t2, 7: the left dot
    a(T4 << 16 | T4 << 11 | 0x23, ori(T4, T4, 1))  # subu t4, zero, t4: 0xFFFF or 1
    a(0xA4000000 | T5 << 21 | T4 << 16, T2 << 16 | T2 << 11 | 1 << 6)  # sh t4; sll t2, t2, 1
    a(addiu(T5, T5, 2), addiu(T3, T3, -1))
    a.bne(T3, 0, "dot")
    a(addiu(T5, T5, 2 * WIDTH - 16), addiu(T0, T0, 1), addiu(T1, T1, -1))
    a.bne(T1, 0, "row")
    a(addiu(S2, S2, 16), addiu(S6, S6, -1))
    a.bne(S6, 0, "digit")
    a(31 << 21 | 8, 0)  # jr ra; nop
    code = a.code()
    assert len(code) <= CODE_BYTES, len(code)
    return code.ljust(CODE_BYTES, b"\0")


def blob(isviewer: bool) -> bytes:
    font = b"".join(bytes(b << 2 for b in bytes.fromhex(d)) + b"\0" for d in DIGITS)
    lists, table, at = b"", b"", TABLE + 8 * len(CASES)
    for _name, modes, size, count in CASES:
        dl = display_list(modes, size, count)
        table += struct.pack(">II", at + len(lists), at + len(lists) + len(dl))
        lists += dl
    return program(isviewer) + font + table + lists


def make_rom(out: Path, isviewer: bool) -> Path:
    nust64 = os.environ.get("NUST64")
    if not nust64:
        raise SystemExit("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)")
    stem = "rdp-time-isviewer" if isviewer else "rdp-time"
    elf = out / f"{stem}.elf"
    elf.write_bytes(vi_probe.elf(blob(isviewer), 0x80000000 | LOAD))
    subprocess.run([nust64, "--elf", str(elf), "-n", "RDP TIME"], check=True,
                   stdout=subprocess.DEVNULL)  # fmt: skip
    return out / f"{stem}.z64"


#: the board's side, run by ``--python`` (PyPy has no numpy, which the imports above want)
BOARD = """
import struct, sys
from n64_python import N64, Cartridge
rom, results, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
machine = N64()
machine.boot(Cartridge(open(rom, "rb").read()))
dump = machine.board.rdram.dump
why = machine.run(200_000_000, until=lambda m: any(dump(results + 4 * n - 4, 4)), every=1000)
if why != "until":
    raise SystemExit(f"the board stopped at {machine.cpu.pc & 0xFFFFFFFF:08X}: {why}")
print(*struct.unpack(f">{n}I", dump(results, 4 * n)))
"""


def board_ticks(rom: Path, python: str) -> list[int]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(HERE.parent / "src"), env.get("PYTHONPATH", "")])
    done = subprocess.run([python, "-c", BOARD, str(rom), str(RESULTS), str(PASSES * len(CASES))],
                          env=env, check=True, capture_output=True, text=True)  # fmt: skip
    return [int(word) for word in done.stdout.split()]


def ares_ticks(rom: Path, out: Path) -> list[int]:
    tool = Path(os.environ["EMU_TOOLS"]) / "tools/ares/run.py"
    subprocess.run([sys.executable, "-I", str(tool), "--machine", "n64-ntsc", "--rom", str(rom),
                    "--out", str(out / "ares"), "--frames", "300", "--frames-at", "300",
                    "--isviewer-out"], check=True, stdout=subprocess.DEVNULL)  # fmt: skip
    data = (out / "ares/isviewer.txt").read_bytes()
    return list(struct.unpack(f">{PASSES * len(CASES)}I", data[: 4 * PASSES * len(CASES)]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ares", action="store_true", help="ask ares too")
    parser.add_argument("--python", default=sys.executable, help="runs the board (PyPy)")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    sides = {"board": board_ticks(make_rom(args.out, False), args.python)}
    if args.ares:
        sides["ares"] = ares_ticks(make_rom(args.out, True), args.out)
    print("Count ticks (hexadecimal as on the screen), first and second pass")
    for k, (name, *_rest) in enumerate(CASES):
        cells = [f"{side} {t[k]:08X} {t[k + len(CASES)]:08X} ({t[k]})" for side, t in sides.items()]
        print(f"{k + 1} {name:40s}", "   ".join(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
