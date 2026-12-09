"""Build and verify the portable Windows x64 executable."""

import platform
import sys

from build_app import main


if __name__ == "__main__":
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("Build on Windows with 64-bit x64 Python 3.11 or newer.")
    main()
