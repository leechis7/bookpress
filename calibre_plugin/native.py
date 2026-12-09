"""Load the PyMuPDF wheel for this Calibre process from the plugin ZIP."""

import importlib
import os
import platform
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from calibre.constants import cache_dir


def load_pymupdf(plugin_path):
    if "pymupdf" in sys.modules:
        return sys.modules["pymupdf"]

    machine = platform.machine().lower()
    arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    resource = f"wheels/{sys.platform}-{arch}.whl"
    with ZipFile(plugin_path) as archive:
        try:
            wheel = archive.getinfo(resource)
        except KeyError as exc:
            raise RuntimeError("이 Calibre 환경에 맞는 PDF 엔진이 없습니다.") from exc
        parent = Path(cache_dir()) / "bookpress"
        parent.mkdir(parents=True, exist_ok=True)
        vendor = parent / f"{wheel.CRC:08x}-{wheel.file_size}"
        if not vendor.is_dir():
            with TemporaryDirectory(prefix="install-", dir=parent) as scratch:
                packages = Path(scratch) / "packages"
                with archive.open(wheel) as stream, ZipFile(stream) as files:
                    files.extractall(packages)
                try:
                    os.rename(packages, vendor)
                except OSError:
                    if not vendor.is_dir():
                        raise

    sys.path.insert(0, str(vendor))
    try:
        return importlib.import_module("pymupdf")
    finally:
        sys.path.remove(str(vendor))
