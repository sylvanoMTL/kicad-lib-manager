"""The Commit Changes window with a fake core: frame, keys, states and help (Phase 22, plan 04, GIT-01).

No git runs here: the core's read, probe and commit are fakes that record their calls. The plan and the message are
the real ones (importer/pending.py is pure), so the window is driven exactly as it is with git.
"""

import random
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QPoint, Qt, Signal
from PySide6.QtWidgets import QPushButton, QSizePolicy

from kicad_lib_manager import gittexts
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.commit_gate import AtomicFailure, BrokenLink, GateResult, refusal_summary
from kicad_lib_manager.importer.commit_step import CommitOutcome, CommitProbe, SwitchOutcome
from kicad_lib_manager.importer.content import ContentText
from kicad_lib_manager.importer.pending import PendingChanges, PendingFile, PendingPart
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.commit_changes_dialog import (
    CommitChangesCore, CommitChangesDialog, committed_line, parts_text, summary_text,
)
from kicad_lib_manager.widgets.path_text import plain_tip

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

    def __init__(self, reads, probe=None, outcome=None, probe_for=None):
        self.reads = list(reads)  # the last answer repeats
        self.probe_for = probe_for  # a function plan -> CommitProbe that replaces `probe`
        self.diffs: list = []
        self.switches: list = []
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
        if self.probe_for is not None:
            return self.probe_for(plan)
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

    def pending_diff(self, plan, rel, **kwargs):
        self.diffs.append((plan, rel))
        return ContentText(f"{rel} - last commit vs now", rel, f"+ the new text of {rel}", "diff")

    def switch_to_main(self, plan):
        self.switches.append(plan)
        return self.switch_outcome

    switch_outcome = None

    def core(self) -> CommitChangesCore:
        return CommitChangesCore(
            read_pending=self.read_pending, probe_commit=self.probe_commit, run_commit=self.run_commit,
            switch_to_main=self.switch_to_main, pending_diff=self.pending_diff,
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


def test_the_part_names_stay_readable_at_the_minimum_size_and_the_opening_size_is_as_before(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    tree = dialog._tree
    header = tree.header()
    qtbot.waitUntil(lambda: header.sectionSize(1) == 200, timeout=5000)  # the opening size: the columns as before
    assert header.sectionSize(2) == 120

    dialog.resize(*dialog.minimumSize().toTuple())
    qtbot.waitUntil(lambda: dialog.width() == dialog.minimumWidth(), timeout=5000)
    qtbot.waitUntil(lambda: header.sectionSize(1) < 200, timeout=5000)

    assert header.sectionSize(0) >= 190  # room for a tick box and a part number of 20 characters
    assert header.sectionSize(1) >= 56 and header.sectionSize(2) == 120  # the Library column gave way, Status did not
    assert header.sectionSize(0) + header.sectionSize(1) + header.sectionSize(2) <= tree.viewport().width()
    assert tree.topLevelItem(0).toolTip(1) != ""  # the whole library name stays the tooltip of the elided cell

    dialog.resize(900, 640)
    qtbot.waitUntil(lambda: header.sectionSize(1) == 200, timeout=5000)  # and it comes back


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
    assert dialog._tie_label.text() == (
        f"LM324N and LM358N are in the same library file ({AMP}.kicad_sym), so they are committed together."
    )
    first.setCheckState(0, Qt.CheckState.Unchecked)
    assert second.checkState(0) == Qt.CheckState.Unchecked and third.checkState(0) == Qt.CheckState.Checked
    assert dialog._tie_label.text() == "Unticking LM324N also unticked LM358N: they share a library file."
    wait_ready(qtbot, dialog)
    assert dialog.ticked_parts() == ["MCP"]
    second.setCheckState(0, Qt.CheckState.Checked)
    assert first.checkState(0) == Qt.CheckState.Checked
    assert dialog._tie_label.text() == "Ticking LM358N also ticked LM324N: they share a library file."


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


# -- why a part is blocked (plan 22-06, D-02) ------------------------------------------------------------------


def failure(library: str, name: str, text: str, rule: str = "description") -> AtomicFailure:
    return AtomicFailure(library, f"Custom/Symbols/{library}.kicad_sym", name, rule, text)


def gated(gate: GateResult, **fields) -> CommitProbe:
    fields.setdefault("reason", refusal_summary(gate) + ".")
    return CommitProbe(state="gated", branch="main", head="abc1234def", parent_mode="none", gate=gate, **fields)


def ready_probe() -> CommitProbe:
    return CommitProbe(state="ready", branch="main", head="abc1234def", parent_mode="none")


def key_of(library: str, name: str) -> tuple[str, str]:
    return (f"Symbols/{library}.kicad_sym", name)


def three_parts(tmp_path: Path) -> PendingChanges:
    return changes_of(
        tmp_path,
        [part(tmp_path, AMP, "LM324N"), part(tmp_path, REG, "MCP1703T-1202E_CB"), part(tmp_path, "Atomic_Connector", "USB-C")],
    )


def failing_script(tmp_path: Path, *failing: tuple[str, str], texts=("Description is empty",)) -> Script:
    """A script whose probe refuses exactly while one of the failing parts is in the plan."""

    def probe_for(plan):
        broken = [item for item in failing if f"Symbols/{item[0]}.kicad_sym" in {f.rel for f in plan.files}]
        if not broken:
            return ready_probe()
        gate = GateResult(blocking=tuple(failure(library, name, text) for library, name in broken for text in texts))
        return gated(gate)

    return Script([three_parts(tmp_path)], probe_for=probe_for)


def test_a_failing_part_is_amber_names_its_reasons_and_keeps_commit_off(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(failing_script(tmp_path, (REG, "MCP1703T-1202E_CB"), texts=("Description is empty", "Datasheet is missing")))
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    item = dialog._items[key_of(REG, "MCP1703T-1202E_CB")]
    assert item.text(2) == "Added · 2 rules"
    assert not item.icon(2).isNull() and item.isExpanded()
    assert all(item.foreground(column).color().name().lower() == theme.AMBER.lower() for column in range(3))
    # one amber reason row per broken rule, before the file rows, each without the library and part words
    texts = [item.child(i).text(0) for i in range(item.childCount())]
    assert texts[:2] == ["⚠ Description is empty", "⚠ Datasheet is missing"]
    assert texts[2] == f"Custom/Symbols/{REG}.kicad_sym" and item.childCount() == 5
    assert item.child(0).foreground(0).color().name().lower() == theme.AMBER.lower()
    assert item.child(0).data(0, Qt.ItemDataRole.UserRole + 2) is None  # a reason row opens no file view
    # the others are plain, and the strip carries the contract's advice; the tree is the list (no second list)
    other = dialog._items[key_of(AMP, "LM324N")]
    assert other.text(2) == "Added" and not other.isExpanded() and other.icon(2).isNull()
    assert dialog._panel._strip.text() == (
        "⚠ Commit refused: 1 part breaks the atomic rule. Untick it to commit the others, or fix it first."
    )
    assert not dialog._panel._gate_lines.isVisibleTo(dialog)
    assert not dialog._commit_button.isEnabled()
    assert dialog._panel._open_check_button.isVisibleTo(dialog) and dialog._panel._check_again_button.isVisibleTo(dialog)
    # every row starts ticked, the failing one too (D-01)
    assert all(item.checkState(0) == Qt.CheckState.Checked for item in dialog._items.values())


def test_unticking_the_failing_part_removes_the_refusal_at_once_and_the_new_probe_enables_commit(qtbot, make_dialog, tmp_path):
    script = failing_script(tmp_path, (REG, "MCP1703T-1202E_CB"))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    item = dialog._items[key_of(REG, "MCP1703T-1202E_CB")]
    probes = len(script.probes)
    item.setCheckState(0, Qt.CheckState.Unchecked)
    # at once: the refusal and the reason rows are gone, the strip says it is checking, Commit is still off
    assert item.text(2) == "Added" and item.child(0).text(0).startswith("Custom/")
    assert dialog._panel.state() == "probing" and "refused" not in dialog._panel._strip.text()
    assert dialog._panel._strip.text() == "Checking Custom and the parent repo..."
    assert not dialog._commit_button.isEnabled()
    assert len(script.probes) == probes  # the probe waits for the ticks to be quiet
    wait_ready(qtbot, dialog)
    assert len(script.probes) == probes + 1 and dialog._commit_button.isEnabled()
    assert {f.rel for f in script.probes[-1].files}.isdisjoint({f.rel for f in part(tmp_path, REG, "MCP1703T-1202E_CB").files})
    # ticking it again is refused again, once the new probe answered
    item.setCheckState(0, Qt.CheckState.Checked)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    assert item.text(2) == "Added · 1 rule" and item.child(0).text(0) == "⚠ Description is empty"


def test_a_burst_of_tick_changes_starts_one_probe_and_a_stale_answer_is_dropped(qtbot, make_dialog, tmp_path):
    script = Script([three_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    before = len(script.probes)
    for key in (key_of(AMP, "LM324N"), key_of(REG, "MCP1703T-1202E_CB"), key_of(AMP, "LM324N")):
        item = dialog._items[key]
        item.setCheckState(0, Qt.CheckState.Unchecked if item.checkState(0) == Qt.CheckState.Checked else Qt.CheckState.Checked)
    wait_ready(qtbot, dialog)
    qtbot.wait(400)
    assert len(script.probes) == before + 1  # three clicks, one check, of the last ticks
    assert dialog.ticked_parts() == ["LM324N", "USB-C"]


def test_several_failing_parts_say_untick_them(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(failing_script(tmp_path, (AMP, "LM324N"), (REG, "MCP1703T-1202E_CB")))
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    assert dialog._panel._strip.text() == (
        "⚠ Commit refused: 2 parts break the atomic rule. Untick them to commit the others, or fix them first."
    )
    assert dialog._items[key_of(AMP, "LM324N")].text(2) == "Added · 1 rule"
    assert dialog._items[key_of(REG, "MCP1703T-1202E_CB")].text(2) == "Added · 1 rule"


def test_a_part_that_could_not_be_checked_reads_not_checked(qtbot, make_dialog, tmp_path):
    sentence = f"{REG}: the library could not be read, so its parts were not checked."
    gate = GateResult(problems=(sentence,))
    script = Script([three_parts(tmp_path)], probe=gated(gate))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    item = dialog._items[key_of(REG, "MCP1703T-1202E_CB")]
    assert item.text(2) == "Added · not checked" and item.child(0).text(0) == f"⚠ {sentence}"
    assert dialog._items[key_of(AMP, "LM324N")].text(2) == "Added"
    assert not dialog._commit_button.isEnabled()


def test_a_broken_deletion_is_shown_under_the_row_that_owns_the_file(qtbot, make_dialog, tmp_path):
    removed = part(tmp_path, AMP, "LM324N", "removed")
    changes = changes_of(tmp_path, [removed, part(tmp_path, REG, "MCP1703T-1202E_CB")])
    rel = "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"
    text = "Custom/Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod was deleted, but USB-C still uses it."
    gate = GateResult(broken=(BrokenLink(rel, f"Custom/{rel}", ("USB-C",), text),))
    dialog = make_dialog(Script([changes], probe=gated(gate)))
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    item = dialog._items[removed.key]
    assert item.child(0).text(0) == f"⚠ {text}" and item.isExpanded()
    assert dialog._items[key_of(REG, "MCP1703T-1202E_CB")].childCount() == 3
    assert dialog._panel._strip.text().endswith("Untick it to commit the others, or fix it first.")
    assert not dialog._commit_button.isEnabled()


def test_a_sentence_that_no_row_can_carry_is_in_the_strip(qtbot, make_dialog, tmp_path):
    sentence = "the Symbols folder could not be listed, so the parts in it were not checked."
    changes = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N")], others=())
    dialog = make_dialog(Script([changes], probe=gated(GateResult(problems=(sentence,)))))
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    strip = dialog._panel._strip.text()
    assert strip.startswith("⚠ Commit refused: ") and strip.endswith(sentence) and "Untick" not in strip
    assert dialog._other_item is None and not dialog._commit_button.isEnabled()


def test_the_other_files_group_carries_its_own_reasons(qtbot, make_dialog, tmp_path):
    changes = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N")])
    rel = "README.md"
    sentence = "Custom/README.md was deleted, but the footprint X still uses it."
    gate = GateResult(broken=(BrokenLink(rel, f"Custom/{rel}", ("the footprint X",), sentence),))
    dialog = make_dialog(Script([changes], probe=gated(gate)))
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    group = dialog._other_item
    assert group.child(0).text(0) == f"⚠ {sentence}" and group.isExpanded() and not group.icon(2).isNull()
    assert "Untick it to commit the others" in dialog._panel._strip.text()
    group.setCheckState(0, Qt.CheckState.Unchecked)  # the reason goes with the tick
    assert group.child(0).text(0) == "Custom/README.md" and group.icon(2).isNull()


def test_old_failures_are_a_muted_note_that_never_touches_commit(qtbot, make_dialog, tmp_path):
    gate = GateResult(old=(failure("Atomic_Connector", "A", "x"), failure("Atomic_Connector", "B", "y"), failure(REG, "C", "z")))
    probe = CommitProbe(state="ready", branch="main", head="abc1234def", parent_mode="none", gate=gate)
    dialog = make_dialog(Script([two_parts(tmp_path)], probe=probe))
    wait_ready(qtbot, dialog)
    assert dialog._old_label.isVisibleTo(dialog) and dialog._commit_button.isEnabled()
    assert dialog._old_label.text().splitlines() == [
        "Atomic_Connector also holds 2 parts that fail the atomic rule and are not in this commit.",
        f"{REG} also holds 1 part that fails the atomic rule and is not in this commit.",
    ]
    assert not dialog._panel._old_label.isVisibleTo(dialog)


def test_the_other_changes_line_counts_what_stays_uncommitted_and_follows_the_ticks(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    assert not dialog._other_label.isVisibleTo(dialog)
    dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._other_label.text() == "3 other changes in Custom stay uncommitted"
    dialog._other_item.setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._other_label.text() == "5 other changes in Custom stay uncommitted"
    dialog._other_item.setCheckState(0, Qt.CheckState.Checked)
    dialog._items[key_of(AMP, "LM324N")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._other_label.text() == "6 other changes in Custom stay uncommitted"
    qtbot.mouseClick(dialog._select_all, Qt.MouseButton.LeftButton)
    assert not dialog._other_label.isVisibleTo(dialog)
    one = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N")], others=("README.md",))
    dialog2 = make_dialog(Script([one]))
    wait_ready(qtbot, dialog2)
    dialog2._other_item.setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog2._other_label.text() == "1 other change in Custom stays uncommitted"


# -- ties and shared files -------------------------------------------------------------------------------------


def test_select_all_and_deselect_all_follow_the_ties(qtbot, make_dialog, tmp_path):
    shared = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N"), part(tmp_path, AMP, "LM358N"), part(tmp_path, REG, "MCP")])
    dialog = make_dialog(Script([shared]))
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._deselect_all, Qt.MouseButton.LeftButton)
    assert dialog.ticked_parts() == [] and dialog._other_item.checkState(0) == Qt.CheckState.Unchecked
    qtbot.mouseClick(dialog._select_all, Qt.MouseButton.LeftButton)
    assert dialog.ticked_parts() == ["LM324N", "LM358N", "MCP"]
    assert dialog._tie_label.text().startswith("LM324N and LM358N are in the same library file")  # the standing note is back


def test_three_tied_parts_name_two_and_count_the_rest(qtbot, make_dialog, tmp_path):
    shared = changes_of(tmp_path, [part(tmp_path, AMP, name) for name in ("A", "B", "C", "D")])
    dialog = make_dialog(Script([shared]))
    wait_ready(qtbot, dialog)
    assert dialog._tie_label.text() == (
        f"A, B and 2 more are in the same library file ({AMP}.kicad_sym), so they are committed together."
    )
    dialog._items[key_of(AMP, "C")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._tie_label.text() == "Unticking C also unticked A, B and 1 more: they share a library file."
    assert dialog.ticked_parts() == []


def test_a_file_two_parts_share_reads_shared_with_and_does_not_tie_them(qtbot, make_dialog, tmp_path):
    first, second = part(tmp_path, AMP, "A"), part(tmp_path, REG, "B")
    common = first.files[1]  # B lists the same footprint file
    second = PendingPart(second.library, second.rel_path, second.name, second.status, (second.files[0], common, second.files[2]))
    dialog = make_dialog(Script([changes_of(tmp_path, [first, second])]))
    wait_ready(qtbot, dialog)
    row = dialog._items[first.key].child(1)
    assert row.text(0) == f"{common.display}  (shared with B)"
    assert row.data(0, Qt.ItemDataRole.UserRole + 3) == "(shared with B)"
    assert dialog._items[second.key].child(1).text(0).endswith("(shared with A)")
    assert dialog._tie_label.isHidden()
    dialog._items[first.key].setCheckState(0, Qt.CheckState.Unchecked)  # no tie: B stays ticked
    assert dialog._items[second.key].checkState(0) == Qt.CheckState.Checked
    wait_ready(qtbot, dialog)
    assert common.rel in {f.rel for f in dialog._host.plan.files}  # the shared file goes with the part that stays


# -- the look of file rows and reason rows --------------------------------------------------------------------


def row_option(tree, child, column=0):
    from PySide6.QtWidgets import QStyleOptionViewItem

    index = tree.indexFromItem(child, column)
    option = QStyleOptionViewItem()
    option.initFrom(tree.viewport())
    option.widget = tree
    option.rect = tree.visualRect(index)
    return index, option


def test_file_and_reason_rows_draw_their_text_across_the_library_column(qtbot, make_dialog, tmp_path):
    script = failing_script(tmp_path, (REG, "MCP1703T-1202E_CB"))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    tree = dialog._tree
    delegate = tree.itemDelegateForColumn(0)
    assert delegate is tree.itemDelegateForColumn(1)
    amp = dialog._items[key_of(AMP, "LM324N")]
    amp.setExpanded(True)
    qtbot.wait(50)
    status_left = tree.columnViewportPosition(2)
    for row, full in (
        (0, "Custom/Symbols/Atomic_Amplifier_Operational.kicad_sym"),
        (1, "Custom/Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"),
    ):
        child = amp.child(row)
        assert child.text(0) == full
        index, option = row_option(tree, child)
        opt, shown, suffix, rect = delegate.layout(option, index)
        assert suffix == "" and rect.right() <= status_left and rect.left() >= tree.columnViewportPosition(0)
        assert rect.right() > tree.columnViewportPosition(1)  # it really uses the Library column too
        from PySide6.QtGui import QFontMetrics

        metrics = QFontMetrics(opt.font)
        assert metrics.horizontalAdvance(shown) <= rect.width()
        assert metrics.horizontalAdvance(shown) > tree.columnWidth(0)  # more than the Part column alone could hold
        # the old look was `Custom/S...icad_sym`. In pixels, not characters: the offscreen platform has no system fonts, and
        # at Consolas 9pt (7 px a character) 300 px hold 42 characters, which leaves the last 20 of the name drawn
        assert rect.width() >= 300 and shown == metrics.elidedText(full, Qt.TextElideMode.ElideMiddle, rect.width())
    reason = dialog._items[key_of(REG, "MCP1703T-1202E_CB")].child(0)
    index, option = row_option(tree, reason)
    _, shown, _, rect = delegate.layout(option, index)
    assert shown == "⚠ Description is empty" and rect.right() <= status_left
    # the Library cell of a child row draws nothing, and nothing of the Part text lands in the Status column
    status_cell = tree.visualRect(tree.indexFromItem(amp.child(1), 2))
    tree.setCurrentItem(amp)
    qtbot.wait(50)
    with_text = tree.viewport().grab().toImage().copy(status_cell)
    amp.child(1).setText(0, "x")
    qtbot.wait(50)
    without_text = tree.viewport().grab().toImage().copy(status_cell)
    assert with_text == without_text


def test_a_shared_path_gives_way_and_its_note_stays_whole(qtbot, make_dialog, tmp_path):
    shared = changes_of(tmp_path, [part(tmp_path, AMP, "LM324N"), part(tmp_path, AMP, "LM358N")])
    dialog = make_dialog(Script([shared]))
    wait_ready(qtbot, dialog)
    tree = dialog._tree
    delegate = tree.itemDelegateForColumn(0)
    child = dialog._items[key_of(AMP, "LM324N")].child(0)
    index, option = row_option(tree, child)
    _, shown, suffix, rect = delegate.layout(option, index)
    assert suffix == "(shared with LM358N)" and shown.startswith("Cu") and "…" in shown  # the path gives way, not the note
    from PySide6.QtGui import QFontMetrics

    metrics = QFontMetrics(child.font(0))
    assert metrics.horizontalAdvance(shown + "  " + suffix) <= rect.width()


# -- the file view ---------------------------------------------------------------------------------------------


def test_enter_and_double_click_on_a_file_row_open_the_view_and_never_a_button(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    first = dialog._items[key_of(AMP, "LM324N")]
    first.setExpanded(True)
    child = first.child(1)
    dialog._tree.setCurrentItem(child)
    qtbot.keyClick(dialog._tree, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: len(dialog._content_views) == 1, timeout=10000)
    view = dialog._content_views[0]
    plan, rel = script.diffs[0]
    assert view.windowTitle() == f"{rel} - last commit vs now"
    assert rel == "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"
    assert len(plan.files) == 8  # the view reads from a plan that holds every waiting file, ticked or not
    view.close()
    qtbot.waitUntil(lambda: not dialog._content_views, timeout=5000)
    # a double click does the same
    dialog._tree.scrollToItem(child)
    pos = dialog._tree.visualItemRect(child).center()
    qtbot.mouseClick(dialog._tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)  # the test tool needs the press first
    qtbot.mouseDClick(dialog._tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)
    qtbot.waitUntil(lambda: len(dialog._content_views) == 1, timeout=10000)
    dialog._content_views[0].close()
    qtbot.waitUntil(lambda: not dialog._content_views, timeout=5000)
    # a part row, a reason row and the Other files group open nothing
    for item in (first, dialog._other_item):
        dialog._tree.itemActivated.emit(item, 0)
    qtbot.wait(100)
    assert len(script.diffs) == 2 and script.commits == [] and dialog.isVisible()


def test_a_file_view_that_cannot_be_built_is_the_view_and_the_log(qtbot, make_dialog, tmp_path, dialogs):
    script = Script([two_parts(tmp_path)])

    def boom(plan, rel, **kwargs):
        raise OSError("the disk went away")

    script.pending_diff = boom
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    first = dialog._items[key_of(AMP, "LM324N")]
    first.setExpanded(True)
    dialog._tree.itemActivated.emit(first.child(0), 0)
    qtbot.waitUntil(lambda: len(dialog._content_views) == 1, timeout=10000)
    sentence = "The view of the file could not be built: OSError: the disk went away. Close it and try again."
    assert dialog._content_views[0]._content.body == sentence
    assert [issue.text for issue in dialog.logged] == [sentence] and dialogs.calls == []
    dialog._content_views[0].close()


def test_the_context_menu_holds_only_expand_all_and_collapse_all(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    menu = dialog._tree_menu()
    assert [action.text() for action in menu.actions()] == ["Expand All", "Collapse All"]
    assert dialog._tree.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu
    menu.actions()[0].trigger()
    assert all(item.isExpanded() for item in dialog._items.values())
    menu.actions()[1].trigger()
    assert not any(item.isExpanded() for item in dialog._items.values())


# -- the message -----------------------------------------------------------------------------------------------


def test_write_message_again_brings_the_generated_message_back(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    button = dialog._write_again
    assert button.text() == "Write Message Again" and button.isHidden()
    assert button.toolTip() == "Replace the message with one built from the ticked parts. Your own text is lost."
    generated = dialog._panel.message()
    dialog._panel._message.setPlainText("My own words")
    assert button.isVisibleTo(dialog)
    dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    assert dialog._panel.message() == "My own words" and button.isVisibleTo(dialog)
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert dialog._panel.message() == (
        "Add LM324N\n\nAdd LM324N to Atomic_Amplifier_Operational\nAdd README.md, .gitignore"
    )
    assert button.isHidden() and dialog._panel.message() != generated and not dialog._panel.message_typed()
    # and the message follows the ticks again
    dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Checked)
    wait_ready(qtbot, dialog)
    assert dialog._panel.message() == generated


def test_a_blank_message_says_so_and_keeps_commit_off(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    dialog._panel._message.setPlainText("   ")
    assert dialog._panel._blank_label.text() == "Enter a commit message"
    assert dialog._panel._blank_label.isVisibleTo(dialog) and not dialog._commit_button.isEnabled()
    dialog._panel._message.setPlainText("Add parts")
    assert not dialog._panel._blank_label.isVisibleTo(dialog) and dialog._commit_button.isEnabled()


def test_the_summary_and_heading_follow_every_tick(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([three_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    assert dialog._count_label.text() == "(3 parts)"
    assert dialog._summary.text() == "Will commit 3 parts and the other files (11 files)."
    dialog._items[key_of("Atomic_Connector", "USB-C")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._summary.text() == "Will commit 2 parts and the other files (8 files)."
    dialog._other_item.setCheckState(0, Qt.CheckState.Unchecked)
    dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._summary.text() == "Will commit 1 part (3 files)."
    dialog._items[key_of(AMP, "LM324N")].setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog._summary.text() == "Nothing is ticked."


# -- a refused commit never reaches a dialog -------------------------------------------------------------------


def test_a_refused_commit_is_the_strip_and_the_log_and_no_dialog(qtbot, make_dialog, tmp_path, dialogs):
    sentence = "Commit refused: Custom has changed since the list was read. Click Check again, then try again."
    outcome = CommitOutcome(issues=(Issue(Severity.ERROR, "commit.refused", sentence),))
    dialog = make_dialog(Script([two_parts(tmp_path)], outcome=outcome))
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: any(line.startswith("✖") for line in dialog._panel.outcome_lines()), timeout=10000)
    assert dialog._panel.outcome_lines() == [f"✖ {sentence}"]
    assert sentence in [issue.text for issue in dialog.logged]
    assert dialogs.calls == []
    wait_ready(qtbot, dialog)  # the window probes again; only that probe can enable Commit
    assert dialog._panel.outcome_lines() == [f"✖ {sentence}"]  # the refusal stays on top of the next probe


def test_a_worker_that_crashes_is_shown_in_the_window_and_the_log_only(qtbot, make_dialog, tmp_path, dialogs):
    script = Script([two_parts(tmp_path)])

    def crash(plan, message, bump_parent, **kwargs):
        raise RuntimeError("the disk went away")

    script.run_commit = crash
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    sentence = "The Git step stopped unexpectedly: RuntimeError: the disk went away. Open Git > Commit Changes... again to see what is still waiting."
    qtbot.waitUntil(lambda: bool(dialog._panel.outcome_lines()), timeout=10000)
    assert dialog._panel.outcome_lines() == [f"✖ {sentence}"]
    assert sentence in [issue.text for issue in dialog.logged] and dialogs.calls == []
    assert not dialog.is_committing()
    dialog.close()
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=5000)  # the window is not stuck committing


def test_a_probe_that_crashes_is_commit_unavailable_in_the_strip(qtbot, make_dialog, tmp_path, dialogs):
    script = Script([two_parts(tmp_path)])

    def crash(plan, **kwargs):
        raise RuntimeError("no git")

    script.probe_commit = crash
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "unavailable", timeout=10000)
    assert dialog._panel._strip.text() == (
        "⚠ Commit unavailable: The Git step stopped unexpectedly: RuntimeError: no git. "
        "Open Git > Commit Changes... again to see what is still waiting."
    )
    assert dialogs.calls == [] and not dialog._commit_button.isEnabled()


# -- every state of the window (UI-SPEC section 3, the States table) -------------------------------------------


def state_probe(state: str, reason: str = "", **fields) -> CommitProbe:
    return CommitProbe(state=state, reason=reason, branch=fields.pop("branch", "main"), head="abc1234def", parent_mode="none", **fields)


def test_state_probing_says_so_and_the_ticks_stay_usable(qtbot, make_dialog, tmp_path):
    release = threading.Event()
    script = Script([two_parts(tmp_path)], probe_for=lambda plan: (release.wait(10), ready_probe())[1])
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._tree.topLevelItemCount() == 3, timeout=10000)
    assert dialog._panel.state() == "probing"
    strip = dialog._panel._strip
    assert strip.text() == "Checking Custom and the parent repo..." and strip.isVisibleTo(dialog)
    assert theme.MUTED in strip.styleSheet() and theme.AMBER_TINT not in strip.styleSheet()
    assert not dialog._commit_button.isEnabled() and dialog._commit_button.text() == "Commit"
    item = dialog._tree.topLevelItem(0)
    assert item.flags() & Qt.ItemFlag.ItemIsUserCheckable and dialog._select_all.isEnabled()  # a click starts the check again
    item.setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog.ticked_parts() == ["MCP1703T-1202E_CB"] and dialog._panel.state() == "probing"
    release.set()
    wait_ready(qtbot, dialog)


def test_state_ready_has_no_strip_and_commit_needs_something_ticked_and_a_message(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    assert not dialog._panel._strip.isVisibleTo(dialog)
    assert dialog._commit_button.isEnabled() and dialog._commit_button.text() == "Commit"
    assert not dialog._panel._gate_lines.isVisibleTo(dialog)
    assert not dialog._panel._open_check_button.isVisibleTo(dialog) and not dialog._panel._check_again_button.isVisibleTo(dialog)


def test_state_offer_switch_offers_the_switch_and_a_failed_switch_is_the_strip_and_the_log(qtbot, make_dialog, tmp_path, dialogs):
    reason = "Custom is not on a branch: it is on the old commit 3f9a2c1, which is part of main. main is 2 commits ahead."
    probe = state_probe("offer_switch", reason, branch=None, detached=True)
    script = Script([two_parts(tmp_path)], probe=probe)
    failed = f"{gittexts.SWITCH_FAILED}\nfatal: a file would be overwritten"
    script.switch_outcome = SwitchOutcome(False, (Issue(Severity.ERROR, "commit.switch_failed", failed),), "fatal: a file would be overwritten")
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=10000)
    panel = dialog._panel
    assert panel._strip.text() == f"⚠ {reason} Switch to main before committing."
    assert panel._switch_button.isVisibleTo(dialog) and panel._switch_button.isEnabled() and panel._switch_button.text() == "Switch to main"
    assert not dialog._commit_button.isEnabled()
    assert dialog._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable  # the tree stays live
    qtbot.mouseClick(panel._switch_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: panel.outcome_lines() != [], timeout=10000)
    assert panel.outcome_lines() == [f"✖ {gittexts.SWITCH_FAILED}"] and panel.state() == "offer_switch"
    assert failed in [issue.text for issue in dialog.logged]
    assert dialogs.calls == [] and len(script.switches) == 1 and not dialog.is_committing()


def test_state_offer_switch_goes_to_ready_after_the_switch(qtbot, make_dialog, tmp_path):
    switched = []
    reason = "Custom is not on a branch: it is on the old commit 3f9a2c1, which is part of main. main is 2 commits ahead."

    def probe_for(plan):
        return ready_probe() if switched else state_probe("offer_switch", reason, branch=None, detached=True)

    script = Script([two_parts(tmp_path)], probe_for=probe_for)
    script.switch_outcome = SwitchOutcome(True, (Issue(Severity.SUCCESS, "commit.switched", "Switched Custom to main"),))
    script.switch_to_main = lambda plan: (switched.append(plan), script.switch_outcome)[1]
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=10000)
    qtbot.mouseClick(dialog._panel._switch_button, Qt.MouseButton.LeftButton)
    wait_ready(qtbot, dialog)
    assert switched and dialog._commit_button.isEnabled()


@pytest.mark.parametrize("state, strip", [
    ("unavailable", "⚠ Commit unavailable: An earlier Git step was not finished in Custom. Finish or cancel it with a Git tool outside this app, then try again."),
    ("refused", "⚠ Commit refused: Custom is not on a branch. Switch it to main with a Git tool outside this app, then try again."),
])
def test_states_unavailable_and_refused_lock_the_ticks_and_keep_commit_off(qtbot, make_dialog, tmp_path, state, strip):
    reason = strip.split(": ", 1)[1]
    dialog = make_dialog(Script([two_parts(tmp_path)], probe=state_probe(state, reason)))
    qtbot.waitUntil(lambda: dialog._panel.state() == state, timeout=10000)
    assert dialog._panel._strip.text() == strip and not dialog._commit_button.isEnabled()
    assert not (dialog._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
    assert not dialog._select_all.isEnabled() and not dialog._deselect_all.isEnabled()
    assert dialog._tree.topLevelItemCount() == 3  # the tree stays: it still scrolls, expands and selects


def test_state_no_identity_is_the_contract_sentence_with_two_buttons(qtbot, make_dialog, tmp_path, dialogs):
    probe = state_probe("no_identity", gittexts.IDENTITY_UNKNOWN, issues=(Issue(Severity.WARNING, "commit.no_identity", gittexts.IDENTITY_UNKNOWN),))
    dialog = make_dialog(Script([two_parts(tmp_path)], probe=probe))
    qtbot.waitUntil(lambda: dialog._panel.state() == "no_identity", timeout=10000)
    panel = dialog._panel
    assert panel._strip.text() == f"⚠ {gittexts.IDENTITY_UNKNOWN}"
    assert panel._check_again_button.isVisibleTo(dialog) and not dialog._commit_button.isEnabled()
    assert dialog._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert gittexts.IDENTITY_UNKNOWN in [issue.text for issue in dialog.logged] and dialogs.calls == []


def test_state_committing_shows_the_step_the_bar_and_the_note_and_locks_the_ticks(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path)])
    script.block = threading.Event()
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: script.entered.is_set(), timeout=10000)
    panel = dialog._panel
    assert panel._step.text() == "Committing..." and panel._step_row.isVisibleTo(dialog)
    assert panel._progress.minimum() == 0 and panel._progress.maximum() == 0  # the indeterminate bar
    assert dialog._committing_note.text() == "Committing cannot be stopped halfway." and dialog._committing_note.isVisibleTo(dialog)
    assert not dialog._select_all.isEnabled() and not dialog._write_again.isEnabled()
    assert not (dialog._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
    script.block.set()
    qtbot.waitUntil(lambda: not dialog.is_committing(), timeout=10000)


def test_state_done_names_what_was_committed_after_the_existing_line_and_before_the_parent_lines(qtbot, make_dialog, tmp_path):
    five = changes_of(tmp_path, [part(tmp_path, AMP, name) for name in ("A", "B", "C", "D", "E")], others=())
    outcome = CommitOutcome(
        custom_commit="abc1234", custom_branch="main",
        issues=(
            Issue(Severity.SUCCESS, "commit.custom_done", "Committed abc1234 on main in Custom"),
            Issue(Severity.SUCCESS, "commit.parent_done", "Committed 9f8e7d6 on main in the parent repository"),
        ),
    )
    dialog = make_dialog(Script([five, changes_of(tmp_path, [], others=())], outcome=outcome))
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._stack.currentIndex() == 1, timeout=10000)
    assert dialog._panel.outcome_lines() == [
        "✓ Committed abc1234 on main in Custom",
        "Committed: A, B, C and 2 more (11 files).",
        "✓ Committed 9f8e7d6 on main in the parent repository",
    ]
    # nothing is left: the (hidden) button says so, and Close takes the focus
    assert dialog._commit_button.text() == "Committed"
    assert dialog.focusWidget() is dialog._close_button


def test_state_failed_is_a_commit_that_was_made_with_a_problem_afterwards(qtbot, make_dialog, tmp_path, dialogs):
    problem = "Committed abc1234 in Custom, but Git reported a problem afterwards (exit code 1). Open Git > History... to check that the commit is there."
    outcome = CommitOutcome(custom_commit="abc1234", custom_branch="main", issues=(Issue(Severity.ERROR, "commit.custom_unfinished", problem),))
    script = Script([two_parts(tmp_path), changes_of(tmp_path, [part(tmp_path, REG, "MCP1703T-1202E_CB")])], outcome=outcome)
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    seen = []
    dialog.committed.connect(lambda out: seen.append((dialog._panel.state(), dialog._commit_button.text())))
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(seen), timeout=10000)
    assert seen == [("failed", "Committed in Custom only")]  # the panel's own state and text, as the commit ended
    assert dialog._panel.outcome_lines() == [f"✖ {problem}", "Committed: LM324N, MCP1703T-1202E_CB, the other files (8 files)."]
    assert problem in [issue.text for issue in dialog.logged] and dialogs.calls == []
    qtbot.waitUntil(lambda: [p.name for p in dialog._changes.parts] == ["MCP1703T-1202E_CB"], timeout=10000)  # the tree was read again


def test_committed_is_emitted_once_per_commit_that_was_made(qtbot, make_dialog, tmp_path):
    script = Script([two_parts(tmp_path), changes_of(tmp_path, [part(tmp_path, REG, "MCP1703T-1202E_CB")]), changes_of(tmp_path, [], others=())])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    heard = []
    dialog.committed.connect(heard.append)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: len(dialog._changes.parts) == 1, timeout=10000)
    wait_ready(qtbot, dialog)
    assert len(heard) == 1
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._stack.currentIndex() == 1, timeout=10000)
    assert len(heard) == 2 and len(script.commits) == 2


def test_a_file_changed_after_the_read_is_marked_and_refused_until_check_again(qtbot, make_dialog, tmp_path):
    changed = {"now": True}
    first = two_parts(tmp_path)
    stale_display = "Custom/3DModels/LM324N.step"

    def probe_for(plan):
        if changed["now"]:
            return state_probe("gated", commit_step.stale_text((stale_display,)), stale=(stale_display,), gate=GateResult())
        return ready_probe()

    script = Script([first], probe_for=probe_for)
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    item = dialog._items[key_of(AMP, "LM324N")]
    row = item.child(2)
    assert row.text(0) == f"⚠ {stale_display}  (changed since this window read it)" and row.foreground(0).color().name().lower() == theme.AMBER.lower()
    assert dialog._panel._strip.text() == f"⚠ Commit refused: {commit_step.stale_text((stale_display,))}"  # the existing stale text
    assert "Untick" not in dialog._panel._strip.text() and not dialog._commit_button.isEnabled()
    assert dialog._panel._check_again_button.isVisibleTo(dialog)
    changed["now"] = False
    reads = script.read_count
    qtbot.mouseClick(dialog._panel._check_again_button, Qt.MouseButton.LeftButton)
    wait_ready(qtbot, dialog)
    assert script.read_count == reads + 1
    assert dialog._items[key_of(AMP, "LM324N")].child(2).text(0) == stale_display and dialog._commit_button.isEnabled()


def test_check_again_keeps_the_ticks_and_the_message_the_user_typed(qtbot, make_dialog, tmp_path):
    stale = ["x"]
    script = Script([two_parts(tmp_path)], probe_for=lambda plan: (
        state_probe("gated", "stale", stale=("Custom/3DModels/LM324N.step",), gate=GateResult()) if stale else ready_probe()))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Unchecked)
    dialog._panel._message.setPlainText("My own words")
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    stale.clear()
    qtbot.mouseClick(dialog._panel._check_again_button, Qt.MouseButton.LeftButton)
    wait_ready(qtbot, dialog)
    assert dialog.ticked_parts() == ["LM324N"] and dialog._panel.message() == "My own words"
    assert dialog._write_again.isVisibleTo(dialog)


# -- long names, markup and many rows (backstops) ---------------------------------------------------------------


def test_long_names_elide_never_widen_the_window_and_markup_is_shown_as_typed(qtbot, make_dialog, tmp_path):
    name = "A&B <b>bold</b> " + "n" * 140
    library = "Atomic_" + "L" * 150
    long_rel = "Footprints/Atomic_Footprints.pretty/" + "f" * 150 + ".kicad_mod"
    sym = f"Symbols/{library}.kicad_sym"
    files = (pfile(tmp_path, sym, "symbol_lib"), pfile(tmp_path, long_rel, "footprint"), pfile(tmp_path, "3DModels/" + "m" * 150 + ".step", "model"))
    first = PendingPart(library, sym, name, "added", files)
    second = PendingPart(library, sym, name + "2", "added", (files[0],))
    other = part(tmp_path, REG, "MCP")
    reason = "R" * 150
    gate = GateResult(blocking=(AtomicFailure(library, f"Custom/{sym}", name, "description", reason),))
    script = Script(
        [changes_of(tmp_path, [first, second, other])],
        probe_for=lambda plan: gated(gate) if sym in {f.rel for f in plan.files} else ready_probe(),
    )
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    qtbot.wait(100)
    tree = dialog._tree
    item = dialog._items[first.key]
    # shown as typed, in full as the tooltip, elided in the middle
    assert item.text(0) == name and item.text(1) == library and item.toolTip(0) == plain_tip(name) and item.toolTip(1) == plain_tip(library)
    assert tree.textElideMode() == Qt.TextElideMode.ElideMiddle
    assert item.child(0).toolTip(0) == reason and item.child(0).text(0) == f"⚠ {reason}"
    file_row = next(item.child(i) for i in range(item.childCount()) if item.child(i).data(0, Qt.ItemDataRole.UserRole + 2) == long_rel)
    assert file_row.toolTip(0) == f"Custom/{long_rel}"
    # no horizontal scroll bar, and the window keeps its size and its minimum
    assert tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff and not tree.horizontalScrollBar().isVisible()
    assert (dialog.width(), dialog.height()) == (900, 640)
    assert dialog.layout().minimumSize().width() <= dialog.minimumWidth()
    assert dialog._commit_button.geometry().right() <= dialog.rect().right()
    for label in (dialog._summary, dialog._tie_label, dialog._other_label, dialog._old_label, dialog._panel._strip):
        assert label.textFormat() == Qt.TextFormat.PlainText and label.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored
    assert name in dialog._tie_label.text()
    # the outcome names it too, as typed
    dialog._items[first.key].setCheckState(0, Qt.CheckState.Unchecked)  # the tied pair goes: nothing refuses the rest
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: len(dialog._panel.outcome_lines()) >= 2, timeout=10000)
    assert dialog._panel.outcome_lines()[1] == "Committed: MCP, the other files (5 files)."
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in dialog._panel._outcome_labels)


def big_part(tmp_path: Path, number: int) -> PendingPart:
    library, name = f"Atomic_Library_{number:03d}", f"PART-{number:03d}"
    sym = f"Symbols/{library}.kicad_sym"
    files = (
        pfile(tmp_path, sym, "symbol_lib"),
        pfile(tmp_path, f"Footprints/Atomic_Footprints.pretty/{name}.kicad_mod", "footprint"),
        pfile(tmp_path, f"3DModels/{name}.step", "model"),
        pfile(tmp_path, f"Footprints/Atomic_Footprints.pretty/{name}_ALT.kicad_mod", "footprint"),
        pfile(tmp_path, f"3DModels/{name}_ALT.step", "model"),
    )
    return PendingPart(library, sym, name, "added", files)


def test_200_parts_and_1000_files_open_fast_scroll_on_their_own_and_keep_commit_in_view(qtbot, make_dialog, tmp_path):
    import time

    changes = changes_of(tmp_path, [big_part(tmp_path, number) for number in range(200)])
    script = Script([changes])
    started = time.perf_counter()
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._tree.topLevelItemCount() == 201, timeout=10000)
    elapsed = time.perf_counter() - started
    assert elapsed < 1.0, f"the window took {elapsed:.2f} s to list 200 parts and 1000 files"
    wait_ready(qtbot, dialog)
    tree = dialog._tree
    for item in dialog._items.values():
        item.setExpanded(True)  # every one of the 1000 file rows is on the tree
    assert sum(item.childCount() for item in dialog._items.values()) == 1000
    assert tree.verticalScrollBar().maximum() > 0 and tree.verticalScrollBar().isVisible()  # the tree scrolls on its own
    assert not tree.horizontalScrollBar().isVisible()
    assert (dialog.width(), dialog.height()) == (900, 640)  # the rows did not make the window taller
    commit = dialog._commit_button
    assert commit.isVisibleTo(dialog) and dialog.rect().contains(commit.geometry())
    assert commit.mapTo(dialog, commit.rect().bottomRight()).y() <= dialog.height()
    # a tick change on that many rows is answered at once
    started = time.perf_counter()
    dialog._items[next(iter(dialog._items))].setCheckState(0, Qt.CheckState.Unchecked)
    assert time.perf_counter() - started < 0.5
    assert dialog._summary.text() == "Will commit 199 parts and the other files (997 files)."


# -- the two prohibitions of the plan --------------------------------------------------------------------------


def test_no_part_is_hidden_or_preselected_away_and_the_commit_holds_what_is_ticked(qtbot, make_dialog, tmp_path):
    parts = [part(tmp_path, AMP, "A", "added"), part(tmp_path, REG, "B", "changed"), part(tmp_path, "Atomic_Connector", "C", "removed")]
    changes = changes_of(tmp_path, parts)
    script = Script([changes])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    shown = [dialog._tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) for i in range(dialog._tree.topLevelItemCount())]
    assert shown[:3] == [item.key for item in parts] and len(shown) == 4  # every part and the group is a row, none hidden
    assert all(dialog._tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked for i in range(4))  # all ticked, none ticked away
    dialog._items[parts[1].key].setCheckState(0, Qt.CheckState.Unchecked)
    dialog._items[parts[1].key].setCheckState(0, Qt.CheckState.Checked)
    dialog._items[parts[0].key].setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(script.commits), timeout=10000)
    plan = script.commits[0][0]
    ticked_rows = {parts[1].key, parts[2].key}
    wanted = {f.rel for item in parts if item.key in ticked_rows for f in item.files} | {f.rel for f in changes.other_files}
    assert {f.rel for f in plan.files} == wanted  # exactly the rows that were ticked at the click
    assert not {f.rel for f in parts[0].files} & {f.rel for f in plan.files}


