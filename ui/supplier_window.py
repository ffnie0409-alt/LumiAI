# ============================================================
# ui/supplier_window.py — 供应商窗口
# 功能：
#   - 上传面料：填写面料编号、图片、克重、幅宽等信息，提交审核
#   - 我的面料：查看本供应商已上传的面料列表及审核状态
# 注意：
#   - 供应商账号需要管理员审核通过后才能登录
#   - 面料上传后也需管理员审核才能被用户看到
# ============================================================

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QStackedWidget, QScrollArea,
                             QFileDialog, QLineEdit, QListWidget, QMessageBox,
                             QFrame, QTextEdit, QComboBox, QInputDialog)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QColor, QPalette, QPixmap
import os
import sys
import webbrowser


class AppleSidebarButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        if sys.platform.startswith('win'):
            self.setFixedHeight(48)  # UI-004
            self.setFont(QFont('Microsoft YaHei', 12, QFont.Medium))
        else:
            self.setFixedHeight(48)
            self.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        self.setStyleSheet("""
            AppleSidebarButton {
                text-align: left;
                padding-left: 16px;
                border: none;
                border-radius: 8px;
                background-color: transparent;
                color: #1D1D1F;
            }
            AppleSidebarButton:hover {
                background-color: #E8DEF8;
            }
            AppleSidebarButton:checked {
                background-color: #6750A4;
                color: #FFFBFE;
            }
        """)


