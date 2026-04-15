# ============================================================
# ui/main_window.py - 普通用户主功能窗口
# 布局:左侧图标导航栏(88px)+ 右侧内容区
# 页面(QStackedWidget):
#   0 - 工作台(首页):功能卡片入口 + 最近生成
#   1 - 我的:用户信息 + 统计 + 历史生成
#   2 - 款式替换面料:上传款式图+面料图 → AI 生成
#   3 - 款式替换印花:上传款式图+印花图 → AI 生成
#   4 - 生产图库:管理已加入图库的款式
# 核心组件:
#   SpinnerWidget       - 自定义旋转动画(QPainter 绘制)
#   LoadingDialog       - 生成中的加载弹窗
#   GenerateWorker      - QThread 后台 AI 生成任务
#   DragDropUploadArea  - 支持点击/拖拽上传的图片区域
#   ImageViewerDialog   - 图片全屏查看器(支持滚轮缩放)
#   CompactSidebarButton- 侧边栏图标+文字按钮
#   FeatureCard         - 首页功能入口卡片
# ============================================================

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QStackedWidget, QScrollArea,
                             QFileDialog, QLineEdit, QComboBox, QSpinBox,
                             QGroupBox, QMessageBox, QProgressBar, QFrame,
                             QGridLayout, QSizePolicy, QButtonGroup, QFormLayout, QDialog, QMenu, QAction, QGraphicsScene, QGraphicsView, QGraphicsPixmapItem, QListWidget, QListWidgetItem, QListView, QAbstractItemView, QRadioButton, QSlider, QCheckBox, QApplication, QInputDialog, QTextEdit, QColorDialog)
from .responsive_image_label import ResponsiveImageLabel
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize, QMimeData, QUrl, QTimer, QPoint, QPointF, QRect, QRectF
from PyQt5.QtGui import QFont, QColor, QPalette, QIcon, QPixmap, QWheelEvent, QDragEnterEvent, QDropEvent, QMouseEvent, QMovie, QPainter, QImage, QPen, QCursor, QPainterPath, QDesktopServices
import os
import sys
import json
import hashlib
import webbrowser
import subprocess
import re

from pattern_engine_mvp import run_pipeline, BodySpec, SIZE_ORDER
from realtime import PROFILES, detect_hardware_profile, ScreenRegionCapture, RealtimePreprocessor, LocalRealtimeEngine



# ========== 统一字体系统 (参考 macOS/Windows/设计软件规范) ==========
# 设计原则:最小字号≥12px,正文≥15px,标题层级清晰,比例和谐
# xs=12:辅助提示/注释 | sm=13:次要标签/说明 | base=15:正文/输入/按钮
# md=17:表单标签/卡片副标题 | lg=19:小标题/功能卡片 | xl=22:页面副标题
# 2xl=26:主标题/结果区 | 3xl=30:页面大标题 | 4xl=36:超大展示标题
FONT = {
    'xs': 12,    # 辅助文字/提示文案 (最小安全字号)
    'sm': 13,    # 次要文字/标签/说明
    'base': 15,  # 正文/输入框/按钮文字 (主流可读字号)
    'md': 17,    # 表单标签/中等按钮/卡片副标题
    'lg': 19,    # 小标题/功能卡片标题/重要按钮
    'xl': 22,    # 页面副标题/弹窗标题
    '2xl': 26,   # 主标题/结果区标题
    '3xl': 30,   # 页面大标题
    '4xl': 36,   # 超大展示标题
}

FONT_FAMILY = 'Microsoft YaHei' if sys.platform.startswith('win') else '.AppleSystemUIFont'

def get_font(size_key, weight=QFont.Normal):
    """获取统一字体 (参考主流应用规范)"""
    size = FONT.get(size_key, FONT['base'])
    return QFont(FONT_FAMILY, size, weight)


class ResponsiveImageLabel(QLabel):
    """响应式图片标签:随容器大小自动缩放,保持长宽比,限制最小最大尺寸"""
    def __init__(self, pixmap=None, parent=None, min_size=200, max_size=800):
        super().__init__(parent)
        self._pixmap = pixmap
        self._min_size = min_size
        self._max_size = max_size
        self._aspect_ratio = 1.0

        if pixmap and not pixmap.isNull():
            self._aspect_ratio = pixmap.width() / pixmap.height() if pixmap.height() != 0 else 1.0

        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(min_size, min_size)
        self._updatePixmap()

    def setPixmap(self, pixmap):
        self._pixmap = pixmap
        if pixmap and not pixmap.isNull():
            self._aspect_ratio = pixmap.width() / pixmap.height() if pixmap.height() != 0 else 1.0
        self._updatePixmap()

    def resizeEvent(self, event):
        self._updatePixmap()
        super().resizeEvent(event)

    def _updatePixmap(self):
        if self._pixmap and not self._pixmap.isNull():
            # 根据当前可用空间计算合适的尺寸
            available_size = self.size()

            # 计算考虑最大最小限制的缩放尺寸
            desired_width = min(available_size.width(), self._max_size)
            desired_height = min(available_size.height(), self._max_size)

            # 确保不小于最小尺寸
            desired_width = max(desired_width, self._min_size)
            desired_height = max(desired_height, self._min_size)

            # 根据原始图片的宽高比调整尺寸
            scaled_size = self._calculate_scaled_size(
                self._pixmap.size(),
                QSize(desired_width, desired_height),
                self._min_size,
                self._max_size
            )

            if scaled_size.width() > 0 and scaled_size.height() > 0:
                scaled = self._pixmap.scaled(
                    scaled_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
                super().setPixmap(scaled)

    def _calculate_scaled_size(self, original_size, available_size, min_size, max_size):
        """计算合适的缩放尺寸,保持原始宽高比"""
        orig_width = original_size.width()
        orig_height = original_size.height()
        avail_width = available_size.width()
        avail_height = available_size.height()

        if orig_width <= 0 or orig_height <= 0:
            return QSize(min_size, min_size)

        # 计算缩放比例
        width_ratio = avail_width / orig_width
        height_ratio = avail_height / orig_height
        scale_ratio = min(width_ratio, height_ratio)

        # 计算目标尺寸
        target_width = int(orig_width * scale_ratio)
        target_height = int(orig_height * scale_ratio)

        # 应用最小和最大限制
        target_width = max(min_size, min(target_width, max_size))
        target_height = max(min_size, min(target_height, max_size))

        # 确保宽高比正确(再次调整以保持原始比例)
        if orig_width > orig_height:
            target_height = int(target_width / (orig_width / orig_height))
        elif orig_height > orig_width:
            target_width = int(target_height * (orig_width / orig_height))

        # 最终验证尺寸限制
        target_width = max(min_size, min(target_width, max_size))
        target_height = max(min_size, min(target_height, max_size))

        return QSize(target_width, target_height)
# ====================================


class SpinnerWidget(QWidget):
    """自定义转圈动画控件,用 QPainter 绘制平滑旋转的圆弧"""
    def __init__(self, parent=None, size=64, color='#6750A4'):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._angle = 0          # 当前旋转角度
        self._color = color      # 圆弧颜色
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._rotate)
        self._timer.start(16)    # 约60fps,转圈流畅

    def _rotate(self):
        # 每帧旋转6度
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, event):
        from PyQt5.QtGui import QPainter, QPen, QColor
        from PyQt5.QtCore import QRectF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)  # 开启抗锯齿,圆弧更平滑

        size = self.width()
        pen_width = max(5, size // 10)
        margin = pen_width // 2 + 2
        rect = QRectF(margin, margin, size - margin * 2, size - margin * 2)

        # 绘制灰色背景圆圈
        bg_pen = QPen(QColor('#E0D7EA'), pen_width)
        bg_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(bg_pen)
        painter.drawEllipse(rect)

        # 绘制蓝色旋转弧线(270度弧,留30度缺口)
        arc_pen = QPen(QColor(self._color), pen_width)
        arc_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(arc_pen)
        # Qt 角度单位是 1/16 度,起始角从顶部(90度)开始旋转
        start_angle = (90 - self._angle) * 16
        span_angle = -270 * 16  # 顺时针270度弧
        painter.drawArc(rect, start_angle, span_angle)
        painter.end()

    def stop(self):
        """停止动画"""
        self._timer.stop()


class LoadingDialog(QDialog):
    """生成中的加载弹窗 - UI-007: 响应式尺寸,根据窗口大小动态调整"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('正在生成')
        self.setModal(True)
        # UI-007: 响应式加载弹窗,根据父窗口尺寸动态调整
        self._setup_responsive_size()
        # 无边框 + 圆角背景
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)  # 背景透明,配合圆角
        self.setStyleSheet("""
            QDialog {
                background-color: transparent;
            }
        """)

        # 外层容器(实现圆角白色卡片 + 阴影效果)
        container = QWidget(self)
        container.setGeometry(10, 10, self._content_width, self._content_height)
        container.setStyleSheet("""
            QWidget {
                background-color: white;
                border-radius: 20px;
            }
        """)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignCenter)

        # 转圈动画控件
        self._spinner = SpinnerWidget(size=56)
        spinner_row = QHBoxLayout()
        spinner_row.addStretch()
        spinner_row.addWidget(self._spinner)
        spinner_row.addStretch()
        layout.addLayout(spinner_row)

        # 主提示文字
        loading_label = QLabel('正在生成中...')
        loading_label.setAlignment(Qt.AlignCenter)
        loading_label.setFont(get_font('md', QFont.Medium))
        loading_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(loading_label)

        # 副提示文字
        hint_label = QLabel('AI 正在处理,请耐心等待')
        hint_label.setFont(get_font('sm'))
        hint_label.setAlignment(Qt.AlignCenter)
        hint_label.setStyleSheet('color: #5F5F5F;')
        layout.addWidget(hint_label)

    def _setup_responsive_size(self):
        """根据父窗口设置响应式尺寸"""
        # 最小尺寸保护
        min_w, min_h = 280, 220

        if self.parent() and hasattr(self.parent(), 'width'):
            parent_w = self.parent().width()
            parent_h = self.parent().height()
            if parent_w > 0 and parent_h > 0:
                # 根据父窗口比例计算 (最大 60% 宽度,50% 高度)
                target_w = int(min(parent_w * 0.6, 400))
                target_h = int(min(parent_h * 0.5, 300))
                # 确保不小于最小尺寸
                target_w = max(min_w, target_w)
                target_h = max(min_h, target_h)
            else:
                target_w, target_h = min_w, min_h
        else:
            target_w, target_h = min_w, min_h

        self._content_width = target_w
        self._content_height = target_h
        self.setFixedSize(target_w + 20, target_h + 20)  # 加上边距

    def closeEvent(self, event):
        # 关闭时停止转圈动画,释放资源
        self._spinner.stop()
        super().closeEvent(event)


class FeedbackContactDialog(QDialog):
    """内测反馈与联系弹窗:显示方案A文案 + 微信二维码。"""
    def __init__(self, parent=None, qr_path=''):
        super().__init__(parent)
        self.setWindowTitle('反馈建议')
        is_win = sys.platform.startswith('win')
        self.setFixedSize(560, 700) if is_win else self.setFixedSize(460, 560)
        self.setStyleSheet('background-color: #F6F1FA;')

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel('Lumi AI 目前处于内测优化阶段')
        title.setWordWrap(True)
        title.setFont(get_font('2xl', QFont.Medium))
        title.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(title)

        desc = QLabel('我们正在持续打磨产品体验。如果你有功能诉求、使用建议或行业场景需求,欢迎扫码联系,我们会优先评估并快速迭代。')
        desc.setWordWrap(True)
        desc.setFont(get_font('base'))
        desc.setStyleSheet('color: #4B5563; line-height: 1.6;')
        layout.addWidget(desc)

        card = QFrame()
        card.setStyleSheet('QFrame{background:white;border:none;border-radius:14px;}')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(10)

        qr_label = QLabel()
        qr_label.setAlignment(Qt.AlignCenter)
        qr_px = QPixmap(qr_path) if qr_path and os.path.exists(qr_path) else QPixmap()
        qr_size = 300 if sys.platform.startswith('win') else 240
        if not qr_px.isNull():
            qr_label.setPixmap(qr_px.scaled(qr_size, qr_size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            qr_hint = QLabel('微信扫码联系(微信号:zxh_sc)')
            qr_hint.setAlignment(Qt.AlignCenter)
            qr_hint.setFont(get_font('sm', QFont.Medium))
            qr_hint.setStyleSheet('color:#1D1D1F;')
        else:
            qr_label.setText('未找到微信二维码图片')
            qr_label.setFont(get_font('sm'))
            qr_label.setStyleSheet('color:#B3261E; padding: 36px 0;')
            qr_hint = QLabel('请将二维码放到 assets/wechat_qr.png 或 website/wechat_qr.png')
            qr_hint.setAlignment(Qt.AlignCenter)
            qr_hint.setWordWrap(True)
            qr_hint.setFont(get_font('xs'))
            qr_hint.setStyleSheet('color:#5F5F5F;')

        card_layout.addWidget(qr_label)
        card_layout.addWidget(qr_hint)
        layout.addWidget(card)

        layout.addStretch()

        close_btn = QPushButton('我知道了')
        close_btn.setFixedHeight(48)  # UI-004
        close_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:12px;font-size:14px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class GenerateWorker(QThread):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)
    progress = pyqtSignal(int)

    def __init__(self, ai_model, style_image, fabric_image, fabric_info, num_images=1):
        super().__init__()
        self.ai_model = ai_model
        self.style_image = style_image
        self.fabric_image = fabric_image
        self.fabric_info = fabric_info
        self.num_images = num_images
        self.print_replace_mode = False

    def run(self):
        try:
            image_paths = []
            for i in range(self.num_images):
                self.progress.emit(i + 1)
                print(f"调试: 正在生成第 {i + 1}/{self.num_images} 张图片...")

                if self.print_replace_mode:
                    info = self.fabric_info if isinstance(self.fabric_info, dict) else {}
                    quality = str(info.get('quality', '2k') or '2k')
                    print_size = str(info.get('print_size', '') or '').strip()
                    if not print_size:
                        pw = info.get('print_width', 0)
                        ph = info.get('print_height', 0)
                        if pw and ph:
                            print_size = f'{pw}cm × {ph}cm'
                        elif pw:
                            print_size = f'{pw}cm'
                        else:
                            print_size = '未提供'
                    material_info = info.get('material_info', {
                        'name': str(info.get('material', '') or ''),
                        'composition': str(info.get('composition', '') or ''),
                        'weight': str(info.get('weight', '') or ''),
                    })
                    result = self.ai_model.print_replace(
                        self.style_image,
                        self.fabric_image,
                        print_size,
                        1,
                        quality,
                        material_info
                    )
                else:
                    info = self.fabric_info if isinstance(self.fabric_info, dict) else {}
                    quality = str(info.get('quality', '2k') or '2k')
                    result = self.ai_model.fabric_replace(
                        self.style_image,
                        self.fabric_image,
                        self.fabric_info,
                        1,
                        quality=quality
                    )

                image_paths.extend(result)
                print(f"调试: 第 {i + 1} 张图片返回数量={len(result)}")

            print(f"调试: 总共生成 {len(image_paths)} 张图片")
            self.finished.emit(image_paths)
        except Exception as e:
            print(f"调试: 生成失败: {e}")
            import traceback
            print(f"调试: 堆栈追踪: {traceback.format_exc()}")
            self.error.emit(str(e))


class DragDropUploadArea(QFrame):
    """支持响应式缩放的拖拽上传区域"""
    image_changed = pyqtSignal(QPixmap)

    def __init__(self, hint_text, parent=None, save_dir=None):
        super().__init__(parent)
        self.hint_text = hint_text
        self.hint_size_adjust = 0
        self.current_pixmap = None
        self.current_image_path = None
        self.save_dir = save_dir
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QFrame {
                background-color: #FAFAFA;
                border-radius: 12px;
            }
        """)

        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(self.layout)
        self._img_label = None  # 保存图片标签引用以便更新

        self.show_hint()

    def show_hint(self):
        for i in reversed(range(self.layout.count())):
            item = self.layout.itemAt(i)
            if item:
                widget = item.widget()
                if widget:
                    widget.deleteLater()

        hint = QLabel(self.hint_text)
        # UI-008: 统一使用 13px 基础字号，保证上传提示词可读性
        base_size = 13
        hint_size = base_size + int(getattr(self, 'hint_size_adjust', 0) or 0)
        hint.setFont(QFont('Microsoft YaHei' if sys.platform.startswith('win') else '.AppleSystemUIFont', hint_size))
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet('color: #5F5F5F;')

        self.layout.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(hint, 0, Qt.AlignCenter)

    def show_image(self, pixmap, image_path=None, skip_save=False, skip_signal=False):
        for i in reversed(range(self.layout.count())):
            item = self.layout.itemAt(i)
            if item:
                widget = item.widget()
                if widget:
                    widget.deleteLater()

        self._img_label = QLabel()
        self._img_label.setPixmap(pixmap.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self._img_label.setAlignment(Qt.AlignCenter)

        self.layout.addWidget(self._img_label)
        self.current_pixmap = pixmap

        saved_path = image_path
        if self.save_dir and image_path and not skip_save:
            try:
                os.makedirs(self.save_dir, exist_ok=True)
                import uuid
                ext = os.path.splitext(image_path)[1] or '.png'
                saved_filename = f"{uuid.uuid4()}{ext}"
                saved_path = os.path.join(self.save_dir, saved_filename)
                pixmap.save(saved_path)
            except Exception as e:
                print(f"保存图片失败: {e}")
                saved_path = image_path

        self.current_image_path = saved_path
        if not skip_signal:
            self.image_changed.emit(pixmap)

    def resizeEvent(self, event):
        """窗口大小改变时更新图片缩放"""
        if self._img_label and self.current_pixmap and not self.current_pixmap.isNull():
            self._img_label.setPixmap(self.current_pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        super().resizeEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        # 只响应左键点击打开文件选择,忽略右键等其他按键
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self, '选择图片', '', '图片文件 (*.png *.jpg *.jpeg *.bmp *.gif)'
        )
        if file_path:
            pixmap = QPixmap(file_path)
            if not pixmap.isNull():
                self.show_image(pixmap, file_path)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if urls:
                file_path = urls[0].toLocalFile()
                pixmap = QPixmap(file_path)
                if not pixmap.isNull():
                    self.show_image(pixmap, file_path)
                    event.acceptProposedAction()
                    return
        event.ignore()


class MaskPaintArea(QFrame):
    """局部提取涂抹区:在底图上用可调笔刷绘制白色掩码。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(260)
        self.setStyleSheet('QFrame{background:#FAFAFA;border-radius:10px;border:1px solid #E0D7EA;}')
        self.setMouseTracking(True)
        self._pixmap = None
        self._mask = None
        self._drawing = False
        self._brush_size = 24
        self._last_point = QPoint()
        self._hover_pos = None

    def set_base_pixmap(self, pixmap):
        self._pixmap = pixmap
        if pixmap and not pixmap.isNull():
            self._mask = QImage(pixmap.size(), QImage.Format_Grayscale8)
            self._mask.fill(0)
        else:
            self._mask = None
        self.update()

    def set_brush_size(self, size):
        self._brush_size = max(2, int(size))

    def clear_mask(self):
        if self._mask is not None:
            self._mask.fill(0)
            self.update()

    def has_mask(self):
        if self._mask is None or self._mask.isNull():
            return False
        try:
            ptr = self._mask.bits()
            ptr.setsize(self._mask.byteCount())
            data = bytes(ptr)
            return any(v > 0 for v in data)
        except Exception:
            return True

    def export_mask_to_file(self, file_path):
        if self._mask is None:
            return None
        try:
            self._mask.save(file_path, 'PNG')
            return file_path
        except Exception:
            return None

    def _widget_to_image_point(self, pt):
        if not self._pixmap or self._pixmap.isNull():
            return QPoint(-1, -1)
        w, h = self.width(), self.height()
        pw, ph = self._pixmap.width(), self._pixmap.height()
        scale = min(w / pw, h / ph)
        draw_w, draw_h = int(pw * scale), int(ph * scale)
        ox, oy = (w - draw_w) // 2, (h - draw_h) // 2
        if pt.x() < ox or pt.y() < oy or pt.x() > ox + draw_w or pt.y() > oy + draw_h:
            return QPoint(-1, -1)
        rx = (pt.x() - ox) / max(1, draw_w)
        ry = (pt.y() - oy) / max(1, draw_h)
        return QPoint(int(rx * pw), int(ry * ph))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._mask is not None:
            ip = self._widget_to_image_point(event.pos())
            if ip.x() >= 0:
                self._drawing = True
                self._last_point = ip
                self._draw_line(ip, ip)

    def mouseMoveEvent(self, event):
        self._hover_pos = event.pos()
        if self._drawing and self._mask is not None:
            ip = self._widget_to_image_point(event.pos())
            if ip.x() >= 0:
                self._draw_line(self._last_point, ip)
                self._last_point = ip
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drawing = False

    def leaveEvent(self, event):
        self._hover_pos = None
        self.update()
        super().leaveEvent(event)

    def _draw_line(self, p1, p2):
        painter = QPainter(self._mask)
        pen = QPen(QColor(255, 255, 255), self._brush_size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(p1, p2)
        painter.end()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._pixmap and not self._pixmap.isNull():
            draw_px = self._pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x = (self.width() - draw_px.width()) // 2
            y = (self.height() - draw_px.height()) // 2
            painter.drawPixmap(x, y, draw_px)
            if self._mask is not None:
                mask_px = QPixmap.fromImage(self._mask).scaled(draw_px.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                painter.setOpacity(0.35)
                painter.drawPixmap(x, y, mask_px)
                painter.setOpacity(1.0)

            if self._hover_pos is not None:
                hp = self._hover_pos
                ip = self._widget_to_image_point(hp)
                if ip.x() >= 0:
                    zoom_size = 120
                    src_r = max(16, int(self._brush_size * 1.4))
                    sx = max(0, min(self._pixmap.width() - src_r * 2, ip.x() - src_r))
                    sy = max(0, min(self._pixmap.height() - src_r * 2, ip.y() - src_r))
                    src_rect = QRect(sx, sy, src_r * 2, src_r * 2)
                    lens_img = self._pixmap.copy(src_rect).scaled(zoom_size, zoom_size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                    lens_mask = None
                    if self._mask is not None:
                        lens_mask = QPixmap.fromImage(self._mask.copy(src_rect)).scaled(zoom_size, zoom_size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)

                    lens_x = hp.x() + 20
                    lens_y = hp.y() - zoom_size - 20
                    if lens_x + zoom_size > self.width() - 8:
                        lens_x = hp.x() - zoom_size - 20
                    if lens_y < 8:
                        lens_y = hp.y() + 20
                    lens_rect = QRect(lens_x, lens_y, zoom_size, zoom_size)

                    path = QPainterPath()
                    path.addRoundedRect(QRectF(lens_rect), 10, 10)
                    painter.setClipPath(path)
                    painter.drawPixmap(lens_rect, lens_img)
                    if lens_mask is not None:
                        painter.setOpacity(0.45)
                        painter.drawPixmap(lens_rect, lens_mask)
                        painter.setOpacity(1.0)
                    painter.setClipping(False)
                    painter.setPen(QPen(QColor('#3478C9'), 2))
                    painter.drawRoundedRect(lens_rect, 10, 10)

                painter.setPen(QPen(QColor('#34C759'), 2))
                painter.setBrush(Qt.NoBrush)
                r = max(3, int(self._brush_size / 2))
                painter.drawEllipse(hp, r, r)
        else:
            painter.setPen(QColor('#C7C7CC'))
            painter.drawText(self.rect(), Qt.AlignCenter, '请先上传图片')


def _attach_drag(slot):
    """
    给任意携带 current_image_path / current_pixmap 的 QFrame 槽加上拖拽能力。
    策略:按下时只记录位置;移动超过阈值 -> 发起 QDrag(不打开查看器);
    释放时若未拖拽 -> 执行原始点击逻辑(放大查看 / 右键菜单)。
    """
    import os as _os
    from PyQt5.QtGui import QDrag
    from PyQt5.QtCore import QMimeData, QUrl
    from PyQt5.QtWidgets import QApplication as _QApp

    _orig_press   = slot.mousePressEvent
    _orig_release = getattr(slot, 'mouseReleaseEvent', None)
    _state = {'pos': None, 'dragged': False, 'btn': None}

    def _press(event):
        _state['pos']     = event.pos()
        _state['dragged'] = False
        _state['btn']     = event.button()
        # 不调用原始 press,等 release 确认

    def _move(event):
        if not (event.buttons() & Qt.LeftButton):
            return
        if _state['pos'] is None or _state['dragged']:
            return
        if (event.pos() - _state['pos']).manhattanLength() < _QApp.startDragDistance():
            return
        img_path = getattr(slot, 'current_image_path', None)
        if not img_path or not _os.path.exists(img_path):
            return
        _state['dragged'] = True
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(img_path)])
        drag = QDrag(slot)
        drag.setMimeData(mime)
        px = getattr(slot, 'current_pixmap', None)
        if px and not px.isNull():
            drag.setPixmap(px.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            drag.setHotSpot(px.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation).rect().center())
        drag.exec_(Qt.CopyAction)

    def _release(event):
        if not _state['dragged']:
            # 没有发起拖拽 -> 触发原始点击逻辑
            _orig_press(event)
        _state['pos']     = None
        _state['dragged'] = False

    slot.mousePressEvent   = _press
    slot.mouseMoveEvent    = _move
    slot.mouseReleaseEvent = _release


class ImageViewerDialog(QDialog):
    def __init__(self, pixmap=None, parent=None, image_path=None):
        super().__init__(parent)
        self.setWindowTitle('查看图片')
        self.setMinimumSize(800, 600)
        self.setStyleSheet('background-color: #1D1D1F;')

        # 优先从磁盘读取原图,避免历史区缩略图被放大后发糊
        use_pixmap = QPixmap()
        if image_path and os.path.exists(image_path):
            use_pixmap = QPixmap(image_path)
        if use_pixmap.isNull() and isinstance(pixmap, QPixmap):
            use_pixmap = pixmap

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QFrame()
        toolbar.setFixedHeight(48)  # UI-005
        toolbar.setStyleSheet('QFrame{background:#2A2A2C;border-bottom:1px solid #3A3A3C;}')
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(12, 6, 12, 6)

        fit_btn = QPushButton('适应窗口')
        fit_btn.setFixedHeight(48)  # UI-004  # UI-004 图标按钮
        fit_btn.setStyleSheet('QPushButton{background:#3A3A3C;color:#FFFFFF;border:none;border-radius:8px;padding:0 12px;}QPushButton:hover{background:#4A4A4C;}')
        zoom100_btn = QPushButton('100%')
        zoom100_btn.setFixedHeight(48)  # UI-004  # UI-004 图标按钮
        zoom100_btn.setStyleSheet('QPushButton{background:#3A3A3C;color:#FFFFFF;border:none;border-radius:8px;padding:0 12px;}QPushButton:hover{background:#4A4A4C;}')
        self.zoom_label = QLabel('缩放:100%')
        self.zoom_label.setStyleSheet('color:#C7C7CC;font-size:12px;')
        tb_layout.addWidget(fit_btn)
        tb_layout.addWidget(zoom100_btn)
        tb_layout.addStretch()
        tb_layout.addWidget(self.zoom_label)
        layout.addWidget(toolbar)

        self.scene = QGraphicsScene()
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.view.setBackgroundBrush(QColor('#1D1D1F'))
        self.view.setFrameShape(QFrame.NoFrame)

        self.pixmap_item = QGraphicsPixmapItem(use_pixmap)
        self.scene.addItem(self.pixmap_item)

        self.scale_factor = 1.0
        self.fit_to_window()

        fit_btn.clicked.connect(self.fit_to_window)
        zoom100_btn.clicked.connect(self.zoom_to_100)

        layout.addWidget(self.view)
        self.setLayout(layout)

    def wheelEvent(self, event: QWheelEvent):
        zoom_in = event.angleDelta().y() > 0
        factor = 1.2 if zoom_in else 0.8
        self.scale(factor)

    def scale(self, factor):
        self.scale_factor *= factor
        self.view.scale(factor, factor)
        if hasattr(self, 'zoom_label'):
            self.zoom_label.setText(f'缩放:{int(self.scale_factor * 100)}%')

    def zoom_to_100(self):
        self.view.resetTransform()
        self.scale_factor = 1.0
        if hasattr(self, 'zoom_label'):
            self.zoom_label.setText('缩放:100%')

    def fit_to_window(self):
        self.view.fitInView(self.pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
        self.scale_factor = 1.0
        if hasattr(self, 'zoom_label'):
            self.zoom_label.setText('缩放:适应窗口')


# 公共滚动条样式,避免在多处重复粘贴
SCROLLBAR_STYLE = """
    QScrollBar:vertical {
        border: none;
        background-color: #F6F1FA;
        width: 8px;
        border-radius: 4px;
    }
    QScrollBar::handle:vertical {
        background-color: #D1D1D6;
        min-height: 40px;
        border-radius: 4px;
    }
    QScrollBar::handle:vertical:hover {
        background-color: #5F5F5F;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: none;
    }
"""

H_SCROLLBAR_STYLE = """
    QScrollBar:horizontal {
        border: none;
        background-color: #F6F1FA;
        height: 8px;
        border-radius: 4px;
    }
    QScrollBar::handle:horizontal {
        background-color: #C7C7CC;
        min-width: 40px;
        border-radius: 4px;
    }
    QScrollBar::handle:horizontal:hover {
        background-color: #5F5F5F;
    }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
        width: 0px;
    }
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
        background: none;
    }
"""


class LineIcon(QWidget):
    def __init__(self, icon_name, size=22, color='#6750A4', parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.icon_size = size
        self.color = QColor(color)
        self.setFixedSize(size + 6, size + 6)

    def setColor(self, color):
        self.color = QColor(color)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # 以 24 为基准图标坐标系,按 icon_size 等比例放大/缩小内部图案
        base = 24.0
        scale = float(self.icon_size) / base
        p.translate(3, 3)
        p.scale(scale, scale)

        pen = QPen(self.color, 1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        x, y, s = 0.0, 0.0, base

        if self.icon_name == 'home':
            p.drawLine(QPointF(x + 2, y + 10), QPointF(x + s / 2, y + 3))
            p.drawLine(QPointF(x + s / 2, y + 3), QPointF(x + s - 2, y + 10))
            p.drawRoundedRect(QRectF(x + 5, y + 10, s - 10, s - 9), 3, 3)
        elif self.icon_name == 'library':
            p.drawRoundedRect(QRectF(x + 3, y + 4, s - 6, s - 8), 4, 4)
            p.drawLine(QPointF(x + 7, y + 9), QPointF(x + s - 7, y + 9))
            p.drawLine(QPointF(x + 7, y + 14), QPointF(x + s - 7, y + 14))
        elif self.icon_name == 'my':
            p.drawEllipse(QRectF(x + 7, y + 4, 8, 8))
            p.drawRoundedRect(QRectF(x + 5, y + 14, 12, 7), 3, 3)
        elif self.icon_name == 'pattern_library':
            p.drawEllipse(QRectF(x + 6, y + 6, 10, 10))
            p.drawLine(QPointF(x + 11, y + 2), QPointF(x + 11, y + 20))
            p.drawLine(QPointF(x + 2, y + 11), QPointF(x + 20, y + 11))
        elif self.icon_name == 'fabric_replace':
            p.drawRoundedRect(QRectF(x + 4, y + 5, 14, 12), 4, 4)
            p.drawLine(QPointF(x + 7, y + 9), QPointF(x + 15, y + 9))
            p.drawLine(QPointF(x + 7, y + 13), QPointF(x + 15, y + 13))
        elif self.icon_name == 'pattern_replace':
            p.drawEllipse(QRectF(x + 4, y + 4, 14, 14))
            p.drawLine(QPointF(x + 11, y + 2), QPointF(x + 11, y + 20))
            p.drawLine(QPointF(x + 2, y + 11), QPointF(x + 20, y + 11))
        elif self.icon_name == 'text_to_style':
            p.drawLine(QPointF(x + 5, y + 16), QPointF(x + 16, y + 5))
            p.drawLine(QPointF(x + 12, y + 5), QPointF(x + 16, y + 5))
            p.drawLine(QPointF(x + 16, y + 5), QPointF(x + 16, y + 9))
            p.drawLine(QPointF(x + 5, y + 16), QPointF(x + 8, y + 19))
        elif self.icon_name == 'style_to_lineart':
            p.drawLine(QPointF(x + 5, y + 18), QPointF(x + 17, y + 6))
            p.drawLine(QPointF(x + 13, y + 6), QPointF(x + 17, y + 6))
            p.drawLine(QPointF(x + 17, y + 6), QPointF(x + 17, y + 10))
            p.drawLine(QPointF(x + 5, y + 18), QPointF(x + 8, y + 21))
            p.drawLine(QPointF(x + 7, y + 13), QPointF(x + 12, y + 18))
        elif self.icon_name == 'pattern_export':
            p.drawRoundedRect(QRectF(x + 4, y + 4, 14, 14), 3, 3)
            p.drawLine(QPointF(x + 7, y + 8), QPointF(x + 15, y + 8))
            p.drawLine(QPointF(x + 7, y + 12), QPointF(x + 15, y + 12))
            p.drawLine(QPointF(x + 11, y + 16), QPointF(x + 11, y + 20))
            p.drawLine(QPointF(x + 9, y + 18), QPointF(x + 11, y + 20))
            p.drawLine(QPointF(x + 13, y + 18), QPointF(x + 11, y + 20))
        else:
            p.drawRoundedRect(QRectF(x + 4, y + 4, 14, 14), 4, 4)


class CompactSidebarButton(QWidget):
    """侧边栏按钮:自绘图标 + 文字标签,支持选中态与大小定制"""
    clicked = pyqtSignal()

    def __init__(self, icon_name, label_text, parent=None, icon_size=None, text_size=None):
        super().__init__(parent)
        self._checked = False
        self._icon_default_color = '#64748B'
        self._icon_active_color = '#4F46E5'
        self._text_default_color = '#64748B'
        self._text_active_color = '#4F46E5'

        if sys.platform.startswith('win'):
            self.setFixedSize(164, 100)
            resolved_icon_size = icon_size or 24
            resolved_text_size = text_size or 13
        else:
            self.setFixedSize(72, 68)
            resolved_icon_size = icon_size or 22
            resolved_text_size = text_size or 10

        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        if sys.platform.startswith('win'):
            layout.setContentsMargins(10, 6, 10, 6)
            layout.setSpacing(4)
        else:
            layout.setContentsMargins(4, 8, 4, 8)
            layout.setSpacing(4)
        layout.setAlignment(Qt.AlignCenter)

        self._icon_widget = LineIcon(icon_name, size=resolved_icon_size, color=self._icon_default_color)
        layout.addWidget(self._icon_widget, alignment=Qt.AlignCenter)

        self._text_label = QLabel(label_text)
        self._text_label.setAlignment(Qt.AlignCenter)
        self._text_label.setWordWrap(False)
        self._text_label.setTextFormat(Qt.PlainText)
        self._text_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._text_label.setMinimumWidth(0)
        self._text_label.setMaximumWidth(152 if sys.platform.startswith('win') else 68)
        self._text_label.setTextInteractionFlags(Qt.NoTextInteraction)
        self._text_label.setAlignment(Qt.AlignCenter | Qt.AlignVCenter)
        if sys.platform.startswith('win'):
            self._text_label.setFont(QFont('Microsoft YaHei', resolved_text_size))
        else:
            self._text_label.setFont(QFont('.AppleSystemUIFont', resolved_text_size))
        layout.addWidget(self._text_label)

        # UI-002: 默认展开状态
        self._expanded = True
        self._update_style()

    def set_expanded(self, expanded):
        """UI-002: 设置按钮展开/折叠状态"""
        self._expanded = expanded
        if expanded:
            self._text_label.show()
            # 恢复原始尺寸
            if sys.platform.startswith('win'):
                self.setFixedSize(164, 100)
            else:
                self.setFixedSize(72, 68)
        else:
            self._text_label.hide()
            # 折叠状态只保留图标区域
            if sys.platform.startswith('win'):
                self.setFixedSize(72, 72)
            else:
                self.setFixedSize(72, 68)

    def _update_style(self):
        """根据选中状态更新颜色"""
        if self._checked:
            self._icon_widget.setColor(self._icon_active_color)
            self._text_label.setStyleSheet(f'color: {self._text_active_color};')
            self.setStyleSheet('background-color: #EEF2FF; border-radius: 12px;')
        else:
            self._icon_widget.setColor(self._icon_default_color)
            self._text_label.setStyleSheet(f'color: {self._text_default_color};')
            self.setStyleSheet('background-color: transparent; border-radius: 12px;')

    def setChecked(self, checked):
        self._checked = checked
        self._update_style()

    def isChecked(self):
        return self._checked

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def enterEvent(self, event):
        if not self._checked:
            self.setStyleSheet('background-color: #F3EDF7; border-radius: 12px;')
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._update_style()
        super().leaveEvent(event)


class FeatureCard(QFrame):
    """功能入口卡片:自绘图标 + 标题 + 简介,支持点击跳转"""
    clicked = pyqtSignal(str)  # 传递功能key,避免用标题字符串做判断

    def __init__(self, feature_key, icon_name, title, description, parent=None):
        super().__init__(parent)
        self._key = feature_key
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(148)
        self.setStyleSheet("""
            FeatureCard {
                background-color: white;
                border-radius: 14px;
                border: 1px solid #E0D7EA;
            }
            FeatureCard:hover {
                border: 1.5px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        icon_row = QHBoxLayout()
        icon_row.setContentsMargins(0, 0, 0, 0)

        icon_wrap = QFrame()
        if sys.platform.startswith('win'):
            icon_wrap.setFixedSize(61, 61)
            icon_wrap.setStyleSheet('background-color: #F3EDF7; border-radius: 17px;')
            icon_px = 34
        else:
            icon_wrap.setFixedSize(34, 34)
            icon_wrap.setStyleSheet('background-color: #F3EDF7; border-radius: 10px;')
            icon_px = 17
        icon_wrap_layout = QVBoxLayout(icon_wrap)
        icon_wrap_layout.setContentsMargins(0, 0, 0, 0)
        icon_wrap_layout.setAlignment(Qt.AlignCenter)
        icon_wrap_layout.addWidget(LineIcon(icon_name, size=icon_px, color='#6750A4'), alignment=Qt.AlignCenter)
        icon_row.addWidget(icon_wrap)
        icon_row.addStretch()

        arrow_label = QLabel('→')
        arrow_label.setFont(get_font('base'))
        arrow_label.setStyleSheet('color: #B2A8C2;')
        icon_row.addWidget(arrow_label)
        layout.addLayout(icon_row)

        title_label = QLabel(title)
        if sys.platform.startswith('win'):
            title_label.setFont(get_font('2xl', QFont.DemiBold))
        else:
            title_label.setFont(get_font('2xl', QFont.Medium))
        title_label.setStyleSheet('color: #2B233C;')
        layout.addWidget(title_label)

        desc_label = QLabel(description)
        if sys.platform.startswith('win'):
            desc_label.setFont(get_font('base'))
        else:
            desc_label.setFont(get_font('base'))
        desc_label.setStyleSheet('color: #5F5F5F;')
        desc_label.setWordWrap(True)
        layout.addWidget(desc_label)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self._key)  # 传 key 而非标题
        super().mousePressEvent(event)


class RecentCard(QFrame):
    """最近生成图片缩略卡片,支持展示真实图片"""
    def __init__(self, pixmap=None, label_text='', parent=None):
        super().__init__(parent)
        self.setFixedSize(160, 180)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            RecentCard {
                background-color: #F6F1FA;
                border-radius: 12px;
                border: 1px solid transparent;
            }
            RecentCard:hover {
                border: 1px solid #6750A4;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        if pixmap and not pixmap.isNull():
            # 展示真实生成图片
            img_container = QLabel()
            img_container.setFixedSize(160, 140)
            scaled = pixmap.scaled(160, 140, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            img_container.setPixmap(scaled)
            img_container.setAlignment(Qt.AlignCenter)
            img_container.setStyleSheet('border-radius: 12px 12px 0 0;')
            layout.addWidget(img_container)

            # 底部文字标签
            name_label = QLabel(label_text or '生成图片')
            name_label.setFont(get_font('xs'))
            name_label.setStyleSheet('color: #5F5F5F; padding: 4px 8px;')
            name_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(name_label)
        else:
            # 空状态:加号占位
            plus_label = QLabel('+')
            plus_label.setFont(QFont('.AppleSystemUIFont', 36, QFont.Light))
            plus_label.setAlignment(Qt.AlignCenter)
            plus_label.setStyleSheet('color: #C7C7CC;')
            layout.addWidget(plus_label)
            empty_label = QLabel('暂无记录')
            empty_label.setFont(get_font('xs'))
            empty_label.setAlignment(Qt.AlignCenter)
            empty_label.setStyleSheet('color: #C7C7CC; padding-bottom: 16px;')
            layout.addWidget(empty_label)


class ScreenCaptureOverlay(QDialog):
    """全屏框选截图:拖拽选区后返回截图QPixmap和选区。"""
    captured = pyqtSignal(QPixmap)
    captured_rect = pyqtSignal(QRect)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._start = QPoint()
        self._end = QPoint()
        self._dragging = False
        self._rect = QRect()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setWindowState(Qt.WindowFullScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)

        self._screen = QApplication.primaryScreen()
        self._bg = self._screen.grabWindow(0) if self._screen else QPixmap()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._start = event.pos()
            self._end = event.pos()
            self.update()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._end = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            self._end = event.pos()
            rect = QRect(self._start, self._end).normalized()
            if rect.width() < 8 or rect.height() < 8:
                self.reject()
                return
            self.captured_rect.emit(rect)
            if self._screen:
                shot = self._screen.grabWindow(0, rect.x(), rect.y(), rect.width(), rect.height())
                self.captured.emit(shot)
            self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._bg)

        overlay = QColor(0, 0, 0, 110)
        painter.fillRect(self.rect(), overlay)

        rect = QRect(self._start, self._end).normalized() if (self._dragging or not self._start.isNull()) else QRect()
        if rect.isValid() and rect.width() > 0 and rect.height() > 0:
            painter.drawPixmap(rect, self._bg, rect)
            pen = QPen(QColor('#3B82F6'), 2)
            painter.setPen(pen)
            painter.drawRect(rect)
            painter.setPen(QPen(QColor('white')))
            painter.setFont(QFont('.AppleSystemUIFont', 12, QFont.Medium))
            painter.drawText(rect.topLeft() + QPoint(8, -8), f"{rect.width()} × {rect.height()}")

        painter.setPen(QPen(QColor('white')))
        painter.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        painter.drawText(30, 40, '实时设计截图:拖拽框选区域,Esc 取消')


class MainWindow(QWidget):
    """
    普通用户主功能窗口。
    - 左侧 88px 图标导航栏:工作台 / 图库 / 我的
    - 右侧内容区:QStackedWidget 切换页面
    - 历史图片在初始化时从 user_data/{user_id}/ 目录加载
    - AI 生成任务通过 GenerateWorker(QThread) 在后台运行,避免 UI 卡死
    """
    logout = pyqtSignal()  # 退出登录信号,AppController 监听后切回登录页

    def __init__(self, db, ai_model, user_data, update_check_fn=None, api_client=None):
        super().__init__()
        self.db = db
        self.ai_model = ai_model
        self.user = dict(user_data)
        self.update_check_fn = update_check_fn
        self.api = api_client
        self.setWindowTitle(f'Lumi AI - {self.user["username"]}')
        # 窗口左上角图标
        _icon_candidates = [
            os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'logo.png'),
            os.path.join(os.path.dirname(os.path.dirname(__file__)), 'website', 'images', 'logo.png'),
        ]
        for _ip in _icon_candidates:
            if os.path.exists(_ip):
                self.setWindowIcon(QIcon(_ip))
                break

        # UI-003: 统一最小窗口尺寸为 1200x800 (UI-008: 增加宽度避免横向滚动)
        self.setMinimumSize(1200, 800)
        if sys.platform.startswith('win'):
            self.resize(1360, 900)
        else:
            self.resize(1280, 850)

        self.user_id = self.user.get('id', 0)
        self.user_data_dir = os.path.join('user_data', str(self.user_id))
        os.makedirs(self.user_data_dir, exist_ok=True)

        self.style_images_dir = os.path.join(self.user_data_dir, 'style_images')
        self.fabric_images_dir = os.path.join(self.user_data_dir, 'fabric_images')
        self.generated_images_dir = os.path.join(self.user_data_dir, 'generated_images')
        self.pattern_extract_dir = os.path.join(self.user_data_dir, 'pattern_extract_images')
        self.lineart_images_dir = os.path.join(self.user_data_dir, 'lineart_images')
        os.makedirs(self.style_images_dir, exist_ok=True)
        os.makedirs(self.fabric_images_dir, exist_ok=True)
        os.makedirs(self.generated_images_dir, exist_ok=True)
        os.makedirs(self.pattern_extract_dir, exist_ok=True)
        os.makedirs(self.lineart_images_dir, exist_ok=True)

        self.sync_prompt_templates()
        self.default_model_image_path = self._get_setting(f'user_{self.user_id}_default_model_image', '')

        # UI-002: 侧边栏折叠状态
        self.sidebar_collapsed = False

        self.apply_apple_theme()
        self.init_ui()
        if self._should_apply_windows_profile():
            self._apply_windows_layout_profile()
            self._retune_windows_typography()
        self.load_history_images()

        self._feedback_prompt_shown = False
        self._session_expired_notified = False
        QTimer.singleShot(400, self._maybe_show_feedback_on_login)

        self.pattern_qc_status = {'passed': True, 'reasons': [], 'stage': 'none'}
        self.lineart_qc_status = {'passed': True, 'reasons': [], 'stage': 'none'}
        self.strategy_version = self._resolve_strategy_version()
        self._scene_generate_count = {
            'fabric_replace': 0,
            'print_replace': 0,
            'style_remodel': 0,
            'text_to_style': 0,
            'virtual_tryon': 0,
            'lineart_to_style': 0,
            'fabric_to_style': 0,
        }
        self.refresh_account_views()
        if self._should_apply_windows_profile():
            self._shrink_feature_page_fonts()
        self._enlarge_peer_field_titles()
        self._increase_upload_hints_except_tryon(3)

    def _shrink_feature_page_fonts(self):
        """Windows:按层级统一缩小功能页文案字号。"""
        # 1) 功能页大标题(如:款式替换面料)-5
        feature_titles = {
            '款式替换面料', '款式替换印花', '文本生款式图', '款式图转线稿', '线稿转款式图',
            '衣服图案提取', '款式图提取服装', '工业版图导出', '实时设计', '款改款', '模特试穿', '自定义模特',
            '面料生成款式'
        }

        # 2) 星号必填字段(如:款式图*)-5
        # 3) 历史类标题(如:历史款式图)-3
        for lbl in self.findChildren(QLabel):
            txt = (lbl.text() or '').strip()
            if not txt:
                continue
            f = lbl.font()
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
            new_size = base

            # UI-008: 减小字体缩小幅度，保证最小可读字号≥13px
            if txt in feature_titles:
                new_size = max(14, base - 2)  # 只缩小 2px，最小 14px
            elif txt.endswith('*'):
                new_size = max(14, base - 2)  # 只缩小 2px，最小 14px
            elif txt.startswith('历史') or '历史' in txt:
                new_size = max(13, base - 1)  # 只缩小 1px，最小 13px

            if new_size != base:
                f.setPointSize(new_size)
                lbl.setFont(f)

        # 4) 上传区提示词(点击或拖拽上传...):整体在原策略上放大 +3,模特试穿页除外
        tryon_areas = {
            getattr(self, 'virtual_tryon_style_area', None),
            getattr(self, 'virtual_tryon_second_area', None),
        }
        for area in self.findChildren(DragDropUploadArea):
            if area in tryon_areas:
                continue
            hint = area.findChild(QLabel)
            if not hint:
                continue
            txt = (hint.text() or '').strip()
            if '点击或拖拽上传' in txt:
                f = hint.font()
                base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
                # UI-008: 上传提示词不缩小，保持 13px+
                f.setPointSize(max(13, base))
                hint.setFont(f)

        # 同步修正 DragDropUploadArea 内样式字号(防止被 styleSheet 覆盖)
        for area in self.findChildren(DragDropUploadArea):
            if area in tryon_areas:
                continue
            style = area.styleSheet() or ''
            if style and 'font-size' in style and '点击或拖拽上传' in (getattr(area, 'hint_text', '') or ''):
                # UI-008: 上传提示词不缩小，保持原字号
                pass  # 不再减小字号

    def _enlarge_peer_field_titles(self):
        """统一放大功能页同级字段标题(如:款式图* / 面料* / 历史款式图)+3。"""
        for lbl in self.findChildren(QLabel):
            txt = (lbl.text() or '').strip()
            if not txt:
                continue
            is_required_field = txt.endswith('*') and len(txt) <= 12
            is_history_title = txt.startswith('历史') and len(txt) <= 12
            if not (is_required_field or is_history_title):
                continue
            f = lbl.font()
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
            f.setPointSize(base + 3)
            lbl.setFont(f)

    def _increase_upload_hints_except_tryon(self, delta=3):
        """统一放大上传区提示词,模特试穿页除外。"""
        tryon_areas = {
            getattr(self, 'virtual_tryon_style_area', None),
            getattr(self, 'virtual_tryon_second_area', None),
        }
        for area in self.findChildren(DragDropUploadArea):
            if area in tryon_areas:
                continue
            area.hint_size_adjust = int(getattr(area, 'hint_size_adjust', 0) or 0) + int(delta or 0)
            if hasattr(area, 'show_hint'):
                area.show_hint()

    def _ui_scale(self):
        """按窗口宽度做等比例缩放,避免内容被挤丢。"""
        if not self._should_apply_windows_profile():
            return 1.0
        # 以 1660 作为 Windows 设计基准宽度,最小缩到 0.82
        cur_w = max(1, self.width())
        scale = cur_w / 1660.0
        return max(0.82, min(1.0, scale))

    def _is_win(self):
        return sys.platform.startswith('win')

    def _should_apply_windows_profile(self):
        # 允许在非 Windows 环境强制预览 Windows 布局
        force_flag = (os.getenv('FORCE_WINDOWS_UI', '') or '').strip().lower()
        return self._is_win() or force_flag in {'1', 'true', 'yes', 'on'}

    def _set_win_title_font(self, label, size=24, weight=QFont.Bold):
        if self._should_apply_windows_profile():
            label.setFont(QFont('Microsoft YaHei', size, weight))
        else:
            label.setFont(QFont('.AppleSystemUIFont', size, weight))

    def _ui_w(self, value):
        return int(round(float(value) * self._ui_scale()))

    def _ui_h(self, value):
        return int(round(float(value) * self._ui_scale()))

    def _ui_s(self, value):
        v = int(round(float(value) * self._ui_scale()))
        return QSize(v, v)

    def _left_panel_w(self, base):
        b = float(base or 0)
        if self._should_apply_windows_profile():
            # Windows 左侧操作区保持可读但不过宽
            return int(round(max(500, min(620, b * 1.04))))
        return int(round(b))

    def _apply_windows_layout_profile(self):
        """Windows 专用布局收敛:不挤压右侧结果区,同时保证侧栏可读。"""
        if hasattr(self, 'sidebar') and self.sidebar:
            self.sidebar.setFixedWidth(220)
        if hasattr(self, 'top_bar') and self.top_bar:
            self.top_bar.setFixedHeight(72)

        # 收敛外层间距,提升主内容密度
        root_layout = self.layout()
        if root_layout and isinstance(root_layout, QHBoxLayout):
            root_layout.setSpacing(0)

        for layout in self.findChildren(QVBoxLayout):
            try:
                if layout.spacing() >= 24:
                    layout.setSpacing(16)
            except Exception:
                pass

        # 上传区域给出下限,不做激进统一放大
        for area in self.findChildren(DragDropUploadArea):
            h = int(area.height() or 0)
            if h <= 0:
                continue
            target_h = max(220, min(420, int(h * 1.04)))
            area.setFixedHeight(target_h)

    def _retune_windows_typography(self):
        """Windows 字体微调:统一字体家族,保留原始字号层级。"""
        def _clamp_size(size, low=11, high=22):
            return max(low, min(high, int(size)))

        for lbl in self.findChildren(QLabel):
            f = lbl.font()
            f.setFamily('Microsoft YaHei')
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
            # 仅小幅增大,避免全局变成超大号
            if base <= 12:
                base += 1
            elif base >= 20:
                base = int(round(base * 0.95))
            f.setPointSize(_clamp_size(base, 11, 24))
            lbl.setFont(f)

        for le in self.findChildren(QLineEdit):
            f = le.font()
            f.setFamily('Microsoft YaHei')
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 13
            f.setPointSize(_clamp_size(base + 1, 12, 18))
            le.setFont(f)
            if le.minimumHeight() < 40:
                le.setMinimumHeight(48)  # UI-005

        for combo in self.findChildren(QComboBox):
            f = combo.font()
            f.setFamily('Microsoft YaHei')
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 13
            f.setPointSize(_clamp_size(base + 1, 12, 18))
            combo.setFont(f)
            if combo.minimumHeight() < 40:
                combo.setMinimumHeight(40)

        for btn in self.findChildren(QPushButton):
            f = btn.font()
            f.setFamily('Microsoft YaHei')
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
            f.setPointSize(_clamp_size(base, 11, 17))
            btn.setFont(f)
            text = (btn.text() or '').strip()
            if text and len(text) >= 2 and btn.minimumHeight() < 38:
                btn.setMinimumHeight(48)  # UI-004

        for te in self.findChildren(QTextEdit):
            f = te.font()
            f.setFamily('Microsoft YaHei')
            base = f.pointSize() if f.pointSize() and f.pointSize() > 0 else 12
            f.setPointSize(_clamp_size(base + 1, 12, 17))
            te.setFont(f)

    def _resolve_strategy_version(self):
        user_id = int(self.user_id or 0)
        ratio_text = self._get_setting('strategy_rollout_ratio_v2', '0.1')
        try:
            ratio = float(ratio_text or 0.1)
        except (TypeError, ValueError):
            ratio = 0.1
        ratio = max(0.0, min(1.0, ratio))
        if ratio <= 0:
            return self._get_setting('strategy_version_default', 'v1') or 'v1'
        bucket = (int(hashlib.md5(f'strategy-{user_id}'.encode('utf-8')).hexdigest()[:8], 16) % 100) / 100.0
        return 'v2' if bucket < ratio else (self._get_setting('strategy_version_default', 'v1') or 'v1')

    def _record_generation_feedback(self, function_type, input_payload, output_paths, physics_score=None, structure_score=None, style_score=None,
                                    regenerated=False, downloaded=False, favorited=False):
        try:
            self.db.add_generation_feedback(
                user_id=self.user_id,
                function_type=function_type,
                strategy_version=self.strategy_version,
                input_json=json.dumps(input_payload or {}, ensure_ascii=False),
                output_paths=json.dumps(output_paths or [], ensure_ascii=False),
                physics_score=physics_score,
                structure_score=structure_score,
                style_score=style_score,
                regenerated=1 if regenerated else 0,
                downloaded=1 if downloaded else 0,
                favorited=1 if favorited else 0,
            )
        except Exception as ex:
            print(f'记录生成反馈失败: {ex}')

    def _evaluate_strategy_health(self, function_type='fabric_replace', baseline_version='v1', candidate_version='v2', window=200):
        try:
            base_rows = self.db.get_generation_feedback(function_type=function_type, strategy_version=baseline_version, limit=window)
            cand_rows = self.db.get_generation_feedback(function_type=function_type, strategy_version=candidate_version, limit=window)
            if len(base_rows) < 20 or len(cand_rows) < 20:
                return {'ok': True, 'reason': 'insufficient_data'}

            def _avg(rows, key):
                vals = [float(r[key]) for r in rows if r[key] is not None]
                return (sum(vals) / len(vals)) if vals else 0.0

            def _rate(rows, key):
                if not rows:
                    return 0.0
                vals = [int(r[key] or 0) for r in rows]
                return sum(vals) / len(vals)

            base_score = (_avg(base_rows, 'physics_score') + _avg(base_rows, 'structure_score') + _avg(base_rows, 'style_score')) / 3.0
            cand_score = (_avg(cand_rows, 'physics_score') + _avg(cand_rows, 'structure_score') + _avg(cand_rows, 'style_score')) / 3.0
            base_regen = _rate(base_rows, 'regenerated')
            cand_regen = _rate(cand_rows, 'regenerated')
            base_download = _rate(base_rows, 'downloaded')
            cand_download = _rate(cand_rows, 'downloaded')

            if (cand_score + 0.03 < base_score) or (cand_regen > base_regen + 0.08) or (cand_download + 0.08 < base_download):
                return {
                    'ok': False,
                    'reason': 'degraded',
                    'base_score': base_score,
                    'cand_score': cand_score,
                    'base_regen': base_regen,
                    'cand_regen': cand_regen,
                    'base_download': base_download,
                    'cand_download': cand_download,
                }
            return {'ok': True, 'reason': 'healthy'}
        except Exception as ex:
            return {'ok': True, 'reason': f'check_error:{ex}'}

    def _maybe_auto_rollback_strategy(self, function_type='fabric_replace'):
        health = self._evaluate_strategy_health(function_type=function_type)
        if not health.get('ok', True) and health.get('reason') == 'degraded':
            try:
                self._set_setting('strategy_rollout_ratio_v2', '0')
                self.strategy_version = self._get_setting('strategy_version_default', 'v1') or 'v1'
                print(f"策略自动回滚:{function_type} -> v1,health={health}")
            except Exception as ex:
                print(f'策略回滚失败: {ex}')

    def load_history_images(self):
        def load_images_from_dir(dir_path):
            images = []
            image_paths = []
            seen_paths = set()
            if os.path.exists(dir_path):
                candidates = []
                for filename in os.listdir(dir_path):
                    if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif')):
                        filepath = os.path.join(dir_path, filename)
                        try:
                            mtime = os.path.getmtime(filepath)
                        except Exception:
                            mtime = 0
                        candidates.append((mtime, filepath))

                # 按真实修改时间倒序,保证最新生成永远排在第一位
                candidates.sort(key=lambda x: x[0], reverse=True)

                for _, filepath in candidates:
                    if filepath not in seen_paths:
                        seen_paths.add(filepath)
                        pixmap = QPixmap(filepath)
                        if not pixmap.isNull():
                            images.append(pixmap)
                            image_paths.append(filepath)
            return images, image_paths

        self.style_history, self.style_history_paths = load_images_from_dir(self.style_images_dir)
        self.fabric_history, self.fabric_history_paths = load_images_from_dir(self.fabric_images_dir)
        self.generated_history, self.generated_history_paths = load_images_from_dir(self.generated_images_dir)
        self.pe_history, self.pe_history_paths = load_images_from_dir(self.pattern_extract_dir)
        self.lineart_history, self.lineart_history_paths = load_images_from_dir(self.lineart_images_dir)

    def _create_result_loading_slot(self):
        """结果区占位:绿色转圈 + 提示文案"""
        slot = QFrame()
        slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        slot.setMinimumHeight(400)  # 从 220 增加到 400,确保图片展示完整
        slot.setStyleSheet("""
            QFrame {
                background-color: #F6F1FA;
                border-radius: 12px;
                border: 1px dashed #E0D7EA;
            }
        """)

        layout = QVBoxLayout(slot)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignCenter)

        spinner = SpinnerWidget(size=46, color='#6750A4')
        layout.addWidget(spinner, alignment=Qt.AlignCenter)

        label = QLabel('正在生成...')
        label.setFont(get_font('md', QFont.Medium))
        label.setStyleSheet('color: #6750A4;')
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

        slot._spinner = spinner
        return slot

    def _cleanup_layout_spinners(self, layout):
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if not item:
                continue
            widget = item.widget()
            if widget and hasattr(widget, '_spinner'):
                widget._spinner.stop()

    def _set_pending_slots(self, mode, count):
        # 保持无占位策略
        return

    def _clear_pending_slots(self, mode):
        # 防止历史版本残留 loading 槽位未清理
        self._clear_grid_loading(getattr(self, 'result_layout', None))
        self._clear_grid_loading(getattr(self, 'pattern_result_layout', None))
        self._clear_grid_loading(getattr(self, '_style_remodel_result_layout', None))
        self._clear_grid_loading(getattr(self, '_lineart_result_layout', None))
        self._clear_grid_loading(getattr(self, '_l2s_result_layout', None))
        self._clear_grid_loading(getattr(self, '_t2s_result_layout', None))
        self._clear_grid_loading(getattr(self, '_pe_lib_grid', None))
        self._clear_grid_loading(getattr(self, 'fabric_to_style_result_layout', None))
        return

    def _show_list_loading(self, list_widget, text='正在生成...'):
        if not list_widget:
            return
        self._clear_list_loading(list_widget)
        item = QListWidgetItem('')
        item.setFlags(Qt.NoItemFlags)
        item.setSizeHint(QSize(260, 120))
        panel = QFrame()
        panel.setStyleSheet('QFrame{background:#F6F1FA;border:1px dashed #E0D7EA;border-radius:12px;}')
        panel._is_loading = True
        vl = QVBoxLayout(panel)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(8)
        vl.setAlignment(Qt.AlignCenter)
        spinner = SpinnerWidget(size=34, color='#6750A4')
        panel._spinner = spinner
        vl.addWidget(spinner, alignment=Qt.AlignCenter)
        lb = QLabel(text)
        lb.setStyleSheet('color:#4F378B;font-size:13px;')
        lb.setAlignment(Qt.AlignCenter)
        vl.addWidget(lb)
        list_widget.insertItem(0, item)
        list_widget.setItemWidget(item, panel)

    def _clear_list_loading(self, list_widget):
        if not list_widget:
            return
        for i in range(list_widget.count() - 1, -1, -1):
            item = list_widget.item(i)
            widget = list_widget.itemWidget(item)
            if widget and getattr(widget, '_is_loading', False):
                if hasattr(widget, '_spinner'):
                    widget._spinner.stop()
                list_widget.takeItem(i)

    def _show_grid_loading(self, layout, count=1):
        if not layout:
            return
        # 统一策略:保留已有结果,仅在首位插入一个 loading 槽位
        self._clear_grid_loading(layout)

        existing = []
        for i in range(layout.count() - 1, -1, -1):
            item = layout.itemAt(i)
            if not item:
                continue
            w = item.widget()
            if w is None:
                continue
            layout.removeWidget(w)
            existing.append(w)
        existing.reverse()

        slot = self._create_result_loading_slot()
        slot._is_loading = True
        layout.addWidget(slot, 0, 0)

        for idx, w in enumerate(existing, start=1):
            layout.addWidget(w, idx // 2, idx % 2)

    def _clear_grid_loading(self, layout):
        if not layout:
            return
        for i in range(layout.count() - 1, -1, -1):
            item = layout.itemAt(i)
            widget = item.widget() if item else None
            if widget and getattr(widget, '_is_loading', False):
                if hasattr(widget, '_spinner'):
                    widget._spinner.stop()
                layout.removeWidget(widget)
                widget.deleteLater()

    def _open_image_folder(self, image_path):
        target = str(image_path or '').strip()
        if not target:
            QMessageBox.warning(self, '提示', '未找到图片文件路径。')
            return False
        if not os.path.exists(target):
            QMessageBox.warning(self, '提示', '图片文件不存在,无法打开所在位置。')
            return False
        folder = os.path.dirname(target)
        if not folder:
            QMessageBox.warning(self, '提示', '未找到图片所在目录。')
            return False
        ok = QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        if not ok:
            QMessageBox.warning(self, '提示', f'打开目录失败:\n{folder}')
            return False
        return True

    def _reveal_image_file(self, image_path):
        target = str(image_path or '').strip()
        if not target:
            QMessageBox.warning(self, '提示', '未找到图片文件路径。')
            return False
        if not os.path.exists(target):
            QMessageBox.warning(self, '提示', '图片文件不存在,无法定位文件。')
            return False
        try:
            if sys.platform == 'darwin':
                subprocess.run(['open', '-R', target], check=False)
                return True
            if sys.platform.startswith('win'):
                subprocess.run(['explorer', '/select,', os.path.normpath(target)], check=False)
                return True
            folder = os.path.dirname(target)
            return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(folder)))
        except Exception as ex:
            QMessageBox.warning(self, '提示', f'定位文件失败:\n{ex}')
            return False

    def _format_balance(self, balance):
        try:
            value = float(balance or 0)
        except (TypeError, ValueError):
            value = 0.0
        return str(int(value)) if value.is_integer() else f'{value:.2f}'.rstrip('0').rstrip('.')

    def refresh_balance_display(self):
        # 纯线上:余额以服务端为准,不再使用本地库兜底
        if self.api:
            me_ok, me_data = self.api.get_me()
            if me_ok and (me_data or {}).get('type') == 'user':
                self.user = dict((me_data or {}).get('data') or self.user)
            elif int(getattr(self.api, 'last_status_code', 0) or 0) == 401 and not getattr(self, '_session_expired_notified', False):
                self._session_expired_notified = True
                QMessageBox.warning(self, '登录已失效', '登录状态已过期,请重新登录。')

        if hasattr(self, 'balance_label'):
            self.balance_label.setText(self._format_balance(self.user.get('balance', 0)))
        if hasattr(self, 'my_balance_label'):
            self.my_balance_label.setText(self._format_balance(self.user.get('balance', 0)))

    def refresh_transaction_history(self):
        if not hasattr(self, 'transactions_list_layout'):
            return
        for i in reversed(range(self.transactions_list_layout.count())):
            item = self.transactions_list_layout.itemAt(i)
            if not item:
                continue
            widget = item.widget()
            if widget:
                widget.deleteLater()

        transactions = []
        if self.api:
            ok, data = self.api.get_my_transactions(limit=10)
            if ok:
                transactions = (data or {}).get('items') or []

        if not transactions:
            empty_label = QLabel('暂无交易记录')
            empty_label.setFont(get_font('base'))
            empty_label.setStyleSheet('color: #5F5F5F;')
            empty_label.setAlignment(Qt.AlignCenter)
            self.transactions_list_layout.addWidget(empty_label)
            return

        for tx in transactions:
            amount = float(tx['amount'] or 0)
            amount_text = f"+{self._format_balance(amount)}" if amount > 0 else self._format_balance(amount)
            amount_color = '#34C759' if amount > 0 else '#B3261E'

            row = QFrame()
            row.setStyleSheet('QFrame { background-color: #F9F7FC; border-radius: 12px; }')
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 12, 14, 12)
            row_layout.setSpacing(12)

            left_col = QVBoxLayout()
            left_col.setSpacing(2)
            desc_label = QLabel(tx['description'] or '交易记录')
            desc_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
            desc_label.setStyleSheet('color: #1D1D1F;')
            left_col.addWidget(desc_label)

            meta_label = QLabel(tx['created_at'])
            meta_label.setFont(get_font('xs'))
            meta_label.setStyleSheet('color: #5F5F5F;')
            left_col.addWidget(meta_label)
            row_layout.addLayout(left_col)
            row_layout.addStretch()

            amount_label = QLabel(f'{amount_text} 点')
            amount_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
            amount_label.setStyleSheet(f'color: {amount_color};')
            row_layout.addWidget(amount_label)

            self.transactions_list_layout.addWidget(row)

    def refresh_account_views(self):
        self.refresh_balance_display()
        self.refresh_transaction_history()

    def _resolve_contact_qr_path(self):
        # 兼容源码运行与 PyInstaller 打包运行(打包后 cwd 可能切到用户目录)
        app_root = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(app_root, '..'))
        frozen_root = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else ''

        candidates = [
            os.path.join(project_root, 'assets', 'wechat_qr.png'),
            os.path.join(project_root, 'website', 'wechat_qr.png'),
            os.path.join('assets', 'wechat_qr.png'),
            os.path.join('website', 'wechat_qr.png'),
            os.path.join(self.user_data_dir, 'wechat_qr.png'),
        ]
        if frozen_root:
            candidates.extend([
                os.path.join(frozen_root, 'assets', 'wechat_qr.png'),
                os.path.join(frozen_root, 'website', 'wechat_qr.png'),
                os.path.join(os.path.dirname(frozen_root), 'assets', 'wechat_qr.png'),
                os.path.join(os.path.dirname(frozen_root), 'website', 'wechat_qr.png'),
            ])

        for path in candidates:
            if path and os.path.exists(path):
                return path
        return ''

    def show_feedback_contact_dialog(self):
        qr_path = self._resolve_contact_qr_path()
        dialog = FeedbackContactDialog(self, qr_path=qr_path)
        dialog.exec_()

    def _maybe_show_feedback_on_login(self):
        if self._feedback_prompt_shown:
            return
        self._feedback_prompt_shown = True
        self.show_feedback_contact_dialog()

    def open_recharge_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('充值点充值')
        dialog.setFixedSize(self._ui_w(460), self._ui_h(250))
        dialog.setStyleSheet('QDialog{background:#FFFFFF;}')

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel('请输入充值卡号')
        title.setFont(get_font('lg', QFont.Medium))
        title.setStyleSheet('color:#1D1D1F;')
        layout.addWidget(title)

        card_input = QLineEdit()
        card_input.setPlaceholderText('请输入充值卡号')
        card_input.setFixedHeight(48)  # UI-005
        card_input.setStyleSheet('QLineEdit{border:1px solid #D9CCE8;border-radius:12px;padding:0 14px;font-size:16px;}QLineEdit:focus{border-color:#6750A4;}')
        layout.addWidget(card_input)

        hint = QLabel('提示:请先点击"购买充值点"获取充值卡号,再进行充值。')
        hint.setWordWrap(True)
        hint.setStyleSheet('color:#D93025;font-size:15px;font-weight:700;')
        layout.addWidget(hint)

        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton('取消')
        cancel_btn.setFixedSize(98, 42)
        cancel_btn.setStyleSheet('QPushButton{background:#F3EDF7;color:#4F378B;border:1px solid #D9CCE8;border-radius:10px;font-size:15px;}QPushButton:hover{background:#E8DEF8;}')
        ok_btn = QPushButton('确认充值')
        ok_btn.setFixedSize(112, 42)
        ok_btn.setStyleSheet('QPushButton{background:#6750A4;color:#FFFFFF;border:none;border-radius:10px;font-size:15px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        btn_row.addWidget(cancel_btn)
        btn_row.addSpacing(8)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        cancel_btn.clicked.connect(dialog.reject)
        ok_btn.clicked.connect(dialog.accept)

        ok = dialog.exec_() == QDialog.Accepted
        card_code = (card_input.text() or '').strip()
        if not ok or not card_code:
            return

        if not self.api:
            QMessageBox.warning(self, '充值失败', '当前为纯线上模式,未连接服务端。')
            return

        ok, result = self.api.redeem_card(card_code)
        if not ok:
            QMessageBox.warning(self, '充值失败', str(result or '卡号不正确'))
            return
        amount = float((result or {}).get('amount', 0) or 0)
        me_ok, me_data = self.api.get_me()
        if me_ok and (me_data or {}).get('type') == 'user':
            self.user = dict((me_data or {}).get('data') or self.user)
        self.refresh_account_views()
        QMessageBox.information(self, '充值成功', f'充值成功,到账 {amount:.2f} 点。')

    def _get_generation_cost(self, num_images, quality='2k'):
        quality_key = str(quality or '2k').lower()
        if quality_key == '4k':
            setting_key = 'generation_cost_4k'
            fallback = self._get_setting('generation_cost', '1.0')
        else:
            setting_key = 'generation_cost_2k'
            fallback = self._get_setting('generation_cost', '1.0')

        try:
            unit_cost = float(self._get_setting(setting_key, fallback) or fallback or 1.0)
        except (TypeError, ValueError):
            unit_cost = 1.0
        return unit_cost * max(1, int(num_images or 1))

    def _ensure_generation_balance(self, num_images, quality='2k', scene_name='图片生成', require_confirm=False):
        if self.api:
            me_ok, me_data = self.api.get_me()
            if me_ok and (me_data or {}).get('type') == 'user':
                self.user = dict((me_data or {}).get('data') or self.user)

        balance = float(self.user.get('balance', 0) or 0)
        total_cost = self._get_generation_cost(num_images, quality)
        quality_text = '4K' if str(quality or '2k').lower() == '4k' else '2K'
        if balance < total_cost:
            QMessageBox.warning(self, '余额不足', f'当前余额 {self._format_balance(balance)} 点,生成 {max(1, int(num_images or 1))} 张 {quality_text} 图片需要 {self._format_balance(total_cost)} 点。')
            self.refresh_balance_display()
            return None
        if require_confirm:
            # 按产品要求:生图流程不再弹扣费确认框
            pass
        return total_cost

    def _is_billable_image_path(self, image_path):
        name = os.path.basename(str(image_path or '')).lower()
        return bool(image_path and os.path.exists(image_path) and not name.startswith('mock_'))

    def _precharge_generation_balance(self, total_cost, scene):
        amount = max(0.0, float(total_cost or 0))
        if amount <= 0:
            return None
        if self.api:
            ok, result = self.api.billing_precharge(scene, amount)
            if not ok:
                status = int(getattr(self.api, 'last_status_code', 0) or 0)
                if status == 401:
                    QMessageBox.warning(self, '登录已失效', '登录状态已过期,请重新登录后再生成。')
                else:
                    QMessageBox.warning(self, '扣费失败', str(result or '预扣费失败'))
                return None
            self.refresh_account_views()
            return {
                'scene': scene,
                'amount': amount,
                'billing_id': int((result or {}).get('billing_id') or 0),
                'settled': False,
            }
        return None

    def _refund_generation_balance(self, ticket, reason='生成失败'):
        if not ticket or ticket.get('settled'):
            return
        billing_id = int(ticket.get('billing_id') or 0)
        if billing_id and self.api:
            ok, _ = self.api.billing_finalize(billing_id=billing_id, success=False, reason=reason)
            if ok:
                ticket['settled'] = True
                self.refresh_account_views()

    def _finalize_generation_balance(self, ticket, generated_successfully, reason_if_refund='未生成成功'):
        if not ticket or ticket.get('settled'):
            return
        billing_id = int(ticket.get('billing_id') or 0)
        if not billing_id or not self.api:
            return
        if generated_successfully:
            ok, _ = self.api.billing_finalize(billing_id=billing_id, success=True, reason='生成成功')
            if ok:
                ticket['settled'] = True
                self.refresh_account_views()
            return
        self._refund_generation_balance(ticket, reason_if_refund)


    def _create_quality_selector(self, accent_color='#6750A4'):
        group = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(12)
        for idx, label in enumerate(['2K', '4K']):
            btn = QPushButton(label)
            btn.setFixedSize(88, 42)
            btn.setCheckable(True)
            if idx == 0:
                btn.setChecked(True)
            btn.quality_key = label.lower()
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: #FAFAFA;
                    color: #1D1D1F;
                    border: 1px solid #E0D7EA;
                    border-radius: 10px;
                    font-size: 17px;
                    font-weight: 600;
                }}
                QPushButton:hover {{
                    background-color: #F6F1FA;
                }}
                QPushButton:checked {{
                    background-color: {accent_color};
                    color: white;
                    border-color: {accent_color};
                }}
            """)
            group.addButton(btn, idx)
            row.addWidget(btn)
        row.addStretch()
        return group, row

    def _selected_quality(self, button_group):
        btn = button_group.checkedButton() if button_group else None
        return btn.quality_key if btn and hasattr(btn, 'quality_key') else '2k'

    def _get_setting(self, key, default=''):
        if self.api:
            ok, resp = self.api.auth_get_setting(key)
            if ok and isinstance(resp, dict):
                return str(resp.get('value', default) if resp.get('value', default) is not None else default)
        return self.db.get_setting(key, default)

    def _set_setting(self, key, value):
        if self.api:
            ok, resp = self.api.auth_set_setting(key, value)
            if ok:
                return True
            if int(getattr(self.api, 'last_status_code', 0) or 0) == 401 and not getattr(self, '_session_expired_notified', False):
                self._session_expired_notified = True
                QMessageBox.warning(self, '登录已过期', '当前登录状态已失效,请重新登录。')
            return False
        self.db.set_setting(key, value)
        return True

    def sync_prompt_templates(self):
        """优先从 API 读取提示词模板并同步到 AI 模型。"""
        if not self.ai_model or not hasattr(self.ai_model, 'update_prompt_templates'):
            return
        templates = {
            'fabric_replace_prompt': self._get_setting('fabric_replace_prompt', ''),
            'print_replace_prompt': self._get_setting('print_replace_prompt', ''),
            'text_to_style_prompt': self._get_setting('text_to_style_prompt', ''),
            'extract_pattern_prompt': self._get_setting('extract_pattern_prompt', ''),
        }
        self.ai_model.update_prompt_templates(templates)

    def apply_apple_theme(self):
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor('#F6F1FA'))
        palette.setColor(QPalette.WindowText, QColor('#1D1D1F'))
        self.setPalette(palette)

    def init_ui(self):
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar = self.create_sidebar()
        main_layout.addWidget(sidebar)

        content = self.create_content_area()
        main_layout.addWidget(content, 1)

        self.setLayout(main_layout)
        self.setup_user_menu()

    def setup_user_menu(self):
        self.avatar_btn.clicked.connect(self.show_user_menu)

        self.user_menu = QMenu(self)
        self.user_menu.setStyleSheet("""
            QMenu {
                background-color: white;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 8px;
            }
            QMenu::item {
                padding: 12px 26px;
                border-radius: 8px;
                font-size: 15px;
            }
            QMenu::item:selected {
                background-color: #F6F1FA;
            }
        """)

        profile_action = QAction('查看资料', self)
        profile_action.triggered.connect(self.show_profile)
        self.user_menu.addAction(profile_action)

        message_action = QAction('站内信', self)
        message_action.triggered.connect(self.show_messages)
        self.user_menu.addAction(message_action)

        self.user_menu.addSeparator()

        password_action = QAction('修改密码', self)
        password_action.triggered.connect(self.change_password)
        self.user_menu.addAction(password_action)

        self.user_menu.addSeparator()

        logout_action = QAction('退出登录', self)
        logout_action.triggered.connect(self.logout.emit)
        self.user_menu.addAction(logout_action)

    def show_user_menu(self):
        btn_rect = self.avatar_btn.rect()
        menu_size = self.user_menu.sizeHint()
        anchor = self.avatar_btn.mapToGlobal(btn_rect.bottomRight())
        if sys.platform.startswith('win'):
            popup_pos = QPoint(anchor.x() - menu_size.width() + 8, anchor.y() + 10)
        else:
            popup_pos = self.avatar_btn.mapToGlobal(btn_rect.bottomLeft())
        self.user_menu.exec_(popup_pos)

    def show_profile(self):
        """个人资料弹窗:读取并保存用户/供应商资料,供应商公司名称必填"""
        # 从数据库读取最新资料
        is_supplier = self.user.get('role') == 'supplier'
        if is_supplier:
            user_data = self.db.get_supplier_by_id(self.user_id)
        else:
            user_data = self.db.get_user_by_id(self.user_id)

        dialog = QDialog(self)
        dialog.setWindowTitle('个人资料')
        dialog.setFixedSize(self._ui_w(480), self._ui_h(520))
        dialog.setStyleSheet('background-color: #F6F1FA;')

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # ── 头像区域 ──────────────────────────────────────────
        avatar_row = QHBoxLayout()
        avatar_row.setAlignment(Qt.AlignCenter)
        avatar_circle = QLabel(self.user['username'][0].upper())
        avatar_circle.setFixedSize(72, 72)
        avatar_circle.setAlignment(Qt.AlignCenter)
        avatar_circle.setFont(QFont('.AppleSystemUIFont', 28, QFont.Bold))
        avatar_circle.setStyleSheet("""
            background-color: #6750A4; color: white;
            border-radius: 36px;
        """)
        avatar_row.addWidget(avatar_circle)
        layout.addLayout(avatar_row)

        # 用户名(只读)
        uname_label = QLabel(self.user['username'])
        uname_label.setAlignment(Qt.AlignCenter)
        uname_label.setFont(get_font('md', QFont.Medium))
        uname_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(uname_label)

        # ── 表单区域 ──────────────────────────────────────────
        form_card = QFrame()
        form_card.setStyleSheet("""
            QFrame { background-color: white; border-radius: 14px; }
        """)
        form_layout = QVBoxLayout(form_card)
        form_layout.setContentsMargins(20, 16, 20, 16)
        form_layout.setSpacing(12)

        input_style = """
            QLineEdit {
                background-color: #F6F1FA; border: 1px solid #E0D7EA;
                border-radius: 10px; padding: 0 14px;
                font-size: 13px; color: #1D1D1F; height: 40px;
            }
            QLineEdit:focus { border-color: #6750A4; background-color: white; }
        """

        def make_row(label_text, placeholder, value='', required=False):
            row = QVBoxLayout()
            row.setSpacing(4)
            lbl_row = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setFont(QFont('.AppleSystemUIFont', 12, QFont.Medium))
            lbl.setStyleSheet('color: #5F5F5F;')
            lbl_row.addWidget(lbl)
            if required:
                req = QLabel('必填')
                req.setFont(get_font('xs'))
                req.setStyleSheet("""
                    color: #FF3B30; background-color: #FFF0EE;
                    border-radius: 4px; padding: 1px 6px;
                """)
                lbl_row.addWidget(req)
            lbl_row.addStretch()
            row.addLayout(lbl_row)
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setText(str(value) if value else '')
            edit.setFixedHeight(48)  # UI-005
            edit.setStyleSheet(input_style)
            row.addWidget(edit)
            form_layout.addLayout(row)
            return edit

        # 公司名称(供应商必填,普通用户选填)
        company_val = user_data['company_name'] if user_data and user_data['company_name'] else ''
        company_input = make_row(
            '公司名称', '请输入公司名称', company_val,
            required=is_supplier
        )

        # 职位(供应商无此字段)
        position_input = None
        if not is_supplier:
            pos_val = user_data['position'] if user_data and 'position' in user_data.keys() and user_data['position'] else ''
            position_input = make_row('职位', '请输入职位', pos_val)

        # 联系方式
        contact_val = ''
        if user_data:
            contact_val = user_data['contact_info'] if 'contact_info' in user_data.keys() and user_data['contact_info'] else ''
        contact_input = make_row('联系方式', '请输入联系方式', contact_val)

        # 资质(仅供应商)
        qual_input = None
        if is_supplier:
            qual_val = user_data['qualification'] if user_data and user_data['qualification'] else ''
            qual_input = make_row('资质证明', '请输入资质信息', qual_val)

        layout.addWidget(form_card)
        layout.addStretch()

        # ── 保存按钮 ──────────────────────────────────────────
        save_btn = QPushButton('保存资料')
        save_btn.setFixedHeight(48)  # UI-004
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4; color: white;
                border: none; border-radius: 12px;
                font-size: 14px; font-weight: 600;
            }
            QPushButton:hover { background-color: #4F378B; }
        """)

        def on_save():
            company = company_input.text().strip()
            # 供应商公司名称必填校验
            if is_supplier and not company:
                company_input.setStyleSheet(input_style + 'QLineEdit { border-color: #FF3B30; }')
                QMessageBox.warning(dialog, '提示', '供应商必须填写公司名称')
                return
            try:
                if self.api:
                    if is_supplier:
                        ok, result = self.api.update_supplier_profile(
                            company_name=company,
                            contact_info=contact_input.text().strip(),
                            qualification=qual_input.text().strip() if qual_input else ''
                        )
                    else:
                        ok, result = self.api.update_user_profile(
                            company_name=company,
                            position=position_input.text().strip() if position_input else '',
                            contact_info=contact_input.text().strip()
                        )

                    if not ok:
                        QMessageBox.warning(dialog, '保存失败', str(result or '保存失败'))
                        return

                    me_ok, me_data = self.api.get_me()
                    if me_ok and isinstance(me_data, dict):
                        self.user = dict(me_data.get('data') or self.user)
                    QMessageBox.information(dialog, '完成', '资料已保存')
                    dialog.accept()
                    return

                if is_supplier:
                    self.db.update_supplier_profile(
                        self.user_id,
                        company_name=company,
                        contact_info=contact_input.text().strip(),
                        qualification=qual_input.text().strip() if qual_input else ''
                    )
                else:
                    self.db.update_user_profile(
                        self.user_id,
                        company_name=company,
                        position=position_input.text().strip() if position_input else '',
                        contact_info=contact_input.text().strip()
                    )
                QMessageBox.information(dialog, '完成', '资料已保存')
                dialog.accept()
            except Exception as e:
                QMessageBox.critical(dialog, '保存失败', str(e))

        save_btn.clicked.connect(on_save)
        layout.addWidget(save_btn)
        dialog.exec_()

    def show_messages(self):
        QMessageBox.information(self, '提示', '站内信功能开发中...')

    def change_password(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('修改密码')
        dialog.setFixedSize(self._ui_w(400), self._ui_h(350))
        dialog.setStyleSheet("""
            QDialog {
                background-color: #F6F1FA;
            }
        """)

        layout = QVBoxLayout()
        layout.setSpacing(16)

        title = QLabel('修改密码')
        title.setFont(QFont('.AppleSystemUIFont', 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        layout.addSpacing(20)

        old_pwd_input = QLineEdit()
        old_pwd_input.setPlaceholderText('请输入当前密码')
        old_pwd_input.setEchoMode(QLineEdit.Password)
        old_pwd_input.setFixedHeight(48)
        old_pwd_input.setStyleSheet("""
            QLineEdit {
                background-color: white;
                border: 2px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                font-size: 15px;
            }
            QLineEdit:focus {
                border-color: #6750A4;
            }
        """)
        layout.addWidget(old_pwd_input)

        new_pwd_input = QLineEdit()
        new_pwd_input.setPlaceholderText('请输入新密码(大写字母+小写字母+数字,至少8位)')
        new_pwd_input.setEchoMode(QLineEdit.Password)
        new_pwd_input.setFixedHeight(48)
        new_pwd_input.setStyleSheet(old_pwd_input.styleSheet())
        layout.addWidget(new_pwd_input)

        confirm_pwd_input = QLineEdit()
        confirm_pwd_input.setPlaceholderText('请确认新密码')
        confirm_pwd_input.setEchoMode(QLineEdit.Password)
        confirm_pwd_input.setFixedHeight(48)
        confirm_pwd_input.setStyleSheet(old_pwd_input.styleSheet())
        layout.addWidget(confirm_pwd_input)

        layout.addStretch()

        confirm_btn = QPushButton('确认修改')
        confirm_btn.setFixedHeight(56)  # UI-004 重要按钮  # UI-005
        confirm_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 14px;
                font-size: 17px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #4F378B;
            }
        """)

        def on_confirm():
            old_pwd = old_pwd_input.text()
            new_pwd = new_pwd_input.text()
            confirm_pwd = confirm_pwd_input.text()

            if not old_pwd or not new_pwd or not confirm_pwd:
                QMessageBox.warning(dialog, '提示', '请填写完整信息')
                return

            if new_pwd != confirm_pwd:
                QMessageBox.warning(dialog, '提示', '两次密码不一致')
                return

            import re
            if len(new_pwd) < 8 or not re.search(r'[A-Z]', new_pwd) or not re.search(r'[a-z]', new_pwd) or not re.search(r'[0-9]', new_pwd):
                QMessageBox.warning(dialog, '提示', '密码必须包含大写字母+小写字母+数字,至少8位')
                return

            if old_pwd == new_pwd:
                QMessageBox.warning(dialog, '提示', '新密码不能与当前密码相同')
                return

            if self.api:
                ok, result = self.api.change_password(old_pwd, new_pwd)
                if not ok:
                    QMessageBox.warning(dialog, '提示', str(result or '密码修改失败'))
                    return
                me_ok, me_data = self.api.get_me()
                if me_ok and isinstance(me_data, dict):
                    self.user = dict(me_data.get('data') or self.user)
                QMessageBox.information(dialog, '提示', '密码修改成功!')
                dialog.accept()
                return

            latest_user = self.db.get_user_by_id(self.user_id)
            if not latest_user:
                QMessageBox.warning(dialog, '提示', '用户不存在,请重新登录')
                return

            if not self.db.verify_password(old_pwd, latest_user['password_hash']):
                QMessageBox.warning(dialog, '提示', '当前密码不正确')
                return

            self.db.update_user_password(self.user_id, new_pwd)
            self.user = dict(self.db.get_user_by_id(self.user_id))
            QMessageBox.information(dialog, '提示', '密码修改成功!')
            dialog.accept()

        confirm_btn.clicked.connect(on_confirm)
        layout.addWidget(confirm_btn)

        dialog.setLayout(layout)
        dialog.exec_()

    def create_sidebar(self):
        """创建左侧导航栏:Logo + 导航按钮(图标+文字)"""
        sidebar = QFrame()
        self.sidebar = sidebar
        # UI-002: 响应式侧边栏,默认展开
        self.sidebar_width_expanded = 220 if sys.platform.startswith('win') else 200
        self.sidebar_width_collapsed = 88
        sidebar.setFixedWidth(self.sidebar_width_expanded)
        sidebar.setStyleSheet("""
            QFrame {
                background-color: white;
                border-right: none;
            }
        """)

        layout = QVBoxLayout(sidebar)
        if sys.platform.startswith('win'):
            layout.setContentsMargins(12, 20, 12, 20)
            layout.setSpacing(10)
        else:
            layout.setContentsMargins(8, 20, 8, 20)
            layout.setSpacing(4)

        # Logo 区域:品牌名
        logo_container = QWidget()
        logo_container.setFixedSize(self._ui_w(88), self._ui_h(88))
        logo_layout = QVBoxLayout(logo_container)
        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.setAlignment(Qt.AlignCenter)

        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignCenter)
        logo_label.setFixedSize(self._ui_w(86), self._ui_h(74))

        _logo_candidates = [
            os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'logo.png'),
            os.path.join(os.path.dirname(os.path.dirname(__file__)), 'website', 'images', 'logo.png'),
        ]
        _logo_px = QPixmap()
        for _lp in _logo_candidates:
            if os.path.exists(_lp):
                _logo_px = QPixmap(_lp)
                if not _logo_px.isNull():
                    break

        if not _logo_px.isNull():
            logo_label.setPixmap(_logo_px.scaled(logo_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo_label.setStyleSheet('background: transparent;')
        else:
            logo_label.setText('Lumi\nAI')
            if sys.platform.startswith('win'):
                logo_label.setFont(QFont('Segoe UI', 13, QFont.Bold))
            else:
                logo_label.setFont(QFont('.AppleSystemUIFont', 12, QFont.Bold))
            logo_label.setStyleSheet("""
                color: white;
                background-color: #6750A4;
                border-radius: 14px;
                padding: 2px 2px;
            """)

        logo_layout.addWidget(logo_label, alignment=Qt.AlignCenter)
        layout.addWidget(logo_container, alignment=Qt.AlignHCenter)

        layout.addSpacing(12)

        # 分割线
        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setFixedHeight(1)
        divider.setStyleSheet('background-color: #E8E0F0; border: none;')
        layout.addWidget(divider)

        layout.addSpacing(12)

        # 导航按钮组(互斥选中)
        self._sidebar_buttons = []

        sidebar_icon = 22 if self._ui_scale() < 0.92 else 24
        sidebar_text = 13  # UI-008: 统一使用 13px，保证侧边栏导航文字可读性

        self.home_btn = CompactSidebarButton('home', '工作台', icon_size=sidebar_icon, text_size=sidebar_text)
        self.home_btn.setChecked(True)
        self.home_btn.clicked.connect(lambda: self._switch_sidebar('home'))
        layout.addWidget(self.home_btn, alignment=Qt.AlignHCenter)

        self.library_btn = CompactSidebarButton('library', '生产图库', icon_size=sidebar_icon, text_size=sidebar_text)
        self.library_btn.clicked.connect(lambda: self._switch_sidebar('library'))
        layout.addWidget(self.library_btn, alignment=Qt.AlignHCenter)

        self.lineart_lib_btn = CompactSidebarButton('style_to_lineart', '线稿库', icon_size=sidebar_icon, text_size=sidebar_text)
        self.lineart_lib_btn.clicked.connect(lambda: self._switch_sidebar('lineart_library'))
        layout.addWidget(self.lineart_lib_btn, alignment=Qt.AlignHCenter)

        self.pattern_lib_btn = CompactSidebarButton('pattern_library', '图案库', icon_size=sidebar_icon, text_size=sidebar_text)
        self.pattern_lib_btn.clicked.connect(lambda: self._switch_sidebar('pattern_library'))
        layout.addWidget(self.pattern_lib_btn, alignment=Qt.AlignHCenter)

        self.model_btn = CompactSidebarButton('text_to_style', '模特', icon_size=sidebar_icon, text_size=sidebar_text)
        self.model_btn.clicked.connect(lambda: self._switch_sidebar('custom_model'))
        layout.addWidget(self.model_btn, alignment=Qt.AlignHCenter)

        self.tryon_btn = CompactSidebarButton('fabric_replace', '试穿', icon_size=sidebar_icon, text_size=sidebar_text)
        self.tryon_btn.clicked.connect(lambda: self._switch_sidebar('virtual_tryon'))
        layout.addWidget(self.tryon_btn, alignment=Qt.AlignHCenter)

        # "我的"固定放在最后一个导航位置
        self.my_btn = CompactSidebarButton('my', '我的', icon_size=sidebar_icon, text_size=sidebar_text)
        self.my_btn.clicked.connect(lambda: self._switch_sidebar('my'))
        layout.addWidget(self.my_btn, alignment=Qt.AlignHCenter)

        self.feedback_sidebar_btn = CompactSidebarButton('help', '反馈建议', icon_size=20 if self._ui_scale() < 0.92 else 22, text_size=7 if self._ui_scale() < 0.92 else 8)
        self.feedback_sidebar_btn.clicked.connect(self._open_feedback_from_sidebar)
        layout.addWidget(self.feedback_sidebar_btn, alignment=Qt.AlignHCenter)

        self._sidebar_buttons = [self.home_btn, self.library_btn, self.lineart_lib_btn, self.pattern_lib_btn, self.model_btn, self.tryon_btn, self.my_btn]

        layout.addStretch()

        return sidebar


    def _toggle_sidebar(self):
        """UI-002: 切换侧边栏折叠/展开状态"""
        self.sidebar_collapsed = not self.sidebar_collapsed

        if self.sidebar_collapsed:
            # 折叠状态
            self.sidebar.setFixedWidth(self.sidebar_width_collapsed)
            # 隐藏按钮文字,只显示图标
            for btn in self._sidebar_buttons:
                if hasattr(btn, 'set_expanded'):
                    btn.set_expanded(False)
            if hasattr(self, 'feedback_sidebar_btn') and hasattr(self.feedback_sidebar_btn, 'set_expanded'):
                self.feedback_sidebar_btn.set_expanded(False)
        else:
            # 展开状态
            self.sidebar.setFixedWidth(self.sidebar_width_expanded)
            for btn in self._sidebar_buttons:
                if hasattr(btn, 'set_expanded'):
                    btn.set_expanded(True)
            if hasattr(self, 'feedback_sidebar_btn') and hasattr(self.feedback_sidebar_btn, 'set_expanded'):
                self.feedback_sidebar_btn.set_expanded(True)

    def _switch_sidebar(self, page_name):
        """切换侧边栏选中态并跳转页面"""
        btn_map = {
            'home': self.home_btn,
            'library': self.library_btn,
            'lineart_library': self.lineart_lib_btn,
            'pattern_library': self.pattern_lib_btn,
            'custom_model': self.model_btn,
            'virtual_tryon': self.tryon_btn,
            'my': self.my_btn,
        }
        for key, btn in btn_map.items():
            btn.setChecked(key == page_name)
        self.switch_page(page_name)

    def _open_feedback_from_sidebar(self):
        # 反馈建议为动作按钮,不改变当前页面选中态
        self.show_feedback_contact_dialog()

    def _apply_feature_back_button_style(self, btn):
        """统一功能页返回图标按钮样式,避免箭头被裁切。"""
        if not btn:
            return
        sz = 46 if self._should_apply_windows_profile() else 44
        fs = 24 if self._should_apply_windows_profile() else 22
        btn.setFixedSize(self._ui_w(sz), self._ui_h(sz))
        btn.setText('←')
        btn.setStyleSheet(f'''
            QPushButton {{
                background-color: #F6F1FA;
                color: #1D1D1F;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                font-size: {fs}px;
                font-weight: 600;
                padding: 0 0 2px 0;
            }}
            QPushButton:hover {{
                background-color: #EDE6F4;
                border-color: #D4C6E5;
            }}
            QPushButton:pressed {{
                background-color: #E0D7EA;
            }}
        ''')

    def create_content_area(self):
        content = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        top_bar = self.create_top_bar()
        layout.addWidget(top_bar)

        self.stacked_widget = QStackedWidget()
        self.home_page = self.create_home_page()
        self.my_page = self.create_my_page()
        self.fabric_replace_page = self.create_fabric_replace_page()
        self.pattern_replace_page = self.create_pattern_replace_page()
        self.library_page = self.create_production_library_page()

        self.text_to_style_page = self.create_text_to_style_page()

        self.pattern_extract_page = self.create_pattern_extract_page()
        self.garment_extract_page = self.create_garment_extract_page()
        self.style_lineart_page = self.create_style_lineart_page()
        self.lineart_to_style_page = self.create_lineart_to_style_page()
        self.pattern_export_page = self.create_pattern_export_page()
        self.realtime_design_page = self.create_realtime_design_page()
        self.style_remodel_page = self.create_style_remodel_page()
        self.fabric_to_style_page = self.create_fabric_to_style_page()

        self.pattern_library_page = self.create_pattern_library_page()
        self.lineart_library_page = self.create_lineart_library_page()
        self.custom_model_page = self.create_custom_model_page()
        self.virtual_tryon_page = self.create_virtual_tryon_page()

        self.stacked_widget.addWidget(self.home_page)           # index 0
        self.stacked_widget.addWidget(self.my_page)             # index 1
        self.stacked_widget.addWidget(self.fabric_replace_page) # index 2
        self.stacked_widget.addWidget(self.pattern_replace_page)# index 3
        self.stacked_widget.addWidget(self.library_page)        # index 4
        self.stacked_widget.addWidget(self.text_to_style_page)  # index 5
        self.stacked_widget.addWidget(self.pattern_extract_page)# index 6
        self.stacked_widget.addWidget(self.pattern_library_page)# index 7
        self.stacked_widget.addWidget(self.style_lineart_page)  # index 8
        self.stacked_widget.addWidget(self.lineart_to_style_page)# index 9
        self.stacked_widget.addWidget(self.pattern_export_page) # index 10
        self.stacked_widget.addWidget(self.realtime_design_page)# index 11
        self.stacked_widget.addWidget(self.garment_extract_page)# index 12
        self.stacked_widget.addWidget(self.style_remodel_page)  # index 13
        self.stacked_widget.addWidget(self.lineart_library_page)# index 14
        self.stacked_widget.addWidget(self.custom_model_page)   # index 15
        self.stacked_widget.addWidget(self.virtual_tryon_page)  # index 16
        self.stacked_widget.addWidget(self.fabric_to_style_page)# index 17

        layout.addWidget(self.stacked_widget, 1)

        content.setLayout(layout)
        return content

    def create_top_bar(self):
        """创建顶部栏:页面标题 + 余额 + 用户头像/用户名"""
        bar = QFrame()
        self.top_bar = bar
        bar.setFixedHeight(86 if sys.platform.startswith('win') else 60)
        bar.setStyleSheet("""
            QFrame {
                background-color: transparent;
                border-bottom: 1px solid #E8E0F0;
            }
        """)

        layout = QHBoxLayout(bar)
        if sys.platform.startswith('win'):
            layout.setContentsMargins(8, 0, 8, 0)
            layout.setSpacing(10)
        else:
            layout.setContentsMargins(4, 0, 4, 0)
            layout.setSpacing(0)

        # UI-002: 侧边栏折叠/展开按钮
        self.sidebar_toggle_btn = QPushButton('☰')
        self.sidebar_toggle_btn.setFixedSize(40, 40)
        self.sidebar_toggle_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #1D1D1F;
                border: none;
                border-radius: 8px;
                font-size: 20px;
            }
            QPushButton:hover {
                background-color: #F6F1FA;
            }
        """)
        self.sidebar_toggle_btn.clicked.connect(self._toggle_sidebar)
        layout.addWidget(self.sidebar_toggle_btn)

        # 页面标题
        self.top_bar_title = QLabel('工作台')
        if sys.platform.startswith('win'):
            self.top_bar_title.setFont(QFont('Microsoft YaHei', 22, QFont.Medium))
        else:
            self.top_bar_title.setFont(QFont('.AppleSystemUIFont', 17, QFont.Medium))
        self.top_bar_title.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(self.top_bar_title)

        layout.addStretch()

        # 余额显示：与右侧按钮保持同高度/同字号视觉节奏
        # UI-004: 统一按钮高度为 48px
        action_btn_h = 48
        action_font_size = 15
        action_padding = '0 16px'

        balance_container = QFrame()
        balance_container.setObjectName('balanceContainer')
        balance_container.setFixedHeight(action_btn_h)
        balance_container.setMinimumWidth(190 if sys.platform.startswith('win') else 136)
        balance_container.setStyleSheet("""
            QFrame#balanceContainer {
                background-color: #F6F1FA;
                border-radius: 10px;
                border: 1px solid #E8E0F0;
            }
            QFrame#balanceContainer QLabel {
                background: transparent;
                border: none;
            }
        """)
        balance_layout = QHBoxLayout(balance_container)
        if sys.platform.startswith('win'):
            balance_layout.setContentsMargins(18, 0, 18, 0)
            balance_layout.setSpacing(8)
        else:
            balance_layout.setContentsMargins(12, 0, 12, 0)
            balance_layout.setSpacing(4)

        coin_label = QLabel('◈')
        coin_label.setFont(QFont('.AppleSystemUIFont', max(11, action_font_size - 1), QFont.Medium))
        coin_label.setStyleSheet('color: #FF9500;')
        balance_layout.addWidget(coin_label)

        self.balance_label = QLabel(self._format_balance(self.user.get('balance', 0)))
        self.balance_label.setFont(QFont('Segoe UI', action_font_size, QFont.DemiBold) if sys.platform.startswith('win') else QFont('.AppleSystemUIFont', action_font_size, QFont.Medium))
        self.balance_label.setStyleSheet('color: #1D1D1F;')
        balance_layout.addWidget(self.balance_label)

        unit_label = QLabel('点')
        unit_label.setFont(QFont('Microsoft YaHei', action_font_size, QFont.Medium) if sys.platform.startswith('win') else QFont('.AppleSystemUIFont', action_font_size, QFont.Medium))
        unit_label.setStyleSheet('color: #5F5F5F;')
        balance_layout.addWidget(unit_label)

        layout.addWidget(balance_container)
        layout.addSpacing(8)


        buy_btn = QPushButton('购买充值点')
        buy_btn.setFixedHeight(action_btn_h)
        buy_font_size = action_font_size
        buy_padding = action_padding
        buy_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #E8DEF8;
                color: #4F378B;
                border: 1px solid #D0BCFF;
                border-radius: 10px;
                font-size: {buy_font_size}px;
                font-weight: 800;
                padding: {buy_padding};
            }}
            QPushButton:hover {{ background-color: #D9CCE8; }}
        """)
        buy_btn.clicked.connect(lambda: webbrowser.open('https://www.820faka.cn//links/9039B84F'))
        layout.addWidget(buy_btn)
        layout.addSpacing(8)

        top_recharge_btn = QPushButton('充值点充值')
        top_recharge_btn.setFixedHeight(action_btn_h)
        recharge_font_size = action_font_size
        recharge_padding = action_padding
        top_recharge_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #6750A4;
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                font-size: {recharge_font_size}px;
                font-weight: 800;
                padding: {recharge_padding};
            }}
            QPushButton:hover {{ background-color: #4F378B; }}
        """)
        top_recharge_btn.clicked.connect(self.open_recharge_dialog)
        layout.addWidget(top_recharge_btn)

        layout.addSpacing(16)

        # 用户头像 + 用户名
        user_area = QWidget()
        user_layout = QHBoxLayout(user_area)
        user_layout.setContentsMargins(0, 0, 0, 0)
        user_layout.setSpacing(8)

        # 头像:首字母圆形
        self.avatar_btn = QPushButton(self.user['username'][0].upper())
        avatar_size = 48 if sys.platform.startswith('win') else 36
        self.avatar_btn.setFixedSize(avatar_size, avatar_size)
        avatar_radius = avatar_size // 2
        avatar_font_size = 20 if sys.platform.startswith('win') else 18
        self.avatar_btn.setStyleSheet(f"""
            QPushButton {{
                border: none;
                background: #6750A4;
                border-radius: {avatar_radius}px;
                color: white;
                font-size: {avatar_font_size}px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background: #4F378B;
            }}
        """)
        user_layout.addWidget(self.avatar_btn)

        username_label = QLabel(self.user['username'])
        if sys.platform.startswith('win'):
            username_label.setFont(QFont('Microsoft YaHei', 12, QFont.Medium))
        else:
            username_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        username_label.setStyleSheet('color: #1D1D1F;')
        user_layout.addWidget(username_label)

        layout.addWidget(user_area)

        return bar

    def _show_hover_preview(self, anchor_widget, image_path, parent_widget, global_pos=None):
        if not image_path or not os.path.exists(image_path):
            return
        if not hasattr(self, '_history_hover_preview'):
            self._history_hover_preview = QLabel(parent_widget)
            self._history_hover_preview.setWindowFlags(Qt.ToolTip)
            self._history_hover_preview.setStyleSheet('QLabel{background:#111827;border:1px solid #374151;border-radius:8px;padding:4px;}')
        px = QPixmap(image_path)
        if px.isNull():
            return
        scaled = px.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._history_hover_preview.setPixmap(scaled)
        self._history_hover_preview.resize(scaled.size() + QSize(8, 8))
        pos = global_pos if global_pos is not None else QCursor.pos()
        self._history_hover_preview.move(pos + QPoint(16, 16))
        self._history_hover_preview.show()

    def _bind_history_hover_preview(self, widget, image_path, parent_widget):
        if not image_path:
            return
        widget.setMouseTracking(True)
        widget.enterEvent = (lambda _event, w=widget, p=image_path, pw=parent_widget: self._show_hover_preview(w, p, pw))
        widget.mouseMoveEvent = (lambda event, w=widget, p=image_path, pw=parent_widget: self._show_hover_preview(w, p, pw, event.globalPos()))
        widget.leaveEvent = (lambda _event: self._history_hover_preview.hide() if hasattr(self, '_history_hover_preview') else None)

    def create_home_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 12)
        content_layout.setSpacing(20)

        tools_section = self.create_tools_section()
        content_layout.addWidget(tools_section)
        content_layout.addStretch()

        scroll.setWidget(content)
        layout.addWidget(scroll)

        page.setLayout(layout)
        return page

    def create_pattern_replace_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)

        left_panel = QWidget()
        # UI-008: 响应式布局，移除固定宽度，使用最小/最大宽度限制
        left_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        left_panel.setMinimumWidth(480)  # 最小宽度保护
        left_panel.setMaximumWidth(680)  # 最大宽度限制，避免过宽
        left_panel.setStyleSheet('background-color: white;')
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(40, 40, 12, 40)
        left_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #F6F1FA;
                width: 10px;
                margin: 0px 0px 0px 0px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background-color: #C7C7CC;
                min-height: 40px;
                border-radius: 5px;
                margin: 1px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #5F5F5F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """ + SCROLLBAR_STYLE)

        content = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setSpacing(24)
        content_layout.setContentsMargins(0, 0, 0, 0)

        header = QWidget()
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)

        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_layout.addWidget(back_btn)

        header_title = QLabel('款式替换印花')
        header_title.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        header_title.setStyleSheet('color: #1D1D1F;')
        header_layout.addWidget(header_title)
        header_layout.addStretch()

        header.setLayout(header_layout)
        content_layout.addWidget(header)

        style_upload = QVBoxLayout()
        style_upload.setSpacing(10)

        style_label = QLabel('款式图*')
        style_label.setFont(get_font('md', QFont.Medium))
        style_label.setStyleSheet('color: #1D1D1F;')
        style_upload.addWidget(style_label)

        self.pattern_style_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.pattern_style_area.setFixedHeight(400)

        def on_pattern_style_changed(pixmap):
            img_path = self.pattern_style_area.current_image_path
            if not hasattr(self, 'style_history_paths'):
                self.style_history_paths = []
            if img_path and img_path not in self.style_history_paths:
                self.style_history.insert(0, pixmap)
                self.style_history_paths.insert(0, img_path)
                self.update_pattern_style_history()

        self.pattern_style_area.image_changed.connect(on_pattern_style_changed)
        style_upload.addWidget(self.pattern_style_area)

        pattern_history_label = QLabel('历史款式图')
        pattern_history_label.setFont(get_font('sm', QFont.Medium))
        pattern_history_label.setStyleSheet('color: #5F5F5F;')
        style_upload.addWidget(pattern_history_label)

        style_history_scroll = QScrollArea()
        style_history_scroll.setWidgetResizable(True)
        style_history_scroll.setFrameShape(QFrame.NoFrame)
        style_history_scroll.setMinimumHeight(100)
        style_history_scroll.setMaximumHeight(118)
        style_history_scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:horizontal {
                border: none;
                background-color: #F6F1FA;
                height: 8px;
                margin: 0px 0px 0px 0px;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal {
                background-color: #C7C7CC;
                min-width: 40px;
                border-radius: 4px;
                margin: 1px;
            }
            QScrollBar:vertical {
                width: 0px;
            }
        """)

        style_history_container = QWidget()
        style_history_container.setMinimumHeight(100)
        self.pattern_style_history_layout = QHBoxLayout()
        self.pattern_style_history_layout.setContentsMargins(0, 0, 0, 0)
        self.pattern_style_history_layout.setSpacing(8)
        self.pattern_style_history_layout.addStretch()
        style_history_container.setLayout(self.pattern_style_history_layout)
        style_history_scroll.setWidget(style_history_container)
        style_upload.addWidget(style_history_scroll)

        content_layout.addLayout(style_upload)

        pattern_upload = QVBoxLayout()
        pattern_upload.setSpacing(10)

        pattern_label = QLabel('印花图*')
        pattern_label.setFont(get_font('md', QFont.Medium))
        pattern_label.setStyleSheet('color: #1D1D1F;')
        pattern_upload.addWidget(pattern_label)

        self.pattern_pattern_area = DragDropUploadArea('点击或拖拽上传印花', save_dir=self.fabric_images_dir)
        self.pattern_pattern_area.setFixedHeight(200)

        def on_pattern_changed(pixmap):
            img_path = self.pattern_pattern_area.current_image_path
            if not hasattr(self, 'fabric_history_paths'):
                self.fabric_history_paths = []
            if img_path and img_path not in self.fabric_history_paths:
                self.fabric_history.insert(0, pixmap)
                self.fabric_history_paths.insert(0, img_path)
                self.update_pattern_history()

        self.pattern_pattern_area.image_changed.connect(on_pattern_changed)
        pattern_upload.addWidget(self.pattern_pattern_area)

        pattern_history_title = QLabel('历史印花图')
        pattern_history_title.setFont(get_font('sm', QFont.Medium))
        pattern_history_title.setStyleSheet('color: #5F5F5F;')
        pattern_upload.addWidget(pattern_history_title)

        pattern_history_scroll = QScrollArea()
        pattern_history_scroll.setWidgetResizable(True)
        pattern_history_scroll.setFrameShape(QFrame.NoFrame)
        pattern_history_scroll.setMinimumHeight(100)
        pattern_history_scroll.setMaximumHeight(100)
        pattern_history_scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:horizontal {
                border: none;
                background-color: #F6F1FA;
                height: 8px;
                margin: 0px 0px 0px 0px;
                border-radius: 4px;
            }
            QScrollBar::handle:horizontal {
                background-color: #C7C7CC;
                min-width: 40px;
                border-radius: 4px;
                margin: 1px;
            }
            QScrollBar:vertical {
                width: 0px;
            }
        """)

        pattern_history_container = QWidget()
        pattern_history_container.setMinimumHeight(100)
        self.pattern_pattern_history_layout = QHBoxLayout()
        self.pattern_pattern_history_layout.setContentsMargins(0, 0, 0, 0)
        self.pattern_pattern_history_layout.setSpacing(8)
        self.pattern_pattern_history_layout.addStretch()
        pattern_history_container.setLayout(self.pattern_pattern_history_layout)
        pattern_history_scroll.setWidget(pattern_history_container)
        pattern_upload.addWidget(pattern_history_scroll)

        pattern_lib_title = QLabel('图案库')
        pattern_lib_title.setFont(get_font('sm', QFont.Medium))
        pattern_lib_title.setStyleSheet('color: #5F5F5F;')
        pattern_upload.addWidget(pattern_lib_title)

        pattern_lib_scroll = QScrollArea()
        pattern_lib_scroll.setWidgetResizable(True)
        pattern_lib_scroll.setFrameShape(QFrame.NoFrame)
        pattern_lib_scroll.setMinimumHeight(100)
        pattern_lib_scroll.setMaximumHeight(100)
        pattern_lib_scroll.setStyleSheet("""
            QScrollArea { background-color: transparent; border: none; }
            QScrollBar:horizontal { border: none; background-color: #F6F1FA; height: 8px; border-radius: 4px; }
            QScrollBar::handle:horizontal { background-color: #C7C7CC; min-width: 40px; border-radius: 4px; margin: 1px; }
            QScrollBar:vertical { width: 0px; }
        """)

        pattern_lib_container = QWidget()
        pattern_lib_container.setMinimumHeight(100)
        self.pattern_library_history_layout = QHBoxLayout()
        self.pattern_library_history_layout.setContentsMargins(0, 0, 0, 0)
        self.pattern_library_history_layout.setSpacing(8)
        self.pattern_library_history_layout.addStretch()
        pattern_lib_container.setLayout(self.pattern_library_history_layout)
        pattern_lib_scroll.setWidget(pattern_lib_container)
        pattern_upload.addWidget(pattern_lib_scroll)

        content_layout.addLayout(pattern_upload)

        params_section = QVBoxLayout()
        params_section.setSpacing(12)

        material_label = QLabel('面料材质')
        material_label.setFont(get_font('md', QFont.Medium))
        material_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(material_label)

        material_input = QLineEdit()
        material_input.setPlaceholderText('例如:真丝、棉、涤纶、亚麻等')
        material_input.setFixedHeight(48)  # UI-005
        material_input.setStyleSheet("""
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                font-size: 15px;
                color: #1D1D1F;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """)
        params_section.addWidget(material_input)

        weight_label = QLabel('面料克重 (g/m2)')
        weight_label.setFont(get_font('md', QFont.Medium))
        weight_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(weight_label)

        weight_input = QLineEdit()
        weight_input.setPlaceholderText('请输入纯数字,例如:180')
        weight_input.setFixedHeight(48)  # UI-005
        weight_input.setStyleSheet("""
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                font-size: 15px;
                color: #1D1D1F;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """)
        params_section.addWidget(weight_input)

        print_size_label = QLabel('印花尺寸')
        print_size_label.setFont(get_font('md', QFont.Medium))
        print_size_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(print_size_label)

        print_size_layout = QHBoxLayout()
        print_size_layout.setSpacing(12)

        print_width_input = QLineEdit()
        print_width_input.setPlaceholderText('宽 (cm)')
        print_width_input.setFixedHeight(48)  # UI-005
        print_width_input.setStyleSheet("""
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                font-size: 15px;
                color: #1D1D1F;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """)
        print_size_layout.addWidget(print_width_input)

        print_height_input = QLineEdit()
        print_height_input.setPlaceholderText('高 (cm)')
        print_height_input.setFixedHeight(48)  # UI-005
        print_height_input.setStyleSheet("""
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                font-size: 15px;
                color: #1D1D1F;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """)
        print_size_layout.addWidget(print_height_input)

        params_section.addLayout(print_size_layout)

        color_option_label = QLabel('衣服颜色')
        color_option_label.setFont(get_font('md', QFont.Medium))
        color_option_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(color_option_label)

        color_option_layout = QHBoxLayout()
        color_option_layout.setSpacing(20)

        self.color_option_group = QButtonGroup()

        keep_color_btn = QRadioButton('不改变衣服颜色')
        keep_color_btn.setFont(get_font('base'))
        keep_color_btn.setStyleSheet("""
            QRadioButton {
                color: #1D1D1F;
                spacing: 8px;
            }
            QRadioButton::indicator {
                width: 24px;
                height: 24px;
                border-radius: 12px;
                border: 2px solid #D1D1D6;
                background-color: white;
            }
            QRadioButton::indicator:hover {
                border-color: #6750A4;
            }
            QRadioButton::indicator:checked {
                border-color: #6750A4;
                background-color: #6750A4;
            }
        """)
        keep_color_btn.setChecked(True)
        self.color_option_group.addButton(keep_color_btn, 0)
        color_option_layout.addWidget(keep_color_btn)

        change_color_btn = QRadioButton('改变衣服颜色')
        change_color_btn.setFont(get_font('base'))
        change_color_btn.setStyleSheet("""
            QRadioButton {
                color: #1D1D1F;
                spacing: 8px;
            }
            QRadioButton::indicator {
                width: 24px;
                height: 24px;
                border-radius: 12px;
                border: 2px solid #D1D1D6;
                background-color: white;
            }
            QRadioButton::indicator:hover {
                border-color: #6750A4;
            }
            QRadioButton::indicator:checked {
                border-color: #6750A4;
                background-color: #6750A4;
            }
        """)
        self.color_option_group.addButton(change_color_btn, 1)
        color_option_layout.addWidget(change_color_btn)

        color_option_layout.addStretch()
        params_section.addLayout(color_option_layout)

        content_layout.addLayout(params_section)

        advanced_section = QVBoxLayout()
        advanced_section.setSpacing(10)

        garment_mode_lbl = QLabel('服装输入模式')
        garment_mode_lbl.setFont(get_font('md', QFont.Medium))
        garment_mode_lbl.setStyleSheet('color: #1D1D1F;')
        advanced_section.addWidget(garment_mode_lbl)
        garment_mode_row = QHBoxLayout()
        self.fabric_garment_mode_group = QButtonGroup(self)
        for i, (mk, mt) in enumerate([('single', '单件'), ('split', '上装+下装'), ('fullpiece', '连衣/连体')]):
            b = QPushButton(mt)
            b.setCheckable(True)
            b.mode_key = mk
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.fabric_garment_mode_group.addButton(b, i)
            garment_mode_row.addWidget(b)
        garment_mode_row.addStretch()
        advanced_section.addLayout(garment_mode_row)

        silhouette_lbl = QLabel('廓形约束')
        silhouette_lbl.setFont(get_font('md', QFont.Medium))
        silhouette_lbl.setStyleSheet('color: #1D1D1F;')
        advanced_section.addWidget(silhouette_lbl)
        silhouette_row = QHBoxLayout()
        self.fabric_silhouette_group = QButtonGroup(self)
        for i, (sk, st) in enumerate([('H', 'H型'), ('A', 'A型'), ('X', 'X型'), ('COCOON', '茧型')]):
            b = QPushButton(st)
            b.setCheckable(True)
            b.silhouette_key = sk
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.fabric_silhouette_group.addButton(b, i)
            silhouette_row.addWidget(b)
        silhouette_row.addStretch()
        advanced_section.addLayout(silhouette_row)

        style_lbl = QLabel('风格基因')
        style_lbl.setFont(get_font('md', QFont.Medium))
        style_lbl.setStyleSheet('color: #1D1D1F;')
        advanced_section.addWidget(style_lbl)
        style_row = QHBoxLayout()
        self.fabric_style_gene_group = QButtonGroup(self)
        for i, (gk, gt) in enumerate([('minimal_luxury', '极简高级'), ('french_relaxed', '法式松弛'), ('neo_chinese', '新中式'), ('elegant_premium', '贵气优雅')]):
            b = QPushButton(gt)
            b.setCheckable(True)
            b.gene_key = gk
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.fabric_style_gene_group.addButton(b, i)
            style_row.addWidget(b)
        style_row.addStretch()
        advanced_section.addLayout(style_row)

        pose_lbl = QLabel('人体姿态约束')
        pose_lbl.setFont(get_font('md', QFont.Medium))
        pose_lbl.setStyleSheet('color: #1D1D1F;')
        advanced_section.addWidget(pose_lbl)
        pose_row = QHBoxLayout()
        self.fabric_body_pose_group = QButtonGroup(self)
        for i, (pk, pt) in enumerate([('static', '静态站姿'), ('walk', '走动态'), ('turn', '转身动态')]):
            b = QPushButton(pt)
            b.setCheckable(True)
            b.pose_key = pk
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.fabric_body_pose_group.addButton(b, i)
            pose_row.addWidget(b)
        pose_row.addStretch()
        advanced_section.addLayout(pose_row)

        content_layout.addLayout(advanced_section)

        count_section = QVBoxLayout()
        count_section.setSpacing(10)

        part_label = QLabel('替换范围')
        part_label.setFont(get_font('sm', QFont.Medium))
        part_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(part_label)

        part_btn_layout = QHBoxLayout()
        part_btn_layout.setSpacing(12)
        self.fabric_part_group = QButtonGroup()
        for i, (part_key, part_name) in enumerate([('full', '全身'), ('upper', '上装'), ('lower', '下装')]):
            btn = QPushButton(part_name)
            btn.setFixedHeight(48)  # UI-004
            btn.setCheckable(True)
            btn.part_key = part_key
            if i == 0:
                btn.setChecked(True)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #FAFAFA;
                    color: #1D1D1F;
                    border: 1px solid #E0D7EA;
                    border-radius: 10px;
                    font-size: 14px;
                    padding: 0 14px;
                }
                QPushButton:hover {
                    background-color: #F6F1FA;
                }
                QPushButton:checked {
                    background-color: #6750A4;
                    color: white;
                    border-color: #6750A4;
                }
            """)
            self.fabric_part_group.addButton(btn, i)
            part_btn_layout.addWidget(btn)
        part_btn_layout.addStretch()
        count_section.addLayout(part_btn_layout)

        count_label = QLabel('生成数量')
        count_label.setFont(get_font('sm', QFont.Medium))
        count_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(count_label)

        count_btn_layout = QHBoxLayout()
        count_btn_layout.setSpacing(12)

        self.pattern_count_group = QButtonGroup()
        for i in range(1, 5):
            btn = QPushButton(str(i))
            btn.setFixedSize(self._ui_w(72), self._ui_h(48))
            btn.setCheckable(True)
            if i == 1:
                btn.setChecked(True)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #FAFAFA;
                    color: #1D1D1F;
                    border: 1px solid #E0D7EA;
                    border-radius: 10px;
                    font-size: 17px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #F6F1FA;
                }
                QPushButton:checked {
                    background-color: #6750A4;
                    color: white;
                    border-color: #6750A4;
                }
            """)
            self.pattern_count_group.addButton(btn, i)
            count_btn_layout.addWidget(btn)

        count_btn_layout.addStretch()
        count_section.addLayout(count_btn_layout)

        quality_label = QLabel('生成清晰度')
        quality_label.setFont(get_font('md', QFont.Medium))
        quality_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(quality_label)
        self.pattern_quality_group, pattern_quality_row = self._create_quality_selector('#6750A4')
        count_section.addLayout(pattern_quality_row)
        content_layout.addLayout(count_section)

        def on_generate_pattern():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return

            self.sync_prompt_templates()
            if not self.pattern_style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传款式图!')
                return
            if not self.pattern_pattern_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传印花图!')
                return

            style_path = self.pattern_style_area.current_image_path
            pattern_path = self.pattern_pattern_area.current_image_path

            if not style_path or not pattern_path:
                QMessageBox.warning(page, '提示', '请重新上传图片,确保图片路径正确!')
                return

            material = material_input.text().strip()
            weight = weight_input.text().strip()
            print_width = print_width_input.text().strip()
            print_height = print_height_input.text().strip()

            try:
                weight_num = int(weight) if weight else 0
            except:
                weight_num = 0

            try:
                print_width_num = float(print_width) if print_width else 0
            except:
                print_width_num = 0

            try:
                print_height_num = float(print_height) if print_height else 0
            except:
                print_height_num = 0

            change_color = self.color_option_group.checkedId() == 1

            print_info = {
                'material': material,
                'composition': material,
                'weight': weight_num,
                'print_width': print_width_num,
                'print_height': print_height_num,
                'print_size': f'{print_width_num}cm × {print_height_num}cm' if print_width_num and print_height_num else (f'{print_width_num}cm' if print_width_num else '未提供'),
                'change_color': change_color,
                'quality': self._selected_quality(getattr(self, 'pattern_quality_group', None)),
                'material_info': {
                    'name': material,
                    'composition': material,
                    'weight': str(weight_num) if weight_num else '',
                }
            }

            num_images = self.pattern_count_group.checkedId()
            if num_images == -1:
                num_images = 1

            quality_key = self._selected_quality(getattr(self, 'pattern_quality_group', None))
            is_retry = self._scene_generate_count.get('print_replace', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='款式替换印花',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['print_replace'] = self._scene_generate_count.get('print_replace', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '印花替换')
            if billing_ticket is None:
                return

            # 后台生成:结果区首位显示 loading
            self._show_grid_loading(self.pattern_result_layout, count=max(1, num_images))

            def on_finished(image_paths):
                self._clear_pending_slots('pattern')
                self.pattern_qc_status = dict(getattr(self.ai_model, 'last_print_qc', {'passed': True, 'reasons': [], 'stage': 'none'}))
                from datetime import datetime
                real_count = 0
                mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        # 不展示 mock 占位图,失败时保持历史结果不变
                        if os.path.basename(img_path).startswith('mock_'):
                            mock_count += 1
                            continue
                        pixmap = QPixmap(img_path)
                        if not pixmap.isNull():
                            if pixmap not in self.generated_history:
                                self.generated_history.insert(0, pixmap)
                            real_count += 1
                            try:
                                import uuid
                                now = datetime.now()
                                timestamp = now.strftime('%Y%m%d_%H%M%S')
                                ext = os.path.splitext(img_path)[1] or '.png'
                                saved_filename = f"{timestamp}_{uuid.uuid4()}{ext}"
                                saved_path = os.path.join(self.generated_images_dir, saved_filename)
                                pixmap.save(saved_path)
                                if not hasattr(self, 'generated_history_paths'):
                                    self.generated_history_paths = []
                                self.generated_history_paths.insert(0, saved_path)
                            except Exception as e:
                                print(f"保存生成图片失败: {e}")
                self.update_pattern_generated_images()
                total_shown = real_count + mock_count
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='印花替换未生成真实图片'
                )
                self._record_generation_feedback(
                    'print_replace',
                    {
                        'print_info': print_info,
                        'num_images': num_images,
                        'quality': quality_key,
                    },
                    [p for p in image_paths if os.path.exists(p)],
                    physics_score=0.85 if real_count > 0 else 0.3,
                    structure_score=0.9 if real_count > 0 else 0.35,
                    style_score=0.82 if real_count > 0 else 0.4,
                    regenerated=(real_count == 0),
                )
                self._maybe_auto_rollback_strategy('print_replace')
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张图片!')
                elif real_count > 0 and mock_count > 0:
                    QMessageBox.warning(page, '部分成功', f'生成 {real_count} 张真实图片,{mock_count} 张为占位图(请检查网络、模型服务状态或管理员配置)。')
                elif total_shown > 0:
                    QMessageBox.warning(page, 'AI 未返回真实图片', f'已走完流程,但没有生成真实图片(展示了 {mock_count} 张占位图)。请检查网络、模型服务返回与管理员配置。')
                else:
                    QMessageBox.warning(page, '提示', '生成已完成,但没有拿到可显示的图片文件。')
                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            def on_error(error_msg):
                self._clear_pending_slots('pattern')
                self._refund_generation_balance(billing_ticket, reason=f'印花替换失败:{error_msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{error_msg}')
                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            self.current_worker = GenerateWorker(
                self.ai_model,
                style_path,
                pattern_path,
                print_info,
                num_images
            )
            self.current_worker.print_replace_mode = True
            self.current_worker.finished.connect(on_finished)
            self.current_worker.error.connect(on_error)
            self.current_worker.start()

        def on_generate_fabric():
            print("DEBUG: on_generate_fabric 被调用")
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return

            self.sync_prompt_templates()
            if not self.style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传款式图!')
                return
            if not self.fabric_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传面料图!')
                return

            style_path = self.style_area.current_image_path
            fabric_path = self.fabric_area.current_image_path
            if not style_path or not fabric_path:
                QMessageBox.warning(page, '提示', '请重新上传图片,确保图片路径正确!')
                return

            selected_part_btn = self.fabric_part_group.checkedButton() if hasattr(self, 'fabric_part_group') else None
            replace_part = selected_part_btn.part_key if selected_part_btn and hasattr(selected_part_btn, 'part_key') else 'full'
            silhouette_btn = self.fabric_silhouette_group.checkedButton() if hasattr(self, 'fabric_silhouette_group') else None
            style_gene_btn = self.fabric_style_gene_group.checkedButton() if hasattr(self, 'fabric_style_gene_group') else None
            pose_btn = self.fabric_body_pose_group.checkedButton() if hasattr(self, 'fabric_body_pose_group') else None
            garment_mode_btn = self.fabric_garment_mode_group.checkedButton() if hasattr(self, 'fabric_garment_mode_group') else None

            fabric_info = {
                'name': desc_input.text().strip(),
                'composition': composition_input.text().strip(),
                'weight': weight_input.text().strip(),
                'size': (f"{size_w_input.text().strip()}x{size_h_input.text().strip()}cm" if (size_w_input.text().strip() and size_h_input.text().strip()) else (f"{size_w_input.text().strip()}cm" if size_w_input.text().strip() else '')),
                'replace_part': replace_part,
                'lock_color': self.fabric_lock_color_chk.isChecked() if hasattr(self, 'fabric_lock_color_chk') else True,
                'supplier': getattr(self, '_current_fabric_supplier', ''),
                'quality': self._selected_quality(getattr(self, 'fabric_quality_group', None)),
                'silhouette': silhouette_btn.silhouette_key if silhouette_btn and hasattr(silhouette_btn, 'silhouette_key') else 'H',
                'style_gene': style_gene_btn.gene_key if style_gene_btn and hasattr(style_gene_btn, 'gene_key') else 'minimal_luxury',
                'body_pose': pose_btn.pose_key if pose_btn and hasattr(pose_btn, 'pose_key') else 'static',
                'garment_mode': garment_mode_btn.mode_key if garment_mode_btn and hasattr(garment_mode_btn, 'mode_key') else 'single'
            }

            num_images = self.count_group.checkedId()
            if num_images == -1:
                num_images = 1

            quality_key = self._selected_quality(getattr(self, 'fabric_quality_group', None))
            is_retry = self._scene_generate_count.get('fabric_replace', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='款式替换面料',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['fabric_replace'] = self._scene_generate_count.get('fabric_replace', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '面料替换')
            if billing_ticket is None:
                return

            print(f"DEBUG: 准备显示 loading, result_layout={self.result_layout}")
            # 后台生成:结果区首位显示 loading
            self._show_grid_loading(self.result_layout, count=max(1, num_images))
            print("DEBUG: loading 已显示")

            def on_finished(image_paths):
                self._clear_pending_slots('fabric')
                from datetime import datetime
                real_count = 0
                mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        # 不展示 mock 占位图,失败时保持历史结果不变
                        if os.path.basename(img_path).startswith('mock_'):
                            mock_count += 1
                            continue
                        pixmap = QPixmap(img_path)
                        if not pixmap.isNull():
                            self.generated_history.insert(0, pixmap)
                            real_count += 1
                            try:
                                import uuid
                                now = datetime.now()
                                timestamp = now.strftime('%Y%m%d_%H%M%S')
                                ext = os.path.splitext(img_path)[1] or '.png'
                                saved_filename = f"{timestamp}_{uuid.uuid4()}{ext}"
                                saved_path = os.path.join(self.generated_images_dir, saved_filename)
                                pixmap.save(saved_path)
                                if not hasattr(self, 'generated_history_paths'):
                                    self.generated_history_paths = []
                                self.generated_history_paths.insert(0, saved_path)
                            except Exception as e:
                                print(f"保存生成图片失败: {e}")

                self.update_generated_images()
                total_shown = real_count + mock_count
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='面料替换未生成真实图片'
                )
                self._record_generation_feedback(
                    'fabric_replace',
                    {
                        'fabric_info': fabric_info,
                        'num_images': num_images,
                        'quality': quality_key,
                    },
                    [p for p in image_paths if os.path.exists(p)],
                    physics_score=0.9 if real_count > 0 else 0.3,
                    structure_score=0.88 if real_count > 0 else 0.35,
                    style_score=0.86 if real_count > 0 else 0.4,
                    regenerated=(real_count == 0),
                )
                self._maybe_auto_rollback_strategy('fabric_replace')
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张图片!')
                elif real_count > 0 and mock_count > 0:
                    QMessageBox.warning(page, '部分成功', f'生成 {real_count} 张真实图片,{mock_count} 张为占位图(请检查 API Key/网络)。')
                elif total_shown > 0:
                    QMessageBox.warning(page, 'AI 未返回真实图片', f'已走完流程,但没有生成真实图片(展示了 {mock_count} 张占位图)。请检查网络、模型服务返回与管理员配置。')
                else:
                    QMessageBox.warning(page, '提示', '生成已完成,但没有拿到可显示的图片文件。')

                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            def on_error(error_msg):
                self._clear_pending_slots('fabric')
                self._refund_generation_balance(billing_ticket, reason=f'面料替换失败:{error_msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{error_msg}')
                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            self.current_worker = GenerateWorker(
                self.ai_model,
                style_path,
                fabric_path,
                fabric_info,
                num_images
            )
            self.current_worker.print_replace_mode = False
            self.current_worker.finished.connect(on_finished)
            self.current_worker.error.connect(on_error)
            print("DEBUG: GenerateWorker 启动")
            self.current_worker.start()
            print("DEBUG: GenerateWorker.start() 已调用")

        generate_btn = QPushButton('开始生成')
        generate_btn.setFixedHeight(56)  # UI-004 重要按钮  # UI-005
        generate_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 12px;
                font-size: 16px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #4F378B;
            }
            QPushButton:pressed {
                background-color: #004499;
            }
        """)
        generate_btn.clicked.connect(on_generate_pattern)
        content_layout.addWidget(generate_btn)

        content_layout.addSpacing(40)

        content.setLayout(content_layout)
        scroll.setWidget(content)
        left_layout.addWidget(scroll)
        left_panel.setLayout(left_layout)

        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(40, 40, 40, 40)

        result_title = QLabel('历史生成图片')
        result_title.setFont(get_font('2xl', QFont.Medium))
        result_title.setStyleSheet('color: #1D1D1F;')
        right_layout.addWidget(result_title)

        right_layout.addSpacing(20)

        result_scroll = QScrollArea()
        result_scroll.setWidgetResizable(True)
        result_scroll.setFrameShape(QFrame.NoFrame)
        result_scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
        """ + SCROLLBAR_STYLE)

        result_container = QFrame()
        result_container.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 16px;
            }
        """)
        self.pattern_result_layout = QGridLayout()
        self.pattern_result_layout.setContentsMargins(16, 16, 16, 16)
        self.pattern_result_layout.setSpacing(12)
        self.pattern_result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        result_container.setLayout(self.pattern_result_layout)
        result_scroll.setWidget(result_container)
        right_layout.addWidget(result_scroll, 1)

        right_panel.setLayout(right_layout)

        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)

        page.setLayout(layout)

        def update_pattern_style_history():
            for i in reversed(range(self.pattern_style_history_layout.count())):
                item = self.pattern_style_history_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            for i, pixmap in enumerate(self.style_history):
                path = None
                if hasattr(self, 'style_history_paths') and i < len(self.style_history_paths):
                    path = self.style_history_paths[i]

                item_widget = QFrame()
                item_widget.setFixedSize(self._ui_s(80))
                item_widget.setStyleSheet("""
                    QFrame {
                        background-color: #FAFAFA;
                        border-radius: 8px;
                    }
                    QFrame:hover {
                        border: 2px solid #6750A4;
                    }
                """)
                item_widget.setCursor(Qt.PointingHandCursor)

                item_layout = QVBoxLayout()
                item_layout.setContentsMargins(4, 4, 4, 4)

                scaled_pixmap = pixmap.scaled(115, 115, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                img_label = QLabel()
                img_label.setPixmap(scaled_pixmap)
                img_label.setAlignment(Qt.AlignCenter)

                item_layout.addWidget(img_label)
                item_widget.setLayout(item_layout)
                item_widget.pixmap = pixmap
                item_widget.image_path = path

                def handle_click(event, p=pixmap, img_path=path):
                    self.update_pattern_style_area(p, img_path)

                item_widget.mousePressEvent = handle_click
                self.pattern_style_history_layout.insertWidget(self.pattern_style_history_layout.count() - 1, item_widget)

        def update_pattern_history():
            for i in reversed(range(self.pattern_pattern_history_layout.count())):
                item = self.pattern_pattern_history_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            for i, pixmap in enumerate(self.fabric_history):
                path = None
                if hasattr(self, 'fabric_history_paths') and i < len(self.fabric_history_paths):
                    path = self.fabric_history_paths[i]

                item_widget = QFrame()
                item_widget.setFixedSize(128, 128)
                item_widget.setStyleSheet("""
                    QFrame {
                        background-color: #FAFAFA;
                        border-radius: 8px;
                    }
                    QFrame:hover {
                        border: 2px solid #6750A4;
                    }
                """)
                item_widget.setCursor(Qt.PointingHandCursor)

                item_layout = QVBoxLayout()
                item_layout.setContentsMargins(4, 4, 4, 4)

                scaled_pixmap = pixmap.scaled(115, 115, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                img_label = QLabel()
                img_label.setPixmap(scaled_pixmap)
                img_label.setAlignment(Qt.AlignCenter)

                item_layout.addWidget(img_label)
                item_widget.setLayout(item_layout)
                item_widget.pixmap = pixmap
                item_widget.image_path = path
                self._bind_history_hover_preview(item_widget, path, page)

                def handle_click(event, p=pixmap, img_path=path):
                    self.update_pattern_area(p, img_path)

                item_widget.mousePressEvent = handle_click
                self.pattern_pattern_history_layout.insertWidget(self.pattern_pattern_history_layout.count() - 1, item_widget)

        def update_pattern_library_history():
            if not hasattr(self, 'pattern_library_history_layout'):
                return
            for i in reversed(range(self.pattern_library_history_layout.count())):
                item = self.pattern_library_history_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()
            rows = self.db.get_pattern_library(self.user_id)
            for row in rows[:40]:
                img_path = row.get('image_path')
                if not img_path or not os.path.exists(img_path):
                    continue
                px = QPixmap(img_path)
                if px.isNull():
                    continue
                item_widget = QFrame()
                item_widget.setFixedSize(80, 80)
                item_widget.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #6750A4;}')
                item_widget.setCursor(Qt.PointingHandCursor)
                il = QVBoxLayout(item_widget)
                il.setContentsMargins(4, 4, 4, 4)
                img_label = QLabel()
                img_label.setPixmap(px.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                img_label.setAlignment(Qt.AlignCenter)
                il.addWidget(img_label)
                item_widget.pixmap = px
                item_widget.image_path = img_path
                self._bind_history_hover_preview(item_widget, img_path, page)
                item_widget.mousePressEvent = (lambda e, p=px, ip=img_path: self.update_pattern_area(p, ip))
                self.pattern_library_history_layout.insertWidget(self.pattern_library_history_layout.count() - 1, item_widget)

        def update_pattern_generated_images():
            """刷新印花页右侧生成图片展示区,支持左键放大、右键下载/设为款式/设为印花"""
            self._cleanup_layout_spinners(self.pattern_result_layout)
            for i in reversed(range(self.pattern_result_layout.count())):
                item = self.pattern_result_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
            for i, pixmap in enumerate(self.generated_history):
                img_path = paths[i] if i < len(paths) else None

                slot = QFrame()
                slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                slot.setMinimumHeight(400)
                slot.setStyleSheet("""
                    QFrame {
                        background-color: #FAFAFA;
                        border-radius: 12px;
                        border: 1px solid transparent;
                    }
                    QFrame:hover {
                        border: 1px solid #6750A4;
                    }
                """)
                slot.setCursor(Qt.PointingHandCursor)
                slot.current_pixmap = pixmap
                slot.current_image_path = img_path

                slot_layout = QVBoxLayout(slot)
                slot_layout.setContentsMargins(0, 0, 0, 0)

                if pixmap:
                    img_label = ResponsiveImageLabel(pixmap, min_size=200, max_size=800)
                    img_label.setAlignment(Qt.AlignCenter)
                    slot_layout.addWidget(img_label)
                    qc_ok = bool(getattr(self, 'pattern_qc_status', {}).get('passed', True))
                    qc_color = '#34C759' if qc_ok else '#FF9500'
                    qc_text = '印花质检通过' if qc_ok else '印花需复核'
                    qc_lbl = QLabel(qc_text)
                    qc_lbl.setAlignment(Qt.AlignCenter)
                    qc_lbl.setFont(get_font('xs', QFont.Medium))
                    qc_lbl.setStyleSheet(f'color: {qc_color}; padding: 0 0 8px 0;')
                    slot_layout.addWidget(qc_lbl)
                else:
                    empty_label = QLabel('暂无图片')
                    empty_label.setFont(get_font('base'))
                    empty_label.setAlignment(Qt.AlignCenter)
                    empty_label.setStyleSheet('color: #5F5F5F;')
                    slot_layout.addStretch()
                    slot_layout.addWidget(empty_label)
                    slot_layout.addStretch()

                def make_handler(s):
                    """用闭包避免循环变量捕获问题"""
                    def on_mouse_press(event):
                        if not s.current_pixmap:
                            return
                        if event.button() == Qt.LeftButton:
                            viewer = ImageViewerDialog(s.current_pixmap, page)
                            viewer.exec_()
                        elif event.button() == Qt.RightButton:
                            menu = QMenu(s)
                            menu.setStyleSheet("""
                                QMenu {
                                    background-color: white;
                                    border: 1px solid #E0D7EA;
                                    border-radius: 10px;
                                    padding: 6px;
                                }
                                QMenu::item {
                                    padding: 8px 20px;
                                    border-radius: 6px;
                                    font-size: 13px;
                                    color: #1D1D1F;
                                }
                                QMenu::item:selected {
                                    background-color: #E8E0F0;
                                }
                            """)
                            open_folder_action = QAction('打开文件所在位置', s)
                            def do_open_folder(_, _s=s):
                                opened = self._open_image_folder(_s.current_image_path)
                                if opened:
                                    self._record_generation_feedback(
                                        'pattern_replace',
                                        {'source': 'context_menu_open_folder', 'page': 'pattern_replace'},
                                        [_s.current_image_path] if _s.current_image_path else [],
                                        downloaded=True,
                                    )
                            open_folder_action.triggered.connect(do_open_folder)
                            menu.addAction(open_folder_action)
                            reveal_action = QAction('定位文件', s)
                            reveal_action.triggered.connect(lambda _=None, _s=s: self._reveal_image_file(_s.current_image_path))
                            menu.addAction(reveal_action)

                            qc_action = QAction('🛈  查看质检详情', s)
                            def do_show_qc(_, _s=s):
                                qc = dict(getattr(self, 'pattern_qc_status', {}) or {})
                                passed = bool(qc.get('passed', True))
                                stage = str(qc.get('stage', 'none') or 'none')
                                reasons = qc.get('reasons', []) or []
                                status_text = '通过' if passed else '需复核'
                                reason_text = '\n- '.join(reasons[:5]) if reasons else '无'
                                QMessageBox.information(
                                    page,
                                    '印花质检详情',
                                    f'状态:{status_text}\n阶段:{stage}\n\n原因:\n- {reason_text}'
                                )
                            qc_action.triggered.connect(do_show_qc)
                            menu.addAction(qc_action)
                            menu.addSeparator()

                            style_action = QAction('⬡  设为款式图', s)
                            def do_set_style(_, _s=s):
                                if hasattr(self, 'update_pattern_style_area'):
                                    self.update_pattern_style_area(_s.current_pixmap, _s.current_image_path)
                                    QMessageBox.information(page, '完成', '已设为款式图')
                            style_action.triggered.connect(do_set_style)
                            menu.addAction(style_action)

                            pattern_action = QAction('◈  设为印花图', s)
                            def do_set_pattern(_, _s=s):
                                if hasattr(self, 'update_pattern_area'):
                                    self.update_pattern_area(_s.current_pixmap, _s.current_image_path)
                                    QMessageBox.information(page, '完成', '已设为印花图')
                            pattern_action.triggered.connect(do_set_pattern)
                            menu.addAction(pattern_action)

                            menu.addSeparator()

                            # 加入生产图库
                            library_action = QAction('◎  加入生产图库', s)
                            def do_add_library(_, _s=s):
                                if not _s.current_image_path or not os.path.exists(_s.current_image_path):
                                    QMessageBox.warning(page, '提示', '图片文件不存在,无法加入图库')
                                    return
                                _, item_no = self.db.add_to_production_library(
                                    self.user_id, _s.current_image_path
                                )
                                self._record_generation_feedback(
                                    'pattern_replace',
                                    {'source': 'add_to_library', 'library': 'production_library', 'page': 'pattern_replace'},
                                    [_s.current_image_path],
                                    favorited=True,
                                )
                                QMessageBox.information(page, '已加入生产图库',
                                    f'货号:{item_no}\n可在「生产图库」页面完善款式信息')
                            library_action.triggered.connect(do_add_library)
                            menu.addAction(library_action)

                            menu.addSeparator()

                            # 删除图片
                            delete_action = QAction('✕  删除图片', s)
                            def do_delete(_, _s=s):
                                reply = QMessageBox.question(
                                    page, '确认删除', '删除后不可恢复,确定要删除这张图片吗?',
                                    QMessageBox.Yes | QMessageBox.No
                                )
                                if reply != QMessageBox.Yes:
                                    return
                                img_path = _s.current_image_path
                                if _s.current_pixmap in self.generated_history:
                                    idx = self.generated_history.index(_s.current_pixmap)
                                    self.generated_history.pop(idx)
                                    if hasattr(self, 'generated_history_paths') and idx < len(self.generated_history_paths):
                                        self.generated_history_paths.pop(idx)
                                if img_path and os.path.exists(img_path):
                                    try:
                                        os.remove(img_path)
                                    except Exception as e:
                                        print(f'删除文件失败: {e}')
                                if hasattr(self, 'update_pattern_generated_images'):
                                    self.update_pattern_generated_images()
                            delete_action.triggered.connect(do_delete)
                            menu.addAction(delete_action)

                            menu.exec_(event.globalPos())
                    return on_mouse_press

                slot.mousePressEvent = make_handler(slot)
                _attach_drag(slot)
                row = i // 2
                col = i % 2
                self.pattern_result_layout.addWidget(slot, row, col)


        self.update_pattern_style_history = update_pattern_style_history
        self.update_pattern_history = update_pattern_history
        self.update_pattern_library_history = update_pattern_library_history
        self.update_pattern_generated_images = update_pattern_generated_images

        def update_pattern_style_area(pixmap, image_path=None):
            if image_path and hasattr(self, 'style_history_paths') and image_path in self.style_history_paths:
                idx = self.style_history_paths.index(image_path)
                if idx < len(self.style_history):
                    self.style_history.pop(idx)
                if idx < len(self.style_history_paths):
                    self.style_history_paths.pop(idx)
            self.style_history.insert(0, pixmap)
            if image_path is not None:
                if not hasattr(self, 'style_history_paths'):
                    self.style_history_paths = []
                self.style_history_paths.insert(0, image_path)
            self.update_pattern_style_history()
            self.pattern_style_area.show_image(pixmap, image_path=image_path, skip_save=True, skip_signal=True)

        def update_pattern_area(pixmap, image_path=None):
            if image_path and hasattr(self, 'fabric_history_paths') and image_path in self.fabric_history_paths:
                idx = self.fabric_history_paths.index(image_path)
                if idx < len(self.fabric_history):
                    self.fabric_history.pop(idx)
                if idx < len(self.fabric_history_paths):
                    self.fabric_history_paths.pop(idx)
            self.fabric_history.insert(0, pixmap)
            if image_path is not None:
                if not hasattr(self, 'fabric_history_paths'):
                    self.fabric_history_paths = []
                self.fabric_history_paths.insert(0, image_path)
            self.update_pattern_history()
            self.pattern_pattern_area.show_image(pixmap, image_path=image_path, skip_save=True, skip_signal=True)

        self.update_pattern_style_area = update_pattern_style_area
        self.update_pattern_area = update_pattern_area

        return page

    def create_tools_section(self):
        """创建工具卡片区:2列网格,每张卡片传 feature_key 避免用标题字符串判断"""
        section = QWidget()
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # 标题行
        header = QHBoxLayout()
        title = QLabel('全部工具')
        title.setFont(get_font('lg', QFont.Medium))
        title.setStyleSheet('color: #1D1D1F;')
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        # 2列网格布局
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(20)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        # 功能定义:(feature_key, icon, 标题, 简介)
        features = [
            ('fabric_replace', 'fabric_replace', '款式替换面料', '上传款式图和面料图,AI智能替换面料,保留纹理细节。'),
            ('pattern_replace', 'pattern_replace', '款式替换印花', '上传款式图和印花图,AI智能替换印花图案。'),
            ('text_to_style', 'text_to_style', '文本生款式图', '输入描述,AI一键生成服装款式设计图。'),
            ('pattern_extract', 'pattern_extract', '衣服图案提取', '提取衣服图案细节,方便二次设计创作。'),
            ('garment_extract', 'style_to_lineart', '款式图提取服装', '按品类提取单品,输出白底正面图。'),
            ('style_to_lineart', 'style_to_lineart', '款式图转线稿', '上传任意款式图,自动生成4K工业线条图。'),
            ('lineart_to_style', 'text_to_style', '线稿转款式图', '上传线稿,一键智能上色并生成有调性的款式图。'),
            ('pattern_export', 'pattern_export', '工业版图导出', '输入模特参数与尺码,导出 DXF 分层版图和校核表。'),
            ('realtime_design', 'pattern_export', '实时设计', 'Procreate投屏到电脑后,框选截图并一键保存到线稿区。'),
            ('style_remodel', 'fabric_replace', '款改款', '上传款式图并输入改款说明,仅修改指定部位,支持2K/4K。'),
            ('custom_model', 'text_to_style', '自定义模特', '文本参数或上传照片+身体参数,生成写实白底模特图。'),
            ('virtual_tryon', 'fabric_replace', '模特试穿', '上传款式图自动试穿,可选搭配/姿势/背景描述。'),
            ('fabric_to_style', 'fabric_replace', '面料生成款式', '上传面料图和参数,自动生成写实高清款式图。'),
        ]

        for i, (key, icon, title_text, desc) in enumerate(features):
            card = FeatureCard(key, icon, title_text, desc)
            # 直接传 key,不再用标题字符串做判断
            card.clicked.connect(self.on_feature_clicked)
            grid.addWidget(card, i // 2, i % 2)

        layout.addLayout(grid)
        return section

    def create_recent_section(self):
        """创建最近保存区:展示最近最多6张真实生成历史图片"""
        section = QWidget()
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        title = QLabel('最近生成')
        title.setFont(get_font('lg', QFont.Medium))
        title.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(title)

        recent_layout = QHBoxLayout()
        recent_layout.setSpacing(12)

        # 取最近6张生成图片
        recent_images = []
        if hasattr(self, 'generated_history') and self.generated_history:
            recent_images = list(zip(
                self.generated_history[:6],
                self.generated_history_paths[:6] if hasattr(self, 'generated_history_paths') else []
            ))

        if recent_images:
            for pixmap, path in recent_images:
                # 用文件名作为标签
                label = os.path.basename(path)[:8] + '...' if path else ''
                card = RecentCard(pixmap=pixmap, label_text=label)
                recent_layout.addWidget(card)
        else:
            # 无历史时显示3个空占位卡
            for _ in range(3):
                recent_layout.addWidget(RecentCard())

        recent_layout.addStretch()
        layout.addLayout(recent_layout)
        return section

    def create_my_page(self):
        """我的页面:用户信息卡片 + 生成记录统计 + 历史生成图片列表"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color: transparent; border: none;}' + SCROLLBAR_STYLE)

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(0, 8, 0, 32)
        inner_layout.setSpacing(24)

        # ── 用户信息卡片 ──────────────────────────────────────
        user_card = QFrame()
        user_card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 16px;
                border: none;
            }
        """)
        user_card_layout = QHBoxLayout(user_card)
        user_card_layout.setContentsMargins(24, 20, 24, 20)
        user_card_layout.setSpacing(20)

        # 大头像
        avatar_label = QLabel(self.user['username'][0].upper())
        avatar_label.setFixedSize(64, 64)
        avatar_label.setAlignment(Qt.AlignCenter)
        avatar_label.setFont(QFont('.AppleSystemUIFont', 26, QFont.Bold))
        avatar_label.setStyleSheet("""
            background-color: #6750A4;
            color: white;
            border-radius: 32px;
        """)
        user_card_layout.addWidget(avatar_label)

        # 用户名 + 角色
        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        name_label = QLabel(self.user['username'])
        name_label.setFont(get_font('2xl', QFont.Medium))
        name_label.setStyleSheet('color: #1D1D1F;')
        info_col.addWidget(name_label)

        role_text = {'admin': '管理员', 'supplier': '供应商', 'user': '普通用户'}.get(
            self.user.get('role', 'user'), '普通用户'
        )
        role_label = QLabel(role_text)
        role_label.setFont(get_font('base'))
        role_label.setStyleSheet("""
            color: #6750A4;
            background-color: #E8DEF8;
            border-radius: 6px;
            padding: 2px 10px;
        """)
        role_label.setFixedHeight(24)
        info_col.addWidget(role_label)
        user_card_layout.addLayout(info_col)
        user_card_layout.addStretch()

        # 余额胶囊
        balance_col = QVBoxLayout()
        balance_col.setAlignment(Qt.AlignCenter)
        self.my_balance_label = QLabel(self._format_balance(self.user.get('balance', 0)))
        self.my_balance_label.setFont(QFont('.AppleSystemUIFont', 28, QFont.Bold))
        self.my_balance_label.setStyleSheet('color: #1D1D1F;')
        self.my_balance_label.setAlignment(Qt.AlignCenter)
        balance_col.addWidget(self.my_balance_label)
        bal_unit = QLabel('剩余点数')
        bal_unit.setFont(get_font('sm'))
        bal_unit.setStyleSheet('color: #5F5F5F;')
        bal_unit.setAlignment(Qt.AlignCenter)
        balance_col.addWidget(bal_unit)
        user_card_layout.addLayout(balance_col)

        inner_layout.addWidget(user_card)

        # ── 充值入口 ─────────────────────────────────────────
        recharge_card = QFrame()
        recharge_card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 14px;
                border: none;
            }
        """)
        recharge_layout = QHBoxLayout(recharge_card)
        recharge_layout.setContentsMargins(16, 14, 16, 14)
        recharge_layout.setSpacing(10)

        recharge_tip = QLabel('点数余额不足?可输入卡密充值,或前往发卡网购买点数卡')
        recharge_tip.setFont(get_font('base'))
        recharge_tip.setStyleSheet('color: #4B5563;')
        recharge_layout.addWidget(recharge_tip)
        recharge_layout.addStretch()

        recharge_btn = QPushButton('充值点充值')
        recharge_btn.setFixedHeight(48)  # UI-004
        recharge_btn_font_size = 16 if sys.platform.startswith('win') else 13
        recharge_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 10px;
                font-size: {recharge_btn_font_size}px;
                font-weight: 600;
                padding: 0 14px;
            }}
            QPushButton:hover {{
                background-color: #4F378B;
            }}
        """)

        def _on_recharge_click():
            self.open_recharge_dialog()

        recharge_btn.clicked.connect(_on_recharge_click)
        recharge_layout.addWidget(recharge_btn)

        buy_card_btn = QPushButton('购买充值点')
        buy_card_btn.setFixedHeight(48)  # UI-004
        buy_card_btn_font_size = 16 if sys.platform.startswith('win') else 13
        buy_card_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: #F3EDF7;
                color: #4F378B;
                border: 1px solid #D9CCE8;
                border-radius: 10px;
                font-size: {buy_card_btn_font_size}px;
                font-weight: 600;
                padding: 0 14px;
            }}
            QPushButton:hover {{
                background-color: #E8DEF8;
            }}
        """)
        buy_card_btn.clicked.connect(lambda: webbrowser.open('https://www.820faka.cn//links/9039B84F'))
        recharge_layout.addWidget(buy_card_btn)

        inner_layout.addWidget(recharge_card)

        # ── 在线升级入口 ──────────────────────────────────────
        update_card = QFrame()
        update_card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 14px;
                border: none;
            }
        """)
        update_layout = QHBoxLayout(update_card)
        update_layout.setContentsMargins(16, 14, 16, 14)
        update_layout.setSpacing(10)

        update_tip = QLabel('应用在线升级:可检查是否有新版本并下载更新包')
        update_tip.setFont(get_font('base'))
        update_tip.setStyleSheet('color: #4B5563;')
        update_layout.addWidget(update_tip)
        update_layout.addStretch()

        update_btn = QPushButton('检查更新')
        update_btn.setFixedHeight(48)  # UI-004
        update_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
                padding: 0 14px;
            }
            QPushButton:hover {
                background-color: #4F378B;
            }
        """)

        def _on_check_update_click():
            if not callable(getattr(self, 'update_check_fn', None)):
                QMessageBox.information(page, '提示', '当前版本未接入在线升级检查。')
                return
            result = self.update_check_fn()
            if not result.get('ok'):
                QMessageBox.warning(page, '检查失败', f"更新检查失败:{result.get('reason', 'unknown')}")
                return
            if not result.get('has_update'):
                QMessageBox.information(page, '已是最新版本', f"当前版本 {result.get('current_version', '')} 已是最新。")
                return
            rv = result.get('remote_version', '')
            notes = result.get('notes', '')
            dl = result.get('download_url', '')
            text = f'发现新版本:{rv}\n\n{notes or ""}'
            if dl:
                text += f'\n\n下载地址:\n{dl}'
            QMessageBox.information(page, '发现新版本', text)

        update_btn.clicked.connect(_on_check_update_click)
        update_layout.addWidget(update_btn)
        inner_layout.addWidget(update_card)

        # ── 统计行 ──────────────────────────────────────────
        stats_row = QHBoxLayout()
        stats_row.setSpacing(14)

        gen_count = len(self.generated_history) if hasattr(self, 'generated_history') else 0
        style_count = len(self.style_history) if hasattr(self, 'style_history') else 0
        fabric_count = len(self.fabric_history) if hasattr(self, 'fabric_history') else 0

        for num, label_text in [
            (gen_count, '已生成图片'),
            (style_count, '款式图'),
            (fabric_count, '面料图'),
        ]:
            stat_card = QFrame()
            stat_card.setStyleSheet("""
                QFrame {
                    background-color: white;
                    border-radius: 14px;
                    border: none;
                }
            """)
            stat_layout = QVBoxLayout(stat_card)
            stat_layout.setContentsMargins(20, 16, 20, 16)
            stat_layout.setAlignment(Qt.AlignCenter)

            num_label = QLabel(str(num))
            num_label.setFont(QFont('.AppleSystemUIFont', 26, QFont.Bold))
            num_label.setStyleSheet('color: #1D1D1F;')
            num_label.setAlignment(Qt.AlignCenter)
            stat_layout.addWidget(num_label)

            txt_label = QLabel(label_text)
            txt_label.setFont(get_font('sm'))
            txt_label.setStyleSheet('color: #5F5F5F;')
            txt_label.setAlignment(Qt.AlignCenter)
            stat_layout.addWidget(txt_label)

            stats_row.addWidget(stat_card)

        inner_layout.addLayout(stats_row)

        tx_title = QLabel('最近交易')
        tx_title.setFont(get_font('lg', QFont.Medium))
        tx_title.setStyleSheet('color: #1D1D1F;')
        inner_layout.addWidget(tx_title)

        tx_card = QFrame()
        tx_card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 16px;
                border: none;
            }
        """)
        tx_card_layout = QVBoxLayout(tx_card)
        tx_card_layout.setContentsMargins(18, 18, 18, 18)
        tx_card_layout.setSpacing(10)
        self.transactions_list_layout = QVBoxLayout()
        self.transactions_list_layout.setContentsMargins(0, 0, 0, 0)
        self.transactions_list_layout.setSpacing(10)
        tx_card_layout.addLayout(self.transactions_list_layout)
        inner_layout.addWidget(tx_card)
        self.refresh_transaction_history()

        # ── 历史生成图片 ──────────────────────────────────────
        if hasattr(self, 'generated_history') and self.generated_history:
            hist_title = QLabel('生成历史')
            hist_title.setFont(get_font('lg', QFont.Medium))
            hist_title.setStyleSheet('color: #1D1D1F;')
            inner_layout.addWidget(hist_title)

            hist_grid = QGridLayout()
            hist_grid.setSpacing(12)
            for i, pixmap in enumerate(self.generated_history[:12]):
                card = RecentCard(pixmap=pixmap)
                hist_grid.addWidget(card, i // 4, i % 4)
            inner_layout.addLayout(hist_grid)

        inner_layout.addStretch()
        scroll.setWidget(inner)
        layout.addWidget(scroll)
        return page

    def create_production_library_page(self):
        """生产图库页:展示所有加入图库的图片,点击进入详情填写款式信息"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 滚动区域
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color: transparent; border: none;}' + SCROLLBAR_STYLE)

        self._library_inner = QWidget()
        self._library_layout = QVBoxLayout(self._library_inner)
        self._library_layout.setContentsMargins(0, 8, 0, 32)
        self._library_layout.setSpacing(20)

        # 空状态提示(无数据时显示)
        self._library_empty_label = QLabel('暂无图片\n\n右键生成图片选择「加入生产图库」即可添加')
        self._library_empty_label.setAlignment(Qt.AlignCenter)
        self._library_empty_label.setFont(get_font('base'))
        self._library_empty_label.setStyleSheet('color: #C7C7CC; padding: 80px 0;')
        self._library_layout.addWidget(self._library_empty_label)

        # 图片网格容器
        self._library_grid_widget = QWidget()
        self._library_grid = QGridLayout(self._library_grid_widget)
        self._library_grid.setSpacing(16)
        self._library_grid.setContentsMargins(0, 0, 0, 0)
        self._library_layout.addWidget(self._library_grid_widget)
        self._library_layout.addStretch()

        scroll.setWidget(self._library_inner)
        layout.addWidget(scroll)
        return page

    def refresh_production_library(self):
        """刷新生产图库页面数据"""
        # 清空旧内容
        for i in reversed(range(self._library_grid.count())):
            item = self._library_grid.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

        items = self.db.get_production_library(self.user_id)

        if not items:
            self._library_empty_label.show()
            self._library_grid_widget.hide()
            return

        self._library_empty_label.hide()
        self._library_grid_widget.show()

        # 每行3张
        for i, item in enumerate(items):
            card = self._make_library_card(item)
            self._library_grid.addWidget(card, i // 3, i % 3)

    def _make_library_card(self, item):
        """生成图库卡片:竖版服装比例缩略图 + 货号 + 色号,点击打开详情弹窗"""
        CARD_W, CARD_H = 200, 320  # 竖版 3:4.8 服装展示比例
        IMG_H = 240  # 图片占卡片大部分高度

        card = QFrame()
        card.setFixedSize(CARD_W, CARD_H)
        card.setCursor(Qt.PointingHandCursor)
        card.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 14px;
                border: 1px solid #E0D7EA;
            }
            QFrame:hover {
                border: 1.5px solid #6750A4;
            }
        """)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 10)
        card_layout.setSpacing(6)

        # 图片缩略图(竖版,占主要空间)
        img_label = QLabel()
        img_label.setFixedSize(CARD_W, IMG_H)
        img_label.setAlignment(Qt.AlignCenter)
        img_label.setStyleSheet('border-radius: 14px 14px 0 0; background-color: #F6F1FA;')

        img_path = item['image_path'] if item['image_path'] else ''
        if img_path and os.path.exists(img_path):
            pixmap = QPixmap(img_path)
            if not pixmap.isNull():
                # 竖版裁切:优先填满高度
                scaled = pixmap.scaled(
                    CARD_W, IMG_H,
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation
                )
                # 居中裁剪到卡片宽度
                if scaled.width() > CARD_W:
                    x_offset = (scaled.width() - CARD_W) // 2
                    scaled = scaled.copy(x_offset, 0, CARD_W, IMG_H)
                img_label.setPixmap(scaled)
        else:
            img_label.setText('图片缺失')
            img_label.setStyleSheet('color: #C7C7CC; border-radius: 14px 14px 0 0; background-color: #F6F1FA;')

        card_layout.addWidget(img_label)

        # 货号
        item_no_label = QLabel(f'货号:{item["item_no"]}')
        item_no_label.setFont(get_font('xs', QFont.Medium))
        item_no_label.setStyleSheet('color: #1D1D1F; padding: 0 10px;')
        item_no_label.setWordWrap(False)
        card_layout.addWidget(item_no_label)

        # 色号(若有)
        if item['color_no']:
            color_label = QLabel(f'色号:{item["color_no"]}')
            color_label.setFont(get_font('xs'))
            color_label.setStyleSheet('color: #5F5F5F; padding: 0 10px;')
            card_layout.addWidget(color_label)

        # 点击打开详情弹窗
        def on_click(event, _item=item):
            if event.button() == Qt.LeftButton:
                self._open_library_detail(_item)

        card.mousePressEvent = on_click
        return card

    def _open_library_detail(self, item):
        """打开生产图库详情弹窗:展示大图 + 填写款式信息"""
        dialog = QDialog(self)
        dialog.setWindowTitle(f'生产详情 - {item["item_no"]}')
        dialog.setMinimumSize(760, 560)
        dialog.setStyleSheet('background-color: white;')

        main_layout = QHBoxLayout(dialog)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── 左侧大图 ──────────────────────────────
        left = QFrame()
        left.setFixedWidth(340)
        left.setStyleSheet('background-color: #F6F1FA;')
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(20, 20, 20, 20)
        left_layout.setAlignment(Qt.AlignCenter)

        img_label = QLabel()
        img_label.setAlignment(Qt.AlignCenter)
        img_path = item['image_path'] if item['image_path'] else ''
        if img_path and os.path.exists(img_path):
            pixmap = QPixmap(img_path)
            if not pixmap.isNull():
                img_label.setPixmap(pixmap.scaled(
                    300, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation
                ))
        else:
            img_label.setText('图片缺失')
            img_label.setStyleSheet('color: #C7C7CC;')
        left_layout.addWidget(img_label)
        main_layout.addWidget(left)

        # ── 右侧信息填写 ───────────────────────────
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(32, 32, 32, 32)
        right_layout.setSpacing(16)

        # 输入框样式
        input_style = """
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 10px;
                padding: 0 14px;
                font-size: 13px;
                color: #1D1D1F;
                height: 40px;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """

        def make_field(label_text, placeholder, default=''):
            row = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setFixedWidth(80)
            lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
            lbl.setStyleSheet('color: #1D1D1F;')
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setText(default or '')
            edit.setFixedHeight(48)  # UI-005
            edit.setStyleSheet(input_style)
            row.addWidget(lbl)
            row.addWidget(edit)
            right_layout.addLayout(row)
            return edit

        # 货号(系统自动生成,用户可自由修改,保存时检查唯一性)
        item_no_edit = make_field('货号', '请输入货号', item['item_no'])
        item_no_edit.setStyleSheet(input_style + """
            QLineEdit { border-color: #6750A4; }
        """)

        # 各字段
        factory_edit    = make_field('加工工厂', '请输入加工工厂名称', item['factory'])

        # 面料供应商:下拉+可手动输入
        supplier_row = QHBoxLayout()
        supplier_lbl = QLabel('面料供应商')
        supplier_lbl.setFixedWidth(80)
        supplier_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        supplier_lbl.setStyleSheet('color: #1D1D1F;')
        supplier_edit = QComboBox()
        supplier_edit.setEditable(True)
        supplier_edit.setFixedHeight(48)  # UI-005
        supplier_edit.setStyleSheet("""
            QComboBox {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 10px;
                padding: 0 14px;
                font-size: 13px;
                color: #1D1D1F;
            }
            QComboBox:focus { border-color: #6750A4; }
            QComboBox::drop-down { border: none; width: 30px; }
        """)
        # 从数据库加载已有供应商
        supplier_edit.addItem('')
        try:
            suppliers = self.db.get_all_suppliers()
            for sup in suppliers:
                supplier_edit.addItem(sup['company_name'])
        except Exception:
            pass
        if item['supplier_name']:
            idx = supplier_edit.findText(item['supplier_name'])
            if idx >= 0:
                supplier_edit.setCurrentIndex(idx)
            else:
                supplier_edit.setEditText(item['supplier_name'])
        supplier_row.addWidget(supplier_lbl)
        supplier_row.addWidget(supplier_edit)
        right_layout.addLayout(supplier_row)

        fabric_no_edit  = make_field('面料编号', '请输入面料编号', item['fabric_no'])
        color_no_edit   = make_field('色号',   '请输入色号', item['color_no'])

        # 线条图(待开发占位)
        line_row = QHBoxLayout()
        line_lbl = QLabel('线条图')
        line_lbl.setFixedWidth(80)
        line_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        line_lbl.setStyleSheet('color: #1D1D1F;')
        line_placeholder = QLabel('功能开发中,敬请期待')
        line_placeholder.setStyleSheet("""
            color: #C7C7CC;
            background-color: #F6F1FA;
            border-radius: 10px;
            padding: 8px 14px;
            font-size: 13px;
        """)
        line_row.addWidget(line_lbl)
        line_row.addWidget(line_placeholder)
        right_layout.addLayout(line_row)

        notes_edit = make_field('备注', '其他备注信息', item['notes'])

        right_layout.addStretch()

        # 按钮行
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        # 删除按钮
        del_btn = QPushButton('删除')
        del_btn.setFixedSize(88, 40)
        del_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF3B30;
                color: white;
                border: none;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #D63029; }
        """)
        def on_delete():
            reply = QMessageBox.question(
                dialog, '确认删除', '确定从生产图库中删除该条记录吗?',
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                self.db.delete_production_item(item['id'])
                dialog.accept()
                self.refresh_production_library()
        del_btn.clicked.connect(on_delete)
        btn_row.addWidget(del_btn)
        btn_row.addSpacing(8)

        # 保存按钮
        save_btn = QPushButton('保存')
        save_btn.setFixedSize(88, 40)
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 10px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #4F378B; }
        """)
        def on_save():
            # 货号不能为空
            new_item_no = item_no_edit.text().strip()
            if not new_item_no:
                QMessageBox.warning(dialog, '提示', '货号不能为空')
                item_no_edit.setFocus()
                return
            try:
                self.db.update_production_item(
                    item['id'],
                    item_no=new_item_no,
                    factory=factory_edit.text().strip(),
                    supplier_name=supplier_edit.currentText().strip(),
                    fabric_no=fabric_no_edit.text().strip(),
                    color_no=color_no_edit.text().strip(),
                    notes=notes_edit.text().strip()
                )
                QMessageBox.information(dialog, '完成', '款式信息已保存')
                dialog.accept()
                self.refresh_production_library()
            except ValueError as e:
                # 货号重复时提示
                QMessageBox.warning(dialog, '货号冲突', str(e))
                item_no_edit.setFocus()
                item_no_edit.selectAll()
        save_btn.clicked.connect(on_save)
        btn_row.addWidget(save_btn)

        right_layout.addLayout(btn_row)
        main_layout.addWidget(right)

        dialog.exec_()

    def switch_page(self, page_name):
        """切换主内容区页面,并同步更新顶栏标题"""
        page_map = {
            'home':            (0, '工作台'),
            'my':              (1, '我的'),
            'library':         (4, '生产图库'),
            'pattern_library': (7, '图案库'),
            'lineart_library': (14, '线稿库'),
            'custom_model':    (15, '自定义模特'),
            'virtual_tryon':   (16, '模特试穿'),
            'fabric_to_style': (17, '面料生成款式'),
        }
        if page_name in page_map:
            idx, title = page_map[page_name]
            self.stacked_widget.setCurrentIndex(idx)
            self.top_bar_title.setText(title)
            if page_name == 'library':
                self.refresh_production_library()
            if page_name == 'pattern_library':
                self._refresh_pattern_library_page()
            if page_name == 'lineart_library':
                self._refresh_lineart_library_page()
            if page_name == 'custom_model' and hasattr(self, '_refresh_custom_model_history'):
                self._refresh_custom_model_history()
            if page_name == 'virtual_tryon' and hasattr(self, '_refresh_virtual_tryon_results'):
                self._refresh_virtual_tryon_results()
            if page_name == 'virtual_tryon' and hasattr(self, '_refresh_virtual_tryon_style_history'):
                self._refresh_virtual_tryon_style_history()

    def on_feature_clicked(self, feature_key):
        """根据功能key跳转到对应页面,避免用标题字符串判断(标题改了不会出错)"""
        if feature_key == 'fabric_replace':
            self.stacked_widget.setCurrentIndex(2)
            self.top_bar_title.setText('款式替换面料')
            if hasattr(self, 'update_style_history'):
                self.update_style_history()
            if hasattr(self, 'update_fabric_history'):
                self.update_fabric_history()
            if hasattr(self, 'update_generated_images'):
                self.update_generated_images()
        elif feature_key == 'pattern_replace':
            self.stacked_widget.setCurrentIndex(3)
            self.top_bar_title.setText('款式替换印花')
            if hasattr(self, 'update_pattern_style_history'):
                self.update_pattern_style_history()
            if hasattr(self, 'update_pattern_history'):
                self.update_pattern_history()
            if hasattr(self, 'update_pattern_library_history'):
                self.update_pattern_library_history()
            if hasattr(self, 'update_pattern_generated_images'):
                self.update_pattern_generated_images()
        elif feature_key == 'text_to_style':
            self.stacked_widget.setCurrentIndex(5)
            self.top_bar_title.setText('文本生款式图')
        elif feature_key == 'pattern_extract':
            self.stacked_widget.setCurrentIndex(6)
            self.top_bar_title.setText('衣服图案提取')
            if hasattr(self, '_refresh_pe_history'):
                self._refresh_pe_history()
            if hasattr(self, '_refresh_pe_generated_history'):
                self._refresh_pe_generated_history()
            if hasattr(self, '_refresh_pe_pattern_library_panel'):
                self._refresh_pe_pattern_library_panel()
        elif feature_key == 'garment_extract':
            self.stacked_widget.setCurrentIndex(11)
            self.top_bar_title.setText('款式图提取服装')
            if hasattr(self, '_refresh_garment_results'):
                self._refresh_garment_results()
            if hasattr(self, '_refresh_garment_history'):
                self._refresh_garment_history()
        elif feature_key == 'style_to_lineart':
            self.stacked_widget.setCurrentIndex(8)
            self.top_bar_title.setText('款式图转线稿')
            if hasattr(self, '_refresh_lineart_history'):
                self._refresh_lineart_history()
            if hasattr(self, '_refresh_lineart_results'):
                self._refresh_lineart_results()
        elif feature_key == 'lineart_to_style':
            self.stacked_widget.setCurrentIndex(9)
            self.top_bar_title.setText('线稿转款式图')
            if hasattr(self, '_refresh_lineart_to_style_results'):
                self._refresh_lineart_to_style_results()
        elif feature_key == 'pattern_export':
            self.stacked_widget.setCurrentIndex(10)
            self.top_bar_title.setText('工业版图导出')
            if hasattr(self, '_refresh_pattern_export_preview'):
                self._refresh_pattern_export_preview()
            if hasattr(self, '_refresh_pattern_export_histories'):
                self._refresh_pattern_export_histories()
        elif feature_key == 'realtime_design':
            self.stacked_widget.setCurrentIndex(11)
            self.top_bar_title.setText('实时设计')
            if hasattr(self, '_refresh_realtime_results'):
                self._refresh_realtime_results()
        elif feature_key == 'style_remodel':
            self.stacked_widget.setCurrentIndex(13)
            self.top_bar_title.setText('款改款')
            if hasattr(self, '_refresh_style_remodel_histories'):
                self._refresh_style_remodel_histories()
            if hasattr(self, '_refresh_style_remodel_results'):
                self._refresh_style_remodel_results()
        elif feature_key == 'custom_model':
            self.stacked_widget.setCurrentIndex(15)
            self.top_bar_title.setText('自定义模特')
            if hasattr(self, '_refresh_custom_model_history'):
                self._refresh_custom_model_history()
        elif feature_key == 'virtual_tryon':
            self.stacked_widget.setCurrentIndex(16)
            self.top_bar_title.setText('模特试穿')
            if hasattr(self, '_refresh_virtual_tryon_results'):
                self._refresh_virtual_tryon_results()
            if hasattr(self, '_refresh_virtual_tryon_style_history'):
                self._refresh_virtual_tryon_style_history()
        elif feature_key == 'fabric_to_style':
            self.stacked_widget.setCurrentIndex(17)
            self.top_bar_title.setText('面料生成款式')
            if hasattr(self, '_refresh_fabric_to_style_results'):
                self._refresh_fabric_to_style_results()
        else:
            pass


    def create_fabric_to_style_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main = QHBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        left = QWidget()
        left.setFixedWidth(self._left_panel_w(540))
        left.setStyleSheet('background:white;')
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(40, 40, 12, 40)
        left_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        c = QVBoxLayout(content)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(18)

        header = QWidget()
        h = QHBoxLayout(header)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        h.addWidget(back_btn)
        title = QLabel('面料生成款式')
        title.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        title.setStyleSheet('color:#1D1D1F;')
        h.addWidget(title)
        h.addStretch()
        c.addWidget(header)

        fabric_title_row = QHBoxLayout()
        upload_label = QLabel('面料图*')
        upload_label.setFont(get_font('md', QFont.Medium))
        upload_label.setStyleSheet('color:#1D1D1F;')
        fabric_title_row.addWidget(upload_label)
        fabric_title_row.addStretch()

        select_fabric_btn = QPushButton('供应商面料')
        select_fabric_btn.setFixedHeight(48)  # UI-004
        select_fabric_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #6750A4;
                border: 1px solid #6750A4;
                border-radius: 12px;
                font-size: 14px;
                font-weight: 600;
                padding: 0 16px;
            }
            QPushButton:hover { background-color: #E8DEF8; }
        """)
        fabric_title_row.addWidget(select_fabric_btn)
        c.addLayout(fabric_title_row)

        self._current_fabric_to_style_supplier = ''
        self.fabric_to_style_area = DragDropUploadArea('点击或拖拽上传面料图', save_dir=self.fabric_images_dir)
        self.fabric_to_style_area.setFixedHeight(240)
        c.addWidget(self.fabric_to_style_area)

        def on_fabric_to_style_changed(pixmap):
            img_path = self.fabric_to_style_area.current_image_path
            if not hasattr(self, 'fabric_history_paths'):
                self.fabric_history_paths = []
            if img_path and img_path in self.fabric_history_paths:
                idx = self.fabric_history_paths.index(img_path)
                if idx < len(self.fabric_history):
                    self.fabric_history.pop(idx)
                self.fabric_history_paths.pop(idx)
            self.fabric_history.insert(0, pixmap)
            if img_path:
                self.fabric_history_paths.insert(0, img_path)
            if hasattr(self, 'update_fabric_to_style_history'):
                self.update_fabric_to_style_history()

        self.fabric_to_style_area.image_changed.connect(on_fabric_to_style_changed)

        fabric_history_label = QLabel('历史面料图')
        fabric_history_label.setFont(get_font('sm', QFont.Medium))
        fabric_history_label.setStyleSheet('color:#5F5F5F;')
        c.addWidget(fabric_history_label)

        fabric_history_scroll = QScrollArea()
        fabric_history_scroll.setWidgetResizable(True)
        fabric_history_scroll.setFrameShape(QFrame.NoFrame)
        fabric_history_scroll.setMinimumHeight(96)
        fabric_history_scroll.setMaximumHeight(108)
        fabric_history_scroll.setStyleSheet("""
            QScrollArea { background-color: transparent; border: none; }
            QScrollBar:horizontal { border: none; background-color: #F6F1FA; height: 8px; border-radius: 4px; }
            QScrollBar::handle:horizontal { background-color: #C7C7CC; min-width: 40px; border-radius: 4px; margin: 1px; }
            QScrollBar:vertical { width: 0px; }
        """)

        fabric_history_container = QWidget()
        self.fabric_to_style_history_layout = QHBoxLayout()
        self.fabric_to_style_history_layout.setContentsMargins(0, 0, 0, 0)
        self.fabric_to_style_history_layout.setSpacing(8)
        self.fabric_to_style_history_layout.addStretch()
        fabric_history_container.setLayout(self.fabric_to_style_history_layout)
        fabric_history_scroll.setWidget(fabric_history_container)
        c.addWidget(fabric_history_scroll)

        fabric_desc_label = QLabel('面料描述')
        fabric_desc_label.setFont(get_font('md', QFont.Medium))
        fabric_desc_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(fabric_desc_label)
        fabric_desc_input = QLineEdit()
        fabric_desc_input.setPlaceholderText('例如:羊毛混纺粗花呢、细密斜纹、雾面质感')
        fabric_desc_input.setFixedHeight(48)  # UI-005
        fabric_desc_input.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        c.addWidget(fabric_desc_input)

        comp_label = QLabel('面料成分')
        comp_label.setFont(get_font('md', QFont.Medium))
        comp_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(comp_label)
        comp_input = QLineEdit()
        comp_input.setPlaceholderText('例如:70%棉 30%涤纶')
        comp_input.setFixedHeight(48)  # UI-005
        comp_input.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        c.addWidget(comp_input)

        weight_label = QLabel('面料克重 (g/m2)')
        weight_label.setFont(get_font('md', QFont.Medium))
        weight_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(weight_label)
        weight_input = QLineEdit()
        weight_input.setPlaceholderText('例如:220')
        weight_input.setFixedHeight(48)  # UI-005
        weight_input.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        c.addWidget(weight_input)

        size_label = QLabel('面料实拍尺寸(cm)')
        size_label.setFont(get_font('md', QFont.Medium))
        size_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(size_label)
        size_row = QHBoxLayout()
        size_row.setSpacing(10)
        size_w = QLineEdit()
        size_w.setPlaceholderText('宽')
        size_w.setFixedHeight(48)  # UI-005
        size_w.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        x_label = QLabel('×')
        x_label.setFont(get_font('lg', QFont.Medium))
        x_label.setStyleSheet('color:#6B7280;')
        size_h = QLineEdit()
        size_h.setPlaceholderText('高')
        size_h.setFixedHeight(48)  # UI-005
        size_h.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        unit_label = QLabel('cm')
        unit_label.setFont(get_font('base'))
        unit_label.setStyleSheet('color:#5F5F5F;')
        size_row.addWidget(size_w)
        size_row.addWidget(x_label)
        size_row.addWidget(size_h)
        size_row.addWidget(unit_label)
        c.addLayout(size_row)

        style_label = QLabel('风格/款式/季节(可选)')
        style_label.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        style_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(style_label)
        style_desc_input = QTextEdit()
        style_desc_input.setPlaceholderText('可填写:风格、版型、季节、场景要求;不填将自动按市场流行趋势随机生成。')
        style_desc_input.setFixedHeight(120)
        style_desc_input.setStyleSheet('QTextEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:10px;}QTextEdit:focus{border-color:#6750A4;background:white;}')
        c.addWidget(style_desc_input)

        def on_select_system_fabric_for_f2s():
            fabrics = self.db.get_approved_fabrics()
            if not fabrics:
                QMessageBox.information(page, '提示', '暂无已审核的系统面料,请自行上传面料图')
                return

            dlg = QDialog(page)
            dlg.setWindowTitle('选择系统面料')
            dlg.setFixedSize(self._ui_w(560), self._ui_h(420))
            dlg.setStyleSheet('background-color:white;')
            dlg_layout = QVBoxLayout(dlg)
            dlg_layout.setContentsMargins(20, 20, 20, 20)
            dlg_layout.setSpacing(12)

            search_edit = QLineEdit()
            search_edit.setPlaceholderText('搜索面料名称 / 供应商...')
            search_edit.setFixedHeight(48)  # UI-005
            search_edit.setStyleSheet('QLineEdit{border:1px solid #E0D7EA;border-radius:8px;padding:0 12px;font-size:13px;}QLineEdit:focus{border-color:#6750A4;}')
            dlg_layout.addWidget(search_edit)

            list_widget = QListWidget()
            list_widget.setStyleSheet('QListWidget{border:1px solid #E0D7EA;border-radius:8px;}QListWidget::item{padding:10px 14px;border-bottom:1px solid #F6F1FA;}QListWidget::item:selected{background-color:#E8DEF8;color:#6750A4;}')
            for f in fabrics:
                item = QListWidgetItem(f"{f['name']}  |  {f['company_name']}  |  {f['composition'] or ''}  {f['weight'] or ''}")
                item.setData(Qt.UserRole, f)
                list_widget.addItem(item)
            dlg_layout.addWidget(list_widget)

            def on_search(text):
                key = text.lower().strip()
                for i in range(list_widget.count()):
                    item = list_widget.item(i)
                    f = item.data(Qt.UserRole)
                    haystack = ' | '.join([
                        item.text() or '',
                        (f['name'] or ''),
                        (f['company_name'] or ''),
                        (f['fabric_no'] or ''),
                        (f['composition'] or ''),
                    ]).lower()
                    item.setHidden(key not in haystack)
            search_edit.textChanged.connect(on_search)

            btn_row = QHBoxLayout()
            btn_row.addStretch()
            cancel_btn = QPushButton('取消')
            cancel_btn.setFixedSize(80, 36)
            cancel_btn.clicked.connect(dlg.reject)
            btn_row.addWidget(cancel_btn)

            confirm_btn = QPushButton('确认选择')
            confirm_btn.setFixedSize(88, 36)
            confirm_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:8px;font-size:13px;font-weight:600;}QPushButton:hover{background:#4F378B;}')

            def _normalize_size_number_f2s(text):
                raw = (text or '').strip().lower().replace('厘米', '').replace('cm', '')
                raw = raw.replace('×', 'x').replace('*', 'x').replace(' ', '')
                if not raw:
                    return ''
                if 'x' in raw:
                    raw = raw.split('x')[0]
                return ''.join(ch for ch in raw if (ch.isdigit() or ch == '.'))

            def on_confirm():
                selected = list_widget.currentItem()
                if not selected:
                    QMessageBox.warning(dlg, '提示', '请先选择一个面料')
                    return
                f = selected.data(Qt.UserRole)
                img_path = f['image_path'] if f['image_path'] else ''
                if not img_path or not os.path.exists(img_path):
                    QMessageBox.warning(dlg, '提示', '该面料暂无图片,请自行上传面料图')
                    return
                px = QPixmap(img_path)
                if px.isNull():
                    QMessageBox.warning(dlg, '提示', '该面料图片无法加载,请联系管理员')
                    return

                self.fabric_to_style_area.blockSignals(True)
                self.fabric_to_style_area.show_image(px, image_path=img_path, skip_save=True, skip_signal=True)
                self.fabric_to_style_area.current_pixmap = px
                self.fabric_to_style_area.current_image_path = img_path
                self.fabric_to_style_area.blockSignals(False)

                self._current_fabric_to_style_supplier = (f.get('company_name') or '').strip()
                fabric_desc_input.setText((f.get('name') or '').strip())
                comp_input.setText((f.get('composition') or '').strip())
                weight_input.setText((f.get('weight') or '').strip())

                size_val = ((f.get('size') or '') or (f.get('width') or '')).strip()
                sv = (size_val or '').lower().replace('厘米', '').replace('cm', '').replace('×', 'x').replace('*', 'x').replace(' ', '')
                parts = [p for p in sv.split('x') if p]
                if len(parts) >= 2:
                    size_w.setText(_normalize_size_number_f2s(parts[0]))
                    size_h.setText(_normalize_size_number_f2s(parts[1]))
                elif len(parts) == 1:
                    size_w.setText(_normalize_size_number_f2s(parts[0]))
                    size_h.setText('')

                on_fabric_to_style_changed(px)
                dlg.accept()

            confirm_btn.clicked.connect(on_confirm)
            btn_row.addWidget(confirm_btn)
            dlg_layout.addLayout(btn_row)
            dlg.exec_()

        select_fabric_btn.clicked.connect(on_select_system_fabric_for_f2s)

        profile_label = QLabel('生成偏好(可选,辅助随机策略)')
        profile_label.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        profile_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(profile_label)

        profile_row1 = QHBoxLayout()
        profile_row1.setSpacing(10)
        silhouette_pref = QComboBox()
        silhouette_pref.addItems(['版型偏好:自动', '版型偏好:连衣裙', '版型偏好:上装', '版型偏好:外套', '版型偏好:半裙', '版型偏好:裤装'])
        silhouette_pref.setFixedHeight(48)  # UI-004
        silhouette_pref.setStyleSheet('QComboBox{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QComboBox:focus{border-color:#6750A4;background:white;}')
        season_pref = QComboBox()
        season_pref.addItems(['季节:自动', '季节:春夏', '季节:秋冬', '季节:四季'])
        season_pref.setFixedHeight(48)  # UI-004
        season_pref.setStyleSheet('QComboBox{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QComboBox:focus{border-color:#6750A4;background:white;}')
        profile_row1.addWidget(silhouette_pref)
        profile_row1.addWidget(season_pref)
        c.addLayout(profile_row1)

        profile_row2 = QHBoxLayout()
        profile_row2.setSpacing(10)
        audience_pref = QComboBox()
        audience_pref.addItems(['目标人群:自动', '目标人群:女装', '目标人群:男装', '目标人群:童装'])
        audience_pref.setFixedHeight(48)  # UI-004
        audience_pref.setStyleSheet('QComboBox{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QComboBox:focus{border-color:#6750A4;background:white;}')
        scene_pref = QComboBox()
        scene_pref.addItems(['场景:自动', '场景:通勤', '场景:度假', '场景:礼服', '场景:电商主图'])
        scene_pref.setFixedHeight(48)  # UI-004
        scene_pref.setStyleSheet('QComboBox{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QComboBox:focus{border-color:#6750A4;background:white;}')
        profile_row2.addWidget(audience_pref)
        profile_row2.addWidget(scene_pref)
        c.addLayout(profile_row2)

        count_label = QLabel('生成数量')
        count_label.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        count_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(count_label)
        count_row = QHBoxLayout()
        count_row.setSpacing(10)
        self.fabric_to_style_count_group = QButtonGroup()
        for i in range(1, 5):
            btn = QPushButton(str(i))
            btn.setCheckable(True)
            btn.setFixedSize(64, 42)
            if i == 1:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:15px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.fabric_to_style_count_group.addButton(btn, i)
            count_row.addWidget(btn)
        count_row.addStretch()
        c.addLayout(count_row)

        quality_label = QLabel('生成清晰度')
        quality_label.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        quality_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(quality_label)
        self.fabric_to_style_quality_group, quality_row = self._create_quality_selector('#6750A4')
        c.addLayout(quality_row)

        render_opts_label = QLabel('出图选项')
        render_opts_label.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        render_opts_label.setStyleSheet('color:#1D1D1F;')
        c.addWidget(render_opts_label)

        render_opts_row = QHBoxLayout()
        render_opts_row.setSpacing(16)
        white_bg_chk = QCheckBox('仅白底棚拍')
        white_bg_chk.setChecked(True)
        white_bg_chk.setStyleSheet('QCheckBox{color:#1D1D1F;font-size:13px;}QCheckBox::indicator{width:18px;height:18px;}')
        full_body_chk = QCheckBox('出模特全身')
        full_body_chk.setChecked(True)
        full_body_chk.setStyleSheet('QCheckBox{color:#1D1D1F;font-size:13px;}QCheckBox::indicator{width:18px;height:18px;}')
        render_opts_row.addWidget(white_bg_chk)
        render_opts_row.addWidget(full_body_chk)
        render_opts_row.addStretch()
        c.addLayout(render_opts_row)

        note = QLabel('说明:若未填写"风格/款式/季节",系统会自动按市场流行趋势与爆款版型随机生成。')
        note.setWordWrap(True)
        note.setStyleSheet('color:#6B7280; font-size:12px;')
        c.addWidget(note)

        def on_generate_fabric_to_style():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            if not self.fabric_to_style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传面料图!')
                return

            fabric_path = self.fabric_to_style_area.current_image_path
            if not fabric_path:
                QMessageBox.warning(page, '提示', '请重新上传图片,确保图片路径正确!')
                return

            w = size_w.text().strip()
            htxt = size_h.text().strip()
            shot_size = f'{w}x{htxt}cm' if w and htxt else (f'{w}cm' if w else '')

            req = {
                'fabric_desc': fabric_desc_input.text().strip(),
                'composition': comp_input.text().strip(),
                'weight': weight_input.text().strip(),
                'shot_size': shot_size,
                'user_style_desc': style_desc_input.toPlainText().strip(),
                'silhouette_pref': silhouette_pref.currentText().split(':', 1)[-1].strip(),
                'season_pref': season_pref.currentText().split(':', 1)[-1].strip(),
                'audience_pref': audience_pref.currentText().split(':', 1)[-1].strip(),
                'scene_pref': scene_pref.currentText().split(':', 1)[-1].strip(),
                'supplier': getattr(self, '_current_fabric_to_style_supplier', ''),
                'white_bg_only': bool(white_bg_chk.isChecked()),
                'full_body_model': bool(full_body_chk.isChecked()),
                'quality': self._selected_quality(getattr(self, 'fabric_to_style_quality_group', None)),
            }

            num_images = self.fabric_to_style_count_group.checkedId()
            if num_images == -1:
                num_images = 1

            quality_key = self._selected_quality(getattr(self, 'fabric_to_style_quality_group', None))
            is_retry = self._scene_generate_count.get('fabric_to_style', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='面料生成款式',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['fabric_to_style'] = self._scene_generate_count.get('fabric_to_style', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '面料生款式')
            if billing_ticket is None:
                return

            self._show_grid_loading(self.fabric_to_style_result_layout, count=max(1, num_images))

            class _FabricToStyleWorker(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self, ai_model, fabric_image, fabric_info, num_images=1):
                    super().__init__()
                    self.ai_model = ai_model
                    self.fabric_image = fabric_image
                    self.fabric_info = fabric_info
                    self.num_images = num_images
                def run(self):
                    try:
                        result = self.ai_model.fabric_to_style_generate(self.fabric_image, self.fabric_info, self.num_images, quality=self.fabric_info.get('quality', '2k'))
                        self.finished.emit(result or [])
                    except Exception as ex:
                        self.error.emit(str(ex))

            def on_finished(image_paths):
                self._clear_pending_slots('fabric_to_style')
                real_count = 0
                mock_count = 0
                for img_path in image_paths or []:
                    if os.path.exists(img_path):
                        if os.path.basename(img_path).startswith('mock_'):
                            mock_count += 1
                            continue
                        pixmap = QPixmap(img_path)
                        if pixmap.isNull():
                            continue
                        self.generated_history.insert(0, pixmap)
                        real_count += 1
                        try:
                            import uuid
                            from datetime import datetime
                            now = datetime.now()
                            timestamp = now.strftime('%Y%m%d_%H%M%S')
                            ext = os.path.splitext(img_path)[1] or '.png'
                            saved_filename = f"{timestamp}_{uuid.uuid4()}{ext}"
                            saved_path = os.path.join(self.generated_images_dir, saved_filename)
                            pixmap.save(saved_path)
                            if not hasattr(self, 'generated_history_paths'):
                                self.generated_history_paths = []
                            self.generated_history_paths.insert(0, saved_path)
                        except Exception as e:
                            print(f'保存面料生款式图片失败: {e}')

                if hasattr(self, '_refresh_fabric_to_style_results'):
                    self._refresh_fabric_to_style_results()
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='面料生成款式未生成真实图片'
                )
                self._record_generation_feedback(
                    'fabric_to_style',
                    {'request': req, 'num_images': num_images, 'quality': quality_key},
                    [p for p in (image_paths or []) if os.path.exists(p)],
                    physics_score=0.9 if real_count > 0 else 0.35,
                    structure_score=0.9 if real_count > 0 else 0.35,
                    style_score=0.88 if real_count > 0 else 0.4,
                    regenerated=(real_count == 0),
                )
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张款式图!')
                elif real_count > 0 and mock_count > 0:
                    QMessageBox.warning(page, '部分成功', f'生成 {real_count} 张真实图片,{mock_count} 张占位图。')
                else:
                    QMessageBox.warning(page, '提示', '生成已完成,但没有拿到可显示的真实图片。')
                self.current_worker = None

            def on_error(msg):
                self._clear_pending_slots('fabric_to_style')
                self._refund_generation_balance(billing_ticket, reason=f'面料生成款式失败:{msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')
                self.current_worker = None

            self.current_worker = _FabricToStyleWorker(
                self.ai_model,
                fabric_path,
                req,
                num_images,
            )
            self.current_worker.finished.connect(on_finished)
            self.current_worker.error.connect(on_error)
            self.current_worker.start()

        gen_btn = QPushButton('开始生成')
        gen_btn.setFixedHeight(48)  # UI-005
        gen_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        gen_btn.clicked.connect(on_generate_fabric_to_style)
        c.addWidget(gen_btn)

        c.addSpacing(24)
        scroll.setWidget(content)
        left_layout.addWidget(scroll)

        right = QFrame()
        right.setStyleSheet('background:#FAFAFA;')
        r = QVBoxLayout(right)
        r.setContentsMargins(40, 40, 40, 40)

        rt = QLabel('历史生成图片')
        rt.setFont(get_font('2xl', QFont.Medium))
        rt.setStyleSheet('color:#1D1D1F;')
        r.addWidget(rt)
        r.addSpacing(16)

        result_scroll = QScrollArea()
        result_scroll.setWidgetResizable(True)
        result_scroll.setFrameShape(QFrame.NoFrame)
        result_scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        result_container = QFrame()
        result_container.setStyleSheet('QFrame{background:white;border-radius:16px;}')
        self.fabric_to_style_result_layout = QGridLayout(result_container)
        self.fabric_to_style_result_layout.setContentsMargins(16, 16, 16, 16)
        self.fabric_to_style_result_layout.setSpacing(12)
        self.fabric_to_style_result_layout.setAlignment(Qt.AlignTop)
        result_scroll.setWidget(result_container)
        r.addWidget(result_scroll, 1)

        def _refresh_fabric_to_style_results():
            self._cleanup_layout_spinners(self.fabric_to_style_result_layout)
            for i in reversed(range(self.fabric_to_style_result_layout.count())):
                item = self.fabric_to_style_result_layout.itemAt(i)
                if item and item.widget():
                    item.widget().deleteLater()
            paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
            for i, pixmap in enumerate(self.generated_history[:60]):
                img_path = paths[i] if i < len(paths) else None
                slot = QFrame()
                slot.setMinimumHeight(400)
                slot.setStyleSheet('QFrame{background:#FAFAFA;border-radius:12px;border:1px solid transparent;}QFrame:hover{border:1px solid #6750A4;}')
                slot.setCursor(Qt.PointingHandCursor)
                slot.current_pixmap = pixmap
                slot.current_image_path = img_path
                sl = QVBoxLayout(slot)
                sl.setContentsMargins(0, 0, 0, 0)
                # 使用响应式图片标签,随容器大小自动调整
                img_label = ResponsiveImageLabel(pixmap, min_size=200)
                sl.addWidget(img_label)

                def _handler(event, _s=slot):
                    if event.button() == Qt.LeftButton and _s.current_pixmap:
                        viewer = ImageViewerDialog(_s.current_pixmap, page)
                        viewer.exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu(_s)
                        open_folder_action = QAction('打开文件所在位置', _s)
                        open_folder_action.triggered.connect(lambda _=None, __s=_s: self._open_image_folder(__s.current_image_path))
                        menu.addAction(open_folder_action)
                        menu.exec_(event.globalPos())
                slot.mousePressEvent = _handler

                row = i // 2
                col = i % 2
                self.fabric_to_style_result_layout.addWidget(slot, row, col)

        def update_fabric_to_style_history():
            if not hasattr(self, 'fabric_to_style_history_layout'):
                return
            for i in reversed(range(self.fabric_to_style_history_layout.count())):
                item = self.fabric_to_style_history_layout.itemAt(i)
                if item and item.widget():
                    item.widget().deleteLater()

            for i, pixmap in enumerate(self.fabric_history[:40]):
                img_path = None
                if hasattr(self, 'fabric_history_paths') and i < len(self.fabric_history_paths):
                    img_path = self.fabric_history_paths[i]
                if not pixmap or pixmap.isNull():
                    continue

                item_widget = QFrame()
                item_widget.setFixedSize(84, 84)
                item_widget.setStyleSheet('QFrame{background:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #6750A4;}')
                item_widget.setCursor(Qt.PointingHandCursor)
                il = QVBoxLayout(item_widget)
                il.setContentsMargins(4, 4, 4, 4)
                lb = QLabel()
                lb.setAlignment(Qt.AlignCenter)
                lb.setPixmap(pixmap.scaled(76, 76, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                il.addWidget(lb)
                item_widget.pixmap = pixmap
                item_widget.image_path = img_path
                self._bind_history_hover_preview(item_widget, img_path, page)

                def handle_click(event, p=pixmap, ip=img_path):
                    self.fabric_to_style_area.show_image(p, image_path=ip, skip_save=True, skip_signal=True)
                    self.fabric_to_style_area.current_pixmap = p
                    self.fabric_to_style_area.current_image_path = ip

                item_widget.mousePressEvent = handle_click
                self.fabric_to_style_history_layout.insertWidget(self.fabric_to_style_history_layout.count() - 1, item_widget)

        self.update_fabric_to_style_history = update_fabric_to_style_history
        self.update_fabric_to_style_history()

        self._refresh_fabric_to_style_results = _refresh_fabric_to_style_results
        self._refresh_fabric_to_style_results()

        main.addWidget(left)
        main.addWidget(right, 1)
        layout.addLayout(main, 1)
        return page

    def create_custom_model_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main = QHBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        left = QWidget()
        left.setFixedWidth(self._left_panel_w(540))
        left.setStyleSheet('background:white;')
        lv = QVBoxLayout(left)
        lv.setContentsMargins(40, 40, 12, 40)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(16)

        top = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        top.addWidget(back_btn)
        ttl = QLabel('自定义模特')
        ttl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        ttl.setStyleSheet('color:#1D1D1F;')
        top.addWidget(ttl)
        top.addStretch()
        cl.addLayout(top)

        tip = QLabel('输出要求:纯白背景、写实比例、全身正面。支持文本参数生成,或上传参考照片+身体参数生成。')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(tip)

        mode_row = QHBoxLayout()
        self.custom_model_mode_group = QButtonGroup(self)
        text_mode_btn = QPushButton('文本参数生成')
        text_mode_btn.setCheckable(True)
        text_mode_btn.setChecked(True)
        text_mode_btn.mode_key = 'text'
        photo_mode_btn = QPushButton('上传照片+参数生成')
        photo_mode_btn.setCheckable(True)
        photo_mode_btn.mode_key = 'photo'
        for b in [text_mode_btn, photo_mode_btn]:
            b.setFixedHeight(48)  # UI-004
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.custom_model_mode_group.addButton(b)
            mode_row.addWidget(b)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        photo_lbl = QLabel('参考照片(可选)')
        photo_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(photo_lbl)
        self.custom_model_upload_area = DragDropUploadArea('点击或拖拽上传人物照片', save_dir=self.style_images_dir)
        self.custom_model_upload_area.setFixedHeight(260)
        cl.addWidget(self.custom_model_upload_area)

        custom_model_desc_lbl = QLabel('身体参数与描述*')
        custom_model_desc_lbl.setFont(get_font('lg', QFont.Medium))
        cl.addWidget(custom_model_desc_lbl)

        self.custom_model_prompt_input = QTextEdit()
        self.custom_model_prompt_input.setPlaceholderText('例如:中国35岁女性,身高165,体重105,肩宽39,胸围90,腰围70,腿长95,身穿抹胸+贴身短裤,写实,纯白背景。')
        self.custom_model_prompt_input.setMinimumHeight(140)
        self.custom_model_prompt_input.setStyleSheet('QTextEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:12px;padding:10px;font-size:16px;}QTextEdit:focus{border-color:#6750A4;background:white;}')
        cl.addWidget(self.custom_model_prompt_input)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(quality_lbl)
        self.custom_model_quality_group, quality_row = self._create_quality_selector('#6750A4')
        cl.addLayout(quality_row)

        self.custom_model_status = QLabel('就绪:填写参数后点击生成。')
        self.custom_model_status.setWordWrap(True)
        self.custom_model_status.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(self.custom_model_status)

        gen_btn = QPushButton('生成自定义模特')
        gen_btn.setFixedHeight(50)
        gen_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        cl.addWidget(gen_btn)

        hist_title = QLabel('历史生成图')
        hist_title.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        hist_title.setStyleSheet('color:#5F5F5F;')
        cl.addWidget(hist_title)
        hist_scroll = QScrollArea()
        hist_scroll.setWidgetResizable(True)
        hist_scroll.setFrameShape(QFrame.NoFrame)
        hist_scroll.setFixedHeight(110)
        hist_scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        hist_container = QWidget()
        self._custom_model_hist_layout = QHBoxLayout(hist_container)
        self._custom_model_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._custom_model_hist_layout.setSpacing(8)
        self._custom_model_hist_layout.addStretch()
        hist_scroll.setWidget(hist_container)
        cl.addWidget(hist_scroll)

        cl.addStretch()
        scroll.setWidget(content)
        lv.addWidget(scroll)

        right = QFrame()
        right.setStyleSheet('background:#FAFAFA;')
        rv = QVBoxLayout(right)
        rv.setContentsMargins(32, 32, 32, 32)
        title2 = QLabel('模特生成结果')
        title2.setFont(get_font('2xl', QFont.Medium))
        title2.setStyleSheet('color:#1D1D1F;')
        rv.addWidget(title2)

        self.default_model_info_lbl = QLabel('默认模特:未设置')
        self.default_model_info_lbl.setStyleSheet('color:#6750A4;font-size:12px;padding:2px 0 8px 0;')
        rv.addWidget(self.default_model_info_lbl)

        self.custom_model_result_list = QListWidget()
        self.custom_model_result_list.setViewMode(QListWidget.IconMode)
        self.custom_model_result_list.setResizeMode(QListWidget.Adjust)
        self.custom_model_result_list.setIconSize(QSize(220, 300))
        self.custom_model_result_list.setGridSize(QSize(250, 340))
        self.custom_model_result_list.setSpacing(12)
        self.custom_model_result_list.setMovement(QListView.Static)
        self.custom_model_result_list.setStyleSheet('QListWidget{border:1px solid #E5E7EB;border-radius:12px;background:#FFFFFF;padding:10px;} QListWidget::item{padding:6px;border-radius:8px;} QListWidget::item:selected{background:#EEE8FA;color:#4C1D95;}')
        rv.addWidget(self.custom_model_result_list, 1)

        self.custom_model_set_default_btn = QPushButton('设为默认模特')
        self.custom_model_set_default_btn.setFixedHeight(48)  # UI-004
        self.custom_model_set_default_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;padding:0 16px;}QPushButton:hover{background:#4F378B;}')
        rv.addWidget(self.custom_model_set_default_btn)

        def _set_default_model_path(target_path):
            if not target_path or not os.path.exists(target_path):
                QMessageBox.warning(page, '提示', '图片文件不存在,无法设为默认模特。')
                return
            self._set_setting(f'user_{self.user_id}_default_model_image', target_path)
            self.default_model_image_path = target_path
            self._refresh_custom_model_results()
            QMessageBox.information(page, '完成', '已设为默认模特。可在「模特试穿」页面直接使用。')

        def _refresh_custom_model_results():
            self.custom_model_result_list.clear()
            default_path = self._get_setting(f'user_{self.user_id}_default_model_image', '')
            self.default_model_image_path = default_path if (default_path and os.path.exists(default_path)) else ''

            def _build_default_badge_icon(src_pixmap):
                scaled = src_pixmap.scaled(220, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                if scaled.isNull():
                    return QIcon(src_pixmap)
                tagged = QPixmap(scaled.size())
                tagged.fill(Qt.transparent)
                painter = QPainter(tagged)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.drawPixmap(0, 0, scaled)

                badge_w, badge_h = 62, 24
                badge_x, badge_y = tagged.width() - badge_w - 8, 8
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor('#6750A4'))
                painter.drawRoundedRect(QRect(badge_x, badge_y, badge_w, badge_h), 10, 10)

                painter.setPen(QColor('#FFFFFF'))
                painter.setFont(QFont('.AppleSystemUIFont', 9, QFont.Bold))
                painter.drawText(QRect(badge_x, badge_y, badge_w, badge_h), Qt.AlignCenter, '默认')
                painter.end()
                return QIcon(tagged)

            paths = getattr(self, 'generated_history_paths', [])
            custom_paths = [p for p in paths if os.path.basename(p).lower().startswith('custom_model_')]
            for p in custom_paths[:48]:
                nm = os.path.basename(p).lower()
                is_default = bool(self.default_model_image_path and os.path.abspath(p) == os.path.abspath(self.default_model_image_path))
                title = f'【默认】{os.path.basename(p)}' if is_default else os.path.basename(p)
                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, p)
                if is_default:
                    item.setData(Qt.UserRole + 1, True)
                    item.setToolTip('当前默认模特')
                    item.setBackground(QColor('#E8DEF8'))
                    item.setForeground(QColor('#4A2A8A'))
                px = QPixmap(p)
                if not px.isNull():
                    item.setIcon(_build_default_badge_icon(px) if is_default else QIcon(px.scaled(220, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                self.custom_model_result_list.addItem(item)

            if self.default_model_image_path:
                self.default_model_info_lbl.setText(f'默认模特:{os.path.basename(self.default_model_image_path)}(列表已标记)')
            else:
                self.default_model_info_lbl.setText('默认模特:未设置')

        def _refresh_custom_model_history():
            for i in reversed(range(self._custom_model_hist_layout.count())):
                it = self._custom_model_hist_layout.itemAt(i)
                if it and it.widget():
                    it.widget().deleteLater()
            hist = self.generated_history if hasattr(self, 'generated_history') else []
            paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
            custom_pairs = []
            for i, pixmap in enumerate(hist):
                path = paths[i] if i < len(paths) else None
                if path and os.path.basename(path).lower().startswith('custom_model_'):
                    custom_pairs.append((pixmap, path))

            for pixmap, path in custom_pairs[:28]:
                hw = QFrame()
                hw.setFixedSize(self._ui_s(82))
                hw.setStyleSheet('QFrame{background:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #6750A4;}')
                hw.setCursor(Qt.PointingHandCursor)
                hw.current_image_path = path
                hl = QVBoxLayout(hw)
                hl.setContentsMargins(4, 4, 4, 4)
                il = QLabel()
                il.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                il.setAlignment(Qt.AlignCenter)
                hl.addWidget(il)
                self._bind_history_hover_preview(hw, path, page)

                def _on_hist_press(event, _p=path):
                    if event.button() == Qt.LeftButton and _p and os.path.exists(_p):
                        ImageViewerDialog(QPixmap(_p), self).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu(hw)
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        set_a = QAction('◎  设为默认模特', hw)
                        set_a.triggered.connect(lambda _=None, p2=_p: _set_default_model_path(p2))
                        menu.addAction(set_a)
                        menu.exec_(event.globalPos())
                hw.mousePressEvent = _on_hist_press

                self._custom_model_hist_layout.insertWidget(self._custom_model_hist_layout.count() - 1, hw)

        self._refresh_custom_model_results = _refresh_custom_model_results
        self._refresh_custom_model_history = _refresh_custom_model_history

        def _toggle_mode():
            checked = self.custom_model_mode_group.checkedButton()
            mode = checked.mode_key if checked and hasattr(checked, 'mode_key') else 'text'
            is_photo = mode == 'photo'
            photo_lbl.setVisible(is_photo)
            self.custom_model_upload_area.setVisible(is_photo)
        for b in self.custom_model_mode_group.buttons():
            b.clicked.connect(_toggle_mode)
        _toggle_mode()

        def on_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            desc = self.custom_model_prompt_input.toPlainText().strip()
            if not desc:
                QMessageBox.warning(page, '提示', '请填写身体参数与描述')
                return
            checked = self.custom_model_mode_group.checkedButton()
            mode = checked.mode_key if checked and hasattr(checked, 'mode_key') else 'text'
            ref_path = None
            if mode == 'photo':
                ref_path = self.custom_model_upload_area.current_image_path
                if not ref_path:
                    QMessageBox.warning(page, '提示', '请上传参考照片')
                    return

            quality = self._selected_quality(getattr(self, 'custom_model_quality_group', None))
            total_cost = self._ensure_generation_balance(
                1,
                quality,
                scene_name='写实模特生成',
                require_confirm=False,
            )
            if total_cost is None:
                return
            billing_ticket = self._precharge_generation_balance(total_cost, '写实模特生成')
            if billing_ticket is None:
                return
            self.custom_model_status.setText('正在生成写实模特,请稍候...')
            self._show_list_loading(self.custom_model_result_list, '正在生成写实模特...')

            class _ModelWorker(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, text_desc, quality_key, ref):
                    super().__init__()
                    self2.model = model
                    self2.text_desc = text_desc
                    self2.quality_key = quality_key
                    self2.ref = ref
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.custom_model_generate(self2.text_desc, 1, self2.quality_key, self2.ref))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def on_done(paths):
                from datetime import datetime
                import uuid
                self._clear_list_loading(self.custom_model_result_list)
                real_count = 0
                mock_count = 0
                for img_path in paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                            save_path = os.path.join(self.generated_images_dir, f'custom_model_{ts}_{uuid.uuid4()}.png')
                            px.save(save_path)
                            self.generated_history.insert(0, px)
                            self.generated_history_paths.insert(0, save_path)
                            if self._is_billable_image_path(img_path):
                                real_count += 1
                            else:
                                mock_count += 1
                self.current_worker = None
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='写实模特生成未返回真实图片'
                )
                if hasattr(self, 'update_generated_images'):
                    self.update_generated_images()
                self._refresh_custom_model_results()
                self._refresh_custom_model_history()
                if real_count > 0:
                    self.custom_model_status.setText('生成完成:已输出写实白底模特图。')
                elif mock_count > 0:
                    self.custom_model_status.setText('未生成真实图片(仅占位图),预扣费用已返还。')
                else:
                    self.custom_model_status.setText('生成失败:未返回有效图片,预扣费用已返还。')

            def on_err(msg):
                self._clear_list_loading(self.custom_model_result_list)
                self._refund_generation_balance(billing_ticket, reason=f'写实模特生成失败:{msg}')
                self.current_worker = None
                self.custom_model_status.setText('生成失败,请重试。')
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')

            self.current_worker = _ModelWorker(self.ai_model, desc, quality, ref_path)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()

        def on_preview(item):
            if not item:
                return
            p = item.data(Qt.UserRole)
            if p and os.path.exists(p):
                ImageViewerDialog(QPixmap(p), self).exec_()

        def on_custom_model_context_menu(pos):
            item = self.custom_model_result_list.itemAt(pos)
            if not item:
                return
            img_path = item.data(Qt.UserRole)
            if not img_path or not os.path.exists(img_path):
                return
            menu = QMenu(self.custom_model_result_list)
            menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')

            set_default_action = QAction('◎  设为默认模特', self.custom_model_result_list)
            set_default_action.triggered.connect(lambda: _set_default_model_path(img_path))
            menu.addAction(set_default_action)

            preview_action = QAction('⌕  预览大图', self.custom_model_result_list)
            preview_action.triggered.connect(lambda: ImageViewerDialog(QPixmap(img_path), self).exec_())
            menu.addAction(preview_action)
            menu.exec_(self.custom_model_result_list.mapToGlobal(pos))

        def on_set_default_btn():
            item = self.custom_model_result_list.currentItem()
            if not item:
                QMessageBox.warning(page, '提示', '请先在结果列表中选中一张模特图。')
                return
            img_path = item.data(Qt.UserRole)
            _set_default_model_path(img_path)

        gen_btn.clicked.connect(on_generate)
        self.custom_model_set_default_btn.clicked.connect(on_set_default_btn)
        self.custom_model_result_list.itemDoubleClicked.connect(on_preview)
        self.custom_model_result_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.custom_model_result_list.customContextMenuRequested.connect(on_custom_model_context_menu)
        _refresh_custom_model_results()
        _refresh_custom_model_history()

        main.addWidget(left)
        main.addWidget(right, 1)
        layout.addLayout(main, 1)
        return page

    def create_virtual_tryon_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        main = QHBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        left = QWidget()
        left.setFixedWidth(self._left_panel_w(540))
        left.setStyleSheet('background:white;')
        lv = QVBoxLayout(left)
        lv.setContentsMargins(40, 40, 12, 40)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(16)

        row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        row.addWidget(back_btn)
        ttl = QLabel('模特试穿')
        ttl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        ttl.setStyleSheet('color:#1D1D1F;')
        row.addWidget(ttl)
        row.addStretch()
        cl.addLayout(row)

        tip = QLabel('上传款式图后,可选输入搭配/姿势/背景描述;不输入则系统按服装风格自动生成。')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(tip)

        self.virtual_tryon_default_lbl = QLabel('默认模特:未设置(将使用系统模特)')
        self.virtual_tryon_default_lbl.setStyleSheet('color:#6750A4;')
        cl.addWidget(self.virtual_tryon_default_lbl)

        cl.addWidget(QLabel('服装上传模式'))
        tryon_mode_row = QHBoxLayout()
        self.virtual_tryon_garment_mode_group = QButtonGroup(self)
        mode_options = [('full', '全身单品(连衣裙/连体)'), ('split', '上装+下装'), ('top_only', '仅上装(自动补下装)'), ('bottom_only', '仅下装(自动补上装)')]
        for idx, (mode_key, mode_text) in enumerate(mode_options):
            btn = QPushButton(mode_text)
            btn.setCheckable(True)
            btn.mode_key = mode_key
            btn.setFixedHeight(48)  # UI-004
            if idx == 0:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.virtual_tryon_garment_mode_group.addButton(btn, idx)
            tryon_mode_row.addWidget(btn)
        tryon_mode_row.addStretch()
        cl.addLayout(tryon_mode_row)

        virtual_tryon_style_title = QLabel('主服装图*')
        virtual_tryon_style_title.setFont(get_font('lg', QFont.Medium))
        cl.addWidget(virtual_tryon_style_title)
        self.virtual_tryon_style_area = DragDropUploadArea('点击或拖拽上传主服装图', save_dir=self.style_images_dir)
        self.virtual_tryon_style_area.setFixedHeight(286)
        cl.addWidget(self.virtual_tryon_style_area)

        self.virtual_tryon_second_lbl = QLabel('次服装图(上装+下装模式必传)')
        self.virtual_tryon_second_lbl.setStyleSheet('color:#6B7280;')
        cl.addWidget(self.virtual_tryon_second_lbl)
        self.virtual_tryon_second_area = DragDropUploadArea('点击或拖拽上传次服装图', save_dir=self.style_images_dir)
        self.virtual_tryon_second_area.setFixedHeight(180)
        self.virtual_tryon_second_area.setVisible(False)
        cl.addWidget(self.virtual_tryon_second_area)

        def _toggle_tryon_mode_ui():
            checked_mode_btn = self.virtual_tryon_garment_mode_group.checkedButton() if hasattr(self, 'virtual_tryon_garment_mode_group') else None
            mode_key = checked_mode_btn.mode_key if checked_mode_btn and hasattr(checked_mode_btn, 'mode_key') else 'full'
            is_split = mode_key == 'split'
            self.virtual_tryon_second_area.setVisible(is_split)
            self.virtual_tryon_second_lbl.setVisible(is_split)
            if mode_key == 'full':
                self.virtual_tryon_style_area.hint_text = '点击或拖拽上传全身单品(连衣裙/连体)'
                self.virtual_tryon_style_area.show_hint()
            elif mode_key == 'top_only':
                self.virtual_tryon_style_area.hint_text = '点击或拖拽上传上装图(系统自动补下装)'
                self.virtual_tryon_style_area.show_hint()
            elif mode_key == 'bottom_only':
                self.virtual_tryon_style_area.hint_text = '点击或拖拽上传下装图(系统自动补上装)'
                self.virtual_tryon_style_area.show_hint()
            else:
                self.virtual_tryon_style_area.hint_text = '点击或拖拽上传上装图(再上传下装图)'
                self.virtual_tryon_style_area.show_hint()

        for _b in self.virtual_tryon_garment_mode_group.buttons():
            _b.clicked.connect(_toggle_tryon_mode_ui)
        _toggle_tryon_mode_ui()

        hist_lbl = QLabel('历史款式图')
        hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(hist_lbl)

        hist_scroll = QScrollArea()
        hist_scroll.setWidgetResizable(True)
        hist_scroll.setFrameShape(QFrame.NoFrame)
        hist_scroll.setMinimumHeight(106)
        hist_scroll.setMaximumHeight(106)
        hist_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hist_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        hist_scroll.setStyleSheet('QScrollArea{background-color: transparent;border:none;}' + SCROLLBAR_STYLE)

        hist_container = QWidget()
        self.virtual_tryon_style_hist_layout = QHBoxLayout()
        self.virtual_tryon_style_hist_layout.setContentsMargins(0, 0, 0, 0)
        self.virtual_tryon_style_hist_layout.setSpacing(8)
        self.virtual_tryon_style_hist_layout.addStretch()
        hist_container.setLayout(self.virtual_tryon_style_hist_layout)
        hist_scroll.setWidget(hist_container)
        cl.addWidget(hist_scroll)

        virtual_tryon_prompt_title = QLabel('搭配/姿势/背景描述(可选)')
        virtual_tryon_prompt_title.setFont(QFont('.AppleSystemUIFont', 17, QFont.Medium))
        cl.addWidget(virtual_tryon_prompt_title)
        self.virtual_tryon_prompt_input = QTextEdit()
        self.virtual_tryon_prompt_input.setMinimumHeight(120)
        self.virtual_tryon_prompt_input.setPlaceholderText('例如:手提黑色托特包,银色耳环,自然站姿,室内大片感灰调背景,晨光从左侧打光。')
        self.virtual_tryon_prompt_input.setStyleSheet('QTextEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:12px;padding:10px;font-size:16px;}QTextEdit:focus{border-color:#6750A4;background:white;}')
        cl.addWidget(self.virtual_tryon_prompt_input)

        auto_tip = QLabel('未填写时自动策略:按服装风格推断搭配、背景与姿势,并保证现实光影逻辑。')
        auto_tip.setWordWrap(True)
        auto_tip.setStyleSheet('color:#6B7280;font-size:12px;')
        cl.addWidget(auto_tip)

        cl.addWidget(QLabel('风格模板'))
        style_row = QHBoxLayout()
        self.virtual_tryon_style_template_group = QButtonGroup(self)
        style_options = [('auto', '自动推荐'), ('commercial', '通用商业'), ('street', '街拍氛围'), ('studio_white', '白底棚拍'), ('indoor_luxe', '轻奢室内'), ('new_chinese', '新中式')]
        for idx, (style_key, style_text) in enumerate(style_options):
            btn = QPushButton(style_text)
            btn.setCheckable(True)
            btn.style_key = style_key
            btn.setFixedHeight(48)  # UI-004
            if idx == 0:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.virtual_tryon_style_template_group.addButton(btn, idx)
            style_row.addWidget(btn)
        style_row.addStretch()
        cl.addLayout(style_row)

        cl.addWidget(QLabel('姿势模板'))
        pose_row = QHBoxLayout()
        self.virtual_tryon_pose_group = QButtonGroup(self)
        pose_options = [('auto', '自动'), ('walk', '通勤走动'), ('lookback', '回眸半步'), ('lean', '轻倚站姿'), ('street', '抓拍微动态')]
        for idx, (pose_key, pose_text) in enumerate(pose_options):
            btn = QPushButton(pose_text)
            btn.setCheckable(True)
            btn.pose_key = pose_key
            btn.setFixedHeight(48)  # UI-004
            if idx == 0:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.virtual_tryon_pose_group.addButton(btn, idx)
            pose_row.addWidget(btn)
        pose_row.addStretch()
        cl.addLayout(pose_row)

        cl.addWidget(QLabel('生成数量'))
        tryon_cnt_row = QHBoxLayout()
        tryon_cnt_row.setSpacing(12)
        self.virtual_tryon_count_group = QButtonGroup(self)
        for i in range(1, 5):
            cb = QPushButton(str(i))
            cb.setFixedSize(self._ui_w(72), self._ui_h(44))
            cb.setCheckable(True)
            if i == 1:
                cb.setChecked(True)
            cb.setStyleSheet('QPushButton{background-color:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:16px;font-weight:500;}QPushButton:hover{background-color:#F6F1FA;}QPushButton:checked{background-color:#6750A4;color:white;border-color:#6750A4;}')
            self.virtual_tryon_count_group.addButton(cb, i)
            tryon_cnt_row.addWidget(cb)
        tryon_cnt_row.addStretch()
        cl.addLayout(tryon_cnt_row)

        cl.addWidget(QLabel('生成清晰度'))
        self.virtual_tryon_quality_group, qrow = self._create_quality_selector('#6750A4')
        cl.addLayout(qrow)

        self.virtual_tryon_status_lbl = QLabel('就绪:上传款式图后点击生成。')
        self.virtual_tryon_status_lbl.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(self.virtual_tryon_status_lbl)

        gen_btn = QPushButton('开始试穿生成')
        gen_btn.setFixedHeight(50)
        gen_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        cl.addWidget(gen_btn)

        cl.addStretch()
        scroll.setWidget(content)
        lv.addWidget(scroll)

        right = QFrame()
        right.setStyleSheet('background:#FAFAFA;')
        rv = QVBoxLayout(right)
        rv.setContentsMargins(32, 32, 32, 32)
        rv.setSpacing(12)
        title2 = QLabel('试穿结果')
        title2.setFont(get_font('2xl', QFont.Medium))
        title2.setStyleSheet('color:#1D1D1F;')
        rv.addWidget(title2)

        self.virtual_tryon_meta_lbl = QLabel('')
        self.virtual_tryon_meta_lbl.setWordWrap(True)
        self.virtual_tryon_meta_lbl.setStyleSheet('color:#6B7280;font-size:12px;')
        rv.addWidget(self.virtual_tryon_meta_lbl)

        self.virtual_tryon_result_list = QListWidget()
        self.virtual_tryon_result_list.setViewMode(QListWidget.IconMode)
        self.virtual_tryon_result_list.setResizeMode(QListWidget.Adjust)
        self.virtual_tryon_result_list.setIconSize(QSize(220, 300))
        self.virtual_tryon_result_list.setGridSize(QSize(250, 340))
        self.virtual_tryon_result_list.setSpacing(12)
        self.virtual_tryon_result_list.setMovement(QListView.Static)
        self.virtual_tryon_result_list.setStyleSheet('QListWidget{border:1px solid #E5E7EB;border-radius:12px;background:#FFFFFF;padding:10px;} QListWidget::item{padding:6px;border-radius:8px;} QListWidget::item:selected{background:#EEE8FA;color:#4C1D95;}')
        rv.addWidget(self.virtual_tryon_result_list, 1)

        def _refresh_virtual_tryon_results():
            self.virtual_tryon_result_list.clear()
            default_path = self._get_setting(f'user_{self.user_id}_default_model_image', '')
            self.default_model_image_path = default_path if (default_path and os.path.exists(default_path)) else ''
            if self.default_model_image_path:
                self.virtual_tryon_default_lbl.setText(f'默认模特:{os.path.basename(self.default_model_image_path)}')
            else:
                self.virtual_tryon_default_lbl.setText('默认模特:未设置(将使用系统模特)')

            for p in getattr(self, 'generated_history_paths', [])[:80]:
                if not os.path.basename(p).lower().startswith('virtual_tryon_'):
                    continue
                item = QListWidgetItem(os.path.basename(p))
                item.setData(Qt.UserRole, p)
                px = QPixmap(p)
                if not px.isNull():
                    item.setIcon(QIcon(px.scaled(220, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                self.virtual_tryon_result_list.addItem(item)

        self._refresh_virtual_tryon_results = _refresh_virtual_tryon_results

        def _refresh_virtual_tryon_style_history():
            if not hasattr(self, 'virtual_tryon_style_hist_layout'):
                return
            for i in reversed(range(self.virtual_tryon_style_hist_layout.count())):
                it = self.virtual_tryon_style_hist_layout.itemAt(i)
                if it and it.widget():
                    it.widget().deleteLater()

            hist = self.style_history if hasattr(self, 'style_history') else []
            paths = self.style_history_paths if hasattr(self, 'style_history_paths') else []
            for i, pixmap in enumerate(hist):
                path = paths[i] if i < len(paths) else None
                if not path:
                    continue

                item = QFrame()
                item.setFixedSize(80, 80)
                item.setStyleSheet("""
                    QFrame {
                        background-color: #FAFAFA;
                        border-radius: 8px;
                        border: 1px solid transparent;
                    }
                    QFrame:hover {
                        border: 2px solid #6750A4;
                    }
                """)
                item.setCursor(Qt.PointingHandCursor)
                item.current_image_path = path

                item_layout = QVBoxLayout(item)
                item_layout.setContentsMargins(4, 4, 4, 4)
                img_label = QLabel()
                img_label.setAlignment(Qt.AlignCenter)
                img_label.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                item_layout.addWidget(img_label)

                self._bind_history_hover_preview(item, path, page)

                def _on_press(event, _pixmap=pixmap, _path=path):
                    if event.button() == Qt.LeftButton:
                        self.virtual_tryon_style_area.show_image(_pixmap, _path, skip_save=True)
                item.mousePressEvent = _on_press

                self.virtual_tryon_style_hist_layout.insertWidget(self.virtual_tryon_style_hist_layout.count() - 1, item)

        def _preview_tryon(item):
            if not item:
                return
            p = item.data(Qt.UserRole)
            if p and os.path.exists(p):
                ImageViewerDialog(QPixmap(p), self).exec_()

        def _tryon_context_menu(pos):
            item = self.virtual_tryon_result_list.itemAt(pos)
            if not item:
                return
            p = item.data(Qt.UserRole)
            if not p or not os.path.exists(p):
                return

            menu = QMenu(self.virtual_tryon_result_list)
            menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')

            preview_action = QAction('⌕  预览大图', self.virtual_tryon_result_list)
            preview_action.triggered.connect(lambda: ImageViewerDialog(QPixmap(p), self).exec_())
            menu.addAction(preview_action)

            open_folder_action = QAction('📁  打开文件所在位置', self.virtual_tryon_result_list)
            open_folder_action.triggered.connect(lambda: self._open_image_folder(p))
            menu.addAction(open_folder_action)

            menu.exec_(self.virtual_tryon_result_list.mapToGlobal(pos))

        self._refresh_virtual_tryon_style_history = _refresh_virtual_tryon_style_history

        def on_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            style_path = self.virtual_tryon_style_area.current_image_path
            if not style_path:
                QMessageBox.warning(page, '提示', '请上传主服装图')
                return
            mode_btn = self.virtual_tryon_garment_mode_group.checkedButton() if hasattr(self, 'virtual_tryon_garment_mode_group') else None
            garment_mode = mode_btn.mode_key if mode_btn and hasattr(mode_btn, 'mode_key') else 'full'
            second_path = self.virtual_tryon_second_area.current_image_path if hasattr(self, 'virtual_tryon_second_area') else None
            if garment_mode == 'split' and not second_path:
                QMessageBox.warning(page, '提示', '上装+下装模式请上传次服装图')
                return
            user_text = self.virtual_tryon_prompt_input.toPlainText().strip()
            quality = self._selected_quality(getattr(self, 'virtual_tryon_quality_group', None))
            num_images = self.virtual_tryon_count_group.checkedId() if hasattr(self, 'virtual_tryon_count_group') else 1
            if num_images == -1:
                num_images = 1
            is_retry = self._scene_generate_count.get('virtual_tryon', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality,
                scene_name='模特试穿',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['virtual_tryon'] = self._scene_generate_count.get('virtual_tryon', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '模特试穿')
            if billing_ticket is None:
                return
            pose_btn = self.virtual_tryon_pose_group.checkedButton() if hasattr(self, 'virtual_tryon_pose_group') else None
            pose_template = pose_btn.pose_key if pose_btn and hasattr(pose_btn, 'pose_key') else 'auto'
            style_btn = self.virtual_tryon_style_template_group.checkedButton() if hasattr(self, 'virtual_tryon_style_template_group') else None
            style_template = style_btn.style_key if style_btn and hasattr(style_btn, 'style_key') else 'auto'

            model_path = self._get_setting(f'user_{self.user_id}_default_model_image', '')
            if not model_path or not os.path.exists(model_path):
                model_path = None
            auto_mode = 'auto' if not user_text else 'manual'
            pose_text_map = {'auto': '自动', 'walk': '通勤走动', 'lookback': '回眸半步', 'lean': '轻倚站姿', 'street': '抓拍微动态'}
            pose_text = pose_text_map.get(pose_template, '自动')
            style_text_map = {'auto': '自动推荐', 'commercial': '通用商业', 'street': '街拍氛围', 'studio_white': '白底棚拍', 'indoor_luxe': '轻奢室内', 'new_chinese': '新中式'}
            style_text = style_text_map.get(style_template, '自动推荐')
            self.virtual_tryon_meta_lbl.setText(f'模式:{auto_mode} | 调性一致:开启 | 风格模板:{style_text} | 姿势模板:{pose_text} | 默认模特:{"已使用" if model_path else "系统模特"}')
            self.virtual_tryon_status_lbl.setText('试穿生成中,请稍候...')
            self._show_list_loading(self.virtual_tryon_result_list, '正在试穿生成...')

            class _TryonWorker(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, style_img, second_img, garment_mode, model_img, prompt, quality_key, pose_template, style_template, num_images):
                    super().__init__()
                    self2.model = model
                    self2.style_img = style_img
                    self2.second_img = second_img
                    self2.garment_mode = garment_mode
                    self2.model_img = model_img
                    self2.prompt = prompt
                    self2.quality_key = quality_key
                    self2.pose_template = pose_template
                    self2.style_template = style_template
                    self2.num_images = max(1, int(num_images or 1))
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.virtual_tryon(self2.style_img, self2.model_img, self2.prompt, self2.quality_key, pose_template=self2.pose_template, style_template=self2.style_template, num_images=self2.num_images, garment_mode=self2.garment_mode, second_garment_image=self2.second_img))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def on_done(paths):
                from datetime import datetime
                import uuid
                self._clear_list_loading(self.virtual_tryon_result_list)
                real_count = 0
                mock_count = 0
                for img_path in paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                            save_path = os.path.join(self.generated_images_dir, f'virtual_tryon_{ts}_{uuid.uuid4()}.png')
                            px.save(save_path)
                            self.generated_history.insert(0, px)
                            self.generated_history_paths.insert(0, save_path)
                            if self._is_billable_image_path(img_path):
                                real_count += 1
                            else:
                                mock_count += 1
                self.current_worker = None
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='模特试穿未生成真实图片'
                )
                if hasattr(self, 'update_generated_images'):
                    self.update_generated_images()
                self._refresh_virtual_tryon_results()
                self._refresh_virtual_tryon_style_history()
                if real_count > 0:
                    qc = getattr(self.ai_model, 'last_tryon_qc', {'passed': True, 'reasons': []})
                    status = '通过' if qc.get('passed') else '待复核'
                    self.virtual_tryon_meta_lbl.setText(self.virtual_tryon_meta_lbl.text() + f' | 质检:{status}')
                    self.virtual_tryon_status_lbl.setText('试穿生成完成。')
                elif mock_count > 0:
                    self.virtual_tryon_status_lbl.setText('未生成真实图片(仅占位图),本次不扣费。')
                else:
                    self.virtual_tryon_status_lbl.setText('生成失败:未返回有效图片。')

            def on_err(msg):
                self._clear_list_loading(self.virtual_tryon_result_list)
                self._refund_generation_balance(billing_ticket, reason=f'模特试穿失败:{msg}')
                self.current_worker = None
                self.virtual_tryon_status_lbl.setText('生成失败,请重试。')
                QMessageBox.critical(page, '错误', f'试穿生成失败:{msg}')

            self.current_worker = _TryonWorker(self.ai_model, style_path, second_path, garment_mode, model_path, user_text, quality, pose_template, style_template, num_images)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()

        gen_btn.clicked.connect(on_generate)
        self.virtual_tryon_result_list.itemDoubleClicked.connect(_preview_tryon)
        self.virtual_tryon_result_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.virtual_tryon_result_list.customContextMenuRequested.connect(_tryon_context_menu)
        _refresh_virtual_tryon_results()
        _refresh_virtual_tryon_style_history()

        main.addWidget(left)
        main.addWidget(right, 1)
        layout.addLayout(main, 1)
        return page

    def create_style_remodel_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)

        main = QHBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        left = QWidget()
        left.setFixedWidth(self._left_panel_w(520))
        left.setStyleSheet('background:white;')
        left_outer = QVBoxLayout(left)
        left_outer.setContentsMargins(40, 40, 12, 40)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}')

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(18)

        row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        row.addWidget(back_btn)
        title = QLabel('款改款')
        title.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        row.addWidget(title)
        row.addStretch()
        cl.addLayout(row)

        tip = QLabel('上传款式图并输入改款说明,例如:领口改成V领,其他部分保持不变。')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#1E4E79;padding:4px 0;')
        cl.addWidget(tip)

        cl.addWidget(QLabel('款式图*'))
        self.style_remodel_upload_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.style_remodel_upload_area.setFixedHeight(320)
        self.style_remodel_upload_area.image_changed.connect(lambda px: self.style_remodel_mask_area.set_base_pixmap(px) if hasattr(self, 'style_remodel_mask_area') else None)
        cl.addWidget(self.style_remodel_upload_area)

        def _mk_hist(title_text):
            cl.addWidget(QLabel(title_text))
            s = QScrollArea()
            s.setWidgetResizable(True)
            s.setFrameShape(QFrame.NoFrame)
            s.setFixedHeight(104)
            c = QWidget()
            l = QHBoxLayout(c)
            l.setContentsMargins(0, 0, 0, 0)
            l.setSpacing(8)
            l.addStretch()
            s.setWidget(c)
            cl.addWidget(s)
            return l

        self._style_remodel_style_hist_layout = _mk_hist('历史生成图')
        self._style_remodel_lineart_hist_layout = _mk_hist('历史线稿图')

        from PyQt5.QtWidgets import QTextEdit
        cl.addWidget(QLabel('改款描述*'))
        self.style_remodel_prompt_input = QTextEdit()
        self.style_remodel_prompt_input.setPlaceholderText('例如:领口改成V领,其他保持不变')
        self.style_remodel_prompt_input.setMinimumHeight(110)
        cl.addWidget(self.style_remodel_prompt_input)

        mode_lbl = QLabel('改款模式')
        mode_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(mode_lbl)
        mode_row = QHBoxLayout()
        self.style_remodel_mode_group = QButtonGroup(self)
        auto_btn = QPushButton('自动改款')
        auto_btn.setCheckable(True)
        auto_btn.setChecked(True)
        auto_btn.mode_key = 'auto'
        mask_btn = QPushButton('局部涂抹改款')
        mask_btn.setCheckable(True)
        mask_btn.mode_key = 'mask'
        for b in [auto_btn, mask_btn]:
            b.setFixedHeight(48)  # UI-005
            b.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;}QPushButton:checked{background:#3478C9;color:white;border-color:#3478C9;}')
            self.style_remodel_mode_group.addButton(b)
            mode_row.addWidget(b)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        self.style_remodel_mask_area = MaskPaintArea()
        self.style_remodel_mask_area.setFixedHeight(420)
        self.style_remodel_mask_area.setVisible(False)
        cl.addWidget(self.style_remodel_mask_area)

        brush_row = QHBoxLayout()
        brush_row.addWidget(QLabel('笔刷'))
        self.style_remodel_brush_slider = QSlider(Qt.Horizontal)
        self.style_remodel_brush_slider.setRange(6, 80)
        self.style_remodel_brush_slider.setValue(24)
        self.style_remodel_brush_slider.valueChanged.connect(lambda v: self.style_remodel_mask_area.set_brush_size(v))
        brush_row.addWidget(self.style_remodel_brush_slider)
        clear_mask_btn = QPushButton('清空涂抹')
        clear_mask_btn.clicked.connect(lambda: self.style_remodel_mask_area.clear_mask())
        brush_row.addWidget(clear_mask_btn)
        self._style_remodel_brush_row_holder = QWidget()
        self._style_remodel_brush_row_holder.setLayout(brush_row)
        self._style_remodel_brush_row_holder.setVisible(False)
        cl.addWidget(self._style_remodel_brush_row_holder)

        def _sync_mode():
            btn = self.style_remodel_mode_group.checkedButton()
            use_mask = bool(btn and getattr(btn, 'mode_key', 'auto') == 'mask')
            self.style_remodel_mask_area.setVisible(use_mask)
            self._style_remodel_brush_row_holder.setVisible(use_mask)
            self.style_remodel_mask_area.setCursor(Qt.BlankCursor if use_mask else Qt.ArrowCursor)

        auto_btn.clicked.connect(_sync_mode)
        mask_btn.clicked.connect(_sync_mode)
        _sync_mode()

        cl.addWidget(QLabel('生成清晰度'))
        self.style_remodel_quality_group, qrow = self._create_quality_selector('#3478C9')
        cl.addLayout(qrow)

        cl.addWidget(QLabel('生成数量'))
        nrow = QHBoxLayout()
        self.style_remodel_count_group = QButtonGroup()
        for i in range(1, 5):
            b = QPushButton(str(i))
            b.setFixedSize(self._ui_w(72), self._ui_h(44))
            b.setCheckable(True)
            if i == 1:
                b.setChecked(True)
            self.style_remodel_count_group.addButton(b, i)
            nrow.addWidget(b)
        nrow.addStretch()
        cl.addLayout(nrow)

        def _clear(lay):
            while lay.count() > 1:
                item = lay.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()

        def _add_thumb(lay, pixmap, path):
            if pixmap.isNull() or not path:
                return
            b = QPushButton()
            b.setFixedSize(92, 92)
            b.setIcon(QIcon(pixmap.scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
            b.setIconSize(QSize(84, 84))
            self._bind_history_hover_preview(b, path, page)
            def _use_hist():
                px = QPixmap(path)
                self.style_remodel_upload_area.show_image(px, path, skip_save=True)
                if hasattr(self, 'style_remodel_mask_area'):
                    self.style_remodel_mask_area.set_base_pixmap(px)
            b.clicked.connect(_use_hist)
            lay.insertWidget(lay.count() - 1, b)

        def _refresh_histories():
            _clear(self._style_remodel_style_hist_layout)
            _clear(self._style_remodel_lineart_hist_layout)
            for px, p in list(zip(getattr(self, 'generated_history', []), getattr(self, 'generated_history_paths', [])))[:12]:
                _add_thumb(self._style_remodel_style_hist_layout, px, p)
            for px, p in list(zip(getattr(self, 'lineart_history', []), getattr(self, 'lineart_history_paths', [])))[:12]:
                _add_thumb(self._style_remodel_lineart_hist_layout, px, p)

        self._refresh_style_remodel_histories = _refresh_histories

        gen_btn = QPushButton('开始款改款')

        def on_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            style_path = self.style_remodel_upload_area.current_image_path
            if not style_path:
                QMessageBox.warning(page, '提示', '请先上传款式图')
                return
            prompt = self.style_remodel_prompt_input.toPlainText().strip()
            if not prompt:
                QMessageBox.warning(page, '提示', '请填写改款描述')
                return
            num_images = self.style_remodel_count_group.checkedId() or 1
            if num_images == -1:
                num_images = 1
            quality_key = self._selected_quality(getattr(self, 'style_remodel_quality_group', None))
            mode_btn = self.style_remodel_mode_group.checkedButton() if hasattr(self, 'style_remodel_mode_group') else None
            use_mask_mode = bool(mode_btn and getattr(mode_btn, 'mode_key', 'auto') == 'mask')
            mask_path = None
            if use_mask_mode and hasattr(self, 'style_remodel_mask_area'):
                if not self.style_remodel_mask_area.has_mask():
                    QMessageBox.warning(page, '提示', '请先在蒙版区域涂抹要修改的位置')
                    return
                mask_path = os.path.join(self.user_data_dir, f'style_remodel_mask_{self.user_id}.png')
                saved = self.style_remodel_mask_area.export_mask_to_file(mask_path)
                if not saved:
                    QMessageBox.warning(page, '提示', '蒙版保存失败,请重试')
                    return

            is_retry = self._scene_generate_count.get('style_remodel', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='款改款',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['style_remodel'] = self._scene_generate_count.get('style_remodel', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '款改款')
            if billing_ticket is None:
                return

            self._show_grid_loading(self._style_remodel_result_layout, count=num_images)

            class _W(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, img_path, txt, n, q, m):
                    super().__init__()
                    self2.model, self2.img_path, self2.txt, self2.n, self2.q, self2.m = model, img_path, txt, n, q, m
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.style_remodel(self2.img_path, self2.txt, self2.n, self2.q, self2.m))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def _done(image_paths):
                self._clear_grid_loading(self._style_remodel_result_layout)
                from datetime import datetime
                real_count = 0
                mock_count = 0
                for img_path in image_paths:
                    if not os.path.exists(img_path):
                        continue
                    px = QPixmap(img_path)
                    if px.isNull():
                        continue
                    self.generated_history.insert(0, px)
                    if os.path.basename(img_path).startswith('mock_'):
                        mock_count += 1
                    else:
                        real_count += 1
                    try:
                        import uuid
                        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                        ext = os.path.splitext(img_path)[1] or '.png'
                        sp = os.path.join(self.generated_images_dir, f'{ts}_{uuid.uuid4()}{ext}')
                        px.save(sp)
                        if not hasattr(self, 'generated_history_paths'):
                            self.generated_history_paths = []
                        self.generated_history_paths.insert(0, sp)
                    except Exception as ex:
                        print(f'保存生成图片失败: {ex}')
                self._refresh_style_remodel_results()
                self._refresh_style_remodel_histories()
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='款改款未生成真实图片'
                )
                self.current_worker = None
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张改款图!')
                elif real_count > 0:
                    QMessageBox.warning(page, '部分成功', f'生成 {real_count} 张真实图片,{mock_count} 张占位图。')
                else:
                    QMessageBox.warning(page, 'AI 未返回真实图片', f'未生成真实图片(展示 {mock_count} 张占位图)。')

            def _err(msg):
                self._clear_grid_loading(self._style_remodel_result_layout)
                self._refund_generation_balance(billing_ticket, reason=f'款改款失败:{msg}')
                self.current_worker = None
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')

            self.current_worker = _W(self.ai_model, style_path, prompt, num_images, quality_key, mask_path)
            self.current_worker.finished.connect(_done)
            self.current_worker.error.connect(_err)
            self.current_worker.start()

        gen_btn.clicked.connect(on_generate)
        cl.addWidget(gen_btn)
        cl.addStretch()

        scroll.setWidget(content)
        left_outer.addWidget(scroll)

        right = QFrame()
        right.setStyleSheet('background:#FAFAFA;')
        rv = QVBoxLayout(right)
        rv.setContentsMargins(40, 40, 40, 40)
        rv.addWidget(QLabel('改款结果'))
        rs = QScrollArea()
        rs.setWidgetResizable(True)
        rs.setFrameShape(QFrame.NoFrame)
        rs.setStyleSheet('QScrollArea{background:transparent;border:none;}')
        rc = QFrame()
        self._style_remodel_result_layout = QGridLayout(rc)
        self._style_remodel_result_layout.setContentsMargins(16, 16, 16, 16)
        self._style_remodel_result_layout.setSpacing(12)
        self._style_remodel_result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        rs.setWidget(rc)
        rv.addWidget(rs, 1)

        self._refresh_style_remodel_histories()
        self._refresh_style_remodel_results()

        main.addWidget(left)
        main.addWidget(right, 1)
        layout.addLayout(main, 1)
        return page

    def _refresh_style_remodel_results(self):
        if not hasattr(self, '_style_remodel_result_layout'):
            return
        for i in reversed(range(self._style_remodel_result_layout.count())):
            item = self._style_remodel_result_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()
        if not self.generated_history:
            lbl = QLabel('上传款式图并输入改款描述后,结果会展示在这里')
            lbl.setAlignment(Qt.AlignCenter)
            self._style_remodel_result_layout.addWidget(lbl, 0, 0, 1, 2)
            return
        paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
        for idx, pixmap in enumerate(self.generated_history[:20]):
            slot = QFrame()
            slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            slot.setMinimumHeight(400)
            slot.current_pixmap = pixmap
            slot.current_image_path = paths[idx] if idx < len(paths) else None
            sl = QVBoxLayout(slot)
            # 使用响应式图片标签,随容器大小自动调整
            img_label = ResponsiveImageLabel(pixmap, min_size=200)
            sl.addWidget(img_label)
            slot.mousePressEvent = (lambda s: (lambda e: ImageViewerDialog(s.current_pixmap, None).exec_() if e.button() == Qt.LeftButton and s.current_pixmap else None))(slot)
            _attach_drag(slot)
            self._style_remodel_result_layout.addWidget(slot, idx // 2, idx % 2)


    def create_pattern_export_page(self):
        """工业版图导出页面:将款式图反推并导出多尺码 DXF/SVG/校核表。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main_content = QHBoxLayout()
        main_content.setContentsMargins(0, 0, 0, 0)
        main_content.setSpacing(0)

        left_panel = QWidget()
        left_panel.setFixedWidth(self._left_panel_w(520))
        left_panel.setStyleSheet('background-color: white;')
        left_outer = QVBoxLayout(left_panel)
        left_outer.setContentsMargins(40, 40, 12, 40)
        left_outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(20)

        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)
        h_lbl = QLabel('工业版图导出')
        h_lbl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        h_lbl.setStyleSheet('color: #1D1D1F;')
        header_row.addWidget(h_lbl)
        header_row.addStretch()
        cl.addLayout(header_row)

        tip_card = QFrame()
        tip_card.setStyleSheet('QFrame{background-color:transparent;border:none;}')
        tip_vl = QVBoxLayout(tip_card)
        tip_vl.setContentsMargins(16, 12, 16, 12)
        tip_t = QLabel('◎  版图导出(DXF 分层 + 校核表)')
        tip_t.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        tip_t.setStyleSheet('color: #145DA0;')
        tip_vl.addWidget(tip_t)
        tip_d = QLabel('上传款式图,输入模特参数和尺码,系统会导出各尺码 DXF/SVG,并附带放码差异和 PASS/FAIL 校核表。')
        tip_d.setFont(get_font('sm'))
        tip_d.setStyleSheet('color: #1E4E79;')
        tip_d.setWordWrap(True)
        tip_vl.addWidget(tip_d)
        cl.addWidget(tip_card)

        upload_lbl = QLabel('款式图*')
        upload_lbl.setFont(get_font('md', QFont.Medium))
        upload_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(upload_lbl)

        self.pattern_export_style_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.pattern_export_style_area.setFixedHeight(320)
        cl.addWidget(self.pattern_export_style_area)

        style_hist_lbl = QLabel('历史生成款式图')
        style_hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        style_hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(style_hist_lbl)

        style_hist_scroll = QScrollArea()
        style_hist_scroll.setWidgetResizable(True)
        style_hist_scroll.setFrameShape(QFrame.NoFrame)
        style_hist_scroll.setFixedHeight(108)
        style_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        style_hist_container = QWidget()
        self._pattern_export_style_hist_layout = QHBoxLayout(style_hist_container)
        self._pattern_export_style_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._pattern_export_style_hist_layout.setSpacing(8)
        self._pattern_export_style_hist_layout.addStretch()
        style_hist_scroll.setWidget(style_hist_container)
        cl.addWidget(style_hist_scroll)

        lineart_hist_lbl = QLabel('历史生成线稿库')
        lineart_hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        lineart_hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(lineart_hist_lbl)

        lineart_hist_scroll = QScrollArea()
        lineart_hist_scroll.setWidgetResizable(True)
        lineart_hist_scroll.setFrameShape(QFrame.NoFrame)
        lineart_hist_scroll.setFixedHeight(108)
        lineart_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        lineart_hist_container = QWidget()
        self._pattern_export_lineart_hist_layout = QHBoxLayout(lineart_hist_container)
        self._pattern_export_lineart_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._pattern_export_lineart_hist_layout.setSpacing(8)
        self._pattern_export_lineart_hist_layout.addStretch()
        lineart_hist_scroll.setWidget(lineart_hist_container)
        cl.addWidget(lineart_hist_scroll)

        def _clear_thumb_layout(layout_obj):
            while layout_obj.count() > 1:
                item = layout_obj.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()

        def _append_thumb(layout_obj, pixmap, path, source_kind):
            if pixmap.isNull() or not path:
                return
            thumb_btn = QPushButton()
            thumb_btn.setCursor(Qt.PointingHandCursor)
            thumb_btn.setFixedSize(92, 92)
            thumb_btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:2px;} QPushButton:hover{border-color:#6750A4;}')
            thumb_btn.setIcon(QIcon(pixmap.scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
            thumb_btn.setIconSize(QSize(84, 84))

            def _promote_recent(path_list, pixmap_list):
                if path not in path_list:
                    return
                idx = path_list.index(path)
                if idx <= 0:
                    return
                p = path_list.pop(idx)
                px = pixmap_list.pop(idx)
                path_list.insert(0, p)
                pixmap_list.insert(0, px)

            def _use_this():
                self.pattern_export_style_area.show_image(QPixmap(path), path, skip_save=True)
                if source_kind == 'style':
                    _promote_recent(self.generated_history_paths, self.generated_history)
                else:
                    _promote_recent(self.lineart_history_paths, self.lineart_history)
                self._refresh_pattern_export_histories()

            def _show_hover(_event):
                if not hasattr(self, '_pattern_export_hover_preview'):
                    self._pattern_export_hover_preview = QLabel(page)
                    self._pattern_export_hover_preview.setWindowFlags(Qt.ToolTip)
                    self._pattern_export_hover_preview.setStyleSheet('QLabel{background:#111827;border:1px solid #374151;border-radius:8px;padding:4px;}')
                px = QPixmap(path)
                if px.isNull():
                    return
                scaled = px.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self._pattern_export_hover_preview.setPixmap(scaled)
                self._pattern_export_hover_preview.resize(scaled.size() + QSize(8, 8))
                self._pattern_export_hover_preview.move(QCursor.pos() + QPoint(16, 16))
                self._pattern_export_hover_preview.show()

            def _hide_hover(_event):
                if hasattr(self, '_pattern_export_hover_preview'):
                    self._pattern_export_hover_preview.hide()

            thumb_btn.clicked.connect(_use_this)
            thumb_btn.enterEvent = _show_hover
            thumb_btn.leaveEvent = _hide_hover
            layout_obj.insertWidget(layout_obj.count() - 1, thumb_btn)

        def _refresh_pattern_export_histories():
            _clear_thumb_layout(self._pattern_export_style_hist_layout)
            _clear_thumb_layout(self._pattern_export_lineart_hist_layout)

            style_pairs = list(zip(getattr(self, 'generated_history', []), getattr(self, 'generated_history_paths', [])))
            lineart_pairs = list(zip(getattr(self, 'lineart_history', []), getattr(self, 'lineart_history_paths', [])))

            for px, p in style_pairs[:12]:
                _append_thumb(self._pattern_export_style_hist_layout, px, p, 'style')
            for px, p in lineart_pairs[:12]:
                _append_thumb(self._pattern_export_lineart_hist_layout, px, p, 'lineart')

        self._refresh_pattern_export_histories = _refresh_pattern_export_histories
        self._refresh_pattern_export_histories()

        input_style = """
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 10px;
                padding: 0 12px;
                font-size: 13px;
                color: #1D1D1F;
                min-height: 38px;
            }
            QLineEdit:focus {
                border-color: #3B82F6;
                background-color: white;
            }
        """

        def make_num_row(label_text, default=''):
            row = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setFixedWidth(88)
            lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
            lbl.setStyleSheet('color: #1D1D1F;')
            edit = QLineEdit()
            edit.setText(str(default))
            edit.setStyleSheet(input_style)
            row.addWidget(lbl)
            row.addWidget(edit)
            cl.addLayout(row)
            return edit

        self.pex_bust_input = make_num_row('胸围(cm)', '88')
        self.pex_waist_input = make_num_row('腰围(cm)', '68')
        self.pex_hip_input = make_num_row('臀围(cm)', '94')
        self.pex_shoulder_input = make_num_row('肩宽(cm)', '38')
        self.pex_height_input = make_num_row('身高(cm)', '168')
        self.pex_weight_input = make_num_row('克重(gsm)', '180')
        self.pex_seam_input = make_num_row('缝份(cm)', '1.0')
        self.pex_fit_input = make_num_row('拟合强度', '0.45')

        size_row = QHBoxLayout()
        size_lbl = QLabel('尺码')
        size_lbl.setFixedWidth(88)
        size_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        size_lbl.setStyleSheet('color: #1D1D1F;')
        self.pex_sizes_input = QLineEdit()
        self.pex_sizes_input.setText('S,M,L,XL')
        self.pex_sizes_input.setPlaceholderText('例如:XS,S,M,L,XL')
        self.pex_sizes_input.setStyleSheet(input_style)
        size_row.addWidget(size_lbl)
        size_row.addWidget(self.pex_sizes_input)
        cl.addLayout(size_row)

        export_btn = QPushButton('导出版图文件')
        export_btn.setFixedHeight(48)  # UI-005
        export_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563EB;
                color: white;
                border: none;
                border-radius: 14px;
                font-size: 16px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #1D4ED8; }
        """)
        cl.addWidget(export_btn)

        cl.addStretch()
        scroll.setWidget(content)
        left_outer.addWidget(scroll)

        right_panel = QFrame()
        right_panel.setStyleSheet('QFrame{background-color:white;border-left:1px solid #E8E0F0;}')
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(24, 24, 24, 24)
        right_layout.setSpacing(12)

        r_title = QLabel('导出结果')
        r_title.setFont(get_font('lg', QFont.Medium))
        r_title.setStyleSheet('color: #1D1D1F;')
        right_layout.addWidget(r_title)

        self.pattern_export_status = QLabel('尚未生成,请先填写参数并点击导出。')
        self.pattern_export_status.setWordWrap(True)
        self.pattern_export_status.setFont(get_font('sm'))
        self.pattern_export_status.setStyleSheet('color: #6B7280; background:#F8FAFC; border-radius:10px; padding:10px;')
        right_layout.addWidget(self.pattern_export_status)

        self.pattern_export_fit_label = QLabel('拟合报告:暂无')
        self.pattern_export_fit_label.setWordWrap(True)
        self.pattern_export_fit_label.setFont(get_font('sm'))
        self.pattern_export_fit_label.setStyleSheet('color:#14532D; background:#ECFDF3; border:1px solid #BBF7D0; border-radius:10px; padding:10px;')
        right_layout.addWidget(self.pattern_export_fit_label)

        self.pattern_export_files = QListWidget()
        self.pattern_export_files.setSelectionMode(QAbstractItemView.SingleSelection)
        self.pattern_export_files.setStyleSheet('QListWidget{border:1px solid #E5E7EB;border-radius:10px;background:#FAFAFA;} QListWidget::item{padding:8px;} QListWidget::item:selected{background:#DBEAFE;color:#1E3A8A;}')
        right_layout.addWidget(self.pattern_export_files, 1)

        def on_open_selected():
            item = self.pattern_export_files.currentItem()
            if not item:
                QMessageBox.information(page, '提示', '请先选择文件')
                return
            path = item.data(Qt.UserRole)
            if not path or not os.path.exists(path):
                QMessageBox.warning(page, '提示', '文件不存在')
                return
            try:
                import subprocess
                subprocess.Popen(['open', path])
            except Exception as e:
                QMessageBox.warning(page, '打开失败', str(e))

        open_btn = QPushButton('打开选中文件')
        open_btn.setFixedHeight(48)  # UI-004
        open_btn.setStyleSheet('QPushButton{background:#E8F0FF;color:#1D4ED8;border:1px solid #BFDBFE;border-radius:10px;font-size:13px;font-weight:600;} QPushButton:hover{background:#DBEAFE;}')
        open_btn.clicked.connect(on_open_selected)
        right_layout.addWidget(open_btn)

        right_layout.addStretch()

        def _refresh_preview():
            self.pattern_export_files.clear()
            outdir = getattr(self, 'pattern_export_last_outdir', '')
            if not outdir or not os.path.exists(outdir):
                self.pattern_export_fit_label.setText('拟合报告:暂无')
                self.pattern_export_fit_label.setStyleSheet('color:#14532D; background:#ECFDF3; border:1px solid #BBF7D0; border-radius:10px; padding:10px;')
                return
            for name in sorted(os.listdir(outdir)):
                if name.lower().endswith(('.dxf', '.svg', '.json', '.csv')):
                    path = os.path.join(outdir, name)
                    it = QListWidgetItem(name)
                    it.setData(Qt.UserRole, path)
                    self.pattern_export_files.addItem(it)

            fit_json = os.path.join(outdir, 'inferred_params_and_grading.json')
            if os.path.exists(fit_json):
                try:
                    with open(fit_json, 'r', encoding='utf-8') as f:
                        payload = json.load(f)
                    fit = payload.get('fit_report', {}) or {}
                    before_mae = float(fit.get('before_mae', 0.0) or 0.0)
                    after_mae = float(fit.get('after_mae', 0.0) or 0.0)
                    improve = float(fit.get('improvement', 0.0) or 0.0)
                    sb = float(fit.get('structure_before_mae', 0.0) or 0.0)
                    sa = float(fit.get('structure_after_mae', 0.0) or 0.0)
                    si = float(fit.get('structure_improvement', 0.0) or 0.0)
                    passed = (after_mae <= before_mae and sa <= sb)
                    status = '拟合效果:合格' if passed else '拟合效果:需复核'
                    color = '#14532D' if passed else '#9A3412'
                    bg = '#ECFDF3' if passed else '#FFF7ED'
                    border = '#BBF7D0' if passed else '#FDBA74'
                    self.pattern_export_fit_label.setText(
                        f"{status}\n"
                        f"形态误差 MAE: {before_mae:.4f} -> {after_mae:.4f} (改善 {improve:.4f})\n"
                        f"结构误差 MAE: {sb:.4f} -> {sa:.4f} (改善 {si:.4f})"
                    )
                    self.pattern_export_fit_label.setStyleSheet(
                        f'color:{color}; background:{bg}; border:1px solid {border}; border-radius:10px; padding:10px;'
                    )
                except Exception:
                    self.pattern_export_fit_label.setText('拟合报告读取失败,请检查导出 JSON')
                    self.pattern_export_fit_label.setStyleSheet('color:#9A3412; background:#FFF7ED; border:1px solid #FDBA74; border-radius:10px; padding:10px;')

        self._refresh_pattern_export_preview = _refresh_preview

        def _to_float(edit: QLineEdit, field_name: str):
            text = edit.text().strip()
            try:
                return float(text)
            except ValueError:
                raise ValueError(f'{field_name} 必须是数字')

        def on_export():
            if not self.pattern_export_style_area.current_image_path:
                QMessageBox.warning(page, '提示', '请先上传款式图')
                return
            try:
                body = BodySpec(
                    bust_cm=_to_float(self.pex_bust_input, '胸围'),
                    waist_cm=_to_float(self.pex_waist_input, '腰围'),
                    hip_cm=_to_float(self.pex_hip_input, '臀围'),
                    shoulder_cm=_to_float(self.pex_shoulder_input, '肩宽'),
                    height_cm=_to_float(self.pex_height_input, '身高'),
                )
                fabric_weight = _to_float(self.pex_weight_input, '克重')
                seam = _to_float(self.pex_seam_input, '缝份')
                fit_strength = _to_float(self.pex_fit_input, '拟合强度')

                sizes = [s.strip().upper() for s in self.pex_sizes_input.text().split(',') if s.strip()]
                if not sizes:
                    sizes = ['M']
                invalid = [s for s in sizes if s not in SIZE_ORDER]
                if invalid:
                    QMessageBox.warning(page, '尺码错误', f'不支持尺码: {", ".join(invalid)}\n支持: {", ".join(SIZE_ORDER)}')
                    return
                fit_strength = max(0.0, min(1.0, fit_strength))

                outdir = os.path.join(self.user_data_dir, 'pattern_exports')
                result = run_pipeline(
                    image_path=self.pattern_export_style_area.current_image_path,
                    body=body,
                    output_dir=outdir,
                    fabric_weight_gsm=fabric_weight,
                    seam_allowance_cm=seam,
                    sizes=sizes,
                    fit_strength=fit_strength,
                )
                self.pattern_export_last_outdir = result.get('outdir', outdir)
                self.pattern_export_status.setText(f'导出完成:{self.pattern_export_last_outdir}\n已生成 DXF/SVG/JSON/CSV。')
                self._refresh_pattern_export_preview()
                QMessageBox.information(page, '完成', '工业版图导出完成,可在右侧打开文件。')
            except Exception as e:
                QMessageBox.critical(page, '导出失败', str(e))

        export_btn.clicked.connect(on_export)

        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content)
        return page


    def create_realtime_design_page(self):
        """实时设计:左侧投屏原图,右侧AI实时渲染,底部统一操作栏。"""
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)

        title = QLabel('实时设计')
        title.setFont(QFont('.AppleSystemUIFont', 22, QFont.Medium))
        title.setStyleSheet('color:#111827;')
        header_row.addWidget(title)
        header_row.addStretch()
        root.addLayout(header_row)

        guide = QLabel('建议流程:先在 iPad Procreate 里把画布设为 2048 或 3072 边长(更清晰)→ 点"自动贴合画布"→ 启动实时渲染。')
        guide.setWordWrap(True)
        guide.setStyleSheet('color:#1E4E79;background:#EEF7FF;border:none;border-radius:10px;padding:10px;')
        root.addWidget(guide)

        split = QHBoxLayout()
        split.setSpacing(14)

        left_card = QFrame()
        left_card.setStyleSheet('QFrame{background:white;border:none;border-radius:12px;}')
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(8)
        left_title = QLabel('投屏画面')
        left_title.setStyleSheet('color:#334155;font-weight:600;')
        left_layout.addWidget(left_title)

        self.realtime_preview = QLabel('等待选择投屏区域')
        self.realtime_preview.setAlignment(Qt.AlignCenter)
        self.realtime_preview.setMinimumSize(560, 460)
        self.realtime_preview.setStyleSheet('QLabel{background:#F8FAFC;border:none;border-radius:10px;color:#94A3B8;font-size:13px;}')
        left_layout.addWidget(self.realtime_preview, 1)

        self.realtime_capture_info = QLabel('捕获分辨率:未选择区域')
        self.realtime_capture_info.setStyleSheet('color:#64748B;font-size:12px;')
        left_layout.addWidget(self.realtime_capture_info)

        split.addWidget(left_card, 1)

        right_card = QFrame()
        right_card.setStyleSheet('QFrame{background:white;border:none;border-radius:12px;}')
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)
        right_title = QLabel('AI 实时渲染结果')
        right_title.setStyleSheet('color:#334155;font-weight:600;')
        right_layout.addWidget(right_title)

        self.realtime_ai_preview = QLabel('等待启动实时渲染')
        self.realtime_ai_preview.setAlignment(Qt.AlignCenter)
        self.realtime_ai_preview.setMinimumSize(560, 460)
        self.realtime_ai_preview.setStyleSheet('QLabel{background:#F8FAFC;border:none;border-radius:10px;color:#94A3B8;font-size:13px;}')
        right_layout.addWidget(self.realtime_ai_preview, 1)

        self.realtime_render_info = QLabel('渲染分辨率:未启动')
        self.realtime_render_info.setStyleSheet('color:#64748B;font-size:12px;')
        right_layout.addWidget(self.realtime_render_info)

        split.addWidget(right_card, 1)
        root.addLayout(split, 1)

        self.realtime_status = QLabel('就绪')
        self.realtime_status.setWordWrap(True)
        self.realtime_status.setStyleSheet('color:#64748B;padding:4px 0;')
        root.addWidget(self.realtime_status)

        self.realtime_last_capture = None
        self.realtime_last_capture_path = None
        self.realtime_selected_rect = None
        self.rt_capture_service = ScreenRegionCapture()
        self.rt_preprocessor = RealtimePreprocessor()
        self.rt_engine = LocalRealtimeEngine()
        self.rt_timer = QTimer(page)

        control_row = QHBoxLayout()
        control_row.setSpacing(8)

        select_region_btn = QPushButton('手动框选')
        select_region_btn.setFixedHeight(48)  # UI-004
        select_region_btn.setStyleSheet('QPushButton{background:#2563EB;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;} QPushButton:hover{background:#1D4ED8;}')
        control_row.addWidget(select_region_btn)

        auto_region_btn = QPushButton('自动贴合画布')
        auto_region_btn.setFixedHeight(48)  # UI-004
        auto_region_btn.setStyleSheet('QPushButton{background:#0EA5E9;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;} QPushButton:hover{background:#0284C7;}')
        control_row.addWidget(auto_region_btn)

        start_btn = QPushButton('启动实时渲染')
        start_btn.setFixedHeight(48)  # UI-004
        start_btn.setStyleSheet('QPushButton{background:#7C3AED;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;} QPushButton:hover{background:#6D28D9;}')
        control_row.addWidget(start_btn)

        stop_btn = QPushButton('停止')
        stop_btn.setFixedHeight(48)  # UI-004
        stop_btn.setStyleSheet('QPushButton{background:#64748B;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;} QPushButton:hover{background:#475569;}')
        control_row.addWidget(stop_btn)

        save_btn = QPushButton('保存到线稿区')
        save_btn.setFixedHeight(48)  # UI-004
        save_btn.setStyleSheet('QPushButton{background:#059669;color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;} QPushButton:hover{background:#047857;}')
        control_row.addWidget(save_btn)

        control_row.addWidget(QLabel('渲染档位'))
        self.realtime_profile_combo = QComboBox()
        self.realtime_profile_combo.addItem('自动', 'auto')
        self.realtime_profile_combo.addItem('高档', 'high')
        self.realtime_profile_combo.addItem('中档', 'medium')
        self.realtime_profile_combo.addItem('低档', 'low')
        self.realtime_profile_combo.setFixedHeight(48)  # UI-005
        self.realtime_profile_combo.setStyleSheet('QComboBox{background:white;border:1px solid #CBD5E1;border-radius:10px;padding:0 10px;}')
        control_row.addWidget(self.realtime_profile_combo)

        control_row.addWidget(QLabel('分辨率策略'))
        self.realtime_resolution_combo = QComboBox()
        self.realtime_resolution_combo.addItem('精准(保细节)', 'accurate')
        self.realtime_resolution_combo.addItem('均衡(推荐)', 'balanced')
        self.realtime_resolution_combo.addItem('流畅(低延迟)', 'smooth')
        self.realtime_resolution_combo.setCurrentIndex(1)
        self.realtime_resolution_combo.setFixedHeight(48)  # UI-005
        self.realtime_resolution_combo.setStyleSheet('QComboBox{background:white;border:1px solid #CBD5E1;border-radius:10px;padding:0 10px;}')
        control_row.addWidget(self.realtime_resolution_combo)

        control_row.addStretch()
        root.addLayout(control_row)

        hw = detect_hardware_profile()
        self.realtime_status.setText(f"硬件检测:{hw.get('reason', '')}(系统:{hw.get('system')}/{hw.get('machine')})")

        def _pil_to_qpixmap(pil_img):
            pil_img = pil_img.convert('RGB')
            data = pil_img.tobytes('raw', 'RGB')
            qimg = QImage(data, pil_img.width, pil_img.height, pil_img.width * 3, QImage.Format_RGB888)
            return QPixmap.fromImage(qimg.copy())

        def _effective_profile_key():
            selected = self.realtime_profile_combo.currentData()
            if selected == 'auto':
                auto_key = hw.get('profile', 'low')
                return auto_key if auto_key in PROFILES else 'low'
            return selected if selected in PROFILES else 'low'

        def _get_target_edge(profile_key):
            base = PROFILES.get(profile_key, PROFILES['low']).preview_max_size
            mode = self.realtime_resolution_combo.currentData()
            if mode == 'accurate':
                return int(base * 1.35)
            if mode == 'smooth':
                return int(base * 0.85)
            return base

        def _resize_for_profile(frame_rgb, profile_key):
            target_edge = _get_target_edge(profile_key)
            w, h = frame_rgb.size
            long_edge = max(h, w)
            if long_edge <= target_edge:
                return frame_rgb
            scale = target_edge / float(long_edge)
            nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
            from PIL import Image
            return frame_rgb.resize((nw, nh), Image.BILINEAR)

        def _tick_realtime():
            frame = self.rt_capture_service.grab_rgb()
            if frame is None:
                return
            profile_key = _effective_profile_key()
            frame = _resize_for_profile(frame, profile_key)
            _line_map, color_map, _roi = self.rt_preprocessor.build_conditions(frame)
            preview_pil = self.rt_engine.render_preview(color_map, PROFILES[profile_key].detail_strength)

            raw_px = _pil_to_qpixmap(color_map)
            ai_px = _pil_to_qpixmap(preview_pil)
            self.realtime_preview.setPixmap(raw_px.scaled(self.realtime_preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.realtime_ai_preview.setPixmap(ai_px.scaled(self.realtime_ai_preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.realtime_last_capture = ai_px
            mode_text = self.realtime_resolution_combo.currentText()
            src_w = self.realtime_selected_rect.width() if self.realtime_selected_rect else 0
            src_h = self.realtime_selected_rect.height() if self.realtime_selected_rect else 0
            self.realtime_capture_info.setText(f'捕获分辨率:{src_w}×{src_h}')
            self.realtime_render_info.setText(f'渲染分辨率:{preview_pil.width}×{preview_pil.height} | 档位:{PROFILES[profile_key].name} | 模式:{mode_text}')
            self.realtime_status.setText(
                f"实时渲染中:{PROFILES[profile_key].name} | {mode_text} | 捕获区域 {src_w}×{src_h}"
            )

        self.rt_timer.timeout.connect(_tick_realtime)

        def _apply_capture_rect(rect):
            min_w, min_h = 1000, 700
            if rect.width() < min_w or rect.height() < min_h:
                self.realtime_selected_rect = None
                self.realtime_status.setText(f'区域过小:当前 {rect.width()}×{rect.height()},请至少选择 {min_w}×{min_h}(建议接近 Procreate 画布比例)。')
                QMessageBox.warning(page, '区域过小', f'当前框选区域 {rect.width()}×{rect.height()} 过小。\n请至少选择 {min_w}×{min_h},细节会更清晰。')
                return False
            self.realtime_selected_rect = rect
            self.rt_capture_service.set_region(rect.x(), rect.y(), rect.width(), rect.height())
            self.realtime_capture_info.setText(f'捕获分辨率:{rect.width()}×{rect.height()}')
            return True

        def on_auto_region():
            screen = QApplication.primaryScreen()
            if not screen:
                QMessageBox.warning(page, '提示', '未检测到屏幕,无法自动贴合画布')
                return
            geo = screen.availableGeometry()
            target_ratio = 4 / 3
            w = int(geo.width() * 0.72)
            h = int(w / target_ratio)
            if h > int(geo.height() * 0.8):
                h = int(geo.height() * 0.8)
                w = int(h * target_ratio)
            rect = QRect(
                geo.x() + (geo.width() - w) // 2,
                geo.y() + (geo.height() - h) // 2,
                w,
                h,
            )
            if _apply_capture_rect(rect):
                self.realtime_status.setText(f'已自动贴合画布:{rect.width()}×{rect.height()},可直接启动实时渲染。')

        def on_select_region():
            self.hide()
            overlay = ScreenCaptureOverlay()

            def on_captured_rect(rect):
                _apply_capture_rect(rect)

            def on_captured(px):
                self.showNormal()
                if px and not px.isNull() and self.realtime_selected_rect is not None:
                    self.realtime_preview.setPixmap(px.scaled(self.realtime_preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    self.realtime_status.setText(f'区域选择完成:{self.realtime_selected_rect.width()}×{self.realtime_selected_rect.height()},可启动实时渲染。')
                else:
                    self.realtime_status.setText('区域截图失败或区域过小,请重试。')

            overlay.captured_rect.connect(on_captured_rect)
            overlay.captured.connect(on_captured)
            result = overlay.exec_()
            self.showNormal()
            if result == QDialog.Rejected and self.realtime_selected_rect is None:
                self.realtime_status.setText('已取消区域选择。')

        def on_start_realtime():
            if self.realtime_selected_rect is None:
                QMessageBox.warning(page, '提示', '请先选择实时区域(推荐自动贴合画布)')
                return
            profile_key = _effective_profile_key()
            interval = PROFILES[profile_key].frame_interval_ms
            self.rt_timer.start(interval)
            self.realtime_status.setText(f"已启动实时渲染:{PROFILES[profile_key].name} | {self.realtime_resolution_combo.currentText()}")

        def on_stop_realtime():
            self.rt_timer.stop()
            self.realtime_render_info.setText('渲染分辨率:未启动')
            self.realtime_status.setText('实时渲染已停止。')

        def on_save_lineart():
            if self.realtime_last_capture is None or self.realtime_last_capture.isNull():
                QMessageBox.warning(page, '提示', '请先启动实时渲染并等待出图')
                return
            from datetime import datetime
            import uuid
            os.makedirs(self.lineart_images_dir, exist_ok=True)
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            save_path = os.path.join(self.lineart_images_dir, f'realtime_{ts}_{uuid.uuid4()}.png')
            ok = self.realtime_last_capture.save(save_path)
            if not ok:
                QMessageBox.warning(page, '保存失败', '截图保存失败,请重试')
                return

            self.realtime_last_capture_path = save_path
            self.lineart_history.insert(0, self.realtime_last_capture)
            self.lineart_history_paths.insert(0, save_path)
            if hasattr(self, '_refresh_lineart_results'):
                self._refresh_lineart_results()
            self.realtime_status.setText(f'已保存到线稿区:{save_path}')
            QMessageBox.information(page, '完成', '实时设计渲染结果已保存到线稿区。')

        select_region_btn.clicked.connect(on_select_region)
        auto_region_btn.clicked.connect(on_auto_region)
        start_btn.clicked.connect(on_start_realtime)
        stop_btn.clicked.connect(on_stop_realtime)
        save_btn.clicked.connect(on_save_lineart)

        return page

    def create_pattern_extract_page(self):
        """衣服图案提取页面"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)
        left_panel = QWidget()
        left_panel.setFixedWidth(self._left_panel_w(520))
        left_panel.setStyleSheet('background-color: white;')
        left_outer = QVBoxLayout(left_panel)
        left_outer.setContentsMargins(40, 40, 12, 40)
        left_outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(24)
        cl.setContentsMargins(0, 0, 0, 0)
        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)
        h_lbl = QLabel('\u8863\u670d\u56fe\u6848\u63d0\u53d6')
        h_lbl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        h_lbl.setStyleSheet('color: #1D1D1F;')
        header_row.addWidget(h_lbl)
        header_row.addStretch()
        cl.addLayout(header_row)
        tip_card = QFrame()
        tip_card.setStyleSheet('QFrame{background-color:transparent;border:none;}')
        tip_vl = QVBoxLayout(tip_card)
        tip_vl.setContentsMargins(16, 12, 16, 12)
        tip_vl.setSpacing(4)
        tip_t = QLabel('\u25ce  AI \u667a\u80fd\u56fe\u6848\u63d0\u53d6')
        tip_t.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        tip_t.setStyleSheet('color: #B07800;')
        tip_vl.addWidget(tip_t)
        tip_d = QLabel('\u4e0a\u4f20\u542b\u6709\u523a\u7ee3\u6216\u5370\u82b1\u56fe\u6848\u7684\u670d\u88c5\u56fe\u7247\uff0cAI \u81ea\u52a8\u63d0\u53d6\u5e76\u8865\u5168\u56fe\u6848\uff0c\u8f93\u51fa\u9002\u5408\u5de5\u4e1a\u751f\u4ea7\u7684\u9ad8\u6e05\u56fe\u6848\u56fe\u7247\u3002')
        tip_d.setFont(get_font('sm'))
        tip_d.setStyleSheet('color: #8A6000;')
        tip_d.setWordWrap(True)
        tip_vl.addWidget(tip_d)
        cl.addWidget(tip_card)
        upload_lbl = QLabel('\u670d\u88c5\u56fe\u7247*')
        upload_lbl.setFont(get_font('md', QFont.Medium))
        upload_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(upload_lbl)
        self.pe_style_area = DragDropUploadArea('\u70b9\u51fb\u6216\u62d6\u62fd\u4e0a\u4f20\u670d\u88c5\u56fe\u7247', save_dir=self.style_images_dir)
        self.pe_style_area.setFixedHeight(380)
        def _on_pe_style_changed(pixmap):
            img_path = self.pe_style_area.current_image_path
            if not hasattr(self, 'style_history_paths'):
                self.style_history_paths = []
            if img_path and img_path not in self.style_history_paths:
                self.style_history.insert(0, pixmap)
                self.style_history_paths.insert(0, img_path)
                self._refresh_pe_history()
            if hasattr(self, 'pe_mask_area') and self.pe_mask_area.isVisible():
                self.pe_mask_area.set_base_pixmap(pixmap)
        self.pe_style_area.image_changed.connect(_on_pe_style_changed)
        cl.addWidget(self.pe_style_area)

        mode_lbl = QLabel('提取模式')
        mode_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        mode_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(mode_lbl)

        self.pe_mode_group = QButtonGroup()
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        self.pe_auto_btn = QPushButton('自动提取')
        self.pe_auto_btn.setCheckable(True)
        self.pe_auto_btn.setChecked(True)
        self.pe_auto_btn.setFixedHeight(48)  # UI-004
        self.pe_auto_btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 16px;}QPushButton:checked{background:#FF9500;color:white;border-color:#FF9500;}')
        self.pe_local_btn = QPushButton('局部提取')
        self.pe_local_btn.setCheckable(True)
        self.pe_local_btn.setFixedHeight(48)  # UI-004
        self.pe_local_btn.setStyleSheet('QPushButton{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 16px;}QPushButton:checked{background:#FF9500;color:white;border-color:#FF9500;}')
        self.pe_mode_group.addButton(self.pe_auto_btn, 0)
        self.pe_mode_group.addButton(self.pe_local_btn, 1)
        mode_row.addWidget(self.pe_auto_btn)
        mode_row.addWidget(self.pe_local_btn)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        self.pe_mask_area = MaskPaintArea()
        self.pe_mask_area.setFixedHeight(420)
        self.pe_mask_area.hide()
        cl.addWidget(self.pe_mask_area)

        brush_row = QHBoxLayout()
        brush_row.setSpacing(10)
        self.pe_brush_lbl = QLabel('笔刷粗细: 24')
        self.pe_brush_lbl.setFont(get_font('sm'))
        self.pe_brush_lbl.setStyleSheet('color:#5F5F5F;')
        self.pe_brush_slider = QSlider(Qt.Horizontal)
        self.pe_brush_slider.setRange(4, 80)
        self.pe_brush_slider.setValue(24)
        self.pe_brush_slider.valueChanged.connect(lambda v: (self.pe_mask_area.set_brush_size(v), self.pe_brush_lbl.setText(f'笔刷粗细: {v}')))
        clear_mask_btn = QPushButton('清空涂抹')
        clear_mask_btn.setFixedHeight(32)
        clear_mask_btn.setStyleSheet('QPushButton{background:#F6F1FA;border:none;border-radius:8px;padding:0 12px;}')
        clear_mask_btn.clicked.connect(lambda: self.pe_mask_area.clear_mask())
        brush_row.addWidget(self.pe_brush_lbl)
        brush_row.addWidget(self.pe_brush_slider, 1)
        brush_row.addWidget(clear_mask_btn)
        brush_wrap = QWidget()
        brush_wrap.setLayout(brush_row)
        brush_wrap.hide()
        self._pe_brush_wrap = brush_wrap
        cl.addWidget(brush_wrap)

        def _toggle_pe_mode(btn):
            local = (btn is self.pe_local_btn)
            self.pe_mask_area.setVisible(local)
            self._pe_brush_wrap.setVisible(local)
            self.pe_mask_area.setCursor(Qt.BlankCursor if local else Qt.ArrowCursor)
            if local and self.pe_style_area.current_pixmap:
                self.pe_mask_area.set_base_pixmap(self.pe_style_area.current_pixmap)

        self.pe_mode_group.buttonClicked.connect(_toggle_pe_mode)

        hist_lbl = QLabel('历史图片')
        hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(hist_lbl)
        pe_hist_scroll = QScrollArea()
        pe_hist_scroll.setWidgetResizable(True)
        pe_hist_scroll.setFrameShape(QFrame.NoFrame)
        pe_hist_scroll.setFixedHeight(100)
        pe_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        pe_hist_container = QWidget()
        self._pe_hist_layout = QHBoxLayout(pe_hist_container)
        self._pe_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._pe_hist_layout.setSpacing(8)
        self._pe_hist_layout.addStretch()
        pe_hist_scroll.setWidget(pe_hist_container)
        cl.addWidget(pe_hist_scroll)

        gen_hist_lbl = QLabel('历史生成图(可直接用于图案提取)')
        gen_hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        gen_hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(gen_hist_lbl)

        pe_gen_hist_scroll = QScrollArea()
        pe_gen_hist_scroll.setWidgetResizable(True)
        pe_gen_hist_scroll.setFrameShape(QFrame.NoFrame)
        pe_gen_hist_scroll.setFixedHeight(100)
        pe_gen_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        pe_gen_hist_container = QWidget()
        self._pe_gen_hist_layout = QHBoxLayout(pe_gen_hist_container)
        self._pe_gen_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._pe_gen_hist_layout.setSpacing(8)
        self._pe_gen_hist_layout.addStretch()
        pe_gen_hist_scroll.setWidget(pe_gen_hist_container)
        cl.addWidget(pe_gen_hist_scroll)
        self._refresh_pe_generated_history()
        cnt_lbl = QLabel('\u751f\u6210\u6570\u91cf')
        cnt_lbl.setFont(get_font('md', QFont.Medium))
        cnt_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(cnt_lbl)
        cnt_row = QHBoxLayout()
        cnt_row.setSpacing(12)
        self.pe_count_group = QButtonGroup()
        for i in range(1, 5):
            cb = QPushButton(str(i))
            cb.setFixedSize(self._ui_w(72), self._ui_h(48))
            cb.setCheckable(True)
            if i == 1:
                cb.setChecked(True)
            cb.setStyleSheet('QPushButton{background-color:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:17px;font-weight:500;}QPushButton:hover{background-color:#F6F1FA;}QPushButton:checked{background-color:#FF9500;color:white;border-color:#FF9500;}')
            self.pe_count_group.addButton(cb, i)
            cnt_row.addWidget(cb)
        cnt_row.addStretch()
        cl.addLayout(cnt_row)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setFont(get_font('md', QFont.Medium))
        quality_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(quality_lbl)
        self.pe_quality_group, pe_quality_row = self._create_quality_selector('#FF9500')
        cl.addLayout(pe_quality_row)

        gen_btn = QPushButton('\u5f00\u59cb\u63d0\u53d6')
        gen_btn.setFixedHeight(48)  # UI-005
        gen_btn.setStyleSheet('QPushButton{background-color:#FF9500;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background-color:#E08600;}QPushButton:pressed{background-color:#C07000;}')
        def on_pe_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '\u63d0\u793a', '\u6b63\u5728\u751f\u6210\u4e2d\uff0c\u8bf7\u7a0d\u5019...')
                return
            self.sync_prompt_templates()
            if not self.pe_style_area.current_pixmap:
                QMessageBox.warning(page, '\u63d0\u793a', '\u8bf7\u5148\u4e0a\u4f20\u670d\u88c5\u56fe\u7247\uff01')
                return
            style_path = self.pe_style_area.current_image_path
            if not style_path:
                QMessageBox.warning(page, '\u63d0\u793a', '\u8bf7\u91cd\u65b0\u4e0a\u4f20\u56fe\u7247\uff01')
                return
            num_images = self.pe_count_group.checkedId()
            if num_images == -1:
                num_images = 1
            quality_key = self._selected_quality(getattr(self, 'pe_quality_group', None))
            is_retry = self._scene_generate_count.get('pattern_extract', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='图案提取',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['pattern_extract'] = self._scene_generate_count.get('pattern_extract', 0) + 1
            extract_mode = 'local' if self.pe_local_btn.isChecked() else 'auto'
            mask_path = None
            if extract_mode == 'local':
                if not self.pe_style_area.current_pixmap:
                    QMessageBox.warning(page, '提示', '请先上传服装图片后再进行局部涂抹。')
                    return
                import uuid
                mask_path = os.path.join(self.user_data_dir, f'pe_mask_{uuid.uuid4()}.png')
                if not self.pe_mask_area.export_mask_to_file(mask_path):
                    QMessageBox.warning(page, '提示', '未检测到局部涂抹区域,请先涂抹需要提取的位置。')
                    return

            billing_ticket = self._precharge_generation_balance(total_cost, '图案提取')
            if billing_ticket is None:
                return
            self._show_list_loading(self.garment_result_list, '正在提取服装...')

            class _PEWorker(QThread):
                finished = pyqtSignal(list)
                error    = pyqtSignal(str)
                def __init__(self2, model, path, num, mode, mask_path):
                    super().__init__()
                    self2.model = model
                    self2.path  = path
                    self2.num   = num
                    self2.mode  = mode
                    self2.mask_path = mask_path
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.pattern_extract(self2.path, self2.num, self2.mode, self2.mask_path, quality_key))
                    except Exception as ex:
                        self2.error.emit(str(ex))
            def on_done(image_paths):
                self._clear_grid_loading(self._pe_lib_grid)
                from datetime import datetime
                real_count = mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            if not hasattr(self, 'pe_history'):
                                self.pe_history = []
                            if not hasattr(self, 'pe_history_paths'):
                                self.pe_history_paths = []
                            self.pe_history.insert(0, px)
                            if os.path.basename(img_path).startswith('mock_'):
                                mock_count += 1
                            else:
                                real_count += 1
                            try:
                                import uuid
                                ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                                ext = os.path.splitext(img_path)[1] or '.png'
                                sp = os.path.join(self.pattern_extract_dir, f'{ts}_{uuid.uuid4()}{ext}')
                                px.save(sp)
                                self.pe_history_paths.insert(0, sp)
                            except Exception as ex:
                                print(f'\u4fdd\u5b58\u5931\u8d25: {ex}')
                self._refresh_pe_pattern_library_panel()
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='图案提取未生成真实图片'
                )
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '\u6210\u529f', f'\u6210\u529f\u63d0\u53d6 {real_count} \u5f20\u56fe\u6848\uff01')
                elif mock_count > 0:
                    QMessageBox.warning(page, 'AI \u672a\u8fde\u63a5', f'\u672a\u8fde\u63a5 AI\uff0c\u5c55\u793a\u4e86 {mock_count} \u5f20\u5360\u4f4d\u56fe\u3002\u8bf7\u5230\u7ba1\u7406\u5458\u540e\u53f0\u914d\u7f6e API Key\u3002')
                self.current_worker = None
            def on_err(msg):
                self._clear_grid_loading(self._pe_lib_grid)
                self._refund_generation_balance(billing_ticket, reason=f'图案提取失败:{msg}')
                QMessageBox.critical(page, '\u9519\u8bef', f'\u63d0\u53d6\u5931\u8d25\uff1a{msg}')
                self.current_worker = None
            self.current_worker = _PEWorker(self.ai_model, style_path, num_images, extract_mode, mask_path)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()
        gen_btn.clicked.connect(on_pe_generate)
        cl.addWidget(gen_btn)
        cl.addSpacing(40)
        scroll.setWidget(content)
        left_outer.addWidget(scroll)
        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_vl = QVBoxLayout(right_panel)
        right_vl.setContentsMargins(40, 40, 40, 40)
        res_title = QLabel('图案库')
        res_title.setFont(get_font('2xl', QFont.Medium))
        res_title.setStyleSheet('color: #1D1D1F;')
        right_vl.addWidget(res_title)
        right_vl.addSpacing(16)

        lib_scroll = QScrollArea()
        lib_scroll.setWidgetResizable(True)
        lib_scroll.setFrameShape(QFrame.NoFrame)
        lib_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)

        self._pe_lib_container = QWidget()
        self._pe_lib_grid = QGridLayout(self._pe_lib_container)
        self._pe_lib_grid.setContentsMargins(0, 0, 0, 0)
        self._pe_lib_grid.setSpacing(16)
        self._pe_lib_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        lib_scroll.setWidget(self._pe_lib_container)
        right_vl.addWidget(lib_scroll, 1)

        def _refresh_pe_pattern_library_panel():
            for i in reversed(range(self._pe_lib_grid.count())):
                item = self._pe_lib_grid.itemAt(i)
                if item and item.widget():
                    item.widget().deleteLater()

            rows = self.db.get_pattern_library(self.user_id)
            if not rows:
                empty_lbl = QLabel('图案库为空。\n右键提取结果加入图案库后,这里会同步显示。')
                empty_lbl.setAlignment(Qt.AlignCenter)
                empty_lbl.setFont(get_font('base'))
                empty_lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
                self._pe_lib_grid.addWidget(empty_lbl, 0, 0, 1, 3)
                return

            cols = 3
            for idx, row in enumerate(rows):
                img_path = row['image_path']
                card = QFrame()
                card.setStyleSheet('QFrame{background:#FFFFFF;border:1px solid #E0D7EA;border-radius:12px;}QFrame:hover{border:1px solid #FF9500;}')
                card_v = QVBoxLayout(card)
                card_v.setContentsMargins(8, 8, 8, 8)
                card_v.setSpacing(6)
                img_lbl = QLabel()
                img_lbl.setFixedHeight(140)
                img_lbl.setAlignment(Qt.AlignCenter)
                img_lbl.setStyleSheet('background:#FAFAFA;border-radius:8px;')
                if os.path.exists(img_path):
                    px = QPixmap(img_path)
                    if not px.isNull():
                        img_lbl.setPixmap(px.scaled(150, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                card_v.addWidget(img_lbl)
                no_lbl = QLabel(row['pattern_no'])
                no_lbl.setFont(QFont('.AppleSystemUIFont', 11, QFont.Medium))
                no_lbl.setStyleSheet('color:#FF9500;')
                card_v.addWidget(no_lbl)
                self._pe_lib_grid.addWidget(card, idx // cols, idx % cols)

        self._refresh_pe_pattern_library_panel = _refresh_pe_pattern_library_panel
        self._refresh_pe_pattern_library_panel()
        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)
        return page

    def create_garment_extract_page(self):
        """款式图提取服装页面:按品类提取白底正面图。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)

        left_panel = QWidget()
        left_panel.setFixedWidth(self._left_panel_w(520))
        left_panel.setStyleSheet('background-color: white;')
        left_outer = QVBoxLayout(left_panel)
        left_outer.setContentsMargins(40, 40, 12, 40)
        left_outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(20)
        cl.setContentsMargins(0, 0, 0, 0)

        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)
        h_lbl = QLabel('款式图提取服装')
        h_lbl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        h_lbl.setStyleSheet('color: #1D1D1F;')
        header_row.addWidget(h_lbl)
        header_row.addStretch()
        cl.addLayout(header_row)

        upload_lbl = QLabel('款式图*')
        upload_lbl.setFont(get_font('md', QFont.Medium))
        upload_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(upload_lbl)

        self.garment_style_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.garment_style_area.setFixedHeight(360)
        cl.addWidget(self.garment_style_area)

        garment_hist_lbl = QLabel('历史提取结果')
        garment_hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        garment_hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(garment_hist_lbl)

        garment_hist_scroll = QScrollArea()
        garment_hist_scroll.setWidgetResizable(True)
        garment_hist_scroll.setFrameShape(QFrame.NoFrame)
        garment_hist_scroll.setFixedHeight(108)
        garment_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + H_SCROLLBAR_STYLE + 'QScrollBar:vertical{width:0px;}')
        garment_hist_container = QWidget()
        self._garment_hist_layout = QHBoxLayout(garment_hist_container)
        self._garment_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._garment_hist_layout.setSpacing(8)
        self._garment_hist_layout.addStretch()
        garment_hist_scroll.setWidget(garment_hist_container)
        cl.addWidget(garment_hist_scroll)

        type_lbl = QLabel('提取服装类型')
        type_lbl.setFont(get_font('md', QFont.Medium))
        type_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(type_lbl)

        type_grid = QGridLayout()
        type_grid.setHorizontalSpacing(8)
        type_grid.setVerticalSpacing(8)
        self.garment_type_group = QButtonGroup()
        type_defs = [
            ('top', '上装'), ('bottom', '下装'), ('dress', '连身服'), ('set', '上下套装'),
            ('shoes', '鞋子'), ('hat', '帽子'), ('bag', '手提包')
        ]
        for idx, (type_key, type_name) in enumerate(type_defs):
            btn = QPushButton(type_name)
            btn.setCheckable(True)
            btn.type_key = type_key
            btn.setFixedHeight(48)  # UI-004
            if idx == 0:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:14px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.garment_type_group.addButton(btn, idx)
            type_grid.addWidget(btn, idx // 4, idx % 4)
        cl.addLayout(type_grid)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setFont(get_font('md', QFont.Medium))
        quality_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(quality_lbl)
        self.garment_quality_group, garment_quality_row = self._create_quality_selector('#6750A4')
        cl.addLayout(garment_quality_row)

        self.garment_status = QLabel('就绪:上传款式图后点击"一键提取服装"。')
        self.garment_status.setWordWrap(True)
        self.garment_status.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(self.garment_status)

        extract_btn = QPushButton('一键提取服装')
        extract_btn.setFixedHeight(50)
        extract_btn.setStyleSheet('QPushButton{background-color:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background-color:#4F378B;}')
        cl.addWidget(extract_btn)

        cl.addStretch()
        scroll.setWidget(content)
        left_outer.addWidget(scroll)

        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_vl = QVBoxLayout(right_panel)
        right_vl.setContentsMargins(32, 32, 32, 32)
        right_vl.setSpacing(12)

        res_title = QLabel('提取结果(白底正面)')
        res_title.setFont(get_font('2xl', QFont.Medium))
        res_title.setStyleSheet('color: #1D1D1F;')
        right_vl.addWidget(res_title)

        self.garment_result_list = QListWidget()
        self.garment_result_list.setViewMode(QListWidget.IconMode)
        self.garment_result_list.setResizeMode(QListWidget.Adjust)
        self.garment_result_list.setIconSize(QSize(220, 220))
        self.garment_result_list.setGridSize(QSize(250, 290))
        self.garment_result_list.setSpacing(12)
        self.garment_result_list.setMovement(QListView.Static)
        self.garment_result_list.setStyleSheet('QListWidget{border:1px solid #E5E7EB;border-radius:12px;background:#FFFFFF;padding:10px;} QListWidget::item{padding:6px;border-radius:8px;} QListWidget::item:selected{background:#EEE8FA;color:#4C1D95;}')
        right_vl.addWidget(self.garment_result_list, 1)

        def _refresh_result_list():
            self.garment_result_list.clear()
            paths = getattr(self, 'generated_history_paths', [])
            garment_paths = [p for p in paths if os.path.basename(str(p or '')).lower().startswith('garment_')]

            for p in garment_paths[:48]:
                item = QListWidgetItem(f'[提取服装] {os.path.basename(p)}')
                item.setData(Qt.UserRole, p)
                px = QPixmap(p)
                if not px.isNull():
                    item.setIcon(QIcon(px.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                self.garment_result_list.addItem(item)

        self._refresh_garment_results = _refresh_result_list

        def _refresh_garment_history():
            if not hasattr(self, '_garment_hist_layout'):
                return
            for i in reversed(range(self._garment_hist_layout.count())):
                item = self._garment_hist_layout.itemAt(i)
                if item and item.widget():
                    item.widget().deleteLater()
            hist = self.generated_history if hasattr(self, 'generated_history') else []
            paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
            for i, pixmap in enumerate(hist[:24]):
                path = paths[i] if i < len(paths) else None
                if pixmap.isNull():
                    continue
                hw = QFrame()
                hw.setFixedSize(82, 82)
                hw.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #6750A4;}')
                hw.setCursor(Qt.PointingHandCursor)
                hl = QVBoxLayout(hw)
                hl.setContentsMargins(4, 4, 4, 4)
                il = QLabel()
                il.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                il.setAlignment(Qt.AlignCenter)
                hl.addWidget(il)
                self._bind_history_hover_preview(hw, path, page)
                hw.mousePressEvent = (lambda e, p=pixmap, ip=path: self.garment_style_area.show_image(p, image_path=ip, skip_save=True, skip_signal=True))
                self._garment_hist_layout.insertWidget(self._garment_hist_layout.count() - 1, hw)

        self._refresh_garment_history = _refresh_garment_history

        def on_extract():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            if not self.garment_style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传款式图')
                return
            style_path = self.garment_style_area.current_image_path
            if not style_path:
                QMessageBox.warning(page, '提示', '请重新上传图片')
                return

            checked_btn = self.garment_type_group.checkedButton()
            garment_type = checked_btn.type_key if checked_btn and hasattr(checked_btn, 'type_key') else 'top'
            self.garment_status.setText('正在提取中,请稍候...')
            self._show_grid_loading(self._pe_lib_grid, count=max(1, num_images))

            class _GarmentWorker(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, image_path, category, quality):
                    super().__init__()
                    self2.model = model
                    self2.image_path = image_path
                    self2.category = category
                    self2.quality = quality
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.extract_garment_front(self2.image_path, self2.category, 1, quality=self2.quality))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def on_done(paths):
                from datetime import datetime
                import uuid
                self._clear_list_loading(self.garment_result_list)
                added = 0
                for img_path in paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                            save_path = os.path.join(self.generated_images_dir, f'garment_{ts}_{uuid.uuid4()}.png')
                            px.save(save_path)
                            self.generated_history.insert(0, px)
                            self.generated_history_paths.insert(0, save_path)
                            added += 1
                if hasattr(self, 'update_generated_images'):
                    self.update_generated_images()
                self._refresh_garment_results()
                self._refresh_garment_history()
                if hasattr(self, '_refresh_pattern_export_histories'):
                    self._refresh_pattern_export_histories()
                self.current_worker = None
                if added > 0:
                    self.garment_status.setText('提取完成:已输出白底正面图,可直接用于选款。')
                    QMessageBox.information(page, '完成', f'已成功提取 {added} 张白底正面图。')
                else:
                    self.garment_status.setText('提取失败:未返回有效图片。')
                    QMessageBox.warning(page, '提示', '未返回有效图片,请重试。')

            def on_err(msg):
                self._clear_list_loading(self.garment_result_list)
                self.current_worker = None
                self.garment_status.setText('提取失败,请重试。')
                QMessageBox.critical(page, '错误', f'提取失败:{msg}')

            quality = self._selected_quality(getattr(self, 'garment_quality_group', None))
            self.current_worker = _GarmentWorker(self.ai_model, style_path, garment_type, quality)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()

        def on_preview(item):
            if not item:
                return
            p = item.data(Qt.UserRole)
            if not p or not os.path.exists(p):
                return
            px = QPixmap(p)
            if px.isNull():
                return
            ImageViewerDialog(px, self).exec_()

        extract_btn.clicked.connect(on_extract)
        self.garment_result_list.itemDoubleClicked.connect(on_preview)

        _refresh_result_list()
        _refresh_garment_history()

        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)
        return page


    def create_style_lineart_page(self):
        """款式图转线稿页面"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)

        left_panel = QWidget()
        left_panel.setFixedWidth(self._left_panel_w(520))
        left_panel.setStyleSheet('background-color: white;')
        left_outer = QVBoxLayout(left_panel)
        left_outer.setContentsMargins(40, 40, 12, 40)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(24)
        cl.setContentsMargins(0, 0, 0, 0)

        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)
        h_lbl = QLabel('款式图转线稿')
        h_lbl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        h_lbl.setStyleSheet('color: #1D1D1F;')
        header_row.addWidget(h_lbl)
        header_row.addStretch()
        cl.addLayout(header_row)


        upload_lbl = QLabel('款式图*')
        upload_lbl.setFont(get_font('md', QFont.Medium))
        upload_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(upload_lbl)

        self.lineart_style_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.lineart_style_area.setFixedHeight(380)
        def _on_lineart_style_changed(pixmap):
            img_path = self.lineart_style_area.current_image_path
            if img_path and hasattr(self, 'generated_history_paths') and img_path not in self.generated_history_paths:
                self.generated_history.insert(0, pixmap)
                self.generated_history_paths.insert(0, img_path)
            self._refresh_lineart_history()
        self.lineart_style_area.image_changed.connect(_on_lineart_style_changed)
        cl.addWidget(self.lineart_style_area)

        hist_lbl = QLabel('历史生成图库(可拖拽到上方)')
        hist_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        hist_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(hist_lbl)
        lineart_hist_scroll = QScrollArea()
        lineart_hist_scroll.setWidgetResizable(True)
        lineart_hist_scroll.setFrameShape(QFrame.NoFrame)
        lineart_hist_scroll.setFixedHeight(108)
        lineart_hist_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}QScrollBar:horizontal{border:none;background:#F6F1FA;height:8px;border-radius:4px;}QScrollBar::handle:horizontal{background:#C7C7CC;min-width:40px;border-radius:4px;}QScrollBar:vertical{width:0px;}')
        lineart_hist_container = QWidget()
        self._lineart_hist_layout = QHBoxLayout(lineart_hist_container)
        self._lineart_hist_layout.setContentsMargins(0, 0, 0, 0)
        self._lineart_hist_layout.setSpacing(8)
        self._lineart_hist_layout.addStretch()
        lineart_hist_scroll.setWidget(lineart_hist_container)
        cl.addWidget(lineart_hist_scroll)
        self._refresh_lineart_history()

        mode_lbl = QLabel('推演范围')
        mode_lbl.setFont(get_font('md', QFont.Medium))
        mode_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(mode_lbl)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        self.lineart_mode_group = QButtonGroup()
        modes = [('full', '全身'), ('upper', '上半身'), ('lower', '下半身')]
        for i, (mode_key, mode_name) in enumerate(modes):
            rb = QPushButton(mode_name)
            rb.setFixedHeight(48)  # UI-004
            rb.setCheckable(True)
            rb.mode_key = mode_key
            if i == 0:
                rb.setChecked(True)
            rb.setStyleSheet('QPushButton{background-color:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:14px;padding:0 14px;}QPushButton:hover{background-color:#F6F1FA;}QPushButton:checked{background-color:#6750A4;color:white;border-color:#6750A4;}')
            self.lineart_mode_group.addButton(rb, i)
            mode_row.addWidget(rb)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        note_lbl = QLabel('说明样式')
        note_lbl.setFont(get_font('md', QFont.Medium))
        note_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(note_lbl)

        note_row = QHBoxLayout()
        note_row.setSpacing(12)
        self.lineart_note_group = QButtonGroup()
        for idx, (with_notes, note_name) in enumerate([(False, '无文字说明版'), (True, '有文字说明版')]):
            btn = QPushButton(note_name)
            btn.setFixedHeight(48)  # UI-004
            btn.setCheckable(True)
            btn.with_annotations = with_notes
            if idx == 0:
                btn.setChecked(True)
            btn.setStyleSheet('QPushButton{background-color:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:14px;padding:0 14px;}QPushButton:hover{background-color:#F6F1FA;}QPushButton:checked{background-color:#6750A4;color:white;border-color:#6750A4;}')
            self.lineart_note_group.addButton(btn, idx)
            note_row.addWidget(btn)
        note_row.addStretch()
        cl.addLayout(note_row)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setFont(get_font('md', QFont.Medium))
        quality_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(quality_lbl)
        self.lineart_quality_group, lineart_quality_row = self._create_quality_selector('#6750A4')
        cl.addLayout(lineart_quality_row)

        gen_btn = QPushButton('开始生成工业线稿')
        gen_btn.setFixedHeight(48)  # UI-005
        gen_btn.setStyleSheet('QPushButton{background-color:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background-color:#0066CC;}QPushButton:pressed{background-color:#0055AA;}')

        def on_lineart_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            if not self.lineart_style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传款式图!')
                return
            style_path = self.lineart_style_area.current_image_path
            if not style_path:
                QMessageBox.warning(page, '提示', '请重新上传图片!')
                return
            checked_btn = self.lineart_mode_group.checkedButton() if hasattr(self, 'lineart_mode_group') else None
            body_part = checked_btn.mode_key if checked_btn and hasattr(checked_btn, 'mode_key') else 'full'
            num_images = 1
            quality = self._selected_quality(getattr(self, 'lineart_quality_group', None))
            note_btn = self.lineart_note_group.checkedButton() if hasattr(self, 'lineart_note_group') else None
            with_annotations = bool(note_btn.with_annotations) if note_btn and hasattr(note_btn, 'with_annotations') else False
            is_retry = self._scene_generate_count.get('style_to_lineart', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality,
                scene_name='款式图转线稿',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['style_to_lineart'] = self._scene_generate_count.get('style_to_lineart', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '款式图转线稿')
            if billing_ticket is None:
                return
            self._show_grid_loading(self._lineart_result_layout, count=1)

            class _LineartWorker(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, path, num, body_part, quality, with_annotations):
                    super().__init__()
                    self2.model = model
                    self2.path = path
                    self2.num = num
                    self2.body_part = body_part
                    self2.quality = quality
                    self2.with_annotations = with_annotations
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.style_to_lineart(self2.path, self2.num, self2.body_part, self2.quality, self2.with_annotations))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def on_done(image_paths):
                from datetime import datetime
                import uuid
                self._clear_grid_loading(self._lineart_result_layout)
                self.lineart_qc_status = dict(getattr(self.ai_model, 'last_lineart_qc', {'passed': True, 'reasons': [], 'stage': 'none'}))
                real_count = 0
                mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            self.lineart_history.insert(0, px)
                            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                            ext = os.path.splitext(img_path)[1] or '.png'
                            save_path = os.path.join(self.lineart_images_dir, f'{ts}_{uuid.uuid4()}{ext}')
                            px.save(save_path)
                            self.lineart_history_paths.insert(0, save_path)
                            if self._is_billable_image_path(img_path):
                                real_count += 1
                            else:
                                mock_count += 1
                self._refresh_lineart_results()
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='款式图转线稿未生成真实图片'
                )
                if self.lineart_qc_status.get('passed', True):
                    QMessageBox.information(page, '完成', f'成功生成 {real_count} 张工业线稿(质检通过)!')
                else:
                    reason_text = ';'.join(self.lineart_qc_status.get('reasons', [])[:3]) or '请手动复核线稿细节'
                    QMessageBox.warning(page, '完成(需复核)', f'成功生成 {real_count} 张工业线稿,但质检提示:{reason_text}')
                self.current_worker = None

            def on_err(msg):
                self._clear_grid_loading(self._lineart_result_layout)
                self._refund_generation_balance(billing_ticket, reason=f'款式图转线稿失败:{msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')
                self.current_worker = None

            self.current_worker = _LineartWorker(self.ai_model, style_path, num_images, body_part, quality, with_annotations)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()

        gen_btn.clicked.connect(on_lineart_generate)
        cl.addWidget(gen_btn)
        cl.addSpacing(40)

        scroll.setWidget(content)
        left_outer.addWidget(scroll)

        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_vl = QVBoxLayout(right_panel)
        right_vl.setContentsMargins(40, 40, 40, 40)
        res_title = QLabel('线稿结果')
        res_title.setFont(get_font('2xl', QFont.Medium))
        res_title.setStyleSheet('color: #1D1D1F;')
        right_vl.addWidget(res_title)
        right_vl.addSpacing(16)

        res_scroll = QScrollArea()
        res_scroll.setWidgetResizable(True)
        res_scroll.setFrameShape(QFrame.NoFrame)
        res_scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)

        res_container = QFrame()
        res_container.setStyleSheet('QFrame{background-color:white;border-radius:16px;}')
        self._lineart_result_layout = QGridLayout(res_container)
        self._lineart_result_layout.setContentsMargins(16, 16, 16, 16)
        self._lineart_result_layout.setSpacing(12)
        self._lineart_result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        empty_lbl = QLabel('上传款式图后点击「开始生成工业线稿」\n生成结果将展示在这里')
        empty_lbl.setAlignment(Qt.AlignCenter)
        empty_lbl.setFont(get_font('base'))
        empty_lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
        self._lineart_result_layout.addWidget(empty_lbl, 0, 0, 1, 2)
        res_scroll.setWidget(res_container)
        right_vl.addWidget(res_scroll, 1)

        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)
        return page

    def create_lineart_to_style_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        main = QHBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        left = QWidget()
        left.setFixedWidth(self._left_panel_w(540))
        left.setStyleSheet('background:white;')
        lv = QVBoxLayout(left)
        lv.setContentsMargins(40, 40, 12, 40)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(16)

        top = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        top.addWidget(back_btn)
        ttl = QLabel('线稿转款式图')
        ttl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        ttl.setStyleSheet('color:#1D1D1F;')
        top.addWidget(ttl)
        top.addStretch()
        cl.addLayout(top)

        tip = QLabel('上传线稿后可一键生成有调性的款式图;默认自动配色,支持高级配色。')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#64748B;padding:4px 0;')
        cl.addWidget(tip)

        up_lbl = QLabel('线稿图*')
        up_lbl.setFont(get_font('md', QFont.Medium))
        up_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(up_lbl)

        self.lineart_to_style_area = DragDropUploadArea('点击或拖拽上传线稿图', save_dir=self.lineart_images_dir)
        self.lineart_to_style_area.setFixedHeight(340)
        cl.addWidget(self.lineart_to_style_area)

        mode_lbl = QLabel('配色模式')
        mode_lbl.setFont(get_font('md', QFont.Medium))
        mode_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(mode_lbl)

        mode_row = QHBoxLayout()
        self.l2s_color_mode_group = QButtonGroup(self)
        for i, (k, t) in enumerate([('auto', '自动配色'), ('bw', '保持黑白'), ('single', '单色上色'), ('custom', '高级配色')]):
            b = QPushButton(t)
            b.setCheckable(True)
            b.mode_key = k
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.l2s_color_mode_group.addButton(b, i)
            mode_row.addWidget(b)
        mode_row.addStretch()
        cl.addLayout(mode_row)

        palette_lbl = QLabel('风格调性')
        palette_lbl.setFont(get_font('md', QFont.Medium))
        palette_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(palette_lbl)

        palette_row = QHBoxLayout()
        self.l2s_palette_group = QButtonGroup(self)
        for i, (k, t) in enumerate([('minimal_luxury', '极简高级'), ('french_relaxed', '法式松弛'), ('neo_chinese', '新中式'), ('elegant_premium', '贵气优雅')]):
            b = QPushButton(t)
            b.setCheckable(True)
            b.palette_key = k
            b.setFixedHeight(48)  # UI-004
            if i == 0:
                b.setChecked(True)
            b.setStyleSheet('QPushButton{background:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;}QPushButton:hover{background:#F6F1FA;}QPushButton:checked{background:#6750A4;color:white;border-color:#6750A4;}')
            self.l2s_palette_group.addButton(b, i)
            palette_row.addWidget(b)
        palette_row.addStretch()
        cl.addLayout(palette_row)

        color_row = QHBoxLayout()
        self.l2s_main_color = QLineEdit('#6750A4')
        self.l2s_main_color.setPlaceholderText('主色 HEX')
        self.l2s_main_color.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;height:40px;}')
        self.l2s_sub_color = QLineEdit('#A78BFA')
        self.l2s_sub_color.setPlaceholderText('辅色 HEX')
        self.l2s_sub_color.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;height:40px;}')
        self.l2s_accent_color = QLineEdit('#F59E0B')
        self.l2s_accent_color.setPlaceholderText('点缀色 HEX')
        self.l2s_accent_color.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 10px;height:40px;}')
        color_row.addWidget(self.l2s_main_color)
        color_row.addWidget(self.l2s_sub_color)
        color_row.addWidget(self.l2s_accent_color)
        cl.addLayout(color_row)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(10)
        self.l2s_main_swatch = QPushButton('主色')
        self.l2s_sub_swatch = QPushButton('辅色')
        self.l2s_accent_swatch = QPushButton('点缀')
        for btn in [self.l2s_main_swatch, self.l2s_sub_swatch, self.l2s_accent_swatch]:
            btn.setFixedHeight(34)
            btn.setStyleSheet('QPushButton{border:1px solid #E0D7EA;border-radius:8px;background:#FAFAFA;padding:0 10px;}QPushButton:hover{border-color:#6750A4;}')
            swatch_row.addWidget(btn)
        swatch_row.addStretch()
        cl.addLayout(swatch_row)

        self.l2s_main_swatch.clicked.connect(lambda: self._pick_l2s_color(self.l2s_main_color, self.l2s_main_swatch))
        self.l2s_sub_swatch.clicked.connect(lambda: self._pick_l2s_color(self.l2s_sub_color, self.l2s_sub_swatch))
        self.l2s_accent_swatch.clicked.connect(lambda: self._pick_l2s_color(self.l2s_accent_color, self.l2s_accent_swatch))
        self.l2s_main_color.textChanged.connect(lambda _: self._refresh_l2s_swatch_styles())
        self.l2s_sub_color.textChanged.connect(lambda _: self._refresh_l2s_swatch_styles())
        self.l2s_accent_color.textChanged.connect(lambda _: self._refresh_l2s_swatch_styles())
        self._refresh_l2s_swatch_styles()

        color_help = QLabel('说明:主色用于服装大面积底色;辅色用于拼接/层次过渡;点缀色用于纽扣、滚边、印花局部等小面积亮点。')
        color_help.setWordWrap(True)
        color_help.setStyleSheet('color:#6B7280;font-size:12px;line-height:1.5;')
        cl.addWidget(color_help)

        q_lbl = QLabel('生成清晰度')
        q_lbl.setFont(get_font('md', QFont.Medium))
        q_lbl.setStyleSheet('color:#1D1D1F;')
        cl.addWidget(q_lbl)
        self.l2s_quality_group, l2s_quality_row = self._create_quality_selector('#6750A4')
        cl.addLayout(l2s_quality_row)

        gen_btn = QPushButton('开始生成款式图')
        gen_btn.setFixedHeight(48)  # UI-005
        gen_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background:#4F378B;}')

        def on_gen():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            if not self.lineart_to_style_area.current_image_path:
                QMessageBox.warning(page, '提示', '请先上传线稿图')
                return
            mode_btn = self.l2s_color_mode_group.checkedButton()
            palette_btn = self.l2s_palette_group.checkedButton()
            color_mode = mode_btn.mode_key if mode_btn and hasattr(mode_btn, 'mode_key') else 'auto'
            palette = palette_btn.palette_key if palette_btn and hasattr(palette_btn, 'palette_key') else 'minimal_luxury'
            quality = self._selected_quality(getattr(self, 'l2s_quality_group', None))
            is_retry = self._scene_generate_count.get('lineart_to_style', 0) > 0
            total_cost = self._ensure_generation_balance(
                1,
                quality,
                scene_name='线稿转款式图',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['lineart_to_style'] = self._scene_generate_count.get('lineart_to_style', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '线稿转款式图')
            if billing_ticket is None:
                return
            self._show_grid_loading(self._l2s_result_layout, count=1)

            class _W(QThread):
                finished = pyqtSignal(list)
                error = pyqtSignal(str)
                def __init__(self2, model, path, cm, pz, mc, sc, ac, q):
                    super().__init__()
                    self2.model = model
                    self2.path = path
                    self2.cm = cm
                    self2.pz = pz
                    self2.mc = mc
                    self2.sc = sc
                    self2.ac = ac
                    self2.q = q
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.lineart_to_style(self2.path, self2.cm, self2.pz, self2.mc, self2.sc, self2.ac, 1, self2.q))
                    except Exception as ex:
                        self2.error.emit(str(ex))

            def on_done(paths):
                self._clear_grid_loading(self._l2s_result_layout)
                from datetime import datetime
                import uuid
                real_count = 0
                mock_count = 0
                for p in paths:
                    if os.path.exists(p):
                        px = QPixmap(p)
                        if not px.isNull():
                            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                            save_path = os.path.join(self.generated_images_dir, f'l2s_{ts}_{uuid.uuid4()}.png')
                            px.save(save_path)
                            self.generated_history.insert(0, px)
                            self.generated_history_paths.insert(0, save_path)
                            if self._is_billable_image_path(p):
                                real_count += 1
                            else:
                                mock_count += 1
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='线稿转款式图未生成真实图片'
                )
                if hasattr(self, '_refresh_lineart_to_style_results'):
                    self._refresh_lineart_to_style_results()
                self.current_worker = None
                if real_count > 0:
                    QMessageBox.information(page, '完成', f'线稿转款式图已生成({real_count} 张真实图)。')
                elif mock_count > 0:
                    QMessageBox.warning(page, 'AI 未返回真实图片', '未生成真实图片(仅占位图),本次不扣费。')
                else:
                    QMessageBox.warning(page, '提示', '未返回可用图片,本次不扣费。')

            def on_err(msg):
                self._clear_grid_loading(self._l2s_result_layout)
                self._refund_generation_balance(billing_ticket, reason=f'线稿转款式图失败:{msg}')
                self.current_worker = None
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')

            self.current_worker = _W(
                self.ai_model,
                self.lineart_to_style_area.current_image_path,
                color_mode,
                palette,
                self.l2s_main_color.text().strip(),
                self.l2s_sub_color.text().strip(),
                self.l2s_accent_color.text().strip(),
                quality,
            )
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()

        gen_btn.clicked.connect(on_gen)
        cl.addWidget(gen_btn)
        cl.addSpacing(30)

        scroll.setWidget(content)
        lv.addWidget(scroll)

        right = QFrame()
        right.setStyleSheet('background:#FAFAFA;')
        rv = QVBoxLayout(right)
        rv.setContentsMargins(40, 40, 40, 40)
        t = QLabel('线稿转款式结果')
        t.setFont(get_font('2xl', QFont.Medium))
        t.setStyleSheet('color:#1D1D1F;')
        rv.addWidget(t)

        rs = QScrollArea()
        rs.setWidgetResizable(True)
        rs.setFrameShape(QFrame.NoFrame)
        rs.setStyleSheet('QScrollArea{background:transparent;border:none;}' + SCROLLBAR_STYLE)
        rc = QFrame()
        rc.setStyleSheet('QFrame{background:white;border-radius:16px;}')
        self._l2s_result_layout = QGridLayout(rc)
        self._l2s_result_layout.setContentsMargins(16, 16, 16, 16)
        self._l2s_result_layout.setSpacing(12)
        self._l2s_result_layout.setAlignment(Qt.AlignTop)
        rs.setWidget(rc)
        rv.addWidget(rs, 1)

        main.addWidget(left)
        main.addWidget(right, 1)
        layout.addLayout(main, 1)

        def _refresh_lineart_to_style_results():
            if not hasattr(self, '_l2s_result_layout'):
                return
            self._cleanup_layout_spinners(self._l2s_result_layout)
            for i in reversed(range(self._l2s_result_layout.count())):
                item = self._l2s_result_layout.itemAt(i)
                if item and item.widget():
                    item.widget().deleteLater()
            rows = [p for p in getattr(self, 'generated_history_paths', []) if os.path.basename(str(p or '')).lower().startswith('l2s_')]
            for i, p in enumerate(rows[:48]):
                px = QPixmap(p)
                if px.isNull():
                    continue
                slot = QFrame()
                slot.setStyleSheet('QFrame{background:#FAFAFA;border-radius:12px;}QFrame:hover{border:1px solid #6750A4;}')
                slot.setCursor(Qt.PointingHandCursor)
                vl = QVBoxLayout(slot)
                vl.setContentsMargins(0, 0, 0, 0)
                # 使用响应式图片标签,随容器大小自动调整
                img_label = ResponsiveImageLabel(px, min_size=200)
                vl.addWidget(img_label)
                slot.mousePressEvent = (lambda e, q=px: ImageViewerDialog(q, self).exec_())
                self._l2s_result_layout.addWidget(slot, i // 2, i % 2)

        self._refresh_lineart_to_style_results = _refresh_lineart_to_style_results
        self._refresh_lineart_to_style_results()
        return page

    def _refresh_lineart_history(self):
        if not hasattr(self, '_lineart_hist_layout'):
            return
        for i in reversed(range(self._lineart_hist_layout.count())):
            item = self._lineart_hist_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

        hist = self.generated_history if hasattr(self, 'generated_history') else []
        paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
        for i, pixmap in enumerate(hist[:20]):
            path = paths[i] if i < len(paths) else None
            hw = QFrame()
            hw.setFixedSize(82, 82)
            hw.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #6750A4;}')
            hw.setCursor(Qt.PointingHandCursor)
            hw.current_pixmap = pixmap
            hw.current_image_path = path
            hl = QVBoxLayout(hw)
            hl.setContentsMargins(4, 4, 4, 4)
            il = QLabel()
            il.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            il.setAlignment(Qt.AlignCenter)
            hl.addWidget(il)
            self._bind_history_hover_preview(hw, path, self)

            def _click(event, p=pixmap, ip=path):
                if hasattr(self, 'lineart_style_area'):
                    self.lineart_style_area.show_image(p, image_path=ip, skip_save=True, skip_signal=True)

            hw.mousePressEvent = _click
            _attach_drag(hw)
            self._lineart_hist_layout.insertWidget(self._lineart_hist_layout.count() - 1, hw)


    def _pick_l2s_color(self, line_edit, swatch_btn):
        current = QColor((line_edit.text() or '').strip())
        if not current.isValid():
            current = QColor('#6750A4')
        picked = QColorDialog.getColor(current, self, '选择颜色')
        if not picked.isValid():
            return
        line_edit.setText(picked.name().upper())
        self._refresh_l2s_swatch_styles()

    def _refresh_l2s_swatch_styles(self):
        if not hasattr(self, 'l2s_main_swatch'):
            return
        pairs = [
            (self.l2s_main_color, self.l2s_main_swatch, '主色'),
            (self.l2s_sub_color, self.l2s_sub_swatch, '辅色'),
            (self.l2s_accent_color, self.l2s_accent_swatch, '点缀'),
        ]
        for le, btn, text in pairs:
            c = QColor((le.text() or '').strip())
            hex_color = c.name().upper() if c.isValid() else '#FAFAFA'
            btn.setText(f'{text} {hex_color}')
            btn.setStyleSheet(
                f"QPushButton{{border:1px solid #E0D7EA;border-radius:8px;background:{hex_color};padding:0 10px;color:#111827;}}"
                "QPushButton:hover{border-color:#6750A4;}"
            )

    def _refresh_lineart_results(self):
        for i in reversed(range(self._lineart_result_layout.count())):
            item = self._lineart_result_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

        if not self.lineart_history:
            lbl = QLabel('上传款式图后点击「开始生成工业线稿」\n生成结果将展示在这里')
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(get_font('base'))
            lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
            self._lineart_result_layout.addWidget(lbl, 0, 0, 1, 2)
            return

        paths = self.lineart_history_paths if hasattr(self, 'lineart_history_paths') else []
        for idx, pixmap in enumerate(self.lineart_history):
            img_path = paths[idx] if idx < len(paths) else None
            slot = QFrame()
            slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            slot.setMinimumHeight(400)
            slot.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:12px;border:1px solid transparent;}QFrame:hover{border:1px solid #6750A4;}')
            slot.setCursor(Qt.PointingHandCursor)
            slot.current_pixmap = pixmap
            slot.current_image_path = img_path
            sl = QVBoxLayout(slot)
            sl.setContentsMargins(0, 0, 0, 0)
            # 使用响应式图片标签,随容器大小自动调整
            img_label = ResponsiveImageLabel(pixmap, min_size=200)
            sl.addWidget(img_label)
            side_lbl = QLabel('正反面合成线稿')
            side_lbl.setAlignment(Qt.AlignCenter)
            side_lbl.setFont(QFont('.AppleSystemUIFont', 12, QFont.Medium))
            qc_ok = bool(getattr(self, 'lineart_qc_status', {}).get('passed', True))
            qc_color = '#34C759' if qc_ok else '#FF9500'
            qc_text = '质检通过' if qc_ok else '需复核'
            side_lbl.setStyleSheet(f'color: {qc_color}; padding: 0 0 8px 0;')
            sl.addWidget(side_lbl)

            qc_lbl = QLabel(qc_text)
            qc_lbl.setAlignment(Qt.AlignCenter)
            qc_lbl.setFont(QFont('.AppleSystemUIFont', 11, QFont.Medium))
            qc_lbl.setStyleSheet(f'color: {qc_color}; padding: 0 0 8px 0;')
            sl.addWidget(qc_lbl)

            def _make_h(s):
                def _on_press(event):
                    if not s.current_pixmap:
                        return
                    if event.button() == Qt.LeftButton:
                        ImageViewerDialog(s.current_pixmap, None).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu(s)
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        open_folder_a = QAction('📁  打开文件所在位置', s)
                        open_folder_a.triggered.connect(lambda _=None, _s=s: self._open_image_folder(_s.current_image_path))
                        menu.addAction(open_folder_a)
                        menu.addSeparator()
                        lib_a = QAction('⌘  加入线稿库', s)
                        def _do_lib(_=None, _s=s):
                            if not _s.current_image_path or not os.path.exists(_s.current_image_path):
                                QMessageBox.warning(None, '提示', '图片文件不存在,无法加入线稿库')
                                return
                            src_path = self.lineart_style_area.current_image_path if hasattr(self, 'lineart_style_area') else ''
                            _, no = self.db.add_to_lineart_library(self.user_id, _s.current_image_path, source_image_path=src_path)
                            QMessageBox.information(None, '已加入线稿库', f'线稿编号:{no}')
                        lib_a.triggered.connect(_do_lib)
                        menu.addAction(lib_a)
                        menu.addSeparator()
                        del_a = QAction('✕  删除图片', s)
                        def _do_del(_=None, _s=s):
                            reply = QMessageBox.question(None, '确认删除', '删除后不可恢复,确定吗?', QMessageBox.Yes | QMessageBox.No)
                            if reply != QMessageBox.Yes:
                                return
                            if _s.current_pixmap in self.lineart_history:
                                i2 = self.lineart_history.index(_s.current_pixmap)
                                self.lineart_history.pop(i2)
                                if i2 < len(self.lineart_history_paths):
                                    self.lineart_history_paths.pop(i2)
                            if _s.current_image_path and os.path.exists(_s.current_image_path):
                                try:
                                    os.remove(_s.current_image_path)
                                except Exception as ex:
                                    print(f'删除文件失败: {ex}')
                            self._refresh_lineart_results()
                        del_a.triggered.connect(_do_del)
                        menu.addAction(del_a)
                        menu.exec_(event.globalPos())
                return _on_press

            slot.mousePressEvent = _make_h(slot)
            _attach_drag(slot)
            self._lineart_result_layout.addWidget(slot, idx // 2, idx % 2)


    def create_lineart_library_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(20)

        title_row = QHBoxLayout()
        title_lbl = QLabel('线稿库')
        title_lbl.setFont(QFont('.AppleSystemUIFont', 22, QFont.Bold))
        title_lbl.setStyleSheet('color: #1D1D1F;')
        title_row.addWidget(title_lbl)
        title_row.addStretch()
        refresh_btn = QPushButton('↻  刷新')
        refresh_btn.setFixedHeight(36)
        refresh_btn.setStyleSheet('QPushButton{background-color:#F6F1FA;color:#3C3C43;border:none;border-radius:8px;font-size:13px;padding:0 16px;}QPushButton:hover{background-color:#E0D7EA;}')
        refresh_btn.clicked.connect(lambda: self._refresh_lineart_library_page())
        title_row.addWidget(refresh_btn)
        layout.addLayout(title_row)

        tip = QLabel('在「款式图转线稿」结果区右键选择「加入线稿库」,即可在此集中管理。')
        tip.setFont(get_font('sm'))
        tip.setStyleSheet('color: #5F5F5F;')
        layout.addWidget(tip)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)
        self._lal_container = QWidget()
        self._lal_grid = QGridLayout(self._lal_container)
        self._lal_grid.setContentsMargins(0, 0, 0, 0)
        self._lal_grid.setSpacing(16)
        self._lal_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self._lal_container)
        layout.addWidget(scroll, 1)
        return page

    def _refresh_lineart_library_page(self):
        if not hasattr(self, '_lal_grid'):
            return
        for i in reversed(range(self._lal_grid.count())):
            item = self._lal_grid.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

        rows = self.db.get_lineart_library(self.user_id)
        if not rows:
            lbl = QLabel('线稿库为空。\n在「款式图转线稿」页面生成后右键加入线稿库。')
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(get_font('base'))
            lbl.setStyleSheet('color: #C7C7CC; padding: 80px 0;')
            self._lal_grid.addWidget(lbl, 0, 0, 1, 4)
            return

        cols = 4
        for idx, row in enumerate(rows):
            img_path = row['image_path']
            lineart_no = row['lineart_no']
            card = QFrame()
            card.setFixedWidth(210)
            card.setStyleSheet('QFrame{background-color:white;border-radius:14px;border:1px solid #E0D7EA;}QFrame:hover{border:1.5px solid #6750A4;}')
            cv = QVBoxLayout(card)
            cv.setContentsMargins(0, 0, 0, 12)
            cv.setSpacing(8)
            img_lbl = QLabel()
            img_lbl.setFixedHeight(150)
            img_lbl.setAlignment(Qt.AlignCenter)
            img_lbl.setStyleSheet('background-color:#FAFAFA;border-radius:14px 14px 0 0;')
            if img_path and os.path.exists(img_path):
                px = QPixmap(img_path)
                if not px.isNull():
                    img_lbl.setPixmap(px.scaled(190, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            cv.addWidget(img_lbl)
            no_lbl = QLabel(lineart_no)
            no_lbl.setFont(QFont('.AppleSystemUIFont', 11, QFont.Medium))
            no_lbl.setStyleSheet('color:#6750A4;padding:0 12px;')
            cv.addWidget(no_lbl)

            def _make_handler(r, p):
                def _on_press(event):
                    if event.button() == Qt.LeftButton:
                        if p and os.path.exists(p):
                            ImageViewerDialog(QPixmap(p), None).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu()
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        open_folder_a = QAction('📁  打开文件所在位置', None)
                        open_folder_a.triggered.connect(lambda _=None, _ip=p: self._open_image_folder(_ip))
                        menu.addAction(open_folder_a)
                        menu.addSeparator()
                        del_a = QAction('✕  从线稿库删除', None)
                        def _del(_=None, _r=r):
                            if QMessageBox.question(None, '确认删除', '确定从线稿库删除该条记录吗?', QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                                self.db.delete_lineart_item(_r['id'])
                                self._refresh_lineart_library_page()
                        del_a.triggered.connect(_del)
                        menu.addAction(del_a)
                        menu.exec_(event.globalPos())
                return _on_press

            card.mousePressEvent = _make_handler(row, img_path)
            self._lal_grid.addWidget(card, idx // cols, idx % cols)

    def create_pattern_library_page(self):
        """图案库页面 - 展示所有已加入图案库的提取图案"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(20)
        title_row = QHBoxLayout()
        title_lbl = QLabel('\u56fe\u6848\u5e93')
        title_lbl.setFont(QFont('.AppleSystemUIFont', 22, QFont.Bold))
        title_lbl.setStyleSheet('color: #1D1D1F;')
        title_row.addWidget(title_lbl)
        title_row.addStretch()
        refresh_btn = QPushButton('\u21bb  \u5237\u65b0')
        refresh_btn.setFixedHeight(36)
        refresh_btn.setStyleSheet('QPushButton{background-color:#F6F1FA;color:#3C3C43;border:none;border-radius:8px;font-size:13px;padding:0 16px;}QPushButton:hover{background-color:#E0D7EA;}')
        refresh_btn.clicked.connect(lambda: self._refresh_pattern_library_page())
        title_row.addWidget(refresh_btn)
        layout.addLayout(title_row)
        tip = QLabel('\u53f3\u952e\u70b9\u51fb\u63d0\u53d6\u7ed3\u679c\u56fe\u7247\u2192\u300c\u52a0\u5165\u56fe\u6848\u5e93\u300d\uff0c\u5373\u53ef\u5728\u6b64\u9875\u67e5\u770b\u3002')
        tip.setFont(get_font('sm'))
        tip.setStyleSheet('color: #5F5F5F;')
        layout.addWidget(tip)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea{background-color:transparent;border:none;}' + SCROLLBAR_STYLE)
        self._pl_container = QWidget()
        self._pl_grid = QGridLayout(self._pl_container)
        self._pl_grid.setContentsMargins(0, 0, 0, 0)
        self._pl_grid.setSpacing(16)
        self._pl_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._pl_empty_lbl = QLabel('\u56fe\u6848\u5e93\u4e3a\u7a7a\u3002\n\u5728\u300c\u8863\u670d\u56fe\u6848\u63d0\u53d6\u300d\u9875\u9762\u751f\u6210\u56fe\u6848\u5e76\u53f3\u952e\u52a0\u5165\u56fe\u6848\u5e93\u3002')
        self._pl_empty_lbl.setAlignment(Qt.AlignCenter)
        self._pl_empty_lbl.setFont(get_font('base'))
        self._pl_empty_lbl.setStyleSheet('color: #C7C7CC; padding: 80px 0;')
        self._pl_grid.addWidget(self._pl_empty_lbl, 0, 0, 1, 4)
        scroll.setWidget(self._pl_container)
        layout.addWidget(scroll, 1)
        return page

    def _refresh_pattern_library_page(self):
        """刷新图案库页面内容"""
        if not hasattr(self, '_pl_grid'):
            return
        for i in reversed(range(self._pl_grid.count())):
            item = self._pl_grid.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()
        rows = self.db.get_pattern_library(self.user_id)
        if not rows:
            lbl = QLabel('\u56fe\u6848\u5e93\u4e3a\u7a7a\u3002\n\u5728\u300c\u8863\u670d\u56fe\u6848\u63d0\u53d6\u300d\u9875\u9762\u751f\u6210\u56fe\u6848\u5e76\u53f3\u952e\u52a0\u5165\u56fe\u6848\u5e93\u3002')
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(get_font('base'))
            lbl.setStyleSheet('color: #C7C7CC; padding: 80px 0;')
            self._pl_grid.addWidget(lbl, 0, 0, 1, 4)
            return
        COLS = 4
        for idx, row in enumerate(rows):
            img_path = row['image_path']
            pattern_no = row['pattern_no']
            name = row['name'] or ''
            card = QFrame()
            card.setFixedWidth(200)
            card.setStyleSheet('QFrame{background-color:white;border-radius:14px;border:1px solid #E0D7EA;}QFrame:hover{border:1.5px solid #FF9500;}')
            card_vl = QVBoxLayout(card)
            card_vl.setContentsMargins(0, 0, 0, 12)
            card_vl.setSpacing(8)
            img_lbl = QLabel()
            img_lbl.setFixedHeight(180)
            img_lbl.setAlignment(Qt.AlignCenter)
            img_lbl.setStyleSheet('background-color:#FAFAFA;border-radius:14px 14px 0 0;')
            if os.path.exists(img_path):
                px = QPixmap(img_path)
                if not px.isNull():
                    img_lbl.setPixmap(px.scaled(180, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                else:
                    img_lbl.setText('\u56fe\u7247\u5df2\u4e22\u5931')
            else:
                img_lbl.setText('\u56fe\u7247\u5df2\u4e22\u5931')
            card_vl.addWidget(img_lbl)
            no_lbl = QLabel(pattern_no)
            no_lbl.setFont(QFont('.AppleSystemUIFont', 11, QFont.Medium))
            no_lbl.setStyleSheet('color:#FF9500;padding:0 12px;')
            card_vl.addWidget(no_lbl)
            if name:
                nm_lbl = QLabel(name)
                nm_lbl.setFont(get_font('sm'))
                nm_lbl.setStyleSheet('color:#1D1D1F;padding:0 12px;')
                nm_lbl.setWordWrap(True)
                card_vl.addWidget(nm_lbl)
            def _make_card_handler(r, p, img_p):
                def _on_press(event):
                    if event.button() == Qt.LeftButton:
                        if os.path.exists(img_p):
                            ImageViewerDialog(QPixmap(img_p), None).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu()
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        open_folder_a = QAction('📁  打开文件所在位置', None)
                        open_folder_a.triggered.connect(lambda _=None, _ip=img_p: self._open_image_folder(_ip))
                        menu.addAction(open_folder_a)
                        menu.addSeparator()
                        del_a = QAction('\u2715  \u4ece\u56fe\u6848\u5e93\u5220\u9664', None)
                        def _del(_=None, _r=r):
                            reply = QMessageBox.question(None, '\u786e\u8ba4\u5220\u9664', '\u786e\u5b9a\u4ece\u56fe\u6848\u5e93\u5220\u9664\u8be5\u56fe\u6848\uff1f', QMessageBox.Yes | QMessageBox.No)
                            if reply == QMessageBox.Yes:
                                self.db.delete_pattern_item(_r['id'])
                                self._refresh_pattern_library_page()
                        del_a.triggered.connect(_del)
                        menu.addAction(del_a)
                        menu.exec_(event.globalPos())
                return _on_press
            card.mousePressEvent = _make_card_handler(row, pattern_no, img_path)
            self._pl_grid.addWidget(card, idx // COLS, idx % COLS)

    def _refresh_pe_history(self):
        for i in reversed(range(self._pe_hist_layout.count())):
            item = self._pe_hist_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()
        for i, pixmap in enumerate(self.style_history):
            path = self.style_history_paths[i] if hasattr(self, 'style_history_paths') and i < len(self.style_history_paths) else None
            hw = QFrame()
            hw.setFixedSize(self._ui_s(80))
            hw.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #FF9500;}')
            hw.setCursor(Qt.PointingHandCursor)
            hl = QVBoxLayout(hw)
            hl.setContentsMargins(4, 4, 4, 4)
            il = QLabel()
            il.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            il.setAlignment(Qt.AlignCenter)
            hl.addWidget(il)
            def _click(event, p=pixmap, ip=path):
                if hasattr(self, 'pe_style_area'):
                    self.pe_style_area.show_image(p, image_path=ip, skip_save=True, skip_signal=True)
                if hasattr(self, 'pe_mask_area') and self.pe_mask_area.isVisible():
                    self.pe_mask_area.set_base_pixmap(p)
            hw.mousePressEvent = _click
            self._pe_hist_layout.insertWidget(self._pe_hist_layout.count() - 1, hw)

    def _refresh_pe_generated_history(self):
        if not hasattr(self, '_pe_gen_hist_layout'):
            return
        for i in reversed(range(self._pe_gen_hist_layout.count())):
            item = self._pe_gen_hist_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()

        hist = self.generated_history if hasattr(self, 'generated_history') else []
        paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
        for i, pixmap in enumerate(hist[:30]):
            path = paths[i] if i < len(paths) else None
            hw = QFrame()
            hw.setFixedSize(80, 80)
            hw.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:8px;}QFrame:hover{border:2px solid #FF9500;}')
            hw.setCursor(Qt.PointingHandCursor)
            hw.current_pixmap = pixmap
            hw.current_image_path = path
            hl = QVBoxLayout(hw)
            hl.setContentsMargins(4, 4, 4, 4)
            il = QLabel()
            il.setPixmap(pixmap.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            il.setAlignment(Qt.AlignCenter)
            hl.addWidget(il)

            def _click(event, p=pixmap, ip=path):
                if hasattr(self, 'pe_style_area'):
                    self.pe_style_area.show_image(p, image_path=ip, skip_save=True, skip_signal=True)
                if hasattr(self, 'pe_mask_area') and self.pe_mask_area.isVisible():
                    self.pe_mask_area.set_base_pixmap(p)

            hw.mousePressEvent = _click
            _attach_drag(hw)
            self._pe_gen_hist_layout.insertWidget(self._pe_gen_hist_layout.count() - 1, hw)

    def _refresh_pe_results(self):
        if hasattr(self, '_refresh_pe_pattern_library_panel'):
            self._refresh_pe_pattern_library_panel()
        if not hasattr(self, '_pe_result_layout'):
            return
        for i in reversed(range(self._pe_result_layout.count())):
            item = self._pe_result_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()
        paths = self.pe_history_paths if hasattr(self, 'pe_history_paths') else []
        history = self.pe_history if hasattr(self, 'pe_history') else []
        if not history:
            lbl = QLabel('\u4e0a\u4f20\u670d\u88c5\u56fe\u7247\u540e\u70b9\u51fb\u300c\u5f00\u59cb\u63d0\u53d6\u300d\n\u63d0\u53d6\u7684\u56fe\u6848\u5c06\u5c55\u793a\u5728\u8fd9\u91cc')
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(get_font('base'))
            lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
            self._pe_result_layout.addWidget(lbl, 0, 0, 1, 2)
            return
        for idx, pixmap in enumerate(history):
            img_path = paths[idx] if idx < len(paths) else None
            slot = QFrame()
            slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            slot.setMinimumHeight(400)
            slot.setStyleSheet('QFrame{background-color:#FAFAFA;border-radius:12px;border:1px solid transparent;}QFrame:hover{border:1px solid #FF9500;}')
            slot.setCursor(Qt.PointingHandCursor)
            slot.current_pixmap = pixmap
            slot.current_image_path = img_path
            sl = QVBoxLayout(slot)
            sl.setContentsMargins(0, 0, 0, 0)
            # 使用响应式图片标签,随容器大小自动调整
            img_label = ResponsiveImageLabel(pixmap, min_size=200)
            sl.addWidget(img_label)
            def _make_h(s):
                def _on_press(event):
                    if not s.current_pixmap:
                        return
                    if event.button() == Qt.LeftButton:
                        ImageViewerDialog(s.current_pixmap, None).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu(s)
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        open_folder_a = QAction('📁  打开文件所在位置', s)
                        open_folder_a.triggered.connect(lambda _=None, _s=s: self._open_image_folder(_s.current_image_path))
                        menu.addAction(open_folder_a)
                        menu.addSeparator()
                        lib_a = QAction('\u25ce  \u52a0\u5165\u56fe\u6848\u5e93', s)
                        def _do_lib(_=None, _s=s):
                            if not _s.current_image_path or not os.path.exists(_s.current_image_path):
                                QMessageBox.warning(None, '\u63d0\u793a', '\u56fe\u7247\u6587\u4ef6\u4e0d\u5b58\u5728\uff0c\u65e0\u6cd5\u52a0\u5165\u56fe\u6848\u5e93')
                                return
                            _, pattern_no = self.db.add_to_pattern_library(self.user_id, _s.current_image_path)
                            QMessageBox.information(None, '\u5df2\u52a0\u5165\u56fe\u6848\u5e93', f'\u56fe\u6848\u7f16\u53f7\uff1a{pattern_no}\n\u53ef\u5728\u5de6\u4fa7\u300c\u56fe\u6848\u5e93\u300d\u67e5\u770b')
                        lib_a.triggered.connect(_do_lib)
                        menu.addAction(lib_a)
                        menu.addSeparator()
                        del_a = QAction('\u2715  \u5220\u9664\u56fe\u7247', s)
                        def _do_del(_=None, _s=s):
                            reply = QMessageBox.question(None, '\u786e\u8ba4\u5220\u9664', '\u5220\u9664\u540e\u4e0d\u53ef\u6062\u590d\uff0c\u786e\u5b9a\u5417\uff1f', QMessageBox.Yes | QMessageBox.No)
                            if reply != QMessageBox.Yes:
                                return
                            pe_hist = self.pe_history if hasattr(self, 'pe_history') else []
                            pe_paths = self.pe_history_paths if hasattr(self, 'pe_history_paths') else []
                            if _s.current_pixmap in pe_hist:
                                i2 = pe_hist.index(_s.current_pixmap)
                                pe_hist.pop(i2)
                                if i2 < len(pe_paths):
                                    pe_paths.pop(i2)
                            if _s.current_image_path and os.path.exists(_s.current_image_path):
                                try:
                                    os.remove(_s.current_image_path)
                                except Exception as ex:
                                    print(f'\u5220\u9664\u6587\u4ef6\u5931\u8d25: {ex}')
                            self._refresh_pe_pattern_library_panel()
                        del_a.triggered.connect(_do_del)
                        menu.addAction(del_a)
                        menu.exec_(event.globalPos())
                return _on_press
            slot.mousePressEvent = _make_h(slot)
            _attach_drag(slot)
            self._pe_result_layout.addWidget(slot, idx // 2, idx % 2)

    def _refresh_t2s_results(self):
        for i in reversed(range(self._t2s_result_layout.count())):
            item = self._t2s_result_layout.itemAt(i)
            if item and item.widget():
                item.widget().deleteLater()
        paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
        if not self.generated_history:
            lbl = QLabel('输入描述后点击「开始生成」\n生成的图片将展示在这里')
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(get_font('base'))
            lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
            self._t2s_result_layout.addWidget(lbl, 0, 0, 1, 2)
            return
        for idx, pixmap in enumerate(self.generated_history):
            img_path = paths[idx] if idx < len(paths) else None
            slot = QFrame()
            slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            slot.setMinimumHeight(400)
            slot.setStyleSheet("""
                QFrame { background-color: #FAFAFA; border-radius: 12px; border: 1px solid transparent; }
                QFrame:hover { border: 1px solid #6750A4; }""")
            slot.setCursor(Qt.PointingHandCursor)
            slot.current_pixmap = pixmap
            slot.current_image_path = img_path
            sl = QVBoxLayout(slot)
            sl.setContentsMargins(0, 0, 0, 0)
            # 使用响应式图片标签,随容器大小自动调整
            img_label = ResponsiveImageLabel(pixmap, min_size=200)
            sl.addWidget(img_label)
            def _make_h(s):
                def _on_press(event):
                    if not s.current_pixmap:
                        return
                    if event.button() == Qt.LeftButton:
                        ImageViewerDialog(s.current_pixmap, None).exec_()
                    elif event.button() == Qt.RightButton:
                        menu = QMenu(s)
                        menu.setStyleSheet('QMenu{background:white;border:1px solid #E0D7EA;border-radius:10px;padding:6px;}QMenu::item{padding:8px 20px;border-radius:6px;font-size:13px;color:#1D1D1F;}QMenu::item:selected{background:#E8E0F0;}')
                        open_folder_a = QAction('📁  打开文件所在位置', s)
                        open_folder_a.triggered.connect(lambda _=None, _s=s: self._open_image_folder(_s.current_image_path))
                        menu.addAction(open_folder_a)
                        menu.addSeparator()
                        lib_a = QAction('\u25ce  加入生产图库', s)
                        def _do_lib(_=None, _s=s):
                            if not _s.current_image_path or not os.path.exists(_s.current_image_path):
                                QMessageBox.warning(None, '提示', '图片文件不存在,无法加入图库')
                                return
                            _, item_no = self.db.add_to_production_library(self.user_id, _s.current_image_path)
                            QMessageBox.information(None, '已加入生产图库', f'货号:{item_no}\n可在「生产图库」页面完善款式信息')
                        lib_a.triggered.connect(_do_lib)
                        menu.addAction(lib_a)
                        menu.addSeparator()
                        del_a = QAction('\u2715  删除图片', s)
                        def _do_del(_=None, _s=s):
                            reply = QMessageBox.question(None, '确认删除', '删除后不可恢复,确定吗?', QMessageBox.Yes | QMessageBox.No)
                            if reply != QMessageBox.Yes:
                                return
                            if _s.current_pixmap in self.generated_history:
                                i2 = self.generated_history.index(_s.current_pixmap)
                                self.generated_history.pop(i2)
                                if hasattr(self, 'generated_history_paths') and i2 < len(self.generated_history_paths):
                                    self.generated_history_paths.pop(i2)
                            if _s.current_image_path and os.path.exists(_s.current_image_path):
                                try:
                                    os.remove(_s.current_image_path)
                                except Exception as ex:
                                    print(f'删除文件失败: {ex}')
                            self._refresh_t2s_results()
                        del_a.triggered.connect(_do_del)
                        menu.addAction(del_a)
                        menu.exec_(event.globalPos())
                return _on_press
            slot.mousePressEvent = _make_h(slot)
            _attach_drag(slot)
            self._t2s_result_layout.addWidget(slot, idx // 2, idx % 2)

    def create_text_to_style_page(self):
        """文本生款式图页面"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)
        left_panel = QWidget()
        left_panel.setFixedWidth(self._left_panel_w(520))
        left_panel.setStyleSheet('background-color: white;')
        left_outer = QVBoxLayout(left_panel)
        left_outer.setContentsMargins(40, 40, 12, 40)
        left_outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea { background-color: transparent; border: none; }' + SCROLLBAR_STYLE)
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setSpacing(24)
        cl.setContentsMargins(0, 0, 0, 0)
        header_row = QHBoxLayout()
        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_row.addWidget(back_btn)
        h_lbl = QLabel('文本生款式图')
        h_lbl.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        h_lbl.setStyleSheet('color: #1D1D1F;')
        header_row.addWidget(h_lbl)
        header_row.addStretch()
        cl.addLayout(header_row)
        tip_card = QFrame()
        tip_card.setStyleSheet('QFrame{background-color:transparent;border:none;}')
        tip_vl = QVBoxLayout(tip_card)
        tip_vl.setContentsMargins(16, 12, 16, 12)
        tip_vl.setSpacing(4)
        tip_t = QLabel('\u2726  智能提示词增强')
        tip_t.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        tip_t.setStyleSheet('color: #6750A4;')
        tip_vl.addWidget(tip_t)
        tip_d = QLabel('只需描述服装款式、颜色、风格,系统自动追加专业模特拍摄描述词,生成高质量商业服装图。')
        tip_d.setFont(get_font('sm'))
        tip_d.setStyleSheet('color: #3478C9;')
        tip_d.setWordWrap(True)
        tip_vl.addWidget(tip_d)
        cl.addWidget(tip_card)
        from PyQt5.QtWidgets import QTextEdit
        p_lbl = QLabel('款式描述*')
        p_lbl.setFont(get_font('md', QFont.Medium))
        p_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(p_lbl)
        self.t2s_prompt_input = QTextEdit()
        self.t2s_prompt_input.setPlaceholderText('请描述您想要的服装款式,例如:\n白色宽松棉麻短袖T恤,圆领,oversize版型,休闲风格\n\n或:深蓝色西装外套,修身剪裁,单排扣,商务正式风格')
        self.t2s_prompt_input.setMinimumHeight(160)
        self.t2s_prompt_input.setMaximumHeight(220)
        self.t2s_prompt_input.setStyleSheet('QTextEdit{background-color:#FAFAFA;border:1.5px solid #E0D7EA;border-radius:12px;padding:14px 16px;font-size:14px;color:#1D1D1F;}QTextEdit:focus{border-color:#6750A4;background-color:white;}')
        cl.addWidget(self.t2s_prompt_input)
        tag_lbl = QLabel('快捷示例')
        tag_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        tag_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(tag_lbl)
        tags_row = QHBoxLayout()
        tags_row.setSpacing(8)
        examples = [
            ('休闲T恤', '白色宽松棉麻短袖T恤,圆领,oversize版型,休闲风格'),
            ('西装外套', '深蓝色修身西装外套,单排扣,商务正式风格'),
            ('连衣裙',   '碎花雪纺连衣裙,V领,收腰,飘逸浪漫风格'),
            ('运动套装', '黑色卫衣+直筒运动裤,宽松街头休闲风格'),
        ]
        for tag_text, tag_prompt in examples:
            tb = QPushButton(tag_text)
            tb.setFixedHeight(32)
            tb.setStyleSheet('QPushButton{background-color:#F6F1FA;color:#3C3C43;border:1px solid #E0D7EA;border-radius:8px;font-size:12px;padding:0 12px;}QPushButton:hover{background-color:#E8DEF8;border-color:#6750A4;color:#6750A4;}')
            def _on_tag(_=None, p=tag_prompt):
                self.t2s_prompt_input.setPlainText(p)
            tb.clicked.connect(_on_tag)
            tags_row.addWidget(tb)
        tags_row.addStretch()
        cl.addLayout(tags_row)

        series_lbl = QLabel('出款策略')
        series_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        series_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(series_lbl)

        self.t2s_series_mode_chk = QCheckBox('开启系列化出款(同系列多款)')
        self.t2s_series_mode_chk.setStyleSheet('QCheckBox{font-size:13px;color:#1D1D1F;}')
        cl.addWidget(self.t2s_series_mode_chk)

        self.t2s_series_theme_input = QLineEdit()
        self.t2s_series_theme_input.setPlaceholderText('系列主题(可选),例如:都市通勤极简')
        self.t2s_series_theme_input.setFixedHeight(48)  # UI-005
        self.t2s_series_theme_input.setStyleSheet('QLineEdit{background-color:#FAFAFA;border:1px solid #E0D7EA;border-radius:10px;padding:0 12px;font-size:13px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        self.t2s_series_theme_input.setVisible(False)
        cl.addWidget(self.t2s_series_theme_input)

        lock_lbl = QLabel('款式一致性锁定')
        lock_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        lock_lbl.setStyleSheet('color: #5F5F5F;')
        cl.addWidget(lock_lbl)

        lock_row = QHBoxLayout()
        lock_row.setSpacing(8)
        self.t2s_lock_shape_chk = QCheckBox('版型')
        self.t2s_lock_neck_chk = QCheckBox('领型')
        self.t2s_lock_sleeve_chk = QCheckBox('袖型')
        self.t2s_lock_length_chk = QCheckBox('衣长')
        for c in [self.t2s_lock_shape_chk, self.t2s_lock_neck_chk, self.t2s_lock_sleeve_chk, self.t2s_lock_length_chk]:
            c.setStyleSheet('QCheckBox{font-size:12px;color:#1D1D1F;}')
            lock_row.addWidget(c)
        lock_row.addStretch()
        cl.addLayout(lock_row)

        self.t2s_series_mode_chk.toggled.connect(lambda on: self.t2s_series_theme_input.setVisible(on))

        if not hasattr(self, 't2s_profiles'):
            self.t2s_profiles = {}

        profile_name_row = QHBoxLayout()
        profile_name_row.setSpacing(8)
        self.t2s_profile_name_input = QLineEdit()
        self.t2s_profile_name_input.setPlaceholderText('模板名称,例如:通勤女装模板')
        self.t2s_profile_name_input.setFixedHeight(34)
        self.t2s_profile_name_input.setStyleSheet('QLineEdit{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;font-size:12px;}QLineEdit:focus{border-color:#6750A4;background:white;}')
        profile_name_row.addWidget(self.t2s_profile_name_input)
        cl.addLayout(profile_name_row)

        profile_row = QHBoxLayout()
        profile_row.setSpacing(8)
        self.t2s_profile_combo = QComboBox()
        self.t2s_profile_combo.setFixedHeight(34)
        self.t2s_profile_combo.setStyleSheet('QComboBox{background:#FAFAFA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;font-size:12px;}QComboBox:focus{border-color:#6750A4;}')
        profile_row.addWidget(self.t2s_profile_combo, 1)

        save_profile_btn = QPushButton('保存为模板')
        save_profile_btn.setFixedHeight(34)
        save_profile_btn.setStyleSheet('QPushButton{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 12px;font-size:12px;}QPushButton:hover{background:#E8DEF8;border-color:#6750A4;color:#6750A4;}')
        apply_profile_btn = QPushButton('应用模板')
        apply_profile_btn.setFixedHeight(34)
        apply_profile_btn.setStyleSheet('QPushButton{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 12px;font-size:12px;}QPushButton:hover{background:#E8DEF8;border-color:#6750A4;color:#6750A4;}')
        del_profile_btn = QPushButton('删除模板')
        del_profile_btn.setFixedHeight(34)
        del_profile_btn.setStyleSheet('QPushButton{background:#FFF2F2;border:1px solid #FFD6D6;border-radius:8px;padding:0 12px;font-size:12px;color:#D70015;}QPushButton:hover{background:#FFE8E8;}')

        def _refresh_t2s_profile_combo(select_name=''):
            self.t2s_profile_combo.blockSignals(True)
            self.t2s_profile_combo.clear()
            names = sorted(self.t2s_profiles.keys())
            if names:
                self.t2s_profile_combo.addItems(names)
                if select_name and select_name in names:
                    self.t2s_profile_combo.setCurrentText(select_name)
            else:
                self.t2s_profile_combo.addItem('暂无模板')
            self.t2s_profile_combo.blockSignals(False)

        def _collect_t2s_profile():
            return {
                'series_mode': self.t2s_series_mode_chk.isChecked(),
                'series_theme': self.t2s_series_theme_input.text().strip(),
                'lock_shape': self.t2s_lock_shape_chk.isChecked(),
                'lock_neck': self.t2s_lock_neck_chk.isChecked(),
                'lock_sleeve': self.t2s_lock_sleeve_chk.isChecked(),
                'lock_length': self.t2s_lock_length_chk.isChecked(),
            }

        def _save_t2s_profile():
            name = self.t2s_profile_name_input.text().strip()
            if not name:
                QMessageBox.warning(page, '提示', '请先输入模板名称。')
                return
            self.t2s_profiles[name] = _collect_t2s_profile()
            _refresh_t2s_profile_combo(name)
            QMessageBox.information(page, '已保存', f'模板「{name}」已保存。')

        def _apply_t2s_profile():
            name = self.t2s_profile_combo.currentText().strip()
            if not name or name == '暂无模板' or name not in self.t2s_profiles:
                QMessageBox.information(page, '提示', '暂无可应用模板,请先保存。')
                return
            cfg = self.t2s_profiles[name]
            self.t2s_series_mode_chk.setChecked(cfg.get('series_mode', False))
            self.t2s_series_theme_input.setText(cfg.get('series_theme', ''))
            self.t2s_lock_shape_chk.setChecked(cfg.get('lock_shape', False))
            self.t2s_lock_neck_chk.setChecked(cfg.get('lock_neck', False))
            self.t2s_lock_sleeve_chk.setChecked(cfg.get('lock_sleeve', False))
            self.t2s_lock_length_chk.setChecked(cfg.get('lock_length', False))
            QMessageBox.information(page, '已应用', f'已应用模板「{name}」。')

        def _delete_t2s_profile():
            name = self.t2s_profile_combo.currentText().strip()
            if not name or name == '暂无模板' or name not in self.t2s_profiles:
                QMessageBox.information(page, '提示', '没有可删除模板。')
                return
            reply = QMessageBox.question(page, '确认删除', f'确定删除模板「{name}」吗?', QMessageBox.Yes | QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
            self.t2s_profiles.pop(name, None)
            _refresh_t2s_profile_combo()

        save_profile_btn.clicked.connect(_save_t2s_profile)
        apply_profile_btn.clicked.connect(_apply_t2s_profile)
        del_profile_btn.clicked.connect(_delete_t2s_profile)

        profile_row.addWidget(save_profile_btn)
        profile_row.addWidget(apply_profile_btn)
        profile_row.addWidget(del_profile_btn)
        cl.addLayout(profile_row)
        _refresh_t2s_profile_combo()


        cnt_lbl = QLabel('生成数量')
        cnt_lbl.setFont(get_font('md', QFont.Medium))
        cnt_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(cnt_lbl)
        cnt_row = QHBoxLayout()
        cnt_row.setSpacing(12)
        self.t2s_count_group = QButtonGroup()
        for i in range(1, 5):
            cb = QPushButton(str(i))
            cb.setFixedSize(72, 48)
            cb.setCheckable(True)
            if i == 1:
                cb.setChecked(True)
            cb.setStyleSheet('QPushButton{background-color:#FAFAFA;color:#1D1D1F;border:1px solid #E0D7EA;border-radius:10px;font-size:17px;font-weight:500;}QPushButton:hover{background-color:#F6F1FA;}QPushButton:checked{background-color:#6750A4;color:white;border-color:#6750A4;}')
            self.t2s_count_group.addButton(cb, i)
            cnt_row.addWidget(cb)
        cnt_row.addStretch()
        cl.addLayout(cnt_row)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setFont(get_font('md', QFont.Medium))
        quality_lbl.setStyleSheet('color: #1D1D1F;')
        cl.addWidget(quality_lbl)
        self.t2s_quality_group, t2s_quality_row = self._create_quality_selector('#6750A4')
        cl.addLayout(t2s_quality_row)
        gen_btn = QPushButton('开始生成')
        gen_btn.setFixedHeight(48)  # UI-005
        gen_btn.setStyleSheet('QPushButton{background-color:#6750A4;color:white;border:none;border-radius:12px;font-size:16px;font-weight:600;}QPushButton:hover{background-color:#4F378B;}QPushButton:pressed{background-color:#004499;}')
        def on_t2s_generate():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return
            user_prompt = self.t2s_prompt_input.toPlainText().strip()
            if not user_prompt:
                QMessageBox.warning(page, '提示', '请输入款式描述!')
                self.t2s_prompt_input.setFocus()
                return
            num_images = self.t2s_count_group.checkedId()
            if num_images == -1:
                num_images = 1
            series_mode = self.t2s_series_mode_chk.isChecked() if hasattr(self, 't2s_series_mode_chk') else False
            series_theme = self.t2s_series_theme_input.text().strip() if hasattr(self, 't2s_series_theme_input') else ''
            lock_items = []
            if hasattr(self, 't2s_lock_shape_chk') and self.t2s_lock_shape_chk.isChecked():
                lock_items.append('版型')
            if hasattr(self, 't2s_lock_neck_chk') and self.t2s_lock_neck_chk.isChecked():
                lock_items.append('领型')
            if hasattr(self, 't2s_lock_sleeve_chk') and self.t2s_lock_sleeve_chk.isChecked():
                lock_items.append('袖型')
            if hasattr(self, 't2s_lock_length_chk') and self.t2s_lock_length_chk.isChecked():
                lock_items.append('衣长')
            quality_key = self._selected_quality(getattr(self, 't2s_quality_group', None))
            is_retry = self._scene_generate_count.get('text_to_style', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='文本生款式图',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['text_to_style'] = self._scene_generate_count.get('text_to_style', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '文本生款式图')
            if billing_ticket is None:
                return
            self._show_grid_loading(self._t2s_result_layout, count=max(1, num_images))
            class _T2SWorker(QThread):
                finished = pyqtSignal(list)
                error    = pyqtSignal(str)
                def __init__(self2, model, prompt, num, series_mode, series_theme, lock_items):
                    super().__init__()
                    self2.model  = model
                    self2.prompt = prompt
                    self2.num    = num
                    self2.series_mode = series_mode
                    self2.series_theme = series_theme
                    self2.lock_items = lock_items
                def run(self2):
                    try:
                        self2.finished.emit(self2.model.text_to_image(self2.prompt, self2.num, self2.series_mode, self2.series_theme, self2.lock_items, quality_key))
                    except Exception as ex:
                        self2.error.emit(str(ex))
            def on_done(image_paths):
                self._clear_grid_loading(self._t2s_result_layout)
                from datetime import datetime
                real_count = mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        px = QPixmap(img_path)
                        if not px.isNull():
                            self.generated_history.insert(0, px)
                            if os.path.basename(img_path).startswith('mock_'):
                                mock_count += 1
                            else:
                                real_count += 1
                            try:
                                import uuid
                                ts = datetime.now().strftime('%Y%m%d_%H%M%S')
                                ext = os.path.splitext(img_path)[1] or '.png'
                                sp = os.path.join(self.generated_images_dir, f'{ts}_{uuid.uuid4()}{ext}')
                                px.save(sp)
                                if not hasattr(self, 'generated_history_paths'):
                                    self.generated_history_paths = []
                                self.generated_history_paths.insert(0, sp)
                            except Exception as ex:
                                print(f'保存失败: {ex}')
                self._refresh_t2s_results()
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='文本生款式图未生成真实图片'
                )
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张图片!')
                elif mock_count > 0:
                    QMessageBox.warning(page, 'AI 未返回真实图片', f'未返回真实图片,展示了 {mock_count} 张占位图。请检查网络、模型服务返回与管理员配置。')
                self.current_worker = None
            def on_err(msg):
                self._clear_grid_loading(self._t2s_result_layout)
                self._refund_generation_balance(billing_ticket, reason=f'文本生款式图失败:{msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{msg}')
                self.current_worker = None
            self.current_worker = _T2SWorker(self.ai_model, user_prompt, num_images, series_mode, series_theme, lock_items)
            self.current_worker.finished.connect(on_done)
            self.current_worker.error.connect(on_err)
            self.current_worker.start()
        gen_btn.clicked.connect(on_t2s_generate)
        cl.addWidget(gen_btn)
        cl.addSpacing(40)
        scroll.setWidget(content)
        left_outer.addWidget(scroll)
        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_vl = QVBoxLayout(right_panel)
        right_vl.setContentsMargins(40, 40, 40, 40)
        res_title = QLabel('生成结果')
        res_title.setFont(get_font('2xl', QFont.Medium))
        res_title.setStyleSheet('color: #1D1D1F;')
        right_vl.addWidget(res_title)
        right_vl.addSpacing(16)
        res_scroll = QScrollArea()
        res_scroll.setWidgetResizable(True)
        res_scroll.setFrameShape(QFrame.NoFrame)
        res_scroll.setStyleSheet('QScrollArea { background-color: transparent; border: none; }' + SCROLLBAR_STYLE)
        res_container = QFrame()
        res_container.setStyleSheet('QFrame { background-color: white; border-radius: 16px; }')
        self._t2s_result_layout = QGridLayout(res_container)
        self._t2s_result_layout.setContentsMargins(16, 16, 16, 16)
        self._t2s_result_layout.setSpacing(12)
        self._t2s_result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        empty_lbl = QLabel('输入描述后点击「开始生成」\n生成的图片将展示在这里')
        empty_lbl.setAlignment(Qt.AlignCenter)
        empty_lbl.setFont(get_font('base'))
        empty_lbl.setStyleSheet('color: #C7C7CC; padding: 60px 0;')
        self._t2s_result_layout.addWidget(empty_lbl, 0, 0, 1, 2)
        res_scroll.setWidget(res_container)
        right_vl.addWidget(res_scroll, 1)
        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)
        return page

    def create_fabric_replace_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        if not hasattr(self, 'style_history'):
            self.style_history = []
        if not hasattr(self, 'fabric_history'):
            self.fabric_history = []
        if not hasattr(self, 'generated_history'):
            self.generated_history = []
        if not hasattr(self, 'style_history_paths'):
            self.style_history_paths = []
        if not hasattr(self, 'fabric_history_paths'):
            self.fabric_history_paths = []
        if not hasattr(self, 'generated_history_paths'):
            self.generated_history_paths = []

        def create_history_item(pixmap, on_click, image_path=None, history_kind='style'):
            item_widget = QFrame()
            item_widget.setFixedSize(128, 128)
            item_widget.setStyleSheet("""
                QFrame {
                    background-color: #FAFAFA;
                    border-radius: 8px;
                    border: 1px solid transparent;
                }
                QFrame:hover {
                    border: 2px solid #6750A4;
                }
            """)
            item_widget.setCursor(Qt.PointingHandCursor)

            item_layout = QVBoxLayout()
            item_layout.setContentsMargins(4, 4, 4, 4)

            scaled_pixmap = pixmap.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            img_label = QLabel()
            img_label.setPixmap(scaled_pixmap)
            img_label.setAlignment(Qt.AlignCenter)

            item_layout.addWidget(img_label)
            item_widget.setLayout(item_layout)
            item_widget.pixmap = pixmap

            def _show_hover(_event):
                if not image_path or not os.path.exists(image_path):
                    return
                if not hasattr(self, '_history_hover_preview'):
                    self._history_hover_preview = QLabel(page)
                    self._history_hover_preview.setWindowFlags(Qt.ToolTip)
                    self._history_hover_preview.setStyleSheet('QLabel{background:#111827;border:1px solid #374151;border-radius:8px;padding:4px;}')
                px = QPixmap(image_path)
                if px.isNull():
                    return
                scaled = px.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self._history_hover_preview.setPixmap(scaled)
                self._history_hover_preview.resize(scaled.size() + QSize(8, 8))
                self._history_hover_preview.move(QCursor.pos() + QPoint(16, 16))
                self._history_hover_preview.show()

            def _hide_hover(_event):
                if hasattr(self, '_history_hover_preview'):
                    self._history_hover_preview.hide()

            def _delete_from_history():
                if not image_path:
                    return
                reply = QMessageBox.question(
                    page, '确认删除', '确认从历史中删除这张图片吗?',
                    QMessageBox.Yes | QMessageBox.No
                )
                if reply != QMessageBox.Yes:
                    return

                try:
                    if history_kind == 'style':
                        if image_path in self.style_history_paths:
                            idx = self.style_history_paths.index(image_path)
                            self.style_history_paths.pop(idx)
                            if idx < len(self.style_history):
                                self.style_history.pop(idx)
                        if hasattr(self, 'style_area') and self.style_area.current_image_path == image_path:
                            self.style_area.current_image_path = None
                            self.style_area.current_pixmap = None
                            self.style_area.show_hint()
                        self.update_style_history()
                    else:
                        if image_path in self.fabric_history_paths:
                            idx = self.fabric_history_paths.index(image_path)
                            self.fabric_history_paths.pop(idx)
                            if idx < len(self.fabric_history):
                                self.fabric_history.pop(idx)
                        if hasattr(self, 'fabric_area') and self.fabric_area.current_image_path == image_path:
                            self.fabric_area.current_image_path = None
                            self.fabric_area.current_pixmap = None
                            self.fabric_area.show_hint()
                        self.update_fabric_history()

                    if os.path.exists(image_path):
                        os.remove(image_path)
                except Exception as ex:
                    QMessageBox.warning(page, '删除失败', str(ex))

            def handle_click(event):
                if event.button() == Qt.LeftButton:
                    on_click(pixmap)
                elif event.button() == Qt.RightButton:
                    menu = QMenu(item_widget)
                    del_action = QAction('✕  删除此历史图片', item_widget)
                    del_action.triggered.connect(_delete_from_history)
                    menu.addAction(del_action)
                    menu.exec_(event.globalPos())

            item_widget.mousePressEvent = handle_click
            item_widget.enterEvent = _show_hover
            item_widget.leaveEvent = _hide_hover
            return item_widget

        def create_image_slot(pixmap=None, image_path=None):
            """生成图片展示槽:左键放大查看,右键下载,支持拖拽到上传区 (响应式缩放)"""
            slot = QFrame()
            slot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            slot.setMinimumHeight(280)
            slot.setStyleSheet("""
                QFrame {
                    background-color: #FAFAFA;
                    border-radius: 12px;
                    border: 1px solid transparent;
                }
                QFrame:hover {
                    border: 1px solid #6750A4;
                }
            """)
            slot.setCursor(Qt.PointingHandCursor)
            slot.current_pixmap = pixmap
            slot.current_image_path = image_path

            slot_layout = QVBoxLayout(slot)
            slot_layout.setContentsMargins(0, 0, 0, 0)

            if pixmap:
                # 使用响应式图片标签,随窗口缩放自动调整大小
                img_label = ResponsiveImageLabel(pixmap, min_size=240)
                slot_layout.addWidget(img_label)

                # 不再显示分辨率文案
            else:
                empty_label = QLabel('暂无图片')
                empty_label.setFont(get_font('base'))
                empty_label.setAlignment(Qt.AlignCenter)
                empty_label.setStyleSheet('color: #5F5F5F;')
                slot_layout.addStretch()
                slot_layout.addWidget(empty_label)
                slot_layout.addStretch()

            def on_mouse_press(event):
                """左键放大查看,右键弹出菜单(下载/设为款式/设为面料/删除/加入图库)"""
                if not slot.current_pixmap:
                    return

                if event.button() == Qt.LeftButton:
                    # 左键:优先打开原图(2K/4K)查看器
                    viewer = ImageViewerDialog(slot.current_pixmap, page, image_path=slot.current_image_path)
                    viewer.exec_()

                elif event.button() == Qt.RightButton:
                    # 右键:弹出操作菜单
                    menu = QMenu(slot)
                    menu.setStyleSheet("""
                        QMenu {
                            background-color: white;
                            border: 1px solid #E0D7EA;
                            border-radius: 10px;
                            padding: 6px;
                        }
                        QMenu::item {
                            padding: 8px 20px;
                            border-radius: 6px;
                            font-size: 13px;
                            color: #1D1D1F;
                        }
                        QMenu::item:selected {
                            background-color: #E8E0F0;
                        }
                        QMenu::separator {
                            height: 1px;
                            background: #E8E0F0;
                            margin: 4px 8px;
                        }
                    """)

                    # ── 查看 ──
                    view_action = QAction('⊕  放大查看', slot)
                    view_action.triggered.connect(lambda: ImageViewerDialog(slot.current_pixmap, page, image_path=slot.current_image_path).exec_())
                    menu.addAction(view_action)

                    # ── 打开文件所在位置 ──
                    open_folder_action = QAction('📁  打开文件所在位置', slot)
                    open_folder_action.triggered.connect(lambda _=None, _slot=slot: self._open_image_folder(_slot.current_image_path))
                    menu.addAction(open_folder_action)

                    menu.addSeparator()

                    # ── 设为款式图 ──
                    style_action = QAction('⬡  设为款式图', slot)
                    def do_set_style(_=None, _slot=slot):
                        if hasattr(self, 'update_style_area'):
                            self.update_style_area(_slot.current_pixmap, _slot.current_image_path)
                            QMessageBox.information(page, '完成', '已设为款式图')
                    style_action.triggered.connect(do_set_style)
                    menu.addAction(style_action)

                    # ── 设为面料图 ──
                    fabric_action = QAction('◈  设为面料图', slot)
                    def do_set_fabric(_=None, _slot=slot):
                        if hasattr(self, 'update_fabric_area'):
                            self.update_fabric_area(_slot.current_pixmap, _slot.current_image_path)
                            QMessageBox.information(page, '完成', '已设为面料图')
                    fabric_action.triggered.connect(do_set_fabric)
                    menu.addAction(fabric_action)

                    menu.addSeparator()

                    # ── 加入生产图库 ──
                    library_action = QAction('◎  加入生产图库', slot)
                    def do_add_library(_=None, _slot=slot):
                        if not _slot.current_image_path or not os.path.exists(_slot.current_image_path):
                            QMessageBox.warning(page, '提示', '图片文件不存在,无法加入图库')
                            return
                        _, item_no = self.db.add_to_production_library(
                            self.user_id, _slot.current_image_path
                        )
                        QMessageBox.information(page, '已加入生产图库',
                            f'货号:{item_no}\n可在「生产图库」页面完善款式信息')
                    library_action.triggered.connect(do_add_library)
                    menu.addAction(library_action)

                    menu.addSeparator()

                    # ── 删除图片 ──
                    delete_action = QAction('✕  删除图片', slot)
                    delete_action.setData('delete')
                    def do_delete(_=None, _slot=slot):
                        reply = QMessageBox.question(
                            page, '确认删除', '删除后不可恢复,确定要删除这张图片吗?',
                            QMessageBox.Yes | QMessageBox.No
                        )
                        if reply != QMessageBox.Yes:
                            return
                        # 从内存历史里移除
                        img_path = _slot.current_image_path
                        if _slot.current_pixmap in self.generated_history:
                            idx = self.generated_history.index(_slot.current_pixmap)
                            self.generated_history.pop(idx)
                            if hasattr(self, 'generated_history_paths') and idx < len(self.generated_history_paths):
                                self.generated_history_paths.pop(idx)
                        # 删除本地文件
                        if img_path and os.path.exists(img_path):
                            try:
                                os.remove(img_path)
                            except Exception as e:
                                print(f'删除文件失败: {e}')
                        # 刷新展示区
                        if hasattr(self, 'update_generated_images'):
                            self.update_generated_images()
                    delete_action.triggered.connect(do_delete)
                    menu.addAction(delete_action)

                    menu.exec_(event.globalPos())

            slot.mousePressEvent = on_mouse_press
            _attach_drag(slot)
            return slot

        def update_generated_images():
            """刷新右侧生成图片展示区"""
            self._cleanup_layout_spinners(self.result_layout)
            for i in reversed(range(self.result_layout.count())):
                item = self.result_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            paths = self.generated_history_paths if hasattr(self, 'generated_history_paths') else []
            for i, pixmap in enumerate(self.generated_history):
                img_path = paths[i] if i < len(paths) else None
                image_slot = create_image_slot(pixmap, image_path=img_path)
                row = i // 2
                col = i % 2
                self.result_layout.addWidget(image_slot, row, col)

        def update_style_history():
            for i in reversed(range(self.style_history_layout.count())):
                item = self.style_history_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            for i, pixmap in enumerate(self.style_history):
                path = self.style_history_paths[i] if hasattr(self, 'style_history_paths') and i < len(self.style_history_paths) else None
                def on_style_click(p, ip=path):
                    self.update_style_area(p, ip)
                item = create_history_item(pixmap, on_style_click, image_path=path, history_kind='style')
                self.style_history_layout.insertWidget(self.style_history_layout.count() - 1, item)

        def update_fabric_history():
            for i in reversed(range(self.fabric_history_layout.count())):
                item = self.fabric_history_layout.itemAt(i)
                if item:
                    widget = item.widget()
                    if widget:
                        widget.deleteLater()

            for i, pixmap in enumerate(self.fabric_history):
                path = self.fabric_history_paths[i] if hasattr(self, 'fabric_history_paths') and i < len(self.fabric_history_paths) else None
                def on_fabric_click(p, ip=path):
                    self.update_fabric_area(p, ip)
                item = create_history_item(pixmap, on_fabric_click, image_path=path, history_kind='fabric')
                self.fabric_history_layout.insertWidget(self.fabric_history_layout.count() - 1, item)

        def update_style_area(pixmap, image_path=None):
            # 直接设置图片和路径,不通过 image_changed 信号
            # 避免触发 on_style_image_changed 导致历史重复添加
            self.style_area.blockSignals(True)
            self.style_area.show_image(pixmap)
            self.style_area.current_pixmap = pixmap
            if image_path:
                self.style_area.current_image_path = image_path
            self.style_area.blockSignals(False)

        def update_fabric_area(pixmap, image_path=None):
            # 直接设置图片和路径,不通过 image_changed 信号
            # 避免触发 on_fabric_image_changed 导致历史重复添加
            self.fabric_area.blockSignals(True)
            self.fabric_area.show_image(pixmap)
            self.fabric_area.current_pixmap = pixmap
            if image_path:
                self.fabric_area.current_image_path = image_path
            self.fabric_area.blockSignals(False)

        self.update_style_area = update_style_area
        self.update_fabric_area = update_fabric_area
        self.update_generated_images = update_generated_images
        self.update_style_history = update_style_history
        self.update_fabric_history = update_fabric_history

        main_content = QHBoxLayout()
        main_content.setSpacing(0)
        main_content.setContentsMargins(0, 0, 0, 0)

        left_panel = QWidget()
        # UI-008: 响应式布局，移除固定宽度，使用最小/最大宽度限制
        left_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        left_panel.setMinimumWidth(480)  # 最小宽度保护
        left_panel.setMaximumWidth(680)  # 最大宽度限制，避免过宽
        left_panel.setStyleSheet('background-color: white;')
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(40, 40, 12, 40)
        left_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #F6F1FA;
                width: 10px;
                margin: 0px 0px 0px 0px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background-color: #C7C7CC;
                min-height: 40px;
                border-radius: 5px;
                margin: 1px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #5F5F5F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """ + SCROLLBAR_STYLE)

        content = QWidget()
        content_layout = QVBoxLayout()
        content_layout.setSpacing(24)
        content_layout.setContentsMargins(0, 0, 0, 0)

        header = QWidget()
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)

        back_btn = QPushButton('←')
        self._apply_feature_back_button_style(back_btn)
        back_btn.clicked.connect(lambda: self.stacked_widget.setCurrentIndex(0))
        header_layout.addWidget(back_btn)

        header_title = QLabel('款式替换面料')
        header_title.setFont(get_font('xl', QFont.Medium))
        header_title.setStyleSheet('color: #1D1D1F;')
        header_layout.addWidget(header_title)
        header_layout.addStretch()

        header.setLayout(header_layout)
        content_layout.addWidget(header)

        upload_section = QVBoxLayout()
        upload_section.setSpacing(20)

        style_upload = QVBoxLayout()
        style_upload.setSpacing(10)

        style_label = QLabel('款式图*')
        style_label.setFont(get_font('md', QFont.Medium))
        style_label.setStyleSheet('color: #1D1D1F;')
        style_upload.addWidget(style_label)

        self.style_area = DragDropUploadArea('点击或拖拽上传款式图', save_dir=self.style_images_dir)
        self.style_area.setFixedHeight(400)

        def on_style_image_changed(pixmap):
            # 用图片路径去重,避免重复添加到历史记录
            # (用QPixmap对象直接比较不可靠,改用路径判断)
            img_path = self.style_area.current_image_path
            if img_path and hasattr(self, 'style_history_paths') and img_path in self.style_history_paths:
                # 已存在则移到最前面,不重复添加
                idx = self.style_history_paths.index(img_path)
                self.style_history.pop(idx)
                self.style_history_paths.pop(idx)
            self.style_history.insert(0, pixmap)
            if not hasattr(self, 'style_history_paths'):
                self.style_history_paths = []
            if img_path:
                self.style_history_paths.insert(0, img_path)
            self.update_style_history()

        self.style_area.image_changed.connect(on_style_image_changed)
        style_upload.addWidget(self.style_area)

        style_history_section = QVBoxLayout()
        style_history_section.setSpacing(8)

        style_history_label = QLabel('历史款式图')
        style_history_label.setFont(get_font('sm', QFont.Medium))
        style_history_label.setStyleSheet('color: #5F5F5F;')
        style_history_section.addWidget(style_history_label)

        style_history_scroll = QScrollArea()
        style_history_scroll.setWidgetResizable(True)
        style_history_scroll.setFrameShape(QFrame.NoFrame)
        style_history_scroll.setMaximumHeight(100)
        style_history_scroll.setStyleSheet('background-color: transparent;')

        style_history_container = QWidget()
        self.style_history_layout = QHBoxLayout()
        self.style_history_layout.setContentsMargins(0, 0, 0, 0)
        self.style_history_layout.setSpacing(8)
        self.style_history_layout.addStretch()
        style_history_container.setLayout(self.style_history_layout)
        style_history_scroll.setWidget(style_history_container)
        style_history_section.addWidget(style_history_scroll)

        style_upload.addLayout(style_history_section)
        upload_section.addLayout(style_upload)

        fabric_upload = QVBoxLayout()
        fabric_upload.setSpacing(10)

        # 面料标题行:左侧标签 + 右侧「从系统面料库选择」按钮
        fabric_title_row = QHBoxLayout()
        fabric_label = QLabel('面料*')
        fabric_label.setFont(get_font('md', QFont.Medium))
        fabric_label.setStyleSheet('color: #1D1D1F;')
        fabric_title_row.addWidget(fabric_label)
        fabric_title_row.addStretch()

        select_fabric_btn = QPushButton('供应商面料')
        select_fabric_btn.setFixedHeight(48)  # UI-004
        select_fabric_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #6750A4;
                border: 1px solid #6750A4;
                border-radius: 12px;
                font-size: 16px;
                font-weight: 600;
                padding: 0 18px;
            }
            QPushButton:hover { background-color: #E8DEF8; }
        """)
        fabric_title_row.addWidget(select_fabric_btn)
        fabric_upload.addLayout(fabric_title_row)

        # 记录当前面料来源的供应商(系统面料自动填入,自己上传则为空)
        self._current_fabric_supplier = ''

        def on_select_system_fabric():
            """从系统已审核面料库中选择面料,自动填入供应商信息"""
            fabrics = self.db.get_approved_fabrics()
            if not fabrics:
                QMessageBox.information(page, '提示', '暂无已审核的系统面料,请自行上传面料图')
                return

            # 弹出选择对话框
            dlg = QDialog(page)
            dlg.setWindowTitle('选择系统面料')
            dlg.setFixedSize(self._ui_w(560), self._ui_h(420))
            dlg.setStyleSheet('background-color: white;')
            dlg_layout = QVBoxLayout(dlg)
            dlg_layout.setContentsMargins(20, 20, 20, 20)
            dlg_layout.setSpacing(12)

            search_edit = QLineEdit()
            search_edit.setPlaceholderText('搜索面料名称 / 供应商...')
            search_edit.setFixedHeight(48)  # UI-005
            search_edit.setStyleSheet("""
                QLineEdit {
                    border: 1px solid #E0D7EA; border-radius: 8px;
                    padding: 0 12px; font-size: 13px;
                }
                QLineEdit:focus { border-color: #6750A4; }
            """)
            dlg_layout.addWidget(search_edit)

            list_widget = QListWidget()
            list_widget.setStyleSheet("""
                QListWidget { border: 1px solid #E0D7EA; border-radius: 8px; }
                QListWidget::item { padding: 10px 14px; border-bottom: 1px solid #F6F1FA; }
                QListWidget::item:selected { background-color: #E8DEF8; color: #6750A4; }
            """)
            for f in fabrics:
                item = QListWidgetItem(
                    f"{f['name']}  |  {f['company_name']}  |  {f['composition'] or ''}  {f['weight'] or ''}"
                )
                item.setData(Qt.UserRole, f)  # 存储完整面料数据
                list_widget.addItem(item)
            dlg_layout.addWidget(list_widget)

            supplier_info_lbl = QLabel('供应商资料:未选择')
            supplier_info_lbl.setWordWrap(True)
            supplier_info_lbl.setStyleSheet('color:#4B5563; font-size:12px; line-height:1.5; background:#F6F1FA; border:1px solid #E8E0F0; border-radius:8px; padding:8px;')
            dlg_layout.addWidget(supplier_info_lbl)

            def refresh_supplier_info():
                selected_item = list_widget.currentItem()
                if not selected_item:
                    supplier_info_lbl.setText('供应商资料:未选择')
                    return
                f = selected_item.data(Qt.UserRole)
                company = (f['company_name'] or '').strip() or '未填写公司名'
                username = (f['supplier_username'] or '').strip() or '未填写账号'
                contact = (f['contact_info'] or '').strip() or '未提供联系方式'
                supplier_info_lbl.setText(
                    f"供应商资料\n公司:{company}\n账号:{username}\n联系方式:{contact}"
                )

            list_widget.currentItemChanged.connect(lambda *_: refresh_supplier_info())

            def on_item_clicked(item):
                f = item.data(Qt.UserRole)
                company = (f['company_name'] or '').strip() or '未填写公司名'
                username = (f['supplier_username'] or '').strip() or '未填写账号'
                contact = (f['contact_info'] or '').strip() or '未提供联系方式'
                fabric_name = (f['name'] or '').strip() or '未命名面料'
                fabric_no = (f['fabric_no'] or '').strip() or '未填写'
                composition = (f['composition'] or '').strip() or '未填写'
                weight = (f['weight'] or '').strip() or '未填写'
                width = (f['width'] or '').strip() or '未填写'
                QMessageBox.information(
                    dlg,
                    '供应商面料信息',
                    f"面料:{fabric_name}\n编号:{fabric_no}\n成分:{composition}\n克重:{weight}\n幅宽:{width}\n\n供应商:{company}\n账号:{username}\n联系方式:{contact}"
                )

            list_widget.itemClicked.connect(on_item_clicked)

            if list_widget.count() > 0:
                list_widget.setCurrentRow(0)
                refresh_supplier_info()

            # 搜索过滤
            def on_search(text):
                key = text.lower().strip()
                for i in range(list_widget.count()):
                    item = list_widget.item(i)
                    f = item.data(Qt.UserRole)
                    haystack = ' | '.join([
                        item.text() or '',
                        (f['name'] or ''),
                        (f['company_name'] or ''),
                        (f['fabric_no'] or ''),
                        (f['composition'] or ''),
                    ]).lower()
                    item.setHidden(key not in haystack)
            search_edit.textChanged.connect(on_search)

            btn_row = QHBoxLayout()
            btn_row.addStretch()
            cancel_btn = QPushButton('取消')
            cancel_btn.setFixedSize(80, 36)
            cancel_btn.setStyleSheet("""
                QPushButton { border: 1px solid #E0D7EA; border-radius: 8px;
                    background: white; color: #1D1D1F; font-size: 13px; }
                QPushButton:hover { background: #F6F1FA; }
            """)
            cancel_btn.clicked.connect(dlg.reject)
            btn_row.addWidget(cancel_btn)

            confirm_btn = QPushButton('确认选择')
            confirm_btn.setFixedSize(88, 36)
            confirm_btn.setStyleSheet("""
                QPushButton { background: #6750A4; color: white; border: none;
                    border-radius: 8px; font-size: 13px; font-weight: 600; }
                QPushButton:hover { background: #4F378B; }
            """)
            def on_confirm():
                selected = list_widget.currentItem()
                if not selected:
                    QMessageBox.warning(dlg, '提示', '请先选择一个面料')
                    return
                fabric_data = selected.data(Qt.UserRole)
                img_path = fabric_data['image_path'] if fabric_data['image_path'] else ''
                if img_path and os.path.exists(img_path):
                    pixmap = QPixmap(img_path)
                    if not pixmap.isNull():
                        # 更新面料上传区(屏蔽信号避免重复加历史)
                        self.fabric_area.blockSignals(True)
                        self.fabric_area.show_image(pixmap, image_path=img_path, skip_save=True, skip_signal=True)
                        self.fabric_area.current_pixmap = pixmap
                        self.fabric_area.current_image_path = img_path
                        self.fabric_area.blockSignals(False)
                        # 自动填入供应商信息
                        self._current_fabric_supplier = fabric_data['company_name']
                        # 自动填入面料描述
                        if hasattr(desc_input, 'setText'):
                            desc_input.setText(fabric_data['name'] or '')
                        if hasattr(composition_input, 'setText'):
                            composition_input.setText(fabric_data['composition'] or '')
                        if hasattr(weight_input, 'setText'):
                            weight_input.setText(fabric_data['weight'] or '')
                        # 自动填充面料真实尺寸(优先size,其次width)
                        fabric_size_val = (fabric_data['size'] or fabric_data['width'] or '').strip()
                        if hasattr(size_w_input, 'setText') and hasattr(size_h_input, 'setText'):
                            _sv = (fabric_size_val or '').lower().replace('厘米', '').replace('cm', '').replace('×', 'x').replace('*', 'x').replace(' ', '')
                            _parts = [p for p in _sv.split('x') if p]
                            if len(_parts) >= 2:
                                size_w_input.setText(_normalize_size_number(_parts[0]))
                                size_h_input.setText(_normalize_size_number(_parts[1]))
                            elif len(_parts) == 1:
                                size_w_input.setText(_normalize_size_number(_parts[0]))
                                size_h_input.setText('')
                        dlg.accept()
                    else:
                        QMessageBox.warning(dlg, '提示', '该面料图片无法加载,请联系管理员')
                else:
                    QMessageBox.warning(dlg, '提示', '该面料暂无图片,请自行上传面料图')
            confirm_btn.clicked.connect(on_confirm)
            btn_row.addWidget(confirm_btn)
            dlg_layout.addLayout(btn_row)
            dlg.exec_()

        select_fabric_btn.clicked.connect(on_select_system_fabric)

        self.fabric_area = DragDropUploadArea('点击或拖拽上传面料', save_dir=self.fabric_images_dir)
        self.fabric_area.setFixedHeight(180)

        def on_fabric_image_changed(pixmap):
            # 用图片路径去重,避免重复添加到历史记录
            # (用QPixmap对象直接比较不可靠,改用路径判断)
            img_path = self.fabric_area.current_image_path
            if img_path and hasattr(self, 'fabric_history_paths') and img_path in self.fabric_history_paths:
                # 已存在则移到最前面,不重复添加
                idx = self.fabric_history_paths.index(img_path)
                self.fabric_history.pop(idx)
                self.fabric_history_paths.pop(idx)
            self.fabric_history.insert(0, pixmap)
            if not hasattr(self, 'fabric_history_paths'):
                self.fabric_history_paths = []
            if img_path:
                self.fabric_history_paths.insert(0, img_path)
            self.update_fabric_history()

        self.fabric_area.image_changed.connect(on_fabric_image_changed)
        fabric_upload.addWidget(self.fabric_area)

        fabric_history_section = QVBoxLayout()
        fabric_history_section.setSpacing(8)

        fabric_history_label = QLabel('历史面料')
        fabric_history_label.setFont(get_font('sm', QFont.Medium))
        fabric_history_label.setStyleSheet('color: #5F5F5F;')
        fabric_history_section.addWidget(fabric_history_label)

        fabric_history_scroll = QScrollArea()
        fabric_history_scroll.setWidgetResizable(True)
        fabric_history_scroll.setFrameShape(QFrame.NoFrame)
        fabric_history_scroll.setMaximumHeight(118)
        fabric_history_scroll.setStyleSheet('background-color: transparent;')

        fabric_history_container = QWidget()
        self.fabric_history_layout = QHBoxLayout()
        self.fabric_history_layout.setContentsMargins(0, 0, 0, 0)
        self.fabric_history_layout.setSpacing(8)
        self.fabric_history_layout.addStretch()
        fabric_history_container.setLayout(self.fabric_history_layout)
        fabric_history_scroll.setWidget(fabric_history_container)
        fabric_history_section.addWidget(fabric_history_scroll)

        fabric_upload.addLayout(fabric_history_section)
        upload_section.addLayout(fabric_upload)

        content_layout.addLayout(upload_section)

        params_section = QVBoxLayout()
        params_section.setSpacing(10)

        desc_label = QLabel('面料描述')
        desc_label.setFont(get_font('sm', QFont.Medium))
        desc_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(desc_label)

        desc_input = QLineEdit()
        desc_input.setPlaceholderText('请输入面料描述')
        desc_input.setFixedHeight(48)  # UI-005
        desc_input.setFont(get_font('base'))
        desc_input.setStyleSheet("""
            QLineEdit {
                background-color: #FAFAFA;
                border: 1px solid #E0D7EA;
                border-radius: 12px;
                padding: 0 16px;
                color: #1D1D1F;
            }
            QLineEdit:focus {
                border-color: #6750A4;
                background-color: white;
            }
        """)
        params_section.addWidget(desc_input)

        composition_label = QLabel('面料成分')
        composition_label.setFont(get_font('sm', QFont.Medium))
        composition_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(composition_label)

        composition_input = QLineEdit()
        composition_input.setPlaceholderText('请输入面料成分,如:纯棉、涤纶等')
        composition_input.setFixedHeight(48)  # UI-005
        composition_input.setStyleSheet(desc_input.styleSheet())
        params_section.addWidget(composition_input)

        weight_label = QLabel('面料克重')
        weight_label.setFont(get_font('sm', QFont.Medium))
        weight_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(weight_label)

        weight_input = QLineEdit()
        weight_input.setPlaceholderText('请输入面料克重,如:200')
        weight_input.setFixedHeight(48)  # UI-005
        weight_input.setStyleSheet(desc_input.styleSheet())
        params_section.addWidget(weight_input)

        size_label = QLabel('面料实拍尺寸')
        size_label.setFont(get_font('sm', QFont.Medium))
        size_label.setStyleSheet('color: #1D1D1F;')
        params_section.addWidget(size_label)

        size_row = QHBoxLayout()
        size_row.setSpacing(8)

        size_w_input = QLineEdit()
        size_w_input.setPlaceholderText('宽')
        size_w_input.setFixedHeight(48)  # UI-005
        size_w_input.setStyleSheet(desc_input.styleSheet())

        x_label = QLabel('×')
        x_label.setFont(get_font('base', QFont.Medium))
        x_label.setStyleSheet('color: #5F5F5F;')
        x_label.setAlignment(Qt.AlignCenter)
        x_label.setFixedWidth(20)

        size_h_input = QLineEdit()
        size_h_input.setPlaceholderText('高')
        size_h_input.setFixedHeight(48)  # UI-005
        size_h_input.setStyleSheet(desc_input.styleSheet())

        unit_label = QLabel('cm')
        unit_label.setFont(get_font('sm'))
        unit_label.setStyleSheet('color: #5F5F5F;')
        unit_label.setAlignment(Qt.AlignCenter)
        unit_label.setFixedWidth(26)

        size_row.addWidget(size_w_input)
        size_row.addWidget(x_label)
        size_row.addWidget(size_h_input)
        size_row.addWidget(unit_label)
        params_section.addLayout(size_row)

        size_hint = QLabel('默认单位 cm,仅输入数字即可')
        size_hint.setFont(get_font('xs'))
        size_hint.setStyleSheet('color: #5F5F5F;')
        params_section.addWidget(size_hint)

        def _normalize_size_number(text):
            raw = (text or '').strip().lower().replace('厘米', '').replace('cm', '')
            raw = raw.replace('×', 'x').replace('*', 'x').replace(',', ',').replace(' ', '')
            if not raw:
                return ''
            if 'x' in raw:
                raw = raw.split('x')[0]
            out = ''.join(ch for ch in raw if (ch.isdigit() or ch == '.'))
            return out

        size_w_input.editingFinished.connect(lambda: size_w_input.setText(_normalize_size_number(size_w_input.text())))
        size_h_input.editingFinished.connect(lambda: size_h_input.setText(_normalize_size_number(size_h_input.text())))

        self.fabric_lock_color_chk = QCheckBox('锁定面料颜色(推荐开启)')
        self.fabric_lock_color_chk.setChecked(True)
        self.fabric_lock_color_chk.setStyleSheet('QCheckBox{font-size:13px;color:#1D1D1F;}')
        params_section.addWidget(self.fabric_lock_color_chk)

        content_layout.addLayout(params_section)

        count_section = QVBoxLayout()
        count_section.setSpacing(10)

        part_label = QLabel('替换范围')
        part_label.setFont(get_font('md', QFont.Medium))
        part_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(part_label)

        part_btn_layout = QHBoxLayout()
        part_btn_layout.setSpacing(12)
        self.fabric_part_group = QButtonGroup()
        for i, (part_key, part_name) in enumerate([('full', '全身'), ('upper', '上装'), ('lower', '下装')]):
            btn = QPushButton(part_name)
            btn.setFixedHeight(48)  # UI-004
            btn.setCheckable(True)
            btn.part_key = part_key
            if i == 0:
                btn.setChecked(True)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #FAFAFA;
                    color: #1D1D1F;
                    border: 1px solid #E0D7EA;
                    border-radius: 10px;
                    font-size: 14px;
                    padding: 0 14px;
                }
                QPushButton:hover {
                    background-color: #F6F1FA;
                }
                QPushButton:checked {
                    background-color: #6750A4;
                    color: white;
                    border-color: #6750A4;
                }
            """)
            self.fabric_part_group.addButton(btn, i)
            part_btn_layout.addWidget(btn)
        part_btn_layout.addStretch()
        count_section.addLayout(part_btn_layout)

        count_label = QLabel('生成数量')
        count_label.setFont(get_font('md', QFont.Medium))
        count_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(count_label)

        count_btn_layout = QHBoxLayout()
        count_btn_layout.setSpacing(12)

        self.count_group = QButtonGroup()
        for i in range(1, 5):
            btn = QPushButton(str(i))
            btn.setFixedSize(72, 48)
            btn.setCheckable(True)
            if i == 1:
                btn.setChecked(True)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #FAFAFA;
                    color: #1D1D1F;
                    border: 1px solid #E0D7EA;
                    border-radius: 10px;
                    font-size: 17px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #F6F1FA;
                }
                QPushButton:checked {
                    background-color: #6750A4;
                    color: white;
                    border-color: #6750A4;
                }
            """)
            self.count_group.addButton(btn, i)
            count_btn_layout.addWidget(btn)

        count_btn_layout.addStretch()
        count_section.addLayout(count_btn_layout)

        quality_label = QLabel('生成清晰度')
        quality_label.setFont(get_font('md', QFont.Medium))
        quality_label.setStyleSheet('color: #1D1D1F;')
        count_section.addWidget(quality_label)
        self.fabric_quality_group, fabric_quality_row = self._create_quality_selector('#6750A4')
        count_section.addLayout(fabric_quality_row)

        content_layout.addLayout(count_section)

        generate_btn = QPushButton('开始生成')
        generate_btn.setFixedHeight(56)  # UI-004 重要按钮  # UI-005
        generate_btn.setFont(get_font('lg', QFont.Medium))
        generate_btn.setStyleSheet("""
            QPushButton {
                background-color: #6750A4;
                color: white;
                border: none;
                border-radius: 12px;
            }
            QPushButton:hover {
                background-color: #4F378B;
            }
            QPushButton:pressed {
                background-color: #004499;
            }
        """)
        def on_generate_fabric():
            self.sync_prompt_templates()
            if hasattr(self, 'current_worker') and self.current_worker is not None:
                QMessageBox.warning(page, '提示', '正在生成中,请稍候...')
                return

            if not self.style_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传款式图!')
                return
            if not self.fabric_area.current_pixmap:
                QMessageBox.warning(page, '提示', '请先上传面料图!')
                return

            style_path = self.style_area.current_image_path
            fabric_path = self.fabric_area.current_image_path
            if not style_path or not fabric_path:
                QMessageBox.warning(page, '提示', '请重新上传图片,确保图片路径正确!')
                return

            selected_part_btn = self.fabric_part_group.checkedButton() if hasattr(self, 'fabric_part_group') else None
            replace_part = selected_part_btn.part_key if selected_part_btn and hasattr(selected_part_btn, 'part_key') else 'full'
            fabric_info = {
                'name': desc_input.text().strip(),
                'composition': composition_input.text().strip(),
                'weight': weight_input.text().strip(),
                'size': (f"{size_w_input.text().strip()}x{size_h_input.text().strip()}cm" if (size_w_input.text().strip() and size_h_input.text().strip()) else (f"{size_w_input.text().strip()}cm" if size_w_input.text().strip() else '')),
                'replace_part': replace_part,
                'lock_color': self.fabric_lock_color_chk.isChecked() if hasattr(self, 'fabric_lock_color_chk') else True,
                'supplier': getattr(self, '_current_fabric_supplier', ''),
                'quality': self._selected_quality(getattr(self, 'fabric_quality_group', None))
            }

            num_images = self.count_group.checkedId()
            if num_images == -1:
                num_images = 1

            quality_key = self._selected_quality(getattr(self, 'fabric_quality_group', None))
            is_retry = self._scene_generate_count.get('fabric_replace', 0) > 0
            total_cost = self._ensure_generation_balance(
                num_images,
                quality_key,
                scene_name='款式替换面料',
                require_confirm=is_retry,
            )
            if total_cost is None:
                return
            self._scene_generate_count['fabric_replace'] = self._scene_generate_count.get('fabric_replace', 0) + 1
            billing_ticket = self._precharge_generation_balance(total_cost, '面料替换')
            if billing_ticket is None:
                return

            print(f"DEBUG: 准备显示 loading, result_layout={self.result_layout}")
            # 后台生成:结果区首位显示 loading
            self._show_grid_loading(self.result_layout, count=max(1, num_images))
            print("DEBUG: loading 已显示")

            def on_finished(image_paths):
                self._clear_pending_slots('fabric')
                from datetime import datetime
                real_count = 0
                mock_count = 0
                for img_path in image_paths:
                    if os.path.exists(img_path):
                        pixmap = QPixmap(img_path)
                        if not pixmap.isNull():
                            is_mock = os.path.basename(img_path).startswith('mock_')
                            if is_mock:
                                mock_count += 1
                            else:
                                self.generated_history.insert(0, pixmap)
                                real_count += 1
                                try:
                                    import uuid
                                    now = datetime.now()
                                    timestamp = now.strftime('%Y%m%d_%H%M%S')
                                    ext = os.path.splitext(img_path)[1] or '.png'
                                    saved_filename = f"{timestamp}_{uuid.uuid4()}{ext}"
                                    saved_path = os.path.join(self.generated_images_dir, saved_filename)
                                    pixmap.save(saved_path)
                                    if not hasattr(self, 'generated_history_paths'):
                                        self.generated_history_paths = []
                                    self.generated_history_paths.insert(0, saved_path)
                                except Exception as e:
                                    print(f"保存生成图片失败: {e}")

                self.update_generated_images()
                total_shown = real_count + mock_count
                self._finalize_generation_balance(
                    billing_ticket,
                    generated_successfully=(real_count > 0),
                    reason_if_refund='面料替换未生成真实图片'
                )
                if real_count > 0 and mock_count == 0:
                    QMessageBox.information(page, '成功', f'成功生成 {real_count} 张图片!')
                elif real_count > 0 and mock_count > 0:
                    QMessageBox.warning(page, '部分成功', f'生成 {real_count} 张真实图片,{mock_count} 张为占位图(请检查网络、模型服务状态或管理员配置)。')
                elif total_shown > 0:
                    QMessageBox.warning(page, 'AI 未返回真实图片', f'已走完流程,但没有生成真实图片(展示了 {mock_count} 张占位图)。请检查网络、模型服务返回与管理员配置。')
                else:
                    QMessageBox.warning(page, '提示', '生成已完成,但没有拿到可显示的图片文件。')

                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            def on_error(error_msg):
                self._clear_pending_slots('fabric')
                self._refund_generation_balance(billing_ticket, reason=f'面料替换失败:{error_msg}')
                QMessageBox.critical(page, '错误', f'生成失败:{error_msg}')
                if hasattr(self, 'current_worker'):
                    self.current_worker = None

            self.current_worker = GenerateWorker(
                self.ai_model,
                style_path,
                fabric_path,
                fabric_info,
                num_images
            )
            self.current_worker.print_replace_mode = False
            self.current_worker.finished.connect(on_finished)
            self.current_worker.error.connect(on_error)
            print("DEBUG: GenerateWorker 启动")
            self.current_worker.start()
            print("DEBUG: GenerateWorker.start() 已调用")

        generate_btn.clicked.connect(on_generate_fabric)
        content_layout.addWidget(generate_btn)

        content_layout.addSpacing(40)

        content.setLayout(content_layout)
        scroll.setWidget(content)
        left_layout.addWidget(scroll)
        left_panel.setLayout(left_layout)

        right_panel = QFrame()
        right_panel.setStyleSheet('background-color: #FAFAFA;')
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(40, 40, 40, 40)

        result_title = QLabel('历史生成图片')
        result_title.setFont(get_font('2xl', QFont.Medium))
        result_title.setStyleSheet('color: #1D1D1F;')
        right_layout.addWidget(result_title)

        right_layout.addSpacing(20)

        result_scroll = QScrollArea()
        result_scroll.setWidgetResizable(True)
        result_scroll.setFrameShape(QFrame.NoFrame)
        result_scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
        """ + SCROLLBAR_STYLE)

        result_container = QFrame()
        result_container.setStyleSheet("""
            QFrame {
                background-color: white;
                border-radius: 16px;
            }
        """)
        self.result_layout = QGridLayout()
        self.result_layout.setContentsMargins(16, 16, 16, 16)
        self.result_layout.setSpacing(12)
        self.result_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        result_container.setLayout(self.result_layout)
        result_scroll.setWidget(result_container)
        right_layout.addWidget(result_scroll, 1)

        right_panel.setLayout(right_layout)

        main_content.addWidget(left_panel)
        main_content.addWidget(right_panel, 1)
        layout.addLayout(main_content, 1)

        page.setLayout(layout)
        return page
