<!-- SPDX-License-Identifier: MIT -->
# n64-python

> **Lineage:** **n64-python** → n64-rust → n64-rust-fast ·
> fixes start in n64-python and flow down by merges ·
> [family charter](https://github.com/alewman/emulator-lineage/blob/main/docs/charter.md)

A readable, pure-Python **Nintendo 64** board, and the family's specification of one: the
RCP (the SP interface, the RDP, and the MI, PI, SI, AI, VI and RI interfaces), RDRAM, the
PIF and the CIC, controllers, paks and save types, composing two pinned cores:
[vr4300-python](https://github.com/alewman/vr4300-python) (the CPU, with its caches and its
pipeline's time) and [rsp-python](https://github.com/alewman/rsp-python) (the RSP: the
scalar unit, the whole vector unit and the pipeline's time). The Rust tiers are built:
[n64-rust](https://github.com/alewman/n64-rust) transcribes this board line by line,
identical at every CPU instruction (it carries `6db96d9`, 2026-12-13; the 2026-12-18 and
2026-12-19 changes are still owed), and
[n64-rust-fast](https://github.com/alewman/n64-rust-fast) is its speed tier, every cycle
unchanged.

**Status (2026-12-20): milestones M1 to M6, R3 (save states) and R4 (the PIF boot) are
built, and commercial cartridges play in step with ares.** The board boots from the
cartridge's own IPL3 after a functional IPL1-IPL2, or from the player's own PIF boot ROM
with the CIC exchange modelled (8 / 8 handovers agree with MAME's). Its test-ROM judges
([docs/status.md](docs/status.md)): Dillon's n64-tests **26 / 26**; nemu64-test's base build,
every failure classified, and its Timing build **26 / 26**; krom's CPU, RSP, RDP, VI,
FrameBuffer, Input and Sound programs against their pictures and buffers; rasky's PI DMA
hardware dumps **24,512 / 24,512**; libdragon's test suite **101 / 107** (the one failure is
the test's own at that pin), mimi **8 / 8** and n64_controller_test **7 / 7**; SaveTest-N64
**5 / 5** save types. M6 is open where no judge is held yet: DMA durations and the RSP's
and RDP's cycle counts.

In play, each picture matched to ares's on the same controller script:

- **Super Mario 64** crosses the castle grounds and the bridge, through Lakitu's message
  and the front door into the lobby;
- **Mario Kart 64** races Luigi Raceway's first hairpin to an item box; **F-Zero X**
  reaches a race (Mute City) from power-on;
- **Star Fox 64** steers through Corneria's sea and city;
- **The Legend of Zelda: Ocarina of Time** (out of Link's house into Kokiri Forest, Saria's
  greeting), **Banjo-Kazooie** (Spiral Mountain into Banjo's house) and **GoldenEye 007**
  (the Dam, walking and firing), continued from n64-rust-fast's save states, byte-identical
  where both tiers ran;
- **Super Smash Bros.** in a 1P fight: 157 / 157 pictures the same at a steady lag;
- fifteen more cartridges' attract modes (Paper Mario, Kirby 64, Wave Race 64, Conker's Bad
  Fur Day and others): the same scenes in step, no rendering fault found.

Where the board and ares part, the reason is named: ares's RDP takes no time (GoldenEye
007's opening runs at half speed on the board, whose RDP time is DOC's lower bound), and
ares charges cached loads and stores a PClock more than nemu64-test's Timing build says
(Super Smash Bros.'s opening pick and some long timing reads follow from it).

**Evidence.** Every behaviour carries its evidence tag (MEASURED, DIE, TEST ROM, DOC,
OBSERVED, FITTED, HYPOTHESIS; [docs/decisions.md](docs/decisions.md)). The test ROMs whose
verdicts come from consoles are this board's hardware judges; ares, MAME and parallel-rdp
are detectors run as programs, so agreeing with them is OBSERVED, and "in step with ares" is
not "matches the hardware". No capture of a console's VI output, DMA times or RDP times is
held, so the VI's filters and the RDP's time are fitted or documented, not measured.

**What a Python N64 can be:** the specification and a test runner, not a player (about 3 s
a field under PyPy; [docs/domains-and-speed.md](docs/domains-and-speed.md)).

Start with [docs/start-here.md](docs/start-here.md), then
[docs/handoff-brief.md](docs/handoff-brief.md).

```sh
python3 scripts/setup_env.py                           # .venv, .venv-pypy with both cores at their pins
python3 validation/run_dillon.py --python .venv-pypy/bin/python   # M1 judges (docs/status.md)
PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py   # nemu64-test, all groups
python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python # M2a-M2d judges
python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python # M4a-M4c judges
python3 validation/run_krom_sound.py --python .venv-pypy/bin/python --out DIR  # M3 AI judge
python3 validation/run_krom_vi.py --python .venv-pypy/bin/python  # M3 and M5 krom judges
python3 validation/run_savetest.py --python .venv-pypy/bin/python --out DIR  # M5 SaveTest-N64
MAME_ROMPATH=... NO_INTRO_DIR=... python3 validation/run_pif_boot.py --python .venv-pypy/bin/python --mame  # R4 PIF boot
python -I scripts/fetch_references.py                  # test ROMs, comparators -> reference/src/
python -I scripts/fetch_wiki.py                        # pinned n64brew revisions -> reference/wiki/
NO_INTRO_DIR=... python -I scripts/census_nointro.py   # -> tests/detectors/census-nointro-n64.txt
```

Nothing fetched is committed. Nintendo's PIF ROM, CIC and IPL3 code are never committed,
copied or read; most fetched test ROMs carry Nintendo's 6102 IPL3 in their headers: run only.
Cartridges are the player's own, found through `NO_INTRO_DIR`.

Licence: MIT (LICENSE). Every source file carries an SPDX header. Notices for the permissive
sources whose facts are cited: [NOTICE.md](NOTICE.md); what was read and how:
[docs/provenance.md](docs/provenance.md).

## History

Each milestone as it was reached; the counts are those of the day, kept as measured.

**M1 (2026-12-04):** the bus responder (the memory map, its freezes and open bus),
RDRAM with its 9th bit and the registers an IPL3 initialises, the PI (direct I/O and DMA),
the MI, a functional IPL1-IPL2 after which the cartridge's own IPL3 runs on
vr4300-python (pinned `03e5131`), and a frame-buffer reader. Measured at
`7e54535` ([docs/status.md](docs/status.md)): Dillon's n64-tests **26 / 26**; krom's
CPUTest/CPU **44 / 45** (44 / 44 match their pictures' verdict text; the timing program
waits for the CPU's caches); rasky's PI DMA hardware dumps **24,512 / 24,512** records
identical; seeded faults 5 / 5. **M1 passed on 2026-12-07** (era3-28): nemu64-test's whole
base build runs on the board (`validation/run_nemu64.py`, about 5 minutes): its M1 groups
cart_memory 21 / 22, rdram 10 / 10, mi 5 / 5, startup 2 / 2, and 983 / 1040 tests in all,
every failure classified (the caches and Status.RE not yet in the core, one timing row, one
FCR0 row where two tier-3 sources disagree); vr4300-python pinned `492d6b9`.

**M2a (2026-12-04):** the SP interface completed (SP_STATUS, the semaphore, SP DMA with its
latched addresses, rows and skips, single step, the SP interrupt) and
rsp-python pinned at `9794500` (its scalar unit), stepped one instruction
per RCP cycle in the board's timeline. Measured at `d8cb90d`: krom's RSPTest/CPU **14 / 14**,
RSPTest/MEM/IMEM and both DMAAlignment-SP programs pass (all 17 match their pictures'
verdict text); M1's judges unchanged; seeded faults 13 / 13. Decisions:
[docs/decisions.md](docs/decisions.md).

**M2b (2026-12-04):** rsp-python pinned at `4d69e27` (its rung 2: the COP2 moves and every
vector load and store), the RSP's DMEM accesses through the board, and the CPU/RSP
collision rule in SP memory (DOC for what happens, HYPOTHESIS for when). Measured at
`2ea6983`: krom's RSPTest/CP2/LOADSTORE **3 / 3** pixel-identical (LTV, LWV,
TransposeMatrix), M2a's 17 and M1's judges unchanged; seeded faults 18 / 18.

**M2c (2026-12-04):** rsp-python pinned at `9759b15` (its rung 3: the multiplies, the
48-bit accumulator, the clamps, VRNDP/VRNDN, VMACQ, VSAR). krom's RSPTest/CP2 VMULF, VMACF,
VMUDL, VMUDN, VMADL, VMADN and VSAR **7 / 7** pixel-identical; the 20 earlier krom RSP
programs and M1's judges unchanged ([docs/status.md](docs/status.md)).

**M2d (2026-12-07):** rsp-python pinned at `8c574c0` (its rungs 4-5: adds, compares,
clips, merge, logic, VMOV, the undocumented rows, the reciprocal unit): the vector unit is
complete. All 38 of krom's RSPTest/CP2 programs run: **31 PASS, 7 classified** (six where
krom's RESERVED check data and nemu64-test disagree about an undocumented row's
accumulator, one picture laid out apart), 0 unexplained; the 27 earlier krom RSP programs
unchanged. M2's exit still needs rsp-python rung 6 and nemu64-test `rsp_timing`.

**M4a (2026-12-07):** the RDP begins, as a board package (`n64_python.rdp`): the DPC
interface (command DMA from RDRAM and over the XBUS from DMEM, the pending transfer, the
status bits and counters, SYNC_FULL raising the DP interrupt), every command's length, the
state, TMEM with LOAD_BLOCK, LOAD_TILE and LOAD_TLUT, FILL rectangles and COPY texture
rectangles (plain, flipped, with a TLUT). The RDP does its work inside the register write
that starts it (no time yet: HYPOTHESIS). Measured at `0cd1d43`: krom's RDPTest/CPU and
RDPTest/RSP **2 / 2** (their checks pass; every picture row identical but the three counter
lines, which the pictures show as 0); parallel-rdp as a detector **1007 / 1012** cases
identical; earlier judges unchanged ([docs/rdp.md](docs/rdp.md), "M4a as built").

**M4b (2026-12-07):** 1- and 2-cycle mode: triangles (the edge walker, 8-sample coverage,
shade, S/T/W and Z interpolated, the perspective divide), rectangles as left-major
triangles, texture sampling (every format, the TLUT, clamp/mirror/mask, the 3-point filter,
the mid-texel average, the YUV step, the LOD), the combiner, the alpha fixups and compare,
dither, the blender, coverage and Z. Decision 4's model: spans evaluated in the RDP's order
with the hazards' one-pixel lags (RH#001-003, the 2-cycle bugs) as a table, and n64brew's
unsynced-attribute corruption table applied to the pixels still in the pipeline. krom's
RSPTest/XBUS **PASS** (its picture's distinct lines), nemu64-test's `filled_triangle`
triangles and scissor sweeps pass as unit tests, parallel-rdp as a detector identical on
**499 / 500** random cases outside the lags (every lag difference attributed); the
arithmetic is OBSERVED from parallel-rdp, so it is fidelity to a detector, not hardware
accuracy ([docs/rdp.md](docs/rdp.md), "M4b as built"). **Rewritten clean-room on
2026-12-07** (era3-55, Aubrey's decision "C"): the four M4b modules were moved aside unread
and written again from n64brew and black-box probes of parallel-rdp (never its source);
krom 3 / 3, nemu64-test `rdp` 6 / 6, unit tests 122 / 122, M4b's seeded faults 10 / 10; the
detector now agrees on 291 / 300 `plain` cases (was 300), `aa` 84 / 100, `extra` 83 / 100,
every difference classified ([docs/status.md](docs/status.md)).

**M3 and M5 (2026-12-08):** the VI (the line counter with fields, V_INTR's rules and its
odd-field erratum, line-by-line scan-out with the scale registers, the AA filter and divot
from SGI's patent US 5,742,277, dedither and gamma as HYPOTHESIS, the documented errata) and
the AI (the double buffer, the interrupt at a buffer's start, the delayed carry, the sample
stream); the SI and the PIF's joybus frame, the controller, Controller Pak, Rumble Pak,
EEPROM 4K/16K, RTC, SRAM and FlashRAM. krom's InterruptVI, ExceptionVIIntrDisabled, both
VI scrolling programs, the four FrameBuffer programs and two of three Input programs pass
(the third's picture records the author's input); SaveTest-N64 detects each fitted save type
(5 / 5); krom's CoverageTest picture is MAME's (a detector): 2,079 of 75,840 pixels differ.
No picture of a console's VI output is held, so the filters' arithmetic is not judged on
hardware ([docs/validation.md](docs/validation.md), "M3 and M5 results").

**M4c and the owed judges (2026-12-08):** COPY-mode triangles, the FILL/COPY triangle span,
the right-major FILL triangle's hang, chroma key (DOC's formula; no detector models it) and
the RDP's time as SYNC_FULL's interrupt and DPC_STATUS show it; parallel-rdp agrees on
297 / 300 COPY and 297 / 300 FILL triangle cases. krom's Sound programs: the AI's stream
equals each PCM program's own buffer and ares's DAC samples; krom's CoverageTest: ares and
MAME agree and the board's AA filter differs (a lead).

**M6 (2026-12-08):** with vr4300-python's rungs 4 (the caches) and 5 (the pipeline's time)
and the board's RDRAM read time fitted to nemu64-test's timing rows, nemu64-test's Timing
build passes 26 / 26 (1604 values); DMA durations and the RSP's and RDP's cycle counts are
still owed ([docs/status.md](docs/status.md), "M6").

**M6, fifth sitting (2026-12-09):** RCP register reads take 10 SClocks, fitted to krom's
CPUTIMINGNTSC and CP1TIMINGNTSC (their counts now 0.1-1.7 % from the author's console, were
up to 51 %); the VI's AA filter and dedither re-fitted to ares by black-box probes (krom's
CoverageTest now identical to ares dot for dot); the PI's DMA interrupt on the board's
timeline, after which **Super Mario 64 (USA) boots to its title screen** on the board
([docs/status.md](docs/status.md), "M6, fifth sitting").

**R3, save states (2026-12-10):** the format both tiers write and read, owned here
([docs/savestate.md](docs/savestate.md)): a census per part (every attribute state or
declared not state, checked by a test), the `N64STATE` container (chunks, a version, a
CRC-32), and a reader that refuses anything unknown. A state saved mid-run and loaded into
a freshly wired console with blank devices continues identically on Dillon's 26, krom's
RDP and RSP programs, SaveTest-N64 with each save type, and Super Mario 64 (USA) and Star
Fox 64 (USA), including states taken while the RSP runs and an RDP SYNC_FULL is due
([docs/status.md](docs/status.md), "R3").

**M6, seventh sitting (2026-12-10): the RDP's noise.** Star Fox 64 (USA)'s lens flare lost
its halo on the board: replaying the game's own RDP frame (`validation/rdp_replay.py`, new:
the board's RDRAM and command words through ares and through the board's RDP) showed ares
drawing the halo from the board's list, and bisecting it found the RGB and alpha noise
dithers unmodelled. The noise source is now three LFSRs (DOC: n64brew and the console study
it links), feeding NOISE and both noise dithers (their phase and bit use HYPOTHESIS): the
replayed frame's mean level is 104.0 against ares's 103.5 (was 92.8), and the running game
draws the halo as ares does ([docs/rdp.md](docs/rdp.md), "Noise").

**R4, the PIF boot (2026-12-12):** `N64.pif_boot(cart, pif_rom)` runs the player's PIF boot
ROM (found through `MAME_ROMPATH`, run and never read) from the VR4300's reset vector, with
the PIF's power-on exchange with the cartridge's CIC (`cic.py`: seeds and IPL2 checksums from
n64brew), lockout and checksum commands modelled; the functional boot stays the default.
`validation/run_pif_boot.py` judges one by the other at the IPL3's first instruction and at
the game's, and against MAME's handover: **8 / 8** cases (Dillon's, krom's, nemu64-test's
libdragon IPL3, and Super Mario 64, Star Fox 64, Banjo-Kazooie, Ocarina of Time and F-Zero X:
CICs 6101, 6102, 6103, 6105, 6106). The real IPL2 passes the PIF's compare against the
documented checksum for each CIC. Found: IPL2 loads DMEM from 0x40 only (boot.py fixed, C15),
and a 6105 IPL3 needs the `ra` IPL2 leaves, which the functional boot now sets as observed
on the PIF boot (Aubrey's ruling, 2026-12-12: 6105 cartridges boot both ways);
the 6105 run-mode challenge stays unanswered (U10) ([docs/status.md](docs/status.md), "R4").

**The libdragon test ROMs (2026-12-12):** built from source in emu-tools-gpl
`tools/n64-testroms` (open IPL3, SHA-1s repeatable) and run by `validation/run_libdragon.py`:
libdragon's test suite **101 / 107** (emulator build; the one failure is the test's own at
that pin, as on ares) and **94 / 107** (console build: timing rows and one Count-phase
finding reported to vr4300-python); mimi **8 / 8** and n64_controller_test **7 / 7** screens
as ares draws them, and its Controller Pak read/write as written
([docs/status.md](docs/status.md), "The libdragon test ROMs").

**Cartridges into play (2026-12-13):** with controller scripts, **Mario Kart 64 (USA)
reaches a race** (Luigi Raceway, Mario driving) with every picture as ares draws it on the
same presses but the borders (OBSERVED: 1,700-1,900 of 151,680 dots more than 4 apart, 1,659
of them the 7 columns ares leaves black at the right), and **Star Fox 64 (USA) reaches
Corneria under the player's control** after 7,150 fields, its pictures as ares's within the
gamma dither (bright scenes' 40 x 24 blocks within 2 levels). The near-black noisy
backgrounds, 1.4 levels darker on the board at first, led to the gamma curve's rule:
**the VI's gamma takes 14 bits** (each channel over 6 bits of dither noise, the 7-bit root
shown doubled), settled against ares by a ramp probe; the menu's dark rows now average
10.40 levels against ares's 10.38 ([docs/status.md](docs/status.md), "The gamma curve at
the dark end").
Banjo-Kazooie and Ocarina of Time were scripted in ares only (their openings run past
what the sitting allowed). Found on the way: the VI leaves the
first 8 screen pixels after H_START black (DOC's "several", ares's 8: fixed in vi.py), and
the boot's extra 52-95 fields were ares counting frames while the VI is off (explained);
the board's dark transitions between Mario Kart 64's screens run 6-9 fields shorter than
ares's (recorded, no judge) ([docs/status.md](docs/status.md), "Cartridges into play").
Ocarina of Time's crash was its boot check of the 6105 IPL3's RSP registers, a timing check
of the PI's 1 MiB DMA against an RSP poll loop: the board now boots 6105/7105 cartridges
through the PIF boot, steps the RSP by rsp-python's pipeline, and charges the PI's DMA per
page and buffer, and the check passes ([docs/status.md](docs/status.md), "Ocarina of Time's
boot check").

**First play (2026-12-18):** continued from n64-rust-fast's states at field 15,000 (the
board's own Ocarina of Time state at 4,000 byte-identical to that tier's), the board plays
**Ocarina of Time (Link in his house) and Banjo-Kazooie (Spiral Mountain)**, its states at
16,000 byte-identical to the Rust tier's; and **F-Zero X reaches a race from power-on**
(Mute City, every menu as ares draws it). The RDP's alpha compare takes a random threshold
with dither_alpha_en (uniform, as ares shows; its bits HYPOTHESIS; F-Zero X's dissolve
between pages now drawn as ares draws it), and dedither runs in
every AA mode, as ares runs it. Mario Kart 64's shorter dark spells against ares are ares's
2-PClock cached loads and stores (nemu64-test says 1): closed, no change
([docs/status.md](docs/status.md), "First play through cross-tier states").

**On the move (2026-12-19):** controller scripts take the stick (`"stick": [x, y]`, the
controller's two bytes; ares's detector, emu-tools `tools/ares` 0.3.0, reaches the same
bytes, and n64_controller_test's ten stick screens are ares's dot for dot). **Super Mario 64
runs, turns and jumps in the castle grounds** in step with ares (every picture the same
scene, 1,700-2,900 of 151,680 dots apart), and **Star Fox 64 steers through Corneria** (the
board continuing from n64-rust-fast's state, byte-identical where both ran). F-Zero X's
machine-page transition is paced by the CPU's unpacking of the page (a directed probe), so
it turns on CPU timing; not settled ([docs/status.md](docs/status.md), "The stick in
controller scripts").

**Super Smash Bros. (2026-12-20):** into a 1P fight through a cross-tier state, 157 / 157
pictures the same as ares's at lag 65-66; the opening's random pick of fighters follows the
machine's time (a timing split with ares, no rule changed); fifteen more cartridges'
attract modes surveyed the day before, and GoldenEye 007's half-speed opening explained by
the RDP's time ([docs/status.md](docs/status.md), "Fifteen more cartridges" and "Super
Smash Bros.'s opening pick").
