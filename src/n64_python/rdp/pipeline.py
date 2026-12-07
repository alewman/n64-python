# SPDX-License-Identifier: MIT
"""The 1- and 2-cycle pipeline (M4b): primitives become spans, spans become pixels, and the
pixels go through texturing, the combiner, the alpha fixups and compare, the memory read,
the depth test, the blender, dither and the colour and depth writes.

Decision 4 (decisions.md): pixel by pixel, the hazards modelled from their one-pixel lags
and the unsynced-attribute corruption from n64brew's table (both as data in timing.py):

- **Lags.** A span is evaluated as a whole, in the RDP's order (left to right for a
  left-major primitive, right to left otherwise: OBSERVED, parallel-rdp shading.h, the
  "interpolation direction"), so an input can be read from the previous or the next pixel
  as ``timing.LAG`` says. Every pixel between the span's ends goes through the pipeline,
  covered or not (HYPOTHESIS: the combiner and the image read run for each), so the
  registers a lag reads hold what the pipeline last computed.
- **Corruption.** Each pixel carries the state it was enqueued with (``PipeState``, a
  snapshot). A command that changes an attribute without a sync rewrites that attribute in
  the snapshots of the pixels still within its row's count of cycles (``timing.CORRUPTION``);
  a span is evaluated once no command can reach it any more, before anything that writes
  TMEM or RDRAM by another path, at SYNC_FULL, and when the command FIFO runs dry.

Sources: as raster.py, texture.py and pixel.py, which hold the arithmetic; n64brew
"Reality Display Processor/Pipeline" (the stages' order, the 1-cycle and 2-cycle
pipelines, the corruption table), "/Hazards" (RH#001-004), "/Commands" (Set Other Modes'
2-cycle bugs) (pinned revisions, CC BY-SA 4.0, facts only, tier 3): DOC.
"""

from __future__ import annotations

from . import pixel, raster, texture, timing


class PipeState:
    """The attributes a pixel is processed with (a snapshot; never changed in place)."""

    __slots__ = ("modes", "combine", "prim", "env", "blend", "fog", "key_gb", "key_r",
                 "convert", "tiles", "image", "depth_addr", "prim_depth", "fill", "_dec")  # fmt: skip

    def copy(self, **changes) -> PipeState:
        new = PipeState()
        for name in PipeState.__slots__:
            setattr(new, name, changes[name] if name in changes else getattr(self, name))
        new._dec = None
        return new

    def decoded(self) -> Decoded:
        if self._dec is None:
            self._dec = Decoded(self)
        return self._dec


