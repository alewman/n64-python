# n64-python

> **Lineage:** **n64-python** → n64-rust → n64-rust-fast (none built yet) ·
> fixes start in n64-python and flow down by merges ·
> [family charter](https://github.com/alewman/emulator-lineage/blob/main/docs/charter.md)

A readable, pure-Python **Nintendo 64** board, to be built: the RCP (the RDP and the MI, PI,
SI, AI, VI and RI interfaces), RDRAM, the PIF and the CIC, controllers, paks and save types,
composing two pinned cores: [vr4300-python](../vr4300-python) (the CPU) and
[rsp-python](../rsp-python) (the RSP, rung 0).

**Status (2026-12-04): M1.** The bus responder (the memory map, its freezes and open bus),
RDRAM with its 9th bit and the registers an IPL3 initialises, the PI (direct I/O and DMA),
the MI, a functional IPL1-IPL2 after which the cartridge's own IPL3 runs on
[vr4300-python](../vr4300-python) (pinned `03e5131`), and a frame-buffer reader. Measured at
`7e54535` ([docs/status.md](docs/status.md)): Dillon's n64-tests **26 / 26**; krom's
CPUTest/CPU **44 / 45** (44 / 44 match their pictures' verdict text; the timing program
waits for the CPU's caches); rasky's PI DMA hardware dumps **24,512 / 24,512** records
identical; seeded faults 5 / 5. nemu64-test is built but waits for the core's FPU and
exceptions (rungs 2-3). Decisions: [docs/decisions.md](docs/decisions.md). Local git only, no
remote.

**What a Python N64 can be:** the specification and a test runner, not a player
([docs/domains-and-speed.md](docs/domains-and-speed.md)).

Start with [docs/start-here.md](docs/start-here.md), then
[docs/handoff-brief.md](docs/handoff-brief.md).

```sh
python3 scripts/setup_env.py                           # .venv, .venv-pypy with vr4300-python at its pin
python3 validation/run_dillon.py --python .venv-pypy/bin/python   # M1 judges (docs/status.md)
python -I scripts/fetch_references.py                  # test ROMs, comparators -> reference/src/
python -I scripts/fetch_wiki.py                        # pinned n64brew revisions -> reference/wiki/
NO_INTRO_DIR=... python -I scripts/census_nointro.py   # -> tests/detectors/census-nointro-n64.txt
```

Nothing fetched is committed. Nintendo's PIF ROM, CIC and IPL3 code are never committed,
copied or read; most fetched test ROMs carry Nintendo's 6102 IPL3 in their headers: run only.

Licence: MIT (LICENSE). Every source file carries an SPDX header.
