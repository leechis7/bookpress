"""Launch compression workers in both Python and packaged applications."""

import os
import sys
from pathlib import Path


def worker_command():
    if getattr(sys, "frozen", False):
        # A frozen executable is the application, not a Python interpreter.
        return sys.executable, []
    python = os.environ.get("BOOKPRESS_PYTHON", sys.executable)
    if Path(python).name.lower() == "pythonw.exe":
        # Workers need stdout for the JSON progress protocol.
        python = str(Path(python).with_name("python.exe"))
    return python, ["-m", "bookpress"]
