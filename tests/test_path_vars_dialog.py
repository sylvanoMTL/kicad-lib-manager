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


@pytest.mark.parametrize("value, shown", [
    (5, "5"), (True, "True"), (["a", "b"], "['a', 'b']"), ({"k": 1}, "{'k': 1}"),
])
def test_a_non_text_current_value_shows_as_text_and_never_raises(qtbot, value, shown):
    # a hand-edited kicad_common.json can hold any JSON value for a variable (review WR-06)
    dialog = make_dialog(qtbot, rows=[("KICAD_LIB_GITHUB", value, "D:/Lib")])

    item = dialog.table().item(0, 1)
    assert item.text() == shown
    assert item.toolTip() == shown
    assert dialog.rows() == [("KICAD_LIB_GITHUB", shown, "D:/Lib")]


@pytest.mark.parametrize("value", [None, ""])
def test_an_empty_or_missing_current_value_reads_not_set(qtbot, value):
    dialog = make_dialog(qtbot, rows=[("KICAD_LIB_GITHUB", value, "D:/Lib")])

    item = dialog.table().item(0, 1)
    assert item.text() == "not set"
    assert item.toolTip() == "KiCad has no value for this variable yet."
    assert dialog.rows() == [("KICAD_LIB_GITHUB", "not set", "D:/Lib")]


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


WE = ("Würth Elektronik", "D:/Lib/ThirdParty/WurthElektronik")
WE_ROW = ("WE_3DMODEL_DIR", "C:/Old/WE", "D:/Lib/ThirdParty/WurthElektronik/3DModels")


def test_already_right_variant(qtbot):
    rows = [
        ("KICAD_LIB_GITHUB", "D:/Lib", "D:/Lib"),
        ("CUSTOM_3DMODEL_DIR", "D:/Lib/Custom/3DModels", "D:/Lib/Custom/3DModels"),
        ("WE_3DMODEL_DIR", "D:/Lib/ThirdParty/We", "D:/Lib/ThirdParty/We"),
    ]
    dialog = make_dialog(qtbot, rows, variant=pvd.ALREADY_RIGHT)

    assert dialog.windowTitle() == "KiCad Path Variables"
    close = dialog.close_button()
    buttons = dialog.findChild(QDialogButtonBox)
    assert [b.text() for b in buttons.buttons()] == ["Close"]
    assert buttons.buttonRole(close) == QDialogButtonBox.ButtonRole.RejectRole
    assert close.isDefault()
    assert dialog.change_button() is None
    assert dialog.keep_button() is None
    assert dialog.lead_text() == "KiCad path variables for this library folder"
    assert dialog.consequence_texts() == ["KiCad already uses these folders."]
    assert NOT_NEEDED not in dialog.summary_text()
    assert [row[1] == row[2] for row in dialog.rows()] == [True, True, True]
    dialog.open()
    qtbot.waitExposed(dialog)
    QTest.keyClick(dialog, Qt.Key.Key_Escape)

    assert dialog.result() == QDialog.DialogCode.Rejected
    assert not dialog.isVisible()
    assert not dialog.changed()


def test_copy_for_catalog_variables():
    libs = {"WE_3DMODEL_DIR": WE, "SPARK_DIR": ("SparkFun", "D:/Lib/ThirdParty/SparkFun")}
    one = path_vars_copy(pvd.QUESTION, [WE_ROW], LIB, libs)

    assert one.title == "Change KiCad path variables?"
    assert one.lead == "Point KiCad at the Würth Elektronik libraries?"
    assert one.folder == "D:/Lib/ThirdParty/WurthElektronik"
    assert one.consequences == (
        (
            "After KiCad restarts, all your KiCad projects find the Würth Elektronik libraries in "
            "D:/Lib/ThirdParty/WurthElektronik.",
            "D:/Lib/ThirdParty/WurthElektronik",
        ),
    )
    assert one.show_not_needed

    two = path_vars_copy(pvd.QUESTION, [WE_ROW, ("SPARK_DIR", None, "D:/Lib/ThirdParty/SparkFun/x")], LIB, libs)
    assert two.lead == "Point KiCad at your catalog libraries?"
    assert two.folder == ""
    assert [text.split(" libraries in ")[0].split("find the ")[1] for text, _ in two.consequences] == [
        "Würth Elektronik", "SparkFun",
    ]

    mixed = path_vars_copy(pvd.QUESTION, [ROWS[0], WE_ROW], LIB, libs)
    assert mixed.lead == "Point KiCad at this library folder?"
    assert mixed.folder == LIB
    assert [text for text, _ in mixed.consequences][0] == COLLECTION_LINE
    assert len(mixed.consequences) == 2

    many = {f"V{n}": (f"Lib{n}", f"D:/Lib/ThirdParty/Lib{n}") for n in range(5)}
    four = path_vars_copy(pvd.QUESTION, [(f"V{n}", None, f"D:/x{n}") for n in range(4)], LIB, many)
    assert [text for text, _ in four.consequences][-1] == (
        "After KiCad restarts, all your KiCad projects also find 1 more library added from the catalog."
    )
    assert len(four.consequences) == 4
    five = path_vars_copy(pvd.QUESTION, [(f"V{n}", None, f"D:/x{n}") for n in range(5)], LIB, many)
    assert [text for text, _ in five.consequences][-1] == (
        "After KiCad restarts, all your KiCad projects also find 2 more libraries added from the catalog."
    )
    assert len(five.consequences) == 4

    long_folder = "D:/Lib/ThirdParty/" + "a" * 52
    elided = path_vars_copy(pvd.QUESTION, [("V0", None, "x")], LIB, {"V0": ("Long", long_folder)})
    text, tip = elided.consequences[0]
    shown = text.split(" libraries in ")[1][:-1]
    assert len(long_folder) == 70
    assert len(shown) == 48
    assert "..." in shown
    assert shown == pvd.elide_middle(long_folder, 48)
    assert tip == long_folder

    missing = path_vars_copy(pvd.QUESTION, [("MYSTERY_DIR", None, "D:/Elsewhere")], LIB, {})
    assert missing.lead == "Point KiCad at the MYSTERY_DIR libraries?"
    assert missing.consequences[0][1] == "D:/Elsewhere"

    with pytest.raises(ValueError):
        path_vars_copy("other", [WE_ROW], LIB, libs)


