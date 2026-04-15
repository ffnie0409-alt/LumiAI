from PyQt5.QtWidgets import QWidget, QFrame

from ui.login_window import LoginWindow as BaseLoginWindow


class LoginWindow(BaseLoginWindow):
    """
    Windows 专用登录窗口：复用原有完整业务逻辑，
    仅做 Fluent 风格和布局密度重塑。
    """

    def __init__(self, db):
        super().__init__(db)
        self._apply_windows_fluent_profile()

    def _apply_windows_fluent_profile(self):
        self.setMinimumSize(1620, 980)
        self.resize(1780, 1040)

        card = getattr(self, "login_card", None)
        if isinstance(card, QFrame):
            card.setProperty("card", True)
            card.style().unpolish(card)
            card.style().polish(card)

        stage = getattr(self, "cartoon_stage", None)
        if isinstance(stage, QWidget):
            stage.setMinimumWidth(640)
