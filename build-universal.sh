#!/bin/bash
# LumiAI Universal 打包脚本
# 自动打包 ARM64 + Intel 双架构版本

set -e

echo "🚀 开始打包 LumiAI Universal 版本..."

# 清理旧文件
rm -rf build dist

# 打包 ARM64 版本（M1/M2/M3）
echo "📦 打包 ARM64 版本..."
python3 -m PyInstaller --onefile --windowed --name="Lumi AI-ARM64" main.py

# 打包 Intel 版本（需要 Rosetta 2）
echo "📦 打包 Intel 版本..."
arch -x86_64 python3 -m PyInstaller --onefile --windowed --name="Lumi AI-Intel" main.py 2>/dev/null || {
    echo "⚠️  Intel 版本打包失败（需要 Intel Mac 或交叉编译环境）"
    echo "✅ 仅提供 ARM64 版本"
}

# 创建 DMG
echo "💿 创建 DMG 文件..."
# ... DMG 创建脚本

echo "✅ 打包完成！"
echo ""
echo "📦 输出文件："
ls -lh dist/
