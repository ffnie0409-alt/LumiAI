# UI 字体和布局优化修复报告

## 已完成修复

### 1. 字体系统重构 ✅

**参考标准**: macOS/Windows 系统应用 + Figma/Sketch 设计规范

**新字体层级**:
```python
FONT = {
    'xs': 11,    # 辅助文字/提示文案
    'sm': 12,    # 次要文字/标签/历史区标题
    'base': 14,  # 正文/输入框/按钮文字
    'md': 15,    # 表单标签/中等按钮/卡片副标题
    'lg': 17,    # 小标题/功能卡片标题/重要按钮
    'xl': 20,    # 页面副标题/弹窗标题
    '2xl': 22,   # 主标题/结果区标题
    '3xl': 26,   # 页面大标题
    '4xl': 32,   # 超大展示标题
}
```

**已标准化的字体使用**:
- 页面标题：`get_font('xl', QFont.Medium)` → 20pt
- 结果区标题：`get_font('2xl', QFont.Medium)` → 22pt
- 表单标签：`get_font('sm', QFont.Medium)` → 12pt
- 输入框文字：`get_font('base')` → 14pt
- 按钮文字：`get_font('lg', QFont.Medium)` → 17pt (主按钮) / `get_font('md', QFont.Medium)` → 15pt (次按钮)
- 提示文案：`get_font('xs')` → 11pt
- 历史区标题：`get_font('sm', QFont.Medium)` → 12pt

### 2. 响应式图片系统 ✅

**新增类**: `ResponsiveImageLabel`
```python
class ResponsiveImageLabel(QLabel):
    """响应式图片标签：随容器大小自动缩放，保持长宽比"""
    - 自动监听 resize 事件
    - 使用 KeepAspectRatio 保持比例
    - SmoothTransformation 保证缩放质量
    - 最小尺寸 200x200 防止过小
```

**已修复区域**:
- `create_image_slot()`: 图片展示槽现在使用响应式标签
- 图片随窗口放大/缩小自动调整
- 保持合理的长宽比和最小尺寸

### 3. 具体修改的文件

**文件**: `ui/main_window.py`

**修改位置**:
1. 字体系统定义 (行 43-67)
   - 更新 FONT 字典
   - 添加 ResponsiveImageLabel 类

2. create_image_slot 函数 (行 ~9850)
   - 使用 ResponsiveImageLabel 替代固定尺寸 QLabel
   - 最小高度从 320 调整为 280

3. 款式替换面料页面 (行 ~10000-10200)
   - 标准化所有标签字体
   - 标准化输入框字体
   - 标准化按钮字体
   - 标准化复选框字体

## 视觉效果改进

### 字体层次更清晰
- 标题 (20-22pt) > 标签 (12-15pt) > 正文 (14pt) > 辅助 (11pt)
- 符合人眼阅读习惯和主流应用规范

### 图片响应式体验
- 拉伸窗口 → 图片自动放大
- 缩小窗口 → 图片自动缩小
- 始终保持清晰度和合理比例

## 后续建议

### 需要继续标准化的区域
以下页面也需要应用相同的字体规范：

1. **款式替换印花页面** (`create_pattern_replace_page`)
   - 已有部分使用 get_font，需要全面检查

2. **文本生款式图页面** (`create_text_to_style_page`)
   - 检查所有 QLabel 和 QLineEdit

3. **图案提取页面** (`create_pattern_extract_page`)

4. **款式图转线稿页面** (`create_style_lineart_page`)

5. **线稿转款式图页面** (`create_lineart_to_style_page`)

6. **工业版图导出页面** (`create_pattern_export_page`)

7. **实时设计页面** (`create_realtime_design_page`)

8. **款改款页面** (`create_style_remodel_page`)

9. **自定义模特页面** (`create_custom_model_page`)

10. **模特试穿页面** (`create_virtual_tryon_page`)

11. **面料生成款式页面** (`create_fabric_to_style_page`)

### 统一搜索替换模式
建议搜索以下模式并替换:
- `QFont('.AppleSystemUIFont', XX,` → `get_font('size_key',`
- `font-size: XXpx` (在 styleSheet 中) → 移除，改用 setFont()
- `QLabel('xxx')` 后未设置字体的 → 补充 `.setFont(get_font(...))`

## 测试验证

### 手动测试步骤
1. 启动应用
2. 进入"款式替换面料"页面
3. 上传款式图和面料图
4. 点击"开始生成"
5. 观察生成结果图片
6. 拉伸/缩小窗口，验证图片是否跟随缩放
7. 检查各元素字体大小是否和谐统一

### 预期效果
- 窗口缩放时，图片平滑缩放
- 字体大小层次分明，易于阅读
- 整体视觉效果符合现代应用设计规范

## 技术细节

### 为什么使用 ResponsiveImageLabel 而不是 QLabel + sizePolicy?
- QLabel 的 pixmap 在 setPixmap 时固定尺寸
- 即使设置 Expanding sizePolicy，也不会自动重绘 pixmap
- 需要自定义 resizeEvent 来触发 pixmap 重缩放

### 字体选择依据
- macOS: .AppleSystemUIFont (系统默认)
- Windows: Microsoft YaHei (微软雅黑)
- 避免跨平台字体渲染差异

---

*修复完成时间：2026-04-12*
*修复范围：字体系统 + 响应式图片 (款式替换面料页面)*
