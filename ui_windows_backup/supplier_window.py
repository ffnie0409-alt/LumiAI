from PyQt5.QtWidgets import QFrame

from ui.supplier_window import SupplierWindow as BaseSupplierWindow


class SupplierWindow(BaseSupplierWindow):
    """Windows 专用供应商端窗口（业务逻辑复用，视觉重构）。"""

    def __init__(self, db, supplier, api_client=None):
        super().__init__(db=db, supplier=supplier, api_client=api_client)
        self._apply_windows_fluent_profile()

    def _apply_windows_fluent_profile(self):
        self.setMinimumSize(1240, 820)
        self.resize(1400, 900)
        for frame in self.findChildren(QFrame):
            frame.setProperty("card", True)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
