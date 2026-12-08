"""What is copied is what must be typed: the command to finish a commit by hand, and every label that shows a text cut
(Phase 22, plan 29; 22-REVIEW-UI WR-07). No Git runs here.
"""

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel
from test_commit_panel import issue, make_outcome, make_probe, new_panel
from test_migration_dialog_run import _result_dialog, make_dialog  # noqa: F401 (a fixture)

from kicad_lib_manager.importer.commit_step import manual_command
from kicad_lib_manager.models import Severity
from kicad_lib_manager.widgets import import_result, migration_dialog
from kicad_lib_manager.widgets.import_result import ElidedLabel, ImportResultView, WrappedLabel

LONG_FOLDER = "C:/KiCad/Electronics/Projects/Shared_Between_Two_Computers/Collections/Example_Parts"
WIDTHS = [300, 340, 430, 600]


def press_copy(widget):
    QGuiApplication.clipboard().setText("before")
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QApplication.sendEvent(widget, QKeyEvent(kind, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier, "c"))
    return QGuiApplication.clipboard().text()


def failed_parent(panel, command):
    panel.set_committing()
    words = "Finish it by hand. In PowerShell:"
    panel.show_outcome(make_outcome(
        custom_commit="abc1234", manual_command=command, manual_label=words,
        issues=(issue(Severity.ERROR, "commit.parent_failed", f"The parent commit failed (git exit 1).\n{words} {command}"),),
    ))


@pytest.fixture
def shown_panel(qtbot, tmp_path):
    def make(width):
        panel, _ = new_panel(qtbot, tmp_path, make_probe())
        panel.resize(width, 900)
        panel.show()
        qtbot.waitExposed(panel)
        return panel

    return make


# -- the command to finish by hand -----------------------------------------------------------------------------------


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("subject", ["Add LM324N", 'Add "quoted" part'])  # the second is the form with a message file
def test_the_command_to_finish_by_hand_is_copied_as_it_must_be_typed(qtbot, tmp_path, shown_panel, width, subject):
    command = manual_command(Path(LONG_FOLDER), "Custom", subject, windows=True, message_dir=tmp_path)
    panel = shown_panel(width)
    failed_parent(panel, command)
    box = panel._manual_label._command
    qtbot.waitUntil(lambda: box.isVisible() and box.viewport().width() > 100, timeout=5000)
    assert panel._manual_label.command() == command and panel._manual_label._words.text() == "Finish it by hand. In PowerShell:"

    box.selectAll()
    assert press_copy(box) == command  # the command and nothing else, in one line
    box.moveCursor(box.textCursor().MoveOperation.Start)
    qtbot.mouseDClick(box.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(20, 8))
    qtbot.mouseClick(box.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(20, 8))  # the third click takes the paragraph
    assert press_copy(box) == command

    if " -F " in command:
        return  # the path of the message file is as long as the test folder: this one may scroll
    # all of it is in view: nothing is cut and nothing is wider than the box
    layout = box.document().firstBlock().layout()
    widest = max(layout.lineAt(i).naturalTextWidth() for i in range(layout.lineCount()))
    assert box.verticalScrollBar().maximum() == 0 and widest <= box.viewport().width()
    assert panel.minimumSizeHint().width() <= 340


def test_the_command_survives_the_next_check_and_a_space_stays_the_space_it_is(qtbot, tmp_path, shown_panel):
    command = "git -C 'C:/KiCad/My\u00a0Parts' commit -m 'Add 10\u00a0µF' -- 'Custom'"  # no-break spaces name another folder
    panel = shown_panel(430)
    panel.set_committing()
    panel.show_outcome(make_outcome(
        parent_only=True, manual_command=command, manual_label="Finish it by hand. In PowerShell:",
        issues=(issue(Severity.ERROR, "commit.parent_failed", "The parent commit failed (git exit 1)."),),
    ))
    panel.begin_reprobe()
    panel.apply_probe(make_probe())
    assert panel._manual_label.command() == command and not panel._manual_label.isHidden()
    panel._manual_label._command.selectAll()
    assert press_copy(panel._manual_label._command) == command


def test_a_command_longer_than_the_box_scrolls_and_is_still_copied_whole(qtbot, shown_panel):
    command = f"git -C '{LONG_FOLDER * 8}' commit -m 'x' -- 'Custom'"
    panel = shown_panel(340)
    failed_parent(panel, command)
    box = panel._manual_label._command
    qtbot.waitUntil(lambda: box.isVisible() and box.verticalScrollBar().maximum() > 0, timeout=5000)
    assert box.height() < 200
    box.selectAll()
    assert press_copy(box) == command


# -- labels that show a text cut ------------------------------------------------------------------------------------------


