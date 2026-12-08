#!/bin/sh
set -eu
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
export PYTHONPATH="$project${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
for python in "$project/.venv/bin/python" python3 "${HOME}/.local/share/mise/installs/python/latest/bin/python3"; do
    if "$python" -c 'import pymupdf, PIL; assert hasattr(pymupdf.Document, "rewrite_images")' 2>/dev/null; then
        exec "$python" -m bookpress "$@"
    fi
done
echo 'Python 환경에 PyMuPDF와 Pillow를 설치해 주세요. README.md의 설치 방법을 참고하세요.' >&2
exit 1
