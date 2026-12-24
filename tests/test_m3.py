# SPDX-License-Identifier: MIT
"""M3 unit tests: the VI's counter, fields and interrupt rules, its errata as test cases,
scan-out and the filters as vi.py documents them; the AI's double buffer, interrupt and
delayed carry. Each rule's evidence tag is beside it in its module (DOC rules from
n64brew and US 5,742,277; HYPOTHESIS choices pinned so a change is seen)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python import N64  # noqa: E402
from n64_python import mi as mi_mod  # noqa: E402
from n64_python import vi as vi_mod  # noqa: E402
from n64_python.vi import (  # noqa: E402
    CTRL, H_TOTAL, H_VIDEO, ORIGIN, V_CURRENT, V_INTR, V_TOTAL, V_VIDEO, VCLK_DEN, VCLK_NUM,
    WIDTH, X_SCALE, Y_SCALE,
)  # fmt: skip

H_NTSC = 3093


def units_per_line(h_total: int = H_NTSC) -> int:
    return -(-(h_total + 1) * VCLK_DEN // VCLK_NUM)


def vi_on(v_total: int = 0x20D, ctrl: int = 3, v_intr: int = 0x3FF):
    m = N64()
    m.board.rdram.initialised()
    vi = m.board.vi
    vi.write(H_TOTAL * 4, H_NTSC, 0)
    vi.write(V_TOTAL * 4, v_total, 0)
    vi.write(V_INTR * 4, v_intr, 0)
    vi.write(CTRL * 4, ctrl, 0)
    return m, vi


def currents(vi, lines: int, h_total: int = H_NTSC) -> list[int]:
    out = []
    t = 0
    for _ in range(lines):
        out.append(vi.read(V_CURRENT * 4, t))
        t += units_per_line(h_total) + 1
    return out


# -- the counter --------------------------------------------------------------------------


def test_progressive_counter_counts_half_lines_by_two_and_wraps():
    """DOC: V_TOTAL 525 (odd): 263 lines a field, V_CURRENT 0, 2, ..., 524, FIELD 0."""
    m, vi = vi_on(0x20D)
    values = currents(vi, 263 + 3)
    assert values[:3] == [0, 2, 4]
    assert values[262] == 524
    assert values[263:266] == [0, 2, 4]


def test_interlaced_counter_alternates_fields_the_even_one_a_line_longer():
    """DOC: V_TOTAL 524 (even): 0x0 ... 0x20C then 0x1 ... 0x20B."""
    m, vi = vi_on(0x20C)
    values = currents(vi, 263 + 262 + 1)
    assert values[262] == 0x20C
    assert values[263] == 0x1
    assert values[263 + 261] == 0x20B
    assert values[263 + 262] == 0


def test_counter_holds_zero_while_the_vi_is_off():
    m, vi = vi_on(ctrl=0)
    assert currents(vi, 5) == [0, 0, 0, 0, 0]
    assert vi.next_event >= 1 << 62


# -- the interrupt ---------------------------------------------------------------------------


def lines_with_interrupt(vi, mi, lines: int) -> list[int]:
    fired = []
    t = 0
    for _ in range(lines):
        vi.update(t)
        if mi.interrupt & mi_mod.VI:
            fired.append(vi.v_current())
            vi.write(V_CURRENT * 4, 0, t)  # DOC: a write clears it
        t += units_per_line() + 1
    return fired


def test_progressive_interrupt_ignores_v_intr_bit_0():
    m, vi = vi_on(0x20D, v_intr=0x203)
    assert lines_with_interrupt(vi, m.board.mi, 263 * 2) == [0x202, 0x202]


def test_interlaced_v_intr_odd_fires_on_the_same_line_of_both_fields():
    """DOC: V_INTR 15 fires at V_CURRENT 14 (field 0) and 15 (field 1)."""
    m, vi = vi_on(0x20C, v_intr=15)
    assert lines_with_interrupt(vi, m.board.mi, 525) == [14, 15]


def test_interlaced_v_intr_even_fires_a_line_early_in_the_odd_field():
    """DOC erratum: V_INTR 14 fires at 14 (field 0) and 13 (field 1)."""
    m, vi = vi_on(0x20C, v_intr=14)
    assert lines_with_interrupt(vi, m.board.mi, 525) == [14, 13]


def test_interlaced_v_intr_zero_fires_on_the_even_fields_last_line():
    """DOC erratum: V_INTR 0 fires at 0 and at the even field's last line, so both
    interrupts see an even field."""
    m, vi = vi_on(0x20C, v_intr=0)
    fired = lines_with_interrupt(vi, m.board.mi, 525 + 1)
    assert fired == [0, 0x20C, 0]


def test_no_interrupt_while_the_vi_is_off():
    m, vi = vi_on(ctrl=0, v_intr=0)
    assert lines_with_interrupt(vi, m.board.mi, 600) == []


def test_the_interrupt_reaches_the_mi_without_a_counter_read():
    """M3: the run loop brings the VI to time (machine.py ``timed``), so a program that
    polls MI_INTERRUPT sees the VI interrupt (krom's InterruptVI)."""
    m, vi = vi_on(v_intr=4)
    board = m.board
    board.timed(0)
    board.timed(3 * units_per_line() + 10)
    assert board.mi.interrupt & mi_mod.VI


# -- scan-out and the errata ------------------------------------------------------------------


def scan_setup(m, vi, ctrl, width=320, x_scale=0x200, y_scale=0x400, h_video=(108, 748)):
    vi.write(ORIGIN * 4, 0x100000, 0)
    vi.write(WIDTH * 4, width, 0)
    vi.write(X_SCALE * 4, x_scale, 0)
    vi.write(Y_SCALE * 4, y_scale, 0)
    vi.write(H_VIDEO * 4, (h_video[0] << 16) | h_video[1], 0)
    vi.write(V_VIDEO * 4, (0x25 << 16) | 0x1FF, 0)
    vi.write(CTRL * 4, ctrl, 0)


def put32(m, x, y, rgb, cvg=7, width=320):
    r, g, b = rgb
    m.board.rdram.write(0x100000 + 4 * (y * width + x), 4, (r << 24) | (g << 16) | (b << 8) | (cvg << 5))


def put16(m, x, y, rgb5, width=320, alpha=1):
    r, g, b = rgb5
    m.board.rdram.write(0x100000 + 2 * (y * width + x), 2, (r << 11) | (g << 6) | (b << 1) | alpha)


def test_replicate_repeats_pixels_and_resample_interpolates():
    m, vi = vi_on()
    for x in range(8):
        put32(m, x, 0, (16 * x, 0, 0))
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8))
    line = vi.line_pixels(16, 0)
    assert [line[3 * x] for x in range(8)] == [0, 0, 16, 16, 32, 32, 48, 48]
    scan_setup(m, vi, 3 | (vi_mod.RESAMPLE << 8))
    line = vi.line_pixels(16, 0)
    assert [line[3 * x] for x in range(6)] == [0, 8, 16, 24, 32, 40]  # halfway: the mean


