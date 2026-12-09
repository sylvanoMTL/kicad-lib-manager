"""Undo This Commit in the History window and in the main window, with a fake undo (plan 22-31, UI-SPEC section 5b).

No Git runs here: tests/test_git_undo.py has the undo itself and tests/test_owner_steps.py the whole way with real Git.
"""

import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton
from test_git_menu import make_history_core
from test_history_dialog import Script, entry, make_dialog, select, sha  # noqa: F401
from test_main_window_pull import READY, log_lines, make_window  # noqa: F401

from kicad_lib_manager import gitstate, gitsync, gittexts, main_window
from kicad_lib_manager.gitsync import SyncOutcome
from kicad_lib_manager.gitundo import Effect, UndoPlan
from kicad_lib_manager.importer import pending
from kicad_lib_manager.models import Severity
from kicad_lib_manager.widgets.undo_commit_page import KICAD_OPEN_TEXT, UndoCore

AMPLIFIERS = "Atomic_Amplifier_Operational"
BACK = Effect("LM324N", AMPLIFIERS, pending.ADDED)
GOES = Effect("LM358N", AMPLIFIERS, pending.REMOVED)
NOTES = Effect("notes.txt", "Custom/notes.txt", pending.CHANGED, is_part=False)
SUBJECT = f"Remove LM324N from {AMPLIFIERS}"
DONE = SyncOutcome(gitsync.UNDONE, Severity.SUCCESS, f"Undone: {SUBJECT}. LM324N is back in {AMPLIFIERS}.", files=("a", "b"))
LATER = SyncOutcome("changed_later", Severity.ERROR, gittexts.undo_changed_later(["Symbols/A.kicad_sym"]))


def plan_of(*effects: Effect) -> UndoPlan:
    return UndoPlan(sha(3), SUBJECT, "", sha(3), (), effects)


class FakeUndo:
    """An UndoCore that answers what a test says; gate holds the undo back until it is set."""

    def __init__(self, plan=None, outcome=DONE, *, remote=True, checkout=None, kicad=()):
        self.planned, self.outcome = plan if plan is not None else plan_of(BACK), outcome
        self.remote, self.checkout, self.kicad = remote, checkout, kicad
        self.reason: str | None = None
        self.asked, self.undone = [], []
        self.gate: threading.Event | None = None

    def plan(self, _root, commit):
        self.asked.append(commit)
        return self.planned

    def undo(self, _root, commit):
        self.undone.append(commit)
        if self.gate is not None:
            self.gate.wait(20)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def core(self) -> UndoCore:
        return UndoCore(
            self.plan, self.undo, lambda: self.reason, lambda: self.remote, lambda: self.checkout, lambda: list(self.kicad)
        )


def commits(*, first=True) -> Script:
    """The deletion on top, a combining commit, an ordinary one and (first) the very first commit."""
    found = [entry(4, SUBJECT), entry(3, "Combine changes from github.com"), entry(2, "Add LM324N"), entry(1, "Starter files")]
    parents = [(sha(3),), (sha(2), sha(9)), (sha(1),), ()]
    return Script([replace(item, parents=ids) for item, ids in zip(found, parents)])


@pytest.fixture
def asking(qtbot, make_dialog):  # noqa: F811
    """asking(fake): the window with the question open for the newest commit."""

    def make(fake: FakeUndo, script: Script | None = None):
        dialog = make_dialog(script or commits(), undo=fake.core())
        dialog.ended = []
        dialog.undo_ended.connect(dialog.ended.append)
        dialog._undo_button.click()
        qtbot.waitUntil(dialog.is_asking, timeout=10000)
        return dialog

    return make


# -- the button -----------------------------------------------------------------------------------------------------------------


