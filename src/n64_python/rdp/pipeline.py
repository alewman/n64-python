# SPDX-License-Identifier: MIT
"""1- and 2-cycle mode (M4b, clean-room rewrite of 2026-12-07): primitives to spans, spans to
pixels, decision 4's one-pixel lags and the unsynced-attribute corruption.

Decision 4 (docs/decisions.md): the RDP is modelled pixel by pixel. A primitive is walked
into lines when its command arrives (raster.py); every pixel of a line's span, from its first
to its last covered pixel in the order the RDP walks it, enters the pipeline at a known
cycle (``RDPCore.now``: each command's cost, then a pixel's 1 or 2 cycles, then a dead cycle
a line: DOC, Pipeline, Synchronization) and carries the attribute snapshot it entered with
(``PipeState``). A command that changes an attribute without a sync rewrites that attribute
in the snapshots of the pending pixels that entered within the corruption table's count of
cycles (timing.CORRUPTION, DOC). A span is evaluated once no command can reach it, and then
as a whole, so the hazards' one-pixel lags (timing.LAG, DOC) read a neighbour's value.

The arithmetic of each stage is in raster.py, texture.py and pixel.py; this module wires
them in the order n64brew's Pipeline page gives.
"""

from __future__ import annotations

from collections import deque

from . import pixel, raster, texture, timing
from .pixel import clamp9, combine, combine_fields, sext9

ONE_CYCLE, TWO_CYCLE, COPY, FILL = 0, 1, 2, 3
RGBA = texture.RGBA  # the only format that changes a colour image's 16-bit writes


class PipeState:
    """The attributes a pixel carries through the pipeline (a snapshot taken when its
    primitive was enqueued, rewritten by unsynced changes)."""

    __slots__ = ("modes", "combine", "prim", "env", "blend", "fog", "key_gb", "key_r",
                 "convert", "tiles", "image", "depth_addr", "prim_depth", "fill",
                 "_dec")  # fmt: skip

    def __init__(self) -> None:
        self.modes = self.combine = self.prim = self.env = self.blend = self.fog = 0
        self.key_gb = self.key_r = self.convert = 0
        self.tiles = ()
        self.image = (0, 0, 1, 0)
        self.depth_addr = self.prim_depth = self.fill = 0
        self._dec = None

    def copy(self, **changes) -> PipeState:
        new = PipeState()
        for name in PipeState.__slots__:
            setattr(new, name, getattr(self, name))
        for name, value in changes.items():
            setattr(new, name, value)
        new._dec = None
        return new

    def decoded(self) -> Decoded:
        if self._dec is None:
            self._dec = Decoded(self)
        return self._dec


class Decoded:
    """A snapshot's fields as the stages read them (DOC: Set Other Modes, Set Combine, Set
    Convert, Set Key, Set Primitive Color)."""

    def __init__(self, st: PipeState) -> None:
        m = st.modes
        self.cycle = (m >> 52) & 3
        self.persp = bool(m & (1 << 51))
        self.detail = bool(m & (1 << 50))
        self.sharpen = bool(m & (1 << 49))
        self.lod_en = bool(m & (1 << 48))
        self.tlut = bool(m & (1 << 47))
        self.tlut_ia = bool(m & (1 << 46))
        self.bilinear = bool(m & (1 << 45))
        self.mid_texel = bool(m & (1 << 44))
        self.bilerp = (bool(m & (1 << 43)), bool(m & (1 << 42)))
        self.convert_one = bool(m & (1 << 41))
        self.key_en = bool(m & (1 << 40))
        self.rgb_dither = (m >> 38) & 3
        self.alpha_dither = (m >> 36) & 3
        self.bl = [((m >> (30 - 2 * c)) & 3, (m >> (26 - 2 * c)) & 3, (m >> (22 - 2 * c)) & 3,
                    (m >> (18 - 2 * c)) & 3) for c in (0, 1)]  # fmt: skip
        self.force_blend = bool(m & (1 << 14))
        self.alpha_cvg_select = bool(m & (1 << 13))
        self.cvg_x_alpha = bool(m & (1 << 12))
        self.z_mode = (m >> 10) & 3
        self.cvg_dest = (m >> 8) & 3
        self.color_on_cvg = bool(m & (1 << 7))
        self.image_read = bool(m & (1 << 6))
        self.z_update = bool(m & (1 << 5))
        self.z_compare = bool(m & (1 << 4))
        self.aa = bool(m & (1 << 3))
        self.z_source_prim = bool(m & (1 << 2))
        self.dither_alpha = bool(m & (1 << 1))
        self.alpha_compare = bool(m & 1)
        self.cc = [combine_fields(st.combine, 0), combine_fields(st.combine, 1)]
        p, e = st.prim, st.env
        self.prim = [(p >> 24) & 0xFF, (p >> 16) & 0xFF, (p >> 8) & 0xFF, p & 0xFF]
        self.prim_lod_frac = (p >> 32) & 0xFF
        self.min_level = (p >> 40) & 0xFF
        self.env = [(e >> 24) & 0xFF, (e >> 16) & 0xFF, (e >> 8) & 0xFF, e & 0xFF]
        b, f = st.blend, st.fog
        self.blend = [(b >> 24) & 0xFF, (b >> 16) & 0xFF, (b >> 8) & 0xFF, b & 0xFF]
        self.fog = [(f >> 24) & 0xFF, (f >> 16) & 0xFF, (f >> 8) & 0xFF, f & 0xFF]
        cv = st.convert
        # K0-K5, 9 bits each (DOC); as combiner inputs K4 (a B input) reads as an A/B/D
        # input does and K5 (a C input) as a C input does (pixel.ext_abd, sext9)
        self.k = [sext9(cv >> (45 - 9 * i)) for i in range(6)]
        self.k4 = pixel.ext_abd((cv >> 9) & 0x1FF)
        kg, kr = st.key_gb, st.key_r
        self.key_center = [(kr >> 8) & 0xFF, (kg >> 24) & 0xFF, (kg >> 8) & 0xFF]
        self.key_scale = [kr & 0xFF, (kg >> 16) & 0xFF, kg & 0xFF]
        # the keying window's half-widths, 4.8 (DOC: Set Key R 27:16, Set Key GB 55:44, 43:32)
        self.key_width = [(kr >> 16) & 0xFFF, (kg >> 44) & 0xFFF, (kg >> 32) & 0xFFF]
        self.views = [texture.TileView(t) for t in st.tiles]
        self.image = st.image


