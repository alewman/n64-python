# SPDX-License-Identifier: MIT
"""M4a unit tests: the RDP's interface (DPC registers, the command DMA from RDRAM and over
the XBUS, the pending transfer, SYNC_FULL and the DP interrupt, the counters), every
command's length, FILL and COPY rectangles, the TMEM loads.

Evidence per test (docstrings): DOC is n64brew "Reality Display Processor/Interface" and
"/Commands", "/Pipeline" (pinned revisions); TEST ROM is nemu64-test's ``rdp`` group
(thelemmy/nemu64-test 9a8b9f7, MIT, ``src/tests/rdp/mod.rs``, run on consoles by its
author), restated here because era3-28's runner (``validation/run_nemu64.py``) has not
landed; HYPOTHESIS marks the board's chosen reading where neither speaks (decisions.md,
"Chip-level choices made in M4a"); such tests pin the model, they are not evidence.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from n64_python import N64  # noqa: E402
from n64_python.mi import DP as MI_DP  # noqa: E402
from n64_python.rdp import command_length  # noqa: E402
from n64_python.rdp.core import NOOPS  # noqa: E402
from n64_python.rdp.interface import (  # noqa: E402
    CBUF_READY, CMD_BUSY, DMA_BUSY, END_PENDING, FREEZE, GCLK, PIPE_BUSY, START_PENDING, XBUS,
)  # fmt: skip
from n64_python.rdp import timing  # noqa: E402

START, END, CURRENT, STATUS, CLOCK, BUFBUSY, PIPEBUSY, TMEM = range(0, 32, 4)
SET_XBUS, CLR_XBUS, SET_FREEZE, CLR_FREEZE, SET_FLUSH = 2, 1, 8, 4, 0x20
LIST = 0x10000  # command lists in RDRAM
FB = 0x100000  # colour images
TEX = 0x200000  # texture images

# -- command builders (bit layouts: DOC, Commands) ----------------------------------------


def cmd(op: int, value: int = 0) -> int:
    return (op << 56) | value


def rect_fields(xh, yh, xl, yl) -> int:  # u10.2 already
    return (xl << 44) | (yl << 32) | (xh << 12) | yh


def set_scissor(xh, yh, xl, yl, field=0, odd=0) -> int:
    return cmd(0x2D, (xh << 44) | (yh << 32) | (field << 25) | (odd << 24) | (xl << 12) | yl)


def other_modes(cycle_type: int, extra: int = 0) -> int:
    return cmd(0x2F, (cycle_type << 52) | extra)


def color_image(size: int, width: int, addr: int, fmt: int = 0) -> int:
    return cmd(0x3F, (fmt << 53) | (size << 51) | ((width - 1) << 32) | addr)


def texture_image(size: int, width: int, addr: int, fmt: int = 0) -> int:
    return cmd(0x3D, (fmt << 53) | (size << 51) | ((width - 1) << 32) | addr)


def fill_color(value: int) -> int:
    return cmd(0x37, value)


def fill_rect(x0, y0, x1, y1) -> int:
    """Whole pixels, inclusive in FILL/COPY mode (DOC)."""
    return cmd(0x36, rect_fields(x0 << 2, y0 << 2, x1 << 2, y1 << 2))


def set_tile(index, size, line, addr, fmt=0, palette=0, mask_s=0, mirror_s=0) -> int:
    return cmd(0x35, (fmt << 53) | (size << 51) | (line << 41) | (addr << 32) | (index << 24)
               | (palette << 20) | (mirror_s << 8) | (mask_s << 4))  # fmt: skip


def load_block(index, sl, tl, sh, dxt) -> int:
    return cmd(0x33, (sl << 44) | (tl << 32) | (index << 24) | (sh << 12) | dxt)


def load_tile(index, s0, t0, s1, t1) -> int:
    return cmd(0x34, (s0 << 46) | (t0 << 34) | (index << 24) | (s1 << 14) | (t1 << 2))


def load_tlut(index, first, last) -> int:
    return cmd(0x30, ((first << 2) << 44) | (index << 24) | ((last << 2) << 12))


def tex_rect(x0, y0, x1, y1, tile, s, t, dsdx, dtdy, flip=False) -> list[int]:
    """Whole pixels; s, t s10.5; dsdx, dtdy s5.10 (DOC)."""
    w0 = cmd(0x25 if flip else 0x24, rect_fields(x0 << 2, y0 << 2, x1 << 2, y1 << 2))
    w0 |= tile << 24
    w1 = ((s & 0xFFFF) << 48) | ((t & 0xFFFF) << 32) | ((dsdx & 0xFFFF) << 16) | (dtdy & 0xFFFF)
    return [w0, w1]


SYNC_PIPE, SYNC_FULL = cmd(0x27), cmd(0x29)


class Rig:
    """A board after its boot (RDRAM initialised), the RDP reached as the CPU reaches it."""

    def __init__(self) -> None:
        self.m = N64()
        self.board = self.m.board
        self.board.rdram.initialised()
        self.rdram = self.board.rdram
        self.dpc = self.board.rdp
        self.core = self.dpc.core

    def reg(self, offset: int) -> int:
        return self.dpc.read(offset)

    def poke(self, offset: int, value: int) -> None:
        self.dpc.write(offset, value)

    def wait(self, rcp_cycles: int) -> None:
        """Board time passes (the RDP's work takes time since M4c)."""
        self.m.cpu.time += 3 * rcp_cycles
        self.board.timed(self.m.cpu.time)

    def wait_status(self, goal: int, polls: int = 10_000, step: int = 16) -> int:
        """nemu64-test's ``wait_for_status``: poll DPC_STATUS until it reads ``goal``."""
        for _ in range(polls):
            status = self.reg(STATUS)
            if status == goal:
                return status
            self.wait(step)
        return self.reg(STATUS)

    def put_list(self, words: list[int], addr: int = LIST) -> int:
        self.rdram.load(addr, b"".join(w.to_bytes(8, "big") for w in words))
        return addr + 8 * len(words)

    def run(self, words: list[int], addr: int = LIST) -> None:
        end = self.put_list(words, addr)
        self.poke(START, addr)
        self.poke(END, end)

    def u16(self, addr: int) -> int:
        return self.rdram.read(addr, 2)

    def u32(self, addr: int) -> int:
        return self.rdram.read(addr, 4)

    def u8(self, addr: int) -> int:
        return self.rdram.read(addr, 1)


def scene_16(width: int = 8, scissor=None) -> list[int]:
    sc = scissor or (0, 0, width << 2, 240 << 2)
    return [set_scissor(*sc), other_modes(3), color_image(2, width, FB)]


# -- the interface ----------------------------------------------------------------------------


def test_start_and_end_masking():
    """TEST ROM (nemu64-test "RDP START & END REG (masking)"): with FREEZE set, START and END
    written with the same value read back, and CURRENT reads, ``value & 0xFFFFF8``."""
    r = Rig()
    r.poke(STATUS, SET_FREEZE)
    assert r.reg(STATUS) & FREEZE
    for value in (0xFFF, 0xFF_FFFF, 0x12FF_FFFF, 0x1280_0000, 0xFFFF_FFFF, 0):
        r.poke(START, value)
        r.poke(END, value)
        assert r.reg(START) == r.reg(CURRENT) == r.reg(END) == value & 0xFFFFF8
    r.poke(STATUS, CLR_FREEZE)
    assert not r.reg(STATUS) & FREEZE


@pytest.mark.parametrize("start", [0x1238, 0])
def test_start_valid_flag(start):
    """TEST ROM (nemu64-test "RSP STATUS: start-valid"): START sets START_PENDING; a second
    START write while it is set is ignored and leaves CURRENT; END clears START_PENDING
    without setting END_PENDING (frozen), and CURRENT becomes START."""
    r = Rig()
    before = r.reg(CURRENT)
    r.poke(STATUS, SET_FREEZE)
    assert not r.reg(STATUS) & (START_PENDING | END_PENDING)
    r.poke(START, start)
    s1, a1 = r.reg(STATUS), r.reg(START)
    r.poke(START, 0x12_3450)
    s2, a2, c2 = r.reg(STATUS), r.reg(START), r.reg(CURRENT)
    r.poke(END, start)
    s3, a3, c3 = r.reg(STATUS), r.reg(START), r.reg(CURRENT)
    r.poke(STATUS, CLR_FREEZE)
    assert s1 & START_PENDING and not s1 & END_PENDING and a1 == start
    assert s2 & START_PENDING and not s2 & END_PENDING and a2 == start and c2 == before
    assert not s3 & (START_PENDING | END_PENDING) and a3 == start and c3 == start


def test_status_flags_during_a_run():
    """TEST ROM (nemu64-test "RDP STATUS: Flags during a run"): START = END gives 0xA8
    (CBUF_READY | PIPE_BUSY | GCLK) with START and CURRENT at the list; one command at a
    time keeps 0xA8; the fill is done before the first SYNC_FULL; each SYNC_FULL leaves
    0x80; START keeps the list's address. The test ROM polls for each status (its
    ``wait_for_status``), as here: the RDP's work takes time (M4c)."""
    r = Rig()
    blue = 0x003E  # RGBA5551 blue, alpha 0
    words = [*scene_16(8, (0, 0, 7 << 2, 7 << 2)), fill_color(blue << 16 | blue),
             fill_rect(0, 0, 7, 7), SYNC_PIPE, SYNC_FULL, SYNC_FULL]  # fmt: skip
    end = r.put_list(words)
    r.poke(START, LIST)
    r.poke(END, LIST)
    assert r.wait_status(0xA8) == CBUF_READY | PIPE_BUSY | GCLK == 0xA8
    assert r.reg(START) == r.reg(CURRENT) == LIST
    r.poke(END, LIST + 8)
    assert r.wait_status(0xA8) == 0xA8 and r.reg(START) == LIST
    r.poke(END, end - 16)
    assert r.wait_status(0xA8) == 0xA8
    r.poke(END, end - 8)
    assert r.reg(STATUS) & CMD_BUSY  # M4c: the fill's cycles have not passed yet
    assert r.wait_status(0x80) == 0x80
    assert r.u16(FB) == blue
    r.poke(END, end)
    assert r.wait_status(0x80) == 0x80 and r.reg(START) == LIST and r.reg(CURRENT) == end


@pytest.mark.parametrize("where", ["start", "end", "overflow"])
def test_run_from_dmem(where):
    """TEST ROM (nemu64-test "Run from DMEM (xbus)", "(end of dmem)", "(overflowing
    dmem)"): with XBUS set the list is read from DMEM; START/END 0..len, 0x1000-len..0x1000
    and 0xFF0..0xFF0+len (DMEM wraps, END is not masked to 12 bits); CURRENT reads END and
    the status 0x81 afterwards."""
    r = Rig()
    green = 0x07C0
    words = [*scene_16(8, (0, 0, 7 << 2, 7 << 2)), fill_color(green << 16 | green),
             fill_rect(0, 0, 7, 7), SYNC_PIPE, SYNC_FULL]  # fmt: skip
    length = 8 * len(words)
    start = {"start": 0, "end": 0x1000 - length, "overflow": 0xFF0}[where]
    data = b"".join(w.to_bytes(8, "big") for w in words)
    for i, b in enumerate(data):
        r.board.sp.dmem[(start + i) & 0xFFF] = b
    r.poke(STATUS, SET_XBUS)
    r.poke(START, start)
    r.poke(END, start + length)
    assert r.wait_status(CBUF_READY | XBUS) == CBUF_READY | XBUS
    r.poke(STATUS, CLR_XBUS)
    assert r.reg(CURRENT) == start + length
    assert r.u16(FB) == green


def test_end_below_current_fetches_nothing():
    """TEST ROM (nemu64-test's overflow test: "the RDP is doing an internal START < END
    check"): an END below START starts the transfer (CURRENT = START) but fetches nothing,
    never wrapping round the 24-bit address space."""
    r = Rig()
    r.put_list([*scene_16(), fill_color(0xFFFFFFFF), fill_rect(0, 0, 7, 0), SYNC_FULL], 0)
    r.poke(START, 0xFFFFF8)
    r.poke(END, 0x40)
    assert r.reg(CURRENT) == 0xFFFFF8
    assert r.u16(FB) == 0 and not r.board.mi.interrupt & MI_DP


def test_sync_full_raises_the_dp_interrupt_and_only_it():
    """DOC: SYNC_FULL raises the DP interrupt in the MI; nothing else does; writing MI_MODE
    bit 11 clears it (mi.py)."""
    r = Rig()
    r.run([*scene_16(), fill_color(0x00010001), fill_rect(0, 0, 7, 3), SYNC_PIPE])
    assert not r.board.mi.interrupt & MI_DP
    assert r.reg(STATUS) & PIPE_BUSY
    r.run([SYNC_FULL], LIST + 0x100)
    # M4c: the interrupt comes when the RDP's work up to the SYNC_FULL is done
    assert not r.board.mi.interrupt & MI_DP
    r.wait(r.dpc.busy_until - timing.rcp_cycles(r.m.cpu.time))
    assert r.board.mi.interrupt & MI_DP
    assert not r.reg(STATUS) & PIPE_BUSY
    r.board.mi.write(0, 1 << 11)
    assert not r.board.mi.interrupt & MI_DP


def test_incremental_transfer_completes_a_split_command():
    """DOC (Interface, incremental transfers): DPC_END may grow while the transfer runs and
    the stream continues; a two-word command cut by END runs once its second word comes."""
    r = Rig()
    words = [*scene_16(), other_modes(2), color_image(2, 8, FB),
             texture_image(2, 4, TEX), set_tile(0, 2, 1, 0), load_tile(0, 0, 0, 3, 0),
             *tex_rect(0, 0, 3, 0, 0, 0, 0, 4 << 10, 1 << 10), SYNC_FULL]  # fmt: skip
    r.rdram.load(TEX, bytes.fromhex("1111222233334445"))
    end = r.put_list(words)
    r.poke(START, LIST)
    r.poke(END, end - 16)  # the texture rectangle's first word only
    assert r.u16(FB) == 0 and r.core.words
    r.poke(END, end)
    assert [r.u16(FB + 2 * i) for i in range(4)] == [0x1111, 0x2222, 0x3333, 0x4445]


def test_pending_transfer_behind_a_frozen_one():
    """DOC (Interface, double buffering): a START/END pair written while a transfer runs is
    pending (START_PENDING, END_PENDING), END writes update it, and it starts when the
    first ends. A transfer runs here only while FREEZE holds it (HYPOTHESIS: time)."""
    r = Rig()
    first = r.put_list([*scene_16(), fill_color(0x11111111), fill_rect(0, 0, 3, 0)])
    second = r.put_list([fill_color(0x22222222), fill_rect(4, 0, 7, 0), SYNC_FULL], 0x20000)
    r.poke(STATUS, SET_FREEZE)
    r.poke(START, LIST)
    r.poke(END, first)
    assert r.reg(STATUS) & DMA_BUSY and r.reg(CURRENT) == LIST
    r.poke(START, 0x20000)
    r.poke(END, second - 8)
    r.poke(END, second)
    status = r.reg(STATUS)
    assert status & START_PENDING and status & END_PENDING
    assert r.reg(START) == 0x20000 and r.reg(END) == second
    r.poke(STATUS, CLR_FREEZE)
    assert r.reg(CURRENT) == second
    assert not r.reg(STATUS) & (START_PENDING | END_PENDING | DMA_BUSY)
    assert [r.u16(FB + 2 * i) for i in (0, 3, 4, 7)] == [0x1111, 0x1111, 0x2222, 0x2222]


def test_flush_drops_the_transfers():
    """DOC: FLUSH terminates transfers in progress or started (HYPOTHESIS: CURRENT stays)."""
    r = Rig()
    end = r.put_list([*scene_16(), fill_color(0xFFFFFFFF), fill_rect(0, 0, 7, 0)])
    r.poke(STATUS, SET_FREEZE)
    r.poke(START, LIST)
    r.poke(END, end)
    r.poke(STATUS, SET_FLUSH)
    r.poke(STATUS, CLR_FREEZE | 0x10)
    assert r.u16(FB) == 0 and not r.reg(STATUS) & DMA_BUSY


def test_clock_runs_from_power_on_and_resets():
    """DOC: DPC_CLOCK counts RCP cycles (3 half-PClocks each) from power on, 24 bits, reset
    only by CLR_CLOCK; TEST ROM (nemu64-test rsp_timing "RDP Clock should be write-only"):
    a write to it changes nothing."""
    r = Rig()
    r.m.cpu.time = 3 * 1000
    assert r.reg(CLOCK) == 1000
    r.poke(CLOCK, 0)
    assert r.reg(CLOCK) == 1000
    r.poke(STATUS, 1 << 9)
    r.m.cpu.time += 3 * 5
    assert r.reg(CLOCK) == 5
    r.m.cpu.time += 3 * 0x1000000
    assert r.reg(CLOCK) == 5


def test_rsp_programs_the_rdp_through_cop0():
    """DOC (RSP Interface): the RSP's c8-c15 are the DPC registers; an MTC0 to c9 starts
    the transfer at the RSP's time."""
    from test_m2a import Rig as SPRig

    r = SPRig()
    words = [*scene_16(), fill_color(0x12341234), fill_rect(0, 0, 7, 0), SYNC_FULL]
    for i, b in enumerate(b"".join(w.to_bytes(8, "big") for w in words)):
        r.sp.dmem[0x800 + i] = b
    r.m.board.rdram.initialised()
    r.m.board.rdp.write(STATUS, SET_XBUS)
    r.load(0, ["ori $a0, $zero, 0x800", "mtc0 $a0, $c8",
               f"ori $a0, $zero, {0x800 + 8 * len(words):#x}", "mtc0 $a0, $c9",
               "mfc0 $a1, $c11", "sw $a1, 0x40($zero)", "break"])  # fmt: skip
    r.start(0)
    r.run_until_halted()
    # the RSP reads the status right after its MTC0: the RDP is still at work (M4c)
    assert r.dword(0x40) == 0x81 | PIPE_BUSY | GCLK | CMD_BUSY
    dpc = r.m.board.rdp
    r.m.cpu.time = 3 * dpc.busy_until
    r.m.board.timed(r.m.cpu.time)
    assert dpc.read(STATUS) == 0x81
    assert r.m.board.rdram.read(FB, 2) == 0x1234


# -- the command table -------------------------------------------------------------------------


def test_every_commands_length():
    """DOC (Commands): triangles 4 + 8 (shade) + 8 (texture) + 2 (Z) words; the texture
    rectangles 2; all others 1."""
    lengths = [command_length(op) for op in range(64)]
    assert lengths[0x08:0x10] == [4, 6, 12, 14, 12, 14, 20, 22]
    assert lengths[0x24] == lengths[0x25] == 2
    assert all(n == 1 for op, n in enumerate(lengths) if not 0x08 <= op <= 0x0F and op not in
               (0x24, 0x25))  # fmt: skip


def test_noops_and_triangles_are_skipped_by_their_length():
    """DOC: 0x00-0x07, 0x10-0x23 and 0x31 are no-ops of one cycle; a triangle's words are
    consumed whole (here in COPY mode; its all-ones edges cover no line)."""
    r = Rig()
    assert NOOPS == set(range(8)) | set(range(0x10, 0x24)) | {0x31}
    tri = [cmd(0x0F)] + [0xFFFFFFFFFFFFFFFF] * 21  # all-ones words: SYNC_FULL if misread
    r.run([*(cmd(op, 0xFFFF) for op in sorted(NOOPS)), other_modes(2), *tri, *scene_16(),
           fill_color(0x5555AAAA), fill_rect(0, 0, 1, 0)])  # fmt: skip
    assert r.u32(FB) == 0x5555AAAA
    assert not r.board.mi.interrupt & MI_DP
    assert not r.core.hung


def test_sync_stalls_are_counted():
    """DOC: SYNC_LOAD, SYNC_PIPE, SYNC_TILE stall 25, 50 and 33 cycles; a no-op 1. M4a
    counts them in DPC_BUFBUSY (HYPOTHESIS: the counter's meaning in a model with no time)."""
    r = Rig()
    r.poke(STATUS, 1 << 8)
    r.run([cmd(0x26), cmd(0x27), cmd(0x28), cmd(0x00)])
    assert r.reg(BUFBUSY) == 25 + 50 + 33 + 1


# -- FILL ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("size, color, expect", [
    (3, 0x11223344, [0x11223344] * 4),
    (2, 0xAAAA5555, [0xAAAA, 0x5555, 0xAAAA, 0x5555]),
    (1, 0x01020304, [1, 2, 3, 4]),
])  # fmt: skip
def test_fill_patterns_by_colour_image_size(size, color, expect):
    """DOC (Set Fill Color): 32-bit one colour; 16-bit the upper half for even pixels, the
    lower for odd; 8-bit four values repeating every four pixels."""
    r = Rig()
    r.run([set_scissor(0, 0, 64 << 2, 8 << 2), other_modes(3), color_image(size, 64, FB),
           fill_color(color), fill_rect(0, 0, 3, 0)])  # fmt: skip
    bpp = 1 << (size - 1)
    assert [r.rdram.read(FB + bpp * x, bpp) for x in range(4)] == expect
    assert r.rdram.read(FB + 4 * bpp, bpp) == 0


