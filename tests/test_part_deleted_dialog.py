"""The Part Deleted window (Phase 22, plan 19; D-15, D-16, UI-SPEC section 8): every row of the result and its Commit step.

The result is a real delete in a scratch Custom (no Git: a fake core stands in for the Commit step's Git calls) or a
hand-built one (deletefixtures.synthetic_plan) for any count or length. Nothing is committed before a click on Commit,
and the window cannot close while a commit runs.
"""

import dataclasses
import threading
from pathlib import Path

import pytest
from deletefixtures import LIB, SHARED, make_layout, part, synthetic_plan, write_files, write_library
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from kicad_lib_manager.importer import delete_part
from kicad_lib_manager.importer.commit_plan import without_untracked
from kicad_lib_manager.importer.commit_step import CommitOutcome, CommitProbe
from kicad_lib_manager.importer.delete_part import DeleteResult, DeleteRow
from kicad_lib_manager.importer.plan import KeptFile
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.help_dialog import help_outline
from kicad_lib_manager.widgets.part_deleted_dialog import HELP_TOPIC, DeleteCore, PartDeletedDialog
from kicad_lib_manager.widgets.path_text import plain_tip

NOT_COMMITTED = (
    "Not committed yet: the deleted part stays as an uncommitted change in Custom. "
    "Use Git > Commit Changes... to commit it."
)


def ready_probe(**kwargs):
    return CommitProbe(state="ready", branch="main", head="b" * 40, parent_mode="none", **kwargs)


def fake_core(probe=None, *, gate: threading.Event | None = None, outcomes: list | None = None, commit_plan=None):
    """A core whose Git calls are scripted: the probe is `probe` (ready by default) and a commit waits for `gate`."""

    def run(cplan, message, bump_parent, **kwargs):
        if outcomes is not None:
            outcomes.append((cplan, message))
        if gate is not None:
            gate.wait(20)
        return CommitOutcome(custom_commit="a" * 40, custom_branch="main")

    fields = {"probe_commit": lambda cplan, **kw: probe or ready_probe(), "run_commit": run}
    if commit_plan is not None:
        fields["commit_plan"] = commit_plan
    return DeleteCore(**fields)


def real_result(tmp_path: Path, *, last: bool = False) -> DeleteResult:
    """A real delete of LM324N in a scratch Custom: three files go (symbol, footprint, 3D model); with last=True the
    library held only that part, so its file goes too."""
    layout = make_layout(tmp_path)
    parts = (part("LM324N"),) if last else (part("LM324N"), part("LM358N", footprint="SHARED_FP"))
    write_library(layout, LIB, *parts)
    write_files(layout, "LM324N")
    write_files(layout, "SHARED_FP")
    plan = delete_part.plan_delete(layout, f"Symbols/{LIB}.kicad_sym", "LM324N", git=None)
    return delete_part.apply_delete(plan, backup_root=tmp_path / "bk")


def synthetic_result(plan, *, issues=(), backup="Backup/folder") -> DeleteResult:
    backup_dir = None if backup is None else Path(backup)
    return DeleteResult(True, plan, removed=(), issues=tuple(issues), backup_dir=backup_dir)


@pytest.fixture
def open_window(qtbot):
    """open_window(result, **kwargs): the window built and shown (never exec'd), its logged lines in .logged."""

    def make(result, *, core=None, show_guide=None, **kwargs):
        window = PartDeletedDialog(result, None, core=core or fake_core(), show_guide=show_guide, **kwargs)
        window.logged = []
        window.issues_logged.connect(lambda issues: window.logged.extend(issues))
        qtbot.addWidget(window)
        window.show()
        qtbot.waitExposed(window)
        return window

    return make


def ready(qtbot, window):
    qtbot.waitUntil(lambda: window.commit_panel().state() == "ready", timeout=20000)
    return window.commit_panel()


def files_rows(view) -> list[str]:
    return [view._files_list.item(i).text() for i in range(view._files_list.count())]


