#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Black-box probe of the CIC's run-mode challenge (PIF command 0x02) through ares: chosen
15-byte challenges go through PIF RAM, the answers come back as text.

    EMU_TOOLS=... N64_PIF_DIR=... NO_INTRO_DIR=... python3 validation/cic_probe.py \\
        --out DIR (--structured | --random N [--seed S] | --challenges FILE) [--pal]

``FILE`` holds one challenge a line, 30 hex digits; ``--structured`` (the first batch) and
``--random`` make them instead. ``DIR/answers.txt`` gets a line each: the challenge, the 15
bytes that came back, the command byte with them, and the CP0 Count ticks (half the CPU
clock) from the challenge's write to the read. Each answer is compared with the board's
``answer_6105`` (cic.py); the exit status is 1 when one differs. ``--pal`` gives the header
a PAL country code, so that ares wires its 7105 instead of its 6105.

The program is ours, MIPS words written here. For each challenge it writes 64 bytes to PIF
RAM by SI DMA (the challenge at 0x30, 0x02 at 0x3F), reads them back once (``TRIES``: ares
answers again on every read), and prints them in hex on the IS-Viewer.

A machine answers as a 6105 only when it booted a 6105 cartridge, whose IPL3 is Nintendo's.
None is here: the IPL3 comes from the player's own cartridge (``--cart``) and is never printed
or read, and the ROM made with it stays in DIR and is never shipped. That IPL3 compares a
check of the first MiB after itself with the header's; the program is that MiB and the
challenges lie beyond it, so one check serves all. ``--find-check`` finds it again after the
program changes: the player's IPL3 runs on the board with a wrong check, a save state is
taken just before it reads the header's check, and from there each word the CPU's registers
hold is tried in the header until the program is reached (a value IPL3 computed of our
program, not IPL3's code).

ares is a closed box here (OBSERVED, tier 5): its CIC source, whose algorithm's origin is not
recorded, is not opened. How the rule was found from the answers, hypothesis by hypothesis,
is docs/pif-cic-boot.md, "The 6105 challenge".
"""

from __future__ import annotations

import argparse
import json
import os
import random
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402,F401  (puts the board's src on the path)

SET = "Nintendo - Nintendo 64 (BigEndian)"
CART = "Banjo-Tooie (USA)"
ENTRY = 0x80000400
MIB = 1 << 20  # what IPL3 loads and checks
DATA = 0xB0001000 + MIB  # the ROM after it: the count of challenges (16 bytes), then they
BUFFER = 0xA0300000  # 64 bytes out, 64 bytes back
FRAMES = 300  # ares's fields before the first answer (OBSERVED: fewer suffice)
#: One read of PIF RAM, soon after the write: ares leaves 0x02 set and runs the challenge
#: again on every SI read, on what PIF RAM then holds (OBSERVED: two reads give the answer's
#: answer), so the first read is the answer and later ones are not.
TRIES = 1
WAIT = 10  # loops (two instructions each) before each read
CHECK = (0xF6997014, 0x1824C83F)  # the header's check of program() under the 6105 IPL3
#: (--find-check: the board ran the player's IPL3 to it; a value IPL3 computed, not its code)
T0, T1, T2, T3, T4, T5 = 8, 9, 10, 11, 12, 13
S0, S1, S2, S3, S4, S5, S6, S7 = 16, 17, 18, 19, 20, 21, 22, 23


class Asm:
    def __init__(self) -> None:
        self.words, self.labels, self.fixes = [], {}, []

    def __call__(self, *words) -> None:
        self.words += words

    def label(self, name) -> None:
        self.labels[name] = len(self.words)

    def branch(self, op, rs, rt, name) -> None:  # with its delay slot's NOP
        self.fixes.append((len(self.words), name))
        self(op << 26 | rs << 21 | rt << 16, 0)

    def beq(self, rs, rt, name) -> None:
        self.branch(4, rs, rt, name)

    def bne(self, rs, rt, name) -> None:
        self.branch(5, rs, rt, name)

    def code(self) -> bytes:
        for at, name in self.fixes:
            self.words[at] |= (self.labels[name] - at - 1) & 0xFFFF
        return b"".join(struct.pack(">I", w) for w in self.words)


def lui(rt, imm):
    return 0x3C000000 | rt << 16 | imm & 0xFFFF


def ori(rt, rs, imm):
    return 0x34000000 | rs << 21 | rt << 16 | imm & 0xFFFF


def addiu(rt, rs, imm):
    return 0x24000000 | rs << 21 | rt << 16 | imm & 0xFFFF


def sw(rt, offset, base):
    return 0xAC000000 | base << 21 | rt << 16 | offset & 0xFFFF


def lw(rt, offset, base):
    return 0x8C000000 | base << 21 | rt << 16 | offset & 0xFFFF


def lbu(rt, offset, base):
    return 0x90000000 | base << 21 | rt << 16 | offset & 0xFFFF


def andi(rt, rs, imm):
    return 0x30000000 | rs << 21 | rt << 16 | imm


def program() -> bytes:
    a, n = Asm(), iter(range(1000))

    def li(reg, value):
        a(lui(reg, value >> 16), ori(reg, reg, value))

    def idle(status_base, offset):  # wait for DMA and I/O busy (bits 1-0) to clear
        name = f"idle{next(n)}"
        a.label(name)
        a(lw(T0, offset, status_base), andi(T0, T0, 3))
        a.bne(T0, 0, name)

    li(S0, DATA)
    a(lw(S1, 0, S0), lw(S6, 4, S0), lw(S7, 8, S0))  # the count, the tries, the wait
    a(addiu(S0, S0, 16), S1 << 16 | S1 << 11 | 4 << 6)  # sll s1, s1, 4
    a(S0 << 21 | S1 << 16 | S1 << 11 | 0x21)  # addu s1, s0, s1
    li(S2, BUFFER)
    li(S3, 0xA4800000)  # the SI
    li(S4, 0xA4600000)  # the PI
    li(S5, 0xB3FF0000)  # the IS-Viewer
    for k in range(0, 0x30, 4):
        a(sw(0, k, S2))
    a.label("next")
    idle(S4, 0x10)
    for k in range(0, 16, 4):
        a(lw(T0, k, S0), sw(T0, 0x30 + k, S2))
    idle(S3, 0x18)
    li(T1, BUFFER & 0x1FFFFFFF)
    li(T2, 0x1FC007C0)
    a(sw(T1, 0, S3), sw(T2, 0x10, S3), 0x40000000 | T5 << 16 | 9 << 11)  # mfc0 t5, Count
    idle(S3, 0x18)
    a(sw(0, 0x18, S3), addiu(T4, S6, 0))
    a.label("poll")
    a(addiu(T3, S7, 0))
    a.label("wait")
    a(addiu(T3, T3, -1))
    a.bne(T3, 0, "wait")
    a(addiu(T3, T1, 0x40), sw(T3, 0, S3), sw(T2, 4, S3))
    idle(S3, 0x18)
    a(sw(0, 0x18, S3), addiu(T4, T4, -1), lw(T0, 0x7C, S2), andi(T0, T0, 2))
    a.beq(T0, 0, "print")
    a.bne(T4, 0, "poll")
    a.label("print")
    a(0x40000000 | T0 << 16 | 9 << 11, T0 << 21 | T5 << 16 | T0 << 11 | 0x23)  # mfc0; subu
    a(sw(T0, 0x80, S2))  # the Count ticks (half the CPU clock) from the write to the answer
    for k in range(10):  # two bytes, four hex digits, a word
        a(ori(T3, 0, 0))
        for b in range(2):
            for shift in (4, 0):
                a(lbu(T0, 0x70 + 2 * k + b, S2), T0 << 16 | T0 << 11 | shift << 6 | 2,  # srl
                  andi(T0, T0, 15), 0x2C000000 | T0 << 21 | T4 << 16 | 10,  # sltiu t4, t0, 10
                  addiu(T0, T0, 0x57))  # a-f
                skip = f"digit{next(n)}"
                a.beq(T4, 0, skip)
                a(addiu(T0, T0, 0x30 - 0x57))
                a.label(skip)
                a(T3 << 16 | T3 << 11 | 8 << 6, T3 << 21 | T0 << 16 | T3 << 11 | 0x25)  # sll; or
        idle(S4, 0x10)
        a(sw(T3, 0x20 + 4 * k, S5))
    idle(S4, 0x10)
    a(addiu(T0, 0, 40), sw(T0, 0x14, S5))
    a(addiu(S0, S0, 16))
    a.bne(S0, S1, "next")
    a.label("end")
    a.beq(0, 0, "end")
    return a.code().ljust(MIB, b"\0")


def cartridge_ipl3(name: str) -> bytes:
    path = Path(os.environ["NO_INTRO_DIR"]) / SET / f"{name}.zip"
    with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as rom:
        rom.read(0x40)
        return rom.read(0xFC0)


def image(challenges: list[bytes], ipl3: bytes, check: tuple[int, int] = CHECK,
          country: bytes = b"E") -> bytes:
    """The ROM: a header of ours (retail PI timing, the entry point, the check, the country
    code: ares gives a cartridge whose code is not NTSC the 7105, an NTSC one the 6105), the
    IPL3, the program, the challenges."""
    header = struct.pack(">6I", 0x80371240, 0xF, ENTRY, 0, *check).ljust(0x20, b"\0")
    header = (header + b"CIC PROBE".ljust(20)).ljust(0x3E, b"\0") + country + b"\0"
    data = struct.pack(">4I", len(challenges), TRIES, WAIT, 0)
    data += b"".join(c + b"\x02" for c in challenges)
    rom = header + ipl3 + program() + data
    return rom.ljust(2 * MIB, b"\0")


def find_check(ipl3: bytes) -> tuple[int, int]:
    from n64_python import N64, Cartridge, savestate

    def Watched(rom: bytes) -> Cartridge:
        """A cartridge that lists the header's check words read, by byte offset (``reads``;
        a plain Cartridge, as save states want, with its read16 wrapped)."""
        cart = Cartridge(rom)
        cart.reads, read16 = [], cart.read16

        def watched(pi_address):
            offset = pi_address & 0x1FFFFFFF
            if 0x10000010 <= offset < 0x10000018:
                cart.reads.append(offset & 0xFF)
            return read16(pi_address)

        cart.read16 = watched
        return cart

    def until_reads(count):
        return lambda m: len(cart.reads) >= count or m.cpu.pc & 0xFFFFFFFF == ENTRY

    machine, cart = N64(), Watched(image([], ipl3, (0, 0)))
    machine.boot(cart)
    machine.run(400_000_000, until=until_reads(1), every=1)
    at = machine.instructions - 64  # a little before IPL3 reads the first check word
    machine, cart = N64(), Watched(image([], ipl3, (0, 0)))
    machine.boot(cart)
    machine.run(at)
    state = savestate.save(machine)
    words = set()
    for _ in range(400):  # every word the registers hold around the comparison
        machine.step()
        words |= {r & 0xFFFFFFFF for r in machine.cpu.gpr}

    def attempt(check):
        """How far IPL3 goes from the state with this check: 0, 1 (the first word passed,
        the second read) or 2 (the program reached)."""
        nonlocal machine, cart
        cart = Watched(image([], ipl3, (0, 0)))
        machine = savestate.restore(state, cart)
        cart.rom = image([], ipl3, check)
        machine.run(20_000, until=lambda m: m.cpu.pc & 0xFFFFFFFF == ENTRY)
        if machine.cpu.pc & 0xFFFFFFFF == ENTRY:
            return 2
        return int(any(offset >= 0x14 for offset in cart.reads))

    check = [0, 0]
    for place in (0, 1):
        for word in sorted(words):
            check[place] = word
            if attempt(check) > place:
                break
        else:
            raise SystemExit(f"no register held check word {place}")
    return tuple(check)


def ask(challenges: list[bytes], out: Path, cart: str = CART, country: bytes = b"E") -> list[bytes]:
    """The 16 bytes PIF RAM 0x30-0x3F held after each challenge, then the Count ticks from
    the challenge's write to the last read (4 bytes)."""
    out.mkdir(parents=True, exist_ok=True)
    rom = out / "probe.z64"
    rom.write_bytes(image(challenges, cartridge_ipl3(cart), country=country))
    frames = FRAMES + len(challenges) // 20
    tool = Path(os.environ["EMU_TOOLS"]) / "tools/ares/run.py"
    subprocess.run([sys.executable, "-I", str(tool), "--machine", "n64-ntsc", "--rom", str(rom),
                    "--out", str(out / "ares"), "--frames", str(frames), "--isviewer-out"],
                   check=True, stdout=subprocess.DEVNULL)  # fmt: skip
    text = (out / "ares/isviewer.txt").read_text()
    answers = [bytes.fromhex(text[i : i + 40]) for i in range(0, len(text) - 39, 40)]
    if len(answers) != len(challenges):
        raise SystemExit(f"{len(answers)} answers to {len(challenges)} challenges")
    return answers


