#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A game's own RDP frames, recorded on the board and replayed through ares and the
board's RDP from the same RDRAM and the same command words: a cartridge's picture split
into "the RDP draws it differently" and "the game sent something else".

    # record: from a save state (run_cart.py --state-at), N fields of RDP frames
    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/rdp_replay.py \\
        record "Star Fox 64 (USA)" --state DIR/state-00880.n64state --fields 8 --out REC
    # replay one frame (K: its number in REC) through both
    NUST64=.../nust64 EMU_TOOLS=... N64_PIF_DIR=... PYPY_GC_NURSERY=1M \\
        .venv-pypy/bin/python validation/rdp_replay.py replay REC K --out OUT [--upto N]

**record** restores the state (savestate.py; ``NO_INTRO_DIR`` for the cartridge, read in
memory), runs the board and keeps, for each RDP frame (the commands up to a SYNC_FULL,
the first, cut by the state, left out): ``ram.bin``, the 4 MiB of RDRAM as the frame's
first command found them; ``words.txt``, every command's words (hex, one command a line,
with the field it ran in); ``frame.json``, the VI registers of the first field that shows
the frame's last colour image. Mid-frame CPU writes (a texture changed while the frame
draws) are not in the replay: the RDRAM is a snapshot.

**replay** makes a ROM of our own (validation/vi_probe.py's MIPS words, nust64 and
libdragon's open IPL3, as rdp_probe.py): its program, at physical 0x400, sets the VI
registers as recorded and points DPC_START and DPC_END at the words, put at 0x400000
(ares runs with its Expansion Pak for the room; the RDP reads only the frame's addresses);
the rest of the image is the recorded RDRAM from 0x800 on (the program overwrites the
game's 0x400-0x7FF). ares runs it 120 frames (OBSERVED, tier 5: paraLLEl-RDP inside ares).
The board's side pushes the same words into a fresh console's ``RDPCore`` over the same
RDRAM, loaded as a DMA deposits it (the 9th bits by the normal-mode rule: HYPOTHESIS that
ares's IPL3 load leaves the same), and scans the VI over the result (``VI.line_pixels``).
``--upto N`` keeps the first N commands (then a SYNC_FULL): bisecting a frame.

The report: both pictures, their mean levels in 40 x 24 blocks, and the dots equal, within
4 levels and further apart. A detector, not a judge: where the two part it says which
commands to probe, never which is the console's.

Needs numpy and Pillow for the report (system CPython runs ``report``); the board on PyPy.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common  # noqa: E402,F401  (puts the board's src on the path)

LOAD = 0x400  # the program's physical address (libdragon's IPL3 loads the ELF there)
CODE = 0x400
DL = 0x400000  # the words, in the Expansion Pak's half
RAM = 0x400000
T0, T1 = 8, 9
FRAMES = 120
SYNC_FULL = 0xE900000000000000


def _vi_probe():
    # vi_probe imports detectors (numpy) at module level; the builders here need none of it
    sys.modules.setdefault("detectors", types.ModuleType("detectors"))
    import vi_probe

    return vi_probe


# -- record ---------------------------------------------------------------------------------------


def record(args) -> int:
    import run_cart

    from n64_python import Cartridge, savestate

    rom = run_cart.read_rom(args.name)
    machine = savestate.restore(args.state.read_bytes(), Cartridge(rom))
    board = machine.board
    vi, rdram, core = board.vi, board.rdram, board.rdp.core
    frames: list[dict] = []
    current: dict | None = None
    first = True
    execute = core.execute

    def recording(words):
        nonlocal current, first
        if current is None:
            current = {"field": vi.frames, "ram": rdram.dump(0, RAM), "cmds": []}
        execute(words)
        current["cmds"].append((vi.frames, list(words)))
        if (words[0] >> 56) & 0x3F == 0x29:
            if not first:  # the first frame began before the state: incomplete
                frames.append(current)
            first, current = False, None

    core.execute = recording
    fields: dict[int, list[int]] = {}
    end = vi.frames + args.fields
    seen = vi.frames
    while vi.frames < end:
        machine.run(2_000_000, until=lambda m: vi.frames > seen, every=256)
        if vi.frames != seen:
            seen = vi.frames
            fields[seen] = list(vi.regs)
    args.out.mkdir(parents=True, exist_ok=True)
    kept = 0
    for frame in frames:
        images = [w[0] & 0xFFFFFF for _f, w in frame["cmds"] if (w[0] >> 56) & 0x3F == 0x3F]
        if not images:
            continue
        image = images[-1]
        last = frame["cmds"][-1][0]
        shown = [f for f in sorted(fields) if f >= last and 0 <= fields[f][1] - image < 0x1000]
        if not shown:
            continue  # not shown within the fields recorded
        folder = args.out / f"frame-{kept:03d}"
        folder.mkdir(exist_ok=True)
        (folder / "ram.bin").write_bytes(frame["ram"])
        with open(folder / "words.txt", "w", encoding="utf-8") as out:
            for field, words in frame["cmds"]:
                out.write(f"{field} " + " ".join(f"{w:016X}" for w in words) + "\n")
        meta = {"name": args.name, "state": args.state.name, "first_field": frame["field"],
                "last_field": last, "shown_at": shown[0], "color_image": image,
                "vi_regs": fields[shown[0]], "commands": len(frame["cmds"])}  # fmt: skip
        (folder / "frame.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
        print(f"frame-{kept:03d}: fields {frame['field']}-{last}, {len(frame['cmds'])} commands,"
              f" colour image {image:06X}, shown at field {shown[0]}")
        kept += 1
    return 0


# -- replay ---------------------------------------------------------------------------------------


def read_frame(folder: Path, upto: int):
    meta = json.loads((folder / "frame.json").read_text(encoding="utf-8"))
    cmds = []
    for line in (folder / "words.txt").read_text(encoding="utf-8").splitlines():
        cmds.append([int(w, 16) for w in line.split()[1:]])
    if upto:
        cmds = cmds[:upto] + [[SYNC_FULL]]
    return meta, (folder / "ram.bin").read_bytes(), cmds


def program(vi_regs: list[int], dl_end: int) -> bytes:
    vp = _vi_probe()
    lui, ori, sw = vp.lui, vp.ori, vp.sw
    words = [lui(T0, 0xA440)]
    for n in (1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 0):  # every VI register, CTRL last
        v = vi_regs[n]
        words += [lui(T1, v >> 16), ori(T1, T1, v), sw(T1, 4 * n, T0)]
    words += [lui(T0, 0xA410), ori(T1, 0, 0x15), sw(T1, 0x0C, T0)]  # clear XBUS, FREEZE, FLUSH
    words += [lui(T1, DL >> 16), ori(T1, T1, DL & 0xFFFF), sw(T1, 0x00, T0)]
    words += [lui(T1, dl_end >> 16), ori(T1, T1, dl_end & 0xFFFF), sw(T1, 0x04, T0)]
    words += [0x1000FFFF, 0]  # b . ; nop
    code = b"".join(struct.pack(">I", w) for w in words)
    assert len(code) <= CODE
    return code + bytes(CODE - len(code))


def board_picture(ram: bytes, cmds, vi_regs):
    from n64_python import N64
    from n64_python import vi as vi_module

    machine = N64()
    board = machine.board
    board.rdram.initialised()
    board.rdram.load(0, ram)
    core = board.rdp.core
    for words in cmds:
        for w in words:
            core.push(w)
    core.drain()
    vi = board.vi
    vi.regs[:] = vi_regs
    v_video, h_video = vi_regs[vi_module.V_VIDEO], vi_regs[vi_module.H_VIDEO]
    v_start, v_end = (v_video >> 16) & 0x3FF, v_video & 0x3FF
    width = max((h_video & 0x3FF) - ((h_video >> 16) & 0x3FF), 0)
    y_scale = vi_regs[vi_module.Y_SCALE] & 0xFFF
    y_acc = (vi_regs[vi_module.Y_SCALE] >> 16) & 0x3FF
    rows = []
    for line in range(vi.lines_in_field(0)):  # as VI._scan_line steps a progressive field
        if v_start <= 2 * line < v_end:
            rows.append(vi.line_pixels(width, y_acc))
            y_acc += y_scale
    return width, len(rows), rows


def replay(args) -> int:
    from n64_python.framebuffer import write_png

    folder = args.rec / f"frame-{args.frame:03d}"
    meta, ram, cmds = read_frame(folder, args.upto)
    vi_regs = meta["vi_regs"]
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    width, height, rows = board_picture(ram, cmds, vi_regs)
    write_png(str(out / "board.png"), width, height, rows)
    if args.board_only:
        return 0
    nust64 = os.environ.get("NUST64")
    if not nust64:
        print("set NUST64 (the nust64 0.4.1 binary: docs/validation.md)", file=sys.stderr)
        return 3
    dl = b"".join(struct.pack(">Q", w) for words in cmds for w in words)
    blob = program(vi_regs, DL + len(dl)) + ram[LOAD + CODE :] + dl
    (out / "replay.elf").write_bytes(_vi_probe().elf(blob, 0x80000000 | LOAD))
    subprocess.run([nust64, "--elf", str(out / "replay.elf"), "-n", "RDP REPLAY"],
                   check=True, stdout=subprocess.DEVNULL, cwd=out)  # fmt: skip
    rom = next(out.glob("replay*.z64"))
    tools = os.environ.get("EMU_TOOLS")
    if not tools or not os.environ.get("N64_PIF_DIR"):
        print("set EMU_TOOLS and N64_PIF_DIR (the ares detector: validation/detectors.py)",
              file=sys.stderr)  # fmt: skip
        return 3
    subprocess.run(["nice", "taskset", "-c", "0-19,21-31", "python3", "-I",
                    str(Path(tools) / "tools/ares/run.py"), "--machine", "n64-ntsc",
                    "--rom", str(rom), "--out", str(out / "ares"), "--frames", str(FRAMES),
                    "--frames-out", "--expansion-pak"],
                   check=True, stdout=subprocess.DEVNULL)  # fmt: skip
    print(f"board.png and ares/frame-{FRAMES:06d}.png in {out}; compare with"
          f" `python3 validation/rdp_replay.py report {out}`")
    return 0


# -- report (system CPython: numpy) ---------------------------------------------------------------


def report(args) -> int:
    import numpy as np
    from PIL import Image

    board = np.asarray(Image.open(args.out / "board.png").convert("RGB")).astype(int)
    ares = np.asarray(Image.open(args.out / "ares" / f"frame-{FRAMES:06d}.png").convert("RGB"))
    ares = ares.astype(int)
    best = None
    # The two place the shown window differently (ares a fixed 640 x 240 with borders, the
    # board the VI's H/V_VIDEO window): the board's picture is placed where most dots agree.
    for dy in range(-16, 17):
        for dx in range(-8, 81):
            a = ares[max(dy, 0) :, max(dx, 0) :]
            b = board[max(-dy, 0) :, max(-dx, 0) :]
            rows, cols = min(len(a), len(b)), min(a.shape[1], b.shape[1])
            a, b = a[:rows, :cols], b[:rows, :cols]
            lean = (np.abs(a - b).max(2) <= 4).sum()
            if best is None or lean > best[0]:
                best = (lean, dx, dy, b, a)
    _lean, dx, dy, ours, theirs = best
    far = np.abs(ours - theirs).max(2)
    result = {"size": list(ours.shape[:2]), "dx": dx, "dy": dy, "mean_board": float(ours.mean()),
              "mean_ares": float(theirs.mean()), "equal": int((far == 0).sum()),
              "within_4": int(((far > 0) & (far <= 4)).sum()), "further": int((far > 4).sum()),
              "blocks": []}  # fmt: skip
    for y in range(0, ours.shape[0] - 23, 24):
        result["blocks"].append([round(float(ours[y : y + 24, x : x + 40].mean()
                                             - theirs[y : y + 24, x : x + 40].mean()), 1)
                                 for x in range(0, ours.shape[1] - 39, 40)])  # fmt: skip
    (args.out / "report.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(f"mean board {result['mean_board']:.1f}, ares {result['mean_ares']:.1f}; dots equal"
          f" {result['equal']}, within 4 {result['within_4']}, further {result['further']}")
    print("board - ares, 40 x 24 blocks:")
    for row in result["blocks"]:
        print(" ".join(f"{v:5.1f}" for v in row))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record")
    rec.add_argument("name", help="the No-Intro name, without .zip")
    rec.add_argument("--state", type=Path, required=True)
    rec.add_argument("--fields", type=int, default=8)
    rec.add_argument("--out", type=Path, required=True)
    rep = sub.add_parser("replay")
    rep.add_argument("rec", type=Path)
    rep.add_argument("frame", type=int)
    rep.add_argument("--out", type=Path, required=True)
    rep.add_argument("--upto", type=int, default=0)
    rep.add_argument("--board-only", action="store_true")
    rpt = sub.add_parser("report")
    rpt.add_argument("out", type=Path)
    args = parser.parse_args()
    return {"record": record, "replay": replay, "report": report}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
