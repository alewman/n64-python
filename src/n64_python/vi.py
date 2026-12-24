# SPDX-License-Identifier: MIT
"""The VI: its registers, the line counter with fields, the interrupt, and scan-out with its
filters (M3; M1 kept the registers and a progressive line counter only).

Sources, by tag:

- DOC n64brew: Video Interface, Video DAC, Clock Timing (pinned revisions in
  ``scripts/pinned_wiki.json``, CC BY-SA 4.0, facts only, tier 3): the registers and their
  bits, the counter's values in progressive and interlaced modes, V_INTR's rule and its
  odd-field erratum, the scale registers' 2.10 format and the accumulated offsets, the
  errata of X_SCALE, Y_SCALE and REPLICATE, the filters' purposes.
- DOC US 5,742,277, "Antialiasing of silhouette edges" (Gossett and Van Hook, Silicon
  Graphics, filed 1995, granted 1998; read from the USPTO's image PDF, facts only): the
  VI's anti-aliasing (the six-neighbour checkerboard of its FIG. 11, partially covered
  neighbours rejected, the penultimate maximum and minimum per component, the background
  estimated as max(fg, pmax) + min(fg, pmin) - fg (claim 7), the output
  cvg * fg + (1 - cvg) * bg (claim 6)) and the divot filter (the median of three adjacent
  pixels on or next to a silhouette edge, never in fully covered regions). A design
  document of the RCP's designers (tier 2): that the console does exactly this is
  HYPOTHESIS until a console picture judges it.
- HYPOTHESIS, each named where it is used: every bit-level choice no document gives (the
  fractions' widths, rounding, the 16-bit channel expansion, dedither's arithmetic, the
  gamma dither's generator, the erratum's garbage). The gamma curve's input width and
  rounding, and the dither's width: OBSERVED (ares, 2026-12-13: ``_gamma_table``).

Time: board time is in half-PClocks (187.5 M per second); the VI runs on VCLK (NTSC
48.681818 MHz = 535500000 / 11 per second: DOC, X1 x 17 / 5), so one board unit is
357 / 1375 VCLK, exactly. A line lasts H_TOTAL + 1 VCLK (DOC: H_TOTAL counts quarter
pixels, 4 VCLK per pixel). The leap registers lengthen one line per field when LEAP_x is
above H_TOTAL (DOC); that line is the field's second (DOC: "the second scanline of
vsync"), with the five-field pattern of LEAP (DOC); a LEAP_x below H_TOTAL has "undesired
side effects" and is ignored here (HYPOTHESIS).

The counter (DOC): V_TOTAL + 1 half-lines; bit 0 of V_TOTAL set means progressive, every
field (V_TOTAL + 1) / 2 lines, FIELD constant (0 here); clear means interlaced, the even
field one line longer, FIELD alternating. V_CURRENT = 2 x line + FIELD, changing at the
start of hsync (the line's start here). The counter starts at line 0 of field 0 when the
VI is turned on (TYPE from 0) and holds 0 while TYPE is 0 (DOC; the start: HYPOTHESIS).

The interrupt (DOC): progressive, when V_INTR[9:1] equals V_CURRENT[9:1]; interlaced with
V_INTR bit 0 set, the same; with bit 0 clear, at V_INTR in the even field and one line
early, V_INTR - 1, in the odd field, so that V_INTR = 0 also fires on the even field's
last line. Never while TYPE is 0. Raised at the line's start (``update``); writing
V_CURRENT clears it.

Scan-out (``render`` on): each active line is drawn when it starts, from the registers as
they are then (so ORIGIN, WIDTH, X_SCALE and Y_SCALE changes between lines take effect:
DOC), V_VIDEO latched at the field's start (DOC: mid-frame changes are ignored). The
picture is the active area, H_END - H_START screen pixels by (V_END - V_START) / 2 lines,
RGB, 8 bits per channel (the DAC takes 7: DOC, Video DAC; which 7 is HYPOTHESIS, so the
board keeps 8; with gamma on, the curve's 7-bit result is shown doubled, OBSERVED:
``_gamma_table``). Per line: the accumulated Y offset starts at Y_OFFSET on the field's first
active line and grows by Y_SCALE each line (DOC); the frame-buffer row is its integer
part, the next row its neighbour for resampling; X starts at X_OFFSET and grows by
X_SCALE per screen pixel (DOC). The filters run on frame-buffer pixels before the
resampler, then gamma on the result (HYPOTHESIS: the order; the patent puts AA and divot
before display).
"""

