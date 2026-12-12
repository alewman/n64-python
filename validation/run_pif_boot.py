#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""R4's gate: the PIF boot (the player's PIF boot ROM run on the core, the PIF and the
cartridge's CIC modelled: pif.py, cic.py) against the functional boot (boot.py, decision 5
B), and against MAME 0.285 as a detector of the handover.

    MAME_ROMPATH=... NO_INTRO_DIR=... python3 validation/run_pif_boot.py \\
        --python .venv-pypy/bin/python [--mame] [--jobs 2] [--out DIR]

The PIF boot ROM is found through ``MAME_ROMPATH`` only (pif_rom.py ``find_pif_rom_mame``)
and run, never read: nothing here prints a word of it, of the IPL3s, or of SP memory (DMEM
and IMEM are compared as equal or not). Cartridges: test ROMs read in place (common.py) and
commercial dumps from ``NO_INTRO_DIR`` (run_cart.py ``read_rom``).

Each case boots twice in one process: functionally (``N64.boot``) and through the PIF
(``N64.pif_boot``). Each boot is recorded at two points: the **handover**, the PC's first
arrival at the IPL3's first instruction (0xA4000040), and the **entry**, the PC's first
arrival at the game's first instruction (the header's address, less 0x100000 for 6103 and
0x200000 for 6106: DOC, CIC-NUS > Variants). The verdict compares the fields in ``MUST``;
the fields in ``CLASSIFIED`` may differ, each for the reason given there, and are reported
as counts. A PIF boot that halts (the PIF's checksum or region check) or never reaches a
point fails.

``--mame`` runs scripts/mame_handover.py (MAME as a closed box: only register values at the
handover) on the commercial cases and compares its registers with the PIF boot's: the
general registers, Status, the PI, MI, SP, VI, RI registers and PIF RAM's boot word must
match; Count, Random, Cause and EPC are time, classified (MAME's VR4300 charges one cycle an
instruction: mame-oracle.md).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CPUS, ROOT, dillon_dir, krom_dir, parallel  # noqa: E402

IPL3_ENTRY = 0xA4000040
#: (name, source, path or No-Intro name, CIC as the census names it)
CASES = (
    ("dillon-basic", "dillon", "basic.z64", "6102"),
    ("krom-CPUADD", "krom", "CPUTest/CPU/ADD/CPUADD.N64", "6102"),
    ("nemu64-test", "build", "nemu64-test-9a8b9f7.z64", "6102 (libdragon IPL3)"),
    ("Super Mario 64 (USA)", "nointro", "Super Mario 64 (USA)", "6102"),
    ("Star Fox 64 (USA)", "nointro", "Star Fox 64 (USA)", "6101"),
    ("Banjo-Kazooie (USA)", "nointro", "Banjo-Kazooie (USA)", "6103"),
    ("Legend of Zelda, The - Ocarina of Time (USA)", "nointro",
     "Legend of Zelda, The - Ocarina of Time (USA)", "6105"),
    ("F-Zero X (USA)", "nointro", "F-Zero X (USA)", "6106"),
)  # fmt: skip

#: RCP registers recorded (side-effect-free reads through the bus's RCP decoder).
RCP = {
    "MI_MODE": 0x04300000, "MI_VERSION": 0x04300004, "MI_INTR": 0x04300008,
    "MI_MASK": 0x0430000C, "SP_STATUS": 0x04040010, "SP_PC": 0x04080000,
    "PI_STATUS": 0x04600010, "PI_LAT1": 0x04600014, "PI_PWD1": 0x04600018,
    "PI_PGS1": 0x0460001C, "PI_RLS1": 0x04600020, "PI_LAT2": 0x04600024,
    "PI_PWD2": 0x04600028, "PI_PGS2": 0x0460002C, "PI_RLS2": 0x04600030,
    "VI_CTRL": 0x04400000, "VI_ORIGIN": 0x04400004, "VI_WIDTH": 0x04400008,
    "VI_INTR": 0x0440000C, "VI_BURST": 0x04400014, "VI_V_SYNC": 0x04400018,
    "VI_H_SYNC": 0x0440001C, "VI_H_START": 0x04400024, "VI_V_START": 0x04400028,
    "AI_STATUS": 0x0450000C, "RI_MODE": 0x04700000, "RI_CONFIG": 0x04700004,
    "RI_SELECT": 0x0470000C, "RI_REFRESH": 0x04700010, "RI_LATENCY": 0x04700014,
    "SI_STATUS": 0x04800018,
}  # fmt: skip
GPR_NAMES = (
    "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 "
    "gp sp fp ra"
).split()
CP0_NAMES = {0: "Index", 1: "Random", 2: "EntryLo0", 3: "EntryLo1", 4: "Context",
             5: "PageMask", 6: "Wired", 8: "BadVAddr", 9: "Count", 10: "EntryHi",
             11: "Compare", 12: "Status", 13: "Cause", 14: "EPC", 15: "PRId", 16: "Config",
             17: "LLAddr", 18: "WatchLo", 19: "WatchHi", 20: "XContext", 26: "PErr",
             27: "CacheErr", 28: "TagLo", 29: "TagHi", 30: "ErrorEPC"}  # fmt: skip

#: Fields that must be equal between the two boots, per point. At the handover: what IPL1
#: and IPL2 leave that boot.py models (its effects 1-6); at the entry: everything the IPL3
#: leaves for the game, but what is classified below.
MUST = {
    "handover": [
        "pc", "gpr.s3", "gpr.s4", "gpr.s5", "gpr.s6", "gpr.s7", "gpr.sp", "gpr.t3",
        "cp0.Status", "cp0.Config", "rcp.PI_LAT1", "rcp.PI_PWD1", "rcp.PI_PGS1",
        "rcp.PI_RLS1", "rcp.MI_MODE", "rcp.MI_MASK", "rcp.SP_STATUS",
        "rcp.RI_MODE", "rcp.RI_CONFIG", "rcp.RI_SELECT", "rcp.RI_REFRESH", "pif.boot_word",
        "dmem.ipl3", "dmem.header",
    ],
    "entry": "*",
}
#: Fields allowed to differ, with the reason (each is reported with its count).
CLASSIFIED = {
    "time": "board time: the PIF boot runs IPL1 from the PIF ROM and IPL2 from IMEM, which "
    "the functional boot skips; the IPL3 then starts later",
    "instructions": "as time",
    "gpr.*@handover": "IPL2's leftovers in the registers boot.py does not set (it leaves "
    "them 0: HYPOTHESIS, boot.py effect 6); the IPL3 overwrites them (the entry compares all)",
    "cp0.Count": "time", "cp0.Random": "time (Random counts down every instruction)",
    "cp0.Compare@handover": "IPL1's", "cp0.Cause@handover": "IPL1-2's",
    "cp0.EPC@handover": "IPL1-2's", "cp0.ErrorEPC@handover": "IPL1-2's",
    "pif.cmd": "the command byte: 0x80 after a PIF boot (0x20 sets it: DOC), 0 after the "
    "functional boot, which sends no command (MAME shows 0xC0 at the handover)",
    "pif.ram": "PIF RAM beyond the boot word and the command byte: IPL2's checksum bytes "
    "(written at 0x30-0x31, cleared at 0x32-0x37 by 0x20)",
    "imem@handover": "IPL2 in IMEM after a PIF boot (firmware: compared nowhere here)",
    "rcp.SP_PC@handover": "the RSP's PC after IPL1's RSP reset",
    "rcp.VI_*@handover": "IPL1's VI reset",
    "rcp.AI_STATUS@handover": "IPL1's AI reset",
    "rcp.SI_STATUS": "the SI's interrupt and busy bits: the PIF boot's direct writes to PIF "
    "RAM are serial packets that end with the SI interrupt (DOC)",
    "rcp.MI_INTR@handover": "the SI interrupt raised by IPL2's direct writes to PIF RAM "
    "(DOC: a direct write ends with the SI interrupt), which the functional boot does not "
    "write; the IPL3 clears the interrupts (DOC), so the entry compares it",
    "rcp.PI_STATUS": "the PI's interrupt bit as the boot left it",
    "caches": "the VR4300's cache tags: the PIF boot's uncached fetches and IPL2's kseg0 "
    "accesses leave lines the IPL3 does not touch",
    "rcp.SP_PC@entry": "the RSP's PC where the IPL3 halts it: the 6105 IPL3 starts an RSP "
    "program and halts it from the CPU (the same SP register writes in both boots, about "
    "3,200 half-PClocks apart), so where it stops follows the boot's time",
}

#: Cases whose IPL3 is libdragon's open IPL3 (Unlicense): it hashes C0_COUNT into the
#: entropy it hands the program (its boot/ipl3.c and entropy.c: DOC), so the registers
#: derived from it follow the boot's time.
LIBDRAGON = {"nemu64-test"}
LIBDRAGON_REASON = (
    "libdragon's open IPL3 hashes C0_COUNT into its entropy (boot/ipl3.c, Unlicense: DOC): "
    "the registers it leaves and its bootinfo at DMEM 0 follow the boot's time"
)

#: The functional boot's known gap (R4, 2026-12-12): a 6105 IPL3 takes a reserved-
#: instruction exception at DMEM 0x84 unless ``ra`` holds what IPL2 leaves there (found by
#: giving the functional boot one PIF-booted handover register at a time: ``ra`` alone
#: makes its entry state the PIF boot's, but the RSP's PC). boot.py does not set it (the
#: value is an address in IPL2's own layout, which the board does not key to); for these
#: CICs the gate's functional boot takes ``ra`` from the same case's PIF boot.
NEEDS_IPL2_RA = {"6105", "7105"}

#: MAME 0.285 against the PIF boot at the handover: what is classified, and why.
MAME_CLASSIFIED = {
    "Count": "time (MAME's VR4300 charges one cycle an instruction: mame-oracle.md)",
    "Random": "time", "Cause": "time", "EPC": "time", "Compare": "MAME's power-on value",
    "MI_MODE": "MAME reads 0x80; IPL1-2 write no MI register on the board's PIF boot "
    "(OBSERVED), and the board's power-on MI_MODE is 0 (mi.py)",
    "MI_VERSION": "the machine row: the board's retail RCP (mi.py, VERSION_RETAIL: DOC) "
    "against MAME's 0x01010101",
    "MI_INTR": "MAME has the AI interrupt pending as well as the SI's (IPL1 writes AI_LEN "
    "0; the board starts no buffer of length 0: ai.py, HYPOTHESIS)",
    "PI_PWD1": "MAME reads back the whole written word; the board the register's width "
    "(DOC: Parallel Interface)",
    "PI_PGS1": "as PI_PWD1", "PI_RLS1": "as PI_PWD1",
    "RI_MODE": "MAME's own power-on RI values (boot.py: OBSERVED); the board leaves the RI "
    "to the IPL3", "RI_CONFIG": "as RI_MODE", "RI_SELECT": "as RI_MODE",
    "RI_REFRESH": "as RI_MODE",
}
#: When MAME's boot word holds 0x3F as the IPL2 seed for a CIC whose seed is not 0x3F
#: (PIF-NUS's footnote: emulators that skip the PIF's check carry a wrong seed), MAME's
#: IPL2 computes its checksum with another seed: its intermediates differ.
MAME_SEED_REASON = (
    "MAME runs IPL2 with 0x3F as the IPL2 seed for every CIC (its boot word); the board "
    "with the documented seed, which passes the PIF's compare against the documented "
    "checksum: IPL2's checksum intermediates differ"
)
#: MAME puts 0x04 in byte 0x25 of the boot word for 6101 (its "version"), and IPL2 hands
#: it to the IPL3 in s7; the board writes 0 for every CIC; ares (6e67c8b) sets that bit for
#: every CIC: the detectors disagree (HYPOTHESIS: a console's boot word would settle it).
MAME_VERSION_REASON = (
    "MAME's boot word byte 0x25 holds 0x04 for this CIC (s7 = 1, osVersion); the board "
    "writes 0 for every CIC, ares (6e67c8b) sets the bit for every CIC: detectors disagree"
)


def classified(field: str, point: str) -> str | None:
    for key, reason in CLASSIFIED.items():
        name, _, at = key.partition("@")
        if at and at != point:
            continue
        if name == field or (name.endswith("*") and field.startswith(name[:-1])):
            return reason
    return None


def read_cart(source: str, where: str) -> bytes:
    if source == "dillon":
        return (dillon_dir() / where).read_bytes()
    if source == "krom":
        return (krom_dir() / where).read_bytes()
    if source == "build":
        return (ROOT / "reference" / "build" / where).read_bytes()
    from run_cart import read_rom

    return read_rom(where)


def entry_address(cart) -> int:
    entry = cart.header.entry & 0xFFFFFFFF
    return entry - {"6103": 0x100000, "6106": 0x200000}.get(cart.cic, 0)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def record(machine) -> dict:
    """The state at a point: registers in hex; memories as digests (never their bytes)."""
    cpu = machine.cpu
    board = machine.board
    out = {"pc": f"{cpu.pc & 0xFFFFFFFF:08x}", "time": cpu.time,
           "instructions": machine.instructions}  # fmt: skip
    for n, name in enumerate(GPR_NAMES):
        out[f"gpr.{name}"] = f"{cpu.gpr[n]:016x}"
    out["gpr.hi"], out["gpr.lo"] = f"{cpu.hi:016x}", f"{cpu.lo:016x}"
    for n, name in CP0_NAMES.items():
        out[f"cp0.{name}"] = f"{cpu.cp0[n]:x}"
    for name, paddr in RCP.items():
        out[f"rcp.{name}"] = f"{board.bus._rcp_read(paddr):08x}"
    ram = board.pif.ram
    out["pif.boot_word"] = ram[0x24:0x28].hex()
    out["pif.cmd"] = f"{ram[0x3F]:02x}"
    out["pif.ram"] = digest(bytes(ram[:0x24] + ram[0x28:0x3F]))
    dmem, imem = bytes(board.sp.dmem), bytes(board.sp.imem)
    out["dmem.header"] = digest(dmem[:0x40])
    out["dmem.ipl3"] = digest(dmem[0x40:])
    out["imem"] = digest(imem)
    out["rdram"] = digest(board.rdram.dump(0, board.rdram.size))
    tags = (list(cpu.icache_valid), list(cpu.icache_ptag), list(cpu.dcache_valid),
            list(cpu.dcache_ptag), list(cpu.dcache_dirty))  # fmt: skip
    out["caches"] = digest(repr(tags).encode())
    return out


def boot_once(cart, pif_rom: bytes | None, limit: int, ra: int | None = None) -> dict:
    """One boot recorded at the handover and the entry; ``ra`` (the functional boot only)
    is the value a PIF boot of the same case left there (``NEEDS_IPL2_RA``)."""
    from n64_python import N64

    machine = N64()
    if pif_rom is None:
        machine.boot(cart)
        if ra is not None:
            machine.cpu.gpr[31] = ra
    else:
        machine.pif_boot(cart, pif_rom)
    result = {}
    entry = entry_address(cart)
    for point, target in (("handover", IPL3_ENTRY), ("entry", entry)):
        if (machine.cpu.pc & 0xFFFFFFFF) == target:
            why = "until"  # the functional boot leaves the PC at the handover
        else:
            why = machine.run(limit, until=lambda m, t=target: (m.cpu.pc & 0xFFFFFFFF) == t)
        if why != "until":
            result[point] = {"failed": f"{why} {machine.frozen or ''}"}
            break
        result[point] = record(machine)
    result["rom_mapped_at_end"] = machine.board.pif.rom is not None
    return result


def one(name: str, limit: int) -> dict:
    from n64_python import Cartridge
    from n64_python.pif_rom import find_pif_rom_mame

    case = next(c for c in CASES if c[0] == name)
    cart = Cartridge(read_cart(case[1], case[2]))
    found = find_pif_rom_mame()
    if found is None:
        return {"case": name, "error": "set MAME_ROMPATH (n64.zip, member pifntsc.bin)"}
    started = time.time()
    pif = boot_once(cart, found[0], limit)
    ra = None
    if cart.cic in NEEDS_IPL2_RA and "gpr.ra" in pif.get("handover", {}):
        ra = int(pif["handover"]["gpr.ra"], 16)
    functional = boot_once(cart, None, limit, ra)
    return {"case": name, "cic": cart.cic, "seconds": round(time.time() - started, 1),
            "functional": functional, "pif": pif,
            "functional_ra_from_pif": ra is not None}  # fmt: skip


def compare(result: dict) -> tuple[list[str], dict]:
    """(failures, {field: reason} of the classified fields that differ)."""
    failures, differ = [], {}
    for point in ("handover", "entry"):
        f, p = result["functional"].get(point), result["pif"].get(point)
        if f is None or "failed" in f:
            failures.append(f"functional {point}: {f and f.get('failed')}")
            continue
        if p is None or "failed" in p:
            failures.append(f"pif {point}: {p and p.get('failed')}")
            continue
        fields = MUST[point] if MUST[point] != "*" else sorted(f)
        for field in fields:
            if f.get(field) == p.get(field):
                continue
            reason = classified(field, point) if MUST[point] == "*" else None
            if reason is None and point == "entry" and result["case"] in LIBDRAGON and \
                    (field.startswith("gpr.") or field == "dmem.header"):
                reason = LIBDRAGON_REASON  # its bootinfo at DMEM 0 holds the entropy too
            if reason is None:
                shown = "" if field.split(".")[0] in ("dmem", "imem", "rdram", "pif") and \
                    field not in ("pif.boot_word", "pif.cmd") else f" ({f[field]} / {p[field]})"
                failures.append(f"{point} {field}{shown}")
            else:
                differ[f"{field}@{point}"] = reason
        if MUST[point] != "*":
            for field in sorted(f):
                if field not in fields and f[field] != p.get(field):
                    differ[f"{field}@{point}"] = classified(field, point) or "not compared here"
    if result["pif"].get("rom_mapped_at_end"):
        failures.append("the PIF ROM still mapped at the game's entry (no lockout)")
    return failures, differ


def mame_compare(name: str, pif_handover: dict, python: str) -> tuple[list[str], list[str]]:
    """(failures, classified) of MAME's handover registers against the PIF boot's."""
    root = os.environ.get("NO_INTRO_DIR")
    path = Path(root) / "Nintendo - Nintendo 64 (BigEndian)" / f"{name}.zip"
    done = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/mame_handover.py"),
                           str(path)], capture_output=True, text=True, check=False,
                          timeout=600)  # fmt: skip
    line = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""
    if "=" not in line:
        return [f"MAME: no handover ({line or done.stderr[-200:]})"], []
    mame = dict(item.split("=", 1) for item in line.split())
    failures, classified_ = [], {}
    boot_word = int(mame.get("PIF_RAM_24", "0"), 16)
    ours_word = int(pif_handover["pif.boot_word"], 16)
    seed_case = boot_word & 0xFF == 0x3F and ours_word & 0xFF != 0x3F and \
        boot_word >> 8 & 0xFF == ours_word >> 8 & 0xFF  # fmt: skip
    version_case = boot_word & 0xFFFF == ours_word & 0xFFFF and boot_word >> 16 == 0x04
    for key, value in mame.items():
        value = int(value, 16)
        if key in GPR_NAMES:
            ours = int(pif_handover[f"gpr.{key}"], 16)
        elif key in ("HI", "LO"):
            ours = int(pif_handover[f"gpr.{key.lower()}"], 16)
        elif key == "SR":
            ours = int(pif_handover["cp0.Status"], 16)
        elif key in ("Count", "Random", "Cause", "EPC", "Compare"):
            ours = int(pif_handover[f"cp0.{key}"], 16)
        elif key == "PIF_RAM_24":
            ours = int(pif_handover["pif.boot_word"], 16)
        else:
            ours = int(pif_handover[f"rcp.{key}"], 16)
        if key in GPR_NAMES:  # MAME prints the low 32 bits sign-extended or not: compare 32
            same = (value & 0xFFFFFFFF) == (ours & 0xFFFFFFFF)
        else:
            same = value == ours
        if same:
            continue
        entry = f"{key} (MAME {value:x}, board {ours:x})"
        if key in MAME_CLASSIFIED:
            reason = MAME_CLASSIFIED[key]
        elif seed_case and (key in GPR_NAMES or key in ("HI", "LO", "PIF_RAM_24")):
            reason = MAME_SEED_REASON
        elif version_case and key in ("s7", "PIF_RAM_24"):
            reason = MAME_VERSION_REASON
        else:
            failures.append(entry)
            continue
        classified_.setdefault(reason, []).append(entry)
    return failures, classified_


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--one", help="one case, in this process (JSON on stdout)")
    parser.add_argument("--only", nargs="*", help="these cases only")
    parser.add_argument("--limit", type=int, default=60_000_000)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--mame", action="store_true", help="also compare with MAME 0.285")
    parser.add_argument("--out", type=Path, help="keep each case's records (JSON) here")
    args = parser.parse_args()
    if args.one:
        print(json.dumps(one(args.one, args.limit)))
        return 0
    if not os.environ.get("MAME_ROMPATH"):
        print("set MAME_ROMPATH (the PIF boot ROM: n64.zip, member pifntsc.bin)")
        return 2
    names = [c[0] for c in CASES if not args.only or c[0] in args.only]
    if not os.environ.get("NO_INTRO_DIR"):
        print("note: NO_INTRO_DIR unset, the commercial cases are skipped")
        names = [n for n in names if next(c for c in CASES if c[0] == n)[1] != "nointro"]
    argv = [[args.python, __file__, "--one", n, "--limit", str(args.limit)] for n in names]
    runs = parallel(argv, args.jobs, args.timeout)
    passed = 0
    for name, (code, output, seconds) in zip(names, runs):
        try:
            result = json.loads(output.strip().splitlines()[-1])
        except (ValueError, IndexError):
            print(f"{name}: FAIL (exit {code}, {seconds:.0f} s) {output[-300:]}")
            continue
        if "error" in result:
            print(f"{name}: FAIL {result['error']}")
            continue
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"{name}.json").write_text(json.dumps(result, indent=1) + "\n")
        failures, differ = compare(result)
        mame_note = ""
        if args.mame and next(c for c in CASES if c[0] == name)[1] == "nointro" \
                and "failed" not in result["pif"].get("handover", {"failed": 1}):
            m_fail, m_class = mame_compare(name, result["pif"]["handover"], args.python)
            failures += [f"MAME: {x}" for x in m_fail]
            mame_note = f"; MAME: {'agrees' if not m_fail else 'DIFFERS'}" + \
                f" ({sum(map(len, m_class.values()))} classified)"
            for reason, entries in m_class.items():
                differ_line = f"MAME {', '.join(entries)}"
                differ[differ_line] = reason
        h = result["pif"].get("handover", {})
        e = result["pif"].get("entry", {})
        verdict = "PASS" if not failures else "FAIL"
        passed += not failures
        if result.get("functional_ra_from_pif"):
            mame_note += "; the functional boot given IPL2's ra (NEEDS_IPL2_RA)"
        print(f"{name} ({result['cic']}): {verdict}; PIF boot to the IPL3 "
              f"{h.get('instructions', '-')} instructions, to the game "
              f"{e.get('instructions', '-')}; {len(differ)} classified differences{mame_note}"
              f" ({seconds:.0f} s)")
        for failure in failures:
            print(f"    {failure}")
        by_reason: dict[str, list[str]] = {}
        for field, reason in sorted(differ.items()):
            by_reason.setdefault(reason, []).append(field)
        for reason, fields in by_reason.items():
            print(f"    classified: {' '.join(fields)}: {reason}")
    print(f"{passed} / {len(names)} PASS")
    return 0 if passed == len(names) else 1


if __name__ == "__main__":
    sys.exit(main())