def test_fill_bounds_inclusive_and_the_scissor():
    """DOC: in FILL mode the rectangle's lower-right bounds are inclusive; the scissor is
    inclusive on the right, exclusive at the bottom, and always applies."""
    r = Rig()
    r.run([set_scissor(2 << 2, 1 << 2, 5 << 2, 3 << 2), other_modes(3),
           color_image(2, 8, FB), fill_color(0xFFFFFFFF), fill_rect(0, 0, 7, 7)])  # fmt: skip
    painted = {(x, y) for y in range(8) for x in range(8) if r.u16(FB + 16 * y + 2 * x)}
    assert painted == {(x, y) for y in (1, 2) for x in range(2, 6)}


def test_fill_field_mode_keeps_odd_or_even_lines():
    """DOC (Set Scissor): field mode keeps only the odd (odd = 1) or even lines."""
    r = Rig()
    r.run([set_scissor(0, 0, 8 << 2, 8 << 2, field=1, odd=1), other_modes(3),
           color_image(2, 8, FB), fill_color(0xFFFFFFFF), fill_rect(0, 0, 0, 5)])  # fmt: skip
    assert [r.u16(FB + 16 * y) for y in range(6)] == [0, 0xFFFF] * 3


def test_fill_costs_one_cycle_per_64_bit_word():
    """DOC (Pipeline, Fill): pixels are written 64 bits at a time: a 320-pixel line of a
    32-bit image is 160 cycles, of a 16-bit one 80; an unaligned span costs the words it
    touches."""
    r = Rig()
    r.poke(STATUS, 1 << 8)
    r.run([set_scissor(0, 0, 320 << 2, 240 << 2), other_modes(3), color_image(3, 320, FB),
           fill_rect(0, 0, 319, 1), color_image(2, 320, FB), fill_rect(0, 0, 319, 0),
           fill_rect(3, 1, 4, 1)])  # fmt: skip
    commands = 7
    assert r.reg(BUFBUSY) == commands + 2 * 160 + 80 + 2


