# SPDX-License-Identifier: MIT
"""The N64: a machine row, the board's parts, the pinned cores (VR4300, RSP), and the run
loop (M1, M2a; the RDP's interface and FILL/COPY, M4a).

Order of record (the charter's single interleaving for x-python): the CPU domain steps one
instruction at a time; after each, the RSP domain (when not halted) runs every instruction
that completes by the CPU's time (sp.py, ``sync``: one per RCP cycle). Every other part acts
inside the CPU's bus requests (register accesses, DMA starts), at its own due time between
two instructions (``Board.timed``), or is brought up to the CPU's time when the CPU accesses
its registers (``update``); the RSP is also brought up to the CPU's time before every CPU
access to RCP space (bus.py). One exception to time order: a read of MI_INTERRUPT brings up
the RSP only, so an interrupt that the VI, AI, SI, PI or RDP raises within the reading
instruction shows at the next one (HYPOTHESIS that no program can tell; open). The RDP
(M4a) performs a transfer's commands inside the register write that starts it
(rdp/interface.py), the VI only counts lines. This is the sync-point list of the handoff
brief reduced to what exists: every non-RDRAM SysAD transaction, and every CPU instruction while the RSP
runs, is a point where the board's parts are brought to the CPU's time.

Board time is the core's: half-PClocks (``cpu.time``).
"""

from __future__ import annotations

from dataclasses import dataclass

from vr4300_python import VR4300
from vr4300_python.cpu import PRID_LATE

from .ai import AI
from .boot import functional_boot
from .bus import Bus, Freeze
from .cartridge import Cartridge
from .cic import CIC
from .mi import MI, VERSION_RETAIL
from .pi import PI
from .pif import PIF, SI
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
        self.vi = VI(self.mi, self.rdram)
        self.ai = AI(self.mi, self.rdram)
        self.pif = PIF()
        self.pif.clock = lambda: now() / 187_500_000  # seconds of board time (joybus devices)
        self.si = SI(self.pif, self.rdram, self.mi)
        self.rdp = DPC(self.rdram, self.mi, self.sp.dmem, now)
        self.bus = Bus(self.rdram, self.mi, self.pi, self.sp, self.vi, self.rdp, now,
                       ai=self.ai, si=self.si)
        self.sp.dpc = self.rdp  # the RSP's c8-c15 (DOC: RSP Interface)
        self.next_event = 1 << 62
        self.vi.wake = self.ai.wake = self.si.wake = self.rdp.wake = self._wake
        self.pi.wake = self._wake

    def _wake(self, when: int) -> None:
        """A part scheduled something: the run loop looks again by ``when``."""
        if when < self.next_event:
            self.next_event = when

    def timed(self, now: int) -> None:
        """Bring the parts that act on their own clocks (the VI's lines, the AI's buffers,
        the SI's transfers, the PI's DMA end and posted write) to ``now`` and note when the
        next of them is due (M3, M5; the PI's DMA since 2026-12-09, its posted write since
        2026-12-23). The run loop calls it when the CPU's time passes ``next_event``; an
        access to a part's own registers also brings that part up to time first."""
        vi, ai, si, rdp, pi = self.vi, self.ai, self.si, self.rdp, self.pi
        due = pi.next_event()  # the DMA's end and its interrupt, or a write leaving the bus
        if due and now >= due:
            pi.update(now)
        if now >= vi.next_event:
            vi.update(now)
        if now >= ai.next_event:
            ai.update(now)
        if now >= si.next_event:
            si.update(now)
        if now >= rdp.next_event:  # the RDP's SYNC_FULLs (M4c)
            rdp.update(now)
        self.next_event = min(vi.next_event, ai.next_event, si.next_event, rdp.next_event,
                              pi.next_event() or 1 << 62)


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
        """The cartridge on PI domain 1, and its CIC on the PIF's two wires (cic.py)."""
        self.cartridge = cart
        self.board.pi.devices.insert(0, cart)
        self.board.pif.cic = CIC.for_cartridge(cart)

    def plug(self, port: int, device) -> None:
        """A joybus device on a controller port (0-3): a ``joybus.Controller``, or None."""
        self.board.pif.plug(port, device)

    def fit_saves(self, eeprom=None, rtc=None, sram=None, flash=None) -> None:
        """The cartridge's save chips, as the host's metadata says (controllers-saves.md:
        the board never guesses): EEPROM and RTC on joybus channel 4, SRAM or FlashRAM on
        PI domain 2 (M5)."""
        from .pif import CartridgeChannel

        if eeprom is not None or rtc is not None:
            self.board.pif.plug(4, CartridgeChannel(eeprom, rtc))
        for chip in (sram, flash):
            if chip is not None:
                self.board.pi.devices.append(chip)

    def boot(self, cart: Cartridge, **options) -> None:
        """Power on with ``cart`` and leave the machine at its IPL3's first instruction."""
        self.insert(cart)
        functional_boot(self, cart, **options)

    def pif_boot(self, cart: Cartridge, pif_rom: bytes) -> None:
        """Power on with ``cart`` and the player's PIF boot ROM (R4; decision 5's judge of
        the functional boot): the ROM mapped in the PIF window until lockout, the PIF's
        power-on exchange with the cartridge's CIC (pif.py ``power_on``), and the VR4300 at
        its reset vector, where a new ``N64`` already stands (its cold reset). The ROM is
        run by the core, never read here; the caller locates it (pif_rom.py,
        ``MAME_ROMPATH``). The default stays ``boot``, the functional boot."""
        fresh = self.cartridge is None and not self.instructions
        if not fresh or (self.cpu.pc & 0xFFFFFFFF) != 0xBFC00000:
            raise RuntimeError("pif_boot needs a machine fresh from power-on")
        self.insert(cart)
        pif = self.board.pif
        pif.map_rom(pif_rom)
        pif.power_on(self.row.region)

    def step(self) -> None:
        self.cpu.step()
        sp = self.board.sp
        if not sp.status & STATUS_HALTED:
            sp.sync(self.cpu.time)
        board = self.board
        if self.cpu.time >= board.next_event:
            board.timed(self.cpu.time)
        self.instructions += 1

    def run(self, limit: int, until=None, every: int = 1) -> str:
        """Run at most ``limit`` instructions. ``until(machine)`` is asked every ``every``
        instructions and stops the run when true. Returns why it stopped: "until",
        "limit", or "frozen" (``self.frozen`` names the request no one answered)."""
        cpu = self.cpu
        step = cpu.step
        board = self.board
        sp = board.sp
        timed = board.timed
        done = 0
        if board.pif.halt is not None:  # the PIF holds the CPU (pif.py: power-on, 0x40)
            self.frozen = self.frozen or Freeze(board.pif.halt, 0x1FC007FC)
            return "frozen"
        try:
            while done < limit:
                for _ in range(every):
                    step()
                    if not sp.status & STATUS_HALTED:
                        sp.sync(cpu.time)
                    if cpu.time >= board.next_event:
                        timed(cpu.time)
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
