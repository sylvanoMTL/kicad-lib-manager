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
from kicad_lib_manager.widgets.path_text import plain_tip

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
    assert dialog._heading.toolTip() == plain_tip("✖ " + text)  # the whole text, as typed, is the tooltip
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
    core = SyncCore(check_remote=Step().check_remote, pull=None)
    dialog = GitStepDialog(tmp_path, "pull", core=core)
    qtbot.addWidget(dialog)
    with pytest.raises(ValueError):
        dialog.start()  # a core without a function for the step is a mistake of the caller, said at once


def test_the_default_core_is_the_real_check_push_and_pull():
    core = SyncCore()
    assert core.check_remote is gitsync.check_remote
    assert core.push is gitsync.push and core.pull is gitsync.pull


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


# -- the Push step (plan 22-15) --------------------------------------------------------------------------------------

PUSHED = gitsync.SyncOutcome(
    gitsync.PUSHED, Severity.SUCCESS, "Pushed 2 commits to example.com (branch main).", HOST, "main", 0, 0, "a" * 40
)
NOTHING = gitsync.SyncOutcome(
    gitsync.NOTHING_TO_PUSH, Severity.INFO, "Nothing to push: example.com already has all your commits.", HOST, "main", 0, 0
)


class PushStep:
    """The fake push function: counts the commits to the window, answers, and can be held until the test lets it go."""

    def __init__(self, answer=PUSHED, count=2):
        self.answer = answer
        self.count = count
        self.calls = []
        self.stops = []
        self.gate = None

    def push(self, root, *, stop, on_step, on_count):
        self.calls.append(root)
        self.stops.append(stop)
        if self.count is not None:
            on_count(self.count)
        on_step("Sending the new commits...")
        if self.gate is not None:
            for _ in range(1000):
                if self.gate.is_set() or stop():
                    break
                threading.Event().wait(0.01)
        return self.answer(stop) if callable(self.answer) else self.answer

    def core(self):
        return SyncCore(push=self.push, check_remote=Step().check_remote)


@pytest.fixture
def make_push(qtbot, tmp_path):
    def make(step=None, *, start=True, **kwargs) -> GitStepDialog:
        step = step or PushStep()
        dialog = GitStepDialog(tmp_path, "push", host=HOST, core=step.core(), **kwargs)
        qtbot.addWidget(dialog)
        dialog.step = step
        dialog.outcomes = []
        dialog.outcome_ready.connect(dialog.outcomes.append)
        dialog.show()
        if start:
            dialog.start()
        return dialog

    return make


def test_the_push_window_is_titled_push_and_its_heading_says_how_many_commits_once_they_are_counted(qtbot, make_push):
    step = PushStep()
    step.gate = threading.Event()
    dialog = make_push(step)
    assert dialog.windowTitle() == "Push"
    qtbot.waitUntil(lambda: dialog._heading.text() == "Pushing 2 commits to example.com...", timeout=5000)
    assert dialog.is_running()
    step.gate.set()
    ended(qtbot, dialog)


def test_a_push_without_a_count_says_pushing_to_the_host_and_one_commit_is_the_number_s_form(qtbot, make_push):
    step = PushStep(count=None)
    step.gate = threading.Event()
    dialog = make_push(step)
    assert dialog._heading.text() == "Pushing to example.com..."
    step.gate.set()
    ended(qtbot, dialog)
    held = PushStep(count=1)
    held.gate = threading.Event()
    one = make_push(held)
    qtbot.waitUntil(lambda: one._heading.text() == "Pushing 1 commit to example.com...", timeout=5000)
    held.gate.set()
    ended(qtbot, one)