def test_names_are_shown_as_typed(qtbot):
    rows = [("A_DIR", None, "D:/a"), ("B_DIR", None, "D:/b")]
    libs = {"A_DIR": ("A&B", "D:/Lib/ThirdParty/ab"), "B_DIR": ("<b>x</b>", "D:/Lib/ThirdParty/x")}
    dialog = make_dialog(qtbot, rows, libraries=libs)

    texts = dialog.consequence_texts()
    assert "find the A&B libraries in" in texts[0]
    assert "find the <b>x</b> libraries in" in texts[1]
    labels = [dialog._lead, *dialog._consequences]
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in labels)

    single = make_dialog(qtbot, rows[:1], libraries=libs)
    assert single.lead_text() == "Point KiCad at the A&B libraries?"


def test_one_row_is_not_padded_and_seven_rows_scroll(qtbot):
    one = make_dialog(qtbot, ROWS[:1])
    one.show()
    qtbot.waitExposed(one)
    table = one.table()

    assert table.horizontalHeader().height() == pvd.ROW_PX
    assert table.height() == pvd.ROW_PX + pvd.ROW_PX + 2 * table.frameWidth()

    rows = [(f"V{n}", None, f"D:/x{n}") for n in range(7)]
    seven = make_dialog(qtbot, rows)
    seven.show()
    qtbot.waitExposed(seven)
    table = seven.table()

    assert table.height() == pvd.ROW_PX + 6 * pvd.ROW_PX + 2 * table.frameWidth()
    assert table.verticalScrollBar().maximum() > 0


def test_long_paths_elide_in_the_middle_without_a_horizontal_scroll_bar(qtbot):
    long_path = "D:/" + "very_long_folder_name/" * 7 + "end"
    assert len(long_path) >= 150
    rows = [("KICAD_LIB_GITHUB", long_path, long_path + "/new")]
    dialog = make_dialog(qtbot, rows, folder=long_path, settings_file=long_path + "/kicad_common.json")
    dialog.show()
    qtbot.waitExposed(dialog)
    table = dialog.table()

    assert dialog._folder.text() != long_path
    assert "\u2026" in dialog._folder.text()  # Qt elides with the ellipsis character
    assert dialog._folder.text().startswith("D:/") and dialog._folder.text().endswith("/end")
    assert dialog._folder.toolTip() == long_path
    assert dialog._settings_label.text() != dialog.settings_file_text()
    assert dialog._settings_label.toolTip() == long_path + "/kicad_common.json"
    assert table.item(0, 1).toolTip() == long_path
    assert table.item(0, 2).toolTip() == long_path + "/new"
    assert table.textElideMode() == Qt.TextElideMode.ElideMiddle
    assert table.wordWrap() is False
    assert not table.horizontalScrollBar().isVisible()
    assert dialog.width() == 640


def test_unexpected_path_vars_dialog_fails_the_test(qtbot, request, _no_real_path_vars_dialog):
    dialog = make_dialog(qtbot, ROWS[:1])

    with pytest.raises(AssertionError) as raised:
        dialog.exec()

    assert request.node.nodeid in str(raised.value)
    assert "Change KiCad path variables?" in str(raised.value)
    assert _no_real_path_vars_dialog.titles == ["Change KiCad path variables?"]
    _no_real_path_vars_dialog.titles.clear()  # the guard's own teardown would fail this test otherwise
