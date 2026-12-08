#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""nemu64-test (lemmy-64's n64-systemtest, MIT; pinned 9a8b9f7) through the whole board.

The ROM is ``reference/build/nemu64-test-9a8b9f7.z64`` (git-ignored, built unmodified per
docs/validation.md "nemu64-test build"; SHA-256 checked here). Its author runs it on
consoles (tier 3), so its expectations judge, cited by test name.

**What the ROM does.** After the libdragon IPL3 it runs every test of its list
(``src/tests/testlist.rs``, the ``base`` feature: levels BasicFunctionality, RarelyUsed,
Weird, RDPBasic, RDPPrecise; Timing, Cycle, COP0Hazard and the stress tests are not in this
build) in order, once per value. Before each test it prints ``Running <name>...``; for
each failing value ``Test '<name>'[ with '<value>'] failed: <why>`` (or ``failed with
exception: <kind>``); at the end a summary ``Base: Failed F of N tests`` and the five
slowest tests. Text goes out through the first debug channel it detects: emux (a COP0
function this core treats as a phi cell, a NOP, so not detected), then an **ISViewer**
(a 32-bit write and read-back of 0x12345678 at PI 0x13FF0020; the text at 0x13FF0020,
its length written to 0x13FF0014), then SC64; and always to its framebuffer console,
drawn on screen only at the end.

**The ISViewer is a test-host device, not a console part.** The runner adds one to the
PI bus (``pi.devices``, the hook the PI keeps for debug devices): 64 KiB of halfwords at
0x13FF0000, read back as written; a write to the length's low halfword (0x13FF0016)
emits that many bytes from 0x13FF0020. The IS-Viewer 64 was a development board and no
retail console has one; with it absent the ROM still runs every test (output only on
screen). No test of the ``base`` list touches 0x13FF0000 otherwise (its sources).

**Memory.** The ROM keeps its heap's end at 7 MiB (``src/memory_map.rs`` HEAP_END) and its
TLB tests map pages there, so it assumes 8 MiB of RDRAM: the runner uses the 8 MiB machine
row (an Expansion Pak; ``--memory 4`` for the default row, where the TLB tests read 0).

**Groups.** A test's group is its module under ``src/tests`` (``cart_memory``, ``cop1``,
``rsp``...) or that module's first submodule (``op_vector_arithmetic`` is
``rsp::op_vector_arithmetic``). The runner reads the pinned source's test list and each
test's ``name()`` and ``level()`` (``reference/src/nemu64-test`` at 9a8b9f7), so it
knows which ``Running`` line is which list entry. The ROM cannot skip tests, so a run
goes from the start until the last selected group's last test has finished
(``--groups``); every test before it runs too and is reported under its own group.

    python3 validation/run_nemu64.py --groups cart_memory rdram mi startup
    python3 validation/run_nemu64.py                       # the whole list (long)
    python3 validation/run_nemu64.py --list-groups
    python3 validation/run_nemu64.py --build timing            # the Timing-level build (M6)
    python3 validation/run_nemu64.py --build experimental_rdp  # base + filled triangles (M4c)

(The feature builds: ``BUILDS`` below and docs/validation.md "nemu64-test feature builds".)

Verdicts per group: tests run, tests with no failing value, and each failing line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

SOURCE = ROOT / "reference/src/nemu64-test"
SOURCE_COMMIT = "9a8b9f7d94ee2f6f57d7feed70c98c22cdc30e6c"

#: Levels the ``base`` build runs (src/tests/mod.rs ``run``: configuration::BASE).
BASE_LEVELS = {"BasicFunctionality", "RarelyUsed", "Weird", "RDPBasic", "RDPPrecise"}

#: The feature builds of the pinned source (decision 10's recipe with ``--features``; each
#: built unmodified in a scratch folder, kept git-ignored in reference/build, docs/
#: validation.md "nemu64-test feature builds"): ROM, SHA-256, the levels it runs, whether
#: its list has the experimental RDP tests appended.
BUILDS = {
    "base": ("nemu64-test-9a8b9f7.z64",
             "f76f8baec9f9a4bf114e778858d802786d8f6b03a949ff6e7cf59caee2005ffe",
             BASE_LEVELS, False),
    # cargo --no-default-features --features timing: the Timing level only (M6)
    "timing": ("nemu64-test-9a8b9f7-timing.z64",
               "b0ec03c03c13585e97e5d966df0e2ef8e7e4e2e28d8fdc173bfdcb6266a21d33",
               {"Timing"}, False),
    # cargo --no-default-features --features cycle: the Cycle level only (vr4300 rung 5)
    "cycle": ("nemu64-test-9a8b9f7-cycle.z64",
              "e4d66405d7c5129779e4de2f864664534ca4a3e51fbdc00860addcf34305917c",
              {"Cycle"}, False),
    # cargo --features experimental_rdp: the base list, then the filled-triangle tests
    "experimental_rdp": ("nemu64-test-9a8b9f7-base-experimental_rdp.z64",
                         "616f062323f62fda27c4b4b362c94c5afcba43cd881bbaa3f4b30f727e4000bd",
                         BASE_LEVELS, True),
}  # fmt: skip
BUILD = "base"
ROM = ROOT / "reference/build" / BUILDS["base"][0]
ROM_SHA256 = BUILDS["base"][1]


