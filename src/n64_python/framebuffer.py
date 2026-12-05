# SPDX-License-Identifier: MIT
"""The frame buffer as test verdicts need it: the picture in RDRAM where the VI is pointed,
read without the VI (M1; the VI proper, with its scaling and filters, is M3).

Source: n64brew: Video Interface (pinned revision, CC BY-SA 4.0, facts only, tier 3):
VI_CTRL bits 1-0 are the type (0 blank, 2 16-bit RGBA 5551, 3 32-bit RGBA 8888), VI_ORIGIN
the frame buffer's RDRAM address (bits 23-0), VI_WIDTH its width in pixels (bits 11-0).

This is what the program drew, not what a television shows: no resampling, no AA or
dedither, no gamma. A test's verdict text drawn by the CPU (krom's tests) reads the same
either way; anything about the VI's output is M3's judge.

Also a minimal PNG writer and reader (zlib only), so verdicts can be compared with the
pictures test authors publish and kept in ignored folders for eyes.
"""

from __future__ import annotations

import struct
import zlib

CTRL, ORIGIN, WIDTH = 0, 1, 2


def frame(machine, height: int) -> tuple[int, int, list[bytes]]:
    """(width, height, rows of RGB bytes) of the frame buffer the VI registers name."""
    vi = machine.board.vi.regs
    kind = vi[CTRL] & 3
    origin = vi[ORIGIN] & 0xFFFFFF
    width = vi[WIDTH] & 0xFFF
    rdram = machine.board.rdram
    rows = []
    if kind not in (2, 3) or width == 0:
        return width, 0, rows
    bpp = 2 if kind == 2 else 4
    for y in range(height):
        raw = rdram.dump(origin + y * width * bpp, width * bpp)
        row = bytearray()
        if bpp == 4:
            for x in range(width):
                row += raw[4 * x : 4 * x + 3]
        else:
            for x in range(width):
                pixel = (raw[2 * x] << 8) | raw[2 * x + 1]
                r, g, b = (pixel >> 11) & 31, (pixel >> 6) & 31, (pixel >> 1) & 31
                row += bytes(((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2)))
        rows.append(bytes(row))
    return width, height, rows


def write_png(path, width: int, height: int, rows: list[bytes]) -> None:
    raw = b"".join(b"\0" + row for row in rows)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    with open(path, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
        handle.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        handle.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        handle.write(chunk(b"IEND", b""))


def read_png(path) -> tuple[int, int, list[bytes]]:
    """8-bit RGB, RGBA or palette PNGs, non-interlaced (what krom's pictures are): RGB rows."""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    pos, idat, palette = 8, b"", b""
    width = height = depth = colour = 0
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or colour not in (2, 3, 6) or interlace:
                raise ValueError(f"{path}: depth {depth} colour {colour} not handled")
        elif kind == b"PLTE":
            palette = body
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    bpp = {2: 3, 3: 1, 6: 4}[colour]
    stride = width * bpp
    rows, previous, p = [], bytearray(stride), 0
    for _ in range(height):
        kind, line = raw[p], bytearray(raw[p + 1 : p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = previous[x]
            c = previous[x - bpp] if x >= bpp else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                guess = a + b - c
                pa, pb, pc = abs(guess - a), abs(guess - b), abs(guess - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        previous = line
        if colour == 3:
            rows.append(b"".join(palette[3 * i : 3 * i + 3] for i in line))
        elif colour == 6:  # RGBA: the alpha is dropped (krom's pictures are opaque)
            rows.append(b"".join(line[x : x + 3] for x in range(0, stride, 4)))
        else:
            rows.append(bytes(line))
    return width, height, rows


__all__ = ["frame", "read_png", "write_png"]
