<!-- SPDX-License-Identifier: MIT -->
# Status

Every milestone's judges, their command, count, and the commit and date measured. Runs used
PyPy 7.3.23 (Python 3.11) under `nice taskset -c 0-19,21-31`, on a shared machine. M1
counts were measured on the tree of `7e54535` (2026-12-04, 6 jobs, load 40-60) and again,
unchanged, on `d8cb90d` with M2a (below).

## M1: bus, RDRAM, PI, MI, functional boot, frame-buffer reader (era3-12)

| Judge | Command | Count |
| --- | --- | --- |
| Dillon's n64-tests (26 ROMs), r30 verdict, through the cartridge's own 6102 IPL3 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python` (about 1 min) | **26 / 26 PASS** |
| krom's CPUTest/CPU (45 ROMs), verdict from the frame buffer; pictures' verdict text | `python3 validation/run_krom.py --python .venv-pypy/bin/python` (about 1.5 min) | **44 / 45 PASS**; **44 / 44** match their picture (41 pixel-identical); CPUTIMINGNTSC classified (timing: vr4300 rung 4-5, M6) |
| n64_pi_dma_test hardware dumps (64 x 383 records) | `EMU_TOOLS_GPL=... python3 validation/pi_dma_dumps.py --timing` (2 s) | **24,512 / 24,512** records identical; timing **24,509 / 24,512** in the ROM's tolerance |
| nemu64-test `cart_memory`, `rdram`, `mi`, `startup` | built (validation.md, "nemu64-test build"), SHA-256 `f76f8bae...`; booted on the board | **classified, not run**: its libdragon IPL3 stops at `SWC1` (no FPU before vr4300 rung 3); its runner needs `CTC1` and exception entry (rungs 2-3) |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **15 passed** (CPython 3.14.4), **15 passed** (PyPy) |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` (2 min) | **5 / 5 caught** |

Not judged in M1 and why: everything about timing beyond the PI's DMA (the bus costs are
HYPOTHESIS until M6); interrupts reaching the CPU (the MI's line is kept; the core takes
interrupts from rung 2); the RSP, RDP, VI output, AI, SI and joybus (M2-M5).

## M2a: the SP interface completed, rsp-python's scalar unit on the board (era3-29)

Measured on the tree of `d8cb90d` (2026-12-04), PyPy 7.3.23, `nice taskset -c 0-19,21-31`,
4 jobs, shared machine (load 25-40). Cores: vr4300-python `03e5131`, rsp-python `9794500`
(its rung 1).

| Judge | Command | Count |
| --- | --- | --- |
| krom's RSPTest/CPU (14 ROMs: ADD ADDU AND NOR OR SUB SUBU XOR SLL SLLV SRA SRAV SRL SRLV), the RSP's results printed by the CPU | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python` (about 30 s; all 17 below) | **14 / 14 PASS**, 14 / 14 match their picture's verdict text (10 pixel-identical; the ADD, ADDU, OR and XOR pictures are shifted down by repeated lines from y = 40 (ADD, ADDU) or y = 120 (OR, XOR), as two CPUTest pictures are) |
| krom's RSPTest/MEM/IMEM (the PC wrapping, a delay slot across the wrap) | the same | **PASS**, pixel-identical to its picture |
| krom's RSPTest/DMAAlignment-SP FROM and TO (SP DMA only: alignment, lengths, latched addresses, counts and skips) | the same | **2 / 2 PASS**, pixel-identical to their (line-doubled) pictures |
| krom's RSPTest/CP2 (24), XBUS (1) | not run | need the vector unit (rsp-python rungs 2-5) and the RDP (M4) |
| nemu64-test `rsp` scalar tests (~60), `sp_memory` (23) | not run | no runner: era3-28 writes `validation/run_nemu64.py`, after vr4300-python rungs 2-3 (the libdragon IPL3's `SWC1`, the runner's `CTC1` and exception handlers). Their expectations are restated as unit tests instead: rsp-python `tests/test_scalar.py` (on the core), `tests/test_m2a.py` (on this board) |
| M1's judges, unchanged | M1's commands above | Dillon **26 / 26**; krom CPUTest **44 / 45** (44 / 44 pictures); PI DMA **24,512 / 24,512**, timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **38 passed** (15 M1 + 23 M2a), CPython 3.14.4 and PyPy |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` (about 4 min) | **13 / 13 caught** (M1's 5; M2a's 8: BREAK not setting HALT/BROKE, BREAK interrupting without INTBREAK, the RSP never stepped, a SKIP after the last row, SPADDR not latched, DMA crossing into IMEM, the semaphore not set by a read, set+clear setting a flag) |

