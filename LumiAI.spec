# -*- mode: python ; coding: utf-8 -*-

import os

_data_files = [
    ('assets/wechat_qr.png', 'assets'),
]

# 打包时一并带上图标资源（供窗口图标与 EXE 图标加载）
if os.path.exists('assets/logo.ico'):
    _data_files.append(('assets/logo.ico', 'assets'))
if os.path.exists('assets/logo.png'):
    _data_files.append(('assets/logo.png', 'assets'))
if os.path.exists('website/images/logo.png'):
    _data_files.append(('website/images/logo.png', 'website/images'))

# Windows EXE 图标固定使用 assets/logo.ico（你已放置）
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
    target_arch='universal2',  # 支持 Intel 和 Apple Silicon
    icon=_app_icon,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Lumi AI',
)
app = BUNDLE(
    coll,
    name='Lumi AI.app',
    icon='assets/icons/lumi.png',
    bundle_identifier='cn.luminous.ai',
    info_plist={
        'CFBundleName': 'Lumi AI',
        'CFBundleDisplayName': 'Lumi AI',
        'CFBundleIdentifier': 'cn.luminous.ai',
        'CFBundleShortVersionString': '1.0.1',
        'CFBundleVersion': '1.0.1',
        'LSUIElement': False,
        'LSBackgroundOnly': False,
        'NSHighResolutionCapable': True,
        'NSPrincipalClass': 'NSApplication',
    },
)