def test_fill_to_a_4_bit_image_hangs():
    """DOC (Set Color Image, Hazards): FILL to a 4-bit colour image crashes the RDP;
    modelled as a hang (HYPOTHESIS: what a crashed RDP shows)."""
    r = Rig()
    r.run([set_scissor(0, 0, 8 << 2, 8 << 2), other_modes(3), color_image(0, 8, FB),
           fill_rect(0, 0, 3, 0), SYNC_FULL])  # fmt: skip
    assert r.core.hung and not r.board.mi.interrupt & MI_DP


# -- TMEM loads ----------------------------------------------------------------------------------


def test_load_block_swaps_odd_lines_by_the_dxt_counter():
    """DOC (Load Block): a u1.11 counter grows by dxt each 64-bit word; words of odd lines
    have their 32-bit halves swapped. 8 words, 2 words a line (dxt = 1024): words 2-3 and
    6-7 swapped. The tile's size becomes (sl, tl, sh, dxt)."""
    r = Rig()
    data = bytes(range(64))
    r.rdram.load(TEX, data)
    r.run([texture_image(2, 32, TEX), set_tile(1, 2, 0, 0x10), load_block(1, 0, 0, 31, 1024)])
    tmem = r.core.tmem[0x80:0xC0]
    for k in range(8):
        word = data[8 * k : 8 * k + 8]
        expect = word[4:] + word[:4] if k in (2, 3, 6, 7) else word
        assert tmem[8 * k : 8 * k + 8] == expect, k
    assert (r.core.tiles[1].sl, r.core.tiles[1].sh, r.core.tiles[1].th) == (0, 31, 1024)


