# SPDX-License-Identifier: MIT
"""The detectors a comparison can name, run as closed boxes, and their outputs read back.

    from detectors import run, load, match_picture
    folder = run("ares", OUT, rom=ROM, frames=900, frames_at=range(600, 901))
    shots = load(folder)                       # manifest, pictures by frame, audio.wav
    best = match_picture(picture, shots.pictures)

| Name | Program | Found through |
| --- | --- | --- |
| ``ares`` | ares v148's N64 core (ISC) behind the family's headless runner, RDP by paraLLEl-RDP | ``$EMU_TOOLS/tools/ares/run.py``; the PIF boot ROM from ``N64_PIF_DIR`` |
| ``mame`` | MAME 0.285's ``n64`` driver, the system program | ``mame`` on the PATH; ``MAME_ROMPATH`` (``n64.zip``) |

Every value either gives is OBSERVED (tier 5, docs/validation.md), never a hardware fact;
a split between them is a lead for a test ROM, never a vote. ares speaks the family's tool
contract (emu-tools ``docs/contract.md``): this module joins ``EMU_TOOLS`` and the tool's
documented path and nothing else, runs it as a separate program and reads its outputs
(``manifest.json``, ``frame-NNNNNN.png``, ``audio.wav``). An unset variable or a missing
runner is a missing input: exit 3, naming the variable and the path (contract section 5).
MAME runs with a Lua frame notifier that snapshots the screen at the frames asked
(``snap/frame-N.png``), and a small ``manifest.json`` in the same shape is written beside.

Frames: ares counts returns of its run loop (one a VI field), MAME its frame notifier;
both step once a field, but their starts differ, and **pictures are matched, not taken at
equal frame numbers**. Sizes differ too (ares scans a 320-dot picture out 640 wide, MAME
snaps 320 x 237, the board's frame-buffer reader gives the buffer itself, 640 x 480 for
krom's screens where the VI shows one field of 240 lines): ``match_picture`` brings both
to one size by whole factors (every other dot or line, both phases tried), then finds
the frame and placement with the fewest dots more than 4 levels off.

Needs numpy and Pillow (system CPython; not the board's interpreters).
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
#: name -> (environment variable, documented path under it, the runner's machine options)
TOOLS = {"ares": ("EMU_TOOLS", "tools/ares/run.py", ("--machine", "n64-ntsc"))}
DETECTORS = ("ares", "mame")
#: The pad's buttons as the contract runner names them -> MAME 0.285's n64 port fields
#: (HYPOTHESIS: names as MAME's input menu shows them; unused by the comparisons so far).
BUTTONS = ("a", "b", "z", "start", "l", "r", "up", "down", "left", "right",
           "c-up", "c-down", "c-left", "c-right")  # fmt: skip
SMALL = 4  # levels counted as "within"
CPUS = "0-19,21-31"  # the shared machine's rule for heavy runs


def missing(message: str) -> None:
    """A missing input (contract section 1): exit 3 with the message."""
    print(message, file=sys.stderr)
    raise SystemExit(3)


def tool_script(name: str) -> Path:
    """The runner of a contract detector: ``$VARIABLE/<documented path>``, or exit 3."""
    variable, relative, _machine = TOOLS[name]
    root = os.environ.get(variable)
    if not root:
        missing(f"{name}: set {variable} (the runner is ${variable}/{relative})")
    path = Path(root) / relative
    if not path.is_file():
        missing(f"{name}: {path} not found (${variable}/{relative})")
    return path


def run(name: str, out: Path, *, rom: Path, frames: int, frames_at,
        audio: bool = True, extra: list[str] = ()) -> Path:  # fmt: skip
    """One detector run from power-on; returns the folder holding its outputs. ``extra``:
    more options for a contract runner (``--input FILE``, ares's ``--isviewer-out``)."""
    frames_at = sorted({int(f) for f in frames_at if 0 < int(f) <= frames})
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if name == "mame":
        return _run_mame(out, rom, frames, frames_at, audio)
    script = tool_script(name)
    if name == "ares" and not os.environ.get("N64_PIF_DIR"):
        missing("ares: set N64_PIF_DIR (a folder with the PIF boot ROM; the tool's README)")
    command = ["nice", "taskset", "-c", CPUS, sys.executable, "-I", str(script),
               *TOOLS[name][2], "--rom", str(rom), "--out", str(out),
               "--frames", str(frames)]  # fmt: skip
    if frames_at:
        command += ["--frames-at", ",".join(map(str, frames_at))]
    if audio:
        command.append("--audio-out")
    command += list(extra)
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True)  # fmt: skip
    (out.parent / f"{out.name}.log").write_text(result.stdout, encoding="utf-8")
    if result.returncode == 3:
        missing(f"{name}: a missing input:\n{result.stdout[-2000:]}")
    if result.returncode != 0:
        raise RuntimeError(f"{name} exited {result.returncode}:\n{result.stdout[-2000:]}")
    return out