def test_a_failing_part_cannot_be_committed_by_any_order_of_ticks_edits_or_checks(qtbot, make_dialog, tmp_path):
    script = failing_script(tmp_path, (REG, "MCP1703T-1202E_CB"))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    bad = lambda: dialog._items[key_of(REG, "MCP1703T-1202E_CB")]  # a read builds the rows again

    def press_commit():
        qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
        qtbot.keyClick(dialog._commit_button, Qt.Key.Key_Space)
        qtbot.keyClick(dialog._panel._message, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        qtbot.wait(30)
        assert script.commits == []

    press_commit()  # refused, nothing ticked away
    dialog._panel._message.setPlainText("My own words")  # an edit does not clear the refusal
    press_commit()
    qtbot.mouseClick(dialog._panel._check_again_button, Qt.MouseButton.LeftButton)  # nor does a check
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    press_commit()
    qtbot.mouseClick(dialog._deselect_all, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(dialog._select_all, Qt.MouseButton.LeftButton)  # all ticked again, the failing part with them
    press_commit()
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    # the part unticked: Commit is on after the new probe; ticked again it is off at once, before any probe answers
    bad().setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    bad().setCheckState(0, Qt.CheckState.Checked)
    assert not dialog._commit_button.isEnabled() and dialog._panel.state() == "probing"
    press_commit()
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    press_commit()
    # only unticked can it be committed, and then without the failing part's files
    bad().setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(script.commits), timeout=10000)
    sent = {f.rel for f in script.commits[0][0].files}
    assert sent.isdisjoint({f.rel for f in part(tmp_path, REG, "MCP1703T-1202E_CB").files})
    assert sent >= {f.rel for f in part(tmp_path, AMP, "LM324N").files}


# -- Open Check Atomic Parts... on the first failing part -------------------------------------------------------


def test_open_check_atomic_parts_opens_on_the_first_failing_part_and_its_fixes_read_everything_again(qtbot, make_dialog, tmp_path, monkeypatch):
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import QDialog

    from kicad_lib_manager.widgets import commit_changes_dialog

    class FakeCheck(QDialog):
        issues_logged = Signal(list)
        applied = Signal(list)
        made: list = []

        def __init__(self, scan, root, *, focus, backup_root, parent):
            super().__init__(parent)
            self.focus = focus
            FakeCheck.made.append(self)

    monkeypatch.setattr(commit_changes_dialog, "AtomicCheckDialog", FakeCheck)
    script = failing_script(tmp_path, (REG, "MCP1703T-1202E_CB"))
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=10000)
    fixed = []
    dialog.atomic_fixes_applied.connect(fixed.append)
    button = dialog._panel._open_check_button
    assert button.text() == "Open Check Atomic Parts…" and button.isVisibleTo(dialog)
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)  # a second press brings the open one forward
    assert len(FakeCheck.made) == 1
    assert FakeCheck.made[0].focus == (f"Custom/Symbols/{REG}.kicad_sym", "MCP1703T-1202E_CB")
    reads = script.read_count
    note = Issue(Severity.INFO, "atomic.fixed", "Fixed 1 part")
    FakeCheck.made[0].applied.emit([note])
    qtbot.waitUntil(lambda: script.read_count == reads + 1, timeout=10000)  # what waits is read again, nothing is committed
    assert fixed == [[note]] and script.commits == []
    FakeCheck.made[0].close()


