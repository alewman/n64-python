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

## M2b: rsp-python's rung 2 on the board, the CPU/RSP collision rule (era3-42)

Measured on the tree of `2ea6983` (2026-12-04), PyPy 7.3.23, `nice taskset -c 0-19,21-31`,
3 jobs, shared machine (load 25-30). Cores: vr4300-python `03e5131`, rsp-python `4d69e27`
(its rung 2: the COP2 moves and every vector load and store; `_fetch` for the board).

| Judge | Command | Count |
| --- | --- | --- |
| krom's RSPTest/CP2/LOADSTORE: LTV (LTV, STV), LWV (LWV, SWV), TransposeMatrix (the LTV/SWV and STV/LTV transposes) | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python` (about 25 s; all 20) | **3 / 3 PASS**, each pixel-identical to its picture (480 / 480 rows) |
| M2a's 17 krom programs (RSPTest/CPU, MEM/IMEM, DMAAlignment-SP) | the same | **17 / 17 PASS**, 17 / 17 match their pictures' verdict text (13 pixel-identical, as at M2a); all 20: **20 / 20**, 16 pixel-identical |
| krom's LOADSTORE/TransposeMatrixVMOV, the rest of CP2, XBUS | not run | VMOV and the computational rows (rsp-python rungs 3-5); the RDP (M4) |
| nemu64-test `op_vector_loads`, `op_vector_stores`, `op_mfc2_mtc2`, `op_cfc2_ctc2`, the scalar `rsp` group | not run on the board | era3-28's `validation/run_nemu64.py` has not landed (checked 2026-12-04). Their expectations run as rsp-python's unit tests on the core (`tests/test_loadstore.py`, 59; `tests/test_scalar.py`, 84) |
| M1's judges, unchanged | M1's commands above | Dillon **26 / 26**; krom CPUTest **44 / 45** (44 / 44 pictures, 41 pixel-identical); PI DMA **24,512 / 24,512**, timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **47 passed** (15 M1 + 23 M2a + 9 M2b), CPython 3.14.4 and PyPy |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` (about 6 min) | **18 / 18 caught** (M1's 5, M2a's 8, M2b's 5: the RSP's write not lost, its read not the CPU's data, its fetch ignoring the CPU's IMEM access, the collision one instruction late, the plain core bypassing the board) |

What M2b built: `BoardRSP` in `sp.py` (the core's `_fetch` and `_dmem_*` overridden: DMEM
accesses of every width, the vector unit's byte by byte, go through the board) and the
collision rule (decisions.md, "Chip-level choices made in M2b"); the CP2 family in
`validation/run_krom_rsp.py`; rsp-python repinned; `reference/src/rsp-ruination` moved
aside unopened and its pin dropped (LICENCE-ISSUES row 43, the MIT half).

Verified versus assumed: verified are krom's LOADSTORE verdicts and pictures (tier 3,
capture unverified) on the board, and nemu64-test's rung-2 facts on the core. Assumed: the
collision rule's timing (the RSP instruction in the CPU access's RCP cycle) and byte lanes
(HYPOTHESIS; no program we hold races the two processors in SP memory, and every judge
above reads DMEM only after the RSP halts), the RSP's DMEM access width (rsp-python P13),
everything about DMA and RSP timing (M6).

## M2c: rsp-python's rung 3 on the board, krom's CP2 multiply programs (era3-43)

Measured on the tree of `556a23a` plus this milestone's pin and smoke list (2026-12-04), PyPy 7.3.23, `nice taskset
-c 0-19,21-31`, 4 jobs, shared machine. Cores: vr4300-python `03e5131`, rsp-python
`9759b15` (its rung 3: the multiplies, the 48-bit accumulator, the clamps, VRNDP/VRNDN,
VMACQ, VSAR). The board's code is unchanged: the pin, and seven programs in the runner's
smoke list.

| Judge | Command | Count |
| --- | --- | --- |
| krom's RSPTest/CP2 VMULF (VMULF, VMULU), VMACF (VMACF, VMACU), VMUDL (VMUDL, VMUDM), VMUDN (VMUDN, VMUDH), VMADL (VMADL, VMADM), VMADN (VMADN, VMADH), VSAR (VMADN, VSAR) | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python` (about 36 s; all 27) | **7 / 7 PASS**, each pixel-identical to its picture (480 / 480 rows) |
| M2a's 17 and M2b's 3 krom programs | the same | unchanged: **20 / 20 PASS**, 20 / 20 verdict text; all 27: **27 / 27**, 27 / 27 verdict text, 23 pixel-identical |
| krom's CP2 programs left | not run | VABS, VADD, VAND, VCL, VCR, VEQ, VLT, VNOP, VOR, VSUB, VXOR, SORT, LOADSTORE/TransposeMatrixVMOV, VRCP, VRCPH, VRCPL (rsp-python rungs 4-5); RESERVED; XBUS (the RDP, M4) |
| nemu64-test `op_vmu*`, `op_vma*`, `op_vmulq`, `op_vmacq`, `op_vrnd*`, `op_vsar`, the multiply stress tests | not run on the board | era3-28's `validation/run_nemu64.py` has not landed (checked 2026-12-04). Their expectations run as rsp-python's unit tests on the core (`tests/test_multiply.py`, 72; the stress tests' models on a sample) |
| M1's judges, unchanged | M1's commands above | Dillon **26 / 26**; krom CPUTest **44 / 45** (44 / 44 pictures); PI DMA **24,512 / 24,512**, timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **47 passed**, CPython 3.14.4 and PyPy (unchanged) |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` | **18 / 18 caught** (unchanged: the board's code did not change; run with rsp-python `9759b15`) |

Verified versus assumed: verified are krom's seven multiply verdicts and pictures (tier 3,
capture unverified) on the board, and nemu64-test's rung-3 facts on the core. Assumed: as
M2b, and rsp-python's P17 and P20 (VSAR e = 15; the multiplies leaving the flags alone).

## M2d: rsp-python's rungs 4-5 on the board, the rest of krom's CP2 (era3-45)

**M2's vector unit is complete (rsp-python rungs 2-5)**: moves, loads and stores (M2b),
multiplies and the accumulator (M2c), adds, compares, clips, merge, logic, VMOV, the
undocumented rows and the reciprocal unit (M2d). M2's exit clauses that remain: nemu64-test
`rsp_timing` and rsp-python rung 6 (the pipeline: dual issue, latencies, stalls, the pairing
bug, and the undocumented rows' late accumulator write below), with M6's SP DMA and RSP
timing; nemu64-test's `rsp` groups through the board when era3-28's runner exists.

Measured on the tree of `1018c07` plus this milestone's pin and smoke list (2026-12-07),
PyPy 7.3.23, `nice taskset -c 0-19,21-31`, 3 jobs, shared machine. Cores: vr4300-python
`03e5131`, rsp-python `8c574c0` (rungs 4-5). The board's code is unchanged: the pin, and
`validation/run_krom_rsp.py`'s smoke list (all of CP2), its rule for a picture-identical
screen without verdict cells (SORT) and its list of classified programs.

| Judge | Command | Count |
| --- | --- | --- |
| krom's RSPTest/CP2, the 28 programs left: LOADSTORE/TransposeMatrixVMOV, VABS, VADD, VAND, VCL, VCR, VEQ, VLT, VNOP, VOR, VSUB, VXOR, VRCP, VRCPH, VRCPL, SORT and the twelve RESERVED | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python` (about 4 min; all 55) | **21 / 28 PASS** (the 15 named rows' programs, each matching its picture's verdict text, 13 pixel-identical, VCL and VCR laid out a line apart from their pictures; SORT pixel-identical, 240 / 240, its screen has no verdict cells; RESERVED V056 (V46, V47), VADDB (VADDB, VACCB), VRNDP (VRNDP, VRNDN), VSUBB (VSUBB, VSUCB), VSUT (VSUT, VSAD)); **7 classified**, 0 unexplained (below) |
| all of krom's RSPTest/CP2 (38) | the same | **31 PASS, 7 classified** |
| M2a-M2c's 27 krom programs | the same | unchanged: **27 / 27 PASS**, 27 / 27 verdict text; all 55: **48 PASS, 7 classified**; 48 / 55 match their pictures' verdict text, 38 pixel-identical |
| rsp-ruination's vector model (a detector, OBSERVED) | from ../rsp-python: `EMU_TOOLS_GPL=... python3 validation/run_rsp_ruination.py --python .venv-pypy/bin/python` (about 40 s) | on the core, not the board: 1,310,720 stream records all equal; 81,920 random-state records equal or in five classes, **0 unexplained** (rsp-python docs/status.md) |
| nemu64-test `op_vector_arithmetic`, `op_vmov_vrcp`, `stresstests_div` | not run on the board | era3-28's `validation/run_nemu64.py` has not landed (checked 2026-12-07). Their expectations run as rsp-python's unit tests on the core (`tests/test_arith.py`, 41; `tests/test_reciprocal.py`, 20; the stress tests on a sample) |
| M4a's krom RDPTest (its RSP program writes the DPC by MTC0) | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python` | unchanged: **2 / 2 PASS** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **81 passed**, CPython 3.14.4 and PyPy (unchanged) |
| M1's judges and the seeded faults | their commands above | not re-run: neither the board's code nor vr4300-python changed, and M1's programs start no RSP code; the 24 board faults touch modules this milestone did not change |

The seven classified (`CLASSIFIED` in the runner): **VMULQ** (VMULQ, VMACQ) passes the ROM's
own checks, but its picture's lines sit one or two pixels from ours from row 40 on (a
different build of the ROM; values the same by eye). In **VEXTT, VEXTQ, VEXTN, VSAC, VACC
and V073** the first row passes (VEXTT, VEXTQ, VEXTN, VSAC; V073 is V59) and the second's
ACCUM_LO differs from krom's check data and picture: VINST, VINSQ, VINSN, VSUM, V30 and V31
(VACC's two), VNULL. rsp-python follows nemu64-test there, whose `op_vector_arithmetic`
asserts on consoles that these rows write ACCUM_LO = vs + vt<e(i)> (VNULL nothing), reading
the accumulator three instructions after the row; krom reads it one instruction after, and
its V30/V31 picture shows each run's ACCUM_LO equal to the previous run's sum. A late
accumulator write is the likely reading (nemu64-test notes that VSUM, V30 and V31 need three
instructions after a multiply): HYPOTHESIS for rung 6, settled by a console run with zero to
three instructions between each row and VSAR. Not fixed to match either side.

Verified versus assumed: verified are krom's 31 CP2 verdicts (tier 3, capture unverified)
on the board and nemu64-test's rung-4 and rung-5 facts on the core. Assumed: the classified
programs' reading (above); rsp-python's P23 (the single-lane rows leave the flags alone:
OBSERVED only) and the rest of its open choices; all RSP timing (rung 6).

## M4a: the RDP's front end, FILL and COPY, rectangles, TMEM loads (era3-46)

Measured on the tree of `0cd1d43` (2026-12-07), PyPy 7.3.23, `nice taskset -c 0-19,21-31`,
4 jobs at most, shared machine (load 50-60). Cores unchanged: vr4300-python `03e5131`,
rsp-python `9759b15`. What was built: `src/n64_python/rdp/` (docs/rdp.md, "M4a as built").

| Judge | Command | Count |
| --- | --- | --- |
| krom's RDPTest/CPU and RDPTest/RSP (the DPC through the CPU from RDRAM, and through the RSP's MTC0 from DMEM over the XBUS; FILL to RGBA32) | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python` (about 10 s) | **2 / 2 PASS**: their own checks pass (START, END, CURRENT, STATUS: 0x80 and 0x81); **222 / 240** rows pixel-identical each, the 18 others all in the CLOCK, BUFBUSY and PIPEBUSY lines, where the pictures show 0 (classified: the counters are timing, HYPOTHESIS; DOC and TEST ROM say DPC_CLOCK runs from power on) |
| krom's RSPTest/XBUS | not run | its RSP code is scalar and its list's FILLs run, but its later rectangles are 1-cycle with the blender and Z (M4b) |
| nemu64-test `rdp` (6 interface tests; `filled_triangle`) | not run on the board | era3-28's `validation/run_nemu64.py` has not landed (checked 2026-12-07); the six interface tests are restated in `tests/test_m4a.py`; `filled_triangle` is a 1-cycle triangle (M4b) |
| parallel-rdp, detector (tier 5) | `sh scripts/parallel_rdp/build.sh "$SCRATCH/prdp"`, then `PARALLEL_RDP_RUN="$SCRATCH/prdp/build/prdp_run" python3 validation/detect_parallel_rdp.py --random 240 --seed S` for S in 46, 1, 2, 3 (headless on Mesa's lavapipe; about 1 min each) | **1007 / 1012** cases identical, the final TMEM identical in all four runs; the 5 differences classified (rdp.md): COPY to an 8-bit image (the named case, once a run: ours HYPOTHESIS) and one FILL pixel at x = the image's width (parallel-rdp does not write it; DOC: the width has no effect) |
| M1's and M2's judges, unchanged | their commands above | Dillon **26 / 26**; krom CPUTest **44 / 45** (44 / 44 pictures, 41 pixel-identical); krom RSPTest **27 / 27** (27 / 27 verdict text, 23 pixel-identical); PI DMA **24,512 / 24,512**, timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **81 passed** (47 earlier + 34 M4a), CPython 3.14.4 and PyPy |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` (about 8 min) | **24 / 24 caught** (M1's 5, M2a's 8, M2b's 5, M4a's 6: LOAD_BLOCK without the odd-line swap, TLUT entries stored once, the scissor ignored, FILL writing 32 bits a step, the DP interrupt without SYNC_FULL, DPC_END below START wrapping; each caught by `tests/test_m4a.py`). Run while the tree moved from `1317879` to `0cd1d43`: `rdp/` was the same as at `0cd1d43` for faults 19-24; M1's and M2's faults touch modules that did not change |

