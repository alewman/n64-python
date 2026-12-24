<!-- SPDX-License-Identifier: MIT -->
# n64-python documents

The chip documents were written in Phase 0 (2026-11-25, before any code) and are kept current
where the build changed them; status, decisions and provenance record the build itself.

| Document | What it holds |
| --- | --- |
| [status.md](status.md) | the current state first (every check, its count, commit and date), then each sitting's record |
| [decisions.md](decisions.md) | each open decision and chip-level choice, with its evidence tag and whether it is provisional |
| [provenance.md](provenance.md) | what was read while writing each part, under what terms; author respect |
| [history.md](history.md) | history: the README's milestone log and status.md's older "Next" paragraphs, moved on 2026-12-22 |
| [start-here.md](start-here.md) | the machine, the clocks, where each chip lives |
| [memory-map.md](memory-map.md) | the physical map; freezes, open bus, posted writes |
| [interfaces.md](interfaces.md) | MI, PI, SI, AI, VI, RI and RDRAM |
| [rsp.md](rsp.md) | the board's side of the RSP (core: rsp-python) |
| [rdp.md](rdp.md) | the RDP: pipeline, commands, syncs, hazards, judges |
| [pif-cic-boot.md](pif-cic-boot.md) | PIF, CIC, the boot, the firmware rule |
| [console-questions.md](console-questions.md) | what only a real console can answer, with our own program for it |
| [controllers-saves.md](controllers-saves.md) | joybus, controllers, paks, save types |
| [domains-and-speed.md](domains-and-speed.md) | domains, channels, the instructions-per-second arithmetic, threads, no-JIT targets |
| [execution-architecture.md](execution-architecture.md) | backends per component and their tiers; sync granularity and its cost model; the RSP engine; the RDP front/back split and GPU backend; RDRAM's 9th bit; cross-backend testing; the numbers table; parallel-rdp's lineage |
| [savestate.md](savestate.md) | the save-state format both tiers write and read (R3): the census, the container, the refusals, what n64-rust transcribes, the cross-tier gate |
| [census.md](census.md) | the No-Intro N64 and 64DD sets: counts, CIC groups, save types, BIOS |
| [validation.md](validation.md) | oracles with tiers; milestones M1-M7 |
| [mame-oracle.md](mame-oracle.md) | what MAME can and cannot tell the board |
| [sources-n64.md](sources-n64.md) | proposed rows for emulator-lineage's sources.md |
| [handoff-brief.md](handoff-brief.md) | history: the Phase 0 brief (scope, names, boundary, sockets, U/C, open decisions); decisions.md says where each stands |
