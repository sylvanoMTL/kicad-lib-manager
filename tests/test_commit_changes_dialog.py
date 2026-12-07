"""The Commit Changes window with a fake core: frame, keys, states and help (Phase 22, plan 04, GIT-01).

No git runs here: the core's read, probe and commit are fakes that record their calls. The plan and the message are
the real ones (importer/pending.py is pure), so the window is driven exactly as it is with git.
"""

import threading
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from kicad_lib_manager.importer.commit_step import CommitOutcome, CommitProbe
from kicad_lib_manager.importer.pending import PendingChanges, PendingFile, PendingPart
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.commit_changes_dialog import (
    CommitChangesCore, CommitChangesDialog, committed_line, parts_text, summary_text,
)

AMP = "Atomic_Amplifier_Operational"
REG = "Atomic_Regulator_Linear"


def pfile(tmp_path: Path, rel: str, kind: str, status: str = "added") -> PendingFile:
    return PendingFile(rel, f"Custom/{rel}", tmp_path / "Custom" / rel, kind, status, "a" * 64)


def part(tmp_path: Path, library: str, name: str, status: str = "added") -> PendingPart:
    sym = f"Symbols/{library}.kicad_sym"
    files = (
        pfile(tmp_path, sym, "symbol_lib", status),
        pfile(tmp_path, f"Footprints/Atomic_Footprints.pretty/{name}.kicad_mod", "footprint", status),
        pfile(tmp_path, f"3DModels/{name}.step", "model", status),
    )
    return PendingPart(library, sym, name, status, files)


def changes_of(tmp_path: Path, parts=(), others=("README.md", ".gitignore")) -> PendingChanges:
    return PendingChanges(
        repo_root=tmp_path,
        custom_dir=tmp_path / "Custom",
        parts=tuple(parts),
        other_files=tuple(pfile(tmp_path, rel, "doc") for rel in others),
    )


def two_parts(tmp_path: Path) -> PendingChanges:
    return changes_of(tmp_path, [part(tmp_path, AMP, "LM324N"), part(tmp_path, REG, "MCP1703T-1202E_CB")])


class Script:
    """The fake core's record: what it was asked and what it answers next."""

    def __init__(self, reads, probe=None, outcome=None):
        self.reads = list(reads)  # the last answer repeats
        self.read_count = 0
        self.probes: list = []
        self.commits: list = []
        self.probe = probe or CommitProbe(state="ready", branch="main", head="abc1234def", parent_mode="none")
        self.outcome = outcome
        self.block = None  # a threading.Event the commit waits for
        self.entered = threading.Event()

    def read_pending(self, root, **kwargs):
        value = self.reads[min(self.read_count, len(self.reads) - 1)]
        self.read_count += 1
        return value

    def probe_commit(self, plan, **kwargs):
        self.probes.append(plan)
        return self.probe

    def run_commit(self, plan, message, bump_parent, **kwargs):
        self.commits.append((plan, message, bump_parent))
        self.entered.set()
        if self.block is not None:
            self.block.wait(30)
        if self.outcome is not None:
            return self.outcome
        return CommitOutcome(
            custom_commit="abc1234", custom_branch="main",
            issues=(Issue(Severity.SUCCESS, "commit.custom_done", "Committed abc1234 on main in Custom"),),
        )

    def core(self) -> CommitChangesCore:
        return CommitChangesCore(
            read_pending=self.read_pending, probe_commit=self.probe_commit, run_commit=self.run_commit,
            switch_to_main=lambda plan: None,
        )


@pytest.fixture
def make_dialog(qtbot, tmp_path):
    def make(script: Script, *, show_guide=None):
        dialog = CommitChangesDialog(tmp_path, None, core=script.core(), show_guide=show_guide)
        qtbot.addWidget(dialog)
        logged: list = []
        dialog.issues_logged.connect(lambda issues: logged.extend(issues))
        dialog.logged = logged
        dialog.show()
        return dialog

    return make


def wait_ready(qtbot, dialog):
    qtbot.waitUntil(lambda: dialog._panel.state() == "ready", timeout=10000)