# -- Git Name and Email... in the no_identity strip (plan 22-10, GIT-04) ------------------------------------------


def _identity_script(saved: list):
    """A fake identity core: the name is unknown until a save, and the save is recorded."""
    from kicad_lib_manager import gitconfig
    from kicad_lib_manager.gitops import GitContext
    from kicad_lib_manager.widgets.git_identity_dialog import IdentityCore

    state = {"identity": gitconfig.Identity("", "", gitconfig.SOURCE_NOT_SET)}

    def read(ctx, repo, **kwargs):
        return state["identity"]

    def write(ctx, repo, name, email, *, everywhere=False, account_file=None):
        saved.append((name, email, everywhere))
        state["identity"] = gitconfig.Identity(name, email, gitconfig.SOURCE_CUSTOM, name, email)

    return IdentityCore(read_identity=read, write_identity=write, find_git=lambda root: GitContext(Path("git")))


def test_the_no_identity_strip_offers_git_name_and_email_and_closing_it_probes_again(qtbot, tmp_path, dialogs):
    saved: list = []
    identity_core = _identity_script(saved)
    no_identity = state_probe("no_identity", gittexts.IDENTITY_UNKNOWN, issues=(Issue(Severity.WARNING, "commit.no_identity", gittexts.IDENTITY_UNKNOWN),))
    script = Script([two_parts(tmp_path)], probe_for=lambda plan: ready_probe() if saved else no_identity)
    dialog = CommitChangesDialog(tmp_path, None, core=script.core(), identity_core=identity_core)
    qtbot.addWidget(dialog)
    logged: list = []
    dialog.issues_logged.connect(lambda issues: logged.extend(issues))
    dialog.show()
    qtbot.waitUntil(lambda: dialog._panel.state() == "no_identity", timeout=10000)
    panel = dialog._panel
    assert panel._identity_button.isVisibleTo(dialog) and panel._check_again_button.isVisibleTo(dialog)
    assert not dialog._commit_button.isEnabled()
    probes_before, reads_before = len(script.probes), script.read_count

    panel._identity_button.click()
    window = dialog._identity_dialog
    assert window is not None and window.isVisible() and window.parent() is dialog
    qtbot.waitUntil(lambda: window.identity() is not None, timeout=10000)
    window._name.setText("Alex Example")
    window._name.textEdited.emit("Alex Example")
    window._email.setText("alex@example.com")
    window._email.textEdited.emit("alex@example.com")
    window._save_button.click()
    qtbot.waitUntil(lambda: window._result.isVisibleTo(window), timeout=10000)
    assert saved == [("Alex Example", "alex@example.com", False)]
    assert "Git will sign your next commits as Alex Example <alex@example.com> (set for Custom only)." in [
        issue.text for issue in logged
    ]  # the identity window's line reaches this window's log

    # a second press while it is open raises the same window
    panel._identity_button.click()
    assert dialog._identity_dialog is window

    window._close_button.click()
    # the same window checks again by itself: it reads Custom and probes the plan, and Commit goes on
    wait_ready(qtbot, dialog)
    assert len(script.probes) > probes_before and script.read_count > reads_before
    assert dialog._identity_dialog is None and dialog.isVisible()
    assert dialog._commit_button.isEnabled() and dialogs.calls == []


