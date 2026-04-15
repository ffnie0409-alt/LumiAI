#!/bin/bash
# LumiAI 智能启动脚本
# 自动检测 Mac 架构并启动对应版本

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 检测架构
ARCH=$(uname -m)

echo "🔍 检测 Mac 架构..."
echo "   当前架构：$ARCH"

if [ "$ARCH" = "arm64" ]; then
    echo "✅ Apple Silicon (M1/M2/M3) 检测到"
    echo "🚀 启动 ARM64 版本..."
    open "$SCRIPT_DIR/Lumi AI-ARM64.app"
elif [ "$ARCH" = "x86_64" ]; then
    echo "✅ Intel Mac 检测到"
    echo "🚀 启动 Intel 版本..."
    open "$SCRIPT_DIR/Lumi AI-Intel.app"
else
    echo "❌ 未知架构：$ARCH"
    echo "   请手动选择应用版本"
fi
