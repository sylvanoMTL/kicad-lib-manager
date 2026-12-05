"""The Licences window: the text of every notice file that ships with the app (Help > About > Licences...)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from ..notices import read_notices

TITLE = "Licences - KiCad Library Manager"
_RULE = "=" * 72


def notices_text() -> str:
    """All notice files in one text, each headed by its name between rules; a missing one is a single line."""
    parts = []
    for name, text in read_notices():
        if text is None:
            parts.append(f"{name}: not found in this installation.")
        else:
            parts.append(f"{_RULE}\n{name}\n{_RULE}\n\n{text.strip()}")
    return "\n\n\n".join(parts) + "\n"


class LicencesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(720, 560)

        layout = QVBoxLayout(self)
        self.text_view = QTextBrowser()
        self.text_view.setReadOnly(True)
        self.text_view.setPlainText(notices_text())
        layout.addWidget(self.text_view)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
