#!/usr/bin/env python3
"""Build a one-file Windows executable with PyInstaller."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", "ShadowCover",
        "--add-data", f"{ROOT / 'shadowcover' / 'web'}{sep}shadowcover/web",
        str(ROOT / "ps5_py_shadowcover.py"),
    ]
    subprocess.check_call(cmd, cwd=ROOT)
    print("Wrote", ROOT / "dist" / ("ShadowCover.exe" if sys.platform == "win32" else "ShadowCover"))


if __name__ == "__main__":
    main()
