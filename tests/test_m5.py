# SPDX-License-Identifier: MIT
"""M5 unit tests: SI DMA and its interrupt, the PIF's joybus frame (parse on command bit 0,
execute on RD64B), the controller, Controller Pak and Rumble Pak, EEPROM, RTC, SRAM and
FlashRAM, as pif.py, joybus.py and saves.py document them (DOC from n64brew; HYPOTHESIS
choices pinned)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python import N64  # noqa: E402
from n64_python import mi as mi_mod  # noqa: E402
from n64_python.joybus import (  # noqa: E402
    Controller, ControllerPak, Eeprom, Rtc, RumblePak, address_checksum, data_crc,
)  # fmt: skip
from n64_python.saves import FlashRam, Sram  # noqa: E402

LOAD, STORE = 1, 2
SI_BASE = 0x04800000


def machine() -> N64:
    m = N64()
    m.board.rdram.initialised()
    return m


def run_frame(m: N64, frame: bytes, now: int = 0) -> bytes:
    """WR64B the frame from RDRAM 0x1000, then RD64B to 0x2000; the PIF RAM image back."""
    bus = m.board.bus
    m.board.rdram.load(0x1000, frame.ljust(64, b"\0"))
    si = m.board.si
    si.write(0, 0x1000, now)
    si.write(4 * 4, 0x1FC007C0, now)  # WR64B
    now = si.next_event
    si.update(now)
    si.write(0, 0x2000, now)
    si.write(1 * 4, 0x1FC007C0, now)  # RD64B
    now = si.next_event
    si.update(now)
    del bus
    return m.board.rdram.dump(0x2000, 64)


def test_si_dma_busy_until_done_then_the_interrupt():
    m = machine()
    si, mi = m.board.si, m.board.mi
    si.write(0, 0x1000, 0)
    si.write(4 * 4, 0x1FC007C0, 0)
    assert si.read(6 * 4, 1) & 1  # DMA_BUSY
    assert not mi.interrupt & mi_mod.SI
    si.update(si.next_event)
    assert not si.read(6 * 4, si.next_event) & 1
    assert mi.interrupt & mi_mod.SI and si.read(6 * 4, 0) & (1 << 12)
    si.write(6 * 4, 0, 0)  # any STATUS write acknowledges (DOC)
    assert not mi.interrupt & mi_mod.SI


def test_direct_pif_ram_write_ends_with_the_si_interrupt():
    """DOC: direct writes cause interrupts exactly like DMA transfers."""
    m = machine()
    bus, mi = m.board.bus, m.board.mi
    bus.write(0x1FC007C0, 4, 0x12345678, STORE)
    assert bus.read(0x1FC007C0, 4, LOAD)[0] == 0x12345678
    m.board.si.update(m.board.si.next_event)
    assert mi.interrupt & mi_mod.SI


def test_controller_info_and_state_through_the_frame():
    m = machine()
    pad = Controller()
    m.plug(0, pad)
    pad.press("A", "C_LEFT")
    pad.x, pad.y = 5, -3
    frame = bytes([0x01, 0x03, 0x00, 0, 0, 0,  # ch 0: Info
                   0xFE]) + bytes(56) + b"\x01"  # fmt: skip
    ram = run_frame(m, frame)
    assert ram[1] == 0x03 and ram[3:6] == bytes((0x05, 0x00, 0x02))  # no pak: status 2
    frame = bytes([0x01, 0x04, 0x01, 0, 0, 0, 0, 0xFE]) + bytes(55) + b"\x01"
    ram = run_frame(m, frame)
    assert ram[3:7] == bytes((0x80, 0x02, 5, 0xFD))


def test_script_stick_reaches_the_reply(tmp_path):
    """run_cart's controller scripts: ``"stick": [x, y]`` holds the two signed bytes of the
    0x01 reply (DOC: Joybus Protocol, "Standard Controller"); a record without it centres
    the stick; a value beyond a byte is refused."""
    import pytest

    sys.path.insert(0, str(ROOT / "validation"))
    from run_cart import apply, read_script

    script = tmp_path / "s.jsonl"
    script.write_text('{"frame": 9, "port": 1, "buttons": []}\n'
                      '{"frame": 2, "port": 1, "buttons": ["a"], "stick": [-85, 69]}\n')  # fmt: skip
    records = read_script(script)
    assert [f for f, _ in records] == [2, 9]
    pad = Controller()
    apply(pad, records[0][1])
    assert pad.transact(b"\x01", 4) == bytes((0x80, 0x00, 0xAB, 0x45))
    apply(pad, records[1][1])
    assert pad.transact(b"\x01", 4) == bytes(4)
    script.write_text('{"frame": 2, "port": 1, "buttons": [], "stick": [128, 0]}\n')
    with pytest.raises(SystemExit):
        read_script(script)


def test_run_cart_says_whether_the_expansion_pak_is_in():
    """run_cart's first line: 4 MiB names the pak, how games show it is missing, and
    --memory 8 (docs/status.md, "Which games want the pak")."""
    sys.path.insert(0, str(ROOT / "validation"))
    from run_cart import memory_note

    assert "no Expansion Pak" in memory_note(4) and "--memory 8" in memory_note(4)
    assert "Expansion Pak is in" in memory_note(8)


def test_empty_port_sets_no_device_and_unknown_command_times_out():
    m = machine()
    m.plug(1, Controller())
    frame = bytes([0x01, 0x03, 0x00, 0, 0, 0,  # ch 0: nothing plugged
                   0x01, 0x01, 0x77, 0,  # ch 1: an unknown command
                   0xFE]).ljust(63, b"\0") + b"\x01"  # fmt: skip
    ram = run_frame(m, frame)
    assert ram[1] == 0x83  # RX with 0x80: no device (DOC)
    assert ram[7] == 0x41  # RX with 0x40: timeout (DOC)


def test_escape_bytes_skip_channels_and_the_skip_flag_writes_nothing():
    m = machine()
    m.plug(2, Controller())
    m.plug(3, Controller())
    frame = bytes([0x00, 0x00, 0xFF,  # skip ch 0 and 1; a nop
                   0x81, 0x03, 0x00, 0xAA, 0xAA, 0xAA,  # ch 2 with the skip bit
                   0x01, 0x03, 0x00, 0, 0, 0, 0xFE]).ljust(63, b"\0") + b"\x01"  # fmt: skip
    ram = run_frame(m, frame)
    assert ram[6:9] == b"\xaa\xaa\xaa"
    assert ram[12:15] == bytes((0x05, 0x00, 0x02))


def test_parse_happens_on_command_bit_0_and_clears_it():
    m = machine()
    pif = m.board.pif
    pif.write_block(bytes([0x01, 0x03, 0x00, 0, 0, 0, 0xFE]) + bytes(56) + b"\x01")
    assert pif.ram[0x3F] & 1 == 0 and len(pif.handshakes) == 1


def test_a_handshake_with_nothing_to_send_resets_and_times_out():
    """TX 0 with the reset flag (0x40): DOC gives 0x01-0x3F as the valid lengths, so what a
    console answers is not known; HYPOTHESIS: the reset, no command, no reply (0x40)."""
    m = machine()
    pad = Controller()
    pad.x = 40
    m.plug(0, pad)
    ram = run_frame(m, bytes([0x40, 0x01, 0xAA, 0xFE]).ljust(63, b"\0") + b"\x01")
    assert ram[:3] == bytes((0x40, 0x41, 0xAA)) and pad.x == 0


def test_lengths_rewritten_after_the_parse_never_leave_pif_ram():
    """DOC: the parse keeps the handshakes' addresses; the lengths are read when it runs.
    A direct write between the two makes RX 33 at 0x30: past the RAM, so it is not run
    (HYPOTHESIS), and PIF RAM keeps its 64 bytes and its command byte."""
    m = machine()
    pad = Controller()
    pad.x = 40
    m.plug(0, pad)
    pif = m.board.pif
    pif.write_block(b"\xff" * 0x30 + b"\x03\x01\x02\x00\x00\xfe" + b"\xff" * 9 + b"\x01")
    assert pif.handshakes == [(0, 0x30, False)]
    pif.write_word(0x30, 0x43210200)  # ... and the reset flag, not acted on either
    before = bytes(pif.ram)
    pif.execute()
    assert bytes(pif.ram) == before and len(pif.ram) == 64 and pad.x == 40
    pif.write_word(0x30, 0x03010200)
    pif.execute()  # it fits again: it runs
    assert pif.ram[0x35] == 0  # the reply's first byte (no pak: zeros) over the 0xFE


def test_no_frame_raises_or_changes_the_size_of_pif_ram():
    """Guest bytes are any bytes: random frames, rewritten at random between the parse and
    the run, over every device."""
    import random

    rng = random.Random(1)
    m = machine()
    for port, pad in enumerate((Controller(), Controller(ControllerPak()),
                                Controller(RumblePak()))):  # fmt: skip
        m.plug(port, pad)
    m.fit_saves(eeprom=Eeprom(4), rtc=Rtc())
    pif = m.board.pif
    lead = (0x00, 0x01, 0x02, 0x03, 0x0A, 0x23, 0x40, 0x41, 0x43, 0x80, 0xC0, 0xFD, 0xFE, 0xFF)
    for _ in range(3000):
        frame = bytearray(rng.choice(lead) if rng.random() < 0.6 else rng.randrange(256)
                          for _ in range(64))  # fmt: skip
        frame[0x3F] = 1
        pif.write_block(bytes(frame))
        for _ in range(rng.randrange(4)):
            word = int.from_bytes(bytes(rng.choice(lead) for _ in range(4)), "big")
            pif.write_word(4 * rng.randrange(15), word)
        pif.execute()
        assert len(pif.ram) == 64
    chips = m.board.pif.channels[4].chips
    assert len(chips[0].data) == 512 and len(chips[1].sram) == len(chips[1].control) == 8


def test_si_wr4b_waits_for_the_transfer_under_way():
    """HYPOTHESIS, as a direct write's: the pending 64-byte read is finished, not lost
    (DOC: the WR4B register is "basically broken")."""
    m = machine()
    si, pif = m.board.si, m.board.pif
    pif.ram[0:4] = b"\xaa\xbb\xcc\xdd"
    si.write(0, 0x1000, 0)
    si.write(1 * 4, 0x1FC007C0, 0)  # RD64B
    si.write(2 * 4, 0x12345678, 10)  # WR4B
    assert m.board.rdram.dump(0x1000, 4) == b"\xaa\xbb\xcc\xdd" and si.dram_addr == 0x103C
    assert si.pending[0] == "io"


def test_si_wr4b_finishes_a_4_byte_packet_under_way():
    """HYPOTHESIS, the same rule: the first packet ends at the second write, its interrupt
    raised there, and the second's comes at its own end."""
    m = machine()
    si, mi = m.board.si, m.board.mi
    si.write(2 * 4, 0x11223344, 0)
    first = si.next_event
    si.write(2 * 4, 0x55667788, 10)
    assert mi.interrupt & mi_mod.SI and si.next_event == first + 10
    si.write(6 * 4, 0, 11)
    assert not mi.interrupt & mi_mod.SI
    si.update(first + 10)
    assert mi.interrupt & mi_mod.SI