def test_closing_this_window_closes_the_identity_window_without_checking_again(qtbot, tmp_path):
    saved: list = []
    no_identity = state_probe("no_identity", gittexts.IDENTITY_UNKNOWN)
    script = Script([two_parts(tmp_path)], probe=no_identity)
    dialog = CommitChangesDialog(tmp_path, None, core=script.core(), identity_core=_identity_script(saved))
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog._panel.state() == "no_identity", timeout=10000)
    dialog._panel._identity_button.click()
    window = dialog._identity_dialog
    reads = script.read_count
    dialog.reject()
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=10000)
    assert not window.isVisible() and dialog._identity_dialog is None
    qtbot.wait(100)
    assert script.read_count == reads


def test_the_identity_button_is_absent_in_every_other_state(qtbot, make_dialog, tmp_path):
    dialog = make_dialog(Script([two_parts(tmp_path)]))
    wait_ready(qtbot, dialog)
    assert not dialog._panel._identity_button.isVisibleTo(dialog)


# -- a commit holds what is ticked on the screen, whatever runs in between (22-REVIEW-UI CR-01) -------------------------


def click_tick(qtbot, dialog, item):
    """A real mouse click on the tick box of a row (a locked row ignores it)."""
    rect = dialog._tree.visualItemRect(item)
    qtbot.mouseClick(dialog._tree.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(rect.left() + 9, rect.center().y()))