def kept_file(name="SOIC-8", users=("LM358N",), kind="footprint", unread=()):
    suffix = ".kicad_mod" if kind == "footprint" else ""
    folder = "Footprints/Atomic_Footprints.pretty" if kind == "footprint" else "3DModels"
    return KeptFile(kind, name, Path("Collection/Custom") / folder / f"{name}{suffix}", users, unread=unread)


# -- the banner, the warnings and Help ------------------------------------------------------------------------------------


def test_the_banner_names_the_part_and_the_library_and_the_title_is_the_contract(open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    view = window.result_view()
    assert window.windowTitle() == "Part Deleted - KiCad Library Manager"
    assert view._banner.text() == f"✓ Deleted LM324N from {LIB}"
    assert window.windowModality() == Qt.WindowModality.WindowModal


def test_no_warnings_says_so_and_a_warning_is_counted_and_listed(open_window):
    clean = open_window(synthetic_result(synthetic_plan(), issues=[Issue(Severity.SUCCESS, "delete.done", "Deleted")]))
    assert clean.result_view()._warnings_summary.text() == "No warnings."
    assert not clean.result_view()._warnings_box.isVisibleTo(clean)

    issues = [Issue(Severity.SUCCESS, "delete.done", "Deleted"), Issue(Severity.WARNING, "x", "A file could not be tidied.")]
    window = open_window(synthetic_result(synthetic_plan(), issues=issues))
    view = window.result_view()
    assert view._warnings_summary.text() == "⚠ 1 warning"
    assert view._warnings_box.isVisibleTo(window)
    assert [label.text() for label in view._warning_labels] == ["⚠ A file could not be tidied."]
    assert theme.AMBER in view._warnings_summary.styleSheet()

    both = open_window(synthetic_result(synthetic_plan(), issues=[*issues, Issue(Severity.ERROR, "y", "Broken.")]))
    assert both.result_view()._warnings_summary.text() == "✖ 1 error, 1 warning"


def test_help_sits_on_the_banner_row_opens_the_guide_on_the_page_and_f1_does_the_same(open_window):
    asked = []
    window = open_window(synthetic_result(synthetic_plan()), show_guide=asked.append)
    view = window.result_view()
    assert HELP_TOPIC == "library_tree#deleting-a-part" and HELP_TOPIC in {entry.key for entry in help_outline()}
    assert view.help_button.isVisibleTo(window)
    assert view.help_button.defaultAction().text() == "Help"
    assert view.help_button.defaultAction().shortcut().toString() == "F1"
    view.help_button.click()
    window._help_action.trigger()  # F1 is this action's shortcut; an offscreen window is never the active one
    assert asked == [HELP_TOPIC, HELP_TOPIC]


# -- Files deleted and Files kept -----------------------------------------------------------------------------------------


def test_files_deleted_lists_what_went_with_deleted_and_the_count_in_the_heading(open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    view = window.result_view()
    assert view._files_heading.text() == "Files deleted (3)"
    assert files_rows(view) == [
        f"Custom/Symbols/{LIB}.kicad_sym: Deleted LM324N",
        f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod: Deleted",
        "Custom/3DModels/LM324N.step: Deleted",
    ]
    assert view._files_list.isVisibleTo(window) and view._files_toggle.isHidden()  # three rows: always shown
    assert view._files_list.item(0).toolTip() == view._files_list.item(0).text()


def test_more_than_three_files_start_collapsed_behind_show_and_the_heading_keeps_the_count(qtbot, open_window):
    lib = Path("Collection/Custom/Symbols") / f"{LIB}.kicad_sym"
    rows = [DeleteRow("Symbol", f"LM324N in Custom/Symbols/{LIB}.kicad_sym", lib)]
    rows += [DeleteRow("3D model", f"Custom/3DModels/M{n}.step", Path(f"Collection/Custom/3DModels/M{n}.step")) for n in range(3)]
    window = open_window(synthetic_result(synthetic_plan(rows=rows)))
    view = window.result_view()
    assert view._files_heading.text() == "Files deleted (4)"
    assert view._files_toggle.isVisibleTo(window) and view._files_toggle.text() == "Show"
    assert not view._files_list.isVisibleTo(window)
    qtbot.mouseClick(view._files_toggle, Qt.MouseButton.LeftButton)
    assert view._files_list.isVisibleTo(window) and view._files_toggle.text() == "Hide"
    assert view._files_heading.text() == "Files deleted (4)"


def test_files_kept_names_the_parts_that_use_each_file_and_is_hidden_when_none_stay(open_window):
    window = open_window(synthetic_result(synthetic_plan(kept=[kept_file(users=("LM358N", "LM358P"))])))
    view = window.result_view()
    assert view._kept_box.isVisibleTo(window)
    assert view._kept_heading.text() == "Files kept (1)"
    assert [view._kept_list.item(i).text() for i in range(view._kept_list.count())] == [
        "Custom/Footprints/Atomic_Footprints.pretty/SOIC-8.kicad_mod: also used by LM358N, LM358P"
    ]
    none = open_window(synthetic_result(synthetic_plan()))
    assert not none.result_view()._kept_box.isVisibleTo(none)


def test_a_file_in_a_library_that_could_not_be_read_says_so_in_files_kept(open_window):
    window = open_window(synthetic_result(synthetic_plan(kept=[kept_file(users=(), unread=("Atomic_Broken",))])))
    view = window.result_view()
    assert view._kept_list.item(0).text().endswith("SOIC-8.kicad_mod: Atomic_Broken could not be read")


# -- the status rows and the backup row -----------------------------------------------------------------------------------


def test_the_library_row_counts_the_parts_that_remain_and_says_nothing_of_install_rows(open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    view = window.result_view()
    assert view.status_text("library_list") == f"Library list: {LIB} now holds 1 part."
    assert view._status_labels["tables"].isHidden()  # Library tables is an install row
    assert view._status_labels["generate_hint"].isHidden() and view._status_labels["checkout_hint"].isHidden()
    assert theme.AMBER not in view._status_labels["library_list"].styleSheet()


def test_the_library_row_of_a_last_part_says_the_library_is_gone_and_to_press_generate_tables(open_window, tmp_path):
    window = open_window(real_result(tmp_path, last=True))
    view = window.result_view()
    assert view.status_text("library_list") == (
        f"Library list: {LIB} was deleted because this was its last part. "
        "Press Generate Tables to remove it from the library lists of your KiCad project."
    )
    assert theme.AMBER in view._status_labels["library_list"].styleSheet()
    # changed in 22-25: the library file is listed once, as the deleted part's file, and counted once
    rows = files_rows(view)
    assert rows[0] == f"Custom/Symbols/{LIB}.kicad_sym: Deleted LM324N"
    assert [row for row in rows if f"Symbols/{LIB}.kicad_sym" in row] == [rows[0]]
    assert view._files_heading.text() == f"Files deleted ({len(rows)})" and len(rows) == 3


def test_the_backup_row_is_always_shown_and_opens_only_a_folder_that_was_made(open_window, tmp_path):
    result = real_result(tmp_path)
    window = open_window(result)
    view = window.result_view()
    assert view._backup_row.isVisibleTo(window)
    assert view._backup_label.full_text() == f"Backup folder: {result.backup_dir}"
    assert view.open_folder_button.isEnabled()

    unknown = open_window(synthetic_result(synthetic_plan(), backup=None))
    assert unknown.result_view()._backup_row.isVisibleTo(unknown)
    assert unknown.result_view()._backup_label.full_text() == "Backup folder: not made"
    assert not unknown.result_view().open_folder_button.isEnabled()


def test_the_wrong_checkout_sentence_is_a_status_row_and_absent_otherwise(open_window):
    sentence = "KiCad reads its libraries from one folder, but this app is working on another."
    with_it = open_window(synthetic_result(synthetic_plan()), checkout_text=sentence)
    assert with_it.result_view().status_text("checkout_hint") == sentence
    assert with_it.result_view()._status_labels["checkout_hint"].isVisibleTo(with_it)
    without = open_window(synthetic_result(synthetic_plan()))
    assert not without.result_view()._status_labels["checkout_hint"].isVisibleTo(without)


# -- the Commit step ------------------------------------------------------------------------------------------------------


def test_the_commit_message_names_what_went_and_the_removed_files_are_marked_deleted(qtbot, open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    panel = ready(qtbot, window)
    assert panel.message() == (
        f"Remove LM324N from {LIB}\n\nSymbol: LM324N\nFootprint: {SHARED}:LM324N\n3D model: LM324N.step"
    )
    rows = [panel._files_list.item(i).text() for i in range(panel._files_list.count())]
    assert rows == [
        "Custom/3DModels/LM324N.step (deleted)",
        f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod (deleted)",
        f"Custom/Symbols/{LIB}.kicad_sym",
    ]


def test_the_message_of_a_last_part_adds_the_library_line_and_its_file_is_marked_deleted(qtbot, open_window, tmp_path):
    window = open_window(real_result(tmp_path, last=True))
    panel = ready(qtbot, window)
    assert panel.message().splitlines()[-1] == f"Library: {LIB} (deleted)"
    assert f"Custom/Symbols/{LIB}.kicad_sym (deleted)" in [
        panel._files_list.item(i).text() for i in range(panel._files_list.count())
    ]


def test_commit_and_close_sit_in_the_bottom_bar_and_close_is_the_default_with_the_first_focus(qtbot, open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    ready(qtbot, window)
    view = window.result_view()
    assert view._commit_button.text() == "Commit" and view.close_button.text() == "Close"
    assert view._commit_button.parent() is view and view.close_button.parent() is view
    assert view.close_button.isDefault()
    assert view.close_button.hasFocus() or window.focusWidget() is view.close_button


def test_nothing_is_committed_before_a_click_on_commit_and_a_click_commits_the_planned_files(qtbot, open_window, tmp_path):
    outcomes = []
    window = open_window(real_result(tmp_path), core=fake_core(outcomes=outcomes))
    panel = ready(qtbot, window)
    button = window.result_view()._commit_button
    qtbot.waitUntil(button.isEnabled, timeout=10000)
    assert outcomes == []
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(panel.committed, timeout=20000)
    cplan, message = outcomes[0]
    assert message.splitlines()[0] == f"Remove LM324N from {LIB}"
    assert sorted(f.rel for f in cplan.files if f.deleted) == [
        "3DModels/LM324N.step", f"Footprints/{SHARED}.pretty/LM324N.kicad_mod"
    ]
    assert [f.rel for f in cplan.files if not f.deleted] == [f"Symbols/{LIB}.kicad_sym"]


def test_the_window_cannot_close_while_a_commit_runs(qtbot, open_window, tmp_path):
    gate = threading.Event()
    window = open_window(real_result(tmp_path), core=fake_core(gate=gate))
    panel = ready(qtbot, window)
    button = window.result_view()._commit_button
    qtbot.waitUntil(button.isEnabled, timeout=10000)
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(window.is_committing, timeout=10000)
    try:
        assert not window.result_view().close_button.isEnabled()
        window.close()
        window.reject()
        assert window.isVisible()
        assert window.logged == []  # a close that did not happen logs nothing
    finally:
        gate.set()
    qtbot.waitUntil(panel.committed, timeout=20000)
    qtbot.waitUntil(lambda: window.result_view().close_button.isEnabled(), timeout=10000)
    window.result_view().close_button.click()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
    assert window.logged == []  # committed: nothing is left to remind of


# -- closing without a commit ---------------------------------------------------------------------------------------------


def test_closing_without_a_commit_logs_the_not_committed_line_once_as_a_warning(qtbot, open_window, tmp_path):
    window = open_window(real_result(tmp_path))
    ready(qtbot, window)
    window.result_view().close_button.click()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
    window.done(0)  # a second close never repeats the line
    assert [(i.severity, i.text) for i in window.logged] == [(Severity.WARNING, NOT_COMMITTED)]


def test_the_line_is_not_logged_when_nothing_is_left_to_commit_or_git_cannot_commit(qtbot, open_window, tmp_path):
    identical = open_window(real_result(tmp_path / "a"), core=fake_core(ready_probe(all_identical=True)))
    ready(qtbot, identical)
    identical.result_view().close_button.click()
    assert identical.logged == []

    unavailable = open_window(
        real_result(tmp_path / "b"), core=fake_core(CommitProbe(state="unavailable", reason="Git was not found."))
    )
    qtbot.waitUntil(lambda: unavailable.commit_panel().state() == "unavailable", timeout=20000)
    unavailable.result_view().close_button.click()
    assert unavailable.logged == []


def test_enter_closes_the_window_and_commits_nothing(qtbot, open_window, tmp_path):
    outcomes = []
    window = open_window(real_result(tmp_path), core=fake_core(outcomes=outcomes))
    ready(qtbot, window)
    qtbot.keyClick(window, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
    assert outcomes == [] and len(window.logged) == 1


# -- long names (backstop) ------------------------------------------------------------------------------------------------


def long_result():
    library = "Atomic_" + "Very_Long_Library_Name_" * 6
    name = "PART_&_<b>_" + "X" * 130
    lib_path = Path("Collection/Custom/Symbols") / f"{library}.kicad_sym"
    fp_file = "F" * 150
    rows = [
        DeleteRow("Symbol", f"{name} in Custom/Symbols/{library}.kicad_sym", lib_path),
        DeleteRow("Footprint", f"Custom/Footprints/Atomic_Footprints.pretty/{fp_file}.kicad_mod",
                  Path(f"Collection/Custom/Footprints/Atomic_Footprints.pretty/{fp_file}.kicad_mod")),
        DeleteRow("3D model", f"Custom/3DModels/{'M' * 150}.step", Path(f"Collection/Custom/3DModels/{'M' * 150}.step")),
    ]
    kept = [kept_file(name="K" * 150, users=("A" * 60, "B" * 60))]
    plan = synthetic_plan(part=name, library=library, rows=rows, kept=kept, last_part=True)
    return synthetic_result(plan, backup="Backup/" + "b" * 150), name, library


def test_a_150_character_name_or_path_elides_in_the_middle_and_widens_nothing(qtbot, open_window, tmp_path):
    short = open_window(real_result(tmp_path), core=fake_core())
    ready(qtbot, short)
    result, name, library = long_result()
    # the Commit step of the long window shows a small real plan; the left column is the long hand-built result
    real_plan = short.delete_result()
    window = open_window(result, core=fake_core(commit_plan=lambda r: delete_part.delete_commit_plan(real_plan)))
    ready(qtbot, window)
    qtbot.wait(100)
    view = window.result_view()

    assert window.width() == short.width()  # the long names did not widen the window
    assert view._banner.toolTip() == plain_tip(f"✓ Deleted {name} from {library}")  # shown as typed, whole in the tooltip
    for widget in (view._files_list, view._kept_list):
        assert widget.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert widget.textElideMode() == Qt.TextElideMode.ElideMiddle
    first = view._files_list.item(0)
    assert first.text().endswith(f"Deleted {name}") and first.toolTip() == plain_tip(first.text())  # the whole text, as typed, is the tooltip
    assert view._backup_label.toolTip() == f"Backup folder: {result.backup_dir}"  # elided in the middle, whole in the tooltip
    assert "..." in view._backup_label.text() or "…" in view._backup_label.text()
    assert view._backup_label.text() != view._backup_label.full_text()

    scroll = view._scroll
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert scroll.widget().width() <= scroll.viewport().width()  # nothing in the left column is wider than the column
    assert view._commit_scroll.widget().width() <= view._commit_scroll.viewport().width()
    assert window.minimumSizeHint().width() <= window.width()
    # the library row wraps, and the one word that is wider than the column is cut in the middle where it is shown
    row = view._status_labels["library_list"]
    assert library in row.text() and row.toolTip() == row.text()  # text() and the tooltip hold the whole sentence
    assert "..." in QLabel.text(row) and library not in QLabel.text(row)
    assert QLabel.text(row).startswith("Library list: Atomic_Very_Long") and "last part" in QLabel.text(row)
    # '&' and '<' are shown as typed: every text of the view is plain text
    assert view._banner.textFormat() == Qt.TextFormat.PlainText
    assert row.textFormat() == Qt.TextFormat.PlainText
    assert "&" in view._files_list.item(0).text() and "<b>" in view._files_list.item(0).text()


# -- the Commit step shows what Git will record (22-REVIEW WR-01) -------------------------------------------------------


def settled_core(gone_names, **probe_fields) -> DeleteCore:
    """A core whose probe answers as Git would for a collection that never had the files gone_names."""

    def probe(cplan, **kwargs):
        gone = [f.rel for f in cplan.files if Path(f.rel).name in gone_names]
        return ready_probe(plan=without_untracked(cplan, gone), **probe_fields)

    return DeleteCore(probe_commit=probe, run_commit=None)


def wait_ready(qtbot, window):
    panel = window.commit_panel()
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=20000)
    return panel


def test_a_file_git_never_had_leaves_the_list_and_the_message(qtbot, tmp_path):
    window = PartDeletedDialog(real_result(tmp_path), None, core=settled_core({"LM324N.step"}))
    qtbot.addWidget(window)

    panel = wait_ready(qtbot, window)

    assert panel._files_heading.text() == "Files to commit (2)"
    texts = [panel._files_list.item(row).text() for row in range(panel._files_list.count())]
    assert not any("LM324N.step" in text for text in texts) and any("LM324N.kicad_mod (deleted)" in text for text in texts)
    assert panel.message() == f"Remove LM324N from {LIB}\n\nSymbol: LM324N\nFootprint: {SHARED}:LM324N"
    assert panel.commit_button.isEnabled()


def test_a_message_the_user_typed_stays_when_the_list_is_settled(qtbot, tmp_path):
    result, hold = real_result(tmp_path), threading.Event()
    core = settled_core({"LM324N.step"})
    real = core.probe_commit

    def probe(cplan, **kwargs):
        hold.wait(20)
        return real(cplan, **kwargs)

    window = PartDeletedDialog(result, None, core=DeleteCore(probe_commit=probe, run_commit=None))
    qtbot.addWidget(window)
    panel = window.commit_panel()
    panel._message.setPlainText("My own words")
    hold.set()
    wait_ready(qtbot, window)
    assert panel.message() == "My own words" and panel._files_heading.text() == "Files to commit (2)"


def test_nothing_is_left_to_commit_when_git_never_had_the_part(qtbot, tmp_path):
    logged = []
    core = settled_core({"LM324N.step", "LM324N.kicad_mod", f"{LIB}.kicad_sym"}, all_identical=True)
    window = PartDeletedDialog(real_result(tmp_path, last=True), None, core=core)
    qtbot.addWidget(window)
    window.issues_logged.connect(logged.extend)
    window.show()

    panel = wait_ready(qtbot, window)

    assert panel._strip.text() == "⚠ Nothing to commit: the deleted files were never committed, so Git has nothing to record"
    assert panel._files_heading.text() == "Files to commit (0)" and panel._files_list.isHidden()
    assert not panel.commit_button.isEnabled()
    window.result_view().close_button.click()
    assert NOT_COMMITTED not in [issue.text for issue in logged]


def test_a_file_view_that_cannot_be_built_says_why_in_the_view_and_in_the_log(qtbot, open_window, tmp_path, dialogs):
    def broken(_cplan, _rel):
        raise OSError("the disk is gone")

    core = dataclasses.replace(fake_core(), pre_import_diff=broken)
    window = open_window(real_result(tmp_path), core=core)
    panel = ready(qtbot, window)
    panel.file_activated.emit(f"Symbols/{LIB}.kicad_sym")
    qtbot.waitUntil(lambda: bool(window._content_views), timeout=10000)
    sentence = "The view of the file could not be built: OSError: the disk is gone. Close it and try again."
    view = window._content_views[0]
    assert view.isVisible() and view._text.toPlainText() == sentence
    assert [(issue.severity, issue.text) for issue in window.logged if issue.code == "commit.view_failed"] == [(Severity.ERROR, sentence)]
    assert dialogs.calls == []
    view.close()
