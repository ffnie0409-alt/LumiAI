# ============================================================
# main.py — 程序入口文件
# 职责：
#   1. 初始化数据库和 AI 模型
#   2. 创建 QApplication 和主窗口堆栈（QStackedWidget）
#   3. 管理登录窗口 → 主功能窗口 / 管理员后台 / 供应商窗口的切换
# ============================================================

import sys
import os
import tempfile
import webbrowser
import requests
import subprocess
from datetime import datetime


def _resolve_runtime_dir() -> str:
    """统一运行目录：源码运行与打包运行尽量保持一致。"""
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'LumiAI')
    if sys.platform == 'darwin':
        return os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', 'LumiAI')
    return os.path.join(os.path.expanduser('~'), '.lumi_ai')


# 统一切换到用户可写目录（源码/打包都一致），避免相对路径和写入位置不一致
RUNTIME_DIR = _resolve_runtime_dir()
os.makedirs(RUNTIME_DIR, exist_ok=True)
os.chdir(RUNTIME_DIR)

from PyQt5.QtWidgets import QApplication, QStackedWidget, QMessageBox
from PyQt5.QtCore import Qt, QTimer, QT_VERSION_STR, PYQT_VERSION_STR, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QIcon

from database import Database
from ai_model import AIModel
from updater import check_for_update
from ui import LoginWindow, MainWindow, SupplierWindow, AdminWindow

APP_VERSION = '1.0.1'
BUILD_TIME = datetime.now().strftime('%Y-%m-%d %H:%M:%S')


class UpdateDownloadWorker(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, download_url):
        super().__init__()
        self.download_url = str(download_url or '').strip()

    def run(self):
        try:
            if not self.download_url:
                self.error.emit('下载地址为空')
                return
            suffix = '.exe' if sys.platform.startswith('win') else '.pkg'
            if self.download_url.lower().endswith('.dmg'):
                suffix = '.dmg'
            elif self.download_url.lower().endswith('.msi'):
                suffix = '.msi'
            elif self.download_url.lower().endswith('.zip'):
                suffix = '.zip'

            fd, local_path = tempfile.mkstemp(prefix='lumiai_update_', suffix=suffix)
            os.close(fd)

            with requests.get(self.download_url, stream=True, timeout=(6, 60)) as r:
                if r.status_code >= 400:
                    raise RuntimeError(f'下载失败：HTTP {r.status_code}')
                with open(local_path, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=1024 * 128):
                        if chunk:
                            f.write(chunk)

            self.finished.emit(local_path)
        except Exception as ex:
            self.error.emit(str(ex))


