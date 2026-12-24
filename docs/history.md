<!-- SPDX-License-Identifier: MIT -->
# History: each milestone as it was reached

> **History.** This text was the "History" section of README.md until 2026-12-22, moved here
> whole and kept as it was written. The current state is in [status.md](status.md) and the
> [README](../README.md); where they differ, they are right. Only the link targets were
> changed (they now start from this folder), and on 2026-12-23 given names and session names
> were replaced by "the author" or dropped.

Each milestone as it was reached; the counts are those of the day, kept as measured.

**M1 (2026-12-04):** the bus responder (the memory map, its freezes and open bus),
RDRAM with its 9th bit and the registers an IPL3 initialises, the PI (direct I/O and DMA),
the MI, a functional IPL1-IPL2 after which the cartridge's own IPL3 runs on
vr4300-python (pinned `03e5131`), and a frame-buffer reader. Measured at
`7e54535` ([docs/status.md](status.md)): Dillon's n64-tests **26 / 26**; krom's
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
[docs/decisions.md](decisions.md).

**M2b (2026-12-04):** rsp-python pinned at `4d69e27` (its rung 2: the COP2 moves and every
vector load and store), the RSP's DMEM accesses through the board, and the CPU/RSP
collision rule in SP memory (DOC for what happens, HYPOTHESIS for when). Measured at
`2ea6983`: krom's RSPTest/CP2/LOADSTORE **3 / 3** pixel-identical (LTV, LWV,
TransposeMatrix), M2a's 17 and M1's judges unchanged; seeded faults 18 / 18.

**M2c (2026-12-04):** rsp-python pinned at `9759b15` (its rung 3: the multiplies, the
48-bit accumulator, the clamps, VRNDP/VRNDN, VMACQ, VSAR). krom's RSPTest/CP2 VMULF, VMACF,
VMUDL, VMUDN, VMADL, VMADN and VSAR **7 / 7** pixel-identical; the 20 earlier krom RSP
programs and M1's judges unchanged ([docs/status.md](status.md)).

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
identical; earlier judges unchanged ([docs/rdp.md](rdp.md), "M4a as built").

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
accuracy ([docs/rdp.md](rdp.md), "M4b as built"). **Rewritten clean-room on
2026-12-07** (era3-55, the author's decision "C"): the four M4b modules were moved aside unread
and written again from n64brew and black-box probes of parallel-rdp (never its source);
krom 3 / 3, nemu64-test `rdp` 6 / 6, unit tests 122 / 122, M4b's seeded faults 10 / 10; the
detector now agrees on 291 / 300 `plain` cases (was 300), `aa` 84 / 100, `extra` 83 / 100,
every difference classified ([docs/status.md](status.md)).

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
hardware ([docs/validation.md](validation.md), "M3 and M5 results").

**M4c and the owed judges (2026-12-08):** COPY-mode triangles, the FILL/COPY triangle span,
the right-major FILL triangle's hang, chroma key (DOC's formula; no detector models it) and
the RDP's time as SYNC_FULL's interrupt and DPC_STATUS show it; parallel-rdp agrees on
297 / 300 COPY and 297 / 300 FILL triangle cases. krom's Sound programs: the AI's stream
equals each PCM program's own buffer and ares's DAC samples; krom's CoverageTest: ares and
MAME agree and the board's AA filter differs (a lead).

**M6 (2026-12-08):** with vr4300-python's rungs 4 (the caches) and 5 (the pipeline's time)
and the board's RDRAM read time fitted to nemu64-test's timing rows, nemu64-test's Timing
build passes 26 / 26 (1604 values); DMA durations and the RSP's and RDP's cycle counts are
still owed ([docs/status.md](status.md), "M6").

**M6, fifth sitting (2026-12-09):** RCP register reads take 10 SClocks, fitted to krom's
CPUTIMINGNTSC and CP1TIMINGNTSC (their counts now 0.1-1.7 % from the author's console, were
up to 51 %); the VI's AA filter and dedither re-fitted to ares by black-box probes (krom's
CoverageTest now identical to ares dot for dot); the PI's DMA interrupt on the board's
timeline, after which **Super Mario 64 (USA) boots to its title screen** on the board
([docs/status.md](status.md), "M6, fifth sitting").

