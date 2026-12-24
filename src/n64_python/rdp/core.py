# SPDX-License-Identifier: MIT
"""The RDP's command processor (M4a): command words in, RDRAM transactions out, SYNC_FULL
out (the DP interrupt's source). The front end that fetches the words (DPC registers, the
RDRAM/XBUS DMA) is interface.py.

Sources: n64brew "Reality Display Processor/Commands" and "/Pipeline" (pinned revisions,
CC BY-SA 4.0, facts only, tier 3) are the document; every rule below is tagged. Where
n64brew is silent, a few facts were read from parallel-rdp (MIT, Copyright (c) 2020
Themaister, tier 5: a detector, its notice in NOTICE.md) and are tagged OBSERVED with the
file and line; they are fidelity to that implementation, not to a console.

What M4a builds (validation.md, M4):

- every command's length (``command_length``), the no-op opcodes, the sync stalls as data
  (timing.py);
- the state: colour, depth and texture images, scissor, other modes (stored whole), the
  colour registers, combine, keys, convert, primitive depth, eight tile descriptors;
- TMEM (4 KB, loads wrap): LOAD_BLOCK (2048 texels at most; the odd-line 32-bit word swap
  by the u1.11 dxt counter), LOAD_TILE (odd lines swapped), LOAD_TLUT (each entry stored
  four times);
- FILL rectangles (any colour-image size but 4-bit, 64 bits a step) and COPY texture
  rectangles, plain and flipped, with or without a TLUT; FILL rectangle in COPY mode and
  texture rectangle in FILL mode as the Commands page says.

What M4b adds (era3-47; docs/rdp.md, "M4b as built"): the eight triangle commands and every
rectangle in 1- and 2-cycle mode through the pipeline (pipeline.py: raster.py, texture.py,
pixel.py), FILL-mode triangles; the state snapshots the pipeline's pixels carry and the
unsynced-attribute corruption (``_unsynced``); the core's time (``now``) placing pixels
among the commands that follow them.

What M4c adds (docs/rdp.md, "M4c as built"): COPY-mode triangles (``_copy_triangle``), the
FILL- and COPY-mode triangle span (raster.copy_spans), the non-left-major FILL triangle's
deadlock (a hang), chroma key (pipeline.py), and the RDP's time as the DPC registers show
it (interface.py). Not built: the span buffers.
"""

from __future__ import annotations

from . import raster, timing
from .pipeline import Pipeline, PipeState

TMEM_BYTES = 4096

# cycle_type (Set Other Modes bits 53-52, DOC)
ONE_CYCLE, TWO_CYCLE, COPY, FILL = 0, 1, 2, 3

# othermode bits (DOC)
TLUT_EN = 1 << 47
TLUT_TYPE = 1 << 46
DITHER_ALPHA_EN = 1 << 1
ALPHA_COMPARE_EN = 1 << 0

#: LOAD_BLOCK's limit (DOC: "Only 2048 texels of any size can be loaded at once, loads
#: configured to read more than 2048 texels will fail resulting in nothing being written")
LOAD_BLOCK_MAX = 2048


def command_length(opcode: int) -> int:
    """Words (64-bit) a command takes (DOC: Commands): a triangle is 4 words, plus 8 with
    shade (opcode bit 2), 8 with texture (bit 1), 2 with Z (bit 0); the two texture
    rectangles are 2; everything else, the no-ops included, is 1."""
    if 0x08 <= opcode <= 0x0F:
        return 4 + (8 if opcode & 4 else 0) + (8 if opcode & 2 else 0) + (2 if opcode & 1 else 0)
    if opcode in (0x24, 0x25):
        return 2
    return 1


#: DOC: 0x00-0x07, 0x10-0x23 and 0x31 are no-ops ("TOVERIFY ... appear to behave as no-ops
#: and take only 1 cycle")
NOOPS = frozenset([*range(0x00, 0x08), *range(0x10, 0x24), 0x31])


