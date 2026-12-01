"""Offscreen tests for the Restore Backup dialog; the dialog reads no settings."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox

from kicad_lib_manager.widgets.backup_dialog import GLOBAL_FOLDER_NOTE, BackupDialog
from kicad_lib_manager.widgets.theme import MUTED

NO_BACKUPS = "(No backups found)"


def _items(dialog: BackupDialog) -> list[str]:
    return [dialog._list.item(i).text() for i in range(dialog._list.count())]


def _restore_enabled(dialog: BackupDialog) -> bool:
    return dialog._buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()


def _cwd_with_backup(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / "sym-lib-table_backup_1").write_text("(sym_lib_table)\n", encoding="utf-8")
    monkeypatch.chdir(cwd)
    return cwd


@pytest.mark.parametrize("blank", ["", "   "], ids=["empty", "spaces"])
def test_blank_folder_lists_nothing_from_the_working_directory(qtbot, tmp_path, monkeypatch, blank):
    _cwd_with_backup(tmp_path, monkeypatch)

    dialog = BackupDialog(blank)
    qtbot.addWidget(dialog)

    assert dialog._pairs == []
    assert not _restore_enabled(dialog)

    dialog._scan()

    assert dialog._pairs == []
    assert _items(dialog) == [NO_BACKUPS]
    assert not _restore_enabled(dialog)


@pytest.mark.parametrize("blank", ["", "   "], ids=["empty", "spaces"])
def test_blank_folder_cannot_restore(qtbot, tmp_path, monkeypatch, blank):
    folder = tmp_path / "tables"
    folder.mkdir()
    (folder / "sym-lib-table_backup_1").write_text("(sym_lib_table)\n", encoding="utf-8")
    _cwd_with_backup(tmp_path, monkeypatch)
    dialog = BackupDialog(str(folder))
    qtbot.addWidget(dialog)
    dialog._list.setCurrentRow(0)
    assert _restore_enabled(dialog)

    dialog._folder_edit.setText(blank)
    dialog._on_accept()

    assert dialog.selected_folder is None
    assert dialog.selected_backup_num is None
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_folder_with_backups_lists_them_and_restores(qtbot, tmp_path):
    folder = tmp_path / "tables"
    folder.mkdir()
    (folder / "sym-lib-table_backup_2").write_text("(sym_lib_table)\n", encoding="utf-8")
    (folder / "fp-lib-table_backup_2").write_text("(fp_lib_table)\n", encoding="utf-8")

    dialog = BackupDialog(str(folder))
    qtbot.addWidget(dialog)

    assert _items(dialog) == ["Backup #2  —  sym-lib-table + fp-lib-table"]
    dialog._list.setCurrentRow(0)
    assert _restore_enabled(dialog)

    dialog._on_accept()

    assert dialog.selected_backup_num == 2
    assert dialog.selected_folder == folder
    assert dialog.result() == QDialog.DialogCode.Accepted


# -- the note in KiCad's global settings folder (plan 18-06, D-02) -----------------------------------------

def _global_note_visible(dialog: BackupDialog) -> bool:
    return dialog._global_note.isVisibleTo(dialog)


def test_global_folder_note(qtbot, tmp_path):
    settings_folder = tmp_path / "kicad" / "10.0"
    settings_folder.mkdir(parents=True)
    (settings_folder / "kicad_common.json").write_text("{}\n", encoding="utf-8")
    (settings_folder / "sym-lib-table_backup_1").write_text("(sym_lib_table)\n", encoding="utf-8")
    listed = tmp_path / "listed"  # in global_folders by its path, without a kicad_common.json
    listed.mkdir()
    (listed / "fp-lib-table_backup_3").write_text("(fp_lib_table)\n", encoding="utf-8")
    project = tmp_path / "board"
    project.mkdir()
    (project / "sym-lib-table_backup_2").write_text("(sym_lib_table)\n", encoding="utf-8")

    # a folder holding kicad_common.json shows the note and still lists and restores its backups
    dialog = BackupDialog(str(settings_folder))
    qtbot.addWidget(dialog)
    dialog.show()
    assert _global_note_visible(dialog)
    assert dialog._global_note.text() == GLOBAL_FOLDER_NOTE
    assert GLOBAL_FOLDER_NOTE == (
        "This is KiCad's global settings folder. Restoring here undoes an earlier write by this app."
    )
    assert dialog._global_note.textFormat() == Qt.TextFormat.PlainText
    assert MUTED in dialog._global_note.styleSheet()
    assert _items(dialog) == ["Backup #1  —  sym-lib-table"]
    dialog._list.setCurrentRow(0)
    assert _restore_enabled(dialog)
    dialog._on_accept()
    assert dialog.selected_backup_num == 1
    assert dialog.selected_folder == settings_folder

    # a folder named in global_folders shows it too; scanning another folder updates the note
    dialog = BackupDialog(str(listed), global_folders=[listed])
    qtbot.addWidget(dialog)
    dialog.show()
    assert _global_note_visible(dialog)
    dialog._folder_edit.setText(str(project))
    dialog._scan()
    assert not _global_note_visible(dialog)
    dialog._folder_edit.setText(str(listed))
    dialog._scan()
    assert _global_note_visible(dialog)

    # a project folder, a missing folder and a blank box show no note
    for text in (str(project), str(tmp_path / "gone"), "  ", ""):
        dialog = BackupDialog(text, global_folders=[listed])
        qtbot.addWidget(dialog)
        dialog.show()
        assert not _global_note_visible(dialog), text
