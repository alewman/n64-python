# SPDX-License-Identifier: MIT
"""R4 unit tests: the CIC's boot exchange (cic.py), the PIF's power-on, boot-mode commands
and run-mode challenge (pif.py), the PIF ROM's mapping until lockout, the machine's PIF boot
and the locator's MAME_ROMPATH. Dummy bytes only: no firmware is held or used here (the
PIF boot through the player's ROM is validation/run_pif_boot.py)."""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("N64_SRC", str(ROOT / "src")))

from n64_python import Cartridge, Freeze, MachineRow, N64  # noqa: E402
from n64_python import savestate as ss  # noqa: E402
from n64_python.cic import (  # noqa: E402
    CIC, KEYS, answer_6105, descramble, descramble_nibbles, join, nibbles, receive, scramble,
    scramble_nibbles,
)  # fmt: skip
from n64_python.pif import PIF  # noqa: E402
from n64_python.pif_rom import find_pif_rom, find_pif_rom_mame  # noqa: E402

DUMMY_ROM = bytes(range(256)) * 8  # 2048 bytes of a counting pattern, not a firmware


def cart(region: bytes = b"E") -> Cartridge:
    image = bytearray(b"\x80\x37\x12\x40" + bytes(0x2000 - 4))
    image[0x3E] = region[0]
    return Cartridge(bytes(image))  # an unknown IPL3: the census's default, 6102


def test_the_seed_scramble_is_the_pages_example():
    """DOC (CIC-NUS > Seeds): B5 3F 3F is sent as B5 F5 35."""
    assert scramble(bytes.fromhex("b53f3f")) == bytes.fromhex("b5f535")
    assert descramble(bytes.fromhex("b5f535")) == bytes.fromhex("b53f3f")


def test_the_checksum_scramble_is_the_pages_example():
    """FITTED to the page's example (CIC-NUS > Checksum): the byte rule on nibbles, four
    times over, sends 3F DF A5 36 C0 F1 D8 59 as 3F 57 29 3E 54 7C F5 90."""
    plain = nibbles(bytes.fromhex("3fdfa536c0f1d859"))
    wire = nibbles(bytes.fromhex("3f57293e547cf590"))
    assert scramble_nibbles(plain) == wire
    assert descramble_nibbles(wire) == plain
    assert scramble(bytes.fromhex("3fdfa536c0f1d859")) != bytes.fromhex("3f57293e547cf590")


@pytest.mark.parametrize("variant", sorted(KEYS))
def test_the_pif_receives_what_each_cic_sends(variant):
    cic = CIC(variant)
    ident, ipl2, ipl3, checksum = receive(cic.boot_stream())
    assert ident == (0x5 if variant.startswith("7") else 0x1)  # DOC: 0x1 NTSC, 0x5 PAL
    assert ipl2 == ipl3 == KEYS[variant][0]
    assert checksum == KEYS[variant][1].to_bytes(6, "big")


def test_a_pal_header_names_the_pal_part_of_the_cic():
    assert CIC.for_cartridge(cart(b"E")).variant == "6102"
    assert CIC.for_cartridge(cart(b"P")).variant == "7101"
    assert CIC.for_cartridge(cart(b"P")).region == "PAL"


def powered(region: str = "NTSC") -> PIF:
    pif = PIF()
    pif.cic = CIC("6102")
    pif.power_on(region)
    return pif


def test_power_on_writes_the_boot_word_and_leaves_the_command_byte_0():
    pif = powered()
    assert pif.ram[0x24:0x28] == bytes((0, 0, 0x3F, 0x3F))
    assert pif.ram[0x3F] == 0  # not the page's 0x80 (pif.py: OBSERVED, MAME and ares)
    assert pif.received == bytes.fromhex("a536c0f1d859") and pif.halt is None


