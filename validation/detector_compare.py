# SPDX-License-Identifier: MIT
"""The board and the detectors (validation/detectors.py), matched by picture.

    EMU_TOOLS=... N64_PIF_DIR=... python3 validation/detector_compare.py krom --out RUNS \\
        [--python .venv-pypy/bin/python] [--rom ADD/CPUADD.N64 ...]
    EMU_TOOLS=... N64_PIF_DIR=... MAME_ROMPATH=... NO_INTRO_DIR=... \\
        python3 validation/detector_compare.py carts --out RUNS --unpacked DIR [--cart NAME ...]
    EMU_TOOLS=... N64_PIF_DIR=... KROM_N64=... python3 validation/detector_compare.py coverage \\
        --out RUNS --python .venv-pypy/bin/python

``krom``: krom's CPUTest/CPU programs (validation/run_krom.py's set, read in place from
``KROM_N64``), each on the board (run_krom.py ``--one --png``: the frame buffer when the
program reaches its final loop) and on ares (frames 150-200, when its screen is final);
the board's picture matched to ares's, and ares's to krom's own expected picture beside
the ROM. The board's picture is the buffer, ares's the VI's (one field, 240 lines, of a
640 x 480 buffer): matched by every other line, both phases tried.

``carts``: commercial cartridges (No-Intro names, ``NO_INTRO_DIR``; ares reads the zip in
memory, MAME needs it unpacked: ``--unpacked DIR``, outside every repository). **The
board cannot run them yet** (no VI picture before M3, no commercial boot before M7:
docs/validation.md), so this compares the detectors with each other only: ares's picture
at each of ``--at``'s frames matched to MAME's window around it, and the two whole-run
recordings (10 ms loudness envelopes lined up by cross-correlation).

A detector, never a judge: every value is OBSERVED (tier 5; the manifests' emulator,
commit and tool version are printed with it), and a split between the detectors is a lead
for a test ROM. Needs numpy and Pillow (system CPython).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import detectors  # noqa: E402
from common import CPUS, krom_dir  # noqa: E402

CARTS = ("Super Mario 64 (USA)", "Mario Kart 64 (USA)", "Star Fox 64 (USA)",
         "Legend of Zelda, The - Ocarina of Time (USA)")  # fmt: skip


def krom_roms(args) -> list[str]:
    if args.rom:
        return args.rom
    base = krom_dir() / "CPUTest" / "CPU"
    return sorted(str(p.relative_to(base)) for p in base.glob("*/*.N64"))


def cmd_krom(args) -> int:
    base = krom_dir() / "CPUTest" / "CPU"
    detectors.tool_script("ares")
    rows = []

    def one(rel: str) -> dict:
        out = args.out / "krom" / Path(rel).stem
        out.mkdir(parents=True, exist_ok=True)
        board_png = out / "board.png"
        if args.compare_only:
            log = out / "board.txt"
            return {"rom": rel, "ares": out / "ares", "board": board_png,
                    "board_verdict": log.read_text().strip() if log.exists() else ""}
        env = dict(os.environ, PYPY_GC_NURSERY="1M")
        verdict = subprocess.run(
            ["nice", "taskset", "-c", CPUS, args.python, str(HERE / "run_krom.py"), "--one",
             rel, "--png", str(board_png)], capture_output=True, text=True, env=env,
        ).stdout.strip().splitlines()  # fmt: skip
        (out / "board.txt").write_text((verdict[-1] if verdict else "") + "\n",
                                       encoding="utf-8")  # fmt: skip
        folder = detectors.run("ares", out / "ares", rom=base / rel, frames=200,
                               frames_at=range(150, 201, 5), audio=False)  # fmt: skip
        return {"rom": rel, "board_verdict": verdict[-1] if verdict else "", "ares": folder,
                "board": board_png}  # fmt: skip

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        done = list(pool.map(one, krom_roms(args)))
    for r in done:
        shots = detectors.load(r["ares"])
        row = {"rom": r["rom"], "board_verdict": r["board_verdict"], "label": shots.label}
        if r["board"].exists() and shots.pictures:
            m = detectors.match_picture(detectors.read_rgb(r["board"]), shots.pictures,
                                        key="board>ares")  # fmt: skip
            row["board~ares"] = describe(m)
        expected = (krom_dir() / "CPUTest" / "CPU" / r["rom"]).with_suffix(".png")
        if expected.exists() and shots.pictures:
            try:
                picture = detectors.read_rgb(expected)
            except OSError as e:  # one of krom's pictures is not a PNG Pillow reads
                row["expected~ares"] = {"text": f"krom's picture unreadable: {e}"}
            else:
                m = detectors.match_picture(picture, shots.pictures, key="expected>ares")
                row["expected~ares"] = describe(m)
        rows.append(row)
        print(f"{r['rom']}: {row['board_verdict'][:60]}")
        for k in ("board~ares", "expected~ares"):
            if k in row:
                print(f"   {k}: {row[k]['text']}")
    if rows:
        print(f"   ares: {rows[0]['label']}")
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1, default=str) + "\n", encoding="utf-8")
    return 0


def cmd_carts(args) -> int:
    nointro = os.environ.get("NO_INTRO_DIR")
    if not nointro:
        detectors.missing("set NO_INTRO_DIR (No-Intro's Nintendo 64 (BigEndian) set under it)")
    folder = Path(nointro) / "Nintendo - Nintendo 64 (BigEndian)"
    at = [int(f) for f in args.at.split(",")]
    frames = max(at) + args.window
    jobs = []
    for cart in args.cart or CARTS:
        z = folder / f"{cart}.zip"
        unpacked = args.unpacked / f"{cart}.z64"
        if not z.exists() or not unpacked.exists():
            detectors.missing(f"{cart}: need {z} and, for MAME, {unpacked}")
        ares_at = at
        mame_at = sorted({f for a in at for f in range(a - args.window, a + args.window + 1)})
        jobs.append(("ares", args.out / "carts" / cart / "ares", z, ares_at))
        jobs.append(("mame", args.out / "carts" / cart / "mame", unpacked, mame_at))
    if not args.compare_only:
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            futures = [pool.submit(detectors.run, n, o, rom=r, frames=frames, frames_at=f)
                       for n, o, r, f in jobs if n in (args.detector or detectors.DETECTORS)]
            for f in futures:
                try:
                    f.result()
                except RuntimeError as e:
                    print(f"FAILED: {e}")
    report = []
    for cart in args.cart or CARTS:
        detectors.forget_pictures()
        a = detectors.load(args.out / "carts" / cart / "ares")
        m = detectors.load(args.out / "carts" / cart / "mame")
        entry = {"cart": cart, "ares": a.label, "mame": m.label, "pictures": [], "audio": None}
        print(f"\n== {cart}\n   ares: {a.label}\n   mame: {m.label}")
        for f in at:
            if f not in a.pictures:
                print(f"   ares {f}: no picture")
                continue
            # ares's picture (640 wide) is the reference; MAME's window is searched.
            mm = detectors.match_picture(detectors.read_rgb(a.pictures[f]), m.pictures,
                                         key=f"{cart}>mame")  # fmt: skip
            entry["pictures"].append({"ares": f, **describe(mm)})
            print(f"   ares {f} ~ mame: {describe(mm)['text']}")
        if a.wav and m.wav:
            entry["audio"] = audio_pair(a.wav, m.wav)
            print(f"   sound ares ~ mame: {entry['audio']}")
        report.append(entry)
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 0


def describe(m) -> dict:
    if m is None:
        return {"text": "no match"}
    edge = ", AT THE WINDOW EDGE" if m.edge else ""
    return {"frame": m.frame, "ties": [m.ties[0], m.ties[-1], len(m.ties)], "edge": m.edge,
            "at": [m.dx, m.dy], "scale": m.scale, "equal": m.equal, "small": m.small,
            "larger": m.larger, "mean": round(m.mean, 2),
            "text": f"frame {m.frame} (ties {m.ties[0]}-{m.ties[-1]} x{len(m.ties)}{edge}) "
                    f"at ({m.dx},{m.dy}): {m.classes()}"}  # fmt: skip


def envelope(path: Path) -> np.ndarray:
    """Loudness per 10 ms block, dBFS, of a 16-bit WAV taken as mono (its own rate)."""
    with wave.open(str(path), "rb") as w:
        rate, channels = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    mono = data.astype(np.float64).reshape(-1, channels).mean(axis=1)
    n = rate // 100
    blocks = len(mono) // n
    rms = np.sqrt((mono[: blocks * n].reshape(blocks, n) ** 2).mean(axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-5 * 32768) / 32768)


def audio_pair(a: Path, b: Path, max_lag: int = 300) -> dict:
    """Two whole-run recordings: the lag (10 ms blocks) with the best envelope
    correlation, that correlation, and B's mean level against A's where both sound."""
    ea, eb = envelope(a), envelope(b)
    la, lb = np.maximum(ea + 60, 0), np.maximum(eb + 60, 0)
    best, best_r = 0, -2.0
    for lag in range(-max_lag, max_lag + 1):
        a0, b0 = max(0, -lag), max(0, lag)
        n = min(len(la) - a0, len(lb) - b0)
        x, y = la[a0 : a0 + n], lb[b0 : b0 + n]
        if n < 50 or x.std() == 0 or y.std() == 0:
            continue
        r = float(np.corrcoef(x, y)[0, 1])
        if r > best_r:
            best, best_r = lag, r
    a0, b0 = max(0, -best), max(0, best)
    n = min(len(ea) - a0, len(eb) - b0)
    x, y = ea[a0 : a0 + n], eb[b0 : b0 + n]
    both = (x > -60) & (y > -60)
    return {"lag_ms": best * 10, "r": round(best_r, 3),
            "db": round(float((y[both] - x[both]).mean()), 2) if both.any() else None,
            "seconds": round(n / 100, 1)}  # fmt: skip


def cmd_coverage(args) -> int:
    """krom's RCP/VI/CoverageTest (M3's owed second detector): the board's VI picture
    (run_krom_vi.py ``--one CoverageTest --png``), ares's VI picture (frames 60-120) and
    MAME's (``CoverageTest.png`` beside the ROM, 320 x 237: a MAME capture, docs/
    validation.md), each pair matched."""
    rom = krom_dir() / "RCP/VI/CoverageTest/CoverageTest.N64"
    out = args.out / "coverage"
    out.mkdir(parents=True, exist_ok=True)
    board_png = out / "board.png"
    if not args.compare_only:
        env = dict(os.environ, PYPY_GC_NURSERY="1M")
        verdict = subprocess.run(
            ["nice", "taskset", "-c", CPUS, args.python, str(HERE / "run_krom_vi.py"), "--one",
             "CoverageTest", "--png", str(board_png)], capture_output=True, text=True, env=env,
        ).stdout.strip().splitlines()  # fmt: skip
        print("board:", verdict[-1] if verdict else "(no output)")
        detectors.run("ares", out / "ares", rom=rom, frames=120,
                      frames_at=range(60, 121, 10), audio=False)  # fmt: skip
    shots = detectors.load(out / "ares")
    mame = rom.with_name("CoverageTest.png")
    rows = {"label": shots.label}
    for name, ref in (("board~ares", board_png), ("mame~ares", mame)):
        if ref.exists() and shots.pictures:
            m = detectors.match_picture(detectors.read_rgb(ref), shots.pictures)
            rows[name] = describe(m)
            print(f"{name}: {rows[name]['text']}")
    print(shots.label)
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    krom = sub.add_parser("krom")
    krom.add_argument("--python", default=sys.executable, help="the board's interpreter")
    krom.add_argument("--rom", action="append", help="a program under CPUTest/CPU")
    carts = sub.add_parser("carts")
    carts.add_argument("--unpacked", type=Path, required=True)
    carts.add_argument("--cart", action="append")
    carts.add_argument("--at", default="600,900,1200,1500", help="ares's frames to match")
    carts.add_argument("--window", type=int, default=300, help="MAME's frames each way")
    carts.add_argument("--detector", action="append", choices=detectors.DETECTORS,
                       help="run only these (the others' runs are read as they are)")
    coverage = sub.add_parser("coverage")
    coverage.add_argument("--python", default=sys.executable, help="the board's interpreter")
    for p in (krom, carts, coverage):
        p.add_argument("--compare-only", action="store_true",
                       help="read the runs already in --out; run nothing")
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--jobs", type=int, default=2)
        p.add_argument("--json", type=Path)
    args = parser.parse_args()
    return {"krom": cmd_krom, "carts": cmd_carts, "coverage": cmd_coverage}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
