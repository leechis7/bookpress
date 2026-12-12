"""Run with calibre-debug after installing the plugin into an isolated config."""

from hashlib import sha256
import os
from pathlib import Path
import platform
from random import Random
from struct import pack_into, unpack_from
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from calibre.customize.ui import initialized_plugins
from calibre.db.backend import DB
from calibre.db.cache import Cache
from calibre.ebooks.metadata.book.base import Metadata
from calibre.gui2 import gprefs
from calibre.gui2.ui import Main
from qt.core import QApplication, QMainWindow, QModelIndex


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_azw3(path):
    # Calibre is a reader for this integration check. Bookpress only edits image records.
    from calibre.ebooks.oeb.polish.container import get_container
    from calibre.ebooks.oeb.polish.toc import get_toc

    book = get_container(str(path), tweak_mode=True)
    text = "".join("".join(book.parsed(name).itertext()) for name, _ in book.spine_names)
    check("한글 본문 확인" in text and "Second chapter text." in text, "The AZW3 text changed")
    titles = {entry.title for entry in get_toc(book).iterdescendants()}
    check({"First chapter", "Second chapter"} <= titles, "The AZW3 table of contents changed")


def make_pdf(path):
    # A valid uncompressed PDF fixture without importing the PDF engine.
    stream = b"BT /F1 12 Tf 20 40 Td (Readable text) Tj ET\nq 72 0 0 54 20 80 cm /Im1 Do Q\n"
    pixels = Random(42).randbytes(640 * 24) * 20
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] "
        b"/Resources << /Font << /F1 4 0 R >> /XObject << /Im1 6 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        b"<< /Type /XObject /Subtype /Image /Width 640 /Height 480 /ColorSpace /DeviceGray "
        b"/BitsPerComponent 8 /Length %d >>\nstream\n" % len(pixels) + pixels + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n%\xff\xff\xff\xff\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n" % number + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    path.write_bytes(data)


