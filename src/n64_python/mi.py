# SPDX-License-Identifier: MIT
"""The MI (MIPS Interface, 0x04300000): RDRAM access modes, the version, the interrupt
controller (M1).

Source: n64brew: MIPS Interface (pinned revision, CC BY-SA 4.0, facts only, tier 3).

- MI_MODE: repeat ("init") mode with its count, EBus mode, upper mode; writing bit 11
  clears the DP interrupt. Set/clear pairs: 1 acts, 0 does nothing, both leave the state
  (DOC). Repeat mode clears itself after one Rambus write (DOC; ``Bus`` performs it).
- MI_VERSION: 0x02020102, "most consoles report" it (DOC); a machine-row value.
- MI_INTERRUPT (read-only) and MI_MASK: six sources, SP SI AI VI PI DP in bits 0-5
  (DOC). Masking gates only the CPU line; unmasking a pending source raises the line at
  once (DOC: interfaces.md). The line drives the VR4300's Int0: every change of the
  interrupt or mask state calls ``listener`` with the line's level (the machine passes it
  to the core's ``set_interrupt_pins``, vr4300-python rung 2).
- The registers decode only the low four address bits (mirror mask 0x1FFFF0, DOC).
"""

from __future__ import annotations

SP, SI, AI, VI, PI, DP = 1, 2, 4, 8, 16, 32
SOURCE_NAMES = {SP: "SP", SI: "SI", AI: "AI", VI: "VI", PI: "PI", DP: "DP"}

MODE_REPEAT = 1 << 7
MODE_EBUS = 1 << 8
MODE_UPPER = 1 << 9

#: MI_VERSION on most retail consoles (DOC); 0x01010101 is what MAME 0.285 reads back
#: (OBSERVED, scripts/mame_handover.py), a detector's value, not a console's.
VERSION_RETAIL = 0x02020102


class MI:
    def __init__(self, version: int = VERSION_RETAIL) -> None:
        self.version = version
        self.mode = 0  # bits 0-6 repeat count, 7 repeat, 8 EBus, 9 upper (read layout)
        self.interrupt = 0
        self.mask = 0
        self.listener = None  # called with the Int0 level whenever it may have changed

    # -- the interrupt controller --------------------------------------------------------

    @property
    def line(self) -> bool:
        """The level on the VR4300's Int0 pin."""
        return bool(self.interrupt & self.mask)

    def raise_(self, source: int) -> None:
        self.interrupt |= source
        self._changed()

    def lower(self, source: int) -> None:
        self.interrupt &= ~source
        self._changed()

    def _changed(self) -> None:
        if self.listener is not None:
            self.listener(self.line)

    # -- registers -----------------------------------------------------------------------

    def read(self, offset: int) -> int:
        number = (offset >> 2) & 3
        if number == 0:
            return self.mode
        if number == 1:
            return self.version
        if number == 2:
            return self.interrupt
        return self.mask

    def write(self, offset: int, value: int) -> None:
        number = (offset >> 2) & 3
        if number == 0:
            mode = (self.mode & ~0x7F) | (value & 0x7F)  # the repeat count is written as is
            mode = _set_clear(mode, value, set_bit=8, clear_bit=7, target=MODE_REPEAT)
            mode = _set_clear(mode, value, set_bit=10, clear_bit=9, target=MODE_EBUS)
            mode = _set_clear(mode, value, set_bit=13, clear_bit=12, target=MODE_UPPER)
            self.mode = mode
            if value & (1 << 11):
                self.lower(DP)
        elif number == 3:
            mask = self.mask
            for n in range(6):  # pairs: clear in bit 2n, set in bit 2n+1 (DOC)
                mask = _set_clear(mask, value, set_bit=2 * n + 1, clear_bit=2 * n, target=1 << n)
            self.mask = mask
            self._changed()
        # MI_VERSION and MI_INTERRUPT are read-only (DOC)

    # -- what the bus asks -----------------------------------------------------------------

    @property
    def repeat(self) -> bool:
        return bool(self.mode & MODE_REPEAT)

    @property
    def ebus(self) -> bool:
        return bool(self.mode & MODE_EBUS)

    @property
    def upper(self) -> bool:
        return bool(self.mode & MODE_UPPER)

    def repeat_done(self) -> None:
        """Repeat mode clears itself after a single Rambus write (DOC)."""
        self.mode &= ~MODE_REPEAT


def _set_clear(state: int, value: int, *, set_bit: int, clear_bit: int, target: int) -> int:
    """A set/clear pair: one of them acts, both or neither leave the state (DOC)."""
    set_, clear = (value >> set_bit) & 1, (value >> clear_bit) & 1
    if set_ and not clear:
        return state | target
    if clear and not set_:
        return state & ~target
    return state


__all__ = ["AI", "DP", "MI", "PI", "SI", "SP", "VI", "VERSION_RETAIL"]
