#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Make the development environments: .venv (CPython) and .venv-pypy (PyPy 3.11), each with
this board installed editable and vr4300-python installed at its pin (pyproject.toml,
[tool.n64-python.pins]) from the sibling checkout ``../vr4300-python`` by git+file.

    python3 scripts/setup_env.py                 # both environments
    python3 scripts/setup_env.py --python-only   # CPython only

The sibling checkout's path is resolved here at run time, so no machine path is kept in
the repository. ``VR4300_PYTHON`` overrides the checkout's location.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPY = Path.home() / ".local" / "bin" / "pypy3.11"


def pin() -> str:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return tomllib.load(handle)["tool"]["n64-python"]["pins"]["vr4300-python"]


def make(venv: Path, interpreter: str) -> None:
    if not (venv / "bin" / "python").exists():
        subprocess.run([interpreter, "-m", "venv", str(venv)], check=True)
    python = str(venv / "bin" / "python")
    # pip 24.0 (PyPy 7.3's ensurepip) misreads a "name @ git+file://...@rev" requirement
    subprocess.run([python, "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
    core = Path(os.environ.get("VR4300_PYTHON", ROOT.parent / "vr4300-python")).resolve()
    spec = f"vr4300-python @ git+file://{core}@{pin()}"
    subprocess.run([python, "-m", "pip", "install", "-q", "--force-reinstall", "--no-deps",
                    spec], check=True)  # fmt: skip
    subprocess.run([python, "-m", "pip", "install", "-q", "--no-deps", "-e", str(ROOT)],
                   check=True)  # fmt: skip
    subprocess.run([python, "-m", "pip", "install", "-q", "pytest>=8"], check=True)
    print(f"{venv.name}: vr4300-python {pin()[:7]} from {core.name}")


def main() -> int:
    make(ROOT / ".venv", sys.executable)
    if "--python-only" not in sys.argv[1:] and PYPY.exists():
        make(ROOT / ".venv-pypy", str(PYPY))
    return 0


if __name__ == "__main__":
    sys.exit(main())
