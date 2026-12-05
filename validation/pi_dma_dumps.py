#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""rasky's n64_pi_dma_test hardware dumps (MEASURED by their author on a console; tier 1
data taken by another person) reproduced by the board's PI (n64_python.pi).

The dumps are read as data from emu-tools-gpl, never kept here (the repository states no
licence: LICENCE-ISSUES row 43):

    python3 -I "$EMU_TOOLS_GPL/tools/n64-pi-dma-test/fetch.py"
    python3 validation/pi_dma_dumps.py              # data, registers, follow-ups: exact
    python3 validation/pi_dma_dumps.py --timing     # and the tick ranges, as the ROM checks

What the test ROM does, per its README and the dump layout (each file: 383 records of
1040 bytes, big-endian): for every RDRAM offset 0x780-0x7FE (step 2) from 0x80300000 and
every length 1-383, fill 512 bytes of RDRAM with 0xAA, set PI domain 1 to LAT 0x40, PWD
0x12, PGS 7, RLS 3, DMA ``length`` bytes from the cartridge copy of ``counter.dat`` (512
bytes 0, 1, 2, ...) to RDRAM (four times when timing, the same registers each time),
record the 512 bytes, the tick range (CP0 Count, half the CPU clock), PI_DRAM_ADDR and
PI_CART_ADDR relative to the two buffers, PI_WR_LEN; then start a follow-up DMA of 8 bytes
by writing PI_WR_LEN alone and record the 512 bytes again. Each record is compared whole:
the first snapshot, the three registers and the follow-up snapshot must be identical.

Timing (``--timing``): the ROM accepts an average within [min x 0.9, max x 1.1] of the
recorded range. The board's duration (pi.py, FITTED constants) is compared the same way,
plus the CPU-side cost of the measurement, which the board cannot know without running the
ROM: ``MEASURE_TICKS`` (FITTED with the PI constants).
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python.mi import MI  # noqa: E402
from n64_python.pi import PI  # noqa: E402
from n64_python.rdram import Rdram  # noqa: E402

RECORD = 1040
RAM_BASE = 0x300780
CART_BASE = 0x10100000  # where the test's DFS file sits does not matter beyond its parity
MEASURE_TICKS = 0  # FITTED: the CPU's own cost inside the ROM's tick window (see --timing)


def dumps_dir() -> Path:
    tools = os.environ.get("EMU_TOOLS_GPL")
    if not tools:
        raise SystemExit("set EMU_TOOLS_GPL (the emu-tools-gpl checkout) and fetch the dumps")
    return Path(tools) / "tools/n64-pi-dma-test/upstream/n64_pi_dma_test"


class Counter:
    """The cartridge holding ``counter.dat`` at CART_BASE, as the ROM's file system does."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def read16(self, address: int) -> int | None:
        offset = (address & ~1) - CART_BASE
        if 0 <= offset < len(self.data) - 1:
            return (self.data[offset] << 8) | self.data[offset + 1]
        return None

    def write16(self, address: int, value: int) -> bool:
        return False


def machine(counter: bytes) -> PI:
    rdram = Rdram().initialised()
    pi = PI(rdram, MI())
    pi.devices.append(Counter(counter))
    for offset, value in ((0x14, 0x40), (0x18, 0x12), (0x1C, 7), (0x20, 3)):
        pi.write(offset, value, 0)
    return pi


def run_case(pi: PI, ram_offs: int, length: int) -> tuple[bytes, int, int, int, bytes, int]:
    now = 0
    rdram = pi.rdram
    rdram.load(RAM_BASE, b"\xaa" * 512)
    pi.write(0x00, RAM_BASE + ram_offs, now)
    pi.write(0x04, CART_BASE, now)
    pi.write(0x0C, length - 1, now)
    ticks = (pi.dma_until - now) // 4  # Count ticks are 4 half-PClocks
    now = pi.dma_until
    pi.update(now)
    pi.write(0x10, 2, now)  # clear the interrupt
    first = rdram.dump(RAM_BASE, 512)
    post = (pi.read(0x00, now) - RAM_BASE, pi.read(0x04, now) - CART_BASE, pi.read(0x0C, now))
    pi.write(0x0C, 8 - 1, now)  # the follow-up: PI_WR_LEN alone
    now = pi.dma_until
    pi.update(now)
    pi.write(0x10, 2, now)
    return (
        first,
        post[0] & 0xFFFFFFFF,
        post[1] & 0xFFFFFFFF,
        post[2],
        rdram.dump(RAM_BASE, 512),
        ticks,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--timing", action="store_true")
    parser.add_argument("--show", type=int, default=5, help="print at most this many failures")
    args = parser.parse_args()
    base = dumps_dir()
    counter = (base / "filesystem/counter.dat").read_bytes()
    pi = machine(counter)
    cases = data_ok = timing_ok = shown = 0
    worst = []
    for ram_offs in range(0, 0x80, 2):
        log = (base / f"data/pidma_ram{ram_offs + 0x780:x}_rom0.log").read_bytes()
        for length in range(1, 384):
            record = log[(length - 1) * RECORD : length * RECORD]
            want_first = record[:512]
            lo, hi, dst, src, wlen = struct.unpack(">HHIII", record[512:528])
            want_second = record[528:]
            first, got_dst, got_src, got_len, second, ticks = run_case(pi, ram_offs, length)
            cases += 1
            ok = (first, got_dst, got_src, got_len, second) == (
                want_first, dst, src, wlen, want_second)  # fmt: skip
            data_ok += ok
            if not ok and shown < args.show:
                shown += 1
                where = next((i for i in range(512) if first[i] != want_first[i]), None)
                print(f"ram {ram_offs + 0x780:#x} length {length}: first byte off {where}, "
                      f"dst {got_dst:#x}/{dst:#x} src {got_src:#x}/{src:#x} "
                      f"len {got_len:#x}/{wlen:#x} follow-up {'ok' if second == want_second else 'DIFF'}")  # fmt: skip
            measured = ticks + MEASURE_TICKS
            in_range = lo * 0.9 <= measured <= hi * 1.1
            timing_ok += in_range
            worst.append((measured / ((lo + hi) / 2), ram_offs, length, measured, lo, hi))
    print(f"data, registers and follow-up: {data_ok} / {cases} records identical")
    if args.timing:
        worst.sort()
        print(f"timing within the ROM's tolerance: {timing_ok} / {cases}")
        for ratio, ram_offs, length, measured, lo, hi in worst[:3] + worst[-3:]:
            print(
                f"  ram {ram_offs + 0x780:#x} length {length}: {measured} ticks, "
                f"recorded {lo}-{hi} (x{ratio:.3f})"
            )
    return 0 if data_ok == cases else 1


if __name__ == "__main__":
    sys.exit(main())
