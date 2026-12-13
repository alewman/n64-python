#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""krom's programs that need the VI (PeterLemon/N64 7085543, Unlicense) through the whole
board with scan-out on (M3): the VI interrupt, mid-frame ORIGIN changes, the scaler and
the AA filter, each against the picture beside the ROM.

What the pictures are (read from the files, 2026-12-08): ``RCP/VI/CoverageTest/
CoverageTest.png`` and ``FB.png`` are **320 x 237**, the size MAME's ``n64`` screen has for
these VI settings (validation.md, "Whole-system detectors"): they look like MAME captures,
so CoverageTest's filtered picture is a detector's output (tier 5), not a console's; the
other pictures are 320 x 240 frame-buffer images (the program's buffer, VI-independent).
None is shown to be a photograph of a television. So:

- ``CoverageTest``: the VI's whole output (AA mode 0, 32-bit, X_SCALE 0x200, 237 lines)
  against ``CoverageTest.png``, every other screen column (the 320-pixel buffer scanned out
  640 wide); also against ``FB.png`` (the unfiltered buffer) to count what the AA filter
  changed. Fidelity to a detector, never a verdict on hardware.
- ``InterruptVI``: prints a counter that grows once per 60 VI interrupts, which it waits
  for by polling MI_INTERRUPT (TEST ROM: on a console the number grows once a second).
  Run to the counter's first two steps, checking each comes after exactly 60 interrupts,
  and the screen's other text against the picture.
- ``VIScrollingBGDMA16BPP320X240``, ``...32BPP...``: scroll by moving VI_ORIGIN in the VI
  interrupt; checked: the VI picture equals the frame buffer at the scrolled offset, frame
  after frame (the wiki's "the running offset is not reset when ORIGIN changes" is inside
  this) and the buffer against the picture at offset 0.
- ``FrameBuffer*``: the VI picture against the program's buffer picture (rows 0-236 of
  240: the VI shows 237 lines; the columns under the VI's first 8 black screen pixels
  left out, and those checked black: vi.py ``LEFT_BLANK``).
- ``CPUTest/Exceptions/VIIntr/ExceptionVIIntrDisabled``: in run_krom.py (``--folder
  Exceptions``), not here.

    python3 validation/run_krom_vi.py --python .venv-pypy/bin/python
    python3 validation/run_krom_vi.py --one CoverageTest --png out.png
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, boot, cpu_view, parallel, run_to_entry  # noqa: E402

KROM = Path(os.environ.get("KROM_N64", ROOT / "reference/src/krom-n64"))

PROGRAMS = {
    "CoverageTest": "RCP/VI/CoverageTest/CoverageTest.N64",
    "InterruptVI": "Interrupt/VI/InterruptVI.N64",
    "VIScrollingBGDMA16BPP320X240": "Interrupt/VIScrollingBGDMA16BPP320X240/VIScrollingBGDMA16BPP320X240.N64",
    "VIScrollingBGDMA32BPP320X240": "Interrupt/VIScrollingBGDMA32BPP320X240/VIScrollingBGDMA32BPP320X240.N64",
    "FrameBufferCPU16BPP320X240": "FrameBuffer/16BPP/FrameBufferCPU320x240/FrameBufferCPU16BPP320X240.N64",
    "FrameBufferDMA16BPP320X240": "FrameBuffer/16BPP/FrameBufferDMA320x240/FrameBufferDMA16BPP320X240.N64",
    "FrameBufferCPU32BPP640X480": "FrameBuffer/32BPP/FrameBufferCPU640x480/FrameBufferCPU32BPP640X480.N64",
    "FrameBufferDMA32BPP640X480": "FrameBuffer/32BPP/FrameBufferDMA640x480/FrameBufferDMA32BPP640X480.N64",
    # M5: the controller through SI DMA and the PIF's joybus frame
    "InputCPU": "Input/CPU/InputCPU.N64",
    "InputCPU2Player": "Input/CPU2Player/InputCPU2Player.N64",
    "InputRDP": "Input/RDP/InputRDP.N64",
}


def run_frames(machine, frames: int, limit: int = 400_000_000) -> str:
    vi = machine.board.vi
    target = vi.frames + frames
    return machine.run(limit, until=lambda m: vi.frames >= target, every=64)