def test_a_cic_of_the_other_region_halts_the_cpu():
    assert powered("PAL").halt is not None
    m = N64()
    m.pif_boot(cart(b"P"), DUMMY_ROM)  # a PAL cartridge in an NTSC console
    assert m.run(10) == "frozen" and m.instructions == 0


def command(pif: PIF, value: int) -> None:
    pif.write_word(0x3C, value)


def test_acquire_checksum_keeps_and_clears_the_bytes_and_sets_0x80():
    pif = powered()
    pif.ram[0x30:0x38] = bytes.fromhex("1122a536c0f1d859")
    command(pif, 0x20)
    assert pif.acquired == bytes.fromhex("a536c0f1d859")
    assert pif.ram[0x30:0x38] == bytes.fromhex("1122000000000000")
    assert pif.ram[0x3F] == 0x80


def test_run_checksum_passes_a_match_and_halts_on_a_mismatch():
    pif = powered()
    pif.ram[0x32:0x38] = bytes.fromhex("a536c0f1d859")
    command(pif, 0x20)
    command(pif, 0x40)
    assert pif.halt is None and pif.received == b"" and pif.acquired == b""
    pif = powered()
    pif.ram[0x32:0x38] = bytes.fromhex("a536c0f1d858")
    command(pif, 0x20)
    with pytest.raises(Freeze):
        command(pif, 0x40)
    assert pif.halt is not None


def test_run_checksum_without_a_cic_exchange_is_only_acknowledged():
    pif = PIF()  # the functional boot: no power-on exchange
    command(pif, 0x40)
    assert pif.halt is None and pif.ram[0x3F] == 0


def test_the_pif_rom_reads_until_lockout():
    m = N64()
    m.pif_boot(cart(), DUMMY_ROM)
    si = m.board.si
    assert si.direct_read(0x1FC00000, 0) == 0x00010203
    assert si.direct_read(0x1FC007BC, 0) == int.from_bytes(DUMMY_ROM[0x7BC:0x7C0], "big")
    si.direct_write(0x1FC007FC, 0x10, 0)
    assert si.direct_read(0x1FC00000, 0) == 0 and m.board.pif.rom is None


def test_pif_boot_starts_at_the_reset_vector_and_needs_a_fresh_machine():
    m = N64()
    m.pif_boot(cart(), DUMMY_ROM)
    assert m.cpu.pc & 0xFFFFFFFF == 0xBFC00000 and m.board.pif.cic.variant == "6102"
    with pytest.raises(RuntimeError):
        m.pif_boot(cart(), DUMMY_ROM)
    with pytest.raises(ValueError):
        N64().pif_boot(cart(), DUMMY_ROM[:0x100])


def test_the_challenge_is_inverted_for_every_cic_but_6105():
    """DOC (CIC-NUS > Command "Challenge")."""
    pif = PIF()
    pif.cic = CIC("6102")
    pif.write_block(bytes(0x30) + bytes(range(15)) + b"\x02")  # as an SI DMA writes it
    assert pif.ram[0x30:0x3F] == bytes(b ^ 0xFF for b in range(15))
    assert pif.ram[0x3F] & 0x02 == 0


