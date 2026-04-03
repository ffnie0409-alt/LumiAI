# ============================================================
# main.py — 程序入口文件
# 职责：
#   1. 初始化数据库和 AI 模型
#   2. 创建 QApplication 和主窗口堆栈（QStackedWidget）
#   3. 管理登录窗口 → 主功能窗口 / 管理员后台 / 供应商窗口的切换
# ============================================================

import sys
import os
from PyQt5.QtWidgets import QApplication, QStackedWidget, QMessageBox
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from database import Database
from ai_model import AIModel
from updater import check_for_update
from ui import LoginWindow, MainWindow, SupplierWindow, AdminWindow

APP_VERSION = '1.0.0'


class AppController:
    """
    应用主控制器
    - 统一管理所有顶级窗口的创建与切换
    - 通过 QStackedWidget 在同一个窗口容器内切换不同页面
    - 监听 login_success / logout 信号来驱动页面跳转
    """

    def __init__(self):
        # ── 1. 初始化数据库（自动建表、创建默认管理员）──────────────
        self.db = Database()
        self.db.init_db()

        # ── 2. 初始化 AI 模型（从数据库读取 API Key 和模型提供商）──
        self.ai_model = None
        self.init_ai_model()

        self.app_version = APP_VERSION
        self.update_manifest_url = self.db.get_setting('update_manifest_url', '')

        # ── 3. 创建 Qt 应用实例 ────────────────────────────────────
        self.app = QApplication(sys.argv)
        self.app.setApplicationName('兔线')   # 任务栏/标题栏显示名称
        self.app.setStyle('Fusion')            # 使用 Fusion 风格作为基础，再叠加自定义样式

        # ── 4. 创建窗口堆栈容器（所有页面共用这一个顶层窗口）────────
        self.stack = QStackedWidget()

        # ── 5. 创建登录窗口，并监听登录成功信号 ──────────────────────
        self.login_window = LoginWindow(self.db)
        self.login_window.login_success.connect(self.on_login_success)

        # 其他窗口懒加载（用户登录后才创建，节省启动时间）
        self.main_window = None       # 普通用户主功能窗口
        self.supplier_window = None   # 供应商窗口
        self.admin_window = None      # 管理员后台窗口

        # ── 6. 将登录窗口加入堆栈并显示 ──────────────────────────────
        self.stack.addWidget(self.login_window)
        self.stack.setCurrentWidget(self.login_window)
        self.stack.show()

        # 启动后静默检查更新（不阻塞）
        QTimer.singleShot(1200, self.silent_check_update)

    def _get_prompt_templates(self):
        """读取当前系统提示词模板配置。"""
        return {
            'fabric_replace_prompt': self.db.get_setting('fabric_replace_prompt', ''),
            'print_replace_prompt': self.db.get_setting('print_replace_prompt', ''),
            'text_to_style_prompt': self.db.get_setting('text_to_style_prompt', ''),
            'extract_pattern_prompt': self.db.get_setting('extract_pattern_prompt', ''),
        }

    def init_ai_model(self):
        """
        从数据库读取当前 AI 配置并初始化模型实例。
        每次用户登录主功能页时也会重新调用，确保后台修改 API Key 后立即生效。
        """
        model_provider = 'yunwu'  # 生图固定云雾
        yunwu_api_key = self.db.get_setting('yunwu_api_key', self.db.get_setting('api_key', ''))
        bailian_api_key = self.db.get_setting('bailian_api_key', '')
        api_key = yunwu_api_key
        prompt_templates = self._get_prompt_templates()
        self.ai_model = AIModel(
            api_key=api_key,
            model_provider=model_provider,
            prompt_templates=prompt_templates,
            yunwu_api_key=yunwu_api_key,
            bailian_api_key=bailian_api_key,
        )

    def on_login_success(self, login_data):
        """
        登录成功回调。
        login_data 格式：
            {
                'type': 'user' | 'supplier' | 'admin',
                'data': <sqlite3.Row 或 dict>,
                'is_admin': True | False   # 仅 type=='user' 时有效
            }
        根据登录类型决定显示哪个窗口。
        """
        login_type = login_data['type']
        data = login_data['data']
        is_admin = login_data.get('is_admin', False)

        if login_type == 'user':
            if is_admin:
                # ── 管理员登录 → 管理员后台 ──────────────────────────
                if not self.admin_window:
                    # 首次创建管理员窗口
                    self.admin_window = AdminWindow(self.db)
                    self.admin_window.logout.connect(self.on_logout)
                    self.stack.addWidget(self.admin_window)
                self.stack.setCurrentWidget(self.admin_window)
                self.stack.setMinimumSize(1200, 800)
            else:
                # ── 普通用户登录 → 主功能窗口 ────────────────────────
                # 每次进入都刷新模型配置，确保后台修改 API Key 后立即生效
                self.init_ai_model()
                if not self.main_window:
                    # 首次创建主功能窗口，传入用户数据
                    self.main_window = MainWindow(self.db, self.ai_model, data, update_check_fn=self.check_update_once)
                    self.main_window.logout.connect(self.on_logout)
                    self.stack.addWidget(self.main_window)
                else:
                    # 已存在则刷新 ai_model 引用，并同步最新模板
                    self.main_window.ai_model = self.ai_model
                    if hasattr(self.main_window, 'sync_prompt_templates'):
                        self.main_window.sync_prompt_templates()
                self.stack.setCurrentWidget(self.main_window)
                self.stack.setMinimumSize(1200, 800)

        elif login_type == 'supplier':
            # ── 供应商登录 → 供应商窗口 ──────────────────────────────
            if not self.supplier_window:
                self.supplier_window = SupplierWindow(self.db, data)
                self.supplier_window.logout.connect(self.on_logout)
                self.stack.addWidget(self.supplier_window)
            self.stack.setCurrentWidget(self.supplier_window)
            self.stack.setMinimumSize(1000, 700)

        elif login_type == 'admin':
            # ── 直接以管理员类型登录（兼容旧逻辑）────────────────────
            if not self.admin_window:
                self.admin_window = AdminWindow(self.db)
                self.admin_window.logout.connect(self.on_logout)
                self.stack.addWidget(self.admin_window)
            self.stack.setCurrentWidget(self.admin_window)
            self.stack.setMinimumSize(1200, 800)

    def on_logout(self):
        """
        退出登录回调。
        销毁当前所有功能窗口，回到登录页，重置窗口大小。
        下次登录时窗口会重新创建（保证数据刷新）。
        """
        # 回到登录窗口
        self.stack.setCurrentWidget(self.login_window)
        self.stack.setMinimumSize(500, 600)

        # 清空窗口引用（下次登录重新创建）
        self.main_window = None
        self.supplier_window = None
        self.admin_window = None

        # 从堆栈中移除并销毁所有非登录窗口（释放内存）
        for i in range(self.stack.count() - 1, 0, -1):
            widget = self.stack.widget(i)
            if widget:
                self.stack.removeWidget(widget)
                widget.deleteLater()

    def check_update_once(self):
        manifest_url = str(self.db.get_setting('update_manifest_url', self.update_manifest_url or '') or '').strip()
        if not manifest_url:
            return {'ok': False, 'reason': 'manifest_not_configured'}
        return check_for_update(self.app_version, manifest_url)

    def silent_check_update(self):
        result = self.check_update_once()
        if result.get('ok') and result.get('has_update'):
            remote_version = result.get('remote_version', '')
            notes = result.get('notes', '')
            download_url = result.get('download_url', '')
            msg = f'发现新版本：{remote_version}\n\n{notes or ""}'
            if download_url:
                msg += f'\n\n下载地址：\n{download_url}'
            QMessageBox.information(self.stack, '发现新版本', msg)


def main():
    """
    程序入口函数。
    1. 确保必要目录存在
    2. 创建 AppController（内部创建 QApplication）
    3. 进入 Qt 事件循环
    """
    # 确保旧版兼容目录存在（部分代码仍会写入这些目录）
    os.makedirs('generated_images', exist_ok=True)
    os.makedirs('fabrics', exist_ok=True)

    # 创建主控制器（会自动创建并显示登录窗口）
    controller = AppController()

    # 进入 Qt 事件循环，直到窗口关闭
    sys.exit(controller.app.exec_())


if __name__ == '__main__':
    main()
