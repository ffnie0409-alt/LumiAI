# ============================================================
# ui/login_window.py — 登录 / 注册 / 找回密码窗口
# 布局：左侧品牌展示区（蓝色背景 + Logo）+ 右侧表单区
# 功能：
#   - 密码登录（用户名/手机号 + 密码 + 图形验证码）
#   - 短信验证码登录
#   - 用户注册（服装设计师 / 面料供应商）
#   - 找回密码（短信验证码重置）
#   - 快速测试登录 / 管理员快速登录（开发调试用）
# 信号：
#   login_success(dict) — 登录成功后发射，携带用户/供应商数据
# ============================================================

import sys
import random
import os
import re
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QStackedWidget, QFrame,
                             QMessageBox, QButtonGroup, QRadioButton, QScrollArea,
                             QCheckBox)
from PyQt5.QtCore import Qt, pyqtSignal, QSize, QRectF, QTimer, QPropertyAnimation, QEasingCurve, QPointF
from PyQt5.QtGui import (QFont, QColor, QPalette, QPainter, QBrush, QPen, 
                         QPixmap, QPainterPath, QConicalGradient, QCursor)
from sms_service import sms_service


class LoadingSpinner(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.rotate)
        self.setFixedSize(24, 24)
    
    def start(self):
        self.angle = 0
        self.timer.start(30)
        self.show()
    
    def stop(self):
        self.timer.stop()
        self.hide()
    
    def rotate(self):
        self.angle = (self.angle + 10) % 360
        self.update()
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        center = self.rect().center()
        painter.translate(center)
        painter.rotate(self.angle)
        
        pen = QPen(QColor('#2E7D32'), 3)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        
        for i in range(8):
            angle = i * 45
            painter.rotate(45)
            alpha = 255 - i * 25
            pen.setColor(QColor(46, 125, 50, alpha))
            painter.setPen(pen)
            painter.drawLine(0, -6, 0, -10)


