# SPDX-License-Identifier: MIT
"""R3: the save state (savestate.py, docs/savestate.md). The census guard (every attribute
of every part is state or declared not state, and the guard itself can fail), every field
written and read back (random values in every field, saved, loaded into a fresh console,
saved again: the same bytes), the container's refusals, and a state that continues
identically on a real program when the ROM is at hand."""

from __future__ import annotations

import os
import random
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from vr4300_python import ChipState  # noqa: E402

from n64_python import Cartridge, MachineRow, N64  # noqa: E402
from n64_python import savestate as ss  # noqa: E402
from n64_python.isviewer import ISViewer  # noqa: E402
from n64_python.joybus import Controller, ControllerPak, Eeprom, Rtc, RumblePak  # noqa: E402
from n64_python.saves import FlashRam, Sram  # noqa: E402


def cartridge(seed: int = 1) -> Cartridge:
    """A synthetic image (no ROM needed): the header byte and random contents."""
    rng = random.Random(seed)
    return Cartridge(b"\x80\x37\x12\x40" + rng.randbytes(0x10_0000 - 4))


def wired(cart: Cartridge | None = None, row: MachineRow = MachineRow()) -> N64:
    """A console with every device kind: controllers with a Controller Pak and a Rumble
    Pak, a bare controller, EEPROM 16K and the RTC on channel 4, FlashRAM and SRAM on the
    PI bus, the test host's ISViewer."""
    m = N64(row)
    m.insert(cart or cartridge())
    m.plug(0, Controller(ControllerPak()))
    m.plug(1, Controller(RumblePak()))
    m.plug(2, Controller())
    m.fit_saves(eeprom=Eeprom(16), rtc=Rtc(), flash=FlashRam(), sram=Sram())
    m.board.pi.devices.append(ISViewer())
    return m


# -- random values in every census field ---------------------------------------------------------


def value_for(kind, rng: random.Random, current):
    if isinstance(kind, ss.Int):
        bits = 8 * kind.size
        if kind.fmt.islower():
            return rng.randrange(-(1 << (bits - 1)), 1 << (bits - 1))
        return rng.randrange(1 << bits)
    if isinstance(kind, ss.Bool):
        return rng.random() < 0.5
    if isinstance(kind, ss.F64):
        return rng.uniform(-1e6, 1e6)
    if isinstance(kind, ss.Bytes):
        size = kind.size if kind.size is not None else rng.randrange(0, 40)
        return kind.kind(rng.randbytes(size))
    if isinstance(kind, ss.Str):
        return "".join(rng.choice("abcé✓\n") for _ in range(rng.randrange(8)))
    if isinstance(kind, ss.Array):
        count = kind.count if kind.count is not None else rng.randrange(0, 5)
        return kind.kind(value_for(kind.item, rng, None) for _ in range(count))
    if isinstance(kind, ss.Opt):
        return None if rng.random() < 0.3 else value_for(kind.item, rng, None)
    if isinstance(kind, ss.Sentinel):
        return kind.none if rng.random() < 0.3 else value_for(kind.item, rng, None)
    if isinstance(kind, ss.Tuple):
        return kind.kind(value_for(item, rng, None) for item in kind.items)
    if isinstance(kind, ss.Enum):
        return rng.choice(kind.names)
    raise AssertionError(kind)


def randomise(obj, record: ss.Record, rng: random.Random) -> None:
    for name, kind in record.fields:
        current = getattr(obj, name)
        if isinstance(kind, ss.Record):
            randomise(current, kind, rng)
        elif isinstance(kind, ss.Array) and isinstance(kind.item, ss.Record):
            for item in current:
                randomise(item, kind.item, rng)
        elif isinstance(kind, ss.Device):
            if current is not None:
                randomise(current, kind.kinds[kind.kind_of(current, name)], rng)
        elif isinstance(kind, ss.Array) and isinstance(kind.item, ss.Device):
            for item in current:
                randomise(item, kind.item.kinds[kind.item.kind_of(item, name)], rng)
        elif record is ss.EEPROM and name == "kbits":
            continue  # 4 or 16: the device's size follows it
        elif record in (ss.EEPROM, ss.SRAM) and name == "data":
            obj.data[:] = rng.randbytes(len(obj.data))  # the chip's capacity is wiring
        elif record is ss.RDRAM and name == "size":
            continue  # fixed by the machine row
        else:
            ss._assign(obj, name, value_for(kind, rng, current))