def test_a_rewritten_handshake_may_end_before_the_command_byte_only():
    """HYPOTHESIS, the parse's rule at the run: a frame ending at 0x3E runs, one whose
    reply would end on the command byte 0x3F changes nothing."""
    for rx, runs in ((6, True), (7, False)):
        m = machine()
        m.plug(0, Controller())
        pif = m.board.pif
        pif.ram[:] = b"\xff" * 0x36 + bytes([1, 4, 1, 0, 0, 0, 0]) + b"\xfe\xff\x01"
        pif.command()
        assert pif.handshakes == [(0, 0x36, False)]
        pif.ram[0x37] = rx
        before = bytes(pif.ram)
        pif.execute()
        assert (bytes(pif.ram) != before) == runs and pif.ram[0x3F] == before[0x3F]


def test_address_checksum_and_crc():
    """DOC tables: 0x8001 for the pak's 0x8000 (bit 15's XOR 0x01); CRC-8 poly 0x85."""
    assert address_checksum(0x8000) == 0x01
    assert address_checksum(0x0020) == 0x15
    assert data_crc(bytes(32)) == 0
    assert data_crc(b"\x01") == 0x85


def pak_frame(command: int, address: int, data: bytes = b"") -> bytes:
    word = address | address_checksum(address)
    tx = bytes([command, word >> 8, word & 0xFF]) + data
    rx = 33 if command == 2 else 1
    return bytes([len(tx), rx]) + tx + bytes(rx) + b"\xfe"


