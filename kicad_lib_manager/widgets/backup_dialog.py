from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QListWidget, QDialogButtonBox, QFileDialog,
)

from ..kicad_project import is_global_folder
from ..table_generator import list_backup_pairs
from .object_names import named_widgets
from .theme import MUTED

GLOBAL_FOLDER_NOTE = "This is KiCad's global settings folder. Restoring here undoes an earlier write by this app."


@named_widgets(
    "backupDialog",
    {"_folder_edit": "backupFolder", "_global_note": "globalFolderNote", "_list": "backupList", "_buttons": "backupButtons"},
)
class BackupDialog(QDialog):
    def __init__(self, default_folder: str = "", parent=None, *, global_folders: Sequence[Path] = ()):
        super().__init__(parent)
        self._global_folders = list(global_folders)
        self.setWindowTitle("Restore Backup")
        self.setMinimumWidth(500)
        self.setMinimumHeight(350)

        self.selected_backup_num: int | None = None
        self.selected_folder: Path | None = None

        layout = QVBoxLayout(self)

        folder_label = QLabel("Select folder to scan for backups:")
        folder_label.setObjectName("backupFolderLabel")
        layout.addWidget(folder_label)

        folder_row = QHBoxLayout()
        self._folder_edit = QLineEdit(default_folder)
        folder_row.addWidget(self._folder_edit)
        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("browseBackupFolderButton")
        browse_btn.clicked.connect(self._browse_folder)
        folder_row.addWidget(browse_btn)
        layout.addLayout(folder_row)

        # D-02: restoring stays allowed in KiCad's global settings folder, so an earlier write there can be undone;
        # the dialog only says which folder it is
        self._global_note = QLabel(GLOBAL_FOLDER_NOTE)
        self._global_note.setTextFormat(Qt.TextFormat.PlainText)
        self._global_note.setWordWrap(True)
        self._global_note.setStyleSheet(f"color: {MUTED};")
        self._global_note.hide()
        layout.addWidget(self._global_note)

        scan_btn = QPushButton("Scan for backups")
        scan_btn.setObjectName("scanBackupsButton")
        scan_btn.clicked.connect(self._scan)
        layout.addWidget(scan_btn)

        self._list = QListWidget()
        layout.addWidget(self._list)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Restore")
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self._buttons.accepted.connect(self._on_accept)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

        self._list.currentRowChanged.connect(self._on_selection_changed)
        self._pairs: list[tuple[int, Path | None, Path | None]] = []

        if default_folder.strip():
            self._scan()

    def _folder(self) -> Path | None:
        """The folder box as a path; None when it is blank (Path("") is the working directory)."""
        text = self._folder_edit.text().strip()
        return Path(text) if text else None

    def _browse_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select backup folder", self._folder_edit.text().strip()
        )
        if folder:
            self._folder_edit.setText(folder)
            self._scan()

    def _scan(self):
        self._list.clear()
        self._pairs.clear()
        folder = self._folder()
        exists = folder is not None and folder.exists()
        self._global_note.setVisible(exists and is_global_folder(folder, self._global_folders))
        if exists:
            self._pairs = list_backup_pairs(folder)
            for num, sym_path, fp_path in self._pairs:
                parts = []
                if sym_path:
                    parts.append("sym-lib-table")
                if fp_path:
                    parts.append("fp-lib-table")
                label = f"Backup #{num}  —  {' + '.join(parts)}"
                self._list.addItem(label)

        if not self._pairs:
            self._list.addItem("(No backups found)")

    def _on_selection_changed(self, row: int):
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            0 <= row < len(self._pairs)
        )

    def _on_accept(self):
        folder = self._folder()
        if folder is None:
            return
        row = self._list.currentRow()
        if 0 <= row < len(self._pairs):
            self.selected_backup_num = self._pairs[row][0]
            self.selected_folder = folder
            self.accept()