class Decoded:
    """A snapshot's fields, decoded once (DOC: Set Other Modes, Set Combine Mode, the colour
    setters, Set Key, Set Convert)."""

    def __init__(self, s: PipeState) -> None:
        m = s.modes
        self.two_cycle = ((m >> 52) & 3) == 1
        self.persp = bool(m >> 51 & 1)
        self.detail = bool(m >> 50 & 1)
        self.sharpen = bool(m >> 49 & 1)
        self.tex_lod = bool(m >> 48 & 1)
        self.tlut = bool(m >> 47 & 1)
        self.tlut_ia = bool(m >> 46 & 1)
        self.bilinear = bool(m >> 45 & 1)
        self.mid_texel = bool(m >> 44 & 1)
        self.bilerp = (bool(m >> 43 & 1), bool(m >> 42 & 1))
        self.convert_one = bool(m >> 41 & 1)
        self.key_en = bool(m >> 40 & 1)
        self.rgb_dither = (m >> 38) & 3
        self.alpha_dither = (m >> 36) & 3
        self.blend_modes = (
            ((m >> 30) & 3, (m >> 26) & 3, (m >> 22) & 3, (m >> 18) & 3),
            ((m >> 28) & 3, (m >> 24) & 3, (m >> 20) & 3, (m >> 16) & 3),
        )
        self.force_blend = bool(m >> 14 & 1)
        self.alpha_cvg_sel = bool(m >> 13 & 1)
        self.cvg_x_alpha = bool(m >> 12 & 1)
        self.z_mode = (m >> 10) & 3
        self.cvg_dest = (m >> 8) & 3
        self.color_on_cvg = bool(m >> 7 & 1)
        self.image_read = bool(m >> 6 & 1)
        self.z_update = bool(m >> 5 & 1)
        self.z_compare = bool(m >> 4 & 1)
        self.aa = bool(m >> 3 & 1)
        self.z_source = bool(m >> 2 & 1)
        self.dither_alpha = bool(m >> 1 & 1)
        self.alpha_compare = bool(m & 1)
        self.sel = (pixel.combine_selectors(s.combine, 0), pixel.combine_selectors(s.combine, 1))
        active = self.sel if self.two_cycle else (self.sel[1],)
        self.uses_tex = self.convert_one or any(
            q[0] in (1, 2) or q[1] in (1, 2) or q[2] in (1, 2, 8, 9) or q[3] in (1, 2)
            or q[4] in (1, 2) or q[5] in (1, 2) or q[6] in (1, 2) or q[7] in (1, 2)
            for q in active)  # fmt: skip
        q = self.sel[1]
        self.tex1_one_cycle = not self.two_cycle and (
            2 in (q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[7]) or q[2] == 9
        )
        # the LOD runs when tex_lod_en is set, or in 2-cycle mode when the combiner reads
        # LOD_FRACTION; in 1-cycle mode LOD_FRACTION is "not valid" (DOC, TOVERIFY) and
        # reads 0 unless tex_lod_en computes it (HYPOTHESIS; OBSERVED: parallel-rdp
        # rdp_renderer.cpp ``combiner_uses_lod_frac`` counts only 2-cycle mode)
        self.uses_lod = self.tex_lod or (
            self.two_cycle and any(q[2] == 13 or q[6] == 0 for q in active)
        )

        def rgba(v: int) -> list[int]:
            return [(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF]

        self.prim = rgba(s.prim)
        self.min_level = (s.prim >> 40) & 0x1F
        self.prim_lod_frac = (s.prim >> 32) & 0xFF
        self.env = rgba(s.env)
        self.blend = rgba(s.blend)
        self.fog = rgba(s.fog)
        gb, r = s.key_gb, s.key_r
        self.key_center = ((r >> 8) & 0xFF, (gb >> 24) & 0xFF, (gb >> 8) & 0xFF)
        self.key_scale = (r & 0xFF, (gb >> 16) & 0xFF, gb & 0xFF)
        k = [(s.convert >> sh) & 0x1FF for sh in (45, 36, 27, 18, 9, 0)]
        # K0-K3 stored as 2K + 1 (OBSERVED: rdp_renderer.cpp set_convert); K4, K5 9-bit
        self.factors = tuple(2 * raster.sext(v, 9) + 1 for v in k[:4])
        self.k4, self.k5 = k[4], k[5]
        self.tile_views = [texture.TileView(t) for t in s.tiles]
        self.prim_z = ((s.prim_depth >> 16) & 0x7FFF) << 16
        self.prim_dz = s.prim_depth & 0xFFFF


class Primitive:
    """A primitive being drawn: its edges and attributes, which attribute words it has."""

    __slots__ = ("setup", "attr", "shade", "tex", "z", "salt", "dz", "dz_c")


class SpanJob:
    """One line of a primitive in the pipeline: the pixels in processing order, the cycle
    the first one entered, its cycles per pixel, each pixel's snapshot."""

    __slots__ = ("prim", "span", "next_span", "xs", "t0", "cpp", "snaps", "fill")


class Pipeline:
    """The 1- and 2-cycle pipeline of one ``RDPCore`` (its RDRAM port, TMEM, time)."""

    def __init__(self, core) -> None:
        self.core = core
        self.pending: list[SpanJob] = []
        self.sampler = texture.Sampler(core.tmem)
        # the registers the lags read across spans (HYPOTHESIS: they keep their last value)
        self.last_combined = [0, 0, 0, 0]
        self.last_memory = ([0, 0, 0], 7)
        self.salt = 0
        self.pixels = 0  # pixels evaluated (statistics)

    # -- enqueue ---------------------------------------------------------------------------

    def draw(
        self,
        setup: raster.Setup,
        attr: raster.Attributes,
        shade: bool,
        tex: bool,
        z: bool,
        state: PipeState,
        scissor,
        fill_mode: bool,
    ) -> int:
        """Rasterise a primitive into spans and enqueue them at the core's time; returns
        the cycles it took (pixels, dead cycles, lines above the scissor)."""
        core = self.core
        dec = state.decoded()
        prim = Primitive()
        prim.setup, prim.attr, prim.shade, prim.tex, prim.z = setup, attr, shade, tex, z
        self.salt += 1
        prim.salt = self.salt
        prim.dz = pixel.primitive_dz(attr.dstzw_dx[2], attr.dstzw_dy[2])
        prim.dz_c = pixel.dz_compress(prim.dz)
        sxh, syh, sxl, syl, field, odd = scissor
        sc = (sxh, syh, sxl, syl)
        top, bottom = raster.line_range(setup, sc)
        cpp = 1 if fill_mode else timing.PIXEL_CYCLES[1 if dec.two_cycle else 0]
        cycles = max(0, top - (setup.yh >> 2)) * timing.LINE_ABOVE_SCISSOR
        if bottom < top:
            return cycles
        spans = [raster.span(setup, attr, y, sc, field, odd) for y in range(top, bottom + 2)]
        step = 1 if setup.flip else -1
        for k in range(len(spans) - 1):
            sp = spans[k]
            if sp.valid and sp.start_x <= sp.end_x:
                xs = list(range(sp.start_x, sp.end_x + 1))
                if step < 0:
                    xs.reverse()
                job = SpanJob()
                job.prim, job.span, job.next_span = prim, sp, spans[k + 1]
                job.xs, job.cpp, job.fill = xs, cpp, fill_mode
                job.t0 = core.now + cycles
                job.snaps = [state] * len(xs)
                self.pending.append(job)
                cycles += len(xs) * cpp
            cycles += timing.DEAD_PIXELS_PER_LINE * cpp
        return cycles

    # -- unsynced changes --------------------------------------------------------------------

    def corrupt(self, row: str, two_cycle: bool, apply) -> None:
        """An attribute changed without a sync at the core's time: every pending pixel
        that entered the pipeline within the row's cycles (DOC: the corruption table)
        takes the new value (``apply(snapshot) -> snapshot``). The alignment (a pixel
        entered at cycle t is reached when now - t < n) is HYPOTHESIS."""
        n = timing.CORRUPTION[row][1 if two_cycle else 0]
        if not n:
            return
        limit = self.core.now - n
        cache: dict[int, PipeState] = {}
        for job in reversed(self.pending):
            last = job.t0 + (len(job.xs) - 1) * job.cpp
            if last < limit:
                break
            snaps = job.snaps
            for i in range(len(snaps) - 1, -1, -1):
                if job.t0 + i * job.cpp < limit:
                    break
                old = snaps[i]
                new = cache.get(id(old))
                if new is None:
                    new = cache[id(old)] = apply(old)
                snaps[i] = new

    def settle(self, everything: bool = False) -> None:
        """Evaluate the spans no command can still reach (all of them if asked)."""
        if not self.pending:
            return
        horizon = self.core.now - timing.CORRUPTION_HORIZON
        while self.pending:
            job = self.pending[0]
            if not everything and job.t0 + len(job.xs) * job.cpp > horizon:
                break
            self.pending.pop(0)
            if job.fill:
                self._fill_span(job)
            else:
                self._render(job)

    # -- FILL-mode triangles -----------------------------------------------------------------

    def _fill_span(self, job: SpanJob) -> None:
        """A FILL-mode triangle's line: the fill colour at every pixel from the span's start
        to its end, inclusive (OBSERVED: shading.h, the fill path; DOC: Set Fill Color's
        byte ``address & 3``). n64brew lists FILL triangles as unreliable (deadlocks when
        not left-major, scissor patterns not understood): those are not modelled."""
        core = self.core
        st = job.snaps[0]
        fmt, size, width, addr = st.image
        if size == 0:
            core.hung = "FILL to a 4-bit colour image (DOC: crashes the RDP)"
            return
        bpp = 1 << (size - 1)
        color = st.fill.to_bytes(4, "big")
        row = addr + job.span.y * width * bpp
        for x in job.xs:
            a = row + x * bpp
            value = 0
            for b in range(a, a + bpp):
                value = (value << 8) | color[b & 3]
            core._put(a, bpp, value)

    # -- 1- and 2-cycle pixels ---------------------------------------------------------------

    def _texels(self, dec: Decoded, prim: Primitive, stw, overflow, st_n, tile0: int):
        """The pixel's two texture cycles' texels (TEX0 from the primitive's tile, TEX1
        from the next, after the LOD if enabled: DOC, Set Combine Mode) and the LOD
        fraction."""
        s, t, along, down = stw
        lod_frac = 0
        tile1 = (tile0 + 1) & 7
        if dec.uses_lod:
            tile0, tile1, lod_frac = texture.lod(
                (s, t),
                along,
                down,
                overflow,
                prim.setup.level,
                dec.min_level,
                dec.tex_lod,
                dec.sharpen,
                dec.detail,
                tile0,
            )
        views = dec.tile_views
        common = dict(tlut=dec.tlut, tlut_ia=dec.tlut_ia, bilinear=dec.bilinear,
                      mid_texel=dec.mid_texel, factors=dec.factors)  # fmt: skip
        t0 = texture.sample(
            self.sampler,
            views[tile0],
            s,
            t,
            bilerp=dec.bilerp[0],
            convert_one=False,
            prev=None,
            **common,
        )
        if not dec.two_cycle:
            # 1-cycle mode: TEX1 is the next pixel's sample of the TEX0 tile (RH#001), taken
            # through the second texture cycle's filter settings (bi_lerp_1, convert_one;
            # OBSERVED: parallel-rdp shading.h, ``uses_pipelined_texel1``; DOC is silent
            # on the filter): the sample is made here, the lag picks the next pixel's
            if not dec.tex1_one_cycle:
                return t0, t0, lod_frac
            tile1 = tile0
        if dec.convert_one and not dec.bilerp[1]:
            t1 = texture.convert(t0, dec.factors)
        else:
            t1 = texture.sample(
                self.sampler,
                views[tile1],
                s,
                t,
                bilerp=dec.bilerp[1],
                convert_one=dec.convert_one,
                prev=t0,
                **common,
            )
        return t0, t1, lod_frac

    def _stage_a(self, job: SpanJob, i: int, x: int, dec: Decoded, next_line: bool):
        """Everything before the combiner for the pixel at x: coverage, shade, S/T/W
        (divided by W when persp_tex_en: DOC), Z, the texels, the dither values, the noise."""
        prim, sp = job.prim, job.span
        attr = prim.attr
        cov = raster.coverage(sp, x)
        dx = x - sp.base_x
        shade = list(raster.shade_at(sp, attr, dx, cov))
        tex = ([0, 0, 0, 0], [0, 0, 0, 0], 0)
        if dec.uses_tex or dec.uses_lod:
            stw = raster.stw_at(sp, attr, dx)
            if next_line:  # past the line's end of a long span: the next line's start
                stw = (job.next_span.stzw[0], job.next_span.stzw[1], job.next_span.stzw[3])
            along, down = raster.stw_neighbours(stw, attr, 1 if prim.setup.flip else -1)
            overflow = False

            def divide(v):
                nonlocal overflow
                if dec.persp:
                    s_, t_, o = raster.perspective_divide(v[0] >> 16, v[1] >> 16, v[2] >> 16)
                    overflow = overflow or o
                    return s_, t_
                return v[0] >> 16, v[1] >> 16

            s, t = divide(stw)
            a2, d2 = divide(along), divide(down)
            tex = self._texels(dec, prim, (s, t, a2, d2), overflow, None, prim.setup.tile)
        noise = pixel.noise_value(x, sp.y, prim.salt)
        y_d = sp.y >> 1 if self.core.scissor[4] else sp.y
        rgb_d, alpha_d = pixel.dither_values(x, y_d, dec.rgb_dither, dec.alpha_dither, noise)
        if dec.z_source:
            z = raster.clamp_z(dec.prim_z >> 13)
        else:
            z = raster.z_at(sp, attr, dx, cov) if prim.z else 0
        return cov, shade, tex, z, rgb_d, alpha_d, noise

    def _inputs(self, dec: Decoded, shade, noise, lod_frac) -> pixel.Inputs:
        i = pixel.Inputs()
        i.prim, i.env, i.shade = dec.prim, dec.env, shade
        i.noise = ((noise & 7) << 6) | 0x20  # DOC: top 3 of 9 bits random, the rest 0x20
        i.lod_frac, i.prim_lod_frac = lod_frac, dec.prim_lod_frac
        i.key_center, i.key_scale = dec.key_center, dec.key_scale
        i.k4, i.k5 = dec.k4, dec.k5
        return i

    def _render(self, job: SpanJob) -> None:
        prim = job.prim
        xs = job.xs
        n = len(xs)
        step = 1 if prim.setup.flip else -1
        lag = timing.LAG
        # Stage A for each pixel and the one after the line's end (the lags' next pixel)
        a = []
        for i, x in enumerate(xs):
            a.append(self._stage_a(job, i, x, job.snaps[i].decoded(), False))
        long_span = job.span.lodlength >= 8 and job.next_span.valid
        a.append(self._stage_a(job, n, xs[-1] + step, job.snaps[-1].decoded(), long_span))

        def at(values, k, register):
            if k < 0:
                return register
            return values[k] if k < len(values) and values[k] is not None else [0, 0, 0, 0]

        # The combiner, pixel by pixel in order
        outs: list = [None] * (n + 1)
        refs0: list = [None] * (n + 1)
        covs = [0] * (n + 1)
        for i in range(n + 1):
            dec = job.snaps[min(i, n - 1)].decoded()
            cov, shade, (t0, t1, lod_frac), z, rgb_d, alpha_d, noise = a[i]
            count = bin(cov).count("1")
            inp = self._inputs(dec, shade, noise, lod_frac)
            prev = at(outs, i + lag["combined_cycle0"], self.last_combined)
            if not dec.two_cycle:
                inp.combined = prev
                inp.tex0 = t0
                nxt = a[min(i + lag["tex1_one_cycle"], n)]
                inp.tex1 = nxt[2][1]
                out, count = pixel.alpha_fixup(
                    pixel.combine(inp, dec.sel[1]),
                    count,
                    dec.cvg_x_alpha,
                    dec.alpha_cvg_sel,
                    alpha_d,
                )
            else:
                inp.combined, inp.tex0, inp.tex1 = prev, t0, t1
                c0 = pixel.combine(inp, dec.sel[0])
                refs0[i] = pixel.alpha_reference_cycle0(
                    c0, count, dec.cvg_x_alpha, dec.alpha_cvg_sel, alpha_d
                )
                inp.combined = c0
                inp.tex0 = t1 if timing.TEX0_CYCLE1_IS_SECOND_TEXTURE else t0
                k = min(i + lag["tex1_cycle1"], n)
                inp.tex1 = a[k][2][0]
                out, count = pixel.alpha_fixup(
                    pixel.combine(inp, dec.sel[1]),
                    count,
                    dec.cvg_x_alpha,
                    dec.alpha_cvg_sel,
                    alpha_d,
                )
            outs[i] = out
            covs[i] = count
            if i < n:
                self.last_combined = out

        # Memory, Z, the blender and the writes
        fmt, size, width, base = job.snaps[0].image
        y = job.span.y
        mems = []
        for i, x in enumerate(xs):
            st = job.snaps[i]
            dec = st.decoded()
            self.pixels += 1
            cov_raw, shade, _tex, z, rgb_d, alpha_d, noise = a[i]
            fmt, size, width, base = st.image
            memory = self._read_color(st, x, y)
            mems.append(memory)
            count = covs[i]
            if cov_raw == 0 or (not dec.aa and not cov_raw & 1):
                continue  # DOC: Coverage Pixel Rejection (here before the rest)
            if dec.aa and count == 0:
                continue
            out = outs[i]
            if dec.alpha_compare:
                if dec.two_cycle:
                    k = min(i + lag["alpha_compare_two_cycle"], n)
                    ref = refs0[k]
                else:
                    ref = out[3]
                threshold = (noise & 0xFF) if dec.dither_alpha else dec.blend[3]
                if ref < threshold:
                    continue  # DOC: Alpha Compare
            mem_rgb, mem_cov = memory
            if not dec.image_read:
                mem_cov = 7  # DOC: "memory coverage is set to full (7)"
            mem_z, mem_dz = self._read_depth(st, x, y)
            dz, dz_c = (
                (dec.prim_dz, pixel.dz_compress(dec.prim_dz))
                if dec.z_source
                else (prim.dz, prim.dz_c)
            )
            ok, blend_en, wrap, shift, count = pixel.depth_test(
                z,
                dz,
                dz_c,
                mem_z,
                mem_dz,
                count,
                mem_cov,
                dec.z_compare,
                dec.z_mode,
                dec.force_blend,
                dec.aa,
            )
            if not ok or (dec.aa and count == 0):
                continue
            sa = min(shade[3] + alpha_d, 255)
            if dec.two_cycle:
                pm, pc = (
                    (mems[i - 1] if i > 0 else self.last_memory)
                    if lag["memory_cycle0"] == -1
                    else memory
                )
                pc = 7 if not dec.image_read else pc
                rgb = self._blend_cycle(
                    dec, 0, out[:3], out[3], pm, pc, sa, shift, blend_en, wrap, final=False
                )
                k = min(i + lag["shade_alpha_cycle1"], n)
                sa_next = min(a[k][1][3] + a[k][5], 255)
                rgb = self._blend_cycle(
                    dec,
                    1,
                    rgb,
                    out[3],
                    mem_rgb,
                    mem_cov,
                    sa_next,
                    shift,
                    blend_en,
                    wrap,
                    final=True,
                )
            else:
                rgb = self._blend_cycle(
                    dec, 0, out[:3], out[3], mem_rgb, mem_cov, sa, shift, blend_en, wrap, final=True
                )
            if dec.rgb_dither != 3:
                rgb = pixel.rgb_dither(rgb, rgb_d)
            new_cov = pixel.coverage_out(count, mem_cov, blend_en, dec.cvg_dest)
            self._write_color(st, x, y, rgb, new_cov)
            if dec.z_update:
                self._write_depth(st, x, y, pixel.z_compress(z), dz_c)
        if mems:
            self.last_memory = mems[-1]

    def _blend_cycle(
        self,
        dec: Decoded,
        cycle: int,
        rgb,
        alpha,
        mem_rgb,
        mem_cov,
        shade_a,
        shift,
        blend_en,
        wrap,
        final: bool,
    ):
        """One blender cycle with the final cycle's special cases (DOC: Pipeline,
        Blender: color_on_cvg takes the memory side unless coverage overflowed; without
        blending the first input is taken as is; OBSERVED: blender.h, also a pixel alpha of
        255 with the 1 - A pair takes P)."""
        p_sel, a_sel, m_sel, b_sel = dec.blend_modes[cycle]
        srcs = (rgb, mem_rgb, dec.blend[:3], dec.fog[:3])
        m = srcs[m_sel]
        if final and dec.color_on_cvg and not wrap:
            return list(m)
        p = srcs[p_sel]
        if final and (not blend_en or (a_sel == 0 and b_sel == 0 and alpha == 0xFF)):
            return list(p)
        divide = not dec.force_blend
        return pixel.blend(
            p, a_sel, m, b_sel, alpha, dec.fog[3], shade_a, mem_cov << 5, shift, final, divide
        )

    # -- the colour and depth images -------------------------------------------------------------

    def _read_color(self, st: PipeState, x: int, y: int):
        """The memory colour and coverage at the pixel (DOC: Image Read; the formats: 16-bit
        5551 with the coverage's high bit in the alpha bit and its low two in the 9th bits;
        32-bit with it in the alpha's top three bits (TEST ROM: nemu64-test
        filled_triangle expects alpha 0xE0 for full coverage in a 32-bit image); 8-bit
        intensity with full coverage; IA 16-bit; OBSERVED: memory_interfacing.h
        ``load_vram_color``, ``decode_memory_color``)."""
        core = self.core
        fmt, size, width, base = st.image
        index = y * width + x
        if size == 2:
            a = base + 2 * index
            word = core.read(a & 0xFFFFFE, 2)
            if fmt:  # IA 88
                return [word >> 8] * 3, (word & 0xFF) >> 5
            hidden = (core.read_hidden(a) << 1) | core.read_hidden(a + 1)
            rgb = [(word >> 8) & 0xF8, (word >> 3) & 0xF8, (word << 2) & 0xF8]
            return rgb, ((word & 1) << 2) | hidden
        if size == 3:
            word = core.read((base + 4 * index) & 0xFFFFFC, 4)
            return [word >> 24, (word >> 16) & 0xFF, (word >> 8) & 0xFF], (word & 0xFF) >> 5
        if size == 1:
            v = core.read((base + index) & 0xFFFFFF, 1)
            return [v, v, v], 7
        return [0, 0, 0], 7

    def _write_color(self, st: PipeState, x: int, y: int, rgb, cov: int) -> None:
        """The colour and coverage written (OBSERVED: memory_interfacing.h
        ``store_vram_color``): 16-bit 5551 with the coverage's high bit as the alpha bit
        and its low two bits in the 9th bits (the even byte's bit the higher: HYPOTHESIS for
        the lane order); 32-bit RGB with the coverage in the alpha's top three bits; 8-bit
        the red channel at even addresses and green at odd (OBSERVED); 4-bit a zero byte at
        the pixel's 8-bit address (OBSERVED; DOC: "4-bit modes only write 0s as bytes")."""
        core = self.core
        fmt, size, width, base = st.image
        index = y * width + x
        if size == 2:
            a = base + 2 * index
            if fmt:
                core._put(a, 2, (rgb[0] << 8) | (cov << 5))
                return
            word = ((rgb[0] & 0xF8) << 8) | ((rgb[1] & 0xF8) << 3) | ((rgb[2] & 0xF8) >> 2)
            core._put(a, 2, word | (cov >> 2))
            core.write_hidden(a, (cov >> 1) & 1)
            core.write_hidden(a + 1, cov & 1)
        elif size == 3:
            core._put(base + 4 * index, 4, (rgb[0] << 24) | (rgb[1] << 16) | (rgb[2] << 8)
                      | (cov << 5))  # fmt: skip
        elif size == 1:
            a = base + index
            core._put(a, 1, rgb[1] if a & 1 else rgb[0])
        else:
            core._put(base + index, 1, 0)

    def _read_depth(self, st: PipeState, x: int, y: int) -> tuple[int, int]:
        """The stored Z (14 bits) and dz (4 bits): the 16-bit word holds Z and dz's upper
        two bits, the 9th bits its lower two (DOC: 18 bits per pixel; OBSERVED:
        memory_interfacing.h ``load_vram_depth``)."""
        core = self.core
        a = st.depth_addr + 2 * (y * st.image[2] + x)
        word = core.read(a & 0xFFFFFE, 2)
        hidden = (core.read_hidden(a) << 1) | core.read_hidden(a + 1)
        return word >> 2, ((word & 3) << 2) | hidden

    def _write_depth(self, st: PipeState, x: int, y: int, z14: int, dz_c: int) -> None:
        core = self.core
        a = st.depth_addr + 2 * (y * st.image[2] + x)
        core._put(a, 2, (z14 << 2) | (dz_c >> 2))
        core.write_hidden(a, (dz_c >> 1) & 1)
        core.write_hidden(a + 1, dz_c & 1)
