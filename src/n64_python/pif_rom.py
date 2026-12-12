# SPDX-License-Identifier: MIT
"""Where the player's PIF boot ROM is found (for M7's real boot and for the detectors),
read in place and never copied, written or inspected here.

The PIF ROM is Nintendo's firmware (pif-cic-boot.md, "the firmware rule"): the board holds
none, and this module only locates the player's copy and hands its bytes to whoever runs it
(the core in M7; a detector). Aubrey, 2026-12-07: the PIF boot ROM for detectors comes from
the player's MAME ``n64.zip`` (member ``pifntsc.bin``, read in memory).

Three variables, tried in this order:

- ``N64_PIF_ROM``: a file, the PIF boot ROM itself (this board's own variable, decision 5);
- ``N64_PIF_DIR``: a folder, tried with emu-tools ``tools/ares``'s exact names in its order
  (its README, "N64_PIF_DIR"): NTSC ``pif.ntsc.rom``, ``pifntsc.bin``, then ``n64.zip``
  member ``pifntsc.bin``; PAL ``pif.pal.rom``, ``pifpal.bin``;
- ``MAME_ROMPATH``: MAME's romset folders (``;``-separated, as MAME takes them), each
  tried for the MAME set's zip and member: NTSC ``n64.zip`` member ``pifntsc.bin``, PAL
  ``n64pal.zip`` member ``pifpal.bin`` (R4). ``find_pif_rom_mame`` tries only this one:
  the PIF boot's gate (validation/run_pif_boot.py) finds the ROM there and nowhere else.

Nothing else is searched (no machine paths).
"""

from __future__ import annotations

import os
import zipfile

NAMES = {
    "NTSC": ("pif.ntsc.rom", "pifntsc.bin", ("n64.zip", "pifntsc.bin")),
    "PAL": ("pif.pal.rom", "pifpal.bin"),
}


#: MAME's sets: (zip, member) per region (MAME 0.285's ``n64`` and ``n64pal`` sets).
MAME_SETS = {"NTSC": ("n64.zip", "pifntsc.bin"), "PAL": ("n64pal.zip", "pifpal.bin")}


class PifRomMissing(LookupError):
    pass


def find_pif_rom_mame(region: str = "NTSC", environ=None) -> tuple[bytes, str] | None:
    """(bytes, where) from ``MAME_ROMPATH``'s set for ``region``, or None."""
    env = os.environ if environ is None else environ
    zip_name, member = MAME_SETS[region]
    for folder in filter(None, env.get("MAME_ROMPATH", "").split(";")):
        candidate = os.path.join(folder, zip_name)
        if os.path.isfile(candidate):
            with zipfile.ZipFile(candidate) as archive:
                if member in archive.namelist():
                    return archive.read(member), f"{candidate}:{member}"
    return None


def find_pif_rom(region: str = "NTSC", environ=None) -> tuple[bytes, str]:
    """(bytes, where) of the player's PIF boot ROM, or ``PifRomMissing`` naming the
    variables to set."""
    env = os.environ if environ is None else environ
    path = env.get("N64_PIF_ROM")
    if path:
        with open(path, "rb") as handle:
            return handle.read(), path
    folder = env.get("N64_PIF_DIR")
    names = NAMES[region]
    if folder:
        for name in names:
            if isinstance(name, str):
                candidate = os.path.join(folder, name)
                if os.path.isfile(candidate):
                    with open(candidate, "rb") as handle:
                        return handle.read(), candidate
            else:
                candidate = os.path.join(folder, name[0])
                if os.path.isfile(candidate):
                    with zipfile.ZipFile(candidate) as archive:
                        if name[1] in archive.namelist():
                            return archive.read(name[1]), f"{candidate}:{name[1]}"
    found = find_pif_rom_mame(region, env)
    if found is not None:
        return found
    shown = ", ".join(n if isinstance(n, str) else f"{n[0]} (member {n[1]})" for n in names)
    zip_name, member = MAME_SETS[region]
    raise PifRomMissing(
        f"set N64_PIF_ROM to the PIF boot ROM file, N64_PIF_DIR to a folder holding one of: "
        f"{shown}, or MAME_ROMPATH to MAME's romset folder ({zip_name}, member {member})"
    )


__all__ = ["MAME_SETS", "NAMES", "PifRomMissing", "find_pif_rom", "find_pif_rom_mame"]
