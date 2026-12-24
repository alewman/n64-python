<!-- SPDX-License-Identifier: MIT -->
# Status

The first section is the latest sitting and its counts; the second is the state before it,
checked on 2026-12-22 at `e4f69ee`. The sections after those are the record of each sitting,
oldest first, kept as measured: a count in them is that day's.

## Pictures left open: what they were (2026-12-24)

The open items below about a game's picture, taken in their order, each with its prediction
written before the runs. The runs are a scratch copy of n64-rust-fast that carries this
board's rules of 2026-12-23 (called "the copy") and ares v148 as a closed box (OBSERVED).

**Excitebike 64's logo at 8 MiB**: not a fault ("Which games want the pak", below).

**F-Zero X's page transitions: not a fault, and no console is needed.** Since 2026-12-18
these documents said that the machine's page appears in blocks because its textures are
still arriving, paced by the CPU, and that only a console could say which picture is right.
That was wrong. Looked at every 2 fields, the blocks are a wipe: a grid of tiles of the old
page, each shrinking, going in a spiral from the top right to the centre. The game has
several such effects and uses one of them each time:

| Test | The copy | ares |
| --- | --- | --- |
| the script as it was | tiles | a fade from black |
| only the press that opens the page moved (predicted: the effect changes) | the same tiles, 12 of 12: **prediction failed** | the same fade, 5 of 5 |
| every press from the first moved by the same number of fields (predicted, after that failure: the effect changes, in ares too) | +1, +6, +7 spots growing out of black; +2 lines; +3 and +5 tiles in other orders; +4 strips cross-fading | +1 strips cross-fading; +2 a dissolve in dots; +3, +4 lines |

