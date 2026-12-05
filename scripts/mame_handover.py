#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MAME 0.285 as a detector of the IPL2-to-IPL3 handover: the VR4300's registers and a few
RCP registers at the moment the PC first reaches 0xA4000040 (the IPL3's first instruction
in DMEM). Tier 5, OBSERVED; boot.py cites what it shows.

    MAME_ROMPATH=<folder with n64.zip> python3 -I scripts/mame_handover.py cart.z64

MAME runs as a closed box (its source is never opened); its romset (Nintendo's PIF boot ROM
among it) is read in place by MAME from ``MAME_ROMPATH``. Only register values are printed:
no trace, no memory beyond the registers and PIF RAM's boot word, nothing of the boot code.
The output goes to a fresh directory under the ignored ``tests/mame_traces/``.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAME = "/usr/games/mame"
GPRS = (
    "at,v0,v1,a0,a1,a2,a3,t0,t1,t2,t3,t4,t5,t6,t7,s0,s1,s2,s3,s4,s5,s6,s7,t8,t9,k0,k1,gp,sp,"
    "fp,ra,HI,LO,SR,Cause,EPC,Count,Compare,Random"
).split(",")
RCP = {
    "MI_MODE": 0xA4300000, "MI_VERSION": 0xA4300004, "MI_INTR": 0xA4300008,
    "MI_MASK": 0xA430000C, "SP_STATUS": 0xA4040010, "PI_LAT1": 0xA4600014,
    "PI_PWD1": 0xA4600018, "PI_PGS1": 0xA460001C, "PI_RLS1": 0xA4600020,
    "VI_CTRL": 0xA4400000, "VI_INTR": 0xA440000C, "RI_MODE": 0xA4700000,
    "RI_CONFIG": 0xA4700004, "RI_SELECT": 0xA470000C, "RI_REFRESH": 0xA4700010,
    "PIF_RAM_24": 0xBFC007E4,
}  # fmt: skip


def lua() -> str:
    fmt = " ".join(f"{n}=%X" for n in GPRS) + " " + " ".join(f"{n}=%X" for n in RCP)
    args = ",".join(GPRS) + "," + ",".join(f"d@{a:x}" for a in RCP.values())
    return "\n".join(
        [
            "local dbg = manager.machine.debugger",
            'dbg.visible_cpu = manager.machine.devices[":maincpu"]',
            f"dbg:command('bpset A4000040,1,{{logerror \"H {fmt}\\\\n\",{args};go}}')",
            "dbg:command('go')",
            "frames = 0",
            "emu.add_machine_frame_notifier(function()",
            "  frames = frames + 1",
            "  if frames >= 30 then manager.machine:exit() end",
            "end)",
        ]
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    rompath = os.environ.get("MAME_ROMPATH")
    if not rompath:
        print("set MAME_ROMPATH to the folder holding n64.zip")
        return 2
    cart = Path(sys.argv[1]).resolve()
    out = ROOT / "tests" / "mame_traces" / f"handover-{cart.stem}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "handover.lua").write_text(lua() + "\n", encoding="utf-8")
    command = [
        "nice", "taskset", "-c", "0-19,21-31", MAME, "n64", "-cart", str(cart),
        "-rompath", rompath, "-video", "none", "-sound", "none", "-nothrottle",
        "-noreadconfig", "-skip_gameinfo", "-debug", "-debugger", "none", "-log",
        "-autoboot_script", "handover.lua", "-seconds_to_run", "5",
    ]  # fmt: skip
    process = subprocess.Popen(command, cwd=out, start_new_session=True)
    try:
        process.wait(timeout=300)
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)  # MAME under its debugger: the whole group
        except ProcessLookupError:
            pass
    log = out / "error.log"
    lines = [x for x in log.read_text(encoding="latin-1").splitlines() if x.startswith("H ")]
    print(lines[0][2:] if lines else f"no handover line in {log}")
    return 0 if lines else 1


if __name__ == "__main__":
    sys.exit(main())