def test_controller_pak_write_then_read_after_info_with_crcs():
    m = machine()
    pad = Controller(ControllerPak())
    m.plug(0, pad)
    data = bytes(range(32))
    # before the first Info the new pak answers as absent (DOC)
    ram = run_frame(m, pak_frame(3, 0x0100, data).ljust(63, b"\0") + b"\x01")
    assert ram[37] == data_crc(data) ^ 0xFF
    run_frame(m, bytes([1, 3, 0, 0, 0, 0, 0xFE]).ljust(63, b"\0") + b"\x01")  # Info: 3
    ram = run_frame(m, pak_frame(3, 0x0100, data).ljust(63, b"\0") + b"\x01")
    assert ram[37] == data_crc(data)
    ram = run_frame(m, pak_frame(2, 0x0100).ljust(63, b"\0") + b"\x01")
    assert ram[5:37] == data and ram[37] == data_crc(data)
    # a bad address checksum answers as absent (DOC)
    bad = pak_frame(2, 0x0100)
    bad = bad[:4] + bytes([bad[4] ^ 1]) + bad[5:]
    ram = run_frame(m, bad.ljust(63, b"\0") + b"\x01")
    assert ram[5:37] == bytes(32) and ram[37] == 0xFF


def test_rumble_pak_unlock_and_motor():
    pad = Controller(RumblePak())
    pad._pak_new = False
    pak = pad.pak
    pad.transact(bytes([3, 0x80, 0x01]) + bytes([0x80] * 32), 1)
    assert pak.unlocked
    word = 0xC000 | address_checksum(0xC000)
    pad.transact(bytes([3, word >> 8, word & 0xFF]) + bytes([1] * 32), 1)
    assert pak.motor


