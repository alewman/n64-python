# SPDX-License-Identifier: MIT
"""The VI's registers and its line counter: what M1 needs (the VI proper, scan-out and its
filters, is M3).

Source: n64brew: Video Interface, Clock Timing (pinned revisions, CC BY-SA 4.0, facts only,
tier 3).

M1 keeps the registers (the frame-buffer reader takes VI_ORIGIN, VI_WIDTH and VI_CTRL's
type from them) and counts VI_V_CURRENT, because test programs wait on it:

- The VI runs on VCLK, unrelated to the RCP's clock: NTSC VCLK = 48.681818 MHz (DOC,
  X1 x 17/5 with X1 = 4 x 3.579545 MHz). A line lasts H_TOTAL + 1 VCLK cycles (DOC:
  H_TOTAL is the line length in quarter pixels minus one, 4 VCLK per pixel).
- V_CURRENT holds the half-line in bits 9-1, "sampled once per line": progressive modes
  (V_TOTAL odd) count 0, 2, 4, ... up to V_TOTAL - 1 (DOC). Interlace's field bit and the
  odd-field offset are M3's: here FIELD stays 0 (HYPOTHESIS).
- The counter is fixed at 0 while VI_CTRL's type is 0 (DOC).
- Writing VI_V_CURRENT clears the VI interrupt (DOC); V_CURRENT == V_INTR raises it (DOC),
  checked when the counter is read or the board asks (``update``).

Time is exact rational arithmetic on the two crystals: board time is in half-PClocks of
93.75 MHz (187.5 M per second); VCLK is 48681818.18... = 535500000 / 11 per second.
"""

from __future__ import annotations

from .mi import VI as MI_VI

CTRL, ORIGIN, WIDTH, V_INTR, V_CURRENT, BURST, V_TOTAL, H_TOTAL = range(8)
H_TOTAL_LEAP, H_VIDEO, V_VIDEO, V_BURST, X_SCALE, Y_SCALE = range(8, 14)

HALF_PCLOCKS_PER_SECOND = 187_500_000  # 2 x 93.75 MHz (DOC: Clock Timing)
VCLK_NTSC = (535_500_000, 11)  # 48.681818 MHz as a fraction (DOC: X1 x 17 / 5)


class VI:
    def __init__(self, mi) -> None:
        self.mi = mi
        self.regs = [0] * 14
        self.regs[V_INTR] = 0x3FF  # DOC: default 0x3FF
        self.epoch = 0  # board time from which lines are counted
        self.last_line = -1

    def _half_line(self, now: int) -> int:
        ctrl, v_total, h_total = self.regs[CTRL], self.regs[V_TOTAL], self.regs[H_TOTAL]
        if ctrl & 3 == 0 or h_total == 0:
            return 0
        num, den = VCLK_NTSC
        vclks = (now - self.epoch) * num // (den * HALF_PCLOCKS_PER_SECOND)
        lines = vclks // ((h_total & 0xFFF) + 1)
        per_field = ((v_total & 0x3FF) + 1) // 2 or 1
        return (lines % per_field) * 2

    def update(self, now: int) -> None:
        line = self._half_line(now)
        if line != self.last_line:
            self.last_line = line
            if line == (self.regs[V_INTR] & 0x3FE):
                self.mi.raise_(MI_VI)

    def read(self, offset: int, now: int) -> int:
        number = (offset >> 2) & 0xF
        if number == V_CURRENT:
            self.update(now)
            return self._half_line(now)
        return self.regs[number] if number < len(self.regs) else 0

    def write(self, offset: int, value: int, now: int) -> None:
        number = (offset >> 2) & 0xF
        if number == V_CURRENT:
            self.mi.lower(MI_VI)
            return
        if number < len(self.regs):
            if number in (CTRL, H_TOTAL, V_TOTAL) and self.regs[CTRL] & 3 == 0:
                self.epoch = now  # the counter starts when the VI is turned on (HYPOTHESIS)
            self.regs[number] = value & 0xFFFFFFFF


__all__ = ["VI"]
