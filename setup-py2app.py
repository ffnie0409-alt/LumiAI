"""
py2app setup script for LumiAI - No Icon Version
"""
from setuptools import setup

APP = ['main.py']
DATA_FILES = [
    'assets/wechat_qr.png',
    'assets/logo.png',
]
OPTIONS = {
    'argv_emulation': True,
    'arch': 'x86_64',  # 尝试打包 Intel 版本
    'plist': {
        'CFBundleName': 'Lumi AI',
        'CFBundleDisplayName': 'Lumi AI',
        'CFBundleIdentifier': 'com.lumiai.app',
        'CFBundleVersion': '1.0.0',
    },
}

setup(
    name='Lumi AI',
    app=APP,
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)
