#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The libdragon test ROMs built by emu-tools-gpl ``tools/n64-testroms`` (0.1.0) through the
whole board: libdragon's own test suite, and two controller testers, each judged per sub-test.

    python3 validation/run_libdragon.py --python .venv-pypy/bin/python --out DIR \\
        [--case testrom_emu,testrom,n64_controller_test,n64_controller_test_pak,
                n64_controller_test_stick,mimi]
        [--ares] [--jobs 2] [--judge-only]

The ROMs are that tool's outputs, read in place from ``$EMU_TOOLS_GPL/tools/n64-testroms/
build/roms/`` and checked against the SHA-1s below (the tool's build repeats them; its
README). Each carries libdragon's open IPL3 (Unlicense; the two old programs its compat
build), so no Nintendo code is in them. Built from (licences checked 2026-12-12, sources.md):

| ROM | Program | What judges it |
| --- | --- | --- |
| ``testrom_emu`` | libdragon's test suite (``tests/``, e356bf3, Unlicense), its emulator build: the 5 tests its authors flag as too strict for emulators are skipped | its own verdicts: one ``**** Starting test: NAME`` line per test on the ISViewer, then ``SKIP``, ``ASSERTION FAILED`` (with its message) or nothing (a pass), then ``Passed: N out of M`` |
| ``testrom`` | the same suite's console build: those 5 run, and every test with a benchmark fails if its time is more than 5 % (10 % for I/O) from the authors' console's | as above, plus ``TIMING FAIL`` |
| ``n64_controller_test`` | Ryzee119/n64_controller_test (5cba2c2, MIT) on libdragon d310a6b | its three pages for a scripted pad (port 1, no pak), with page 2's pak read, random packet, write and read again: the screen against ares's for the same script, and its text read by eye; case ``n64_controller_test_pak`` runs it with a Controller Pak (board only); case ``n64_controller_test_stick`` holds ten stick positions on page 1, which prints the stick's two bytes (ares 0.3.0's stick) |
| ``mimi`` | wermipls/mimi (7dcf057, MIT) on libdragon 82cdc20 | its menu, live range, oscilloscope, help, about and a 1-sample range test for a scripted pad (stick centred): as above |

The ISViewer is the test host's device (``n64_python.isviewer``), fitted as for nemu64-test.
The controller testers' scripts are below (``SCRIPTS``): the contract's JSON Lines (emu-tools
``docs/contract.md``), port 1, button presses held a few fields; the board and ares each count
fields from their own start, so each picture of the board is matched to the nearest of ares's
pictures over the fields before it (``detectors.match_picture``). With ``--ares`` the runner
also runs the ares detector (emu-tools ``tools/ares`` 0.3.0: the ISViewer text since 0.2.0,
the stick since 0.3.0) on the same ROM and script, and prints its verdicts beside the board's. Every
ares value is OBSERVED (tier 5); the suite's verdicts are its authors' expectations from
their consoles (TEST ROM, verdicts not captured by us); a tester's screen is the program's
own report of what it read.

