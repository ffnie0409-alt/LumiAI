import os
import sys


def _truthy(name: str) -> bool:
    return (os.getenv(name, '') or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def is_windows() -> bool:
    # macOS 默认忽略 FORCE_WINDOWS_UI，避免误触发导致布局异常。
    # 仅在显式允许时（ALLOW_FORCE_WINDOWS_UI_ON_MAC=1）才接受强制开关。
    if sys.platform == 'darwin' and _truthy('FORCE_WINDOWS_UI') and not _truthy('ALLOW_FORCE_WINDOWS_UI_ON_MAC'):
        return False
    return sys.platform.startswith('win') or _truthy('FORCE_WINDOWS_UI')


def ui_tokens() -> dict:
    """
    UI 设计令牌 - 统一的设计系统变量
    包含：尺寸、间距、圆角、字重、颜色等
    """
    win = is_windows()
    
    # ========== 尺寸系统 ==========
    # 最小窗口尺寸 (UI-003)
    window_min_width = 1024
    window_min_height = 768
    
    # 按钮高度 (UI-004)
    button_h_standard = 56 if win else 48    # 标准按钮
    button_h_large = 64 if win else 56       # 重要按钮
    button_h_icon = 48                       # 图标按钮 (统一 48px)
    
    # 输入框高度 (UI-005)
    input_h = 48  # 统一 48px
    
    # 标签页高度
    tab_h = 48  # 统一 48px
    
    # 卡片尺寸
    card_min_w = 980 if win else 520
    card_max_w = 1180 if win else 560
    card_padding_h = 64 if win else 28
    card_padding_v = 54 if win else 24
    card_spacing = 36 if win else 16
    
    # ========== 间距系统 (UI-010) - 4px 基准 ==========
    spacing = {
        'xs': 4,    # 超小间距
        'sm': 8,    # 小间距
        'md': 12,   # 中等间距
        'lg': 16,   # 大间距
        'xl': 20,   # 超大间距
        '2xl': 24,  # 特大间距
        '3xl': 32,  # 巨大间距
        '4xl': 40,  # 超大间距
        '5xl': 48,  # 巨大间距
        '6xl': 64,  # 超大间距
    }
    
    # ========== 圆角系统 (UI-009) ==========
    radius = {
        'sm': 6,     # 小组件圆角
        'md': 8,     # 小按钮/输入框
        'lg': 12,    # 标准圆角 (默认)
        'xl': 16,    # 大圆角
        '2xl': 20,   # 超大圆角
        'full': 9999 # 完全圆形
    }
    
    # ========== 字重系统 (UI-008) ==========
    font_weight = {
        'light': 300,    # 细
        'regular': 400,  # 常规
        'medium': 500,   # 中等
        'semibold': 600, # 半粗
        'bold': 700,     # 粗体
        'extrabold': 800 # 特粗
    }
    
    # ========== 颜色系统 (UI-012) ==========
    colors = {
        # 主色调 - 紫色系
        'primary': '#6750A4',
        'primary_variant': '#4F378B',
        'primary_light': '#E8DEF8',
        'primary_lighter': '#F3EDF7',
        
        # 中性色 - 灰色系
        'neutral_0': '#FFFFFF',      # 纯白
        'neutral_50': '#FAFAFA',     # 超浅灰
        'neutral_100': '#F6F1FA',    # 浅灰
        'neutral_200': '#E0D7EA',    # 次浅灰
        'neutral_300': '#D9CCE8',    # 浅中灰
        'neutral_400': '#9CA3AF',    # 中灰
        'neutral_500': '#6B7280',    # 深中灰
        'neutral_600': '#4B5563',    # 深灰
        'neutral_700': '#374151',    # 更深灰
        'neutral_800': '#1F2937',    # 近黑灰
        'neutral_900': '#111827',    # 纯黑
        
        # 功能色
        'success': '#059669',        # 成功 - 绿色
        'success_light': '#D1FAE5',
        'warning': '#FF9500',        # 警告 - 橙色
        'warning_light': '#FEF3C7',
        'error': '#DC2626',          # 错误 - 红色
        'error_light': '#FEE2E2',
        'info': '#2563EB',           # 信息 - 蓝色
        'info_light': '#DBEAFE',
        
        # 背景色
        'background': '#FFFFFF',
        'background_alt': '#FAFAFA',
        'surface': '#FFFFFF',
        'overlay': 'rgba(0, 0, 0, 0.5)',
        
        # 边框色
        'border': '#E0D7EA',
        'border_light': '#F3EDF7',
        
        # 文字色
        'text_primary': '#1D1D1F',
        'text_secondary': '#4B5563',
        'text_tertiary': '#6B7280',
        'text_disabled': '#9CA3AF',
        'text_on_primary': '#FFFFFF',
    }
    
    # ========== 字体系统 ==========
    font_family = 'Microsoft YaHei' if win else '.AppleSystemUIFont'
    font_sizes = {
        'xs': 12,    # 辅助文字/提示
        'sm': 13,    # 次要文字/标签
        'base': 15,  # 正文/输入/按钮
        'md': 17,    # 表单标签/卡片副标题
        'lg': 19,    # 小标题/功能卡片
        'xl': 22,    # 页面副标题
        '2xl': 26,   # 主标题
        '3xl': 30,   # 页面大标题
        '4xl': 36,   # 超大展示标题
    }
    
    # ========== 侧边栏设置 (UI-002) ==========
    sidebar = {
        'width_collapsed': 88,    # 折叠状态宽度
        'width_expanded': 220,    # 展开状态宽度
        'button_h_collapsed': 68, # 折叠状态按钮高度
        'button_h_expanded': 100, # 展开状态按钮高度
    }
    
    # ========== 加载弹窗 (UI-007) ==========
    loading_dialog = {
        'min_width': 280,
        'min_height': 220,
        'max_width_ratio': 0.6,   # 最大宽度为窗口宽度的 60%
        'max_height_ratio': 0.5,  # 最大高度为窗口高度的 50%
    }
    
    return {
        'is_windows': win,
        'window_min_width': window_min_width,
        'window_min_height': window_min_height,
        'button_h_standard': button_h_standard,
        'button_h_large': button_h_large,
        'button_h_icon': button_h_icon,
        'input_h': input_h,
        'tab_h': tab_h,
        'card_min_w': card_min_w,
        'card_max_w': card_max_w,
        'card_padding_h': card_padding_h,
        'card_padding_v': card_padding_v,
        'card_spacing': card_spacing,
        'spacing': spacing,
        'radius': radius,
        'font_weight': font_weight,
        'colors': colors,
        'font_family': font_family,
        'font_sizes': font_sizes,
        'sidebar': sidebar,
        'loading_dialog': loading_dialog,
        # Legacy keys for backward compatibility
        'input_font': font_sizes['base'] + (1 if win else 0),
        'button_font': font_sizes['base'] + (3 if win else 0),
        'tab_font': font_sizes['base'] + (2 if win else 0),
        'field_label_font': font_sizes['md'],
        'field_label_weight': font_weight['medium'] if win else font_weight['regular'],
        'sub_tab_min_w': 170 if win else 132,
        'main_tab_min_w': 180 if win else 104,
        'mode_tab_spacing': 12 if win else 8,
    }
