"""The step window of Check Remote with a fake core (Phase 22-14): the running state, every result state, Cancel, geometry.

No Git runs and nothing reaches a network: the core's check function is a fake that records its calls and answers a made-up
outcome. Made-up `example.com` hosts and an obvious sample secret only.
"""

import re
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QScrollBar, QWidget

from kicad_lib_manager import gitsync, gittexts
from kicad_lib_manager.models import Severity
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.git_step_dialog import GitStepDialog, SyncCore, open_step_window, squeeze

HOST = "example.com"
GOOD = gitsync.SyncOutcome(
    gitsync.NEWS, Severity.INFO, "example.com: you have 2 commits to push and 1 commit to pull.", HOST, "main", 2, 1, "a" * 40
)
CANCELLED = gitsync.SyncOutcome(gitsync.CANCELLED, Severity.INFO, "Cancelled. Nothing was changed.", HOST)
FAILED = gitsync.SyncOutcome(
    gittexts.NOT_REACHABLE, Severity.ERROR, gittexts.network_failure(gittexts.NOT_REACHABLE, "check", HOST), HOST,
    output=("fatal: unable to access 'https://example.com/o/r.git/': Could not resolve host: example.com",),
)


class Step:
    """The fake check function: what it answers, what it was given, and a gate that holds it until the test lets it go."""

    def __init__(self, answer=GOOD, steps=()):
        self.answer = answer
        self.steps = list(steps)
        self.calls: list[Path] = []
        self.stops = []
        self.gate: threading.Event | None = None
        self.clock_now = 0.0

    def check_remote(self, root, *, stop, on_step):
        self.calls.append(root)
        self.stops.append(stop)
        for line in self.steps:
            on_step(line)
        if self.gate is not None:
            for _ in range(1000):
                if self.gate.is_set() or stop():
                    break
                threading.Event().wait(0.01)
        return self.answer(stop) if callable(self.answer) else self.answer

    def core(self) -> SyncCore:
        return SyncCore(check_remote=self.check_remote, clock=lambda: self.clock_now)


@pytest.fixture
def make_step(qtbot, tmp_path):
    def make(step: Step | None = None, *, start=True, host=HOST, **kwargs) -> GitStepDialog:
        step = step or Step()
        dialog = GitStepDialog(tmp_path, "check", host=host, core=step.core(), **kwargs)
        qtbot.addWidget(dialog)
        dialog.step = step
        dialog.outcomes = []
        dialog.outcome_ready.connect(dialog.outcomes.append)
        dialog.show()
        if start:
            dialog.start()
        return dialog

    return make


def ended(qtbot, dialog):
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)


def visible_texts(dialog) -> list[str]:
    texts = [dialog.windowTitle()]
    for widget in dialog.findChildren(QWidget):
        texts.extend([widget.toolTip(), widget.statusTip(), widget.accessibleName()])
        if isinstance(widget, QLabel):
            texts.append(widget.text())
        if isinstance(widget, QPushButton):
            texts.append(widget.text())
    return [text for text in texts if text]


# -- while it runs --------------------------------------------------------------------------------------------------


def test_the_running_window_shows_the_heading_the_bar_the_step_line_the_sign_in_note_and_cancel(qtbot, make_step):
    step = Step()
    step.gate = threading.Event()
    dialog = make_step(step)
    assert dialog.windowTitle() == "Check Remote"
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.minimumWidth() == 440 and dialog.width() == 480
    assert dialog._heading.text() == "Checking example.com..."
    bar = dialog.findChildren(QProgressBar)[0]
    assert bar.minimum() == bar.maximum() == 0 and bar.isVisibleTo(dialog)
    assert dialog._step_label.text() == "Contacting example.com..."
    assert dialog._note.text() == (
        "If GitHub asks you to sign in, a browser window opens. Sign in there; Git remembers it. "
        "This app never asks for, sees or stores your password."
    )
    assert dialog._cancel_button.text() == "Cancel" and dialog._cancel_button.isVisibleTo(dialog)
    qtbot.waitUntil(dialog._cancel_button.hasFocus, timeout=5000)  # first focus
    assert dialog._cancel_button.isDefault()
    assert not dialog._close_button.isVisibleTo(dialog)
    assert dialog.is_running()
    step.gate.set()
    ended(qtbot, dialog)


