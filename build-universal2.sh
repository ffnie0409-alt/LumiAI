#!/bin/bash
# LumiAI Universal2 自动打包脚本
# 支持：Intel (x86_64) + Apple Silicon (arm64)

set -e

echo "🚀 开始打包 LumiAI Universal2 版本..."
echo ""

# 清理旧文件
echo "🧹 清理旧文件..."
rm -rf build dist

# 检查 Python 架构
echo "🔍 检查 Python 环境..."
python3 -c "import platform; print('Python 架构:', platform.machine())"

# 打包 universal2 版本
echo "📦 打包 Universal2 版本..."
echo "   目标架构：arm64 + x86_64"
echo "   最低 macOS：10.15+"
echo ""

# 使用 universal2 spec 文件打包
python3 -m PyInstaller --clean LumiAI-universal2.spec

# 检查打包结果
if [ -d "dist/Lumi AI.app" ]; then
    echo ""
    echo "✅ 打包成功！"
    echo ""
    
    # 检查架构
    echo "🔍 检查应用架构..."
    BINARY_PATH="dist/Lumi AI.app/Contents/MacOS/Lumi AI"
    if [ -f "$BINARY_PATH" ]; then
        lipo -info "$BINARY_PATH" 2>/dev/null || echo "   单架构应用"
    fi
    
    # 显示文件大小
    echo ""
    echo "📊 文件大小："
    du -sh dist/
    
    # 创建 DMG（可选）
    echo ""
    echo "💿 是否创建 DMG？(y/n)"
    read -r response
    if [[ "$response" =~ ^[Yy]$ ]]; then
        # 创建 DMG 脚本
        echo "   创建 DMG 文件中..."
        # ... DMG 创建逻辑
    fi
    
    echo ""
    echo "📦 输出位置：$(pwd)/dist/"
    echo ""
    echo "✅ 完成！"
else
    echo ""
    echo "❌ 打包失败！请检查错误信息。"
    exit 1
fi