def test_erratum_replicate_16bit_x_scale_0x200_h_start_below_128_shows_64_then_garbage():
    """DOC erratum: the first 64 pixels, then 64 of garbage, repeating."""
    m, vi = vi_on()
    for x in range(160):
        put16(m, x, 0, (31, 31, 31))
    scan_setup(m, vi, 2 | (vi_mod.REPLICATE << 8), h_video=(96, 736))
    line = vi.line_pixels(640, 0)
    assert line[3 * 127] == 248 and line[3 * 128] == 0 and line[3 * 255] == 0
    assert line[3 * 256] == 248  # the first 64 again
    # the workaround: X_SCALE 0x201 (DOC) shows the whole line
    scan_setup(m, vi, 2 | (vi_mod.REPLICATE << 8), x_scale=0x201, h_video=(96, 736))
    assert vi.line_pixels(640, 0)[3 * 128] == 248
    # and H_START 128 (PAL's) does not trigger it; NTSC's 108 does (below 128: DOC)
    scan_setup(m, vi, 2 | (vi_mod.REPLICATE << 8), h_video=(128, 768))
    assert vi.line_pixels(640, 0)[3 * 128] == 248


def test_erratum_x_scale_beyond_the_fetch_budget_gives_garbage():
    """DOC erratum: X_SCALE above 0x800 at 32 bpp runs out of fetches."""
    m, vi = vi_on()
    for x in range(2000):
        put32(m, x, 0, (200, 0, 0), width=2048)
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8), width=2048, x_scale=0x900)
    line = vi.line_pixels(640, 0)
    assert line[0] == 200 and line[3 * 639] == 0
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8), width=2048, x_scale=0x800)
    assert vi.line_pixels(640, 0)[3 * 639] == 200