class Span:
    """A line of a primitive waiting in the pipeline."""

    __slots__ = ("line", "states", "entry", "prim", "last_entry")


class Prim:
    """What a primitive's pixels share."""

    __slots__ = ("setup", "attr", "shade", "tex", "z", "starts")


class Pipeline:
    def __init__(self, core) -> None:
        self.core = core
        self.spans: deque[Span] = deque()
        self.smp = texture.Sampler(core.tmem)
        # the registers a lag reads before the first pixel of a span (HYPOTHESIS: they keep
        # their last value, RH#003's "garbage on the first pixel of the scanline")
        self.last_combined = [0, 0, 0, 0]
        self.last_mem = ([0, 0, 0], 7)
        self.pixels = 0  # pixels written to a colour image (a count for the runners)

    @property
    def pending(self) -> bool:
        return bool(self.spans)

    # -- enqueue ------------------------------------------------------------------------------

    def draw(self, setup, attr, shade, tex, z, snap: PipeState, scissor, fill_mode) -> int:
        """Walks a primitive and enqueues its spans; returns its cycles (timing.py)."""
        core = self.core
        if fill_mode:
            return self._fill_triangle(raster.copy_spans(setup, scissor), snap)
        lines = raster.walk(setup, scissor)
        dec = snap.decoded()
        pc = timing.PIXEL_CYCLES.get(dec.cycle, 1)
        prim = Prim()
        prim.setup, prim.attr = setup, attr
        prim.shade, prim.tex, prim.z = shade, tex, z
        t = core.now + timing.COMMAND
        above = max(0, (scissor[1] >> 2) - (setup.yh >> 2))
        t += above * timing.LINE_ABOVE_SCISSOR
        cycles = above * timing.LINE_ABOVE_SCISSOR
        for line in lines:
            span = Span()
            span.line, span.prim = line, prim
            count = abs(line.last - line.first) + 1
            span.states = [snap] * count
            span.entry = [t + i * pc for i in range(count)]
            t += (count + timing.DEAD_PIXELS_PER_LINE) * pc
            cycles += (count + timing.DEAD_PIXELS_PER_LINE) * pc
            span.last_entry = span.entry[-1]
            self.spans.append(span)
        return cycles

    def _fill_triangle(self, lines, snap: PipeState) -> int:
        """A triangle in FILL mode: the fill colour written over each line's span (DOC:
        Pipeline, Fill: no coverage, no attributes). Which pixels: raster.copy_spans, the
        floors of the edges inclusive (M4c, OBSERVED (black box): the same span as COPY-mode
        triangles; n64brew calls FILL triangles' interaction with the scissor "not properly
        understood", so the scissor's part is HYPOTHESIS)."""
        core = self.core
        fmt, size, width, addr = snap.image
        if size == 0:
            core.hung = "FILL to a 4-bit colour image (DOC: crashes the RDP)"
            return 0
        bpp = 1 << (size - 1)
        color = snap.fill.to_bytes(4, "big")
        cycles = 0
        for line in lines:
            lo, hi = min(line.first, line.last), max(line.first, line.last)
            for x in range(lo, hi + 1):
                a = addr + (line.y * width + x) * bpp
                value = 0
                for b in range(a, a + bpp):
                    value = (value << 8) | color[b & 3]
                core._put(a, bpp, value)
            cycles += hi - lo + 2
        return cycles

    # -- corruption ---------------------------------------------------------------------------

    def corrupt(self, name: str, two: bool, change) -> None:
        """An unsynced change reaching the pending pixels that entered fewer than the table's
        cycles ago (DOC: the corruption table; the window HYPOTHESIS, docs/decisions.md)."""
        count = timing.CORRUPTION.get(name, (0, 0))[1 if two else 0]
        if not count:
            return
        now = self.core.now
        cache: dict[int, PipeState] = {}
        for span in self.spans:
            if now - span.last_entry >= count:
                continue
            states = span.states
            for i, e in enumerate(span.entry):
                if now - e < count:
                    old = states[i]
                    new = cache.get(id(old))
                    if new is None:
                        new = change(old)
                        cache[id(old)] = new
                    states[i] = new

    # -- evaluation ---------------------------------------------------------------------------

    def settle(self, everything: bool = False) -> None:
        """Evaluates the spans no command can reach any more (all of them with
        ``everything``)."""
        now = self.core.now
        horizon = timing.CORRUPTION_HORIZON
        spans = self.spans
        while spans and (everything or now - spans[0].last_entry >= horizon):
            self._evaluate(spans.popleft())

    def _evaluate(self, span: Span) -> None:
        evaluate_span(self, span)