def test_load_block_over_2048_texels_writes_nothing_and_loads_wrap():
    """DOC (Load Block): more than 2048 texels write nothing; loads past TMEM's end wrap."""
    r = Rig()
    r.rdram.load(TEX, bytes([0xAB] * 32))
    r.run([texture_image(2, 4096, TEX), set_tile(0, 2, 0, 0), load_block(0, 0, 0, 2048, 0)])
    assert not any(r.core.tmem)
    r.run([texture_image(2, 16, TEX), set_tile(0, 2, 0, 0x1FF), load_block(0, 0, 0, 7, 0)],
          LIST + 0x100)  # fmt: skip
    assert r.core.tmem[0xFF8:] == bytes([0xAB] * 8) and r.core.tmem[:8] == bytes([0xAB] * 8)


def test_load_tile_lines_and_odd_line_swap():
    """DOC (Load Tile): the rectangle goes line by line to TMEM, ``line`` words apart, odd
    lines' 32-bit words swapped (as sampling expects); the tile's size is the rectangle."""
    r = Rig()
    image = bytes(range(256))  # 16-bit, 16 texels (32 bytes) a line
    r.rdram.load(TEX, image)
    r.run([texture_image(2, 16, TEX), set_tile(2, 2, 2, 0x20), load_tile(2, 4, 1, 7, 2)])
    tmem = r.core.tmem
    line1 = image[32 + 8 : 32 + 16]  # texels 4-7 of line 1
    line2 = image[64 + 8 : 64 + 16]
    assert tmem[0x100:0x108] == line1
    assert tmem[0x110:0x118] == line2[4:] + line2[:4]
    t = r.core.tiles[2]
    assert (t.sl, t.tl, t.sh, t.th) == (16, 4, 28, 8)