def select_build(name: str) -> None:
    global BUILD, ROM, ROM_SHA256
    BUILD = name
    ROM = ROOT / "reference/build" / BUILDS[name][0]
    ROM_SHA256 = BUILDS[name][1]

ISV_BASE = 0x13FF0000
ISV_SIZE = 0x10000
ISV_LEN_LOW = 0x13FF0016  # the low halfword of the length register at 0x13FF0014
ISV_BUF = 0x13FF0020


class ISViewer:
    """A test-host debug device on the PI bus (module notes): read16/write16."""

    def __init__(self) -> None:
        self.mem = bytearray(ISV_SIZE)
        self.text: list[str] = []
        self.changed = False

    def read16(self, address: int) -> int | None:
        offset = (address & ~1) - ISV_BASE
        if 0 <= offset < ISV_SIZE:
            return (self.mem[offset] << 8) | self.mem[offset + 1]
        return None

    def write16(self, address: int, value: int) -> bool:
        offset = (address & ~1) - ISV_BASE
        if not 0 <= offset < ISV_SIZE:
            return False
        self.mem[offset] = (value >> 8) & 0xFF
        self.mem[offset + 1] = value & 0xFF
        if address & ~1 == ISV_LEN_LOW:
            length = ((self.mem[0x14] << 24) | (self.mem[0x15] << 16) | value) & 0xFFFF
            start = ISV_BUF - ISV_BASE
            self.text.append(self.mem[start : start + length].decode("utf-8", "replace"))
            self.changed = True
        return True

    def output(self) -> str:
        return "".join(self.text)


# -- the pinned source's test list ---------------------------------------------------------


def _module_file(parts: list[str]) -> Path | None:
    base = SOURCE / "src/tests"
    for candidate in (base.joinpath(*parts).with_suffix(".rs"), base.joinpath(*parts, "mod.rs")):
        if candidate.exists():
            return candidate
    return None


def test_list() -> list[dict]:
    """The ``base`` build's list in order: path, group, subgroup, name, level, executed."""
    impls: dict[Path, dict[str, tuple[str, str]]] = {}
    for path in (SOURCE / "src/tests").rglob("*.rs"):
        text = path.read_text()
        table = {}
        for match in re.finditer(r"impl Test for (\w+) \{", text):
            body = text[match.end() : match.end() + 3000]
            name = re.search(r'fn name\(&self\) -> &str \{\s*"([^"]*)"', body)
            level = re.search(r"fn level\(&self\) -> Level \{\s*Level::(\w+)", body)
            table[match.group(1)] = (name.group(1), level.group(1))
        impls[path] = table
    listing = (SOURCE / "src/tests/testlist.rs").read_text()
    quick = listing[listing.index('#[cfg(feature = "quick")]') :]
    quick = quick[: quick.index('#[cfg(not(feature = "quick"))]')]
    levels, experimental = BUILDS[BUILD][2], BUILDS[BUILD][3]
    if experimental:  # append_experimental_rdp_tests: rdp::filled_triangle, in order
        block = listing[listing.index("fn append_experimental_rdp_tests") :]
        block = block[: block.index("\n}\n")]
        quick += "".join(
            f"Box::new(super::rdp::filled_triangle::{s} {{}})"
            for s in re.findall(r"Box::new\(\s*(\w+)\s*\{\s*\}", block)
        )
    tests = []
    for match in re.finditer(
        r"Box::new\(\s*super::([\w:]+)::(\w+)\s*(?:\{\s*\})?\s*,?\s*\)", quick
    ):
        parts = match.group(1).split("::")
        struct = match.group(2)
        found = None
        for depth in range(len(parts), 0, -1):  # a struct may live in a parent's file
            file = _module_file(parts[:depth])
            if file is not None and struct in impls.get(file, {}):
                found = impls[file][struct]
                break
        if found is None:  # re-exported from a child module (``pub use child::*``)
            directory = SOURCE / "src/tests" / Path(*parts)
            hits = [t[struct] for f, t in impls.items() if struct in t and directory in f.parents]
            if len(hits) == 1:
                found = hits[0]
        if found is None:
            raise SystemExit(f"run_nemu64: no Test impl for {match.group(1)}::{struct}")
        name, level = found
        tests.append(
            {
                "path": f"{match.group(1)}::{struct}",
                "group": parts[0],
                "subgroup": parts[1] if len(parts) > 1 else "",
                "name": name,
                "level": level,
                "executed": level in levels,
            }
        )
    return tests