The child (``--child NAME``) runs the board under the interpreter given by ``--python``: it
writes ``DIR/NAME/field-NNNNN.png`` at the script's picture fields, ``isviewer.txt`` and
``board.json`` (fields, instructions, seconds, how the run ended). The parent needs numpy and
Pillow only with ``--ares`` (system CPython). ``--judge-only`` judges what is already in
``--out`` (the board's folders and ``NAME/ares``) and runs nothing. A screen passes when no
dot more than 4 levels from ares's lies away from an edge (``off_edge``). Results:
docs/status.md, "The libdragon test ROMs".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CPUS  # noqa: E402  (also puts the board's src on the path)

TOOL = "tools/n64-testroms/build/roms"
ROMS = {  # name -> SHA-1 of n64-testroms 0.1.0's output (its README, "ROMs")
    "testrom_emu": "9e9374dbbc0fe13bb06d4d2cb021e5ae71b58b0f",
    "testrom": "080fac06d6f1c44cf07b6b81d9368a23e6f99fc3",
    "n64_controller_test": "7fc23e99d6609970bdac8c62758c900f529e13eb",
    "mimi": "fbbcddd1dea19ae7132a14cbfdaf0b7b1459167f",
}
SUITE_FIELDS = 3000  # the suite ends before this (ares: field ~600 and ~900; the board ~1100)


def press(frame: int, *buttons: str, hold: int = 6) -> list[dict]:
    """Buttons held for ``hold`` fields from ``frame``, then released."""
    return [{"frame": frame, "port": 1, "buttons": list(buttons)},
            {"frame": frame + hold, "port": 1, "buttons": []}]  # fmt: skip


# n64_controller_test: pages change on Z held with Left/Right newly pressed (Z+A/B is
# rumble); on page 2 Up/Down move the cursor over READ, RANDOM and WRITE, Start reads (or
# writes) 32-byte blocks of the pak at the address shown, A on RANDOM fills the write
# packet from rand(). Its picture fields below.
CONTROLLER_RECORDS = [
    {"frame": 120, "port": 1, "buttons": ["a", "start", "up", "l", "c-right"]},
    {"frame": 180, "port": 1, "buttons": []},
    *press(200, "z", "right"), *press(240, "start"),
    *press(280, "down"), *press(295, "a"), *press(310, "down"), *press(325, "start"),
    *press(370, "up"), *press(385, "up"), *press(400, "start"),
    *press(440, "z", "right"),
]  # fmt: skip
CONTROLLER_PICTURES = {
    110: "page 1, idle: port 1 present, ports 2-4 absent, its pak named, stick 0/0",
    170: "page 1, A Start Up L C-Right held: their bits set, the others clear",
    230: "page 2 (the pak's raw memory), before any access",
    270: "page 2, Start on READ 0x0000",
    360: "page 2, a random packet written at 0x0000 (Start on WRITE)",
    430: "page 2, READ 0x0000 again (with a pak: the packet written)",
    490: "page 3 (Transfer Pak)",
}

#: stick bytes (x, y) for n64_controller_test_stick: the extremes ares's pad reaches on each
#: axis, its gate's diagonal corners, small values, mixed signs
STICK_POSITIONS = ((85, 0), (-85, 0), (0, 85), (0, -85), (69, 69), (-69, -69), (1, -1),
                   (-37, 52), (60, -20), (12, 3))  # fmt: skip

# case -> (ROM, fields, the script's records, {picture field: sub-test}, the pak in port 1)
SCRIPTS: dict[str, tuple[str, int, list[dict], dict[int, str], str | None]] = {
    "n64_controller_test": ("n64_controller_test", 510, CONTROLLER_RECORDS,
                            CONTROLLER_PICTURES, None),  # fmt: skip
    # The same with a Controller Pak in port 1 (all zeros: a blank pak's contents are not
    # documented, HYPOTHESIS): board only, ares's pad has no pak. Judged by the program's
    # own text: READ OK, WRITE OK and the packet read back as written.
    "n64_controller_test_pak": ("n64_controller_test", 510, CONTROLLER_RECORDS,
                                CONTROLLER_PICTURES, "controller"),  # fmt: skip
    # The stick (2026-12-19): page 1 prints the two stick bytes as numbers and plots the
    # point. Each position held 20 fields; every one inside ares's pad's gate (emu-tools
    # tools/ares README, "Input"), so ares reports the same bytes and the screens must agree.
    "n64_controller_test_stick": ("n64_controller_test", 300,
                                  [{"frame": 100 + 20 * k, "port": 1, "buttons": [],
                                    "stick": list(s)} for k, s in enumerate(STICK_POSITIONS)],
                                  {119 + 20 * k: f"page 1, stick {s[0]}/{s[1]}"
                                   for k, s in enumerate(STICK_POSITIONS)},
                                  None),  # fmt: skip
    # The menu takes a newly pressed button; mimi's live and oscilloscope screens leave on
    # Start; help and about on A, B or Start; help's pages turn on Right.
    "mimi": (
        "mimi", 1040,
        [*press(120, "down"), *press(135, "down"), *press(150, "down"), *press(165, "down"),
         *press(180, "a"), *press(250, "start"),
         *press(270, "down"), *press(285, "a"), *press(355, "start"),
         *press(375, "down"), *press(390, "a"), *press(450, "right"), *press(510, "b"),
         *press(530, "down"), *press(545, "a"), *press(610, "b"),
         *[r for k in range(7) for r in press(630 + 15 * k, "up")], *press(740, "a"),
         *[r for k in range(9) for r in press(800 + 20 * k, "a")]],
        {110: "main menu", 240: "live range display, stick centred",
         345: "oscilloscope display, stick centred", 440: "help, page 1",
         500: "help, page 2", 600: "about", 790: "range test: hold Neutral and press A",
         1020: "range test result (1 sample, every angle at the centre)"},
        None,
    ),  # fmt: skip
}
SUITES = ("testrom_emu", "testrom")
CASES = (*SUITES, *SCRIPTS)


def case_of(name: str) -> tuple[str, int, list[dict], dict[int, str], str | None]:
    return SCRIPTS.get(name, (name, SUITE_FIELDS, [], {}, None))

START = re.compile(r"^\*\*\*\* Starting test: (\S+)$", re.M)


def rom_path(name: str) -> Path:
    root = os.environ.get("EMU_TOOLS_GPL")
    if not root:
        print("set EMU_TOOLS_GPL (a checkout of emu-tools-gpl)", file=sys.stderr)
        raise SystemExit(3)
    path = Path(root) / TOOL / f"{name}.z64"
    if not path.is_file():
        print(f"{path} not built: python3 -I $EMU_TOOLS_GPL/tools/n64-testroms/build.py",
              file=sys.stderr)  # fmt: skip
        raise SystemExit(3)
    digest = hashlib.sha1(path.read_bytes()).hexdigest()
    if digest != ROMS[name]:
        print(f"{path}: SHA-1 {digest}, expected {ROMS[name]}", file=sys.stderr)
        raise SystemExit(3)
    return path


def suite_verdicts(text: str) -> tuple[dict[str, tuple[str, str]], str | None]:
    """The suite's per-test verdicts from its ISViewer text: name -> (PASS, FAIL, TIMING
    FAIL, SKIP or NOT RUN, first line of the failure), and its ``Passed:`` line."""
    verdicts: dict[str, tuple[str, str]] = {}
    marks = list(START.finditer(text))
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[mark.end() : end]
        last = i + 1 == len(marks)
        if "ASSERTION FAILED" in body:
            lines = [x for x in body.strip().splitlines() if x.strip()]
            verdicts[mark.group(1)] = ("FAIL", " / ".join(lines[:4]))
        elif re.search(r"^TIMING FAIL$", body, re.M):
            verdicts[mark.group(1)] = ("TIMING FAIL", "")
        elif re.search(r"^SKIP$", body, re.M):
            verdicts[mark.group(1)] = ("SKIP", "")
        elif last and "Passed:" not in body:
            verdicts[mark.group(1)] = ("NOT FINISHED", body.strip()[-200:])
        else:
            verdicts[mark.group(1)] = ("PASS", "")
    summary = re.search(r"Passed: \d+ out of \d+ \(\d+ skipped\)", text)
    return verdicts, summary.group(0) if summary else None


def child(name: str, out: Path) -> int:
    """The board's run (under the board's interpreter)."""
    from n64_python import Cartridge, N64
    from n64_python.framebuffer import write_png
    from n64_python.isviewer import ISViewer
    from n64_python.joybus import Controller, ControllerPak

    from run_cart import apply, pad_state

    rom, fields, records, pictures, pak = case_of(name)
    script = sorted(((r["frame"], pad_state(r)) for r in records), key=lambda r: r[0])
    out.mkdir(parents=True, exist_ok=True)
    machine = N64()
    machine.boot(Cartridge(rom_path(rom).read_bytes()))
    isv = ISViewer()
    machine.board.pi.devices.insert(0, isv)
    pad = Controller(ControllerPak() if pak == "controller" else None)
    machine.plug(0, pad)
    vi = machine.board.vi
    vi.render = True
    start, seen, ended = time.time(), -1, "fields"
    while vi.frames < fields:
        while script and script[0][0] <= vi.frames:
            apply(pad, script.pop(0)[1])
        why = machine.run(2_000_000, until=lambda m: vi.frames > seen, every=256)
        machine.board.pi.update(machine.now())  # retire the ISViewer's last posted write
        if why == "frozen":
            ended = f"frozen: {machine.frozen} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
            break
        if vi.frames == seen:
            continue
        seen = vi.frames
        picture = vi.last_picture
        if seen in pictures and picture and picture[0]:
            write_png(str(out / f"field-{seen:05d}.png"), *picture)
        if seen % 60 == 0:
            (out / "isviewer.txt").write_text(isv.output())
            print(f"{name} field {seen}: {machine.instructions:,} instructions,"
                  f" {time.time() - start:.0f} s", flush=True)  # fmt: skip
        if not pictures and "Passed:" in isv.output():
            ended = "suite finished"
            break
    (out / "isviewer.txt").write_text(isv.output())
    report = {"case": name, "rom": rom, "sha1": ROMS[rom], "pak": pak, "fields": vi.frames,
              "ended": ended,
              "instructions": machine.instructions, "seconds": round(time.time() - start)}  # fmt: skip
    (out / "board.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report))
    return 0


def run_ares(name: str, out: Path) -> Path | None:
    import detectors

    rom, fields, records, pictures, pak = case_of(name)
    if pak is not None:
        return None  # ares's pad has no pak (its tool's README, "Input")
    out.mkdir(parents=True, exist_ok=True)
    extra = ["--isviewer-out"]
    if records:
        script = out / "input.jsonl"
        script.write_text("".join(json.dumps(r) + "\n" for r in records))
        extra += ["--input", str(script)]
    window = sorted({f for p in pictures for f in range(max(1, p - 40), p + 1)})
    return detectors.run("ares", out / "ares", rom=rom_path(rom), frames=fields,
                         frames_at=window, audio=False, extra=extra)  # fmt: skip


def judge_suite(name: str, board: Path, ares: Path | None) -> int:
    ours, summary = suite_verdicts((board / "isviewer.txt").read_text())
    theirs, their_summary = ({}, None)
    if ares is not None:
        theirs, their_summary = suite_verdicts((ares / "isviewer.txt").read_text())
    print(f"{name}: board {summary or 'did not finish'}"
          + (f"; ares {their_summary}" if ares is not None else ""))  # fmt: skip
    worst = 0
    for test, (verdict, detail) in ours.items():
        other = theirs.get(test, ("-", ""))[0] if ares is not None else ""
        if verdict != "PASS" or (other and other != "PASS"):
            print(f"  {test:44} board {verdict:12} {('ares ' + other) if other else ''}")
            if detail:
                print(f"      {detail}")
        worst |= verdict in ("FAIL", "TIMING FAIL", "NOT FINISHED")
    return worst


def judge_screens(name: str, board: Path, ares: Path | None) -> int:
    import detectors

    pictures = SCRIPTS[name][3]
    shots = detectors.load(ares) if ares is not None else None
    worst = 0
    for field, what in sorted(pictures.items()):
        path = board / f"field-{field:05d}.png"
        if not path.is_file():
            print(f"  {name} field {field} ({what}): no picture")
            worst = 1
            continue
        line = f"  {name} field {field} ({what}): {path}"
        if shots is not None:
            window = {f: p for f, p in shots.pictures.items() if field - 40 <= f <= field}
            match = detectors.match_picture(detectors.read_rgb(path), window, key=name)
            if match is None:
                line += "; no ares picture to match"
                worst = 1
            else:
                inside = off_edge(detectors.read_rgb(path), detectors.read_rgb(window[match.frame]),
                                  match.dx, match.dy)  # fmt: skip
                line += (f"; ares frame {match.frame}: {match.classes()}; {inside:,} of the"
                         f" dots more than {detectors.SMALL} off lie away from an edge")  # fmt: skip
                worst |= inside != 0
        print(line)
    return worst


def off_edge(ours, theirs, dx: int, dy: int) -> int:
    """Dots more than detectors.SMALL levels apart that are not next to an edge of our
    picture (a step of more than 24 levels to a neighbour, widened by one dot each way).
    ares's paraLLEl-RDP scan-out softens the edges of a 320-dot picture shown 640 wide
    (text and lines come out 243-245 for 248, 2 for 0), so differences there are its
    filter, not content; anything away from an edge is a difference in what was drawn."""
    import numpy as np

    a = ours.astype(np.int16)
    h, w = a.shape[:2]
    y0, x0 = max(0, -dy), max(0, -dx)
    b = theirs.astype(np.int16)[y0 + dy : h + dy, x0 + dx : w + dx]
    a = a[y0 : y0 + b.shape[0], x0 : x0 + b.shape[1]]
    differs = np.abs(a - b).max(axis=-1) > 4
    step = np.zeros(differs.shape, bool)
    step[:, 1:] |= np.abs(a[:, 1:] - a[:, :-1]).max(axis=-1) > 24
    step[1:, :] |= np.abs(a[1:] - a[:-1]).max(axis=-1) > 24
    edge = step.copy()
    edge[:, :-1] |= step[:, 1:]
    edge[:, 1:] |= step[:, :-1]
    edge[:-1, :] |= step[1:, :]
    edge[1:, :] |= step[:-1, :]
    return int((differs & ~edge).sum())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--child")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", default=",".join(CASES), help="cases, comma-separated")
    parser.add_argument("--ares", action="store_true", help="also run the ares detector")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--judge-only", action="store_true",
                        help="judge the outputs already in --out; run nothing")  # fmt: skip
    args = parser.parse_args()
    if args.child:
        return child(args.child, args.out / args.child)
    names = [n for n in args.case.split(",") if n]
    unknown = set(names) - set(CASES)
    if unknown:
        parser.error(f"no such case: {sorted(unknown)} (known: {', '.join(CASES)})")
    for name in names:
        rom_path(case_of(name)[0])
    env = dict(os.environ, PYPY_GC_NURSERY="1M")
    children = []
    for name in [] if args.judge_only else names:  # at most --jobs board runs at once
        while len([c for c in children if c.poll() is None]) >= args.jobs:
            time.sleep(5)
        (args.out / name).mkdir(parents=True, exist_ok=True)
        log = (args.out / f"{name}.log").open("w")
        command = ["nice", "taskset", "-c", CPUS, args.python, __file__, "--child", name,
                   "--out", str(args.out)]  # fmt: skip
        children.append(subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env))
    for c in children:
        c.wait()
    worst = 0
    for name in names:
        board = args.out / name
        ares = None
        if args.ares and case_of(name)[4] is None:
            ares = args.out / name / "ares" if args.judge_only else run_ares(name, args.out / name)
        if not (board / "board.json").is_file():
            print(f"{name}: the board's run did not finish (see {args.out / name}.log)")
            worst = 1
            continue
        report = json.loads((board / "board.json").read_text())
        print(f"{name}: {report['fields']} fields, {report['instructions']:,} instructions,"
              f" {report['seconds']} s, ended: {report['ended']}")  # fmt: skip
        judge = judge_screens if name in SCRIPTS else judge_suite
        worst |= judge(name, board, ares)
    return worst


if __name__ == "__main__":
    sys.exit(main())