def test_load_tlut_stores_each_entry_four_times():
    """DOC (Load TLUT): every entry loaded is quadrupled in TMEM."""
    r = Rig()
    r.rdram.load(TEX, bytes.fromhex("1234abcd5678"))
    r.run([texture_image(2, 3, TEX), set_tile(7, 0, 0, 0x100), load_tlut(7, 0, 2)])
    assert r.core.tmem[0x800:0x818] == bytes.fromhex("1234" * 4 + "abcd" * 4 + "5678" * 4)


# -- COPY ----------------------------------------------------------------------------------------


def copy_scene(tex: bytes, width: int, size: int = 2, extra_modes: int = 0) -> list[int]:
    """A 16-bit 16-wide colour image in COPY mode, the texture loaded by LOAD_TILE."""
    lines = len(tex) // (width << (size - 1))
    line_words = (width << (size - 1)) // 8
    return [set_scissor(0, 0, 16 << 2, 16 << 2), other_modes(2, extra_modes),
            color_image(2, 16, FB), texture_image(size, width, TEX),
            set_tile(0, size, line_words, 0), load_tile(0, 0, 0, width - 1, lines - 1),
            SYNC_PIPE]  # fmt: skip


def tv(x: int, y: int) -> int:
    """The 16-bit test texel at (x, y): distinct, alpha bit set."""
    return (y << 8) | (x << 1) | 1


