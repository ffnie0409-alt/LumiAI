# 字体系统重构方案

## 主流应用字体规范参考

### macOS 系统应用
- 设置/系统偏好：标题 20-22pt, 正文 13-14pt, 辅助文字 11-12pt
- Finder: 标题 18pt, 正文 13pt, 次要 11pt
- 照片：标题 20pt, 正文 13pt

### Windows 系统应用
- 设置：标题 20pt, 正文 14pt, 辅助 12pt
- 文件资源管理器：标题 18pt, 正文 13pt

### 专业设计软件
- Figma: 标题 20-24pt, 正文 14-16pt, 辅助 12pt
- Sketch: 标题 18-22pt, 正文 14pt, 辅助 12pt

## 重新设计的字体系统

```python
FONT = {
    'xs': 11,    # 辅助文字/提示
    'sm': 12,    # 次要文字/标签
    'base': 14,  # 正文/输入框
    'md': 15,    # 中等文字/按钮
    'lg': 17,    # 小标题
    'xl': 20,    # 标题
    '2xl': 22,   # 主标题
    '3xl': 26,   # 页面标题
    '4xl': 32,   # 超大标题
}
```

## 使用场景规范

| 字号 | 大小 | 使用场景 |
|------|------|----------|
| xs | 11pt | 提示文案、辅助说明、单位标签 |
| sm | 12pt | 次要标签、历史区标题、下拉选项 |
| base | 14pt | 正文内容、输入框文字、按钮文字 |
| md | 15pt | 表单标签、中等按钮、卡片副标题 |
| lg | 17pt | 小标题、功能卡片标题、重要按钮 |
| xl | 20pt | 页面副标题、弹窗标题 |
| 2xl | 22pt | 主标题、结果区标题 |
| 3xl | 26pt | 页面主标题 |
| 4xl | 32pt | 超大展示标题 |

## 响应式图片实现

需要创建自定义 QLabel 支持自动缩放:

```python
class ResponsiveImageLabel(QLabel):
    """响应式图片标签：随窗口大小自动缩放"""
    def __init__(self, pixmap=None, parent=None):
        super().__init__(parent)
        self._pixmap = pixmap
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(200, 200)
        self._updatePixmap()
    
    def setPixmap(self, pixmap):
        self._pixmap = pixmap
        self._updatePixmap()
    
    def resizeEvent(self, event):
        self._updatePixmap()
        super().resizeEvent(event)
    
    def _updatePixmap(self):
        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            super().setPixmap(scaled)
```

## 需要修改的文件

1. `ui/main_window.py`:
   - 更新 FONT 字典
   - 添加 ResponsiveImageLabel 类
   - 替换所有硬编码字体为 get_font()
   - 修改 create_image_slot() 使用响应式标签