from __future__ import annotations

from math import isqrt

from .mi import VI as MI_VI

CTRL, ORIGIN, WIDTH, V_INTR, V_CURRENT, BURST, V_TOTAL, H_TOTAL = range(8)
H_TOTAL_LEAP, H_VIDEO, V_VIDEO, V_BURST, X_SCALE, Y_SCALE, TEST_ADDR, STAGED_DATA = range(8, 16)

#: Writable bits of each register (DOC: Video Interface, each register's table).
MASKS = (
    0x0001FBFF,  # CTRL: bit 10 and 17-31 undefined
    0x00FFFFFF,  # ORIGIN
    0x00000FFF,  # WIDTH
    0x000003FF,  # V_INTR
    0x000003FF,  # V_CURRENT (read side; a write clears the interrupt)
    0x3FFFFFFF,  # BURST
    0x000003FF,  # V_TOTAL
    0x001F0FFF,  # H_TOTAL with LEAP
    0x0FFF0FFF,  # H_TOTAL_LEAP
    0x03FF03FF,  # H_VIDEO
    0x03FF03FF,  # V_VIDEO
    0x03FF03FF,  # V_BURST
    0x0FFF0FFF,  # X_SCALE
    0x0FFF0FFF,  # Y_SCALE (bits 26-27 hold state, ignored in display: DOC)
    0x0000007F,  # TEST_ADDR
    0xFFFFFFFF,  # STAGED_DATA
)
#: Power-on values (DOC: V_INTR 0x3FF, BURST's HSYNC_WIDTH 1, H_TOTAL 0x7FF).
RESET = {V_INTR: 0x3FF, BURST: 0x01, H_TOTAL: 0x7FF}

# VI_CTRL bits (DOC)
TYPE_MASK = 3
GAMMA_DITHER = 1 << 2
GAMMA = 1 << 3
DIVOT = 1 << 4
DEDITHER = 1 << 16
AA_SHIFT = 8
AA_ALWAYS, AA_NEEDED, RESAMPLE, REPLICATE = 0, 1, 2, 3

#: Board units to VCLK: 535500000 / 11 VCLK per second over 187.5 M units per second.
VCLK_NUM, VCLK_DEN = 357, 1375

#: The fetch budget per line, as the largest X_SCALE that stays correct over 640 screen
#: pixels (DOC: "higher than 0x800 (32bpp) or 0xE00 (16bpp) ... exceeding the number of
#: VI fetches allocated per scanline"): pixels past it are garbage. That the budget is a
#: pixel count per line, and the garbage 0: HYPOTHESIS.
FETCH_LIMIT = {2: 0xE00, 3: 0x800}

#: Screen pixels left black at the start of every active line, H_START on. DOC (n64brew,
#: Video Interface, VI_H_VIDEO): "The screen remains blanked for several pixels afterwards,
#: while the VI loads values from RAM for filtering, even if AA_MODE is set to REPLICATE".
#: The count, 8, and that the X position still advances under them (the picture is not
#: shifted): OBSERVED (ares v148, paraLLEl-RDP's VI; Mario Kart 64, Star Fox 64 and
#: vi_probe.py's buffers, all at H_VIDEO 108-748), 2026-12-13. Whether the
#: count depends on H_START, X_SCALE or the AA mode is not known (a console capture would
#: settle it). ares also leaves the last 7 pixels before H_END black; DOC calls H_END "the
#: first black pixel", so the board shows them (decisions.md, 2026-12-13).
LEFT_BLANK = 8


def _expand16(pixel: int) -> tuple[int, int, int]:
    """A 5/5/5 pixel's channels as 8-bit values, c << 3 (HYPOTHESIS: as the RDP's blender
    reads 16-bit memory, rdp/pipeline.py; dedither restores the low bits)."""
    return ((pixel >> 11) & 31) << 3, ((pixel >> 6) & 31) << 3, ((pixel >> 1) & 31) << 3