def test_the_push_window_says_what_is_sent_and_to_which_repository_while_it_runs_and_not_after(qtbot, make_push):
    step = PushStep()
    step.gate = threading.Event()
    scope = gittexts.push_scope("example.com/owner/repository", "main")
    dialog = make_push(step, scope=scope)
    assert dialog._scope.isVisibleTo(dialog)
    assert dialog._scope.text() == (
        "This sends the commits of Custom (branch main) to example.com/owner/repository. "
        "Parts that are not committed yet are not sent."
    )
    step.gate.set()
    ended(qtbot, dialog)
    assert not dialog._scope.isVisibleTo(dialog)


def test_a_window_without_a_scope_shows_no_scope_line(qtbot, make_step):
    dialog = make_step()
    assert not dialog._scope.isVisibleTo(dialog)
    ended(qtbot, dialog)


def test_a_good_push_stays_open_with_a_success_block_and_a_close_button(qtbot, make_push):
    dialog = make_push()
    ended(qtbot, dialog)
    assert dialog.outcomes == [PUSHED]
    assert dialog._heading.text() == "✓ Pushed 2 commits to example.com (branch main)."
    assert dialog.isVisible() and dialog._close_button.isVisibleTo(dialog) and dialog._close_button.isDefault()


def test_nothing_to_push_is_a_neutral_block_without_a_glyph_and_the_window_stays(qtbot, make_push):
    dialog = make_push(PushStep(NOTHING))
    ended(qtbot, dialog)
    assert dialog._heading.text() == "Nothing to push: example.com already has all your commits."
    assert dialog.isVisible()


def test_the_push_cancel_button_says_what_cancel_means_for_a_push(qtbot, make_push):
    step = PushStep()
    step.gate = threading.Event()
    dialog = make_push(step)
    assert "Check Remote" in dialog._cancel_button.toolTip() and "Nothing is changed" not in dialog._cancel_button.toolTip()
    step.gate.set()
    ended(qtbot, dialog)