def test_erratum_y_scale_above_0xc00_steps_as_three_times_its_complement():
    m, vi = vi_on()
    vi.render = True
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8), y_scale=0xE00)
    vi._latched_v_video = vi.regs[V_VIDEO]
    vi._y_acc = None
    vi.line = 0x25 // 2 + 1
    vi._scan_line()
    vi._scan_line()
    assert vi._y_acc == 2 * 3 * (0x1000 - 0xE00)


def test_aa_filter_follows_the_patent():
    """US 5,742,277 (DOC): a half-covered red pixel between black neighbours above/below
    and white ones at x +- 2 is pulled toward the estimated background."""
    m, vi = vi_on()
    for y in range(3):
        for x in range(8):
            put32(m, x, y, (0, 0, 0))
    put32(m, 4, 1, (255, 0, 0), cvg=3)  # (3 + 1) / 8 covered
    for dx in (-2, 2):
        put32(m, 4 + dx, 1, (100, 100, 100))
    scan_setup(m, vi, 3 | (vi_mod.AA_ALWAYS << 8), x_scale=0x400)
    line = vi.line_pixels(8, 1 << 10)
    # neighbours (cvg 7): (0,0,0) x4 and (100,100,100) x2; red: sorted 0,0,0,0,100,100 ->
    # pmin 0, pmax 100; bg = max(255,100) + min(255,0) - 255 = 0; out = 255 + (0-255)*4/8
    # rounded to nearest: (-1020 + 4) >> 3 = -127 (OBSERVED rounding, vi.py)
    assert tuple(line[12:15]) == (128, 50, 50)


def test_aa_two_neighbours_swap_and_one_leaves_the_pixel():
    """OBSERVED (ares, vi.py _antialias): with two fully covered neighbours the
    "penultimate" values are the other's (second smallest = the larger); with one, none."""
    m, vi = vi_on()
    for y in range(3):
        for x in range(8):
            put32(m, x, y, (0, 0, 0), cvg=0)  # partial everywhere: no neighbours
    put32(m, 4, 1, (100, 100, 100), cvg=3)
    put32(m, 2, 1, (40, 40, 40))
    scan_setup(m, vi, 3 | (vi_mod.AA_ALWAYS << 8), x_scale=0x400)
    assert tuple(vi.line_pixels(8, 1 << 10)[12:15]) == (100, 100, 100)  # one neighbour
    put32(m, 6, 1, (200, 200, 200))
    # sorted 40, 200: pmin 200, pmax 40; bg = max(100, 40) + min(100, 200) - 100 = 100
    assert tuple(vi.line_pixels(8, 1 << 10)[12:15]) == (100, 100, 100)
    put32(m, 4, 1, (20, 20, 20), cvg=3)
    # bg = max(20, 40) + min(20, 200) - 20 = 40; 20 + (20 * 4 + 4) >> 3 = 30
    assert tuple(vi.line_pixels(8, 1 << 10)[12:15]) == (30, 30, 30)


def test_the_line_above_the_first_is_the_memory_before_the_origin():
    """OBSERVED (ares): row 0's neighbours above come from VI_ORIGIN - one line."""
    m, vi = vi_on()
    for x in range(8):
        put32(m, x, 0, (0, 0, 0), cvg=0)
        put32(m, x, 1, (0, 0, 0), cvg=0)
    put32(m, 4, 0, (100, 100, 100), cvg=3)
    put32(m, 3, -1, (40, 40, 40))  # the line before the buffer
    put32(m, 5, -1, (40, 40, 40))
    scan_setup(m, vi, 3 | (vi_mod.AA_ALWAYS << 8), x_scale=0x400)
    # bg = max(100, 40) + min(100, 40) - 100 = 40; 100 + (-60 * 4 + 4) >> 3 = 100 - 30
    assert vi.line_pixels(8, 0)[12] == 70


def test_divot_takes_the_median_of_three_next_to_an_edge_only():
    m, vi = vi_on()
    for x in range(8):
        put32(m, x, 0, (10 * x, 0, 0))
        put32(m, x, 1, (10 * x, 0, 0))
        put32(m, x, 2, (10 * x, 0, 0))
    put32(m, 4, 1, (200, 0, 0))  # a spike in a fully covered region: untouched
    scan_setup(m, vi, 3 | (vi_mod.AA_ALWAYS << 8) | vi_mod.DIVOT, x_scale=0x400)
    assert vi.line_pixels(8, 1 << 10)[12] == 200
    put32(m, 5, 1, (50, 0, 0), cvg=7)
    put32(m, 6, 1, (60, 0, 0), cvg=6)  # an edge pixel next door
    line = vi.line_pixels(8, 1 << 10)
    assert line[15] == 60  # x = 5 is adjacent to an edge: median(200, 50, AA(60)) = 60-ish
    assert line[12] == 200  # x = 4's neighbours are fully covered: no divot


