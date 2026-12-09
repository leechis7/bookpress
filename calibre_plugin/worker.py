from pathlib import Path
from tempfile import TemporaryDirectory

from calibre.utils.filenames import sanitize_file_name

from .engine.core import compress
from .native import load_pymupdf


def export_books(db, books, folder, mode, plugin_path, *, abort, log, notifications):
    saved = unchanged = failed = savings = 0
    details = []
    total = len(books)
    for index, (book_id, title, fmt) in enumerate(books):
        if abort.is_set():
            break
        label = f"{title} ({fmt})"
        notifications.put((index / total, label))
        try:
            if fmt == "PDF":
                load_pymupdf(plugin_path)
            with TemporaryDirectory(prefix="bookpress-calibre-") as scratch:
                filename = sanitize_file_name(title)[:60].strip(" .") or "책"
                source = Path(scratch) / f"{filename} [{book_id}].{fmt.lower()}"
                if not db.copy_format_to(book_id, fmt, str(source)):
                    raise ValueError("서재에서 파일을 복사할 수 없습니다.")
                result = compress(source, mode, folder)
        except Exception as exc:
            failed += 1
            message = f"{label} · 오류 · {exc}"
            log.exception(message)
        else:
            if result.path is None:
                unchanged += 1
                message = f"{label} · 용량 변화 없음"
            else:
                saved += 1
                savings += result.before - result.after
                message = f"{label} · {result.reduction:.1f}% 절감 · {result.path.name}"
            log(message)
        details.append(message)
    notifications.put((1, "완료"))
    return saved, unchanged, failed, savings, details