#: (challenge, answer) as ares's 6105 and 7105 gave them (OBSERVED, validation/cic_probe.py:
#: the zero challenge, its answer asked again, and five of the 5,000 random challenges, the
#: last two chosen because a B or E two places back changes their answers); then 30 more of
#: the recorded answers (the --random 5000 and --structured runs): the first two chosen
#: because they change under every single change of the rule the seven above let through
#: (16 nibble classes and the table chosen one place late), the other 28 drawn at random
ANSWERS_6105 = [
    ("000000000000000000000000000000", "bf9f9f9f9f9f9f9f9f9f9f9f9f9f9f"),
    ("bf9f9f9f9f9f9f9f9f9f9f9f9f9f9f", "252525252525252525252525252525"),
    ("2333580a1912f19a258d903f2e00e6", "54d23f91c3c0fe3930c7e6de0a8cc4"),
    ("f8b7c0cf0f14444626a97386e2d51d", "66588c25509d7597bd52d22824f2fa"),
    ("563f6c10cf94d189afc748c42a8c21", "4c502637de3b63f60f580c2e60c243"),
    ("e4214f575aac0edf52f5d470e38955", "1b9e0f2dc8e8cc7cf3238071d227a1"),
    ("011ea248280907a61ecb1d0bc39475", "b43d5fdb911ec915ae216f96a7eab8"),
    ("12999ef82ddc97614396be75b78801", "0e9c3dee6fa4b28154bdae921466e1"),
    ("565e1b10fcb72453e0d98c68ea3a32", "4cffed8c13ef3be5b56bdf795706dd"),
    ("4b9a7eb73bc8d064e8aa2940f29243", "f013aed6da46f9d779199ca87bc08b"),
    ("66edb88e4ab63c4be0d71b3794ea4e", "9d90bdb59bc4dfdae6fcb6d6b9575b"),
    ("e1d46078ea9be5e8a4096332a77fe2", "1c753746401823db15528b48efc1dd"),
    ("0f791be4a04f7914ce285df89db971", "babcb642c62589e00a223879c789cb"),
    ("3b3c5ca255faecae5811c1ddaf15e5", "af885131a12cc2ccf1cbba9069e5be"),
    ("30016c10f7406fb71cb4efde1ad2d4", "a8cbdfe69ca8a3efe215b05baa9908"),
    ("be5cfdf0eae2e54652f84ffe051cf3", "20df4f4ec82447530e79325b5e1329"),
    ("1232694fdc888dab6a061bc958e87b", "0eb97ea388466fb6c8c43e89220c96"),
    ("bf985a4b3cb6ce4f717221ffa5fc0c", "252239da7da6aea3ad6863257a337d"),
    ("98ae8bb2354aa0ade470f39b2ae886", "840a0bc0308ee605b92a36bc06466c"),
    ("cc30c13f2e4e34252e649b3546e6d4", "7d2a43693d770867b53b210d7ff72e"),
    ("27ead7ba4039a698f928d2bf72bf19", "582c7457554b1f669684f3e74832f6"),
    ("e6f3669c176647872bdd5695f95672", "1503534ad6c42db2456f2892523586"),
    ("2334333c558c0eae17991426fb1094", "54d7036a10c2ae82fc343bf7cd8c3b"),
    ("18d4dc28e7d528aeae3b0a32ff0cb5", "0c756a22072319bb170b570e7c6af2"),
    ("562fdc92cfba465dd9898d5a2f96cf", "4c0fa4b950b753056bd0c7aa252887"),
    ("43f4d3e35c19b692dd5db7f3b11ffc", "f8756d9ef5a5c4b9a98daba781694a"),
    ("719b3388474f1de00ad9f1ead058b7", "eb2103f1b2e76ff9fb01cb572a1f07"),
    ("8eefbdd27b1a3cfa4628ffeae2f834", "3d9afa992160332ca6849ae8249708"),
    ("fdc332bad81261258a5d13589a9849", "6f54ddaa9768addce8563679c89152"),
    ("1838e85798d79b21242d4ccd110d40", "0c5d97abce74b681b990888d8112ec"),
    ("c1cc9b3b55037e89c615c20df1ed63", "76a4b6da104d646b15a131125ae7f8"),
    ("c3ec8f63160c215d840f7c67d41132", "70a46970971316722ec1a4c90816dd"),
    ("0000000000000000f0000000000000", "bf9f9f9f9f9f9f9f4e6ec6ec6ec6ec"),
    ("23fb81755d0b76f8676114260e584f", "549663a1055c9deeabd815f71dcea3"),
    ("45003bdaf6378ff15e2def3eba9220", "f2a8bc7328b849adcc05b03daa5f37"),
    ("6611ecb646c1bc57153af851b9d0e9", "9d817da6288188581a73223cd055b2"),
    ("b36cb3df944300814bfcc3e4ab3c57", "297da7252e0371feaf4a4d93903307"),
]


