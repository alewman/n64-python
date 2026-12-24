# SPDX-License-Identifier: MIT
"""The colour image write and read of 1- and 2-cycle mode, for every format and size
(docs/rdp.md, "The colour image write").

Evidence: DOC is n64brew "Reality Display Processor/Commands" (Set Color Image: "4-bit modes
only write 0s as bytes, all 8-bit modes behave identically, 16-bit and 32-bit RGBA modes
differ from other modes"); OBSERVED is ares v148 through validation/rdp_image_probe.py (the
channel by the byte's address, the 9th bits, the non-RGBA 16-bit layout). The tests pin
those rules; no console capture stands behind the OBSERVED ones.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))
sys.path.insert(0, str(ROOT / "tests"))

from test_m4a import FB, Rig, cmd, color_image, set_scissor  # noqa: E402
from test_m4b import (  # noqa: E402
    AA,
    FORCE_BLEND,
    IMAGE_READ,
    NO_DITHER,
    PRIM_ONLY,
    SYNC_FULL,
    SYNC_PIPE,
    TWO_CYCLE,
    Z_UPDATE,
    ZB,
    blender,
    modes,
)

RGBA, YUV, CI, IA, INTENSITY = range(5)
COLOUR = 0x9A5B3CFF  # red 0x9A, green 0x5B, blue 0x3C
CVG_X_ALPHA = 1 << 12
CVG_WRAP, CVG_FULL, CVG_SAVE = 1 << 8, 2 << 8, 3 << 8
BAYER = (1 << 38) | (3 << 36)
#: IN * A + MEM * (1 - A), in 1-cycle mode's (first) selectors
OVER_MEMORY = blender(0, 0, 0, 1, 0)


def prim(colour: int) -> int:
    return cmd(0x3A, colour)


def rect(x0, y0, x1, y1) -> int:
    """Whole pixels, the right and bottom edges exclusive (1- and 2-cycle mode, DOC)."""
    return cmd(0x36, (x1 << 46) | (y1 << 34) | (x0 << 14) | (y0 << 2))


def drawn(size, fmt, addr, mode, x0=2, x1=6, colour=COLOUR, before=0x11, ninth=0) -> Rig:
    """A board whose RDP drew one rectangle, a line high, in a 16-pixel-wide image at
    ``addr`` over bytes of ``before`` whose 9th bits are all ``ninth``."""
    r = Rig()
    r.rdram.load(FB, bytes([before]) * 0x100)
    for n in range(0x100):
        r.rdram.write_hidden(FB + n, ninth)
    r.run([set_scissor(0, 0, 16 << 2, 4 << 2), color_image(size, 16, addr, fmt), cmd(0x3E, ZB),
           PRIM_ONLY, modes(mode), prim(colour), rect(x0, 0, x1, 1),
           SYNC_PIPE, SYNC_FULL])  # fmt: skip
    return r


def data(r: Rig, start: int, length: int) -> bytes:
    return r.rdram.dump(FB + start, length)


def ninths(r: Rig, start: int, length: int) -> list[int]:
    return [r.rdram.read_hidden(FB + start + n) for n in range(length)]


@pytest.mark.parametrize("cycle", [0, TWO_CYCLE])
@pytest.mark.parametrize("fmt", range(5))
def test_8_bit_red_at_even_addresses_green_at_odd(fmt, cycle):
    """DOC: all 8-bit formats behave identically. OBSERVED: the channels."""
    r = drawn(1, fmt, FB, NO_DITHER | cycle)
    assert data(r, 0, 8) == bytes.fromhex("11119a5b9a5b1111")


def test_8_bit_channel_follows_the_address_not_x():
    """OBSERVED (the rule is the address's; an odd image address shifts it against x:
    HYPOTHESIS, the probe's images start on even addresses)."""
    r = drawn(1, INTENSITY, FB + 1, NO_DITHER, x0=2, x1=5)
    assert data(r, 0, 8) == bytes.fromhex("1111115b9a5b1111")


def test_8_bit_ninth_bits():
    """OBSERVED: the odd byte's bit 0 goes to both 9th bits of its halfword; the even byte
    leaves them."""
    for ninth in (0, 1):
        r = drawn(1, INTENSITY, FB, NO_DITHER, x0=2, x1=6, ninth=ninth)
        assert ninths(r, 0, 8) == [ninth] * 2 + [1] * 4 + [ninth] * 2  # green 0x5B
        r = drawn(1, INTENSITY, FB, NO_DITHER, x0=2, x1=6, ninth=ninth, colour=0x9B5A3CFF)
        assert ninths(r, 0, 8) == [ninth] * 2 + [0] * 4 + [ninth] * 2
        r = drawn(1, INTENSITY, FB, NO_DITHER, x0=2, x1=3, ninth=ninth)
        assert data(r, 0, 4) == bytes.fromhex("11119a11")
        assert ninths(r, 0, 4) == [ninth] * 4


def test_8_bit_ninth_bits_follow_the_address_not_x():
    """OBSERVED (ares, the probe with --start 1): an image at an odd address."""
    r = drawn(1, INTENSITY, FB + 1, NO_DITHER, x0=2, x1=6)  # bytes 3-6, green 0x5B
    assert ninths(r, 0, 8) == [0, 0, 1, 1, 1, 1, 0, 0]


def test_8_bit_dither_rounds_the_whole_byte():
    """DOC: the dither cuts to 5 bits only for a 16-bit image. OBSERVED: elsewhere the byte
    goes up to the next multiple of 8 where its low three bits pass the matrix."""
    r = drawn(1, INTENSITY, FB, BAYER, x0=0, x1=8)
    # line 0 of the Bayer matrix is 0 4 1 5: red's low bits 2, green's 3
    assert data(r, 0, 8) == bytes.fromhex("a05ba05ba05ba05b")


def test_8_bit_memory_is_a_grey_with_full_coverage():
    """OBSERVED: the blender's memory colour is the byte itself in all three channels, and
    the memory's coverage reads 7 (so AA sees an edge nowhere on a full pixel)."""
    r = drawn(1, INTENSITY, FB, NO_DITHER | FORCE_BLEND | IMAGE_READ | OVER_MEMORY,
              colour=0x80408080, before=0x40)  # fmt: skip
    # alpha 0x80 >> 3 = 16: (0x80 * 16 + 0x40 * 16) >> 5, (0x40 * 16 + 0x40 * 16) >> 5
    assert data(r, 0, 8) == bytes.fromhex("4040604060404040")
    r = drawn(1, INTENSITY, FB, NO_DITHER | AA | IMAGE_READ | OVER_MEMORY,
              colour=0x80408080, before=0x40)  # fmt: skip
    assert data(r, 0, 8) == bytes.fromhex("4040804080404040")


@pytest.mark.parametrize("fmt", range(5))
def test_4_bit_writes_zero_bytes(fmt):
    """DOC: "4-bit modes only write 0s as bytes": a byte a pixel. OBSERVED: the 9th bits
    stay."""
    for ninth in (0, 1):
        r = drawn(0, fmt, FB, NO_DITHER, x0=1, x1=4, ninth=ninth)
        assert data(r, 0, 8) == bytes.fromhex("1100000011111111")
        assert ninths(r, 0, 8) == [ninth] * 8


@pytest.mark.parametrize("fmt", [YUV, CI, IA, INTENSITY])
def test_16_bit_not_rgba_is_red_and_coverage(fmt):
    """DOC: 16-bit RGBA differs from the other formats. OBSERVED: they hold red in the high
    byte, all 8 bits, and the coverage in the low byte's top three; 9th bits 0."""
    r = drawn(2, fmt, FB, NO_DITHER | CVG_FULL, ninth=1)
    assert data(r, 0, 16) == bytes.fromhex("11111111" + "9ae0" * 4 + "11111111")
    assert ninths(r, 0, 16) == [1] * 4 + [0] * 8 + [1] * 4
    # coverage 8 x 0x60 / 256 = 3, wrapped onto the full 7 of an image not read
    r = drawn(2, fmt, FB, NO_DITHER | CVG_X_ALPHA | CVG_WRAP, colour=0x9A5B3C60)
    assert data(r, 4, 2) == bytes.fromhex("9a40")
    assert drawn(2, fmt, FB, BAYER | CVG_FULL).rdram.dump(FB + 4, 4) == bytes.fromhex("a0e09ae0")


def test_16_bit_not_rgba_reads_back_red_and_coverage():
    """OBSERVED: memory's grey is the high byte, its coverage the low byte's top three."""
    r = drawn(2, IA, FB, NO_DITHER | FORCE_BLEND | IMAGE_READ | CVG_SAVE | OVER_MEMORY,
              colour=0x80408080, before=0x40)  # fmt: skip
    assert data(r, 4, 2) == bytes.fromhex("6040")  # coverage 2 kept
    r = drawn(2, IA, FB, NO_DITHER | FORCE_BLEND | IMAGE_READ | CVG_SAVE | OVER_MEMORY,
              colour=0x80408080, before=0xC7)  # fmt: skip
    # (0x80 * 16 + 0xC7 * 16) >> 5: all 8 bits of the byte; coverage 6 kept
    assert data(r, 4, 2) == bytes.fromhex("a3c0")


@pytest.mark.parametrize("fmt", range(5))
def test_32_bit_formats_write_alike(fmt):
    """OBSERVED: every 32-bit format writes the same bytes. (DOC says the RGBA modes differ
    from the others, 32-bit included: the difference is not seen in ares, and open.)"""
    r = drawn(3, fmt, FB, NO_DITHER | CVG_FULL)
    assert data(r, 8, 8) == bytes.fromhex("9a5b3ce0" * 2)


@pytest.mark.parametrize("fmt", range(5))
def test_32_bit_dither_and_ninth_bits(fmt):
    """OBSERVED: the dither rounds up to a multiple of 8 in every format; the 9th bits are
    each halfword's bit 0 (rdram.py's U18): green's, then the coverage byte's 0."""
    r = drawn(3, fmt, FB, BAYER | CVG_FULL, x0=0, x1=2, ninth=1)
    assert data(r, 0, 8) == bytes.fromhex("a06040e0" "9a5b3ce0")  # the matrix's 0, then 4
    assert ninths(r, 0, 10) == [0, 0, 0, 0, 1, 1, 0, 0, 1, 1]


@pytest.mark.parametrize("size, start", [(2, 1), (2, 2), (2, 3), (3, 1), (3, 2), (3, 3)])
@pytest.mark.parametrize("fmt", [RGBA, IA])
def test_an_images_start_drops_the_bits_below_its_pixel(fmt, size, start):
    """OBSERVED (ares, rdp_image_probe.py --start 1, 2, 3): bit 0 for a 16-bit image, bits
    1-0 for a 32-bit one, writes and reads."""
    mode = NO_DITHER | FORCE_BLEND | IMAGE_READ | CVG_SAVE | OVER_MEMORY
    even = start & ~((1 << size >> 1) - 1)
    a, b = (drawn(size, fmt, FB + s, mode, colour=0x80408080, before=0x47) for s in (start, even))
    assert data(a, 0, 40) == data(b, 0, 40) and ninths(a, 0, 40) == ninths(b, 0, 40)
    assert data(a, 0, 40) != b"\x47" * 40


@pytest.mark.parametrize("start", [1, 2, 3])
def test_a_depth_images_start_drops_bit_0(start):
    """OBSERVED (ares, rdp_image_probe.py --family depth): written and compared there."""

    def depths(at):
        r = Rig()
        r.rdram.load(FB, bytes(0x100))
        r.rdram.load(ZB, bytes(range(0x40, 0x80)) * 4)
        mode = NO_DITHER | Z_UPDATE | 1 << 4 | 1 << 2  # z_compare_en, the primitive's depth
        r.run([set_scissor(0, 0, 16 << 2, 4 << 2), color_image(2, 16, FB, RGBA), cmd(0x3E, ZB + at),
               PRIM_ONLY, modes(mode), prim(COLOUR), cmd(0x2E, 0x2800 << 16 | 1),
               rect(0, 0, 16, 1), SYNC_PIPE, SYNC_FULL])  # fmt: skip
        return r.rdram.dump(ZB, 48)

    before = (bytes(range(0x40, 0x80)) * 4)[:48]
    assert depths(start) == depths(start & ~1) != before


def test_rgba16_is_unchanged():
    r = drawn(2, RGBA, FB, NO_DITHER | CVG_FULL)
    assert data(r, 4, 2) == ((0x9A >> 3) << 11 | (0x5B >> 3) << 6 | (0x3C >> 3) << 1 | 1).to_bytes(
        2, "big"
    )


@pytest.mark.parametrize("size", [0, 1])
def test_depth_and_colour_go_together(size):
    """The depth of the pixels drawn, and no other, lands beside the colour (the fault the
    2026-12-23 review found: depth without colour)."""
    r = drawn(size, INTENSITY, FB, NO_DITHER | Z_UPDATE)
    assert [r.u16(ZB + 2 * x) != 0 for x in range(8)] == [False] * 8  # depth 0 encodes as 0
    r = Rig()
    r.rdram.load(FB, b"\x11" * 16)
    r.run([set_scissor(0, 0, 64, 16), color_image(size, 16, FB, INTENSITY), cmd(0x3E, ZB),
           PRIM_ONLY, modes(NO_DITHER | Z_UPDATE | 1 << 2), cmd(0x2E, 0x40000004), prim(COLOUR),
           rect(2, 0, 6, 1), SYNC_PIPE, SYNC_FULL])  # fmt: skip
    changed = [data(r, x, 1) != b"\x11" for x in range(8)]
    assert changed == [2 <= x < 6 for x in range(8)]
    assert [r.u16(ZB + 2 * x) != 0 for x in range(8)] == changed


# -- coverage times alpha (cvg_x_alpha): every image format's coverage

ALPHA_CVG_SELECT = 1 << 13
#: samples covered -> a rectangle inside one pixel, in quarter pixels (the 0xA5A5 checkerboard)
COVERED = {1: (1, 1), 2: (1, 4), 3: (3, 2), 4: (2, 4), 5: (3, 3), 6: (3, 4), 8: (4, 4)}


def covered(cvg: int, alpha: int, mode: int = 0) -> bytes:
    """One pixel of a 32-bit image over zeros, its coverage wrapped onto the full 7 (less 1)."""
    r = Rig()
    wide, high = COVERED[cvg]
    r.run([set_scissor(0, 0, 16 << 2, 4 << 2), color_image(3, 16, FB, RGBA), PRIM_ONLY,
           modes(NO_DITHER | AA | CVG_X_ALPHA | CVG_WRAP | mode), prim(0xFFFFFF00 | alpha),
           cmd(0x36, ((8 + wide) << 44) | (high << 32) | (8 << 12)),
           SYNC_PIPE, SYNC_FULL])  # fmt: skip
    return data(r, 8, 4)


@pytest.mark.parametrize(
    "cvg, alpha, left",
    [(5, 50, 0), (5, 51, 1), (6, 127, 2), (6, 128, 3), (8, 31, 0), (8, 32, 1),
     (8, 254, 7), (8, 255, 8), (3, 254, 2), (3, 255, 3), (1, 254, 1), (1, 251, 0)],
)  # fmt: skip
def test_coverage_times_alpha(cvg, alpha, left):
    """OBSERVED (ares, rdp_image_probe.py --family cvg: all 2,048 pairs): (coverage * alpha
    + 4) >> 8, an alpha of 255 counting as 256; none left and the pixel is not written."""
    want = b"\xff\xff\xff" + bytes([(left - 1) << 5]) if left else bytes(4)
    assert covered(cvg, alpha) == want


@pytest.mark.parametrize("cvg, alpha, level", [(8, 39, 4), (8, 40, 5), (5, 63, 4), (5, 64, 5)])
def test_coverage_times_alpha_as_the_blenders_alpha(cvg, alpha, level):
    """OBSERVED (the same sweep): with alpha_cvg_select the blender's alpha is the same product
    over 8; white over black shows its top five bits."""
    red = covered(cvg, alpha, ALPHA_CVG_SELECT | FORCE_BLEND | OVER_MEMORY)[0]
    assert red == (255 * level) >> 5