class AppController:
    """
    应用主控制器
    - 统一管理所有顶级窗口的创建与切换
    - 通过 QStackedWidget 在同一个窗口容器内切换不同页面
    - 监听 login_success / logout 信号来驱动页面跳转
    """

    def _print_runtime_diagnostics(self):
        """输出关键运行诊断信息，帮助比对源码版与打包版环境差异。"""
        print('\n========== LumiAI Runtime Diagnostics ==========', flush=True)
        print(f'version={self.app_version} build_time={BUILD_TIME}', flush=True)
        print(f'platform={sys.platform} os.name={os.name}', flush=True)
        print(f'sys.frozen={getattr(sys, "frozen", False)}', flush=True)
        print(f'cwd={os.getcwd()}', flush=True)
        print(f'runtime_dir={RUNTIME_DIR}', flush=True)
        print(f'_MEIPASS={getattr(sys, "_MEIPASS", "")}', flush=True)
        print(f'python={sys.version.split()[0]} qt={QT_VERSION_STR} pyqt={PYQT_VERSION_STR}', flush=True)
        print(f'FORCE_WINDOWS_UI={os.getenv("FORCE_WINDOWS_UI", "")}', flush=True)
        try:
            print(f'db_path={getattr(self.db, "db_path", "")}', flush=True)
        except Exception:
            pass
        print('===============================================\n', flush=True)

    def __init__(self):
        # ── 1. 初始化数据库（自动建表、创建默认管理员）──────────────
        self.db = Database()
        self.db.init_db()

        # ── 2. 初始化 AI 模型（从数据库读取 API Key 和模型提供商）──
        self.ai_model = None
        self.init_ai_model()

        self.app_version = APP_VERSION
        self.update_manifest_url = self.db.get_setting('update_manifest_url', '')
        self._print_runtime_diagnostics()

        # ── 3. 创建 Qt 应用实例 ────────────────────────────────────
        self.app = QApplication(sys.argv)
        self.app.setApplicationName('Lumi AI')   # 任务栏/标题栏显示名称
        self.app.setStyle('Fusion')            # 使用 Fusion 风格作为基础，再叠加自定义样式

        # 平台字体：Windows 使用常见 UI 字体；支持 FORCE_WINDOWS_UI=1 强制预览
        force_windows_ui = (os.getenv('FORCE_WINDOWS_UI', '') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
        allow_force_on_mac = (os.getenv('ALLOW_FORCE_WINDOWS_UI_ON_MAC', '') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
        effective_force_windows_ui = force_windows_ui and (sys.platform != 'darwin' or allow_force_on_mac)
        if sys.platform.startswith('win') or effective_force_windows_ui:
            self.app.setFont(QFont('Microsoft YaHei', 10))
            self.app.setStyleSheet('''
                QWidget { font-family: "Microsoft YaHei"; }
                QLabel { color: #1F2937; }
                QPushButton {
                    min-height: 44px;
                    padding: 0 16px;
                    border-radius: 10px;
                }
                QLineEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
                    min-height: 44px;
                    padding: 0 12px;
                    border: 1px solid #D9DCE3;
                    border-radius: 10px;
                    background: #FFFFFF;
                }
                QLabel[hint="true"], QLabel[description="true"] {
                    font-family: "Microsoft YaHei";
                }
                QScrollArea { border: none; background: transparent; }
                QMenu {
                    background: #FFFFFF;
                    border: 1px solid #DADDE5;
                    border-radius: 10px;
                    padding: 6px;
                }
                QMenu::item {
                    padding: 8px 18px;
                    border-radius: 6px;
                }
                QMenu::item:selected { background: #EEF2FF; }
            ''')
        elif sys.platform == 'darwin':
            # macOS 统一使用系统字体，并给 Roboto 做替代映射，避免缺字库告警。
            QFont.insertSubstitution('Roboto', '.AppleSystemUIFont')
            self.app.setFont(QFont('.AppleSystemUIFont', 13))

        # 全局应用图标：优先 .ico，其次 .png；兼容源码与 PyInstaller 冻结路径
        app_root = os.path.dirname(os.path.abspath(__file__))
        frozen_root = getattr(sys, '_MEIPASS', '') if getattr(sys, 'frozen', False) else ''
        icon_candidates = [
            os.path.join(app_root, 'assets', 'logo.ico'),
            os.path.join(app_root, 'assets', 'logo.png'),
            os.path.join(app_root, 'website', 'images', 'logo.png'),
        ]
        if frozen_root:
            icon_candidates = [
                os.path.join(frozen_root, 'assets', 'logo.ico'),
                os.path.join(frozen_root, 'assets', 'logo.png'),
                os.path.join(frozen_root, 'website', 'images', 'logo.png'),
            ] + icon_candidates
        icon_path = next((p for p in icon_candidates if p and os.path.exists(p)), '')
        if icon_path:
            app_icon = QIcon(icon_path)
            self.app.setWindowIcon(app_icon)

        # ── 4. 创建窗口堆栈容器（所有页面共用这一个顶层窗口）────────
        self.stack = QStackedWidget()
        if icon_path:
            self.stack.setWindowIcon(QIcon(icon_path))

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
        if sys.platform.startswith('win'):
            # Windows 默认非最大化，但保证左侧导航不被压缩
            self.stack.setMinimumSize(1540, 920)
            self.stack.resize(1660, 980)
            screen = self.app.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.stack.move(
                    geo.x() + max(0, (geo.width() - self.stack.width()) // 2),
                    geo.y() + max(0, (geo.height() - self.stack.height()) // 2),
                )
            self.stack.show()
        else:
            self.stack.show()

        # 启动后静默检查更新（不阻塞）
        QTimer.singleShot(1200, self.silent_check_update)

    def _get_prompt_templates(self, api_client=None):
        """读取当前系统提示词模板配置（优先 API，失败回落本地 DB）。"""
        keys = [
            'fabric_replace_prompt',
            'print_replace_prompt',
            'text_to_style_prompt',
            'extract_pattern_prompt',
        ]
        out = {}
        for k in keys:
            v = ''
            if api_client is not None and hasattr(api_client, 'auth_get_setting'):
                ok, resp = api_client.auth_get_setting(k)
                if ok and isinstance(resp, dict):
                    v = str(resp.get('value', '') or '')
            if not v:
                v = str(self.db.get_setting(k, '') or '')
            out[k] = v
        return out

    def init_ai_model(self, api_client=None):
        """
        初始化 AI 模型配置：优先读取线上 API settings，失败再回落本地 DB。
        每次用户登录主功能页时重新调用，确保后台修改 API Key 后立即生效。
        """
        model_provider = 'yunwu'  # 生图固定云雾

        yunwu_api_key = ''
        bailian_api_key = ''

        if api_client is not None and hasattr(api_client, 'auth_get_setting'):
            ok_y, resp_y = api_client.auth_get_setting('yunwu_api_key')
            if ok_y and isinstance(resp_y, dict):
                yunwu_api_key = str(resp_y.get('value', '') or '')
            if not yunwu_api_key:
                ok_a, resp_a = api_client.auth_get_setting('api_key')
                if ok_a and isinstance(resp_a, dict):
                    yunwu_api_key = str(resp_a.get('value', '') or '')
            ok_b, resp_b = api_client.auth_get_setting('bailian_api_key')
            if ok_b and isinstance(resp_b, dict):
                bailian_api_key = str(resp_b.get('value', '') or '')

        if not yunwu_api_key:
            yunwu_api_key = str(self.db.get_setting('yunwu_api_key', self.db.get_setting('api_key', '')) or '')
        if not bailian_api_key:
            bailian_api_key = str(self.db.get_setting('bailian_api_key', '') or '')

        api_key = yunwu_api_key
        prompt_templates = self._get_prompt_templates(api_client=api_client)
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
        if not isinstance(login_data, dict):
            QMessageBox.warning(None, '登录失败', '登录返回数据格式错误，请重试')
            return

        login_type = login_data.get('type')
        data = login_data.get('data')
        is_admin = login_data.get('is_admin', False)

        # 兼容旧/异常返回：缺少 type 时按 data 内容兜底推断，避免 KeyError 崩溃
        if not login_type:
            if isinstance(data, dict) and str(data.get('username', '')).lower() == 'admin':
                login_type = 'admin'
            elif isinstance(data, dict):
                login_type = 'user'
            else:
                QMessageBox.warning(None, '登录失败', '登录返回数据不完整（缺少账号类型）')
                return

        if login_type == 'user':
            if is_admin:
                # ── 管理员登录 → 管理员后台 ──────────────────────────
                if not self.admin_window:
                    # 首次创建管理员窗口
                    self.admin_window = AdminWindow(self.db, api_client=self.login_window.api)
                    self.admin_window.logout.connect(self.on_logout)
                    self.stack.addWidget(self.admin_window)
                else:
                    # 复用窗口时同步最新登录会话 token
                    if hasattr(self.admin_window, 'set_api_client'):
                        self.admin_window.set_api_client(self.login_window.api)
                self.stack.setCurrentWidget(self.admin_window)
                self.stack.setMinimumSize(1200, 800)
            else:
                # ── 普通用户登录 → 主功能窗口 ────────────────────────
                # 每次进入都刷新模型配置（优先 API settings），确保后台修改 API Key 后立即生效
                self.init_ai_model(api_client=self.login_window.api)
                if not self.main_window:
                    # 首次创建主功能窗口，传入用户数据
                    self.main_window = MainWindow(self.db, self.ai_model, data, update_check_fn=self.check_update_once, api_client=self.login_window.api)
                    self.main_window.logout.connect(self.on_logout)
                    self.stack.addWidget(self.main_window)
                else:
                    # 已存在则刷新 ai_model、api 客户端与当前登录用户，避免沿用旧会话
                    self.main_window.ai_model = self.ai_model
                    self.main_window.api = self.login_window.api
                    self.main_window.user = dict(data)
                    self.main_window.user_id = data.get('id', self.main_window.user_id)
                    if hasattr(self.main_window, 'sync_prompt_templates'):
                        self.main_window.sync_prompt_templates()
                    if hasattr(self.main_window, 'refresh_account_views'):
                        self.main_window.refresh_account_views()
                self.stack.setCurrentWidget(self.main_window)
                self.stack.setMinimumSize(1200, 800)

        elif login_type == 'supplier':
            # ── 供应商登录 → 供应商窗口 ──────────────────────────────
            if not self.supplier_window:
                self.supplier_window = SupplierWindow(self.db, data, api_client=self.login_window.api)
                self.supplier_window.logout.connect(self.on_logout)
                self.stack.addWidget(self.supplier_window)
            self.stack.setCurrentWidget(self.supplier_window)
            self.stack.setMinimumSize(1000, 700)

        elif login_type == 'admin':
            # ── 直接以管理员类型登录（兼容旧逻辑）────────────────────
            if not self.admin_window:
                self.admin_window = AdminWindow(self.db, api_client=self.login_window.api)
                self.admin_window.logout.connect(self.on_logout)
                self.stack.addWidget(self.admin_window)
            else:
                if hasattr(self.admin_window, 'set_api_client'):
                    self.admin_window.set_api_client(self.login_window.api)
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

    def _open_download_link(self, url):
        target = str(url or '').strip()
        if not target:
            QMessageBox.warning(self.stack, '更新失败', '下载地址为空，请联系管理员。')
            return
        webbrowser.open(target)

    def _run_installer_and_exit(self, installer_path):
        try:
            if sys.platform.startswith('win'):
                os.startfile(installer_path)  # type: ignore[attr-defined]
                self.app.quit()
                return
            # mac / linux 默认打开文件，由系统处理安装流程
            if sys.platform == 'darwin':
                subprocess.Popen(['open', installer_path])
            else:
                subprocess.Popen(['xdg-open', installer_path])
            self.app.quit()
        except Exception as ex:
            QMessageBox.warning(self.stack, '更新失败', f'启动安装器失败：{ex}')

    def _on_update_download_finished(self, installer_path):
        remote_ver = getattr(self, '_pending_update_version', '')
        if not installer_path or not os.path.exists(installer_path):
            QMessageBox.warning(self.stack, '更新失败', '安装包下载完成，但文件不存在。')
            return
        if sys.platform.startswith('win'):
            if QMessageBox.question(
                self.stack,
                '安装更新',
                f'新版本 {remote_ver or ""} 已下载完成，是否现在安装？\n安装时将退出当前程序。'
            ) == QMessageBox.Yes:
                self._run_installer_and_exit(installer_path)
            return

        # 非 Windows：先打开下载文件（dmg/pkg），由用户完成安装
        QMessageBox.information(
            self.stack,
            '下载完成',
            f'新版本 {remote_ver or ""} 安装包已下载完成，将为你打开安装文件，请按系统提示完成安装。'
        )
        self._run_installer_and_exit(installer_path)

    def _on_update_download_error(self, message):
        QMessageBox.warning(self.stack, '更新下载失败', f'自动下载失败：{message}\n将为你打开下载链接。')
        self._open_download_link(getattr(self, '_pending_update_url', ''))

    def _start_auto_update_download(self, download_url, remote_version=''):
        self._pending_update_url = str(download_url or '').strip()
        self._pending_update_version = str(remote_version or '').strip()
        self._update_download_worker = UpdateDownloadWorker(self._pending_update_url)
        self._update_download_worker.finished.connect(self._on_update_download_finished)
        self._update_download_worker.error.connect(self._on_update_download_error)
        self._update_download_worker.start()

    def silent_check_update(self):
        result = self.check_update_once()
        if not (result.get('ok') and result.get('has_update')):
            return

        remote_version = result.get('remote_version', '')
        notes = result.get('notes', '')
        download_url = result.get('download_url', '')
        force_update = bool(result.get('force', False))

        msg = f'发现新版本：{remote_version}\n\n{notes or "本次版本包含体验优化与问题修复。"}'
        if not download_url:
            QMessageBox.information(self.stack, '发现新版本', msg)
            return

        if force_update:
            QMessageBox.information(self.stack, '版本更新', msg + '\n\n该版本为强制更新，将开始下载更新包。')
            self._start_auto_update_download(download_url, remote_version)
            return

        btn = QMessageBox.question(
            self.stack,
            '发现新版本',
            msg + '\n\n是否立即更新？',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if btn == QMessageBox.Yes:
            self._start_auto_update_download(download_url, remote_version)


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