def texels_16(width: int, height: int) -> bytes:
    return b"".join(tv(x, y).to_bytes(2, "big") for y in range(height) for x in range(width))


def picture(r: Rig, w: int, h: int) -> list[list[int]]:
    return [[r.u16(FB + 32 * y + 2 * x) for x in range(w)] for y in range(h)]


def test_copy_texture_rectangle_16_bit():
    """DOC (Texture Rectangle, Pipeline Copy): with dsdx = 4.0 (s5.10) and dtdy = 1.0 the
    rectangle is the texture, texel for pixel, odd lines read back through the swap."""
    r = Rig()
    tex = texels_16(8, 4)
    r.rdram.load(TEX, tex)
    r.run([*copy_scene(tex, 8), *tex_rect(0, 0, 7, 3, 0, 0, 0, 4 << 10, 1 << 10)])
    assert picture(r, 8, 4) == [[tv(x, y) for x in range(8)] for y in range(4)]


def test_copy_coordinate_formats():
    """DOC: s, t are s10.5 and dsdx, dtdy s5.10: s = 2.0 starts at texel 2; dtdy = 0.5
    repeats each texture line twice; a negative dtdy walks upwards."""
    r = Rig()
    tex = texels_16(8, 4)
    r.rdram.load(TEX, tex)
    r.run([*copy_scene(tex, 8), *tex_rect(0, 0, 3, 3, 0, 2 << 5, 0, 4 << 10, 1 << 9),
           *tex_rect(4, 0, 7, 1, 0, 0, 3 << 5, 4 << 10, -(1 << 10))])  # fmt: skip
    got = picture(r, 8, 4)
    assert [row[:4] for row in got] == [[tv(x + 2, y) for x in range(4)] for y in (0, 0, 1, 1)]
    assert [row[4:] for row in got[:2]] == [[tv(x, y) for x in range(4)] for y in (3, 2)]