def test_reset_combination_sets_rst_and_recentres():
    pad = Controller()
    pad.press("L", "R", "START")
    pad.x = 40
    reply = pad.transact(b"\x01", 4)
    assert reply[0] & 0x10 == 0 and reply[1] & 0x80 and reply[2] == 0 and pad.x == 0


def test_eeprom_4k_and_16k_read_write_info_and_busy():
    m = machine()
    eeprom = Eeprom(4)
    m.fit_saves(eeprom=eeprom)
    ram = run_frame(m, bytes([1, 3, 0, 0, 0, 0, 0xFE]).rjust(7, b"\0").ljust(63, b"\0") + b"\x01")
    # channel 4 is the fifth handshake: skip 0-3 first
    frame = bytes([0, 0, 0, 0, 1, 3, 0, 0, 0, 0, 0xFE]).ljust(63, b"\0") + b"\x01"
    ram = run_frame(m, frame)
    assert ram[7:10] == bytes((0x00, 0x80, 0x00))
    frame = bytes([0, 0, 0, 0, 10, 1, 5, 0x42] + list(range(8)) + [0, 0xFE]).ljust(63, b"\0") + b"\x01"
    ram = run_frame(m, frame)
    assert ram[16] == 0 and eeprom.data[0x42 * 8 & 0x1FF : 0x42 * 8 % 512 + 8] == bytes(range(8))
    assert eeprom.busy_until > 0
    big = Eeprom(16)
    big.data[0x42 * 8 : 0x42 * 8 + 8] = b"ABCDEFGH"
    assert big.transact(bytes([4, 0x42]), 8) == b"ABCDEFGH"
    assert Eeprom(4).transact(b"\x00", 3) == bytes((0, 0x80, 0))
    assert big.transact(b"\x00", 3) == bytes((0, 0xC0, 0))