def test_dedither_restores_a_flat_dithered_colour():
    """HYPOTHESIS arithmetic (vi.py): a 5-bit c with k of 8 neighbours at c + 1 -> 8c + k."""
    m, vi = vi_on()
    for y in range(3):
        for x in range(6):
            put16(m, x, y, (10, 10, 10))
    for x, y in ((0, 0), (2, 0), (1, 2)):
        put16(m, x + 1, y, (11, 11, 11))
    for y in range(3):
        for x in range(6):
            a = 0x100000 + 2 * (y * 320 + x)
            m.board.rdram.write_hidden(a, 1)
            m.board.rdram.write_hidden(a + 1, 1)
    scan_setup(m, vi, 2 | (vi_mod.REPLICATE << 8) | vi_mod.DEDITHER, x_scale=0x400)
    line = vi.line_pixels(6, 1 << 10)
    assert line[6] == 80 + 3


def test_gamma_square_roots():
    """OBSERVED (ares, vi_probe.py --ramp 0x330B, 2026-12-13): isqrt(c << 6), 7 bits,
    shown doubled."""
    m, vi = vi_on()
    put32(m, 0, 0, (64, 0, 255))
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8) | vi_mod.GAMMA, x_scale=0x400)
    line = vi.line_pixels(1, 0)
    assert tuple(line[:3]) == (128, 0, 254)


def test_gamma_takes_14_bits_at_the_dark_end():
    """ares's outputs for levels 1-5 and 17 (vi_probe.py --ramp 0x330B): an 8-bit square
    root (isqrt(255 c): 15, 22, 27, 31, 35) cannot give them."""
    m, vi = vi_on()
    for x, c in enumerate((1, 2, 3, 4, 5, 17)):
        put32(m, x, 0, (c, c, c))
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8) | vi_mod.GAMMA, x_scale=0x400)
    line = vi.line_pixels(6, 0)
    assert list(line[::3]) == [16, 22, 26, 32, 34, 64]


def test_gamma_dither_spreads_six_bits_under_each_channel():
    """OBSERVED (ares, vi_probe.py --ramp 0x330F): a level's outputs are isqrt(c << 6 | n)
    doubled over every n 0-63, each channel drawn apart. Black spreads over 0-14 (every
    even level, Star Fox 64's backgrounds); 1 over 16-22."""
    m, vi = vi_on()
    for y in range(4, 8):
        for x in range(320):
            put32(m, x, y, (1, 1, 1))  # rows 0-3 stay black
    ctrl = 3 | (vi_mod.REPLICATE << 8) | vi_mod.GAMMA | vi_mod.GAMMA_DITHER
    scan_setup(m, vi, ctrl, x_scale=0x400)
    lines = [vi.line_pixels(320, y << 10) for y in range(8)]
    for channel in range(3):
        black = {v for line in lines[:4] for v in line[channel::3]}
        one = {v for line in lines[4:] for v in line[channel::3]}
        assert black == set(range(0, 15, 2))
        assert one == {16, 18, 20, 22}
    agree = sum(line[3 * x] == line[3 * x + 1] for line in lines[:4] for x in range(320))
    assert agree < 400  # of 1,280: independent draws agree about 1 time in 7 here


def test_origin_changed_mid_frame_keeps_the_running_offset():
    """DOC: the accumulated Y offset is not reset by an ORIGIN write."""
    m, vi = vi_on()
    vi.render = True
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8))
    vi._latched_v_video = vi.regs[V_VIDEO]
    vi._y_acc = None
    vi.line = 0x25 // 2 + 1
    vi._scan_line()
    vi._scan_line()
    vi.write(ORIGIN * 4, 0x200000, 0)
    assert vi._y_acc == 2 * 0x400


