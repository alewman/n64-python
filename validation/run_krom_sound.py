#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's Sound programs (PeterLemon/N64 7085543, Unlicense) through the board's AI, against
each program's own sample data and against two detectors (M3's owed AI judge).

What the programs do (their .asm, read for facts): after the boot they set AI_CONTROL,
AI_DRAM_ADDR to a sample buffer, AI_BITRATE, AI_DACRATE (VI clock / 22050 - 1) and AI_LEN,
then loop (SingleShot); the CPU programs first decode an A-law or mu-law file into the
buffer. No picture, no verdict on screen: the judges are:

- **the program's own data** (PCM 16-bit programs): the AI is documented to play the
  buffer's 16-bit sample pairs (DOC: Audio Interface), so the board's sample stream must
  equal the buffer from the program's ``Sample.bin`` pair for pair; a check of the AI's DMA
  and pairing, not of anything analogue;
- **ares** (emu-tools, ISC upstream, run as a tool: its ``audio.wav`` holds the DAC's own
  samples, a 1:1 pass-through: its README): the two streams lined up by their first
  non-silent sample and compared sample by sample; **OBSERVED (ares)**, tier 5;
- **MAME 0.285** (closed box, ``-wavwrite`` at 44100 Hz, resampled by MAME): the board's
  stream brought to 44100 Hz by sample repetition and lined up by cross-correlation; the
  correlation and the level difference reported; **OBSERVED (MAME)**, tier 5.

A detector is never a judge: a split is a lead.

    python3 validation/run_krom_sound.py --python .venv-pypy/bin/python --out DIR [--detectors]
    (detectors: EMU_TOOLS, N64_PIF_DIR for ares; MAME_ROMPATH for MAME)
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import boot, krom_dir, parallel, run_to_entry  # noqa: E402

PROGRAMS = {
    "PCM-MONO-16": "Sound/PCM/SingleShot/MONO/16BIT/SingleShotMONO16BIT.N64",
    "PCM-STEREO-16": "Sound/PCM/SingleShot/STEREO/16BIT/SingleShotSTEREO16BIT.N64",
    "PCM-MONO-8": "Sound/PCM/SingleShot/MONO/8BIT/SingleShotMONO8BIT.N64",
    "PCM-STEREO-8": "Sound/PCM/SingleShot/STEREO/8BIT/SingleShotSTEREO8BIT.N64",
    "ALAW-MONO-CPU": "Sound/ALAW/SingleShot/MONO/CPU/SingleShotMONOALAWCPU.N64",
    "MULAW-MONO-CPU": "Sound/MULAW/SingleShot/MONO/CPU/SingleShotMONOMULAWCPU.N64",
}


def board_stream(name: str, out: Path, fields: int) -> str:
    """Run the program on the board, keep the AI's sample stream as JSON."""
    rom = krom_dir() / PROGRAMS[name]
    machine, cart = boot(rom)
    ai = machine.board.ai
    ai.capture = True
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{name} FAIL boot {why}"
    # the programs leave the VI off: run for ``fields`` NTSC fields of board time
    target = machine.cpu.time + int(fields * 187_500_000 / 59.94)
    why = machine.run(2_000_000_000, until=lambda m: m.cpu.time >= target, every=256)
    if why != "until":
        return f"{name} FAIL run {why}"
    ai.update(machine.cpu.time)
    path = out / f"{name}.board.json"
    path.write_text(json.dumps({"rate": ai.sample_rate(), "samples": ai.samples}))
    return f"{name} board {len(ai.samples)} samples at {ai.sample_rate():.1f} Hz -> {path}"


def read_wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as w:
        rate, channels = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.int64)
    return rate, data.reshape(-1, channels)


def first_sound(a, threshold: int = 0) -> int:
    import numpy as np

    loud = np.nonzero(np.abs(a).max(axis=1) > threshold)[0]
    return int(loud[0]) if len(loud) else -1


def own_data(name: str, samples) -> str | None:
    """PCM 16-bit programs: the stream against the program's Sample.bin, pair for pair."""
    if not name.endswith("-16"):
        return None
    import re

    rom = krom_dir() / PROGRAMS[name]
    source = rom.with_suffix(".asm").read_text(errors="replace")
    inserted = re.search(r'insert Sample, "([^"]+)"', source).group(1)  # the AI's buffer
    raw = rom.parent.joinpath(inserted).read_bytes()
    pairs = [(int.from_bytes(raw[n : n + 2], "big", signed=True),
              int.from_bytes(raw[n + 2 : n + 4], "big", signed=True))
             for n in range(0, len(raw) - 3, 4)]  # fmt: skip
    got = [tuple(s) for s in samples]
    # the stream's silence before the buffer starts (the DAC's output before the first
    # sample) is skipped: both compared from their first non-silent pair
    a = next((i for i, s in enumerate(got) if s != (0, 0)), len(got))
    b = next((i for i, s in enumerate(pairs) if s != (0, 0)), len(pairs))
    n = min(len(got) - a, len(pairs) - b)
    same = sum(1 for i in range(n) if got[a + i] == pairs[b + i])
    return (f"own data ({inserted}): {same} / {n} pairs equal from the first sound (stream at"
            f" {a}, file at {b}; {len(pairs)} pairs in the file)")