def randomised(seed: int, cart: Cartridge | None = None) -> N64:
    rng = random.Random(seed)
    m = wired(cart)
    for chunk in ss.CHUNKS:
        for reach, record in chunk.segments:
            if record.cls in (MachineRow, ChipState):
                continue
            randomise(reach(m), record, rng)
    cpu = {name: value_for(kind, rng, None) for name, kind in ss.CPU_FIELDS}
    m.cpu.restore(ChipState(**cpu))
    for device in m.board.pif.channels:
        if device is not None:
            randomise(device, ss.JOYBUS.kinds[ss.JOYBUS.kind_of(device, "")], rng)
    for device in m.board.pi.devices:
        randomise(device, ss.PI_DEVICE.kinds[ss.PI_DEVICE.kind_of(device, "")], rng)
    m.board.rdram.remap()  # derived (the census), as a load rebuilds it
    return m


# -- the census guard ------------------------------------------------------------------------------


def test_every_attribute_of_every_part_is_state_or_declared_not_state():
    m = wired()
    assert ss.census_problems(m) == []
    m.board.pif.channels[0].insert(None)  # a controller without its pak
    assert ss.census_problems(m) == []


def test_the_census_guard_fails_on_an_attribute_nobody_classified():
    m = wired()
    m.board.vi.new_counter = 0  # as a change that forgot the census would leave it
    m.board.pif.channels[4].chips[0].shadow = b""
    problems = ss.census_problems(m)
    assert any("vi.new_counter" in p for p in problems)
    assert any("chips[0].shadow" in p for p in problems)
    m = wired()
    m.board.pi.devices.append(object())  # a device class with no census
    assert any("has no census" in p for p in ss.census_problems(m))


def test_the_census_in_the_docs_is_current():
    """docs/savestate.md carries the census n64-rust transcribes; it must be the code's."""
    text = (ROOT / "docs/savestate.md").read_text()
    begin, end = "<!-- census:begin -->\n", "<!-- census:end -->"
    printed = text[text.index(begin) + len(begin) : text.index(end)]
    assert printed == ss.census_markdown(), "regenerate with savestate.census_markdown()"


def test_every_not_state_attribute_has_a_category_and_a_reason():
    for record in ss.CENSUS.values():
        for name, kind in record.not_state.items():
            assert kind.reason, (record.cls.__name__, name)
            assert kind.category in ("part", "wiring", "derived", "host", "identity", "transient")


# -- every field written and read back -----------------------------------------------------------


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_values_in_every_field_survive_save_and_load(seed):
    m = randomised(seed)
    data = ss.save(m)
    again = ss.restore(data, m.cartridge)  # a fresh console, every device made blank
    assert ss.save(again) == data
    into = wired(m.cartridge)  # a console the host wired, blank devices of the same kinds
    ss.load(into, data)
    assert ss.save(into) == data
    pages = [None if p is None else (m.board.rdram.chips.index(p[0]), p[1])
             for p in m.board.rdram.pages]  # fmt: skip
    for other in (again, into):
        assert pages == [None if p is None else (other.board.rdram.chips.index(p[0]), p[1])
                         for p in other.board.rdram.pages]  # fmt: skip
    assert into.board.pif.channels[0].pak is not m.board.pif.channels[0].pak  # made anew
    assert into.board.sp.rsp.dmem is into.board.sp.dmem is into.board.rdp.dmem  # still shared


