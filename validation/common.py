# SPDX-License-Identifier: MIT
"""Shared by the validation runners: boot a test ROM on the board, run it to a verdict, and
run many ROMs in parallel on a shared machine (at most 6 jobs, CPU 20 left alone, a
timeout per ROM).

Test ROMs are read in place, never copied: Dillon's from ``DILLON_N64_TESTS`` (default the
sibling vr4300-python's ignored ``reference/test-roms/dillon-n64-tests``), krom's from
``KROM_N64`` (default vr4300-python's ``reference/src/krom-n64``).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIBLING = ROOT.parent / "vr4300-python"
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

CPUS = "0-19,21-31"  # never CPU 20 (the machine's house rule)


def dillon_dir() -> Path:
    return Path(
        os.environ.get("DILLON_N64_TESTS", SIBLING / "reference/test-roms/dillon-n64-tests")
    )


def krom_dir() -> Path:
    return Path(os.environ.get("KROM_N64", SIBLING / "reference/src/krom-n64"))


def boot(path: Path, **options):
    """A machine booted with the ROM at ``path``, at its IPL3's first instruction. (The
    board is imported here, so the parallel runner's parent needs no core installed.)"""
    from n64_python import Cartridge, N64

    machine = N64()
    cart = Cartridge(path.read_bytes())
    machine.boot(cart, **options)
    return machine, cart


def cpu_view(machine, start: int, length: int) -> bytes:
    """RDRAM from ``start`` as the CPU sees it: valid dirty D-cache lines over memory. Since
    vr4300-python's rung 4 a program's kseg0 stores sit in the write-back D-cache until a
    line is replaced or written back, so a judge reading RDRAM alone misses them (as a
    console's DMA would; the program's own reads and its screen see them). The line's
    physical address is its tag and the index's page-offset bits (vr4300-python
    docs/caches.md, "Organisation")."""
    data = bytearray(machine.board.rdram.dump(start, length))
    cpu = machine.cpu
    for index in range(512):
        if cpu.dcache_valid[index] and cpu.dcache_dirty[index]:
            paddr = (cpu.dcache_ptag[index] << 12) | ((index << 4) & 0xFF0)
            offset = paddr - start
            if 0 <= offset <= length - 16:
                data[offset : offset + 16] = cpu.dcache_data[16 * index : 16 * index + 16]
    return bytes(data)


def run_to_entry(machine, cart, limit: int = 40_000_000) -> str:
    """Run the IPL3 until the PC first reaches the header's entry point."""
    entry = cart.header.entry & 0xFFFFFFFF

    def at_entry(m) -> bool:
        return (m.cpu.pc & 0xFFFFFFFF) == entry

    return machine.run(limit, until=at_entry)


def parallel(argv: list[list[str]], jobs: int, timeout: int) -> list[tuple[int, str, float]]:
    """Run each argv under nice and taskset with a timeout: (exit code, output, seconds)."""

    def one(args: list[str]) -> tuple[int, str, float]:
        start = time.time()
        env = dict(os.environ, PYPY_GC_NURSERY="1M")
        command = ["nice", "taskset", "-c", CPUS, "timeout", "-s", "KILL", str(timeout), *args]
        done = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
        return done.returncode, done.stdout + done.stderr, time.time() - start

    with ThreadPoolExecutor(max_workers=min(jobs, 6)) as pool:
        return list(pool.map(one, argv))