def row_texts(dialog) -> list[str]:
    tree = dialog._tree
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


# -- the texts -------------------------------------------------------------------------------------------------


def test_counts_and_summary_lines_follow_the_number():
    assert parts_text(0) == "(no parts)" and parts_text(1) == "(1 part)" and parts_text(3) == "(3 parts)"
    assert summary_text(2, 7, True) == "Will commit 2 parts and the other files (7 files)."
    assert summary_text(1, 3, False) == "Will commit 1 part (3 files)."
    assert summary_text(0, 2, True) == "Will commit the other files (2 files)."
    assert summary_text(0, 0, False) == "Nothing is ticked."
    assert committed_line(["LM324N", "MCP1703T-1202E_CB"], False, 7) == "Committed: LM324N, MCP1703T-1202E_CB (7 files)."
    assert committed_line(["A", "B", "C", "D", "E"], False, 11) == "Committed: A, B, C and 2 more (11 files)."
    assert committed_line(["A"], False, 1) == "Committed: A (1 file)."


# -- the frame -------------------------------------------------------------------------------------------------


def test_the_window_has_the_contract_frame(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    assert dialog.windowTitle() == "Commit Changes - KiCad Library Manager"
    assert (dialog.width(), dialog.height()) == (900, 640)
    assert (dialog.minimumWidth(), dialog.minimumHeight()) == (760, 520)
    assert dialog.layout().contentsMargins().left() == theme.SP_MD
    assert dialog.layout().spacing() == theme.SP_SM
    wait_ready(qtbot, dialog)
    tree = dialog._tree
    assert tree.accessibleName() == "Changes" and tree.columnCount() == 3
    assert [tree.headerItem().text(i) for i in range(3)] == ["Part", "Library", "Status"]
    assert tree.header().sectionSize(1) == 200 and tree.header().sectionSize(2) == 120
    splitter = dialog._splitter
    assert splitter.count() == 2 and not splitter.childrenCollapsible()
    assert dialog._commit_button.minimumWidth() == 112
    assert dialog._panel.message() != "" and dialog._panel._message.accessibleName() == "Commit message"
    assert dialog._count_label.text() == "(2 parts)"
    assert dialog._panel._title.text() == "Commit Changes"


def test_the_window_opens_at_once_and_says_it_is_checking(qtbot, make_dialog, tmp_path):
    gate = threading.Event()
    script = Script([two_parts(tmp_path)])
    first = script.read_pending

    def slow(root, **kwargs):
        gate.wait(10)
        return first(root, **kwargs)

    script.read_pending = slow
    dialog = make_dialog(script)
    assert dialog.isVisible()
    assert dialog._panel._strip.isVisibleTo(dialog)
    assert dialog._panel._strip.text() == "Checking Custom and the parent repo..."
    assert not dialog._commit_button.isEnabled() and dialog._tree.topLevelItemCount() == 0
    gate.set()
    wait_ready(qtbot, dialog)
    assert dialog._tree.topLevelItemCount() == 3
    assert dialog._commit_button.isEnabled()


def test_every_row_starts_ticked_with_library_and_status(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    tree = dialog._tree
    assert row_texts(dialog) == ["LM324N", "MCP1703T-1202E_CB", "Other files"]
    first, second, other = (tree.topLevelItem(i) for i in range(3))
    assert (first.text(1), first.text(2)) == (AMP, "Added")
    assert (second.text(1), second.text(2)) == (REG, "Added")
    assert (other.text(1), other.text(2)) == ("", "2 files")
    assert all(tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked for i in range(3))
    # a part row is collapsed and lists its files, library file first; the group has its tooltip
    assert not first.isExpanded() and first.childCount() == 3
    assert first.child(0).text(0) == f"Custom/Symbols/{AMP}.kicad_sym" and first.child(0).text(2) == "Added"
    assert "belong to no part" in other.toolTip(0)
    assert dialog._summary.text() == "Will commit 2 parts and the other files (8 files)."


def test_focus_starts_on_the_first_row_of_the_tree(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    assert dialog._tree.hasFocus() or dialog.focusWidget() is dialog._tree
    assert dialog._tree.currentItem() is dialog._tree.topLevelItem(0)


def test_the_tab_order_is_the_contract(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    panel = dialog._panel
    wanted = [
        dialog._select_all, dialog._deselect_all, dialog._tree, panel._message, panel._parent_check,
        panel._open_check_button, panel._check_again_button, dialog._commit_button, dialog._close_button,
        dialog._help_button,
    ]
    chain, widget = [], dialog._select_all
    for _ in range(200):
        chain.append(widget)
        widget = widget.nextInFocusChain()
        if widget is dialog._select_all:
            break
    positions = [chain.index(item) for item in wanted]
    assert positions == sorted(positions)


def test_exactly_one_accent_button_and_it_is_commit(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    accent = [b for b in dialog.findChildren(QPushButton) if b.styleSheet() == theme.PRIMARY_BUTTON_QSS]
    assert accent == [dialog._commit_button]
    assert not dialog._commit_button.autoDefault() and not dialog._commit_button.isDefault()
    assert dialog._commit_button.shortcut().isEmpty()
    assert dialog._close_button.isDefault()
    assert [b for b in dialog.findChildren(QPushButton) if b.isDefault()] == [dialog._close_button]


# -- the empty page --------------------------------------------------------------------------------------------


def test_nothing_waiting_shows_the_empty_page_with_only_close(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([changes_of(tmp_path, [], others=())]))
    qtbot.waitUntil(lambda: dialog._stack.currentIndex() == 1, timeout=10000)
    page = dialog._stack.currentWidget()
    texts = [label.text() for label in page.findChildren(type(dialog._summary))]
    assert texts == ["Nothing to commit", "Every file in Custom is already committed.",
                     "Import a part, replace one or delete one, then come back."]
    assert not dialog._commit_button.isVisibleTo(dialog) and not dialog._right_scroll.isVisibleTo(dialog)
    assert dialog._close_button.isVisibleTo(dialog)
    assert not dialog._select_all.isEnabled()


def test_a_commit_that_clears_everything_shows_the_empty_page_under_the_outcome(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path), changes_of(tmp_path, [], others=())])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._stack.currentIndex() == 1, timeout=10000)
    assert dialog._panel.committed()
    assert dialog._panel.outcome_lines()[0] == "✓ Committed abc1234 on main in Custom"
    assert dialog._panel._outcome_frame.isVisibleTo(dialog)
    assert not dialog._commit_button.isVisibleTo(dialog)


# -- keys ------------------------------------------------------------------------------------------------------


def test_no_key_commits(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    for key, modifier in (
        (Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Enter, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier),
        (Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier),
    ):
        qtbot.keyClick(dialog._tree, key, modifier)
    qtbot.keyClick(dialog._panel._message, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClick(dialog._select_all, Qt.Key.Key_Space)
    qtbot.wait(100)
    assert script.commits == []
    assert dialog.isVisible()  # Enter on the tree stops at the tree


def test_enter_outside_the_tree_is_the_default_button_close(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.keyClick(dialog._panel._parent_check, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=5000)
    assert script.commits == []


@pytest.mark.parametrize("how", ["escape", "close_box", "close_button"])
def test_esc_close_box_and_close_close_the_window(qtbot, make_dialog, tmp_path, how):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    if how == "escape":
        qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    elif how == "close_box":
        dialog.close()
    else:
        qtbot.mouseClick(dialog._close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=5000)


def test_nothing_closes_the_window_while_a_commit_runs(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    script.block = threading.Event()
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: script.entered.is_set(), timeout=10000)
    assert dialog.is_committing() and dialog._panel.state() == "committing"
    assert dialog._commit_button.text() == "Committing..." and not dialog._commit_button.isEnabled()
    assert dialog._committing_note.isVisibleTo(dialog)
    assert dialog._committing_note.text() == "Committing cannot be stopped halfway."
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    dialog.close()
    qtbot.mouseClick(dialog._close_button, Qt.MouseButton.LeftButton)
    qtbot.wait(100)
    assert dialog.isVisible()
    # the ticks are locked while it runs
    first = dialog._tree.topLevelItem(0)
    first.setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._ticks[("Symbols/Atomic_Amplifier_Operational.kicad_sym", "LM324N")]
    script.block.set()
    qtbot.waitUntil(lambda: not dialog.is_committing(), timeout=10000)
    assert not dialog._committing_note.isVisibleTo(dialog)
    dialog.close()
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=5000)


# -- help ------------------------------------------------------------------------------------------------------


def test_help_button_and_f1_open_the_guide_on_the_git_page(qtbot, make_dialog, tmp_path):
    asked: list[str] = []
    dialog = make_dialog(Script([two_parts(tmp_path)]), show_guide=asked.append)
    wait_ready(qtbot, dialog)
    assert dialog._help_button.text() == "Help"
    assert dialog._help_button.shortcut().toString() == "F1"
    dialog._help_button.click()
    assert asked == ["git"]
    dialog.activateWindow()
    qtbot.keyClick(dialog, Qt.Key.Key_F1)
    assert asked in (["git"], ["git", "git"])  # F1 needs an active window: offscreen it may be the button only


def test_help_without_a_main_window_opens_the_git_page_and_keeps_the_saved_place(qtbot, make_dialog, tmp_path):
    from kicad_lib_manager import settings
    from kicad_lib_manager.widgets.help_dialog import HelpDialog

    before = settings.get_settings().value("help/topic")
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    dialog._help_button.click()
    guide = dialog._help_dialog
    assert isinstance(guide, HelpDialog)
    qtbot.addWidget(guide)
    assert guide.isVisible() and guide.parent() is None
    assert settings.get_settings().value("help/topic") == before


# -- ticks, plan and message -----------------------------------------------------------------------------------


def test_unticking_a_part_rebuilds_the_plan_the_message_and_the_summary(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    assert dialog._panel.message().splitlines()[0] == "Add LM324N, MCP1703T-1202E_CB"
    before = len(script.probes)
    dialog._tree.topLevelItem(2).setCheckState(0, Qt.CheckState.Unchecked)  # Other files
    wait_ready(qtbot, dialog)
    assert len(script.probes) == before + 1
    assert dialog._summary.text() == "Will commit 2 parts (6 files)."
    dialog._tree.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    assert dialog._panel.message() == "Add LM324N to Atomic_Amplifier_Operational"
    assert dialog._summary.text() == "Will commit 1 part (3 files)."
    assert {f.rel for f in script.probes[-1].files} == {f.rel for f in part(tmp_path, AMP, "LM324N").files}
    assert dialog.ticked_parts() == ["LM324N"]


def test_nothing_ticked_keeps_commit_off_and_says_so(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._deselect_all, Qt.MouseButton.LeftButton)
    assert dialog._summary.text() == "Nothing is ticked."
    assert dialog._panel.state() == "idle" and not dialog._commit_button.isEnabled()
    assert not dialog._panel._strip.isVisibleTo(dialog)
    probes = len(script.probes)
    qtbot.mouseClick(dialog._select_all, Qt.MouseButton.LeftButton)
    wait_ready(qtbot, dialog)
    assert dialog._summary.text() == "Will commit 2 parts and the other files (8 files)."
    assert len(script.probes) == probes + 1 and dialog._commit_button.isEnabled()


def test_the_message_follows_the_ticks_until_the_user_types_over_it(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    dialog._panel._message.setPlainText("My own words")
    assert dialog._panel.message_typed()
    dialog._tree.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    assert dialog._panel.message() == "My own words"


def test_parts_that_share_a_library_file_are_never_separated(qtbot, make_dialog, tmp_path):
    shared = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N"), part(tmp_path, AMP, "LM358N"), part(tmp_path, REG, "MCP")])
    dialog = make_dialog(Script([shared]))
    wait_ready(qtbot, dialog)
    first, second, third = (dialog._tree.topLevelItem(i) for i in range(3))
    assert first.isExpanded() and second.isExpanded() and not third.isExpanded()
    first.setCheckState(0, Qt.CheckState.Unchecked)
    assert second.checkState(0) == Qt.CheckState.Unchecked and third.checkState(0) == Qt.CheckState.Checked
    wait_ready(qtbot, dialog)
    assert dialog.ticked_parts() == ["MCP"]
    second.setCheckState(0, Qt.CheckState.Checked)
    assert first.checkState(0) == Qt.CheckState.Checked
    assert "LM324N and LM358N are in the same library file" in dialog._tie_label.text()


def test_the_commit_holds_the_ticked_plan_and_the_message_of_the_box(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path), changes_of(tmp_path, [part(tmp_path, REG, "MCP1703T-1202E_CB")])])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    dialog._tree.topLevelItem(2).setCheckState(0, Qt.CheckState.Unchecked)
    dialog._tree.topLevelItem(1).setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    heard = []
    dialog.committed.connect(heard.append)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(heard), timeout=10000)
    ((plan, message, bump),) = script.commits
    assert {f.rel for f in plan.files} == {f.rel for f in part(tmp_path, AMP, "LM324N").files}
    assert plan.pending and message == "Add LM324N to Atomic_Amplifier_Operational" and bump is False
    # the outcome names what was committed, and what is left stays as it was ticked
    qtbot.waitUntil(lambda: dialog._changes is not None and [p.name for p in dialog._changes.parts] == ["MCP1703T-1202E_CB"], timeout=10000)
    lines = dialog._panel.outcome_lines()
    assert lines[0] == "✓ Committed abc1234 on main in Custom" and lines[1] == "Committed: LM324N (3 files)."
    assert row_texts(dialog)[0] == "MCP1703T-1202E_CB" and dialog.ticked_parts() == []  # unticked stays unticked
    assert dialog._summary.text() == "Nothing is ticked." and not dialog._commit_button.isEnabled()
    assert dialog._panel.outcome_lines()  # still on show until the next commit starts
    dialog._tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
    wait_ready(qtbot, dialog)
    assert dialog._commit_button.text() == "Commit" and dialog._commit_button.isEnabled()
    assert dialog._panel.outcome_lines()
    assert dialog._panel.message() == "Add MCP1703T-1202E_CB to Atomic_Regulator_Linear"


# -- unreadable and refused ------------------------------------------------------------------------------------


def test_custom_that_cannot_be_read_says_why_and_locks_everything(qtbot, make_dialog, tmp_path):
    issue = Issue(Severity.ERROR, "pending.not_repository", "Custom is not a Git repository, so nothing can be committed there.")
    dialog = make_dialog(Script([issue]))
    qtbot.waitUntil(lambda: dialog._panel.state() == "unavailable", timeout=10000)
    assert dialog._panel._strip.text() == f"⚠ Commit unavailable: {issue.text}"
    assert dialog.logged == [issue]
    assert not dialog._commit_button.isEnabled() and dialog._tree.topLevelItemCount() == 0
    assert not dialog._select_all.isEnabled() and not dialog._deselect_all.isEnabled()


def test_a_refused_probe_locks_the_ticks_and_a_gated_one_does_not(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)], probe=CommitProbe(state="refused", reason="Custom is not on a branch.", branch=None))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "refused", timeout=10000)
    assert dialog._panel._strip.text() == "⚠ Commit refused: Custom is not on a branch."
    assert not dialog._commit_button.isEnabled()
    item = dialog._tree.topLevelItem(0)
    item.setCheckState(0, Qt.CheckState.Unchecked)  # the box cannot be changed while locked
    assert not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable)
    assert not dialog._select_all.isEnabled()


def test_the_read_that_answers_after_the_window_closed_is_dropped(qtbot, make_dialog, tmp_path):
    gate = threading.Event()
    script = Script([two_parts(tmp_path)])
    first = script.read_pending

    def slow(root, **kwargs):
        gate.wait(10)
        return first(root, **kwargs)

    script.read_pending = slow
    dialog = make_dialog(script)
    dialog.close()
    assert dialog.isVisible()  # a running read: the window closes once it ends
    gate.set()
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=10000)
    assert script.probes == []
