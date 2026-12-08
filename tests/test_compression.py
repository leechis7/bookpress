import io
import tempfile
import unittest
from pathlib import Path
from random import Random
from zipfile import ZIP_STORED, ZipFile

import pymupdf
from PIL import Image

from bookpress.core import compress


MODES = ("lossless", "light", "recommended", "extreme")
PIXELS = Random(42).randbytes(640 * 24) * 20


def make_pdf(path):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((20, 40), "Selectable text")
        image = pymupdf.Pixmap(pymupdf.csGRAY, 640, 480, PIXELS, False)
        page.insert_image(pymupdf.Rect(20, 50, 92, 104), pixmap=image)
        doc.set_toc([[1, "Jump", 1]])
        doc.save(path)


def make_epub(path):
    image = io.BytesIO()
    Image.frombytes("L", (640, 480), PIXELS).save(image, "JPEG", quality=99)
    with ZipFile(path, "w") as book:
        book.writestr("mimetype", "application/epub+zip")
        book.writestr("META-INF/container.xml", (
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="book.opf"/></rootfiles></container>'
        ))
        book.writestr("book.opf", (
            '<package xmlns="http://www.idpf.org/2007/opf"><manifest>'
            '<item id="p" href="page.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="i" href="scan.jpg" media-type="image/jpeg"/>'
            '</manifest><spine><itemref idref="p"/></spine></package>'
        ))
        book.writestr("page.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
                      + "<p>전자책 본문</p>" * 200 + '<img src="scan.jpg"/></body></html>')
        book.writestr("scan.jpg", image.getvalue())


class CompressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def check_result(self, source, mode):
        original = source.read_bytes()
        result = compress(source, mode)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(result.before, len(original))
        self.assertIsNotNone(result.path)
        self.assertEqual(result.after, result.path.stat().st_size)
        self.assertLess(result.after, result.before)
        return result.path

    def test_pdf_modes(self):
        source = self.folder / "여행 안내.PDF"
        make_pdf(source)
        for mode in MODES:
            with self.subTest(mode=mode), pymupdf.open(self.check_result(source, mode)) as doc:
                self.assertEqual(doc[0].get_text().strip(), "Selectable text")
                self.assertEqual(doc.get_toc(), [[1, "Jump", 1]])
                image = pymupdf.Pixmap(doc, doc[0].get_images()[0][0])
                if mode == "lossless":
                    self.assertEqual(image.samples, PIXELS)
                else:
                    self.assertLess(image.width, 640)

    def test_epub_modes_default_and_collision(self):
        source = self.folder / "책.epub"
        make_epub(source)
        default = compress(source).path
        snapshot = default.read_bytes()
        with ZipFile(source) as original:
            covers = {}
            for mode in MODES:
                with self.subTest(mode=mode):
                    path = self.check_result(source, mode)
                    self.assertNotEqual(path, default)
                    with ZipFile(path) as out:
                        self.assertEqual(out.namelist(), original.namelist())
                        self.assertEqual(out.infolist()[0].compress_type, ZIP_STORED)
                        for name in original.namelist():
                            if mode == "lossless" or name != "scan.jpg":
                                self.assertEqual(out.read(name), original.read(name))
                        covers[mode] = out.read("scan.jpg")
                        with Image.open(io.BytesIO(covers[mode])) as image:
                            image.verify()
            self.assertEqual(len(set(covers.values())), 4)
        self.assertEqual(default.read_bytes(), snapshot)
        with ZipFile(default) as out:
            self.assertEqual(out.read("scan.jpg"), covers["recommended"])
        self.assertIsNone(compress(default, "lossless").path)

    def test_invalid_files_leave_no_output(self):
        for extension in ("pdf", "epub", "txt"):
            with self.subTest(extension=extension):
                path = self.folder / f"broken.{extension}"
                path.write_bytes(b"broken")
                before = set(self.folder.iterdir())
                with self.assertRaises(ValueError):
                    compress(path)
                self.assertEqual(set(self.folder.iterdir()), before)
                self.assertEqual(path.read_bytes(), b"broken")