def wrapped(qtbot, text, width=460):
    label = WrappedLabel()
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    qtbot.addWidget(label)
    label.resize(width, 200)
    label.setText(text)
    label.show()
    return label


def test_every_line_of_a_wrapped_label_keeps_its_words_and_its_break(qtbot):
    lines = [
        "Atomic_Amplifier_Operational / LM324N: the footprint file is missing: Custom/Footprints/Atomic_Footprints.pretty/SOIC-14_3.9x8.7mm.kicad_mod",
        "Atomic_Regulator_SwitchedCapacitor / TPS60403: no 3D model",
        "",
        "Atomic_Connector / J1: no datasheet",
    ]
    label = wrapped(qtbot, "\n".join(lines))
    shown = QLabel.text(label).split("\n")
    assert len(shown) == 4 and shown[1:] == lines[1:]  # only the first line holds a word that is too wide
    assert shown[0].startswith("Atomic_Amplifier_Operational / LM324N: the footprint file is missing: Custom/Foot")
    assert "..." in shown[0] and shown[0].endswith(".kicad_mod")
    assert label.text() == "\n".join(lines)


def test_copying_from_a_label_that_shows_a_word_cut_gives_the_whole_word(qtbot):
    path = f"{LONG_FOLDER}/Custom/3DModels/LM324N.step"
    text = f"⚠ 😀 Saved in {path} before the change.\nNothing else changed."
    label = wrapped(qtbot, text)
    shown = QLabel.text(label)
    assert path not in shown and "..." in shown
    units = len(shown.encode("utf-16-le")) // 2
    label.setSelection(0, units)
    assert press_copy(label) == text
    # a part of the text: every cut word it touches comes whole, the rest as selected
    start = len(shown[: shown.index("Saved")].encode("utf-16-le")) // 2
    label.setSelection(start, len("Saved in ") + 4)
    assert press_copy(label) == f"Saved in {path}"
    label.setSelection(start, 5)
    assert press_copy(label) == "Saved"


def test_a_label_that_shows_its_whole_text_copies_as_before(qtbot):
    label = wrapped(qtbot, "Nothing is cut here.")
    label.setSelection(0, 7)
    assert press_copy(label) == "Nothing"


def menu_of(monkeypatch, module, widget, pick):
    """Open the right-click menu of the widget and choose `pick` in it; returns the entries (text, enabled)."""
    seen, real = [], module.copy_menu

    class Menu:
        def __init__(self, *args):
            self.menu = real(*args)

        def exec(self, _position):
            for action in self.menu.actions():
                if action.isSeparator():
                    continue
                name = action.text().replace("&", "")
                seen.append((name, action.isEnabled()))
                if name == pick:
                    action.trigger()

    with monkeypatch.context() as patch:
        patch.setattr(module, "copy_menu", Menu)
        where = widget.mapToGlobal(QPoint(5, 5))
        QApplication.sendEvent(widget, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), where))
    return seen


def test_the_backup_folder_is_copied_whole_with_the_key_and_with_the_right_click_menu(qtbot, monkeypatch):
    view = ImportResultView()
    qtbot.addWidget(view)
    label = view._backup_label
    assert isinstance(label, ElidedLabel)
    label.setParent(None)
    qtbot.addWidget(label)
    label.resize(200, 24)
    label.set_full_text(f"{LONG_FOLDER}/backup/2026-12-08")
    label.show()
    assert "…" in label.text()

    assert menu_of(monkeypatch, import_result, label, "Select All") == [("Copy", False), ("Select All", True)]
    assert label.selectedText() == label.text()
    QGuiApplication.clipboard().setText("before")
    assert menu_of(monkeypatch, import_result, label, "Copy") == [("Copy", True), ("Select All", True)]
    assert QGuiApplication.clipboard().text() == f"{LONG_FOLDER}/backup/2026-12-08"
    assert press_copy(label) == f"{LONG_FOLDER}/backup/2026-12-08"


def test_the_project_field_of_the_migration_result_is_copied_whole(qtbot, make_dialog, tmp_path, monkeypatch):  # noqa: F811
    dialog = _result_dialog(qtbot, make_dialog, tmp_path)
    full = f"Board ({LONG_FOLDER}/{LONG_FOLDER[3:]})"
    dialog.set_destination(full, None, folder="x")
    dialog.resize(700, 600)
    dialog.show()
    edit = dialog._dest_edit
    qtbot.waitUntil(lambda: "…" in edit.text(), timeout=10000)
    assert menu_of(monkeypatch, migration_dialog, edit, "Select All") == [("Copy", False), ("Select All", True)]
    assert press_copy(edit) == full
    QGuiApplication.clipboard().setText("before")
    menu_of(monkeypatch, migration_dialog, edit, "Copy")
    assert QGuiApplication.clipboard().text() == full
    dialog.close()