class AppleCard(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("""
            AppleCard {
                background-color: #FFFBFE;
                border-radius: 16px;
                border: 1px solid #E0D7EA;
            }
        """)


class AppleButton(QPushButton):
    def __init__(self, text, color="#6750A4", parent=None):
        super().__init__(text, parent)
        if sys.platform.startswith('win'):
            self.setFont(QFont('Microsoft YaHei', 13, QFont.Medium))
            self.setFixedHeight(48)  # UI-004
        else:
            self.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
            self.setFixedHeight(48)
        self.setStyleSheet(f"""
            AppleButton {{
                background-color: {color};
                color: #FFFBFE;
                border-radius: 10px;
                border: none;
            }}
            AppleButton:hover {{
                background-color: {self.darken_color(color)};
            }}
        """)
    
    def darken_color(self, color):
        if color == "#6750A4":
            return "#4F378B"
        elif color == "#34C759":
            return "#28A745"
        return color


class AppleInput(QLineEdit):
    def __init__(self, placeholder="", parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        if sys.platform.startswith('win'):
            self.setFont(QFont('Microsoft YaHei', 12))
            self.setFixedHeight(48)
        else:
            self.setFont(QFont('.AppleSystemUIFont', 13))
            self.setFixedHeight(48)  # UI-004
        self.setStyleSheet("""
            AppleInput {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 0 12px;
            }
            AppleInput:focus {
                border: 2px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)


class SupplierFeedbackContactDialog(QMessageBox):
    def __init__(self, parent=None, qr_path=''):
        super().__init__(parent)
        self.setWindowTitle('反馈建议')
        self.setIcon(QMessageBox.NoIcon)
        self.setStandardButtons(QMessageBox.Ok)
        self.button(QMessageBox.Ok).setText('我知道了')

        if qr_path and os.path.exists(qr_path):
            pix = QPixmap(qr_path)
            if not pix.isNull():
                self.setIconPixmap(pix.scaled(180, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        self.setText('Lumi AI 目前处于内测优化阶段')
        self.setInformativeText('我们正在持续打磨产品体验。如果你有功能诉求、使用建议或行业场景需求，欢迎扫码联系，我们会优先评估并快速迭代。\n\n微信号：zxh_sc')


class SupplierWindow(QWidget):
    """
    供应商操作窗口。
    供应商登录后进入此窗口，可上传面料和查看自己已上传的面料列表。
    侧边栏两个入口：「上传面料」和「我的面料」。
    """

    # 退出登录信号
    logout = pyqtSignal()

    def __init__(self, db, supplier, api_client=None):
        super().__init__()
        self.db = db              # Database 实例
        self.supplier = supplier  # 当前供应商信息（sqlite3.Row 或 dict）
        self.api = api_client
        self.init_ui()
        self.apply_apple_theme()
        self._feedback_prompt_shown = False
        QTimer.singleShot(400, self._maybe_show_feedback_on_login)
    
    def apply_apple_theme(self):
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor('#F6F1FA'))
        palette.setColor(QPalette.WindowText, QColor('#1D1D1F'))
        palette.setColor(QPalette.Base, QColor('#FFFBFE'))
        palette.setColor(QPalette.AlternateBase, QColor('#F6F1FA'))
        palette.setColor(QPalette.ToolTipBase, QColor('#FFFBFE'))
        palette.setColor(QPalette.ToolTipText, QColor('#1D1D1F'))
        palette.setColor(QPalette.Text, QColor('#1D1D1F'))
        palette.setColor(QPalette.Button, QColor('#6750A4'))
        palette.setColor(QPalette.ButtonText, QColor('#FFFBFE'))
        palette.setColor(QPalette.BrightText, QColor('#FF3B30'))
        palette.setColor(QPalette.Link, QColor('#6750A4'))
        palette.setColor(QPalette.Highlight, QColor('#6750A4'))
        palette.setColor(QPalette.HighlightedText, QColor('#FFFBFE'))
        self.setPalette(palette)
    
    def init_ui(self):
        self.setWindowTitle(f'兔线 - 供应商 {self.supplier["username"]}')
        if sys.platform.startswith('win'):
            self.setMinimumSize(1024, 768)  # UI-003
        else:
            self.setMinimumSize(1024, 768)  # UI-003
        
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        sidebar = self.create_sidebar()
        main_layout.addWidget(sidebar, 1)
        
        content_container = QWidget()
        content_container.setStyleSheet('background-color: #F6F1FA;')
        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(24, 24, 24, 24)
        
        self.content_area = QStackedWidget()
        self.replace_page = self.create_supplier_replace_page()
        self.gen_from_fabric_page = self.create_fabric_to_style_page()
        self.upload_page = self.create_upload_page()

        self.content_area.addWidget(self.replace_page)
        self.content_area.addWidget(self.gen_from_fabric_page)
        self.content_area.addWidget(self.upload_page)
        
        content_layout.addWidget(self.content_area)
        content_container.setLayout(content_layout)
        main_layout.addWidget(content_container, 4)
        
        self.setLayout(main_layout)
    
    def create_sidebar(self):
        sidebar = QWidget()
        sidebar.setFixedWidth(260)
        sidebar.setStyleSheet('background-color: #FFFBFE; border-right: 1px solid #E0D7EA;')
        
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 16, 16, 16)
        
        user_info = AppleCard()
        user_layout = QVBoxLayout()
        user_layout.setContentsMargins(16, 16, 16, 16)
        user_layout.setSpacing(8)
        
        user_label = QLabel(self.supplier["username"])
        user_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Bold))
        user_layout.addWidget(user_label)
        
        role_label = QLabel('面料供应商')
        role_label.setFont(QFont('.AppleSystemUIFont', 12))
        role_label.setStyleSheet('color: #5F5F5F;')
        user_layout.addWidget(role_label)

        balance_val = float(self.supplier['balance'] or 0)
        self.balance_label = QLabel(f'余额：{balance_val:.2f} 点')
        self.balance_label.setFont(QFont('.AppleSystemUIFont', 12, QFont.Medium))
        self.balance_label.setStyleSheet('color: #4F378B; background:#F3EDF7; border-radius:8px; padding:4px 8px;')
        user_layout.addWidget(self.balance_label)

        recharge_row = QHBoxLayout()
        recharge_row.setSpacing(8)

        recharge_btn = QPushButton('充值点充值')
        recharge_btn.setFixedHeight(48)  # UI-004
        recharge_btn.setStyleSheet('QPushButton{background:#6750A4;color:white;border:none;border-radius:8px;padding:0 10px;font-size:12px;font-weight:600;}QPushButton:hover{background:#4F378B;}')
        recharge_btn.clicked.connect(self.redeem_card)
        recharge_row.addWidget(recharge_btn)

        buy_btn = QPushButton('购买充值点')
        buy_btn.setFixedHeight(48)  # UI-004
        buy_btn.setStyleSheet('QPushButton{background:#E8DEF8;color:#4F378B;border:1px solid #D0BCFF;border-radius:8px;padding:0 10px;font-size:12px;font-weight:600;}QPushButton:hover{background:#D9CCE8;}')
        buy_btn.clicked.connect(lambda: webbrowser.open('https://www.820faka.cn//links/9039B84F'))
        recharge_row.addWidget(buy_btn)

        user_layout.addLayout(recharge_row)
        
        user_info.setLayout(user_layout)
        layout.addWidget(user_info)
        
        layout.addSpacing(20)
        
        nav_title = QLabel('功能')
        nav_title.setFont(QFont('.AppleSystemUIFont', 11, QFont.Bold))
        nav_title.setStyleSheet('color: #5F5F5F; padding-left: 8px;')
        layout.addWidget(nav_title)
        
        layout.addSpacing(8)
        
        self.menu_buttons = []
        menu_items = [
            ('款式替换面料', 0),
            ('面料生成款式', 1),
            ('上传面料', 2)
        ]
        
        for i, (text, index) in enumerate(menu_items):
            btn = AppleSidebarButton(text)
            if i == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, i=index, b=btn: self.switch_page(i, b))
            layout.addWidget(btn)
            self.menu_buttons.append(btn)
        
        layout.addStretch()
        
        logout_btn = AppleButton('退出登录', '#B3261E')
        logout_btn.clicked.connect(self.logout.emit)
        layout.addWidget(logout_btn)
        
        sidebar.setLayout(layout)
        return sidebar
    
    def switch_page(self, index, selected_btn):
        self.content_area.setCurrentIndex(index)
        for btn in self.menu_buttons:
            btn.setChecked(btn == selected_btn)
    
    def create_supplier_replace_page(self):
        page = QWidget()
        root = QHBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 左侧输入面板（对齐设计师布局风格）
        left_panel = QWidget()
        left_panel.setFixedWidth(520)
        left_panel.setStyleSheet('background-color: white;')
        left_wrap = QVBoxLayout(left_panel)
        left_wrap.setContentsMargins(40, 40, 12, 40)
        left_wrap.setSpacing(0)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #F6F1FA;
                width: 10px;
                margin: 0;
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
                height: 0;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)

        left_content = QWidget()
        lc = QVBoxLayout(left_content)
        lc.setSpacing(24)
        lc.setContentsMargins(0, 0, 0, 0)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)

        header_title = QLabel('款式替换面料')
        header_title.setFont(QFont('.AppleSystemUIFont', 20, QFont.Medium))
        header_title.setStyleSheet('color: #1D1D1F;')
        header_layout.addWidget(header_title)
        header_layout.addStretch()
        lc.addWidget(header)

        # 款式图
        style_label = QLabel('款式图*')
        style_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        style_label.setStyleSheet('color: #1D1D1F;')
        lc.addWidget(style_label)

        style_row = QHBoxLayout()
        self.supplier_style_path = AppleInput('请选择款式图')
        self.supplier_style_path.setReadOnly(True)
        style_btn = AppleButton('选择图片', '#34C759')
        style_btn.setFixedWidth(90)
        style_btn.clicked.connect(lambda: self._select_image_to_input(self.supplier_style_path))
        style_row.addWidget(self.supplier_style_path)
        style_row.addWidget(style_btn)
        lc.addLayout(style_row)

        style_history_label = QLabel('历史款式图')
        style_history_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        style_history_label.setStyleSheet('color: #5F5F5F;')
        lc.addWidget(style_history_label)

        style_history_scroll = QScrollArea()
        style_history_scroll.setWidgetResizable(True)
        style_history_scroll.setFrameShape(QFrame.NoFrame)
        style_history_scroll.setMaximumHeight(100)
        style_history_scroll.setStyleSheet('background-color: transparent; border:none;')

        style_history_container = QWidget()
        style_history_layout = QHBoxLayout(style_history_container)
        style_history_layout.setContentsMargins(0, 0, 0, 0)
        style_history_layout.setSpacing(8)

        self.supplier_style_history = QListWidget()
        self.supplier_style_history.setMaximumHeight(96)
        self.supplier_style_history.setStyleSheet('QListWidget{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;}QListWidget::item{padding:8px;border-bottom:1px solid #E0D7EA;}')
        self.supplier_style_history.addItem('暂无历史款式图')
        style_history_layout.addWidget(self.supplier_style_history)

        style_history_scroll.setWidget(style_history_container)
        lc.addWidget(style_history_scroll)

        # 面料图
        fabric_title_row = QHBoxLayout()
        fabric_label = QLabel('面料*')
        fabric_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Medium))
        fabric_label.setStyleSheet('color: #1D1D1F;')
        fabric_title_row.addWidget(fabric_label)
        fabric_title_row.addStretch()

        supplier_fabric_btn = QPushButton('供应商面料')
        supplier_fabric_btn.setFixedHeight(48)  # UI-004
        supplier_fabric_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #6750A4;
                border: 1px solid #6750A4;
                border-radius: 8px;
                font-size: 12px;
                padding: 0 10px;
            }
            QPushButton:hover { background-color: #E8DEF8; }
        """)
        supplier_fabric_btn.clicked.connect(lambda: QMessageBox.information(self, '提示', '供应商端可直接上传面料图，系统面料选择可按需接入。'))
        fabric_title_row.addWidget(supplier_fabric_btn)
        lc.addLayout(fabric_title_row)

        fabric_row = QHBoxLayout()
        self.supplier_fabric_path = AppleInput('请选择面料图')
        self.supplier_fabric_path.setReadOnly(True)
        fabric_btn = AppleButton('选择图片', '#34C759')
        fabric_btn.setFixedWidth(90)
        fabric_btn.clicked.connect(lambda: self._select_image_to_input(self.supplier_fabric_path))
        fabric_row.addWidget(self.supplier_fabric_path)
        fabric_row.addWidget(fabric_btn)
        lc.addLayout(fabric_row)

        fabric_history_label = QLabel('历史面料')
        fabric_history_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        fabric_history_label.setStyleSheet('color: #5F5F5F;')
        lc.addWidget(fabric_history_label)

        fabric_history_scroll = QScrollArea()
        fabric_history_scroll.setWidgetResizable(True)
        fabric_history_scroll.setFrameShape(QFrame.NoFrame)
        fabric_history_scroll.setMaximumHeight(100)
        fabric_history_scroll.setStyleSheet('background-color: transparent; border:none;')

        fabric_history_container = QWidget()
        fabric_history_layout = QHBoxLayout(fabric_history_container)
        fabric_history_layout.setContentsMargins(0, 0, 0, 0)
        fabric_history_layout.setSpacing(8)

        self.supplier_replace_history = QListWidget()
        self.supplier_replace_history.setMaximumHeight(96)
        self.supplier_replace_history.setStyleSheet('QListWidget{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;}QListWidget::item{padding:8px;border-bottom:1px solid #E0D7EA;}')
        self.supplier_replace_history.addItem('暂无历史面料')
        fabric_history_layout.addWidget(self.supplier_replace_history)

        fabric_history_scroll.setWidget(fabric_history_container)
        lc.addWidget(fabric_history_scroll)

        left_scroll.setWidget(left_content)
        left_wrap.addWidget(left_scroll)
        root.addWidget(left_panel)

        # 右侧结果和参数区域（对齐设计师布局风格）
        right_panel = QWidget()
        right_panel.setStyleSheet('background-color: #F6F1FA;')
        rr = QVBoxLayout(right_panel)
        rr.setContentsMargins(24, 24, 24, 24)
        rr.setSpacing(14)

        param_card = AppleCard()
        pc = QVBoxLayout(param_card)
        pc.setContentsMargins(16, 16, 16, 16)
        pc.setSpacing(10)

        pc.addWidget(QLabel('面料描述'))
        self.supplier_replace_desc = QTextEdit()
        self.supplier_replace_desc.setPlaceholderText('请输入面料描述（颜色、纹理、风格等）')
        self.supplier_replace_desc.setMinimumHeight(100)  # UI-005
        self.supplier_replace_desc.setStyleSheet('QTextEdit{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:8px;font-size:13px;}')
        pc.addWidget(self.supplier_replace_desc)

        pc.addWidget(QLabel('面料成分'))
        self.supplier_replace_composition = AppleInput('例如：100%棉')
        pc.addWidget(self.supplier_replace_composition)

        pc.addWidget(QLabel('面料克重'))
        self.supplier_replace_weight = AppleInput('例如：200')
        pc.addWidget(self.supplier_replace_weight)

        pc.addWidget(QLabel('面料实拍尺寸'))
        self.supplier_replace_size = AppleInput('例如：150x100 cm')
        pc.addWidget(self.supplier_replace_size)

        pc.addWidget(QLabel('生成清晰度'))
        self.supplier_replace_quality = QComboBox()
        self.supplier_replace_quality.addItems(['2K（标准）', '4K（高清）'])
        self.supplier_replace_quality.setFixedHeight(48)  # UI-005
        self.supplier_replace_quality.setStyleSheet('QComboBox{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        pc.addWidget(self.supplier_replace_quality)

        go_btn = AppleButton('开始生成')
        go_btn.clicked.connect(lambda: QMessageBox.information(self, '提示', '已对齐设计师布局，下一步接入同源生成逻辑。'))
        pc.addWidget(go_btn)

        rr.addWidget(param_card)

        result_card = AppleCard()
        rc = QVBoxLayout(result_card)
        rc.setContentsMargins(16, 16, 16, 16)
        rc.setSpacing(10)

        result_title = QLabel('生成结果')
        result_title.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        rc.addWidget(result_title)

        self.supplier_replace_results = QListWidget()
        self.supplier_replace_results.setStyleSheet('QListWidget{background:#FFFFFF;border:1px solid #E0D7EA;border-radius:8px;}QListWidget::item{padding:10px;border-bottom:1px solid #F1ECF7;}')
        self.supplier_replace_results.addItem('生成完成后，结果会显示在这里')
        rc.addWidget(self.supplier_replace_results)

        rr.addWidget(result_card, 1)
        root.addWidget(right_panel, 1)

        return page

    def create_fabric_to_style_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(16)

        title = QLabel('面料生成款式')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        desc = QLabel('界面布局与设计师端保持一致：左侧输入素材，右侧参数与结果。')
        desc.setWordWrap(True)
        desc.setFont(QFont('.AppleSystemUIFont', 13))
        desc.setStyleSheet('color: #4B5563;')
        layout.addWidget(desc)

        content_row = QHBoxLayout()
        content_row.setSpacing(16)

        # 左侧：输入 + 参数 + 按钮
        left_card = AppleCard()
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(10)

        left_title = QLabel('面料图（必填）')
        left_title.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        left_layout.addWidget(left_title)

        input_row = QHBoxLayout()
        self.fabric_to_style_path = AppleInput('请选择面料图')
        self.fabric_to_style_path.setReadOnly(True)
        btn = AppleButton('选择图片', '#34C759')
        btn.setFixedWidth(90)
        btn.clicked.connect(lambda: self._select_image_to_input(self.fabric_to_style_path))
        input_row.addWidget(self.fabric_to_style_path)
        input_row.addWidget(btn)
        left_layout.addLayout(input_row)

        history_title = QLabel('历史面料（最近5条）')
        history_title.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        history_title.setStyleSheet('color:#1D1D1F;')
        left_layout.addWidget(history_title)

        self.fabric_to_style_history = QListWidget()
        self.fabric_to_style_history.setMaximumHeight(110)
        self.fabric_to_style_history.setStyleSheet('QListWidget{border:1px solid #E0D7EA;border-radius:8px;background:#F6F1FA;}QListWidget::item{padding:8px;border-bottom:1px solid #E0D7EA;}')
        self.fabric_to_style_history.addItem('最近上传的面料图会显示在这里')
        left_layout.addWidget(self.fabric_to_style_history)

        prompt_lbl = QLabel('款式需求描述')
        prompt_lbl.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        left_layout.addWidget(prompt_lbl)

        self.fabric_to_style_prompt = QTextEdit()
        self.fabric_to_style_prompt.setPlaceholderText('例如：生成一套通勤女装，保留面料纹理，强调垂坠感与版型。')
        self.fabric_to_style_prompt.setMinimumHeight(100)  # UI-005
        self.fabric_to_style_prompt.setStyleSheet('QTextEdit{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:8px;font-size:13px;}')
        left_layout.addWidget(self.fabric_to_style_prompt)

        quality_lbl = QLabel('生成清晰度')
        quality_lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        left_layout.addWidget(quality_lbl)

        self.fabric_to_style_quality = QComboBox()
        self.fabric_to_style_quality.addItems(['2K（标准）', '4K（高清）'])
        self.fabric_to_style_quality.setFixedHeight(48)  # UI-005
        self.fabric_to_style_quality.setStyleSheet('QComboBox{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        left_layout.addWidget(self.fabric_to_style_quality)

        gen_btn = AppleButton('生成款式效果图')
        gen_btn.clicked.connect(lambda: QMessageBox.information(self, '提示', '已进入「面料生成款式」流程入口，下一步将接入正式生成。'))
        left_layout.addWidget(gen_btn)

        content_row.addWidget(left_card, 6)

        # 右侧：结果区
        right_card = AppleCard()
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(16, 16, 16, 16)
        right_layout.setSpacing(10)

        result_title = QLabel('结果展示')
        result_title.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        right_layout.addWidget(result_title)

        self.fabric_to_style_result = QListWidget()
        self.fabric_to_style_result.setStyleSheet('QListWidget{border:1px solid #E0D7EA;border-radius:8px;background:#F6F1FA;}QListWidget::item{padding:10px;border-bottom:1px solid #E0D7EA;}')
        self.fabric_to_style_result.addItem('生成结果将显示在这里')
        right_layout.addWidget(self.fabric_to_style_result)

        content_row.addWidget(right_card, 5)

        layout.addLayout(content_row)
        widget.setLayout(layout)
        return widget

    def create_upload_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)

        title = QLabel('上传面料')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        form_card = AppleCard()
        form_layout = QVBoxLayout()
        form_layout.setContentsMargins(24, 24, 24, 24)
        form_layout.setSpacing(14)

        def make_label(text, required=False):
            row = QHBoxLayout()
            lbl = QLabel(text)
            lbl.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
            row.addWidget(lbl)
            if required:
                req = QLabel('必填')
                req.setFont(QFont('.AppleSystemUIFont', 11))
                req.setStyleSheet('color: #FF3B30; background:#FFF0EE; border-radius:4px; padding:1px 6px;')
                row.addWidget(req)
            row.addStretch()
            return row

        # ── 面料编号（必填）──────────────────────────────
        form_layout.addLayout(make_label('面料编号', required=True))
        self.fabric_no = AppleInput('请输入面料编号，如：FL-2024-001')
        form_layout.addWidget(self.fabric_no)

        # ── 面料图片（必填）──────────────────────────────
        form_layout.addLayout(make_label('面料图片', required=True))
        image_layout = QHBoxLayout()
        self.fabric_image_path = AppleInput()
        self.fabric_image_path.setReadOnly(True)
        self.fabric_image_path.setPlaceholderText('请选择面料图片')
        image_btn = AppleButton('选择图片', '#34C759')
        image_btn.setFixedWidth(90)
        image_btn.clicked.connect(self.select_fabric_image)
        image_layout.addWidget(self.fabric_image_path)
        image_layout.addWidget(image_btn)
        form_layout.addLayout(image_layout)

        # ── 克重（必填）────────────────────────────────
        form_layout.addLayout(make_label('面料克重（g/㎡）', required=True))
        self.fabric_weight = AppleInput('请输入纯数字，例如：200')
        form_layout.addWidget(self.fabric_weight)

        # ── 幅宽（必填）────────────────────────────────
        form_layout.addLayout(make_label('面料幅宽（cm）', required=True))
        self.fabric_width = AppleInput('请输入幅宽，例如：150')
        form_layout.addWidget(self.fabric_width)

        # ── 面料成分（必填）──────────────────────────────
        form_layout.addLayout(make_label('面料成分', required=True))
        self.fabric_composition = AppleInput('例如：100%棉 或 80%涤纶 20%氨纶')
        form_layout.addWidget(self.fabric_composition)

        # ── 分割线 ──────────────────────────────────────
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet('color: #E5E5EA;')
        form_layout.addWidget(line)

        optional_lbl = QLabel('以下为选填信息')
        optional_lbl.setFont(QFont('.AppleSystemUIFont', 12))
        optional_lbl.setStyleSheet('color: #5F5F5F;')
        form_layout.addWidget(optional_lbl)

        # ── 面料名称（选填）──────────────────────────────
        form_layout.addLayout(make_label('面料名称'))
        self.fabric_name = AppleInput('请输入面料名称，例如：精梳棉双面布')
        form_layout.addWidget(self.fabric_name)

        # ── 尺寸（选填，宽×高，单位cm）────────────────────
        form_layout.addLayout(make_label('面料尺寸（cm，可选）'))
        size_row = QHBoxLayout()
        self.fabric_size_w = AppleInput('宽')
        self.fabric_size_w.setFixedWidth(120)
        size_x = QLabel('×')
        size_x.setFont(QFont('.AppleSystemUIFont', 14))
        size_x.setStyleSheet('color: #5F5F5F;')
        size_x.setAlignment(Qt.AlignCenter)
        self.fabric_size_h = AppleInput('高')
        self.fabric_size_h.setFixedWidth(120)
        size_unit = QLabel('cm')
        size_unit.setFont(QFont('.AppleSystemUIFont', 13))
        size_unit.setStyleSheet('color: #5F5F5F;')
        size_row.addWidget(self.fabric_size_w)
        size_row.addWidget(size_x)
        size_row.addWidget(self.fabric_size_h)
        size_row.addWidget(size_unit)
        size_row.addStretch()
        form_layout.addLayout(size_row)

        form_layout.addSpacing(8)

        upload_btn = AppleButton('上传面料', '#34C759')
        upload_btn.clicked.connect(self.upload_fabric)
        form_layout.addWidget(upload_btn)

        form_card.setLayout(form_layout)
        layout.addWidget(form_card)

        # 上传页内嵌「我的面料」列表，形成供应商闭环
        my_title = QLabel('我上传的面料')
        my_title.setFont(QFont('.AppleSystemUIFont', 18, QFont.Bold))
        layout.addWidget(my_title)

        list_card = AppleCard()
        list_layout = QVBoxLayout()
        list_layout.setContentsMargins(16, 16, 16, 16)

        self.fabrics_list = QListWidget()
        self.fabrics_list.setFont(QFont('.AppleSystemUIFont', 13))
        self.fabrics_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                background-color: #F6F1FA;
            }
            QListWidget::item {
                padding: 12px;
                border-bottom: 1px solid #E0D7EA;
            }
        """)
        self.refresh_fabrics()
        list_layout.addWidget(self.fabrics_list)
        list_card.setLayout(list_layout)
        layout.addWidget(list_card)

        layout.addStretch()
        widget.setLayout(layout)
        return widget
    
    def create_my_fabrics_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)
        
        title = QLabel('我的面料')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)
        
        list_card = AppleCard()
        list_layout = QVBoxLayout()
        list_layout.setContentsMargins(24, 24, 24, 24)
        
        self.fabrics_list = QListWidget()
        self.fabrics_list.setFont(QFont('.AppleSystemUIFont', 13))
        self.fabrics_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                background-color: #F6F1FA;
            }
            QListWidget::item {
                padding: 12px;
                border-bottom: 1px solid #E0D7EA;
            }
        """)
        self.refresh_fabrics()
        list_layout.addWidget(self.fabrics_list)
        
        list_card.setLayout(list_layout)
        layout.addWidget(list_card)
        
        widget.setLayout(layout)
        return widget
    
    def _select_image_to_input(self, input_widget):
        file_path, _ = QFileDialog.getOpenFileName(
            self, '选择图片', '', '图片文件 (*.png *.jpg *.jpeg *.bmp)'
        )
        if file_path:
            input_widget.setText(file_path)

    def select_fabric_image(self):
        """打开文件选择对话框，让供应商选择面料图片。"""
        self._select_image_to_input(self.fabric_image_path)
    
    def refresh_fabrics(self):
        """刷新「我的面料」列表，优先走线上 API。"""
        self.fabrics_list.clear()

        fabrics = []
        if self.api:
            ok, result = self.api.supplier_get_my_fabrics()
            if ok:
                fabrics = (result or {}).get('items', []) or []
            else:
                QMessageBox.warning(self, '提示', f'获取面料列表失败：{result}')
                fabrics = []
        else:
            fabrics = self.db.get_supplier_fabrics(self.supplier['id'])

        for fabric in fabrics:
            approved = int((fabric.get('is_approved') if isinstance(fabric, dict) else fabric['is_approved']) or 0)
            status_display = '已通过' if approved == 1 else '审核中'
            display_name = ((fabric.get('name') if isinstance(fabric, dict) else fabric['name']) or '').strip() or ((fabric.get('fabric_no') if isinstance(fabric, dict) else fabric['fabric_no']) or '').strip() or f"面料#{(fabric.get('id') if isinstance(fabric, dict) else fabric['id'])}"
            fabric_no = ((fabric.get('fabric_no') if isinstance(fabric, dict) else fabric['fabric_no']) or '').strip()
            extra = f'（编号：{fabric_no}）' if fabric_no else ''
            self.fabrics_list.addItem(f'{display_name}{extra} - {status_display}')
    
    def _resolve_contact_qr_path(self):
        # 兼容源码运行与 PyInstaller 打包运行（打包后 cwd 可能切到用户目录）
        app_root = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.abspath(os.path.join(app_root, '..'))
        frozen_root = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else ''

        candidates = [
            os.path.join(project_root, 'assets', 'wechat_qr.png'),
            os.path.join(project_root, 'website', 'wechat_qr.png'),
            os.path.join('assets', 'wechat_qr.png'),
            os.path.join('website', 'wechat_qr.png'),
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
        dialog = SupplierFeedbackContactDialog(self, qr_path=qr_path)
        dialog.exec_()

    def _maybe_show_feedback_on_login(self):
        if self._feedback_prompt_shown:
            return
        self._feedback_prompt_shown = True
        self.show_feedback_contact_dialog()

    def redeem_card(self):
        code, ok = QInputDialog.getText(
            self,
            '充值点充值',
            '请先点击“购买充值点”获取充值卡号\n\n请输入充值卡号：'
        )
        if not ok:
            return
        code = (code or '').strip()
        if not code:
            QMessageBox.warning(self, '提示', '请输入有效卡号')
            return

        if self.api:
            ok, result = self.api.redeem_card(code)
            if not ok:
                QMessageBox.warning(self, '充值失败', str(result or '卡号不正确'))
                return
            amount = float((result or {}).get('amount', 0) or 0)
            me_ok, me_data = self.api.get_me()
            if me_ok and (me_data or {}).get('type') == 'supplier':
                self.supplier = dict((me_data or {}).get('data') or self.supplier)
            self.balance_label.setText(f"余额：{float((self.supplier or {}).get('balance', 0) or 0):.2f} 点")
            QMessageBox.information(self, '充值成功', f'已到账 {float(amount):.2f} 点')
            return

        success, amount, msg = self.db.redeem_recharge_card(self.supplier['id'], code, account_type='supplier')
        if not success:
            QMessageBox.warning(self, '充值失败', msg)
            return

        latest = self.db.get_supplier_by_id(self.supplier['id'])
        if latest:
            self.supplier = dict(latest)
        self.balance_label.setText(f"余额：{float(self.supplier.get('balance', 0) or 0):.2f} 点")
        QMessageBox.information(self, '充值成功', f'已到账 {float(amount):.2f} 点')

    def upload_fabric(self):
        """
        提交面料上传：
        1. 校验必填字段（面料编号、图片）
        2. 将图片复制到 fabrics/ 目录
        3. 写入数据库（自动通过）
        4. 提示成功并刷新列表
        """
        name = self.fabric_name.text().strip()
        fabric_no = self.fabric_no.text().strip()
        image_path = self.fabric_image_path.text().strip()
        composition = self.fabric_composition.text().strip()
        weight = self.fabric_weight.text().strip()
        width = self.fabric_width.text().strip()
        size_w = self.fabric_size_w.text().strip()
        size_h = self.fabric_size_h.text().strip()

        if not fabric_no:
            QMessageBox.warning(self, '提示', '请填写面料编号（必填）')
            self.fabric_no.setFocus()
            return
        if not image_path:
            QMessageBox.warning(self, '提示', '请选择面料图片（必填）')
            return
        if not composition:
            QMessageBox.warning(self, '提示', '请填写面料成分（必填）')
            self.fabric_composition.setFocus()
            return
        if not weight:
            QMessageBox.warning(self, '提示', '请填写面料克重（必填）')
            self.fabric_weight.setFocus()
            return
        if not width:
            QMessageBox.warning(self, '提示', '请填写面料幅宽（必填）')
            self.fabric_width.setFocus()
            return

        size = ''
        if size_w and size_h:
            size = f'{size_w}x{size_h}'
        
        import uuid
        import shutil
        
        fabric_dir = 'fabrics'
        os.makedirs(fabric_dir, exist_ok=True)
        
        ext = os.path.splitext(image_path)[1]
        new_filename = f'{uuid.uuid4()}{ext}'
        new_path = os.path.join(fabric_dir, new_filename)
        shutil.copy2(image_path, new_path)
        
        if self.api:
            ok, result = self.api.supplier_add_fabric(
                name=name,
                fabric_no=fabric_no,
                image_path=new_path,
                composition=composition,
                weight=weight,
                width=width,
                size=size,
            )
            if not ok:
                QMessageBox.warning(self, '上传失败', str(result or '上传失败'))
                try:
                    if os.path.exists(new_path):
                        os.remove(new_path)
                except Exception:
                    pass
                return
        else:
            self.db.add_fabric(
                supplier_id=self.supplier['id'],
                name=name,
                fabric_no=fabric_no,
                image_path=new_path,
                composition=composition,
                weight=weight,
                width=width,
                size=size
            )

        QMessageBox.information(self, '成功', '面料上传成功，已自动通过审核。')
        self.fabric_no.clear()
        self.fabric_name.clear()
        self.fabric_image_path.clear()
        self.fabric_composition.clear()
        self.fabric_weight.clear()
        self.fabric_width.clear()
        self.fabric_size_w.clear()
        self.fabric_size_h.clear()
        self.refresh_fabrics()