def on_screen(dialog) -> set[str]:
    """The files of the rows that are ticked on the screen, read from the tree itself."""
    changes, found = dialog._changes, set()
    for part_ in changes.parts:
        if dialog._items[part_.key].checkState(0) == Qt.CheckState.Checked:
            found |= {f.rel for f in part_.files}
    if dialog._other_item is not None and dialog._other_item.checkState(0) == Qt.CheckState.Checked:
        found |= {f.rel for f in changes.other_files}
    return found


OFF_BRANCH = "Custom is not on a branch: it is on the old commit 3f9a2c1, which is part of main. main is 2 commits ahead."


def held_switch(tmp_path, ok: bool):
    """A script whose Switch to main waits for `release`; the probe offers the switch until it has worked."""
    switched = []
    script = Script([two_parts(tmp_path)], probe_for=lambda plan: (
        ready_probe() if switched else state_probe("offer_switch", OFF_BRANCH, branch=None, detached=True)))
    script.release, script.switching = threading.Event(), threading.Event()

    def switch(plan):
        script.switches.append(plan)
        script.switching.set()
        script.release.wait(30)
        if not ok:
            return SwitchOutcome(False, (Issue(Severity.ERROR, "commit.switch_failed", gittexts.SWITCH_FAILED),), "")
        switched.append(plan)
        return SwitchOutcome(True, (Issue(Severity.SUCCESS, "commit.switched", "Switched Custom to main"),))

    script.switch_to_main = switch
    script.switched = switched
    return script


