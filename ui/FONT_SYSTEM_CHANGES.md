# UI 字体和布局优化报告

## 问题
1. **字体大小不合理** - 部分字号过小（10px, 11px），不符合主流应用规范
2. **图片不响应窗口缩放** - 功能页面生成的图片区图片大小无法随窗口放大而放大

## 解决方案

### 1. 重新设计字体系统

参考 macOS/Windows/专业设计软件的字体规范，重新设计了 FONT 系统：

**旧系统:**
```python
FONT = {
    'xs': 11,    # 太小，不符合可读性标准
    'sm': 12,
    'base': 14,  # 偏小
    'md': 15,
    'lg': 17,
    'xl': 20,
    '2xl': 22,
    '3xl': 26,
    '4xl': 32,
}
```

**新系统:**
```python
FONT = {
    'xs': 12,    # 最小安全字号 (≥12px)
    'sm': 13,    # 次要文字/标签
    'base': 15,  # 正文/输入框/按钮 (主流可读字号)
    'md': 17,    # 表单标签/卡片副标题
    'lg': 19,    # 小标题/功能卡片标题
    'xl': 22,    # 页面副标题/弹窗标题
    '2xl': 26,   # 主标题/结果区标题
    '3xl': 30,    # 页面大标题
    '4xl': 36,   # 超大展示标题
}
```

**设计原则:**
- 最小字号 ≥ 12px (符合无障碍设计标准)
- 正文字号 ≥ 15px (提升可读性)
- 标题层级清晰，比例和谐 (约 1.15-1.2 倍率递增)
- 参考 macOS Human Interface Guidelines 和 Windows Fluent Design

### 2. 统一字体应用

将硬编码的字体大小替换为 `get_font()` 函数调用：

**修复的硬编码位置:**
- `QFont('.AppleSystemUIFont', 11, ...)` → `get_font('xs', ...)`
- `QFont('.AppleSystemUIFont', 12, ...)` → `get_font('sm', ...)`
- `QFont('.AppleSystemUIFont', 13, ...)` → `get_font('sm', ...)`
- `QFont('.AppleSystemUIFont', 14, ...)` → `get_font('md', ...)`

**具体修复的组件:**
- 二维码提示文字
- 加载弹窗文字
- 生产图库货号/色号标签
- 质检状态标签
- 历史记录标题
- 表单标签 (面料描述、成分、克重、尺寸等)
- 生成数量和清晰度标签

### 3. 图片响应式布局

**DragDropUploadArea 改进:**
```python
# 添加图片标签引用
self._img_label = None

# 添加 resizeEvent 处理
def resizeEvent(self, event):
    """窗口大小改变时更新图片缩放"""
    if self._img_label and self.current_pixmap:
        self._img_label.setPixmap(self.current_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        ))
    super().resizeEvent(event)
```

**效果:**
- 上传区域的图片现在会随窗口大小自动缩放
- 保持长宽比，使用平滑变换
- 所有功能页面的上传区域都受益于此改进

### 4. 更新 design_tokens.py

同步更新了 `ui/design_tokens.py` 中的字体配置：
```python
'input_font': 16 if win else 15,    # base +1 for Windows
'button_font': 18 if win else 15,   # base +3 for Windows
'tab_font': 17 if win else 15,      # base +2 for Windows
'field_label_font': 17 if win else 15,  # md size
```

## 文件修改

1. `/Users/cengxinghao/Documents/trae_projects/ui/main_window.py`
   - 更新 FONT 字典定义
   - 替换硬编码字体大小为 `get_font()` 调用
   - 改进 DragDropUploadArea 的响应式行为

2. `/Users/cengxinghao/Documents/trae_projects/ui/design_tokens.py`
   - 更新字体配置以匹配新系统

## 测试建议

1. **字体测试:**
   - 检查所有页面的标题、正文、标签字号是否和谐
   - 确认最小字号不小于 12px
   - Windows 和 macOS 平台分别测试

2. **图片缩放测试:**
   - 在任意功能页面上传图片
   - 拖动窗口边缘改变窗口大小
   - 确认图片随窗口平滑缩放，保持长宽比

## 后续优化建议

1. 考虑为不同 DPI 屏幕添加缩放因子
2. 可以在 SOUL.md 或设计规范中记录字体使用指南
3. 定期审查新代码，确保使用 `get_font()` 而非硬编码

---
*优化完成时间：2026-04-12*
*优化范围：ui/main_window.py, ui/design_tokens.py*
