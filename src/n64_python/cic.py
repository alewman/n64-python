# SPDX-License-Identifier: MIT
"""The CIC (CIC-NUS) as the PIF sees it: the boot exchange and the run-mode challenge (R4).

The CIC is a Sharp SM5 on the cartridge running Nintendo's firmware, which is never held,
read or transcribed here (pif-cic-boot.md, "the firmware rule"; UltraCIC_C, a transcription
of it, is excluded). What is modelled is what crosses the two wires to the PIF, as the
pinned n64brew pages describe it (CIC-NUS, "Description of operation"; PIF-NUS, "Console
startup" and the seeds table; CC BY-SA 4.0, facts only, tier 3: the pages rest on dumped
firmware and logic-analyser captures by their authors, not by us).

The boot exchange (DOC, CIC-NUS > Boot sequence), as a stream of nibbles from the CIC:

1. **ID**, one nibble, bit 0 sent first: bit 0 the 64DD type (0 for a cartridge), bit 1
   the region (0 NTSC, 1 PAL), bit 2 0, bit 3 1. Read most significant bit first, as the
   PIF-NUS page writes it, a cartridge's ID is 0x1 (NTSC) or 0x5 (PAL).
2. **Seeds**, six nibbles: the bytes B5, IPL2 seed, IPL3 seed, scrambled (``scramble``:
   each byte after the first is added to the previous scrambled byte, plus one). The
   page's example, B5 3F 3F sent as B5 F5 35, is a unit test.
3. **Entropy**: the CIC counts while the PIF times an RC circuit; the count becomes the
   two prefix bytes of the next message. A fixed count here (``ENTROPY``, HYPOTHESIS: the
   prefix is discarded by the PIF, so no software can see it).
4. **Checksum**, sixteen nibbles: the two prefix bytes and the 6-byte IPL2 checksum,
   scrambled "using the same algorithm". The page's example (3F DF A5 36 C0 F1 D8 59 sent
   as 3F 57 29 3E 54 7C F5 90) does **not** follow the byte rule of its seed example; it
   is reproduced by the same rule applied to nibbles, four times over
   (``scramble_nibbles``): FITTED to the page's example (a unit test), and OBSERVED in
   ares's PIF at `6e67c8b` (ISC, ``ares/n64/pif/hle.cpp``: its PIF descrambles the checksum's
   nibbles four times, the seeds' twice). The seeds keep the page's byte rule, which its
   example fits (ares's twice-over nibble form does not reproduce that example). Either way
   the PIF undoes what the CIC does, so the bytes the PIF keeps, the only thing software
   can observe (the boot word, command 0x40's verdict), do not depend on the encoding.

The seeds and checksums per CIC are the PIF-NUS table's (DOC). Which CIC a cartridge holds
is the census's identification of its IPL3 by CRC-32 (cartridge.py ``IPL3_CIC``, FITTED
labels), with the PAL part of each pair (7101, 7103, 7105, 7106) for a cartridge whose
header names a PAL region (CIC-NUS > Variants: "Identical IPL between NTSC (6102) and PAL
(7101)"; the region byte at header 0x3E, the set census_nointro.py uses).

The run-mode challenge (PIF command 0x02; DOC, CIC-NUS > Command "Challenge"): every CIC
but 6105/7105 returns the 15 challenge bytes bit-inverted. The 6105/7105's answer
(``answer_6105``) is OBSERVED: ares (v148) run as a closed box, its CIC source never opened,
answered 14,140 challenges of our choosing (validation/cic_probe.py; docs/pif-cic-boot.md,
"The 6105 challenge"); the rule was fitted to the first 1,070, and it answered 11,000
random ones it had not seen as ares did (5,000 of them predicted in a file before they were
asked; 14,140 counts the repeats). It is ares's answer,
not yet the console's (U10 narrowed: a console or a dumped CIC's answers would settle it).
The DOC says only that a "secret" algorithm with tables in ROM is run; the published forms
this project knows of are firmware transcriptions, excluded.
"""

from __future__ import annotations

#: (seed, IPL2 checksum) per CIC (DOC: PIF-NUS > IPL3 checksum algorithm, the table; the
#: IPL2 and IPL3 seeds are the same byte in every known CIC).
KEYS = {
    "6101": (0x3F, 0x45CC73EE317A),
    "6102": (0x3F, 0xA536C0F1D859),
    "7101": (0x3F, 0xA536C0F1D859),
    "7102": (0x3F, 0x44160EC5D9AF),
    "6103": (0x78, 0x586FD4709867),
    "7103": (0x78, 0x586FD4709867),
    "6105": (0x91, 0x8618A45BC2D3),
    "7105": (0x91, 0x8618A45BC2D3),
    "6106": (0x85, 0x2BBAD4E6EB74),
    "7106": (0x85, 0x2BBAD4E6EB74),
}

#: The PAL part of each NTSC CIC whose IPL3 is shared (DOC: CIC-NUS > Variants). 6101 has
#: none (7102, Lylat Wars, carries its own IPL3).
PAL_PART = {"6102": "7101", "6103": "7103", "6105": "7105", "6106": "7106"}

#: Header byte 0x3E values that name a PAL region (the set ares and n64brew call PAL, as
#: scripts/census_nointro.py).
PAL_REGIONS = frozenset(b"DFHIPUWXYZL")

SEED_PREFIX = 0xB5  # DOC: "a third byte is transmitted first, which is a fixed value (0xB5)"
ENTROPY = 0x3FDF  # HYPOTHESIS: any count; the page's example prefix


