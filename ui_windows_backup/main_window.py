from PyQt5.QtWidgets import QFrame, QWidget

from ui.main_window import MainWindow as BaseMainWindow


class MainWindow(BaseMainWindow):
    """
    Windows 专用主窗口：
    保持原有全部功能页面和业务行为，统一注入 Fluent 风格参数。
    """

    def __init__(self, db, ai_model, user_data, update_check_fn=None, api_client=None):
        super().__init__(
            db=db,
            ai_model=ai_model,
            user_data=user_data,
            update_check_fn=update_check_fn,
            api_client=api_client,
        )
        self._apply_windows_fluent_profile()

    def _apply_windows_fluent_profile(self):
        self.setMinimumSize(1440, 920)
        self.resize(1620, 980)

        for frame in self.findChildren(QFrame):
            if frame.objectName().lower().endswith(("card", "panel", "container")):
                frame.setProperty("card", True)
                frame.style().unpolish(frame)
                frame.style().polish(frame)

        for widget in self.findChildren(QWidget):
            name = widget.objectName().lower()
            if name.endswith(("sidebar", "contentarea")):
                widget.setAttribute(widget.WA_StyledBackground, True)