What M2a built: `sp.py` (SP_STATUS with its pairs and signals, BREAK, single step, the
semaphore shared by both processors, SP_PC as the core's PC, COP0 c0-c15 for the RSP with
c16-c31 aliasing them, SP DMA with latched addresses, rows, skips and bank wrap), the RSP
stepped one instruction per RCP cycle after every CPU instruction and before every CPU
access to RCP space (`machine.py`, `bus.py`), `validation/run_krom_rsp.py`.

Verified versus assumed: verified are krom's on-screen verdicts (their pictures are expected
screens, capture unverified) and, as unit tests, nemu64-test's facts for SP_STATUS, the
semaphore and SP DMA. Assumed (HYPOTHESIS, decisions.md "Chip-level choices made in M2a"):
DMA timing (done at once: DMA_BUSY and DMA_FULL never seen, no queued second transfer), one
RSP instruction per RCP cycle, c16-c31 aliasing, CPU/RSP collisions in SP memory not
modelled, single step's two hardware bugs not modelled, SP_PC readable while running.

## Environment

```sh
python3 scripts/setup_env.py           # .venv and .venv-pypy, vr4300-python and rsp-python at their pins (pyproject.toml)
python3 -I "$EMU_TOOLS_GPL/tools/n64-pi-dma-test/fetch.py"   # the PI DMA dumps (emu-tools-gpl)
# Dillon's and krom's ROMs: read in place from ../vr4300-python/reference (its fetch scripts),
# or DILLON_N64_TESTS / KROM_N64
```

The cores: vr4300-python pinned at `03e5131` (its `ad92786` plus CACHE with no effect until
rung 4, a fix this board raised: a 6102 IPL3 stops at its first CACHE otherwise);
rsp-python pinned at `9794500a35e6f01c80798656bd55dbaf9c95b4cc` (rung 1, the scalar unit).
krom's RSPTest is read from this repository's `reference/src/krom-n64` (vr4300-python's copy
has none), or `KROM_N64`.

## What M1 built

`src/n64_python/`: `bus.py` (the memory map, freezes, open bus, the RCP's size rules),
`rdram.py` (the chips with their 9th bit, their registers and the enumeration protocol an
IPL3 uses; the RI), `pi.py` (direct I/O, posted writes, cart-to-RDRAM DMA reproducing the
hardware dumps, FITTED timing), `mi.py`, `sp.py` (DMEM, IMEM, SP registers, SP DMA: what a
boot needs; M2 completes it), `vi.py` (registers and the line counter only), `regfiles.py`
(SI/PIF RAM, AI, DP as storage), `boot.py` (IPL1-IPL2's effects), `framebuffer.py`,
`cartridge.py`, `machine.py` (`N64`, `MachineRow`).

## Open items

- **vr4300-python rungs 2-3 for nemu64-test**: exception entry, CTC1/CFC1 and the FPU loads
  and stores (the libdragon IPL3 uses `SWC1`). Then run nemu64-test's four M1 groups:
  a runner that reads its verdict (screen text or its ISViewer output) is still to be
  written (`validation/run_nemu64.py`); note that the board's sub-word writes to PI/RCP space
  cannot reproduce the real bus word's other lanes (the core passes only the stored bytes:
  an interface corner to raise with vr4300-python when nemu64-test's memory tests run).
- **vr4300 rung 2's open item** (a load raising Address Error must leave rt unchanged): not
  met by any M1 judge; left to rung 2.
- `reference/src/rsp-ruination` (no licence): not opened; it is rsp-python rung 4's
  detector and moves to emu-tools-gpl when that rung starts (LICENCE-ISSUES row 43).
- M2a's open corners: SP DMA timing, DMA_BUSY/DMA_FULL and the double-buffered queue (M6
  with nemu64-test `timing`); CPU/RSP collisions in DMEM/IMEM (M2b); single step's bugs;
  the RSP's IBIST register. nemu64-test's `rsp` scalar group and `sp_memory` through
  era3-28's runner when it exists.
- The bus costs, the RDRAM model's current threshold, U18 and C3: provisional
  (decisions.md, "Chip-level choices made in M1").

## Next

M2b: rsp-python rung 2 (vector moves, loads and stores) on the board, krom RSPTest/CP2
LOADSTORE, and nemu64-test's `rsp` and `sp_memory` groups once era3-28's runner exists
(`python3 validation/run_nemu64.py`, not written yet). Then rungs 3-5 (krom CP2, XBUS with
M4) and the DMA timing (M6).