__all__ = ["PipeState", "Pipeline"]


# -- a span, pixel by pixel ----------------------------------------------------------------------


class Px:
    """One pipeline slot's inputs and results."""

    __slots__ = ("x", "st", "dec", "mask", "cvg", "shade", "z", "dzpix", "s", "t", "w", "sy",
                 "ty", "wy", "lodfrac", "tex", "out", "alpha_c0", "entry")  # fmt: skip


def _interp(prim: Prim, line, x: int, mask: int, p: Px) -> None:
    attr = prim.attr
    starts = prim.starts.get(line.y)
    if starts is None:
        starts = {}
        if attr.rgba is not None:
            starts["rgba"] = [raster.line_start(c, line) for c in attr.rgba]
        if attr.stw is not None:
            starts["stw"] = [raster.line_start(c, line) for c in attr.stw]
        if attr.z is not None:
            starts["z"] = raster.line_start(attr.z, line)
        prim.starts[line.y] = starts
    if attr.rgba is not None and prim.shade:
        p.shade = [raster.shade_channel(raster.at_pixel(c, s0, line, x, mask, "shade"))
                   for c, s0 in zip(attr.rgba, starts["rgba"])]  # fmt: skip
    else:
        p.shade = [0, 0, 0, 0]  # RH#004: HYPOTHESIS (DOC: "garbage")
    if attr.stw is not None and prim.tex:
        s, t, w = (raster.at_pixel(c, s0, line, x, mask, "st")
                   for c, s0 in zip(attr.stw, starts["stw"]))  # fmt: skip
        p.s, p.t, p.w = s >> 16, t >> 16, w >> 16
        # the pixel below, for the LOD: the values stepped by d/dy (HYPOTHESIS)
        p.sy = (s + attr.stw[0][3]) >> 16
        p.ty = (t + attr.stw[1][3]) >> 16
        p.wy = (w + attr.stw[2][3]) >> 16
    else:
        p.s = p.t = p.w = p.sy = p.ty = p.wy = 0
    if attr.z is not None and prim.z:
        p.z = raster.depth_value(raster.at_pixel(attr.z, starts["z"], line, x, mask, "z"))
        p.dzpix = raster.depth_slope(attr.z)
    else:
        p.z = 0
        p.dzpix = 0


def _texcoords(p: Px, dec: Decoded):
    s, t = p.s, p.t
    if dec.persp:
        s, t, _ = raster.perspective_divide(s, t, p.w)
    return s, t


def _sample(pipe, dec: Decoded, tile_index: int, s: int, t: int, cycle: int):
    view = dec.views[tile_index & 7]
    ss = texture.clamp_and_shift(view.clamp_s or not view.mask_s, s, view.sl, view.sh, view.shift_s)
    tt = texture.clamp_and_shift(view.clamp_t or not view.mask_t, t, view.tl, view.th, view.shift_t)
    return texture.sample(pipe.smp, view, ss, tt, tlut=dec.tlut, tlut_ia=dec.tlut_ia,
                          bilinear=dec.bilinear, mid_texel=dec.mid_texel,
                          bilerp=dec.bilerp[cycle], convert_one=dec.convert_one,
                          factors=dec.k, prev=None)  # fmt: skip