def test_the_heading_is_the_focal_point_the_only_heading_text_and_first_in_the_window(qtbot, make_step):
    step = Step()
    step.gate = threading.Event()
    dialog = make_step(step)
    headings = [
        label for label in dialog.findChildren(QLabel)
        if label.font().pointSize() == theme.HEADING_PT and label.font().bold()
    ]
    assert headings == [dialog._heading]
    assert dialog.layout().itemAt(0).widget() is dialog._heading
    step.gate.set()
    ended(qtbot, dialog)
    headings = [
        label for label in dialog.findChildren(QLabel)
        if label.font().pointSize() == theme.HEADING_PT and label.font().bold()
    ]
    assert headings == [dialog._heading]  # still the only one: it becomes the result line


def test_the_step_lines_follow_the_core_and_the_step_starts_once(qtbot, make_step):
    step = Step(steps=["Receiving changes..."])
    step.gate = threading.Event()
    dialog = make_step(step)
    qtbot.waitUntil(lambda: dialog._step_label.text() == "Receiving changes...", timeout=5000)
    dialog.start()  # a second start does nothing
    step.gate.set()
    ended(qtbot, dialog)
    assert len(step.calls) == 1


def test_after_fifteen_seconds_without_an_answer_the_still_waiting_line_is_added(qtbot, make_step, dialogs):
    step = Step()
    step.gate = threading.Event()
    dialog = make_step(step)
    step.clock_now = 14.0
    dialog._check_slow()
    assert "Still waiting" not in dialog._step_label.text()
    step.clock_now = 16.0
    dialog._check_slow()
    dialog._check_slow()  # once
    assert dialog._step_label.text() == (
        "Contacting example.com...\nStill waiting for example.com. If a browser window opened, finish signing in there."
    )
    assert dialog.is_running() and dialogs.calls == []
    step.gate.set()
    ended(qtbot, dialog)


def test_the_still_waiting_timer_is_a_one_second_poll_and_stops_with_the_step(qtbot, make_step):
    step = Step()
    step.gate = threading.Event()
    dialog = make_step(step)
    assert dialog._slow_timer.isActive() and dialog._slow_timer.interval() == 1000
    step.gate.set()
    ended(qtbot, dialog)
    assert not dialog._slow_timer.isActive()


# -- the end: a result block, Show, Close ----------------------------------------------------------------------------


def test_a_good_check_hands_its_outcome_to_the_host_and_then_closes_itself(qtbot, make_step):
    dialog = make_step(Step(GOOD))
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=10000)
    assert dialog.outcomes == [GOOD] and dialog.result() == QDialog.DialogCode.Accepted


def test_the_outcome_is_handed_over_before_the_window_closes(qtbot, make_step):
    order = []
    dialog = make_step(Step(GOOD), start=False)
    dialog.outcome_ready.connect(lambda _outcome: order.append(("outcome", dialog.isVisible())))
    dialog.finished.connect(lambda _result: order.append(("closed", dialog.isVisible())))
    dialog.start()
    qtbot.waitUntil(lambda: len(order) == 2, timeout=10000)
    assert order == [("outcome", True), ("closed", False)]


def test_an_error_stays_open_with_its_sentence_in_a_tinted_block_and_close_as_default(qtbot, make_step, dialogs):
    dialog = make_step(Step(FAILED))
    ended(qtbot, dialog)
    assert dialog.isVisible() and dialog.outcomes == [FAILED]
    assert dialog._heading.text() == "✖ " + FAILED.text  # the heading became the result line
    assert theme.ERROR_TINT in dialog._heading.styleSheet() and theme.ERROR in dialog._heading.styleSheet()
    assert not dialog.findChildren(QProgressBar)[0].isVisibleTo(dialog) and not dialog._step_label.isVisibleTo(dialog)
    assert not dialog._note.isVisibleTo(dialog)
    assert dialog._close_button.isVisibleTo(dialog) and dialog._close_button.isDefault() and dialog._close_button.hasFocus()
    assert not dialog._cancel_button.isVisibleTo(dialog)
    assert dialogs.calls == []  # no message box opens: this window is the one surface
    dialog._close_button.click()
    assert not dialog.isVisible() and dialog.result() == QDialog.DialogCode.Accepted


@pytest.mark.parametrize(
    ("level", "tint", "glyph"),
    [(Severity.ERROR, theme.ERROR_TINT, "✖ "), (Severity.WARNING, theme.AMBER_TINT, "⚠ ")],
)
def test_each_level_has_its_own_tint_and_glyph(qtbot, make_step, level, tint, glyph):
    answer = gitsync.SyncOutcome("x", level, "Something to read.", HOST)
    dialog = make_step(Step(answer))
    ended(qtbot, dialog)
    assert tint in dialog._heading.styleSheet() and dialog._heading.text() == glyph + "Something to read."