def scramble(data: bytes) -> bytes:
    """The CIC's obfuscation (DOC: CIC-NUS > Seeds): the first byte as it is, each later one
    added to the previous scrambled byte, plus one."""
    out = bytearray(data[:1])
    for byte in data[1:]:
        out.append((out[-1] + byte + 1) & 0xFF)
    return bytes(out)


def descramble(data: bytes) -> bytes:
    """``scramble``'s inverse, as the PIF must apply it."""
    return bytes([data[0]] + [(data[i] - data[i - 1] - 1) & 0xFF for i in range(1, len(data))])


CHECKSUM_ROUNDS = 4  # FITTED to the page's example; OBSERVED in ares 6e67c8b


def scramble_nibbles(stream: list[int], rounds: int = CHECKSUM_ROUNDS) -> list[int]:
    """``scramble``'s rule on nibbles (mod 16), ``rounds`` times over."""
    out = list(stream)
    for _ in range(rounds):
        for i in range(1, len(out)):
            out[i] = (out[i - 1] + out[i] + 1) & 0xF
    return out


def descramble_nibbles(stream: list[int], rounds: int = CHECKSUM_ROUNDS) -> list[int]:
    """``scramble_nibbles``'s inverse."""
    out = list(stream)
    for _ in range(rounds):
        for i in range(len(out) - 1, 0, -1):
            out[i] = (out[i] - out[i - 1] - 1) & 0xF
    return out


#: The 6105/7105 answer, place by place over the challenge's 30 nibbles, most significant
#: first (OBSERVED in ares, module notes): the answer nibble is ``5 * c + key`` (mod 16),
#: ``c`` the challenge's nibble there; the first key is 0xB; each next key is the table
#: entry for the answer nibble just made, from one of two tables that differ at 1, 9, B and
#: E; which table, a bit, is set by the answer nibble before that one: CLEAR's values
#: choose table 0, SET's table 1, KEEP's leave it, FLIP's change it (table 0 at the start).
CHALLENGE_TABLES = (
    bytes.fromhex("04070a070e050e010c0f080f06030609"),
    bytes.fromhex("04010a070e050e010c09080506030c09"),
)
CHALLENGE_SET = frozenset((0x0, 0x2, 0x3, 0x5, 0x6, 0x8))
CHALLENGE_CLEAR = frozenset((0x4, 0x7, 0xA, 0xC, 0xD, 0xF))
CHALLENGE_FLIP = frozenset((0xB, 0xE))  # KEEP: 0x1 and 0x9


def answer_6105(data: bytes) -> bytes:
    """The 6105/7105's answer to a 15-byte challenge (OBSERVED in ares; the rule above)."""
    out: list[int] = []
    key, table = 0xB, 0
    for c in nibbles(data):
        a = (5 * c + key) & 0xF
        out.append(a)
        if len(out) >= 2:  # the next place's table: set by the nibble before this one
            before = out[-2]
            if before in CHALLENGE_SET:
                table = 1
            elif before in CHALLENGE_CLEAR:
                table = 0
            elif before in CHALLENGE_FLIP:
                table ^= 1
        key = CHALLENGE_TABLES[table][a]
    return join(out)


def nibbles(data: bytes) -> list[int]:
    return [n for byte in data for n in (byte >> 4, byte & 0xF)]


def join(stream: list[int]) -> bytes:
    return bytes((stream[i] << 4) | stream[i + 1] for i in range(0, len(stream), 2))


class CIC:
    """A cartridge's CIC: its variant (a ``KEYS`` name) and what it sends."""

    def __init__(self, variant: str) -> None:
        self.variant = variant
        self.seed, checksum = KEYS[variant]
        self.checksum = checksum.to_bytes(6, "big")
        self.region = "PAL" if variant.startswith("7") else "NTSC"

    @classmethod
    def for_cartridge(cls, cart) -> CIC:
        variant = cart.cic
        if len(cart.rom) > 0x3E and cart.rom[0x3E] in PAL_REGIONS:
            variant = PAL_PART.get(variant, variant)
        return cls(variant)

    def boot_stream(self) -> list[int]:
        """The nibbles the CIC sends at power-on, in order: ID, seeds, checksum (above)."""
        ident = 0x1 | (0x4 if self.region == "PAL" else 0)  # bit 0 (64DD) clear: a cartridge
        seeds = scramble(bytes((SEED_PREFIX, self.seed, self.seed)))
        checksum = scramble_nibbles(nibbles(ENTROPY.to_bytes(2, "big") + self.checksum))
        return [ident, *nibbles(seeds), *checksum]

    def challenge(self, data: bytes) -> bytes | None:
        """The response to the 15-byte challenge (None where unknown: no variant now)."""
        if self.variant in ("6105", "7105"):
            return answer_6105(data)
        return bytes(b ^ 0xFF for b in data)


def receive(stream: list[int]) -> tuple[int, int, int, bytes]:
    """The PIF's side of the boot exchange: (ID nibble, IPL2 seed, IPL3 seed, checksum)."""
    ident = stream[0]
    seeds = descramble(join(stream[1:7]))
    checksum = join(descramble_nibbles(stream[7:23]))
    return ident, seeds[1], seeds[2], checksum[2:]


__all__ = [
    "CHALLENGE_TABLES", "CIC", "KEYS", "PAL_PART", "answer_6105", "descramble",
    "descramble_nibbles", "join", "nibbles", "receive", "scramble", "scramble_nibbles",
]  # fmt: skip
