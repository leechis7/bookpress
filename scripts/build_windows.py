"""Build and verify the portable Windows x64 executable."""

import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("Build on Windows with 64-bit x64 Python 3.11 or newer.")
    if sys.version_info < (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("64-bit Python 3.11 or newer is required.")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "Bookpress.spec"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "scripts/smoke_executable.py",
                    str(ROOT / "dist" / "Bookpress.exe")], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
