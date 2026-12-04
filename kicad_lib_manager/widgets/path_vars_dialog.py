"""Skeleton of the KiCad path-variables dialog (Phase 19-02): the surface the tests name, with no behaviour yet."""

from dataclasses import dataclass

from PySide6.QtWidgets import QDialog, QPushButton

QUESTION = "question"
ALREADY_RIGHT = "already_right"


@dataclass(frozen=True)
class PathVarsCopy:
    title: str = ""
    lead: str = ""
    folder: str = ""
    consequences: tuple = ()
    show_not_needed: bool = False


def path_vars_copy(variant, rows, folder, libraries) -> PathVarsCopy:
    return PathVarsCopy()


class PathVarsDialog(QDialog):
    def __init__(self, rows, *, variant=QUESTION, folder="", settings_file="", libraries=None, parent=None):
        super().__init__(parent)
        self.variant = variant
        self.resize(200, 100)
        self._stub_button = QPushButton(self)

    def rows(self):
        return []

    def lead_text(self):
        return ""

    def folder_text(self):
        return ""

    def consequence_texts(self):
        return []

    def settings_file_text(self):
        return ""

    def summary_text(self):
        return ""

    def change_button(self):
        return self._stub_button

    def keep_button(self):
        return None

    def close_button(self):
        return None

    def table(self):
        return None

    def changed(self):
        return False