def main():
    app = QApplication([])
    plugin = next(plugin for plugin in initialized_plugins() if plugin.name == "Bookpress")
    has_azw3 = plugin.version >= (0, 3, 0)
    from calibre_plugins.bookpress import ui

    # Calibre limits Windows library paths to fewer than 89 characters.
    with TemporaryDirectory(prefix="bp-", dir=os.environ.get("RUNNER_TEMP")) as scratch:
        root = Path(scratch)
        source = root / "책.epub"
        pdf = root / "책.pdf"
        make_pdf(pdf)
        body = b"<html><body>" + b"<p>Readable text.</p>" * 2000 + b"</body></html>"
        with ZipFile(source, "w") as book:
            book.writestr("mimetype", "application/epub+zip")
            book.writestr("META-INF/container.xml",
                          '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
            book.writestr("book.opf", '<package><manifest/><spine/></package>')
            book.writestr("body.xhtml", body)

        db = Cache(DB(str(root / "library")))
        db.init()
        good = db.create_book_entry(Metadata("한글 제목", ["Bookpress"]))
        bad = db.create_book_entry(Metadata("손상된 책", ["Bookpress"]))
        other = db.create_book_entry(Metadata("텍스트 책", ["Bookpress"]))
        invalid = root / "invalid.epub"
        invalid.write_bytes(b"invalid")
        check(db.add_format(good, "EPUB", str(source), run_hooks=False), "Could not add EPUB")
        check(db.add_format(good, "PDF", str(pdf), run_hooks=False), "Could not add PDF")
        check(db.add_format(bad, "EPUB", str(invalid), run_hooks=False), "Could not add invalid EPUB")
        check(db.add_format(other, "TXT", str(invalid), run_hooks=False), "Could not add TXT")
        formats = ("PDF", "EPUB", "AZW3") if has_azw3 else ("PDF", "EPUB")
        if has_azw3:
            azw3 = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "bookpress.azw3"
            check(db.add_format(good, "AZW3", str(azw3), run_hooks=False), "Could not add AZW3")
            protected_data = bytearray(azw3.read_bytes())
            record_zero = unpack_from(">I", protected_data, 78)[0]
            pack_into(">H", protected_data, record_zero + 12, 2)
            protected = root / "protected.azw3"
            protected.write_bytes(protected_data)
            check(db.add_format(bad, "AZW3", str(protected), run_hooks=False), "Could not add protected AZW3")
        original = {fmt: db.format_hash(good, fmt) for fmt in formats}
        failures = 2 if has_azw3 else 1
        refreshes = []
        out = root / "압축 사본"
        out.mkdir()

        gui = QMainWindow()
        gui.current_db = SimpleNamespace(new_api=db)
        gui.library_view = SimpleNamespace(
            get_selected_ids=lambda: (bad, other, good),
            model=lambda: SimpleNamespace(refresh_ids=refreshes.append),
            currentIndex=QModelIndex,
        )
        jobs = []
        gui.job_manager = SimpleNamespace(run_threaded_job=jobs.append)
        action = Main.init_iaction(gui, plugin)
        action.create_action()
        layout_keys = ("action-layout-toolbar", "action-layout-context-menu")
        initial_layouts = {key: tuple(gprefs[key]) for key in layout_keys}
        action.genesis()
        if plugin.version >= (0, 1, 1):
            for key in layout_keys:
                check(tuple(gprefs[key]) == (*initial_layouts[key], action.name),
                      f"Bookpress should be added once without changing other items: {key}")
            # Repeat first-run setup with the toolbar already chosen at installation.
            del ui.JSONConfig("plugins/bookpress")["initial_locations_added"]
            gprefs[layout_keys[1]] = initial_layouts[layout_keys[1]]
            action.add_initial_locations()
            for key in layout_keys:
                check(tuple(gprefs[key]) == (*initial_layouts[key], action.name),
                      f"A preselected toolbar or menu item was duplicated: {key}")
                gprefs[key] = initial_layouts[key]
            action.add_initial_locations()
            for key in layout_keys:
                check(tuple(gprefs[key]) == initial_layouts[key], f"Bookpress restored a removed item: {key}")
            print("PASS: default toolbar and book context menu, no duplicate, saved user preference")
        check("pymupdf" not in sys.modules, "Calibre already loaded PyMuPDF before running Bookpress")
        def save_choice(*args):
            return (destination if args[1] == "Bookpress · 저장 방법" else mode), True

        destination = getattr(ui, "SAVE_TO_FOLDER", "")
        with patch.object(ui, "QInputDialog", SimpleNamespace(getItem=save_choice)), \
             patch.object(ui, "QFileDialog", SimpleNamespace(getExistingDirectory=lambda *args: str(out))), \
             patch.object(ui, "info_dialog") as result_dialog:
            for index, mode in enumerate(("무손실 압축", "권장 압축", "권장 압축")):
                action.qaction.trigger()
                check(len(jobs) == index + 1, "The toolbar action did not queue a job")
                job = jobs[-1]
                job.start_work()
                app.processEvents()
                check(not job.failed, job.details)
                saved, unchanged = (2, 1) if mode == "무손실 압축" else (3, 0)
                expected = (saved, unchanged, failures) if has_azw3 else (2, 0, failures)
                check(job.result[:3] == expected, job.result)
            check(result_dialog.call_count == 3, "The toolbar did not display the results")

        outputs = sorted(out.glob("*.epub"))
        check(len(outputs) == 3, "The repeat run overwrote an EPUB output")
        for output in outputs:
            check(output.stat().st_size < source.stat().st_size, "The EPUB did not shrink")
            with ZipFile(output) as book:
                check(book.read("body.xhtml") == body, "The book content changed")
        import pymupdf
        check("bookpress" in Path(pymupdf.__file__).parts, pymupdf.__file__)
        pdf_outputs = sorted(out.glob("*.pdf"))
        check(len(pdf_outputs) == 3, "The repeat run overwrote a PDF output")
        for output in pdf_outputs:
            check(output.stat().st_size < pdf.stat().st_size, "The PDF did not shrink")
            mode = "lossless" if "_lossless" in output.name else "recommended"
            with pymupdf.open(output) as doc:
                check(doc[0].get_text().strip() == "Readable text", "The PDF text changed")
                width = doc[0].get_images()[0][2]
                check(width == 640 if mode == "lossless" else width < 640, "Unexpected PDF image width")
            print(f"PDF {mode}: {pdf.stat().st_size} -> {output.stat().st_size} bytes, image width {width}")
        if has_azw3:
            outputs = sorted(out.glob("*.azw3"))
            check(len(outputs) == 2, "Expected two smaller AZW3 copies and no lossless copy")
            for output in outputs:
                check(output.stat().st_size < azw3.stat().st_size, "The AZW3 did not shrink")
            check_azw3(outputs[0])
            check(db.format_hash(bad, "AZW3") == sha256(protected_data).hexdigest(), "The DRM AZW3 changed")
        print(f"Bundled PyMuPDF {pymupdf.__version__} on {sys.platform}/{platform.machine()}")
        for fmt, digest in original.items():
            check(db.format_hash(good, fmt) == digest, f"The library {fmt} changed")
        check(db.format_hash(bad, "EPUB") == sha256(b"invalid").hexdigest(), "The invalid EPUB changed")
        if plugin.version >= (0, 2, 0):
            def choose_replace(*args):
                if args[1] == "Bookpress · 저장 방법":
                    check(args[4] == 0, "Replacing should not be selected by default")
                    return ui.REPLACE_IN_LIBRARY, True
                return mode, True

            with patch.object(ui, "QInputDialog", SimpleNamespace(getItem=choose_replace)), \
                 patch.object(ui, "QFileDialog") as folder_dialog, \
                 patch.object(ui, "info_dialog") as result_dialog:
                mode = "무손실 압축"
                action.qaction.trigger()
                first = jobs[-1]
                first.start_work()
                app.processEvents()
                check(not first.failed and first.result[:3] == (2, int(has_azw3), failures), first.result)
                first_pdf = db.format(good, "PDF")
                check(len(first_pdf) < pdf.stat().st_size, "The PDF in the library did not shrink")
                check(len(db.format(good, "EPUB")) < source.stat().st_size, "The EPUB in the library did not shrink")
                for fmt in ("PDF", "EPUB"):
                    check(db.format_hash(good, f"ORIGINAL_{fmt}") == original[fmt], f"Missing {fmt} backup")
                check(not db.has_format(bad, "ORIGINAL_EPUB"), "Invalid book got an original backup")
                if has_azw3:
                    check(not db.has_format(good, "ORIGINAL_AZW3"), "Unchanged AZW3 got a backup")

                mode = "권장 압축"
                action.qaction.trigger()
                second = jobs[-1]
                second.start_work()
                app.processEvents()
                expected = (2, 1, failures) if has_azw3 else (1, 1, failures)
                check(not second.failed and second.result[:3] == expected, second.result)
                check(len(db.format(good, "PDF")) < len(first_pdf), "The second PDF did not shrink")
                check(db.format_hash(good, "ORIGINAL_PDF") == original["PDF"], "Existing backup overwritten")
                backups = db.list_extra_files(good, pattern="data/Bookpress/*.pdf")
                check(len(backups) == 1 and Path(backups[0].file_path).read_bytes() == first_pdf,
                      "The version immediately before replacement was not kept")
                if has_azw3:
                    check(db.format_hash(good, "ORIGINAL_AZW3") == original["AZW3"], "Missing AZW3 backup")
                    check(not db.has_format(bad, "ORIGINAL_AZW3"), "DRM AZW3 got a backup")
                    replacement = root / "replacement.azw3"
                    replacement.write_bytes(db.format(good, "AZW3"))
                    check(replacement.stat().st_size < azw3.stat().st_size, "The library AZW3 did not shrink")
                    check_azw3(replacement)
                check(len(refreshes) == 2 and result_dialog.call_count == 2, "The affected library view did not refresh")
                folder_dialog.getExistingDirectory.assert_not_called()

            for fmt, digest in original.items():
                check(db.restore_original_format(good, f"ORIGINAL_{fmt}"), f"Could not restore {fmt}")
                check(db.format_hash(good, fmt) == digest, f"Restored {fmt} did not match the original")

            from calibre_plugins.bookpress.worker import replace_library_format

            compressed = pdf_outputs[0]
            add_format = db.add_format

            with patch.object(db, "add_format", return_value=False) as failed_backup:
                try:
                    replace_library_format(db, good, "PDF", pdf, compressed)
                except OSError:
                    check(failed_backup.call_count == 1 and failed_backup.call_args.args[1] == "ORIGINAL_PDF",
                          "A replacement was attempted without a confirmed backup")
                else:
                    raise RuntimeError("A replacement succeeded without a confirmed backup")
            check(db.format_hash(good, "PDF") == original["PDF"], "Backup failure changed the original")

            def fail_after_write(book_id, fmt, path, **kwargs):
                added = add_format(book_id, fmt, path, **kwargs)
                if fmt == "PDF" and Path(path) == compressed:
                    raise OSError("Simulated failure after replacing the format")
                return added

            with patch.object(db, "add_format", side_effect=fail_after_write):
                try:
                    replace_library_format(db, good, "PDF", pdf, compressed)
                except OSError as exc:
                    check("Simulated failure" in str(exc), str(exc))
                else:
                    raise RuntimeError("Failed replacement was reported as a success")
            check(db.format_hash(good, "PDF") == original["PDF"], "Failed replacement was not rolled back")
            check(db.format_hash(good, "ORIGINAL_PDF") == original["PDF"], "Rollback discarded the backup")

            check(add_format(good, "PDF", str(compressed), run_hooks=False), "Could not simulate an external edit")
            edited = db.format_hash(good, "PDF")
            try:
                replace_library_format(db, good, "PDF", pdf, pdf_outputs[-1])
            except ValueError:
                check(db.format_hash(good, "PDF") == edited, "Concurrent edit was overwritten")
            else:
                raise RuntimeError("Replacement did not detect the concurrent edit")
            print("PASS: export and replace, backup versions and failures, Calibre restore, rollback, concurrent edit")
        db.close()
        print(f"PASS: installed plugin, bundled PyMuPDF, toolbar action, {', '.join(formats)}, Korean paths, original preservation")


if __name__ == "__main__":
    main()