def _s16(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


class Image:
    """A colour or texture image (Set Color Image / Set Texture Image, DOC): format, size
    (0-3: 4, 8, 16, 32 bits), width in pixels (the field + 1), RDRAM address (24 bits)."""

    __slots__ = ("fmt", "size", "width", "addr")

    def __init__(self) -> None:
        self.fmt = self.size = 0
        self.width = 1
        self.addr = 0

    def set(self, w: int) -> None:
        self.fmt = (w >> 53) & 7
        self.size = (w >> 51) & 3
        self.width = ((w >> 32) & 0x3FF) + 1
        self.addr = w & 0xFFFFFF


class Tile:
    """A tile descriptor (Set Tile and Set Tile Size, DOC)."""

    __slots__ = (
        "fmt", "size", "line", "addr", "palette", "clamp_t", "mirror_t", "mask_t", "shift_t",
        "clamp_s", "mirror_s", "mask_s", "shift_s", "sl", "tl", "sh", "th",
    )  # fmt: skip

    def __init__(self) -> None:
        self.fmt = self.size = self.line = self.addr = self.palette = 0
        self.clamp_t = self.mirror_t = self.mask_t = self.shift_t = 0
        self.clamp_s = self.mirror_s = self.mask_s = self.shift_s = 0
        self.sl = self.tl = self.sh = self.th = 0

    def set(self, w: int) -> None:
        self.fmt = (w >> 53) & 7
        self.size = (w >> 51) & 3
        self.line = (w >> 41) & 0x1FF  # TMEM words a row
        self.addr = (w >> 32) & 0x1FF  # TMEM word address
        self.palette = (w >> 20) & 0xF
        self.clamp_t, self.mirror_t = (w >> 19) & 1, (w >> 18) & 1
        self.mask_t, self.shift_t = (w >> 14) & 0xF, (w >> 10) & 0xF
        self.clamp_s, self.mirror_s = (w >> 9) & 1, (w >> 8) & 1
        self.mask_s, self.shift_s = (w >> 4) & 0xF, w & 0xF

    def set_size(self, sl: int, tl: int, sh: int, th: int) -> None:
        self.sl, self.tl, self.sh, self.th = sl, tl, sh, th

    def copy(self) -> Tile:
        new = Tile()
        for name in Tile.__slots__:
            setattr(new, name, getattr(self, name))
        return new


def _shift(coord: int, shift: int) -> int:
    """The tile's coordinate shift (DOC: Set Tile: 1-10 shift right, 11-15 shift left by
    16 - shift)."""
    if shift == 0:
        return coord
    if shift <= 10:
        return coord >> shift
    return coord << (16 - shift)


def _wrap(coord: int, mask: int, mirror: int) -> int:
    """Mask and mirror (DOC: Set Tile: mask keeps that many bits of the integer
    coordinate, 0 keeps all; mirror flips the axis when the bit above the mask is set).
    Copy mode never clamps (DOC: Pipeline, Copy)."""
    if mask:
        if mirror and (coord >> mask) & 1:
            coord = ~coord
        coord &= (1 << mask) - 1
    return coord


class RDPCore:
    """The command processor. ``read(addr, size)`` and ``write(addr, size, value)`` are
    its RDRAM port (24-bit physical addresses, 1-8 bytes inside one 64-bit word, big-
    endian values); ``sync_full()`` is its SYNC_FULL pin (the front end raises the DP
    interrupt through the MI)."""

    def __init__(self, read, write, sync_full, read_hidden=None, write_hidden=None) -> None:
        self.read = read
        self.write = write
        self.sync_full = sync_full
        # the 9th bits (coverage, dz) of RDRAM bytes (rdram.py), when the port has them
        self.read_hidden = read_hidden or (lambda addr: 0)
        self.write_hidden = write_hidden or (lambda addr, bit: None)
        self.tmem = bytearray(TMEM_BYTES)
        self.tiles = [Tile() for _ in range(8)]
        self.color_image = Image()
        self.texture_image = Image()
        self.depth_addr = 0
        self.other_modes = 0  # stored whole (DOC: Set Other Modes)
        self.scissor = (0, 0, 0, 0, 0, 0)  # xh, yh, xl, yl (u10.2), field, odd
        self.fill_color = 0
        self.blend_color = 0
        # the pipeline's colours, combine, keys, convert, primitive depth (M4b: pipeline.py)
        self.fog_color = self.prim_color = self.env_color = 0
        self.combine = self.key_gb = self.key_r = self.convert = self.prim_depth = 0
        self.words: list[int] = []  # the command being assembled (the FIFO's head)
        self.need = 0
        self.cycles = 0  # the table's cycles for every command done (timing.py)
        self.tmem_cycles = 0
        self.hung: str | None = None
        self.log: list | None = None  # ("w", addr, size, value) RDRAM writes, when a list
        self.now = 0  # RCP cycles of work so far (timing.py: places pixels among commands)
        self._snap: PipeState | None = None
        self.pipeline = Pipeline(self)

    # -- command words in ------------------------------------------------------------------

    def push(self, word: int) -> None:
        """One 64-bit command word, in order. A command runs when its last word arrives:
        a command cut by DPC_END waits for the rest (DOC: Interface, incremental transfers
        continue the same stream)."""
        if self.hung:
            return
        words = self.words
        if not words:
            self.need = command_length((word >> 56) & 0x3F)
        words.append(word)
        if len(words) == self.need:
            self.words = []
            self.execute(words)

    def execute(self, words: list[int]) -> None:
        w = words[0]
        op = (w >> 56) & 0x3F
        cost = timing.COMMAND
        pipe = self.pipeline
        if pipe.pending:
            pipe.settle()
            if 0x24 <= op <= 0x3F:
                self._unsynced(op, w)
        if 0x2A <= op <= 0x3F:
            self._snap = None  # a state change: the next primitive takes a new snapshot
        if op in NOOPS:
            pass
        elif op <= 0x0F:
            cost += self.triangle(op, words)
        elif op in (0x24, 0x25):
            cost += self.texture_rectangle(w, words[1], flip=op == 0x25)
        elif op in timing.SYNC_STALL:
            cost = timing.SYNC_STALL[op]
            if op == 0x29:
                pipe.settle(everything=True)
                self.cycles += cost
                self.now += cost
                self.sync_full()
                return
        elif op == 0x2A:
            self.key_gb = w & 0xFFFFFFFFFFFFFF
        elif op == 0x2B:
            self.key_r = w & 0xFFFFFFF
        elif op == 0x2C:
            self.convert = w & 0x3FFFFFFFFFFFFF
        elif op == 0x2D:
            self.scissor = (
                (w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 12) & 0xFFF, w & 0xFFF,
                (w >> 25) & 1, (w >> 24) & 1,
            )  # fmt: skip
        elif op == 0x2E:
            self.prim_depth = w & 0xFFFFFFFF
        elif op == 0x2F:
            self.other_modes = w & 0x00FFFFFFFFFFFFFF
        elif op == 0x30:
            cost += self.load_tlut(w)
        elif op == 0x32:
            tile = self.tiles[(w >> 24) & 7]
            tile.set_size((w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 12) & 0xFFF, w & 0xFFF)
        elif op == 0x33:
            cost += self.load_block(w)
        elif op == 0x34:
            cost += self.load_tile(w)
        elif op == 0x35:
            self.tiles[(w >> 24) & 7].set(w)
        elif op == 0x36:
            cost += self.fill_rectangle(w)
        elif op == 0x37:
            self.fill_color = w & 0xFFFFFFFF
        elif op == 0x38:
            self.fog_color = w & 0xFFFFFFFF
        elif op == 0x39:
            self.blend_color = w & 0xFFFFFFFF
        elif op == 0x3A:
            self.prim_color = w & 0xFFFFFFFFFFFF
        elif op == 0x3B:
            self.env_color = w & 0xFFFFFFFF
        elif op == 0x3C:
            self.combine = w & 0x00FFFFFFFFFFFFFF
        elif op == 0x3D:
            self.texture_image.set(w)
        elif op == 0x3E:
            self.depth_addr = w & 0xFFFFFF
        elif op == 0x3F:
            self.color_image.set(w)
        self.cycles += cost
        self.now += cost

    def drain(self) -> None:
        """The command FIFO ran dry: the pipeline finishes what it holds (HYPOTHESIS: with
        no time between transfers, a later transfer's unsynced change no longer reaches
        these pixels)."""
        self.pipeline.settle(everything=True)

    # -- 1- and 2-cycle mode (M4b) ----------------------------------------------------------

    def snapshot(self) -> PipeState:
        """The attributes as a primitive enqueued now sees them (pipeline.py)."""
        if self._snap is None:
            st = PipeState()
            st.modes, st.combine = self.other_modes, self.combine
            st.prim, st.env, st.blend, st.fog = (
                self.prim_color,
                self.env_color,
                self.blend_color,
                self.fog_color,
            )
            st.key_gb, st.key_r, st.convert = self.key_gb, self.key_r, self.convert
            st.tiles = tuple(t.copy() for t in self.tiles)
            ci = self.color_image
            # the 1- and 2-cycle modes' pixels start on their own size: address bit 0 dropped
            # for a 16-bit image, bits 1-0 for a 32-bit one (OBSERVED: ares,
            # rdp_image_probe.py --start; DOC asks for 64-byte alignment and says no more)
            start = ci.addr & ~((1 << ci.size >> 1) - 1) if ci.size else ci.addr
            st.image = (ci.fmt, ci.size, ci.width, start)
            st.depth_addr, st.prim_depth, st.fill = (
                self.depth_addr & ~1,  # as the image's (OBSERVED: ares, the probe's depth family)
                self.prim_depth,
                self.fill_color,
            )
            st._dec = None
            self._snap = st
        return self._snap

    def _unsynced(self, op: int, w: int) -> None:
        """A command changing an attribute while pixels are still in the pipeline (no sync
        since, or not enough cycles): the corruption table (timing.CORRUPTION, DOC)."""
        pipe = self.pipeline
        two = self.cycle_type == TWO_CYCLE
        if op == 0x2F:
            new = w & 0x00FFFFFFFFFFFFFF
            changed = new ^ self.other_modes
            for name, mask in timing.OTHERMODE_FIELDS.items():
                if changed & mask:
                    pipe.corrupt(
                        name, two, lambda s, m=mask: s.copy(modes=(s.modes & ~m) | (new & m))
                    )
        elif op == 0x3C:
            pipe.corrupt("combiner", two, lambda s: s.copy(combine=w & 0x00FFFFFFFFFFFFFF))
        elif op == 0x3B:
            pipe.corrupt("combiner", two, lambda s: s.copy(env=w & 0xFFFFFFFF))
        elif op == 0x38:
            pipe.corrupt("blender", two, lambda s: s.copy(fog=w & 0xFFFFFFFF))
        elif op == 0x39:
            pipe.corrupt("blender", two, lambda s: s.copy(blend=w & 0xFFFFFFFF))
        elif op == 0x2A:
            pipe.corrupt("key", two, lambda s: s.copy(key_gb=w & 0xFFFFFFFFFFFFFF))
        elif op == 0x2B:
            pipe.corrupt("key", two, lambda s: s.copy(key_r=w & 0xFFFFFFF))
        elif op == 0x2C:
            pipe.corrupt("convert", two, lambda s: s.copy(convert=w & 0x3FFFFFFFFFFFFF))
        elif op == 0x35:
            index = (w >> 24) & 7

            def set_tile(s: PipeState) -> PipeState:
                tiles = list(s.tiles)
                t = tiles[index].copy()
                t.set(w)  # everything but the tile's size (DOC: size needs no sync)
                tiles[index] = t
                return s.copy(tiles=tuple(tiles))

            pipe.corrupt("tile", two, set_tile)
        if op in (0x30, 0x33, 0x34) or (
            op in (0x24, 0x25, 0x36) and self.cycle_type in (COPY, FILL)
        ):
            # TMEM loads, and FILL and COPY rectangles, write by paths of their own: the
            # pipeline's pixels land first (HYPOTHESIS: the program synced, as it must)
            pipe.settle(everything=True)

    def triangle(self, op: int, words: list[int]) -> int:
        """A triangle (0x08-0x0F, DOC): the edges, then shade (8 words), texture (8), Z (2)
        as its opcode's bits say. FILL mode writes the fill colour over its spans; COPY-
        mode triangles copy texels (M4c, ``_copy_triangle``)."""
        mode = self.cycle_type
        setup = raster.decode_edges(words, skip_xfrac=False)
        attr = raster.Attributes()
        k = 4
        shade, tex, z = bool(op & 4), bool(op & 2), bool(op & 1)
        if shade:
            raster.decode_shade(attr, words[k : k + 8])
            k += 8
        if tex:
            raster.decode_texture(attr, words[k : k + 8])
            k += 8
        if z:
            raster.decode_depth(attr, words[k : k + 2])
        if mode == FILL and not setup.lmajor:
            # DOC (Fill Triangle): "In FILL mode, rendering a triangle primitive with the
            # left-major flag unset has a high likelihood of deadlocking the RDP": modelled
            # as the hang, every time (HYPOTHESIS: "high likelihood"; the observable state of
            # a crashed RDP as for FILL to a 4-bit image)
            self.hung = "FILL-mode triangle not left-major (DOC: likely deadlocks the RDP)"
            return 0
        if mode == COPY:
            return self._copy_triangle(setup, attr if tex else None)
        return self.pipeline.draw(
            setup, attr, shade, tex, z, self.snapshot(), self.scissor, fill_mode=mode == FILL
        )

    def _copy_triangle(self, setup, attr) -> int:
        """A triangle in COPY mode (M4c; DOC: Pipeline, Copy: "Texture coordinates are
        interpolated for each pixel", texels written 64 bits a step, no filtering or
        clamping, a TLUT and the alpha compare as for COPY rectangles).

        OBSERVED (black box: parallel-rdp-standalone run as a program, its source unread;
        docs/rdp.md "M4c"): the pixels are raster.copy_spans' (the floors of the edges,
        both ends inclusive, as FILL-mode triangles); S and T start at the major edge
        stepped down the line, V + dV/de * n with no correction for the edge's fraction,
        plus three quarters of (dV/de - dV/dy) on lines where the major edge leans away
        from the span (as 1-cycle mode's ``off`` lines, raster.line_start); they advance by
        dS/dx and dT/dx once per 64-bit step, not per pixel (subtracted when the span is
        walked right to left), the steps counted from the line's first pixel and each
        pixel adding its lane (0-3 for a 16-bit image, in walking order) to S, as a texture
        rectangle's dsdx is per step (DOC: Texture Rectangle). Without texture
        coefficients S = T = 0. The texel, TLUT and alpha compare are the COPY
        rectangles' (``_copy_texel``)."""
        self.pipeline.settle(everything=True)
        image = self.color_image
        lines = raster.copy_spans(setup, self.scissor)
        if not lines:
            return 0
        if image.size == 3:  # COPY to a 32-bit image writes nothing (as rectangles)
            return sum(abs(ln.last - ln.first) // 4 + 2 for ln in lines)
        tile = self.tiles[setup.tile]
        modes = self.other_modes
        tlut = bool(modes & TLUT_EN)
        compare = bool(modes & ALPHA_COMPARE_EN)
        size = image.size
        lanes = 4 if size == 2 else 8 if size == 1 else 16
        bpp = 2 if size == 2 else 1
        threshold = self.blend_color & 0xFF
        off = setup.dxh < 0 if setup.lmajor else setup.dxh > 0
        cycles = 0
        for line in lines:
            if attr is not None:
                (sv, dsdx, dsde, dsdy), (tv, dtdx, dtde, dtdy) = attr.stw[0], attr.stw[1]
                s0 = sv + dsde * line.n
                t0 = tv + dtde * line.n
                if off:
                    s0 += (192 * ((dsde >> 9) - (dsdy >> 9))) << 1
                    t0 += (192 * ((dtde >> 9) - (dtdy >> 9))) << 1
            else:
                s0 = t0 = dsdx = dtdx = 0
            row = image.addr + line.y * image.width * bpp
            count = abs(line.last - line.first) + 1
            cycles += (count + lanes - 1) // lanes + timing.DEAD_PIXELS_PER_LINE
            for i in range(count):
                x = line.first + i * line.step
                step, lane = divmod(i, lanes)
                s = (s0 + dsdx * step * line.step) >> 16  # s10.21 to s10.5
                t = (t0 + dtdx * step * line.step) >> 16
                if size == 0:
                    if not compare:
                        self._put(image.addr + ((line.y * image.width + x) >> 1), 1, 0)
                    continue
                texel = self._copy_texel(tile, s, t, lane, size, tlut)
                if size == 2:
                    if compare and not texel & 1:
                        continue
                    self._put(row + 2 * x, 2, texel)
                else:
                    if compare and texel < threshold:
                        continue
                    self._put(row + x, 1, texel)
        return cycles

    def _rectangle_1_2(self, xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip) -> int:
        """A rectangle in 1- or 2-cycle mode: a left-major triangle, the lower-right edges
        exclusive (DOC: Texture Rectangle; raster.rectangle)."""
        setup, attr = raster.rectangle(xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip, False)
        return self.pipeline.draw(
            setup, attr, False, True, False, self.snapshot(), self.scissor, fill_mode=False
        )

    @property
    def cycle_type(self) -> int:
        return (self.other_modes >> 52) & 3

    # -- RDRAM port helpers ------------------------------------------------------------------

    def _read_bytes(self, addr: int, length: int) -> bytes:
        """``length`` bytes from RDRAM at ``addr``, fetched as aligned 64-bit words."""
        out = bytearray()
        base = addr & ~7
        end = addr + length
        read = self.read
        while base < end:
            out += read(base & 0xFFFFFF, 8).to_bytes(8, "big")
            base += 8
        start = addr & 7
        return bytes(out[start : start + length])

    def _put(self, addr: int, size: int, value: int) -> None:
        addr &= 0xFFFFFF
        self.write(addr, size, value)
        if self.log is not None:
            self.log.append(("w", addr, size, value))

    # -- clipping (FILL and COPY) ------------------------------------------------------------

    def _rows_and_columns(self, xh: int, yh: int, xl: int, yl: int):
        """The rectangle's pixels in FILL and COPY mode, clipped by the scissor:
        (y0, x0, rows, xa, xb, lines above the scissor). DOC: in FILL and COPY mode the
        rectangle's fractional bits are ignored and its lower-right bounds are inclusive
        (Texture Rectangle; Fill Rectangle says upper-left rounded down, lower-right
        rounded up: the same for whole pixels); the scissor is inclusive on the right and
        exclusive on the lower edge in these modes (Set Scissor, Hazards), and cannot be
        turned off; field mode keeps the even or odd lines (DOC).

        Fractional edges (HYPOTHESIS; OBSERVED as parallel-rdp's output in black-box probes,
        docs/rdp.md "M4a as built"; n64brew lists FILL-mode scissoring as not understood).
        Lines: the quarter lines [max(yh, syh), min(yl | 3, syl)) (the rectangle's last line
        taken whole but its last quarter line exclusive, the scissor's lower edge
        exclusive) and the lines holding them: a scissor's lower edge of 20.25 keeps line
        20, a rectangle from 10.75 to 10.0 draws nothing. Columns: nothing when max(xh,
        sxh) > xl or xh >= sxl (in quarter pixels: the second test is strict); otherwise
        the pixels from max(xh, sxh) to min(xl, sxl), by their integer parts."""
        sxh, syh, sxl, syl, field, odd = self.scissor
        x0, y0 = xh >> 2, yh >> 2
        qx0 = max(xh, sxh)
        qy0, qy1 = max(yh, syh), min(yl | 3, syl)
        xa, xb = (qx0 >> 2, min(xl, sxl) >> 2) if qx0 <= xl and xh < sxl else (1, 0)
        top, bottom = (qy0 >> 2, ((qy1 - 1) >> 2) + 1) if qy0 < qy1 else (0, 0)
        rows = [y for y in range(top, bottom) if not field or (y & 1) == odd]
        above = max(0, min((yl >> 2) + 1, syh >> 2) - y0)
        return y0, x0, rows, xa, xb, above

    # -- FILL --------------------------------------------------------------------------------

    def fill_rectangle(self, w: int) -> int:
        """Fill Rectangle (0x36): xl 55:44, yl 43:32, xh 23:12, yh 11:0, u10.2 (DOC)."""
        mode = self.cycle_type
        xl, yl, xh, yh = (w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 12) & 0xFFF, w & 0xFFF
        if mode == FILL:
            return self._fill(xh, yh, xl, yl)
        if mode == COPY:
            # DOC (TOVERIFY on the wiki): "behaves like texture rectangle with all texture
            # attributes (tile, s, t, dsdx, dtdy) set to 0"
            return self._copy(xh, yh, xl, yl, 0, 0, 0, 0, 0, flip=False)
        return self._rectangle_1_2(xh, yh, xl, yl, 0, 0, 0, 0, 0, False)

    def _fill(self, xh: int, yh: int, xl: int, yl: int) -> int:
        """FILL mode: the fill colour register written verbatim, its byte ``address & 3`` at
        each byte (DOC: Set Fill Color: 32-bit one colour, 16-bit the upper half for even
        pixels and the lower for odd, 8-bit four values repeating every four pixels), one
        64-bit word of the colour image a cycle (DOC: Pipeline, Fill). A 4-bit colour image
        crashes the RDP (DOC: Set Color Image, Hazards): modelled as a hang, nothing more
        processed (the observable state of a crashed RDP is HYPOTHESIS)."""
        image = self.color_image
        if image.size == 0:
            self.hung = "FILL to a 4-bit colour image (DOC: crashes the RDP)"
            return 0
        bpp = 1 << (image.size - 1)  # bytes a pixel: 1, 2, 4
        y0, x0, rows, xa, xb, above = self._rows_and_columns(xh, yh, xl, yl)
        cycles = above * timing.LINE_ABOVE_SCISSOR
        if xa > xb:
            return cycles
        color = self.fill_color.to_bytes(4, "big")
        stride = image.width * bpp
        for y in rows:
            start = image.addr + y * stride + xa * bpp
            end = image.addr + y * stride + (xb + 1) * bpp  # exclusive
            a = start
            while a < end:  # one write per 64-bit word of the span: "64 bits a step"
                stop = min((a & ~7) + 8, end)
                n = stop - a
                value = 0
                for b in range(a, stop):
                    value = (value << 8) | color[b & 3]
                self._put(a, n, value)
                cycles += timing.FILL_WORD
                a = stop
        return cycles

    # -- COPY --------------------------------------------------------------------------------

    def texture_rectangle(self, w0: int, w1: int, flip: bool) -> int:
        """Texture Rectangle (0x24) and its flipped form (0x25) (DOC): xl 55:44, yl 43:32,
        tile 26:24, xh 23:12, yh 11:0 (u10.2); s 63:48 and t 47:32 (s10.5), dsdx 31:16
        and dtdy 15:0 (s5.10). In FILL mode it is a Fill Rectangle (DOC)."""
        mode = self.cycle_type
        xl, yl, xh, yh = (w0 >> 44) & 0xFFF, (w0 >> 32) & 0xFFF, (w0 >> 12) & 0xFFF, w0 & 0xFFF
        if mode == FILL:
            return self._fill(xh, yh, xl, yl)
        tile = (w0 >> 24) & 7
        s, t = _s16(w1 >> 48), _s16(w1 >> 32)
        dsdx, dtdy = _s16(w1 >> 16), _s16(w1)
        if mode != COPY:
            return self._rectangle_1_2(xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip)
        return self._copy(xh, yh, xl, yl, tile, s, t, dsdx, dtdy, flip)

    def _copy(self, xh, yh, xl, yl, tile_index, s, t, dsdx, dtdy, flip) -> int:
        """COPY mode (DOC: Pipeline, Copy; Texture Rectangle): texels go from TMEM to the
        colour image 64 bits a step, no filtering, no clamping; the tile's shift, then the
        subtraction of its upper-left corner, then mirror and mask; a TLUT if enabled;
        alpha compare by the colour image's size.

        Stepping (DOC: Texture Rectangle: "dsdx ... should be set such that it steps 64-bits
        worth of texels at a time, for example for a 16-bit color image it should be set
        to 4.0"): s advances by dsdx once a step of N pixels (N = 4 for a 16-bit colour
        image, 8 for an 8-bit one) and the step's pixels take the texels s, s + 1, ...
        s + N - 1 (the lane); t advances by dtdy once a line. The flipped form exchanges
        the axes: s advances by dsdx a line, t by dtdy a step (OBSERVED: parallel-rdp
        rdp_device.cpp:806-809 sets dtdx from dtdy and dsdy from dsdx for 0x25; the lane
        is still added to s, parallel-rdp shaders/texture.h:416). Attributes are stepped
        from the rectangle's own upper-left pixel, not from the scissor's edge
        (HYPOTHESIS; DOC that lines above the scissor cost a cycle each to advance them).

        The colour image: 16-bit takes the 16-bit texel (or TLUT entry) as it is; 8-bit
        takes an 8-bit texel; 4-bit writes zeros (DOC: Set Color Image: "4-bit modes only
        write 0s"); 32-bit: COPY is unavailable (DOC) and nothing is written
        (HYPOTHESIS for the observable)."""
        image = self.color_image
        y0, x0, rows, xa, xb, above = self._rows_and_columns(xh, yh, xl, yl)
        cycles = above * timing.LINE_ABOVE_SCISSOR
        if xa > xb or image.size == 3:
            return cycles
        tile = self.tiles[tile_index]
        modes = self.other_modes
        tlut = bool(modes & TLUT_EN)
        compare = bool(modes & ALPHA_COMPARE_EN)
        size = image.size
        lanes = 4 if size == 2 else 8 if size == 1 else 16
        bpp = 2 if size == 2 else 1
        threshold = self.blend_color & 0xFF  # 8-bit alpha compare (DOC); the random
        # threshold of dither_alpha_en is not modelled (HYPOTHESIS: the blend alpha)
        steps_first = (xa - x0) // lanes
        steps_last = (xb - x0) // lanes
        for y in rows:
            dy = y - y0
            row = image.addr + y * image.width * bpp
            cycles += (steps_last - steps_first + 1) * timing.COPY_STEP
            if size == 0:  # 4-bit colour image: zero bytes over the span (DOC)
                if not compare:  # alpha compare always fails on 4-bit images (DOC)
                    rowb = image.addr + (y * image.width >> 1)
                    for b in range(rowb + (xa >> 1), rowb + (xb >> 1) + 1):
                        self._put(b, 1, 0)
                continue
            for x in range(xa, xb + 1):
                dx = x - x0
                step, lane = divmod(dx, lanes)
                if flip:
                    s_fx = (s << 5) + dsdx * dy
                    t_fx = (t << 5) + dtdy * step
                else:
                    s_fx = (s << 5) + dsdx * step
                    t_fx = (t << 5) + dtdy * dy
                texel = self._copy_texel(tile, s_fx >> 5, t_fx >> 5, lane, size, tlut)
                if size == 2:
                    if compare and not texel & 1:  # DOC: the alpha bit (LSB)
                        continue
                    self._put(row + 2 * x, 2, texel)
                else:
                    if compare and texel < threshold:  # DOC: texel >= threshold passes
                        continue
                    self._put(row + x, 1, texel)
        return cycles

    def _copy_texel(self, tile: Tile, s105: int, t105: int, lane: int, dest: int, tlut: bool):
        """The texel COPY mode writes for one pixel. ``s105``/``t105`` are s10.5.

        TMEM addressing (DOC: Set Tile: ``address`` and ``line`` in 64-bit TMEM words;
        texels packed by their size): byte = address * 8 + t * line * 8 + s * bits / 8,
        4 KB wrapping (DOC: loads wrap; sampling's wrap HYPOTHESIS). Odd lines were stored
        with their 32-bit words swapped (DOC: Load Block: "For texture sampling reasons odd
        lines must have their 32-bit words swapped"), so a texel on an odd line is read with
        its byte address XOR 4 (OBSERVED: parallel-rdp shaders/texture.h:416,
        ``nibble_offset ^= (t & 1u) * 8u``).

        TLUT (DOC: Set Other Modes tlut_en, Load TLUT, Pipeline Copy): the index comes from
        low TMEM (the 4-bit tile's palette as its upper nibble, DOC: Set Tile ``palette``;
        8-bit and larger tiles: the byte at the texel, HYPOTHESIS for 16- and 32-bit
        tiles); the entry is the 16-bit word at 0x800 + index * 8 + lane * 2: each entry is
        stored four times (DOC) and each of the step's four pixels reads its own copy
        (OBSERVED: parallel-rdp shaders/texture.h:438-443, ``samp <<= 2; samp +=
        s_offset; ... (samp | 0x400)``, in 16-bit units). An 8-bit colour image with a TLUT
        takes the entry's upper byte (HYPOTHESIS).

        Without a TLUT, a 16-bit colour image takes the 16-bit word holding the texel (a 4-
        or 8-bit tile into a 16-bit image is not a valid COPY, DOC: Set Color Image; its
        result here is HYPOTHESIS); an 8-bit image takes an 8-bit tile's byte, a 4-bit
        tile's nibble times 0x11 (HYPOTHESIS), a 16-bit tile's upper byte (HYPOTHESIS)."""
        s = _shift(s105, tile.shift_s) - (tile.sl << 3)
        t = _shift(t105, tile.shift_t) - (tile.tl << 3)
        si = _wrap((s >> 5) + lane, tile.mask_s, tile.mirror_s)
        ti = _wrap(t >> 5, tile.mask_t, tile.mirror_t)
        size = tile.size
        tmem = self.tmem
        base = tile.addr * 8 + ti * tile.line * 8
        swap = 4 if ti & 1 else 0
        if size == 3:  # 32-bit: the RG half in low TMEM (OBSERVED, load_tile)
            bits_offset = si * 16
        else:
            bits_offset = si << (size + 2)
        addr = base + (bits_offset >> 3)
        if tlut:
            byte = tmem[(addr ^ swap) & 0x7FF]
            if size == 0:
                nibble = (byte >> 4) if not bits_offset & 4 else byte & 0xF
                index = (tile.palette << 4) | nibble
            else:
                index = byte
            entry = 0x800 + index * 8 + (lane & 3) * 2
            value = (tmem[entry & 0xFFF] << 8) | tmem[(entry + 1) & 0xFFF]
            return value if dest == 2 else value >> 8
        if dest == 2:
            a = ((addr ^ swap) & (0x7FF if size == 3 else 0xFFF)) & ~1
            return (tmem[a] << 8) | tmem[a + 1]
        byte = tmem[(addr ^ swap) & 0xFFF]
        if size == 0:
            nibble = (byte >> 4) if not bits_offset & 4 else byte & 0xF
            return nibble * 0x11
        return byte

    # -- loads -------------------------------------------------------------------------------

    def _tmem_put(self, addr: int, data: bytes, swap: int) -> None:
        tmem = self.tmem
        for i, b in enumerate(data):
            tmem[((addr + i) ^ swap) & 0xFFF] = b

    def load_block(self, w: int) -> int:
        """Load Block (0x33) (DOC): sl 55:44, tl 43:32 (u12.0), tile 26:24, sh 23:12, dxt
        11:0 (u1.11). ``sh - sl + 1`` texels (the lower-right is inclusive: libdragon
        include/rdpq.h ``rdpq_load_block_fx`` writes num_texels - 1, Unlicense) from the
        texture image at (sl, tl), contiguous, into TMEM at the tile's address, one 64-bit
        word at a time; more than 2048 texels write nothing (DOC). For each word an
        internal counter, a u1.11 value, is incremented by dxt; while it holds a value of
        one or more the word belongs to an odd line and its two 32-bit halves are swapped
        (DOC); the counter's integer part is the line (the first word of the block is on
        line 0, HYPOTHESIS for whether the increment comes before or after the word). The
        tile's ``line`` is added to the TMEM address once a line (HYPOTHESIS; OBSERVED:
        parallel-rdp shaders/tmem_update.comp:153-155 solves ``Y = t * stride + X``;
        libdragon calls it texels skipped between lines). The tile's size becomes (sl, tl,
        sh, dxt) (DOC). 32-bit texels are split, red-green to low TMEM and blue-alpha to
        high TMEM (OBSERVED: parallel-rdp tmem_update.comp:121, "In 32bpp upload mode we
        read 64 bits and split the result over the lower and upper TMEM")."""
        sl, tl, idx = (w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 24) & 7
        sh, dxt = (w >> 12) & 0xFFF, w & 0xFFF
        tile = self.tiles[idx]
        tile.set_size(sl, tl, sh, dxt)
        count = sh - sl + 1
        if count <= 0 or count > LOAD_BLOCK_MAX:
            return 0
        image = self.texture_image
        bits = 4 << image.size
        src = image.addr + ((tl * image.width + sl) * bits >> 3)
        words = (count * bits + 63) >> 6
        data = self._read_bytes(src, words * 8)
        counter = 0
        for k in range(words):
            word = data[8 * k : 8 * k + 8]
            line = counter >> 11
            swap = 4 if line & 1 else 0
            dst = ((tile.addr + k + line * tile.line) & 0x1FF) * 8
            if image.size == 3:
                low = word[0:2] + word[4:6]
                high = word[2:4] + word[6:8]
                half = (tile.addr * 8 + (k + line * tile.line) * 4) & 0x7FF
                self._tmem_put_32(half, low, high, swap)
            else:
                self._tmem_put(dst, word, swap)
            counter += dxt
        self.tmem_cycles += words * timing.LOAD_WORD
        return words * timing.LOAD_WORD

    def _tmem_put_32(self, half: int, low: bytes, high: bytes, swap: int) -> None:
        tmem = self.tmem
        for i in range(len(low)):
            a = ((half + i) ^ swap) & 0x7FF
            tmem[a] = low[i]
            tmem[a | 0x800] = high[i]

    def load_tile(self, w: int) -> int:
        """Load Tile (0x34) (DOC): sl, tl, sh, th u10.2, tile 26:24. The rectangle (sl, tl)
        to (sh, th) of the texture image (inclusive: libdragon ``rdpq_load_tile_fx`` writes
        s1 - 4, t1 - 4) goes line by line to TMEM at the tile's address, ``line`` words a
        line (padding transparent, DOC); lines are numbered from 0 at tl and odd lines are
        stored with their 32-bit words swapped (DOC: Load Tile has "no issues with word-
        swapping": it swaps them itself, as sampling expects). 32-bit texels are split as in
        Load Block (OBSERVED). The tile's size becomes (sl, tl, sh, th) (DOC). Only the
        texels' bytes are written; the padding to the next TMEM word is left
        (HYPOTHESIS)."""
        sl, tl, idx = (w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 24) & 7
        sh, th = (w >> 12) & 0xFFF, w & 0xFFF
        tile = self.tiles[idx]
        tile.set_size(sl, tl, sh, th)
        s0, t0, s1, t1 = sl >> 2, tl >> 2, sh >> 2, th >> 2
        if s1 < s0 or t1 < t0:
            return 0
        image = self.texture_image
        bits = 4 << image.size
        texels = s1 - s0 + 1
        cycles = 0
        for line in range(t1 - t0 + 1):
            src = image.addr + (((t0 + line) * image.width + s0) * bits >> 3)
            swap = 4 if line & 1 else 0
            if image.size == 3:
                data = self._read_bytes(src, texels * 4)
                low = b"".join(data[4 * i : 4 * i + 2] for i in range(texels))
                high = b"".join(data[4 * i + 2 : 4 * i + 4] for i in range(texels))
                half = (tile.addr * 8 + line * tile.line * 8) & 0x7FF
                self._tmem_put_32(half, low, high, swap)
                cycles += (texels * 4 + 7) >> 3
            else:
                length = (texels * bits + 7) >> 3
                data = self._read_bytes(src, length)
                self._tmem_put(tile.addr * 8 + line * tile.line * 8, data, swap)
                cycles += (length + 7) >> 3
        self.tmem_cycles += cycles * timing.LOAD_WORD
        return cycles * timing.LOAD_WORD

    def load_tlut(self, w: int) -> int:
        """Load TLUT (0x30) (DOC): sl, tl, sh, th u10.2, tile 26:24. Entries sl to sh
        (16-bit, from the texture image's line tl) go to TMEM at the tile's address, each
        quadrupled: entry i fills the 64-bit word at address + i (DOC: "every texel loaded
        from RDRAM is quadrupled and placed adjacently in TMEM"). Lines after tl, if th >
        tl, continue in TMEM after the first (HYPOTHESIS). The tile's size becomes (sl,
        tl, sh, th) (DOC)."""
        sl, tl, idx = (w >> 44) & 0xFFF, (w >> 32) & 0xFFF, (w >> 24) & 7
        sh, th = (w >> 12) & 0xFFF, w & 0xFFF
        tile = self.tiles[idx]
        tile.set_size(sl, tl, sh, th)
        s0, t0, s1, t1 = sl >> 2, tl >> 2, sh >> 2, th >> 2
        if s1 < s0 or t1 < t0:
            return 0
        image = self.texture_image
        count = s1 - s0 + 1
        n = 0
        for line in range(t0, t1 + 1):
            data = self._read_bytes(image.addr + ((line * image.width + s0) << 1), 2 * count)
            for i in range(count):
                entry = data[2 * i : 2 * i + 2]
                self._tmem_put((tile.addr + n) * 8, entry * 4, 0)
                n += 1
        self.tmem_cycles += n * timing.TLUT_ENTRY
        return n * timing.TLUT_ENTRY


__all__ = ["COPY", "FILL", "NOOPS", "ONE_CYCLE", "RDPCore", "TWO_CYCLE", "command_length"]