@pytest.mark.parametrize("variant", ["6105", "7105"])
def test_the_6105_answers_its_challenge_as_ares_does(variant):
    """U10 closed by observation (cic.py ``answer_6105``; docs/pif-cic-boot.md): the PIF
    writes the answer over the challenge and clears the bit (HYPOTHESIS, as for the
    other CICs; ares leaves it set)."""
    pif = PIF()
    pif.cic = CIC(variant)
    for challenge, answer in ANSWERS_6105:
        pif.write_block(bytes(0x30) + bytes.fromhex(challenge) + b"\x02")
        assert pif.ram[0x30:0x3F].hex() == answer
        assert pif.ram[0x3F] & 0x02 == 0


def test_the_6105_answer_is_causal_and_five_times_the_challenge_at_a_place():
    """The structure the sweep found (OBSERVED in ares): a change at one place leaves the
    answer before it alone and moves the answer there by five times the change."""
    base = bytes.fromhex(ANSWERS_6105[2][0])
    before = nibbles(answer_6105(base))
    for place in range(30):
        stream = nibbles(base)
        stream[place] = (stream[place] + 3) & 15
        after = nibbles(answer_6105(join(stream)))
        assert after[:place] == before[:place]
        assert (after[place] - before[place]) & 15 == 15


def test_insert_wires_the_cartridges_cic_and_restore_does_too():
    m = N64()
    m.insert(cart(b"P"))
    assert m.board.pif.cic.variant == "7101"
    loaded = ss.restore(ss.save(m), cart(b"P"))
    assert loaded.board.pif.cic.variant == "7101"


def test_the_functional_boot_leaves_ipl2s_ra_by_region():
    """boot.py effect 6: ra as the PIF boot leaves it (OBSERVED, the same for every CIC;
    NTSC 0x...1550, PAL 0x...1554); validation/run_pif_boot.py compares it at the handover."""
    for region, header, ra in (("NTSC", b"E", 0xFFFFFFFFA4001550),
                               ("PAL", b"P", 0xFFFFFFFFA4001554)):  # fmt: skip
        m = N64(MachineRow(region=region))
        m.boot(cart(header))
        assert m.cpu.gpr[31] == ra


def test_a_state_cannot_be_taken_while_the_pif_rom_is_mapped():
    m = N64(MachineRow())
    m.pif_boot(cart(), DUMMY_ROM)
    with pytest.raises(ss.SaveStateError):
        ss.save(m)


def test_the_locator_reads_mames_set_from_mame_rompath(tmp_path):
    """pif_rom.py: MAME_ROMPATH, ;-separated, the set's zip and member; tried last by
    find_pif_rom, alone by find_pif_rom_mame. Dummy bytes only."""
    empty, full = tmp_path / "a", tmp_path / "b"
    empty.mkdir()
    full.mkdir()
    with zipfile.ZipFile(full / "n64.zip", "w") as archive:
        archive.writestr("pifntsc.bin", b"ntsc member")
    with zipfile.ZipFile(full / "n64pal.zip", "w") as archive:
        archive.writestr("pifpal.bin", b"pal member")
    env = {"MAME_ROMPATH": f"{empty};{full}"}
    assert find_pif_rom_mame(environ=env)[0] == b"ntsc member"
    assert find_pif_rom_mame("PAL", environ=env)[0] == b"pal member"
    assert find_pif_rom(environ=env)[0] == b"ntsc member"
    assert find_pif_rom_mame(environ={"MAME_ROMPATH": str(empty)}) is None
    (tmp_path / "file.bin").write_bytes(b"file")
    assert find_pif_rom(environ=dict(env, N64_PIF_ROM=str(tmp_path / "file.bin")))[0] == b"file"