**R3, save states (2026-12-10):** the format both tiers write and read, owned here
([docs/savestate.md](savestate.md)): a census per part (every attribute state or
declared not state, checked by a test), the `N64STATE` container (chunks, a version, a
CRC-32), and a reader that refuses anything unknown. A state saved mid-run and loaded into
a freshly wired console with blank devices continues identically on Dillon's 26, krom's
RDP and RSP programs, SaveTest-N64 with each save type, and Super Mario 64 (USA) and Star
Fox 64 (USA), including states taken while the RSP runs and an RDP SYNC_FULL is due
([docs/status.md](status.md), "R3").

**M6, seventh sitting (2026-12-10): the RDP's noise.** Star Fox 64 (USA)'s lens flare lost
its halo on the board: replaying the game's own RDP frame (`validation/rdp_replay.py`, new:
the board's RDRAM and command words through ares and through the board's RDP) showed ares
drawing the halo from the board's list, and bisecting it found the RGB and alpha noise
dithers unmodelled. The noise source is now three LFSRs (DOC: n64brew and the console study
it links), feeding NOISE and both noise dithers (their phase and bit use HYPOTHESIS): the
replayed frame's mean level is 104.0 against ares's 103.5 (was 92.8), and the running game
draws the halo as ares does ([docs/rdp.md](rdp.md), "Noise").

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
on the PIF boot (the author's ruling, 2026-12-12: 6105 cartridges boot both ways);
the 6105 run-mode challenge stays unanswered (U10) ([docs/status.md](status.md), "R4").

**The libdragon test ROMs (2026-12-12):** built from source in emu-tools-gpl
`tools/n64-testroms` (open IPL3, SHA-1s repeatable) and run by `validation/run_libdragon.py`:
libdragon's test suite **101 / 107** (emulator build; the one failure is the test's own at
that pin, as on ares) and **94 / 107** (console build: timing rows and one Count-phase
finding reported to vr4300-python); mimi **8 / 8** and n64_controller_test **7 / 7** screens
as ares draws them, and its Controller Pak read/write as written
([docs/status.md](status.md), "The libdragon test ROMs").