def test_the_button_follows_the_selected_commit_and_the_app(make_dialog):  # noqa: F811
    fake = FakeUndo()
    dialog = make_dialog(commits(), undo=fake.core())
    button = dialog._undo_button
    assert button.text() == "Undo This Commit..." and button.shortcut().isEmpty() and not button.isDefault()
    assert button.isEnabled() and button.toolTip() == (
        "Give the files of this commit their earlier version again. You are asked first, and the history stays complete."
    )
    for row, tip in ((1, gittexts.UNDO_COMBINING), (3, gittexts.UNDO_FIRST_COMMIT)):
        select(dialog, row)
        assert (button.isEnabled(), button.toolTip()) == (False, tip)
    select(dialog, 2)
    assert button.isEnabled()
    fake.reason = gitstate.BUSY_SCAN
    dialog.refresh_undo()
    assert (button.isEnabled(), button.toolTip()) == (False, "Wait for the scan to finish.")


def test_before_the_list_is_read_and_without_commits_there_is_nothing_to_undo(make_dialog):  # noqa: F811
    dialog = make_dialog(Script([]), state="empty", undo=FakeUndo().core())
    assert not dialog._undo_button.isEnabled() and dialog._undo_button.toolTip() == ""


def test_undo_needs_the_git_of_a_pull_and_waits_for_what_a_pull_waits_for():
    assert gitstate.undo_refusal(READY) is None and gitstate.undo_refusal(None) is None
    assert gitstate.undo_refusal(replace(READY, remote=None)) is None  # it needs no remote
    assert gitstate.undo_refusal(READY, gitstate.BUSY_COMMIT) == "Close the Commit Changes window first."
    old = replace(READY, version=(2, 31, 0))
    assert gitstate.undo_refusal(old, gitstate.BUSY_SCAN) == gitstate.pull_state(old).tip


# -- a refusal ------------------------------------------------------------------------------------------------------------------


def test_a_refusal_is_one_row_and_one_log_line_and_goes_with_the_selection(qtbot, make_dialog, dialogs):  # noqa: F811
    fake = FakeUndo(replace(LATER, output=("one", "two")))
    dialog = make_dialog(commits(), undo=fake.core())
    dialog._undo_button.click()
    assert dialog._undo_note.text() == "Checking what would change..." and dialog._undo_note.isVisible()
    assert not dialog._undo_button.isEnabled()
    qtbot.waitUntil(lambda: dialog._plan_task is None, timeout=10000)
    assert not dialog.is_asking() and not dialog._undo_note.isVisible()
    assert dialog._results.texts() == ["✖ " + LATER.text]
    assert [issue.text for issue in dialog.logged] == [LATER.text] and dialogs.calls == []
    assert dialog._results.toggle.isVisible() and not dialog._results.output.isVisible()
    dialog._results.toggle.click()
    assert dialog._results.output.isVisible() and dialog._results.output.toPlainText() == "one\ntwo"
    select(dialog, 2)
    assert not dialog._results.isVisible() and dialog._results.texts() == []


def test_an_answer_for_a_commit_that_is_no_longer_selected_is_dropped(qtbot, make_dialog):  # noqa: F811
    fake, go = FakeUndo(), threading.Event()
    core = replace(fake.core(), plan=lambda root, commit: (go.wait(20), fake.plan(root, commit))[1])
    dialog = make_dialog(commits(), undo=core)
    dialog._undo_button.click()
    select(dialog, 2)
    assert dialog._undo_button.isEnabled() and not dialog._undo_note.isVisible()
    go.set()
    qtbot.waitUntil(lambda: bool(fake.asked), timeout=10000)
    qtbot.wait(100)
    assert not dialog.is_asking() and dialog._results.texts() == []


# -- the question ---------------------------------------------------------------------------------------------------------------


