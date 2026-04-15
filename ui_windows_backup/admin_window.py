from PyQt5.QtWidgets import QFrame

from ui.admin_window import AdminWindow as BaseAdminWindow


class AdminWindow(BaseAdminWindow):
    """Windows 专用管理端窗口（业务逻辑复用，视觉重构）。"""

    def __init__(self, db):
        super().__init__(db)
        self._apply_windows_fluent_profile()

    def _apply_windows_fluent_profile(self):
        self.setMinimumSize(1360, 860)
        self.resize(1520, 940)
        for frame in self.findChildren(QFrame):
            frame.setProperty("card", True)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
