# SPDX-License-Identifier: MIT
"""M6 unit tests: time across domains, the parts a unit test can pin.

nemu64-test's Timing-level groups (``timing``, ``rsp_timing``) are in its ``timing`` feature
build (validation/run_nemu64.py ``--build timing``); that build cannot reach them on this
board yet: its ``cop0`` Timing rows run first and one of them waits for a timer interrupt the
CPU's uncached instruction fetches have already overrun (docs/status.md, "M6 started"), and
the ROM cannot skip tests. The rows below restate what its ``rsp_timing`` group asserts that
does not depend on the CPU's pipeline timing (TEST ROM: thelemmy/nemu64-test 9a8b9f7, MIT,
``src/tests/rsp_timing/mod.rs``).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from n64_python import N64  # noqa: E402

CLOCK = 0x10  # DPC_CLOCK
COUNT = 9


def _machine_on_nops() -> N64:
    m = N64()
    m.board.rdram.initialised()
    m.board.rdram.load(0x1000, bytes(4 * 4096))  # NOPs
    m.cpu.pc = 0xFFFFFFFFA0001000
    return m


def test_dpc_clock_runs_four_thirds_of_count():
    """TEST ROM ("RSP Timing: Clock CPU vs RDP"): over 100,000 CP0 Count ticks DPC_CLOCK
    advances 133,333 within 20 (Count at half the VR4300's PClock, 46.875 MHz; the RDP's
    clock at the RCP's 62.5 MHz: DOC, Clock Timing)."""
    m = _machine_on_nops()
    dpc, cp0 = m.board.rdp, m.cpu.cp0
    count0, clock0 = cp0[COUNT], dpc.read(CLOCK, m.cpu.time)
    while (cp0[COUNT] - count0) & 0xFFFFFFFF < 100_000:
        m.run(1000)
        m.cpu.pc = 0xFFFFFFFFA0001000
    ticks = (cp0[COUNT] - count0) & 0xFFFFFFFF
    clock = (dpc.read(CLOCK, m.cpu.time) - clock0) & 0xFFFFFF
    assert abs(clock - ticks * 4 // 3) <= 20


def test_dpc_clock_is_24_bits_and_read_only():
    """TEST ROM ("RSP Timing: Clock is just 24 bit", "Clock must be readonly"): the clock
    wraps at 2^24; writes leave it running."""
    m = _machine_on_nops()
    dpc = m.board.rdp
    t = 3 * ((1 << 24) + 5)
    assert dpc.read(CLOCK, t) == 5
    dpc.write(CLOCK, 0x12345, t)
    assert dpc.read(CLOCK, t + 3) == 6
