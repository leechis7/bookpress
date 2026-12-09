"""File handling shared by the desktop and command-line interfaces."""

import errno
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .epub import compress_epub
from .profiles import DEFAULT_MODE, PROFILES


@dataclass(frozen=True)
class Result:
    path: Path | None
    before: int
    after: int

    @property
    def reduction(self) -> float:
        return 100 * (self.before - self.after) / self.before


def _publish(temp: Path, target: Path) -> None:
    # Hard links provide atomic publication without replacing a concurrent writer.
    try:
        os.link(temp, target)
        return
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EXDEV):
            raise
    # Some removable drives and network shares do not support hard links.
    with temp.open("rb") as src:
        dest = target.open("xb")
        try:
            with dest:
                shutil.copyfileobj(src, dest, 1024 * 1024)
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def compress(
    source: Path,
    mode: str = DEFAULT_MODE,
    output_dir: Path | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> Result:
    source = Path(source).expanduser().absolute()
    if mode not in PROFILES:
        raise ValueError("압축 방식을 확인해 주세요.")
    if source.suffix.lower() == ".pdf":
        from .pdf import compress_pdf

        engine = compress_pdf
    elif source.suffix.lower() == ".epub":
        engine = compress_epub
    else:
        raise ValueError("PDF와 EPUB 파일만 지원합니다.")
    if not source.is_file():
        raise FileNotFoundError(f"파일을 찾을 수 없습니다. {source}")
    original = source.stat()
    if not original.st_size:
        raise ValueError("파일이 비어 있습니다.")
    directory = Path(output_dir).expanduser().absolute() if output_dir else source.parent
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".bookpress-", dir=directory) as scratch:
        temp = Path(scratch) / ("book" + source.suffix.lower())
        engine(source, temp, mode, progress or (lambda done, total: None))
        current = source.stat()
        if not os.path.samestat(original, current) or (
            original.st_size, original.st_mtime_ns
        ) != (current.st_size, current.st_mtime_ns):
            raise ValueError("압축 중 원본이 변경되었습니다. 다시 시도해 주세요.")
        after = temp.stat().st_size
        if not after:
            raise ValueError("압축 결과가 비어 있습니다.")
        if after >= original.st_size:
            return Result(None, original.st_size, original.st_size)
        suffix = f"_{mode}"
        index = 1
        while True:
            number = f" ({index})" if index > 1 else ""
            target = directory / f"{source.stem}{suffix}{number}{source.suffix}"
            try:
                _publish(temp, target)
                return Result(target, original.st_size, after)
            except FileExistsError:
                index += 1
