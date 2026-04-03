# ============================================================
# ui/admin_window.py — 管理员后台窗口
# 功能：
#   - 系统设置：模型提供商、API Key、生成点数单价、四个功能的系统提示词
#   - 用户管理（占位，待开发）
#   - 供应商审核（占位，待开发）
#   - 面料审核（占位，待开发）
#   - 交易记录（占位，待开发）
# ============================================================

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QStackedWidget, QScrollArea,
                             QLineEdit, QComboBox, QDoubleSpinBox, QMessageBox, QTextEdit,
                             QTableWidget, QTableWidgetItem, QHeaderView)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPalette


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


class AppleComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFont('.AppleSystemUIFont', 13))
        self.setFixedHeight(40)
        self.setStyleSheet("""
            AppleComboBox {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 0 12px;
            }
            AppleComboBox::drop-down {
                border: none;
            }
            AppleComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #666;
                margin-right: 8px;
            }
        """)


class AdminWindow(QWidget):
    """
    管理员后台窗口。
    左侧固定侧边栏导航，右侧 QStackedWidget 切换不同功能页。
    当前已实现：系统设置页（API Key、费用、提示词）。
    其余页面（用户管理、供应商审核、面料审核、交易记录）为占位，待开发。
    """

    # 退出登录信号，由 AppController 监听后切回登录页
    logout = pyqtSignal()

    def __init__(self, db):
        super().__init__()
        self.db = db       # Database 实例，所有数据库操作通过此对象完成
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
        self.setWindowTitle('兔线 - 管理员后台')
        self.setMinimumSize(1200, 750)
        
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
        self.settings_page = self.create_settings_page()
        self.users_page = self.create_users_page()
        self.suppliers_page = self.create_simple_page('供应商审核')
        self.fabrics_page = self.create_simple_page('面料审核')
        self.transactions_page = self.create_transactions_page()
        
        self.content_area.addWidget(self.settings_page)
        self.content_area.addWidget(self.users_page)
        self.content_area.addWidget(self.suppliers_page)
        self.content_area.addWidget(self.fabrics_page)
        self.content_area.addWidget(self.transactions_page)
        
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
        
        user_label = QLabel('管理员中心')
        user_label.setFont(QFont('.AppleSystemUIFont', 15, QFont.Bold))
        user_layout.addWidget(user_label)
        
        role_label = QLabel('系统管理员')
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
            ('系统设置', 0),
            ('用户管理', 1),
            ('供应商审核', 2),
            ('面料审核', 3),
            ('交易记录', 4)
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
        """切换右侧内容区页面，并同步更新侧边栏按钮选中状态。"""
        self.content_area.setCurrentIndex(index)
        for btn in self.menu_buttons:
            btn.setChecked(btn == selected_btn)

        if index == 1 and hasattr(self, 'refresh_users_table'):
            self.refresh_users_table()
        if index == 4 and hasattr(self, 'refresh_transactions_table'):
            self.refresh_transactions_table()
    
    def create_users_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)

        title = QLabel('用户管理')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        card = AppleCard()
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(14)

        self.users_table = QTableWidget()
        self.users_table.setColumnCount(6)
        self.users_table.setHorizontalHeaderLabels(['ID', '用户名', '邮箱', '余额', '角色', '注册时间'])
        self.users_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.users_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.users_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.users_table.setStyleSheet('QTableWidget{background:#FFFBFE;border:1px solid #E0D7EA;border-radius:10px;} QHeaderView::section{background:#F6F1FA;border:none;padding:8px;font-weight:600;color:#4B5563;}')
        card_layout.addWidget(self.users_table)

        op_row = QHBoxLayout()
        op_row.setSpacing(10)

        op_row.addWidget(QLabel('手动充值用户ID'))
        self.topup_user_id_input = AppleInput('用户ID')
        self.topup_user_id_input.setFixedWidth(120)
        op_row.addWidget(self.topup_user_id_input)

        op_row.addWidget(QLabel('充值点数'))
        self.topup_amount_input = QDoubleSpinBox()
        self.topup_amount_input.setMinimum(0.1)
        self.topup_amount_input.setMaximum(100000)
        self.topup_amount_input.setSingleStep(10)
        self.topup_amount_input.setDecimals(2)
        self.topup_amount_input.setSuffix(' 点')
        self.topup_amount_input.setFixedHeight(40)
        self.topup_amount_input.setStyleSheet('QDoubleSpinBox{background-color:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        op_row.addWidget(self.topup_amount_input)

        topup_btn = AppleButton('确认充值', '#34C759')
        topup_btn.setFixedWidth(140)
        topup_btn.clicked.connect(self.admin_topup_user)
        op_row.addWidget(topup_btn)
        op_row.addStretch()

        card_layout.addLayout(op_row)

        card.setLayout(card_layout)
        layout.addWidget(card)
        widget.setLayout(layout)

        self.refresh_users_table()
        return widget

    def refresh_users_table(self):
        users = self.db.get_all_users()
        self.users_table.setRowCount(len(users))
        for r, u in enumerate(users):
            role = '管理员' if int(u['is_admin'] or 0) == 1 else '普通用户'
            values = [
                str(u['id']),
                str(u['username'] or ''),
                str(u['email'] or ''),
                f"{float(u['balance'] or 0):.2f}",
                role,
                str(u['created_at'] or ''),
            ]
            for c, v in enumerate(values):
                self.users_table.setItem(r, c, QTableWidgetItem(v))

    def admin_topup_user(self):
        uid_txt = self.topup_user_id_input.text().strip()
        if not uid_txt.isdigit():
            QMessageBox.warning(self, '提示', '请输入有效的用户ID')
            return
        user_id = int(uid_txt)
        user = self.db.get_user_by_id(user_id)
        if not user:
            QMessageBox.warning(self, '提示', '用户不存在')
            return

        amount = float(self.topup_amount_input.value() or 0)
        if amount <= 0:
            QMessageBox.warning(self, '提示', '充值点数必须大于0')
            return

        self.db.update_user_balance(user_id, amount)
        self.db.add_transaction(user_id, 'recharge', amount, '管理员手动充值')
        self.refresh_users_table()
        if hasattr(self, 'refresh_transactions_table'):
            self.refresh_transactions_table()
        QMessageBox.information(self, '成功', f"已为用户 {user['username']} 充值 {amount:.2f} 点")

    def create_transactions_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)

        title = QLabel('交易记录')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        card = AppleCard()
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(12)

        self.transactions_table = QTableWidget()
        self.transactions_table.setColumnCount(6)
        self.transactions_table.setHorizontalHeaderLabels(['时间', '用户', '类型', '金额', '说明', '流水ID'])
        self.transactions_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.transactions_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.transactions_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.transactions_table.setStyleSheet('QTableWidget{background:#FFFBFE;border:1px solid #E0D7EA;border-radius:10px;} QHeaderView::section{background:#F6F1FA;border:none;padding:8px;font-weight:600;color:#4B5563;}')
        card_layout.addWidget(self.transactions_table)

        refresh_btn = AppleButton('刷新流水', '#6750A4')
        refresh_btn.clicked.connect(self.refresh_transactions_table)
        card_layout.addWidget(refresh_btn)

        card.setLayout(card_layout)
        layout.addWidget(card)
        widget.setLayout(layout)

        self.refresh_transactions_table()
        return widget

    def refresh_transactions_table(self):
        txs = self.db.get_all_transactions(limit=None)
        self.transactions_table.setRowCount(len(txs))
        for r, tx in enumerate(txs):
            tx_type = tx['type'] or ''
            if tx_type == 'recharge':
                tx_type = '充值'
            elif tx_type == 'consume':
                tx_type = '消费'
            values = [
                str(tx['created_at'] or ''),
                str(tx['username'] or ''),
                str(tx_type),
                f"{float(tx['amount'] or 0):+.2f}",
                str(tx['description'] or ''),
                str(tx['id']),
            ]
            for c, v in enumerate(values):
                self.transactions_table.setItem(r, c, QTableWidgetItem(v))

    def create_simple_page(self, title_text):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)
        
        title = QLabel(title_text)
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)
        
        card = AppleCard()
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(24, 24, 24, 24)
        
        placeholder = QLabel('此功能正在开发中...')
        placeholder.setFont(QFont('.AppleSystemUIFont', 15))
        placeholder.setStyleSheet('color: #86868B;')
        placeholder.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(placeholder)
        
        card.setLayout(card_layout)
        layout.addWidget(card)
        
        layout.addStretch()
        widget.setLayout(layout)
        return widget
    
    def create_settings_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)
        
        title = QLabel('系统设置')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)
        
        form_card = AppleCard()
        form_layout = QVBoxLayout()
        form_layout.setContentsMargins(24, 24, 24, 24)
        form_layout.setSpacing(20)
        
        model_label = QLabel('生图模型')
        model_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(model_label)
        self.model_combo = AppleComboBox()
        self.model_combo.addItems(['云雾 API（推荐，支持图生图）'])
        self.model_combo.setCurrentIndex(0)
        form_layout.addWidget(self.model_combo)

        prompt_enhance_label = QLabel('提示词增强（可选）')
        prompt_enhance_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(prompt_enhance_label)
        prompt_enhance_tip = QLabel('若配置阿里百炼 Key，将使用 qwen3.5-plus 优化提示词后再交给云雾生图。')
        prompt_enhance_tip.setWordWrap(True)
        prompt_enhance_tip.setStyleSheet('color:#86868B;')
        form_layout.addWidget(prompt_enhance_tip)
        
        api_label = QLabel('API Key 设置（分开保存）')
        api_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(api_label)

        yunwu_key_label = QLabel('云雾 API Key')
        yunwu_key_label.setFont(QFont('.AppleSystemUIFont', 12))
        yunwu_key_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(yunwu_key_label)
        self.yunwu_api_key_input = AppleInput()
        self.yunwu_api_key_input.setPlaceholderText('请输入云雾 API Key')
        self.yunwu_api_key_input.setEchoMode(QLineEdit.Password)
        form_layout.addWidget(self.yunwu_api_key_input)

        bailian_key_label = QLabel('阿里百炼 API Key')
        bailian_key_label.setFont(QFont('.AppleSystemUIFont', 12))
        bailian_key_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(bailian_key_label)
        self.bailian_api_key_input = AppleInput()
        self.bailian_api_key_input.setPlaceholderText('请输入阿里百炼 API Key')
        self.bailian_api_key_input.setEchoMode(QLineEdit.Password)
        form_layout.addWidget(self.bailian_api_key_input)

        save_api_btn = AppleButton('保存 API Key 配置')
        save_api_btn.clicked.connect(self.save_api_key)
        form_layout.addWidget(save_api_btn)
        
        cost_label = QLabel('生成点数设置（按清晰度）')
        cost_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(cost_label)
        self.cost_input_2k = QDoubleSpinBox()
        self.cost_input_2k.setMinimum(0)
        self.cost_input_2k.setMaximum(1000)
        self.cost_input_2k.setSingleStep(0.1)
        self.cost_input_2k.setSuffix(' 点/张（2K）')
        self.cost_input_2k.setFont(QFont('.AppleSystemUIFont', 13))
        self.cost_input_2k.setFixedHeight(40)
        self.cost_input_2k.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 0 12px;
            }
        """)
        form_layout.addWidget(self.cost_input_2k)

        self.cost_input_4k = QDoubleSpinBox()
        self.cost_input_4k.setMinimum(0)
        self.cost_input_4k.setMaximum(1000)
        self.cost_input_4k.setSingleStep(0.1)
        self.cost_input_4k.setSuffix(' 点/张（4K）')
        self.cost_input_4k.setFont(QFont('.AppleSystemUIFont', 13))
        self.cost_input_4k.setFixedHeight(40)
        self.cost_input_4k.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 0 12px;
            }
        """)
        form_layout.addWidget(self.cost_input_4k)
        
        save_cost_btn = AppleButton('保存点数设置')
        save_cost_btn.clicked.connect(self.save_cost)
        form_layout.addWidget(save_cost_btn)
        
        form_layout.addSpacing(20)
        
        prompt_label = QLabel('系统提示词设置')
        prompt_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(prompt_label)
        
        fabric_replace_prompt_label = QLabel('款式替换面料 - 系统提示词')
        fabric_replace_prompt_label.setFont(QFont('.AppleSystemUIFont', 12))
        fabric_replace_prompt_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(fabric_replace_prompt_label)
        
        self.fabric_replace_prompt_input = QTextEdit()
        self.fabric_replace_prompt_input.setPlaceholderText('请输入款式替换面料的系统提示词...')
        self.fabric_replace_prompt_input.setFont(QFont('.AppleSystemUIFont', 12))
        self.fabric_replace_prompt_input.setMinimumHeight(150)
        self.fabric_replace_prompt_input.setStyleSheet("""
            QTextEdit {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 12px;
            }
            QTextEdit:focus {
                border: 2px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)
        form_layout.addWidget(self.fabric_replace_prompt_input)
        
        print_replace_prompt_label = QLabel('款式替换印花 - 系统提示词')
        print_replace_prompt_label.setFont(QFont('.AppleSystemUIFont', 12))
        print_replace_prompt_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(print_replace_prompt_label)
        
        self.print_replace_prompt_input = QTextEdit()
        self.print_replace_prompt_input.setPlaceholderText('请输入款式替换印花的系统提示词...')
        self.print_replace_prompt_input.setFont(QFont('.AppleSystemUIFont', 12))
        self.print_replace_prompt_input.setMinimumHeight(150)
        self.print_replace_prompt_input.setStyleSheet("""
            QTextEdit {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 12px;
            }
            QTextEdit:focus {
                border: 2px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)
        form_layout.addWidget(self.print_replace_prompt_input)
        
        text_to_style_prompt_label = QLabel('文本生款式图 - 系统提示词')
        text_to_style_prompt_label.setFont(QFont('.AppleSystemUIFont', 12))
        text_to_style_prompt_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(text_to_style_prompt_label)
        
        self.text_to_style_prompt_input = QTextEdit()
        self.text_to_style_prompt_input.setPlaceholderText('请输入文本生款式图的系统提示词...')
        self.text_to_style_prompt_input.setFont(QFont('.AppleSystemUIFont', 12))
        self.text_to_style_prompt_input.setMinimumHeight(150)
        self.text_to_style_prompt_input.setStyleSheet("""
            QTextEdit {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 12px;
            }
            QTextEdit:focus {
                border: 2px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)
        form_layout.addWidget(self.text_to_style_prompt_input)
        
        extract_pattern_prompt_label = QLabel('衣服图案提取 - 系统提示词')
        extract_pattern_prompt_label.setFont(QFont('.AppleSystemUIFont', 12))
        extract_pattern_prompt_label.setStyleSheet('color: #86868B;')
        form_layout.addWidget(extract_pattern_prompt_label)
        
        self.extract_pattern_prompt_input = QTextEdit()
        self.extract_pattern_prompt_input.setPlaceholderText('请输入衣服图案提取的系统提示词...')
        self.extract_pattern_prompt_input.setFont(QFont('.AppleSystemUIFont', 12))
        self.extract_pattern_prompt_input.setMinimumHeight(150)
        self.extract_pattern_prompt_input.setStyleSheet("""
            QTextEdit {
                background-color: #F6F1FA;
                border: 1px solid #E0D7EA;
                border-radius: 8px;
                padding: 12px;
            }
            QTextEdit:focus {
                border: 2px solid #6750A4;
                background-color: #FFFBFE;
            }
        """)
        form_layout.addWidget(self.extract_pattern_prompt_input)
        
        save_prompts_btn = AppleButton('保存系统提示词')
        save_prompts_btn.clicked.connect(self.save_prompts)
        form_layout.addWidget(save_prompts_btn)
        
        form_card.setLayout(form_layout)
        layout.addWidget(form_card)
        
        layout.addStretch()
        widget.setLayout(layout)
        self.load_settings()
        return widget
    
    def load_settings(self):
        """从数据库读取当前配置并填充到表单控件中（窗口初始化时调用）。"""
        yunwu_api_key = self.db.get_setting('yunwu_api_key', self.db.get_setting('api_key', ''))
        bailian_api_key = self.db.get_setting('bailian_api_key', '')
        cost_2k = self.db.get_setting('generation_cost_2k', self.db.get_setting('generation_cost', 1.0))
        cost_4k = self.db.get_setting('generation_cost_4k', self.db.get_setting('generation_cost', 1.0))
        fabric_replace_prompt = self.db.get_setting('fabric_replace_prompt', '')
        print_replace_prompt = self.db.get_setting('print_replace_prompt', '')
        text_to_style_prompt = self.db.get_setting('text_to_style_prompt', '')
        extract_pattern_prompt = self.db.get_setting('extract_pattern_prompt', '')

        self.model_combo.setCurrentIndex(0)
        self.yunwu_api_key_input.setText(yunwu_api_key)
        self.bailian_api_key_input.setText(bailian_api_key)
        self.cost_input_2k.setValue(float(cost_2k))
        self.cost_input_4k.setValue(float(cost_4k))
        self.fabric_replace_prompt_input.setPlainText(fabric_replace_prompt)
        self.print_replace_prompt_input.setPlainText(print_replace_prompt)
        self.text_to_style_prompt_input.setPlainText(text_to_style_prompt)
        self.extract_pattern_prompt_input.setPlainText(extract_pattern_prompt)
    
    def save_prompts(self):
        """将四个功能的系统提示词保存到数据库 settings 表。"""
        fabric_replace_prompt = self.fabric_replace_prompt_input.toPlainText().strip()
        print_replace_prompt = self.print_replace_prompt_input.toPlainText().strip()
        text_to_style_prompt = self.text_to_style_prompt_input.toPlainText().strip()
        extract_pattern_prompt = self.extract_pattern_prompt_input.toPlainText().strip()
        
        self.db.set_setting('fabric_replace_prompt', fabric_replace_prompt)
        self.db.set_setting('print_replace_prompt', print_replace_prompt)
        self.db.set_setting('text_to_style_prompt', text_to_style_prompt)
        self.db.set_setting('extract_pattern_prompt', extract_pattern_prompt)
        QMessageBox.information(self, '成功', '系统提示词保存成功！')
    
    def save_api_key(self):
        """保存双通道 API Key 到数据库（生图固定走云雾）。"""
        yunwu_api_key = self.yunwu_api_key_input.text().strip()
        bailian_api_key = self.bailian_api_key_input.text().strip()

        self.db.set_setting('model_provider', 'yunwu')
        self.db.set_setting('yunwu_api_key', yunwu_api_key)
        self.db.set_setting('bailian_api_key', bailian_api_key)
        self.db.set_setting('api_key', yunwu_api_key)
        QMessageBox.information(self, '成功', 'API Key 配置保存成功！')
    
    def save_cost(self):
        """保存2K/4K每张生成图片消耗的点数设置到数据库。"""
        cost_2k = self.cost_input_2k.value()
        cost_4k = self.cost_input_4k.value()
        self.db.set_setting('generation_cost_2k', str(cost_2k))
        self.db.set_setting('generation_cost_4k', str(cost_4k))
        self.db.set_setting('generation_cost', str(cost_2k))
        QMessageBox.information(self, '成功', '2K/4K 生成点数设置保存成功！')
