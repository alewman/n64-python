<!-- SPDX-License-Identifier: MIT -->
# Status

Every milestone's judges, their command, count, and the commit and date measured. Runs used
PyPy 7.3.23 (Python 3.11) under `nice taskset -c 0-19,21-31`, 6 jobs, on a shared machine
(load 40-60). M1 counts were measured on the tree of `7e54535` (2026-12-04); later commits
before the next count change documents only.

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

## Environment

```sh
python3 scripts/setup_env.py           # .venv and .venv-pypy, vr4300-python at its pin (pyproject.toml)
python3 -I "$EMU_TOOLS_GPL/tools/n64-pi-dma-test/fetch.py"   # the PI DMA dumps (emu-tools-gpl)
# Dillon's and krom's ROMs: read in place from ../vr4300-python/reference (its fetch scripts),
# or DILLON_N64_TESTS / KROM_N64
```

The core: vr4300-python pinned at `03e5131` (its `ad92786` plus CACHE with no effect until
rung 4, a fix this board raised: a 6102 IPL3 stops at its first CACHE otherwise).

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
- `reference/src/rsp-ruination` (no licence): move to emu-tools-gpl when M2 needs it
  (LICENCE-ISSUES row 43).
- The bus costs, the RDRAM model's current threshold, U18 and C3: provisional
  (decisions.md, "Chip-level choices made in M1").

## Next

M2 (SP interface, IMEM/DMEM rules, SP DMA, rsp-python's scalar then vector unit) with
vr4300-python rung 2; then nemu64-test's groups through the board.
