# n64-python

> **Lineage:** **n64-python** → n64-rust → n64-rust-fast (none built yet) ·
> fixes start in n64-python and flow down by merges ·
> [family charter](https://github.com/alewman/emulator-lineage/blob/main/docs/charter.md)

A readable, pure-Python **Nintendo 64** board, to be built: the RCP (the RDP and the MI, PI,
SI, AI, VI and RI interfaces), RDRAM, the PIF and the CIC, controllers, paks and save types,
composing two pinned cores: [vr4300-python](../vr4300-python) (the CPU) and
[rsp-python](../rsp-python) (the RSP, proposed).

**Status (2026-11-25): Phase 0 only.** Documents, pinned references (50 n64brew revisions,
test ROMs, comparators), fetch scripts, a census of the No-Intro sets, and the handoff brief.
**No emulator code.** Local git only, no remote.

**What a Python N64 can be:** the specification and a test runner, not a player
([docs/domains-and-speed.md](docs/domains-and-speed.md)).

Start with [docs/start-here.md](docs/start-here.md), then
[docs/handoff-brief.md](docs/handoff-brief.md).

```sh
python -I scripts/fetch_references.py                  # test ROMs, comparators -> reference/src/
python -I scripts/fetch_wiki.py                        # pinned n64brew revisions -> reference/wiki/
NO_INTRO_DIR=... python -I scripts/census_nointro.py   # -> tests/detectors/census-nointro-n64.txt
```

Nothing fetched is committed. Nintendo's PIF ROM, CIC and IPL3 code are never committed,
copied or read; most fetched test ROMs carry Nintendo's 6102 IPL3 in their headers: run only.

Licence: MIT (LICENSE). Every source file carries an SPDX header.