def test_the_ticks_are_locked_while_custom_switches_to_main(qtbot, make_dialog, tmp_path):
    script = held_switch(tmp_path, ok=True)
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=10000)
    second, other = dialog._items[key_of(REG, "MCP1703T-1202E_CB")], dialog._other_item
    click_tick(qtbot, dialog, second)  # the ticks are live before the switch (and the click reaches the box)
    assert second.checkState(0) == Qt.CheckState.Unchecked
    click_tick(qtbot, dialog, second)
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=10000)

    qtbot.mouseClick(dialog._panel._switch_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(script.switching.is_set, timeout=10000)
    click_tick(qtbot, dialog, second)
    click_tick(qtbot, dialog, other)
    qtbot.mouseClick(dialog._deselect_all, Qt.MouseButton.LeftButton)
    assert second.checkState(0) == other.checkState(0) == Qt.CheckState.Checked  # locked: nothing moved
    assert not dialog._select_all.isEnabled() and not dialog._deselect_all.isEnabled() and not dialog._write_again.isEnabled()
    assert not dialog._committing_note.isVisibleTo(dialog)  # that line is about a commit

    script.release.set()
    wait_ready(qtbot, dialog)
    assert second.flags() & Qt.ItemFlag.ItemIsUserCheckable and dialog._deselect_all.isEnabled()
    click_tick(qtbot, dialog, second)
    click_tick(qtbot, dialog, other)
    wait_ready(qtbot, dialog)
    shown = on_screen(dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(script.commits), timeout=10000)
    assert {f.rel for f in script.commits[0][0].files} == shown == {f.rel for f in part(tmp_path, AMP, "LM324N").files}


def test_the_ticks_come_back_after_a_switch_that_failed(qtbot, make_dialog, tmp_path):
    script = held_switch(tmp_path, ok=False)
    dialog = make_dialog(script)
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=10000)
    second = dialog._items[key_of(REG, "MCP1703T-1202E_CB")]
    qtbot.mouseClick(dialog._panel._switch_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(script.switching.is_set, timeout=10000)
    click_tick(qtbot, dialog, second)
    assert second.checkState(0) == Qt.CheckState.Checked
    script.release.set()
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch" and not dialog.is_committing(), timeout=10000)
    assert second.flags() & Qt.ItemFlag.ItemIsUserCheckable and dialog._select_all.isEnabled()
    click_tick(qtbot, dialog, second)  # and what is unticked now is what a later switch and commit use
    assert second.checkState(0) == Qt.CheckState.Unchecked
    script.switched.append("by hand")
    wait_ready(qtbot, dialog)
    shown = on_screen(dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(script.commits), timeout=10000)
    assert {f.rel for f in script.commits[0][0].files} == shown
    assert shown.isdisjoint({f.rel for f in part(tmp_path, REG, "MCP1703T-1202E_CB").files})


@pytest.mark.parametrize("difference", ["plan", "message"])
def test_commit_compares_the_plan_and_the_message_with_the_screen_and_commits_nothing_when_they_differ(
    qtbot, make_dialog, tmp_path, dialogs, difference
):
    """The second guard, on its own: the first one (the locked ticks) is gone around here on purpose."""
    script = Script([two_parts(tmp_path)])
    dialog = make_dialog(script)
    wait_ready(qtbot, dialog)
    if difference == "plan":  # the box is unticked and nobody heard of it
        dialog._updating = True
        dialog._items[key_of(REG, "MCP1703T-1202E_CB")].setCheckState(0, Qt.CheckState.Unchecked)
        dialog._updating = False
    else:
        dialog._panel.set_message_text("Add something else")
    shown = on_screen(dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    assert dialog._panel.state() == "probing" and not dialog.is_committing()
    wait_ready(qtbot, dialog)
    assert script.commits == [] and dialogs.calls == []
    sentence = "Nothing was committed: the list had changed. Check the ticks and the message, then press Commit again."
    assert dialog._panel.outcome_lines() == [f"⚠ {sentence}"]
    assert [issue.text for issue in dialog.logged if issue.code == "commit.ticks_changed"] == [sentence]

    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)  # what is on the screen goes in on the next press
    qtbot.waitUntil(lambda: bool(script.commits), timeout=10000)
    plan, message, _bump = script.commits[0]
    assert {f.rel for f in plan.files} == shown and message == plan.message
    assert dialog.ticked_parts() == (["LM324N"] if difference == "plan" else ["LM324N", "MCP1703T-1202E_CB"])


class HeldWorker(QObject):
    """A TaskWorker that does its work when the test says so, on the GUI thread: every order of answers can be played."""

    progress = Signal(str, int, int)
    result = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, fn, queue):
        super().__init__()
        self._fn, self._queue, self._running = fn, queue, False

    def start(self):
        self._running = True
        self._queue.append(self)

    def isRunning(self):
        return self._running

    def wait(self, _ms=0):
        return True

    def answer(self):
        value = self._fn(lambda *args: None)
        self.result.emit(value)
        self._running = False
        self.finished.emit()