#: The gamma dither's noise: 6 bits under each channel's 8 (OBSERVED, below).
GAMMA_DITHER_BITS = 6


def _gamma_table() -> list[int]:
    """The gamma curve, indexed by a 14-bit input: the channel's 8 bits above 6 bits of
    the gamma dither's noise (0 without the dither). DOC (n64brew, Video Interface,
    GAMMA_ENABLE): "square roots the linear color space". The square root is taken of the
    14 bits, isqrt(c << 6 | n), a 7-bit result, and shown doubled (its low bit 0): the
    Video DAC takes 7 bits per channel (DOC, n64brew Video DAC). The width of the input,
    the floor and the doubling: OBSERVED (ares v148, paraLLEl-RDP's VI; vi_probe.py
    --ramp, 2026-12-13: every level 0-255 identical with VI_CTRL 0x330B, and with the
    dither, 0x330F, each level's outputs are exactly the set isqrt(c << 6 | n) << 1 gives
    over n 0-63, in its proportions). Replaced isqrt(255 c) on 8 bits (M3, HYPOTHESIS),
    which gave Star Fox 64's near-black noise only 0, 15 and 22 (decisions.md,
    2026-12-13). A console capture of a dark ramp would judge it against hardware."""
    return [isqrt(i) << 1 for i in range(256 << GAMMA_DITHER_BITS)]


GAMMA_TABLE = _gamma_table()


