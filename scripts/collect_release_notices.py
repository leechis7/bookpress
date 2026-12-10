"""Collect licenses and build versions beside the standalone executable."""

from importlib.metadata import distribution
from pathlib import Path
import platform
import shutil
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = (
    "PyMuPDF", "PyQt6", "PyQt6-Qt6", "PyQt6-sip", "Pillow", "PyInstaller",
    "pyinstaller-hooks-contrib",
)


def main():
    output = ROOT / "dist" / "notices"
    output.mkdir(parents=True, exist_ok=True)
    for filename in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(ROOT / filename, output / filename)

    version = platform.python_version()
    dependencies = [platform.platform(), f"CPython {version}",
                    f"https://www.python.org/ftp/python/{version}/Python-{version}.tar.xz", ""]
    for package in PACKAGES:
        installed = distribution(package)
        dependencies.append(f"{installed.metadata['Name']}=={installed.version}")
        for member in installed.files or ():
            if member.name.lower().startswith(("license", "copying", "notice", "copyright")):
                target = output / "licenses" / package / member.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(installed.locate_file(member), target)

    installed_license = Path(sys.base_prefix) / "LICENSE.txt"
    python_license = output / "licenses" / "CPython-LICENSE.txt"
    python_license.parent.mkdir(parents=True, exist_ok=True)
    if installed_license.is_file():
        shutil.copyfile(installed_license, python_license)
    else:
        with urlopen(f"https://raw.githubusercontent.com/python/cpython/v{version}/LICENSE", timeout=30) as response:
            python_license.write_bytes(response.read())
    (output / "BUILD-VERSIONS.txt").write_text("\n".join(dependencies) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
