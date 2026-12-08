import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .profiles import DEFAULT_MODE, PROFILES


def desktop():
    os.environ["BOOKPRESS_PYTHON"] = sys.executable
    try:
        from .gui import launch
    except ModuleNotFoundError as exc:
        if exc.name != "PyQt6":
            raise
        calibre = shutil.which("calibre-debug")
        if not calibre:
            sys.exit("화면을 열려면 PyQt6 또는 Calibre가 필요합니다.")
        script = str(Path(__file__).with_name("gui.py").resolve())
        os.execl(calibre, calibre, "-e", script)
    return launch()


def main():
    parser = argparse.ArgumentParser(prog="bookpress", description="PDF·EPUB 전자책 압축")
    parser.add_argument("files", type=Path, nargs="*", help="PDF 또는 EPUB 파일")
    parser.add_argument("-m", "--mode", choices=PROFILES, default=DEFAULT_MODE,
                        help="압축 방식 (기본값 recommended)")
    parser.add_argument("-o", "--output-dir", type=Path, help="저장 폴더 (기본값은 원본 폴더)")
    parser.add_argument("--events", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.files:
        if len(sys.argv) > 1:
            parser.error("압축할 PDF 또는 EPUB을 지정하세요.")
        return desktop()

    from .core import compress

    def emit(**event):
        print(json.dumps(event), flush=True)

    def progress(done, total):
        emit(progress=int(100 * done / total) if total else 0)

    failed = False
    for source in args.files:
        try:
            result = compress(source, args.mode, args.output_dir, progress if args.events else None)
        except Exception as exc:
            failed = True
            if args.events:
                emit(error=str(exc) or type(exc).__name__)
            else:
                print(f"{source.name} · 오류 · {exc}", file=sys.stderr)
            continue
        if args.events:
            emit(path=str(result.path) if result.path else None, before=result.before,
                 after=result.after, reduction=result.reduction)
        elif result.path:
            print(f"{source.name} · {result.before:,} → {result.after:,} B "
                  f"({result.reduction:.1f}% 절감) · {result.path}")
        else:
            print(f"{source.name} · 용량이 줄지 않아 원본만 유지했습니다.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
