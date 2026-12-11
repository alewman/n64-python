# SPDX-License-Identifier: MIT
"""The ISViewer: a test host's debug device on the PI bus, never a console part.

The IS-Viewer 64 was a development board; no retail console has one. nemu64-test sends its
text through it (validation/run_nemu64.py, module notes): 64 KiB of halfwords at
0x13FF0000, read back as written; a write to the length's low halfword (0x13FF0016) emits
that many bytes from 0x13FF0020. It lives in the package (moved from run_nemu64.py on
2026-12-10) so the save state can name it: a state taken with one fitted carries it as the
PI device kind ``0x80`` (docs/savestate.md).
"""

from __future__ import annotations

ISV_BASE = 0x13FF0000
ISV_SIZE = 0x10000
ISV_LEN_LOW = 0x13FF0016  # the low halfword of the length register at 0x13FF0014
ISV_BUF = 0x13FF0020


class ISViewer:
    """A test-host debug device on the PI bus (module notes): read16/write16."""

    def __init__(self) -> None:
        self.mem = bytearray(ISV_SIZE)
        self.text: list[str] = []
        self.changed = False

    def read16(self, address: int) -> int | None:
        offset = (address & ~1) - ISV_BASE
        if 0 <= offset < ISV_SIZE:
            return (self.mem[offset] << 8) | self.mem[offset + 1]
        return None

    def write16(self, address: int, value: int) -> bool:
        offset = (address & ~1) - ISV_BASE
        if not 0 <= offset < ISV_SIZE:
            return False
        self.mem[offset] = (value >> 8) & 0xFF
        self.mem[offset + 1] = value & 0xFF
        if address & ~1 == ISV_LEN_LOW:
            length = ((self.mem[0x14] << 24) | (self.mem[0x15] << 16) | value) & 0xFFFF
            start = ISV_BUF - ISV_BASE
            self.text.append(self.mem[start : start + length].decode("utf-8", "replace"))
            self.changed = True
        return True

    def output(self) -> str:
        return "".join(self.text)


__all__ = ["ISV_BASE", "ISV_BUF", "ISV_LEN_LOW", "ISV_SIZE", "ISViewer"]