def in_groups(test: dict, groups: set[str]) -> bool:
    return test["group"] in groups or test["subgroup"] in groups


# -- the run ------------------------------------------------------------------------------

RUNNING = re.compile(r"^Running (.*)\.\.\.$")


def parse(output: str, executed: list[dict]) -> tuple[list[tuple[dict, list[str]]], str]:
    """Pair each ``Running`` line with the list entry it is (in order), each with the
    failure lines printed while it ran; and the summary text after the last test."""
    results: list[tuple[dict, list[str]]] = []
    tail: list[str] = []
    for line in output.split("\n"):
        match = RUNNING.match(line)
        if match:
            index = len(results)
            if index >= len(executed):
                raise SystemExit(f"run_nemu64: more Running lines than tests: {line!r}")
            entry = executed[index]
            if entry["name"] != match.group(1):
                raise SystemExit(
                    f"run_nemu64: Running line {index} is {match.group(1)!r}, the list says "
                    f"{entry['name']!r} ({entry['path']})"
                )
            results.append((entry, []))
            tail = []
        elif line.startswith("Test '") and results:
            results[-1][1].append(line)
        elif line.strip():
            tail.append(line)
    return results, "\n".join(tail)


def run(
    groups: set[str] | None,
    limit: int,
    quiet_limit: int,
    progress: bool,
    save: Path | None,
    memory_mib: int = 8,
) -> dict:
    data = ROM.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if ROM_SHA256 is not None and digest != ROM_SHA256:
        raise SystemExit(f"run_nemu64: {ROM} has SHA-256 {digest}, expected {ROM_SHA256}")
    tests = test_list()
    executed = [t for t in tests if t["executed"]]
    if groups:
        unknown = groups - {t["group"] for t in tests} - {t["subgroup"] for t in tests}
        if unknown:
            raise SystemExit(f"run_nemu64: no such group: {sorted(unknown)}")
        selected = [i for i, t in enumerate(executed) if in_groups(t, groups)]
        last = selected[-1] if selected else -1
    else:
        last = len(executed) - 1

    from n64_python import Cartridge, N64
    from n64_python.machine import MachineRow

    machine = N64(MachineRow(memory_mib=memory_mib))
    machine.boot(Cartridge(data))
    isv = ISViewer()
    machine.board.pi.devices.insert(0, isv)
    started = time.time()
    seen_running = 0
    quiet = 0
    reason = "limit"
    step = 200_000
    while machine.instructions < limit:
        isv.changed = False
        try:
            why = machine.run(step)
        except Exception as error:  # a core or board gap (NotImplementedError ...)
            reason = f"error: {type(error).__name__}: {error} at pc {machine.cpu.pc:#x}"
            break
        if why == "frozen":
            reason = f"frozen: {machine.frozen}"
            break
        # retire a posted write whose time has come: the ROM's last text (its final
        # newline) is a PI write nothing else waits for
        machine.board.pi.update(machine.now())
        if isv.changed:
            quiet = 0
            out = isv.output()
            count = out.count("\nRunning ") + out.startswith("Running ")
            if count != seen_running:
                seen_running = count
                if save is not None:  # the raw text so far, kept if the run is killed
                    save.with_suffix(".txt").write_text(out)
                if progress:
                    name = executed[count - 1]["name"] if count <= len(executed) else "?"
                    print(
                        f"[{time.time() - started:7.0f}s {machine.instructions:>13,}] "
                        f"{count}/{len(executed)} {name}",
                        file=sys.stderr,
                        flush=True,
                    )
            if seen_running > last + 1:
                reason = "selected groups done"
                break
            if "Slowest tests:" in out and out.rstrip("\n") != out:
                tail = out[out.index("Slowest tests:") :]
                if "\n" in tail:
                    reason = "finished"
                    break
        else:
            quiet += step
            if quiet >= quiet_limit:
                reason = f"no output for {quiet:,} instructions"
                break
    machine.board.pi.update(1 << 62)  # retire a last posted write (the final text)
    output = isv.output()
    results, tail = parse(output, executed)
    if reason != "finished" and reason != "selected groups done" and results:
        results[-1][0]["unfinished"] = True
    return {
        "reason": reason,
        "instructions": machine.instructions,
        "seconds": round(time.time() - started, 1),
        "results": results,
        "tail": tail,
        "output": output,
        "selected_last": last,
        "executed": executed,
    }