`tests/test_m2a.py`'s c9 case now writes 0xABC8: DPC_END's low three bits read 0 since the
DPC registers stopped being storage (DOC; TEST ROM).

Verified versus assumed: verified (tier 3, capture unverified) are krom's two RDPTest
programs: the DPC registers' values after a list from RDRAM and from DMEM, and a FILL to a
32-bit image; nemu64-test's interface facts (TEST ROM, as unit tests). Fidelity to a
detector (tier 5, not hardware): COPY and the loads against parallel-rdp. Assumed: all of the
RDP's time (decisions.md, "Chip-level choices made in M4a": work done inside the register
write, the timing table feeding only the counters), the fractional-edge rules (OBSERVED from
parallel-rdp), the COPY corners, the FLUSH and hang states.

## M4b: 1- and 2-cycle mode (era3-47)

Measured on the tree of `6db8c5d` (2026-12-07; the docs commit after it changes no code but
docstrings and `tests/test_m4b.py`'s two added checks), PyPy 7.3.23, `nice taskset -c
0-19,21-31`, 4 jobs at most, shared machine (load 50-60). Cores unchanged: vr4300-python
`03e5131`, rsp-python `8c574c0`. What was built: rdp.md, "M4b as built".

| Judge | Command | Count |
| --- | --- | --- |
| krom's RSPTest/XBUS (1-cycle fill rectangles with Z over the XBUS) and RDPTest/CPU, RDPTest/RSP | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 2` (about 40 s) | **3 / 3 PASS**: XBUS's distinct lines identical to its picture (5 / 5; 234 / 240 rows identical, the picture repeating a line at three edges); the two RDPTest programs unchanged (222 / 240 rows, the counter lines) |
| nemu64-test `filled_triangle` (TEST ROM, restated) | in the unit tests | 5 named triangles and 4 scissor sweeps (88 scissors) pass; the randomized test not adopted (21 / 100 of its seed-0 trapezoids differ from its CPU model: rdp.md, finding) |
| tex_sampling_rom | not run | **owed** (no ROM, needs libultra and a MIPS GCC; no expected pictures) |
| parallel-rdp, detector (tier 5) | `PARALLEL_RDP_RUN=... python3 validation/detect_parallel_rdp_m4b.py --random 100 --seed S --family F` (about 1-2 min each; the build as M4a) | `plain` seeds 1, 2, 3: **300 / 300**; `aa` seed 3: **100 / 100**; `extra` seed 5: **99 / 100** (classified: 1-cycle TEX1's tile under the LOD); `lags` seed 3: **77 / 100**, and **100 / 100** with `--their-lags` (every difference is the hazards' lags) |
| M4a's detector cases | `validation/detect_parallel_rdp.py` | not re-run: FILL/COPY code unchanged |
| M1's and M2's judges | their commands above | Dillon **26 / 26**; krom CPUTest **44 / 45** (44 / 44 match their pictures' verdict text, 41 pixel-identical, as at M1); krom RSPTest **48 PASS, 7 classified** of 55 (48 / 55 match their pictures' text, 38 pixel-identical, as at M2d) |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **119 passed** (81 earlier + 38 M4b), CPython 3.14.4 and PyPy |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 25` (about 10 min) | **8 / 8 caught** (M4b's eight: edge slope sign flipped, perspective divide skipped, combiner A/B swapped, bilinear without the 3-point mode, 2-cycle COMBINED reading the current pixel, dither always on, unsynced changes never corrupting, the AA-off rule ignoring the first sample; each caught by `tests/test_m4b.py`). The first run caught 6 / 8 (the slope and 3-point faults passed tests with vertical edges and a symmetric footprint); two checks were added and the eight re-run. Faults 1-24 not re-run: their modules are unchanged but `rdp/core.py` and `rdp/interface.py` (M4a's faults there still apply as text and are caught by `tests/test_m4a.py`, which passes) |

Verified versus assumed: verified (tier 3, capture unverified) is krom's XBUS picture: 1-cycle
rectangles with the blender's first cycle, Z compare and update from the primitive depth, on
a 16-bit image; verified as TEST ROM restatements, nemu64-test's whole-pixel and scissored
triangles. Fidelity to a detector (tier 5, not hardware): the edge walker's subpixel rules,
interpolation, the divide, texturing, the combiner, blender, dither, coverage and Z against
parallel-rdp. Assumed (decisions.md, "Chip-level choices made in M4b"): the lags' corners,
the corruption window's alignment and its TBC rows, the blender's divide, the noise, RH#004,
the 1-cycle LOD_FRACTION, the 9th bits' lane order.

## Environment

```sh
python3 scripts/setup_env.py           # .venv and .venv-pypy, vr4300-python and rsp-python at their pins (pyproject.toml)
python3 -I "$EMU_TOOLS_GPL/tools/n64-pi-dma-test/fetch.py"   # the PI DMA dumps (emu-tools-gpl)
# Dillon's and krom's ROMs: read in place from ../vr4300-python/reference (its fetch scripts),
# or DILLON_N64_TESTS / KROM_N64
```

The cores: vr4300-python pinned at `03e5131` (its `ad92786` plus CACHE with no effect until
rung 4, a fix this board raised: a 6102 IPL3 stops at its first CACHE otherwise);
rsp-python pinned at `8c574c033a56a9948d306d1c3af3480334710287` (rungs 1-5: the scalar unit
and the whole vector unit; M2d).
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
- `reference/src/rsp-ruination` (no licence): moved aside unopened on 2026-12-04 (M2b) to
  `/data/backup/n64-python-reference-unlicensed-2026-12-04/rsp-ruination`, its pin dropped;
  rsp-python rung 4 reads it only through emu-tools-gpl `tools/rsp-ruination` (era3-44).
- M2a's open corners: SP DMA timing, DMA_BUSY/DMA_FULL and the double-buffered queue (M6
  with nemu64-test `timing`); CPU/RSP collisions in DMEM/IMEM (M2b); single step's bugs;
  the RSP's IBIST register. nemu64-test's `rsp` scalar group and `sp_memory` through
  era3-28's runner when it exists.
- M2b's open corners: the collision rule's timing and byte lanes (a racing probe would
  settle them; none held); a CPU access during an SP DMA moving the DMA's address (needs
  DMA timing, M6); nemu64-test `op_vector_loads`, `op_vector_stores`, `op_mfc2_mtc2`,
  `op_cfc2_ctc2` and the scalar `rsp` group through the board when era3-28's runner lands
  (`python3 validation/run_nemu64.py`, not written yet).
- M2c's open corners: nemu64-test's rung-3 groups (`op_vmu*`, `op_vma*`, `op_vmulq`,
  `op_vmacq`, `op_vrnd*`, `op_vsar`, the multiply stress tests: about 1h20 each on a
  console, so a board run would be a sample) through the same runner.
- M2d's open corners: the six classified RESERVED programs (the undocumented rows'
  accumulator write timing, rung 6); nemu64-test's `op_vector_arithmetic`, `op_vmov_vrcp`
  and `stresstests_div` through the board when era3-28's runner lands; `rsp_timing` and
  rsp-python rung 6 for M2's exit.
- M4b's open corners (M4c): chroma key, COPY-mode triangles, FILL-triangle hazards, the span
  buffers, the RDP's time for its writes; tex_sampling_rom, libdragon's rdpq tests and
  nemu64-test's `rdp` group (the randomized `filled_triangle` finding) as judges; the
  choices in decisions.md's M4b table.
- M4a's open corners: the RDP's time (the counters' values, CMD_BUSY, a FILL racing the CPU;
  M4b and M6); COPY to 8-bit images (parallel-rdp differs); pixels beyond the image's width
  (parallel-rdp does not write them); FLUSH and the SYNC_FULL hang hazards; the random
  alpha threshold in COPY; nemu64-test's `rdp` group through era3-28's runner when it lands.
- The bus costs, the RDRAM model's current threshold, U18 and C3: provisional
  (decisions.md, "Chip-level choices made in M1").

## Next

M4c (chroma key, COPY triangles, the RDP's time; tex_sampling_rom with an open build,
libdragon's rdpq tests, nemu64-test's `rdp` group through era3-28's runner),
the RSP, DMA and RDP timing with M6 (rsp-python rung 6 and nemu64-test `rsp_timing` close
M2). nemu64-test's `rsp` groups (scalar, rung 2, rung 3) and `sp_memory` once
era3-28's runner exists.
