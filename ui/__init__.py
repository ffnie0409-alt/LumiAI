# ============================================================
# ui/__init__.py — UI 模块入口
# 统一导出四个顶层窗口类，供 main.py 的 AppController 使用。
# 新增窗口类时在此处添加导入和 __all__ 条目。
# ============================================================

from .login_window import LoginWindow    # 登录/注册/找回密码
from .main_window import MainWindow      # 普通用户主功能窗口
from .supplier_window import SupplierWindow  # 供应商窗口
from .admin_window import AdminWindow    # 管理员后台

__all__ = ['LoginWindow', 'MainWindow', 'SupplierWindow', 'AdminWindow']