def report(outcome: dict, groups: set[str] | None) -> int:
    results = outcome["results"]
    executed = outcome["executed"]
    finished_through = len(results) - (1 if results and results[-1][0].get("unfinished") else 0)
    if outcome["reason"] == "selected groups done":
        finished_through = len(results) - 1  # the last Running line's test only started
    per_group: dict[str, dict] = {}
    for index, (entry, failures) in enumerate(results[:finished_through]):
        for key in (entry["group"], entry["subgroup"]):
            if not key:
                continue
            row = per_group.setdefault(key, {"run": 0, "pass": 0, "failing": []})
            row["run"] += 1
            if failures:
                row["failing"].append((entry, failures))
            else:
                row["pass"] += 1
    totals: dict[str, int] = {}
    for entry in executed:
        for key in (entry["group"], entry["subgroup"]):
            if key:
                totals[key] = totals.get(key, 0) + 1
    print(
        f"nemu64-test {SOURCE_COMMIT[:7]} (SHA-256 {ROM_SHA256[:8]}...): {outcome['reason']} "
        f"after {outcome['instructions']:,} instructions, {outcome['seconds']} s; "
        f"{finished_through} / {len(executed)} tests finished"
    )
    if results and results[-1][0].get("unfinished"):
        print(f"  stopped inside: {results[-1][0]['path']} ({results[-1][0]['name']!r})")
    show = sorted(groups) if groups else sorted({e["group"] for e in executed})
    worst = 0
    for key in show:
        row = per_group.get(key)
        if row is None:
            print(f"{key}: not reached (0 / {totals.get(key, 0)})")
            worst = 1
            continue
        state = "" if row["run"] == totals.get(key) else f" (of {totals.get(key)} in the list)"
        print(f"{key}: {row['pass']} / {row['run']} tests pass{state}")
        for entry, failures in row["failing"]:
            worst = 1
            print(f"  FAIL {entry['path']}:")
            for line in failures:
                print(f"    {line}")
    if outcome["tail"].strip():
        print("--- after the last test ---")
        print(outcome["tail"])
    return worst


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--groups", nargs="*", help="groups or rsp subgroups to report")
    parser.add_argument("--limit", type=int, default=20_000_000_000, help="instructions")
    parser.add_argument(
        "--quiet-limit", type=int, default=600_000_000, help="instructions with no output"
    )
    parser.add_argument(
        "--memory", type=int, choices=(4, 8), default=8, help="MiB of RDRAM (the machine row)"
    )
    parser.add_argument("--list-groups", action="store_true")
    parser.add_argument(
        "--build", choices=sorted(BUILDS), default="base", help="which feature build's ROM"
    )
    parser.add_argument("--progress", action="store_true", help="each test's start on stderr")
    parser.add_argument("--save", type=Path, help="write the raw ISViewer output and JSON here")
    args = parser.parse_args()
    select_build(args.build)
    if args.list_groups:
        counts: dict[str, list[int]] = {}
        for entry in test_list():
            for key in (entry["group"], entry["subgroup"]):
                if key:
                    row = counts.setdefault(key, [0, 0])
                    row[0] += 1
                    row[1] += entry["executed"]
        for key, (listed, executed) in sorted(counts.items()):
            print(f"{key:32} {executed:4} run in base / {listed:4} listed")
        return 0
    groups = set(args.groups) if args.groups else None
    outcome = run(groups, args.limit, args.quiet_limit, args.progress, args.save, args.memory)
    if args.save:
        args.save.with_suffix(".txt").write_text(outcome["output"])
        summary = {
            "reason": outcome["reason"],
            "instructions": outcome["instructions"],
            "seconds": outcome["seconds"],
            "tests": [
                {"path": e["path"], "name": e["name"], "failures": f} for e, f in outcome["results"]
            ],
        }
        args.save.with_suffix(".json").write_text(json.dumps(summary, indent=1))
    return report(outcome, groups)


if __name__ == "__main__":
    sys.exit(main())