def test_a_cancelled_step_says_nothing_was_changed_in_a_neutral_block(qtbot, make_step):
    dialog = make_step(Step(CANCELLED))
    ended(qtbot, dialog)
    assert dialog.isVisible() and dialog._heading.text() == "Cancelled. Nothing was changed."
    assert theme.SURFACE in dialog._heading.styleSheet()


def test_show_holds_what_git_said_and_only_when_it_said_something(qtbot, make_step):
    dialog = make_step(Step(FAILED))
    ended(qtbot, dialog)
    assert dialog._show_toggle.isVisibleTo(dialog) and not dialog._output.isVisibleTo(dialog)  # collapsed behind Show
    assert dialog._show_toggle.text() == "Show"
    dialog._show_toggle.click()
    assert dialog._output.isVisibleTo(dialog) and dialog._show_toggle.text() == "Hide"
    assert dialog._output.isReadOnly() and dialog._output.accessibleName() == "Git output"
    assert dialog._output.toPlainText() == FAILED.output[0]
    assert dialog._output.font().family() == theme.MONO_FAMILY

    quiet = make_step(Step(gitsync.SyncOutcome("x", Severity.ERROR, "Nothing said.", HOST)))
    ended(qtbot, quiet)
    assert not quiet._show_toggle.isVisibleTo(quiet) and not quiet._output.isVisibleTo(quiet)


def test_the_show_box_holds_at_most_eight_lines(qtbot, make_step):
    lines = tuple(f"line {number}" for number in range(30))
    dialog = make_step(Step(gitsync.SyncOutcome("x", Severity.ERROR, "Many lines.", HOST, output=lines)))
    ended(qtbot, dialog)
    dialog._show_toggle.click()
    assert dialog._output.toPlainText().splitlines() == list(lines[:8])


def test_a_worker_that_crashes_ends_with_one_sentence(qtbot, make_step):
    def crash(stop):
        raise RuntimeError("the helper crashed")

    dialog = make_step(Step(crash))
    ended(qtbot, dialog)
    assert dialog._heading.text() == (
        "✖ The Git step stopped unexpectedly: RuntimeError: the helper crashed. "
        "Nothing was changed. Close this window, then try again."
    )
    assert dialog.outcomes[0].level == Severity.ERROR


# -- Cancel ------------------------------------------------------------------------------------------------------


