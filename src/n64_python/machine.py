# SPDX-License-Identifier: MIT
"""The N64: a machine row, the board's parts, the pinned VR4300 core, and the run loop (M1).

Order of record (the charter's single interleaving for x-python): the CPU domain steps one
instruction at a time; every other part acts inside the CPU's bus requests (register
accesses, DMA starts) or is brought up to the CPU's time when the CPU looks at it
(``update`` on a register read). In M1 nothing runs on its own clock that the CPU cannot
see only through a register: the RSP and RDP are idle, the VI only counts lines, the PI's
DMA retires on time when looked at. This is the sync-point list of the handoff brief
reduced to what exists: every non-RDRAM SysAD transaction is a point where the board's
parts are brought to the CPU's time.

Board time is the core's: half-PClocks (``cpu.time``).
"""

from __future__ import annotations

from dataclasses import dataclass

from vr4300_python import VR4300
from vr4300_python.cpu import PRID_LATE

from .boot import functional_boot
from .bus import Bus, Freeze
from .cartridge import Cartridge
from .mi import MI, VERSION_RETAIL
from .pi import PI
from .rdram import MIB, Rdram
from .sp import SPInterface
from .vi import VI


@dataclass(frozen=True)
class MachineRow:
    """A machine is a row, not a mode (start-here.md): region, memory, CPU and RCP
    revisions. M1 builds the NTSC row; PAL and MPAL change the VI's clock and the CIC."""

    region: str = "NTSC"
    memory_mib: int = 4  # decision taken in advance: 4 MiB by default, 8 MiB a row
    vr4300_prid: int = PRID_LATE
    mi_version: int = VERSION_RETAIL


class Board:
    """The parts the board owns in M1."""

    def __init__(self, row: MachineRow, now) -> None:
        self.rdram = Rdram(row.memory_mib * MIB)
        self.mi = MI(row.mi_version)
        self.pi = PI(self.rdram, self.mi)
        self.sp = SPInterface(self.rdram, self.mi)
        self.vi = VI(self.mi)
        self.bus = Bus(self.rdram, self.mi, self.pi, self.sp, self.vi, now)


class N64:
    def __init__(self, row: MachineRow = MachineRow()) -> None:
        self.row = row
        self.board = Board(row, self.now)
        self.cpu = VR4300(self.board.bus, prid=row.vr4300_prid)
        # the MI's line drives the VR4300's Int0 (mi.py); the other pins are not wired (M1)
        self.board.mi.listener = lambda level: self.cpu.set_interrupt_pins(1 if level else 0)
        self.cartridge: Cartridge | None = None
        self.frozen: Freeze | None = None
        self.instructions = 0

    def now(self) -> int:
        return self.cpu.time

    def insert(self, cart: Cartridge) -> None:
        self.cartridge = cart
        self.board.pi.devices.insert(0, cart)

    def boot(self, cart: Cartridge, **options) -> None:
        """Power on with ``cart`` and leave the machine at its IPL3's first instruction."""
        self.insert(cart)
        functional_boot(self, cart, **options)

    def step(self) -> None:
        self.cpu.step()
        self.instructions += 1

    def run(self, limit: int, until=None, every: int = 1) -> str:
        """Run at most ``limit`` instructions. ``until(machine)`` is asked every ``every``
        instructions and stops the run when true. Returns why it stopped: "until",
        "limit", or "frozen" (``self.frozen`` names the request no one answered)."""
        cpu = self.cpu
        step = cpu.step
        done = 0
        try:
            while done < limit:
                for _ in range(every):
                    step()
                done += every
                if until is not None and until(self):
                    self.instructions += done
                    return "until"
        except Freeze as freeze:
            self.frozen = freeze
            self.instructions += done
            return "frozen"
        self.instructions += done
        return "limit"


__all__ = ["Board", "MachineRow", "N64"]
