# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import subprocess
import sys

runtime_lib = Path(SPECPATH) / 'lib'
version_file = Path(SPECPATH) / 'build' / 'social-cropper-version-info.txt'
version_file.parent.mkdir(parents=True, exist_ok=True)
subprocess.check_call([sys.executable, str(Path(SPECPATH) / 'tools' / 'make_version_info.py'), str(version_file)])
runtime_dlls = [
    'cairo-2.dll', 'pixman-1-0.dll', 'libpng16.dll', 'zlib1.dll',
    'freetype-6.dll', 'fontconfig-1.dll', 'harfbuzz.dll',
    'harfbuzz-subset.dll', 'harfbuzz-gobject.dll', 'pango-1.0-0.dll',
    'pangowin32-1.0-0.dll', 'pangoft2-1.0-0.dll', 'pangocairo-1.0-0.dll',
    'gobject-2.0-0.dll', 'gmodule-2.0-0.dll', 'gthread-2.0-0.dll',
    'glib-2.0-0.dll', 'intl.dll', 'iconv.dll', 'libexpat.dll',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[(str(runtime_lib / name), '.') for name in runtime_dlls],
    datas=[('logos', 'logos')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='SocialCropper',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    version=str(version_file),
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
