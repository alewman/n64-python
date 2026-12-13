#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A cartridge run on the board (validation/run_cart.py) matched to a detector's run of the
same cartridge and presses (detectors.py), picture by picture.

    python3 validation/cart_compare.py BOARD_DIR ARES_DIR --offset 52 [--first F] [--last F]
        [--step 30] [--window 12] [--sheet OUT.png]

For each board picture ``field-NNNNN.png`` (every ``--step``th from ``--first`` to
``--last``) the detector frames ``N + offset - window .. N + offset + window`` are
searched (``detectors.match_picture``) and one line printed: the board field, the best
frame and its distance from N + offset, the placement, the dots more than 4 levels apart of
all compared, the mean difference. The offset is the constant lag between the board's
field count and ares's frame count for a title (docs/status.md, "M6, seventh sitting").
``--sheet`` writes the pairs side by side (board left, detector right) for reading by eye.

A detector, never a judge: every line is OBSERVED (tier 5). Needs numpy and Pillow
(system CPython).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detectors  # noqa: E402


def block_levels(ref, theirs, m) -> str:
    """The largest difference of 40 x 24 block means (levels, every channel) between the
    pair at the match's placement, columns 8 to 632 only (the border ares leaves black):
    a measure that noise and dither, which no two generators draw dot for dot, leave
    alone. Only for 1:1 matches (the cartridges' pictures are)."""
    if m.scale != "1:1":
        return "-"
    h, w = ref.shape[:2]
    x0, y0 = max(0, -m.dx), max(0, -m.dy)
    x1, y1 = min(w, theirs.shape[1] - m.dx), min(h, theirs.shape[0] - m.dy)
    a = ref[y0:y1, x0:x1].astype(float)
    b = theirs[y0 + m.dy : y1 + m.dy, x0 + m.dx : x1 + m.dx].astype(float)
    a, b = a[:, 8 : 632 - x0], b[:, 8 : 632 - x0]
    hh, ww = (a.shape[0] // 24) * 24, (a.shape[1] // 40) * 40
    da = a[:hh, :ww].reshape(hh // 24, 24, ww // 40, 40, 3).mean(axis=(1, 3))
    db = b[:hh, :ww].reshape(hh // 24, 24, ww // 40, 40, 3).mean(axis=(1, 3))
    return f"blocks max {abs(da - db).max():.1f}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("board", type=Path)
    parser.add_argument("detector", type=Path)
    parser.add_argument("--offset", type=int, required=True)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--last", type=int, default=1 << 30)
    parser.add_argument("--step", type=int, default=30)
    parser.add_argument("--window", type=int, default=12)
    parser.add_argument("--sheet", type=Path)
    args = parser.parse_args()
    shots = detectors.load(args.detector)
    fields = sorted(int(p.stem.removeprefix("field-")) for p in args.board.glob("field-*.png"))
    fields = [f for f in fields if args.first <= f <= args.last and (f - args.first) % args.step == 0]
    print(shots.label)
    print("field  frame  lag  dx  dy  larger/total  mean")
    pairs = []
    for f in fields:
        ref = detectors.read_rgb(args.board / f"field-{f:05d}.png")
        centre = f + args.offset
        window = {n: p for n, p in shots.pictures.items() if abs(n - centre) <= args.window}
        if not window or float(ref.std()) < 1:
            continue
        m = detectors.match_picture(ref, window, key="cart")
        if m is None:
            continue
        blocks = block_levels(ref, detectors.read_rgb(shots.pictures[m.frame]), m)
        print(f"{f:5d}  {m.frame:5d}  {m.frame - centre:+3d}  {m.dx:3d} {m.dy:3d}"
              f"  {m.larger:6d}/{m.total:6d}  {m.mean:5.1f}  {blocks}", flush=True)
        pairs.append((f, m.frame))
        detectors.forget_pictures()
    if args.sheet and pairs:
        from PIL import Image, ImageDraw

        tiles = []
        for f, n in pairs:
            a = Image.open(args.board / f"field-{f:05d}.png").convert("RGB").resize((320, 240))
            b = Image.open(shots.pictures[n]).convert("RGB").resize((320, 240))
            tile = Image.new("RGB", (640, 240))
            tile.paste(a, (0, 0))
            tile.paste(b, (320, 0))
            ImageDraw.Draw(tile).text((4, 4), f"board {f} / ares {n}", fill=(255, 255, 0))
            tiles.append(tile)
        cols = 3
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * 640, rows * 240))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * 640, (i // cols) * 240))
        sheet.save(args.sheet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
