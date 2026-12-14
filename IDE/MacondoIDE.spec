# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:/proyectos/macondo/macondo/IDE/main.py'],
    pathex=['D:/proyectos/macondo/macondo/IDE'],
    binaries=[],
    datas=[('D:/proyectos/macondo/macondo/IDE/assets', 'assets'), ('D:/proyectos/macondo/macondo/tools/m8t', 'tools/m8t')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtPdf', 'PySide6.QtQml'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MacondoIDE',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['D:/proyectos/macondo/macondo/IDE/assets/macondo.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MacondoIDE',
)
