# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys

root = Path(SPECPATH)
a = Analysis(
    [str(root / "packaging" / "entrypoint.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Bookpress", console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="Bookpress")
    app = BUNDLE(coll, name="Bookpress.app", bundle_identifier="io.github.leechis7.bookpress")
else:
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, [], name="Bookpress",
        debug=False, strip=False, upx=False,
        # Windows workers need standard output even when launched from the GUI.
        console=True, hide_console="hide-early" if sys.platform == "win32" else None,
    )