def _run_mame(out: Path, rom: Path, frames: int, frames_at: list[int], audio: bool) -> Path:
    rompath = os.environ.get("MAME_ROMPATH")
    if not rompath:
        missing("mame: set MAME_ROMPATH (it must hold n64.zip)")
    snaps = frames_at or [frames]
    lua = ['screen = manager.machine.screens[":screen"]', "count = 0",
           "notifier = emu.add_machine_frame_notifier(function()", "  count = count + 1"]
    lua += [f'  if count == {n} then screen:snapshot("frame-{n}.png") end' for n in snaps]
    lua += [f"  if count == {frames} then manager.machine:exit() end", "end)"]
    (out / "run.lua").write_text("\n".join(lua) + "\n", encoding="utf-8")
    command = ["mame", "n64", "-rompath", rompath, "-cart", str(Path(rom).resolve()),
               "-homepath", str(out), "-snapshot_directory", str(out / "snap"),
               "-video", "none", "-sound", "none", "-nothrottle", "-noreadconfig",
               "-skip_gameinfo", "-seconds_to_run", str(frames // 50 + 30),
               "-autoboot_script", str(out / "run.lua")]  # fmt: skip
    if audio:
        command += ["-wavwrite", str(out / "sound.wav"), "-samplerate", "44100"]
    result = subprocess.run(["nice", "taskset", "-c", CPUS, *command], cwd=out,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (out / "stdout.txt").write_text(result.stdout, encoding="utf-8")
    version = subprocess.run(["mame", "-version"], capture_output=True, text=True).stdout.strip()
    manifest = {
        "contract": 1, "tool": "n64-python validation/detectors.py (MAME, Lua snapshots)",
        "upstream": {"name": "MAME", "version": version, "licence": "GPL-2.0-or-later "
                     "(the system program, run as a closed box)"},
        "machine": "n64", "args": command[1:], "status": "ok" if result.returncode == 0
        else f"exit {result.returncode}", "evidence": "OBSERVED",
        "started": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "frame": "MAME's machine frame notifier, counted from power-on",
    }  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"mame exited {result.returncode}:\n{result.stdout[-2000:]}")
    return out


@dataclass
class Shots:
    """A detector run's outputs, read back."""

    folder: Path
    manifest: dict
    pictures: dict[int, Path] = field(default_factory=dict)
    wav: Path | None = None

    @property
    def label(self) -> str:
        """``OBSERVED (<emulator> <version> @ <commit>, via <tool> <version> @ <commit>)``."""
        m, up = self.manifest, self.manifest.get("upstream", {})
        emulator = " ".join(str(up[k]) for k in ("name", "tag", "release", "version") if up.get(k))
        commit = str(up.get("commit", ""))[:7]
        tool = f"{m.get('tool', '?')} {m.get('tool_version', '')}".strip()
        tool_commit = str(m.get("tool_commit", ""))[:7]
        if str(m.get("tool_commit", "")).endswith("-dirty"):
            tool_commit += "-dirty"
        at = f" @ {commit}" if commit else ""
        via = f"{tool} @ {tool_commit}" if tool_commit else tool
        return f"OBSERVED ({emulator}{at}, via {via})"


def load(folder: Path) -> Shots:
    """Read a detector run's folder: the manifest, every picture by frame, the sound. A
    1 x 1 picture (ares before its first picture) is left out."""
    folder = Path(folder)
    path = folder / "manifest.json"
    shots = Shots(folder, json.loads(path.read_text()) if path.exists() else {})
    for png in [*folder.glob("frame-*.png"), *folder.glob("snap/frame-*.png")]:
        stem = png.stem.removeprefix("frame-")
        if stem.isdigit() and read_rgb(png).shape[0] > 1:
            shots.pictures[int(stem)] = png
    for wav in (folder / "audio.wav", folder / "sound.wav"):
        if wav.exists():
            shots.wav = wav
    return shots


_PICTURES: dict[Path, np.ndarray] = {}


def read_rgb(path: Path) -> np.ndarray:
    """A picture as an (h, w, 3) uint8 array (kept once read)."""
    path = Path(path)
    if path not in _PICTURES:
        with Image.open(path) as image:
            _PICTURES[path] = np.asarray(image.convert("RGB"))
    return _PICTURES[path]


_STACKS: dict[tuple, np.ndarray] = {}


def forget_pictures() -> None:
    _PICTURES.clear()
    _STACKS.clear()


@dataclass
class Match:
    """The detector picture that best matches a reference picture."""

    frame: int
    dx: int  # the reference (after scaling) sits at (dx, dy) in the detector's
    dy: int
    scale: str  # how the two were brought to one size ("1:1", "ref rows /2 phase 0", ...)
    equal: int
    small: int
    larger: int
    mean: float  # the mean absolute difference per channel, levels
    ties: list[int]
    edge: bool
    size: tuple[int, int]

    @property
    def total(self) -> int:
        return self.equal + self.small + self.larger

    def classes(self) -> str:
        return (f"{self.equal:,} equal, {self.small:,} within {SMALL}, {self.larger:,} "
                f"larger of {self.total:,} (mean {self.mean:.1f} levels; {self.scale})")


def _halve(a: np.ndarray, axis: int, phase: int) -> np.ndarray:
    index = [slice(None)] * a.ndim
    index[axis] = slice(phase, None, 2)
    return a[tuple(index)]


def _variants(ref: np.ndarray, stack: np.ndarray):
    """(label, ref view, stack view) with both at one size, by whole factors of 2."""
    h, w = ref.shape[:2]
    ch, cw = stack.shape[1:3]
    refs = [("", ref)]
    stacks = [("", stack)]
    for axis, mine, theirs, name in ((0, h, ch, "rows"), (1, w, cw, "columns")):
        if mine >= 2 * theirs * 0.9:  # the reference is twice the detector's
            refs = [(f"{lab} ref {name} /2 phase {p}".strip(), _halve(r, axis, p))
                    for lab, r in refs for p in (0, 1)]  # fmt: skip
        elif theirs >= 2 * mine * 0.9:
            stacks = [(f"{lab} detector {name} /2 phase {p}".strip(), _halve(s, axis + 1, p))
                      for lab, s in stacks for p in (0, 1)]  # fmt: skip
    for lr, r in refs:
        for ls, s in stacks:
            yield (f"{lr} {ls}".strip() or "1:1"), r, s


_PLACEMENTS: dict[tuple, tuple[int, int]] = {}


def match_picture(ref: np.ndarray, pictures: dict[int, Path], *, key: str = "",
                  min_overlap: float = 0.85) -> Match | None:  # fmt: skip
    """The frame, scaling and placement of the detector picture with the fewest dots
    differing by more than ``SMALL`` levels from ``ref``. With ``key``, the placement
    found is kept for the next picture of the same sizes (a detector's placement does not
    move); without one it is searched every time."""
    frames = sorted(pictures)
    by_size: dict[tuple[int, int], list[int]] = {}
    for f in frames:
        by_size.setdefault(read_rgb(pictures[f]).shape[:2], []).append(f)
    best: Match | None = None
    for (ch, cw), group in by_size.items():
        paths = tuple(pictures[f] for f in group)
        if paths not in _STACKS:
            _STACKS[paths] = np.stack([read_rgb(p) for p in paths]).astype(np.int16)
        full = _STACKS[paths]
        for label, r, stack in _variants(ref.astype(np.int16), full):
            h, w = r.shape[:2]
            sh, sw = stack.shape[1:3]
            mx, my = max(1, w // 16), max(1, h // 16)
            # The placement is searched on the 24 pictures nearest the reference with the
            # two centred (every 8th dot and line), or at the placement found before.
            cx, cy = (sw - w) // 2, (sh - h) // 2
            x0, y0 = max(0, -cx), max(0, -cy)
            x1, y1 = min(w, sw - cx), min(h, sh - cy)
            near = (np.abs(stack[:, y0 + cy : y1 + cy : 8, x0 + cx : x1 + cx : 8]
                           - r[y0:y1:8, x0:x1:8]).mean(axis=(1, 2, 3)))
            sample = stack[np.sort(np.argsort(near, kind="stable")[:24])]
            cached = _PLACEMENTS.get((key, label, h, w, sh, sw))
            offsets = [(dx, dy) for dy in range(-my, sh - h + my + 1)
                       for dx in range(-mx, sw - w + mx + 1)]  # fmt: skip
            placement, score = None, None
            for dx, dy in [cached] if cached else offsets:
                x0, y0 = max(0, -dx), max(0, -dy)
                x1, y1 = min(w, sw - dx), min(h, sh - dy)
                if x1 <= x0 or y1 <= y0 or (x1 - x0) * (y1 - y0) < min_overlap * w * h:
                    continue
                a = r[y0:y1:4, x0:x1:4]
                c = sample[:, y0 + dy : y1 + dy : 4, x0 + dx : x1 + dx : 4]
                bad = (np.abs(c - a).max(axis=-1) > SMALL).mean(axis=(1, 2)).min()
                if score is None or bad < score:
                    placement, score = (dx, dy), bad
            if placement is None:
                continue
            if key and not cached and score < 0.5 and float(r.std()) > 10:
                # kept only from a picture with something to place and a fair fit
                _PLACEMENTS[(key, label, h, w, sh, sw)] = placement
            dx, dy = placement
            x0, y0 = max(0, -dx), max(0, -dy)
            x1, y1 = min(w, sw - dx), min(h, sh - dy)
            # Every frame on every other dot and line; the closest 8 in full.
            coarse = (np.abs(stack[:, y0 + dy : y1 + dy : 2, x0 + dx : x1 + dx : 2]
                             - r[y0:y1:2, x0:x1:2]).max(axis=-1) > SMALL).sum(axis=(1, 2))
            keep = np.sort(np.argsort(coarse, kind="stable")[:8])
            kept = [group[k] for k in keep]
            d = np.abs(stack[keep, y0 + dy : y1 + dy, x0 + dx : x1 + dx] - r[y0:y1, x0:x1])
            dm = d.max(axis=-1)
            larger = (dm > SMALL).sum(axis=(1, 2))
            # Fewest dots more than SMALL off, then fewest off at all.
            score = larger * (dm[0].size + 1) + (dm > 0).sum(axis=(1, 2))
            i = int(np.argmin(score))
            least = int(larger[i])
            equal = int((dm[i] == 0).sum())
            small = int(((dm[i] > 0) & (dm[i] <= SMALL)).sum())
            # Ties: every frame as close on every other dot and line (a still picture).
            m = Match(kept[i], dx, dy, label, equal, small, least, float(d[i].mean()),
                      [group[j] for j in np.flatnonzero(coarse == coarse[keep[i]])],
                      kept[i] in (frames[0], frames[-1]), (cw, ch))  # fmt: skip
            if best is None or m.larger / max(1, m.total) < best.larger / max(1, best.total):
                best = m
    return best
