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
                             QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog, QSpinBox,
                             QMenu)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPalette
import sys
import csv
from datetime import datetime
from database import DB_PATH, DATA_DIR


class AppleSidebarButton(QPushButton):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        if sys.platform.startswith('win'):
            self.setFixedHeight(42)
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
            self.setFixedHeight(42)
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
        if sys.platform.startswith('win'):
            self.setFont(QFont('Microsoft YaHei', 12))
            self.setFixedHeight(48)
        else:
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

    def __init__(self, db, api_client=None):
        super().__init__()
        self.db = db       # Database 实例，所有数据库操作通过此对象完成
        self.api_client = api_client
        self.api_base_url = ''
        self._suppress_init_warnings = True
        if self.api_client is not None:
            self.api_base_url = str(getattr(self.api_client, 'base_url', '') or '').strip()
        self.init_ui()
        self._suppress_init_warnings = False
        self.apply_apple_theme()

    def set_api_client(self, api_client):
        """登录会话更新时同步 API 客户端（token/base_url）。"""
        self.api_client = api_client
        self.api_base_url = ''
        if self.api_client is not None:
            self.api_base_url = str(getattr(self.api_client, 'base_url', '') or '').strip()
    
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
        self.settings_page = self.create_settings_page()
        self.users_page = self.create_users_page()
        self.suppliers_page = self.create_simple_page('供应商审核')
        self.fabrics_page = self.create_simple_page('面料审核')
        self.transactions_page = self.create_transactions_page()
        self.cards_page = self.create_cards_page()
        self.security_page = self.create_security_page()
        
        self.content_area.addWidget(self.settings_page)
        self.content_area.addWidget(self.users_page)
        self.content_area.addWidget(self.suppliers_page)
        self.content_area.addWidget(self.fabrics_page)
        self.content_area.addWidget(self.transactions_page)
        self.content_area.addWidget(self.cards_page)
        self.content_area.addWidget(self.security_page)
        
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
        role_label.setStyleSheet('color: #5F5F5F;')
        user_layout.addWidget(role_label)

        auth_source = self.api_base_url if self.api_base_url else '本地模式（未配置线上API）'
        auth_source_label = QLabel(f'认证源: {auth_source}')
        auth_source_label.setWordWrap(True)
        auth_source_label.setFont(QFont('Microsoft YaHei' if sys.platform.startswith('win') else '.AppleSystemUIFont', 10))
        auth_source_label.setStyleSheet('color: #6750A4;')
        user_layout.addWidget(auth_source_label)

        db_path_label = QLabel(f'本地缓存库: {DB_PATH}')
        db_path_label.setWordWrap(True)
        db_path_label.setFont(QFont('Microsoft YaHei' if sys.platform.startswith('win') else '.AppleSystemUIFont', 10))
        db_path_label.setStyleSheet('color: #5F5F5F;')
        user_layout.addWidget(db_path_label)

        data_dir_label = QLabel(f'本地数据目录: {DATA_DIR}')
        data_dir_label.setWordWrap(True)
        data_dir_label.setFont(QFont('Microsoft YaHei' if sys.platform.startswith('win') else '.AppleSystemUIFont', 10))
        data_dir_label.setStyleSheet('color: #5F5F5F;')
        user_layout.addWidget(data_dir_label)
        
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
            ('系统设置', 0),
            ('用户管理', 1),
            ('供应商审核', 2),
            ('面料审核', 3),
            ('交易记录', 4),
            ('卡密管理', 5),
            ('安全看板', 6)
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
        if index == 5 and hasattr(self, 'refresh_cards_table'):
            self.refresh_cards_table()
        if index == 6 and hasattr(self, 'refresh_security_board'):
            self.refresh_security_board()

    def _warn(self, message):
        if getattr(self, '_suppress_init_warnings', False):
            return
        QMessageBox.warning(self, '提示', message)
    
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
        self.users_table.setColumnCount(9)
        self.users_table.setHorizontalHeaderLabels(['ID', '用户名', '邮箱', '余额', '角色', '状态', '最近登录', '最近使用', '注册时间'])
        self.users_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.users_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.users_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.users_table.customContextMenuRequested.connect(self.show_user_row_menu)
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
        self.topup_amount_input.setFixedHeight(48)  # UI-005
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
        users = []
        if self.api_client:
            ok, resp = self.api_client.admin_get_users()
            if ok:
                users = (resp or {}).get('items', []) or []
            else:
                self._warn(f'获取用户列表失败：{resp}')
                users = []
        else:
            users = self.db.get_all_users()

        self.users_table.setRowCount(len(users))
        for r, u in enumerate(users):
            getter = (u.get if isinstance(u, dict) else (lambda k, d=None: u[k] if k in u.keys() else d))
            is_admin = int((getter('is_admin', 0)) or 0)
            is_active = int((getter('is_active', 1)) or 0)
            role = '管理员' if is_admin == 1 else '普通用户'
            status = '正常' if is_active == 1 else '已冻结'
            values = [
                str(getter('id', '') or ''),
                str(getter('username', '') or ''),
                str(getter('email', '') or ''),
                f"{float(getter('balance', 0) or 0):.2f}",
                role,
                status,
                str(getter('last_login_at', '') or '-'),
                str(getter('last_active_at', '') or '-'),
                str(getter('created_at', '') or ''),
            ]
            for c, v in enumerate(values):
                item = QTableWidgetItem(v)
                self.users_table.setItem(r, c, item)
            id_item = self.users_table.item(r, 0)
            if id_item is not None:
                id_item.setData(Qt.UserRole, {
                    'id': int(getter('id', 0) or 0),
                    'is_admin': is_admin,
                    'is_active': is_active,
                    'username': str(getter('username', '') or ''),
                })

    def show_user_row_menu(self, pos):
        row = self.users_table.rowAt(pos.y())
        if row < 0:
            return
        id_item = self.users_table.item(row, 0)
        if not id_item:
            return
        meta = id_item.data(Qt.UserRole) or {}
        user_id = int(meta.get('id', 0) or 0)
        if user_id <= 0:
            return
        is_admin = int(meta.get('is_admin', 0) or 0) == 1
        is_active = int(meta.get('is_active', 1) or 1) == 1

        menu = QMenu(self)
        if is_admin:
            admin_tip = menu.addAction('管理员账号不可冻结')
            admin_tip.setEnabled(False)
        else:
            toggle_text = '冻结用户' if is_active else '解冻用户'
            toggle_action = menu.addAction(toggle_text)
            chosen = menu.exec_(self.users_table.viewport().mapToGlobal(pos))
            if chosen == toggle_action:
                self.toggle_user_active(user_id, want_freeze=is_active)
                return
            return
        menu.exec_(self.users_table.viewport().mapToGlobal(pos))

    def toggle_user_active(self, user_id, want_freeze=True):
        action_text = '冻结' if want_freeze else '解冻'
        if QMessageBox.question(self, '确认操作', f'确定要{action_text}用户 ID {user_id} 吗？') != QMessageBox.Yes:
            return

        if self.api_client:
            ok, resp = self.api_client.admin_toggle_user_active(user_id)
            if not ok:
                QMessageBox.warning(self, '提示', f'{action_text}失败：{resp}')
                return
            self.refresh_users_table()
            QMessageBox.information(self, '成功', f'用户已{action_text}')
            return

        user = self.db.get_user_by_id(user_id)
        if not user:
            QMessageBox.warning(self, '提示', '用户不存在')
            return
        if int(user['is_admin'] or 0) == 1:
            QMessageBox.warning(self, '提示', '管理员账号不可冻结')
            return
        self.db.toggle_user_active(user_id)
        self.refresh_users_table()
        QMessageBox.information(self, '成功', f'用户已{action_text}')

    def admin_topup_user(self):
        uid_txt = self.topup_user_id_input.text().strip()
        if not uid_txt.isdigit():
            QMessageBox.warning(self, '提示', '请输入有效的用户ID')
            return
        user_id = int(uid_txt)

        amount = float(self.topup_amount_input.value() or 0)
        if amount <= 0:
            QMessageBox.warning(self, '提示', '充值点数必须大于0')
            return

        username = str(user_id)
        if self.api_client:
            ok, resp = self.api_client.admin_topup_user(user_id, amount, '管理员手动充值')
            if not ok:
                QMessageBox.warning(self, '提示', f'充值失败：{resp}')
                return
            self.refresh_users_table()
            if hasattr(self, 'refresh_transactions_table'):
                self.refresh_transactions_table()
            QMessageBox.information(self, '成功', f"已为用户ID {user_id} 充值 {amount:.2f} 点")
            return

        user = self.db.get_user_by_id(user_id)
        if not user:
            QMessageBox.warning(self, '提示', '用户不存在')
            return
        username = str(user['username'] or user_id)
        self.db.update_user_balance(user_id, amount)
        self.db.add_transaction(user_id, 'recharge', amount, '管理员手动充值')
        self.refresh_users_table()
        if hasattr(self, 'refresh_transactions_table'):
            self.refresh_transactions_table()
        QMessageBox.information(self, '成功', f"已为用户 {username} 充值 {amount:.2f} 点")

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
        txs = []
        if self.api_client:
            ok, resp = self.api_client.admin_get_transactions(limit=None)
            if ok:
                txs = (resp or {}).get('items', []) or []
            else:
                self._warn(f'获取交易记录失败：{resp}')
                txs = []
        else:
            txs = self.db.get_all_transactions(limit=None)

        self.transactions_table.setRowCount(len(txs))
        for r, tx in enumerate(txs):
            tx_type = (tx.get('type') if isinstance(tx, dict) else tx['type']) or ''
            if tx_type == 'recharge':
                tx_type = '充值'
            elif tx_type in ('consume', 'preconsume'):
                tx_type = '消费'
            elif tx_type == 'refund':
                tx_type = '返还'
            values = [
                str((tx.get('created_at') if isinstance(tx, dict) else tx['created_at']) or ''),
                str((tx.get('username') if isinstance(tx, dict) else tx['username']) or ''),
                str(tx_type),
                f"{float((tx.get('amount') if isinstance(tx, dict) else tx['amount']) or 0):+.2f}",
                str((tx.get('description') if isinstance(tx, dict) else tx['description']) or ''),
                str((tx.get('id') if isinstance(tx, dict) else tx['id']) or ''),
            ]
            for c, v in enumerate(values):
                self.transactions_table.setItem(r, c, QTableWidgetItem(v))

    def create_cards_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)

        title = QLabel('卡密管理')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        card = AppleCard()
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(14)

        row = QHBoxLayout()
        row.setSpacing(10)

        row.addWidget(QLabel('面额'))
        self.card_amount_box = QComboBox()
        self.card_amount_box.addItems(['50', '100', '500'])
        self.card_amount_box.setFixedWidth(120)
        self.card_amount_box.setFixedHeight(48)  # UI-005
        self.card_amount_box.setStyleSheet('QComboBox{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        self.card_amount_box.currentTextChanged.connect(lambda _: self.refresh_cards_table())
        row.addWidget(self.card_amount_box)

        row.addWidget(QLabel('数量'))
        self.card_count_spin = QSpinBox()
        self.card_count_spin.setRange(1, 10000)
        self.card_count_spin.setValue(100)
        self.card_count_spin.setFixedWidth(120)
        self.card_count_spin.setFixedHeight(48)  # UI-005
        self.card_count_spin.setStyleSheet('QSpinBox{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        row.addWidget(self.card_count_spin)

        row.addWidget(QLabel('搜索卡号'))
        self.card_search_input = QLineEdit()
        self.card_search_input.setPlaceholderText('输入完整/部分卡号')
        self.card_search_input.setFixedWidth(220)
        self.card_search_input.setFixedHeight(48)  # UI-005
        self.card_search_input.setStyleSheet('QLineEdit{background:#F6F1FA;border:1px solid #E0D7EA;border-radius:8px;padding:0 10px;}')
        self.card_search_input.textChanged.connect(lambda _: self.refresh_cards_table())
        row.addWidget(self.card_search_input)

        gen_btn = AppleButton('生成卡密', '#34C759')
        gen_btn.setFixedWidth(140)
        gen_btn.clicked.connect(self.generate_cards)
        row.addWidget(gen_btn)

        export_btn = AppleButton('导出卡号', '#6750A4')
        export_btn.setFixedWidth(140)
        export_btn.clicked.connect(self.export_cards)
        row.addWidget(export_btn)

        row.addStretch()
        card_layout.addLayout(row)

        self.cards_table = QTableWidget()
        self.cards_table.setColumnCount(5)
        self.cards_table.setHorizontalHeaderLabels(['卡密', '面额', '状态', '使用时间', '创建时间'])
        self.cards_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.cards_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.cards_table.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        self.cards_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.cards_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.cards_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.cards_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.cards_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.cards_table.setColumnWidth(0, 320)
        self.cards_table.setStyleSheet('QTableWidget{background:#FFFBFE;border:1px solid #E0D7EA;border-radius:10px;} QHeaderView::section{background:#F6F1FA;border:none;padding:8px;font-weight:600;color:#4B5563;}')
        card_layout.addWidget(self.cards_table)

        card.setLayout(card_layout)
        layout.addWidget(card)
        widget.setLayout(layout)

        self.refresh_cards_table()
        return widget

    def refresh_cards_table(self):
        amount = float(self.card_amount_box.currentText() or 50)
        keyword = self.card_search_input.text().strip() if hasattr(self, 'card_search_input') else ''

        cards = []
        if self.api_client:
            ok, resp = self.api_client.admin_get_cards(amount=amount, keyword=keyword)
            if ok:
                cards = (resp or {}).get('items', []) or []
            else:
                self._warn(f'获取卡密列表失败：{resp}')
                cards = []
        else:
            cards = self.db.search_recharge_cards(keyword=keyword, amount=amount)

        self.cards_table.setRowCount(len(cards))
        now = datetime.now()
        for r, c in enumerate(cards):
            used_at = (c.get('used_at') if isinstance(c, dict) else c['used_at']) or ''
            status = (c.get('status') if isinstance(c, dict) else c['status']) or 'unused'
            if status == 'unused':
                status_text = '未使用'
            else:
                status_text = '已使用'
                if used_at:
                    try:
                        used_dt = datetime.strptime(str(used_at), '%Y-%m-%d %H:%M:%S')
                        mins = int((now - used_dt).total_seconds() // 60)
                        if mins < 60:
                            status_text = f'已使用（{mins}分钟前）'
                        elif mins < 1440:
                            status_text = f'已使用（{mins // 60}小时前）'
                        else:
                            status_text = f'已使用（{mins // 1440}天前）'
                    except Exception:
                        status_text = '已使用'

            values = [
                str((c.get('card_code') if isinstance(c, dict) else c['card_code']) or ''),
                f"{float((c.get('amount') if isinstance(c, dict) else c['amount']) or 0):.0f}",
                status_text,
                str(used_at),
                str((c.get('created_at') if isinstance(c, dict) else c['created_at']) or ''),
            ]
            for col, val in enumerate(values):
                self.cards_table.setItem(r, col, QTableWidgetItem(val))

    def generate_cards(self):
        amount = float(self.card_amount_box.currentText() or 50)
        count = int(self.card_count_spin.value() or 0)
        if count <= 0:
            QMessageBox.warning(self, '提示', '生成数量必须大于0')
            return

        if self.api_client:
            ok, resp = self.api_client.admin_generate_cards(amount, count)
            if not ok:
                QMessageBox.warning(self, '提示', f'生成失败：{resp}')
                return
            created = int((resp or {}).get('created', 0) or 0)
            self.refresh_cards_table()
            QMessageBox.information(self, '完成', f'已生成 {created} 张 {int(amount)} 点卡密。')
            return

        created = self.db.batch_create_recharge_cards(amount, count)
        self.refresh_cards_table()
        QMessageBox.information(self, '完成', f'已生成 {created} 张 {int(amount)} 点卡密。')

    def export_cards(self):
        amount = float(self.card_amount_box.currentText() or 50)
        cards = []
        if self.api_client:
            ok, resp = self.api_client.admin_get_cards(amount=amount, keyword='')
            if not ok:
                QMessageBox.warning(self, '提示', f'获取卡密失败：{resp}')
                return
            cards = (resp or {}).get('items', []) or []
        else:
            cards = self.db.get_recharge_cards_by_amount(amount)

        if not cards:
            QMessageBox.information(self, '提示', '当前面额暂无可导出卡密。')
            return

        path, _ = QFileDialog.getSaveFileName(self, '导出卡密', f'cards_{int(amount)}.csv', 'CSV 文件 (*.csv)')
        if not path:
            return

        with open(path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['card_code', 'amount', 'status', 'used_at', 'created_at'])
            for c in cards:
                writer.writerow([
                    (c.get('card_code') if isinstance(c, dict) else c['card_code']) or '',
                    float((c.get('amount') if isinstance(c, dict) else c['amount']) or 0),
                    (c.get('status') if isinstance(c, dict) else c['status']) or 'unused',
                    (c.get('used_at') if isinstance(c, dict) else c['used_at']) or '',
                    (c.get('created_at') if isinstance(c, dict) else c['created_at']) or ''
                ])
        QMessageBox.information(self, '导出成功', f'已导出 {len(cards)} 条卡密到：\n{path}')

    def create_security_page(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(20)

        title = QLabel('安全看板')
        title.setFont(QFont('.AppleSystemUIFont', 24, QFont.Bold))
        layout.addWidget(title)

        hint = QLabel('用于观察近期登录失败、充值失败及可疑来源 IP。')
        hint.setStyleSheet('color:#6B7280;')
        layout.addWidget(hint)

        summary_card = AppleCard()
        summary_layout = QHBoxLayout()
        summary_layout.setContentsMargins(16, 16, 16, 16)
        summary_layout.setSpacing(12)
        self.sec_login_failed_label = QLabel('登录失败(60m): 0')
        self.sec_redeem_failed_label = QLabel('充值失败(60m): 0')
        self.sec_top_ip_label = QLabel('TOP IP: -')
        for w in [self.sec_login_failed_label, self.sec_redeem_failed_label, self.sec_top_ip_label]:
            w.setStyleSheet('font-size:14px;color:#111827;font-weight:600;')
            summary_layout.addWidget(w)
        summary_layout.addStretch()
        refresh_btn = AppleButton('刷新安全数据', '#6750A4')
        refresh_btn.clicked.connect(self.refresh_security_board)
        summary_layout.addWidget(refresh_btn)
        summary_card.setLayout(summary_layout)
        layout.addWidget(summary_card)

        self.security_ip_table = QTableWidget()
        self.security_ip_table.setColumnCount(2)
        self.security_ip_table.setHorizontalHeaderLabels(['可疑IP', '失败次数(60m)'])
        self.security_ip_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.security_ip_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.security_ip_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.security_ip_table.setStyleSheet('QTableWidget{background:#FFFBFE;border:1px solid #E0D7EA;border-radius:10px;} QHeaderView::section{background:#F6F1FA;border:none;padding:8px;font-weight:600;color:#4B5563;}')
        layout.addWidget(self.security_ip_table, 1)

        self.security_events_table = QTableWidget()
        self.security_events_table.setColumnCount(6)
        self.security_events_table.setHorizontalHeaderLabels(['时间', '来源', '主体', '结果', '原因', 'IP'])
        self.security_events_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.security_events_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.security_events_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.security_events_table.setStyleSheet('QTableWidget{background:#FFFBFE;border:1px solid #E0D7EA;border-radius:10px;} QHeaderView::section{background:#F6F1FA;border:none;padding:8px;font-weight:600;color:#4B5563;}')
        layout.addWidget(self.security_events_table, 2)

        widget.setLayout(layout)
        self.refresh_security_board()
        return widget

    def refresh_security_board(self):
        overview = {}
        top_ips = []
        events = []

        if self.api_client:
            ok_o, resp_o = self.api_client.admin_security_overview(minutes=60)
            ok_i, resp_i = self.api_client.admin_security_top_ips(minutes=60, limit=10)
            ok_e, resp_e = self.api_client.admin_security_events(minutes=60, limit=100)
            if not ok_o:
                self._warn(f'获取安全概览失败：{resp_o}')
            else:
                overview = (resp_o or {}).get('data', {}) or {}
            if not ok_i:
                self._warn(f'获取可疑IP失败：{resp_i}')
            else:
                top_ips = (resp_i or {}).get('items', []) or []
            if not ok_e:
                self._warn(f'获取安全事件失败：{resp_e}')
            else:
                events = (resp_e or {}).get('items', []) or []
        else:
            overview = self.db.get_security_overview(minutes=60)
            top_ips = self.db.get_top_attack_ips(minutes=60, limit=10)
            events = self.db.get_recent_security_events(minutes=60, limit=100)

        self.sec_login_failed_label.setText(f"登录失败(60m): {int(overview.get('login_failed', 0) or 0)}")
        self.sec_redeem_failed_label.setText(f"充值失败(60m): {int(overview.get('redeem_failed', 0) or 0)}")

        if top_ips:
            self.sec_top_ip_label.setText(f"TOP IP: {top_ips[0].get('ip', '-')} ({int(top_ips[0].get('cnt', 0) or 0)})")
        else:
            self.sec_top_ip_label.setText('TOP IP: -')

        self.security_ip_table.setRowCount(len(top_ips))
        for r, row in enumerate(top_ips):
            self.security_ip_table.setItem(r, 0, QTableWidgetItem(str(row.get('ip', '') or '')))
            self.security_ip_table.setItem(r, 1, QTableWidgetItem(str(int(row.get('cnt', 0) or 0))))

        self.security_events_table.setRowCount(len(events))
        for r, e in enumerate(events):
            result = '成功' if int(e.get('success', 0) or 0) == 1 else '失败'
            vals = [
                str(e.get('created_at', '') or ''),
                str(e.get('source', '') or ''),
                str(e.get('principal', '') or ''),
                result,
                str(e.get('reason', '') or ''),
                str(e.get('ip', '') or ''),
            ]
            for c, v in enumerate(vals):
                self.security_events_table.setItem(r, c, QTableWidgetItem(v))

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
        placeholder.setStyleSheet('color: #5F5F5F;')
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
        prompt_enhance_tip.setStyleSheet('color:#5F5F5F;')
        form_layout.addWidget(prompt_enhance_tip)
        
        api_label = QLabel('API Key 设置（分开保存）')
        api_label.setFont(QFont('.AppleSystemUIFont', 13, QFont.Medium))
        form_layout.addWidget(api_label)

        yunwu_key_label = QLabel('云雾 API Key')
        yunwu_key_label.setFont(QFont('.AppleSystemUIFont', 12))
        yunwu_key_label.setStyleSheet('color: #5F5F5F;')
        form_layout.addWidget(yunwu_key_label)
        self.yunwu_api_key_input = AppleInput()
        self.yunwu_api_key_input.setPlaceholderText('请输入云雾 API Key')
        self.yunwu_api_key_input.setEchoMode(QLineEdit.Password)
        form_layout.addWidget(self.yunwu_api_key_input)

        bailian_key_label = QLabel('阿里百炼 API Key')
        bailian_key_label.setFont(QFont('.AppleSystemUIFont', 12))
        bailian_key_label.setStyleSheet('color: #5F5F5F;')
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
        self.cost_input_2k.setFixedHeight(48)  # UI-005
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
        self.cost_input_4k.setFixedHeight(48)  # UI-005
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
        fabric_replace_prompt_label.setStyleSheet('color: #5F5F5F;')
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
        print_replace_prompt_label.setStyleSheet('color: #5F5F5F;')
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
        text_to_style_prompt_label.setStyleSheet('color: #5F5F5F;')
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
        extract_pattern_prompt_label.setStyleSheet('color: #5F5F5F;')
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
        """从服务端/本地读取当前配置并填充到表单控件中（窗口初始化时调用）。"""
        settings_map = {}
        if self.api_client:
            ok, resp = self.api_client.admin_get_settings()
            if ok:
                items = (resp or {}).get('items', []) or []
                settings_map = {str(i.get('key', '')): str(i.get('value', '')) for i in items if isinstance(i, dict)}
            else:
                self._warn(f'获取系统配置失败：{resp}')

        def getv(key, default=''):
            if settings_map:
                return settings_map.get(key, default)
            return self.db.get_setting(key, default)

        yunwu_api_key = getv('yunwu_api_key', getv('api_key', ''))
        bailian_api_key = getv('bailian_api_key', '')
        cost_2k = getv('generation_cost_2k', getv('generation_cost', 1.0))
        cost_4k = getv('generation_cost_4k', getv('generation_cost', 1.0))
        fabric_replace_prompt = getv('fabric_replace_prompt', '')
        print_replace_prompt = getv('print_replace_prompt', '')
        text_to_style_prompt = getv('text_to_style_prompt', '')
        extract_pattern_prompt = getv('extract_pattern_prompt', '')

        self.model_combo.setCurrentIndex(0)
        self.yunwu_api_key_input.setText(str(yunwu_api_key or ''))
        self.bailian_api_key_input.setText(str(bailian_api_key or ''))
        self.cost_input_2k.setValue(float(cost_2k or 0))
        self.cost_input_4k.setValue(float(cost_4k or 0))
        self.fabric_replace_prompt_input.setPlainText(str(fabric_replace_prompt or ''))
        self.print_replace_prompt_input.setPlainText(str(print_replace_prompt or ''))
        self.text_to_style_prompt_input.setPlainText(str(text_to_style_prompt or ''))
        self.extract_pattern_prompt_input.setPlainText(str(extract_pattern_prompt or ''))
    
    def save_prompts(self):
        """将四个功能的系统提示词保存到服务端/本地 settings。"""
        fabric_replace_prompt = self.fabric_replace_prompt_input.toPlainText().strip()
        print_replace_prompt = self.print_replace_prompt_input.toPlainText().strip()
        text_to_style_prompt = self.text_to_style_prompt_input.toPlainText().strip()
        extract_pattern_prompt = self.extract_pattern_prompt_input.toPlainText().strip()

        if self.api_client:
            pairs = [
                ('fabric_replace_prompt', fabric_replace_prompt),
                ('print_replace_prompt', print_replace_prompt),
                ('text_to_style_prompt', text_to_style_prompt),
                ('extract_pattern_prompt', extract_pattern_prompt),
            ]
            for k, v in pairs:
                ok, resp = self.api_client.admin_set_setting(k, v)
                if not ok:
                    self._warn(f'保存失败（{k}）：{resp}')
                    return
            QMessageBox.information(self, '成功', '系统提示词保存成功！')
            return

        self.db.set_setting('fabric_replace_prompt', fabric_replace_prompt)
        self.db.set_setting('print_replace_prompt', print_replace_prompt)
        self.db.set_setting('text_to_style_prompt', text_to_style_prompt)
        self.db.set_setting('extract_pattern_prompt', extract_pattern_prompt)
        QMessageBox.information(self, '成功', '系统提示词保存成功！')
    
    def save_api_key(self):
        """保存双通道 API Key 到服务端/本地（生图固定走云雾）。"""
        yunwu_api_key = self.yunwu_api_key_input.text().strip()
        bailian_api_key = self.bailian_api_key_input.text().strip()

        if self.api_client:
            pairs = [
                ('model_provider', 'yunwu'),
                ('yunwu_api_key', yunwu_api_key),
                ('bailian_api_key', bailian_api_key),
                ('api_key', yunwu_api_key),
            ]
            for k, v in pairs:
                ok, resp = self.api_client.admin_set_setting(k, v)
                if not ok:
                    self._warn(f'保存失败（{k}）：{resp}')
                    return
            QMessageBox.information(self, '成功', 'API Key 配置保存成功！')
            return

        self.db.set_setting('model_provider', 'yunwu')
        self.db.set_setting('yunwu_api_key', yunwu_api_key)
        self.db.set_setting('bailian_api_key', bailian_api_key)
        self.db.set_setting('api_key', yunwu_api_key)
        QMessageBox.information(self, '成功', 'API Key 配置保存成功！')
    
    def save_cost(self):
        """保存2K/4K每张生成图片消耗的点数设置到服务端/本地。"""
        cost_2k = self.cost_input_2k.value()
        cost_4k = self.cost_input_4k.value()

        if self.api_client:
            pairs = [
                ('generation_cost_2k', str(cost_2k)),
                ('generation_cost_4k', str(cost_4k)),
                ('generation_cost', str(cost_2k)),
            ]
            for k, v in pairs:
                ok, resp = self.api_client.admin_set_setting(k, v)
                if not ok:
                    QMessageBox.warning(self, '提示', f'保存失败（{k}）：{resp}')
                    return
            QMessageBox.information(self, '成功', '2K/4K 生成点数设置保存成功！')
            return

        self.db.set_setting('generation_cost_2k', str(cost_2k))
        self.db.set_setting('generation_cost_4k', str(cost_4k))
        self.db.set_setting('generation_cost', str(cost_2k))
        QMessageBox.information(self, '成功', '2K/4K 生成点数设置保存成功！')