class CircularRadioButton(QRadioButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setStyleSheet("""
            CircularRadioButton {
                font-family: .AppleSystemUIFont;
                font-size: 17px;
                color: #1D1D1F;
                spacing: 12px;
            }
            CircularRadioButton::indicator {
                width: 24px;
                height: 24px;
                border-radius: 12px;
                border: 2px solid #D1D1D6;
                background-color: white;
            }
            CircularRadioButton::indicator:hover {
                border-color: #007AFF;
            }
            CircularRadioButton::indicator:checked {
                border-color: #007AFF;
                background-color: #007AFF;
            }
        """)


class AppleInput(QLineEdit):
    focused = pyqtSignal()
    blurred = pyqtSignal()

    def __init__(self, placeholder="", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setFont(QFont('Roboto', 16))
        self.setFixedHeight(64)
        self.setStyleSheet("""
            AppleInput {
                background-color: #F6F1FA;
                border: none;
                border-radius: 14px;
                padding: 0 16px;
                color: #1C1B1F;
            }
            AppleInput:focus {
                border: 2px solid #6750A4;
                background-color: #FFFFFF;
            }
            AppleInput:hover {
                background-color: #F0E8F7;
            }
            AppleInput:disabled {
                background-color: #F3EDF7;
                color: #79747E;
            }
        """)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.focused.emit()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.blurred.emit()



class AppleButton(QPushButton):
    def __init__(self, text, color="#6750A4", parent=None):
        super().__init__(text, parent)
        self.setFont(QFont('Roboto', 14, QFont.Medium))
        self.setFixedHeight(58)
        self.base_color = color
        self.original_text = text
        self.spinner = LoadingSpinner(self)
        self.spinner.hide()
        
        self.setStyleSheet(f"""
            AppleButton {{
                background-color: {color};
                color: white;
                border-radius: 999px;
                border: none;
                padding: 0 24px;
            }}
            AppleButton:hover {{
                background-color: {self.darken_color(color)};
            }}
            AppleButton:pressed {{
                background-color: {self.darken_color(self.darken_color(color))};
            }}
            AppleButton:disabled {{
                background-color: #C7C7CC;
                color: white;
            }}
        """)
    
    def darken_color(self, color):
        c = QColor(color)
        if not c.isValid():
            return color
        return c.darker(112).name()
    
    def show_loading(self, text="加载中..."):
        self.original_text = self.text()
        self.setText(text)
        self.setDisabled(True)
        self.spinner.show()
    
    def hide_loading(self):
        self.setText(self.original_text)
        self.setEnabled(True)
        self.spinner.hide()
    
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.spinner.move(16, (self.height() - self.spinner.height()) // 2)


class TabButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setFont(QFont('Roboto', 12, QFont.Medium))
        self.setFixedHeight(46)
        self.setStyleSheet("""
            TabButton {
                background-color: transparent;
                color: #49454F;
                border: none;
                border-radius: 999px;
                padding: 0 16px;
            }
            TabButton:checked {
                background-color: #E8DEF8;
                color: #1D192B;
            }
            TabButton:hover:!checked {
                background-color: rgba(103,80,164,0.10);
                color: #1C1B1F;
            }
        """)


class CaptchaWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.captcha_code = ""
        self.generate_captcha()
        self.init_ui()
    
    def init_ui(self):
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        
        self.captcha_label = QLabel()
        self.captcha_label.setFixedSize(150, 60)
        self.captcha_label.setStyleSheet("""
            QLabel {
                background-color: #F6F1FA;
                border: none;
                border-radius: 14px;
            }
        """)
        self.captcha_label.setAlignment(Qt.AlignCenter)
        self.update_captcha_display()
        layout.addWidget(self.captcha_label)
        
        refresh_btn = QPushButton('刷新')
        refresh_btn.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        refresh_btn.setFixedSize(96, 60)
        refresh_btn.setStyleSheet("""
            QPushButton {
                background-color: #EFE7F8;
                color: #6750A4;
                border: none;
                border-radius: 14px;
            }
            QPushButton:hover {
                background-color: #E4D8F4;
            }
            QPushButton:pressed {
                background-color: #D8C9EF;
            }
            QPushButton:disabled {
                background-color: #E5E5EB;
                color: #C7C7CC;
            }
        """)
        refresh_btn.clicked.connect(self.refresh_captcha)
        self.refresh_btn = refresh_btn
        layout.addWidget(refresh_btn)
        
        self.setLayout(layout)
    
    def generate_captcha(self):
        chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        self.captcha_code = ''.join(random.choice(chars) for _ in range(4))
    
    def update_captcha_display(self):
        self.captcha_label.setText(f'<span style="font-size: 26px; font-weight: bold; color: #1D1D1F; letter-spacing: 6px;">{self.captcha_code}</span>')
    
    def refresh_captcha(self):
        self.generate_captcha()
        self.update_captcha_display()
    
    def verify(self, input_code):
        return input_code.upper() == self.captcha_code
    
    def set_enabled(self, enabled):
        self.refresh_btn.setEnabled(enabled)


class BunnyLogo(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(280, 280)
        self.logo_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'logo.png')
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        
        if os.path.exists(self.logo_path):
            pixmap = QPixmap(self.logo_path)
            if not pixmap.isNull():
                crop_height = int(pixmap.height() * 0.9)
                cropped_pixmap = pixmap.copy(0, 0, pixmap.width(), crop_height)
                
                scaled_pixmap = cropped_pixmap.scaled(260, 260, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                
                x = (self.width() - scaled_pixmap.width()) // 2
                y = (self.height() - scaled_pixmap.height()) // 2
                painter.drawPixmap(x, y, scaled_pixmap)
            else:
                self.draw_placeholder(painter)
        else:
            self.draw_placeholder(painter)
    
    def draw_placeholder(self, painter):
        painter.drawText(self.rect(), Qt.AlignCenter, '🐰')


class CartoonStage(QWidget):
    """登录页左侧卡通互动舞台（4个角色 + 表情/动作联动）"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumWidth(560)

        # 角色定义：4 个极简女装卡通形象（仅保留衣服轮廓 + 眼睛嘴巴 + 脚和鞋）
        self.characters = [
            {
                'name': 'mini_dress',
                'color': QColor('#F3A7BC'),
                'shape': 'mini_dress',
                'w': 122,
                'h': 348,
                'base_x': 0.18,
                'personality': 'happy',
                'eye_amp': 6.4,
            },
            {
                'name': 'a_line',
                'color': QColor('#A78EF2'),
                'shape': 'a_line',
                'w': 126,
                'h': 366,
                'base_x': 0.40,
                'personality': 'gentle',
                'eye_amp': 5.8,
            },
            {
                'name': 'pinafore',
                'color': QColor('#E6C15E'),
                'shape': 'pinafore',
                'w': 122,
                'h': 352,
                'base_x': 0.62,
                'personality': 'playful',
                'eye_amp': 5.4,
            },
            {
                'name': 'gown',
                'color': QColor('#352F42'),
                'shape': 'gown',
                'w': 138,
                'h': 372,
                'base_x': 0.82,
                'personality': 'calm',
                'eye_amp': 5.0,
            },
        ]

        self.scene_state = 'idle'  # idle/email/password/peek/success/error
        self.mouse_pos = QPointF(0, 0)
        self.look_target = QPointF(0, 0)
        self.look_mode = 'mouse'  # mouse/email/password

        self.target_widget = {'email': None, 'password': None}

        self._motion_phase = 0.0
        self._shake_phase = 0.0
        self._last_outcome = None

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(16)

    def set_targets(self, email_widget=None, password_widget=None):
        self.target_widget['email'] = email_widget
        self.target_widget['password'] = password_widget

    def set_scene_state(self, state):
        self.scene_state = state
        if state == 'email':
            self.look_mode = 'email'
        elif state in ('password', 'peek'):
            self.look_mode = 'password'
        else:
            self.look_mode = 'mouse'
        self.update()

    def set_login_outcome(self, success=True):
        self._last_outcome = 'success' if success else 'error'
        self.set_scene_state(self._last_outcome)
        # 反馈持续后自动回 idle
        QTimer.singleShot(1100, lambda: self.set_scene_state('idle'))

    def _tick(self):
        self._motion_phase += 0.05
        self._shake_phase += 0.25
        self._update_target_from_mode()
        self.update()

    def _update_target_from_mode(self):
        if self.look_mode == 'mouse':
            self.look_target = QPointF(self.mapFromGlobal(QCursor.pos()))
            return

        target_key = 'email' if self.look_mode == 'email' else 'password'
        w = self.target_widget.get(target_key)
        if w is None:
            self.look_target = QPointF(self.mapFromGlobal(QCursor.pos()))
            return

        center_global = w.mapToGlobal(w.rect().center())
        center_local = self.mapFromGlobal(center_global)
        self.look_target = QPointF(center_local)

    def mouseMoveEvent(self, event):
        self.mouse_pos = QPointF(event.pos())
        if self.look_mode == 'mouse':
            self.look_target = QPointF(event.pos())
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # 背景（MD3 tonal，不用渐变）
        p.fillRect(self.rect(), QColor('#E8DEF8'))

        # 地面
        floor_h = 126
        floor_rect = QRectF(24, self.height() - floor_h, self.width() - 48, floor_h - 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#D7CCE8'))
        p.drawRoundedRect(floor_rect, 36, 36)

        # 左侧品牌文案：顶部与角色之间居中
        max_character_h = max(ch['h'] for ch in self.characters)
        character_top = self.height() - 56 - max_character_h
        header_center_y = max(74, character_top * 0.48)

        title_rect = QRectF(24, header_center_y - 78, self.width() - 48, 92)
        subtitle_rect = QRectF(24, header_center_y + 22, self.width() - 48, 50)

        p.setPen(QColor('#2B233C'))
        p.setFont(QFont('Roboto', 56, QFont.Bold))
        p.drawText(title_rect, Qt.AlignHCenter | Qt.AlignVCenter, 'Lumi AI')

        p.setPen(QColor('#4D445F'))
        p.setFont(QFont('Roboto', 24))
        p.drawText(subtitle_rect, Qt.AlignHCenter | Qt.AlignVCenter, '一款不用订阅的服装设计师辅助软件')

        for idx, ch in enumerate(self.characters):
            self._draw_character(p, ch, idx)

        p.end()

    def _draw_character(self, p, ch, idx):
        base_y = self.height() - 56
        body_w = ch['w']
        body_h = ch['h']
        base_x = int(self.width() * ch['base_x'])

        # 轻微呼吸/登录态动作
        bob = 0.0
        if self.scene_state == 'success':
            bob = abs((__import__('math').sin(self._motion_phase * 2.6 + idx) * 10.5))
        elif self.scene_state == 'error':
            bob = __import__('math').sin(self._shake_phase + idx) * 3.8
        else:
            bob = __import__('math').sin(self._motion_phase + idx * 0.8) * 2.0

        body_x = base_x - body_w / 2
        body_y = base_y - body_h - bob
        body_rect = QRectF(body_x, body_y, body_w, body_h)

        # 头部朝向：由 look_target 决定
        center = body_rect.center()
        dx = self.look_target.x() - center.x()
        dy = self.look_target.y() - center.y()
        heading = __import__('math').degrees(__import__('math').atan2(dy, dx))
        heading = max(-22, min(22, heading * 0.22))

        if self.scene_state in ('email', 'password', 'peek'):
            heading = max(-28, min(28, heading * 1.35))

        if self.scene_state == 'error':
            heading += __import__('math').sin(self._shake_phase * 1.5 + idx) * 4.0

        p.save()
        p.translate(center)
        p.rotate(heading)
        p.translate(-center)

        # 身体 / 女装轮廓
        p.setPen(QPen(QColor('#111111'), 2.6))
        p.setBrush(ch['color'])
        if ch['shape'] == 'mini_dress':
            path = QPainterPath()
            cx = body_rect.center().x()
            top_y = body_rect.top() + body_rect.height() * 0.10
            waist_y = body_rect.top() + body_rect.height() * 0.38
            hem_y = body_rect.bottom()
            shoulder_w = body_rect.width() * 0.34
            waist_w = body_rect.width() * 0.18
            hem_w = body_rect.width() * 0.66
            path.moveTo(cx - shoulder_w / 2, top_y)
            path.quadTo(cx, body_rect.top() - 12, cx + shoulder_w / 2, top_y)
            path.lineTo(cx + waist_w / 2, waist_y)
            path.lineTo(cx + hem_w / 2, hem_y)
            path.lineTo(cx - hem_w / 2, hem_y)
            path.lineTo(cx - waist_w / 2, waist_y)
            path.closeSubpath()
            p.drawPath(path)
        elif ch['shape'] == 'a_line':
            path = QPainterPath()
            cx = body_rect.center().x()
            top_y = body_rect.top() + body_rect.height() * 0.09
            waist_y = body_rect.top() + body_rect.height() * 0.32
            hem_y = body_rect.bottom()
            shoulder_w = body_rect.width() * 0.32
            waist_w = body_rect.width() * 0.16
            hem_w = body_rect.width() * 0.82
            path.moveTo(cx - shoulder_w / 2, top_y)
            path.quadTo(cx, body_rect.top() - 14, cx + shoulder_w / 2, top_y)
            path.lineTo(cx + waist_w / 2, waist_y)
            path.quadTo(cx + hem_w * 0.28, body_rect.top() + body_rect.height() * 0.70, cx + hem_w / 2, hem_y)
            path.lineTo(cx - hem_w / 2, hem_y)
            path.quadTo(cx - hem_w * 0.28, body_rect.top() + body_rect.height() * 0.70, cx - waist_w / 2, waist_y)
            path.closeSubpath()
            p.drawPath(path)
        elif ch['shape'] == 'pinafore':
            top_rect = QRectF(body_rect.left() + body_rect.width() * 0.28, body_rect.top() + body_rect.height() * 0.10,
                              body_rect.width() * 0.44, body_rect.height() * 0.22)
            skirt_path = QPainterPath()
            cx = body_rect.center().x()
            skirt_top = body_rect.top() + body_rect.height() * 0.28
            hem_y = body_rect.bottom()
            skirt_w = body_rect.width() * 0.70
            skirt_path.moveTo(cx - body_rect.width() * 0.16, skirt_top)
            skirt_path.lineTo(cx + body_rect.width() * 0.16, skirt_top)
            skirt_path.lineTo(cx + skirt_w / 2, hem_y)
            skirt_path.lineTo(cx - skirt_w / 2, hem_y)
            skirt_path.closeSubpath()
            p.drawRoundedRect(top_rect, 14, 14)
            p.drawPath(skirt_path)
            p.drawLine(top_rect.left() + 9, top_rect.top() + 4, body_rect.left() + body_rect.width() * 0.32, body_rect.top() + 8)
            p.drawLine(top_rect.right() - 9, top_rect.top() + 4, body_rect.right() - body_rect.width() * 0.32, body_rect.top() + 8)
        elif ch['shape'] == 'gown':
            path = QPainterPath()
            cx = body_rect.center().x()
            top_y = body_rect.top() + body_rect.height() * 0.09
            hip_y = body_rect.top() + body_rect.height() * 0.44
            hem_y = body_rect.bottom()
            shoulder_w = body_rect.width() * 0.36
            waist_w = body_rect.width() * 0.14
            hem_w = body_rect.width() * 0.88
            path.moveTo(cx - shoulder_w / 2, top_y)
            path.quadTo(cx, body_rect.top() - 16, cx + shoulder_w / 2, top_y)
            path.lineTo(cx + waist_w / 2, hip_y)
            path.quadTo(cx + hem_w * 0.30, body_rect.bottom() - 20, cx + hem_w / 2, hem_y)
            path.lineTo(cx - hem_w / 2, hem_y)
            path.quadTo(cx - hem_w * 0.30, body_rect.bottom() - 20, cx - waist_w / 2, hip_y)
            path.closeSubpath()
            p.drawPath(path)
        else:
            p.drawRoundedRect(body_rect, 18, 18)

        self._draw_legs_and_shoes(p, ch, body_rect, idx)
        self._draw_face(p, ch, body_rect, idx)
        p.restore()

    def _draw_sleeves(self, p, ch, body_rect, idx):
        import math

        sway = math.sin(self._motion_phase * 1.6 + idx * 0.5) * 3.0
        p.setPen(QPen(QColor('#111111'), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(ch['color'])

        shoulder_y = body_rect.top() + body_rect.height() * 0.18
        left_shoulder = QPointF(body_rect.left() + body_rect.width() * 0.22, shoulder_y)
        right_shoulder = QPointF(body_rect.right() - body_rect.width() * 0.22, shoulder_y)

        if ch['shape'] == 'bow':
            p.drawLine(body_rect.left() + 22, body_rect.center().y() + 6, body_rect.left() + 6, body_rect.center().y() + 18 + sway)
            p.drawLine(body_rect.right() - 22, body_rect.center().y() + 6, body_rect.right() - 6, body_rect.center().y() + 18 - sway)
        elif ch['shape'] == 'dress':
            p.drawLine(left_shoulder.x(), left_shoulder.y(), left_shoulder.x() - 12, left_shoulder.y() + 18 + sway)
            p.drawLine(right_shoulder.x(), right_shoulder.y(), right_shoulder.x() + 12, right_shoulder.y() + 18 - sway)
        elif ch['shape'] == 'overalls':
            p.drawLine(body_rect.left() + 18, body_rect.top() + 68, body_rect.left() + 4, body_rect.top() + 98 + sway)
            p.drawLine(body_rect.right() - 18, body_rect.top() + 68, body_rect.right() - 4, body_rect.top() + 98 - sway)
        elif ch['shape'] == 'beret':
            p.drawLine(body_rect.left() + 28, body_rect.bottom() - 12, body_rect.left() + 16, body_rect.bottom() + 8 + sway)
            p.drawLine(body_rect.right() - 28, body_rect.bottom() - 12, body_rect.right() - 16, body_rect.bottom() + 8 - sway)

    def _draw_clothing_details(self, p, ch, body_rect):
        p.setPen(QPen(QColor('#111111'), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

        if ch['shape'] == 'bow':
            p.drawArc(int(body_rect.center().x() - 18), int(body_rect.center().y() - 14), 36, 28, 0, 180 * 16)
            p.drawLine(body_rect.center().x(), body_rect.center().y() - 18, body_rect.center().x(), body_rect.center().y() + 18)
        elif ch['shape'] == 'dress':
            p.drawArc(int(body_rect.center().x() - 14), int(body_rect.top() + 16), 28, 16, 0, -180 * 16)
            p.drawLine(body_rect.center().x(), body_rect.top() + 34, body_rect.center().x(), body_rect.top() + 82)
            p.drawLine(body_rect.left() + 24, body_rect.top() + 70, body_rect.right() - 24, body_rect.top() + 70)
            p.drawLine(body_rect.left() + 26, body_rect.bottom() - 22, body_rect.right() - 26, body_rect.bottom() - 22)
        elif ch['shape'] == 'overalls':
            p.drawEllipse(QPointF(body_rect.center().x() - 18, body_rect.top() + 62), 3.2, 3.2)
            p.drawEllipse(QPointF(body_rect.center().x() + 18, body_rect.top() + 62), 3.2, 3.2)
            p.drawLine(body_rect.center().x(), body_rect.top() + 28, body_rect.center().x(), body_rect.bottom() - 18)
            p.drawLine(body_rect.center().x() - 2, body_rect.top() + 94, body_rect.center().x() - 2, body_rect.bottom() - 8)
            p.drawLine(body_rect.center().x() + 2, body_rect.top() + 94, body_rect.center().x() + 2, body_rect.bottom() - 8)
        elif ch['shape'] == 'beret':
            p.drawArc(int(body_rect.left() + 32), int(body_rect.center().y() + 6), 54, 18, 0, -180 * 16)
            p.drawEllipse(QPointF(body_rect.center().x() - 16, body_rect.top() + 30), 4.0, 4.0)

    def _draw_legs_and_shoes(self, p, ch, body_rect, idx):
        import math

        leg_top_y = body_rect.bottom() - 2
        leg_h = 30
        if ch['shape'] == 'mini_dress':
            leg_h = 26
        elif ch['shape'] == 'gown':
            leg_h = 22

        stride = math.sin(self._motion_phase * 1.8 + idx * 0.6) * 2.0
        left_x = body_rect.center().x() - body_rect.width() * 0.12
        right_x = body_rect.center().x() + body_rect.width() * 0.12

        p.setPen(QPen(QColor('#111111'), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(left_x, leg_top_y, left_x + stride, leg_top_y + leg_h)
        p.drawLine(right_x, leg_top_y, right_x - stride, leg_top_y + leg_h)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#FFD9C7'))
        p.drawEllipse(QPointF(left_x + stride, leg_top_y + leg_h - 6), 3.2, 3.2)
        p.drawEllipse(QPointF(right_x - stride, leg_top_y + leg_h - 6), 3.2, 3.2)

        if ch['shape'] == 'mini_dress':
            shoe_color = QColor('#FFF8FC')
        elif ch['shape'] == 'a_line':
            shoe_color = QColor('#F1EAFF')
        elif ch['shape'] == 'pinafore':
            shoe_color = QColor('#8A6230')
        else:
            shoe_color = QColor('#241F2D')

        p.setBrush(shoe_color)
        left_foot_x = left_x + stride
        right_foot_x = right_x - stride
        foot_y = leg_top_y + leg_h - 2
        p.drawRoundedRect(left_foot_x - 7, foot_y, 11, 6, 3, 3)
        p.drawRoundedRect(right_foot_x - 4, foot_y, 11, 6, 3, 3)

        if ch['shape'] in ('mini_dress', 'a_line', 'gown'):
            p.setPen(QPen(shoe_color, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(left_foot_x - 1, foot_y - 6, left_foot_x - 1, foot_y)
            p.drawLine(right_foot_x + 1, foot_y - 6, right_foot_x + 1, foot_y)

    def _draw_face(self, p, ch, body_rect, idx):
        import math

        eye_y = body_rect.top() + body_rect.height() * 0.34
        eye_gap = body_rect.width() * 0.22
        eye_r = 8.2

        if self.scene_state in ('email', 'password', 'peek'):
            eye_r = 9.4

        left_eye = QPointF(body_rect.center().x() - eye_gap / 2, eye_y)
        right_eye = QPointF(body_rect.center().x() + eye_gap / 2, eye_y)

        # 密码可见时：粉色短裙偷看，其余闭眼
        if self.scene_state == 'peek' and ch['name'] != 'mini_dress':
            self._draw_closed_eye(p, left_eye)
            self._draw_closed_eye(p, right_eye)
        else:
            squint = (self.scene_state == 'error')
            if squint:
                self._draw_squint_eye(p, left_eye)
                self._draw_squint_eye(p, right_eye)
            else:
                self._draw_open_eye(p, left_eye, eye_r)
                self._draw_open_eye(p, right_eye, eye_r)

                # 眼球跟随
                amp = ch.get('eye_amp', 6.0)
                if self.scene_state in ('email', 'password', 'peek'):
                    amp += 1.8
                pupil_offset = self._pupil_offset(left_eye, amp)
                self._draw_pupil(p, left_eye + pupil_offset)
                pupil_offset_r = self._pupil_offset(right_eye, amp)
                self._draw_pupil(p, right_eye + pupil_offset_r)

        # 嘴巴表情
        mouth_center = QPointF(body_rect.center().x(), body_rect.top() + body_rect.height() * 0.72)
        self._draw_mouth(p, ch, mouth_center, body_rect.width() * 0.24)

    def _pupil_offset(self, eye_center, amp):
        import math
        dx = self.look_target.x() - eye_center.x()
        dy = self.look_target.y() - eye_center.y()
        ang = math.atan2(dy, dx)
        dist = min(amp, math.hypot(dx, dy) / 18.0)
        return QPointF(math.cos(ang) * dist, math.sin(ang) * dist)

    def _draw_open_eye(self, p, c, r):
        p.setPen(QPen(QColor('#111111'), 1.9))
        p.setBrush(QColor('#FFFFFF'))
        p.drawEllipse(c, r, r)

    def _draw_pupil(self, p, c):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#111111'))
        p.drawEllipse(c, 2.8, 2.8)

    def _draw_closed_eye(self, p, c):
        p.setPen(QPen(QColor('#111111'), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c.x() - 10, c.y(), c.x() + 10, c.y())

    def _draw_squint_eye(self, p, c):
        p.setPen(QPen(QColor('#111111'), 2.8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c.x() - 9, c.y() + 1, c.x() + 9, c.y() - 1)

    def _draw_mouth(self, p, ch, center, width):
        p.setPen(QPen(QColor('#111111'), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)

        # 登录结果优先
        if self.scene_state == 'success':
            path = QPainterPath()
            path.moveTo(center.x() - width, center.y() - 1)
            path.quadTo(center.x(), center.y() + width * 0.7, center.x() + width, center.y() - 1)
            p.drawPath(path)
            return

        if self.scene_state == 'error':
            path = QPainterPath()
            path.moveTo(center.x() - width, center.y() + 3)
            path.quadTo(center.x(), center.y() - width * 0.6, center.x() + width, center.y() + 3)
            p.drawPath(path)
            return

        # 平时个性
        if ch['name'] == 'mini_dress':
            path = QPainterPath()
            path.moveTo(center.x() - width * 0.62, center.y())
            path.quadTo(center.x(), center.y() + width * 0.28, center.x() + width * 0.62, center.y())
            p.drawPath(path)
        elif ch['name'] == 'a_line':
            path = QPainterPath()
            path.moveTo(center.x() - width * 0.58, center.y())
            path.quadTo(center.x(), center.y() + width * 0.22, center.x() + width * 0.58, center.y())
            p.drawPath(path)
        elif ch['name'] == 'pinafore':
            path = QPainterPath()
            path.moveTo(center.x() - width * 0.46, center.y())
            path.quadTo(center.x() + width * 0.16, center.y() + width * 0.16, center.x() + width * 0.64, center.y() - 1)
            p.drawPath(path)
        else:
            p.drawLine(center.x() - width * 0.52, center.y(), center.x() + width * 0.52, center.y())


class LoginWindow(QWidget):
    """
    登录窗口。
    左右分栏布局：左侧品牌展示，右侧登录/注册/找回密码表单。
    login_success 信号携带 dict，格式：
        {'type': 'user'|'supplier'|'admin', 'data': Row, 'is_admin': bool}
    """
    login_success = pyqtSignal(dict)  # 登录成功信号，AppController 监听

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.current_mode = 'password'
        self.init_ui()
        self.apply_apple_theme()
        self.init_sms_service()
    
    def init_sms_service(self):
        sms_service.template_id = "v3aDVjBz1VjJeX9M"
        self.use_test_code = False
    
    def apply_apple_theme(self):
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor('#FFFBFE'))
        palette.setColor(QPalette.WindowText, QColor('#1C1B1F'))
        palette.setColor(QPalette.Base, QColor('#FFFFFF'))
        palette.setColor(QPalette.AlternateBase, QColor('#F3EDF7'))
        palette.setColor(QPalette.ToolTipBase, QColor('#FFFFFF'))
        palette.setColor(QPalette.ToolTipText, QColor('#1C1B1F'))
        palette.setColor(QPalette.Text, QColor('#1C1B1F'))
        palette.setColor(QPalette.Button, QColor('#6750A4'))
        palette.setColor(QPalette.ButtonText, QColor('#FFFFFF'))
        palette.setColor(QPalette.BrightText, QColor('#B3261E'))
        palette.setColor(QPalette.Link, QColor('#6750A4'))
        palette.setColor(QPalette.Highlight, QColor('#6750A4'))
        palette.setColor(QPalette.HighlightedText, QColor('#FFFFFF'))
        self.setPalette(palette)
    
    def init_ui(self):
        self.setWindowTitle('兔线')
        self.setMinimumSize(1200, 1000)
        self.resize(1600, 1100)
        
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        left_panel = self.create_left_panel()
        main_layout.addWidget(left_panel, 1)
        
        right_panel = self.create_right_panel()
        main_layout.addWidget(right_panel, 1)
        
        self.setLayout(main_layout)
        self.setup_login_interactions()
    
    def create_left_panel(self):
        panel = QWidget()
        panel.setStyleSheet('background-color: #E8DEF8;')

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(0)

        self.cartoon_stage = CartoonStage(panel)
        layout.addWidget(self.cartoon_stage, 1)

        return panel
    
    def create_right_panel(self):
        panel = QWidget()
        panel.setStyleSheet('background-color: #FFFBFE;')

        outer = QVBoxLayout(panel)
        outer.setContentsMargins(42, 28, 42, 28)
        outer.setSpacing(0)
        outer.setAlignment(Qt.AlignCenter)

        self.login_card = QFrame()
        self.login_card.setMaximumWidth(560)
        self.login_card.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: none;
                border-radius: 28px;
            }
        """)

        card_layout = QVBoxLayout(self.login_card)
        card_layout.setContentsMargins(28, 24, 28, 24)
        card_layout.setSpacing(16)

        self.stacked_widget = QStackedWidget()

        self.login_page = self.create_login_page()
        self.register_page = self.create_register_page()
        self.forgot_page = self.create_forgot_page()

        self.stacked_widget.addWidget(self.login_page)
        self.stacked_widget.addWidget(self.register_page)
        self.stacked_widget.addWidget(self.forgot_page)

        card_layout.addWidget(self.stacked_widget)

        row = QHBoxLayout()
        row.setContentsMargins(2, 2, 2, 0)
        row.setSpacing(14)
        row.setAlignment(Qt.AlignCenter)

        self.login_tab_btn = TabButton('登录')
        self.login_tab_btn.setMinimumWidth(104)
        self.login_tab_btn.setChecked(True)
        self.login_tab_btn.clicked.connect(lambda: self.switch_top_tab('login'))
        row.addWidget(self.login_tab_btn)

        self.register_tab_btn = TabButton('注册')
        self.register_tab_btn.setMinimumWidth(104)
        self.register_tab_btn.clicked.connect(lambda: self.switch_top_tab('register'))
        row.addWidget(self.register_tab_btn)

        self.forgot_tab_btn = TabButton('找回密码')
        self.forgot_tab_btn.setMinimumWidth(104)
        self.forgot_tab_btn.clicked.connect(lambda: self.switch_top_tab('forgot'))
        row.addWidget(self.forgot_tab_btn)

        card_layout.addLayout(row)

        outer.addWidget(self.login_card, 0, Qt.AlignCenter)

        return panel
    
    def create_login_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        
        login_mode_tabs = QWidget()
        mode_layout = QHBoxLayout()
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(8)
        mode_layout.setAlignment(Qt.AlignCenter)
        
        self.password_login_btn = TabButton('密码登录')
        self.password_login_btn.setMinimumWidth(132)
        self.password_login_btn.setChecked(True)
        self.password_login_btn.clicked.connect(lambda: self.switch_login_mode('password'))
        mode_layout.addWidget(self.password_login_btn)
        
        self.sms_login_btn = TabButton('验证码登录')
        self.sms_login_btn.setMinimumWidth(132)
        self.sms_login_btn.clicked.connect(lambda: self.switch_login_mode('sms'))
        mode_layout.addWidget(self.sms_login_btn)

        login_mode_tabs.setLayout(mode_layout)
        layout.addWidget(login_mode_tabs)
        
        self.login_stacked = QStackedWidget()
        self.password_login_page = self.create_password_login_page()
        self.sms_login_page = self.create_sms_login_page()
        self.login_stacked.addWidget(self.password_login_page)
        self.login_stacked.addWidget(self.sms_login_page)
        layout.addWidget(self.login_stacked)
        
        layout.addStretch()
        
        page.setLayout(layout)
        return page
    
    def create_password_login_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        username_label = QLabel('用户名 / 手机号')
        username_label.setFont(QFont('Roboto', 13, QFont.Medium))
        username_label.setStyleSheet('color: #49454F;')
        layout.addWidget(username_label)

        self.pwd_login_username = AppleInput('请输入用户名或手机号')
        layout.addWidget(self.pwd_login_username)

        password_label = QLabel('密码')
        password_label.setFont(QFont('Roboto', 13, QFont.Medium))
        password_label.setStyleSheet('color: #49454F;')
        layout.addWidget(password_label)

        password_row = QHBoxLayout()
        password_row.setContentsMargins(0, 0, 0, 0)
        password_row.setSpacing(10)

        self.pwd_login_password = AppleInput('请输入密码')
        self.pwd_login_password.setEchoMode(QLineEdit.Password)
        password_row.addWidget(self.pwd_login_password, 1)

        self.pwd_toggle_btn = QPushButton('👁')
        self.pwd_toggle_btn.setCheckable(True)
        self.pwd_toggle_btn.setFixedSize(44, 44)
        self.pwd_toggle_btn.setStyleSheet("""
            QPushButton {
                background-color: #F3EDF7;
                border: 1px solid rgba(121,116,126,0.36);
                border-radius: 22px;
                font-size: 16px;
            }
            QPushButton:hover { background-color: #E8DEF8; }
        """)
        self.pwd_toggle_btn.clicked.connect(self.toggle_password_login_visibility)
        password_row.addWidget(self.pwd_toggle_btn)
        layout.addLayout(password_row)

        captcha_label = QLabel('验证码')
        captcha_label.setFont(QFont('Roboto', 13, QFont.Medium))
        captcha_label.setStyleSheet('color: #49454F;')
        layout.addWidget(captcha_label)

        captcha_layout = QHBoxLayout()
        captcha_layout.setContentsMargins(0, 0, 0, 0)
        captcha_layout.setSpacing(10)

        self.pwd_login_captcha_input = AppleInput('请输入验证码')
        self.pwd_login_captcha_input.setMaxLength(4)
        captcha_layout.addWidget(self.pwd_login_captcha_input, 1)

        self.pwd_login_captcha = CaptchaWidget()
        captcha_layout.addWidget(self.pwd_login_captcha)
        layout.addLayout(captcha_layout)

        layout.addSpacing(8)

        self.pwd_login_btn = AppleButton('登 录', '#6750A4')
        self.pwd_login_btn.clicked.connect(self.handle_password_login)
        layout.addWidget(self.pwd_login_btn)

        debug_btn_row = QHBoxLayout()
        debug_btn_row.setContentsMargins(0, 4, 0, 0)
        debug_btn_row.setSpacing(10)

        self.quick_test_btn = QPushButton('快捷测试登录')
        self.quick_test_btn.setFixedSize(160, 42)
        self.quick_test_btn.setFont(QFont('Roboto', 12, QFont.Medium))
        self.quick_test_btn.setStyleSheet("""
            QPushButton {
                background-color: #EEE7F7;
                color: #433960;
                border: none;
                border-radius: 12px;
                padding: 0 14px;
            }
            QPushButton:hover { background-color: #E2D8F3; }
            QPushButton:pressed { background-color: #D8CBEF; }
        """)
        self.quick_test_btn.clicked.connect(self.quick_test_login)
        debug_btn_row.addWidget(self.quick_test_btn)

        self.admin_quick_btn = QPushButton('管理员测试')
        self.admin_quick_btn.setFixedSize(160, 42)
        self.admin_quick_btn.setFont(QFont('Roboto', 12, QFont.Medium))
        self.admin_quick_btn.setStyleSheet("""
            QPushButton {
                background-color: #F3E6E6;
                color: #6A2F2F;
                border: none;
                border-radius: 12px;
                padding: 0 14px;
            }
            QPushButton:hover { background-color: #EED7D7; }
            QPushButton:pressed { background-color: #E5C9C9; }
        """)
        self.admin_quick_btn.clicked.connect(self.admin_quick_login)
        debug_btn_row.addWidget(self.admin_quick_btn)

        layout.addLayout(debug_btn_row)

        page.setLayout(layout)
        return page
    
    def create_sms_login_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        
        phone_label = QLabel('手机号')
        phone_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        phone_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(phone_label)
        
        self.sms_login_phone = AppleInput('请输入手机号')
        layout.addWidget(self.sms_login_phone)
        
        code_label = QLabel('验证码')
        code_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        code_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(code_label)
        
        code_layout = QHBoxLayout()
        code_layout.setContentsMargins(0, 0, 0, 0)
        code_layout.setSpacing(12)
        
        self.sms_login_code = AppleInput('请输入验证码')
        self.sms_login_code.setMaxLength(6)
        code_layout.addWidget(self.sms_login_code, 1)
        
        self.sms_login_send_btn = QPushButton('获取验证码')
        self.sms_login_send_btn.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        self.sms_login_send_btn.setFixedSize(132, 60)
        self.sms_login_send_btn.setStyleSheet("""
            QPushButton {
                background-color: #007AFF;
                color: white;
                border-radius: 14px;
                border: none;
            }
            QPushButton:hover {
                background-color: #0056CC;
            }
            QPushButton:pressed {
                background-color: #004099;
            }
            QPushButton:disabled {
                background-color: #C7C7CC;
                color: white;
            }
        """)
        self.sms_login_send_btn.clicked.connect(lambda: self.send_sms_code('login'))
        code_layout.addWidget(self.sms_login_send_btn)
        
        layout.addLayout(code_layout)
        
        layout.addSpacing(32)
        
        self.sms_login_btn = AppleButton('登 录')
        self.sms_login_btn.clicked.connect(self.handle_sms_login)
        layout.addWidget(self.sms_login_btn)
        
        page.setLayout(layout)
        return page
    
    def create_register_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        
        role_label = QLabel('选择身份')
        role_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        role_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(role_label)
        
        role_container = QWidget()
        role_layout = QHBoxLayout()
        role_layout.setContentsMargins(0, 0, 0, 0)
        role_layout.setSpacing(40)
        
        self.role_group = QButtonGroup()
        
        self.role_designer = CircularRadioButton('服装设计师')
        self.role_designer.setChecked(True)
        self.role_group.addButton(self.role_designer)
        role_layout.addWidget(self.role_designer)
        
        self.role_supplier = CircularRadioButton('面料供应商')
        self.role_group.addButton(self.role_supplier)
        role_layout.addWidget(self.role_supplier)
        
        role_layout.addStretch()
        role_container.setLayout(role_layout)
        layout.addWidget(role_container)
        
        layout.addSpacing(8)
        
        username_label = QLabel('用户名')
        username_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        username_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(username_label)
        
        self.register_username = AppleInput('请输入用户名')
        layout.addWidget(self.register_username)
        
        phone_label = QLabel('手机号')
        phone_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        phone_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(phone_label)
        
        self.register_phone = AppleInput('请输入手机号')
        layout.addWidget(self.register_phone)
        
        email_label = QLabel('邮箱')
        email_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        email_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(email_label)
        
        self.register_email = AppleInput('请输入邮箱')
        layout.addWidget(self.register_email)
        
        password_label = QLabel('密码')
        password_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        password_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(password_label)
        
        password_row_layout = QHBoxLayout()
        password_row_layout.setContentsMargins(0, 0, 0, 0)
        password_row_layout.setSpacing(12)
        
        self.register_password = AppleInput('请输入密码（至少8位，包含大小写字母+数字）')
        self.register_password.setEchoMode(QLineEdit.Password)
        password_row_layout.addWidget(self.register_password, 1)
        
        self.toggle_password_btn = QPushButton('👁️')
        self.toggle_password_btn.setFont(QFont('.AppleSystemUIFont', 20))
        self.toggle_password_btn.setFixedSize(56, 56)
        self.toggle_password_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
            }
            QPushButton:hover {
                background-color: #E5E5EA;
                border-radius: 14px;
            }
        """)
        self.toggle_password_btn.setCheckable(True)
        self.toggle_password_btn.clicked.connect(self.toggle_register_password_visibility)
        password_row_layout.addWidget(self.toggle_password_btn)
        
        layout.addLayout(password_row_layout)
        
        self.password_hint_label = QLabel('')
        self.password_hint_label.setFont(QFont('.AppleSystemUIFont', 14))
        layout.addWidget(self.password_hint_label)
        
        confirm_label = QLabel('确认密码')
        confirm_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        confirm_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(confirm_label)
        
        confirm_row_layout = QHBoxLayout()
        confirm_row_layout.setContentsMargins(0, 0, 0, 0)
        confirm_row_layout.setSpacing(12)
        
        self.register_confirm = AppleInput('请确认密码')
        self.register_confirm.setEchoMode(QLineEdit.Password)
        confirm_row_layout.addWidget(self.register_confirm, 1)
        
        self.toggle_confirm_btn = QPushButton('👁️')
        self.toggle_confirm_btn.setFont(QFont('.AppleSystemUIFont', 20))
        self.toggle_confirm_btn.setFixedSize(56, 56)
        self.toggle_confirm_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
            }
            QPushButton:hover {
                background-color: #E5E5EA;
                border-radius: 14px;
            }
        """)
        self.toggle_confirm_btn.setCheckable(True)
        self.toggle_confirm_btn.clicked.connect(self.toggle_register_confirm_visibility)
        confirm_row_layout.addWidget(self.toggle_confirm_btn)
        
        layout.addLayout(confirm_row_layout)
        
        self.confirm_hint_label = QLabel('')
        self.confirm_hint_label.setFont(QFont('.AppleSystemUIFont', 14))
        layout.addWidget(self.confirm_hint_label)
        
        self.register_password.textChanged.connect(self.check_password_strength)
        self.register_confirm.textChanged.connect(self.check_password_match)
        
        code_label = QLabel('验证码')
        code_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        code_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(code_label)
        
        code_layout = QHBoxLayout()
        code_layout.setContentsMargins(0, 0, 0, 0)
        code_layout.setSpacing(12)
        
        self.register_code_input = AppleInput('请输入验证码')
        self.register_code_input.setMaxLength(6)
        code_layout.addWidget(self.register_code_input, 1)
        
        self.register_send_btn = QPushButton('获取验证码')
        self.register_send_btn.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        self.register_send_btn.setFixedSize(132, 60)
        self.register_send_btn.setStyleSheet("""
            QPushButton {
                background-color: #007AFF;
                color: white;
                border-radius: 14px;
                border: none;
            }
            QPushButton:hover {
                background-color: #0056CC;
            }
            QPushButton:pressed {
                background-color: #004099;
            }
            QPushButton:disabled {
                background-color: #C7C7CC;
                color: white;
            }
        """)
        self.register_send_btn.clicked.connect(lambda: self.send_sms_code('register'))
        code_layout.addWidget(self.register_send_btn)
        
        layout.addLayout(code_layout)
        
        layout.addSpacing(32)
        
        self.register_btn = AppleButton('注 册', '#34C759')
        self.register_btn.clicked.connect(self.handle_register)
        layout.addWidget(self.register_btn)
        
        page.setLayout(layout)
        return page
    
    def create_forgot_page(self):
        page = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        
        role_label = QLabel('选择账号类型')
        role_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        role_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(role_label)
        
        role_container = QWidget()
        role_layout = QHBoxLayout()
        role_layout.setContentsMargins(0, 0, 0, 0)
        role_layout.setSpacing(40)
        
        self.forgot_role_group = QButtonGroup()
        
        self.forgot_role_designer = CircularRadioButton('服装设计师')
        self.forgot_role_designer.setChecked(True)
        self.forgot_role_group.addButton(self.forgot_role_designer)
        role_layout.addWidget(self.forgot_role_designer)
        
        self.forgot_role_supplier = CircularRadioButton('面料供应商')
        self.forgot_role_group.addButton(self.forgot_role_supplier)
        role_layout.addWidget(self.forgot_role_supplier)
        
        role_layout.addStretch()
        role_container.setLayout(role_layout)
        layout.addWidget(role_container)
        
        layout.addSpacing(8)
        
        phone_label = QLabel('手机号')
        phone_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        phone_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(phone_label)
        
        self.forgot_phone = AppleInput('请输入手机号')
        layout.addWidget(self.forgot_phone)
        
        code_label = QLabel('验证码')
        code_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        code_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(code_label)
        
        code_layout = QHBoxLayout()
        code_layout.setContentsMargins(0, 0, 0, 0)
        code_layout.setSpacing(12)
        
        self.forgot_code_input = AppleInput('请输入验证码')
        self.forgot_code_input.setMaxLength(6)
        code_layout.addWidget(self.forgot_code_input, 1)
        
        self.forgot_send_btn = QPushButton('获取验证码')
        self.forgot_send_btn.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        self.forgot_send_btn.setFixedSize(132, 60)
        self.forgot_send_btn.setStyleSheet("""
            QPushButton {
                background-color: #007AFF;
                color: white;
                border-radius: 14px;
                border: none;
            }
            QPushButton:hover {
                background-color: #0056CC;
            }
            QPushButton:pressed {
                background-color: #004099;
            }
            QPushButton:disabled {
                background-color: #C7C7CC;
                color: white;
            }
        """)
        self.forgot_send_btn.clicked.connect(lambda: self.send_sms_code('forgot'))
        code_layout.addWidget(self.forgot_send_btn)
        
        layout.addLayout(code_layout)
        
        password_label = QLabel('新密码')
        password_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        password_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(password_label)
        
        forgot_password_row_layout = QHBoxLayout()
        forgot_password_row_layout.setContentsMargins(0, 0, 0, 0)
        forgot_password_row_layout.setSpacing(12)
        
        self.forgot_password = AppleInput('请输入新密码（至少8位，包含大小写字母+数字）')
        self.forgot_password.setEchoMode(QLineEdit.Password)
        forgot_password_row_layout.addWidget(self.forgot_password, 1)
        
        self.toggle_forgot_password_btn = QPushButton('👁️')
        self.toggle_forgot_password_btn.setFont(QFont('.AppleSystemUIFont', 20))
        self.toggle_forgot_password_btn.setFixedSize(56, 56)
        self.toggle_forgot_password_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
            }
            QPushButton:hover {
                background-color: #E5E5EA;
                border-radius: 14px;
            }
        """)
        self.toggle_forgot_password_btn.setCheckable(True)
        self.toggle_forgot_password_btn.clicked.connect(self.toggle_forgot_password_visibility)
        forgot_password_row_layout.addWidget(self.toggle_forgot_password_btn)
        
        layout.addLayout(forgot_password_row_layout)
        
        self.forgot_password_hint_label = QLabel('')
        self.forgot_password_hint_label.setFont(QFont('.AppleSystemUIFont', 14))
        layout.addWidget(self.forgot_password_hint_label)
        
        confirm_label = QLabel('确认密码')
        confirm_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        confirm_label.setStyleSheet('color: #1D1D1F;')
        layout.addWidget(confirm_label)
        
        forgot_confirm_row_layout = QHBoxLayout()
        forgot_confirm_row_layout.setContentsMargins(0, 0, 0, 0)
        forgot_confirm_row_layout.setSpacing(12)
        
        self.forgot_confirm = AppleInput('请确认新密码')
        self.forgot_confirm.setEchoMode(QLineEdit.Password)
        forgot_confirm_row_layout.addWidget(self.forgot_confirm, 1)
        
        self.toggle_forgot_confirm_btn = QPushButton('👁️')
        self.toggle_forgot_confirm_btn.setFont(QFont('.AppleSystemUIFont', 20))
        self.toggle_forgot_confirm_btn.setFixedSize(56, 56)
        self.toggle_forgot_confirm_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
            }
            QPushButton:hover {
                background-color: #E5E5EA;
                border-radius: 14px;
            }
        """)
        self.toggle_forgot_confirm_btn.setCheckable(True)
        self.toggle_forgot_confirm_btn.clicked.connect(self.toggle_forgot_confirm_visibility)
        forgot_confirm_row_layout.addWidget(self.toggle_forgot_confirm_btn)
        
        layout.addLayout(forgot_confirm_row_layout)
        
        self.forgot_confirm_hint_label = QLabel('')
        self.forgot_confirm_hint_label.setFont(QFont('.AppleSystemUIFont', 14))
        layout.addWidget(self.forgot_confirm_hint_label)
        
        self.forgot_password.textChanged.connect(self.check_forgot_password_strength)
        self.forgot_confirm.textChanged.connect(self.check_forgot_password_match)
        
        layout.addSpacing(32)
        
        self.forgot_btn = AppleButton('重置密码', '#FF9500')
        self.forgot_btn.clicked.connect(self.handle_forgot_password)
        layout.addWidget(self.forgot_btn)
        
        page.setLayout(layout)
        return page
    
    def setup_login_interactions(self):
        """绑定登录页输入交互到左侧卡通角色舞台"""
        if not hasattr(self, 'cartoon_stage'):
            return

        self.cartoon_stage.set_targets(self.pwd_login_username, self.pwd_login_password)

        self.pwd_login_username.focused.connect(lambda: self.cartoon_stage.set_scene_state('email'))
        self.pwd_login_username.blurred.connect(self._restore_stage_idle)

        self.pwd_login_password.focused.connect(lambda: self.cartoon_stage.set_scene_state('password'))
        self.pwd_login_password.blurred.connect(self._restore_stage_idle)

    def _restore_stage_idle(self):
        if not hasattr(self, 'cartoon_stage'):
            return
        if self.pwd_login_password.hasFocus():
            self.cartoon_stage.set_scene_state('password')
        elif self.pwd_login_username.hasFocus():
            self.cartoon_stage.set_scene_state('email')
        else:
            self.cartoon_stage.set_scene_state('idle')

    def toggle_password_login_visibility(self, checked):
        if checked:
            self.pwd_login_password.setEchoMode(QLineEdit.Normal)
            self.pwd_toggle_btn.setText('🙈')
            if hasattr(self, 'cartoon_stage'):
                self.cartoon_stage.set_scene_state('peek')
        else:
            self.pwd_login_password.setEchoMode(QLineEdit.Password)
            self.pwd_toggle_btn.setText('👁')
            self._restore_stage_idle()

    def switch_top_tab(self, tab):
        if tab == 'login':
            self.login_tab_btn.setChecked(True)
            self.register_tab_btn.setChecked(False)
            self.forgot_tab_btn.setChecked(False)
            self.stacked_widget.setCurrentIndex(0)
        elif tab == 'register':
            self.login_tab_btn.setChecked(False)
            self.register_tab_btn.setChecked(True)
            self.forgot_tab_btn.setChecked(False)
            self.stacked_widget.setCurrentIndex(1)
        else:
            self.login_tab_btn.setChecked(False)
            self.register_tab_btn.setChecked(False)
            self.forgot_tab_btn.setChecked(True)
            self.stacked_widget.setCurrentIndex(2)

        if hasattr(self, 'cartoon_stage'):
            self.cartoon_stage.set_scene_state('idle')

    def switch_login_mode(self, mode):
        self.current_mode = mode
        if mode == 'password':
            self.password_login_btn.setChecked(True)
            self.sms_login_btn.setChecked(False)
            self.login_stacked.setCurrentIndex(0)
        else:
            self.password_login_btn.setChecked(False)
            self.sms_login_btn.setChecked(True)
            self.login_stacked.setCurrentIndex(1)
    
    def is_valid_phone(self, phone):
        return re.match(r'^1[3-9]\d{9}$', phone) is not None
    
    def send_sms_code(self, scene):
        if scene == 'login':
            phone = self.sms_login_phone.text().strip()
            btn = self.sms_login_send_btn
        elif scene == 'register':
            phone = self.register_phone.text().strip()
            btn = self.register_send_btn
        else:
            phone = self.forgot_phone.text().strip()
            btn = self.forgot_send_btn
        
        if not phone:
            QMessageBox.warning(self, '提示', '请输入手机号')
            return
        
        if not self.is_valid_phone(phone):
            QMessageBox.warning(self, '提示', '请输入正确的手机号')
            return
        
        if self.use_test_code:
            success, code = sms_service.send_test_code(phone)
            QMessageBox.information(self, '提示', f'测试验证码已发送：{code}')
        else:
            self.set_controls_enabled(scene, False)
            btn.setText('发送中...')
            btn.setEnabled(False)
            
            def complete_send():
                btn.setEnabled(True)
                self.set_controls_enabled(scene, True)
                success, msg = sms_service.send_verification_code(phone)
                if success:
                    QMessageBox.information(self, '成功', '验证码已发送，请注意查收')
                else:
                    QMessageBox.warning(self, '失败', f'发送失败：{msg}')
                
                self.start_countdown(btn)
            
            QTimer.singleShot(500, complete_send)
            return
        
        self.start_countdown(btn)
    
    def start_countdown(self, btn):
        self.countdown = 60
        btn.setEnabled(False)
        
        def update_countdown():
            self.countdown -= 1
            if self.countdown > 0:
                btn.setText(f'{self.countdown}s')
            else:
                btn.setText('获取验证码')
                btn.setEnabled(True)
                self.countdown_timer.stop()
        
        self.countdown_timer = QTimer()
        self.countdown_timer.timeout.connect(update_countdown)
        self.countdown_timer.start(1000)
    
    def set_controls_enabled(self, scene, enabled):
        if scene == 'login':
            self.sms_login_phone.setEnabled(enabled)
            self.sms_login_code.setEnabled(enabled)
            self.sms_login_btn.setEnabled(enabled)
        elif scene == 'register':
            self.role_designer.setEnabled(enabled)
            self.role_supplier.setEnabled(enabled)
            self.register_username.setEnabled(enabled)
            self.register_phone.setEnabled(enabled)
            self.register_email.setEnabled(enabled)
            self.register_password.setEnabled(enabled)
            self.register_confirm.setEnabled(enabled)
            self.register_code_input.setEnabled(enabled)
            self.register_btn.setEnabled(enabled)
        else:
            self.forgot_role_designer.setEnabled(enabled)
            self.forgot_role_supplier.setEnabled(enabled)
            self.forgot_phone.setEnabled(enabled)
            self.forgot_code_input.setEnabled(enabled)
            self.forgot_password.setEnabled(enabled)
            self.forgot_confirm.setEnabled(enabled)
            self.forgot_btn.setEnabled(enabled)
    
    def handle_password_login(self):
        username = self.pwd_login_username.text().strip()
        password = self.pwd_login_password.text().strip()
        captcha_input = self.pwd_login_captcha_input.text().strip()
        
        if not username or not password or not captcha_input:
            if hasattr(self, 'cartoon_stage'):
                self.cartoon_stage.set_login_outcome(False)
            QMessageBox.warning(self, '提示', '请填写所有信息')
            return
        
        if not self.pwd_login_captcha.verify(captcha_input):
            if hasattr(self, 'cartoon_stage'):
                self.cartoon_stage.set_login_outcome(False)
            QMessageBox.warning(self, '提示', '验证码错误')
            self.pwd_login_captcha.refresh_captcha()
            self.pwd_login_captcha_input.clear()
            return
        
        self.pwd_login_btn.show_loading('登录中...')
        if hasattr(self, 'cartoon_stage'):
            self.cartoon_stage.set_scene_state('password')
        
        QTimer.singleShot(800, lambda: self.complete_password_login(username, password))
    
    def complete_password_login(self, username, password):
        self.pwd_login_btn.hide_loading()
        
        if username == 'admin' and password == 'admin123':
            if hasattr(self, 'cartoon_stage'):
                self.cartoon_stage.set_login_outcome(True)
            self.login_success.emit({'type': 'admin', 'data': {'username': 'admin'}})
            return
        
        user = self.db.get_user_by_username(username)
        if not user and self.is_valid_phone(username):
            user = self.db.get_user_by_phone(username)
        
        supplier = None
        if not user:
            supplier = self.db.get_supplier_by_username(username)
            if not supplier and self.is_valid_phone(username):
                supplier = self.db.get_supplier_by_phone(username)
        
        if user:
            if self.db.verify_password(password, user['password_hash']):
                if not user['is_active']:
                    if hasattr(self, 'cartoon_stage'):
                        self.cartoon_stage.set_login_outcome(False)
                    QMessageBox.warning(self, '提示', '账号已被禁用，请联系管理员')
                    return
                if hasattr(self, 'cartoon_stage'):
                    self.cartoon_stage.set_login_outcome(True)
                self.login_success.emit({'type': 'user', 'data': user})
            else:
                if hasattr(self, 'cartoon_stage'):
                    self.cartoon_stage.set_login_outcome(False)
                QMessageBox.warning(self, '提示', '密码错误')
        elif supplier:
            if self.db.verify_password(password, supplier['password_hash']):
                if not supplier['is_approved']:
                    if hasattr(self, 'cartoon_stage'):
                        self.cartoon_stage.set_login_outcome(False)
                    QMessageBox.warning(self, '提示', '账号正在审核中，请联系管理员')
                    return
                if hasattr(self, 'cartoon_stage'):
                    self.cartoon_stage.set_login_outcome(True)
                self.login_success.emit({'type': 'supplier', 'data': supplier})
            else:
                if hasattr(self, 'cartoon_stage'):
                    self.cartoon_stage.set_login_outcome(False)
                QMessageBox.warning(self, '提示', '密码错误')
        else:
            if hasattr(self, 'cartoon_stage'):
                self.cartoon_stage.set_login_outcome(False)
            QMessageBox.warning(self, '提示', '用户不存在')
    
    def handle_sms_login(self):
        phone = self.sms_login_phone.text().strip()
        code = self.sms_login_code.text().strip()
        
        if not phone or not code:
            QMessageBox.warning(self, '提示', '请填写所有信息')
            return
        
        if not sms_service.verify_code(phone, code):
            QMessageBox.warning(self, '提示', '验证码错误或已过期')
            return
        
        self.sms_login_btn.show_loading('登录中...')
        
        QTimer.singleShot(800, lambda: self.complete_sms_login(phone))
    
    def complete_sms_login(self, phone):
        self.sms_login_btn.hide_loading()
        
        user = self.db.get_user_by_phone(phone)
        supplier = self.db.get_supplier_by_phone(phone)
        
        if user:
            if not user['is_active']:
                QMessageBox.warning(self, '提示', '账号已被禁用，请联系管理员')
                return
            self.login_success.emit({'type': 'user', 'data': user})
        elif supplier:
            if not supplier['is_approved']:
                QMessageBox.warning(self, '提示', '账号正在审核中，请联系管理员')
                return
            self.login_success.emit({'type': 'supplier', 'data': supplier})
        else:
            QMessageBox.warning(self, '提示', '该手机号未注册，请先注册')
    
    def is_strong_password(self, password):
        if len(password) < 8:
            return False
        has_upper = any(c.isupper() for c in password)
        has_lower = any(c.islower() for c in password)
        has_digit = any(c.isdigit() for c in password)
        return has_upper and has_lower and has_digit
    
    def check_password_strength(self):
        password = self.register_password.text()
        
        if not password:
            self.password_hint_label.setText('')
            return
        
        if len(password) < 8:
            self.password_hint_label.setText('❌ 密码长度不足8位')
            self.password_hint_label.setStyleSheet('color: #FF3B30;')
            return
        
        has_upper = any(c.isupper() for c in password)
        has_lower = any(c.islower() for c in password)
        has_digit = any(c.isdigit() for c in password)
        
        if has_upper and has_lower and has_digit:
            self.password_hint_label.setText('✅ 密码强度符合要求')
            self.password_hint_label.setStyleSheet('color: #34C759;')
        else:
            missing = []
            if not has_upper:
                missing.append('大写字母')
            if not has_lower:
                missing.append('小写字母')
            if not has_digit:
                missing.append('数字')
            self.password_hint_label.setText(f'❌ 缺少: {", ".join(missing)}')
            self.password_hint_label.setStyleSheet('color: #FF3B30;')
    
    def check_password_match(self):
        password = self.register_password.text()
        confirm = self.register_confirm.text()
        
        if not confirm:
            self.confirm_hint_label.setText('')
            return
        
        if password == confirm:
            self.confirm_hint_label.setText('✅ 两次密码一致')
            self.confirm_hint_label.setStyleSheet('color: #34C759;')
        else:
            self.confirm_hint_label.setText('❌ 两次密码不一致')
            self.confirm_hint_label.setStyleSheet('color: #FF3B30;')
    
    def check_forgot_password_strength(self):
        password = self.forgot_password.text()
        
        if not password:
            self.forgot_password_hint_label.setText('')
            return
        
        if len(password) < 8:
            self.forgot_password_hint_label.setText('❌ 密码长度不足8位')
            self.forgot_password_hint_label.setStyleSheet('color: #FF3B30;')
            return
        
        has_upper = any(c.isupper() for c in password)
        has_lower = any(c.islower() for c in password)
        has_digit = any(c.isdigit() for c in password)
        
        if has_upper and has_lower and has_digit:
            self.forgot_password_hint_label.setText('✅ 密码强度符合要求')
            self.forgot_password_hint_label.setStyleSheet('color: #34C759;')
        else:
            missing = []
            if not has_upper:
                missing.append('大写字母')
            if not has_lower:
                missing.append('小写字母')
            if not has_digit:
                missing.append('数字')
            self.forgot_password_hint_label.setText(f'❌ 缺少: {", ".join(missing)}')
            self.forgot_password_hint_label.setStyleSheet('color: #FF3B30;')
    
    def check_forgot_password_match(self):
        password = self.forgot_password.text()
        confirm = self.forgot_confirm.text()
        
        if not confirm:
            self.forgot_confirm_hint_label.setText('')
            return
        
        if password == confirm:
            self.forgot_confirm_hint_label.setText('✅ 两次密码一致')
            self.forgot_confirm_hint_label.setStyleSheet('color: #34C759;')
        else:
            self.forgot_confirm_hint_label.setText('❌ 两次密码不一致')
            self.forgot_confirm_hint_label.setStyleSheet('color: #FF3B30;')
    
    def toggle_register_password_visibility(self, checked):
        if checked:
            self.register_password.setEchoMode(QLineEdit.Normal)
            self.toggle_password_btn.setText('🙈')
        else:
            self.register_password.setEchoMode(QLineEdit.Password)
            self.toggle_password_btn.setText('👁️')
    
    def toggle_register_confirm_visibility(self, checked):
        if checked:
            self.register_confirm.setEchoMode(QLineEdit.Normal)
            self.toggle_confirm_btn.setText('🙈')
        else:
            self.register_confirm.setEchoMode(QLineEdit.Password)
            self.toggle_confirm_btn.setText('👁️')
    
    def toggle_forgot_password_visibility(self, checked):
        if checked:
            self.forgot_password.setEchoMode(QLineEdit.Normal)
            self.toggle_forgot_password_btn.setText('🙈')
        else:
            self.forgot_password.setEchoMode(QLineEdit.Password)
            self.toggle_forgot_password_btn.setText('👁️')
    
    def toggle_forgot_confirm_visibility(self, checked):
        if checked:
            self.forgot_confirm.setEchoMode(QLineEdit.Normal)
            self.toggle_forgot_confirm_btn.setText('🙈')
        else:
            self.forgot_confirm.setEchoMode(QLineEdit.Password)
            self.toggle_forgot_confirm_btn.setText('👁️')
    
    def handle_register(self):
        role = '服装设计师' if self.role_designer.isChecked() else '面料供应商'
        username = self.register_username.text().strip()
        phone = self.register_phone.text().strip()
        email = self.register_email.text().strip()
        password = self.register_password.text().strip()
        confirm = self.register_confirm.text().strip()
        code = self.register_code_input.text().strip()
        
        if not username or not phone or not email or not password or not confirm or not code:
            QMessageBox.warning(self, '提示', '请填写所有信息')
            return
        
        if not self.is_valid_phone(phone):
            QMessageBox.warning(self, '提示', '请输入正确的手机号')
            return
        
        if not self.is_strong_password(password):
            QMessageBox.warning(self, '提示', '密码必须至少8位，包含大写字母、小写字母和数字')
            return
        
        if password != confirm:
            QMessageBox.warning(self, '提示', '两次输入的密码不一致')
            return
        
        if role == '服装设计师':
            if self.db.get_user_by_username(username):
                QMessageBox.warning(self, '提示', '用户名已注册，请更换')
                return
            if self.db.get_user_by_email(email):
                QMessageBox.warning(self, '提示', '邮箱已注册，请更换')
                return
            if self.db.get_user_by_phone(phone):
                QMessageBox.warning(self, '提示', '手机号已注册，请更换')
                return
        else:
            if self.db.get_supplier_by_username(username):
                QMessageBox.warning(self, '提示', '用户名已注册，请更换')
                return
            if self.db.get_supplier_by_email(email):
                QMessageBox.warning(self, '提示', '邮箱已注册，请更换')
                return
            if self.db.get_supplier_by_phone(phone):
                QMessageBox.warning(self, '提示', '手机号已注册，请更换')
                return
        
        if not sms_service.verify_code(phone, code):
            QMessageBox.warning(self, '提示', '验证码错误或已过期')
            return
        
        self.register_btn.show_loading('注册中...')
        
        QTimer.singleShot(800, lambda: self.complete_register(role, username, phone, email, password))
    
    def complete_register(self, role, username, phone, email, password):
        self.register_btn.hide_loading()
        
        print(f"[DEBUG] 注册开始: role={role}, username={username}, phone={phone}, email={email}")
        
        if role == '服装设计师':
            print(f"[DEBUG] 检查用户名: {username}")
            if self.db.get_user_by_username(username):
                print(f"[DEBUG] 用户名已存在")
                QMessageBox.warning(self, '提示', '用户名已存在')
                return
            
            print(f"[DEBUG] 检查手机号: {phone}")
            if self.db.get_user_by_phone(phone):
                print(f"[DEBUG] 手机号已被注册")
                QMessageBox.warning(self, '提示', '手机号已被注册')
                return
            
            try:
                print(f"[DEBUG] 尝试创建用户")
                user_id = self.db.create_user_with_phone(username, email, phone, password)
                print(f"[DEBUG] 创建用户结果: {user_id}")
                if user_id:
                    QMessageBox.information(self, '成功', '注册成功！请登录')
                    self.switch_top_tab('login')
                else:
                    QMessageBox.warning(self, '提示', '注册失败，请重试')
            except Exception as e:
                print(f"[DEBUG] 创建用户异常: {str(e)}")
                import traceback
                traceback.print_exc()
                QMessageBox.warning(self, '错误', f'注册失败: {str(e)}')
        else:
            print(f"[DEBUG] 检查供应商用户名: {username}")
            if self.db.get_supplier_by_username(username):
                print(f"[DEBUG] 供应商用户名已存在")
                QMessageBox.warning(self, '提示', '用户名已存在')
                return
            
            print(f"[DEBUG] 检查供应商手机号: {phone}")
            if self.db.get_supplier_by_phone(phone):
                print(f"[DEBUG] 供应商手机号已被注册")
                QMessageBox.warning(self, '提示', '手机号已被注册')
                return
            
            try:
                print(f"[DEBUG] 尝试创建供应商")
                supplier_id = self.db.create_supplier_with_phone(username, email, phone, password, '', '', '')
                print(f"[DEBUG] 创建供应商结果: {supplier_id}")
                if supplier_id:
                    QMessageBox.information(self, '成功', '注册成功！请等待管理员审核后登录')
                    self.switch_top_tab('login')
                else:
                    QMessageBox.warning(self, '提示', '注册失败，请重试')
            except Exception as e:
                print(f"[DEBUG] 创建供应商异常: {str(e)}")
                import traceback
                traceback.print_exc()
                QMessageBox.warning(self, '错误', f'注册失败: {str(e)}')
    
    def handle_forgot_password(self):
        role = '服装设计师' if self.forgot_role_designer.isChecked() else '面料供应商'
        phone = self.forgot_phone.text().strip()
        code = self.forgot_code_input.text().strip()
        password = self.forgot_password.text().strip()
        confirm = self.forgot_confirm.text().strip()
        
        if not phone or not code or not password or not confirm:
            QMessageBox.warning(self, '提示', '请填写所有信息')
            return
        
        if not self.is_valid_phone(phone):
            QMessageBox.warning(self, '提示', '请输入正确的手机号')
            return
        
        if not self.is_strong_password(password):
            QMessageBox.warning(self, '提示', '密码必须至少8位，包含大写字母、小写字母和数字')
            return
        
        if password != confirm:
            QMessageBox.warning(self, '提示', '两次输入的密码不一致')
            return
        
        if not sms_service.verify_code(phone, code):
            QMessageBox.warning(self, '提示', '验证码错误或已过期')
            return
        
        self.forgot_btn.show_loading('重置中...')
        
        QTimer.singleShot(800, lambda: self.complete_forgot_password(role, phone, password))
    
    def complete_forgot_password(self, role, phone, password):
        self.forgot_btn.hide_loading()
        
        if role == '服装设计师':
            user = self.db.get_user_by_phone(phone)
            if not user:
                QMessageBox.warning(self, '提示', '该手机号未注册')
                return
            
            self.db.update_user_password(user['id'], password)
            QMessageBox.information(self, '成功', '密码重置成功！请登录')
            self.switch_top_tab('login')
        else:
            supplier = self.db.get_supplier_by_phone(phone)
            if not supplier:
                QMessageBox.warning(self, '提示', '该手机号未注册')
                return
            
            self.db.update_supplier_password(supplier['id'], password)
            QMessageBox.information(self, '成功', '密码重置成功！请登录')
            self.switch_top_tab('login')
    
    def quick_test_login(self):
        test_user = self.db.get_user_by_username('testuser')

        if not test_user:
            user_id = self.db.create_user('testuser', 'test@example.com', 'Testuser123')
            if user_id:
                test_user = self.db.get_user_by_id(user_id)
            else:
                # 兜底：若邮箱/用户名冲突，创建一个随机测试账号
                suffix = random.randint(1000, 9999)
                fallback_username = f'testuser_{suffix}'
                fallback_email = f'test_{suffix}@example.com'
                user_id = self.db.create_user(fallback_username, fallback_email, 'Testuser123')
                if user_id:
                    test_user = self.db.get_user_by_id(user_id)

        if not test_user:
            QMessageBox.warning(self, '提示', '创建测试账号失败，请稍后重试')
            return

        user_dict = dict(test_user)
        login_data = {
            'type': 'user',
            'data': user_dict,
            'is_admin': False
        }

        self.login_success.emit(login_data)
    
    def admin_quick_login(self):
        admin_user = self.db.get_user_by_username('admin')
        if not admin_user:
            user_id = self.db.create_user(
                'admin',
                'admin@example.com',
                'Admin123',
                is_admin=True
            )
            if user_id:
                admin_user = self.db.get_user_by_id(user_id)

        if not admin_user:
            QMessageBox.warning(self, '提示', '创建管理员测试账号失败，请稍后重试')
            return

        user_dict = dict(admin_user)
        is_admin = bool(user_dict.get('is_admin', False))
        login_data = {
            'type': 'user',
            'data': user_dict,
            'is_admin': is_admin
        }

        self.login_success.emit(login_data)
