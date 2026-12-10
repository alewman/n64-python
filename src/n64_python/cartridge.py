# SPDX-License-Identifier: MIT
"""The cartridge as the board sees it in M1: a ROM image on PI domain 1 and its header.

Sources: n64brew: ROM Header, CIC-NUS, PIF-NUS (pinned revisions, CC BY-SA 4.0, facts only,
tier 3). The image is the player's (or a test ROM's), read in place and never copied into
the repository. Its first 4 KiB hold the header and the cartridge's IPL3, which the core
runs and nothing here reads (the firmware rule, pif-cic-boot.md): the CIC is identified
the way the census does it, by the CRC-32 of bytes 0x40-0xFFF, a hash and not a reading.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

ROM_BASE = 0x10000000  # PI domain 1, cartridge ROM (DOC: Memory map)
ROM_END = 0x1FC00000

#: IPL3 CRC-32 (bytes 0x40-0xFFF) -> CIC. 0x90BB6CB5 is the 6102/7101 IPL3 (census.md's
#: anchor titles; vr4300-python mame-oracle.md trap 8: 218 test ROMs carry it). libdragon
#: release builds carry its open IPL3, made to pass the 6102 check (DOC: Initial Program
#: Load > Libdragon open-source IPL3); its CRCs are listed as seen (OBSERVED in the ROMs we
#: run: pi_dma_test.z64, and nust64 0.4.1's r7 binaries, which nemu64-test embeds).
IPL3_CIC = {
    0x90BB6CB5: "6102",
    # the other retail groups (census.md: by CRC-32, labelled by an anchor title, FITTED)
    0x0B050EE0: "6103",  # Banjo-Kazooie (USA)
    0x98BC2C86: "6105",  # Ocarina of Time (USA); its challenge is not answered (U10)
    0xACC8580A: "6106",  # F-Zero X (USA)
    0x6170A4A1: "6101",  # Star Fox 64 (USA)
    0xEF76C372: "6102",  # libdragon open IPL3 (pi_dma_test.z64)
    0xB531BDE6: "6102",  # libdragon open IPL3 r7 "prod" (nust64 0.4.1)
    0x2E264BDF: "6102",  # libdragon open IPL3 r7 "dev" (nust64 0.4.1)
    0xAABEB54E: "6102",  # libdragon open IPL3 r7 "compat" (nust64 0.4.1)
}

#: The CIC's seed (the same for IPL2 and IPL3 in every known CIC: DOC, PIF-NUS seeds table).
CIC_SEED = {"6101": 0x3F, "6102": 0x3F, "7101": 0x3F, "7102": 0x3F, "6103": 0x78,
            "6105": 0x91, "6106": 0x85}  # fmt: skip


@dataclass(frozen=True)
class Header:
    pi_timing: int  # header bytes 0-3: byte 0 0x80, bytes 1-3 the PI domain 1 timing
    entry: int  # the boot address (word 0x08)
    check: int  # the 64-bit check code IPL3 compares (words 0x10, 0x14)
    title: str


class Cartridge:
    """A big-endian (``.z64``) image. Byte-swapped images are refused rather than guessed."""

    def __init__(self, image: bytes) -> None:
        if image[:1] != b"\x80":
            raise ValueError(f"not a big-endian N64 image (first word {image[:4].hex()})")
        self.rom = bytes(image)
        self.size = len(image)
        self.header = Header(
            pi_timing=int.from_bytes(image[0:4], "big"),
            entry=int.from_bytes(image[8:12], "big"),
            check=int.from_bytes(image[0x10:0x18], "big"),
            title=image[0x20:0x34].decode("ascii", "replace").rstrip("\0 "),
        )
        self.ipl3_crc = zlib.crc32(image[0x40:0x1000])
        self.cic = IPL3_CIC.get(self.ipl3_crc, "6102")
        self.cic_known = self.ipl3_crc in IPL3_CIC

    @property
    def seed(self) -> int:
        return CIC_SEED[self.cic]

    def read16(self, pi_address: int) -> int | None:
        """The halfword at a PI bus address, or None when the ROM does not answer (beyond
        the image: open bus, HYPOTHESIS that a cartridge decodes no mirror)."""
        offset = (pi_address & ~1) - ROM_BASE
        if 0 <= offset and offset + 2 <= self.size:
            return (self.rom[offset] << 8) | self.rom[offset + 1]
        return None

    def write16(self, pi_address: int, value: int) -> bool:
        """ROM ignores writes (no save chip in M1). True when the address is the ROM's."""
        return ROM_BASE <= pi_address < ROM_BASE + self.size


__all__ = ["CIC_SEED", "Cartridge", "Header", "IPL3_CIC", "ROM_BASE"]