def test_cancel_sets_the_stop_flag_and_the_result_is_cancelled(qtbot, make_step):
    step = Step(lambda stop: CANCELLED if stop() else GOOD)
    step.gate = threading.Event()
    dialog = make_step(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    assert step.stops[0]() is False
    dialog._cancel_button.click()
    assert step.stops[0]() is True and not dialog._cancel_button.isEnabled()
    assert dialog._step_label.text() == "Cancelling..."
    ended(qtbot, dialog)
    assert dialog.outcomes == [CANCELLED] and dialog.isVisible()  # the window stays and shows the result


def test_escape_and_the_close_box_act_as_cancel_while_the_step_runs(qtbot, make_step):
    step = Step(lambda stop: CANCELLED if stop() else GOOD)
    step.gate = threading.Event()
    dialog = make_step(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.isVisible() and step.stops[0]() is True  # Esc did not close the window: it cancelled the step
    ended(qtbot, dialog)
    assert dialog.outcomes == [CANCELLED]
    dialog.close()  # after the result the close box closes
    assert not dialog.isVisible()


def test_the_close_box_while_running_is_ignored_and_cancels(qtbot, make_step):
    step = Step(lambda stop: CANCELLED if stop() else GOOD)
    step.gate = threading.Event()
    dialog = make_step(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    dialog.close()
    assert dialog.isVisible() and step.stops[0]() is True
    ended(qtbot, dialog)


def test_the_host_can_cancel_wait_for_the_end_and_close_at_once(qtbot, make_step):
    step = Step(lambda stop: CANCELLED if stop() else GOOD)
    step.gate = threading.Event()
    dialog = make_step(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    dialog.request_cancel()
    assert dialog.wait_for_end(5.0) is True  # the worker has returned: the process tree it started is gone
    dialog.close_now()
    assert not dialog.isVisible() and dialog.outcomes == []  # the result was dropped with the window


# -- geometry and text ----------------------------------------------------------------------------------------------


def test_a_150_character_host_or_file_name_elides_widens_nothing_and_shows_as_typed(qtbot, make_step):
    long_host = "h" * 150 + ".example.com"
    long_file = "Atomic_" + "f" * 150 + ".kicad_sym"
    text = f"{long_host} & {long_file} <b>not bold</b> could not be reached."
    answer = gitsync.SyncOutcome("x", Severity.ERROR, text, long_host, output=(long_file * 2,))
    dialog = make_step(Step(answer), host=long_host)
    width = dialog.width()
    assert "..." in dialog._heading.text() and len(dialog._heading.text()) < 200
    ended(qtbot, dialog)
    assert dialog.width() == width
    assert "..." in dialog._heading.text() and "&" in dialog._heading.text() and "<b>not bold</b>" in dialog._heading.text()
    assert dialog._heading.toolTip() == "✖ " + text  # the whole text is the tooltip
    dialog._show_toggle.click()
    assert not any(
        bar.isVisible() for bar in dialog.findChildren(QScrollBar) if bar.orientation() == Qt.Orientation.Horizontal
    )
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()


def test_the_window_resizes_in_width_only(qtbot, make_step):
    step = Step()
    step.gate = threading.Event()
    dialog = make_step(step)
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    dialog.resize(700, 600)
    qtbot.waitUntil(lambda: dialog.width() == 700, timeout=5000)
    assert dialog.height() < 600
    step.gate.set()
    ended(qtbot, dialog)


def test_squeeze_cuts_only_words_longer_than_the_limit():
    assert squeeze("a short sentence of short words") == "a short sentence of short words"
    cut = squeeze("see " + "x" * 100 + " now", 20)
    assert cut == "see " + "x" * 9 + "..." + "x" * 8 + " now" and len(cut.split()[1]) == 20


def test_every_text_of_the_window_is_plain_language_and_holds_no_address(qtbot, make_step):
    dialog = make_step(Step(FAILED))
    ended(qtbot, dialog)
    banned = re.compile(r"(?<![\w-])(ref|origin|upstream|token|staged|fast-forward|merge|credential|HEAD)(?![\w-])")
    for text in visible_texts(dialog):
        assert not banned.search(text), text


def test_a_planted_secret_in_the_host_or_the_step_line_is_cut(qtbot, make_step):
    word = "pw" + "secret" + "word"
    dirty = f"https://name:{word}" + "@" + "example.com/o/r"
    step = Step(steps=[f"From {dirty}"])
    step.gate = threading.Event()
    dialog = make_step(step, host=dirty)
    qtbot.waitUntil(lambda: dialog._step_label.text().startswith("From "), timeout=5000)
    for text in visible_texts(dialog):
        assert word not in text
    step.gate.set()
    ended(qtbot, dialog)


# -- the frame functions --------------------------------------------------------------------------------------------


def test_an_unknown_action_and_an_action_without_a_function_are_refused(qtbot, tmp_path):
    with pytest.raises(ValueError):
        GitStepDialog(tmp_path, "launch")
    dialog = GitStepDialog(tmp_path, "push", core=Step().core())
    qtbot.addWidget(dialog)
    with pytest.raises(ValueError):
        dialog.start()  # Push has no function in this plan


def test_the_default_core_is_the_real_check_and_has_no_push_or_pull_yet():
    core = SyncCore()
    assert core.check_remote is gitsync.check_remote
    assert core.push is None and core.pull is None


def test_open_step_window_starts_the_step_over_its_parent_and_reports_the_end(qtbot, tmp_path):
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.show()
    step = Step(FAILED)
    got, closed = [], []
    dialog = open_step_window(
        tmp_path, parent, "check", host=HOST, core=step.core(), on_outcome=got.append, on_closed=lambda: closed.append(1)
    )
    ended(qtbot, dialog)
    assert got == [FAILED] and step.calls == [tmp_path]
    dialog._close_button.click()
    qtbot.waitUntil(lambda: bool(closed), timeout=5000)


def test_opening_show_makes_the_window_tall_enough_for_the_box_and_closing_it_shrinks_it_again(qtbot, make_step):
    dialog = make_step(Step(FAILED))
    ended(qtbot, dialog)
    closed_height = dialog.height()
    dialog._show_toggle.click()
    qtbot.waitUntil(lambda: dialog.height() > closed_height, timeout=5000)
    assert dialog.height() >= dialog._output.height() + dialog._heading.height()  # nothing is clipped
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    dialog._show_toggle.click()
    qtbot.waitUntil(lambda: dialog.height() == closed_height, timeout=5000)
