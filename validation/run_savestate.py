#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Save states through the whole board (R3, docs/savestate.md): each case runs unbroken and
is saved at its save points (``savestate.save``, which only reads the machine); each state
is loaded into a freshly wired console with blank devices (``N64()``, the cartridge
inserted, blank devices of the same kinds plugged; ``savestate.load``); both run on, and
must be identical: the whole state at the compare point byte for byte (every census field
of every part), and for the cases counted in fields the timeline of fields too (the field's
number, the CPU's time, the instruction count, the CRC-32 of the picture).

    python3 validation/run_savestate.py --python .venv-pypy/bin/python          # the test ROMs
    python3 validation/run_savestate.py --python .venv-pypy/bin/python --carts  # + NO_INTRO_DIR
    python3 validation/run_savestate.py --one dillon/basic.z64                  # one, here
    python3 validation/run_savestate.py ... --write DIR   # keep the states (cross-tier gate)
    python3 validation/run_savestate.py ... --check DIR   # load and check another run's states

Cases (``--list``): Dillon's 26 with no device, Dillon's basic.z64 with every device kind
fitted (two controllers, a Controller Pak and a Rumble Pak, EEPROM 4K and the RTC on
channel 4, FlashRAM, the test host's ISViewer); krom's RDPTest CPU and RSP, RSPTest XBUS
and two vector-unit programs; SaveTest-N64 with each save type (counted in fields); with
``--carts``, commercial cartridges read in place from ``NO_INTRO_DIR`` (never copied),
counted in fields.

Save points of the instruction-counted cases: ``instruction_case``. The cases counted in
fields save at one field and compare at a later one.
"""

from __future__ import annotations

import argparse
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, dillon_dir, parallel  # noqa: E402

KROM = ROOT / "reference/src/krom-n64"
SAVETEST = ROOT / "reference/src/SaveTest-N64/savetest.z64"
EVERY_DEVICE = "pad+cpak,pad+rumble,eeprom4,rtc,flash,isviewer"

#: commercial cases: (No-Intro name, devices, save at field, end at field)
CARTS = (
    ("Super Mario 64 (USA)", "pad,eeprom4", 60, 90),
    ("Star Fox 64 (USA)", "pad+rumble,eeprom4", 60, 90),
)


def cases(carts: bool) -> list[str]:
    names = [f"dillon/{p.name}" for p in sorted(dillon_dir().glob("*.z64"))]
    names.append("dillon-devices/basic.z64")
    names += [
        "krom/RDPTest/CPU/RDPTestCPU.N64",
        "krom/RDPTest/RSP/RDPTestRSP.N64",
        "krom/RSPTest/XBUS/RSPXBUSRDP.N64",
        "krom/RSPTest/CP2/LOADSTORE/LTV/RSPCP2LTV.N64",
        "krom/RSPTest/CP2/VMULF/RSPCP2VMULF.N64",
    ]
    names += [f"savetest/{kind}" for kind in ("none", "eeprom4", "eeprom16", "sram", "flash")]
    if carts:
        names += [f"cart/{name}" for name, *_ in CARTS]
    return names


# -- wiring -----------------------------------------------------------------------------------


def wire(machine, spec: str) -> None:
    """Plug blank devices as ``spec`` lists them (comma separated): ``pad`` a controller in
    the next port (``pad+cpak``, ``pad+rumble`` with that pak), ``eeprom4``, ``eeprom16``,
    ``rtc`` (channel 4), ``sram``, ``flash`` (PI domain 2), ``isviewer`` (the test host's
    device)."""
    from n64_python.isviewer import ISViewer
    from n64_python.joybus import Controller, ControllerPak, Eeprom, Rtc, RumblePak
    from n64_python.saves import FlashRam, Sram

    port = 0
    eeprom = rtc = sram = flash = None
    host = []
    for item in filter(None, spec.split(",")):
        if item.startswith("pad"):
            pak = {"pad": None, "pad+cpak": ControllerPak, "pad+rumble": RumblePak}[item]
            machine.plug(port, Controller(pak() if pak else None))
            port += 1
        elif item in ("eeprom4", "eeprom16"):
            eeprom = Eeprom(4 if item == "eeprom4" else 16)
        elif item == "rtc":
            rtc = Rtc()
        elif item == "sram":
            sram = Sram()
        elif item == "flash":
            flash = FlashRam()
        elif item == "isviewer":
            host.append(ISViewer())
        else:
            raise SystemExit(f"device {item}?")
    machine.fit_saves(eeprom=eeprom, rtc=rtc, sram=sram, flash=flash)
    machine.board.pi.devices.extend(host)


# -- the cases --------------------------------------------------------------------------------


class Case:
    """How a case boots and how far it runs: ``done(machine)`` ends a run counted in
    instructions; ``fields`` (save, end) counts in VI fields instead."""

    def __init__(self, rom: bytes, devices: str, done=None, fields=None, render=False):
        self.rom = rom
        self.devices = devices
        self.done = done
        self.fields = fields
        self.render = render


def dillon_done(rom: bytes):
    """run_dillon.py's verdict: from the entry point (the runner runs there first), r30
    set to 0, then non-zero."""
    state = {"zero": False}

    def done(m) -> bool:
        r30 = m.cpu.gpr[30]
        if not state["zero"]:
            state["zero"] = r30 == 0
            return False
        return r30 != 0

    return done


def krom_done(rom: bytes, xbus: bool):
    from run_krom import final_loop

    entry = int.from_bytes(rom[8:12], "big")
    loop = final_loop(rom, entry)

    def done(m) -> bool:
        if (m.cpu.pc & 0xFFFFFFFF) != loop:
            return False
        return not xbus or (m.board.sp.status & 3) == 3

    return done


def make_case(name: str) -> Case:
    family, rel = name.split("/", 1)
    if family in ("dillon", "dillon-devices"):
        rom = (dillon_dir() / rel).read_bytes()
        devices = EVERY_DEVICE if family == "dillon-devices" else ""
        return Case(rom, devices, done=lambda: dillon_done(rom))
    if family == "krom":
        rom = (KROM / rel).read_bytes()
        return Case(rom, "", done=lambda: krom_done(rom, "XBUS" in rel), render=True)
    if family == "savetest":
        devices = {"none": "", "eeprom4": "eeprom4", "eeprom16": "eeprom16", "sram": "sram",
                   "flash": "flash"}[rel]  # fmt: skip
        return Case(SAVETEST.read_bytes(), "pad+cpak," + devices, fields=(30, 45), render=True)
    if family == "cart":
        from run_cart import read_rom

        _, devices, save_at, end = next(c for c in CARTS if c[0] == rel)
        return Case(read_rom(rel), devices, fields=(save_at, end), render=True)
    raise SystemExit(f"case {name}?")


def timeline_entry(m) -> tuple:
    picture = m.board.vi.last_picture
    crc = zlib.crc32(b"".join(picture[2])) if picture else 0
    return (m.board.vi.frames, m.cpu.time, m.instructions, crc)


def in_flight(m) -> str:
    """What was under way when the state was taken (for the report)."""
    from n64_python.sp import STATUS_HALTED

    b = m.board
    busy = [
        name
        for name, on in (
            ("RSP running", not b.sp.status & STATUS_HALTED),
            ("RDP SYNC_FULL due", bool(b.rdp.syncs)),
            ("PI DMA", bool(b.pi.dma_until)),
            ("SI transfer", b.si.pending is not None),
            ("AI playing", b.ai.playing is not None),
            ("VI on", b.vi.on),
        )
        if on
    ]
    return ", ".join(busy) or "idle"


def run_fields(m, until_field: int, timeline: list | None, watch=None, stops=None) -> str:
    """Run to ``until_field`` fields. ``watch(m)`` is asked every 256 instructions and stops
    the run when true; ``stops`` (a set of instruction counts) stops it exactly there; after
    every stop ``watch(m, stopped=True)`` acts. States are taken only after ``run`` returns:
    inside an ``until`` callback ``N64.instructions`` has not yet counted the call's
    instructions (machine.py adds them when ``run`` returns), so a state taken there would
    record a stale count."""
    vi = m.board.vi
    while vi.frames < until_field:
        seen = vi.frames

        def until(m) -> bool:
            return vi.frames > seen or (watch is not None and watch(m))

        limit = 4_000_000
        if stops:
            limit = min(limit, min(stops) - m.instructions)
            assert m.instructions % 256 == 0 and limit % 256 == 0  # one grid (WINDOW)
        coarse = limit - limit % 256
        why = m.run(coarse, until=until, every=256) if coarse else "limit"
        if why == "limit" and limit % 256:
            why = m.run(limit % 256, until=until)
        if why == "frozen":
            return f"frozen {m.frozen}"
        if watch is not None:
            watch(m, stopped=True)
        if timeline is not None and vi.frames > seen:
            timeline.append(timeline_entry(m))
    return "ok"


#: instructions a state saved at an extra point runs on before comparing: a multiple of 256,
#: so the field-counted runs, which look every 256 instructions from 0, keep one grid
#: whether or not they stop at the extra points (the loaded run never does)
WINDOW = 1 << 21


def instruction_case(name: str, case: Case, unbroken, fresh, start: float) -> str:
    """Save points: a quarter, half and three quarters through the boot (the IPL3: PI DMA,
    SI and RDRAM set-up in flight), half way through the program (which runs on to the
    end, T + 20,000), and the first instruction after the entry point at which each kind of
    work is under way (``in_flight``). Each extra point runs ``WINDOW`` instructions past its
    save (or to the end) and is compared there with the unbroken run."""
    from n64_python import savestate

    m = unbroken()
    entry = int.from_bytes(case.rom[8:12], "big")
    why = m.run(100_000_000, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == entry)
    if why != "until":
        return f"{name} FAIL the unbroken run to the entry point: {why} {m.frozen or ''}"
    at_entry = m.instructions
    after: dict[str, int] = {}
    done = case.done()

    steps = [at_entry]  # the true count: N64.instructions lags inside run (run_fields)

    def watch(m) -> bool:
        steps[0] += 1
        for kind in in_flight(m).split(", "):
            if kind != "idle":
                after.setdefault(kind, steps[0])
        return done(m)

    why = m.run(400_000_000, until=watch)
    if why != "until":
        return f"{name} FAIL the unbroken run: {why} {m.frozen or ''}"
    assert steps[0] == m.instructions, (steps[0], m.instructions)
    total = m.instructions + 20_000
    main = at_entry + (m.instructions - at_entry) // 2
    points = {main: total}
    for fraction in (4, 2, 4 / 3):
        p = int(at_entry / fraction)
        points.setdefault(p, min(total, p + WINDOW))
    for kind, p in after.items():
        points.setdefault(p, min(total, p + WINDOW))
    # the unbroken run: a state at every save point, the whole state at every compare point
    events = sorted({(p, 0) for p in points} | {(q, 1) for q in points.values()})
    m = unbroken()
    saved, reference, flights = {}, {}, {}
    for at, what in events:
        m.run(at - m.instructions)
        if what == 0:
            saved[at] = savestate.save(m)
            flights[at] = in_flight(m)
        else:
            reference[at] = savestate.save(m)
    problems = savestate.census_problems(m)
    if problems:
        return f"{name} FAIL census: {problems[:3]}"
    write_states(name, case, [(p, q, saved[p], reference[q]) for p, q in sorted(points.items())])
    bad = []
    for p, q in sorted(points.items()):
        loaded = fresh()
        savestate.load(loaded, saved[p])
        loaded.run(q - loaded.instructions)
        if savestate.save(loaded) != reference[q]:
            bad.append(f"{p:,} [{flights[p]}]")
    covered = sorted({k for p in points for k in flights[p].split(", ")} - {"idle"})
    size = len(saved[main])
    return (
        f"{name} {'PASS' if not bad else 'FAIL'} {len(points) - len(bad)} / {len(points)}"
        f" save points identical (entry {at_entry:,}, end {total:,}; the program's half way"
        f" at {main:,} [{flights[main]}] run to the end){'; DIFFER: ' + ', '.join(bad) if bad else ''};"
        f" in flight at some point: {', '.join(covered) or 'nothing'}; state {size:,} bytes"
        f" ({time.time() - start:.0f} s)"
    )


WRITE: Path | None = None  # --write DIR


def case_dir(root: Path, name: str) -> Path:
    return root / name.replace("/", "__").replace(" ", "_")


def write_states(name: str, case: Case, pairs: list) -> None:
    """With ``--write DIR``: the cross-tier gate's files (docs/savestate.md, "The cross-tier
    gate"). ``DIR/<case>/manifest.json`` names the case, its ROM's CRC-32, the devices to
    wire (``wire``'s spec) and each pair: a state saved after ``save_at`` instructions
    (``save-<save_at>.n64state``) and the whole state after ``compare_at`` instructions of
    the unbroken run (``at-<compare_at>.n64state``)."""
    if WRITE is None:
        return
    import json

    out = case_dir(WRITE, name)
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for p, q, save_bytes, at_bytes in pairs:
        (out / f"save-{p}.n64state").write_bytes(save_bytes)
        (out / f"at-{q}.n64state").write_bytes(at_bytes)
        entries.append({"save_at": p, "compare_at": q, "save": f"save-{p}.n64state",
                        "compare": f"at-{q}.n64state"})  # fmt: skip
    manifest = {"case": name, "rom_crc32": f"{zlib.crc32(case.rom):08x}",
                "devices": case.devices, "pairs": entries}  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


def check(root: Path, name: str) -> str:
    """With ``--check DIR``: every pair of ``DIR/<case>`` (written by either tier): the saved
    state loaded into a freshly wired console with blank devices, run to ``compare_at``, and
    its whole state byte for byte the file's."""
    import json

    from n64_python import Cartridge, N64
    from n64_python import savestate

    folder = case_dir(root, name)
    manifest = json.loads((folder / "manifest.json").read_text())
    case = make_case(name)
    if f"{zlib.crc32(case.rom):08x}" != manifest["rom_crc32"]:
        return f"{name} FAIL another ROM than the manifest's"
    cart = Cartridge(case.rom)
    bad = []
    for pair in manifest["pairs"]:
        m = N64()
        m.insert(cart)
        wire(m, manifest["devices"])
        savestate.load(m, (folder / pair["save"]).read_bytes())
        m.run(pair["compare_at"] - m.instructions)
        if savestate.save(m) != (folder / pair["compare"]).read_bytes():
            bad.append(str(pair["save_at"]))
    pairs = len(manifest["pairs"])
    verdict = "PASS" if not bad else "FAIL"
    return f"{name} {verdict} {pairs - len(bad)} / {pairs} pairs identical" + (
        f"; DIFFER at {', '.join(bad)}" if bad else ""
    )


def one(name: str) -> str:
    from n64_python import Cartridge, N64
    from n64_python import savestate

    case = make_case(name)
    cart = Cartridge(case.rom)
    start = time.time()

    def unbroken():
        m = N64()
        m.boot(cart)
        wire(m, case.devices)
        m.board.vi.render = case.render
        return m

    def fresh():
        m = N64()
        m.insert(cart)
        wire(m, case.devices)
        return m

    if case.fields is None:
        return instruction_case(name, case, unbroken, fresh, start)
    save_at, end = case.fields
    m = unbroken()
    why = run_fields(m, save_at, None)
    if why != "ok":
        return f"{name} FAIL the unbroken run: {why}"
    t = time.time()
    data = savestate.save(m)
    saved_ms = 1000 * (time.time() - t)
    flight = in_flight(m)
    at_save = m.instructions
    # extra save points on the way: the first moment (on the 256-instruction grid) each kind
    # of work is under way, compared WINDOW instructions later (``extra``: p -> [state,
    # its flight, q, the state at q, p])
    extra: dict[int, list] = {}
    kinds_seen: set[str] = set()
    stops: set[int] = set()

    def new_kinds(m) -> set:
        return set(in_flight(m).split(", ")) - kinds_seen - {"idle", "VI on"}

    def watch(m, stopped: bool = False) -> bool:
        if not stopped:
            return bool(new_kinds(m))
        now = m.instructions
        if now in stops:
            stops.discard(now)
            for entry in extra.values():
                if entry[2] is None and entry[4] + WINDOW == now:
                    entry[2], entry[3] = now, savestate.save(m)
        new = new_kinds(m)
        if new and now not in extra:
            kinds_seen.update(new)
            extra[now] = [savestate.save(m), in_flight(m), None, None, now]
            stops.add(now + WINDOW)
        return False

    timelines = ([], [])
    run_fields(m, end, timelines[0], watch, stops)
    extra = {p: e for p, e in extra.items() if e[2] is not None}
    write_states(name, case, [(at_save, m.instructions, data, savestate.save(m))]
                 + [(p, e[2], e[0], e[3]) for p, e in sorted(extra.items())])  # fmt: skip
    t = time.time()
    loaded = fresh()
    savestate.load(loaded, data)
    loaded_ms = 1000 * (time.time() - t)
    run_fields(loaded, end, timelines[1])
    where = f"field {save_at} of {end} (instruction {m.instructions:,} at the end)"
    problems = savestate.census_problems(m)
    if problems:
        return f"{name} FAIL census: {problems[:3]}"
    same_state = savestate.save(m) == savestate.save(loaded)
    same_timeline = timelines[0] == timelines[1]
    ok = same_state and same_timeline and m.instructions == loaded.instructions
    bad = []
    for p, (state, kinds, q, at_q, _) in sorted(extra.items()):
        other = fresh()
        savestate.load(other, state)
        other.run(q - other.instructions)
        if savestate.save(other) != at_q:
            bad.append(f"{p:,} [{kinds}]")
    ok = ok and not bad
    extras = "; ".join(f"{p:,} [{e[1]}]" for p, e in sorted(extra.items())) or "none"
    return (
        f"{name} {'PASS' if ok else 'FAIL'} saved at {where} [{flight}]: end state"
        f" {'identical' if same_state else 'DIFFERS'}, timeline of {len(timelines[0])} fields"
        f" {'identical' if same_timeline else 'DIFFERS'}; {len(extra) - len(bad)} / {len(extra)}"
        f" extra save points identical ({extras}){'; DIFFER: ' + ', '.join(bad) if bad else ''};"
        f" state {len(data):,} bytes, save {saved_ms:.0f} ms, load {loaded_ms:.0f} ms"
        f" ({time.time() - start:.0f} s)"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--only", nargs="*", help="these cases (names as --list prints)")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--carts", action="store_true", help="add the NO_INTRO_DIR cartridges")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--write", type=Path, help="keep the states for the cross-tier gate")
    parser.add_argument("--check", type=Path, help="check states another run (or tier) wrote")
    args = parser.parse_args()
    global WRITE
    WRITE = args.write
    if args.one:
        print(check(args.check, args.one) if args.check else one(args.one), flush=True)
        return 0
    names = args.only or cases(args.carts)
    if args.check and not args.only:
        names = [n for n in names if (case_dir(args.check, n) / "manifest.json").is_file()]
    if args.list:
        print("\n".join(names))
        return 0
    extra = (["--write", str(args.write)] if args.write else []) + (
        ["--check", str(args.check)] if args.check else []
    )
    argv = [[args.python, __file__, "--one", name, *extra] for name in names]
    results = parallel(argv, args.jobs, args.timeout)
    passed = 0
    for name, (code, out, seconds) in zip(names, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"{name} FAIL exit {code}"
        if code and " PASS " in line:
            line = f"{name} FAIL exit {code}"
        passed += " PASS " in line
        print(f"{line} [{seconds:.0f} s]", flush=True)
    print(f"{passed} / {len(names)} identical")
    return 0 if passed == len(names) else 1


if __name__ == "__main__":
    sys.exit(main())