def test_the_first_8_screen_pixels_after_h_start_stay_black_without_shifting_the_line():
    """DOC: blanked for several pixels after H_START; the count 8 and the unshifted line
    OBSERVED (ares, 2026-12-13). The last pixel before H_END is shown (DOC)."""
    m, vi = vi_on()
    vi.render = True
    for x in range(320):
        put32(m, x, 0, (x % 200 + 20, 100, 50))
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8))
    vi._latched_v_video = vi.regs[V_VIDEO]
    vi._y_acc = None
    vi.line = 0x25 // 2 + 1
    vi.picture = []
    vi._scan_line()
    line = vi.picture[0]
    assert len(line) == 3 * 640
    assert line[: 3 * 8] == bytes(3 * 8)
    assert line[3 * 8 : 3 * 9] == bytes((4 + 20, 100, 50))  # screen pixel 8 is buffer pixel 4
    assert line[3 * 639] == 319 % 200 + 20  # up to H_END
    assert vi.line_pixels(640, 0)[0] == 20  # the filters' own line is whole (the probes')


def test_a_line_length_changed_below_the_picture_leaves_that_picture_whole():
    """A field's picture is as wide as the lines it drew, not as H_VIDEO is at its end; a
    line drawn shorter than another is filled with black."""
    m, vi = vi_on()
    vi.render = True
    for x in range(320):
        for y in range(3):
            put32(m, x, y, (200, 100, 50))
    scan_setup(m, vi, 3 | (vi_mod.REPLICATE << 8))
    vi.regs[V_VIDEO] = 0x25 << 16 | 0x29  # two lines
    vi._latched_v_video, vi._y_acc, vi.picture = vi.regs[V_VIDEO], None, []
    vi.line = 0x13
    vi._scan_line()
    vi.regs[vi_mod.H_VIDEO] = 108 << 16 | 588
    vi.line = 0x14
    vi._scan_line()
    vi.regs[vi_mod.H_VIDEO] = 108 << 16 | 428
    vi._end_field()
    width, height, rows = vi.picture_rgb()
    assert (width, height, [len(row) for row in rows]) == (640, 2, [1920, 1920])
    assert rows[1][3 * 479 : 3 * 481] == bytes((200, 100, 50, 0, 0, 0))


# -- the AI -----------------------------------------------------------------------------------


def ai_machine():
    m = N64()
    m.board.rdram.initialised()
    ai = m.board.ai
    ai.write(4 * 4, 1103, 0)  # DACRATE
    ai.write(5 * 4, 15, 0)  # BITRATE
    ai.write(2 * 4, 1, 0)  # DMA enable
    return m, ai