def test_cancel_while_the_sign_in_runs_sets_the_stop_flag_once_and_the_result_waits_for_the_process_to_end(qtbot, make_push):
    cancelled = gitsync.SyncOutcome(gitsync.CANCELLED, Severity.INFO, "Cancelled. Nothing was sent.", HOST, "main")
    released = threading.Event()

    def answer(stop):
        released.wait(10)  # the process tree is still being ended
        return cancelled if stop() else PUSHED

    step = PushStep(answer)
    step.gate = threading.Event()
    dialog = make_push(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    dialog._cancel_button.click()
    dialog._cancel_button.click()  # a second press does nothing: the button is already off
    assert step.stops[0]() is True and not dialog._cancel_button.isEnabled()
    assert dialog._step_label.text() == "Cancelling..."
    qtbot.wait(300)
    assert dialog.outcome() is None and dialog.is_running()  # no result until the process has ended
    released.set()
    ended(qtbot, dialog)
    assert dialog.outcomes == [cancelled] and dialog._heading.text() == "Cancelled. Nothing was sent."


def test_a_push_that_does_not_know_what_arrived_shows_an_amber_block_that_names_check_remote(qtbot, make_push):
    unknown = gitsync.SyncOutcome(
        gitsync.CANCELLED, Severity.WARNING, gittexts.push_cancelled_unknown(HOST), HOST, "main", uncertain=True
    )
    dialog = make_push(PushStep(unknown))
    ended(qtbot, dialog)
    assert dialog._heading.text() == "⚠ " + gittexts.push_cancelled_unknown(HOST)
    assert "Git > Check Remote" in dialog._heading.text()
    assert theme.AMBER_TINT in dialog._heading.styleSheet()


# -- Pull (plan 22-16): Cancel works until the files are written, then it is off -------------------------------------------

PULLED = gitsync.SyncOutcome(
    gitsync.PULLED, Severity.SUCCESS, "Pulled 1 commit from example.com. 3 files changed in Custom.", HOST, "main", 0, 0,
    "b" * 40, files=("a", "b", "c"),
)
NOTHING_TO_PULL = gitsync.SyncOutcome(
    gitsync.NOTHING_TO_PULL, Severity.INFO, "Nothing to pull: Custom already has everything from example.com.", HOST, "main",
    0, 0, "b" * 40,
)


class PullStep:
    """A fake pull: it may call on_apply (the files are about to be written), waits on a gate (or the stop flag), answers."""

    def __init__(self, answer=PULLED, *, applies=True, hold=True):
        self.answer = answer
        self.applies = applies
        self.gate = threading.Event()
        if not hold:
            self.gate.set()
        self.stops = []
        self.keywords: list[set] = []

    def pull(self, root, *, stop, on_step, on_apply):
        self.keywords.append({"stop", "on_step", "on_apply"})
        self.stops.append(stop)
        on_step("Contacting example.com...")
        if self.applies:
            on_apply()
        for _ in range(1000):
            if self.gate.is_set() or (stop() and not self.applies):
                break
            threading.Event().wait(0.01)
        return self.answer(stop) if callable(self.answer) else self.answer

    def core(self):
        return SyncCore(pull=self.pull)


@pytest.fixture
def make_pull(qtbot, tmp_path):
    def make(step=None, *, start=True):
        step = step or PullStep()
        dialog = GitStepDialog(tmp_path, "pull", host=HOST, core=step.core())
        qtbot.addWidget(dialog)
        dialog.step = step
        dialog.show()
        if start:
            dialog.start()
        return dialog

    return make


def test_the_pull_window_runs_the_pull_with_the_three_keywords_and_says_what_it_does(qtbot, make_pull):
    step = PullStep(applies=False, hold=False)
    dialog = make_pull(step)
    assert dialog.windowTitle() == "Pull" and dialog.action == "pull"
    ended(qtbot, dialog)
    assert step.keywords == [{"stop", "on_step", "on_apply"}]
    assert dialog._heading.text() == "✓ Pulled 1 commit from example.com. 3 files changed in Custom."


def test_cancel_works_before_the_update_and_the_result_is_nothing_was_changed(qtbot, make_pull):
    cancelled = gitsync.SyncOutcome(gitsync.CANCELLED, Severity.INFO, "Cancelled. Nothing was changed.", HOST, "main")
    step = PullStep(lambda stop: cancelled if stop() else PULLED, applies=False)
    dialog = make_pull(step)
    qtbot.waitUntil(lambda: bool(step.stops), timeout=5000)
    assert dialog._cancel_button.isEnabled()
    assert dialog._cancel_button.toolTip() == "Stop this step. Nothing is changed."
    dialog._cancel_button.click()
    assert step.stops[0]() is True
    ended(qtbot, dialog)
    assert dialog._heading.text() == "Cancelled. Nothing was changed."


def test_from_the_update_on_cancel_is_disabled_with_its_tip_and_escape_and_the_close_box_do_nothing(qtbot, make_pull):
    step = PullStep()
    dialog = make_pull(step)
    qtbot.waitUntil(lambda: not dialog._cancel_button.isEnabled(), timeout=5000)
    assert dialog._cancel_button.toolTip() == dialog._cancel_button.statusTip() == "The update cannot be stopped halfway."
    assert dialog._step_label.text() == "Updating the files of Custom..."
    assert not dialog._note.isVisibleTo(dialog)  # nothing waits for the remote any more
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    dialog.close()
    dialog._cancel_button.click()
    qtbot.wait(100)
    assert dialog.isVisible() and dialog.is_running()
    assert step.stops[0]() is False  # the stop flag was never set
    step.gate.set()
    ended(qtbot, dialog)
    assert dialog._heading.text() == "✓ Pulled 1 commit from example.com. 3 files changed in Custom."


def test_the_still_waiting_line_never_appears_during_the_update(qtbot, make_pull):
    clock = {"now": 0.0}
    step = PullStep()
    step_core = SyncCore(pull=step.pull, clock=lambda: clock["now"])
    dialog = GitStepDialog(Path("."), "pull", host=HOST, core=step_core)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.start()
    qtbot.waitUntil(lambda: not dialog._cancel_button.isEnabled(), timeout=5000)
    clock["now"] = 100.0
    dialog._check_slow()
    assert "Still waiting" not in dialog._step_label.text()
    step.gate.set()
    ended(qtbot, dialog)


def test_nothing_to_pull_is_a_neutral_block_without_a_glyph(qtbot, make_pull):
    dialog = make_pull(PullStep(NOTHING_TO_PULL, applies=False, hold=False))
    ended(qtbot, dialog)
    assert dialog._heading.text() == "Nothing to pull: Custom already has everything from example.com."
    assert theme.SURFACE in dialog._heading.styleSheet()


def test_a_line_added_under_the_result_is_tinted_by_its_level_and_shows_no_address(qtbot, make_pull):
    dialog = make_pull(PullStep(applies=False, hold=False))
    ended(qtbot, dialog)
    dialog.add_result_line("After this update 1 part no longer passes the atomic rule: LM324N.", Severity.WARNING)
    dialog.add_result_line("KiCad reads another folder.", Severity.INFO)
    dialog.add_result_line("Could not read https://name:" + "pw" + "word@example.com/o/r.", Severity.ERROR)
    lines = dialog.extra_lines()
    assert lines[0] == "⚠ After this update 1 part no longer passes the atomic rule: LM324N."
    assert lines[1] == "KiCad reads another folder."
    assert lines[2].startswith("✖ ") and "pw" + "word" not in lines[2]
    labels = dialog._extra_lines
    assert theme.AMBER_TINT in labels[0].styleSheet() and theme.ERROR_TINT in labels[2].styleSheet()
    layout = dialog.layout()
    assert layout.indexOf(dialog._heading) == 0 and layout.indexOf(labels[0]) == 1 and layout.indexOf(labels[2]) == 3
    qtbot.waitUntil(lambda: dialog.height() >= dialog.layout().totalHeightForWidth(dialog.width()), timeout=3000)
    # the lines are readable, not collapsed to an empty box (the picture of the first version showed that)
    qtbot.waitUntil(lambda: all(label.height() >= label.fontMetrics().height() for label in labels), timeout=3000)
    assert labels[0].height() >= 2 * labels[0].fontMetrics().height()  # the long sentence wraps onto a second line


def test_a_complete_update_that_git_did_not_end_normally_shows_the_success_then_the_warning_and_what_git_said(qtbot, make_pull):
    warned = gitsync.SyncOutcome(
        gitsync.PULLED, Severity.SUCCESS, "Pulled 1 commit from example.com. 3 files changed in Custom.", HOST, "main", 0, 0,
        "b" * 40, files=("a.step",), output=("error: the script failed",), note=gittexts.UPDATE_WARNING,
    )
    dialog = make_pull(PullStep(warned, applies=False, hold=False))
    ended(qtbot, dialog)
    assert dialog._heading.text() == "✓ Pulled 1 commit from example.com. 3 files changed in Custom."
    assert dialog.extra_lines() == [
        "⚠ The update is complete, but Git did not end normally afterwards. Press Show to see what it said."
    ]
    assert dialog._output.toPlainText() == "error: the script failed"


def test_an_update_that_could_not_be_put_back_is_an_error_block_that_names_the_files(qtbot, make_pull):
    halfway = gitsync.SyncOutcome(
        gitsync.UPDATE_HALFWAY, Severity.ERROR, gittexts.update_halfway(["Symbols/A.kicad_sym"]), HOST, "main", 0, 2,
        "b" * 40, files=("Symbols/A.kicad_sym",),
    )
    dialog = make_pull(PullStep(halfway, applies=False, hold=False))
    ended(qtbot, dialog)
    assert dialog._heading.text().startswith("✖ The update stopped halfway and these files could not be put back: Symbols/A.kicad_sym.")
    assert theme.ERROR_TINT in dialog._heading.styleSheet() and dialog.extra_lines() == []