def test_rtc_info_blocks_and_write_protect():
    rtc = Rtc()
    assert rtc.transact(b"\x06", 3) == bytes((0x00, 0x10, 0x00))
    t = rtc.transact(bytes([7, 2]), 9)
    assert t[:8] == bytes((0x00, 0x00, 0x80, 0x01, 1, 0x01, 0x01, 1)) and t[8] == 0
    rtc.transact(bytes([8, 0, 0x00, 0x04, 0, 0, 0, 0, 0, 0]), 1)  # unprotect, stop
    assert rtc.transact(b"\x06", 3)[2] == 0x80
    rtc.transact(bytes([8, 2, 0x30, 0x59, 0x92, 0x24, 3, 0x12, 0x99, 0]), 1)
    assert rtc.transact(bytes([7, 2]), 9)[:3] == bytes((0x30, 0x59, 0x92))
    assert rtc.transact(bytes([7, 3]), 9)[:8] == bytes(8)
    assert rtc.transact(bytes([7, 6]), 9)[:3] == bytes((0x30, 0x59, 0x92))  # wraps in 4


def test_sram_on_pi_domain_2_by_direct_io():
    m = machine()
    sram = Sram()
    m.fit_saves(sram=sram)
    bus = m.board.bus
    bus.write(0x08000010, 4, 0xCAFEBABE, STORE)
    m.board.pi.direct_read(0x08000010, 10**9)
    assert sram.data[0x10:0x14] == bytes.fromhex("cafebabe")
    assert m.board.pi.direct_read(0x08000010, 10**9) == 0xCAFEBABE


def flash_cmd(flash, word):
    flash.write16(0x08010000, word >> 16)
    flash.write16(0x08010002, word & 0xFFFF)


def test_flashram_id_erase_program_status_and_read():
    flash = FlashRam()
    flash_cmd(flash, 0xE1000000)
    ident = [flash.read16(0x08000000 + 2 * n) for n in range(4)]
    assert ident == [0x1111, 0x8001, 0x0032, 0x00F1]
    flash_cmd(flash, 0x4B000080)  # sector 1
    flash_cmd(flash, 0x78000000)
    assert flash.read16(0x08000000) & 0xFF == 0x88  # ready, erase OK; status mode
    flash_cmd(flash, 0xB4000000)
    for n in range(0, 128, 2):
        flash.write16(0x08000000 + n, 0x1200 + n)
    flash_cmd(flash, 0xA5000081)  # page 0x81
    assert flash.read16(0x08000000) & 0xFF == 0x84
    flash_cmd(flash, 0xF0000000)
    assert flash.read16(0x08000000 + 0x81 * 128 + 4) == 0x1204
    word = FlashRam(chip="MX29L1100")
    word.data[8:10] = b"\xab\xcd"
    assert word.read16(0x08000004) == 0xABCD  # word-addressed: offset 4 is byte 8 (DOC)


def test_pif_rom_locator_follows_the_tools_names_and_order(tmp_path):
    """pif_rom.py: N64_PIF_ROM (a file) wins; else N64_PIF_DIR with emu-tools ares's names
    in order. Dummy bytes only: no firmware is held or used by the tests."""
    import zipfile

    import pytest

    from n64_python.pif_rom import PifRomMissing, find_pif_rom

    with zipfile.ZipFile(tmp_path / "n64.zip", "w") as archive:
        archive.writestr("pifntsc.bin", b"zip member")
    assert find_pif_rom(environ={"N64_PIF_DIR": str(tmp_path)})[0] == b"zip member"
    (tmp_path / "pifntsc.bin").write_bytes(b"mame name")
    assert find_pif_rom(environ={"N64_PIF_DIR": str(tmp_path)})[0] == b"mame name"
    (tmp_path / "pif.ntsc.rom").write_bytes(b"ares name")
    assert find_pif_rom(environ={"N64_PIF_DIR": str(tmp_path)})[0] == b"ares name"
    (tmp_path / "file.bin").write_bytes(b"file")
    env = {"N64_PIF_DIR": str(tmp_path), "N64_PIF_ROM": str(tmp_path / "file.bin")}
    assert find_pif_rom(environ=env)[0] == b"file"
    with pytest.raises(PifRomMissing):
        find_pif_rom("PAL", environ={"N64_PIF_DIR": str(tmp_path)})