def test_the_question_says_what_changes_and_keep_commit_is_the_answer_of_every_key(qtbot, asking):
    fake = FakeUndo(plan_of(BACK, GOES, NOTES), checkout="KiCad reads another folder.", kicad=("kicad.exe",))
    dialog = asking(fake)
    page = dialog._question
    assert page.title.full_text() == SUBJECT and "Alex Example" in page.meta.full_text() and sha(4)[:7] in page.meta.full_text()
    assert page.rows() == [
        ("LM324N comes back", AMPLIFIERS), ("LM358N is removed", AMPLIFIERS),
        ("notes.txt goes back to its earlier version", "Custom/notes.txt"),
    ]
    assert page.body.text() == (
        "The undo is saved as a new commit, so the history stays complete and you can undo it again. "
        "It is not sent anywhere until you press Git > Push."
    )
    assert page.missing.text() == "KiCad projects that use LM358N will show a missing symbol."
    assert page.checkout_note.text() == "⚠ KiCad reads another folder."
    qtbot.waitUntil(page.kicad_note.isVisible, timeout=10000)
    assert page.kicad_note.text() == f"⚠ {KICAD_OPEN_TEXT}"
    assert page.keep_button.isDefault() and page.keep_button.hasFocus()
    assert [b.text() for b in dialog.findChildren(QPushButton) if b.isVisible()] == ["Undo Commit", "Keep Commit"]

    QTest.keyClick(dialog, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.is_asking()
    for leave in (
        lambda: QTest.keyClick(page.keep_button, Qt.Key.Key_Return), lambda: QTest.keyClick(page.undo_button, Qt.Key.Key_Return),
        lambda: QTest.keyClick(dialog, Qt.Key.Key_Escape), dialog.close,
    ):
        leave()
        assert not dialog.is_asking() and dialog.isVisible() and dialog._tree.hasFocus()
        assert dialog._results.texts() == [] and dialog.selected_sha() == sha(4)
        dialog._undo_button.click()
        qtbot.waitUntil(dialog.is_asking, timeout=10000)
    assert fake.undone == [] and dialog.logged == []


def test_without_a_remote_nothing_is_said_about_sending_and_without_warnings_there_are_none(asking):
    page = asking(FakeUndo(remote=False))._question
    assert page.body.text() == gittexts.UNDO_SAVED_AS_COMMIT
    assert not page.missing.isVisible() and not page.checkout_note.isVisible() and not page.kicad_note.isVisible()


def test_something_that_began_meanwhile_stops_the_answer(asking):
    fake = FakeUndo()
    dialog = asking(fake)
    fake.reason = gitstate.BUSY_SCAN
    dialog._question.undo_button.click()
    assert fake.undone == [] and dialog._results.texts() == ["Wait for the scan to finish."] and not dialog.is_asking()


# -- running, and the result ------------------------------------------------------------------------------------------------------


def test_while_it_runs_the_window_cannot_be_left_and_then_the_new_commit_is_selected(qtbot, asking):
    script = commits()
    fake = FakeUndo(outcome=replace(DONE, note="A note."))
    fake.gate = threading.Event()
    dialog = asking(fake, script)
    started = []
    dialog.undo_started.connect(lambda: started.append(dialog.is_undoing()))
    page = dialog._question
    page.undo_button.click()
    assert started == [True] and page.running.text() == "Undoing the commit..." and page.progress.isVisible()
    assert not page.undo_button.isEnabled() and not page.keep_button.isEnabled()
    for leave in (lambda: QTest.keyClick(dialog, Qt.Key.Key_Escape), dialog.close, dialog.close_now):
        leave()
        assert dialog.isVisible() and dialog.is_asking() and dialog.is_undoing()

    script.entries = [replace(entry(0, f'Undo "{SUBJECT}"'), parents=(sha(4),)), *script.entries]
    fake.gate.set()
    qtbot.waitUntil(lambda: bool(dialog.ended) and not dialog.is_busy(), timeout=10000)
    assert fake.undone == [sha(3)] and dialog.ended == [fake.outcome] and not dialog.is_asking()
    assert dialog.selected_sha() == sha(0) and dialog._undo_button.isEnabled()
    dialog.add_result_line("What follows.")
    assert dialog._results.texts() == ["✓ " + DONE.text, "⚠ A note.", "⚠ What follows."]  # the new selection did not clear it
    dialog.close()
    assert not dialog.isVisible()


def test_a_failed_undo_keeps_the_list_and_a_broken_step_says_that_it_does_not_know(qtbot, asking):
    script = commits()
    failed = SyncOutcome(gitsync.UPDATE_FAILED, Severity.ERROR, gittexts.UNDO_FAILED, output=("said",))
    dialog = asking(FakeUndo(outcome=failed), script)
    dialog._question.undo_button.click()
    qtbot.waitUntil(lambda: bool(dialog.ended), timeout=10000)
    assert dialog._results.texts() == ["✖ " + gittexts.UNDO_FAILED] and dialog._results.toggle.isVisible()
    assert len(script.log_calls) == 1 and dialog.selected_sha() == sha(4)

    dialog = asking(FakeUndo(outcome=RuntimeError("broken")))
    dialog._question.undo_button.click()
    qtbot.waitUntil(lambda: bool(dialog.ended), timeout=10000)
    assert dialog.ended == [None] and not dialog.is_undoing()
    assert dialog._results.texts()[0].startswith("✖ The Git step stopped unexpectedly: RuntimeError: broken.")
    assert "Nothing was changed" not in dialog._results.texts()[0] and len(dialog.logged) == 1


@pytest.mark.parametrize("size", [(720, 440), (900, 560)])
def test_long_names_and_many_rows_stay_inside_the_window(qtbot, asking, size):
    """The smallest window, twenty long names, every note, and then a long answer with what Git said."""
    many = [Effect(f"PART{n}_" + "X" * 150, "Atomic_" + "Y" * 150, pending.REMOVED) for n in range(20)]
    long = SyncOutcome(gitsync.UPDATE_FAILED, Severity.ERROR, gittexts.undo_halfway(["Symbols/" + "Z" * 150] * 4),
                       output=tuple("line " * 40 for _ in range(8)), note=gittexts.undo_kept_meanwhile(["Symbols/" + "Z" * 150]))
    fake = FakeUndo(plan_of(*many), long, checkout="KiCad reads C:/" + "W" * 150 + " instead.", kicad=("kicad.exe",))
    dialog = asking(fake)
    dialog.resize(*size)
    page = dialog._question
    qtbot.waitUntil(page.kicad_note.isVisible, timeout=10000)

    def whole(window, *widgets):
        """Each widget lies inside `window` (its place, or the content that scrolls), one under the other and not squeezed."""
        bottom = 0
        for widget in widgets:
            top = widget.mapTo(window, QPoint(0, 0))
            assert top.y() >= bottom and top.x() >= 0 and top.x() + widget.width() <= window.width(), widget
            assert widget.height() >= (widget.heightForWidth(widget.width()) if widget.hasHeightForWidth() else 0), widget
            bottom = top.y() + widget.height()
        assert bottom <= window.height()

    qtbot.wait(20)
    assert (dialog.width(), dialog.height()) == size
    content = page.scroll.widget()
    whole(content, page.title, page.meta, page.table, page.body, page.missing, page.kicad_note, page.checkout_note)
    whole(dialog, page.scroll, page.keep_button)
    assert content.width() <= page.scroll.viewport().width() and page.table.height() >= 4 * 28  # the heading and three parts
    page.undo_button.click()
    qtbot.waitUntil(lambda: bool(dialog.ended), timeout=10000)
    dialog._results.toggle.click()
    qtbot.wait(20)
    assert (dialog.width(), dialog.height()) == size
    results = dialog._results
    whole(results.widget(), *results._rows, results.toggle, results.output)
    whole(dialog, dialog._stack, results, dialog._close_button)
    assert results.widget().width() <= results.viewport().width() and dialog._tree.height() >= 60


# -- the main window --------------------------------------------------------------------------------------------------------------


@pytest.fixture
def history(qtbot, make_window, monkeypatch):  # noqa: F811
    """history(fake): the main window with History open on the fake commits and the fake undo behind the real wiring."""

    def make(fake: FakeUndo):
        monkeypatch.setattr(main_window, "HISTORY_CORE", replace(make_history_core(), commit_log=commits().commit_log))
        monkeypatch.setattr(main_window.gitundo, "plan_undo", fake.plan)
        monkeypatch.setattr(main_window.gitundo, "undo_commit", fake.undo)
        window = make_window()
        window._act_history.trigger()
        dialog = window._history_dialog
        qtbot.waitUntil(lambda: dialog.shown_state() == "list" and not dialog.is_busy(), timeout=10000)
        return window, dialog

    return make


def confirm(qtbot, dialog):
    dialog._undo_button.click()
    qtbot.waitUntil(dialog.is_asking, timeout=10000)
    dialog._question.undo_button.click()


def test_the_app_is_locked_while_it_runs_and_reads_custom_again_after_it(qtbot, history, make_window, dialogs):  # noqa: F811
    fake = FakeUndo()
    fake.gate = threading.Event()
    window, dialog = history(fake)
    world = make_window.world
    world.parts = {"Atomic_A": [("LM358N", False)]}
    blocked = []
    window._catalog = SimpleNamespace(set_blocked=blocked.append, is_job_running=lambda: False, is_finishing=lambda: False,
                                      close=lambda: None, holds_download=lambda: False)
    confirm(qtbot, dialog)
    assert window._git_busy_reason() == "Wait for the undo to finish." == blocked[-1]
    assert window._act_pull.toolTip() == "Wait for the undo to finish." and not window._act_pull.isEnabled()
    for control in (window._act_generate, window._rescan_btn, window._act_import, window._act_commit_changes):
        assert not control.isEnabled()
    world.parts = {"Atomic_A": [("LM358N", False), ("LM324N", True)]}
    reads = len(make_window.world.own_args)
    fake.gate.set()
    qtbot.waitUntil(lambda: world.own_scans == 1 and window._reading() is None, timeout=10000)
    qtbot.waitUntil(lambda: len(dialog._results.texts()) == 2 and not dialog.is_busy(), timeout=10000)
    assert len(world.own_args) == reads + 1 and world.scans == 0 and world.progress_windows == 0
    assert window._git_busy_reason() is None and blocked[-1] is None and dialog._undo_button.isEnabled()
    follows = "After this undo 1 part no longer passes the atomic rule: LM324N. Open Libraries > Check Atomic Parts... to see why."
    assert dialog._results.texts() == ["✓ " + DONE.text, "⚠ " + follows]
    lines = log_lines(window)
    assert lines.count(DONE.text) == 1 and lines.count(follows) == 1 and dialogs.calls == []
    window._catalog = None


def test_a_failed_undo_reads_only_the_counts_again(qtbot, history, make_window, _no_git_state_read):  # noqa: F811
    failed = SyncOutcome(gitsync.UPDATE_FAILED, Severity.ERROR, gittexts.UNDO_FAILED)
    window, dialog = history(FakeUndo(outcome=failed))
    before = len(_no_git_state_read.calls)
    confirm(qtbot, dialog)
    qtbot.waitUntil(lambda: len(_no_git_state_read.calls) > before, timeout=10000)
    assert make_window.world.own_scans == 0 and gittexts.UNDO_FAILED in log_lines(window)


def test_closing_the_app_waits_for_a_running_undo(qtbot, history):
    fake = FakeUndo()
    fake.gate = threading.Event()
    window, dialog = history(fake)
    confirm(qtbot, dialog)
    window.close()
    assert window.isVisible() and dialog.is_undoing()
    fake.gate.set()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)


def test_closing_the_app_over_the_question_undoes_nothing(qtbot, history):
    fake = FakeUndo()
    window, dialog = history(fake)
    dialog._undo_button.click()
    qtbot.waitUntil(dialog.is_asking, timeout=10000)
    window.close()
    assert not window.isVisible() and fake.undone == []
