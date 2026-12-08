"""PDF optimization without rendering pages to bitmaps."""

from collections.abc import Callable
from pathlib import Path

import pymupdf
from pymupdf import mupdf


def _check_source(doc: pymupdf.Document) -> None:
    if not doc.is_pdf:
        raise ValueError("PDF 형식이 아닌 파일입니다.")
    # An owner password can restrict editing even if the file opens without a prompt.
    if doc.needs_pass or doc.xref_get_key(-1, "Encrypt")[0] != "null":
        raise ValueError("암호화되었거나 편집이 제한된 PDF는 압축할 수 없습니다.")
    if doc.is_repaired or not doc.page_count:
        raise ValueError("PDF 구조가 손상되었거나 페이지가 없습니다.")

    signed = doc.get_sigflags() > 0 or doc.xref_get_key(doc.pdf_catalog(), "Perms")[0] != "null"
    if not signed and doc.is_form_pdf:
        signed = any(
            widget.is_signed
            for page in doc
            for widget in page.widgets(types=(pymupdf.PDF_WIDGET_TYPE_SIGNATURE,))
        )
    if signed:
        raise ValueError("전자 서명 보호를 위해 서명된 PDF는 건너뜁니다.")


def compress_pdf(
    source: Path,
    destination: Path,
    progress: Callable[[int, int], None],
) -> None:
    progress(0, 3)
    try:
        with pymupdf.open(source) as doc:
            _check_source(doc)
            pages = doc.page_count
            progress(1, 3)
            doc.save(
                destination,
                garbage=4,
                deflate=True,
                deflate_images=True,
                deflate_fonts=True,
                use_objstms=1,
                compression_effort=80,
            )
        progress(2, 3)
        with pymupdf.open(destination) as result:
            if not result.is_pdf or result.page_count != pages or result.is_repaired:
                raise ValueError("압축한 PDF의 구조 또는 페이지 수를 확인할 수 없습니다.")
    except pymupdf.FileDataError as exc:
        raise ValueError("PDF를 열 수 없습니다. 파일 형식과 손상 여부를 확인하세요.") from exc
    except mupdf.FzErrorBase as exc:
        raise ValueError(f"PDF 처리 중 오류가 발생했습니다. {exc}") from exc
    progress(3, 3)
