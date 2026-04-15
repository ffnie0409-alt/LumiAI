# -*- mode: python ; coding: utf-8 -*-

import os

_data_files = [
    ('assets/wechat_qr.png', 'assets'),
]

if os.path.exists('assets/logo.ico'):
    _data_files.append(('assets/logo.ico', 'assets'))
if os.path.exists('assets/logo.png'):
    _data_files.append(('assets/logo.png', 'assets'))
if os.path.exists('website/images/logo.png'):
    _data_files.append(('website/images/logo.png', 'website/images'))

_app_icon = 'assets/logo.ico'

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=_data_files,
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
    [],
    exclude_binaries=True,
    name='Lumi AI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch='universal2',
    icon=_app_icon,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Lumi AI',
)