#: the widest values parts hold, from the hardware, not from the census (whose widths the
#: random test draws from, so it cannot see a width the census gets wrong): (part, field,
#: value)
WIDEST = (
    (lambda m: m.board.sp.rsp, "pc", 0xFFC),  # the last IMEM word (DOC: 4 KB IMEM)
    (lambda m: m.board.sp.rsp, "delay_target", 0xFFC),
    (lambda m: m.board.sp, "dma_spaddr", 0x1FFF),  # DMEM and IMEM both, 13 bits
    (lambda m: m.board.vi, "line", 0x3FF),  # V_CURRENT is 10 bits
    (lambda m: m.board.pi, "dma_until", 1 << 62),  # board time, past a day of running
)


def test_the_widest_values_the_parts_hold_survive():
    m = wired()
    for reach, name, value in WIDEST:
        setattr(reach(m), name, value)
    f = ss.restore(ss.save(m), m.cartridge)
    for reach, name, value in WIDEST:
        assert getattr(reach(f), name) == value, name


def test_loading_into_a_used_console_rebuilds_what_is_derived():
    m = randomised(5)
    data = ss.save(m)
    used = randomised(6, m.cartridge)
    used.board.rdp.core.snapshot()  # the RDP's attribute snapshot, taken
    used.frozen = "frozen"
    ss.load(used, data)
    assert used.board.rdp.core._snap is None and used.frozen is None
    assert ss.save(used) == data


def test_the_rsp_goes_on_alike_when_imem_changed_under_its_plan():
    """The RSP's issue plan is not saved, so it may not hold more than IMEM does (rsp-python
    decision P34): a plan made for an instruction that the CPU then replaces must not time
    the new one. Before 2026-12-23 the saved console issued it 2 cycles late."""
    from rsp_python import assemble

    m = wired()
    rsp, imem = m.board.sp.rsp, m.board.sp.imem

    def put(address: int, line: str) -> None:
        imem[address : address + 4] = assemble(line).to_bytes(4, "big")

    for n, line in enumerate(("lw $t0, 0($zero)", "addu $t1, $t0, $t0", "addiu $t2, $zero, 1")):
        put(4 * n, line)
    rsp.set_pc(0)
    rsp.step()
    start = rsp.cycle
    assert rsp.next_issue() == start + 3  # the load's latency
    put(4, "addiu $t1, $zero, 1")  # no operand of the load's
    for console in (m, ss.restore(ss.save(m), cartridge())):
        core = console.board.sp.rsp
        issued = []
        for _ in range(2):
            core.step()
            issued.append(core.cycle - start)
        assert issued == [1, 2]


def test_save_only_reads_the_machine():
    m = randomised(4)
    assert ss.save(m) == ss.save(m)


# -- the container's refusals ------------------------------------------------------------------


def chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    pos, out = 10, []
    while pos < len(data):
        tag, (length,) = data[pos : pos + 4], struct.unpack(">I", data[pos + 4 : pos + 8])
        out.append((tag, data[pos + 8 : pos + 8 + length]))
        pos += 8 + length
    return out


def build(parts: list[tuple[bytes, bytes]], version: int = ss.VERSION) -> bytes:
    """A file from chunks, its END CRC made right."""
    body = ss.MAGIC + struct.pack(">H", version)
    for tag, payload in parts:
        if tag != b"END ":
            body += tag + struct.pack(">I", len(payload)) + payload
    return body + b"END " + struct.pack(">II", 4, zlib.crc32(body))


@pytest.fixture(scope="module")
def saved():
    m = wired()
    return m, ss.save(m)


def refused(data: bytes, match: str, machine: N64 | None = None) -> None:
    with pytest.raises(ss.SaveStateError, match=match):
        ss.load(machine or wired(), data)


def test_the_file_reads_back_as_written(saved):
    m, data = saved
    assert build(chunks(data)) == data
    assert [tag for tag, _ in chunks(data)] == ss.TAGS


def test_refuses_another_magic_or_version(saved):
    _, data = saved
    refused(b"N64STATF" + data[8:], "not an N64STATE")
    refused(build(chunks(data), version=3), "version 3")
    refused(build(chunks(data), version=0), "version 0")


