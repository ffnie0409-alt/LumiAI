# LumiAI

🎨 AI-Powered Fashion Design Tool for Mac

## 下载 / Download

### Apple Silicon (M1/M2/M3)
- **文件：** LumiAI-macOS-ARM64.dmg
- **大小：** 35MB
- **系统要求：** macOS 10.15+

### Intel Mac (2019 及更早)
- **文件：** LumiAI-macOS-Intel.dmg
- **大小：** 35MB
- **系统要求：** macOS 10.15+
- **状态：** 🚧 开发中（通过 GitHub Actions 自动构建）

## 功能特性

- ✨ AI 驱动的设计生成
- 🎨 实时预览
- 📤 一键导出
- 🌙 深色模式支持

## 开发

```bash
# 克隆仓库
git clone https://github.com/YOUR_USERNAME/LumiAI.git

# 安装依赖
pip3 install -r requirements.txt

# 运行
python3 main.py
```

## 构建

### ARM64 版本（M1/M2/M3）
```bash
python3 -m PyInstaller --onefile --windowed --name="Lumi AI" main.py
```

### Intel 版本
使用 GitHub Actions 自动构建（查看 `.github/workflows/build-macos.yml`）

## 许可证

MIT License
