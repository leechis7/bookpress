"""Build and verify the standalone executable for the current operating system."""

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINTS = {
    "win32": "Bookpress.exe",
    "linux": "Bookpress",
    "darwin": "Bookpress.app/Contents/MacOS/Bookpress",
}


def main():
    if sys.platform not in ENTRYPOINTS or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Python 3.11+ on Windows, Linux or macOS.")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "Bookpress.spec"], cwd=ROOT, check=True)
    entry = ROOT / "dist" / ENTRYPOINTS[sys.platform]
    subprocess.run([sys.executable, "scripts/smoke_executable.py", str(entry)],
                   cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    main()
