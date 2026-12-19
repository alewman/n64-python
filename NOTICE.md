<!-- SPDX-License-Identifier: MIT -->
# Notices

n64-python is MIT (LICENSE). No code is copied from another project. Facts read in these
permissively licensed sources are cited where they are used; their notices are kept here.

## ares (ISC)

`src/n64_python/rdram.py` records one behaviour observed in ares (`ares/n64/rdram/hidden.hpp`,
commit 6e67c8b): the rule its normal-mode writes apply to RDRAM's 9th bits (U18, provisional).
`src/n64_python/pif.py` and `cic.py` (R4) record facts observed in ares's PIF
(`ares/n64/pif/hle.cpp`, the same commit): the command byte 0 at power-on, the checksum's
nibbles descrambled four times; nothing transcribed.
`src/n64_python/pi.py` (2026-12-13) records one value read in ares's PI (`ares/n64/pi/dma.cpp`,
v148 `0aafd85`): 28 RCP cycles per 128-byte buffer of a DMA, taken as one witness among the
fit's (decisions.md, "The 6105 boot check and the PI's DMA time"); nothing transcribed.
ares's RDP and RSP sources (`ares/n64/rdp/io.cpp`, `rdp.cpp`; `ares/n64/rsp/rsp.hpp`) were
read for facts the same day (DPC_CLOCK free-running; a taken branch's bubble and a one-cycle
store-after-load stall), recorded in rsp-python's decisions as OBSERVED.
`ares/n64/rdp/render.cpp` (`syncFull`) was read for one fact on 2026-12-19: ares raises the DP
interrupt when SYNC_FULL is reached, its RDP taking no time (docs/status.md, GoldenEye 007's
frame rate); nothing transcribed.

    Copyright (c) 2004-2025 ares team, Near et al

    Permission to use, copy, modify, and/or distribute this software for any purpose with or
    without fee is hereby granted, provided that the above copyright notice and this permission
    notice appear in all copies.

    THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO
    THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT
    SHALL THE AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR
    ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF
    CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE
    OR PERFORMANCE OF THIS SOFTWARE.

## libdragon (Unlicense)

`src/n64_python/rdram.py` takes the RDRAM register layouts and the chip-enumeration protocol an
IPL3 uses from libdragon's open IPL3 (`boot/rdram.c`, Giovanni Bajo, commit e356bf3), released
into the public domain under the Unlicense; credited here though no notice is required.
`src/n64_python/rdp/core.py` cites `include/rdpq.h` (same commit) for how the load commands
encode their lower-right coordinate and dxt.

## parallel-rdp (MIT)

`src/n64_python/rdp/core.py` (M4a, era3-46) records facts observed in parallel-rdp's
source, each tagged OBSERVED with its file and line where used (`parallel-rdp/rdp_device.cpp`,
`parallel-rdp/shaders/texture.h`, `parallel-rdp/shaders/tmem_update.comp`): the COPY-mode
flipped stepping and TLUT lane, the 32-bit TMEM split and LOAD_BLOCK's line stride. Facts,
not code, but credited here with the notice.

The M4b modules (`rdp/raster.py`, `rdp/texture.py`, `rdp/pixel.py`, `rdp/pipeline.py`) were
rewritten clean-room on 2026-12-07 (era3-55, docs/provenance.md): they hold nothing read in
parallel-rdp's source. Their rules that n64brew does not give were measured from the outputs
of parallel-rdp-standalone (commit 388d70f) run as a black box through our driver
`scripts/parallel_rdp/prdp_run.cpp`; the validation scripts `validation/detect_parallel_rdp.py`
and `validation/detect_parallel_rdp_m4b.py` run it the same way. Running a program and
measuring it takes nothing from its source; the notice stays for core.py's facts.

```
Copyright (c) 2020 Themaister

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
```

## n64brew wiki (CC BY-SA 4.0)

Facts from the pinned revisions (`scripts/pinned_wiki.json`) are cited page by page in the
modules; no text is copied.

## nemu64-test (MIT)

`tests/test_m2a.py`, `tests/test_m4a.py`, `src/n64_python/sp.py` and
`src/n64_python/rdp/interface.py` restate facts (expected values) from nemu64-test's
hardware-run programs (`src/tests/rsp/registers.rs`, `src/tests/rsp/mod.rs`,
`src/tests/sp_memory/dma.rs`, `src/tests/rdp/mod.rs`, `src/tests/rsp_timing/mod.rs`, commit
9a8b9f7); no code is copied. `tests/test_m4b.py` restates `src/tests/rdp/filled_triangle.rs`:
its triangles and scissors, and its `render_on_cpu` model translated to Python
(`nemu64_cpu_model`), under this notice. `validation/run_nemu64.py` (era3-28) follows its
ISViewer protocol (`src/isviewer.rs`) and reads its test list at run time from the pinned
checkout; `tests/test_m1.py`'s era3-28 tests restate expected values from
`src/tests/{cart_memory,mi,rdram}`.

    Copyright (c) 2021 lemmy-64, MIT License

## krom's N64 tests (Unlicense)

`validation/run_krom.py`, `validation/run_krom_rsp.py`, `validation/run_krom_rdp.py` and
`src/n64_python/sp.py` use the programs' screen layouts and DMAAlignment-SP's expected register values (PeterLemon/N64,
commit 7085543), released under the Unlicense; credited here though no notice is required.
