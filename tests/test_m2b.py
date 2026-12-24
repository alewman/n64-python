# SPDX-License-Identifier: MIT
"""M2b unit tests: the RSP's DMEM accesses of every width through the board (rsp-python
rung 2's vector loads and stores among them) and the CPU/RSP collision rule in SP memory.

The collision rule is sp.py's (module notes, "CPU/RSP collisions"): DOC for what happens
(n64brew "Reality Signal Processor/Interface" rev 5376, "DMEM and IMEM": the VR4300 wins,
the RSP's write is lost, its read returns the CPU's data), HYPOTHESIS for when (the RSP
instruction whose RCP cycle holds the CPU's access) and for the byte lane. These tests pin
the board's chosen reading; they are not hardware evidence.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from n64_python.sp import RSP_CYCLE, BoardRSP  # noqa: E402
from test_m2a import DMEM, IMEM, LOAD, STORE, Rig  # noqa: E402


def li(reg: str, value: int) -> list[str]:
    return [f"lui ${reg}, {value >> 16:#x}", f"ori ${reg}, ${reg}, {value & 0xFFFF:#x}"]


def cpu_word(r: Rig, address: int) -> int:
    return r.bus.read(address, 4, LOAD)[0]


# -- DMEM through the board -----------------------------------------------------------------


def test_the_board_takes_the_rsps_memory_accesses():
    """sp.py: the RSP core is the board's ``BoardRSP``, whose fetch and DMEM methods carry
    the collision rule (rsp-python core.py: ``_fetch`` and ``_dmem_*`` are the board's)."""
    r = Rig()
    assert isinstance(r.sp.rsp, BoardRSP)


def test_rsp_dmem_accesses_of_every_width_seen_by_the_cpu():
    """Scalar SB/SH/SW (aligned and across DMEM's end) and the vector SQV/SSV/SBV/SLV/SDV,
    LQV/LRV/LSV round trips: what the RSP leaves is what the CPU reads, word by word, after
    the RSP halts (no collision: the CPU waits on SP_STATUS)."""
    r = Rig()
    for i in range(16):
        r.sp.dmem[0x300 + i] = 0xA0 + i
    r.load(0, [
        *li("a0", 0x11223344),
        "sb $a0, 0x100($zero)", "sh $a0, 0x104($zero)", "sw $a0, 0x108($zero)",
        "sw $a0, 0xffe($zero)",  # bytes 0xFFE, 0xFFF, 0x000, 0x001
        "ori $s0, $zero, 0x200", "ori $s1, $zero, 0x300",
        "lqv $v01, 0x0($s1)",
        "sqv $v01, 0x0($s0)", "ssv $v01[2], 0x10($s0)", "sbv $v01[15], 0x14($s0)",
        "slv $v01[14], 0x18($s0)", "sdv $v01[4], 0x20($s0)",
        "ori $s2, $zero, 0x308",
        "lsv $v02[0], 0x2($s1)", "lrv $v02, 0x0($s1)", "lrv $v02, 0x0($s2)",
        "sqv $v02, 0x30($s0)",
        "break",
    ])  # fmt: skip
    r.start(0)
    r.run_until_halted()
    words = {a: cpu_word(r, DMEM + a) for a in range(0, 0x1000, 4)}
    assert words[0x100] == 0x44000000
    assert words[0x104] == 0x33440000
    assert words[0x108] == 0x11223344
    assert words[0xFFC] & 0xFFFF == 0x1122 and words[0x000] >> 16 == 0x3344
    assert [words[0x200 + 4 * k] for k in range(4)] == [0xA0A1A2A3, 0xA4A5A6A7,
                                                         0xA8A9AAAB, 0xACADAEAF]  # fmt: skip
    assert words[0x210] >> 16 == 0xA2A3
    assert words[0x214] >> 24 == 0xAF
    assert words[0x218] == 0xAEAFA0A1  # the store wraps inside the register
    assert (words[0x220], words[0x224]) == (0xA4A5A6A7, 0xA8A9AAAB)
    # v2: LSV puts 0xA2A3 in lane 0; LRV at 0x300 loads nothing (an aligned address);
    # LRV at 0x308 loads 0x300-0x307 to bytes 8-15
    assert [words[0x230 + 4 * k] for k in range(4)] == [0xA2A30000, 0x00000000,
                                                         0xA0A1A2A3, 0xA4A5A6A7]  # fmt: skip


# -- the collision rule ---------------------------------------------------------------------

LOADS = [
    "lw $a0, 0x100($zero)", "lw $a1, 0x100($zero)", "lw $a2, 0x100($zero)",
    "lw $a3, 0x100($zero)",
    "sw $a0, 0x0($zero)", "sw $a1, 0x4($zero)", "sw $a2, 0x8($zero)", "sw $a3, 0xc($zero)",
    "break",
]  # fmt: skip


def test_an_rsp_read_in_the_cpus_cycle_returns_the_cpus_data():
    """DOC: "the RSP read returns the same data read by the VR4300 (even if the address was
    different)". The CPU writes DMEM 0x200 after the RSP's first LW; the second LW (the
    instruction in that RCP cycle) gets the CPU's word; the others read memory."""
    r = Rig()
    r.sp.dmem[0x100:0x104] = (0x11111111).to_bytes(4, "big")
    r.load(0, LOADS)
    r.start(0)
    r.advance(RSP_CYCLE)
    assert r.sp.rsp.instructions == 1
    r.bus.write(DMEM + 0x200, 4, 0xCAFEBABE, STORE)
    r.run_until_halted()
    assert [r.dword(4 * k) for k in range(4)] == [0x11111111, 0xCAFEBABE, 0x11111111,
                                                  0x11111111]  # fmt: skip
    assert r.dword(0x200) == 0xCAFEBABE  # the CPU's write lands: it wins


def test_a_cpu_read_collides_too():
    """DOC: the CPU's read is "the same data read by the VR4300": a CPU read of 0x300
    during the RSP's second LW hands the RSP that word."""
    r = Rig()
    r.sp.dmem[0x100:0x104] = (0x11111111).to_bytes(4, "big")
    r.sp.dmem[0x300:0x304] = (0x5A5A0F0F).to_bytes(4, "big")
    r.load(0, LOADS)
    r.start(0)
    r.advance(RSP_CYCLE)
    assert cpu_word(r, DMEM + 0x300) == 0x5A5A0F0F
    r.run_until_halted()
    assert r.dword(4) == 0x5A5A0F0F and r.dword(0) == r.dword(8) == 0x11111111


def test_an_rsp_write_in_the_cpus_cycle_is_lost():
    """DOC: "the RSP write is lost". The CPU reads DMEM while the RSP's second SW runs."""
    r = Rig()
    r.load(0, [*li("a0", 0x22222222), "sw $a0, 0x0($zero)", "sw $a0, 0x4($zero)",
               "sw $a0, 0x8($zero)", "break"])  # fmt: skip
    r.start(0)
    r.advance(3 * RSP_CYCLE)  # LUI, ORI, the first SW
    cpu_word(r, DMEM + 0x400)
    r.run_until_halted()
    assert [r.dword(4 * k) for k in range(3)] == [0x22222222, 0, 0x22222222]


def test_a_vector_load_in_the_cpus_cycle_reads_the_cpus_word_in_each_lane():
    """HYPOTHESIS (sp.py): each byte of a colliding vector load returns the CPU word's byte
    in the same lane (address & 3); the next instruction reads memory again."""
    r = Rig()
    for i in range(16):
        r.sp.dmem[0x100 + i] = i
    r.load(0, ["sll $zero, $zero, 0", "lqv $v01, 0x100($zero)", "lqv $v02, 0x100($zero)",
               "sqv $v01, 0x0($zero)", "sqv $v02, 0x10($zero)", "break"])  # fmt: skip
    r.start(0)
    r.advance(RSP_CYCLE)
    r.bus.write(DMEM + 0x800, 4, 0xC0C1C2C3, STORE)
    r.run_until_halted()
    assert bytes(r.sp.dmem[0:16]) == bytes([0xC0, 0xC1, 0xC2, 0xC3] * 4)
    assert bytes(r.sp.dmem[0x10:0x20]) == bytes(range(16))


def test_a_cpu_access_to_imem_hands_the_rsp_its_word_as_the_next_instruction():
    """DOC (the same rule, the other bank): the RSP's fetch in the CPU's cycle returns the
    CPU's data: the CPU reads IMEM 0x800 (an ORI) while the RSP fetches its second word."""
    r = Rig()
    r.load(0, ["ori $a0, $zero, 1", "ori $a1, $zero, 2", "ori $a2, $zero, 3",
               "sw $a0, 0x0($zero)", "sw $a1, 0x4($zero)", "sw $a2, 0x8($zero)", "break"])
    r.load(0x800, ["ori $a1, $zero, 0x77"])  # fmt: skip
    r.start(0)
    r.advance(RSP_CYCLE)
    cpu_word(r, IMEM + 0x800)
    r.run_until_halted()
    assert [r.dword(4 * k) for k in range(3)] == [1, 0x77, 3]


@pytest.mark.parametrize("dma", [False, True])
def test_a_word_rewritten_during_its_stall_issues_after_the_write(dma):
    """rsp-python P34 on the board: the ADDU waits two cycles for the LW; the CPU replaces it
    in that wait with a word that needs none. It issues in the RSP cycle that follows the
    write, never at or before it (HYPOTHESIS: a console may have latched the old word)."""
    for wait in range(2 * RSP_CYCLE, 4 * RSP_CYCLE):
        r = Rig()
        r.load(0, ["lw $at, 0x0($zero)", "addu $v0, $at, $at", "ori $v1, $zero, 3", "break"])
        r.load(0x800, ["ori $a1, $zero, 5", "ori $v1, $zero, 3"])
        new = bytes(r.sp.imem[0x800:0x808])
        r.start(0)
        sp, issued = r.sp, []
        zero, step = sp.time, sp.rsp.step
        sp.rsp.step = lambda sp=sp, step=step: (issued.append((sp.time, sp.rsp.pc)), step())
        clock = [zero + wait]
        sp.now = lambda clock=clock: clock[0]
        if dma:
            sp.rdram.load(0x1000, r.sp.imem[0:4] + new[:4])
            sp.write(0x04040000, 0x1000)
            sp.write(0x04040004, 0x1000)
            sp.write(0x04040008, 7)
        else:
            sp.write_word(0x04001004, int.from_bytes(new[:4], "big"))
        clock[0] += 100
        sp.sync(clock[0])
        at = {pc: time - zero for time, pc in issued}
        old = 4 * RSP_CYCLE  # the LW in cycle 1, the ADDU after two cycles' wait
        assert at[4] > wait or at[4] == old
        assert at[4] - wait <= RSP_CYCLE and at[8] == at[4] + RSP_CYCLE and sp.rsp.r[5] == 5


def test_no_collision_across_banks_or_while_halted():
    """A CPU access to IMEM does not touch an RSP load from DMEM; a CPU access while the
    RSP is halted collides with nothing (the rule needs both at the same time)."""
    r = Rig()
    r.sp.dmem[0x100:0x104] = (0x11111111).to_bytes(4, "big")
    r.load(0, LOADS)
    r.load(0x800, [LOADS[1]])  # the fetch collides and gets this word: the same LW
    r.start(0)
    r.advance(RSP_CYCLE)
    cpu_word(r, IMEM + 0x800)  # an IMEM access: the LW's DMEM read is not touched
    r.run_until_halted()
    assert [r.dword(4 * k) for k in range(4)] == [0x11111111] * 4
    r2 = Rig()
    r2.sp.dmem[0x100:0x104] = (0x11111111).to_bytes(4, "big")
    r2.load(0, LOADS)
    r2.bus.write(DMEM + 0x200, 4, 0xCAFEBABE, STORE)  # halted
    r2.start(0)
    r2.run_until_halted()
    assert [r2.dword(4 * k) for k in range(4)] == [0x11111111] * 4


def test_a_dmem_access_does_not_touch_the_fetch():
    """The CPU's DMEM access collides with the RSP's DMEM use only: an instruction that
    does not touch DMEM runs as fetched."""
    r = Rig()
    r.load(0, ["ori $a0, $zero, 1", "ori $a1, $zero, 2", "sw $a0, 0x0($zero)",
               "sw $a1, 0x4($zero)", "break"])  # fmt: skip
    r.start(0)
    r.advance(RSP_CYCLE)
    r.bus.write(DMEM + 0x200, 4, 0xCAFEBABE, STORE)
    r.run_until_halted()
    assert (r.dword(0), r.dword(4)) == (1, 2)