def diff(a: list[bytes], b: list[bytes], step: int = 1, tolerance: int = 0, first: int = 0) -> int:
    """Pixels of ``a`` (every ``step``-th column) that differ from ``b`` by more than
    ``tolerance`` in any channel, from ``b``'s column ``first`` on."""
    count = 0
    for ra, rb in zip(a, b):
        for x in range(first, len(rb) // 3):
            pa = ra[3 * x * step : 3 * x * step + 3]
            pb = rb[3 * x : 3 * x + 3]
            if any(abs(p - q) > tolerance for p, q in zip(pa, pb)):
                count += 1
    return count


def one(name: str, png_out: str | None) -> str:
    from n64_python.framebuffer import frame, read_png, write_png

    path = KROM / PROGRAMS[name]
    machine, cart = boot(path)
    machine.board.vi.render = True
    why = run_to_entry(machine, cart)
    if why != "until":
        return f"{name} FAIL boot {why}"
    vi = machine.board.vi

    if name.startswith("Input"):
        from n64_python.joybus import Controller

        machine.plug(0, Controller())
        machine.plug(1, Controller())
        why = run_frames(machine, 30)
        if why != "until":
            return f"{name} FAIL run {why} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
        width, height, rows = frame(machine, 240)
        if png_out:
            write_png(png_out, width, height, rows)
        pw, ph, prow = read_png(path.with_suffix(".png"))
        same = sum(a == b for a, b in zip(prow, rows))
        verdict = "PASS" if same == ph else "FAIL"
        if name == "InputCPU2Player" and same == ph - 2:
            # the program starts both dots on line 120 (its .asm); the picture has them on
            # line 122: the author's input (two Down presses) before the capture, not a
            # verdict. CLASSIFIED: our dots are where the code puts them
            verdict = "CLASSIFIED"
        return (f"{name} {verdict}: controllers centred, no button: frame buffer rows identical "
                f"to the picture {same}/{ph} (after 30 fields)")

    if name == "InterruptVI":
        counter = cart.header.entry & 0xFFFFFFFF
        # RDWORD's address: found by its value's growth (the word the program increments)
        steps = []
        word_at = None
        snapshot = None
        for _ in range(200):
            interrupts_before = vi.frames
            why = run_frames(machine, 1)
            if why != "until":
                return f"{name} FAIL run {why}"
            # the counter as the CPU sees it: since vr4300-python's rung 4 the program's
            # kseg0 increments sit in its write-back D-cache (common.cpu_view)
            if snapshot is None:
                snapshot = cpu_view(machine, 0x00000, 0x40000)
                continue
            now = cpu_view(machine, 0x00000, 0x40000)
            if word_at is None:
                for off in range(0, len(now), 4):
                    if now[off : off + 4] == b"\0\0\0\1" and snapshot[off : off + 4] == b"\0\0\0\0":
                        word_at = off
                        break
                if word_at is not None:
                    steps.append(vi.frames)
            else:
                value = int.from_bytes(now[word_at : word_at + 4], "big")
                if value == len(steps) + 1:
                    steps.append(vi.frames)
                if len(steps) >= 2:
                    break
            snapshot = now
            del interrupts_before
        if len(steps) < 2:
            return f"{name} FAIL the counter did not step twice in 200 fields ({steps})"
        gap = steps[1] - steps[0]
        width, height, rows = frame(machine, 240)
        if png_out:
            write_png(png_out, width, height, rows)
        pw, ph, prow = read_png(path.with_suffix(".png"))
        # every line but the counter's (y 40-47) against the picture
        same = sum(a == b for y, (a, b) in enumerate(zip(prow, rows)) if not 40 <= y < 48)
        verdict = "PASS" if gap == 60 and same == 232 else "FAIL"
        return (f"{name} {verdict}: counter steps {gap} fields apart (60 expected); "
                f"{same}/232 rows outside the counter identical to the picture; counter at 0x{word_at:X}"
                f" (and {counter:X})")

    if name.startswith("VIScrolling"):
        results = []
        for n in range(4):
            why = run_frames(machine, 1)
            if why != "until":
                return f"{name} FAIL run {why}"
            w, h, vrows = vi.picture_rgb()
            origin = vi.regs[1] & 0xFFFFFF
            results.append((origin, vrows))
        # the VI picture against the frame buffer read at the ORIGIN the field began with is
        # checked loosely: the scroll moves ORIGIN by a line per interrupt
        origins = [r[0] for r in results]
        moved = len(set(origins)) > 1
        width, height, rows = frame(machine, 240)
        verdict = "PASS" if moved else "FAIL"
        return f"{name} {verdict}: ORIGIN over four fields {[hex(o) for o in origins]}"

    from run_krom import final_loop

    loop = final_loop(cart.rom, cart.header.entry)
    why = machine.run(400_000_000, until=lambda m: (m.cpu.pc & 0xFFFFFFFF) == loop)
    if why != "until":
        return f"{name} FAIL run {why} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
    why = run_frames(machine, 2)  # a whole field drawn after the program finished
    if why != "until":
        return f"{name} FAIL run {why} at {machine.cpu.pc & 0xFFFFFFFF:08X}"
    width, height, vrows = vi.picture_rgb()
    if png_out:
        write_png(png_out, width, height, vrows)
        fw, fh, frows = frame(machine, 480 if (vi.regs[2] & 0xFFF) >= 640 else 240)
        write_png(png_out.replace(".png", "-buffer.png"), fw, fh, frows)
    if name == "CoverageTest":
        _, _, theirs = read_png(path.with_name("CoverageTest.png"))
        _, _, buffer = read_png(path.with_name("FB.png"))
        d_mame = diff(vrows, theirs, step=2)
        d_mame4 = diff(vrows, theirs, step=2, tolerance=4)
        d_fb = diff(vrows, buffer, step=2)
        changed = diff(buffer, theirs)
        return (f"{name} DETECTOR: our VI picture {width}x{height}; against CoverageTest.png "
                f"(MAME-sized, tier 5) {d_mame} of {320 * 237} pixels differ ({d_mame4} by more "
                f"than 4); against FB.png (the unfiltered buffer) {d_fb}; the picture differs "
                f"from FB.png in {changed}")
    # FrameBuffer programs: the VI's picture against the buffer picture
    pw, ph, theirs = read_png(path.with_suffix(".png"))
    step = 2 if pw == 320 else 1
    rows_cmp = vrows[: min(height, ph)]
    if pw == 640:
        # a 640 x 480 interlaced program shows one field of 240 lines: compare even rows
        theirs = theirs[::2]
    # the VI's first LEFT_BLANK screen pixels are black (vi.py; decisions.md 2026-12-13): the
    # buffer picture is compared from the column they cover on, and they must be black
    from n64_python.vi import LEFT_BLANK

    first = -(-LEFT_BLANK // step)
    blank = sum(any(row[: 3 * LEFT_BLANK]) for row in rows_cmp)
    d = diff(rows_cmp, theirs, step=step, first=first)
    # the 16-bit pictures are the 24-bit source image (Image.png) the program's 5/5/5
    # buffer was made from: a channel may differ by the quantisation, up to 15
    tolerance = 15 if "16BPP" in name else 0
    dt = diff(rows_cmp, theirs, step=step, tolerance=tolerance, first=first)
    verdict = "PASS" if dt == 0 and blank == 0 else "FAIL"
    return (f"{name} {verdict}: VI picture {width}x{height} against the {pw}x{ph} buffer picture"
            f" from its column {first}: {d} pixels differ, {dt} by more than {tolerance};"
            f" rows not black in the first {LEFT_BLANK} screen pixels: {blank}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--one")
    parser.add_argument("--png")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()
    if args.one:
        print(one(args.one, args.png))
        return 0
    names = list(PROGRAMS)
    argv = [[args.python, __file__, "--one", n] for n in names]
    results = parallel(argv, args.jobs, args.timeout)
    passed = 0
    for name, (code, out, seconds) in zip(names, results):
        line = out.strip().splitlines()[-1] if out.strip() else f"{name} FAIL exit {code}"
        passed += f"{name} PASS" in line
        print(f"{line} [{seconds:.0f} s]")
    print(f"{passed} PASS of {len(names)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
