"""Check bundled libraries, worker stdout, and GUI-to-worker communication."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from bookpress.gui import Window
from test_compression import make_epub, make_pdf


def main():
    executable = Path(sys.argv[1]).resolve()
    if not executable.is_file():
        raise SystemExit(f"Executable not found: {executable}")
    app = QApplication([])
    with tempfile.TemporaryDirectory(prefix="bookpress-smoke-") as temporary:
        folder = Path(temporary) / "한글 경로 with spaces"
        folder.mkdir()
        pdf, epub = folder / "여행 안내.pdf", folder / "전자책.epub"
        make_pdf(pdf)
        make_epub(epub)
        originals = {path: path.read_bytes() for path in (pdf, epub)}
        for mode in ("lossless", "light", "recommended", "extreme"):
            result = subprocess.run(
                [str(executable), "--events", "--mode", mode, str(pdf), str(epub)],
                cwd=temporary, capture_output=True, timeout=120, check=True,
            )
            events = [json.loads(line) for line in result.stdout.splitlines()]
            completed = [event for event in events if "path" in event]
            assert len(completed) == 2, (mode, events, result.stderr)
            assert any("progress" in event for event in events), events
            for event in completed:
                assert event["path"] and Path(event["path"]).is_file(), event
                assert 0 < event["after"] < event["before"], event
        bad = folder / "broken.pdf"
        bad.write_bytes(b"broken")
        result = subprocess.run(
            [str(executable), "--events", str(bad), str(epub)],
            cwd=temporary, capture_output=True, timeout=120,
        )
        events = [json.loads(line) for line in result.stdout.splitlines()]
        assert result.returncode == 1, result
        assert any("error" in event for event in events), events
        assert any("path" in event for event in events), events

        # Exercise the real QProcess protocol against the packaged worker.
        # Running with a frozen interpreter must not add '-m bookpress'.
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(executable)
        ):
            window = Window()
            window.add_files([str(pdf), str(epub)])
            window.start_or_stop()
            deadline = time.monotonic() + 120
            try:
                while window.busy and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                assert not window.busy, "GUI compression timed out"
                assert window.errors == 0 and window.saved == 2, window.status.text()
            finally:
                window.process.kill()
                window.process.waitForFinished(5000)
                window.busy = False
                window.close()
        for path, original in originals.items():
            assert path.read_bytes() == original, f"Original changed: {path}"
    print("PASS: packaged PDF/EPUB compression, all modes, errors, Korean paths, GUI workers")


if __name__ == "__main__":
    main()
