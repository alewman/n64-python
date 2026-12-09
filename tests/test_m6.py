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


VI_CTRL, VI_ORIGIN = 0x04400000, 0x04400004


def test_rdram_read_times():
    """FITTED (decisions.md, M6) to nemu64-test timing ``LoadFromUncachedVIDisabled`` and
    ``LoadMissVIDisabled``: 17 SClocks to the first word, 2 per further word."""
    bus = N64().board.bus
    assert bus.read(0x2000, 4, 1)[1] == 17
    assert bus.block_read(0x2000, 4, 1)[1] == 17 + 2 * 3
    assert bus.block_read(0x2000, 8, 0)[1] == 17 + 2 * 7


def test_the_vis_share_of_rdram_while_it_scans_out():
    """FITTED to ``LoadMissVIEnabled`` (a line fill: 1 SClock more in any bank) and
    ``LoadFromUncachedVIEnabled`` (a single read: 2 more in VI_ORIGIN's 1 MiB bank only);
    nothing with the VI's type blank."""
    bus = N64().board.bus
    bus.write(VI_ORIGIN, 4, 0x00100000, 2)
    assert bus.read(0x00100040, 4, 1)[1] == 17  # VI off
    bus.write(VI_CTRL, 4, 0x3, 2)  # 32-bit colour: scanning out
    assert bus.read(0x00100040, 4, 1)[1] == 17 + 2
    assert bus.read(0x00200040, 4, 1)[1] == 17
    assert bus.block_read(0x00200040, 4, 1)[1] == 23 + 1
    assert bus.block_read(0x00100040, 4, 1)[1] == 23 + 1


def test_rcp_register_read_time():
    """FITTED (bus.py RCP_READ_SCLOCKS; status.md "M6, fifth sitting") to krom's
    CPUTest/CPU/TIMINGNTSC and CP1/TIMINGNTSC: a CPU read of RCP space answers in 10
    SClocks; writes there, the RDRAM registers and the PIF keep 4 (HYPOTHESIS)."""
    bus = N64().board.bus
    assert bus.read(0x04400010, 4, 1)[1] == 10  # VI_V_CURRENT, the measured register
    assert bus.read(0x04300004, 4, 1)[1] == 10  # MI_VERSION: the same rule (HYPOTHESIS)
    assert bus.write(VI_ORIGIN, 4, 0x00100000, 2) == 4
    assert bus.read(0x1FC007FC, 4, 1)[1] == 4


def test_pi_dma_interrupt_raised_on_time_without_a_pi_access():
    """DOC (the PI interrupt marks a DMA's end): the board raises it when the DMA ends,
    not at the next PI access (a program waiting on the interrupt alone, as Super Mario 64
    does, never touches the PI meanwhile)."""
    from n64_python import Cartridge

    m = _machine_on_nops()
    m.insert(Cartridge(b"\x80\x37\x12\x40" + bytes(0xFFC) + bytes(range(256)) * 16))
    bus = m.board.bus
    bus.write(0x04600000, 4, 0x00200000, 2)  # PI_DRAM_ADDR
    bus.write(0x04600004, 4, 0x10001000, 2)  # PI_CART_ADDR
    bus.write(0x0460000C, 4, 0xFFF, 2)  # PI_WR_LEN: 4 KiB
    assert not m.board.mi.interrupt & 0x10
    m.run(20_000)
    assert m.board.mi.interrupt & 0x10