def _combiner_cycle(dec: Decoded, p: Px, cycle: int, tex0, tex1, combined):
    """One combiner cycle (DOC: Set Combine Mode's input tables). The colour registers,
    shade and texels are 0-255, ONE 256; COMBINED (the first cycle's 9-bit result, or the
    previous pixel's output) and K4/K5 are 9-bit: read by A, B and D with pixel.ext_abd and
    by C with sext9. NOISE (A's 7) is pixel.noise_input of the cycle the combiner runs: the
    slot's entry, plus one for the second of two cycles (DOC: one noise step a cycle; the
    second cycle's offset HYPOTHESIS), read as A reads any 9-bit value (pixel.ext_abd:
    HYPOTHESIS)."""
    ra, rb, rc, rd, aa, ab, ac, ad = dec.cc[cycle]
    noise = 0
    if ra == 7:
        noise = pixel.ext_abd(pixel.noise_input(p.entry + (cycle if dec.cycle == TWO_CYCLE else 0)))
    shade = p.shade
    prim, env = dec.prim, dec.env
    comb_c = [sext9(v) for v in combined]
    combined = [pixel.ext_abd(v) for v in combined]
    # texels are 9-bit after the filter's conversion step (texture.convert): read alike
    t0c, t1c = [sext9(v) for v in tex0], [sext9(v) for v in tex1]
    tex0, tex1 = [pixel.ext_abd(v) for v in tex0], [pixel.ext_abd(v) for v in tex1]
    out = [0, 0, 0, 0]
    for ch in range(3):
        common = (combined[ch], tex0[ch], tex1[ch], prim[ch], shade[ch], env[ch])
        a = common[ra] if ra < 6 else (0x100 if ra == 6 else (noise if ra == 7 else 0))
        b = common[rb] if rb < 6 else (dec.key_center[ch] if rb == 6 else
                                        (dec.k4 if rb == 7 else 0))  # fmt: skip
        if rc == 0:
            c = comb_c[ch]
        elif rc == 1:
            c = t0c[ch]
        elif rc == 2:
            c = t1c[ch]
        elif rc < 6:
            c = common[rc]
        elif rc < 16:
            c = (dec.key_scale[ch], comb_c[3], t0c[3], t1c[3], prim[3], shade[3], env[3],
                 sext9(p.lodfrac), dec.prim_lod_frac, dec.k[5])[rc - 6]  # fmt: skip
        else:
            c = 0
        d = common[rd] if rd < 6 else (0x100 if rd == 6 else 0)
        out[ch] = combine(a, b, c, d)
    alpha = (combined[3], tex0[3], tex1[3], prim[3], shade[3], env[3], 0x100, 0)
    alpha_c = (sext9(p.lodfrac), t0c[3], t1c[3], prim[3], shade[3], env[3], dec.prim_lod_frac, 0)
    out[3] = combine(alpha[aa], alpha[ab], alpha_c[ac], alpha[ad])
    return out


def chroma_key(dec: Decoded, combined) -> int:
    """The chroma key stage after the combiner's last cycle (M4c), when key_en is set.

    DOC (Set Key GB): key_alpha = clamp(Width - |Combined|, 0.0, 1.0), with the combiner
    expected to compute (X - Center) * Scale. Read here as: per colour channel, the
    combiner's signed 9-bit result (before its clamp) against that channel's 4.8 width,
    both in 1/256 units, clamped to 0-255; the pixel's alpha becomes the smallest of the
    three (HYPOTHESIS: the channels' combination, the units, and that the key alpha replaces
    the combiner's alpha for the alpha fixups, alpha compare and blender; the Pipeline page
    lists the stage as TODO). No detector: parallel-rdp shows no effect of key_en in any
    black-box probe (docs/rdp.md, "M4c as built"); no test ROM we hold keys."""
    alpha = 255
    for ch in range(3):
        k = dec.key_width[ch] - abs(sext9(combined[ch]))
        alpha = min(alpha, max(0, min(255, k)))
    return alpha


def evaluate_span(pipe: Pipeline, span: Span) -> None:
    core = pipe.core
    line, prim = span.line, span.prim
    if not hasattr(prim, "starts") or prim.starts is None:
        prim.starts = {}
    xs = list(range(line.first, line.last + line.step, line.step))
    count = len(xs)
    pxs: list[Px] = []
    for i in range(count + 1):  # one slot past the end: the lags' next pixel
        x = xs[i] if i < count else xs[-1] + line.step
        st = span.states[min(i, count - 1)]
        p = Px()
        p.x, p.st = x, st
        # the cycle the slot enters at (the noise's clock); the slot past the end the next
        p.entry = span.entry[i] if i < count else span.entry[-1] + 1
        p.dec = dec = st.decoded()
        p.mask = line.masks.get(x, 0) if i < count else 0
        p.cvg = raster.coverage(p.mask)
        p.lodfrac = 0
        _interp(prim, line, x, p.mask, p)
        pxs.append(p)
    lag = timing.LAG
    tile0 = prim.setup.tile
    # textures: each pixel's first and second texture (cycle 0's TEX0 and TEX1)
    coords = [_texcoords(p, p.dec) for p in pxs]
    max_level = prim.setup.level
    for i, p in enumerate(pxs):
        dec = p.dec
        # a primitive without texture coefficients still samples, at S = T = W = 0
        # (DOC: TEX0/TEX1 are invalid then; OBSERVED (black box): the texel the zero
        # coordinates select)
        s, t = coords[i]
        t0, t1 = tile0, tile0 + 1
        if dec.lod_en:
            nx = coords[i + 1] if i + 1 < len(coords) else coords[i]
            if dec.persp:
                sy, ty, _ = raster.perspective_divide(p.sy, p.ty, p.wy)
            else:
                sy, ty = raster.sext(p.sy, 16), raster.sext(p.ty, 16)
            lod = max(abs(nx[0] - s), abs(nx[1] - t), abs(sy - s), abs(ty - t))
            t0, t1, p.lodfrac = texture.lod_select(dec, tile0, max_level, lod)
        first = _sample(pipe, dec, t0, s, t, 0)
        if dec.convert_one and dec.cycle == TWO_CYCLE:
            # DOC (Set Other Modes, convert_one): the second filter stage takes the first
            # stage's result; it converts it when bi_lerp_1 is 0 (HYPOTHESIS for that)
            second = first if dec.bilerp[1] else texture.convert(first, dec.k)
        else:
            second = _sample(pipe, dec, t1, s, t, 1 if dec.cycle == TWO_CYCLE else 0)
        p.tex = (first, second, s, t)
    # the combiner, slot by slot in the walk's order (COMBINED's lag reads the previous
    # slot's output), the slot past the end included for the lags that read the next pixel
    saved = pipe.last_combined
    for i in range(count + 1):
        p = pxs[i]
        dec = p.dec
        nxt = pxs[i + 1] if i < count else p
        first, second, s, t = p.tex
        prev_comb = pipe.last_combined if lag["combined_cycle0"] else [0, 0, 0, 0]
        if dec.cycle == TWO_CYCLE:
            c0 = _combiner_cycle(dec, p, 0, first, second, prev_comb)
            t1 = nxt.tex[0] if lag["tex1_cycle1"] else first
            t0 = second if timing.TEX0_CYCLE1_IS_SECOND_TEXTURE else first
            c1 = _combiner_cycle(dec, p, 1, t0, t1, c0)
            out = [clamp9(v) for v in c1]
            p.alpha_c0 = c0[3]
        else:
            if lag["tex1_one_cycle"] and i < count:
                ns, nt = nxt.tex[2], nxt.tex[3]
                t1 = _sample(pipe, dec, tile0, ns, nt, 1)
            else:
                t1 = second
            c1 = _combiner_cycle(dec, p, 1, first, t1, prev_comb)
            out = [clamp9(v) for v in c1]
            p.alpha_c0 = out[3]
        if dec.key_en:
            out[3] = chroma_key(dec, c1)
        p.out = out
        if i < count:
            saved = out
        pipe.last_combined = out
    pipe.last_combined = saved
    for i in range(count):
        _write_pixel(pipe, core, pxs[i], pxs, i, line)


