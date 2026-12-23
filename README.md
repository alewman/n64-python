<!-- SPDX-License-Identifier: MIT -->
# n64-python

> **Lineage:** **n64-python** → n64-rust → n64-rust-fast ·
> fixes start in n64-python and flow down by merges ·
> [family charter](https://github.com/alewman/emulator-lineage/blob/main/docs/charter.md)

The Nintendo 64 is Nintendo's home console of 1996: a 64-bit NEC VR4300 processor beside
Silicon Graphics' "Reality Co-Processor", one chip holding a programmable vector processor
(the RSP), a rasteriser (the RDP) and the interfaces to video, sound, cartridge and
controllers. This repository is that whole machine in plain Python, built on two separate
cores, [vr4300-python](https://github.com/alewman/vr4300-python) (the CPU) and
[rsp-python](https://github.com/alewman/rsp-python) (the RSP). It is where this family of
emulators defines how an N64 behaves, so it is written to be read and checked. Full speed is
not its goal: one sixtieth of a second of the console takes about 3 seconds under PyPy.

**Choose this repository** to read how a part of the N64 behaves and on what evidence, to run
the public N64 test programs, or to make a reference picture of a short stretch of a game.
Do not choose it to play: the Rust versions transcribed from it (n64-rust, n64-rust-fast) are
meant for that, and are not public yet. For the processor or the RSP alone, use its core.

## What works, and what does not

**Works.** The board boots a cartridge through the cartridge's own boot code (IPL3), after a
stand-in for the console's boot ROM or the reader's own copy of that ROM (run, never read).
The CPU has its caches and pipeline timing, the RSP is whole, the RDP draws in all four of
its modes, video scans out with its filters and audio gives a sample stream. Controllers,
paks, the save chips and save states are modelled. Under scripted input this board has run
Super Mario 64, Mario Kart 64, Star Fox 64 and F-Zero X from power-on into play, and has
continued the first three, Ocarina of Time, Banjo-Kazooie and Super Smash Bros. from save
states for up to 1,000 fields at a time.

**Not here.** Speed, and what needs it: playing, live sound, a sweep of the game library.
Late scenes are reached by loading a save state written by the Rust version, and some
(GoldenEye 007, fifteen attract modes) were run by that version alone. Only the NTSC
console is tested (the PAL stand-in boot is known to leave one register unlike the real boot
ROM). Not built: the Transfer Pak, voice unit, mouse, keyboard, 64DD, iQue Player, Aleck64,
and the 6105 lockout chip's run-time challenge. Version 0.1.0.dev0, not on PyPI, no CI yet.

**Not known.** Nobody in this project has measured a console. The test programs' expected
answers are their authors', some of whom state they ran them on consoles; that is the
strongest evidence held. No capture of a console's video output, of how long a DMA or the
RDP takes, or of the RSP's cycle counts is held: the video filters were fitted to another
emulator (ares), the RDP's pixel arithmetic was observed from a renderer (parallel-rdp) run
as a black box, and the RDP's time is a documented lower bound. Where the board and ares
part in a game, the causes found were timing, and nothing held says which of the two is right.

## A short example

Python 3.11 or newer (CPython, or PyPy, which is two to three times quicker here). The cores
are installed from checkouts beside this one, each at the commit `pyproject.toml` names.

```console
git clone https://github.com/alewman/vr4300-python && git clone https://github.com/alewman/rsp-python
git clone https://github.com/alewman/n64-python
cd n64-python
python3 scripts/setup_env.py     # makes .venv, and .venv-pypy if ~/.local/bin/pypy3.11 exists
(cd ../vr4300-python && python3 -I scripts/fetch_references.py --no-repos)   # test ROMs
```

No game, boot ROM or test ROM is in this repository. That fetch brings Dillon's n64-tests,
26 programs that each check one CPU instruction and leave -1 in register r30 on a pass:

```python
import sys
from pathlib import Path

from n64_python import N64, Cartridge

cart = Cartridge(Path(sys.argv[1]).read_bytes())  # a big-endian .z64 image you supply
machine = N64()  # an NTSC console with 4 MiB of memory
machine.boot(cart)  # stands in for the console's boot ROM; the cartridge's own IPL3 runs next
entry = cart.header.entry & 0xFFFFFFFF
assert machine.run(40_000_000, until=lambda m: m.cpu.pc & 0xFFFFFFFF == entry) == "until"
machine.run(50_000_000, until=lambda m: m.cpu.gpr[30] == 0)  # the test clears r30,
assert machine.run(50_000_000, until=lambda m: m.cpu.gpr[30] != 0) == "until"  # then sets it
assert machine.cpu.gpr[30] == 2**64 - 1  # -1: every case passed
print(machine.instructions, "instructions")
```

Saved as `example.py` and run as
`.venv/bin/python example.py ../vr4300-python/reference/test-roms/dillon-n64-tests/addiu.z64`,
it prints `24296692 instructions` after 30 to 40 s under PyPy or about 100 s under CPython
(a shared Linux machine, 2026-12-22). `validation/run_cart.py` runs a cartridge of your own
by its No-Intro name (`NO_INTRO_DIR`) and saves pictures; its command is at its top.

## How it is tested, and what each test proves

Each row names where the expected answers came from. Counts are each test's latest recorded
run; [docs/status.md](docs/status.md) has the command, commit and date of every one.

| Test | Its answers came from | Passing shows | It cannot show |
| --- | --- | --- | --- |
| Dillon's n64-tests: 26 of 26 | their author; self-checking | each tested instruction computes the expected values after a real boot | timing, anything outside the CPU |
| nemu64-test: 1,032 of 1,040 tests in its base build, 26 of 26 in its timing build | its author, who runs it on consoles | registers, memory, RSP, caches, exceptions and 1,604 timing values agree with the expectations; the 8 failures are one register where two sources disagree and reverse-endian mode, which the CPU core does not model | the RDP beyond 6 tests; DMA durations |
| krom's test programs (CPU, RSP, RDP, video, input, sound) | the author's expected screens beside each program | the same verdict text or picture; 7 of 55 RSP programs and 3 others are classified, each with its reason | whether those screens are console captures: the files do not say |
| rasky's PI DMA dumps: 24,512 of 24,512 records | memory dumps their author took from consoles | cartridge-to-memory DMA moves exactly those bytes for every alignment and length | DMA in the other direction |
| libdragon's suite 101 of 107 (5 skipped, 1 the test's own fault), mimi, n64_controller_test, SaveTest-N64 | their authors' expectations; pictures checked against ares | controllers, paks, save-chip detection and the SDK's own tests behave as expected | console timing (94 of 107 in the console build) |
| Boot check: 8 of 8 | the reader's boot ROM run on the board, and MAME's registers | the stand-in boot hands over the same state as the real boot ROM for five lockout-chip types | the boot ROM's own timing |
| Seven games' pictures against ares (MAME and parallel-rdp for single parts) | other emulators, run as programs (MAME as a closed box; some ares and parallel-rdp source files were read for single facts, listed in NOTICE.md) | the same scene at the same point; differences counted, most traced to a cause, the rest recorded as open | that any of them matches a console |
| 239 unit tests; 125 faults put in on purpose | the documents the code cites | the code does what it says, and the checks can fail: every fault is recorded caught, one of them only after its test was corrected | that the documents are the console |

The unit tests were rerun for this page (`e4f69ee`, 2026-12-22, CPython 3.14: 239 passed with
Dillon's ROMs fetched; 237 passed and 2 skipped without). The other rows are recorded runs of
2026-12-09 to 2026-12-22; nothing under `src/` or `tests/` has changed since `38a6cbe`
(2026-12-18). [docs/validation.md](docs/validation.md) says what the other runners need.

```console
.venv/bin/python -m pytest -q tests                                # seconds
python3 validation/run_dillon.py --python .venv-pypy/bin/python    # about 1 minute on 6 CPUs
```

## Where it sits in the family

This is one of a family of emulators that keeps three versions of each part. The Python one
(this) is the specification, where hardware behaviour is defined and corrected; the Rust one
(n64-rust) transcribes it line by line and must match it at every CPU instruction; the fast
one (n64-rust-fast) makes that faster without changing a cycle. A bug found in a Rust version
is reported here, fixed here, and carried down by merges. This board is built on separate
cores, each with its own versions, and depends on each at a fixed commit (`pyproject.toml`):
vr4300-python `0a07110` and rsp-python `3feb211`. n64-rust follows this repository at
`38a6cbe`, which holds every rule in the code as of 2026-12-22; where both ran a scene from
the same save state, their states afterwards were byte-identical.

## More to read

- [docs/start-here.md](docs/start-here.md): the machine, its clocks, and what to read next.
- [docs/status.md](docs/status.md) (every check, count, commit and date),
  [docs/validation.md](docs/validation.md) (what each check can decide) and
  [docs/decisions.md](docs/decisions.md) (each choice with its evidence tag).
- [docs/domains-and-speed.md](docs/domains-and-speed.md): why Python is this slow here.
- [docs/README.md](docs/README.md) lists every document; [docs/history.md](docs/history.md)
  and [docs/handoff-brief.md](docs/handoff-brief.md) are history (milestones, the first brief).

## Licence and credits

MIT; see [LICENSE](LICENSE). Every source file carries an SPDX header. Nothing fetched is
committed. Nintendo's PIF ROM, CIC and IPL3 code are never committed, copied or read; most
fetched test ROMs carry Nintendo's 6102 IPL3 in their headers: run only. Cartridges are the
player's own, found through `NO_INTRO_DIR`; the boot ROM, if used, through `MAME_ROMPATH`.

The behaviour comes from the n64brew wiki (CC BY-SA 4.0, facts only, pinned revisions), with
facts from ares (ISC, the ares team, Near et al), libdragon (Unlicense; its open IPL3 by
Giovanni Bajo), parallel-rdp (MIT, Themaister, Hans-Kristian Arntzen) and SGI's patent
US 5,742,277, each cited where it is used; [NOTICE.md](NOTICE.md) keeps their notices. The
checks are Dillon's n64-tests (no licence stated: run only), nemu64-test (MIT, lemmy-64),
krom's N64 tests (Unlicense, Peter Lemon), rasky's n64_pi_dma_test (no licence stated: its
dumps read as data), libdragon's tests, mimi (MIT, wermipls), n64_controller_test (MIT,
Ryzee119) and SaveTest-N64 (Unlicense, meeq). ares, MAME (a closed box: its source is never
opened) and parallel-rdp are run as programs for comparison. The RDP's pipeline modules were
rewritten clean-room on 2026-12-07; [docs/provenance.md](docs/provenance.md) has the record.
