# SPDX-License-Identifier: MIT
"""M1 unit tests: the bus responder's rules, RDRAM's 9th bit and registers, the MI, the PI's
direct I/O, the functional boot's effects and the frame-buffer reader. Each rule's source is
in its module; these check the board does what the module says.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python import Cartridge, Freeze, N64  # noqa: E402
from n64_python import mi as mi_mod  # noqa: E402
from n64_python.framebuffer import frame  # noqa: E402
from n64_python.rdram import MODE, Rdram  # noqa: E402

LOAD, STORE = 1, 2


def machine(memory_ready: bool = True) -> N64:
    m = N64()
    if memory_ready:
        m.board.rdram.initialised()
    return m


# -- RDRAM and its 9th bit -----------------------------------------------------------------


def test_rdram_reads_back_and_ignores_writes_beyond_the_chips():
    bus = machine().board.bus
    bus.write(0x123456, 4, 0xDEADBEEF, STORE)
    assert bus.read(0x123456 & ~3, 4, LOAD)[0] == bus.read(0x123454, 4, LOAD)[0]
    bus.write(0x00123458, 4, 0x01234567, STORE)
    assert bus.read(0x00123458, 4, LOAD)[0] == 0x01234567
    bus.write(0x00500000, 4, 0x11111111, STORE)  # beyond 4 MiB: no chip, no mirror (DOC)
    assert bus.read(0x00500000, 4, LOAD)[0] == 0
    assert bus.read(0x00100000, 4, LOAD)[0] == 0  # nothing mirrored down either


def test_ninth_bit_follows_the_halfword_rule_and_reads_back_in_ebus_mode():
    m = machine()
    bus, mi = m.board.bus, m.board.mi
    bus.write(0x1000, 4, 0x00010000, STORE)  # halfwords 0x0001 and 0x0000 (U18 rule)
    assert [m.board.rdram.read_hidden(0x1000 + n) for n in range(4)] == [1, 1, 0, 0]
    mi.write(0, 1 << 10)  # set EBus mode
    assert bus.read(0x1000, 4, LOAD)[0] == 0b1100
    bus.write(0x1004, 4, 0b0101, STORE)  # an EBus write sets the four bits
    assert [m.board.rdram.read_hidden(0x1004 + n) for n in range(4)] == [0, 1, 0, 1]
    assert bus.read(0x1004, 4, LOAD)[0] == 0b0101
    mi.write(0, 1 << 9)  # clear EBus mode
    assert bus.read(0x1004, 4, LOAD)[0] == 0b0101  # the data were written as well


def test_rdram_chips_enumerate_like_an_ipl3():
    """The protocol an IPL3 uses (DOC: RDRAM; libdragon rdram.c): all chips answer a
    broadcast; a non-broadcast write reaches the first chip whose predecessors are on."""
    m = machine(memory_ready=False)
    bus = m.board.bus
    rdram = m.board.rdram
    bus.write(0, 4, 0x12345678, STORE)
    assert bus.read(0, 4, LOAD)[0] == 0  # power-on: no chip enabled, nothing answers
    initial = 0x3F << 26  # IdField 63 MiB
    bus.write(0x03F80004, 4, initial, STORE)  # broadcast DeviceId
    for chip_id in (0, 2):
        # DeviceId at the initial ID: only the first chip still at it takes chip_id
        bus.write(0x03F00004 + (0x3E << 10), 4, (chip_id & 0x3F) << 26, STORE)
        bus.write(0x03F0000C + (chip_id << 10), 4, (1 << 31) | (1 << 30) | (1 << 25), STORE)
    assert [c.base_mib for c in rdram.chips] == [0, 2] and all(c.enabled for c in rdram.chips)
    bus.write(0x00300000, 4, 0x5A5A5A5A, STORE)
    assert bus.read(0x00300000, 4, LOAD)[0] == 0x5A5A5A5A
    # an odd register reads only in MI upper mode (DOC)
    assert bus.read(0x03F0000C, 4, LOAD)[0] == 0
    m.board.mi.write(0, 1 << 13)
    assert bus.read(0x03F0000C, 4, LOAD)[0] & (1 << 25)


def test_manual_current_below_threshold_garbles_reads():
    rdram = Rdram().initialised()
    rdram.write(0, 4, 0xFFFFFFFF)
    chip = rdram.chips[0]
    chip.regs[MODE] = (1 << 30) | (1 << 25) | (0x3F << 0) * 0 | 0xC0C0C0  # manual, CC 0x3F
    assert rdram.read(0, 4) == 0  # inverted CC 0: no current, every bit lost (HYPOTHESIS)


# -- MI ---------------------------------------------------------------------------------


def test_mi_mask_set_clear_pairs_gate_the_line():
    mi = mi_mod.MI()
    mi.raise_(mi_mod.PI)
    assert not mi.line
    mi.write(0xC, 1 << 9)  # set PI mask
    assert mi.mask == mi_mod.PI and mi.line
    mi.write(0xC, (1 << 9) | (1 << 8))  # set and clear together: no change (DOC)
    assert mi.mask == mi_mod.PI
    mi.write(0xC, 1 << 8)  # clear PI mask
    assert mi.mask == 0 and not mi.line
    mi.write(0xC, 0xAAA)  # set all six
    assert mi.mask == 0x3F
    assert mi.read(0x4) == mi_mod.VERSION_RETAIL and mi.read(0x14) == mi.read(0x4)  # mirrors


def test_mi_mode_repeat_writes_a_pattern_once():
    m = machine()
    bus, mi = m.board.bus, m.board.mi
    mi.write(0, (1 << 8) | 15)  # repeat mode, 16 bytes (the IPL3's 0x10F)
    bus.write(0x2000, 4, 0x12345678, STORE)
    assert m.board.rdram.dump(0x2000, 16) == bytes.fromhex("12345678" * 4)
    assert not mi.repeat  # clears itself after one write (DOC)
    bus.write(0x2010, 4, 0xCAFEF00D, STORE)
    assert m.board.rdram.dump(0x2010, 8) == bytes.fromhex("cafef00d00000000")


# -- the bus responder ------------------------------------------------------------------


@pytest.mark.parametrize(
    "request_", [("read", 0x040C0000), ("read", 0x04900000), ("read", 0x80000000)]
)
def test_freezes(request_):
    bus = machine().board.bus
    with pytest.raises(Freeze):
        bus.read(request_[1], 4, LOAD)


def test_rcp_registers_freeze_on_64_bit_reads_and_ignore_the_size():
    bus = machine().board.bus
    with pytest.raises(Freeze):
        bus.block_read(0x04300000, 2, LOAD)
    with pytest.raises(Freeze):
        bus.block_read(0x10000000, 4, LOAD)  # a cache line outside RDRAM
    bus.write(0x04400004, 4, 0x00123456, STORE)  # VI_ORIGIN
    assert bus.read(0x04400006, 2, LOAD)[0] == 0x3456  # a halfword out of the word
    bus.write(0x04400007, 1, 0x78, STORE)  # a byte write writes the bus word whole (DOC)
    assert bus.read(0x04400004, 4, LOAD)[0] == 0x00000078
    assert bus.write(0x90000000, 4, 1, STORE) >= 0  # ignored above 0x80000000 (DOC)


def test_a_cache_line_fill_from_the_rdram_registers_reads_them_word_by_word():
    # TEST ROM: nemu64-test 9a8b9f7 rdram_regs ``Read00`` reads the RDRAM registers through
    # kseg0 (a D-cache line fill since vr4300-python's rung 4) as through kseg1
    bus = machine().board.bus
    words, _sclocks = bus.block_read(0x03F00004, 4, LOAD)
    assert words == tuple(bus.read(0x03F00000 + 4 * n, 4, LOAD)[0] for n in range(4))


def test_pi_open_bus_and_the_halfword_quirk():
    m = machine()
    m.insert(Cartridge(bytes([0x80, 0x37, 0x12, 0x40]) + bytes(range(4, 256))))
    bus = m.board.bus
    assert bus.read(0x10000004, 4, LOAD)[0] == 0x04050607
    assert bus.read(0x10000002, 2, LOAD)[0] == 0x0405  # DOC: returns the halfword at +4
    assert bus.read(0x6666DCB8, 4, LOAD)[0] == 0xDCB8DCB8  # open bus (DOC)


def test_pi_posted_write_drops_a_second_and_reads_back_the_pending_value():
    m = machine()
    pi = m.board.pi
    pi.direct_write(0x08000000, 0x11223344, 0)
    pi.direct_write(0x08000004, 0x55667788, 0)  # dropped (DOC)
    assert pi.io_pending == (0x08000000, 0x11223344)
    assert pi.direct_read(0x10000000, 0) == 0x11223344  # the value being written (DOC)
    assert pi.read(0x10, 0) & 2  # IO busy


def test_pi_posted_write_leaves_the_bus_at_its_time():
    """DOC: /WR's rising edge writes the latched location, so a write needs no later PI
    access. Both halfwords landing together when the bus cycles end is the model's choice
    (HYPOTHESIS)."""
    from n64_python.saves import Sram

    m = machine()
    sram = Sram()
    m.fit_saves(sram=sram)
    m.board.pi.direct_write(0x08000010, 0xCAFEBABE, 0)
    end = m.board.pi.io_until
    assert m.board.next_event <= end
    m.board.timed(end - 1)
    assert sram.data[0x10:0x14] == bytes(4) and m.board.next_event == end
    m.board.timed(end)
    assert sram.data[0x10:0x14] == bytes.fromhex("cafebabe")


@pytest.mark.parametrize("edge", [0x100000, 0x200000, 0x300000, 0x400000])
def test_rdram_accesses_across_a_chip_edge(edge):
    """Each chip answers its own addresses (DOC: Id matching): an access that crosses the
    edge between two chips is split there, its bytes and their 9th bits where the same
    bytes written one by one, or halfword by halfword, put them; past the last chip reads 0
    and drops writes. 1 and 3 MiB are the middle of a chip."""
    rdram = Rdram().initialised()
    sizes = [len(c.data) for c in rdram.chips]
    for size in range(2, 9):
        for start in range(edge - size + 1, edge):
            rdram.load(edge - 16, bytes(32))
            data = bytes(range(0x81, 0x81 + size))
            rdram.write(start, size, int.from_bytes(data, "big"))
            want = bytearray(32)
            want[start - edge + 16 : start - edge + 16 + size] = data
            if edge == 0x400000:
                want[16:] = bytes(16)
            assert b"".join(rdram.read(edge - 16 + n, 1).to_bytes(1, "big")
                            for n in range(32)) == want  # fmt: skip
            got = int.from_bytes(want[start - edge + 16 : start - edge + 16 + size], "big")
            assert rdram.read(start, size) == got
            assert rdram.dump(start, 12) == bytes(want[start - edge + 16 :][:12]).ljust(12, b"\0")
            # the 9th bits: as the same write a whole MiB lower, inside a chip
            low = start - 0x80000
            rdram.load(edge - 0x80000 - 16, bytes(32))
            rdram.write(low, size, int.from_bytes(data, "big"))
            for n in range(size):
                if start + n < 0x400000:
                    assert rdram.read_hidden(start + n) == rdram.read_hidden(low + n)
    assert [len(c.data) for c in rdram.chips] == sizes
    assert [len(c.hidden) for c in rdram.chips] == sizes


def test_pi_dma_short_misaligned_transfer_reads_back_the_length():
    m = machine()
    m.insert(Cartridge(bytes([0x80]) + bytes(range(1, 64))))
    pi = m.board.pi
    pi.write(0x00, 0x1006, 0)
    pi.write(0x04, 0x10000000, 0)
    pi.write(0x0C, 7, 0)  # 8 bytes from a misalignment of 6: 2 written (TEST ROM)
    assert m.board.rdram.dump(0x1000, 16) == bytes(6) + bytes((0x80, 1)) + bytes(8)
    assert pi.read(0x0C, 0) == 0x79
    assert pi.read(0x10, 0) & 1  # busy until its time
    assert pi.read(0x10, pi.dma_until) == 8 and m.board.mi.interrupt & mi_mod.PI


# -- boot and frame buffer ----------------------------------------------------------------


def test_functional_boot_leaves_ipl2s_state():
    header = bytes.fromhex("80371240 0000000f 80001000 00001444") + bytes(0x30)
    m = N64()
    m.boot(Cartridge(header + bytes(range(256)) * 15 + bytes(0x10000)))
    cpu, board = m.cpu, m.board
    assert cpu.pc == 0xFFFFFFFFA4000040 and cpu.gpr[29] == 0xFFFFFFFFA4001FF0
    assert (cpu.gpr[20], cpu.gpr[22]) == (1, 0x3F) and cpu.cp0[12] == 0x34000000
    assert board.pi.regs[5:9] == [0x40, 0x12, 7, 3]
    assert board.sp.read_word(0x04000000) == 0  # C15 settled by the PIF boot (R4): no header
    assert board.sp.read_word(0x04000040) == 0x00010203
    assert bytes(board.bus.pif.ram[0x24:0x28]) == bytes((0, 0, 0x3F, 0x3F))
    assert board.rdram.ri.regs[3] == 0 and not any(c.enabled for c in board.rdram.chips)


def test_framebuffer_reads_16_and_32_bit_pixels():
    m = machine()
    bus = m.board.bus
    bus.write(0x04400000, 4, 2, STORE)  # 16-bit
    bus.write(0x04400004, 4, 0x100000, STORE)
    bus.write(0x04400008, 4, 2, STORE)
    bus.write(0x100000, 4, 0xF801_07C1, STORE)  # red, green
    width, height, rows = frame(m, 1)
    assert (width, height) == (2, 1) and rows[0] == bytes((255, 0, 0, 0, 255, 0))
    bus.write(0x04400000, 4, 3, STORE)  # 32-bit
    bus.write(0x100000, 4, 0x11223344, STORE)
    assert frame(m, 1)[2][0][:3] == bytes((0x11, 0x22, 0x33))


# -- era3-28: what nemu64-test's M1 groups settled ------------------------------------------


def test_a_sub_word_write_to_the_pi_and_rcp_takes_the_cores_whole_bus_word():
    """vr4300-python passes the bus word it drives (the shifted register): the PI's posted
    write and an RCP register take it whole (TEST ROM: nemu64-test cart_memory "Write8
    (with offset), Read32": SB of 0x123456BA at offset 1 reads back 0x56BA0000; DOC:
    the wiki's SB of 0x12345678 to 0x04600011 writes 0x56780000)."""
    m = machine()
    bus = m.board.bus
    bus.write(0x10000001, 1, 0xBA, STORE, 0x56BA0000)
    assert bus.read(0x10000000, 4, LOAD)[0] == 0x56BA0000  # the pending value (DOC)
    # VI_STAGED_DATA by SB at lane 1: a register with all 32 bits writable (DOC; M3 gave
    # VI_ORIGIN its 24-bit mask, so the M1 check moved here)
    bus.write(0x0440003D, 1, 0x78, STORE, 0x56780000)
    assert bus.read(0x0440003C, 4, LOAD)[0] == 0x56780000  # the whole bus word (DOC)


def test_mi_repeat_counts_from_the_aligned_start_and_wraps_in_2_kib():
    """TEST ROM: nemu64-test mi::repeat SB (start 1, length 1 writes nothing; start 1,
    length 3 writes bytes 1-2) and Wrap2KiB (128 bytes from 0x7F8 wrap to 0x000)."""
    m = machine()
    bus, mi, rdram = m.board.bus, m.board.mi, m.board.rdram
    rdram.write(0x2000, 4, 0xFFFFFFFF)
    rdram.write(0x2004, 4, 0xFFFFFFFF)
    mi.write(0, (1 << 8) | 0)  # repeat 1 byte
    bus.write(0x2001, 1, 0xF1, STORE, 0xDEF10000)
    assert rdram.dump(0x2000, 4) == bytes.fromhex("ffffffff")
    mi.write(0, (1 << 8) | 2)  # repeat 3 bytes
    bus.write(0x2001, 1, 0xF1, STORE, 0xDEF10000)
    assert rdram.dump(0x2000, 4) == bytes.fromhex("fff100ff")
    rdram.write(0x2078, 4, 0xFFFFFFFF)
    mi.write(0, (1 << 8) | 127)
    bus.block_write(0x27F8, (0, 0), STORE)  # SD $0 at the 2 KiB block's last doubleword
    rdram.write(0x2800, 4, 0x11111111)  # (the next block: untouched before and after)
    assert rdram.dump(0x27F8, 8) == bytes(8) and rdram.dump(0x2000, 8) == bytes(8)
    assert rdram.dump(0x2070, 8) == bytes(8) and rdram.read(0x2078, 4) == 0xFFFFFFFF
    assert rdram.read(0x2800, 4) == 0x11111111


def test_rdram_delay_written_in_repeat_mode_reads_rotated_with_its_bits_fields():
    """DOC: RDRAM "Reset Complications" (the IPL3's 0x18082838 means 0x28381808) and
    Delay's read-only Bits fields; TEST ROM: nemu64-test rdram_regs "Read more"
    expects 0x2B3B1A0B."""
    m = machine()
    bus, mi = m.board.bus, m.board.mi
    mi.write(0, (1 << 8) | 15)
    bus.write(0x03F80008, 4, 0x18082838, STORE)  # broadcast Delay, as the IPL3 does
    assert bus.read(0x03F00008, 4, LOAD)[0] == 0x2B3B1A0B
