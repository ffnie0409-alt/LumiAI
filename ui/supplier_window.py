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
                             QFrame)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPalette
import os


class AppleSidebarButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setFixedHeight(44)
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
        self.setFont(QFont('.AppleSystemUIFont', 14, QFont.Medium))
        self.setFixedHeight(44)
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
        self.setFont(QFont('.AppleSystemUIFont', 13))
        self.setFixedHeight(40)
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


class SupplierWindow(QWidget):
    """
    供应商操作窗口。
    供应商登录后进入此窗口，可上传面料和查看自己已上传的面料列表。
    侧边栏两个入口：「上传面料」和「我的面料」。
    """

    # 退出登录信号
    logout = pyqtSignal()

    def __init__(self, db, supplier):
        super().__init__()
        self.db = db              # Database 实例
        self.supplier = supplier  # 当前供应商信息（sqlite3.Row 或 dict）
        self.init_ui()
        self.apply_apple_theme()
    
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
        self.setMinimumSize(1000, 700)
        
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
        self.upload_page = self.create_upload_page()
        self.my_fabrics_page = self.create_my_fabrics_page()
        
        self.content_area.addWidget(self.upload_page)
        self.content_area.addWidget(self.my_fabrics_page)
        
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
        role_label.setStyleSheet('color: #86868B;')
        user_layout.addWidget(role_label)
        
        user_info.setLayout(user_layout)
        layout.addWidget(user_info)
        
        layout.addSpacing(20)
        
        nav_title = QLabel('功能')
        nav_title.setFont(QFont('.AppleSystemUIFont', 11, QFont.Bold))
        nav_title.setStyleSheet('color: #86868B; padding-left: 8px;')
        layout.addWidget(nav_title)
        
        layout.addSpacing(8)
        
        self.menu_buttons = []
        menu_items = [
            ('上传面料', 0),
            ('我的面料', 1)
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

        # ── 分割线 ──────────────────────────────────────
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet('color: #E5E5EA;')
        form_layout.addWidget(line)

        optional_lbl = QLabel('以下为选填信息')
        optional_lbl.setFont(QFont('.AppleSystemUIFont', 12))
        optional_lbl.setStyleSheet('color: #86868B;')
        form_layout.addWidget(optional_lbl)

        # ── 面料名称（选填）──────────────────────────────
        form_layout.addLayout(make_label('面料名称'))
        self.fabric_name = AppleInput('请输入面料名称，例如：精梳棉双面布')
        form_layout.addWidget(self.fabric_name)

        # ── 面料成分（选填）──────────────────────────────
        form_layout.addLayout(make_label('面料成分'))
        self.fabric_composition = AppleInput('例如：100%棉 或 80%涤纶 20%氨纶')
        form_layout.addWidget(self.fabric_composition)

        # ── 尺寸（选填，宽×高，单位cm）────────────────────
        form_layout.addLayout(make_label('面料尺寸（cm，可选）'))
        size_row = QHBoxLayout()
        self.fabric_size_w = AppleInput('宽')
        self.fabric_size_w.setFixedWidth(120)
        size_x = QLabel('×')
        size_x.setFont(QFont('.AppleSystemUIFont', 14))
        size_x.setStyleSheet('color: #86868B;')
        size_x.setAlignment(Qt.AlignCenter)
        self.fabric_size_h = AppleInput('高')
        self.fabric_size_h.setFixedWidth(120)
        size_unit = QLabel('cm')
        size_unit.setFont(QFont('.AppleSystemUIFont', 13))
        size_unit.setStyleSheet('color: #86868B;')
        size_row.addWidget(self.fabric_size_w)
        size_row.addWidget(size_x)
        size_row.addWidget(self.fabric_size_h)
        size_row.addWidget(size_unit)
        size_row.addStretch()
        form_layout.addLayout(size_row)

        form_layout.addSpacing(8)

        upload_btn = AppleButton('🚀 提交审核', '#34C759')
        upload_btn.clicked.connect(self.upload_fabric)
        form_layout.addWidget(upload_btn)

        form_card.setLayout(form_layout)
        layout.addWidget(form_card)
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
    
    def select_fabric_image(self):
        """打开文件选择对话框，让供应商选择面料图片。"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, '选择面料图片', '', '图片文件 (*.png *.jpg *.jpeg *.bmp)'
        )
        if file_path:
            self.fabric_image_path.setText(file_path)
    
    def refresh_fabrics(self):
        """刷新「我的面料」列表，从数据库重新加载当前供应商的面料数据。"""
        self.fabrics_list.clear()
        fabrics = self.db.get_supplier_fabrics(self.supplier['id'])
        for fabric in fabrics:
            status_text = {'pending': '审核中', 'approved': '已通过', 'rejected': '已拒绝'}
            self.fabrics_list.addItem(f'{fabric["name"]} - {status_text.get(fabric["status"], fabric["status"])}')
    
    def upload_fabric(self):
        """
        提交面料上传：
        1. 校验必填字段（面料编号、图片）
        2. 将图片复制到 fabrics/ 目录
        3. 写入数据库（初始状态为待审核）
        4. 提示成功并刷新列表
        """
        name = self.fabric_name.text().strip()
        image_path = self.fabric_image_path.text().strip()
        composition = self.fabric_composition.text().strip()
        weight = self.fabric_weight.text().strip()
        
        if not name or not image_path:
            QMessageBox.warning(self, '提示', '请填写面料名称并选择图片')
            return
        
        import uuid
        import shutil
        
        fabric_dir = 'fabrics'
        os.makedirs(fabric_dir, exist_ok=True)
        
        ext = os.path.splitext(image_path)[1]
        new_filename = f'{uuid.uuid4()}{ext}'
        new_path = os.path.join(fabric_dir, new_filename)
        shutil.copy2(image_path, new_path)
        
        self.db.add_fabric(
            supplier_id=self.supplier['id'],
            name=name,
            image_path=new_path,
            composition=composition,
            weight=weight
        )
        
        QMessageBox.information(self, '成功', '面料上传成功，等待管理员审核！')
        self.fabric_name.clear()
        self.fabric_image_path.clear()
        self.fabric_composition.clear()
        self.fabric_weight.clear()
        self.refresh_fabrics()