@pytest.fixture
def held_dialog(qtbot, tmp_path, monkeypatch):
    """make(script): the window with held workers; dialog.queue holds the ones that have not answered, oldest first."""

    def make(script):
        queue: list = []

        def spawn(self, fn, tag=None):
            worker = HeldWorker(fn, queue)
            self._workers.append(worker)
            worker.finished.connect(lambda w=worker: self._reap(w))
            return worker

        monkeypatch.setattr(CommitChangesDialog, "_spawn", spawn)
        dialog = CommitChangesDialog(tmp_path, None, core=script.core())
        qtbot.addWidget(dialog)
        dialog.queue = queue
        dialog.logged = []
        dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
        dialog._probe_timer.setInterval(0)
        dialog.show()
        return dialog

    return make


def answer(dialog, index=0):
    dialog.queue.pop(index).answer()


def third_part(tmp_path) -> PendingChanges:
    base = two_parts(tmp_path)
    return changes_of(tmp_path, [*base.parts, part(tmp_path, "Atomic_Connector", "J1")])


@pytest.mark.parametrize("step", ["switch", "failed commit"])
def test_a_read_that_answers_during_a_git_step_is_shown_after_it_and_never_behind_its_back(qtbot, held_dialog, tmp_path, step):
    """Check again reads Custom while the ticks stay live: the plan of a tick change can be probed and started first."""
    state = {"now": "gated"}
    probes = {
        "gated": lambda: state_probe("gated", "stale", stale=("Custom/3DModels/LM324N.step",), gate=GateResult()),
        "offer": lambda: state_probe("offer_switch", OFF_BRANCH, branch=None, detached=True),
        "ready": ready_probe,
    }
    refused = CommitOutcome(issues=(Issue(Severity.ERROR, "commit.failed", "Git could not commit. Try again."),))
    script = Script([two_parts(tmp_path), third_part(tmp_path)], probe_for=lambda plan: probes[state["now"]](), outcome=refused)
    script.switch_outcome = SwitchOutcome(True, ())
    dialog = held_dialog(script)
    answer(dialog)  # the read
    answer(dialog)  # the probe
    assert dialog._panel.state() == "gated"
    qtbot.mouseClick(dialog._panel._check_again_button, Qt.MouseButton.LeftButton)  # a read is on its way
    click_tick(qtbot, dialog, dialog._other_item)
    qtbot.waitUntil(lambda: len(dialog.queue) == 2, timeout=10000)
    state["now"] = "offer" if step == "switch" else "ready"
    answer(dialog, 1)  # the probe of the new ticks is faster than the read
    button = dialog._panel._switch_button if step == "switch" else dialog._commit_button
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert dialog.is_committing() and len(dialog.queue) == 2

    answer(dialog, 0)  # the read: a third part has come in
    assert dialog._tree.topLevelItemCount() == 3  # the tree keeps what the step works on
    assert not (dialog._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable) and not dialog._select_all.isEnabled()
    state["now"] = "ready"
    answer(dialog)  # the step ends
    script.outcome = None
    while dialog.queue:
        answer(dialog)
        qtbot.wait(1)
    assert row_texts(dialog)[:3] == ["LM324N", "MCP1703T-1202E_CB", "J1"] and dialog._panel.state() == "ready"
    commits, shown = len(script.commits), on_screen(dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    answer(dialog)
    assert len(script.commits) == commits + 1 and {f.rel for f in script.commits[-1][0].files} == shown


@pytest.mark.parametrize("seed", range(12))
def test_no_order_of_clicks_and_answers_commits_anything_but_the_ticks_on_the_screen(qtbot, held_dialog, tmp_path, seed):
    rng = random.Random(seed)
    pool = [two_parts(tmp_path), third_part(tmp_path), changes_of(tmp_path, two_parts(tmp_path).parts[:1]),
            changes_of(tmp_path, third_part(tmp_path).parts, others=())]
    outcomes = [None, CommitOutcome(issues=(Issue(Severity.ERROR, "commit.failed", "Git could not commit. Try again."),))]
    script = Script([pool[0]])
    script.read_pending = lambda root, **kwargs: rng.choice(pool)
    script.probe_for = lambda plan: rng.choice([
        ready_probe(), ready_probe(), state_probe("offer_switch", OFF_BRANCH, branch=None, detached=True),
        state_probe("gated", "stale", stale=("Custom/3DModels/LM324N.step",), gate=GateResult()),
    ])
    script.switch_to_main = lambda plan: SwitchOutcome(rng.random() < 0.6, ())
    plain_commit = script.run_commit

    def run_commit(plan, message, bump_parent, **kwargs):
        script.outcome = rng.choice(outcomes)
        return plain_commit(plan, message, bump_parent, **kwargs)

    script.run_commit = run_commit
    dialog = held_dialog(script)
    panel, tree, left = dialog._panel, dialog._tree, Qt.MouseButton.LeftButton
    expected, unlocked = [], 0
    for _ in range(300):
        can = ["answer"] * 6 * bool(dialog.queue) + ["wait"] * 5  # wait: the quiet time after a tick passes
        if tree.topLevelItemCount() and dialog._stack.currentIndex() == 0:
            can += ["tick"] * (6 if dialog.is_committing() else 1) + ["all"] * (3 if panel.state() == "idle" else 1) + ["none"] * (rng.random() < 0.2)
        can += ["check"] * 2 * panel._check_again_button.isVisibleTo(dialog)
        can += ["switch"] * 12 * (panel._switch_button.isVisibleTo(dialog) and panel._switch_button.isEnabled())
        can += ["commit"] * 4 * (dialog._commit_button.isEnabled() and dialog._commit_button.isVisibleTo(dialog))
        can += ["type"] * (not panel._message.isReadOnly() and rng.random() < 0.1)
        action = rng.choice(can)
        if action == "answer":
            answer(dialog, rng.randrange(len(dialog.queue)))
        elif action == "wait":
            qtbot.wait(1)
        elif action == "tick":
            click_tick(qtbot, dialog, tree.topLevelItem(rng.randrange(tree.topLevelItemCount())))
        elif action in ("all", "none"):
            qtbot.mouseClick(dialog._select_all if action == "all" else dialog._deselect_all, left)
        elif action == "check":
            qtbot.mouseClick(panel._check_again_button, left)
        elif action == "switch":
            qtbot.mouseClick(panel._switch_button, left)
        elif action == "type":
            panel._message.setPlainText("My own words")
        else:
            shown, typed, summary = on_screen(dialog), panel.message_typed(), dialog._summary.text()
            qtbot.mouseClick(dialog._commit_button, left)
            if dialog.is_committing():
                expected.append((shown, typed, panel.message(), summary))
        if dialog.is_committing():  # locked for as long as Git works, whatever answers meanwhile
            unlocked += dialog._select_all.isEnabled() or bool(tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
    while dialog.queue:
        answer(dialog)
    assert len(script.commits) == len(expected) > 0
    for (plan, message, _bump), (shown, typed, box, summary) in zip(script.commits, expected, strict=True):
        assert {f.rel for f in plan.files} == shown and message == box
        assert f"({len(shown)} file" in summary
        if not typed:
            assert message == plan.message  # the proposed message names exactly these parts
    assert unlocked == 0
    assert not [issue for issue in dialog.logged if issue.code == "commit.ticks_changed"]  # the locks alone are enough