def test_a_version_1_state_converts(saved):
    """Version 1 (to 2026-12-13) lacks the RSP's pipeline fields: ``convert_v1`` appends
    them at rest; the converted state loads, and the RSP's registers are the state's."""
    machine, data = saved
    parts = chunks(data)
    tail = len(ss.V2_RSP_PIPELINE_AT_REST)
    v1 = build([(t, p[:-tail] if t == b"RSP " else p) for t, p in parts], version=1)
    converted = ss.convert_v1(v1)
    again = ss.restore(converted, machine.cartridge)
    rsp, rsp2 = machine.board.sp.rsp, again.board.sp.rsp
    assert (rsp2.r, rsp2.pc, rsp2.cycle, rsp2._load_at) == (rsp.r, rsp.pc, 0, -8)
    assert ss.parse(v1)[b"RSP "] == ss.parse(converted)[b"RSP "]
    refused(v1[:-1] + bytes([v1[-1] ^ 1]), "CRC")


def test_refuses_unknown_missing_repeated_or_misplaced_chunks(saved):
    _, data = saved
    parts = chunks(data)
    refused(build(parts[:3] + [(b"XTRA", b"")] + parts[3:]), "unknown chunk 'XTRA'")
    refused(build(parts[:3] + parts[4:]), "out of place")  # RI missing
    refused(build(parts[:4] + parts[3:]), "out of place")  # RI twice
    refused(build([parts[1], parts[0]] + parts[2:]), "out of place")
    refused(data[:-20], "missing|ends")


def test_refuses_a_payload_not_read_to_its_end_or_ending_early(saved):
    _, data = saved
    parts = chunks(data)
    mi = ss.TAGS.index(b"MI  ")
    refused(build(parts[:mi] + [(b"MI  ", parts[mi][1] + b"\0")] + parts[mi + 1 :]), "left over")
    refused(build(parts[:mi] + [(b"MI  ", parts[mi][1][:-1])] + parts[mi + 1 :]), "ends early")


