#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Seeded one-line faults: each copied into a fresh copy of src/ (new timestamps), the M1
gate run against the copy (``N64_SRC``), and each must be caught (methodology: a gate that
cannot fail proves nothing).

    python3 scripts/seeded_faults.py --python .venv-pypy/bin/python

The gate per fault: the unit tests; the PI DMA dumps (needs ``EMU_TOOLS_GPL``, skipped with
a note when unset); Dillon's basic.z64 through the whole boot (the cartridge's IPL3 checks
1 MiB loaded by PI DMA); krom's RSPCPUADD and RSPIMEM through the board (M2a: SP DMA, the
RSP started and stepped, DMEM read back). Faults 1-5 are M1's, 6-13 M2a's, 14-18 M2b's (sp.py:
the collision rule and the RSP's accesses through the board), 19-24 M4a's (rdp/, caught by
tests/test_m4a.py), 25-34 M4b's (rdp/: 1- and 2-cycle mode, rewritten clean-room on
2026-12-07, caught by tests/test_m4b.py), 35-42 M3's (vi.py, ai.py: tests/test_m3.py),
43-47 M5's (pif.py, joybus.py, saves.py: tests/test_m5.py), 48-53 M4c's (rdp/: COPY and
FILL triangles, chroma key, the RDP's time: tests/test_m4c.py); the
RSP core's own faults are rsp-python's scripts/seeded_faults.py. About ten minutes on PyPy;
``--first 25`` runs M4b's only.

``--savestate`` runs R3's faults instead (``SAVESTATE_FAULTS``, savestate.py) through the
save state's own gate: tests/test_savestate.py, then validation/run_savestate.py's round
trips on ``SAVESTATE_CASES``; each check has a time limit (``FAULT_SECONDS``) past which
the fault counts as caught, as a hang. A fault may carry two edits (old, new, old, new).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAULTS = [
    (
        "PI DMA length off by one",
        "pi.py",
        "self._dma_from_cart((value & 0xFFFFFF) + 1, now)",
        "self._dma_from_cart((value & 0xFFFFFF) + 2, now)",
    ),
    (
        "9th bit dropped",
        "rdram.py",
        "return 0 if where is None else where[0].hidden[where[1]]",
        "return 0",
    ),
    (
        "MI interrupt mask inverted",
        "mi.py",
        "return bool(self.interrupt & self.mask)",
        "return bool(self.interrupt & ~self.mask & 0x3F)",
    ),
    (
        "PI DMA counting bug removed (first block written whole)",
        "pi.py",
        "count = base + end - start",
        "count = size",
    ),
    (
        "RDRAM: a disabled chip still answers",
        "rdram.py",
        "if not (chip.enabled and self._sin(index)):",
        "if not self._sin(index):",
    ),
    (
        "BREAK does not set HALT and BROKE",
        "sp.py",
        "self.status |= STATUS_HALTED | STATUS_BROKE",
        "self.status |= 0",
    ),
    (
        "BREAK raises the SP interrupt without INTBREAK",
        "sp.py",
        "        if self.status & STATUS_INTBREAK:\n            self.mi.raise_(MI_SP)",
        "        if True:\n            self.mi.raise_(MI_SP)",
    ),
    (
        "the RSP never runs (sync does nothing)",
        "sp.py",
        "        while t + RSP_CYCLE <= now:",
        "        while t + RSP_CYCLE <= now and False:",
    ),
    (
        "SP DMA skips after the last row too",
        "sp.py",
        "        self.dma_ramaddr = ram\n",
        "        self.dma_ramaddr = (ram + skip) & 0xFFFFF8 if count > 1 else ram\n",
    ),
    (
        "SP DMA addresses not latched (a written SPADDR reads back at once)",
        "sp.py",
        "            self.next_spaddr = value & 0x1FF8  # bit 12 selects IMEM (DOC)",
        "            self.next_spaddr = self.dma_spaddr = value & 0x1FF8",
    ),
    (
        "SP DMA crosses from DMEM into IMEM",
        "sp.py",
        "                sp = (sp + 8) & 0xFF8",
        "                sp = (sp + 8) & 0x1FF8",
    ),
    (
        "semaphore: a read does not set it",
        "sp.py",
        "        self.semaphore = 1\n        return value",
        "        return value",
    ),
    (
        "SP_STATUS: set and clear together set the flag",
        "sp.py",
        "            if t and not c:\n                s |= bit",
        "            if t:\n                s |= bit",
    ),
    # M2b (era3-42): the collision rule in SP memory, and the RSP's accesses through the board
    (
        "collision: the RSP's write is not lost",
        "sp.py",
        "            return  # the RSP's write is lost (DOC)\n",
        "            pass\n",
    ),
    (
        "collision: the RSP's read returns memory, not the CPU's data",
        "sp.py",
        "            return (c[3] >> (24 - 8 * (address & 3))) & 0xFF  # the CPU's data (DOC)",
        "            return self.dmem[address & 0xFFF]",
    ),
    (
        "collision: the RSP's fetch ignores the CPU's IMEM access",
        "sp.py",
        "            return c[3]  # the RSP's read returns the CPU's data (DOC)",
        "            pass",
    ),
    (
        "collision met one RSP instruction late",
        "sp.py",
        "                if t <= c[0] < t + RSP_CYCLE:",
        "                if t - RSP_CYCLE <= c[0] < t:",
    ),
    (
        "the RSP's memory accesses bypass the board (the plain core)",
        "sp.py",
        "        self.rsp = BoardRSP(self.dmem,",
        "        self.rsp = RSP(self.dmem,",
    ),
    # M4a (era3-46): the RDP's front end, FILL, COPY and the TMEM loads (rdp/)
    (
        "LOAD_BLOCK without the odd-line swap",
        "rdp/core.py",
        "            line = counter >> 11\n            swap = 4 if line & 1 else 0",
        "            line = counter >> 11\n            swap = 0",
    ),
    (
        "TLUT entries stored once, not four times",
        "rdp/core.py",
        "self._tmem_put((tile.addr + n) * 8, entry * 4, 0)",
        "self._tmem_put((tile.addr + n) * 8, entry, 0)",
    ),
    (
        "scissor ignored",
        "rdp/core.py",
        "sxh, syh, sxl, syl, field, odd = self.scissor",
        "sxh, syh, sxl, syl, field, odd = 0, 0, 0xFFFF, 0xFFFF, 0, 0",
    ),
    (
        "FILL writing 32 bits a step",
        "rdp/core.py",
        "stop = min((a & ~7) + 8, end)",
        "stop = min((a & ~3) + 4, end)",
    ),
    (
        "DP interrupt without SYNC_FULL (at the end of every transfer)",
        "rdp/interface.py",
        "        self.busy_until = self._run_base + (core.now - self._run_mark)\n\n    def _flush",
        "        self.busy_until = self._run_base + (core.now - self._run_mark)\n"
        "        self.mi.raise_(MI_DP)\n\n    def _flush",
    ),
    (
        "DPC_END below START wraps round the address space",
        "rdp/interface.py",
        "            while self.current < self.active_end and not core.hung:\n"
        "                word = self._fetch(self.current)\n"
        "                self.current += 8",
        "            while self.current != self.active_end and not core.hung:\n"
        "                word = self._fetch(self.current)\n"
        "                self.current = (self.current + 8) & 0xFFFFFF",
    ),
    # M4b (clean-room rewrite, 2026-12-07): 1- and 2-cycle mode (rdp/raster.py,
    # rdp/texture.py, rdp/pixel.py, rdp/pipeline.py), each caught by tests/test_m4b.py
    (
        "edge slope sign flipped",
        "rdp/raster.py",
        "major = _wrap_x(xh15 + dh3 * (q - y0))\n            if q < ym:\n"
        "                minor = _wrap_x(xm15 + dm3 * (q - y0))\n            else:\n"
        "                minor = _wrap_x(xl15 + dl3 * (q - ym))\n            left, right",
        "major = _wrap_x(xh15 - dh3 * (q - y0))\n            if q < ym:\n"
        "                minor = _wrap_x(xm15 + dm3 * (q - y0))\n            else:\n"
        "                minor = _wrap_x(xl15 + dl3 * (q - ym))\n            left, right",
    ),
    (
        "perspective divide skipped",
        "rdp/pipeline.py",
        "    if dec.persp:\n        s, t, _ = raster.perspective_divide(s, t, p.w)",
        "    if False:\n        s, t, _ = raster.perspective_divide(s, t, p.w)",
    ),
    (
        "combiner A and B swapped",
        "rdp/pixel.py",
        "return (((a - b) * c + (d << 8) + 0x80) >> 8) & 0x1FF",
        "return (((b - a) * c + (d << 8) + 0x80) >> 8) & 0x1FF",
    ),
    (
        "bilinear without the 3-point pivot",
        "rdp/texture.py",
        "    elif fs + ft < 32:",
        "    elif True:",
    ),
    (
        "2-cycle COMBINED reading the previous pixel instead of the first cycle",
        "rdp/pipeline.py",
        "c1 = _combiner_cycle(dec, p, 1, t0, t1, c0)",
        "c1 = _combiner_cycle(dec, p, 1, t0, t1, prev_comb)",
    ),
    (
        "dither always on",
        "rdp/pipeline.py",
        "        return pixel.noise_dither(cycle)\n    return None\n",
        "        return pixel.noise_dither(cycle)\n    return (0, 0, 0)\n",
    ),
    (
        "unsynced changes never corrupting",
        "rdp/pipeline.py",
        "count = timing.CORRUPTION.get(name, (0, 0))[1 if two else 0]",
        "count = 0",
    ),
    (
        "the AA-off rule ignoring the first sample",
        "rdp/pipeline.py",
        "    elif not mask & 1:\n        return",
        "    elif not mask:\n        return",
    ),
    (
        "RH#001 lag removed (1-cycle TEX1 the current pixel's)",
        "rdp/pipeline.py",
        'if lag["tex1_one_cycle"] and i < count:',
        "if False:",
    ),
    (
        "2-cycle memory lag removed",
        "rdp/pipeline.py",
        'mem0, memcvg0 = prev_mem if two and lag["memory_cycle0"] else (mem, memcvg)',
        "mem0, memcvg0 = (mem, memcvg)",
    ),
    # M3 (2026-12-08): the VI's counter, interrupt and filters; the AI (tests/test_m3.py)
    (
        "VI: the odd field's early V_INTR match removed (erratum)",
        "vi.py",
        "return current == intr - 1",
        "return current == intr",
    ),
    (
        "VI: progressive V_INTR compares bit 0 too",
        "vi.py",
        "return (current >> 1) == (intr >> 1)",
        "return current == intr",
    ),
    (
        "VI: the interrupt never raised at a line's start",
        "vi.py",
        "            self.mi.raise_(MI_VI)",
        "            pass",
    ),
    (
        "VI AA: the background estimate without the centre pixel",
        "vi.py",
        "bg = max(f, pmax) + min(f, pmin) - f",
        "bg = pmax + pmin - f",
    ),
    (
        "VI divot: applied in fully covered regions",
        "vi.py",
        "if cvgs[x - 1] < 7 or cvgs[x] < 7 or cvgs[x + 1] < 7:",
        "if True:",
    ),
    (
        "VI: resampling replaced by replication",
        "vi.py",
        "            if aa_mode == REPLICATE:\n                r, g, b = top[sx]",
        "            if True:\n                r, g, b = top[sx]",
    ),
    (
        "AI: no interrupt when a buffer starts",
        "ai.py",
        "self.mi.raise_(MI_AI)  # at the buffer's start (DOC)",
        "pass",
    ),
    (
        "AI: the delayed carry removed",
        "ai.py",
        "address = (address + 0x2000) & 0xFFFFFF  # the delayed carry (DOC, above)",
        "address = address",
    ),
    # M5 (2026-12-08): SI, the joybus frame, paks and saves (tests/test_m5.py)
    (
        "PIF: the TX skip bit ignored",
        "pif.py",
        "            if tx_byte & 0x80:\n                continue",
        "            if False:\n                continue",
    ),
    (
        "SI: no interrupt when a DMA ends",
        "pif.py",
        "        self.mi.raise_(MI_SI)",
        "        pass",
    ),
    (
        "Controller Pak: an absent pak's CRC not complemented",
        "joybus.py",
        "return block + bytes((crc if usable else crc ^ 0xFF,))",
        "return block + bytes((crc,))",
    ),
    (
        "EEPROM 4K: a write's block number not masked",
        "joybus.py",
        "            block = tx[1] & (0x3F if self.kbits == 4 else 0xFF)\n            self.data[8 * block",
        "            block = tx[1]\n            self.data[8 * block",
    ),
    (
        "FlashRAM: programming stores instead of clearing bits",
        "saves.py",
        "self.data[base + n] &= self.page[n]",
        "self.data[base + n] = 0",
    ),
    # M4c (2026-12-08): COPY/FILL triangles, chroma key, the RDP's time (tests/test_m4c.py)
    (
        "COPY triangle: S stepped per pixel instead of per 64-bit step",
        "rdp/core.py",
        "                step, lane = divmod(i, lanes)",
        "                step, lane = i, 0",
    ),
    (
        "COPY triangle: right-major steps not negated",
        "rdp/core.py",
        "s = (s0 + dsdx * step * line.step) >> 16",
        "s = (s0 + dsdx * step) >> 16",
    ),
    (
        "FILL/COPY span: crossed quarter lines counted",
        "rdp/raster.py",
        "            if (major <= minor) if st.lmajor else (major >= minor):",
        "            if True:",
    ),
    (
        "FILL triangle: a right-major one does not hang",
        "rdp/core.py",
        "        if mode == FILL and not setup.lmajor:",
        "        if False:",
    ),
    (
        "Chroma key: the largest channel instead of the smallest",
        "rdp/pipeline.py",
        "        alpha = min(alpha, max(0, min(255, k)))",
        "        alpha = max(0, min(255, k))",
    ),
    (
        "RDP time: SYNC_FULL's interrupt at once",
        "rdp/interface.py",
        "        due = self._run_base + (self.core.now - self._run_mark)",
        "        due = self._at",
    ),
    (
        "M6: an RDRAM read at M1's placeholder time",
        "bus.py",
        "RDRAM_READ_SCLOCKS = 17\n",
        "RDRAM_READ_SCLOCKS = 8\n",
    ),
    (
        "M6: a block read without its per-word time",
        "bus.py",
        "            sclocks = RDRAM_READ_SCLOCKS + RDRAM_WORD_SCLOCKS * (words - 1)\n",
        "            sclocks = RDRAM_READ_SCLOCKS\n",
    ),
    (
        "M6: the VI's share in every bank for a single read",
        "bus.py",
        "        if (paddr ^ vi[vi_mod.ORIGIN]) & 0xF00000 == 0:\n",
        "        if True:\n",
    ),
    (
        "M6: the VI's share while it is off",
        "bus.py",
        "        if not vi[vi_mod.CTRL] & vi_mod.TYPE_MASK:\n            return 0\n",
        "",
    ),
    (
        "M6 (fifth sitting): an RCP read at the old placeholder time",
        "bus.py",
        "RCP_READ_SCLOCKS = 10\n",
        "RCP_READ_SCLOCKS = 4\n",
    ),
    (
        "VI AA: the weight rounded down",
        "vi.py",
        "        value = f + (((bg - f) * (7 - cvg) + 4) >> 3)\n",
        "        value = f + (((bg - f) * (7 - cvg)) >> 3)\n",
    ),
    (
        "VI AA: one fully covered neighbour enough",
        "vi.py",
        "    if len(neighbours) < 2:\n",
        "    if len(neighbours) < 1:\n",
    ),
    (
        "VI: no line above the first row",
        "vi.py",
        "            above = self._fetch_row(origin, width, kind, row - 1, span)\n",
        "            above = self._fetch_row(origin, width, kind, row - 1, span) if row else None\n",
    ),
    (
        "VI dedither: 8-bit comparisons",
        "vi.py",
        "        value = centre[c] >> 3\n",
        "        value = centre[c] >> 0\n",
    ),
    (
        "PI: the DMA's interrupt only at the next PI access",
        "machine.py",
        "        if pi.dma_until and now >= pi.dma_until:  # the PI DMA's end and its interrupt\n"
        "            pi.update(now)\n",
        "",
    ),
    (
        "RDP clamp: an unblended pixel adds the memory's coverage",
        "rdp/pipeline.py",
        "        wcvg = min(7, cvg + memcvg) if enabled else (cvg - 1) & 7\n",
        "        wcvg = min(7, cvg + memcvg) if enabled else (cvg + memcvg) & 7\n",
    ),
    (
        "RDP blender: an edge far in front still blends",
        "rdp/pipeline.py",
        "    enabled = dec.force_blend or (dec.aa and cvg_pre + memcvg < 8 and near)\n",
        "    enabled = dec.force_blend or (dec.aa and cvg_pre + memcvg < 8)\n",
    ),
    (
        "RDP noise: the RGB noise dither not applied",
        "rdp/pipeline.py",
        "        return pixel.noise_dither(cycle)\n",
        "        return None\n",
    ),
    (
        "RDP noise: the alpha noise dither not applied",
        "rdp/pipeline.py",
        "    if sel == 2:\n        return pixel.noise_bits(cycle)\n",
        "    if sel == 2:\n        return None\n",
    ),
    (
        "RDP noise: register a's polynomial x^29 + x^3 + 1",
        "rdp/pixel.py",
        "LFSRS = ((29, (2, 0)), ",
        "LFSRS = ((29, (3, 0)), ",
    ),
    (
        "RDP noise: one dither value for every channel",
        "rdp/pixel.py",
        "    return v, ((v << 1) | (v >> 2)) & 7, ((v << 2) | (v >> 1)) & 7\n",
        "    return v, v, v\n",
    ),
    (
        "RDP noise: NOISE without its fixed 0x20",
        "rdp/pixel.py",
        "    return (noise_bits(cycle) << 6) | 0x20\n",
        "    return noise_bits(cycle) << 6\n",
    ),
]

#: R3's faults (savestate.py), run with ``--savestate`` through their own gate
#: (``savestate_gate``): fields left out of the census, fields wrongly declared not state
#: (the census still complete: only a state that fails to continue can show them), and a
#: reader or writer that drops, misplaces or skips something.
SAVESTATE_FAULTS = [
    (
        "census: the VI's Y accumulator left out",
        "savestate.py",
        '        ("_y_acc", Opt(U32)),\n',
        "",
    ),
    (
        "census: FlashRAM's command latch left out",
        "savestate.py",
        '        ("_cir_high", U16),\n',
        "",
    ),
    (
        "not state: the SI's transfer in progress declared the host's",
        "savestate.py",
        '        ("pending", Opt(Tuple(Enum("rd64b", "wr64b", "io"), U64))),\n'
        '        ("io_busy", BOOL),\n'
        '        ("next_event", U64),\n'
        "    ),\n"
        "    {\n",
        '        ("io_busy", BOOL),\n'
        '        ("next_event", U64),\n'
        "    ),\n"
        "    {\n"
        '        "pending": host("seeded fault"),\n',
    ),
    (
        "not state: the PI DMA's end declared derived",
        "savestate.py",
        '        ("dma_until", U64),\n'
        '        ("io_until", U64),\n'
        '        ("io_pending", Opt(Tuple(U32, U32))),\n'
        "    ),\n"
        "    {\n",
        '        ("io_until", U64),\n'
        '        ("io_pending", Opt(Tuple(U32, U32))),\n'
        "    ),\n"
        "    {\n"
        '        "dma_until": derived("seeded fault"),\n',
    ),
    (
        "not state: the VI's line start declared derived",
        "savestate.py",
        '        ("line_start", U64),\n        ("line", U32),\n',
        '        ("line", U32),\n',
        '    {"mi": wiring(), "rdram": wiring(), "wake": wiring("the board\'s scheduler")},\n'
        ")\n\nDPC_RECORD",
        '    {"mi": wiring(), "rdram": wiring(), "wake": wiring("the board\'s scheduler"),\n'
        '     "line_start": derived("seeded fault")},\n'
        ")\n\nDPC_RECORD",
    ),
    (
        "not state: the MI's mask declared wiring",
        "savestate.py",
        '    (("version", U32), ("mode", U32), ("interrupt", U32), ("mask", U32)),\n'
        '    {"listener": wiring("the CPU\'s Int0 pin")},\n',
        '    (("version", U32), ("mode", U32), ("interrupt", U32)),\n'
        '    {"listener": wiring("the CPU\'s Int0 pin"), "mask": wiring("seeded fault")},\n',
    ),
    (
        "not state: the RDP's SYNC_FULLs due declared derived",
        "savestate.py",
        '        ("syncs", Array(U64, None)),\n        ("next_event", U64),\n    ),\n    {\n',
        '        ("next_event", U64),\n    ),\n    {\n        "syncs": derived("seeded fault"),\n',
    ),
    (
        "not state: the RDRAM's 9th bits declared derived",
        "savestate.py",
        '        ("hidden", Bytes(CHIP_BYTES)),  # one byte per byte, 0 or 1: the 9th bits\n'
        '        ("regs", Array(U32, 10)),\n'
        '        ("row", U32),\n'
        "    ),\n"
        ")\n",
        '        ("regs", Array(U32, 10)),\n'
        '        ("row", U32),\n'
        "    ),\n"
        '    {"hidden": derived("seeded fault")},\n'
        ")\n",
    ),
    (
        "reader: arrays bound instead of filled in place (DMEM no longer shared)",
        "savestate.py",
        "        current[:] = value\n",
        "        setattr(obj, name, value)\n",
    ),
    (
        "reader: the RDRAM page table not rebuilt",
        "savestate.py",
        "    machine.board.rdram.remap()\n",
        "",
    ),
    (
        "reader: the RDP's attribute snapshot kept",
        "savestate.py",
        "    machine.board.rdp.core._snap = None\n",
        "",
    ),
    (
        "reader: a pak not made anew",
        "savestate.py",
        "            new = None if value is None else build_device(slot, value)\n",
        "            new = _get(holder, key)\n",
    ),
    (
        "reader: the console's wiring not checked",
        "savestate.py",
        "    _check_wiring(machine, values)\n",
        "",
    ),
    (
        "reader: a missing branch target read as 0, not -1",
        "savestate.py",
        "        return self.item.get(rd) if flag else self.none\n",
        "        return self.item.get(rd) if flag else 0\n",
    ),
    (
        "reader: the CRC-32 not checked",
        "savestate.py",
        "            if crc != zlib.crc32(data[:pos]):\n",
        "            if False:\n",
    ),
    (
        "reader: any version accepted",
        "savestate.py",
        "    if version != VERSION:\n",
        "    if False:\n",
    ),
    (
        "writer: arrays of integers little-endian",
        "savestate.py",
        '                out.append(struct.pack(f">{len(value)}{item.fmt}", *value))\n',
        '                out.append(struct.pack(f"<{len(value)}{item.fmt}", *value))\n',
    ),
    (
        "writer: transient fields not checked",
        "savestate.py",
        "            if isinstance(kind, Transient) and not kind.at_rest(getattr(obj, name)):\n",
        "            if False:\n",
    ),
    (
        "writer: the RSP's PC a byte wide",
        "savestate.py",
        '        ("pc", U16),\n',
        '        ("pc", U8),\n',
    ),
]

#: the save-state gate's round trips (validation/run_savestate.py cases)
SAVESTATE_CASES = (
    "dillon/basic.z64", "dillon-devices/basic.z64", "krom/RSPTest/CP2/VMULF/RSPCP2VMULF.N64",
    "savetest/eeprom4", "savetest/flash",
)  # fmt: skip
#: a fault's time limit, each check and in all: past it the fault counts as caught (a hang)
FAULT_SECONDS = 1200


def savestate_gate(src: Path, python: str) -> list[str]:
    """The checks that caught the fault, stopping at the first: the save state's unit tests
    (the census, random values in every field, the refusals, a continuation), then the round
    trips. A check that runs past ``FAULT_SECONDS`` counts as caught ("hang")."""
    env = dict(os.environ, N64_SRC=str(src), PYPY_GC_NURSERY="1M")
    checks = [
        (
            "savestate unit tests",
            # without the docs check: it fails on every edit of the census, so it would
            # catch each fault below by its text and hide whether a real check does
            [python, "-m", "pytest", "-q", "-x", str(ROOT / "tests/test_savestate.py"),
             "-k", "not census_in_the_docs"],
        )  # fmt: skip
    ]
    checks.append(
        (
            "round trips",
            [
                python,
                str(ROOT / "validation/run_savestate.py"),
                "--python",
                python,
                "--jobs",
                "2",
                "--timeout",
                str(FAULT_SECONDS),
                "--only",
                *SAVESTATE_CASES,
            ],
        )
    )
    for name, command in checks:
        try:
            done = subprocess.run(
                ["nice", "taskset", "-c", "0-19,21-31", *command], capture_output=True,
                text=True, env=env, cwd=ROOT, check=False, timeout=FAULT_SECONDS,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return [f"{name} (hang)"]
        if done.returncode or " FAIL" in done.stdout:
            return [name]
    return []


def gate(src: Path, python: str) -> list[str]:
    """The checks that failed (empty: the fault was not caught)."""
    env = dict(os.environ, N64_SRC=str(src), PYPY_GC_NURSERY="1M")
    failed = []
    checks = [("unit tests", [python, "-m", "pytest", "-q", "-x", str(ROOT / "tests")])]
    if os.environ.get("EMU_TOOLS_GPL"):
        checks.append(("PI DMA dumps", [python, str(ROOT / "validation/pi_dma_dumps.py")]))
    checks.append(
        ("Dillon basic", [python, str(ROOT / "validation/run_dillon.py"), "--one", "basic.z64"])
    )
    for rom in ("CPU/ADD/RSPCPUADD.N64", "MEM/IMEM/RSPIMEM.N64"):
        checks.append(
            (f"krom {rom.split('/')[-1]}",
             [python, str(ROOT / "validation/run_krom_rsp.py"), "--one", rom])
        )  # fmt: skip
    for name, command in checks:
        done = subprocess.run(
            ["nice", "taskset", "-c", "0-19,21-31", "timeout", "600", *command],
            capture_output=True, text=True, env=env, cwd=ROOT, check=False,
        )  # fmt: skip
        if done.returncode or " FAIL" in done.stdout:
            failed.append(name)
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--first", type=int, default=1, help="run faults from this number on")
    parser.add_argument("--savestate", action="store_true",
                        help="R3's faults (SAVESTATE_FAULTS) through the save-state gate")  # fmt: skip
    args = parser.parse_args()
    faults, check = (SAVESTATE_FAULTS, savestate_gate) if args.savestate else (FAULTS, gate)
    clean = check(ROOT / "src", args.python)
    if clean:
        print(f"the unmutated tree fails: {clean}")
        return 2
    if not args.savestate and not os.environ.get("EMU_TOOLS_GPL"):
        print("note: EMU_TOOLS_GPL unset, the PI DMA dumps are not part of this run")
    caught = 0
    run = faults[args.first - 1 :]
    for name, module, *edits in run:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "src", src, copy_function=shutil.copy)  # fresh timestamps
            path = src / "n64_python" / module
            text = path.read_text()
            for old, new in zip(edits[::2], edits[1::2]):  # one edit, or two for a fault
                if text.count(old) != 1:
                    print(f"{name}: the line to mutate is not unique in {module}")
                    return 2
                text = text.replace(old, new)
            path.write_text(text)
            failed = check(src, args.python)
        caught += bool(failed)
        print(f"{'caught' if failed else 'MISSED'}: {name} ({', '.join(failed) or 'no check'})",
              flush=True)  # fmt: skip
    print(f"{caught} / {len(run)} caught (faults {args.first}-{len(faults)})")
    return 0 if caught == len(run) else 1


if __name__ == "__main__":
    sys.exit(main())