def test_copy_flipped_rectangle_exchanges_the_axes():
    """DOC (0x25, Texture Rectangle Flip) with OBSERVED stepping (parallel-rdp
    rdp_device.cpp:806-809): s advances by dsdx a line and t by dtdy a 4-pixel step; the
    step's pixels still take consecutive s (HYPOTHESIS beyond the observed source)."""
    r = Rig()
    tex = texels_16(8, 4)
    r.rdram.load(TEX, tex)
    r.run([*copy_scene(tex, 8), *tex_rect(0, 0, 7, 1, 0, 0, 0, 1 << 10, 1 << 10, flip=True)])
    got = picture(r, 8, 2)
    expect = [[tv(y + x % 4, x // 4) for x in range(8)] for y in range(2)]
    assert got == expect


def test_copy_alpha_compare_16_bit():
    """DOC (Pipeline Copy): with alpha compare, a 16-bit colour image takes only texels
    whose alpha bit (bit 0) is set."""
    r = Rig()
    tex = bytes.fromhex("1111222233334444")
    r.rdram.load(TEX, tex)
    r.run([*copy_scene(tex, 4, extra_modes=1), *tex_rect(0, 0, 3, 0, 0, 0, 0, 4 << 10, 0)])
    assert picture(r, 4, 1) == [[0x1111, 0, 0x3333, 0]]


def test_copy_with_a_tlut_ci8_and_ci4():
    """DOC (tlut_en, Load TLUT, Set Tile palette): CI8 texels index the palette in high
    TMEM; a CI4 tile's palette field is the index's upper nibble; each of a step's four
    pixels reads its own copy of the entry (OBSERVED, parallel-rdp texture.h:438-443)."""
    r = Rig()
    palette = b"".join((0x1000 + i).to_bytes(2, "big") for i in range(32))
    ci8 = bytes([3, 1, 4, 1, 5, 9, 2, 6])
    ci4 = bytes([0x01, 0x23, 0x45, 0x67])
    r.rdram.load(TEX, palette)
    r.rdram.load(TEX + 0x100, ci8)
    r.rdram.load(TEX + 0x200, ci4)
    r.run([set_scissor(0, 0, 16 << 2, 16 << 2), other_modes(2, 1 << 47),
           color_image(2, 16, FB),
           texture_image(2, 32, TEX), set_tile(7, 0, 0, 0x100), load_tlut(7, 0, 31), SYNC_PIPE,
           texture_image(1, 8, TEX + 0x100), set_tile(0, 1, 1, 0), load_tile(0, 0, 0, 7, 0),
           texture_image(1, 4, TEX + 0x200), set_tile(1, 0, 1, 2, fmt=2, palette=1),
           load_tile(1, 0, 0, 3, 0), set_tile(1, 0, 1, 2, fmt=2, palette=1), SYNC_PIPE,
           *tex_rect(0, 0, 7, 0, 0, 0, 0, 4 << 10, 0),
           *tex_rect(0, 1, 7, 1, 1, 0, 0, 4 << 10, 0)])  # fmt: skip
    got = picture(r, 8, 2)
    assert got[0] == [0x1000 + i for i in ci8]
    assert got[1] == [0x1000 + 16 + i for i in range(8)]


def test_fill_rectangle_in_copy_mode_and_texture_rectangle_in_fill_mode():
    """DOC: in COPY mode Fill Rectangle is a texture rectangle with tile, s, t, dsdx, dtdy
    all 0 (TOVERIFY on the wiki); in FILL mode a texture rectangle is a Fill Rectangle."""
    r = Rig()
    tex = texels_16(4, 1)
    r.rdram.load(TEX, tex)
    r.run([*copy_scene(tex, 4), fill_rect(0, 0, 7, 0), other_modes(3),
           fill_color(0xBEEFBEEF), *tex_rect(0, 1, 3, 1, 0, 0, 0, 0, 0)])  # fmt: skip
    assert picture(r, 8, 2) == [[tv(x % 4, 0) for x in range(8)], [0xBEEF] * 4 + [0] * 4]