def compare_ares(board, wav: Path) -> str:
    import numpy as np

    rate, theirs = read_wav(wav)
    ours = np.array(board["samples"], dtype=np.int64).reshape(-1, 2)
    a, b = first_sound(ours), first_sound(theirs)
    if a < 0 or b < 0:
        return f"ares: no sound (board {a}, ares {b})"
    best = None
    for lag in range(-4, 5):  # a run of equal samples at the start can hide a lag of a few
        if b + lag < 0:
            continue
        n = min(len(ours) - a, len(theirs) - b - lag)
        x, y = ours[a : a + n], theirs[b + lag : b + lag + n]
        equal = int(np.all(x == y, axis=1).sum())
        if best is None or equal > best[0]:
            best = (equal, n, lag, int(np.abs(x - y).max()) if n else 0)
    equal, n, lag, worst = best
    return (f"ares ({rate} Hz in its header): {equal} / {n} sample pairs equal from the first"
            f" sound (board's at {a}, ares's at {b + lag}); largest difference {worst}")  # fmt: skip


def compare_mame(board, wav: Path) -> str:
    import numpy as np

    rate, theirs = read_wav(wav)
    ours = np.array(board["samples"], dtype=np.float64).reshape(-1, 2)
    if not len(ours):
        return "mame: the board made no sound"
    t = np.arange(int(len(ours) * rate / board["rate"])) * board["rate"] / rate
    up = ours[np.minimum(t.astype(int), len(ours) - 1)].mean(axis=1)
    them = theirs.astype(np.float64).mean(axis=1)
    if not np.abs(them).max():
        return "mame: silent"
    b = first_sound(theirs, 64)
    seg = them[b : b + len(up)]
    n = min(len(seg), len(up))
    if n < rate // 10:
        return f"mame: too short to compare ({n} samples)"
    best, lag = -2.0, 0
    a0 = first_sound(ours.astype(np.int64), 64)
    a0 = int(a0 * rate / board["rate"])
    for lag in range(-64, 65):
        s = a0 + lag
        if s < 0 or s + n > len(up):
            continue
        r = float(np.corrcoef(up[s : s + n], seg[:n])[0, 1])
        if r > best:
            best, best_lag = r, lag
    level = 20 * np.log10((np.sqrt((seg[:n] ** 2).mean()) + 1) / (np.sqrt((up[a0 : a0 + n] ** 2).mean()) + 1))
    return f"mame (44100 Hz): r {best:.4f} over {n} samples, MAME minus board {level:+.2f} dB"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fields", type=int, default=40)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--detectors", action="store_true", help="also run ares and MAME")
    parser.add_argument("--programs", nargs="*", default=list(PROGRAMS))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.one:
        print(board_stream(args.one, args.out, args.fields))
        return 0
    argv = [[args.python, __file__, "--one", p, "--out", str(args.out), "--fields",
             str(args.fields)] for p in args.programs]  # fmt: skip
    for name, (code, out, secs) in zip(args.programs, parallel(argv, args.jobs, 7200)):
        print((out.strip().splitlines() or [f"{name} FAIL exit {code}"])[-1], f"[{secs:.0f} s]")
    for name in args.programs:
        path = args.out / f"{name}.board.json"
        if not path.exists():
            continue
        board = json.loads(path.read_text())
        line = [f"{name}:"]
        mine = own_data(name, board["samples"])
        if mine:
            line.append(mine)
        if args.detectors:
            import detectors

            rom = krom_dir() / PROGRAMS[name]
            frames = args.fields + 30
            a = detectors.load(detectors.run("ares", args.out / f"{name}-ares", rom=rom,
                                             frames=frames, frames_at=[frames]))  # fmt: skip
            line.append(compare_ares(board, a.wav) if a.wav else "ares: no audio.wav")
            m = detectors.load(detectors.run("mame", args.out / f"{name}-mame", rom=rom,
                                             frames=frames, frames_at=[frames]))  # fmt: skip
            line.append(compare_mame(board, m.wav) if m.wav else "mame: no sound.wav")
        print("\n  ".join(line))
    return 0


if __name__ == "__main__":
    sys.exit(main())
