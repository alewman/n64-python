<!-- SPDX-License-Identifier: MIT -->
# Notices

n64-python is MIT (LICENSE). No code is copied from another project. Facts read in these
permissively licensed sources are cited where they are used; their notices are kept here.

## ares (ISC)

`src/n64_python/rdram.py` records one behaviour observed in ares (`ares/n64/rdram/hidden.hpp`,
commit 6e67c8b): the rule its normal-mode writes apply to RDRAM's 9th bits (U18, provisional).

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

## n64brew wiki (CC BY-SA 4.0)

Facts from the pinned revisions (`scripts/pinned_wiki.json`) are cited page by page in the
modules; no text is copied.

## nemu64-test (MIT)

`tests/test_m2a.py` and `src/n64_python/sp.py` restate facts (expected values) from
nemu64-test's hardware-run programs (`src/tests/rsp/registers.rs`, `src/tests/rsp/mod.rs`,
`src/tests/sp_memory/dma.rs`, commit 9a8b9f7); no code is copied.

    Copyright (c) 2021 lemmy-64, MIT License

## krom's N64 tests (Unlicense)

`validation/run_krom.py`, `validation/run_krom_rsp.py` and `src/n64_python/sp.py` use the
programs' screen layouts and DMAAlignment-SP's expected register values (PeterLemon/N64,
commit 7085543), released under the Unlicense; credited here though no notice is required.
