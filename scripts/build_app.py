"""Build, verify and package the standalone app for the current operating system."""

from hashlib import file_digest
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bookpress import __version__
from scripts.collect_release_notices import main as collect_release_notices

PLATFORM_NAMES = {"win32": "Windows", "linux": "Linux", "darwin": "macOS"}
ARCH_NAMES = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}
ENTRYPOINTS = {
    "win32": "Bookpress.exe",
    "linux": "Bookpress",
    "darwin": "Bookpress.app/Contents/MacOS/Bookpress",
}


def package_app() -> Path:
    dist = ROOT / "dist"
    arch = platform.machine().lower()
    target = f"{PLATFORM_NAMES[sys.platform]}-{ARCH_NAMES.get(arch, arch)}"
    extension = "zip" if sys.platform == "win32" else "tar.gz"
    output = dist / "release" / f"Bookpress-{target}-v{__version__}.{extension}"
    output.parent.mkdir(exist_ok=True)
    entry = dist / ENTRYPOINTS[sys.platform].split("/", 1)[0]
    notices = dist / "notices"
    checksum = output.with_name(output.name + ".sha256")
    with TemporaryDirectory(prefix=".bookpress-", dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        if extension == "zip":
            with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
                archive.write(entry, entry.name)
                for path in sorted(notices.rglob("*")):
                    if path.is_file():
                        archive.write(path, path.relative_to(dist))
        else:
            with tarfile.open(staged, "w:gz", compresslevel=6) as archive:
                archive.add(entry, arcname=entry.name)
                archive.add(notices, arcname=notices.name)
        with staged.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        staged_checksum = staged.with_name(checksum.name)
        staged_checksum.write_text(f"{digest}  {output.name}\n", encoding="ascii", newline="\n")
        staged.replace(output)
        staged_checksum.replace(checksum)
    return output


def main():
    if sys.platform not in ENTRYPOINTS or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Python 3.11+ on Windows, Linux or macOS.")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   cwd=ROOT, env=env, check=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "Bookpress.spec"], cwd=ROOT, check=True)
    entry = ROOT / "dist" / ENTRYPOINTS[sys.platform]
    subprocess.run([sys.executable, "scripts/smoke_executable.py", str(entry)],
                   cwd=ROOT, env=env, check=True)
    collect_release_notices()
    print(package_app())


if __name__ == "__main__":
    main()
