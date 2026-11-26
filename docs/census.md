<!-- SPDX-License-Identifier: MIT -->
# Census of the No-Intro Nintendo 64 sets (2026-11-25)

`NO_INTRO_DIR=... python -I scripts/census_nointro.py` reads the sets in place (each zip's
first 4 KiB only; the BIOS zips are hashed in memory) and writes
`tests/detectors/census-nointro-n64.txt` (committed: names, sizes, CRCs and SHA-1s only,
no ROM bytes). Wall time 63 s, one process, under `nice`.

## Counts

| Set | Images | Format |
| --- | --- | --- |
| Nintendo - Nintendo 64 (BigEndian) | 1,150 cartridges + 3 PIF `[BIOS]` | 1,143 `.z64`, 7 `.bin`; first word 0x80371240 on 1,149 |
| ... (Aftermarket) | 91 | `.z64`, homebrew and modern commercial releases |
| ... (Private) | 7 | `.z64` |
| Nintendo - Nintendo 64DD | 22 disk images + 13 `[BIOS]` | `.ndd`, all 64,931,840 bytes |

Cartridge sizes (main set, MiB): 8 (214), 12 (281), 16 (322), 32 (237), 64 (24), 4 (34),
others small; one 128 MiB image. All big-endian `.z64`, so the board needs no byte-order
detection for this set (the ROM Header page warns against using the first word as a test).

## CIC (by IPL3, grouped by CRC-32 of bytes 0x40-0xFFF, named by anchor titles)

| IPL3 CRC-32 | CIC (anchor) | Images (of 1,248) | PAL region byte |
| --- | --- | --- | --- |
| `90bb6cb5` | 6102 / 7101 (Super Mario 64 (USA)) | 1,093 | 322 |
| `0b050ee0` | 6103 / 7103 (Banjo-Kazooie (USA)) | 66 | 25 |
| `98bc2c86` | 6105 / 7105 (Ocarina of Time (USA)) | 56 | 19 |
| `acc8580a` | 6106 / 7106 (F-Zero X (USA)) | 10 | 4 |
| `6170a4a1` | 6101 (Star Fox 64 (USA)) | 4 | 0 |
| `009e9ea3` | 7102 (Lylat Wars (Australia)) | 2 | 2 |
| `b98ced9a` | unanchored: Wii Virtual Console releases | 8 | 0 |
| `e8b8467d` and 2 others | unanchored: cheat cartridges (Action Replay, GameShark, Xplorer) | 8 | 0 |
| `a584e54d` | unanchored: Nintendo 64 Modem (add-on) | 1 | 0 |
| `c59d2f67` | unanchored: Xeno Crisis (Private set) | 1 | 0 |

FITTED labels (an anchor title per group from n64brew: CIC-NUS; the NTSC and PAL parts of a
pair share an IPL3, so the group is the pair). The shares match the wiki's (6102 87.6%,
6103 6.5%, 6105 4.5%). The 32 LodgeNet hotel releases carry other IPL3s than their retail
versions (Star Fox 64 (LodgeNet) is in the 6102 group), and so do the VC releases: a board
must take the CIC from the image, not from the title.

## Save types (ares's per-game database, tier 5, keyed by the 3-byte game code; main set)

EEPROM 4 Kbit 235, EEPROM 16 Kbit 65, SRAM 256 Kbit 95, SRAM 768 Kbit 1, FlashRAM 1 Mbit 73,
not listed 681 (no save on the cartridge, Controller Pak only, or not in ares's table; its
special cases that depend on the revision byte are not counted). 25 images carry the
homebrew "ED" header; their declared save types: none 7, EEPROM 4K 7, SRAM 256K 6, SRAM 768K 1,
FlashRAM 4.

## BIOS and firmware (never copied; SHA-1 for identification only)

- PIF boot ROM (IPL1 + IPL2), 1,984 bytes each, in the cartridge set:
  - `[BIOS] Nintendo 64 - PIF (Japan, USA)` SHA-1 `b7a0070cbe4b9bcaa08ec0b76b8c4955b2ae535a`
  - `[BIOS] Nintendo 64 - PIF (Europe)` SHA-1 `15c23c3b671a8828302603f30c81d464b24a7fb1`
  - `[BIOS] Nintendo 64 - PIF (Brazil)` SHA-1 `a749c815e858a2487f4105022d23e7001ee6f0ec`
- MAME's `n64.zip` holds `pifntsc.bin` (2,048 bytes, SHA-1 `9174eadc0f0ea2654c95fd941406ab46b9dc9bdd`)
  and `n64pal.zip` `pifpal.bin`: 64 bytes longer than No-Intro's images (the PIF RAM
  window included, presumably: U15).
- 64DD: IPL ROMs (4 MiB: Japan v1.2 retail `bf861922...`, two Japan betas, a USA prototype, a
  Tool IPL) and drive-controller ROMs (32 KiB, 7 development/beta; 16 KiB retail), full SHA-1s
  in the census file.
- No CIC firmware is needed or held (pif-cic-boot.md).
- Nintendo test programs in the set (run in place as judges, like the GBA aging cartridges in
  sources.md, never copied or read): "Nintendo 64 Test Cartridge (USA) (v1.x)" (Reflash and
  Runtime), "64GB Checker", "Controller Kensa-ki NUS-yo N Cassette", "Dolphin Controller Test",
  "3D Model RGB Test Program".
