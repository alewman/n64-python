# SPDX-License-Identifier: MIT
"""Save states: the whole console's state as one file both tiers write and read (n64-rust's
request R3, 2026-12-10; the format is docs/savestate.md, its choices decisions.md "R3").

**The census is the specification.** Every part of the board has a census here: the ordered
list of its fields, each with its width (``CENSUS``, one ``Record`` per class), and the
attributes that are not state, each with its category and reason (``Record.not_state``).
The bytes follow from the census alone, so neither tier invents a layout: n64-rust
transcribes the tables below field for field. tests/test_savestate.py fails when any part's
attribute is in neither list (the family's guard against dropped fields), when a field is
written but not read back, and when a state does not continue identically.

The container (all integers big-endian, the console's order)::

    "N64STATE"  u16 version  chunk*  "END " u32 4 u32 crc32
    chunk = tag (4 ASCII bytes)  u32 length  payload (length bytes)

The chunks come in the fixed order of ``CHUNKS`` (the order of record), every one present,
each exactly once; ``END ``'s payload is the CRC-32 (zlib's) of every byte before it. A
reader refuses a wrong magic, any other version, an unknown, missing, repeated or misplaced
tag, a payload not consumed to its last byte, a bad CRC, a device kind it does not know, a
console wired differently, a cartridge whose CRC-32 differs and a machine row that differs.
A writer refuses a device whose census it does not have, a value that does not fit its
field's width, and a transient field that is not at its resting value (``Transient``).
Nothing is ever silently dropped or guessed.

Not in the state (each named in its part's ``not_state``): the wiring (links between
parts, the board's callbacks), what is derived from state and rebuilt on load (the RDRAM
page table, the RDP's attribute snapshot, the cartridge's header fields), the host's side
(the RTC's clock, tracers' logs) and the ROM itself (named by its CRC-32: never ROM bytes
or firmware in a state).
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import fields as dataclass_fields

from vr4300_python import ChipState
from vr4300_python.state import STATE_FIELDS

from .ai import AI
from .bus import Bus
from .cartridge import Cartridge
from .cic import CIC
from .isviewer import ISViewer
from .joybus import Controller, ControllerPak, Eeprom, Rtc, RumblePak
from .machine import Board, MachineRow, N64
from .mi import MI
from .pi import PI
from .pif import PIF, SI, CartridgeChannel
from .rdp.core import Image, RDPCore, Tile
from .rdp.interface import DPC
from .rdp.pipeline import Pipeline
from .rdram import CHIP_BYTES, MIB, RI, Chip, Rdram
from .regfiles import RegisterFile
from .saves import FlashRam, Sram
from .sp import BoardRSP, SPInterface
from .vi import VI

MAGIC = b"N64STATE"
#: The version this writer writes and this reader reads (decisions.md, R3). Version 1 (to
#: 2026-12-13) is read through ``convert_v1``, an explicit converter, never a lenient reader.
VERSION = 2


class SaveStateError(ValueError):
    """A state refused, by the writer or the reader; the message names the field."""


# -- the field types ---------------------------------------------------------------------------


class Reader:
    def __init__(self, data: bytes, where: str) -> None:
        self.data = memoryview(data)
        self.pos = 0
        self.where = where

    def take(self, n: int) -> memoryview:
        end = self.pos + n
        if end > len(self.data):
            raise SaveStateError(f"{self.where}: payload ends early")
        view = self.data[self.pos : end]
        self.pos = end
        return view

    def done(self) -> None:
        if self.pos != len(self.data):
            raise SaveStateError(f"{self.where}: {len(self.data) - self.pos} bytes left over")


class Int:
    """An integer at its census width: ``fmt`` is struct's letter (B H I Q unsigned, b h i q
    signed). A value that does not fit is refused, never truncated."""

    def __init__(self, fmt: str, name: str) -> None:
        self.fmt = fmt
        self.size = struct.calcsize(fmt)
        self.name = name

    def put(self, out: list, value, where: str) -> None:
        if type(value) is not int:
            raise SaveStateError(f"{where}: {type(value).__name__} where {self.name} is due")
        try:
            out.append(struct.pack(">" + self.fmt, value))
        except struct.error:
            raise SaveStateError(f"{where}: {value} does not fit {self.name}") from None

    def get(self, rd: Reader):
        return struct.unpack(">" + self.fmt, rd.take(self.size))[0]

    def doc(self) -> str:
        return self.name


U8, U16, U32, U64 = Int("B", "u8"), Int("H", "u16"), Int("I", "u32"), Int("Q", "u64")
I8, I16, I32, I64 = Int("b", "i8"), Int("h", "i16"), Int("i", "i32"), Int("q", "i64")


class Bool:
    """One byte, 0 or 1 (any other byte is refused on reading)."""

    def put(self, out: list, value, where: str) -> None:
        if value is not True and value is not False:
            raise SaveStateError(f"{where}: {value!r} where a bool is due")
        out.append(b"\1" if value else b"\0")

    def get(self, rd: Reader):
        byte = rd.take(1)[0]
        if byte > 1:
            raise SaveStateError(f"{rd.where}: bool byte {byte}")
        return byte == 1

    def doc(self) -> str:
        return "bool"


BOOL = Bool()


class F64:
    """IEEE 754 binary64, its bits as a big-endian u64."""

    def put(self, out: list, value, where: str) -> None:
        if type(value) is not float:
            raise SaveStateError(f"{where}: {value!r} where a float is due")
        out.append(struct.pack(">d", value))

    def get(self, rd: Reader):
        return struct.unpack(">d", rd.take(8))[0]

    def doc(self) -> str:
        return "f64"


class Bytes:
    """Raw bytes: ``size`` of them, or (``size`` None) a u32 count then the bytes. ``kind``
    is the Python type the reader gives back (bytearray for the chips' arrays, which are
    loaded in place)."""

    def __init__(self, size: int | None, kind=bytearray) -> None:
        self.size = size
        self.kind = kind

    def put(self, out: list, value, where: str) -> None:
        if not isinstance(value, (bytes, bytearray)):
            raise SaveStateError(f"{where}: {type(value).__name__} where bytes are due")
        if self.size is None:
            out.append(struct.pack(">I", len(value)))
        elif len(value) != self.size:
            raise SaveStateError(f"{where}: {len(value)} bytes where {self.size} are due")
        out.append(bytes(value))

    def get(self, rd: Reader):
        size = self.size if self.size is not None else struct.unpack(">I", rd.take(4))[0]
        return self.kind(rd.take(size))

    def doc(self) -> str:
        return f"bytes[{self.size}]" if self.size is not None else "u32 n, bytes[n]"


class Str:
    """A u32 count of bytes, then UTF-8."""

    def put(self, out: list, value, where: str) -> None:
        if type(value) is not str:
            raise SaveStateError(f"{where}: {value!r} where a string is due")
        raw = value.encode("utf-8")
        out.append(struct.pack(">I", len(raw)))
        out.append(raw)

    def get(self, rd: Reader):
        size = struct.unpack(">I", rd.take(4))[0]
        try:
            return bytes(rd.take(size)).decode("utf-8")
        except UnicodeDecodeError:
            raise SaveStateError(f"{rd.where}: a string not UTF-8") from None

    def doc(self) -> str:
        return "u32 n, utf-8[n]"


STR = Str()


class Array:
    """``count`` items of one type (no count written), or (``count`` None) a u32 count
    first; read back as ``kind`` (list or tuple)."""

    def __init__(self, item, count: int | None, kind=list) -> None:
        self.item = item
        self.count = count
        self.kind = kind

    def put(self, out: list, value, where: str) -> None:
        if not isinstance(value, (list, tuple, bytearray, bytes)):
            raise SaveStateError(f"{where}: {type(value).__name__} where a sequence is due")
        if self.count is None:
            out.append(struct.pack(">I", len(value)))
        elif len(value) != self.count:
            raise SaveStateError(f"{where}: {len(value)} items where {self.count} are due")
        item = self.item
        if isinstance(item, Int):
            for v in value:
                if type(v) is not int and type(v) is not bool:
                    raise SaveStateError(f"{where}: {v!r} where {item.name} is due")
            try:
                out.append(struct.pack(f">{len(value)}{item.fmt}", *value))
            except struct.error:
                bad = next(v for v in value if not _fits(item, v))
                raise SaveStateError(f"{where}: {bad} does not fit {item.name}") from None
            return
        for n, v in enumerate(value):
            item.put(out, v, f"{where}[{n}]")

    def get(self, rd: Reader):
        count = self.count if self.count is not None else struct.unpack(">I", rd.take(4))[0]
        item = self.item
        if isinstance(item, Int):
            values = struct.unpack(f">{count}{item.fmt}", rd.take(count * item.size))
            return self.kind(values)
        return self.kind(item.get(rd) for _ in range(count))

    def doc(self) -> str:
        head = f"[{self.count}]" if self.count is not None else " list (u32 n, then n)"
        return f"{self.item.doc()}{head}"


def _fits(item: Int, v: int) -> bool:
    try:
        struct.pack(">" + item.fmt, v)
        return True
    except struct.error:
        return False


class Opt:
    """A presence byte (0: None, 1: present), then the value."""

    def __init__(self, item) -> None:
        self.item = item

    def put(self, out: list, value, where: str) -> None:
        if value is None:
            out.append(b"\0")
        else:
            out.append(b"\1")
            self.item.put(out, value, where)

    def get(self, rd: Reader):
        flag = rd.take(1)[0]
        if flag > 1:
            raise SaveStateError(f"{rd.where}: presence byte {flag}")
        return self.item.get(rd) if flag else None

    def doc(self) -> str:
        return f"option<{self.item.doc()}>"


class Sentinel:
    """A field whose "none" is a sentinel integer in Python (the CPU's ``delay_target``,
    -1): written as an ``Opt`` (presence byte 0 for the sentinel), so a tier that holds an
    ``Option`` reads it directly."""

    def __init__(self, item: Int, none: int) -> None:
        self.item = item
        self.none = none

    def put(self, out: list, value, where: str) -> None:
        if value == self.none:
            out.append(b"\0")
        else:
            out.append(b"\1")
            self.item.put(out, value, where)

    def get(self, rd: Reader):
        flag = rd.take(1)[0]
        if flag > 1:
            raise SaveStateError(f"{rd.where}: presence byte {flag}")
        return self.item.get(rd) if flag else self.none

    def doc(self) -> str:
        return f"option<{self.item.doc()}> (none = {self.none})"


class Tuple:
    """Fixed items of their own types, in order (no count), read back as ``kind``."""

    def __init__(self, *items, kind=tuple) -> None:
        self.items = items
        self.kind = kind

    def put(self, out: list, value, where: str) -> None:
        if not isinstance(value, (list, tuple)) or len(value) != len(self.items):
            raise SaveStateError(f"{where}: {value!r} where {len(self.items)} items are due")
        for n, (item, v) in enumerate(zip(self.items, value)):
            item.put(out, v, f"{where}.{n}")

    def get(self, rd: Reader):
        return self.kind(item.get(rd) for item in self.items)

    def doc(self) -> str:
        return "(" + ", ".join(item.doc() for item in self.items) + ")"


class Enum:
    """One of a few strings, as a u8: its index in ``names``."""

    def __init__(self, *names: str) -> None:
        self.names = names

    def put(self, out: list, value, where: str) -> None:
        if value not in self.names:
            raise SaveStateError(f"{where}: {value!r} is not one of {self.names}")
        out.append(bytes((self.names.index(value),)))

    def get(self, rd: Reader):
        n = rd.take(1)[0]
        if n >= len(self.names):
            raise SaveStateError(f"{rd.where}: enum {n} of {len(self.names)}")
        return self.names[n]

    def doc(self) -> str:
        return "u8 of " + " ".join(f"{n}={name}" for n, name in enumerate(self.names))


# -- what is not state ----------------------------------------------------------------------


class NotState:
    """An attribute that is not in the state, and why: ``category`` is one of

    - ``part``: a part with its own census (saved where that census says);
    - ``wiring``: a link to another part, or a callback the board sets;
    - ``derived``: rebuilt on load from state (the reader says how);
    - ``host``: the host's side (its clock, a tracer's log);
    - ``identity``: fixed by the cartridge's image, which the state names by CRC-32.
    """

    def __init__(self, category: str, reason: str) -> None:
        assert category in ("part", "wiring", "derived", "host", "identity")
        self.category = category
        self.reason = reason


class Transient:
    """An attribute that holds ``rest`` whenever a step has finished (the machine is saved
    between steps), so it is not written; a writer that finds anything else refuses."""

    category = "transient"

    def __init__(self, rest, reason: str) -> None:
        self.rest = rest
        self.reason = reason

    def at_rest(self, value) -> bool:
        if self.rest is None:
            return value is None
        return len(value) == 0  # an empty container


def part(reason: str) -> NotState:
    return NotState("part", reason)


def wiring(reason: str = "a link the board wires") -> NotState:
    return NotState("wiring", reason)


def derived(reason: str) -> NotState:
    return NotState("derived", reason)


def host(reason: str) -> NotState:
    return NotState("host", reason)


# -- records: one census per class ------------------------------------------------------------


class Record:
    """A class's census: ``fields`` (name, type) in the order they are written, and
    ``not_state`` {name: NotState or Transient} for every other attribute."""

    def __init__(self, cls, fields, not_state=None) -> None:
        self.cls = cls
        self.fields = tuple(fields)
        self.not_state = dict(not_state or {})
        overlap = {name for name, _ in self.fields} & set(self.not_state)
        assert not overlap, f"{cls.__name__}: both state and not state: {overlap}"

    def names(self) -> list[str]:
        return [name for name, _ in self.fields]

    def put(self, out: list, obj, where: str) -> None:
        for name, kind in self.not_state.items():
            if isinstance(kind, Transient) and not kind.at_rest(getattr(obj, name)):
                raise SaveStateError(
                    f"{where}.{name}: not at rest ({kind.reason}); save between steps"
                )
        for name, kind in self.fields:
            kind.put(out, getattr(obj, name), f"{where}.{name}")

    def get(self, rd: Reader) -> dict:
        return {name: kind.get(rd) for name, kind in self.fields}

    def doc(self) -> str:
        return self.cls.__name__


def _assign(obj, name: str, value) -> None:
    """Load one field: a list or bytearray the object already holds is filled in place
    (other parts may hold the same object: the SP's DMEM is the RSP's and the DPC's), any
    other value is bound."""
    current = getattr(obj, name, None)
    if isinstance(current, (list, bytearray)) and isinstance(value, type(current)):
        current[:] = value
    else:
        setattr(obj, name, value)


class Device:
    """A device slot: a u8 kind (0: nothing there), then that kind's census. ``kinds`` maps
    each kind to its ``Record``; a device of any other class is refused by the writer, an
    unknown kind by the reader. ``rebuild``: the reader makes the device anew from the state
    (a pak, which the player swaps at run time); otherwise the console must already hold a
    device of that kind there (wiring), and the state is loaded into it."""

    def __init__(self, kinds: dict, rebuild: bool = False, allow_none: bool = True) -> None:
        self.kinds = kinds
        self.rebuild = rebuild
        self.allow_none = allow_none

    def kind_of(self, obj, where: str) -> int:
        if obj is None:
            if not self.allow_none:
                raise SaveStateError(f"{where}: nothing there")
            return 0
        for kind, record in self.kinds.items():
            if type(obj) is record.cls:
                return kind
        raise SaveStateError(f"{where}: a {type(obj).__name__}, whose census the state has not")

    def put(self, out: list, obj, where: str) -> None:
        kind = self.kind_of(obj, where)
        out.append(bytes((kind,)))
        if kind:
            self.kinds[kind].put(out, obj, f"{where}<{self.kinds[kind].cls.__name__}>")

    def get(self, rd: Reader):
        kind = rd.take(1)[0]
        if kind == 0:
            if not self.allow_none:
                raise SaveStateError(f"{rd.where}: kind 0 where a device is due")
            return None
        if kind not in self.kinds:
            raise SaveStateError(f"{rd.where}: unknown device kind {kind:#04x}")
        return (kind, self.kinds[kind].get(rd))

    def doc(self) -> str:
        return "u8 kind, then its census: " + ", ".join(
            f"{k:#04x} {r.cls.__name__}" for k, r in self.kinds.items()
        )


# -- the census ---------------------------------------------------------------------------------

#: The VR4300's fields: vr4300-python's ChipState (the core owns the list and checks it
#: against the chip in its tests/test_state.py), each at its width here.
CPU_FIELDS = (
    ("gpr", Array(U64, 32, tuple)),
    ("hi", U64),
    ("lo", U64),
    ("pc", U64),
    ("delay_target", Sentinel(U64, -1)),
    ("ll_bit", U8),
    ("cp0", Array(U64, 32, tuple)),
    ("cp0_latch", U64),
    ("tlb", Array(U64, 160, tuple)),
    ("nmi_pending", U8),
    ("fpr", Array(U64, 32, tuple)),
    ("fcr0", U32),
    ("fcr31", U32),
    ("cop2_latch", U64),
    ("exc_code", I8),
    ("random_reset", U32),
    ("icache_ptag", Array(U32, 512, tuple)),
    ("icache_valid", Array(U8, 512, tuple)),
    ("icache_data", Array(U32, 4096, tuple)),
    ("dcache_ptag", Array(U32, 512, tuple)),
    ("dcache_valid", Array(U8, 512, tuple)),
    ("dcache_dirty", Array(U8, 512, tuple)),
    ("dcache_data", Array(U8, 8192, tuple)),
    ("write_buffer", Array(U64, None, tuple)),
    ("load_dest", U8),
    ("fpu_dest", I8),
    ("count_phase", U32),
    ("ip7_due", U64),
    ("time", U64),
)

#: The VR4300's attributes that are not in its ChipState (vr4300-python tests/test_state.py's
#: NOT_STATE: configuration, the step's scratch, the dispatch), repeated here so a new
#: attribute of the pinned core fails this board's census test too.
CPU_NOT_STATE = {
    "bus": wiring("the board's Bus"),
    "ratio": derived("the clock ratio, from the machine row (1:1.5)"),
    "prid": derived("PRId, from the machine row (and in cp0)"),
    "nullify": derived("the step's scratch, set before every handler (vr4300-python)"),
    "return_target": derived("the step's scratch (vr4300-python)"),
    "next_pc": derived("the step's scratch (vr4300-python)"),
    "_handlers": derived("the dispatch table"),
    "exc_refill": derived("set with an exception and cleared by its entry in one step"),
    "exc_ce": derived("set with an exception and cleared by its entry in one step"),
    "xlat_cached": derived("set by every translation for its own access (rung 4)"),
    "_timing": derived("the pipeline's time table (rung 5)"),
}

ROW = Record(
    MachineRow,
    (("region", STR), ("memory_mib", U8), ("vr4300_prid", U32), ("mi_version", U32)),
)

CHIP = Record(
    Chip,
    (
        ("data", Bytes(CHIP_BYTES)),
        ("hidden", Bytes(CHIP_BYTES)),  # one byte per byte, 0 or 1: the 9th bits
        ("regs", Array(U32, 10)),
        ("row", U32),
    ),
)

RDRAM = Record(
    Rdram,
    (("size", U32), ("chips", Array(CHIP, None))),
    {
        "ri": part("the RI, chunk RI"),
        "pages": derived("the page table: Rdram.remap() from the chips' registers"),
    },
)

RI_RECORD = Record(RI, (("regs", Array(U32, 8)),), {"rdram": wiring()})

MI_RECORD = Record(
    MI,
    (("version", U32), ("mode", U32), ("interrupt", U32), ("mask", U32)),
    {"listener": wiring("the CPU's Int0 pin")},
)

PI_RECORD = Record(
    PI,
    (
        ("regs", Array(U32, 13)),
        ("len_readback", U32),
        ("dma_until", U64),
        ("io_until", U64),
        ("io_pending", Opt(Tuple(U32, U32))),
    ),
    {
        "rdram": wiring(),
        "mi": wiring(),
        "devices": part("the PI's devices, chunk PIDV"),
        "wake": wiring("the board's scheduler"),
    },
)

ACCESS = Tuple(U64, U8, U32, U32)  # (time, bank: 0 DMEM 1 IMEM, offset, word)

SP_RECORD = Record(
    SPInterface,
    (
        ("status", U32),
        ("next_spaddr", U32),
        ("next_ramaddr", U32),
        ("dma_spaddr", U32),
        ("dma_ramaddr", U32),
        ("dma_length", U32),
        ("semaphore", U32),
        ("time", U64),
        ("cpu_access", Opt(ACCESS)),
        ("dmem", Bytes(0x1000)),
        ("imem", Bytes(0x1000)),
    ),
    {
        "rdram": wiring(),
        "mi": wiring(),
        "now": wiring("the board's clock"),
        "mem": wiring("(dmem, imem), the same two arrays"),
        "dpc": wiring("the DPC registers (the RSP's c8-c15)"),
        "rsp": part("the RSP core, chunk RSP"),
    },
)

RSP_RECORD = Record(
    BoardRSP,
    (
        ("r", Array(U32, 32)),
        ("vr", Array(Array(U16, 8), 32)),
        ("acc", Array(U64, 8)),
        ("vco", U16),
        ("vcc", U16),
        ("vce", U8),
        ("div_in", I32),
        ("div_out", I32),
        ("div_dp", U8),
        ("pc", U16),
        ("delay_target", I32),
        ("instructions", U64),
        # version 2: the pipeline's time (rsp-python rung 6, its pipeline.py)
        ("cycle", U64),
        ("_gpr_ready", Array(U64, 32)),
        ("_vr_ready", Array(U64, 32)),
        ("_load_at", I64),
        ("_bubble_at", U64),
        ("_pair_next", BOOL),
        ("_no_pair", BOOL),
    ),
    {
        "dmem": wiring("the SP's DMEM (saved in chunk SP)"),
        "imem": wiring("the SP's IMEM (saved in chunk SP)"),
        "cop0_read": wiring(),
        "cop0_write": wiring(),
        "on_break": wiring(),
        "_handlers": derived("the handler cache, keyed by instruction word"),
        "_infos": derived("the pipeline's per-word cache (rsp-python pipeline.op_info)"),
        "_plan": derived("the next instruction's issue cycle: None, next_issue recomputes it"),
        "collision": Transient(None, "set only while the board steps one RSP instruction"),
    },
)

SI_RECORD = Record(
    SI,
    (
        ("dram_addr", U32),
        ("latch", U32),
        ("last_address", U32),
        ("pending", Opt(Tuple(Enum("rd64b", "wr64b", "io"), U64))),
        ("io_busy", BOOL),
        ("next_event", U64),
    ),
    {
        "pif": part("the PIF, chunk PIF"),
        "rdram": wiring(),
        "mi": wiring(),
        "wake": wiring("the board's scheduler"),
    },
)

PIF_RECORD = Record(
    PIF,
    (
        ("ram", Bytes(64)),
        ("boot_terminated", BOOL),
        ("handshakes", Array(Tuple(U8, I8, BOOL), None)),  # (channel, offset or -1, reset)
    ),
    {
        "channels": part("the joybus devices, chunk JOYB"),
        "clock": wiring("seconds of board time, for devices that keep time"),
        "cic": NotState(
            "identity",
            "the cartridge's CIC, fixed by its IPL3 and header (cic.py); wired by insert",
        ),
        "rom": Transient(
            None,
            "the player's PIF boot ROM, mapped only from a PIF boot's power-on to its "
            "lockout (R4): a state is taken after the boot",
        ),
        "received": Transient(
            b"", "the CIC's IPL2 checksum, held from power-on to command 0x40 (R4)"
        ),
        "acquired": Transient(b"", "the CPU's IPL2 checksum, held from 0x20 to 0x40 (R4)"),
        "halt": Transient(None, "set once the PIF has halted the CPU: a halted console"),
    },
)

AI_RECORD = Record(
    AI,
    (
        ("dram_addr", U32),
        ("length", U32),
        ("enabled", BOOL),
        ("dacrate", U32),
        ("bitrate", U32),
        ("rate_epoch", U64),
        ("playing", Opt(Tuple(U32, U32, U64, kind=list))),  # [address, length, start]
        ("waiting", Opt(Tuple(U32, U32, kind=list))),  # [address, length]
        ("carry", BOOL),
        ("capture", BOOL),  # the host's switch, carried so a run continues identically
        ("samples", Array(Tuple(I16, I16), None)),  # the captured stream (empty unless capture)
        ("_sent", U32),
        ("next_event", U64),
    ),
    {"mi": wiring(), "rdram": wiring(), "wake": wiring("the board's scheduler")},
)

ROWS = Array(Bytes(None, bytes), None)

VI_RECORD = Record(
    VI,
    (
        ("regs", Array(U32, 16)),
        ("render", BOOL),  # the host's switch, carried so a run continues identically
        ("on", BOOL),
        ("line_start", U64),
        ("line", U32),
        ("field", U32),
        ("fields_seen", U64),
        ("epoch", U64),
        ("next_event", U64),
        ("picture", ROWS),  # the field being drawn, a row per line so far
        ("last_picture", Opt(Tuple(U32, U32, ROWS))),  # (width, height, rows)
        ("frames", U64),
        ("_latched_v_video", U32),
        ("_y_acc", Opt(U32)),
        ("_noise", U32),
    ),
    {"mi": wiring(), "rdram": wiring(), "wake": wiring("the board's scheduler")},
)

DPC_RECORD = Record(
    DPC,
    (
        ("start", U32),
        ("end", U32),
        ("current", U32),
        ("active_end", U32),
        ("pending_end", U32),
        ("flags", U32),
        ("start_pending", BOOL),
        ("end_pending", BOOL),
        ("pipe_busy", BOOL),
        ("clock_base", U64),
        ("cmd_count", U64),
        ("tmem_count", U64),
        ("pipe_count", U64),
        ("pipe_since", U64),
        ("pipe_work", U64),
        ("cycles_seen", U64),
        ("tmem_seen", U64),
        ("_at", U64),
        ("busy_until", U64),
        ("_run_base", U64),
        ("_run_mark", U64),
        ("syncs", Array(U64, None)),
        ("next_event", U64),
    ),
    {
        "rdram": wiring(),
        "mi": wiring(),
        "dmem": wiring("the SP's DMEM (the XBUS)"),
        "now": wiring("the board's clock"),
        "core": part("the command processor, chunk RDP"),
        "wake": wiring("the board's scheduler"),
    },
)

TILE = Record(Tile, tuple((name, U16) for name in Tile.__slots__))

IMAGE = Record(Image, (("fmt", U8), ("size", U8), ("width", U16), ("addr", U32)))

RDP_RECORD = Record(
    RDPCore,
    (
        ("tmem", Bytes(0x1000)),
        ("tiles", Array(TILE, 8)),
        ("color_image", IMAGE),
        ("texture_image", IMAGE),
        ("depth_addr", U32),
        ("other_modes", U64),
        ("scissor", Tuple(U16, U16, U16, U16, U8, U8)),  # xh, yh, xl, yl, field, odd
        ("fill_color", U32),
        ("blend_color", U32),
        ("fog_color", U32),
        ("prim_color", U64),
        ("env_color", U32),
        ("combine", U64),
        ("key_gb", U64),
        ("key_r", U32),
        ("convert", U64),
        ("prim_depth", U32),
        ("words", Array(U64, None)),  # the command being assembled
        ("need", U8),
        ("cycles", U64),
        ("tmem_cycles", U64),
        ("hung", Opt(STR)),
        ("now", U64),
    ),
    {
        "read": wiring("the RDRAM port"),
        "write": wiring("the RDRAM port"),
        "sync_full": wiring("the SYNC_FULL pin"),
        "read_hidden": wiring("the 9th-bit port"),
        "write_hidden": wiring("the 9th-bit port"),
        "log": host("a tracer's list of RDRAM writes"),
        "_snap": derived("the attributes as the next primitive sees them: None, rebuilt"),
        "pipeline": part("the pipeline, chunk RDP after the core"),
    },
)

PIPELINE_RECORD = Record(
    Pipeline,
    (
        ("last_combined", Array(I32, 4)),
        ("last_mem", Tuple(Array(I32, 3), I32)),  # ([r, g, b], coverage)
        ("pixels", U64),
    ),
    {
        "core": wiring(),
        "smp": wiring("the texel reader over the core's TMEM"),
        "spans": Transient(
            (), "spans wait only inside a transfer: the DPC drains the pipeline at its end"
        ),
    },
)

DPS_RECORD = Record(
    RegisterFile, (("regs", Array(U32, 4)),), {"name": derived("the file's name, 'DPS'")}
)

BOARD_RECORD = Record(
    Board,
    (("next_event", U64),),
    {
        name: part(f"the {name.upper()}")
        for name in ("rdram", "mi", "pi", "sp", "vi", "ai", "pif", "si", "rdp", "bus")
    },
)

BUS_RECORD = Record(
    Bus,
    (),
    {
        **{
            name: wiring()
            for name in ("rdram", "mi", "pi", "sp", "vi", "now", "si", "pif", "ai", "dpc")
        },
        "dps": part("the DPS registers, chunk BRD"),
        "log": host("a tracer's list of bus cycles"),
    },
)

N64_RECORD = Record(
    N64,
    (("instructions", U64),),
    {
        "row": part("the machine row, chunk ROW"),
        "board": part("the board"),
        "cpu": part("the VR4300, chunk CPU"),
        "cartridge": part("named by its CRC-32, chunk CART"),
        "frozen": Transient(None, "a run stops when the bus freezes"),
    },
)

# devices --------------------------------------------------------------------------------------

CONTROLLER_PAK = Record(ControllerPak, (("data", Bytes(0x8000)),))
RUMBLE_PAK = Record(RumblePak, (("unlocked", BOOL), ("motor", BOOL)))
PAK = Device({1: CONTROLLER_PAK, 2: RUMBLE_PAK}, rebuild=True)

CONTROLLER = Record(
    Controller,
    (
        ("buttons", U16),
        ("x", I16),
        ("y", I16),
        ("pak", PAK),
        ("_pak_new", BOOL),
        ("_crc_error", BOOL),
    ),
)

EEPROM = Record(
    Eeprom,
    (("kbits", U8), ("data", Bytes(None)), ("busy_until", F64())),  # busy_until: seconds
    {
        "size": derived("512 or 2048 bytes, from kbits (a capacity: loading needs the same)"),
        "clock": wiring("the PIF's clock"),
    },
)

RTC = Record(
    Rtc,
    (("control", Bytes(8)), ("sram", Bytes(8)), ("offset", Opt(Bytes(8, bytes)))),
    {"now": host("the host's clock (a fixed date by default)")},
)

CHANNEL_CHIP = Device({3: EEPROM, 4: RTC}, allow_none=False)

CARTRIDGE_CHANNEL = Record(CartridgeChannel, (("chips", Array(CHANNEL_CHIP, None)),))

JOYBUS = Device({1: CONTROLLER, 2: CARTRIDGE_CHANNEL, 3: EEPROM, 4: RTC})

CARTRIDGE = Record(
    Cartridge,
    (),
    {
        name: NotState("identity", "the image, named by its CRC-32 in chunk CART")
        for name in ("rom", "size", "header", "ipl3_crc", "cic", "cic_known")
    },
)
SRAM = Record(Sram, (("data", Bytes(None)),))
FLASH = Record(
    FlashRam,
    (
        ("data", Bytes(FlashRam.SIZE)),
        ("manufacturer", U16),
        ("device", U16),
        ("word_addressed", BOOL),
        ("mode", U8),
        ("status", U8),
        ("page", Bytes(128)),
        ("erase_setup", Opt(Tuple(Enum("chip", "sector"), U8))),
        ("_cir_high", U16),
    ),
)
ISVIEWER = Record(
    ISViewer, (("mem", Bytes(0x10000)), ("text", Array(STR, None)), ("changed", BOOL))
)

#: PI device kinds: 0x01-0x7F console parts, 0x80-0xFF a test host's devices
PI_DEVICE = Device({1: CARTRIDGE, 2: SRAM, 3: FLASH, 0x80: ISVIEWER}, allow_none=False)

#: Every class's census (the census test walks a running machine and checks each object).
CENSUS = {
    record.cls: record
    for record in (
        N64_RECORD, BOARD_RECORD, BUS_RECORD, DPS_RECORD, RDRAM, CHIP, RI_RECORD, MI_RECORD,
        PI_RECORD, SP_RECORD, RSP_RECORD, SI_RECORD, PIF_RECORD, AI_RECORD, VI_RECORD,
        DPC_RECORD, RDP_RECORD, TILE, IMAGE, PIPELINE_RECORD, CONTROLLER_PAK, RUMBLE_PAK,
        CONTROLLER, EEPROM, RTC, CARTRIDGE_CHANNEL, CARTRIDGE, SRAM, FLASH, ISVIEWER,
    )
}  # fmt: skip

# -- the chunks ---------------------------------------------------------------------------------


class Chunk:
    """A tag and its segments: (how to reach the object from the machine, its census)."""

    def __init__(self, tag: bytes, *segments) -> None:
        assert len(tag) == 4
        self.tag = tag
        self.segments = segments


CHUNKS = (
    Chunk(b"ROW ", (lambda m: m.row, ROW)),
    Chunk(b"CPU ", (lambda m: m.cpu.snapshot(), Record(ChipState, CPU_FIELDS))),
    Chunk(b"RDRM", (lambda m: m.board.rdram, RDRAM)),
    Chunk(b"RI  ", (lambda m: m.board.rdram.ri, RI_RECORD)),
    Chunk(b"MI  ", (lambda m: m.board.mi, MI_RECORD)),
    Chunk(b"PI  ", (lambda m: m.board.pi, PI_RECORD)),
    Chunk(b"SP  ", (lambda m: m.board.sp, SP_RECORD)),
    Chunk(b"RSP ", (lambda m: m.board.sp.rsp, RSP_RECORD)),
    Chunk(b"SI  ", (lambda m: m.board.si, SI_RECORD)),
    Chunk(b"PIF ", (lambda m: m.board.pif, PIF_RECORD)),
    Chunk(b"AI  ", (lambda m: m.board.ai, AI_RECORD)),
    Chunk(b"VI  ", (lambda m: m.board.vi, VI_RECORD)),
    Chunk(b"DPC ", (lambda m: m.board.rdp, DPC_RECORD)),
    Chunk(
        b"RDP ",
        (lambda m: m.board.rdp.core, RDP_RECORD),
        (lambda m: m.board.rdp.core.pipeline, PIPELINE_RECORD),
    ),
    Chunk(
        b"BRD ",
        (lambda m: m.board, BOARD_RECORD),
        (lambda m: m.board.bus.dps, DPS_RECORD),
        (lambda m: m, N64_RECORD),
    ),
)
JOYBUS_CHANNELS = Array(JOYBUS, 5)
PI_DEVICES = Array(PI_DEVICE, None)
TAGS = [chunk.tag for chunk in CHUNKS] + [b"JOYB", b"PIDV", b"CART", b"END "]


def image_crc(cart: Cartridge) -> int:
    """The CRC-32 (zlib's, IEEE 802.3) of the cartridge's image as loaded (big-endian)."""
    return zlib.crc32(cart.rom)


# -- the writer ---------------------------------------------------------------------------------


def _chunk(out: list, tag: bytes, payload: list) -> None:
    body = b"".join(payload)
    out.append(tag)
    out.append(struct.pack(">I", len(body)))
    out.append(body)


def save(machine: N64) -> bytes:
    """The state of ``machine`` between two steps, as a file's bytes."""
    if machine.cartridge is None:
        raise SaveStateError("no cartridge inserted")
    out: list = [MAGIC, struct.pack(">H", VERSION)]
    for chunk in CHUNKS:
        payload: list = []
        for reach, record in chunk.segments:
            record.put(payload, reach(machine), f"{chunk.tag.decode().strip()}")
        _chunk(out, chunk.tag, payload)
    payload = []
    JOYBUS_CHANNELS.put(payload, machine.board.pif.channels, "JOYB")
    _chunk(out, b"JOYB", payload)
    payload = []
    PI_DEVICES.put(payload, machine.board.pi.devices, "PIDV")
    _chunk(out, b"PIDV", payload)
    cart = machine.cartridge
    _chunk(out, b"CART", [struct.pack(">II", image_crc(cart), cart.size)])
    body = b"".join(out)
    return body + b"END " + struct.pack(">II", 4, zlib.crc32(body))


# -- the reader ---------------------------------------------------------------------------------


#: Version 2's additions to chunk ``RSP `` (the end of RSP_RECORD), for a pipeline at rest:
#: every register ready, no load, bubble or pair pending (HYPOTHESIS for a version-1 state
#: saved mid-stall: at most a few RSP cycles apart from what version 2 would have saved).
V2_RSP_PIPELINE_AT_REST = (
    struct.pack(">Q", 0) + struct.pack(">64Q", *([0] * 64)) + struct.pack(">q", -8)
    + struct.pack(">Q", 0) + b"\0\0"
)  # fmt: skip


def convert_v1(data: bytes) -> bytes:
    """A version-1 state as version 2 (the one change: the RSP's pipeline fields appended
    to chunk ``RSP ``, at rest). The CRC is checked first and made anew."""
    data = bytes(data)
    if data[:8] != MAGIC or struct.unpack(">H", data[8:10])[0] != 1:
        raise SaveStateError("convert_v1: not a version-1 N64STATE file")
    out = [MAGIC, struct.pack(">H", VERSION)]
    pos = 10
    while True:
        if pos + 8 > len(data):
            raise SaveStateError("convert_v1: the file ends inside a chunk header")
        tag = data[pos : pos + 4]
        (length,) = struct.unpack(">I", data[pos + 4 : pos + 8])
        if tag == b"END ":
            if struct.unpack(">I", data[pos + 8 : pos + 12])[0] != zlib.crc32(data[:pos]):
                raise SaveStateError("convert_v1: END: CRC-32 differs (a damaged file)")
            break
        payload = data[pos + 8 : pos + 8 + length]
        if tag == b"RSP ":
            payload += V2_RSP_PIPELINE_AT_REST
        out += [tag, struct.pack(">I", len(payload)), payload]
        pos += 8 + length
    body = b"".join(out)
    return body + b"END " + struct.pack(">II", 4, zlib.crc32(body))


def parse(data: bytes) -> dict:
    """Every chunk decoded and checked, before anything is loaded: {tag: values}."""
    data = bytes(data)
    if data[:8] != MAGIC:
        raise SaveStateError("not an N64STATE file")
    if len(data) < 10:
        raise SaveStateError("header ends early")
    (version,) = struct.unpack(">H", data[8:10])
    if version == 1:
        data = convert_v1(data)
        version = VERSION
    if version != VERSION:
        raise SaveStateError(f"version {version}: this reader reads version {VERSION} only")
    pos = 10
    payloads: dict = {}
    for expected in TAGS:
        if pos + 8 > len(data):
            raise SaveStateError(f"chunk {expected.decode()!r} missing (the file ends)")
        tag = data[pos : pos + 4]
        (length,) = struct.unpack(">I", data[pos + 4 : pos + 8])
        if tag != expected:
            if tag in payloads or tag in TAGS:
                raise SaveStateError(
                    f"chunk {tag.decode('latin-1')!r} out of place: {expected.decode()!r} due"
                )
            raise SaveStateError(f"unknown chunk {tag.decode('latin-1')!r}")
        if pos + 8 + length > len(data):
            raise SaveStateError(f"chunk {tag.decode()!r} ends past the file")
        if tag == b"END ":
            if length != 4:
                raise SaveStateError("END: length is not 4")
            (crc,) = struct.unpack(">I", data[pos + 8 : pos + 12])
            if crc != zlib.crc32(data[:pos]):
                raise SaveStateError("END: CRC-32 differs (a damaged file)")
            if pos + 12 != len(data):
                raise SaveStateError(f"{len(data) - pos - 12} bytes after END")
            break
        payloads[tag] = data[pos + 8 : pos + 8 + length]
        pos += 8 + length
    values: dict = {}
    for chunk in CHUNKS:
        name = chunk.tag.decode().strip()
        rd = Reader(payloads[chunk.tag], name)
        values[chunk.tag] = [record.get(rd) for _, record in chunk.segments]
        rd.done()
    for tag, kind in ((b"JOYB", JOYBUS_CHANNELS), (b"PIDV", PI_DEVICES)):
        rd = Reader(payloads[tag], tag.decode())
        values[tag] = kind.get(rd)
        rd.done()
    rd = Reader(payloads[b"CART"], "CART")
    values[b"CART"] = (U32.get(rd), U32.get(rd))
    rd.done()
    return values


def _load_record(obj, record: Record, values: dict) -> None:
    for name, kind in record.fields:
        value = values[name]
        if isinstance(kind, Array) and isinstance(kind.item, Record):
            for n, (item, item_values) in enumerate(zip(getattr(obj, name), value)):
                _load_record(item, kind.item, item_values)
        elif isinstance(kind, Record):
            _load_record(getattr(obj, name), kind, value)
        elif isinstance(kind, Device):
            _load_device(obj, name, kind, value, f"{record.cls.__name__}.{name}", dry=False)
        elif isinstance(kind, Array) and isinstance(kind.item, Device):
            current = getattr(obj, name)
            for n in range(len(value)):
                _load_device(current, n, kind.item, value[n], f"{name}[{n}]", dry=False)
        else:
            _assign(obj, name, value)


def _get(holder, key):
    return holder[key] if isinstance(key, int) else getattr(holder, key)


def _load_device(holder, key, slot: Device, value, where: str, dry: bool) -> None:
    """Load a device slot (``holder.key``, or ``holder[key]`` for a list): check that the
    console holds a device of the state's kind there (``dry``), or load it (a ``rebuild``
    slot's device is made anew)."""
    current = _get(holder, key)
    if slot.rebuild:
        if not dry:
            new = None if value is None else build_device(slot, value)
            if isinstance(key, int):
                holder[key] = new
            else:
                setattr(holder, key, new)
        return
    if value is None:
        if current is not None:
            raise SaveStateError(f"{where}: the state has nothing there, the console a device")
        return
    kind, values = value
    record = slot.kinds[kind]
    if type(current) is not record.cls:
        held = "nothing" if current is None else f"a {type(current).__name__}"
        raise SaveStateError(f"{where}: the state has a {record.cls.__name__}, the console {held}")
    if record is CARTRIDGE_CHANNEL:
        chips = values["chips"]
        if len(current.chips) != len(chips):
            raise SaveStateError(f"{where}: {len(current.chips)} chips, the state's {len(chips)}")
        for n in range(len(chips)):
            _load_device(current.chips, n, CHANNEL_CHIP, chips[n], f"{where}.chips[{n}]", dry)
        return
    # a chip's capacity is wiring too: the cartridge's part, fixed (EEPROM 4K or 16K, SRAM)
    if record is EEPROM and current.kbits != values["kbits"]:
        raise SaveStateError(
            f"{where}: EEPROM {values['kbits']} Kbit, the console's {current.kbits}"
        )
    if record is SRAM and len(current.data) != len(values["data"]):
        raise SaveStateError(
            f"{where}: SRAM of {len(values['data'])} bytes, the console's {len(current.data)}"
        )
    if dry or record is CARTRIDGE:
        return
    _load_record(current, record, values)


def build_device(slot: Device, value):
    """A device of the state's kind, made blank, then loaded."""
    kind, values = value
    record = slot.kinds[kind]
    if record is CONTROLLER:
        device = Controller()
    elif record is CONTROLLER_PAK:
        device = ControllerPak()
    elif record is RUMBLE_PAK:
        device = RumblePak()
    elif record is EEPROM:
        device = Eeprom(values["kbits"])
    elif record is RTC:
        device = Rtc()
    elif record is CARTRIDGE_CHANNEL:
        device = CartridgeChannel(*(build_device(CHANNEL_CHIP, chip) for chip in values["chips"]))
        return device
    elif record is SRAM:
        device = Sram(size=len(values["data"]))
    elif record is FLASH:
        device = FlashRam()
    elif record is ISVIEWER:
        device = ISViewer()
    else:
        raise SaveStateError(f"no blank {record.cls.__name__} to build")
    _load_record(device, record, values)
    return device


def _check_wiring(machine: N64, values: dict) -> None:
    row = MachineRow(**values[b"ROW "][0])
    if row != machine.row:
        raise SaveStateError(f"machine row {row}, the console's {machine.row}")
    crc, size = values[b"CART"]
    cart = machine.cartridge
    if cart is None:
        raise SaveStateError("the console has no cartridge")
    if (image_crc(cart), cart.size) != (crc, size):
        raise SaveStateError(
            f"cartridge CRC-32 {crc:08x} ({size} bytes), the console's"
            f" {image_crc(cart):08x} ({cart.size} bytes)"
        )
    if values[b"RDRM"][0]["size"] != machine.board.rdram.size:
        raise SaveStateError("RDRAM size differs from the machine row")
    channels = machine.board.pif.channels
    for n in range(5):
        _load_device(channels, n, JOYBUS, values[b"JOYB"][n], f"joybus channel {n}", dry=True)
    devices = machine.board.pi.devices
    states = values[b"PIDV"]
    if len(devices) != len(states):
        raise SaveStateError(f"{len(devices)} PI devices, the state's {len(states)}")
    for n, (device, state) in enumerate(zip(devices, states)):
        _load_device(devices, n, PI_DEVICE, state, f"PI device {n}", dry=True)
        if state[0] == 1 and device is not cart:
            raise SaveStateError(f"PI device {n}: not the inserted cartridge")


def load(machine: N64, data: bytes) -> None:
    """Load a state into ``machine``: a console wired like the one saved (the same row, the
    same cartridge by CRC-32, a device of the same kind on each joybus channel, the same PI
    devices in the same order), its devices blank or not. Everything is checked before
    anything is written: a refused state leaves the console untouched."""
    values = parse(data)
    _check_wiring(machine, values)
    for chunk in CHUNKS:
        for (reach, record), segment in zip(chunk.segments, values[chunk.tag]):
            if record.cls is MachineRow:
                continue  # checked equal
            if record.cls is ChipState:
                machine.cpu.restore(ChipState(**segment))
                continue
            _load_record(reach(machine), record, segment)
    channels = machine.board.pif.channels
    for n in range(5):
        _load_device(channels, n, JOYBUS, values[b"JOYB"][n], f"joybus channel {n}", dry=False)
    devices = machine.board.pi.devices
    for n, state in enumerate(values[b"PIDV"]):
        _load_device(devices, n, PI_DEVICE, state, f"PI device {n}", dry=False)
    # derived state (each named in its part's census)
    machine.board.rdram.remap()
    machine.board.rdp.core._snap = None
    machine.board.sp.rsp._plan = None
    machine.frozen = None


def restore(data: bytes, cart: Cartridge) -> N64:
    """A fresh console of the state's row with ``cart`` inserted and every device made
    blank as the state lists them (wired as ``N64.plug`` and ``fit_saves`` wire them), then
    the state loaded."""
    values = parse(data)
    machine = N64(MachineRow(**values[b"ROW "][0]))
    machine.cartridge = cart
    machine.board.pif.cic = CIC.for_cartridge(cart)  # identity: the cartridge's CIC (R4)
    for state in values[b"PIDV"]:
        device = cart if state[0] == 1 else build_device(PI_DEVICE, state)
        machine.board.pi.devices.append(device)
    for n, state in enumerate(values[b"JOYB"]):
        if state is not None:
            machine.plug(n, build_device(JOYBUS, state))
    load(machine, data)
    return machine


def census_problems(machine: N64) -> list[str]:
    """Every object of ``machine`` whose attributes the census does not account for: an
    attribute in neither its fields nor its not-state list, or one listed that it lacks, or
    an object of a class with no census. Empty: every attribute is classified."""
    problems: list[str] = []
    seen: set[int] = set()

    def attributes(obj) -> set[str]:
        names = set(getattr(obj, "__dict__", {}))
        for cls in type(obj).__mro__:
            names.update(s for s in getattr(cls, "__slots__", ()) if hasattr(obj, s))
        return names

    def visit(obj, where: str) -> None:
        if obj is None or id(obj) in seen:
            return
        seen.add(id(obj))
        record = CENSUS.get(type(obj))
        if record is None:
            problems.append(f"{where}: {type(obj).__name__} has no census")
            return
        listed = set(record.names()) | set(record.not_state)
        held = attributes(obj)
        for name in sorted(held - listed):
            problems.append(f"{where}.{name}: neither state nor declared not state")
        for name in sorted(listed - held):
            problems.append(f"{where}.{name}: in the census but not on the object")
        for name, kind in record.fields:
            value = getattr(obj, name, None)
            if isinstance(kind, Record):
                visit(value, f"{where}.{name}")
            elif isinstance(kind, Device):
                visit(value, f"{where}.{name}")
            elif isinstance(kind, Array) and isinstance(kind.item, (Record, Device)):
                for n, item in enumerate(value or ()):
                    visit(item, f"{where}.{name}[{n}]")
        for name, kind in record.not_state.items():
            if isinstance(kind, NotState) and kind.category == "part":
                value = getattr(obj, name, None)
                if name in ("devices", "channels"):
                    for n, item in enumerate(value):
                        visit(item, f"{where}.{name}[{n}]")
                elif name not in ("row", "cpu"):
                    visit(value, f"{where}.{name}")

    visit(machine, "machine")
    cpu_listed = set(STATE_FIELDS) | set(CPU_NOT_STATE)
    held = set(vars(machine.cpu))
    for name in sorted(held - cpu_listed):
        problems.append(f"machine.cpu.{name}: neither in ChipState nor declared not state")
    if [name for name, _ in CPU_FIELDS] != list(STATE_FIELDS):
        problems.append("CPU_FIELDS differ from vr4300-python's ChipState fields (or their order)")
    if [name for name, _ in ROW.fields] != [f.name for f in dataclass_fields(MachineRow)]:
        problems.append("ROW differs from MachineRow's fields")
    return problems


def census_markdown() -> str:
    """The census as docs/savestate.md prints it (tests/test_savestate.py checks the copy
    there is current): every chunk's fields in order with their encodings, then every
    device kind, then what is not state."""
    lines: list[str] = []

    def table(title: str, record_fields, owner: str) -> None:
        lines.append(f"**{title}** ({owner})")
        lines.append("")
        lines.append("| # | Field | Encoding |")
        lines.append("| ---: | --- | --- |")
        for n, (name, kind) in enumerate(record_fields, 1):
            lines.append(f"| {n} | `{name}` | {_doc(kind)} |")
        lines.append("")

    for chunk in CHUNKS:
        for reach, record in chunk.segments:
            fields = CPU_FIELDS if record.cls is ChipState else record.fields
            table(f"`{chunk.tag.decode()}`", fields, record.cls.__name__)
    lines.append("**`JOYB`**: the five joybus channels in order, each " + _doc(JOYBUS))
    lines.append("")
    lines.append("**`PIDV`**: the PI's devices in bus order, " + _doc(PI_DEVICES))
    lines.append("")
    lines.append("**`CART`**: the image's CRC-32 (u32), its size in bytes (u32)")
    lines.append("")
    seen: set = set()
    for slot in (JOYBUS, CHANNEL_CHIP, PAK, PI_DEVICE):
        for kind, record in slot.kinds.items():
            if record.cls in seen:
                continue
            seen.add(record.cls)
            table(f"device kind {kind:#04x}", record.fields, record.cls.__name__)
    for record in (TILE, IMAGE, CHIP):
        table("record", record.fields, record.cls.__name__)
    lines.append("**Not state** (class, attribute: category, reason)")
    lines.append("")
    for cls, record in CENSUS.items():
        for name, kind in record.not_state.items():
            lines.append(f"- {cls.__name__}.`{name}`: {kind.category}, {kind.reason}")
    for name, kind in CPU_NOT_STATE.items():
        lines.append(f"- VR4300.`{name}`: {kind.category}, {kind.reason}")
    return "\n".join(lines) + "\n"


def _doc(kind) -> str:
    if isinstance(kind, Record):
        return f"record {kind.cls.__name__}"
    if isinstance(kind, Array) and isinstance(kind.item, (Record, Device)):
        head = f"[{kind.count}]" if kind.count is not None else " list (u32 n, then n)"
        return f"({_doc(kind.item)}){head}"
    if isinstance(kind, Device):
        kinds = ", ".join(f"{k:#04x} {r.cls.__name__}" for k, r in kind.kinds.items())
        none = "0 nothing, " if kind.allow_none else ""
        made = "; made anew on load" if kind.rebuild else ""
        return f"device: u8 kind ({none}{kinds}), then its fields{made}"
    return kind.doc()


__all__ = [
    "CENSUS", "CHUNKS", "MAGIC", "VERSION", "SaveStateError", "census_markdown",
    "census_problems", "convert_v1", "load", "parse", "restore", "save",
]  # fmt: skip

assert MIB == 1 << 20
