from PyQt5.QtGui import QFont


WINDOWS_BASE_FONT = "Microsoft YaHei UI"


def app_stylesheet() -> str:
    return """
QWidget {
    font-family: "Microsoft YaHei UI";
    color: #1f2937;
    background: #f5f7fb;
}
QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
}
QFrame[card="true"], QGroupBox {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 14px;
}
QLabel[title="true"] {
    font-size: 20px;
    font-weight: 700;
    color: #111827;
}
QLabel[subtitle="true"] {
    font-size: 13px;
    color: #6b7280;
}
QLineEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    min-height: 40px;
    padding: 0 12px;
    border: 1px solid #d1d5db;
    border-radius: 10px;
    background: #ffffff;
    font-size: 14px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 2px solid #2563eb;
}
QPushButton {
    min-height: 40px;
    border: none;
    border-radius: 10px;
    padding: 0 16px;
    background: #2563eb;
    color: #ffffff;
    font-size: 14px;
    font-weight: 600;
}
QPushButton:hover {
    background: #1d4ed8;
}
QPushButton:pressed {
    background: #1e40af;
}
QPushButton:disabled {
    background: #9ca3af;
    color: #f9fafb;
}
QMenu {
    background: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    border-radius: 6px;
    padding: 8px 16px;
}
QMenu::item:selected {
    background: #e0e7ff;
    color: #1e3a8a;
}
QTabBar::tab {
    min-height: 34px;
    padding: 0 16px;
    border-radius: 8px;
    background: #e5e7eb;
    color: #374151;
    margin-right: 6px;
}
QTabBar::tab:selected {
    background: #2563eb;
    color: #ffffff;
}
QProgressBar {
    border: 1px solid #d1d5db;
    border-radius: 8px;
    background: #f3f4f6;
    text-align: center;
}
QProgressBar::chunk {
    background: #2563eb;
    border-radius: 7px;
}
QListWidget, QListView {
    border: 1px solid #d1d5db;
    border-radius: 10px;
    background: #ffffff;
}
QHeaderView::section {
    background: #f3f4f6;
    border: none;
    border-bottom: 1px solid #d1d5db;
    padding: 8px;
    font-weight: 600;
}
QCheckBox, QRadioButton {
    spacing: 8px;
}
"""


def app_font() -> QFont:
    return QFont(WINDOWS_BASE_FONT, 10)
