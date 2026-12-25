# -*- mode: python ; coding: utf-8 -*-
# Build on Windows:  pyinstaller HaulDeck-Tracker.spec
# One-file, windowed, amber-H icon, HaulDeck version info. No obfuscation.

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('logo.png', '.'), ('logo.ico', '.'), ('hauldeck.ico', '.'),
           ('scs-telemetry.dll', '.'),
           ('THIRD_PARTY_LICENSES.txt', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['requests'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='HaulDeck-Tracker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX off: fewer antivirus false positives
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # windowed
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='logo.ico',
    version='version_info.txt',
)
