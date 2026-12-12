"""Check bundled libraries, worker stdout, and GUI-to-worker communication."""

import json
import os
import shutil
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

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication
from bookpress import __version__
from bookpress.gui import Window
from test_azw3 import FIXTURE
from test_compression import make_epub, make_pdf


def run_gui(window, app):
    window.start_or_stop()
    deadline = time.monotonic() + 120
    while window.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert not window.busy, "GUI compression timed out"


def main():
    executable = Path(sys.argv[1]).resolve()
    if not executable.is_file():
        raise SystemExit(f"Executable not found: {executable}")
    reported = subprocess.check_output([str(executable), "--version"], text=True, timeout=120)
    assert reported.strip() == f"Bookpress {__version__}", reported
    app = QApplication([])
    with tempfile.TemporaryDirectory(prefix="bookpress-smoke-") as temporary:
        folder = Path(temporary) / "한글 경로 with spaces"
        folder.mkdir()
        pdf, epub, azw3 = folder / "여행 안내.pdf", folder / "전자책.epub", folder / "킨들 책.AZW3"
        make_pdf(pdf)
        make_epub(epub)
        shutil.copyfile(FIXTURE, azw3)
        inputs = (pdf, epub, azw3)
        originals = {path: path.read_bytes() for path in inputs}
        for mode in ("lossless", "light", "recommended", "extreme"):
            result = subprocess.run(
                [str(executable), "--events", "--mode", mode, *map(str, inputs)],
                cwd=temporary, capture_output=True, timeout=120, check=True,
            )
            events = [json.loads(line) for line in result.stdout.splitlines()]
            completed = [event for event in events if "path" in event]
            assert len(completed) == len(inputs), (mode, events, result.stderr)
            assert any("progress" in event for event in events), events
            for source, event in zip(inputs, completed):
                if source == azw3 and mode == "lossless":
                    assert event["path"] is None and event["before"] == event["after"], event
                    continue
                assert event["path"] and Path(event["path"]).is_file(), event
                assert Path(event["path"]).suffix == source.suffix, event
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
        assert not any("original_copy" in event for event in events), events

        target = folder / "일괄 결과"
        target.mkdir()
        existing = target / "broken_압축실패-파일오류.pdf"
        existing.write_bytes(b"existing")
        result = subprocess.run(
            [str(executable), "--events", "-m", "lossless", "-o", str(target),
             str(bad), str(azw3), str(epub)],
            cwd=temporary, capture_output=True, timeout=120,
        )
        assert result.returncode == 1, result
        events = [json.loads(line) for line in result.stdout.splitlines()]
        failed, unchanged, compressed = [event for event in events if "progress" not in event]
        assert "error" in failed and unchanged["path"] is None, events
        failed_copy = target / "broken_압축실패-파일오류 (2).pdf"
        unchanged_copy = target / "킨들 책_원본유지-용량감소없음.AZW3"
        assert Path(failed["original_copy"]) == failed_copy, failed
        assert Path(unchanged["original_copy"]) == unchanged_copy, unchanged
        assert failed_copy.read_bytes() == bad.read_bytes() and existing.read_bytes() == b"existing"
        assert unchanged_copy.read_bytes() == originals[azw3]
        assert Path(compressed["path"]) == target / "전자책_lossless.epub", compressed

        # Exercise the real QProcess protocol against the packaged worker.
        # Running with a frozen interpreter must not add '-m bookpress'.
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(executable)
        ):
            window = Window()
            window.add_files([str(path) for path in inputs])
            try:
                run_gui(window, app)
                assert window.errors == 0 and window.saved == len(inputs), window.status.text()

                window.clear_books()
                window.add_files([str(bad), str(azw3)])
                window.output_dir = folder / "GUI 결과"
                window.modes["lossless"].click()
                run_gui(window, app)
                assert (window.saved, window.copied, window.errors) == (0, 2, 1), window.status.text()
                assert not window.open_folder.isHidden()
                for i, source in enumerate((bad, azw3)):
                    row = window.table.topLevelItem(i)
                    copy = Path(row.data(0, Qt.ItemDataRole.UserRole))
                    assert copy.parent.samefile(window.output_dir), (copy, window.output_dir)
                    assert copy.read_bytes() == source.read_bytes(), (copy, source)
                with patch("bookpress.gui.QDesktopServices.openUrl") as open_url:
                    window.open_result(row, 0)
                    assert Path(open_url.call_args.args[0].toLocalFile()).samefile(copy)
                    window.reveal()
                    assert Path(open_url.call_args.args[0].toLocalFile()).samefile(window.output_dir)

                window.clear_books()
                window.add_files([str(azw3)])
                with patch("bookpress.gui.worker_command", return_value=(str(folder / "missing-worker"), [])):
                    run_gui(window, app)
                assert (window.saved, window.copied, window.errors) == (0, 1, 1), window.status.text()
                copy = window.output_dir / "킨들 책_압축실패-엔진오류.AZW3"
                assert copy.read_bytes() == originals[azw3]
            finally:
                window.process.kill()
                window.process.waitForFinished(5000)
                window.busy = False
                window.close()
        for path, original in originals.items():
            assert path.read_bytes() == original, f"Original changed: {path}"
    print("PASS: packaged PDF/EPUB/AZW3 compression, original copies, collisions, Korean paths, GUI workers")


if __name__ == "__main__":
    main()
