# -*- mode: python ; coding: utf-8 -*-
# LumiAI Universal2 打包配置
# 支持：Intel (x86_64) + Apple Silicon (arm64)

import os
import sys
from PyInstaller.utils.osx import binary_to_target_arch

_data_files = [
    ('assets/wechat_qr.png', 'assets'),
]

# 打包图标和资源
if os.path.exists('assets/logo.ico'):
    _data_files.append(('assets/logo.ico', 'assets'))
if os.path.exists('assets/logo.png'):
    _data_files.append(('assets/logo.png', 'assets'))
if os.path.exists('website/images/logo.png'):
    _data_files.append(('website/images/logo.png', 'website/images'))

_app_icon = 'assets/logo.ico'

# 关键配置：指定目标架构为 universal2
# 这会让 PyInstaller 尝试打包双架构二进制文件
block_cipher = None

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=_data_files,
    hiddenimports=[
        'PIL._webp',
        'PIL._imaging',
        'numpy',
        'tkinter',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='Lumi AI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch='universal2',  # ⭐ 关键：universal2 架构
    codesign_identity=None,
    entitlements_file=None,
    # macOS SDK 版本（影响最低支持的 macOS 版本）
    osx_bundle_identifier='com.lumiai.app',
)

# COLLECT 配置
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
