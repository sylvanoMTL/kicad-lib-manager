"""Offscreen tests of the KiCad path-variables dialog (Phase 19-02, MENU-01, D-09 and D-10).

The dialog takes plain data, so every test builds it directly and shows it with show() or open(); no test calls
exec() (the conftest guard fails one that does).
"""

import ast
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QDialogButtonBox

from kicad_lib_manager.widgets import path_vars_dialog as pvd
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.path_vars_dialog import PathVarsDialog, path_vars_copy

LIB = "D:/Lib"
SETTINGS = "D:/Config/10.0/kicad_common.json"
ROWS = [
    ("KICAD_LIB_GITHUB", None, "D:/Lib"),
    ("CUSTOM_3DMODEL_DIR", "D:/Old/Custom/3DModels", "D:/Lib/Custom/3DModels"),
]
NOT_NEEDED = "Not needed for Install Part or Generate Tables; your answer does not undo anything they did."
COLLECTION_LINE = "After KiCad restarts, all your KiCad projects use the libraries in this folder."


def make_dialog(qtbot, rows=ROWS, **kwargs):
    kwargs.setdefault("folder", LIB)
    kwargs.setdefault("settings_file", SETTINGS)
    dialog = PathVarsDialog(rows, **kwargs)
    qtbot.addWidget(dialog)
    return dialog


def test_question_variant_buttons_roles_and_default(qtbot):
    dialog = make_dialog(qtbot)

    assert dialog.windowTitle() == "Change KiCad path variables?"
    change = dialog.change_button()
    keep = dialog.keep_button()
    assert change.text() == "Change Variables"
    assert dialog.findChild(QDialogButtonBox).buttonRole(change) == QDialogButtonBox.ButtonRole.AcceptRole
    assert not change.isDefault()
    assert not change.autoDefault()
    assert keep.text() == "Keep Current Variables"
    assert dialog.findChild(QDialogButtonBox).buttonRole(keep) == QDialogButtonBox.ButtonRole.RejectRole
    assert keep.isDefault()
    assert dialog.close_button() is None
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.minimumWidth() == 560


@pytest.mark.parametrize("how", ["escape", "return", "enter", "ctrl_return", "close"])
def test_only_a_click_on_change_answers_yes(qtbot, how):
    dialog = make_dialog(qtbot)
    dialog.open()
    qtbot.waitExposed(dialog)

    if how == "escape":
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
    elif how == "return":
        QTest.keyClick(dialog, Qt.Key.Key_Return)
    elif how == "enter":
        QTest.keyClick(dialog, Qt.Key.Key_Enter)
    elif how == "ctrl_return":
        QTest.keyClick(dialog, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    else:
        dialog.close()

    assert dialog.result() == QDialog.DialogCode.Rejected
    assert not dialog.changed()
    if how == "ctrl_return":
        assert dialog.isVisible()  # Ctrl+Return does nothing
    else:
        assert not dialog.isVisible()

    dialog2 = make_dialog(qtbot)
    dialog2.open()
    qtbot.waitExposed(dialog2)
    QTest.mouseClick(dialog2.change_button(), Qt.MouseButton.LeftButton)

    assert dialog2.result() == QDialog.DialogCode.Accepted
    assert dialog2.changed()


def test_rows_show_not_set_and_full_text_tooltips(qtbot):
    dialog = make_dialog(qtbot)
    table = dialog.table()

    assert dialog.rows() == [
        ("KICAD_LIB_GITHUB", "not set", "D:/Lib"),
        ("CUSTOM_3DMODEL_DIR", "D:/Old/Custom/3DModels", "D:/Lib/Custom/3DModels"),
    ]
    assert [table.horizontalHeaderItem(i).text() for i in range(3)] == ["Variable", "Now", "After"]
    unset = table.item(0, 1)
    assert unset.foreground().color().name().lower() == theme.MUTED.lower()
    assert unset.toolTip() == "KiCad has no value for this variable yet."
    assert unset.font().family() != theme.MONO_FAMILY
    for row in range(2):
        for column in range(3):
            item = table.item(row, column)
            flags = item.flags()
            assert not flags & Qt.ItemFlag.ItemIsEditable
            assert not flags & Qt.ItemFlag.ItemIsSelectable
            if (row, column) != (0, 1):
                assert item.font().family() == theme.MONO_FAMILY
                assert item.toolTip() == item.text()


def test_question_lines_for_collection_rows(qtbot):
    dialog = make_dialog(qtbot)

    assert dialog.lead_text() == "Point KiCad at this library folder?"
    assert dialog.folder_text() == LIB
    assert dialog.consequence_texts() == [COLLECTION_LINE]
    assert dialog.settings_file_text() == SETTINGS
    assert dialog.summary_text() == "\n".join([
        "Point KiCad at this library folder?",
        LIB,
        "KICAD_LIB_GITHUB: not set -> D:/Lib",
        "CUSTOM_3DMODEL_DIR: D:/Old/Custom/3DModels -> D:/Lib/Custom/3DModels",
        COLLECTION_LINE,
        f"KiCad settings file: {SETTINGS}",
        NOT_NEEDED,
    ])


def test_dialog_module_imports_nothing_from_main_window():
    source = Path(pvd.__file__).read_text(encoding="utf-8")
    offenders = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and "main_window" in (node.module or ""):
            offenders.append(node.module)
        if isinstance(node, ast.Import):
            offenders.extend(alias.name for alias in node.names if "main_window" in alias.name)

    assert offenders == []
