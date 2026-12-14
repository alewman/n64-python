# SPDX-License-Identifier: MIT
"""M2a unit tests: the SP interface (sp.py) and the RSP stepped in the board's timeline.

Each test names its rule's source. Most are nemu64-test's facts (``src/tests/rsp/
registers.rs``, ``src/tests/rsp/mod.rs``, ``src/tests/sp_memory/dma.rs``; MIT, 9a8b9f7; run
on consoles by their author), re-stated here (no code taken); the rest the n64brew RSP
Interface page (DOC) or krom's DMAAlignment-SP (TEST ROM).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from rsp_python import assemble

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python import N64  # noqa: E402
from n64_python import mi as mi_mod  # noqa: E402
from n64_python.sp import RSP_CYCLE  # noqa: E402

LOAD, STORE = 1, 2
SP_BASE, SP_PC = 0x04040000, 0x04080000
DMEM, IMEM = 0x04000000, 0x04001000
# SP_STATUS write bits (DOC: Interface)
CLR_HALT, SET_HALT, CLR_BROKE, CLR_INTR, SET_INTR = 1, 2, 4, 8, 16
CLR_SSTEP, SET_SSTEP, CLR_INTBREAK, SET_INTBREAK = 32, 64, 128, 256


def clr_sig(n: int) -> int:
    return 1 << (9 + 2 * n)


def set_sig(n: int) -> int:
    return 1 << (10 + 2 * n)


class Rig:
    """A board, CPU-side register access, and a clock the test moves by hand."""

    def __init__(self) -> None:
        self.m = N64()
        self.m.board.rdram.initialised()
        self.sp = self.m.board.sp
        self.bus = self.m.board.bus
        self.mi = self.m.board.mi

    def reg(self, n: int) -> int:
        return self.bus.read(SP_BASE + 4 * n, 4, LOAD)[0]

    def set(self, n: int, value: int) -> None:
        self.bus.write(SP_BASE + 4 * n, 4, value, STORE)

    def status(self, value: int) -> None:
        self.set(4, value)

    def load(self, address: int, lines: list[str]) -> None:
        for line in lines:
            self.sp.imem[address : address + 4] = assemble(line).to_bytes(4, "big")
            address = (address + 4) & 0xFFC

    def dword(self, address: int) -> int:
        return int.from_bytes(self.sp.dmem[address : address + 4], "big")

    def advance(self, half_pclocks: int) -> None:
        """Move board time on, as CPU instructions would, and bring the RSP along."""
        self.m.cpu.time += half_pclocks
        self.sp.sync(self.m.cpu.time)

    def start(self, pc: int, extra: int = 0) -> None:
        self.bus.write(SP_PC, 4, pc, STORE)
        self.status(CLR_HALT | CLR_BROKE | extra)

    def run_until_halted(self, limit: int = 100_000) -> None:
        for _ in range(limit):
            if self.sp.status & 1:
                return
            self.advance(RSP_CYCLE)
        raise AssertionError("the RSP did not halt")


# -- SP_STATUS ---------------------------------------------------------------------------


def test_status_pairs_signals_and_both_bits_leave_the_flag():
    """TEST ROM registers.rs SetClearSignal (each of the eight), SetClearInterruptOnBreak;
    DOC: SIG<n> in status bits 7-14."""
    r = Rig()
    for n in range(8):
        r.status(set_sig(n))
        assert r.reg(4) & (1 << (7 + n))
        r.status(clr_sig(n))
        assert not r.reg(4) & (1 << (7 + n))
        r.status(set_sig(n))
        r.status(set_sig(n) | clr_sig(n))
        assert r.reg(4) & (1 << (7 + n))
        r.status(clr_sig(n))
        r.status(set_sig(n) | clr_sig(n))
        assert not r.reg(4) & (1 << (7 + n))
    r.status(SET_INTBREAK)
    assert r.reg(4) & 64
    r.status(SET_INTBREAK | CLR_INTBREAK)
    assert r.reg(4) & 64
    r.status(CLR_INTBREAK)
    assert not r.reg(4) & 64
    r.status(SET_INTBREAK | CLR_INTBREAK)
    assert not r.reg(4) & 64
    r.status(SET_SSTEP)
    r.status(CLR_SSTEP | SET_SSTEP)
    assert r.reg(4) & 32
    r.status(CLR_SSTEP)
    r.status(CLR_SSTEP | SET_SSTEP)
    assert not r.reg(4) & 32


def test_set_and_clear_interrupt_reach_the_mi():
    """TEST ROM registers.rs SetClearInterrupt: SET_INTR/CLR_INTR, both leave it."""
    r = Rig()
    r.status(SET_INTR)
    assert r.mi.interrupt & mi_mod.SP
    r.status(CLR_INTR)
    assert not r.mi.interrupt & mi_mod.SP
    r.status(SET_INTR)
    r.status(SET_INTR | CLR_INTR)
    assert r.mi.interrupt & mi_mod.SP
    r.status(CLR_INTR)
    r.status(SET_INTR | CLR_INTR)
    assert not r.mi.interrupt & mi_mod.SP


def test_set_and_clear_halt_together_do_not_start_the_rsp():
    """TEST ROM registers.rs SetClearHalt: both HALT bits leave the RSP halted (PC stays 0);
    CLR_HALT alone runs NOP, BREAK to PC 8."""
    r = Rig()
    r.load(0, ["sll $zero, $zero, 0", "break"])
    r.bus.write(SP_PC, 4, 0, STORE)
    r.status(CLR_HALT | SET_HALT | CLR_INTR | CLR_INTBREAK)
    r.advance(100 * RSP_CYCLE)
    assert r.bus.read(SP_PC, 4, LOAD)[0] == 0 and r.reg(4) & 1
    r.status(CLR_HALT)
    r.run_until_halted()
    assert r.bus.read(SP_PC, 4, LOAD)[0] == 8 and r.reg(4) & 3 == 3


def test_break_raises_the_interrupt_only_with_intbreak():
    """DOC Interface, SP_STATUS INTBREAK; TEST ROM op_break (STATUS 3, then 1 after
    CLR_BROKE)."""
    r = Rig()
    r.load(0, ["break"])
    r.start(0)
    r.run_until_halted()
    assert r.reg(4) & 0x7F == 3 and not r.mi.interrupt & mi_mod.SP
    r.status(CLR_BROKE)
    assert r.reg(4) & 0x7F == 1
    r.start(0, SET_INTBREAK)
    r.run_until_halted()
    assert r.reg(4) & 0x7F == 0x43 and r.mi.interrupt & mi_mod.SP


def test_the_rsp_halts_itself_without_broke():
    """TEST ROM registers.rs (lesson): SET_HALT written by the RSP leaves BROKE clear."""
    r = Rig()
    r.load(0, ["ori $a0, $zero, 2", "mtc0 $a0, $c4", "break"])
    r.start(0)
    r.run_until_halted()
    assert r.reg(4) & 3 == 1 and r.bus.read(SP_PC, 4, LOAD)[0] == 8


def test_single_step_runs_one_instruction_per_unhalt():
    """DOC Interface, SSTEP: the RSP halts itself after each instruction."""
    r = Rig()
    r.load(0, ["addiu $a0, $a0, 1", "addiu $a0, $a0, 1", "addiu $a0, $a0, 1", "break"])
    r.bus.write(SP_PC, 4, 0, STORE)
    r.status(SET_SSTEP)
    for expected in (4, 8, 12):
        r.status(CLR_HALT)
        r.advance(10 * RSP_CYCLE)
        assert r.bus.read(SP_PC, 4, LOAD)[0] == expected and r.reg(4) & 1
    assert r.sp.rsp.r[4] == 3


def test_sp_pc_is_masked():
    """TEST ROM rsp/mod.rs PCRegMasking: 0xFFFFFFFF reads back 0xFFC."""
    r = Rig()
    r.bus.write(SP_PC, 4, 0xFFFFFFFF, STORE)
    assert r.bus.read(SP_PC, 4, LOAD)[0] == 0xFFC


# -- the semaphore ----------------------------------------------------------------------


def test_semaphore_any_write_then_zero_then_ones():
    """TEST ROM registers.rs SemaphoreRegisterCPUOnly: after a write of 0, 1 or 0xFFFFFFFF
    (or two writes) the reads give 0, then 1, 1, 1."""
    r = Rig()
    for value in (0, 1, 0xFFFFFFFF):
        r.set(7, value)
        assert [r.reg(7) for _ in range(4)] == [0, 1, 1, 1]
    r.set(7, 6)
    r.set(7, 6)
    assert [r.reg(7) for _ in range(3)] == [0, 1, 1]


def test_semaphore_is_shared_by_the_rsp():
    """TEST ROM registers.rs SemaphoreRegisterRSPOnly and the CPU/RSP lesson."""
    r = Rig()
    r.load(0, ["mtc0 $zero, $c7"] + [f"mfc0 $s{n}, $c7" for n in range(3)]
           + [f"sw $s{n}, {4 * n:#x}($zero)" for n in range(3)] + ["break"])  # fmt: skip
    r.start(0)
    r.run_until_halted()
    assert [r.dword(4 * n) for n in range(3)] == [0, 1, 1]
    assert r.reg(7) == 1  # the RSP's reads left it set
    r.set(7, 0)  # the CPU releases it; the RSP reads 0 first
    r.load(0, ["mfc0 $s0, $c7", "sw $s0, 0x10($zero)", "break"])
    r.start(0)
    r.run_until_halted()
    assert r.dword(0x10) == 0


# -- SP DMA -------------------------------------------------------------------------------


def fill_rdram(r: Rig, address: int, data: bytes) -> None:
    for n in range(0, len(data), 4):
        r.m.board.rdram.write(address + n, 4, int.from_bytes(data[n : n + 4], "big"))


def test_dma_registers_after_a_transfer_and_from_the_rsp():
    """TEST ROM registers.rs SPRegisterReadAccessOnRSP: 16 bytes from RDRAM 0x10 to DMEM
    0x50 (length 15); the CPU and the RSP read SPADDR 0x60, RAMADDR 0x20, both lengths
    0xFF8, STATUS 0x800 (SIG4 set; not halted while it runs), DMA_FULL 0, DMA_BUSY 0."""
    r = Rig()
    r.set(0, 0x50)
    r.set(1, 0x10)
    r.set(2, 15)
    assert (r.reg(0), r.reg(1), r.reg(2), r.reg(3)) == (0x60, 0x20, 0xFF8, 0xFF8)
    r.load(16, ["sll $zero, $zero, 0"] + [f"mfc0 $s{n}, $c{n}" for n in range(7)]
           + [f"sw $s{n}, {4 * n:#x}($zero)" for n in range(7)] + ["break"])  # fmt: skip
    r.status(set_sig(4))
    r.start(16)
    r.run_until_halted()
    assert [r.dword(4 * n) for n in range(7)] == [0x60, 0x20, 0xFF8, 0xFF8, 0x800, 0, 0]


def test_dma_addresses_wait_for_a_length_write():
    """DOC Interface, double buffering; TEST ROM krom DMAAlignment-SP-TO: after a transfer
    of 64 bytes, writing RAMADDR and SPADDR changes neither read; a second length write
    reuses the latched addresses."""
    r = Rig()
    r.set(1, 0x8100)
    r.set(0, 0)
    r.set(2, 63)
    assert (r.reg(0), r.reg(1), r.reg(2)) == (0x40, 0x8140, 0xFF8)
    r.set(1, 0x9000)
    r.set(0, 0x20)
    assert (r.reg(0), r.reg(1)) == (0x40, 0x8140)
    r.set(2, 15)
    assert (r.reg(0), r.reg(1)) == (0x30, 0x9010)
    r.set(2, 15)  # the same latched addresses again
    assert (r.reg(0), r.reg(1)) == (0x30, 0x9010)


def test_dma_lengths_round_up_and_addresses_drop_their_low_bits():
    """DOC; TEST ROM sp_memory dma.rs (lengths 7 and 11, unaligned offsets): length + 1
    rounded up to 8; the low 3 bits of both addresses ignored."""
    r = Rig()
    fill_rdram(r, 0x1000, bytes(range(32)))
    r.set(0, 0x0C)  # becomes 0x08
    r.set(1, 0x1004)  # becomes 0x1000
    r.set(2, 11)  # 16 bytes
    assert bytes(r.sp.dmem[0x08:0x18]) == bytes(range(16))
    assert bytes(r.sp.dmem[0x18:0x20]) == bytes(8)
    r.set(0, 0x100)
    r.set(1, 0x1000)
    r.set(2, 0)  # 8 bytes
    assert bytes(r.sp.dmem[0x100:0x110]) == bytes(range(8)) + bytes(8)


def test_dma_wraps_inside_its_bank():
    """TEST ROM sp_memory dma.rs (overflow into DMEM/IMEM stays in that bank; SPADDR 0x1010
    after 32 bytes to IMEM 0xFF0) and its read overflow from DMEM."""
    r = Rig()
    fill_rdram(r, 0x2000, bytes(range(1, 33)))
    r.set(0, 0x1FF0)
    r.set(1, 0x2000)
    r.set(2, 31)
    assert bytes(r.sp.imem[0xFF0:0x1000]) == bytes(range(1, 17))
    assert bytes(r.sp.imem[0:16]) == bytes(range(17, 33))
    assert not any(r.sp.dmem)
    assert r.reg(0) == 0x1010
    r.sp.dmem[0xFF8:0x1000] = bytes(range(0x40, 0x48))
    r.sp.dmem[0:8] = bytes(range(0x50, 0x58))
    r.set(0, 0xFF8)
    r.set(1, 0x3000)
    r.set(3, 15)
    assert r.m.board.rdram.dump(0x3000, 16) == bytes(range(0x40, 0x48)) + bytes(range(0x50, 0x58))


def test_dma_rows_count_and_skip_between_rows_only():
    """DOC (COUNT, SKIP on the RDRAM side only); TEST ROM krom DMAAlignment-SP-FROM: three
    rows of 8 with SKIP 16 from RDRAM 0x20400 leave SPADDR 0x18, RAMADDR 0x20438, lengths
    0x01000FF8; SKIP 2 and 4 store as 0 (the low 3 bits)."""
    r = Rig()
    r.sp.dmem[0:24] = bytes(range(24))
    r.set(0, 0)
    r.set(1, 0x20400)
    r.set(3, 0x1002000)
    assert (r.reg(0), r.reg(1), r.reg(2), r.reg(3)) == (0x18, 0x20438, 0x01000FF8, 0x01000FF8)
    dump = r.m.board.rdram.dump(0x20400, 0x38)
    assert dump == bytes(range(8)) + bytes(16) + bytes(range(8, 16)) + bytes(16) + bytes(
        range(16, 24))  # fmt: skip
    r.set(0, 0)
    r.set(1, 0x21000)
    r.set(3, 0x402000)  # SKIP 4 -> 0
    assert r.m.board.rdram.dump(0x21000, 24) == bytes(range(24))


def test_dma_rows_of_4_kib_wrap_back_to_the_start_of_the_bank():
    """TEST ROM sp_memory dma.rs ...WithOverflowByCount: four rows of 0x1000 bytes from
    DMEM 0 each start again at DMEM 0, and never read IMEM."""
    r = Rig()
    r.sp.dmem[0:16] = bytes.fromhex("0123456789abcdeffedcba9876543210")
    r.sp.imem[0:16] = bytes.fromhex("112233445566778899aabbccddeeff00")
    r.set(0, 0)
    r.set(1, 0x40000)
    r.set(3, (3 << 12) | 0xFFF)
    for k in range(4):
        assert r.m.board.rdram.dump(0x40000 + k * 0x1000, 16) == bytes(r.sp.dmem[0:16])


def test_dma_from_beyond_rdram_reads_zeros():
    """DOC (nemu64-test's README: its IPL3 clears IMEM this way); TEST ROM dma.rs
    SPDMAFromNowhereStaysInIMEM (usually 0; what else is unknown: OBSERVED by its author)."""
    r = Rig()
    r.sp.imem[0:16] = b"\xff" * 16
    r.set(0, 0x1000)
    r.set(1, 0x7FFFF8)  # above the 4 MiB installed
    r.set(2, 15)
    assert bytes(r.sp.imem[0:16]) == bytes(16)


# -- the RSP in the board's timeline --------------------------------------------------------


def test_the_rsp_runs_by_its_pipelines_cycles():
    """sp.py: the RSP issues at the cycles rsp-python's pipeline gives (DOC), 3 half-PClocks
    an RCP cycle, started at the time of the CLR_HALT write: straight-line code one
    instruction a cycle; a loop of three with a taken jump four cycles (the branch's
    bubble)."""
    r = Rig()
    r.load(0, [f"addiu $a{n % 4}, $a{n % 4}, 1" for n in range(40)])
    r.start(0)
    r.advance(30 * RSP_CYCLE + 2)
    assert r.sp.rsp.instructions == 30
    r = Rig()
    r.load(0, ["addiu $a0, $a0, 1", "j 0x0", "sll $zero, $zero, 0"])
    r.start(0)
    r.advance(30 * RSP_CYCLE + 2)
    assert r.sp.rsp.instructions == 23  # 7 loops of 4 cycles, then 2
    r.status(SET_HALT)
    r.advance(30 * RSP_CYCLE)
    assert r.sp.rsp.instructions == 23


def test_cpu_and_rsp_run_in_parallel():
    """TEST ROM rsp/mod.rs ParallelRunning: the RSP sets SIG0 and waits for SIG1; the CPU,
    seeing SIG0, sets SIG1; the RSP stores its remaining count (non-zero) and breaks."""
    r = Rig()
    r.load(0, [
        "lui $a0, 0", "ori $a0, $a0, 0x400", "mtc0 $a0, $c4",  # SET_SIG0
        "ori $s1, $zero, 10000",
        "mfc0 $s0, $c4", "andi $s0, $s0, 0x100", "bne $s0, $zero, +4",  # SIG1?
        "sll $zero, $zero, 0", "addiu $s1, $s1, -1", "bgtz $s1, -6", "sll $zero, $zero, 0",
        "sw $s1, 0x0($zero)", "break",
    ])  # fmt: skip
    r.status(clr_sig(0) | clr_sig(1))
    r.start(0)
    for _ in range(10000):
        r.advance(26)  # one uncached CPU instruction's worth (bus.py placeholders)
        if r.reg(4) & 0x80:
            break
    r.status(set_sig(1))
    r.run_until_halted()
    assert r.reg(4) & 0x80 and r.dword(0) != 0


def test_cpu_access_to_sp_space_brings_the_rsp_to_its_time():
    """sp.py, the order of record: a CPU read of DMEM sees every RSP store completed by
    the CPU's time, without the machine's per-instruction sync."""
    r = Rig()
    r.load(0, ["ori $a0, $zero, 0x1234", "sw $a0, 0x0($zero)", "break"])
    r.start(0)
    r.m.cpu.time += 3 * RSP_CYCLE  # time passes; nobody syncs
    assert r.bus.read(DMEM, 4, LOAD)[0] == 0x1234
    assert r.reg(4) & 3 == 3


@pytest.mark.parametrize("number", [0, 4, 9, 16 + 4])
def test_cop0_numbers(number):
    """DOC Interface: c0-c7 the SP registers, c8-c15 the DPC registers; c16-c31 alias
    c0-c15 (HYPOTHESIS P7)."""
    r = Rig()
    r.m.board.bus.dpc.write(4, 0xABC8)  # DPC_END = c9 (its low 3 bits read 0 since M4a)
    r.set(0, 0x123)  # latched, reads the current 0 until a transfer
    r.load(0, [f"mfc0 $a0, $c{number}", "sw $a0, 0x40($zero)", "break"])
    r.start(0)
    r.run_until_halted()
    expected = {0: 0, 4: 0, 9: 0xABC8, 20: 0}[number]
    assert r.dword(0x40) == expected