**Cartridges into play (2026-12-13):** with controller scripts, **Mario Kart 64 (USA)
reaches a race** (Luigi Raceway, Mario driving) with every picture as ares draws it on the
same presses but the borders (OBSERVED: 1,700-1,900 of 151,680 dots more than 4 apart, 1,659
of them the 7 columns ares leaves black at the right), and **Star Fox 64 (USA) reaches
Corneria under the player's control** after 7,150 fields, its pictures as ares's within the
gamma dither (bright scenes' 40 x 24 blocks within 2 levels). The near-black noisy
backgrounds, 1.4 levels darker on the board at first, led to the gamma curve's rule:
**the VI's gamma takes 14 bits** (each channel over 6 bits of dither noise, the 7-bit root
shown doubled), settled against ares by a ramp probe; the menu's dark rows now average
10.40 levels against ares's 10.38 ([docs/status.md](status.md), "The gamma curve at
the dark end").
Banjo-Kazooie and Ocarina of Time were scripted in ares only (their openings run past
what the sitting allowed). Found on the way: the VI leaves the
first 8 screen pixels after H_START black (DOC's "several", ares's 8: fixed in vi.py), and
the boot's extra 52-95 fields were ares counting frames while the VI is off (explained);
the board's dark transitions between Mario Kart 64's screens run 6-9 fields shorter than
ares's (recorded, no judge) ([docs/status.md](status.md), "Cartridges into play").
Ocarina of Time's crash was its boot check of the 6105 IPL3's RSP registers, a timing check
of the PI's 1 MiB DMA against an RSP poll loop: the board now boots 6105/7105 cartridges
through the PIF boot, steps the RSP by rsp-python's pipeline, and charges the PI's DMA per
page and buffer, and the check passes ([docs/status.md](status.md), "Ocarina of Time's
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
([docs/status.md](status.md), "First play through cross-tier states").

**On the move (2026-12-19):** controller scripts take the stick (`"stick": [x, y]`, the
controller's two bytes; ares's detector, emu-tools `tools/ares` 0.3.0, reaches the same
bytes, and n64_controller_test's ten stick screens are ares's dot for dot). **Super Mario 64
runs, turns and jumps in the castle grounds** in step with ares (every picture the same
scene, 1,700-2,900 of 151,680 dots apart), and **Star Fox 64 steers through Corneria** (the
board continuing from n64-rust-fast's state, byte-identical where both ran). F-Zero X's
machine-page transition was read as paced by the CPU's unpacking of the page (corrected
2026-12-24: one of several wipes the game picks among, no fault) ([docs/status.md](status.md), "The stick in
controller scripts").

**Super Smash Bros. (2026-12-20):** into a 1P fight through a cross-tier state, 157 / 157
pictures the same as ares's at lag 65-66; the opening's random pick of fighters follows the
machine's time (a timing split with ares, no rule changed); fifteen more cartridges'
attract modes surveyed the day before, and GoldenEye 007's half-speed opening explained by
the RDP's time ([docs/status.md](status.md), "Fifteen more cartridges" and "Super
Smash Bros.'s opening pick").

## The README's status block as it stood on 2026-12-22

The top of README.md before the 2026-12-22 documentation pass, kept as written (link targets
adjusted as above).

**Status (2026-12-20): milestones M1 to M6, R3 (save states) and R4 (the PIF boot) are
built, and commercial cartridges play in step with ares.** The board boots from the
cartridge's own IPL3 after a functional IPL1-IPL2, or from the player's own PIF boot ROM
with the CIC exchange modelled (8 / 8 handovers agree with MAME's). Its test-ROM judges
([docs/status.md](status.md)): Dillon's n64-tests **26 / 26**; nemu64-test's base build,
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
OBSERVED, FITTED, HYPOTHESIS; [docs/decisions.md](decisions.md)). The test ROMs whose
verdicts come from consoles are this board's hardware judges; ares, MAME and parallel-rdp
are detectors run as programs, so agreeing with them is OBSERVED, and "in step with ares" is
not "matches the hardware". No capture of a console's VI output, DMA times or RDP times is
held, so the VI's filters and the RDP's time are fitted or documented, not measured.

**What a Python N64 can be:** the specification and a test runner, not a player (about 3 s
a field under PyPy; [docs/domains-and-speed.md](domains-and-speed.md)).

## Earlier "Next" paragraphs from status.md

The older paragraphs of status.md's "Next" section, moved here whole on 2026-12-22 and kept
as written. Their steps are done or superseded; what is still owed is in status.md, "Owed".
Section names in them are sections of status.md.

**From 2026-12-20:** the first step below still waits on n64-rust's carries (2026-12-18's two
rules, 2026-12-19's stick; its pin is `6db96d9`). Done: Super Smash Bros.'s opening pick
explained (the machine's time; a timing split with ares, no rule), Super Smash Bros. in a 1P
fight in step with ares (section "Super Smash Bros.'s opening pick"). Open from it: the
source the pick reads (a clock-driven value or a Count read) is not pinned. Also measured
in scratch and not kept as a finding: with ares's cache rule (the counterfactual build)
Wave Race 64's attract race parts from ares as much as without it, and Conker's opening
holds a steady lag either way (85 against 101 fields), so those two attract runs' partings
are not the cache rule alone; not chased.

**From 2026-12-19's second sitting:** the first step below stands (it waits on n64-rust's
carries). Done: fifteen more cartridges' attract modes against ares, no rendering
fault found; GoldenEye 007's half-speed opening explained by the RDP's time against ares's
instant RDP (section "Fifteen more cartridges"). Open from it: a console capture of
GoldenEye's blood or of a DP interrupt's time would judge the RDP time table (rdp/timing.py)
against hardware; Super Smash Bros.'s random opening is unexplained.

**The next sitting's first step (from 2026-12-19):** n64-rust carries the stick (below) and
the 2026-12-18 rules; then its `play` can take the stick scripts, and Super Mario 64 and
Star Fox 64 can go further on that tier (Bob-omb Battlefield: the castle's door, the
painting; Corneria's boss) with the board continuing from its states as here. F-Zero X's
transition waits for a console capture of that screen (no longer: 2026-12-24) (or a CPU-timing probe of our own run
on a console); the open items' other corners still have no evidence source (checked
2026-12-19: the single-step MFC0/MTC0 bug is DOC but a pipeline writeback matter for
rsp-python, not the board; IBIST and the RSP DMA queue's timing have no document or test
ROM held; the nemu64-test stress tests are weeks on this tier). Done 2026-12-19: the stick
in scripts (ares tool 0.3.0), Super Mario 64 moving in the castle grounds, Star Fox 64
steering through Corneria, F-Zero X's transition narrowed to the CPU's pace (wrong: corrected 2026-12-24) (section "The
stick in controller scripts").

**n64-rust carries (2026-12-19):** run_cart.py's `pad_state`/`apply` (the `"stick"` field)
in its `cart` and `play` binaries' script readers, run_libdragon.py's
`n64_controller_test_stick` case and `STICK_POSITIONS`, and test_m5.py's
`test_script_stick_reaches_the_reply`; no `src/` change. The 2026-12-18 carries (the random
alpha threshold, dedither in AA modes 1 and 2) are still owed.

**The next sitting's first step (from 2026-12-18):** n64-rust carries this sitting's two
rules (then F-Zero X's states should agree whole again: a check of the carry). Super Mario
64 and Star Fox 64 further on: run them in n64-rust-fast to their next scenes (Super Mario
64 into Bob-omb Battlefield, Star Fox 64 through Corneria: scripts to write, ares first),
then continue the board from those states as this sitting did for Ocarina of Time and
Banjo-Kazooie, matching each picture to ares; F-Zero X's transition into the machine page
(timing-sensitive, section below; settled 2026-12-24); the long cartridge timing reads against
ares need ares's cache rule in mind (Banjo-Kazooie's and Mario Kart 64's sections). Then the
M6 judges without a source yet (DMA durations, the RSP's and RDP's cycle counts: a probe
ROM of our own through ares only tells ares's model), and the classified depth corners if a
console probe appears. Done 2026-12-18: Ocarina of Time and Banjo-Kazooie in first play
(through cross-tier states), F-Zero X into a race from power-on, Mario Kart 64's dark spells (ares's cache rule), the alpha
compare's random threshold, dedither in AA modes 1 and 2, the depth corners measured per
pixel (section "First play through cross-tier states").

**The gamma curve (2026-12-13, second sitting): settled against ares** (section "The gamma
curve at the dark end"). n64-rust carries vi.py's `_gamma_table` (16,384 entries,
`isqrt(i) << 1`), `GAMMA_DITHER_BITS` and `_scan_line`'s gamma (three LCG steps per dot
with the dither on, `noise >> 25` each, ORed under the channel shifted left 6), and the
three tests in tests/test_m3.py.

**The next sitting's first step (from 2026-12-13, second sitting):** settle DPC_CLOCK as
the RSP's boot code sees it (section "Banjo-Kazooie and Ocarina of Time toward first play":
Ocarina of Time crashes on it), then Banjo-Kazooie (from field 6,000) and Ocarina of Time
to their first playable scenes (long runs: Banjo-Kazooie's opening cannot be skipped; save
states on the way); the shorter dark transitions in Mario Kart 64 (a timing judge for the
work in them: PI DMA durations, the RSP's time); the probe's classified RDP corners (interpenetrating in front, near and
overflowing; decal with overflow) with `rdp_probe.py`. n64-rust carries vi.py's
`LEFT_BLANK` (the scan-out only) and run_krom_vi.py's FrameBuffer columns. Done on
2026-12-13: Mario Kart 64 into a race, Star Fox 64 into Corneria's play, the left 8 columns (VI blank, fixed), the boot's
extra fields (ares's frame count with the VI off, explained).

The libdragon test ROMs (2026-12-12): n64-rust carries `run_libdragon.py`'s child (a draft
crate, not yet compiled, waits in the 2026-12-12 scratch while n64-rust's ladder runs) and checks its pictures,
ISViewer text and counts against this tier's; the `test_ticks` Count phase is settled in
vr4300-python (decision 62, repinned 2026-12-13: section "Repin: Count after a write").

R4 (the PIF boot, 2026-12-12) is answered: n64-rust transcribes cic.py, the PIF's boot
commands, `N64.pif_boot` and boot.py's C15 change (its requests.md R4), and carries
`run_pif_boot.py`'s 8 cases, and the R4 addendum (boot.py's `RA_BOOT`; the gate without
the hand-in). Open from R4: the 6105 run-mode challenge (U10, decision 6); PAL cases in
the gate (the PAL set was run for `ra` only; the PAL functional boot's `s7`, "R4
addendum"); the PIF ROM's fetch
cost and the CIC exchange's time (HYPOTHESIS: the board's PIF boot reaches the IPL3 in
~410,000 instructions, MAME in 433,840 cycles).

R3 (save states, 2026-12-10) is answered; n64-rust transcribes docs/savestate.md ("What
n64-rust transcribes") and wires its side of the cross-tier gate (`--write` / `--check` in
the manifest form above). Here the format changes only by a version bump (version 2 and a
converter); the RDP pipeline's spans stay transient until a game needs a state mid-transfer.

**The next sitting's first step (from 2026-12-10's seventh sitting):** the probe's
classified corners (interpenetrating in front, near and overflowing; decal with
overflow) with `rdp_probe.py`; then Mario Kart 64 and Star Fox 64 past their titles with
controller scripts; the boot's extra 52-95 fields before the first picture; the board's
left 8 columns ares leaves black. Done in the seventh sitting: Star Fox 64's halo (the
noise dithers), Mario Kart 64's pace (in step with ares, 52 fields apart), Banjo-Kazooie's
pre-title (in step, 95 apart; its RDP frame as ares's), `rdp_replay.py`, run_cart's
states (section "M6, seventh sitting").

Earlier first step (from 2026-12-10's sixth sitting, done in the seventh): Star Fox 64's missing
lens-flare halo (board field 900 against ares frame 1050; the board's picture 10 levels
darker on average): record the RDP's pixel decisions for that frame (the scratch hook on
`_write_pixel` described in rdp.md) and probe the rule with `validation/rdp_probe.py`
(a new family for translucent, blended primitives). Then Mario Kart 64's slow logo (the
game dropping frames on the board: time its RSP and RDP work per frame against the VI;
timing.py and rsp-python rung 6), then the probe's classified corners (interpenetrating
in front, near and overflowing; decal with overflow). Done in the sixth sitting: the
speckles (the clamp coverage rule and the blender's near test, against ares), the
controller script and Super Mario 64 to the castle grounds, Mario Kart 64, Banjo-Kazooie
and Star Fox 64 toward their titles, the gamma-dither probe (section "M6, sixth sitting").

Earlier first step (from 2026-12-09's fifth sitting, done 2026-12-10): the dark speckles in
Super Mario 64's title-screen head (validation/run_cart.py, field 480, against ares): find
the RDP rule behind them (Z or coverage on 1/2-cycle triangles; the clean-room M4b's
classified depth-test differences are the first suspects), by black-box probes of
parallel-rdp as M4b's rewrite did; then more carts toward play (a controller script for
"press start"), each matched to ares. Still open from the earlier steps: the TIMINGNTSC
residue (0.1-0.5 PCycles an iteration: the VI's fetches in time), gamma dither with gamma
off (ares and the DOC differ from krom's note), DMA durations and RSP/RDP cycle counts
(no judge: console probes needed), rsp-python rung 6. Done in the fifth sitting: the RCP
read time from krom's TIMINGNTSC, the VI's AA filter and dedither against ares, the PI's
DMA interrupt on time, Super Mario 64 to its title screen (section "M6, fifth sitting").

Earlier first step (from 2026-12-08's fourth sitting, done 2026-12-09): CPUTIMINGNTSC and
CP1TIMINGNTSC against krom's pictures now that the core's pipeline and the RDRAM reads are
timed (both still all red: read the counts they print); then the VI's AA filter (below) and
M6's remaining parts, DMA durations and RSP/RDP cycle counts, which need judges the pinned
test list does not have. Done in the fourth sitting: M6's RDRAM read time with vr4300-python
rung 5 (section "M6"), the timing build 26 / 26.

Earlier first step (from 2026-12-08's third sitting, done): M6's bus costs against
the Timing build's LoadMiss* (41-43 cycles measured by its author; the board gives 28-29)
and LoadFromUncached* (32-36; the board gives 13) rows, together with vr4300-python rung 5
(the interlocks: `Compare (signalling 2)` loops 799 times for 666 until the MFC0 load
interlock exists). Done 2026-12-08: vr4300-python rung 4 upstream and repinned (section
"vr4300-python rung 4 repinned"). After that: the VI's AA filter against ares and MAME (they agree on CoverageTest; the board
differs in 1.3 % of dots: black-box probes of CoverageTest-style buffers through both,
written in our arithmetic), then M6's DMA durations and the RSP pipeline (rsp-python rung 6).
mimi and n64_controller_test stay owed: they need a MIPS GCC (GPL, a build tool: belongs in
emu-tools-gpl) and libdragon (Unlicense); listed for the tools repository, not installed.

Earlier step (done 2026-12-08): M4c, then the owed M3/M5 judges (the sound comparison,
ares's CoverageTest picture).

Earlier plan: M4c (chroma key, COPY triangles, the RDP's time; tex_sampling_rom with an open build,
libdragon's rdpq tests, nemu64-test's experimental `filled_triangle` build), the RSP, DMA
and RDP timing with M6 (rsp-python rung 6 and nemu64-test's `timing` feature build close
M2), vr4300-python rung 4 (the caches: nemu64-test `cache`, then CPUTIMINGNTSC and the
cart write's decay).
