#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A commercial cartridge on the board, its VI picture saved every few fields.

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_cart.py \\
        "Super Mario 64 (USA)" --fields 600 --every 30 --out DIR \\
        [--save eeprom4] [--input validation/inputs/sm64-start.jsonl] [--at F,F,...]

The cartridge is read in memory from ``NO_INTRO_DIR`` (its "Nintendo - Nintendo 64
(BigEndian)" folder, the zip by No-Intro name; never copied). The machine boots as for the
test ROMs (the functional IPL1-IPL2, then the cartridge's own IPL3, run as a black box), a
controller in port 1. ``DIR/field-NNNNN.png`` is the last whole field the VI drew (a field
the VI blanks has width 0 and is not saved). A run, not a judge: the pictures are matched
against a detector's with ``detectors.match_picture`` (OBSERVED; docs/status.md, "M6, fifth
sitting").

``--input`` is a controller script in the family's tool contract's JSON Lines, the form the
ares detector takes (emu-tools ``tools/ares/README.md``, "Input"): ``{"frame": F, "port": 1,
"buttons": ["start"], "stick": [0, 80]}`` holds exactly those buttons and that stick from the
moment F fields have been drawn (``vi.frames``, every VI field, blanked or not) until the next
record; ``[]`` releases them and a record without ``"stick"`` centres the stick. The stick is
the two bytes the controller reports (Joybus 0x01, signed, X then Y; positive X right and
positive Y up as games read them, OBSERVED: docs/controllers-saves.md, "The stick in
scripts"); ares's detector takes the same bytes (emu-tools ``tools/ares`` 0.3.0) and reaches
those within its pad's gate exactly. Port 1 only. The board and ares count their fields from
different starts, so a script is written per emulator (the same presses, each at its own
frames).

``--save`` names the cartridge's save chip (host metadata: the cartridge does not say,
docs/controllers-saves.md); it starts filled with 0xFF, as ares's detector fills a new
game's (HYPOTHESIS: a new cartridge's contents).

``--pif-boot`` boots through the player's PIF boot ROM (``N64.pif_boot``; ``N64_PIF_ROM``,
``N64_PIF_DIR`` or ``MAME_ROMPATH``'s set, run, never read) instead of the functional boot:
6105/7105 cartridges need it (boot.py: their IPL3 runs the RSP on what IPL2 leaves in IMEM,
and Ocarina of Time checks the result).

``--memory 8`` plugs in the Expansion Pak (4 MiB more RDRAM); a run says which memory it has
when it starts (``memory_note``). Whether a game wants the pak is not told by its looking at
the memory beyond 4 MiB: of the census games whose pictures differ by it, one looks there and
three do not, and seventeen whose pictures do not change look there (docs/status.md, "Which
games want the pak"). The pictures tell.

``--state-at F,F`` writes a save state (savestate.py) at those fields, and ``--from-state
FILE`` continues from one (the console, its save chips and its controller as the state
holds them; ``--save`` is ignored), so a later scene is reached without the boot again;
``validation/rdp_replay.py`` records RDP frames from such a state.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402,F401  (puts the board's src on the path)

#: the contract's button names -> joybus.BUTTONS's
CONTRACT_BUTTONS = {
    "a": "A", "b": "B", "z": "Z", "start": "START", "l": "L", "r": "R",
    "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT",
    "c-up": "C_UP", "c-down": "C_DOWN", "c-left": "C_LEFT", "c-right": "C_RIGHT",
}  # fmt: skip


def read_rom(name: str) -> bytes:
    root = os.environ.get("NO_INTRO_DIR")
    if not root:
        print("set NO_INTRO_DIR", file=sys.stderr)
        raise SystemExit(3)
    path = Path(root) / "Nintendo - Nintendo 64 (BigEndian)" / f"{name}.zip"
    if not path.is_file():
        print(f"{path} not found ($NO_INTRO_DIR)", file=sys.stderr)
        raise SystemExit(3)
    with zipfile.ZipFile(path) as archive:
        member = next(n for n in archive.namelist() if n.lower().endswith((".z64", ".n64")))
        return archive.read(member)


def pad_state(record: dict) -> tuple[int, int, int]:
    """One record's (joybus button mask, stick x, stick y). ``"stick": [x, y]`` gives the
    two stick bytes as the controller sends them in its 0x01 reply, as signed numbers
    (DOC: n64brew Joybus Protocol, "Standard Controller": two's complement, -128..127, X
    then Y); without it the stick is centred."""
    from n64_python.joybus import BUTTONS

    mask = 0
    for name in record.get("buttons", []):
        mask |= BUTTONS[CONTRACT_BUTTONS[name]]
    x, y = record.get("stick", (0, 0))
    if not all(isinstance(v, int) and -128 <= v <= 127 for v in (x, y)):
        raise SystemExit(f"stick {record['stick']!r}: two integers -128..127")
    return mask, x, y


def read_script(path: Path | None) -> list[tuple[int, tuple[int, int, int]]]:
    """The script's records as (frame, (button mask, stick x, stick y)), in frame order."""
    if path is None:
        return []
    records = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("port", 1) != 1:
            raise SystemExit(f"{path}: port 1 only")
        records.append((int(record["frame"]), pad_state(record)))
    return sorted(records, key=lambda r: r[0])


def apply(pad, state: tuple[int, int, int]) -> None:
    """Hold a record's buttons and stick on the controller from now on."""
    pad.buttons, pad.x, pad.y = state


def fit_save(machine, kind: str | None) -> None:
    from n64_python.joybus import Eeprom
    from n64_python.saves import FlashRam, Sram

    if kind is None:
        return
    if kind in ("eeprom4", "eeprom16"):
        kbits = 4 if kind == "eeprom4" else 16
        machine.fit_saves(eeprom=Eeprom(kbits, b"\xff" * (kbits * 128)))
    elif kind == "sram":
        machine.fit_saves(sram=Sram(b"\xff" * 0x8000))
    elif kind == "flash":
        machine.fit_saves(flash=FlashRam())
    else:
        raise SystemExit(f"--save: {kind}?")


def memory_note(mib: int) -> str:
    """What a run says of its memory when it starts (module notes)."""
    if mib == 8:
        return "8 MiB of RDRAM: the Expansion Pak is in"
    return ("4 MiB of RDRAM, no Expansion Pak: a game that needs one says so on screen"
            " (Majora's Mask, Donkey Kong 64) and some say it is missing (Perfect Dark, Rogue"
            " Squadron); --memory 8 plugs one in")


def main() -> int:
    from n64_python import Cartridge, MachineRow, N64
    from n64_python.framebuffer import write_png
    from n64_python.joybus import Controller

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("name", help="the No-Intro name, without .zip")
    parser.add_argument("--fields", type=int, default=600)
    parser.add_argument("--every", type=int, default=30)
    parser.add_argument("--at", default="", help="more fields to save, F,F,...")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--input", type=Path, help="a controller script (JSON Lines)")
    parser.add_argument("--save", choices=("eeprom4", "eeprom16", "sram", "flash"))
    parser.add_argument("--memory", type=int, choices=(4, 8), default=4,
                        help="MiB of RDRAM: 8 is the Expansion Pak (a state keeps its own)")
    parser.add_argument("--state-at", default="",
                        help="fields at which to write DIR/state-NNNNN.n64state (savestate.py)")
    parser.add_argument("--from-state", type=Path, help="continue from a save state instead")
    parser.add_argument("--pif-boot", action="store_true",
                        help="boot through the player's PIF boot ROM (N64.pif_boot; found as"
                             " pif_rom.find_pif_rom finds it), not the functional boot")  # fmt: skip
    args = parser.parse_args()
    from n64_python import savestate

    rom = read_rom(args.name)
    script = read_script(args.input)
    extra = {int(f) for f in args.at.split(",") if f}
    states = {int(f) for f in args.state_at.split(",") if f}
    args.out.mkdir(parents=True, exist_ok=True)
    if args.from_state:
        machine = savestate.restore(args.from_state.read_bytes(), Cartridge(rom))
        pad = machine.board.pif.channels[0]
        if not isinstance(pad, Controller):
            raise SystemExit("--from-state: no controller in port 1")
    else:
        machine = N64(MachineRow(memory_mib=args.memory))
        if args.pif_boot:
            from n64_python.pif_rom import find_pif_rom

            machine.pif_boot(Cartridge(rom), find_pif_rom(machine.row.region)[0])  # run only
        else:
            machine.boot(Cartridge(rom))
        fit_save(machine, args.save)
        pad = Controller()
        machine.plug(0, pad)
    print(memory_note(machine.row.memory_mib), flush=True)
    vi = machine.board.vi
    vi.render = True
    start, seen = time.time(), -1
    while vi.frames < args.fields:
        while script and script[0][0] <= vi.frames:
            apply(pad, script.pop(0)[1])
        why = machine.run(2_000_000, until=lambda m: vi.frames > seen, every=256)
        if why == "frozen":
            print(f"FROZEN {machine.frozen} at {machine.cpu.pc & 0xFFFFFFFF:08X}")
            return 1
        if vi.frames == seen:
            continue
        seen = vi.frames
        picture = vi.last_picture
        if (seen % args.every == 0 or seen in extra) and picture and picture[0]:
            write_png(str(args.out / f"field-{seen:05d}.png"), *picture)
        if seen in states:
            (args.out / f"state-{seen:05d}.n64state").write_bytes(savestate.save(machine))
        if seen % 30 == 0:
            print(f"field {seen}: {machine.instructions} instructions, pc"
                  f" {machine.cpu.pc & 0xFFFFFFFF:08X}, {time.time() - start:.0f} s", flush=True)
    print(f"{args.name}: {vi.frames} fields, {machine.instructions} instructions,"
          f" {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
