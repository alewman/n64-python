# SPDX-License-Identifier: MIT
"""Register blocks kept as plain storage so that boot code and test programs can write and
read them: the DPS span-buffer test registers (0x04200000; the DPC command registers are the
RDP's interface since M4a: rdp/interface.py). The SI and PIF RAM moved to pif.py (M5), the
AI to ai.py (M3).

Sources: n64brew: Serial Interface, PIF-NUS, Audio Interface, Reality Display Processor/
Interface (pinned revisions, CC BY-SA 4.0, facts only, tier 3). What each block does here
is named; everything else is HYPOTHESIS until its milestone.
"""

from __future__ import annotations


class RegisterFile:
    """``count`` 32-bit registers mirrored over the block; reads give what was written."""

    def __init__(self, name: str, count: int, reset: dict[int, int] | None = None) -> None:
        self.name = name
        self.regs = [0] * count
        for number, value in (reset or {}).items():
            self.regs[number] = value

    def read(self, offset: int) -> int:
        return self.regs[(offset >> 2) % len(self.regs)]

    def write(self, offset: int, value: int) -> None:
        self.regs[(offset >> 2) % len(self.regs)] = value & 0xFFFFFFFF


__all__ = ["RegisterFile"]
