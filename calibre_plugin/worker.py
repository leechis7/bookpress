from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from calibre.utils.filenames import sanitize_file_name

from .engine.core import compress
from .native import load_pymupdf


def _sha256(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _save_backup(db, book_id, fmt, source, digest):
    original = f"ORIGINAL_{fmt}"
    if not db.has_format(book_id, original):
        if not db.add_format(book_id, original, str(source), replace=False, run_hooks=False):
            raise OSError(f"{original} 백업을 저장할 수 없습니다.")
        if db.format_hash(book_id, original) != digest:
            raise OSError(f"{original} 백업이 원본과 일치하지 않습니다.")
        return original
    if db.format_hash(book_id, original) == digest:
        return original

    # Keep Calibre's existing restore point and archive the current version as a data file.
    relative = f"data/Bookpress/before-{digest[:16]}.{fmt.lower()}"
    db.add_extra_files(book_id, {relative: str(source)}, replace=False)
    backup = next((item for item in db.list_extra_files(book_id, pattern=relative)
                   if item.relpath == relative), None)
    if backup is None or _sha256(backup.file_path) != digest:
        raise OSError(f"교체 직전 백업을 확인할 수 없습니다. {relative}")
    return relative


def _put_format(db, book_id, fmt, path, digest):
    if not db.add_format(book_id, fmt, str(path), replace=True, run_hooks=False):
        raise OSError(f"서재의 {fmt} 파일을 저장할 수 없습니다.")
    if db.format_hash(book_id, fmt) != digest:
        raise OSError(f"서재의 {fmt} 파일이 저장 결과와 일치하지 않습니다.")


def replace_library_format(db, book_id, fmt, source, compressed):
    before, after = _sha256(source), _sha256(compressed)
    # Serialize the last comparison, backup and replacement with Calibre's other writers.
    with db.write_lock:
        if not db.has_format(book_id, fmt) or db.format_hash(book_id, fmt) != before:
            raise ValueError("압축 중 서재 파일이 변경돼 교체하지 않았습니다.")
        backup = _save_backup(db, book_id, fmt, source, before)
        try:
            _put_format(db, book_id, fmt, compressed, after)
        except Exception as exc:
            try:
                if not db.has_format(book_id, fmt) or db.format_hash(book_id, fmt) != before:
                    _put_format(db, book_id, fmt, source, before)
            except Exception as rollback_error:
                raise OSError(f"교체에 실패했고 자동 복원도 완료하지 못했습니다. 백업 {backup} · "
                              f"{exc} · {rollback_error}") from rollback_error
            raise OSError(f"교체에 실패해 이전 파일을 유지했습니다. 백업 {backup} · {exc}") from exc
    return backup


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
                backup = None
                if result.path is not None and folder is None:
                    backup = replace_library_format(db, book_id, fmt, source, result.path)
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
                destination = f"서재 교체 · 백업 {backup}" if backup else result.path.name
                message = f"{label} · {result.reduction:.1f}% 절감 · {destination}"
            log(message)
        details.append(message)
    notifications.put((1, "완료"))
    return saved, unchanged, failed, savings, details