def _read_memory(core, dec: Decoded, y: int, x: int):
    """The memory colour and coverage of a pixel (DOC: Image Read; with image_read_en off
    the coverage reads full, 7, and the colour is undefined: OBSERVED (black box) that the
    colour is still the memory's). 32-bit: the colour bytes, the coverage in the alpha's
    top 3 bits; 16-bit: each 5-bit channel as c << 3 (OBSERVED (black box): blends of
    16-bit memory), the coverage the alpha bit over the two 9th bits (the even byte's above
    the odd's: HYPOTHESIS); a 16-bit image that is not RGBA: its high byte as a grey, the
    coverage in bits 7-5 (OBSERVED: docs/rdp.md "The colour image write")."""
    fmt, size, width, addr = dec.image
    if size == 3:
        a = (addr + 4 * (y * width + x)) & 0xFFFFFF
        v = core.read(a, 4)
        return [(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF], (v >> 5) & 7
    if size == 2:
        a = (addr + 2 * (y * width + x)) & 0xFFFFFF
        v = core.read(a, 2)
        if fmt != RGBA:
            return [v >> 8] * 3, (v >> 5) & 7
        cvg = ((v & 1) << 2) | (core.read_hidden(a) << 1) | core.read_hidden(a + 1)
        return [((v >> 11) & 31) << 3, ((v >> 6) & 31) << 3, ((v >> 1) & 31) << 3], cvg
    if size == 1:
        a = (addr + y * width + x) & 0xFFFFFF
        v = core.read(a, 1)
        return [v, v, v], 7
    return [0, 0, 0], 7


def blend(dec: Decoded, cycle: int, prev, mem, a_cc: int, shade_alpha: int, memcvg: int = 0,
          dshift: int = 0, divide: bool = False):
    """One blender cycle (DOC: p * a + m * b with the alphas' top 5 bits, divided by a + b
    on anti-aliased edges when force_blend is off). OBSERVED (black box), 800 random probes
    and sweeps: without the divide the result is (P * a + M * (b + 1)) >> 5 with b = 31 - a
    for "1 - A", 31 for "1", 0 for "0", wrapping at 8 bits; with the divide, (that sum >> 2)
    // ((a >> 2) + (b >> 2) + 1) (HYPOTHESIS beyond the sweeps: the black box departs from a
    plain quotient for some weights, docs/rdp.md). With B = memory coverage the weights are
    3 bits (P * a3 + M * (b3 + 1)) >> 3, or // (a3 + b3 + 1) with the divide."""
    p_sel, a_sel, m_sel, b_sel = dec.bl[cycle]

    def color(sel):
        return (prev, mem, dec.blend[:3], dec.fog[:3])[sel]

    pc, mc = color(p_sel), color(m_sel)
    if a_sel == 0 and b_sel == 0 and a_cc == 0xFF and cycle == dec.cycle:
        # OBSERVED (black box): in the last cycle, the combiner's alpha at 255 with B =
        # 1 - A gives P itself (in the first of two cycles it blends as usual)
        return list(pc)
    a = (a_cc, dec.fog[3], shade_alpha, 0)[a_sel] >> 3
    if b_sel == 1:
        # 3-bit weights: P's (a >> 2) >> (pixel dz code - memory's), M's (memory coverage
        # >> (memory's code - pixel's), at most 3) + 1 (OBSERVED (black box))
        a3 = (a >> 2) >> dshift if dshift > 0 else a >> 2
        b3 = memcvg >> min(3, -dshift) if dshift < 0 else memcvg
        if divide:
            d = a3 + b3 + 1
            return [min(255, (pc[i] * a3 + mc[i] * (b3 + 1)) // d) for i in range(3)]
        return [((pc[i] * a3 + mc[i] * (b3 + 1)) >> 3) & 0xFF for i in range(3)]
    b = (31 - a) if b_sel == 0 else (31 if b_sel == 2 else 0)
    if divide:
        d = (a >> 2) + (b >> 2) + 1
        return [min(255, ((pc[i] * a + mc[i] * (b + 1)) >> 2) // d) for i in range(3)]
    return [((pc[i] * a + mc[i] * (b + 1)) >> 5) & 0xFF for i in range(3)]


def _dither_value(dec: Decoded, x: int, y: int, cycle: int):
    """The RGB dither's values for red, green and blue, or None when it is off (DOC: Set
    Other Modes: 0 magic square, 1 Bayer, 2 noise, 3 off). Noise: pixel.noise_dither of the
    pixel's cycle (DOC: random, different per channel; the generator's use here HYPOTHESIS,
    pixel.LFSRS). Found missing from Star Fox 64 (USA)'s lens flare (docs/rdp.md, "Noise")."""
    sel = dec.rgb_dither
    if sel == 0:
        d = pixel.MAGIC_SQUARE[y & 3][x & 3]
        return d, d, d
    if sel == 1:
        d = pixel.BAYER[y & 3][x & 3]
        return d, d, d
    if sel == 2:
        return pixel.noise_dither(cycle)
    return None


def _alpha_dither_value(dec: Decoded, x: int, y: int, cycle: int):
    """The alpha dither (DOC: Set Other Modes: 0 the RGB pattern, magic square when RGB is
    noise, Bayer when RGB is off; 1 its inverse; 2 noise; 3 off). OBSERVED (black box): the
    alpha becomes min(255, alpha + d), the inverse is 7 - d, and it reaches the blender's
    combiner and shade alphas. Noise: the three noise bits of the pixel's cycle
    (pixel.noise_bits; HYPOTHESIS for the generator's use, DOC for "random noise")."""
    sel = dec.alpha_dither
    if sel == 2:
        return pixel.noise_bits(cycle)
    if sel == 3:
        return None
    rgb = dec.rgb_dither
    m = pixel.BAYER if rgb in (1, 3) else pixel.MAGIC_SQUARE
    d = m[y & 3][x & 3]
    return 7 - d if sel == 1 else d


def _write_pixel(pipe, core, p: Px, pxs, i, line) -> None:
    dec = p.dec
    mask = p.mask
    y, x = line.y, p.x
    fmt, size, width, addr = dec.image
    # every slot of the span reads memory, for the 2-cycle memory lag (decision 4)
    mem, memcvg_raw = _read_memory(core, dec, y, x)
    # with image_read_en off the memory coverage reads full (DOC)
    memcvg = memcvg_raw if dec.image_read else 7
    prev_mem = pipe.last_mem
    pipe.last_mem = (mem, memcvg)
    if not mask:
        return
    r, g, b, a = p.out
    cvg = p.cvg
    # alpha fixups (DOC: cvg_x_alpha, alpha_cvg_select). OBSERVED (black box): coverage
    # times alpha is the product p = cvg * a + 4, an alpha of 255 counting as 256, the
    # coverage p >> 8 and, with alpha_cvg_select, the blender's alpha min(255, p >> 3) (ares,
    # rdp_image_probe.py --family cvg, 2026-12-23: every coverage with every alpha);
    # alpha_cvg_select alone gives the blender min(255, cvg << 5)
    a_bl = a
    if dec.cvg_x_alpha:
        prod = cvg * (256 if a == 255 else a) + 4
        if dec.alpha_cvg_select:
            a_bl = min(255, prod >> 3)
        cvg = prod >> 8
    elif dec.alpha_cvg_select:
        a_bl = min(255, cvg << 5)
    # coverage rejection (DOC: Pipeline)
    if dec.aa:
        if not cvg:
            return
    elif not mask & 1:
        return
    two = dec.cycle == TWO_CYCLE
    lag = timing.LAG
    # 2-cycle lags (DOC: Set Other Modes, the 2-cycle pipeline bugs): the first blender
    # cycle's memory colour and coverage from the previous pixel, the second cycle's shade
    # alpha from the next, the alpha compare on the next pixel's first-cycle alpha
    mem0, memcvg0 = prev_mem if two and lag["memory_cycle0"] else (mem, memcvg)
    nxt = pxs[i + 1]
    # depth (DOC: z_compare_en, the z modes; OBSERVED (black box))
    zword_addr = (p.st.depth_addr + 2 * (y * width + x)) & 0xFFFFFF
    zpix, dzpix, dzcode = _pixel_depth(p, dec)
    cvg_pre = cvg  # the coverage the overflow tests read (OBSERVED (black box): not the
    # interpenetrating mode's scaled coverage, which only reaches the coverage write)
    near = True
    if dec.z_compare:
        zmem, zcode = _memory_depth(core, zword_addr)
        cvg, near = _depth_test(dec, zpix, dzpix, zmem, zcode, cvg, memcvg)
        if cvg is None:
            return
    else:
        zcode = 15  # OBSERVED (black box): the blend shift reads as if the memory's dz were 0x8000
    sha = p.shade[3]
    sha1 = nxt.shade[3] if two and lag["shade_alpha_cycle1"] else sha
    ad = _alpha_dither_value(dec, x, y, p.entry)
    if ad is not None:
        sha = min(255, sha + ad)
        sha1 = min(255, sha1 + ad)
        if not dec.alpha_cvg_select:
            # DOC (Pipeline, Dither Shade Alpha): with alpha_cvg_select off the dither
            # reaches the alpha the compare and the blender take as well (OBSERVED (black
            # box): with it on, the coverage alpha is compared undithered)
            a_bl = min(255, a_bl + ad)
    if dec.alpha_compare:
        a_cmp = a_bl
        if two:
            # DOC: in 2-cycle mode the compare takes the first combiner cycle's alpha, of
            # the next pixel (the lag); with alpha_cvg_select the coverage alpha
            src = nxt if lag["alpha_compare_two_cycle"] else p
            if not dec.alpha_cvg_select:
                a_cmp = clamp9(src.alpha_c0)
                if ad is not None:
                    a_cmp = min(255, a_cmp + ad)
        # the threshold: the blend colour's alpha, or with dither_alpha_en a random 8-bit
        # value (DOC; uniform OBSERVED, its bits HYPOTHESIS: pixel.noise_threshold)
        if a_cmp < (pixel.noise_threshold(p.entry) if dec.dither_alpha else dec.blend[3]):
            return
    # B = memory coverage: the blender's 3-bit path, its weights shifted by the difference
    # of the pixel's and the memory's dz codes (OBSERVED (black box): every pair of codes)
    dshift = max(0, dzpix.bit_length() - 1) - zcode
    # blending (DOC: Pipeline, Blender: when force_blend is set, or antialias_en and the
    # pixel is an edge; otherwise the first input as it is). OBSERVED (black box): an edge
    # is a pixel whose coverage and memory coverage sum below 8; the divide is used when
    # force_blend is off. With the depth compare on, an edge must also be near the memory's
    # depth: a pixel far in front is written as it is (OBSERVED: ares, rdp_probe.py, 2026-12-10;
    # the edges of one surface blend, a surface over another is left to the VI's filter)
    enabled = dec.force_blend or (dec.aa and cvg_pre + memcvg < 8 and near)
    divide = not dec.force_blend
    two = dec.cycle == TWO_CYCLE
    if two:
        out = blend(dec, 0, [r, g, b], mem0, a_bl, sha, memcvg0, dshift)
        prev0 = out
        last = 1
    else:
        out, prev0, last = [r, g, b], [r, g, b], 0
    if enabled:
        out = blend(dec, last, out, mem, a_bl, sha1 if two else sha, memcvg, dshift, divide)
    else:
        p_sel = dec.bl[last][0]
        out = list((out, mem, dec.blend[:3], dec.fog[:3])[p_sel])
    if dec.color_on_cvg and cvg_pre + memcvg < 8:
        # DOC (Set Other Modes): without a coverage overflow the M input is written as it
        # is (OBSERVED (black box): M, whatever it selects)
        m_sel = dec.bl[last][2]
        out = list((prev0, mem, dec.blend[:3], dec.fog[:3])[m_sel])
    d = _dither_value(dec, x, y, p.entry)
    cd = dec.cvg_dest
    if cd == 0:
        # clamp (DOC); a pixel that is not blended writes its own coverage less one, the
        # memory's not added (OBSERVED: ares, rdp_probe.py, 2026-12-10, random memory
        # coverage; the earlier black-box probes' "(cvg + memcvg) & 7" is the same rule when
        # the memory's coverage is 7)
        wcvg = min(7, cvg + memcvg) if enabled else (cvg - 1) & 7
    elif cd == 1:
        wcvg = (cvg + memcvg) & 7
    elif cd == 2:
        wcvg = 7
    else:
        wcvg = memcvg
    pipe.pixels += 1
    # the colour image write, by size and format (docs/rdp.md, "The colour image write")
    if d is not None and not (size == 2 and fmt == RGBA):
        out = [min(255, (c & ~7) + 8) if (c & 7) > dc else c for c, dc in zip(out, d)]
    if size == 3:
        pa = addr + 4 * (y * width + x)
        core._put(pa, 4, (out[0] << 24) | (out[1] << 16) | (out[2] << 8) | (wcvg << 5))
    elif size == 2 and fmt != RGBA:
        pa = addr + 2 * (y * width + x)
        core._put(pa, 2, (out[0] << 8) | (wcvg << 5))
    elif size == 2:
        c5 = [c >> 3 for c in out]
        if d is not None:
            c5 = [min(31, v + 1) if (c & 7) > dc else v for v, c, dc in zip(c5, out, d)]
        pa = (addr + 2 * (y * width + x)) & 0xFFFFFF
        core._put(pa, 2, (c5[0] << 11) | (c5[1] << 6) | (c5[2] << 1) | (wcvg >> 2))
        core.write_hidden(pa, (wcvg >> 1) & 1)
        core.write_hidden(pa + 1, wcvg & 1)
    elif size == 1:
        # the byte's address picks the channel, not the pixel's x: red even, green odd. The
        # odd byte's bit 0 goes to both 9th bits of its halfword, the even byte leaves them
        pa = (addr + y * width + x) & 0xFFFFFF
        value = out[pa & 1]
        ninth = value & 1 if pa & 1 else core.read_hidden(pa)
        core._put(pa, 1, value)
        core.write_hidden(pa & ~1, ninth)
        if pa & 1:
            core.write_hidden(pa, ninth)
    else:  # 4-bit: a zero byte (DOC), the 9th bits left as they were
        pa = (addr + y * width + x) & 0xFFFFFF
        ninth = core.read_hidden(pa)
        core._put(pa, 1, 0)
        core.write_hidden(pa, ninth)
    if dec.z_update:
        _depth_write(core, zword_addr, zpix, dzcode)


def _p2(v: int) -> int:
    return 1 << (v.bit_length() - 1) if v > 0 else 0


def _pixel_depth(p: Px, dec: Decoded):
    """The pixel's depth: (z18, dz for the compare, the dz code it stores). With
    z_source_sel the primitive depth register's z (its integer part, s15.3: << 3) and dz
    (DOC), the compare taking dz rounded down to a power of two and the store its cheap
    log2 (OBSERVED (black box)); otherwise the interpolated Z with dz = ((|dz/dx| >> 16) +
    (|dz/dy| >> 16)) << 1 rounded down to a power of two, stored as its log2 (OBSERVED
    (black box): the dz code read back through the blender's memory-coverage shift and the
    stored code's upper bits)."""
    if dec.z_source_prim:
        pd = p.st.prim_depth
        dz = pd & 0xFFFF
        return ((pd >> 16) & 0x7FFF) << 3, _p2(dz), _cheap_log2(dz)
    dzn = _p2(min(p.dzpix, 0xFFFF))
    return p.z, dzn, max(0, dzn.bit_length() - 1)


def _cheap_log2(dz: int) -> int:
    """The dz code (DOC: "a cheap integer log2 ... only guaranteed ... for a power of 2";
    OBSERVED (black box): code bit k is the OR of the dz bits whose index has bit k set,
    exact for powers of two; codes' upper two bits read back for 0x180 = 12-15)."""
    code = 0
    for k in range(4):
        if any((dz >> i) & 1 for i in range(16) if (i >> k) & 1):
            code |= 1 << k
    return code


def _memory_depth(core, za: int):
    """The depth image's word at ``za``: (z18, its dz code): the 14-bit Z above two code
    bits, the code's low two bits in the 9th bits (DOC: 18 bits a pixel; the code's split
    HYPOTHESIS for the lane order)."""
    word = core.read(za, 2)
    code = ((word & 3) << 2) | (core.read_hidden(za) << 1) | core.read_hidden(za + 1)
    return pixel.z_decompress(word >> 2), code


def _depth_test(dec: Decoded, z: int, dz: int, zmem: int, code: int, cvg: int, memcvg: int):
    """The depth compare (DOC: the four z modes): (the pixel's coverage if it passes, None
    if not; whether it is "near", which the blender's edge test reads too). OBSERVED (black
    box), 1000 probes over the modes, depths, dz, coverage and memory coverage: "in front"
    is z < zmem; "near" is |z - zmem| <= 8 * max(16, 2 << the memory's dz code, the pixel's
    dz); "overflow" is coverage + memory coverage >= 8. Opaque passes in front, or near
    without overflow; interpenetrating likewise, and in front, near and overflowing it keeps
    coverage * (zmem - z) // the tolerance, failing at 0; transparent passes in front; decal
    passes near.

    ares (OBSERVED, validation/rdp_probe.py, 2026-12-10) parts from two of these corners,
    left as they are and classified (docs/rdp.md, "the depth test against ares"):
    interpenetrating pixels in front, near and overflowing that this rule fails at 0 are
    written there (and their scaled coverage reads one more than this floor), yet a
    ceiling, a floor plus one or no failure each match fewer probe cases than this rule;
    decal pixels near and overflowing are sometimes rejected there."""
    tol = 8 * max(16, 2 << code, dz)
    near = abs(z - zmem) <= tol
    mode = dec.z_mode
    if mode == 3:
        return (cvg if near else None), near
    front = z < zmem
    if mode == 2:
        return (cvg if front else None), near
    overflow = cvg + memcvg >= 8
    if not front:
        return (cvg if near and not overflow else None), near
    if mode == 1 and near and overflow:
        cvg = cvg * (zmem - z) // tol
        if not cvg and dec.aa:
            return None, near
    return cvg, near


def _depth_write(core, za: int, z: int, code: int) -> None:
    core._put(za, 2, (pixel.z_compress(z) << 2) | (code >> 2))
    core.write_hidden(za, (code >> 1) & 1)
    core.write_hidden(za + 1, code & 1)
