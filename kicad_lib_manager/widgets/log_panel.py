import html
from datetime import datetime

from PySide6.QtWidgets import QVBoxLayout, QWidget, QTextEdit, QLabel
from PySide6.QtGui import QFont

from ..models import Issue
from .theme import AMBER, ERROR, SUCCESS


COLORS = {
    "info": "#000000",
    "warning": AMBER,
    "error": ERROR,
    "success": SUCCESS,
}


class LogPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        label = QLabel("Log")
        label.setStyleSheet("font-weight: bold;")
        layout.addWidget(label)

        self._text = QTextEdit()
        self._text.setReadOnly(True)
        self._text.setFont(QFont("Consolas", 9))
        self._text.setMaximumHeight(180)
        layout.addWidget(self._text)

    def log(self, message: str, level: str = "info"):
        color = COLORS.get(level, COLORS["info"])
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._text.append(
            f'<span style="color:{color}">[{timestamp}] {html.escape(message)}</span>'
        )

    def log_issue(self, issue: Issue):
        # Severity.value is the COLORS key; the enum itself is not
        self.log(issue.text, issue.severity.value)

    def clear(self):
        self._text.clear()

    def plain_text(self) -> str:
        """The log as plain text, one line per message (the selftest and the tests read it)."""
        return self._text.toPlainText()