class VI:
    def __init__(self, mi, rdram=None) -> None:
        self.mi = mi
        self.rdram = rdram
        self.regs = [0] * 16
        for number, value in RESET.items():
            self.regs[number] = value
        self.render = False  # scan-out off by default: CPU-only runs pay nothing for it
        self.on = False
        self.line_start = 0  # VCLK count, from ``epoch``, at the current line's start
        self.line = 0
        self.field = 0
        self.fields_seen = 0
        self.epoch = 0
        self.next_event = 1 << 62  # board time of the next line start (machine.py)
        self.wake = lambda when: None  # the board's scheduler (machine.py)
        self.picture: list[bytes] = []  # the field being drawn
        self.last_picture: tuple[int, int, list[bytes]] | None = None  # the last whole field
        self.frames = 0
        self._latched_v_video = 0
        self._y_acc = None
        self._noise = 0x1234567  # gamma dither's generator (HYPOTHESIS, below)

    # -- time ------------------------------------------------------------------------

    def _vclk(self, now: int) -> int:
        return (now - self.epoch) * VCLK_NUM // VCLK_DEN

    def _time_of(self, vclk: int) -> int:
        """The first board time at which ``_vclk`` reaches ``vclk``."""
        return self.epoch + -(-vclk * VCLK_DEN // VCLK_NUM)

    def interlaced(self) -> bool:
        return not self.regs[V_TOTAL] & 1

    def lines_in_field(self, field: int) -> int:
        half_lines = (self.regs[V_TOTAL] & 0x3FF) + 1
        if half_lines & 1 == 0:  # progressive
            return max(half_lines // 2, 1)
        return max((half_lines + 1) // 2 if field == 0 else half_lines // 2, 1)

    def _line_length(self) -> int:
        length = (self.regs[H_TOTAL] & 0xFFF) + 1
        if self.line == 1:
            leap = (self.regs[H_TOTAL] >> 16) & 31
            pick = (leap >> (self.fields_seen % 5)) & 1
            alt = (self.regs[H_TOTAL_LEAP] >> (0 if pick else 16)) & 0xFFF
            if alt + 1 > length:
                length = alt + 1
        return length

    def v_current(self) -> int:
        if not self.on:
            return 0
        field = self.field if self.interlaced() else 0
        return (self.line * 2 + field) & 0x3FF

    def _interrupt_here(self) -> bool:
        intr = self.regs[V_INTR] & 0x3FF
        current = self.v_current()
        if not self.interlaced() or intr & 1:
            return (current >> 1) == (intr >> 1)
        if self.field == 0:
            if current == intr:
                return True
            # V_INTR = 0: the odd field's early match lands on the even field's last line
            return intr == 0 and self.line == self.lines_in_field(0) - 1
        return current == intr - 1

    def update(self, now: int) -> None:
        """Bring the counter to ``now``, one line start at a time."""
        if not self.on:
            return
        vclk = self._vclk(now)
        length = self._line_length()
        while vclk >= self.line_start + length:
            self.line_start += length
            self.line += 1
            if self.line >= self.lines_in_field(self.field):
                self._end_field()
                self.line = 0
                self.fields_seen += 1
                if self.interlaced():
                    self.field ^= 1
            self._line_started()
            length = self._line_length()
        self.next_event = self._time_of(self.line_start + length)
        self.wake(self.next_event)

    def _line_started(self) -> None:
        if self.line == 0:
            self._latched_v_video = self.regs[V_VIDEO]
            self._y_acc = None
            self.picture = []
        if self._interrupt_here():
            self.mi.raise_(MI_VI)
        if self.render:
            self._scan_line()

    def _end_field(self) -> None:
        if self.render:
            v_start, v_end = (self._latched_v_video >> 16) & 0x3FF, self._latched_v_video & 0x3FF
            h_start = (self.regs[H_VIDEO] >> 16) & 0x3FF
            h_end = self.regs[H_VIDEO] & 0x3FF
            height = max((v_end - v_start) // 2, 0)
            rows = self.picture[:height]
            # as wide as its widest line: H_VIDEO may have changed since they were drawn
            width = max((len(row) // 3 for row in rows), default=max(h_end - h_start, 0))
            rows = [row.ljust(3 * width, b"\0") for row in rows]
            rows += [bytes(3 * width)] * (height - len(rows))
            self.last_picture = (width, height, rows)
        self.frames += 1

    def _start(self, now: int) -> None:
        self.on = True
        self.epoch = now
        self.line_start = 0
        self.line = 0
        self.field = 0
        self.fields_seen = 0
        self._line_started()
        self.next_event = self._time_of(self._line_length())
        self.wake(self.next_event)

    # -- registers -------------------------------------------------------------------

    def read(self, offset: int, now: int) -> int:
        number = (offset >> 2) & 0xF
        self.update(now)
        if number == V_CURRENT:
            return self.v_current()
        return self.regs[number]

    def write(self, offset: int, value: int, now: int) -> None:
        number = (offset >> 2) & 0xF
        self.update(now)
        if number == V_CURRENT:
            self.mi.lower(MI_VI)  # DOC: writing anything clears the VI interrupt
            return
        self.regs[number] = value & MASKS[number]
        if number == CTRL:
            on = bool(self.regs[CTRL] & TYPE_MASK)
            if on and not self.on:
                self._start(now)
            elif not on:
                self.on = False
                self.next_event = 1 << 62
        elif self.on and number in (H_TOTAL, V_TOTAL):
            if self.line >= self.lines_in_field(self.field):
                self.line = self.lines_in_field(self.field) - 1  # HYPOTHESIS
            self.next_event = self._time_of(self.line_start + self._line_length())
            self.wake(self.next_event)

    # -- scan-out --------------------------------------------------------------------

    def _scan_line(self) -> None:
        v_video = self._latched_v_video
        v_start, v_end = (v_video >> 16) & 0x3FF, v_video & 0x3FF
        half_line = self.line * 2
        if not v_start <= half_line < v_end:
            return
        regs = self.regs
        h_start, h_end = (regs[H_VIDEO] >> 16) & 0x3FF, regs[H_VIDEO] & 0x3FF
        out_width = max(h_end - h_start, 0)
        y_scale = regs[Y_SCALE] & 0xFFF
        if y_scale > 0xC00:
            y_scale = 3 * (0x1000 - y_scale)  # DOC erratum ("a glitchy variation of"; the glitch is not modelled)
        if self._y_acc is None:
            self._y_acc = (regs[Y_SCALE] >> 16) & 0x3FF  # Y_OFFSET, 0.10 (DOC)
        y_acc = self._y_acc
        self._y_acc = y_acc + y_scale
        line = self.line_pixels(out_width, y_acc)
        if out_width > LEFT_BLANK:
            # the first screen pixels after H_START stay black while the X position
            # advances under them (see LEFT_BLANK)
            line = bytes(3 * LEFT_BLANK) + line[3 * LEFT_BLANK :]
        self.picture.append(line)

    def line_pixels(self, out_width: int, y_acc: int) -> bytes:
        """One screen line of ``out_width`` pixels from the frame buffer at the accumulated
        Y offset ``y_acc`` (2.10 fixed point, before this line's step)."""
        regs = self.regs
        ctrl = regs[CTRL]
        kind = ctrl & TYPE_MASK
        if kind not in (2, 3) or out_width == 0 or self.rdram is None:
            return bytes(3 * out_width)
        aa_mode = (ctrl >> AA_SHIFT) & 3
        width = regs[WIDTH] & 0xFFF
        origin = regs[ORIGIN] & 0xFFFFFF
        x_scale = regs[X_SCALE] & 0xFFF
        x_offset = (regs[X_SCALE] >> 16) & 0xFFF
        h_start = (regs[H_VIDEO] >> 16) & 0x3FF
        row = y_acc >> 10
        y_frac = (y_acc >> 5) & 31  # 5 bits of the fraction (HYPOTHESIS)
        last_x = (x_offset + (out_width - 1) * x_scale) >> 10
        span = last_x + 3
        filtered = {}

        def source_row(r: int) -> list[tuple[int, int, int]]:
            if r not in filtered:
                filtered[r] = self._filtered_row(origin, width, kind, r, span, aa_mode, ctrl)
            return filtered[r]

        top = source_row(row)
        bottom = source_row(row + 1) if aa_mode != REPLICATE else top
        budget = (out_width * FETCH_LIMIT[kind]) >> 10
        bug = aa_mode == REPLICATE and kind == 2 and x_scale <= 0x200 and h_start < 128
        gamma = ctrl & GAMMA
        dither = ctrl & GAMMA_DITHER
        out = bytearray(3 * out_width)
        x_acc = x_offset
        for x in range(out_width):
            sx = x_acc >> 10
            x_acc += x_scale
            if sx >= budget:
                continue  # past the line's fetches: garbage (DOC erratum; 0: HYPOTHESIS)
            if bug:
                # DOC erratum: the first 64 pixels of the line, then 64 of garbage, repeated
                # (the garbage as 0, and the 64 counted in frame-buffer pixels: HYPOTHESIS)
                if (sx >> 6) & 1:
                    continue
                sx &= 63
            if aa_mode == REPLICATE:
                r, g, b = top[sx]
            else:
                xf = ((x_acc - x_scale) >> 5) & 31
                a, c = top[sx], top[sx + 1]
                d, e = bottom[sx], bottom[sx + 1]
                r = _lerp2(a[0], c[0], d[0], e[0], xf, y_frac)
                g = _lerp2(a[1], c[1], d[1], e[1], xf, y_frac)
                b = _lerp2(a[2], c[2], d[2], e[2], xf, y_frac)
            if gamma:
                r, g, b = r << GAMMA_DITHER_BITS, g << GAMMA_DITHER_BITS, b << GAMMA_DITHER_BITS
                if dither:
                    # DOC: "randomized noise ... in the least significant bits". OBSERVED
                    # (ares, vi_probe.py --ramp 0x330F): 6 bits under the 8, uniform, drawn
                    # apart for each channel (a grey's channels agree no more often than
                    # chance). The generator is HYPOTHESIS: no two draw alike, so the dots
                    # cannot match ares's one for one, only in their proportions.
                    noise = self._noise
                    noise = (noise * 1103515245 + 12345) & 0x7FFFFFFF
                    r |= noise >> 25
                    noise = (noise * 1103515245 + 12345) & 0x7FFFFFFF
                    g |= noise >> 25
                    noise = (noise * 1103515245 + 12345) & 0x7FFFFFFF
                    b |= noise >> 25
                    self._noise = noise
                r, g, b = GAMMA_TABLE[r], GAMMA_TABLE[g], GAMMA_TABLE[b]
            out[3 * x] = r
            out[3 * x + 1] = g
            out[3 * x + 2] = b
        return bytes(out)

    def _fetch_row(self, origin: int, width: int, kind: int, row: int, span: int):
        """(colours, coverages) of ``span`` frame-buffer pixels of ``row``."""
        rdram = self.rdram
        colours, cvgs = [], []
        if kind == 3:
            base = origin + 4 * width * row
            raw = _dump_wrapped(rdram, base, 4 * span)
            for x in range(span):
                colours.append((raw[4 * x], raw[4 * x + 1], raw[4 * x + 2]))
                cvgs.append(raw[4 * x + 3] >> 5)  # the alpha's top 3 bits (DOC; as rdp/)
        else:
            base = origin + 2 * width * row
            raw = _dump_wrapped(rdram, base, 2 * span)
            hidden = rdram.read_hidden
            for x in range(span):
                pixel = (raw[2 * x] << 8) | raw[2 * x + 1]
                a = (base + 2 * x) & 0xFFFFFF
                colours.append(_expand16(pixel))
                # the alpha bit over the two 9th bits, the even byte's above the odd's
                # (HYPOTHESIS, as rdp/pipeline.py reads it)
                cvgs.append(((pixel & 1) << 2) | (hidden(a) << 1) | hidden(a + 1))
        return colours, cvgs

    def _filtered_row(self, origin, width, kind, row, span, aa_mode, ctrl):
        """A frame-buffer row after the per-pixel filters: AA on partially covered pixels
        (AA modes 0 and 1), dedither on fully covered ones (CTRL bit 16), then divot (bit 4,
        AA modes 0 and 1). RESAMPLE "operates as if everything is covered" (DOC): no AA,
        no divot; REPLICATE neither AA nor resampling (DOC), dedither allowed.

        Dedither in AA modes 1 (AA_NEEDED) and 2 (RESAMPLE): DOC says the filter needs
        AA_ALWAYS or REPLICATE, "the image becomes corrupted by vertical streaks" otherwise
        (a libdragon issue's photographs; no capture held). It runs here as in the other
        modes, with the lines above and below: OBSERVED (ares v148, validation/vi_probe.py
        --ctrl 0x10103 and 0x10203, 2026-12-18: 147,886 and 147,884 of 147,888 dots equal,
        where leaving it off, as this board did until then, matched 44,441 and 28).
        The streaks are not modelled (HYPOTHESIS: the extra lines these modes do not
        fetch; a console capture would settle what the filter reads instead)."""
        colours, cvgs = self._fetch_row(origin, width, kind, row, span)
        aa = aa_mode in (AA_ALWAYS, AA_NEEDED)
        dedither = ctrl & DEDITHER
        if not aa and not dedither:
            return colours
        above = below = None
        if aa or dedither:
            # the line above the first is the memory before VI_ORIGIN, fetched like any
            # other (OBSERVED: ares reads it there, a probe's row 0 beside its own code;
            # 24-bit wrap: HYPOTHESIS, as VI_ORIGIN's width)
            above = self._fetch_row(origin, width, kind, row - 1, span)
            below = self._fetch_row(origin, width, kind, row + 1, span)
        result = list(colours)
        for x in range(span):
            cvg = cvgs[x]
            if aa and cvg < 7:
                result[x] = _antialias(x, colours, cvgs, above, below, cvg)
            elif dedither and (cvg == 7 or not aa):
                result[x] = _dedither(x, colours, above, below)
        if aa and ctrl & DIVOT:
            divoted = list(result)
            for x in range(1, span - 1):
                if cvgs[x - 1] < 7 or cvgs[x] < 7 or cvgs[x + 1] < 7:
                    divoted[x] = tuple(
                        sorted((result[x - 1][c], result[x][c], result[x + 1][c]))[1]
                        for c in range(3)
                    )
            result = divoted
        return result

    # -- what the host sees -------------------------------------------------------------

    def picture_rgb(self) -> tuple[int, int, list[bytes]] | None:
        """The last whole field drawn (``render`` must be on): (width, height, RGB rows)."""
        return self.last_picture


def _dump_wrapped(rdram, base: int, length: int) -> bytes:
    """``length`` bytes from ``base`` in the VI's 24-bit address space, wrapping at 16 MiB
    (HYPOTHESIS, as VI_ORIGIN's width: reached only by the line above a buffer at the
    bottom of memory)."""
    base &= 0xFFFFFF
    first = min(length, 0x1000000 - base)
    raw = rdram.dump(base, first)
    return raw + rdram.dump(0, length - first) if first < length else raw


def _lerp2(a: int, b: int, c: int, d: int, xf: int, yf: int) -> int:
    """Bilinear between four pixels with 5-bit fractions (HYPOTHESIS: the widths and the
    rounding; the resampler's existence and its 2.10 steps are DOC)."""
    top = a * (32 - xf) + b * xf
    bottom = c * (32 - xf) + d * xf
    return (top * (32 - yf) + bottom * yf + 512) >> 10


def _antialias(x, colours, cvgs, above, below, cvg):
    """US 5,742,277 (DOC, tier 2): the six neighbours of FIG. 11 at (x - 1, y - 1),
    (x + 1, y - 1), (x - 2, y), (x + 2, y), (x - 1, y + 1), (x + 1, y + 1); the partially
    covered rejected; per component the penultimate maximum and minimum; the background
    max(fg, pmax) + min(fg, pmin) - fg; the output fg + (bg - fg) x (1 - coverage).

    The arithmetic the patent leaves open, OBSERVED (ares v148 @ 0aafd85, via
    ares-n64-detector 0.1.0; tier 5) by black-box probes, 2026-12-09 (status.md "M6, fifth
    sitting"; validation/vi_probe.py and krom's CoverageTest, every dot of both identical
    to ares after this rule): the coverage value c means (c + 1) / 8 covered (7 full); the
    weight (7 - c) / 8 rounded to nearest, ((bg - fg) x (7 - c) + 4) >> 3 (rounding down
    left 828 of CoverageTest's 7,931 edge pixels 1 off); fewer than two fully covered
    neighbours leave the pixel as it is (one neighbour's own value as the background left
    728 pixels far off); with two or more, "penultimate" taken literally, the second
    smallest and second largest of the sorted values, so with exactly two the two swap
    (their own minimum and maximum left 2,542 of 44,229 of a random probe's edge pixels
    apart). That the console does this is HYPOTHESIS until a console picture judges it;
    MAME 0.285 agrees with ares on CoverageTest (status.md, M4c)."""
    neighbours = []
    span = len(colours)
    for row, dx in ((above, -1), (above, 1), (None, -2), (None, 2), (below, -1), (below, 1)):
        nx = x + dx
        if not 0 <= nx < span:
            continue
        if row is None:
            if cvgs[nx] == 7:
                neighbours.append(colours[nx])
        elif row[1][nx] == 7:
            neighbours.append(row[0][nx])
    fg = colours[x]
    if len(neighbours) < 2:
        return fg
    out = []
    for c in range(3):
        values = sorted(n[c] for n in neighbours)
        pmin, pmax = values[1], values[-2]  # with two values these swap (OBSERVED, above)
        f = fg[c]
        bg = max(f, pmax) + min(f, pmin) - f
        value = f + (((bg - f) * (7 - cvg) + 4) >> 3)
        out.append(min(max(value, 0), 255))
    return tuple(out)


def _dedither(x, colours, above, below):
    """Dedither on a fully covered pixel: "looks at the 8 neighbors around each pixel and
    performs an error correction" (DOC). Per component, on 5-bit values (an 8-bit
    component's top five bits): the centre c restored as 8c plus the count of neighbours
    above c less the count below (so a magic-square dither of a flat colour c + f, f in
    eighths, comes back as 8c + 8f), clamped to 0-255; the neighbours' coverage is not
    looked at. HYPOTHESIS for 16-bit buffers until 2026-12-09; then OBSERVED (ares v148 @
    0aafd85, via ares-n64-detector 0.1.0) on a 32-bit probe: every one of 102,303 fully
    covered pixels identical, where the 8-bit comparison used until then matched 60
    (validation/vi_probe.py --ctrl 0x10003; status.md "M6, fifth sitting")."""
    span = len(colours)
    centre = colours[x]
    out = []
    for c in range(3):
        value = centre[c] >> 3
        high = low = 0
        for row in (above, None, below):
            for dx in (-1, 0, 1):
                nx = x + dx
                if (row is None and dx == 0) or not 0 <= nx < span:
                    continue
                n = (row[0] if row is not None else colours)[nx][c] >> 3
                if n > value:
                    high += 1
                elif n < value:
                    low += 1
        out.append(min(max((value << 3) + high - low, 0), 255))
    return tuple(out)


__all__ = ["VI"]