def buffer_units(ai, length):
    return -(-(length // 4) * (ai.dacrate + 1) * VCLK_DEN // VCLK_NUM)


def test_ai_interrupt_at_each_buffers_start_and_the_double_buffer():
    m, ai = ai_machine()
    mi = m.board.mi
    ai.write(0, 0x1000, 0)
    ai.write(4, 0x100, 0)
    assert mi.interrupt & mi_mod.AI  # the first buffer starts at once
    ai.write(3 * 4, 0, 0)  # STATUS write acknowledges
    assert not mi.interrupt & mi_mod.AI
    ai.write(0, 0x2000, 0)
    ai.write(4, 0x100, 0)
    status = ai.read(3 * 4, 1)
    assert status & (1 << 31) and status & 1 and status & (1 << 30) and status & (1 << 25)
    ai.write(0, 0x3000, 0)
    ai.write(4, 0x100, 0)  # a third while FULL: dropped (HYPOTHESIS)
    end = buffer_units(ai, 0x100)
    ai.update(end)
    assert mi.interrupt & mi_mod.AI  # the second started
    assert ai.playing[0] == 0x2000
    assert not ai.read(3 * 4, end) & (1 << 31)
    ai.update(2 * end + 10)
    assert ai.playing is None and not ai.read(3 * 4, 2 * end + 10) & (1 << 30)


def test_ai_length_reads_the_bytes_left_and_the_others_mirror_it():
    m, ai = ai_machine()
    ai.write(0, 0x1000, 0)
    ai.write(4, 0x800, 0)
    half = buffer_units(ai, 0x400)
    left = ai.read(4, half)
    assert 0x3F0 <= left <= 0x400 and left & 7 == 0
    assert ai.read(0, half) == left and ai.read(0x10, half) == left


def test_ai_delayed_carry_moves_the_next_buffer_by_8_kib():
    """DOC (OBSERVED by the wiki's authors): a buffer ending on an 8 KiB boundary makes the
    next one start 0x2000 later."""
    m, ai = ai_machine()
    ai.write(0, 0x1F00, 0)
    ai.write(4, 0x100, 0)  # ends at 0x2000
    ai.write(0, 0x5000, 0)
    ai.write(4, 0x100, 0)
    ai.update(buffer_units(ai, 0x100))
    assert ai.playing[0] == 0x7000


def test_ai_sends_the_samples_it_played():
    m, ai = ai_machine()
    ai.capture = True
    m.board.rdram.write(0x1000, 4, 0x7FFF8000)
    m.board.rdram.write(0x1004, 4, 0x00010002)
    ai.write(0, 0x1000, 0)
    ai.write(4, 8, 0)
    ai.update(buffer_units(ai, 8) + 1)
    assert ai.samples == [(32767, -32768), (1, 2)]


def test_ai_new_rate_holds_from_its_write():
    """HYPOTHESIS: a DACRATE write moves the end of the buffer that plays by the samples not
    yet sent only; the event that ends it moves too, and the samples come once each."""
    m, ai = ai_machine()
    ai.capture = True
    for n in range(64):
        m.board.rdram.write(0x1000 + 4 * n, 4, n)
    ai.write(0, 0x1000, 0)
    ai.write(4, 0x100, 0)
    half = buffer_units(ai, 0x80)
    ai.write(4 * 4, 551, half)  # half the period
    end = half + buffer_units(ai, 0x80)
    assert ai.next_event == end and m.board.next_event <= end
    assert ai.read(4, half) == 0x80
    ai.update(end - 1)
    assert ai.playing is not None
    ai.update(end)
    assert ai.playing is None and ai.samples == [(0, n) for n in range(64)]
    ai.write(0, 0x1000, end)
    ai.write(4, 0x100, end)
    ai.write(4 * 4, 551, end + 100)  # the same rate again moves nothing
    assert ai.playing == [0x1000, 0x100, end]


def test_ai_new_rate_after_an_odd_count_of_samples():
    """The rest starts at the next sample, on a word that is not a doubleword."""
    m, ai = ai_machine()
    ai.capture = True
    for n in range(64):
        m.board.rdram.write(0x1000 + 4 * n, 4, n)
    ai.write(0, 0x1000, 0)
    ai.write(4, 0x100, 0)
    now = buffer_units(ai, 4 * 33)
    ai.write(4 * 4, 551, now)
    assert ai.playing == [0x1000 + 4 * 33, 0x100 - 4 * 33, now]
    ai.update(ai.next_event)
    assert ai.samples == [(0, n) for n in range(64)]


def test_ai_sample_stream_crosses_a_chip_edge():
    """The two chips give their own bytes (rdram.py, ``read``)."""
    m, ai = ai_machine()
    ai.capture = True
    edge = 0x200000
    for n in range(8):
        m.board.rdram.write(edge - 16 + 4 * n, 4, n)
    ai.write(0, edge - 16, 0)
    ai.write(4, 32, 0)
    ai.update(buffer_units(ai, 4))  # one sample sent: the next pairs straddle the edge
    ai.update(buffer_units(ai, 32))
    assert ai.samples == [(0, n) for n in range(8)]


def test_dedither_compares_five_bit_values_in_32_bit_buffers():
    """OBSERVED (ares, vi.py _dedither): a 32-bit component is taken as its top five bits:
    centre 45 (5) with eight neighbours at 176 (22) gives 8 x 5 + 8 = 48, and neighbours
    at 47 (also 5) count as equal: 40."""
    m, vi = vi_on()
    for y in range(3):
        for x in range(8):
            put32(m, x, y, (176, 47, 0))
    put32(m, 4, 1, (45, 45, 45))
    scan_setup(m, vi, 3 | (vi_mod.AA_ALWAYS << 8) | vi_mod.DEDITHER, x_scale=0x400)
    assert tuple(vi.line_pixels(8, 1 << 10)[12:15]) == (48, 40, 32)


def test_dedither_runs_in_aa_modes_1_and_2():
    """OBSERVED (ares, vi_probe.py --ctrl 0x10103 / 0x10203, 2026-12-18): dedither runs in
    AA_NEEDED and RESAMPLE as in the other modes (DOC's streaks not modelled: vi.py)."""
    for mode in (vi_mod.AA_NEEDED, vi_mod.RESAMPLE):
        m, vi = vi_on()
        for y in range(3):
            for x in range(8):
                put32(m, x, y, (176, 47, 0))
        put32(m, 4, 1, (45, 45, 45))
        scan_setup(m, vi, 3 | (mode << 8) | vi_mod.DEDITHER, x_scale=0x400)
        assert tuple(vi.line_pixels(8, 1 << 10)[12:15]) == (48, 40, 32)