def structured() -> list[bytes]:
    """The first batch: the zero challenge (three times, to see it repeat), every single
    nibble changed at every place, the sixteen repeated nibbles, the zero challenge again,
    and 300 random pairs that differ at one place (seed 1)."""
    zero = "0" * 30
    lines = [zero] * 3
    lines += [zero[:i] + f"{v:x}" + zero[i + 1 :] for i in range(30) for v in range(1, 16)]
    lines += [f"{v:x}" * 30 for v in range(16)] + [zero]
    rng = random.Random(1)
    for k in range(300):
        base = "".join(rng.choice("0123456789abcdef") for _ in range(30))
        i = k % 30
        lines += [base, base[:i] + f"{int(base[i], 16) ^ rng.randrange(1, 16):x}" + base[i + 1 :]]
    return [bytes.fromhex(line) for line in lines]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--challenges", type=Path, help="a file of challenges, one a line")
    parser.add_argument("--structured", action="store_true", help="the first batch (structured)")
    parser.add_argument("--random", type=int, metavar="N", help="N random challenges")
    parser.add_argument("--seed", type=int, default=20261223, help="for --random")
    parser.add_argument("--pal", action="store_true", help="a PAL country code (ares: 7105)")
    parser.add_argument("--find-check", action="store_true", help="print CHECK, and stop")
    parser.add_argument("--cart", default=CART, help="the cartridge whose IPL3 is used")
    args = parser.parse_args()
    if args.find_check:
        print("CHECK = (0x%08X, 0x%08X)" % find_check(cartridge_ipl3(args.cart)))
        return 0
    if args.structured:
        challenges = structured()
    elif args.random:
        rng = random.Random(args.seed)
        challenges = [bytes(rng.randrange(256) for _ in range(15)) for _ in range(args.random)]
    elif args.challenges:
        challenges = [bytes.fromhex(line) for line in args.challenges.read_text().split()]
    else:
        parser.error("--challenges, --structured or --random")
    answers = ask(challenges, args.out, args.cart, b"P" if args.pal else b"E")
    (args.out / "answers.txt").write_text("".join(
        f"{c.hex()} {a[:15].hex()} {a[15]:02x} {int.from_bytes(a[16:], 'big')}\n"
        for c, a in zip(challenges, answers)))  # fmt: skip
    cic = json.loads((args.out / "ares/driver-stats.json").read_text())["cartridge"]["cic"]
    from n64_python.cic import answer_6105

    differ = [c.hex() for c, a in zip(challenges, answers) if answer_6105(c) != a[:15]]
    print(f"{len(answers)} answers from ares's {cic}; command byte clear in"
          f" {sum(a[15] == 0 for a in answers)}; the board's answer_6105 differs in"
          f" {len(differ)}{': ' + ' '.join(differ[:5]) if differ else ''}")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
