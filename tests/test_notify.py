"""The one outcome dialog (18-13, A4): its box, its switch, and the test recorder and guard that stand in for it."""

import pytest

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import notify


@pytest.fixture
def boxes(monkeypatch):
    """Every QMessageBox exec of the test is kept (not shown) and answers 0; the list holds the boxes."""
    kept = []

    def fake_exec(self):
        kept.append(self)
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    return kept


def test_show_outcome_builds_one_window_modal_box(qtbot, dialogs, boxes):
    parent = QWidget()
    qtbot.addWidget(parent)

    dialogs.real(parent, "Generate Tables", ["first", "second"], "warning")

    assert len(boxes) == 1
    box = boxes[0]
    assert box.windowTitle() == "Generate Tables"
    assert box.icon() == QMessageBox.Icon.Warning
    assert box.text() == "first\n\nsecond"
    assert box.textFormat() == Qt.TextFormat.PlainText
    assert box.standardButtons() == QMessageBox.StandardButton.Ok
    assert box.windowModality() == Qt.WindowModality.WindowModal
    assert box.parent() is parent


@pytest.mark.parametrize(
    "level, icon",
    [
        ("error", QMessageBox.Icon.Critical),
        ("warning", QMessageBox.Icon.Warning),
        ("info", QMessageBox.Icon.Information),
        ("whatever", QMessageBox.Icon.Warning),
    ],
)
def test_levels_give_icons(qtbot, dialogs, boxes, level, icon):
    parent = QWidget()
    qtbot.addWidget(parent)

    dialogs.real(parent, "Rescan", ["a line"], level)

    assert boxes[0].icon() == icon


def test_done_dialogs_follow_the_switch(qtbot, dialogs, boxes, monkeypatch):
    parent = QWidget()
    qtbot.addWidget(parent)
    monkeypatch.setattr(notify, "SHOW_DONE_WARNING_DIALOGS", False)

    dialogs.real(parent, "Generate Tables", ["done, with a warning"], "warning", done=True)
    assert boxes == []

    dialogs.real(parent, "Generate Tables", ["a refusal"], "error")
    assert len(boxes) == 1


def test_done_dialogs_show_while_the_switch_is_on(qtbot, dialogs, boxes):
    parent = QWidget()
    qtbot.addWidget(parent)
    assert notify.SHOW_DONE_WARNING_DIALOGS is True

    dialogs.real(parent, "Generate Tables", ["done, with a warning"], "warning", done=True)

    assert len(boxes) == 1


def test_no_lines_no_box(qtbot, dialogs, boxes):
    parent = QWidget()
    qtbot.addWidget(parent)

    dialogs.real(parent, "Rescan", [], "info")
    dialogs.real(parent, "Rescan", ["", "   "], "info")
    assert boxes == []

    dialogs.real(parent, "Rescan", ["same", "", "same", "other", "same"], "info")
    assert len(boxes) == 1
    assert boxes[0].text() == "same\n\nother"


def test_level_for():
    info = Issue(Severity.INFO, "a", "x")
    warning = Issue(Severity.WARNING, "b", "y")
    error = Issue(Severity.ERROR, "c", "z")

    assert notify.level_for([info, warning, error]) == "error"
    assert notify.level_for([warning, info]) == "warning"
    assert notify.level_for([info]) == "info"
    assert notify.level_for([]) == "info"


def test_the_recorder_stands_in(dialogs):
    notify.show_outcome(None, "T", ["x"], "info", done=True)

    assert len(dialogs.calls) == 1
    record = dialogs.calls[0]
    assert record.parent is None
    assert record.title == "T"
    assert record.lines == ("x",)
    assert record.level == "info"
    assert record.done is True


def test_unexpected_modal_box_fails_the_test(qapp, request, _no_real_message_box):
    box = QMessageBox()
    box.setWindowTitle("Surprise")

    with pytest.raises(AssertionError) as raised:
        box.exec()

    assert request.node.nodeid in str(raised.value)
    assert "Surprise" in str(raised.value)
    assert _no_real_message_box.titles == ["Surprise"]
    _no_real_message_box.titles.clear()  # the guard's own teardown would fail this test otherwise


@pytest.mark.real_dialogs
def test_box_is_deleted_after_it_closes(qtbot, dialogs, monkeypatch):
    parent = QWidget()
    qtbot.addWidget(parent)
    runs = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: runs.append(self) or 0)

    dialogs.real(parent, "Title", ["line"], "warning")

    assert len(runs) == 1
    # control: the box is still a child of its parent until the event loop deletes it
    assert len(parent.findChildren(QMessageBox)) == 1
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert parent.findChildren(QMessageBox) == []
