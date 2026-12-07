# SPDX-License-Identifier: MIT
"""The N64: a machine row, the board's parts, the pinned cores (VR4300, RSP), and the run
loop (M1, M2a; the RDP's interface and FILL/COPY, M4a).

Order of record (the charter's single interleaving for x-python): the CPU domain steps one
instruction at a time; after each, the RSP domain (when not halted) runs every instruction
that completes by the CPU's time (sp.py, ``sync``: one per RCP cycle). Every other part acts
inside the CPU's bus requests (register accesses, DMA starts) or is brought up to the CPU's
time when the CPU looks at it (``update`` on a register read); the RSP is also brought up
to the CPU's time before every CPU access to RCP space (bus.py), so what the CPU reads
there is in time order. The RDP (M4a) performs a transfer's commands inside the register
write that starts it (rdp/interface.py), the VI only counts lines, the PI's DMA retires on
time when looked at. This is the sync-point list of the handoff brief reduced
to what exists: every non-RDRAM SysAD transaction, and every CPU instruction while the RSP
runs, is a point where the board's parts are brought to the CPU's time.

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
from .rdp import DPC
from .rdram import MIB, Rdram
from .sp import STATUS_HALTED, SPInterface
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
    """The parts the board owns (M1; the SP interface and its RSP, M2a; the RDP, M4a)."""

    def __init__(self, row: MachineRow, now) -> None:
        self.rdram = Rdram(row.memory_mib * MIB)
        self.mi = MI(row.mi_version)
        self.pi = PI(self.rdram, self.mi)
        self.sp = SPInterface(self.rdram, self.mi, now)
        self.vi = VI(self.mi)
        self.rdp = DPC(self.rdram, self.mi, self.sp.dmem, now)
        self.bus = Bus(self.rdram, self.mi, self.pi, self.sp, self.vi, self.rdp, now)
        self.sp.dpc = self.rdp  # the RSP's c8-c15 (DOC: RSP Interface)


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
        sp = self.board.sp
        if not sp.status & STATUS_HALTED:
            sp.sync(self.cpu.time)
        self.instructions += 1

    def run(self, limit: int, until=None, every: int = 1) -> str:
        """Run at most ``limit`` instructions. ``until(machine)`` is asked every ``every``
        instructions and stops the run when true. Returns why it stopped: "until",
        "limit", or "frozen" (``self.frozen`` names the request no one answered)."""
        cpu = self.cpu
        step = cpu.step
        sp = self.board.sp
        done = 0
        try:
            while done < limit:
                for _ in range(every):
                    step()
                    if not sp.status & STATUS_HALTED:
                        sp.sync(cpu.time)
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