The lines and the cross-fading strips are the same effects in both. So the two runs part by
which effect the game picks, as Super Smash Bros.'s opening does, and every effect seen
completes cleanly on both. What the pick is made from was not traced: it is settled before
the last press and changes with the time of the earlier ones (OBSERVED), which fits a
random generator that runs on through the menus (HYPOTHESIS). The counterfactual of
2026-12-18 (ares's cache rule changes the transition) fits it as well.

**GoldenEye 007's opening at half ares's rate: needs a console.** The cause was found on
2026-12-19 (the RDP's time; below); no source here says how long the RDP works. The question
is now one page, [console-questions.md](console-questions.md), with a program of our own
(`validation/rdp_time_probe.py`). Predicted before the run and seen: the board's readings
follow the table (a 2-cycle 320 x 240 rectangle 115,595 Count ticks), ares's are 13-14 ticks
for every rectangle. No rule changes.

**The black columns at the sides of every picture: needs a console.** The board blanks 8 dots
at the left and none at the right, ares 8 and 7; a second program and page
(`validation/vi_edge_probe.py`). Predicted and seen: the same counts on both whatever the AA
mode, the scale and H_START.

**Found on the way, fixed: a sheared picture when a line's length changes.** The board gave
a finished picture the width that H_VIDEO had at the field's end, not the width of the lines
drawn, so a change below the picture spoiled one picture (its rows did not fit its width).
`vi.py` `_end_field` now takes its widest line and fills shorter ones with black. This is how
the picture is handed to the host, not a rule of the console; memory and time are untouched.
A test that failed before, one seeded fault (112).

**Where to go on** (if this sitting stops here): the lists below hold no other open item of
a game that does not come up. A survey is running over the other US cartridges, which no
sitting has run (the copy, power-on, no presses, 700 fields, a picture every 100), to find
one; its suspects come first. Unit tests at this point: **330** on CPython and on PyPy.
Owed: n64-rust and n64-rust-fast carry `_end_field`.

## The 6105 challenge, the gates owed, the pak (2026-12-23, later)

**The 6105 challenge is answered** (cic.py `answer_6105`). The rule was found by sending
challenges of our choosing through ares as a closed box (validation/cic_probe.py) and fitting
the answers (pif-cic-boot.md, "The 6105 challenge"; only H1, H7 and H8 were written before
their batch was run, H2 to H6 were fitted on batch 1 after it was seen, and batch 0's is not
in the notebook; the evidence is the batches, the hypotheses were chosen by an agent who
recalled the shape, provenance.md):
fitted on 1,070, then 11,000 random challenges it had not seen (5,000 whose answers were
written to a file before they were asked, then 6,000 compared with the rule once it was in
code), 14,140 answers in all counting repeats (the 1,070 structured ones twice, 1,000 random
ones again on the 7105), none different, from ares's 6105 and its 7105 alike. OBSERVED (ares), not
the console's: U10 is narrowed to that. On the way: ares leaves PIF command bit 0x02 set and
answers again on every SI read, so a second read returns the answer's answer; the board
clears the bit once the CIC answers (HYPOTHESIS, decisions.md).

**After the review (2026-12-24).** The test now holds 37 of ares's recorded answers (was 7:
those let 16 single changes of the nibble classes and the table chosen one place late
through; the 30 added close all of them, checked against every single change of the rule's
parts); two seeded faults added for them (`--pif`: the table chosen one place late; 4
keeping the table), each passing the old seven pairs and failing the 37, on CPython and PyPy
against a planted copy; `--pif` in full 27 / 27. `*.z64`, `*.n64`, `*.v64` ignored by git (cic_probe.py leaves a
probe holding the player's IPL3 in its output folder). Three small findings of the board
written down (pif-cic-boot.md: a challenge written word by word with the command word first
is answered wrongly; a state saved before this change holds the bit set; the answer takes no
time). Publication waits for the owner (decisions.md, decision 6).

**Banjo-Tooie (USA) draws.** On this board, from the state at field 80, its challenge (field
93) is answered and the game goes on: at field 150 the jigsaw piece of its opening, then the
piece widening over a sky and, by field 300, the green glow, the sequence ares draws (ares's
frames 300-400; the two count fields differently). Run to field 300, about 24 minutes, and
stopped there. Before, it drew nothing in 2,000 fields.

### Which games want the pak (2026-12-23)

The 35 census cartridges on a scratch copy of n64-rust-fast (the 6105 answer carried in),
from power-on, no presses, 600 fields each, at 4 and at 8 MiB, a picture every 50 fields,
the two sets compared and every differing pair looked at:

| What the pictures show | Games (USA) |
| --- | --- |
| a game that refuses at 4 MiB ("Expansion Pak not installed") | Majora's Mask, Donkey Kong 64 |
| a game that says so (seen in 600 fields without presses; what follows was not reached) | Perfect Dark ("N64 EXPANSION PAK NOT DETECTED" on its product screen; "DETECTED" at 8 MiB), Star Wars: Rogue Squadron ("Expansion Pak enhanced" with a picture of the pak, at 8 MiB only) |
| the same scenes, later at 8 MiB by more than the others | Excitebike 64: its Left Field logo **comes** about 20 fields later; **not a fault** (2026-12-24, below) |
| the same scenes a few fields apart (the boot sizing 8 MiB a little longer: HYPOTHESIS) | 17: Super Mario 64, Star Fox 64, Ocarina of Time, F-Zero X, Turok 2, Mario Party 3, Ridge Racer 64, Gauntlet Legends, The World Is Not Enough, Paper Mario, Wave Race 64, Pilotwings 64, Super Smash Bros., Kirby 64, Diddy Kong Racing, Mario Party, Pokemon Snap |
| identical | the other 13, Banjo-Tooie among them |

**Excitebike 64 (2026-12-24).** This table first said that the logo stays about 50 fields
longer at 8 MiB. It does not: a picture every 5 fields shows it for about 165 fields in all
four runs (the scratch Rust copy and ares v148, 4 and 8 MiB); the dark time before it is
longer with the pak. Predicted before the runs: ares delays it too if the game does more,
and not if our memory is at fault. ares delays it by about 35 frames (first seen at 420 and
455), the copy by about 20 (375 and 395), so the longer start is the game's (OBSERVED); what
it does in that time, and why ares needs more of it, was not traced.

Later in the games (Turok 2's and others' hi-res modes behind their menus) was not reached:
several stop at a "Controller Pak not found" screen, no pak being plugged.

**Does run_cart.py say so?** It cannot know. A counter of the accesses to RDRAM between 4
and 8 MiB that find nothing, outside the boot (IPL3 sizes every console's memory), was put in
the same runs at 4 MiB: Majora's Mask touches it (2,837 times), but Donkey Kong 64, Perfect
Dark and Rogue Squadron do not, and 17 games whose pictures do not change with it do (Banjo-Tooie 140,066 times,
Mario Tennis 248,982). A message keyed on it would be wrong both ways, so none was kept;
run_cart.py now says at the start of a run which memory it has and, at 4 MiB, how games show
that the pak is missing, and names `--memory 8` (`memory_note`).

| Check, this branch | Count |
| --- | --- |
| Unit tests, CPython 3.14.4 and PyPy 7.3.23 | **329 passed** on each (4 new: the 6105's answers, its 7105, its structure; run_cart's memory note) |
| `seeded_faults.py --pif` | **24 / 25** in the run (4 new, 6-9); the one missed, "the 6105's FLIP values keep the table", is caught since two more of ares's answers, chosen because B or E changes them, were added to the test (shown on both interpreters against the planted copy; `--pif` not rerun in full) |
| `cic_probe.py` against ares | `--structured` 1,070 / 1,070, `--random 5000` 5,000 / 5,000, `--random 1000 --seed 7 --pal` 1,000 / 1,000 |

**The gates owed** by the accuracy sitting (its last paragraph, "The review's points") are
being run on its tree (`b640e53`), one after another (results so far; the rest is running):

| Gate, tree `b640e53` | Count |
| --- | --- |
| Save-state round trips (`run_savestate.py --carts`) | **39 / 39** identical (37 test-ROM cases, 2 cartridges), as before |
| Seeded faults 1-83 (stopping at the first check that catches each) | **83 / 83** |
| Dillon's n64-tests | **26 / 26** |
| nemu64-test `cycle` | **4 passed, 9 failed of 13**: the I-cache's (7) and CTC1's (2), the families the table below names, and the same "Failed 9 of 13" as the earlier run of this day; that table's "4 / 12" miscounts it (the runner counts 13) |
| rasky's PI DMA dumps (`--timing`) | **24,512 / 24,512**, timing within tolerance 24,512 / 24,512 |
| PIF boot against the functional boot and MAME's handover (`--mame`) | **8 / 8** |
| `seeded_faults.py --pif` (that tree's 21) | **21 / 21** |
| `seeded_faults.py --savestate` | **21 / 21** |
| krom CPUTest CP0, Exceptions, CPU, CP1 | **2 / 2, 17 / 17, 44 / 45, 45 / 46** (the CPU's and CP1's one each as before) |
| krom Sound (`--fields 60`) | own data **22,078 / 22,078** and **44,178 / 44,178** pairs equal, as before |
| libdragon's suite (emulator build) | **101 / 107, 5 skipped** (test_cache_invalidate the one, as before) |
| mimi, n64_controller_test | **8 / 8** and **7 / 7** (no pak), screens looked at, as before. The first run's judging step stopped (the venv's CPython has no numpy, which detectors.py imports; so did the earlier run of this day) and the controller test never started; both run again with a system Python that has numpy as the runner's parent |
| SaveTest-N64 (run again: the first run wrote no pictures, its output folder missing) | **5 / 5**, screens looked at: none detected; EEPROM 4K; EEPROM 16K (the 4K line also YES, as before); SRAM 256K; FlashRAM (Matsushita MN63F81MPN) |

Every gate owed on `b640e53` is now run. **Where to go on** (if this sitting stops here): on
this branch the unit tests pass, **329** on CPython and on PyPy (at `5c189f4`);
`seeded_faults.py --pif` in full **27 / 27** caught (the two new ones and the FLIP
fault missed before among them, by the unit tests). Left: the carry of `answer_6105` down to n64-rust (not started; a hand-off for it is
written, to follow this branch's merge and the sitting's own carry).

## The accuracy sitting of 2026-12-23

An independent review's findings on the N64 line, each reproduced, fixed or recorded as
open. The rules, their evidence and what would settle each: decisions.md, "The accuracy
sitting of 2026-12-23". The cores are repinned: vr4300-python `d3ded5c` (its decision 63, a
branch in a taken jump's delay slot), rsp-python `f157d60` (its P34, the issue plan follows
the words). The save-state format stays version 2: nothing was added to it. A state saved by the
older code loads, and can carry the old behaviour for one event: a branch in a jump's slot, a
buffer whose DACRATE changed, a posted PI write under way (read in the code, not run).

| Finding | Fix | Evidence |
| --- | --- | --- |
| 1- and 2-cycle mode wrote depth but no colour to 8- and 4-bit images, and every 16-bit image as RGBA; the documents said otherwise since 2026-12-07 | the colour image write by size and format (rdp.md, "The colour image write") | DOC in part; OBSERVED against ares v148: 1,120 of 1,120 random cases byte for byte (1,117 until the coverage product below was corrected) |
| A branch not taken in a taken jump's slot ended the jump | vr4300-python decision 63 | DOC: undefined; TEST ROM for the taken forms (nemu64-test `cycle`, jumps 4 / 4); the rest HYPOTHESIS |
| Two joybus frames a program can write raised a host error or lengthened PIF RAM | pif.py: lengths checked when the frame runs, TX 0 a timeout | DOC and HYPOTHESIS |
| An RDRAM access across two chips read shifted bytes and lengthened a chip | rdram.py: split at the edge | DOC (each chip answers its own addresses) |
| The RSP's issue plan could differ after a save state | rsp-python P34 | HYPOTHESIS |
| SI WR4B during a transfer, the PI's posted write, AI_DACRATE during a buffer | fixed; the RTC's clock, MI_INTERRUPT's read order and ERET's latch are open | decisions.md |

**What games it changes.** Counted with a scratch copy of n64-rust-fast that has the new
image rule and counters: 35 cartridges from power-on, no presses, 2,000 fields each, 4 MiB. 32 draw
in 1- or 2-cycle mode, and **two draw to an 8-bit image** (CI8, both): Blast Corps (35,496
primitives) and Conker's Bad Fur Day (39,226). No game draws to a 4-bit image or to a 16-bit
image that is not RGBA in that time. With the rule off and on, a picture every 25 fields: 58
of Blast Corps's pictures change and 38 of Conker's, all from the field the drawing starts.
**The change is the shadows**: under Blast Corps's carrier, and under the letter N and
Conker, where there were none; ares draws them the same way. Every changed picture was
looked at beside ares's nearest frame; the changed dots are closer to ares in 55 of 58 and
31 of 38, and in the others the shadow is there and the camera is a frame off. On this board,
from states at 894 and 1,294, Blast Corps's field 900 and Conker's field 1,300 are
byte-identical to that copy's with the rule on. Counters in the same runs found no branch in a
taken jump's slot, no WR4B during a transfer, no new DACRATE during a buffer, no single RDRAM
access across a chip edge (block copies were not counted) and neither joybus frame in any of
the 35; the counters themselves were not tested on a program that has such a case.
Majora's Mask, Banjo-Tooie and Donkey Kong 64 do not draw with the RDP in that time: "The three
games that drew nothing", below.
Play past the attract modes was not counted.

| Check | Command | Count, 2026-12-23 |
| --- | --- | --- |
| Unit tests, CPython 3.14.4 and PyPy 7.3.23 | `python -m pytest -q tests` | **325 passed** on each (86 new) |
| Dillon's n64-tests | `run_dillon.py` | **26 / 26** |
| nemu64-test base, `timing`, `cycle` | `run_nemu64.py`, `--build ...` | **1032 / 1040** ("Failed 8 of 4637", the same eight); **26 / 26**; **4 / 12**, was 0 / 12 (jumps 4 / 4; the I-cache's 6 and CTC1's 2 as before) |
| krom CPUTest CPU, CP0, Exceptions, CP1 | `run_krom.py --folder F` | **44 / 45, 2 / 2, 17 / 17, 45 / 46** (the two timing programs) |
| krom RSPTest; RDPTest; VI, FrameBuffer, Input | `run_krom_rsp.py`; `run_krom_rdp.py`; `run_krom_vi.py` | **48 / 55, 7 classified**; **3 / 3**; **9 PASS, InputCPU2Player classified**, CoverageTest 469 of 75,840 dots from MAME's picture, 0 by more than 4 |
| krom Sound | `run_krom_sound.py --fields 60` | MONO-16 **22,078 / 22,078**, STEREO-16 **44,178 / 44,178** samples |
| rasky's PI DMA dumps | `pi_dma_dumps.py --timing` | **24,512 / 24,512**, timing within tolerance 24,512 / 24,512 |
| libdragon's suite (emulator build), mimi, n64_controller_test | `run_libdragon.py --case testrom_emu,mimi,n64_controller_test` | **101 / 107, 5 skipped**; **8 / 8**; **7 / 7** (screens looked at) |
| SaveTest-N64 | `run_savetest.py` | **5 / 5** (screens looked at) |
| PIF boot against the functional boot and MAME's handover | `run_pif_boot.py --mame` | **8 / 8** |
| Save-state round trips | `run_savestate.py --carts` | **37 / 37** test-ROM cases, **2 / 2** cartridges identical, the first whole pass on format version 2 |
| Seeded faults | `seeded_faults.py`; `--pif`; `--savestate` | **111 / 111** (28 new, 84-111; each fault stopped at the first check that caught it: the unit tests, all 111; 1-83 before the review's changes, 84-111 after them); **21 / 21**; **21 / 21** |

**Not rerun.** libdragon's suite in its console build, `rdp_probe.py`'s zcorner family (the depth test is unchanged), and the cartridges' play against ares.

**Carried down.** Nothing yet: n64-rust, n64-rust-fast and the Rust cores follow the pins of
before.

### The three games that drew nothing (2026-12-23)

This section first said of Majora's Mask, Banjo-Tooie and Donkey Kong 64 that nothing was drawn
and that the reason was not looked into. **For two of them that was wrong**: the RDP draws
nothing, but both show a picture, put there by the CPU, that says the Expansion Pak is not
installed. The board has 4 MiB unless told otherwise.

| Game (USA) | 4 MiB | 8 MiB (`run_cart.py --memory 8`) | Cause |
| --- | --- | --- | --- |
| Majora's Mask | "Expansion Pak not installed"; ares without the pak shows the same | the intro, as in ares with the pak | the console's memory: **not a fault** |
| Donkey Kong 64 | the same | the same | the same: **not a fault** |
| Banjo-Tooie | black, for 2,000 fields | black, for 300 fields | **a fault of ours**: the CIC's 6105 challenge (U10) is not answered |

- The pictures were looked at beside ares's. The other 8 MiB runs, 2,000 fields each, are a scratch
  copy of n64-rust-fast's; on this board Majora's Mask's fields 101-104 at 8 MiB, from a state
  at field 100, are byte-identical to that copy's. Donkey Kong 64 at 8 MiB was not run here.
- Banjo-Tooie on this board, from a state at field 80: PIF command 0x02 arrives once, in field
  93; the game reads the 15 bytes back unchanged and from then on the PC is at 800136A0-A4 and
  only the controllers are polled. **That the missing answer is the cause was tested**: with a
  deliberately wrong answer (the bytes inverted, as the other CICs do) the copy leaves that
  loop, and still draws nothing. ares, without the pak, draws its title sequence.
- Of the other cartridges with a 6105, over 2,000 fields: Jet Force Gemini sends the challenge
  once and plays on; Perfect Dark, Ocarina of Time, Majora's Mask and Donkey Kong 64 send none.
  Later in those games was not looked at.
- What would close it: a clean-room description of the algorithm (decisions.md, decision 6).
  **Later the same day**: the answer was observed in ares and Banjo-Tooie draws ("The 6105
  challenge, the gates owed, the pak", above).

### Coverage times alpha (2026-12-23)

The four probe cases left open above were one rule: cvg_x_alpha's product (rdp.md, "Coverage
times alpha"). The old one missed 81 of the 2,048 pairs of coverage and alpha, the new one
none, and `rdp_image_probe.py`'s seeds 1-4 now agree in 280 of 280 cases each. rdp_probe.py's
alphacmp, mixed and zcvg families (seed 1) count the same before and after: 265 / 266, 247 /
266, 235 / 266. The parallel-rdp families, the code before against the code now, no case worse:

| Family (`detect_parallel_rdp*.py`) | Before | Now |
| --- | --- | --- |
| plain, seeds 1-3 | 291 / 300 | **294 / 300** |
| aa, seed 3; extra, seed 5 | 87, 83 / 100 | **89, 84 / 100** |
| lags, seed 3; with `--their-lags` | 76, 95 / 100 | the same |
| copy, fill (M4c), seeds 1-3; M4a, seeds 46, 1-3 | 297, 297 / 300; 1,007 / 1,012 | the same |

All of it is agreement with emulators, and ares has parallel-rdp inside it: OBSERVED.

**What games it changes.** Eleven of the 35 games, run again on the scratch copy with the new
product, 800 fields each from power-on (Super Mario 64 1,000), a picture every 25 fields against
those with the old one. Six use cvg_x_alpha in that time. The pictures change in Super Mario 64 (5
pictures), Ocarina of Time (20), Bomberman 64 (3) and Wave Race 64 (11), by at most 53 of 151,680
dots each and at most 31 levels of 255: edges of cut-out textures, not visible at normal size.
Mario Party 3 and Paper Mario use it with no picture changed; Mario Kart 64, Banjo-Kazooie, F-Zero
X, Jet Force Gemini and GoldenEye do not use it so early. The other 24 were not run.

### The review's points (2026-12-23)

| Point | Done |
| --- | --- |
| An image that starts off its pixel's alignment | bit 0 dropped for a 16-bit image, bits 1-0 for a 32-bit one (OBSERVED: `rdp_image_probe.py --start 1`, `2`, `3`, 280 / 280 each) |
| Jumps in a jump's slot | vr4300-python decision 63 now marks them HYPOTHESIS and gives both readings; no behaviour changed, so the pin stays |
| Nine planted faults that no unit test caught | a test and a seeded fault for each: eight here (100, 102-108), JAL's region in vr4300-python |
| The depth image's start | probed first, then changed: bit 0 dropped (OBSERVED: 551 of 560 cases; the nine left are decal-mode compares, open) |
| P34: a rewritten word issuing before its own write | run and confirmed, fixed in sp.py `_imem_written` (HYPOTHESIS); tests by store and by DMA, faults 110 and 111 |
| WR4B ending a 4-byte packet early | tested (fault 106); HYPOTHESIS, two interrupts where one came |
| rdp.md on a 32-bit pixel's 9th bits, "1- and 2-cycle", the PI's DOC sentence | corrected |

Rerun after these changes: the unit tests, faults 84-111, krom's RDPTest, VI and RSPTest, and
nemu64-test's base and `timing` builds, counts as in the table. The table's other rows are of the
code before them: Dillon's ROMs, krom's CPUTest and Sound, the PI dumps, libdragon, SaveTest, the
PIF boot, the save-state round trips and `--pif` and `--savestate` faults.

## State before it (2026-12-22, `e4f69ee`)

The code is that of `38a6cbe` (2026-12-18): `git diff 38a6cbe e4f69ee -- src tests` is
empty, and outside them only controller scripts (`validation/inputs/`), documents, a comment
in `pyproject.toml` and the fetched files' mode in `scripts/fetch_references.py` changed. The
cores are pinned in `pyproject.toml`: vr4300-python `0a07110`, rsp-python `3feb211`.

Words used below: a **judge** is a test whose expected answers came from outside this
project; a **detector** is another emulator run as a program, whose agreement is OBSERVED and
never hardware accuracy; **classified** means a failure whose cause is written down;
**seeded faults** are one-line faults put into the code on purpose to show a check can fail;
a **sitting** is one working session. "Recorded" names the commit of the sitting that
measured the count and its section below; runs were on PyPy 7.3.23 unless said.

| Check | Command | Latest count | Recorded |
| --- | --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q tests`; the same with `.venv-pypy/bin/python` | **239 passed** on CPython 3.14.4 and on PyPy 7.3.23 with Dillon's ROMs present; **237 passed, 2 skipped** without them (the two save-state tests that boot `basic.z64`) | rerun 2026-12-22 at `e4f69ee` for the documentation pass |
| Dillon's n64-tests | `python3 validation/run_dillon.py --python .venv-pypy/bin/python` | **26 / 26** | `e4594a2`, 2026-12-22 ("Six cartridges"); `addiu.z64` alone again at `e4f69ee` |
| nemu64-test, base build | `PYPY_GC_NURSERY=1M .venv-pypy/bin/python validation/run_nemu64.py` | **1032 / 1040** tests, the ROM's own summary "Failed 8 of 4637": FCR0 (vr4300-python decision 30) and `endian_re` (its decision 37), both classified | `38cdffe`, 2026-12-18 ("First play") |
| nemu64-test, `timing` build | `run_nemu64.py --build timing` | **26 / 26**, "Failed 0 of 1604" | `31fbffb`, 2026-12-13 ("Ocarina of Time's boot check") |
| krom CPUTest CPU, CP0, Exceptions, CP1 | `run_krom.py --python .venv-pypy/bin/python --folder F` | **44 / 45**, **2 / 2**, **17 / 17**, **45 / 46**; the two failures are the timing programs, classified | `c77a551`, 2026-12-13 ("Repin: Count after a write") |
| krom RSPTest | `run_krom_rsp.py` | **48 / 55, 7 classified** | `31fbffb`, 2026-12-13 |
| krom RDPTest; VI, FrameBuffer, Input | `run_krom_rdp.py`; `run_krom_vi.py` | **3 / 3**; **9 PASS, InputCPU2Player classified**; CoverageTest 469 of 75,840 dots from MAME's picture, 0 by more than 4 (ares against MAME: the same 469) | `e4594a2`, 2026-12-22 |
| krom Sound | `run_krom_sound.py --fields 60` | MONO-16 **22,078 / 22,078**, STEREO-16 **44,178 / 44,178** samples | `54ef2f0`, 2026-12-09 ("M6, fifth sitting") |
| rasky's PI DMA dumps | `EMU_TOOLS_GPL=... python3 validation/pi_dma_dumps.py --timing` | data **24,512 / 24,512**; timing within the ROM's tolerance 24,512 / 24,512 | `31fbffb`, 2026-12-13 |
| libdragon's suite (emulator build), mimi, n64_controller_test | `run_libdragon.py --case testrom_emu,mimi,n64_controller_test` | **101 / 107, 5 skipped**; **8 / 8**; **7 / 7** | `31fbffb`, 2026-12-13 |
| libdragon's suite (console build) | `run_libdragon.py` | **94 / 107, 2 skipped** | `d1539e3`, 2026-12-12, before the Count repin; not rerun since |
| n64_controller_test, the stick | `run_libdragon.py --case n64_controller_test_stick --ares` | **10 / 10** screens as ares draws them | `6cef272`, 2026-12-18 commit ("The stick in controller scripts", 2026-12-19) |
| SaveTest-N64 | `run_savetest.py --python .venv-pypy/bin/python --out DIR` | **5 / 5** save types | `44d2c3d`, 2026-12-12 ("R4") |
| PIF boot against the functional boot and MAME's handover | `MAME_ROMPATH=... NO_INTRO_DIR=... run_pif_boot.py --mame` | **8 / 8** (Ocarina of Time with one classified difference) | `31fbffb`, 2026-12-13 |
| Save-state round trips | `run_savestate.py --jobs 2`; `--carts` | **37 / 37** test-ROM cases, **2 / 2** cartridges identical; cross-tier files 26 / 26 pairs | `66b2fd4`, 2026-12-10 ("M6, seventh sitting"); not rerun as a whole after the format's version 2 (2026-12-13), whose unit tests and faults are the rows above and below |
| Seeded faults (83 in `FAULTS`, 21 save-state, 21 PIF boot) | `scripts/seeded_faults.py`, `--savestate`, `--pif` | 1-80 **80 / 80**, save-state **21 / 21**, PIF **21 / 21** in full passes; 81-83 **3 / 3** | `31fbffb`, 2026-12-13; 81-83 at `4e56551`, 2026-12-18. One fault was missed when first run (2026-12-10, "M6, seventh sitting") and its test corrected |
| The RDP against parallel-rdp and ares (detectors) | `detect_parallel_rdp*.py`; `rdp_probe.py` | per family, every difference classified: sections "Clean-room rewrite of M4b", "M4c", and "First play" (481 and 498 of 532 against ares) | OBSERVED; 2026-12-07 to 2026-12-18 |

**Commercial cartridges (detector: ares v148, OBSERVED).** What ran on this board, and what
ran only on n64-rust-fast used as a tool (the sections below often say "the board" for both,
because that tier is checked identical to this one at every CPU instruction; here they are
kept apart):

| Cartridge | On this board | Only on n64-rust-fast |
| --- | --- | --- |
| Super Mario 64 (USA) | from power-on to the castle grounds and moving (2026-12-10, 2026-12-19); from a state, the bridge to the lobby, fields 5,400-5,800 (2026-12-22) | the fields between |
| Mario Kart 64 (USA) | from power-on into a race (2026-12-13); from a state, fields 3,000-3,200 (2026-12-22) | the first hairpin's other fields |
| Star Fox 64 (USA) | from power-on into Corneria (2026-12-13); from states, fields 6,600-7,440 (2026-12-19) | Corneria's city to field 11,300 (2026-12-22) |
| F-Zero X (USA) | from power-on into a race (2026-12-18) | - |
| The Legend of Zelda: Ocarina of Time (USA) | from power-on through the PIF boot to field 4,020 (2026-12-13); from states, 15,000-16,000 (2026-12-18) and 17,000-17,100 (2026-12-22) | power-on to 17,400 |
| Banjo-Kazooie (USA) | from a state, 15,000-16,000 (2026-12-18) | power-on to 15,000; Banjo's house (2026-12-22) |
| Super Smash Bros. (USA) | from a state, 1,020-2,780, a 1P fight (2026-12-20) | power-on to 1,020 |
| GoldenEye 007 (USA) | - | the opening and the Dam (2026-12-19, 2026-12-22) |
| fifteen more cartridges' attract modes | - | all (2026-12-19, second sitting) |

Where this board and n64-rust-fast ran the same fields from the same state, the states and
pictures were byte-identical. Against ares the pictures are the same scenes with the
differences counted in each section; that is agreement between emulators.

**Not rerun on 2026-12-22.** Everything but the unit tests and one of
Dillon's ROMs: the machine was shared and the full set takes hours. No file under `src/` or
`tests/` has changed since `38a6cbe`, so the rows of 2026-12-18 and later are current. Each
older section says what it did not rerun and why. The least current rows are krom Sound,
SaveTest-N64, the save-state round trips and the console build of libdragon's suite: they
were last recorded before 2026-12-13, when the RSP's stepping and the PI's DMA time changed,
and no later section records them again.

**Upstream and downstream.** Upstream: the two cores at the pins above; nothing is waiting to
be repinned (past those pins, `git diff 0a07110 main` in vr4300-python and `git diff 3feb211
main` in rsp-python show documents, comments and the fetch scripts only; checked 2026-12-22).
Downstream: n64-rust carries this repository at `38a6cbe` (its commit `2ffd63c`, 2026-12-20,
on its main line since `cd815e3`, 2026-12-22), so the 2026-12-18 rules and the 2026-12-19
stick, which sections below call "still owed", are carried; nothing in `src/` is waiting to
travel.

**Branches.** `main` is the line. Every other local branch is merged into it
(`git branch --merged main`, 2026-12-22).

**Owed.** The next step is in "Next" at the end; the standing gaps are in "Open items". In
short: no judge for DMA durations or the RSP's and RDP's cycle counts; the PAL row's
functional boot; the 6105 run-time challenge; the Transfer Pak; a continuous-integration
workflow; console captures of any kind.

The older sections follow. Runs used
PyPy 7.3.23 (Python 3.11) under `nice taskset -c 0-19,21-31`, on a shared machine. M1
counts were measured on the tree of `7e54535` (2026-12-04, 6 jobs, load 40-60) and again,
unchanged, on `d8cb90d` with M2a (below), and at `e3fe3d3` with vr4300-python `492d6b9`
when M1 closed (era3-28, 2026-12-07: "M1 closed" below).

## M1: bus, RDRAM, PI, MI, functional boot, frame-buffer reader (era3-12)

| Judge | Command | Count |
| --- | --- | --- |
| Dillon's n64-tests (26 ROMs), r30 verdict, through the cartridge's own 6102 IPL3 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python` (about 1 min) | **26 / 26 PASS** |
| krom's CPUTest/CPU (45 ROMs), verdict from the frame buffer; pictures' verdict text | `python3 validation/run_krom.py --python .venv-pypy/bin/python` (about 1.5 min) | **44 / 45 PASS**; **44 / 44** match their picture (41 pixel-identical); CPUTIMINGNTSC classified (timing: vr4300 rung 4-5, M6) |
| n64_pi_dma_test hardware dumps (64 x 383 records) | `EMU_TOOLS_GPL=... python3 validation/pi_dma_dumps.py --timing` (2 s) | **24,512 / 24,512** records identical; timing **24,509 / 24,512** in the ROM's tolerance |
| nemu64-test `cart_memory`, `rdram`, `mi`, `startup` | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` (about 5 min, the whole ROM; below, era3-28) | **run 2026-12-07**: cart_memory **21 / 22**, rdram **10 / 10**, mi **5 / 5**, startup **2 / 2**; the one failure classified (timing). See "M1 closed" below |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **15 passed** (CPython 3.14.4), **15 passed** (PyPy) |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` (2 min) | **5 / 5 caught** |

Not judged in M1 and why: everything about timing beyond the PI's DMA (the bus costs are
HYPOTHESIS until M6); interrupts reaching the CPU (the MI's line is kept; the core takes
interrupts from rung 2); the RSP, RDP, VI output, AI, SI and joybus (M2-M5).

## M1 closed: nemu64-test through the board (era3-28)

**M1 passed** (validation.md's exit: vr4300-python rungs 1-2 through the board, the PI DMA
dumps, nemu64-test's four groups), with one nemu64-test row classified as timing.
Measured on the tree of `e3fe3d3` (2026-12-07), PyPy 7.3.23, `nice taskset -c
0-19,21-31`, up to 4 jobs, shared machine (load 30-45). Cores: vr4300-python `492d6b9`
(rungs 1-3 and this sitting's fixes), rsp-python `8c574c0`.

`validation/run_nemu64.py` boots `reference/build/nemu64-test-9a8b9f7.z64` (SHA-256
checked) on the 8 MiB machine row (the ROM's heap ends at 7 MiB and its TLB tests map
there), adds a test-host **ISViewer** to the PI bus (the ROM's debug text channel; no
console has one, decisions.md), reads each `Running ...` line and each failure line, pairs
them with the pinned source's test list (`reference/src/nemu64-test`, test names and
levels) and reports per group. The ROM runs every test of its base build in one pass (it
cannot skip): **the whole list, 1040 tests (4637 values), in about 5 minutes** (308 M
instructions); `--groups` picks the groups to report (the run stops after the last one).

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py
    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py --groups cart_memory rdram mi startup

(The runner runs the board in its own process, the interpreter it is started with; `--save
PATH` keeps the raw text and a JSON of every test.)

| Group | Tests (base build) | Result | Failures, classified |
| --- | ---: | --- | --- |
| `cart_memory` (M1) | 22 of 23 listed | **21 / 22** | `DecayAfterSomeClockCycles` (the PI's posted value should still read back after 8-40 loop iterations; ours has expired): timing, the loop's cost needs the I-cache (vr4300 rung 4) and the bus costs (M6), HYPOTHESIS until then |
| `rdram` (M1) | 10 | **10 / 10** | (fixed here: LWR's upper word in the core; Delay's readback and the repeat-mode rotation on the board) |
| `mi` (M1) | 5 | **5 / 5** | (fixed here: MI repeat's length from the aligned start and its 2 KiB wrap) |
| `startup` (M1) | 2 | **2 / 2** | |
| `cop0` (vr4300 rung 2) | 38 of 44 | **29 / 38** | 9 rows test the caches through CACHE and TagLo (rung 4) |
| `tlb` | 46 | **46 / 46** | (fixed here: SWR's BadVAddr) |
| `tlb64` | 11 | **11 / 11** | (fixed here: Address Error writes EntryHi) |
| `exception_instructions` | 24 of 27 | **24 / 24** | (fixed here: BD in a not-taken branch's slot, BC0, BC1's reserved rows raise FPE) |
| `traps` | 14 | **14 / 14** | |
| `overflow_exception` | 15 | **15 / 15** | |
| `address_error_exception` | 11 | **9 / 11** | `UnalignedCacheData`, `UnalignedCacheInstruction`: CACHE at a misaligned address should raise AdEL; CACHE is rung 4's |
| `privilege` | 6 | **6 / 6** | |
| `cop_unusable` | 26 of 27 | **26 / 26** | (fixed here: the COP2 moves' latch, COP2's RI with CE = 2) |
| `cop1` (vr4300 rung 3) | 74 of 76 | **73 / 74** | `CFC1CTC1_0`: FCR0 reads 0x0B00 (n64brew, OBSERVED on retail units), the ROM expects 0x0A00: two tier-3 sources disagree (vr4300 decision 30); not changed |
| `arithmetic` (vr4300 U1/U3) | 396 | **396 / 396** | divide by zero as the core already did: U1/U3 settled by the TEST ROM |
| `jumps` | 19 | **19 / 19** | (fixed here: a link in a jump's delay slot) |
| `rsp` (all, M2) | 227 | **227 / 227** | among them `op_vector_arithmetic` **40 / 40**, `op_vmov_vrcp` **21 / 21**, `op_vector_loads` 21 / 21, `op_vector_stores` 12 / 12, `op_mfc2_mtc2` 2 / 2, `op_cfc2_ctc2` 3 / 3, the scalar rows |
| `sp_memory` (M2) | 23 | **23 / 23** | |
| `rdp` (M4) | 6 | **6 / 6** | |
| `pif_memory` (M5) | 9 | **9 / 9** | |
| `cache` (vr4300 rung 4) | 47 of 58 | 10 / 47 | no caches yet (rung 4) |
| `endian_re` | 9 | 2 / 9 | Status.RE (reverse endian in User mode) is not modelled by vr4300-python (its decision 37) |
| `stresstests_div`, the multiply stress tests | 0 | not in this build | each needs its own cargo feature (`vrcp32_stress_test`, `vrsq32_stress_test`, ...): a separate ROM build, not run |
| `rsp_timing` (4), `timing` (18) | 0 | not in this build | level Timing: the `timing` feature build (M6) |

All of the ROM's base build: **983 / 1040 tests pass**, the ROM's own summary "Failed 60 of
4637" values; every failing test above is classified, 0 unexplained.

What this sitting changed, each with its TEST ROM row (decisions.md, "era3-28"):

- vr4300-python (upstream first, its gates rerun, then repinned): the whole SysAD bus word on
  a single write (`SysAD.write(..., word)`, `bus.drive`: n64-python's open interface corner
  C3); BD and EPC for an exception in a not-taken branch's slot; Address Error for a wide
  address in 32-bit mode; the COP2 moves' latch and COP2's RI with CE = 2; BC0 (never taken);
  BC1's reserved rows raise FPE; a link instruction in a jump's delay slot links to the
  jump's target + 4; LWR keeps the upper word; SWR/SDR's BadVAddr; Address Error writes
  EntryHi. Its decisions 33-42.
- the board: the bus word the core drives goes to the RCP and the PI whole (the wiki's
  "0x56780000" example now reproduces); MI repeat mode's byte count and 2 KiB wrap; RDRAM
  Delay's read-only fields and the 16-bit rotation of a register write in repeat mode.

### M1 gates at era3-28 (tree of `e3fe3d3`, vr4300-python `492d6b9`, 2026-12-07)

| Judge | Command | Count |
| --- | --- | --- |
| Dillon's n64-tests | `python3 validation/run_dillon.py --python .venv-pypy/bin/python --jobs 3` | **26 / 26 PASS** (unchanged) |
| krom CPUTest/CPU | `python3 validation/run_krom.py --python .venv-pypy/bin/python --jobs 3` | **44 / 45**, 44 / 44 pictures' verdict text (unchanged; CPUTIMINGNTSC classified) |
| krom CPUTest/CP0, Exceptions, CP1 (merged from era3-26/27's branches) | the same with `--folder CP0`, `--folder Exceptions`, `--folder CP1` | **2 / 2**; **15 / 17** (ExceptionCompareDisabled: I-cache and bus timing; ExceptionVIIntrDisabled: the VI's interrupt, M3); **45 / 46**, 45 / 45 pictures (CP1TIMINGNTSC classified): as era3-26/27 measured on their branches |
| n64_pi_dma_test dumps | `EMU_TOOLS_GPL=... .venv/bin/python validation/pi_dma_dumps.py --timing` | **24,512 / 24,512**; timing **24,509 / 24,512** (unchanged) |
| krom RSPTest (55), RDPTest/XBUS (3) | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python`; `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python` | **48 PASS, 7 classified**; **3 / 3** (unchanged) |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **122 passed**, CPython 3.14.4 and PyPy (3 new for era3-28) |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` | **32 / 32 caught** (M1's 5 among them; no new board fault: era3-28's board rules are caught by its three unit tests, the core's by vr4300-python's 8 new faults) |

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
timing; nemu64-test's `rsp` groups through the board when era3-28's runner exists (they
pass there: 227 / 227, "M1 closed" above).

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
| tex_sampling_rom | not run | **owed** (no ROM, needs libultra, which the family never uses; no expected pictures). The MIPS GCC is held since 2026-12-12; libdragon's suite runs instead (section "The libdragon test ROMs") |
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

## Clean-room rewrite of M4b (era3-55)

Aubrey's decision "C" (2026-12-07): `rdp/raster.py`, `texture.py`, `pixel.py` and
`pipeline.py`, written in era3-47 with parallel-rdp's source open, were moved aside unread
(to a backup folder outside the repository) and written again from n64brew, the tests and
black-box probes of parallel-rdp (docs/provenance.md, "Clean-room rewrite of M4b"; docs/rdp.md
for the rules found). Measured on branch `rdp-clean` (2026-12-07), PyPy 7.3.23, `nice taskset
-c 0-19,21-31`, at most 4 jobs, shared machine. Cores unchanged: vr4300-python `492d6b9`,
rsp-python `8c574c0`.

| Judge | Command | Count (era3-47 count before) |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **122 passed**, CPython 3.14.4 and PyPy (122); `tests/test_m4b.py` unchanged |
| krom RDPTest/CPU, RDPTest/RSP, RSPTest/XBUS | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 2` | **3 / 3 PASS**, every picture row as before (222 / 240, 222 / 240, 234 / 240) |
| nemu64-test, all groups | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` | `rdp` **6 / 6**; every other group unchanged; **983 / 1040**, "Failed 60 of 4637" (same) |
| Seeded faults, M4b's re-done against the new modules (25-34: slope sign, perspective skipped, combiner A/B swapped, 3-point pivot dropped, 2-cycle COMBINED from the wrong source, dither always on, corruption never applied, AA-off first sample ignored, RH#001 lag removed, 2-cycle memory lag removed) | `DILLON_N64_TESTS=... KROM_N64=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 25` | **10 / 10 caught** (8 / 8); all 34 run: **34 / 34 caught** (without `EMU_TOOLS_GPL`, so the PI DMA dumps were not part of the run) |
| parallel-rdp detector `plain`, seeds 1, 2, 3 | `PARALLEL_RDP_RUN=... python3 validation/detect_parallel_rdp_m4b.py --random 100 --seed S --family plain` | **99, 97, 95: 291 / 300** (300 / 300) |
| detector `aa`, seed 3 | the same with `--family aa` | **84 / 100** (100 / 100) |
| detector `extra`, seed 5 | `--family extra` | **83 / 100** (99 / 100) |
| detector `lags`, seed 3 | `--family lags`; `--their-lags` | **76 / 100**; **95 / 100** (77; 100) |

**Every detector difference classified** (by ablation: each othermode feature switched off in
turn on the differing case until the two outputs agree; the scratch tool is described in
docs/provenance.md). These are rules of the black box the probes have not found yet;
fidelity to a tier-5 detector, never a hardware claim; no test-ROM judge is affected.

- `plain` (9): alpha_cvg_select / cvg_x_alpha with alpha compare or blending (seed 1
  triangle 80; seed 2 triangles 90, 2 (also 2-cycle); seed 3 triangle 26 (also perspective));
  the depth test with per-pixel Z (seed 2 triangle 11, texrect 98; seed 3 triangles 38, 45,
  54: the coverage-dependent and no-Z-coefficient corners).
- `aa` (16): the depth test under anti-aliasing (triangles 27, 32, 43, 67, 90, 99, texrect
  96: interpenetrating mode with partial coverage); the clamp coverage mode and blend enable
  (triangles 0, 55); RH#001 at line ends with the perspective divide (triangles 5, 12, 13);
  alpha fixups (triangle 10, texrects 11, 42); triangle 46 unattributed.
- `extra` (17): YUV texels under the bilinear filter (texrects 3, 5, 43, triangles 19, 65);
  RH#001 with the LOD (triangles 18, 46, 59); convert_one (texrect 14, triangle 25); the
  depth test (texrect 9, triangles 24, 34); the 2-cycle blender with perspective (triangle
  10); texrects 56, 91 and triangle 75 several features at once or none.
- `lags` (24): the hazards' lags this model applies and parallel-rdp does not (so 19 of the
  24 vanish with `--their-lags`); with `--their-lags` 5 remain: triangle 7 (RH#001 at a line
  end), triangles 10, 42 (alpha_cvg_select with 2-cycle alpha compare), triangles 96, 98 (the
  depth test).

Probes, rules and their evidence: docs/rdp.md "Clean-room rewrite of M4b"; choices left
open: decisions.md "Chip-level choices made in the clean-room rewrite of M4b".

## M3 and M5: the VI and AI; the SI, joybus devices and saves (2026-12-08, w5-console-m1)

Measured on the tree of `01f4fc2` (2026-12-08; the docs commit after it changes no code), PyPy 7.3.23, `nice taskset -c 0-19,21-31`,
at most 2 jobs, shared machine (load 15-20). Cores unchanged: vr4300-python `492d6b9`,
rsp-python `8c574c0`. What was built: `vi.py`, `ai.py` (M3); `pif.py`, `joybus.py`,
`saves.py`, `pif_rom.py` (M5); `Board.timed` in `machine.py` (the VI's lines, the AI's
buffers and the SI's transfers acted on when due, so their interrupts reach the CPU
unpolled); `N64.plug` and `N64.fit_saves`. Judges and their evidence: validation.md, "M3
and M5 results"; choices: decisions.md, "Chip-level choices made in M3 and M5".

| Judge | Command | Count |
| --- | --- | --- |
| krom InterruptVI, both VIScrolling programs, the four FrameBuffer programs (M3); InputCPU, InputCPU2Player, InputRDP (M5); CoverageTest (a detector comparison) | `python3 validation/run_krom_vi.py --python .venv-pypy/bin/python --jobs 2` (about 40 s) | **9 PASS, 1 classified** (InputCPU2Player: the picture records the author's input), CoverageTest against MAME's picture 2,079 / 75,840 pixels differ (728 by more than 4) |
| krom CPUTest/Exceptions (ExceptionVIIntrDisabled) | `python3 validation/run_krom.py --python .venv-pypy/bin/python --folder Exceptions --jobs 2` | **16 / 17** (was 15 / 17: ExceptionVIIntrDisabled passes; ExceptionCompareDisabled left, timing) |
| SaveTest-N64 with none, EEPROM 4K, EEPROM 16K, SRAM, FlashRAM | `python3 validation/run_savetest.py --python .venv-pypy/bin/python --out DIR --fields 60` (about 30 s) | **5 / 5** detected as fitted (read by eye from the pictures) |
| nemu64-test, all groups | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` (about 7 min) | **983 / 1040**, "Failed 60 of 4637" (unchanged); `pif_memory` 9 / 9 |
| M1, M2 and M4 judges | their commands above, `--jobs 2` (1 for Dillon) | unchanged: Dillon **26 / 26**; krom CPUTest/CPU **44 / 45** (44 / 44 verdict text), CP0 **2 / 2**, CP1 **45 / 46** (45 / 45); RSPTest **48 PASS, 7 classified**; RDPTest + XBUS **3 / 3**; PI DMA dumps **24,512 / 24,512**, timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **159 passed**, CPython 3.14.4 and PyPy (122 earlier + 22 M3 + 15 M5); `test_m1`'s whole-bus-word check moved from VI_ORIGIN (now masked to 24 bits, DOC) to VI_STAGED_DATA |
| Seeded faults, M3's and M5's (35-47) | `python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 35` | **13 / 13 caught** (unit tests catch each; faults 1-34 not re-run: their modules unchanged) |
| mimi, n64_controller_test | run 2026-12-12 (section "The libdragon test ROMs") | mimi **8 / 8** screens, n64_controller_test **7 / 7** (no pak) and **7 / 7** (Controller Pak, board only) |

Verified versus assumed: verified (TEST ROM, tier 3) are the VI interrupt's rate and its
path through the MI (InterruptVI, ExceptionVIIntrDisabled), ORIGIN scrolling, the scan-out's
geometry on the programs' own settings, the controller's frame round trip, the save chips
as a game's probe sees them; as DOC unit tests, the counter, V_INTR rules and errata, the
AI's buffers and carry, the joybus frame and devices. Assumed (HYPOTHESIS, decisions.md):
every filter's bit-level arithmetic beyond the patent's method, all SI, joybus and AI
timing, the RTC's power-on state, FlashRAM's operation times and chip quirks.

## M4c, the owed judges, M6 started (2026-12-08, w5-console-m1, second sitting)

Measured on the tree of `4b10264` (2026-12-08; the docs commit after it changes no code), PyPy 7.3.23, `nice taskset
-c 0-19,21-31`, at most 2 jobs, shared machine (load 15-20). Cores unchanged: vr4300-python
`492d6b9`, rsp-python `8c574c0`. What was built: docs/rdp.md "M4c as built" (COPY-mode
triangles, the FILL/COPY triangle span, the right-major FILL triangle's hang, chroma key, the
RDP's time as DPC_STATUS and the DP interrupt show it); `run_nemu64.py --build`
(`timing`, `experimental_rdp`); `validation/detect_parallel_rdp_m4c.py`;
`validation/run_krom_sound.py`; `detector_compare.py coverage`; tests/test_m4c.py, test_m6.py.
Choices: decisions.md, "Chip-level choices made in M4c".

| Judge | Command | Count |
| --- | --- | --- |
| parallel-rdp detector, `copy` and `fill` (tier 5) | `PARALLEL_RDP_RUN=... python3 validation/detect_parallel_rdp_m4c.py --family F --random 100 --seed S`, S 1-3 | `copy` **297 / 300**, `fill` **297 / 300** identical (the six classified: rdp.md) |
| nemu64-test `experimental_rdp` build (base list + 12 filled-triangle tests) | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py --build experimental_rdp` (about 5.5 min) | base list unchanged (every group as at M3/M5; "Failed 71 of 4649" with the 12 tests' values); filled triangles **1 / 12**, the ten named failures the test's colour model (pixel sets equal to its CPU model: rdp.md), the randomized one as M4b's finding |
| krom RDPTest/CPU, RDPTest/RSP, RSPTest/XBUS | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 1` | **3 / 3** (rows as before) |
| krom Sound (6 programs), the AI's stream against each program's own buffer file (PCM 16-bit) | `KROM_N64=reference/src/krom-n64 python3 validation/run_krom_sound.py --python .venv-pypy/bin/python --out DIR --fields 60` (about 30 s) | MONO-16 **22,079 / 22,079** pairs equal to `Sample.bin`, STEREO-16 **44,180 / 44,180** to `SampleL.bin` (from the first sound; the stream's one leading silent pair skipped) |
| the same against ares (tier 5, DAC samples 1:1) and MAME 0.285 (tier 5, 44.1 kHz) | the same with `--detectors` (EMU_TOOLS, N64_PIF_DIR, MAME_ROMPATH) | ares: the four PCM programs **every pair equal** over ares's run (7,886, 15,775, 3,942, 7,887 pairs); ALAW and MULAW (decoded by the CPU) 7,505 / 7,506 and 7,507 / 7,508 (the stream's first pair); MAME: r 0.982-0.998, level within 0.16 dB. OBSERVED (ares v148 @ 0aafd85, via ares-n64-detector 0.1.0 @ 3480cd6); OBSERVED (MAME 0.285) |
| krom CoverageTest: ares's VI picture beside MAME's and the board's | `EMU_TOOLS=... N64_PIF_DIR=... KROM_N64=... python3 validation/detector_compare.py coverage --out DIR --python .venv-pypy/bin/python` | **ares and MAME agree**: 0 dots more than 4 levels apart (469 within 4) of 75,840; the board against ares: 1,982 of 151,680 dots more than 4 apart (1,688 within 4, mean 0.5): the board's AA filter arithmetic (HYPOTHESIS, M3) is the outlier: a lead (Open items) |
| nemu64-test `timing` build (Timing level only: cop0's 4 Timing rows, compare 1, rsp_timing 4, timing 18) | `... validation/run_nemu64.py --build timing` | **3 / 26 finished**: cop0 `Random (decrement)`, `Random (masking)` fail (Random 2 apart: one per instruction expected); `Compare (signalling 2)`'s first value fails (61 loop iterations for 666: the CPU's uncached instruction fetches, no I-cache) and its offset-4 value then waits for a Compare already passed (about 2^32 Count ticks): the run cannot go on. Blocked on vr4300-python rung 4 (the caches) and its Random register timing |
| rsp_timing's clock rows, restated | `tests/test_m6.py` | DPC_CLOCK 4/3 of Count over 100,000 ticks (within 20); 24 bits, read-only: **pass** |
| M1-M5 judges | their commands above, 1-2 jobs | Dillon **26 / 26**; krom CPUTest/CPU **44 / 45** (44 / 44 verdict text), CP0 **2 / 2**, Exceptions **16 / 17**, CP1 **45 / 46** (45 / 45); RSPTest **48 PASS, 7 classified** (unchanged); PI DMA dumps **24,512 / 24,512**, timing **24,509 / 24,512** (unchanged) |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **170 passed**, CPython 3.14.4 and PyPy (159 earlier + 9 M4c + 2 M6; test_m4a's four status tests now poll as the test ROM does, its RSP test reads the busy bits, its no-op test no longer counts undrawn COPY triangles) |
| Seeded faults 19-53 (rdp/ changed: M4a's and M4b's re-run, M4c's 48-53 new) | `python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 19` (without `EMU_TOOLS_GPL`) | **35 / 35 caught** (M4c's six by tests/test_m4c.py; the first run missed two, the right-major step and the crossed quarter lines, and two checks were added before the re-run; faults 23 and 25's mutated lines were re-anchored, unchanged in effect, because M4c's code repeats them) |
| krom VI/Input, SaveTest-N64 | `run_krom_vi.py --jobs 2`; `run_savetest.py --fields 60 --jobs 2` | unchanged: **9 PASS, 1 classified**, CoverageTest 2,079 / 75,840; SaveTest **5 / 5** (FlashRAM's picture checked by eye) |

## vr4300-python rung 4 repinned (2026-12-08, third sitting)

The core repinned from `492d6b9` to `fa68aa1` (vr4300-python rung 4: the I- and D-caches,
CACHE's operations and address checks, the write buffer, Random's reset two instructions
after a write to Wired). One board change: a D-cache line fill from the RDRAM registers
(0x03F00000-0x03FFFFFF) is read word by word as the 2-word read already was (`bus.py`;
TEST ROM: nemu64-test rdram_regs `Read00` through kseg0; the board froze there once kseg0
was cached); a line fill from any other non-RDRAM space still freezes (HYPOTHESIS). Measured
on the tree of the commit recording this section, PyPy 7.3.23, `nice taskset -c
0-19,21-31`, at most 2 jobs (load 13-15); the base-list run used the core's working tree on
`PYTHONPATH` before the repin (the same source as `fa68aa1`, with this board change), the
rest the pinned install (the timing build and krom CPU were run both ways, identical). "Before" is the M4c/M6 section above (core `492d6b9`).

| Judge | Command | Before | After |
| --- | --- | --- | --- |
| nemu64-test `timing` build | `run_nemu64.py --build timing` (about 1 min) | **3 / 26 finished**; cop0 Random (decrement), Random (masking) failed; Compare (signalling 2) 61 iterations for 666, then stuck | **26 / 26 finished, 10 / 26 pass**: cop0 3 / 4 (Random (decrement), Random (masking), Count (overflow)); rsp_timing 4 / 4; timing 3 / 18 (RepeatedMFC0Count, CachedLoadsAndStoreTiming, CacheSizeTest). "Failed 1338 of 1604" values. Compare (signalling 2) loops 799 for 666 (0x31F for 0x29A: the MFC0-to-SRL load interlock, vr4300 rung 5); the CPU timing rows wait for rung 5; LoadMiss* measure 28-29 cycles (41-43 expected), LoadFromUncached* 13 (32-36): the bus costs, M6 |
| nemu64-test base build | `run_nemu64.py` (about 4.5 min) | 983 / 1040, "Failed 60 of 4637" | **1032 / 1040**, "Failed 8 of 4637": cache **47 / 47** (was 10), cop0 **38 / 38** (was 29), address_error_exception **11 / 11** (was 9), cart_memory **22 / 22** (was 21: the write decay passes now that the wait loop runs from the I-cache); left: cop1 `CFC1CTC1_0` (FCR0, vr4300 decision 30), endian_re 2 / 9 (Status.RE, vr4300 decision 37); every other group as before |
| Dillon's 26 | `run_dillon.py --jobs 1` | 26 / 26 | **26 / 26** |
| krom CPUTest/CPU | `run_krom.py --jobs 1` | 44 / 45 (44 / 44 verdict text, 41 pixel-identical) | **44 / 45**, 44 / 44, 41 pixel-identical (CPUTIMINGNTSC classified: rung 5 and M6) |
| krom CPUTest/CP0, Exceptions | `run_krom.py --folder CP0`, `--folder Exceptions` | 2 / 2; 16 / 17 | **2 / 2; 17 / 17**: ExceptionCompareDisabled passes (its "No clear" Count delta now in the picture's range: the I-cache) |
| krom CPUTest/CP1 | `run_krom.py --folder CP1` | 45 / 46 (45 / 45, all pixel-identical) | **45 / 46**, 45 / 45, all 45 pixel-identical (CP1TIMINGNTSC classified) |
| n64_pi_dma_test dumps | `EMU_TOOLS_GPL=... pi_dma_dumps.py --timing` | 24,512 / 24,512; timing 24,509 | **24,512 / 24,512**; timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | 170 | **171 passed**, CPython 3.14.4 and PyPy (the RDRAM-register line fill) |
| Seeded faults | `EMU_TOOLS_GPL=... scripts/seeded_faults.py --python .venv-pypy/bin/python` | 53 | **53 / 53 caught** (no new fault: the line-fill rule is caught by its unit test) |

## M6: the board's RDRAM read time, vr4300-python rung 5 repinned (2026-12-08, fourth sitting)

The core repinned from `fa68aa1` to `5baa663` (vr4300-python rung 5: the pipeline's time as
stall rules, `abf2434`; and its decision 61, an uncached read with a miss's stall around the
board's answer). The board: RDRAM reads answer in 17 SClocks to the first word and 2 per
further word, and while the VI scans out a line fill waits 1 SClock more, a single read 2
more in VI_ORIGIN's bank (bus.py; FITTED to nemu64-test's timing rows: decisions.md "M6");
RDRAM writes, RCP registers and PI direct reads keep their HYPOTHESIS costs (no row measures
them). The runner gained the `cycle` feature build (`--build cycle`, built this sitting,
validation.md). A judge fix: `run_krom_vi.py`'s InterruptVI found the program's counter in
RDRAM, where since the rung-4 repin it no longer is (the program's kseg0 stores sit in the
write-back D-cache); it now reads memory as the CPU sees it (`common.cpu_view`). That
failure dated from the rung-4 repin (`fa68aa1`, whose sitting did not rerun the VI judges):
with core `492d6b9` the old runner passes, with `fa68aa1` it fails.

Measured with the core's tree at `5baa663` on `PYTHONPATH` (the timing build and the unit
tests again on the pinned install, identical), PyPy 7.3.23, `nice taskset -c 0-19,21-31`,
1 job (2 at most on the machine), load 15-25. "Before" is the section above (core
`fa68aa1`).

| Judge | Command | Before | After |
| --- | --- | --- | --- |
| nemu64-test `timing` build | `run_nemu64.py --build timing` | 10 / 26 pass, "Failed 1338 of 1604" | **26 / 26**, "Failed 0 of 1604": cop0 4 / 4 (Compare (signalling 2) 666 for 666), rsp_timing 4 / 4, timing 18 / 18 (LoadMiss VI off median 41, LoadFromUncached VI off 32-33; the VI-on rows in range) |
| nemu64-test `cycle` build (new) | `run_nemu64.py --build cycle` | 0 / 12 (13 values) | **0 / 12**: stage-level corners of the core (vr4300-python status.md, rung 5): self-modifying code in a fetched block (6), a CTC1 exception's staging (2), a branch in a delay slot (4) |
| nemu64-test base build | `run_nemu64.py` | 1032 / 1040, "Failed 8 of 4637" | **1032 / 1040**, "Failed 8 of 4637" (FCR0, endian_re: unchanged) |
| Dillon's 26 | `run_dillon.py --jobs 1` | 26 / 26 | **26 / 26** |
| krom CPUTest/CPU | `run_krom.py --jobs 1` | 44 / 45 (44 / 44, 41 pixel-identical) | **44 / 45**, 44 / 44, 41 pixel-identical (CPUTIMINGNTSC classified: still all red; not investigated this sitting) |
| krom CPUTest/CP0, Exceptions | `--folder CP0`, `--folder Exceptions` | 2 / 2; 17 / 17 | **2 / 2; 17 / 17** |
| krom CPUTest/CP1 | `--folder CP1` | 45 / 46 (45 / 45) | **45 / 46**, 45 / 45 (CP1TIMINGNTSC classified, all red) |
| krom RSPTest | `run_krom_rsp.py --jobs 1` | 48 PASS, 7 classified | **48 PASS, 7 classified** |
| krom RDPTest + XBUS | `run_krom_rdp.py --jobs 1` | 3 / 3 | **3 / 3** (rows as before) |
| krom VI/Input, CoverageTest | `run_krom_vi.py --jobs 1` | 9 PASS, 1 classified (at `01f4fc2`, core `492d6b9`) | **9 PASS, 1 classified** with the runner's fix (8 PASS before it: InterruptVI, the runner's blind spot above); CoverageTest 2,079 / 75,840 (unchanged) |
| krom Sound | `KROM_N64=reference/src/krom-n64 run_krom_sound.py --fields 60 --jobs 1` | MONO-16 22,079 / 22,079, STEREO-16 44,180 / 44,180 | every captured pair equal: MONO-16 **22,078 / 22,078**, STEREO-16 **44,178 / 44,178** (one and two pairs fewer reach the 60 fields: the CPU is slower now) |
| SaveTest-N64 | `run_savetest.py --fields 60 --jobs 1` | 5 / 5 | **5 / 5** detected as fitted (by eye; the none and SRAM pictures' bytes differ from the last sitting's, their text the same) |
| n64_pi_dma_test dumps | `EMU_TOOLS_GPL=... pi_dma_dumps.py --timing` | 24,512 / 24,512; 24,509 | **24,512 / 24,512**; timing **24,509 / 24,512** |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | 171 | **173 passed**, CPython 3.14.4 and PyPy (2 M6: the RDRAM read times, the VI's share) |
| Seeded faults | `scripts/seeded_faults.py --python .venv-pypy/bin/python --first 54` | 53 | **4 / 4** new (54-57: the RDRAM time, the per-word time, the VI's share by bank, the VI's share while off), each caught by tests/test_m6.py; 1-53 not re-run (their modules unchanged but bus.py, whose earlier faults are not in its changed lines) |

Not done in M6 this sitting: DMA durations (SP, SI, AI) and the RSP's and RDP's cycle
counts: no row of the pinned test list times them (decisions.md "M6"); RCP register read
costs (no row). CPUTIMINGNTSC and CP1TIMINGNTSC, now that the pipeline is timed, are the next
timing judges to read closely (instructions per VI half-line against krom's pictures).

## M6, fifth sitting: the RCP read time from krom's TIMINGNTSC; the VI's AA filter and dedither against ares (2026-12-09)

Two changes. **bus.py**: a CPU read of RCP space answers in 10 SClocks (was 4), FITTED to
krom's CPUTest/CPU/TIMINGNTSC and CP1/TIMINGNTSC; RCP writes, the RDRAM registers and the
PIF keep 4 (HYPOTHESIS). **vi.py**: the AA filter's weight rounded to nearest, fewer than
two fully covered neighbours leaving the pixel, the penultimate values taken literally
(two neighbours swap), the line above row 0 fetched from memory, dedither on 5-bit values
(OBSERVED: ares, by black-box probes). Choices: decisions.md "M6's fifth sitting". Cores
unchanged (vr4300-python `5baa663`, rsp-python `8c574c0`). Measured on the tree of the
commit recording this section, PyPy 7.3.23, `nice taskset -c 0-19,21-31`, at most 2 jobs,
shared machine (load 18-22).

**The TIMINGNTSC programs.** Each row counts iterations of `op; lw VI_V_CURRENT; sync; bne;
addiu` while the VI's half-line counter goes from 0 to 0x200 (1,525,343 PCycles) and
passes only on the exact count of the author's console (TEST ROM, tier 3; the console's own
counts jitter by up to 4 between rows whose loops take the same time on any model, so an
exact pass is not expected of any model). `run_krom.py` now reads each row's count (t0 at
the program's COUNTWORD store) and prints it beside its check value:

    python3 validation/run_krom.py --python .venv-pypy/bin/python --one TIMINGNTSC/CPUTIMINGNTSC.N64
    python3 validation/run_krom.py --python .venv-pypy/bin/python --folder CP1 --one TIMINGNTSC/CP1TIMINGNTSC.N64

| CPUTIMINGNTSC rows | Console (check data) | Before (RCP read 4) | After (RCP read 10) |
| --- | --- | --- | --- |
| the 36 one-cycle rows (ADD ... XORI, the shifts) | 56,091-56,095 | 84,737-84,741 (+51 %) | 56,491-56,494 (+0.71 %) |
| MULT, MULTU | 49,986-49,988 | 72,635 (+45 %) | 50,844-50,845 (+1.7 %) |
| DMULT, DMULTU | 46,007-46,010 | 63,553 (+38 %) | 46,221 (+0.46 %) |
| DIV, DIVU | 24,177 | 28,246 (+17 %) | 24,211 (+0.14 %) |
| DDIV, DDIVU | 16,108 | 17,840 (+11 %) | 16,141 (+0.20 %) |

| CP1TIMINGNTSC rows | Console | Before | After |
| --- | --- | --- | --- |
| ABS, NEG (.S, .D), CVT.D.S | 56,092-56,095 | 84,738-84,741 (+51 %) | 56,492-56,494 (+0.71 %) |
| CVT.S.W, CVT.D.W, CVT.S.L, CVT.D.L, CVT.S.D, DIV, MUL, SQRT (.S, .D) | 55,991-55,997 | 84,737-84,741 (+51 %) | 56,491-56,494 (+0.89 %) |
| ADD, SUB (.S, .D) | 53,172-53,175 | 78,219-78,220 (+47 %) | 53,519 (+0.65 %) |
| CEIL, FLOOR, ROUND, TRUNC, CVT.W, CVT.L (16 rows) | 49,984-49,988 | 72,632-72,635 (+45 %) | 50,842-50,845 (+1.7 %) |

Still red, all 82 rows (0 exact, before and after): every row's count is now 0.14-1.72 %
above the console's. In PCycles an iteration the board is 0.09-0.24 faster than the console
on every class, 0.52 on the MULT and float-to-integer class: the instructions' own costs
relative to the one-cycle rows agree with the core (MULT +3, DMULT +6, DIV +36, DDIV +67.5,
ADD.fmt +1.5 PCycles against the console's +3.3, +6.0, +35.9, +67.5, +1.5), so the residue
is the RCP read, not the core: a fraction of an SClock per read, HYPOTHESIS the VI's
scan-out fetches (decisions.md). Not fitted further.

**The VI's AA filter and dedither**, against ares by black-box probes
(`validation/vi_probe.py`, new: a probe ROM of our own MIPS words through nust64 and
libdragon's open IPL3, a random 32-bit buffer with 30 % partially covered pixels, 1:1
scale; the board's VI on the same buffer at the same address; OBSERVED, tier 5):

    NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages \
        python3 validation/vi_probe.py --out DIR --seed S [--ctrl 0x3]

| Judge | Command | Before | After |
| --- | --- | --- | --- |
| krom CoverageTest: the board against ares (detector) | `EMU_TOOLS=... N64_PIF_DIR=... KROM_N64=... python3 validation/detector_compare.py coverage --out DIR --python .venv-pypy/bin/python` | 1,982 of 151,680 dots more than 4 apart (1,688 within 4) | **151,680 / 151,680 equal** |
| krom CoverageTest against MAME's picture beside the ROM | `run_krom_vi.py` | 2,079 of 75,840 differ (728 by more than 4) | 469 differ, **0 by more than 4** (ares against MAME: the same 469) |
| vi_probe, AA mode 0 (ctrl 0x3), seeds 1, 2 | above | seed 1: 109,109 / 152,960 | **147,888 / 147,888** interior dots equal, each seed (ares shows dots 8-631 and 237 rows) |
| vi_probe, divot (0x13), AA mode 1 (0x103), seed 3 | above | not run | **147,888 / 147,888** each |
| vi_probe, dedither with AA mode 0 (0x10003), REPLICATE (0x10303), seed 4 | above | 44,056 / 147,888 (0x10003, seed 3) | 147,884 and 147,882: the 4-6 left are row 0 beside the line above at physical 0 (memory the IPL3 left on ares, zero on the board: classified, not a rule) |
| vi_probe, dedither with AA mode 1 (0x10103), RESAMPLE (0x10203) | above | | 44,468 and 37 / 147,888: **classified**, ares dedithers in these modes, the DOC says they give vertical streaks; the board keeps it off (decisions.md) |

| Other judges | Command | Count |
| --- | --- | --- |
| nemu64-test base build | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` | **1032 / 1040**, "Failed 8 of 4637" (unchanged) |
| nemu64-test `timing` build | the same with `--build timing` | **26 / 26**, "Failed 0 of 1604" (unchanged) |
| nemu64-test `cycle` build | `--build cycle` | 0 / 12 (13 values), unchanged: the core's stage-level corners |
| Dillon's 26 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python --jobs 1` | **26 / 26** |
| krom CPUTest/CPU, CP0 | `run_krom.py --jobs 1`, `--folder CP0` | **44 / 45** (44 / 44 verdict text; CPUTIMINGNTSC above), **2 / 2** |
| krom CPUTest/Exceptions, CP1 | `--folder Exceptions`, `--folder CP1` | **17 / 17**; **45 / 46** (45 / 45 verdict text; CP1TIMINGNTSC above) |
| krom RSPTest | `run_krom_rsp.py --jobs 1` | **48 PASS, 7 classified** (unchanged) |
| krom RDPTest + XBUS | `run_krom_rdp.py --jobs 1` | **3 / 3** (rows as before) |
| krom VI/Input | `run_krom_vi.py --jobs 1` | **9 PASS, 1 classified** (unchanged); CoverageTest above |
| krom Sound | `KROM_N64=reference/src/krom-n64 run_krom_sound.py --fields 60 --jobs 1` | MONO-16 **22,078 / 22,078**, STEREO-16 **44,178 / 44,178** (unchanged) |
| SaveTest-N64 | `run_savetest.py --fields 60 --jobs 1` | **5 / 5** detected as fitted (by eye) |
| n64_pi_dma_test dumps | `EMU_TOOLS_GPL=... .venv/bin/python validation/pi_dma_dumps.py --timing` | **24,512 / 24,512**; timing **24,509 / 24,512** (unchanged) |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **178 passed**, CPython 3.14.4 and PyPy (173 + 5: the RCP read time, the PI interrupt on time, three VI rules) |
| Seeded faults | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 54` | **10 / 10 caught** (54-57 again, bus.py changed; 58-63 new: the RCP read time, the AA rounding, one neighbour enough, no line above row 0, 8-bit dedither, the PI interrupt only at a PI access; each by the unit tests). All 63 run: **63 / 63 caught** (`EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python`, the PI DMA dumps included) |

**A commercial cartridge reaches its title screen (goal 4).** Super Mario 64 (USA) on the
board (`validation/run_cart.py`, new; `NO_INTRO_DIR`, read in memory) idled before its
first picture: the PI raised its DMA interrupt only at the next PI register access, and
libultra's PI manager waits on the interrupt alone. With the PI's DMA end on the board's
timeline (pi.py `wake`, machine.py `Board.timed`; decisions.md) it boots through the
cartridge's IPL3 and draws the Nintendo logo, the black interval and the title screen
(Mario's head over the tiled background, "PRESS START") in 600 fields, 577 M instructions,
about 20 minutes under PyPy. Matched against ares (frames 20-700, every 20;
`detectors.match_picture`, OBSERVED, tier 5):

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Super Mario 64 (USA)" --fields 600 --every 30 --out DIR

| Board field | ares frame | Dots equal / within 4 / more than 4 (of 151,680) | Reading |
| --- | --- | --- | --- |
| 90-180 (the logo) | 320 | 21,850 / 128,728 / 1,102 | the same picture; half the dots one level apart: ares adds gamma-dither noise with gamma off, the board does not (decisions.md) |
| 480 (the title screen) | 700 | 13,631 / 113,009 / 25,040 | the same scene; the head animates, so frames match only roughly (ares sampled every 20); the board's head shows dark speckles inside its surfaces that ares does not: a lead for the RDP (Z or coverage on 1/2-cycle triangles; cf. the classified depth-test differences of the clean-room M4b) |

No controller input was given, so nothing past the title screen is reached; no audio was
compared.

M6's remaining parts, the judges they lack (goal 3 of this sitting): **SP DMA, SI DMA, AI
DMA durations** and **the RSP's and RDP's cycle counts** have no row in nemu64-test 9a8b9f7's
lists (its `rsp_timing` times only the DPC clock against Count; its `timing` group times the
CPU, the caches and RDRAM reads), and none of krom's programs we hold prints a duration for
them; the PI's DMA is already judged by the n64_pi_dma_test dumps. Nothing was fitted:
what would settle each is a console probe timing a DMA of several lengths against Count
(SP, SI, AI) and an RSP loop and an RDP primitive against DPC_CLOCK; rsp-python rung 6 owns
the RSP's pipeline.

## M6, sixth sitting: Super Mario 64's speckles (the RDP's coverage write and blend test against ares); a controller script; more cartridges (2026-12-10)

Cores unchanged (vr4300-python `5baa663`, rsp-python `8c574c0`). Measured on the tree of
the commit recording this section, PyPy 7.3.23, `nice taskset -c 0-19,21-31`, at most 2
heavy jobs, shared machine.

**The speckles (goal 1).** Recorded per pixel on the board (a scratch hook), the dark dots
inside the title screen's head were edge pixels between two of its triangles left showing
the background: the background, drawn fully covered and not blended in clamp mode, wrote
(8 + memory coverage) & 7, so kept the stale coverage of the buffer's last frame, and the
head's shared edges then overflowed and failed the depth test or blended toward it.
`validation/rdp_probe.py` (new) probes the depth test and coverage write through ares
(parallel-rdp is not in the GPL tool repositories; ares draws with paraLLEl-RDP): two
rules changed, both OBSERVED (tier 5; docs/rdp.md "The depth test and coverage against
ares", decisions.md "M6's sixth sitting"):

- cvg_dest clamp, a pixel not blended: writes (coverage - 1) & 7 (was (coverage + memory
  coverage) & 7; the same when the memory's coverage is 7, all the earlier probes had);
- the blender's AA edge test also needs the pixel near the memory's depth when the depth
  compare is on (a partly covered pixel far in front is written as it is).

| Judge | Command | Before | After |
| --- | --- | --- | --- |
| rdp_probe `zcvg`, seeds 1, 2 (532 random cases) | `NUST64=... EMU_TOOLS=... N64_PIF_DIR=... PYTHONPATH=.venv/lib/python3.14/site-packages python3 validation/rdp_probe.py --out DIR --seed S` | 425 identical | **481** (coverage dots 136,073 / 136,192, colour 136,063 / 136,192) |
| rdp_probe `mixed`, seeds 3, 4 (held out) | the same with `--family mixed` | 466 | **498** |
| Super Mario 64 title, board field 540 against ares frame 610 | `run_cart.py "Super Mario 64 (USA)" --save eeprom4 ...` | speckles throughout the head (657 dark dots in its frame buffer, field 535) | **none seen**; the dark-dot count of the picture (a scratch measure: a dot under half its neighbours' median) 135 against ares's 146 over its title frames, where it was 283 before (the same measure counts the eyes', the text's and dither's dots) |

The rest left classified (rdp.md): the interpenetrating mode's scaled coverage in front,
near and overflowing (ares never fails it, and reads one more than the floor, yet no
variant matches more cases); decal pixels near and overflowing; a few blended values.

The title against ares with the EEPROM fitted (`--save eeprom4`; the board's fields now
run 70 behind ares's frames, so pictures pair one for one): field 480 / frame 550 3,951
dots more than 4 apart, 500 / 570 4,156 (before this sitting, without the EEPROM: field
480 against frame 700, 25,040); the head-on fields 520-550 / 590-620 24,000-32,000, the
head's pose a frame of animation apart (ares sampled every 10 frames).

**A controller script (goal 2).** `run_cart.py --input` takes the family tool contract's
JSON Lines (ares's detector's own form); `--save eeprom4` fits the cartridge's EEPROM
(0xFF, as ares fills a new game's). `validation/inputs/sm64-castle-{board,ares}.jsonl`
press start at the title, A on file A, then A and start through the letter (the board's
frames are ares's less 75: with the EEPROM fitted, the board's fields run 70-75 behind
ares's frames from the title on).

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Super Mario 64 (USA)" --fields 3300 --every 50 --save eeprom4 \
        --input validation/inputs/sm64-castle-board.jsonl --out DIR      # 2 h 11 min, 3.6 G instructions

**The board reaches the castle grounds**: the title, the file select (the hand on file A,
"NEW"), the letter, Lakitu's flight past the castle, the moat and the bridge, the hills,
and Lakitu at the pipe at field 3300, scene for scene as ares's run of the same presses
(`ares2`, frames to 3600; Mario jumps from the pipe at ares frame ~3600, past the board's
run). Field 3300 / frame 3350: 24,574 of 151,680 dots more than 4 apart (Lakitu's and the
camera's position: the board 25-75 fields behind, varying with the scene); no speckles
and no missing surface seen in the frames compared by eye (every 100th).

**More cartridges (goal 3).** `cartridge.py` now names the CIC of the census's other
retail IPL3 groups (6101, 6103, 6105, 6106; 6105's challenge still unanswered). Each title
run from power-on with its EEPROM, every 30th field matched against ares (frames 30-1200,
every 30):

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Mario Kart 64 (USA)" --fields 720 --every 30 --save eeprom4 --out DIR

| Title (CIC) | Board fields, time | Reached | Against ares (dots of 151,680 more than 4 apart, best frame) | Reading |
| --- | --- | --- | --- | --- |
| Mario Kart 64 (USA) (6102) | 720, 28 min | the Nintendo logo's spin and fade; not yet the title (ares: title from frame ~600) | field 300 / frame 300: 27,937; 540 / 540: 41,963 (the spinning logo's pose) | the same pictures, but **the logo's animation runs about 1.6 times slower on the board** (ares fades at frame ~420, the board at field ~660): the game drops frames on the board, its work per frame taking longer in board time (HYPOTHESIS: the RDP's or the RSP's time, timing.py, rsp-python rung 6). Super Mario 64 keeps in step with ares (70-75 fields), so the load is the lead |
| Banjo-Kazooie (USA) (6103) | 840, 43 min | the N64 logo, the dragonfly, the Rareware logo (pre-title) | 600 / 690: 28,639; 840 / 930: 42,470 | the same scenes about 90 fields behind ares; particles and lens flares placed differently; the first 6103 cartridge booted (its IPL3 and seed) |
| Star Fox 64 (USA) (6101) | 1080, 27 min | "STARFOX", "IN", the N64 logo over the sun (ares: frames 600-1200) | 900 / 1050: 147,557; every pair above 134,000 | the same scene, but **the lens flare's large halo rings are missing** on the board and its picture averages 93 against ares's 103 levels: a lead for the RDP (a blended, translucent primitive over the whole screen), next sitting; the star field's dots differ too (the game's random numbers: OBSERVED only) |

**Gamma dither (goal 4).** A controlled probe (`vi_probe.py --ctrl 0x307 --partial 0
--seed 5`: a flat-coloured 32-bit buffer, gamma dither on, gamma off): ares adds 0 or 1
to each channel (57 % ones; 18,818 / 147,888 dots equal to the board's, every other within
1). OBSERVED, tier 5; krom's note (tier 3: dither needs gamma) still outranks it, so the
board keeps it off (decisions.md). Not settled without a console capture.

| Other judges | Command | Count |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **180 passed**, CPython 3.14.4 and PyPy (178 + 2: the clamp rule, the near edge test) |
| Seeded faults 64-65 (the clamp rule reverted, the edge test without near) | `python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 64` | **2 / 2 caught** (by the unit tests). Faults 1-63 not re-run: only `rdp/pipeline.py` and `cartridge.py` changed, and the RDP faults 25-34 still apply as text and are caught by tests/test_m4b.py, which passes |
| nemu64-test base build | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` | `rdp` **6 / 6**; "Failed 8 of 4637" (unchanged) |
| krom RDPTest + XBUS | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 1` | **3 / 3**, rows as before |
| krom VI/Input, CoverageTest | `python3 validation/run_krom_vi.py --python .venv-pypy/bin/python --jobs 1` | unchanged: 9 PASS, InputCPU2Player classified; CoverageTest 469 of 75,840 against MAME's picture, 0 by more than 4 |
| Dillon's 26 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python --jobs 1` | **26 / 26** |
| krom CPU/CP0/CP1/RSP, Sound, SaveTest, the PI DMA dumps | not re-run | the CPU, RSP, AI, SI, PI and VI code did not change |

## R3: save states (2026-12-10)

n64-rust's request R3 answered: the save-state format both tiers write and read, owned by
the specification ([savestate.md](savestate.md); choices in decisions.md "R3"). New:
`src/n64_python/savestate.py` (the census per part, the `N64STATE` container, `save`,
`load`, `restore`, `census_problems`, `census_markdown`), `src/n64_python/isviewer.py`
(moved from run_nemu64.py, so the state can name it), tests/test_savestate.py,
validation/run_savestate.py, `--savestate` in scripts/seeded_faults.py. No hardware
behaviour changed: every earlier judge's code is untouched (the ISViewer moved verbatim).

| Judge | Command | Result |
| --- | --- | --- |
| Unit tests (PyPy, CPython) | `.venv-pypy/bin/python -m pytest -q`, `.venv/bin/python -m pytest -q` | **all pass** (tests/test_savestate.py: the census guard, every field round-tripped with random values, the widest values the hardware holds, the refusals, a booting console continued, a due SYNC_FULL and set 9th bits carried) |
| Round trips, test ROMs | `python3 validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2` | **37 / 37 identical**: Dillon's 26 and basic.z64 with every device (5 save points each: three in the boot, the program's half way run to its end, and the first moment each kind of work is under way), krom RDPTestCPU, RDPTestRSP, XBUS, LTV, VMULF (5 to 7 points), SaveTest-N64 with none, EEPROM 4K, 16K, SRAM, FlashRAM (saved at field 30, 15 fields of timeline identical) |
| Round trips, commercial | `... --carts --only "cart/Super Mario 64 (USA)" "cart/Star Fox 64 (USA)"` (NO_INTRO_DIR) | **2 / 2 identical**: saved at field 60, 30 fields of timeline and the end state identical; extra points identical (SM64 3 / 3, Star Fox 64 4 / 4) including the RSP running, an SI transfer, and (Star Fox 64) an RDP SYNC_FULL due |
| Seeded faults | `python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --savestate` | **19 / 19 caught** in one pass on the final tree (2026-12-10, about 20 min, time limit 1,200 s a fault, none reached), each by a behavioural check (the docs-census test left out of the gate: it catches any census edit by its text). The first honest pass caught 16: a due SYNC_FULL and the 9th bits declared not state, and the RSP's PC a byte wide, passed everything, because no test ROM's save point holds them and the random test draws its widths from the census itself. Two tests were added for those (named fields and hardware widths, listed in the test, not the census) |
| Cross-tier files, n64-python both sides (separate processes) | `... --write DIR --only <cases>`, then `... --check DIR` (`--carts` for the cartridges) | **6 / 6 cases, 26 / 26 pairs identical**: basic.z64 5, RDPTestRSP 8, VMULF 7, SaveTest EEPROM 16K 1, FlashRAM 1, Super Mario 64 (USA) 4; a compare file swapped for another point's: refused (`FAIL 0 / 1`, exit 1) |

States are 8.4 to 9.1 MB (a 4 MB console's RDRAM and its 9th-bit plane, a byte per byte,
uncompressed: R3 proposes byte arrays raw); save 40 to 120 ms, load 30 to 130 ms on PyPy. Not covered: the 64DD, the Transfer
Pak, and controller-pak data written by a game at a save point (only random contents).

## M6, seventh sitting: the RDP's noise (Star Fox 64's halo); Mario Kart 64's pace re-read (2026-12-10)

Cores unchanged (vr4300-python `5baa663`, rsp-python `8c574c0`). PyPy 7.3.23, `nice taskset
-c 0-19,21-31`, at most 2 heavy jobs, shared machine (load 11-18).

**Star Fox 64's missing halo (goal 1).** `validation/rdp_replay.py` (new) records a game's
own RDP frames on the board from a save state and replays one, the same RDRAM and command
words, through ares and through the board's RDP (docs/rdp.md "Noise" for the method and the
dead ends). From the board's own list **ares drew the halo**: the game sends it, the RDP
draws it differently. Bisecting the list found the flare drawn with alphas 0x06-0x16 under
the RGB and alpha **noise dithers**, which the board left out (a five-bit blend weight of 0
where ares's dithered alpha gives 1-2). The noise is now modelled: three LFSRs (DOC:
n64brew; Thar0/RDP-Noise's README, console captures; sources.md) stepping with the RDP's
cycles, feeding NOISE (abc100000) and both noise dithers (phase and bit use HYPOTHESIS;
decisions.md "M6's seventh sitting"). A noise pixel is a function of the cycle it enters at,
so no new console state (the save-state census unchanged).

    # a state on the way, then the record, the replay and the report
    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Star Fox 64 (USA)" --fields 900 --save eeprom4 --state-at 880 --out RUN
    PYPY_GC_NURSERY=1M ... validation/rdp_replay.py record "Star Fox 64 (USA)" \
        --state RUN/state-00880.n64state --fields 8 --out REC
    NUST64=... EMU_TOOLS=... N64_PIF_DIR=... PYPY_GC_NURSERY=1M ... validation/rdp_replay.py \
        replay REC 0 --out OUT [--upto N]
    python3 validation/rdp_replay.py report OUT

| Judge | Before | After |
| --- | --- | --- |
| Star Fox 64's frame of field 883 replayed, board against ares (OBSERVED, tier 5) | mean level 92.8 against 103.5; 147,628 of 151,680 dots more than 4 apart; no halo | **104.0 against 103.5**; every 40 x 24 block within 1.5 levels; 53,093 dots more than 4 apart (the noise: no two generators agree dot for dot) |
| The game run on from field 880, fields 900-1080 matched to ares's frames | 147,557 dots more than 4 apart at field 900, mean difference 14.0 | **62,269**, mean difference 4.0 (fields 960-1080 alike); the halo and ghosts drawn as ares draws them (by eye, every 10th field); board field N shows ares's frame N + 60 |
| MAME 0.285, the same title (a second detector, pictures only) | — | draws the halo too (by eye; a darker background than ares's) |

**Mario Kart 64's "slow logo" was a misreading (goal 2).** The sixth sitting read the logo as
1.6 times slower on the board from pictures every 30 fields of a spinning logo (aliased) and
a misread contact sheet. Matched field by field (the board every 2nd field from a state at
field 300 and 400, ares every frame 300-720, `detectors.match_picture` in a window), **the
board shows at field N what ares shows at frame N + 52 or 53, for every N from 302 to 660**,
most pairs within 0-180 dots of 151,680 more than 4 apart (field 540 / frame 593: 0); the fade
to white begins at board field ~660, ares frame ~713. Both run the logo at 30 game frames a
second (the VI origin changes every other field on the board; ares's picture every other
frame); the board's CPU waits 97 % of its samples in the idle loop at 0x800005B8; its audio
keeps up (448.0 samples a field queued, 448.1 the DAC's rate). Nothing to fix.

**Banjo-Kazooie (USA)'s pre-title, first look.** Its frame shown at field 603 (from a state
at field 600: the dragonfly, the smoke trail, the lens-flare discs) replayed through ares and
the board's RDP: placed where most dots agree (the report now searches the horizontal offset
as well: the board's picture is the VI's window, ares's a bordered 640 x 240), **106,138 of
124,605 dots within 4 and 3,263 further**, every block within 0.5 levels save the leftmost
column (the board shows 8-odd columns ares's picture leaves black: a VI window question,
open). The RDP draws the game's list as ares does. And the running game (board every 30th
field, 600-720; ares every frame, 600-900; `detectors.match_picture` in a window): **board
field N shows ares's frame N + 95 for every N sampled**, 3,195-3,257 of 151,680 dots more than
4 apart, so the sixth sitting's "particles and flares placed differently" was the 90-odd
field offset matched loosely, not a difference. The offsets (Banjo-Kazooie 95, Star Fox 64
60, Mario Kart 64 52) are constant within a run: the boot to the first picture takes longer
on the board than in ares, then the games keep pace (open: where in the boot).

**run_cart.py** gains `--state-at F,F` and `--from-state FILE`: Mario Kart 64 continued from
its field-300 state reaches field 420 at 621,335,552 instructions, as the run from power-on
does.

| Other judges | Command | Count |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **205 passed**, CPython 3.14.4 and PyPy (3 new: the registers against the README's polynomials, the alpha noise dither's faint layer, the RGB noise dither per channel) |
| Seeded faults, all | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python` | **69 / 70** in one pass: "register a's polynomial" missed (the test read the module's own table); the test now names the README's polynomials, and faults 66-70 rerun: **5 / 5 caught** (`--first 66`). Fault 30 ("dither always on") rewritten for the new code, caught |
| Save-state round trips | `python3 validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2`; `... --carts --only "cart/Super Mario 64 (USA)" "cart/Star Fox 64 (USA)"` | **37 / 37** and **2 / 2 identical** (unchanged); and a state saved in Star Fox 64's flare scene (field 887 of a run from the field-880 state, the noise dithers in use) continues identically for 6 fields (a scratch check through `savestate.save`/`restore`) |
| nemu64-test base build | `PYPY_GC_NURSERY=1M ... validation/run_nemu64.py` | `rdp` **6 / 6**; "Failed 8 of 4637" (unchanged) |
| krom RDPTest + XBUS | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 1` | **3 / 3**, rows as before |
| Dillon's, krom CPU/RSP/VI/Sound, SaveTest, the PI DMA dumps | not re-run | only rdp/pipeline.py and rdp/pixel.py changed in `src/`; the PI DMA dumps, Dillon's basic.z64 and krom's RSP programs ran in every seeded fault's gate |

## R4: the PIF boot (2026-12-12)

Requested by n64-rust (its docs/requests.md R4). Cores unchanged (vr4300-python `5baa663`,
rsp-python `8c574c0`). PyPy 7.3.23, `nice taskset -c 0-19,21-31`, at most 2 heavy jobs.

**Built.** `N64.pif_boot(cart, pif_rom)` (machine.py): the player's PIF boot ROM, found
through `MAME_ROMPATH` (pif_rom.py `find_pif_rom_mame`: MAME's `n64.zip`, `pifntsc.bin`),
mapped at 0x1FC00000 until the lockout; the CPU from its reset vector; the PIF's power-on
exchange with the cartridge's CIC (cic.py: the seeds and checksums of n64brew's PIF-NUS
table for 6101-6106 and 7101-7106, the scrambles of CIC-NUS), the region check, the boot
word, the boot commands 0x08, 0x10, 0x20, 0x40 (a checksum mismatch freezes the machine)
and the run-mode challenge 0x02 (inverted; 6105/7105 unanswered: U10). `insert` wires the
cartridge's CIC in both boots. The functional boot (`N64.boot`) stays the default; every
existing gate runs it unchanged. The save-state format is unchanged (version 1): the new
PIF attributes are transient or identity, and no state can be taken while the ROM is mapped.
The firmware rule kept: the ROM run, never read, printed or disassembled; the scratch
observers logged I/O addresses and values only, withholding SP memory, cartridge and PIF ROM
words; nothing in the board is keyed to the ROM's words or addresses.

**The gate.** `MAME_ROMPATH=... NO_INTRO_DIR=... python3 validation/run_pif_boot.py --python
.venv-pypy/bin/python --mame`: each case booted both ways and compared at the IPL3's first
instruction and at the game's (docs/validation.md, "R4"), plus MAME 0.285's handover:

| Case | CIC | PIF boot to IPL3 / to the game (instructions) | Functional vs PIF | MAME vs PIF |
| --- | --- | --- | --- | --- |
| Dillon's basic.z64 | 6102 | 410,006 / 17,482,623 | PASS | not run (not a MAME set) |
| krom's CPUADD | 6102 | 410,006 / 17,515,043 | PASS | not run |
| nemu64-test (libdragon's IPL3) | 6102 | 407,595 / 6,314,800 | PASS (entropy from C0_COUNT classified) | not run |
| Super Mario 64 (USA) | 6102 | 410,006 / 17,706,427 | PASS | agree: every GPR and Status; 13 classified (time, MAME's power-on registers) |
| Star Fox 64 (USA) | 6101 | 410,170 / 18,145,905 | PASS | agree, 15 classified (incl. MAME's 6101 version bit: s7 = 1, the board 0) |
| Banjo-Kazooie (USA) | 6103 | 409,806 / 14,876,046 | PASS | agree, 26 classified (incl. MAME's 0x3F IPL2 seed) |
| Legend of Zelda, The - Ocarina of Time (USA) | 6105 | 409,846 / 16,995,760 | PASS (the functional boot given IPL2's `ra`; the RSP's PC at entry is time) | agree, 26 classified (as 6103) |
| F-Zero X (USA) | 6106 | 409,152 / 14,685,244 | PASS | agree, 27 classified (as 6103) |

**8 / 8** in 57 s at `--jobs 2`. At the game's entry the two boots agree in RDRAM, DMEM,
IMEM, the caches, every GPR, CP0 and RCP register but time (Count, Random, the VI counter,
the PI/SI status of the moment), the PIF's command byte (0x80, the PIF boot; 0, the
functional) and libdragon's entropy. No closed-box N64 detector is built in emu-tools-gpl or
emu-tools-gpl2, so MAME (closed box) and ares (ISC, read for facts) are the detectors; ares
was not run in the gate (its PIF ROM, `N64_PIF_DIR`, would be the same player file).

**Found.**
- The real IPL2, run with each CIC's documented seed, passes the PIF's compare against the
  documented checksum for 6101, 6102 (Nintendo's and libdragon's IPL3), 6103, 6105 and 6106:
  PIF-NUS's table checked by the firmware itself (OBSERVED).
- The PIF's command byte is 0 at power-on, not PIF-NUS's 0x80: with 0x80 the board's PIF
  boot never reaches the lockout; MAME's first read and ares's PIF agree with 0 (OBSERVED).
- C15 settled: IPL2 loads DMEM from 0x40 only (0x000-0x03F stay as at power-on on all 8
  cases); boot.py now copies 0x40-0xFFF (OBSERVED; the entry states are equal either way).
- A 6105 IPL3 needs `ra` as IPL2 leaves it (an address in IPL2's own layout): without it the
  functional boot takes a reserved-instruction exception at DMEM 0x84. Not keyed into
  boot.py (the brief's rule; decisions.md "R4"): 6105 cartridges boot through the PIF boot.
  Aubrey's call whether an observed IPL2 register may enter the functional boot.
- MAME 0.285 seeds IPL2 with 0x3F for every CIC (wrong per CIC-NUS's footnote; its
  intermediate GPRs differ for 6103/6105/6106) and writes 0x04 in byte 0x25 for 6101; ares
  sets that bit for every CIC; the board writes 0 (HYPOTHESIS: the detectors disagree).

| Other judges | Command | Count |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **229 passed**, CPython 3.14.4 and PyPy (24 new in tests/test_pif_boot.py) |
| Seeded faults, R4 | `MAME_ROMPATH=... NO_INTRO_DIR=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --pif` | **20 / 20 caught** (per-fault limits 10x the clean run: unit tests 91 s, the PIF gate on dillon-basic, Ocarina of Time and F-Zero X 239 s; a hang counts as caught) |
| Dillon's 26 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python --jobs 2` | **26 / 26** (unchanged) |
| krom CPU/CP0/CP1 | `python3 validation/run_krom.py --python .venv-pypy/bin/python --jobs 2` | **44 / 45**, 44 / 44 match their picture's verdict (unchanged) |
| krom RSP | `python3 validation/run_krom_rsp.py --python .venv-pypy/bin/python --jobs 2` | **48 / 55**, 7 classified (unchanged) |
| krom RDP + XBUS | `python3 validation/run_krom_rdp.py --python .venv-pypy/bin/python --jobs 2` | **3 / 3** (unchanged) |
| krom VI and Input | `python3 validation/run_krom_vi.py --python .venv-pypy/bin/python --jobs 2` | **9 PASS of 11**, InputCPU2Player and CoverageTest classified (unchanged) |
| SaveTest-N64 | `python3 validation/run_savetest.py --python .venv-pypy/bin/python --out DIR` | **5 / 5** pictures detect the right chip (EEPROM 4K/16K, SRAM 256K, FlashRAM Matsushita, none) |
| Save-state round trips | `python3 validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2` | **37 / 37 identical** (unchanged; the format's bytes unchanged) |
| nemu64-test base build | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` | "Failed 8 of 4637" (unchanged: FCR0, Status.RE); `pif_memory` **9 / 9**, `startup` **2 / 2** |
| The PI DMA dumps, rdp_probe, the cartridge runs | not re-run | the PI, the RDP and the cartridge path are untouched in `src/`; Dillon's basic.z64 ran in every R4 fault's gate |

## R4 addendum: the functional boot's `ra` (2026-12-12)

Aubrey's ruling (2026-12-12): the functional boot may set the `ra` IPL2 leaves, tagged
OBSERVED. boot.py now does (`RA_BOOT`, effect 6), so 6105 cartridges boot without the
player's PIF ROM. Cores unchanged; save-state format unchanged.

**How the value was observed** (never by reading the ROM): each cartridge PIF-booted on the
board (`N64.pif_boot`, the player's ROM from `MAME_ROMPATH`) to the IPL3's first
instruction, `ra` read there (a scratch observer; run_pif_boot.py records the same field).

| PIF ROM (MAME set) | Cartridges | CICs | `ra` at the handover |
| --- | --- | --- | --- |
| NTSC (`n64.zip` `pifntsc.bin`) | Dillon's basic, krom's CPUADD, nemu64-test (libdragon IPL3), Super Mario 64, Star Fox 64, Banjo-Kazooie, Excitebike 64, Kirby 64 (USA), Hoshi no Kirby 64 (Japan), Ocarina of Time, Majora's Mask, Banjo-Tooie, Donkey Kong 64, Jet Force Gemini (USA), F-Zero X: 15 | 6101, 6102, 6103, 6105, 6106 | 0xFFFFFFFFA4001550 on all 15 |
| PAL (`n64pal.zip` `pifpal.bin`) | Ocarina of Time, Majora's Mask, Banjo-Tooie, Excitebike 64 (Europe): 4 | 7105, 7103 | 0xFFFFFFFFA4001554 on all 4 |

The value follows the region (the PIF ROM), not the CIC; boot.py sets it for every CIC.
MAME 0.285's own handovers (tests/mame_traces, six NTSC cases) show 0xFFFFFFFFA4001550 too.
MPAL: no PIF ROM run; NTSC's value taken (HYPOTHESIS).

**The gate.** run_pif_boot.py no longer hands the functional boot the PIF boot's `ra`
(`NEEDS_IPL2_RA` removed); `gpr.ra` joined the handover's `MUST` fields.

| Judge | Command | Count |
| --- | --- | --- |
| PIF boot gate | `MAME_ROMPATH=... NO_INTRO_DIR=... python3 validation/run_pif_boot.py --python .venv-pypy/bin/python --jobs 2 --mame` | **8 / 8 PASS**, Ocarina of Time (6105) with no hand-in (41 classified differences, as before but the gone hand-in); MAME agrees on all 5 commercial cases |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **230 passed**, CPython 3.14.4 and PyPy (1 new: `ra` by region) |
| Seeded faults, R4 | `MAME_ROMPATH=... NO_INTRO_DIR=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --pif` | **21 / 21 caught** (new: "the functional boot's ra one word off (NTSC)", caught by the unit tests; the PIF gate alone also catches `ra` = 0, the old boot: `gpr.ra` at the handover on every case, and Ocarina's entry state) |
| Dillon's 26 | `python3 validation/run_dillon.py --python .venv-pypy/bin/python --jobs 2` | **26 / 26** (unchanged) |
| krom CPU/CP0/CP1 | `python3 validation/run_krom.py --python .venv-pypy/bin/python --jobs 2` | **44 / 45**, 44 / 44 match their picture's verdict (unchanged; CPUTIMINGNTSC classified) |
| Save-state round trips | `python3 validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2` | **37 / 37 identical** (unchanged) |
| nemu64-test base build | `PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_nemu64.py` | "Failed 8 of 4637" (unchanged) |
| krom RSP, RDP, VI; SaveTest; the PI dumps | not re-run | only the functional boot's `ra` changed; the IPL3 of every 6101-6106 case overwrites it before the game (the PIF gate's entry states), and Dillon's, krom's CPU and nemu64-test boot through the same path |

**Ocarina of Time (USA), the functional boot's case.** `PYPY_GC_NURSERY=1M nice taskset
-c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py "Legend of Zelda, The - Ocarina
of Time (USA)" --fields 1200 --every 60 --save sram --out DIR` (31 min, 1.27 G
instructions): the functional boot, the 6105 IPL3, then the game: the N64 logo (fields
60-240), the night sky and Hyrule Field with the moon (360-900), the title with the logo
over Hyrule Field at field 1200. Against ares (its frames 30-1500, every 30;
`detectors.match_picture`): from field 360 on, every picture is ares's frame 90 later
(fields 360-900: 92.9-96.9 % of 151,680 dots within 4 levels, mean 1.3-2.6; the title,
fields 960-1200: 47-62 % within 4, mean 4.1-5.6, the camera moving between compared
frames; the logo, fields 60-240, matches frames out of order, a still picture). The
board's title is sharp, as ares's (MAME's is blurred: validation.md). The run-mode 6105
challenge (U10) did not stop the game within 1200 fields.

**PAL (scratch only, not a gate).** The PAL row's functional boot (`tv_type=0`) of Ocarina
of Time (Europe) and Excitebike 64 (Europe) against their PAL PIF boots: `ra` equal, both
reach the game's entry, but the PAL PIF boot leaves `s7` = 6 where boot.py leaves 0 (and
RDRAM differs at the entry, following it). A PAL functional-boot gap for the PAL row's
sitting (the board builds the NTSC row; `s7`'s meaning per DOC first).

## The libdragon test ROMs (2026-12-12)

The ROMs owed for lack of a compiler, built from source by emu-tools-gpl `tools/n64-testroms`
0.1.0 (`0015321`; libdragon's host tools are GPL, so the build lives there and this
repository reads only its ROMs, by SHA-1) with the family's MIPS64 toolchain, every ROM with
libdragon's open IPL3. Runner: `validation/run_libdragon.py` (new). Board at `75fa7ba`
(vr4300-python `5baa663`, rsp-python `8c574c0`; no `src/` change), PyPy 7.3.23, `nice taskset
-c 0-19,21-31`, 2 jobs, shared machine. Detector: ares v148 through emu-tools `tools/ares`
0.2.0 (`538f66a`, which writes the ISViewer text), OBSERVED.

    EMU_TOOLS_GPL=... EMU_TOOLS=... N64_PIF_DIR=... python3 validation/run_libdragon.py \
        --python .venv-pypy/bin/python --out DIR --ares        # about 30 min, all cases

| Judge (evidence) | ROM SHA-1 | Board | ares (OBSERVED) |
| --- | --- | --- | --- |
| libdragon's test suite, emulator build (`testrom_emu`, libdragon `e356bf3`; TEST ROM: its authors' console expectations, not captured by us) | `9e9374db…` | **101 / 107 pass, 5 skipped** (745 fields, 400 s) | 101 / 107, 5 skipped: the same rows |
| the same suite, console build (`testrom`: the 5 run, and benchmarked tests fail beyond 5 % (10 % I/O) of the authors' console's time) | `080fac06…` | **94 / 107, 2 skipped** (1493 fields, 825 s) | 93 / 107, 2 skipped |
| n64_controller_test (`5cba2c2`, on libdragon `d310a6b`), 7 screens for a scripted pad, no pak | `7fc23e99…` | **7 / 7**: every screen as ares's (every dot more than 4 levels off is on an edge: ares's softer 640-wide scan-out) and its text as expected: port 1 present, 2-4 absent, the held buttons' bits, stick 0/0, `READ`/`WRITE ERROR: NO MEMPAK`, `NO TPAK CONNECTED` | the pictures matched |
| the same with a Controller Pak in port 1 (board only: ares's pad has no pak) | `7fc23e99…` | **7 / 7** by its own text: `Cont 0 (mpak)`, `READ OK` (zeros: our blank pak, HYPOTHESIS), `WRITE OK`, and the random packet read back as written | - |
| mimi (`7dcf057`, on libdragon `82cdc20`), 8 screens: menu, live range, oscilloscope, two help pages, about, range test prompt and result (stick centred) | `fbbcddd1…` | **8 / 8**: 6 pixel-identical to ares's; the oscilloscope's 134 differing dots all on edges; the range result's 2 off-edge dots are in the board's left 8 columns, which ares leaves black (known, section "Next") | the pictures matched |

Every row where the board and ares differ or fail, both builds of the suite (ISViewer text;
`--judge-only` prints this):

| Test | Build | Board | ares | Classified |
| --- | --- | --- | --- | --- |
| `test_cache_invalidate` | both | FAIL | FAIL | **the test at this pin**: it DMAs from `DFS_DEFAULT_LOCATION`, which libdragon `e356bf3` defines as 0 (`include/dragonfs.h`), so it reads the ROM's header (80 37 12 ...) where it expects DragonFS's magic (de ad be ef): any console reads the same (DOC: the source) |
| `test_ticks` | console | FAIL: `MTC0 Count` then the next `MFC0 Count` read **1 for 0, 0 for 0xFFFFFFFF** (`test_ticks.c:97`). **Since vr4300-python `0a07110` (decision 62, 2026-12-13): that part passes; FAIL at the next assertion (`test_ticks.c:111`), 6 and 5 through `get_ticks()`** | FAIL at the next assertion: **8 and 7** through `get_ticks()` | **finding, the CPU core's, settled there** (vr4300-python decision 62, docs/validation.md "Downstream finding", "Settled"): a write to Count swallows its first two increments (TEST ROM nemu64-test `CountHazards`: v, v, v, v + 1). The second part reads 30 half-PClocks after the write in this build (`get_ticks()` calls `disable_interrupts()` first since libdragon `2350c13`, after the test's last change), where `CountHazards` already sees increments: it would fail on the console too (HYPOTHESIS) |
| `test_timer_oneshot`, `_slow_callback`, `_continuous`, `_continuous_short`, `_mixed`, `_context`, `_disabled_start`; `test_dfs_read`, `test_dfs_rom_addr` | console | TIMING FAIL | TIMING FAIL | timing: the board's bus, PI and interrupt timing are HYPOTHESIS (M6); ares fails the same rows. Their deltas print on screen only |
| `test_dma_read_misalign` | console | PASS (in 5 % of the authors' time) | TIMING FAIL | the board's PI DMA timing (rasky's dumps, M1) in tolerance here; ares not |
| `test_ticks`, `test_eepromfs`, `test_debug_sdfs`, `test_rspq_flush`, `test_rspq_rapid_flush` | emulator | SKIP | SKIP | the suite's own skips (flagged for emulators; no EEPROM; no SD card) |

Verified versus assumed: verified (TEST ROM) are libdragon's 101 functional tests (exceptions,
constructors, timers' function, DragonFS, DMA, COP1, backtraces, the RSP queue and its
overlays, rdpq's commands, textures, triangles and attach, DSO loading, the float maths), the
controller's buttons, accessory probe and Controller Pak read/write as two programs see them.
Not shown: anything the suite times (the TIMING rows), Count's phase (the finding),
tex_sampling_rom (owed: libultra). n64-rust has not run these yet (it carries the runner).

## Repin: Count after a write (2026-12-13)

vr4300-python repinned from `5baa663` to `0a07110` (its decision 62: a write to Count swallows
the first two increments of its divide-by-two, so the next three instructions after an MTC0
read the value written; TEST ROM nemu64-test `CountHazards` and libdragon `test_ticks`'s
first part). No `src/` change here. Board at `d1539e3` plus the pin, rsp-python `8c574c0`,
PyPy 7.3.23, `nice taskset -c 0-19,21-31`, 2 jobs, shared machine (load 15-20).

| Judge | Command | Result |
| --- | --- | --- |
| libdragon `testrom` (console build) | `run_libdragon.py --python .venv-pypy/bin/python --out DIR --case testrom` **94 / 107, 2 skipped** (1493 fields, 1314 s; the same rows as before). `test_ticks` still FAIL, now at its second part: the first part (`test_ticks.c:97`) passes, `test_ticks.c:111` reads **0x00000006 and 0x00000005** through `get_ticks()` (ares 8 and 7), as decision 62 predicts and the console would too (HYPOTHESIS, vr4300-python validation.md "Settled") |
| krom CPUTest CPU, CP0, Exceptions, CP1 | `run_krom.py --python .venv-pypy/bin/python --jobs 2 --folder F` | **44 / 45**, **2 / 2**, **17 / 17**, **45 / 46**; every verdict text matching its picture (unchanged) |
| Dillon's n64-tests | `run_dillon.py --python .venv-pypy/bin/python --jobs 2` | **26 / 26** (unchanged) |
| nemu64-test `timing` build | `run_nemu64.py --build timing` | **26 / 26**, "Failed 0 of 1604" (unchanged: `HalfCycleExactCalibration` and the measurement loop read Count past the swallowed increments) |
| nemu64-test base build, cop0 | `run_nemu64.py --groups cop0` | **38 / 38** (unchanged) |
| Unit tests | `pytest -q`, CPython 3.14.4 and PyPy | **228 passed, 2 skipped** each |

## Cartridges into play (2026-12-13)

Controller scripts take Mario Kart 64 (USA) into a race and Star Fox 64 (USA) through
Corneria's briefing and launch, each run matched to ares v148 (emu-tools `tools/ares` 0.2.0
`538f66a`) on the same presses: every picture comparison below is OBSERVED (tier 5), a
detector's agreement, never hardware accuracy. The board runs were started on `d1539e3`
(vr4300-python `5baa663`); Mario Kart 64's race was re-run from its field-2000 state on
`c77a551` (vr4300-python `0a07110`) with the VI change below: the same instruction count at
every field logged, every picture identical outside the new black columns. PyPy 7.3.23,
`nice taskset -c 0-19,21-31`, at most 2 heavy jobs, shared machine (load 8-20).

    # the board (fields) and ares (frames) on the same presses; ares's scripts are the
    # board's plus the title's lag (validation/inputs/*-ares.jsonl)
    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Mario Kart 64 (USA)" --fields 2400 --every 10 --save eeprom4 \
        --input validation/inputs/mk64-race-board.jsonl --state-at 900,1500,2000,2400 --out RUN
    EMU_TOOLS=... N64_PIF_DIR=... python3 -I $EMU_TOOLS/tools/ares/run.py --machine n64-ntsc \
        --rom ".../Mario Kart 64 (USA).zip" --out ARES --frames 2700 --frames-at 300,301,...,2700 \
        --input validation/inputs/mk64-race-ares.jsonl
    python3 validation/cart_compare.py RUN ARES --offset 52 --first 300 --last 1000 --step 50 --window 20

`validation/cart_compare.py` (new) matches each board picture to ares's frames in a window
around the field plus a lag (`detectors.match_picture`) and prints the dots more than 4
levels apart and the largest difference of 40 x 24 block means (a measure noise and dither
leave alone).

**Mario Kart 64 (USA): in play.** The script presses Start at the title and A every 60
fields through the menus (1P game, Mario GP, 50cc, OK, Mario, OK, Mushroom Cup, OK), then
holds A. The board reaches Luigi Raceway, the countdown, Mario's spin-out from holding A
through the lights (as in ares) and the race (field 2400: lap 1, 4.93 s on the race clock,
8th). Every picture matched to ares's:

| Scene | Board fields | ares frame - board field | Dots more than 4 apart of 151,680 |
| --- | --- | --- | --- |
| The Nintendo logo | 300-650 | 52-53 | 43-189 |
| The title | 800-950 | 57-58 | 3,555 = 237 x 15: only the 8 columns at the left and 7 at the right ares leaves black (before the VI change) |
| The menus | 1100-1250, 1420-1440 | 112-121, 170-172 | 3,004-3,555 (the borders); pairs caught mid-animation not counted |
| The race's opening, the countdown, the race | 1600-2400 | 177-178 | 213-3,744 before; **1,762-1,863 after the VI change** (1,659 of them the right border; the rest 100-200 dots on edges and the HUD, mean signed difference +0.8 levels) |

The board also draws the HUD's sliding trails at the race's start ("LAP LAP 1/3") as ares does.

**Finding (VI, fixed): the first 8 screen pixels after H_START are black.** ares leaves 8
columns black at the left of every picture (and 7 at the right) on Mario Kart 64, Star Fox
64 and every vi_probe.py buffer, with the picture between unshifted (the board's column 8 is
ares's column 8). n64brew's VI_H_VIDEO (DOC) says the screen "remains blanked for several
pixels" after H_START while the VI fetches for its filters. vi.py's scan-out now blacks the
first `LEFT_BLANK` = 8 screen pixels (DOC; the count OBSERVED), the X position advancing
under them; `line_pixels`, the filters' own line that the probes compare, is unchanged.
The right 7 stay shown: DOC calls H_END the first black pixel (classified, decisions.md
"Cartridges into play"). This closes "the left 8 columns ares leaves black" (Next, M6's
seventh sitting) and mimi's last 2 off-edge dots.

**Finding (explained): the boot's extra fields are ares's frame count while the VI is
off.** ares's run loop returns every 200 x 0x800 VI clocks while the VI is off (its tool's
README, "What a frame is") and counts those as frames; the board's `vi.frames` counts fields
only once the VI runs. Mario Kart 64 turns the VI on at board time 75,632,117 (0.403 s,
19,636,847 VI clocks: 47.9 such frames), and ares's run delivered 2,648 pictures in 2,700
frames: 52 frames without one, all before the first picture (its driver-stats.json), which is
the lag at the logo (52). So the "boot's extra 52-95 fields" are a counting convention, not
a slower boot; the 4 frames left over (8 % of 52) are ares turning the VI on about 34 ms
later or its first picture a field late (not settled; HYPOTHESIS).

**Difference recorded, not settled: Mario Kart 64's dark transitions are shorter on the
board.** After the boot the lag grows at each fade between screens (52 at the title, 61 at
the game select, 112-121 in the menus, 172-178 in the race) because the board's black
spells between screens are 6-9 fields shorter than ares's (every field of the board from the
field-900 state, with VI_CTRL's on/off writes logged, by a scratch script equivalent to the
repro below, against every frame of ares's): title to game select 38
against 47, game select to player select 37 against 44, player to map select 44 against 52,
map select to the race 135 against 141. The VI stays on throughout on both. Which is the
console's is not known: the work in those spells (loading, decompression, PI DMA, the RSP)
has no timing judge yet (M6's DMA durations and RSP/RDP cycle counts, Open items). Repro:

    PYPY_GC_NURSERY=1M ... validation/run_cart.py "Mario Kart 64 (USA)" --from-state RUN/state-00900.n64state \
        --fields 1620 --every 1 --input validation/inputs/mk64-race-board.jsonl --out FINE
    # dark spells: pictures whose mean level inside columns 8-631 is below 3, FINE against ARES

**Star Fox 64 (USA): in play.** The script presses Start at the title, A on Main Game,
Start to skip the opening, A on Corneria, then A every 30 fields from field 5940 (the
briefing and the launch cannot be skipped: tried in ares with Start and A). The board runs
7,150 fields (3 h 11 min on a loaded machine, 8.32 G instructions, from power-on, at
`d1539e3` with vr4300-python `5baa663`): the title, the menu, the Lylat map, the briefing,
"Mission No. 1", the launch from the Great Fox, the team's chatter, and from field ~6690
**Corneria under the player's control**: the lasers fired, the hit counter at 2, the damage
flash, Granga's ships. Every picture matched to ares's (every frame in windows):

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \
        "Star Fox 64 (USA)" --fields 7150 --every 10 --save eeprom4 \
        --input validation/inputs/sf64-corneria-board.jsonl \
        --state-at 1400,2000,3000,4000,5000,6000,6500 --out RUN
    python3 validation/cart_compare.py RUN ARES --offset 63 --first 6700 --last 7150 --step 50 --window 20

| Scene | Board fields | ares frame - board field | Dots more than 4 apart of 151,680 | Largest 40 x 24 block difference (levels) |
| --- | --- | --- | --- | --- |
| The title, the menu | 1490-1730 | 59-64 | 83,000-117,000 | 2.7-3.8 |
| The briefing | 2350-2440 | 59-63 | 99,500-105,000 | 14-46 (the briefing's text typed a letter apart) |
| The launch | 3550-3610 | 63-64 | 11,468-11,511 | 0.7-0.9 |
| The team's chatter, "Mission No. 1" | 6390-6690 | 63-65 | 11,442-15,168 | 0.8-2.0 |
| Play | 6700-7150 | 63-64 | 11,659-18,619 | 0.9-8.4, and 19-129 where the game parted (a shot's explosion, the hit counter 2 against 3 at field 7100: the presses land 3-4 game frames apart from ares's, the lag having grown from 60 to 64) |

The 11,000-odd dots in every bright scene are the gamma dither (VI_CTRL 0x1300E: 16-bit,
gamma and its dither, dedither, AA): noise no two generators draw alike.

**Difference recorded, not settled: Star Fox 64's dark noisy backgrounds are 1.4-2 levels
darker on the board** (settled later the same day: "The gamma curve at the dark end"). The title, the menu and the briefing have a near-black noise
background (the RDP's noise): there the board's picture is 1.2-1.4 levels darker on average
and its background dots take only the values 0, 15 and 22 (what `isqrt(255 c)` gives for
c = 0, 1, 2), where ares's spread over every even level from 0 to 22 (rows 200-229 of the menu,
board field 1640 against ares frame 1702: mean 8.3 against 10.3). ares's gamma takes its
input with more precision than 8 bits at the dark end (its outputs below 15 cannot come from
an 8-bit square root), and its output is even (a 7-bit DAC: DOC Video DAC; the board keeps
8 bits, HYPOTHESIS). The board's gamma and gamma dither are HYPOTHESIS (decisions.md, M3);
the probe that would settle the curve's precision against ares is `vi_probe.py --ctrl
0x300E` with a dark ramp (not made this sitting; needs nust64), and only a console capture
would settle it against hardware.

**Banjo-Kazooie (USA) and Ocarina of Time (USA): not reached on the board this sitting.**
Explored in ares only (OBSERVED): Banjo-Kazooie's title from frame ~1620, the game select
from ~1980, a new game on A at ~2600, then Gruntilda's opening, which neither Start, A, B,
Z, L, R, C nor their pairs skip (frames 2700-6000 and on), before the first playable scene:
10,000-odd board fields, longer than the sitting allowed. Ocarina of Time's title from
~1290, the file select at ~1740 and the name entry at ~1830 (Start, then A); the name entry
needs Start (to END) and A, then the opening. Its VI window differs (Banjo-Kazooie's
pictures in ares are bordered 40 columns left and 30 right), so the LEFT_BLANK count is
checked on H_VIDEO 108-748 only.

| Other judges | Command | Count |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` | **231 passed**, CPython 3.14.4 and PyPy (1 new: the blank, its count, the unshifted line, the last pixel before H_END, and `line_pixels` whole) |
| Seeded faults 71-72 (no blank; the blank shifting the line) | `EMU_TOOLS_GPL=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 71` | **2 / 2 caught** (by the unit tests). Faults 1-70 not re-run: only vi.py's `_scan_line` changed, and the VI faults 35-40, 59-62 still apply as text and target `line_pixels` and the counter, which did not change |
| krom VI/Input, CoverageTest | `python3 validation/run_krom_vi.py --python .venv-pypy/bin/python --jobs 1` | **9 PASS, InputCPU2Player classified** (unchanged); the four FrameBuffer judges now compare the buffer picture from the column the blank covers on (4 at X_SCALE 0x200, 8 at 0x400) and check the blank black; CoverageTest against MAME's picture 469 of 75,840 (unchanged: its picture is black there too) |
| libdragon mimi, n64_controller_test against ares | `EMU_TOOLS_GPL=... EMU_TOOLS=... N64_PIF_DIR=... python3 validation/run_libdragon.py --python .venv-pypy/bin/python --out DIR --case mimi,n64_controller_test --ares --jobs 1` | mimi **8 / 8, 7 pixel-identical** to ares (was 6: the range result's 2 dots in the left columns gone; the oscilloscope's 134 on edges); n64_controller_test 7 / 7, every dot more than 4 off on an edge (unchanged) |

## The gamma curve at the dark end (2026-12-13, second sitting)

**Settled against ares (OBSERVED, tier 5; no console capture): the VI's gamma takes 14
bits.** Each channel's 8 bits sit over 6 bits of the gamma dither's noise (0 with the
dither off); the curve is the integer square root of those 14 bits, a 7-bit result, shown
doubled: `out = isqrt(c << 6 | n) << 1`. DOC gives the square root (n64brew, Video
Interface, GAMMA_ENABLE), the noise "in the least significant bits" (GAMMA_DITHER_ENABLE)
and a 7-bit DAC (n64brew, Video DAC); the width, the floor, the doubling and the noise's 6
bits drawn apart for each channel come from the probe below. This replaces M3's
`isqrt(255 c)` on 8 bits with 0 or 1 of noise (HYPOTHESIS), which gave black and the two
levels above it only 0, 15 and 22 (decisions.md, "The gamma curve at the dark end").

`validation/vi_probe.py --ramp` (new) shows a grey ramp (every level 0-255 on 312 dots or
more per row, full coverage, VI_CTRL in REPLICATE so no filter runs) on ares and on the
board's `line_pixels`, and writes each level's outputs (`DIR/ramp.json`). nust64 0.4.1
(MIT) was installed with `cargo install nust64 --version 0.4.1 --locked --root SCRATCH/nust64`
(crate SHA-256 `2c3a625f...c0ae6e`, as decision 10 records).

    NUST64=SCRATCH/nust64/bin/nust64 EMU_TOOLS=... N64_PIF_DIR=... \
        PYTHONPATH=.venv/lib/python3.14/site-packages \
        python3 validation/vi_probe.py --ramp --ctrl 0x330B --out DIR

| VI_CTRL | Before (M3's curve) | After |
| --- | --- | --- |
| 0x3303 (no gamma) | 147,888 / 147,888 dots equal | unchanged |
| 0x330B (gamma) | 74,256 / 147,888 equal; level 1 gives 15 where ares gives 16, 3 gives 27 against 26, 64 gives 127 against 128 | **147,888 / 147,888 equal; 256 / 256 levels** |
| 0x330F (gamma and its dither) | 61,294 / 147,888 equal | 108,189 equal; **every level's set of outputs identical** to ares's (black: every even level 0-14; level 1: 16-22), proportions within 0.053 (total variation, per level); dots cannot agree one for one (no two generators draw alike) |
| 0x3307 (dither, no gamma) | 18,955 / 147,888 | unchanged (the board keeps the dither off without gamma: decisions.md, M3 and M6) |

On ares a grey's red and green agree on 14.5 % of the black row's dots, as independent draws
over 0-63 would, so the board draws each channel's noise apart (three steps of its LCG,
the top 6 bits; the generator is HYPOTHESIS).

**Star Fox 64's menu, the difference recorded on 2026-12-13, closed.** The board run again
from the field-1400 state of that sitting (`run_cart.py --from-state ... --fields 1760
--every 10`, 690 s) and matched to the same ares run with `cart_compare.py --offset 62
--window 6`:

| Board fields 1460-1730 | Mean level difference | Largest 40 x 24 block difference | Dots more than 4 apart |
| --- | --- | --- | --- |
| Before (`277def9`) | 5.0-8.5 | 2.7-3.8 (81 at 1460, a transition) | 83,000-140,000 |
| After | 3.0-4.3 | **0.5-1.0** (3.2 and 1.7 at 1700-1730, where the matched frames are 3 apart) | 61,500-110,000 (the dither: dot for dot it cannot agree) |

Rows 200-229 of the menu (board field 1640, ares frame 1702): mean **10.40 against ares's
10.38** (was 8.34), and the board's levels there now every even one from 0, as ares's.

| Other judges | Command | Count |
| --- | --- | --- |
| Unit tests | `.venv/bin/python -m pytest -q`; `.venv-pypy/bin/python -m pytest -q` (with `DILLON_N64_TESTS` pointing at vr4300-python's checkout when run from a worktree) | **233 passed**, CPython 3.14.4 and PyPy (2 new, 1 changed: the 14-bit curve, the dark end, the dither's 6 bits per channel; each fails on `277def9`) |
| Seeded faults 71-76 | `EMU_TOOLS_GPL=... KROM_N64=... python3 scripts/seeded_faults.py --python .venv-pypy/bin/python --first 71` | **6 / 6 caught** (73-76 new: 5 bits under the channel, the root not doubled, green taking red's noise, red's noise 0 or 1; all by the unit tests) |
| krom VI/Input, CoverageTest | `python3 validation/run_krom_vi.py --python .venv-pypy/bin/python --jobs 1` | **9 PASS, InputCPU2Player classified**, CoverageTest 469 of 75,840 against MAME's picture: unchanged |
| libdragon mimi, n64_controller_test against ares | as above | mimi **8 / 8, 7 pixel-identical** to ares; n64_controller_test 7 / 7: every count identical to `277def9`'s |

## Banjo-Kazooie and Ocarina of Time toward first play (2026-12-13, second sitting; open)

Both run from power-on on PyPy with `run_cart.py --state-at` (states every 500 or 1,000
fields) and controller scripts that ares plays to first play (OBSERVED in ares v148:
Banjo-Kazooie's HUD and play from about frame 15,800; Ocarina of Time's play in Link's
house from about frame 15,400, after the name "AAA"). The board script is ares's with the
frame numbers moved by the measured lag. The board runs at 0.15-0.5 fields a second on
these games, so first play is 10-20 hours a game; neither got there this sitting.

**Banjo-Kazooie: field 6,900, in the opening, matching ares.** The file select, the
start of a new game, and Gruntilda's opening scene with its text boxes, beside ares's
frames (`cart_compare.py`, nearest frame in a window of 80, 32 / 13 dot alignment):

| board field | ares frame | dots off by more than the threshold | mean | 40 x 24 block max | what differs |
| --- | --- | --- | --- | --- | --- |
| 1700 | 1767 | 91,765 / 124,605 | 18.0 | 79.9 | the intro is a fade; no frame in the window matches its phase |
| 2000 | 2067 | 6,172 | 1.8 | 13.4 | the file select's animated parts |
| 2400 | 2468 | 6,014 | 1.7 | 12.3 | as above |
| 3000 | 3068 | 1,497 | 1.1 | 0.6 | none to see |
| 4000 | 4078 | 10,304 | 1.6 | 12.4 | Gruntilda's sparkles (animation phase) |
| 5000 | 5079 | 11,959 | 2.1 | 82.3 | the same text and pose; the sparkles and the mouth |
| 6000 | 6082 | 21,890 | 3.1 | 67.3 | the same text; the sparkles, a pose a few frames apart |

The lag grows from +7 frames at the file select to +22 by field 6,000 (the board's
script presses A on ares's frames less 55, so each text box closes on a different frame
from ares's; the scene itself is the same). No difference found that is not timing.
Resume: `validation/run_cart.py "Banjo-Kazooie (USA)" --from-state
$SCRATCH/board-bk/state-06000.n64state --fields 22000 --save eeprom4 --input
bk-board.jsonl` (the scratch states are not kept in the repository).

**Ocarina of Time: the board scribbles on RDRAM from the RSP boot code, and the game
crashes. Open, with a repro.** OBSERVED on the board, twice, at different points:

- From power-on, the title screen froze at field 1,245: a Reserved Instruction
  exception at 8038FB44 (an overlay's code), then the game's fault handler (no more
  DP interrupts, no input taken). The word there was written at field 1,244 by an SP DMA,
  DMEM 0xD00 to RDRAM 0x38FB40, 8 bytes.
- From field 1,500 (another run, the title passed this time), name entry: a TLB load
  miss at 800A35C8 (badvaddr 4) at field 1,658, then the fault handler; a black screen with
  one bar. The DMA before it: DMEM 0x000 to RDRAM 0x2AE000, 8 bytes, at field 1,658.

Both DMAs are started by the boot microcode the OS loads before every graphics task
(RSP PC 0x0C4). It reads c12 (DPC_CLOCK) and, when the value's low 7 bits are 0, starts a
DMA from DMEM at the value's low 13 bits to RDRAM at the value shifted right by 2: an 8-byte
write to a pseudo-random RDRAM address about once in 128 tasks. Between fields 1,500 and
1,660 it fired six times (25BE00, 3D6940, 2D61C0, 102980, 190320, 2AE000); two landed on
live code or data. On real hardware OoT does not crash this way, so the board gives c12
something hardware never gives at that point, or runs the path differently. HYPOTHESES,
none settled: DPC_CLOCK counts only while the RDP works (n64brew marks the register's
bits "?"), so it would read a value that changes with the RDP's own work; the clock would be
cleared or frozen in step with the boot code; the c12 mapping differs. Star Fox 64 from its
field-6,000 state ran 60 fields without the path firing (its boot code is not this one, or the
clock never matched).

ares (ISC, read: `ares/n64/rdp/io.cpp` and `rdp.cpp`) counts `command.clock` in its RDP
thread's steps and reads it back less the thread's lag; the number of times its boot code takes
the path is not measured. **Next:** count how often c12's low 7 bits are 0 at RSP PC 0x0E8 in
ares (a black-box trace if its tracer offers one), and a TEST ROM that starts RDP work, reads
DPC_CLOCK twice from the RSP and once from the CPU, to settle whether the counter runs while
the RDP is idle. Repro (scratch tools, debugging only, not kept): from a state just before
field 1,244 or 1,658, wrap `sp._dma` and log a DMEM-to-RDRAM DMA started at RSP PC 0x0C4.

No board behaviour changed for this; n64-rust has nothing new to carry from it.

**Cause found (third sitting, next section): not DPC_CLOCK.** The DMA is the boot
microcode's failure path; it runs only when the game's check of the IPL3's RSP registers
fails, and in ares it never runs.

## Ocarina of Time's boot check: the RSP's pipeline and the PI's DMA time (2026-12-13, third sitting)

The boot microcode checks r4, r5, r6 and r11 as the 6105 IPL3's RSP program leaves them and
sets SIG7 if they pass; the c12 DMA runs only with SIG7 clear (decisions.md, "The 6105 boot
check and the PI's DMA time"). ares v148, traced (a patched copy in scratch, registers and
COP0 traffic only): SIG7 set at all 2,982 reads of c12, the RDP idle and busy; c12
free-running (DPC_CLOCK unchanged here: rdp/interface.py). Three things were wrong on the
board, each found by tracing the RSP's COP0 traffic beside ares's:

1. The functional boot leaves IMEM zero, so the IPL3's RSP program ran NOPs: every register
   0. 6105/7105 cartridges now boot with the PIF boot (`run_cart.py --pif-boot`; boot.py).
2. With the PIF boot r5 ran out (0xFFFFFFFF, 2,097,154 polls): the RSP ran one instruction a
   cycle (4 a poll, ares 7). rsp-python rung 6's first part (the DOC's pipeline: latencies,
   the taken branch's bubble, dual issue) gives 7, and the board steps by it (sp.py).
3. The PI's 1 MiB DMA took 1.1 % too long for the window even at 7 a poll: the address phase
   was charged per 128-byte block. Now per PI page with ALE's 14 cycles, plus a write-back
   per buffer (FITTED 28) (pi.py); the dumps still 24,512 / 24,512 within tolerance.

With the three, the board's r5 is 0x4DC6A (ares 0x4DC87), r6 0x25290004, and the boot code
sets SIG7 from field 22. Save states go to version 2 (the RSP's pipeline fields; version 1
converted on load: savestate.md). The hardware tests that would settle the FITTED parts
are in decisions.md (a console's 1 MiB PI DMA time; an RSP MFC0 poll loop timed by c12).

The PIF boot gate (run_pif_boot.py) now sees the 6105 IPL3's RSP program finish: its last
SP DMA writes 24 rows of 8 bytes from IMEM 0x120 to RDRAM 0x2FB1F0 (the same SP register
writes at the same RSP PCs as ares, OBSERVED), which the functional boot cannot make; the
case's `rdram@entry` is classified for Ocarina of Time alone (`CASE_CLASSIFIED`).

| Check | Command | Result |
| --- | --- | --- |
| unit tests | `pytest` on CPython and PyPy | **236 / 236** each (2 new: the 1 MiB DMA's time in the window, the page and buffer costs; the one-instruction-a-cycle test now the pipeline's) |
| seeded faults | `scripts/seeded_faults.py --python .venv-pypy/bin/python` (EMU_TOOLS_GPL set) | **80 / 80** (4 new: 77-80; two older sp.py faults moved to the new sync's lines) |
| save-state faults | `--savestate` | **21 / 21** (2 new: the census's `_load_at`, the v1 converter) |
| PIF boot faults | `--pif` (MAME_ROMPATH, NO_INTRO_DIR set) | **21 / 21** (the clean tree passes the gate with the new classification) |
| PI DMA dumps | `validation/pi_dma_dumps.py --timing` | data 24,512 / 24,512; timing within tolerance **24,512 / 24,512** (was 24,509) |
| PIF boot gate | `run_pif_boot.py --jobs 1` | **8 / 8 PASS** (OoT with the classification above) |
| krom VI/Input | `run_krom_vi.py --jobs 1` | **9 PASS, InputCPU2Player classified**, CoverageTest 469 of 75,840 (unchanged) |
| krom RSP | `run_krom_rsp.py --jobs 1` | **48 / 55, 7 classified** (unchanged) |
| Dillon's n64-tests | `run_dillon.py --jobs 1` | **26 / 26** (unchanged) |
| nemu64-test `timing` build | `run_nemu64.py --build timing` | **26 / 26**, "Failed 0 of 1604" (rsp_timing 4 / 4: unchanged) |
| libdragon | `run_libdragon.py --case testrom_emu,mimi,n64_controller_test --jobs 1`, judged `--ares --judge-only` on the second sitting's ares pictures | testrom_emu **101 / 107, 5 skipped**; mimi **8 / 8, 7 pixel-identical**; n64_controller_test **7 / 7** (all unchanged) |
| rsp-python | its gate at 3feb211 | pytest 673 (CPython, PyPy); seeded faults **51 / 51**; rsp-ruination 0 unexplained |

**Ocarina of Time from power-on (PIF boot), field 4,020, no crash.** `run_cart.py
--pif-boot --save sram`, the board script (ares's frames less 95), PyPy, 2.3 s a field: the
title (field 1,245, where the first crash was), name entry (1,658, the second), the name
"AAA", and the opening scene (the Deku Tree's speech, Link asleep) beside ares's frames
(`cart_compare.py --offset 95 --window 80`): from field 2,200 on, 528-4,565 of 151,443 dots
more than 4 levels apart, mean 0.6-1.8; 3,100-4,000 mean 0.7-0.8, the same picture. The
title's attract scenes (fields 1,100-1,300) differ more (mean 12-18: a moving camera, frame
phase). Stopped there for time (first play is near field 15,300: about 7 hours more).
Resume (scratch states, not kept): `validation/run_cart.py "Legend of Zelda, The - Ocarina
of Time (USA)" --from-state $SCRATCH/board-oot-pif/state-04000.n64state --save sram
--fields 16000 --input oot-board.jsonl`.

**n64-rust carries:** sp.py's sync by `next_issue` (once its RSP has the pipeline), pi.py's
`_dma_block_cycles`, savestate version 2 with `convert_v1`, `--pif-boot` for 6105/7105.

## Banjo-Kazooie's lag drift against ares: ares's cached load and store (2026-12-16; closed, no change)

n64-rust-fast `a23aa96` saw Banjo-Kazooie's lag (ares's frame minus the board's field at the
best picture match) grow from +66 at the file select to +95-97 in Banjo's house, over the
script's shift of 55. The question: is a timing rule of this board wrong (a change here), or
is it ares's? **It is ares's: ares charges 2 PClocks for a D-cache hit, the TEST ROM says 1;
with ares's rule put into a scratch copy of the board, the drift is gone.** No board
behaviour changes.

**How it was measured** (scratch tools, not kept). n64-rust-fast `a23aa96` (cycle-identical
to this tier by its ladder) and ares v148 (`0aafd85`, ISC, built in scratch from the
ares-n64-detector recipe with print-only trace hooks; OBSERVED) each wrote an event trace for
17,000 fields of the same run (`bk-board.jsonl` / `bk-ares.jsonl`, `--save eeprom4`): per
field the time, the instructions and the CPU's time outside the game's idle loop
(0x80240C58/C5C); every RSP task's start and BREAK; every PI DMA; every VI origin write. The
lag is read from the PI DMAs that load scenes (lengths other than the audio stream's 0x1FF
and 0x00F, 719 of 724 paired with ares's by length sequence): ares's time minus the board's,
in fields.

**The drift's shape (MEASURED, board against ares).** Not a steady slide: the gap jumps
during each scene's load burst (7,696-7,752: +11 to +23 within 56 fields; 3,507-3,540: +8 to
+16) and partly resets when the script's presses start the next scene (+8 to +11 at 8,070
and 10,104). Net: +35 through the pre-title logos (from +13, ares's PIF boot), +3 to +6 at
the file select, +21 through Gruntilda's opening, +29-30 at 11,700-12,950, +37 from 13,900,
+46 at 15,700.

**What costs the extra time.** By kind, ares against the board in the same windows:

| part | board | ares | |
| --- | --- | --- | --- |
| CPU, time per instruction outside the idle loop (fields 0-16,500, windows of 500) | 2.6-4.0 PClocks | 2.9-4.6 | ares **+2 to +16 %** in every window, +11-15 % in most |
| CPU, idle-loop share of the field | | | ares busy 5-8 points more of each field |
| RSP graphics tasks (fields 5,000-6,000) | mean 2.57 M half-PClocks | 2.61 M | +1.4 % |
| RSP audio tasks (fields 5,000-6,000) | 0.273 M | 0.298 M | +9 % (4.4 % against 4.8 % of the time) |
| PI DMA time | 0.7 % | 0.7 % | the same |

The CPU is the difference. ares's CPU (read, ISC: `ares/n64/cpu/dcache.cpp`, `cpu.hpp`,
`memory.cpp`) charges every instruction 1 PClock, a D-cache hit 1 PClock more, an I-cache
fill 48 and a D-cache fill or write-back 40, and models no interlocks but the multiplier's
and divider's. The board's profile (fields 5,000-5,010 in n64-python from the fast tier's state, a
scratch wrap of the core's methods: 1.95 M instructions outside the idle loop, 433 k cached loads, 227 k
cached stores) puts its D-cache hits at no extra cost; ares's extra PClock on those 660 k
accesses is 8.8 % of the board's busy time, most of the difference.

**Which is right (TEST ROM, second source).** nemu64-test's Timing build
(`reference/build/nemu64-test-9a8b9f7-timing.z64`; its expected values are its author's
console's) run in ares (the detector's `--expansion-pak --isviewer-out`, 2,400
frames): "Timing: Cached loads and store (with warm cache)" fails all 19 rows, **"Actual: 2,
expected 1. Measured cycles"** for LB, LBU, LH, LHU, LW, LWU, LD, LWL, LWR, LDL, LDR, SB and
the other stores; ares fails 924 of 1,604 values in all (the register-dependency rows: no
interlocks; COP1 rows; MTC0 1 for 2), passes Load Miss with the VI off (41). This board passes
all 18 timing rows, cached loads and stores among them, since 2026-12-08 (M6, fourth
sitting). ares and the TEST ROM disagree; the board follows the TEST ROM.

**The counterfactual (MEASURED, scratch only).** vr4300-rust-fast `b034cef` copied to scratch
with 2 half-PClocks added to every cached load and store (ares's rule, hits and misses
alike), the board rebuilt on it, the same 17,000 fields: CPU time outside the idle loop 30.14 G
half-PClocks (board 27.87 G, ares 30.97 G), and the gap to ares **flat at -3 to -6 fields from
the file select (1,460) to Banjo's house (16,000)**, where the unchanged board drifts from +6
to +46. Before the first press (the logos) it still grows, +13 to +19 (unchanged board: +35):
ares's other CPU differences (I-cache fill 48 against the board's 56, no interlocks, its
COP1 times) or the RSP's audio tasks; not chased (no board decision rests on it).

So the lag in `a23aa96`'s table measures ares's CPU being 10-15 % slow on cached data, not
a board fault. When matching the board's pictures to ares over long scripted runs, expect
the board ahead of ares by up to about 50 fields after ten minutes of CPU-bound scenes
(loads, decompression); a fixed shift will not hold. **n64-rust carries:** nothing.

## First play through cross-tier states; the alpha compare's random threshold; dedither in every AA mode; Mario Kart 64's dark spells explained (2026-12-18)

**Ocarina of Time and Banjo-Kazooie in first play on this board (MEASURED, cross-tier).**
n64-rust-fast had run both from power-on to field 17,000 on 2026-12-14 (`play`, the same
scripts: `oot-board.jsonl` with `--pif-boot --save sram`, `bk-board.jsonl` with `--save
eeprom4`; its pictures matched to ares's to first play: Link in his house from about field
15,800, Banjo outside his house from about 15,900). Decision 7's way to a late scene in
Python is a Rust tier's state, so the board continued from those states:

| Check | Result |
| --- | --- |
| Ocarina of Time, the board's own state at field 4,000 (from power-on, 2026-12-13) against n64-rust-fast's | **byte-identical** (the whole N64STATE file) |
| Ocarina of Time, the board from n64-rust-fast's state at 15,000 to 16,000 (`run_cart.py --from-state ... --fields 16000 --every 100 --state-at 16000`, PyPy, 2,047 s) | the state at 16,000 **byte-identical** to n64-rust-fast's; the 11 pictures (every 100 fields) identical; the instruction count at 15,900 the same (16,064,785,152); Link in his house under the script's control (field 16,000) |
| Banjo-Kazooie, the same from 15,000 to 16,000 (3,270 s) | the state at 16,000 **byte-identical** to n64-rust-fast's; the 11 pictures identical; the instruction count at 15,900 the same (15,718,954,752); Banjo outside his house in Spiral Mountain |

So the board plays both games' first scenes, cycle for cycle as the Rust tier that reached
them from power-on (the Rust tier's ladder covers the test ROMs; these two files cover a
game slice). The board's own states from power-on (2026-12-13) were taken before the 6105
changes for Banjo-Kazooie, so its earlier field-6,000 state is not comparable.

**The alpha compare's random threshold (fixed; OBSERVED for the distribution, HYPOTHESIS
for the bits).** Open since M4b: dither_alpha_en was ignored. `rdp_probe.py --family
alphacmp` (new) shows ares passing a flat alpha A on about A + 1 of 256 dots with it, in
every mode: a uniform 8-bit threshold. `pixel.noise_threshold` draws it from the noise
registers (decisions.md, "The alpha compare's random threshold"; rdp.md, same section).

**Dedither runs in AA modes 1 and 2 (changed; OBSERVED).** `vi_probe.py --ctrl 0x10103` and
`0x10203` (dedither with AA_NEEDED and RESAMPLE): ares dedithers as in the other modes; the
board left the filter off there (DOC: those modes give "vertical streaks", which neither
draws). Now 147,886 and 147,884 of 147,888 dots equal to ares's (were 44,441 and 28); the controls (0x10003, 0x10303, 0x0103, 0x0203) unchanged (decisions.md,
"Dedither in AA modes 1 and 2").

**Mario Kart 64's shorter dark spells: ares's cached load and store (closed, no change).**
The spells between screens, measured on every field (pictures whose mean inside columns
8-631 is below 3), the board from power-on (n64-rust-fast `a23aa96`, cycle-identical to this
tier by its ladder, `--every 1`), the same board with ares's 2-PClock cached load and store
(the 2026-12-16 counterfactual build in scratch), and ares v148:

| Spell | board | board with ares's cache rule | ares |
| --- | --- | --- | --- |
| title to game select | 38 | 44 | 47 |
| game select to player select | 39 | 44 | 44 |
| player to map select | 44 | 50 | 52 |
| map select to the race | 135 | 142 | 141 |

ares's rule accounts for 6-7 of the 6-9 fields; the rest (0-3) is within the other CPU
differences named in the Banjo-Kazooie section. The board follows nemu64-test's timing rows
(TEST ROM: a cached hit costs 1), so nothing changes; the "difference recorded, not settled"
of "Cartridges into play" is settled as a detector's.

**The depth corners (no change).** `rdp_probe.py --family zcorner` (new: interpenetrating
and decal only) with a per-pixel log: 258 of 1,423 interpenetrating in-front near
overflowing pixels and 46 of 4,388 decal near overflowing pixels part from ares; no rule of
the fitted family matches them all (rdp.md, "The alpha compare's random threshold and the
depth corners"). Still classified.

| Check | Command | Result |
| --- | --- | --- |
| unit tests | `pytest` on CPython | **238 / 238** (2 new: the random threshold, dedither in modes 1 and 2) |
| seeded faults 81-83 | `scripts/seeded_faults.py --python .venv-pypy/bin/python --first 81` (EMU_TOOLS_GPL set) | **3 / 3** caught (dither_alpha_en ignored; the threshold from one register; dedither off in modes 1 and 2); 1-80 not re-run (their lines unchanged) |
| rdp_probe `zcvg` 1-2, `mixed` 3-4 | as in the sixth sitting | **481** and **498** (unchanged) |
| rdp_probe `alphacmp` 1-2 | `rdp_probe.py --family alphacmp --seed S` | without dither_alpha_en 265 / 266 and 266 / 266 cells as ares; with it the cells' spread about A + 1 rms 7.03 / 6.67 (ares 7.08 / 6.95) |
| vi_probe | `vi_probe.py --ctrl C` | 0x10003 147,886, 0x10103 147,886, 0x10203 147,884, 0x10303 147,884 of 147,888 dots |
| krom VI/Input, RDP; Dillon | `run_krom_vi.py`, `run_krom_rdp.py`, `run_dillon.py` (`--python .venv-pypy/bin/python --jobs 1`) | **9 PASS, InputCPU2Player classified**, CoverageTest 469 of 75,840 against MAME's picture; RDP **3 / 3**; Dillon **26 / 26** (all unchanged) |
| nemu64-test base build | `run_nemu64.py` | **1032 / 1040**, "Failed 8 of 4637" (unchanged: FCR0 and endian_re); `rdp` 6 / 6 |

**F-Zero X (USA) into a race (from power-on, on the board).** A script found in ares
(`validation/inputs/fzx-race-ares.jsonl`: Start through the title, then A every 60 frames:
GP Race, Novice, the Jack Cup, the Blue Falcon, OK; the board's script is ares's less 48
frames, the frames ares counts before its first picture) takes ares to Mute City's start
from about frame 1,500, the countdown and the race. The board ran it from power-on
(`run_cart.py "F-Zero X (USA)" --fields 2000 --every 10 --save sram --input
validation/inputs/fzx-race-board.jsonl --state-at 1000,1400,2000`, PyPy, 5,501 s on a
loaded machine, 2,033,296,640 instructions), and n64-rust-fast `a23aa96` (`play`, the same
arguments, 114 s): the same instruction count at every field logged; the state at 1,000
byte-identical; at 1,400 and 2,000 only the RDP chunk's count of pixels written differs (the
dissolve below, the rule the Rust tier has not carried yet); 198 of 200 pictures identical,
the race at field 2,000 among them (Blue Falcon at 514 km/h, lap 1). Every 100th picture of the
run matched to ares's (`cart_compare.py --offset 48 --window 25`): the title, mode, class,
course and machine screens and the machine's page identical (0-4,843 dots more than 4
apart, mean 0.0-0.2); the race's opening, countdown and first seconds the same scenes, 5,000
to 57,000 dots apart (the opponents' places and the camera a few frames apart; the lag
grows from 0-8 at the menus to 22-25 at the race, as on the other games), mean 5-8 outside
the race's intro (26-38 there: a fly-by camera at another phase).

**F-Zero X's dissolve uses dither_alpha_en (a game judge of the new rule, OBSERVED).** From
field 1,155 the game draws 66,304 pixels a field through the alpha compare's random
threshold (a scratch count on the board): the machine page's exit. The board now dissolves
the page into black dot by dot (field 1,170: mean level 24.3), as ares does at its frames
1,160-1,166 (the same noisy dissolve); n64-rust-fast `a23aa96`, without the rule, shows the
page whole until it cuts to black (mean 42.3). This is the one place the board's run and the
Rust tier's part: their pictures differ at fields 1,160 and 1,170 only (190 of 192
identical), their states at 1,400 only in the RDP's count of pixels written (bisected:
n64-python from the Rust tier's states at 1,000, 1,100, 1,200, ..., 1,350 matches the next
state everywhere but 1,100 to 1,200), and the state at 1,000 is byte-identical.

**F-Zero X's machine-page transition (settled 2026-12-24: the game's own choice of effect,
"F-Zero X's page transitions" at the top; the reading below was wrong).** From the machine
select (board fields 996-1036) the board draws the next page in blocks over the old one for
about 40 fields; ares shows a black field and then the page whole, fading in over about 15
frames. The game redraws its whole list every field on the board (a fill, 145 texture
rectangles, 200-odd triangles: a scratch trace), so the blocks are the game's own drawing
while its next page's data arrive. With ares's cache rule in the board (the counterfactual
build) the board shows black first and then builds the page in blocks: the transition is
timing-sensitive, and the board's CPU being 10-15 % quicker than ares's on cached data moves
it. Which the console shows is not known (HYPOTHESIS: the game's loading racing its
drawing); no rule of the board changes.

**n64-rust carries:** `pixel.noise_threshold` and the alpha compare's threshold in
`_write_pixel`; vi.py's `dedither = ctrl & DEDITHER`; the two tests; nothing for Mario Kart
64 or the depth corners.

## The stick in controller scripts; Super Mario 64 and Star Fox 64 on the move (2026-12-19)

Cores unchanged (vr4300-python `0a07110`, rsp-python `3feb211`); no `src/` change. PyPy
7.3.23, `nice taskset -c 0-19,21-31`, at most 2 heavy jobs, a loaded machine. Detector: ares
v148 through emu-tools `tools/ares` 0.3.0 (`9eaa0ae`), OBSERVED.

**The stick (goal 1).** A script record takes `"stick": [x, y]`: the two bytes of the
controller's 0x01 reply as signed numbers (DOC: n64brew Joybus Protocol, "Standard
Controller"), held until the next record; a record without it centres the stick
(`run_cart.py`'s `pad_state` and `apply`, shared by `run_libdragon.py`; controllers-saves.md,
"The stick in scripts"). ares's Gamepad does not take bytes: it maps a host axis through its
own dead zone, ramp and octagonal gate, so emu-tools `tools/ares` 0.3.0 (new: the driver's
axis values per record, `input_names` in its stats) gives ares, per byte, an axis value
measured to produce it, and refuses pairs ares cannot report. Measured through libdragon's
n64_controller_test, whose first page prints the bytes (OBSERVED, ares's pad, not a
controller's):

| Probe | Result |
| --- | --- |
| axis values 2,048-29,184 in steps of 32, each sign, each axis (1,912 settings) | every byte 0-85 reached on each axis, in disjoint ranges about 304 wide (dead zone to about 2,560; 85 from about 28,000 on); -x mirrors x; the Y axis reads negated |
| 571 byte pairs through run.py (every byte on each axis, a 13 x 13 grid, 60 random) | **494 / 494 inside the gate `max(69|x| + 16|y|, 16|x| + 69|y|) <= 5865` as asked; 77 / 77 outside pulled inward** (the gate fitted to them) |
| `run_libdragon.py --case n64_controller_test_stick,n64_controller_test --ares` | the new case's **10 / 10 screens identical to ares's dot for dot** (151,680 / 151,680; each axis's ends, the gate's corners, (1, -1), mixed), the board's screen printing the script's bytes for all ten; the button case still **7 / 7** identical |
| unit test `test_script_stick_reaches_the_reply` | the 0x01 reply carries the bytes; a record without the stick centres it; 128 refused |
| seeded faults (by hand, scratch copies): x and y swapped in `pad_state`; `apply` ignoring the stick; run.py's Y not negated; run.py's table half a step low | **4 / 4 caught**: the first two by the unit test, the last two by n64_controller_test's printed bytes (1 / 5 and 2 / 7 as asked) |

**Star Fox 64 (USA): steering through Corneria (goal 3; through a cross-tier state).** The
2026-12-13 run reached Corneria under control from power-on on the board; this sitting adds
the stick. Decision 7's way: n64-rust-fast `4a3a863` (`play`, unchanged, run as a tool)
from power-on to field 6,700 on the 2026-12-13 script (318 s), then the board from its
state at 6,600 with `validation/inputs/sf64-steer-board.jsonl` (new: that script to 6,700,
then ares's steering script `sf64-steer-ares.jsonl` less 63 fields, the lag measured at
6,600-6,700). Ares's run of the same script: banking left and right, a climb, a dive, a
diagonal, a hard left, A every 30 frames.

| Check | Result |
| --- | --- |
| the board's state at 6,700 (continued from the Rust tier's 6,600, the same presses) against n64-rust-fast's own 6,700 | **byte-identical** |
| the board's pictures 6,700-7,440 (every 10; PyPy, about 3 s a field) against ares's every frame (`cart_compare.py --offset 63 --window 8`) | to 6,940: 8,700-10,800 dots more than 4 apart (the gamma dither), mean 0.6-1.0, lag 63-64, but 6,780-6,820 (16,000-19,500, a shot's explosion); from 6,960, once the stick has moved the camera: the same flight (the Arwing's bank and pose, the enemies, Peppy's "Slippy, get back here!" at the same moment) with 33,000-88,000 dots apart, mean 4-9: the sea's fine texture at another phase and shots placed apart, the lag 60-65 |

The run stopped at 7,440, after the script's last stick change (7,437). The parting is the
pattern of the earlier races (a few fields of lag drift moving the camera); no rule is
suspected from it.

**Super Mario 64 (USA): into the castle grounds and moving (goal 2).** ares's script
`validation/inputs/sm64-move-ares.jsonl` (new): the 2026-12-10 castle script, then A three
times through Lakitu's message after Mario lands (ares frames 3,950-4,114; the second press
makes him jump), the stick up for 150 frames (Mario runs toward the castle), (60, 40) for
100 (a right turn), a jump with the stick up, (-50, 50) (left and down the hill to the moat),
released at 4,600. The board's script `sm64-move-board.jsonl`: the castle script, then those
records less 80 fields, the lag measured at the message (board 3,600-3,900 against ares's
every frame: 80-81). The board from power-on (PyPy, about 2.4-4.7 s a field on a loaded
machine), and, to place the presses and save time, n64-rust-fast `4a3a863` from power-on to
3,900 (194 s); the board's movement stretch continued from that tier's state at 3,800,
which the board's own run from power-on then matched byte for byte.

| Check | Result |
| --- | --- |
| the board from power-on against n64-rust-fast, field 1,000 picture | identical |
| the board from power-on (`run_cart.py "Super Mario 64 (USA)" --fields 3900 --save eeprom4 --input validation/inputs/sm64-castle-board.jsonl --state-at 3500,3700,3800,3900`, 9,300 s to 3,800, then stopped), its states at 3,500 and 3,800 against n64-rust-fast's | **byte-identical** both: the movement stretch below is the board's own run from power-on |
| the board 3,800-4,670 (`run_cart.py --from-state ... --fields 4670 --every 10 --input validation/inputs/sm64-move-board.jsonl`, 3,088 s) against ares's every frame 3,550-4,750 (`cart_compare.py --offset 80 --window 12-15`) | **every picture the same scene, in step**: Lakitu's message 2,190-2,470 dots of 151,680 more than 4 apart (mean 1.9-2.0); the presses closing it and the jump; Mario running to the castle, turning right, jumping, running down the hill and sliding to the moat's edge 1,700-2,900 apart (mean 1.1-2.2, largest 40 x 24 block difference 0.8-9.6 levels); the lag 80-81 throughout |

So the stick's bytes reach the game as ares's pad gives them, and with positive Y the game
runs Mario away from the camera (OBSERVED: the games' reading of the sign). The 1,700-2,500
dots apart are the gamma dither and edges, as in the castle run of 2026-12-10.

**F-Zero X's machine-page transition: narrowed by a directed probe (settled 2026-12-24,
"F-Zero X's page transitions" at the top: a tile wipe the game draws on purpose; the counts
below stand, the conclusion that loading paces it does not).** A scratch hook on the board from the 2026-12-18 state at field 990 (n64-rust-fast's,
byte-identical to the board's at 1,000) logged per field the PI DMAs with their RDRAM
destinations, the RSP's tasks, the RDP's commands per colour image, every Set Texture Image
address, the VI's origin and the CPU's instructions:

- the game triple-buffers (three colour images in turn, the VI showing each) and draws the
  whole page every field (350-480 RDP commands, 99 texture images, until 1,038; 35 from
  1,039, the page complete);
- **it never textures from a colour image** (no Set Texture Image inside any of the three),
  so the blocks are not a copy of the old screen;
- at 990-991 the PI fills the page's texture area (0x3C8D10-0x3D1DA0: 37 DMAs of up to 1 KiB,
  then 15 of 92-244 bytes into the texture images at 0x3C7E10-0x3C9690); from 992 to 1,038 the only DMAs are **720-byte
  chunks, 0-3 a field, into a staging area at 0x03B000-0x041000**, not into a texture image,
  with the PI busy under 5 % of each field, while the CPU runs 1.24-1.28 M instructions every
  field. So the page's textures are written by the CPU from those chunks, over about 40
  fields, while the RDP draws what is there: the blocks.

The transition is paced by the CPU's work, not the PI's or the RDP's. That fits the
counterfactual of 2026-12-18 (ares's 2-PClock cached loads and stores in the board change
it). The board's CPU timing follows nemu64-test's Timing build (26 / 26, TEST ROM: a cached
hit costs 1) and krom's CPUTIMINGNTSC (within 0.1-1.7 % of the author's console), so the
board's drawing is the better-evidenced prediction; still HYPOTHESIS for the console until a
capture of this screen. No rule changes. (MAME was not run as a third detector: its CPU
timing is not cycle-level, so it could not decide a question of CPU speed.)

## Fifteen more cartridges against ares; GoldenEye 007's frame rate is the RDP's time (2026-12-19, second sitting)

Cores unchanged; no `src/` change. Detector ares v148 through emu-tools `tools/ares` 0.3.0,
OBSERVED. The survey and profile scripts were scratch tools and are not kept here.

**A survey for the most visible fault (none found in rendering).** Fifteen NTSC cartridges
not run before, from power-on with no input (the attract modes) to field 2,400:
n64-rust-fast `4a3a863`'s `play` as a tool (`--pif-boot --every 100`; cycle-identical to this
board by its ladder but for the 2026-12-18 rules, the random alpha threshold and dedither in AA
modes 1 and 2, which it has not carried), against ares's frames in a window after each
(`cart_compare.py --offset 90 --window 70 --step 100`, every sheet read by eye):

| Cartridge (save) | Result |
| --- | --- |
| Paper Mario (flash), Kirby 64 (eeprom4), Yoshi's Story (eeprom16), 1080 Snowboarding (sram), Pokemon Snap (flash), Mario Party (eeprom4), Diddy Kong Racing (eeprom4) | every picture the same scene in step; 0-3,300 dots of 151,680 more than 4 apart (the right border and the gamma dither), largest block difference 0-4 levels but where an animation is caught a frame apart |
| Blast Corps, Mario Tennis (eeprom4/16), Pilotwings 64 (eeprom4), Star Wars: Rogue Squadron (eeprom4) | the same scenes in step; larger counts only where a camera or a fly-by moves between the matched frames (Pilotwings's moving title, 41-79 levels on the board's last 3 columns: the classified right border); Rogue Squadron's whites identical in colour, the gamma dither apart |
| Wave Race 64 (eeprom4), Conker's Bad Fur Day (eeprom16) | the same scenes; the attract races and Conker's opening drift a few frames (the riders' and the chainsaw's places), as the other games' long runs do |
| Super Smash Bros. (sram) | the same scenes; the opening's fighters chosen differently (board Pikachu and Kirby where ares has Fox and Yoshi): the game's random choice, whose seed no source of ours settles (not pursued) |
| GoldenEye 007 (eeprom4) | in step to the gun barrel (lag 66); from the blood's fall the board's opening runs at **half speed**: the red rises over 150 fields on the board against 75 frames in ares, the title comes 85 fields later. Below |

**GoldenEye 007: the board draws the blood at 30 frames a second, ares at 60 (explained, no
change).** Every field of both (the board from n64-rust-fast's state at 1,600, byte-identical
by that tier's ladder; ares every frame 1,300-3,200): until field ~1,560 both show a new
picture every field or every two alike; during the blood the board shows a new game step
every 4 fields, ares every 2. A scratch profile on the board (`ge_profile.py`, PyPy, from the
state at 1,640: per field the RSP's tasks by OSTask type, start to BREAK, the RDP's table
cycles, the DP interrupt's time):

| Fields 1,640-1,648, per two fields | Board |
| --- | --- |
| audio task | starts 0.02 of a field in, 372,000 half-PClocks |
| graphics task | starts 0.15 in, **2,420,000 half-PClocks** (0.77 of a field; at field 1,000 it is 482,000 and the game draws every field) |
| the RDP | 424,000 RCP cycles a frame; **the DP interrupt comes 436,000 half-PClocks (145,000 RCP cycles) after the graphics task's BREAK**, in the next field |
| the CPU | idle (the idle thread's loop) 50-97 % of each field |

So the frame ends after the field's retrace only because of the RDP's work still queued
when the RSP finishes (about a full-screen 2-cycle rectangle's worth: 320 x 240 x 2 = 153,600
cycles), and the game halves its rate. The counterfactual (`ge_instant_rdp.py --instant`:
SYNC_FULL's interrupt at the command's own cycle) gives a new picture every 2 fields, ares's
pattern (20 of 39 field pairs, ares 29 of 59). ares raises the DP interrupt when its command
loop reaches SYNC_FULL, the RDP taking no time (OBSERVED: `ares/n64/rdp/render.cpp`
`syncFull`, ISC, read for this fact; NOTICE.md). The board's RDP time is DOC's 1 and 2 cycles
a pixel with no memory stalls (rdp/timing.py, a lower bound of the console's: DOC), so the
board's 30 frames a second is the better-evidenced prediction; still HYPOTHESIS for the console
until a capture of this scene (or of a frame's DP interrupt time). No rule changes. Every long
cartridge timing read against ares now has two named differences on ares's side: its cached
load and store (Banjo-Kazooie's and Mario Kart 64's sections) and its instant RDP.

No n64-rust carries from this section.

## Super Smash Bros.'s opening pick follows the machine's time; Super Smash Bros. into a fight (2026-12-20)

Cores unchanged; no `src/` change. Detector ares v148 through emu-tools `tools/ares` 0.3.0,
OBSERVED. n64-rust's carries of 2026-12-18 and 2026-12-19 are still owed (its last pin is
`6db96d9`), so the last sitting's first step waits; this sitting took the survey's open
difference and a new game into play. The scratch scripts (`seed.py`, `steps.py`, `fight.py`)
are not kept; game code was decoded in scratch only, not kept.

**Super Smash Bros.: the opening's fighters (explained: timing, not a rule).** The survey's
open item: from power-on with no input the board's opening shows Pikachu (then Kirby) where
ares shows Fox (then Yoshi).

| Check | Result |
| --- | --- |
| ares with `--seed 1` and `--seed 2` (its random sources: COP0 Random, SP_PC reads while the RSP runs, a pak's ID), frame 720 | Fox both times, as with seed 0: not ares's randomness |
| the board itself from power-on (`run_cart.py "Super Smash Bros. (USA)" --fields 720 --save sram --pif-boot`, PyPy) | Pikachu; field 500 identical dot for dot to n64-rust-fast `4a3a863`'s, the states at 600 and 700 byte-identical to that tier's (so the survey's tool run stands for the board here) |
| the 2026-12-16 counterfactual build (n64-rust-fast on vr4300-rust-fast with ares's 2 extra half-PClocks on every cached load and store, nothing else changed), field 700 | **Yoshi**: a third pick, from a change of CPU time alone |
| the game's general random generator (an LCG at RDRAM 0x3B940, found by decoding the game's code in scratch), states every 20 fields to 500 in n64-rust-fast and the counterfactual | still its initial value at field 500 in both: the opening does not draw from it |
| a second LCG at 0x3D324 (the same constants; the sound code's, by its place) | the same value at the same field in both builds but for one or two steps at some fields: about 58 steps every 20 fields, so it steps by the machine's clock, not by the game's progress |

So the pick is made from the machine's time (which value of a clock-driven source the game
reads when the scene starts, or a Count read: which one is not pinned), and any change of
CPU or RCP speed can move it: the counterfactual's Yoshi shows a 10 % change of cached-access
time is enough. ares's CPU is the slower one on cached data (Banjo-Kazooie's section) and
has no interlocks; the board's CPU timing follows nemu64-test's Timing build and krom's
CPUTIMINGNTSC, so its Pikachu is the better-evidenced prediction, still HYPOTHESIS for a
console (whose pick a capture of this opening from power-on would show; a second console
or a warm reset may differ anyway). No rule changes; recorded as a timing split with ares,
as GoldenEye 007's RDP time and the cached load and store are.

**n64-rust carries:** nothing from this section.

**Super Smash Bros. (USA): into a 1P fight (a new game in play, through a cross-tier
state).** ares's script (scratch `fight.py`, kept as `validation/inputs/ssb-1p-ares.jsonl`):
Start through the opening and the title, A on 1P Mode and 1P Game, the stick (20, 70) for 20
frames (the hand to Yoshi), A, Start; then from the fight's "GO!" four rounds of walking
right, A, a jump (C-up), walking back, B, a forward A. The board's script
(`ssb-1p-board.jsonl`) is the same less 65 fields (the menus less 58; the lag measured below).
Decision 7's way: n64-rust-fast `4a3a863` from power-on to field 1,020 (the character
select; buttons only, its `play` does not take the stick yet), then the board from that
state.

| Check | Result |
| --- | --- |
| the board 1,020-2,000 (`run_cart.py --from-state ... --input ...`, PyPy, about 3 s a field) against ares's every frame (`cart_compare.py`) | the character select in step at lag 58 (the hand and Yoshi chosen as in ares; 11,000-12,000 dots apart where the menu's blinking arrows and Yoshi's idle pose are caught at another phase, largest block 17 levels); Yoshi vs Link and the stage's opening camera **at lag 65** from 1,600, 0-258 dots of 151,680 more than 4 apart |
| the board from its own state at 2,000 to 2,780 with the presses moved to lag 65 | **157 / 157 pictures (every 5th field, 2,000-2,780, about 13 s of play: "GO!", Yoshi's walks, hits and jumps, Link's sword, an egg, the damage to 12 % and 17 %, the clock to 4:49) the same at lag 65-66: 5-404 dots of 151,680 more than 4 apart (mean 113), largest block difference 3.5 levels**; the run 3,672 s |

The lag grows by 7 fields during the stage's load (CPU-bound decompression), ares the slower,
as its cached load and store predict (Banjo-Kazooie's section); after it the board and ares
draw the same fight, so the computer player's choices agree once the presses do.

## Six cartridges into play under the stick; Navi's colour is the game's, not the RDP's (2026-12-22)

Cores unchanged; no `src/` change. Long plays on n64-rust-fast `1f6e14f` (branch
`carry-n64-alpha`: 2026-12-18's two rules and 2026-12-19's stick carried; its proof covers
this tree, whose `src/` and `validation/` differ from the carried `38a6cbe` only in
`ssb-1p-*.jsonl`), run as a tool; the board continued from its states (decision 7). PyPy
7.3.23, `nice taskset -c 0-19,21-31`. Detector: ares v148 through emu-tools `tools/ares`
0.3.0, OBSERVED. Each script pair is in `validation/inputs/` (new: `sm64-lobby`,
`sf64-city`, `mk64-turn`, `oot-kokiri`, `ge-dam`, `bk-house`, `-ares` and `-board`); each
board script is ares's less the lag measured at its scene, re-measured after loads.

| Cartridge, scene | Board against ares (`cart_compare.py`) | The tiers |
| --- | --- | --- |
| Super Mario 64: across the bridge, Lakitu's message (6 presses), the front door, Bowser's "no one's home", the lobby past Toad (board 4,000-6,150) | every picture the same scene: 1,700-2,900 dots of 151,680 more than 4 apart, blocks max 0.7-8 levels; Lakitu's message 6,600-9,800 (his and the camera's phase, the same text); lag 80-81, 85-86 at the castle's load (the board quicker), 79-80 after | the board from n64-rust-fast's state at 5,400 to 5,800 (2,267 s): **state byte-identical, 40 / 40 pictures identical** |
| Star Fox 64: Corneria's sea, cliffs and city, the boost and brake lessons, A every 30 frames (to board 11,300) | the same flight, the comms at the same moments, both crash in the city at board 11,000-11,150; lag 60-70; first parting the hit counter (the board's 2nd hit at about 8,600, ares's at 8,950; 5 against 2 at the end): shots land apart as the lag drifts | n64-rust-fast from power-on: states at 6,700 and 7,400 **byte-identical** to the board's own of 2026-12-19 |
| Mario Kart 64: Luigi Raceway's start, the first hairpin, an item box (board 1,700-3,800) | in step to the race's start (1,700-1,900 dots); from it the CPU racers' order and the item part (the board a mushroom, ares triple red shells); lag 179 at the race (the clock) | the board from n64-rust-fast's state at 3,000 to 3,200 (1,754 s): **state byte-identical, 21 / 21 pictures identical** |
| Ocarina of Time: out of Link's house, "Kokiri Forest", down the porch, Saria's "Yahoo! Hi" (board 16,000-17,400) | in step: 711-4,100 dots apart; Saria's close-up 9,700-13,300 (Navi's colour, below); lag 95-96, 103-106 after the forest's load (the board quicker), 94-96 after the presses | the board from n64-rust-fast's state at 17,000 to 17,100: **21 / 21 pictures identical** (535 s) |
| GoldenEye 007: menus, 00 Agent, the Dam: walking, firing, up the ramp (board 3,200-4,150) | 3,400-3,790 the same view (37,000-63,000 dots, mean 4-7; a muzzle flash 61 levels), lag 175-180; from 3,820 (the ramp) parting, 92,000-111,000 dots: the guards' hits land at other times (the damage arc in one and not the other) | n64-rust-fast only |
| Banjo-Kazooie: Spiral Mountain into Banjo's house, the camera turned (board 16,000-16,700) | the same scenes, the house's load and its iris in step: 1,300-69,000 dots of 124,605, lag 54-68 (the board quicker through the load); from 16,660 the camera's turn parts (ares later) | n64-rust-fast only |

The partings are the pattern of the earlier races (decision 7's timing split): at the same
presses the game's random and time-driven elements follow the machine's time.

- **Mario Kart 64's order and item (OBSERVED, a timing split, no rule).** The counterfactual
  build (ares's 2-PClock cached load and store in the board, 2026-12-16) shortens the race's
  lag to 111, gives Mario ares's spin-out pose and 3 of ares's 4 CPU standings, and stays
  1,800-9,200 dots from ares to 2,700: the race's random elements follow the CPU's time, as
  Super Smash Bros.'s pick did.
- **GoldenEye's Dam intro shot (OBSERVED, a timing split).** The board's "Byelomorye Dam"
  intro shows a gate tower with guards, ares a wide shot over the water, the counterfactual
  a third angle of the dam: the intro camera is picked by the machine's time. The level's
  load takes about 300 fields on the board against about 400 frames in ares.
- **Navi's glow in Saria's close-up: not a rendering fault (OBSERVED).** At board 17,100 /
  ares 17,202 the board's glow is yellow-white (the glow's bright dots, mean 239.5, 239.5,
  234.6) and ares's pinkish (241.8, 235.8, 239.8). `rdp_replay.py record` from
  n64-rust-fast's state at 17,094 (10 fields) and `replay` of the frame shown at 17,100
  through ares's RDP: **ares draws the board's command list white too** (the glow 236.9,
  237.0, 234.9 against the board's 236.5, 236.7, 234.6; 149,000 of 151,680 dots within 4;
  the rest at the picture's two edge columns, the VI's blanking of 2026-12-13). So ares's
  pink is in the commands its own run sent: the game's state, not either RDP. The
  counterfactual build is white there too, and the two runs' glow colours agree at
  16,800-16,900 and part from 16,950: HYPOTHESIS, Navi's colour cycle runs on a timer whose
  phase follows the lag. Neither emulator's RDP is implicated; no rule.
- **F-Zero X (ares only, not kept).** The 2026-12-19 race script with the stick held right
  from ares 2,030 hits the wall and retires at 2,475; the steering wants finer timing than
  this sitting gave it. Wave Race 64 not started.
- A horizontal offset of 0-2 dots between the board's and ares's GoldenEye pictures (by
  region, `cart_compare` best dx -1) is not a VI finding: its VI registers are Super Mario
  64's (X_SCALE 0x200, WIDTH 320, H_VIDEO 0x06C-0x2EC), which align at dx 0; it varies
  with the camera's motion at GoldenEye's lower frame rate.

| Gate (this tree; no `src/` change) | Command | Result |
| --- | --- | --- |
| unit tests | `.venv/bin/python -m pytest -q tests` | **237 passed, 2 skipped** |
| Dillon | `run_dillon.py --python .venv-pypy/bin/python` | **26 / 26** |
| krom VI/Input, RDP | `run_krom_vi.py`, `run_krom_rdp.py` (`--python .venv-pypy/bin/python`) | **9 PASS, InputCPU2Player classified**, CoverageTest 469 of 75,840; RDP **3 / 3** (unchanged) |

No rule changed, so no seeded fault is new and n64-rust has nothing to carry from this
sitting beyond the scripts (plain data).

## Environment

```sh
python3 scripts/setup_env.py           # .venv and .venv-pypy, vr4300-python and rsp-python at their pins (pyproject.toml)
python3 -I "$EMU_TOOLS_GPL/tools/n64-pi-dma-test/fetch.py"   # the PI DMA dumps (emu-tools-gpl)
# Dillon's and krom's ROMs: read in place from ../vr4300-python/reference (its fetch scripts),
# or DILLON_N64_TESTS / KROM_N64
```

The cores (pyproject.toml; checked 2026-12-19): vr4300-python pinned at `0a07110` (its rung
5, the pipeline's time, and decision 62, a write to Count swallowing two increments;
repinned 2026-12-13, "Repin: Count after a write"); rsp-python pinned at `3feb211` (rungs 1-5,
the scalar unit and the whole vector unit, and rung 6's first part, the pipeline's time;
2026-12-13, third sitting).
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

- **nemu64-test (era3-28, done)**: M1 closed; the classified rows left since vr4300 rung 4
  (2026-12-08: the write decay and the caches pass): FCR0 (vr4300 decision 30), Status.RE
  (vr4300 decision 37). The sub-word write corner
  (C3) is decided: the core passes the whole bus word. The feature builds `timing` (26 / 26
  since 2026-12-08's fourth sitting), `cycle` and `experimental_rdp` (1 / 12, classified:
  validation.md "nemu64-test feature builds") are built and run. Left: the stress tests (one
  cargo feature each, e.g. `stresstests_div`'s `vrcp32_stress_test`), about 1 h 20 min each
  on a console, which at the board's ~1 M instructions a second is weeks: a job for the Rust
  tiers (the expectations run on rsp-python as unit tests on a sample; checked 2026-12-19).
- `reference/src/rsp-ruination` (no licence): moved aside unopened on 2026-12-04 (M2b) to
  a backup folder outside the repository, its pin dropped;
  rsp-python rung 4 reads it only through emu-tools-gpl `tools/rsp-ruination` (era3-44).
- M2a's open corners: SP DMA timing, DMA_BUSY/DMA_FULL and the double-buffered queue (M6
  with nemu64-test `timing`); CPU/RSP collisions in DMEM/IMEM (M2b); single step's bugs;
  the RSP's IBIST register. nemu64-test's `rsp` scalar group and `sp_memory`: pass
  through the board (era3-28).
- M2b's open corners: the collision rule's timing and byte lanes (a racing probe would
  settle them; none held); a CPU access during an SP DMA moving the DMA's address (needs
  DMA timing, M6); nemu64-test `op_vector_loads`, `op_vector_stores`, `op_mfc2_mtc2`,
  `op_cfc2_ctc2` and the scalar `rsp` group pass through the board (era3-28).
- M2c's open corners: nemu64-test's rung-3 groups (`op_vmu*`, `op_vma*`, `op_vmulq`,
  `op_vmacq`, `op_vrnd*`, `op_vsar`) pass through the board (era3-28); the multiply stress
  tests (about 1h20 each on a console) are not in the base build.
- M2d's open corners: the six classified RESERVED programs (the undocumented rows'
  accumulator write timing, rung 6); nemu64-test's `op_vector_arithmetic` (40 / 40) and
  `op_vmov_vrcp` (21 / 21) pass through the board (era3-28); `stresstests_div` needs its
  feature build; `rsp_timing` (the timing build) and rsp-python rung 6 for M2's exit.
- M4c's open corners: chroma key has no judge (parallel-rdp does not key; no test ROM); the
  RDP's time stops at SYNC_FULL and CMD_BUSY (pixels and CURRENT still at once); the span
  buffers and atomic_prim; the six detector cases (rdp.md); nemu64-test's filled-triangle
  colour model (the ROM's, not ours: rdp.md). tex_sampling_rom stays owed (libultra);
  libdragon's rdpq tests run since 2026-12-12 and pass (section "The libdragon test ROMs").
  M4b's choices as in decisions.md.
- The RDP against ares (2026-12-10, rdp_probe.py): 481 / 532 and 498 / 532 cases
  identical; classified: interpenetrating in front, near and overflowing; decal with
  overflow; some blended values. The cartridge leads closed 2026-12-10: Star Fox 64's halo
  (the noise dithers, now modelled), Mario Kart 64's logo pace (a misreading: in step).
- The RDP's noise (2026-12-10): the generator's phase against the RDP's work, which bits
  the dithers take, NOISE's sign: HYPOTHESIS (decisions.md); the alpha compare's random
  threshold (dither_alpha_en) modelled 2026-12-18 (uniform OBSERVED, its bits HYPOTHESIS;
  COPY mode's 8-bit compare still takes the blend alpha).
- The VI's AA filter (done 2026-12-09): re-fitted to ares by black-box probes, CoverageTest
  identical to ares; OBSERVED, no console picture held. Open: gamma dither with gamma off,
  DOC's streaks with dedither in AA modes 1 and 2 (the filter now runs there as ares runs
  it, 2026-12-18; neither draws the streaks), the x < 0 neighbours.
- M6 (2026-12-08, fourth sitting): the Timing build passes 26 / 26 with vr4300-python rung 5
  and the board's fitted RDRAM read time; open: the VI's share is a fitted constant, not a
  model of its fetches; RCP register, RDRAM write and PI direct costs stay HYPOTHESIS; DMA
  durations and RSP/RDP cycle counts have no judge yet; the `cycle` build's 12 tests are the
  core's stage-level corners.
- M4a's open corners: the RDP's time (the counters' values, CMD_BUSY, a FILL racing the CPU;
  M4b and M6); COPY to 8-bit images (parallel-rdp differs); pixels beyond the image's width
  (parallel-rdp does not write them); FLUSH and the SYNC_FULL hang hazards; the random
  alpha threshold in COPY.
- The bus costs, the RDRAM model's current threshold, U18 and C3's 64-bit RCP writes: provisional
  (decisions.md, "Chip-level choices made in M1").

## Next

The earlier "Next" paragraphs (2026-12-08 to 2026-12-20), whose steps are done or
superseded, were moved whole to [history.md](history.md) on 2026-12-22. Two of their open
points that no later section closes: the source Super Smash Bros.'s opening pick reads (a
clock-driven value or a Count read) is not pinned, and a console capture of GoldenEye 007's
opening or of a DP interrupt's time would judge the RDP time table (`rdp/timing.py`).

**From 2026-12-22:** done: Super Mario 64 into the castle's lobby, Star Fox 64 through
Corneria's city, Mario Kart 64 round the first hairpin, Ocarina of Time in Kokiri Forest with
Saria, GoldenEye 007 on the Dam, Banjo-Kazooie into Banjo's house, each against ares
(section "Six cartridges into play"); no rendering fault, no rule. **The next first step:**
Super Mario 64 from the lobby to Bob-omb Battlefield (the lobby's camera-relative stick
failed four tries: script the turn toward the painting's door from n64-rust-fast's state at
5,800 by trial on that tier, then ares), Star Fox 64 to Corneria's boss (fly the city with
the stick centred more, from the state at 10,000), F-Zero X steered through a lap (short
stick taps, not a held turn), Wave Race 64 into a race. Open from it: what times Navi's
colour (a timer's phase is HYPOTHESIS).

