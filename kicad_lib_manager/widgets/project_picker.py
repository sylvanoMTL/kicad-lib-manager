"""The one Browse dialog that picks a KiCad project (Phase 18, D-03), for the main window and the migration view."""

from PySide6.QtWidgets import QFileDialog

PICK_PROJECT_TITLE = "Pick a KiCad project"
PICK_PROJECT_FILTER = "KiCad projects (*.kicad_pro)"


def pick_project_file(parent, start: str) -> str:
    """Ask for a .kicad_pro file, starting in start; the path of the pick, or "" when the dialog is cancelled.

    Tests replace this function (the module attribute of the caller) so no test opens a real dialog.
    """
    path, _selected_filter = QFileDialog.getOpenFileName(parent, PICK_PROJECT_TITLE, start, PICK_PROJECT_FILTER)
    return path