def test_refuses_a_damaged_file(saved):
    _, data = saved
    damaged = bytearray(data)
    damaged[len(data) // 2] ^= 1
    refused(bytes(damaged), "CRC-32 differs")
    refused(data + b"\0", "after END")


def test_refuses_another_cartridge_or_machine_row(saved):
    _, data = saved
    refused(data, "cartridge CRC-32", wired(cartridge(seed=2)))
    refused(data, "machine row", wired(row=MachineRow(memory_mib=8)))


def test_refuses_a_console_wired_differently(saved):
    m, data = saved
    other = wired(m.cartridge)
    other.plug(1, None)
    refused(data, "joybus channel 1: the state has a Controller, the console nothing", other)
    other = wired(m.cartridge)
    other.plug(3, Controller())
    refused(data, "joybus channel 3: the state has nothing there", other)
    other = wired(m.cartridge)
    other.board.pif.channels[4].chips.reverse()
    refused(data, "chips", other)
    other = wired(m.cartridge)
    other.board.pi.devices.pop()
    refused(data, "PI devices", other)
    other = wired(m.cartridge)
    other.board.pif.channels[4].chips[0] = Eeprom(4)
    refused(data, "EEPROM 16 Kbit, the console's 4", other)
    other = wired(m.cartridge)
    other.board.pi.devices[1] = Sram(size=0x18000)
    refused(data, "SRAM of 32768 bytes", other)
    other = wired(m.cartridge)
    devices = other.board.pi.devices
    devices[1], devices[2] = devices[2], devices[1]
    refused(data, "PI device 1", other)


def test_refuses_an_unknown_device_kind(saved):
    _, data = saved
    parts = chunks(data)
    pidv = ss.TAGS.index(b"PIDV")
    payload = bytearray(parts[pidv][1])
    payload[4] = 0x7F  # the first device's kind (after the u32 count)
    refused(build(parts[:pidv] + [(b"PIDV", bytes(payload))] + parts[pidv + 1 :]), "kind 0x7f")


def test_a_refused_load_leaves_the_console_untouched(saved):
    m, data = saved
    target = randomised(9, cartridge(seed=3))
    before = ss.save(target)
    with pytest.raises(ss.SaveStateError):
        ss.load(target, data)  # another cartridge
    assert ss.save(target) == before


def test_the_writer_refuses_what_it_cannot_write():
    m = wired()
    m.board.pi.devices.append(object())
    with pytest.raises(ss.SaveStateError, match="whose census the state has not"):
        ss.save(m)
    m = wired()
    m.board.vi.line = 1 << 40
    with pytest.raises(ss.SaveStateError, match="VI.line: .* does not fit u32"):
        ss.save(m)
    m = wired()
    m.board.ai.enabled = 1
    with pytest.raises(ss.SaveStateError, match="AI.enabled: 1 where a bool"):
        ss.save(m)
    m = wired()
    m.board.sp.rsp.collision = (0, 0, 0, 0)
    with pytest.raises(ss.SaveStateError, match="collision: not at rest"):
        ss.save(m)
    m = wired()
    m.board.rdp.core.pipeline.spans.append(object())
    with pytest.raises(ss.SaveStateError, match="spans: not at rest"):
        ss.save(m)


# -- a real program continues identically -------------------------------------------------------


def dillon(name: str) -> Path:
    default = ROOT.parent / "vr4300-python/reference/test-roms/dillon-n64-tests"
    path = Path(os.environ.get("DILLON_N64_TESTS", default)) / name
    if not path.is_file():
        pytest.skip(f"{path} not present (vr4300-python's fetch script)")
    return path


def test_a_state_saved_during_the_boot_continues_identically():
    """Dillon's basic.z64 booting (its IPL3 has PI DMA and the SI under way): saved, loaded
    into a fresh console, both run on 300,000 instructions; against an unbroken run that
    never saved too (save only reads)."""
    cart = Cartridge(dillon("basic.z64").read_bytes())
    machines = []
    for _ in range(2):
        m = N64()
        m.boot(cart)
        m.plug(0, Controller())
        m.run(400_000)
        machines.append(m)
    unbroken, saver = machines
    data = ss.save(saver)
    fresh = N64()
    fresh.insert(cart)
    fresh.plug(0, Controller())
    ss.load(fresh, data)
    for m in (unbroken, saver, fresh):
        m.run(300_000)
    assert ss.save(fresh) == ss.save(saver) == ss.save(unbroken)


def test_work_the_test_roms_never_leave_in_flight_survives():
    """Two kinds of state no test ROM's save point holds (the seeded faults found both blind:
    declared not state, nothing failed): a SYNC_FULL still due and 9th bits set in RDRAM.
    Both put into a booting console through the board's own ports, saved, loaded into a
    fresh console; checked by name here (this list is the test's, not the census's, so a
    field the census wrongly drops still fails), then both run on with the DP interrupt
    compared."""
    cart = Cartridge(dillon("basic.z64").read_bytes())
    m = N64()
    m.boot(cart)
    m.plug(0, Controller())
    m.run(400_000)
    rdram, dpc = m.board.rdram, m.board.rdp
    for n, paddr in enumerate(range(0x1000, 0x1100, 3)):
        rdram.write_hidden(paddr, n & 1 ^ 1)
    dpc._run_mark = dpc.core.now
    dpc._run_base = dpc.now() // 3 + 50_000  # RCP cycles: due well after the save point
    dpc._sync_full()
    assert dpc.syncs
    fresh = N64()
    fresh.insert(cart)
    fresh.plug(0, Controller())
    ss.load(fresh, ss.save(m))
    assert fresh.board.rdp.syncs == dpc.syncs
    assert [c.hidden for c in fresh.board.rdram.chips] == [c.hidden for c in rdram.chips]
    for each in (m, fresh):
        each.run(300_000)
    assert not dpc.syncs  # the SYNC_FULL completed in the window
    assert fresh.board.mi.interrupt == m.board.mi.interrupt
    assert ss.save(fresh) == ss.save(m)
