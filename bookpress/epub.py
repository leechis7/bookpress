"""Repack EPUB containers without extracting their contents to the filesystem."""

import shutil
import stat
import zlib
from collections.abc import Callable
from copy import copy
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from .images import optimize_image


_MIMETYPE = b"application/epub+zip"
_CONTAINER = "META-INF/container.xml"
_ENCRYPTION = "META-INF/encryption.xml"
_FONT_OBFUSCATION = {
    "http://www.idpf.org/2008/embedding",
    "http://ns.adobe.com/pdf/enc#RC",
}
_IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")


def _read_xml(book: ZipFile, name: str) -> ElementTree.Element:
    if book.getinfo(name).file_size > 4 * 1024 * 1024:
        raise ValueError("EPUB 관리용 XML 파일이 너무 큽니다.")
    return ElementTree.fromstring(book.read(name))


def _check_encryption(book: ZipFile, names: set[str]) -> None:
    # EPUB permits font obfuscation. Keep these resources and their keys intact.
    if "META-INF/rights.xml" in names or "META-INF/license.lcpl" in names:
        raise ValueError("DRM이 적용된 EPUB은 지원하지 않습니다.")
    if _ENCRYPTION not in names:
        return
    encryption = _read_xml(book, _ENCRYPTION)
    for entry in encryption:
        method = entry.find("{*}EncryptionMethod")
        resource = entry.find("{*}CipherData/{*}CipherReference")
        if (
            method is None
            or method.get("Algorithm") not in _FONT_OBFUSCATION
            or resource is None
        ):
            raise ValueError("암호화된 EPUB은 지원하지 않습니다.")
        name = unquote(resource.get("URI", ""))
        if name not in names or not name.lower().endswith((".otf", ".ttf", ".woff", ".woff2")):
            raise ValueError("EPUB의 난독화된 글꼴 정보를 확인할 수 없습니다.")


def _validate(book: ZipFile, entries: list[ZipInfo]) -> None:
    names = set()
    for item in entries:
        name = item.filename
        if (
            not name
            or item.orig_filename != name
            or name in names
            or name.startswith("/")
            or "\\" in name
            or ".." in name.split("/")
            or PureWindowsPath(name).drive
            or stat.S_ISLNK(item.external_attr >> 16)
        ):
            raise ValueError("EPUB에 중복되거나 안전하지 않은 경로가 있습니다.")
        if item.flag_bits & 1:
            raise ValueError("암호화된 EPUB은 지원하지 않습니다.")
        names.add(name)
    if "META-INF/signatures.xml" in names:
        raise ValueError("전자 서명된 EPUB은 지원하지 않습니다.")
    if "mimetype" not in names or _CONTAINER not in names:
        raise ValueError("필수 파일이 없는 EPUB입니다.")
    if book.getinfo("mimetype").file_size != len(_MIMETYPE) or book.read("mimetype") != _MIMETYPE:
        raise ValueError("EPUB의 mimetype이 올바르지 않습니다.")
    _check_encryption(book, names)
    container = _read_xml(book, _CONTAINER)
    packages = container.findall("{*}rootfiles/{*}rootfile")
    if not packages or any(entry.get("full-path") not in names for entry in packages):
        raise ValueError("EPUB의 패키지 문서를 찾을 수 없습니다.")


def _write_entry(book: ZipFile, output: ZipFile, item: ZipInfo, mode: str) -> None:
    # ZipFile mutates the ZipInfo it writes. Keep the input's offsets and CRC intact.
    info = copy(item)
    if item.filename == "mimetype":
        info.extra = b""
        output.writestr(info, _MIMETYPE, compress_type=ZIP_STORED)
        return
    if item.file_size > 64 * 1024 * 1024:
        # Stream large media resources instead of buffering an entire audiobook.
        info.compress_type = ZIP_DEFLATED
        with book.open(item) as source, output.open(info, "w") as target:
            shutil.copyfileobj(source, target, length=1024 * 1024)
        return
    data = book.read(item)
    if mode != "lossless" and item.filename.lower().endswith(_IMAGE_SUFFIXES):
        candidate = optimize_image(data, mode)
        # A smaller JPEG can still take more space in the ZIP, especially for covers.
        if len(candidate) < len(data) and (
            len(candidate) < item.compress_size
            or len(zlib.compress(candidate, level=9, wbits=-15)) < item.compress_size
        ):
            data = candidate
    method = ZIP_DEFLATED if data else ZIP_STORED
    output.writestr(info, data, compress_type=method, compresslevel=9)


def compress_epub(
    source: Path, destination: Path, mode: str, progress: Callable[[int, int], None]
) -> None:
    try:
        with ZipFile(source) as book:
            entries = book.infolist()
            _validate(book, entries)
            entries.sort(key=lambda item: item.filename != "mimetype")
            progress(0, len(entries))
            with ZipFile(destination, "w") as output:
                output.comment = book.comment
                for index, item in enumerate(entries, 1):
                    _write_entry(book, output, item, mode)
                    progress(index, len(entries))
    except (BadZipFile, ElementTree.ParseError, zlib.error, NotImplementedError) as exc:
        raise ValueError("EPUB 파일이 손상되었거나 지원하지 않는 형식입니다.") from exc
