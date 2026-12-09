"""The History window with a fake core (Phase 22, plan 12, GIT-04): frame, list, detail, caps, empty and unreadable states.

No Git runs here: the core's reads are fakes that record their calls, so the window is driven exactly as it is with Git.
The real Git is in tests/test_history.py. Made-up names and `example.com` addresses only.
"""

import html
import re
import threading
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QHeaderView, QLabel, QPushButton, QTextEdit, QToolButton, QTreeWidget

from kicad_lib_manager.gitops import GitContext, LogEntry
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import history_dialog as hd
from kicad_lib_manager.widgets.history_dialog import HistoryCore, HistoryDialog, elide_path, plain_tip

AMP = "Symbols/Atomic_Amplifier_Operational.kicad_sym"
LM324 = "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"
LM324_MODEL = "3DModels/LM324N.step"


def sha(n: int) -> str:
    return f"{n:02x}" * 20


def entry(n: int, subject: str = "", *, author: str = "Alex Example", body: str = "", when: int = 1796650000) -> LogEntry:
    return LogEntry(sha(n), when - n * 3600, author, subject or f"Commit {n}", body)


class Script:
    """The fake core: what it answers, what it was asked, and gates that hold an answer back until a test lets it go."""

    def __init__(self, entries=None, files=None, *, more=False, branch="main", log_result=None):
        self.entries = entries if entries is not None else [entry(3, "Add LM324N"), entry(2, "Add LM358N"), entry(1, "Starter files")]
        self.files = files if files is not None else {}
        self.more = more
        self.branch = branch
        self.log_result = log_result
        self.log_calls: list = []
        self.file_calls: list[str] = []
        self.gates: dict[str, threading.Event] = {}
        self.entered: dict[str, threading.Event] = {}
        self.log_gate: threading.Event | None = None

    def commit_log(self, ctx, repo, limit=500):
        self.log_calls.append((repo, limit))
        if self.log_gate is not None:
            self.log_gate.wait(20)
        if self.log_result is not None:
            return self.log_result
        return self.entries, self.more

    def commit_file_changes(self, ctx, repo, rev):
        self.file_calls.append(rev)
        self.entered.setdefault(rev, threading.Event()).set()
        gate = self.gates.get(rev)
        if gate is not None:
            gate.wait(20)
        return self.files.get(rev, [("Added", AMP)])

    def core(self) -> HistoryCore:
        return HistoryCore(
            find_git=lambda root: GitContext(Path("git")),
            commit_log=self.commit_log,
            commit_file_changes=self.commit_file_changes,
            current_branch=lambda ctx, repo: self.branch,
        )


@pytest.fixture
def make_dialog(qtbot, tmp_path):
    def make(script: Script | None = None, *, state: str = "list", settle: bool = True, **kwargs) -> HistoryDialog:
        script = script or Script()
        dialog = HistoryDialog(tmp_path, core=script.core(), **kwargs)
        qtbot.addWidget(dialog)
        dialog.script = script
        dialog.logged = []
        dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
        dialog.show()
        if state:
            qtbot.waitUntil(lambda: dialog.shown_state() == state, timeout=10000)
        if settle and state == "list":
            qtbot.waitUntil(lambda: not dialog.is_busy(), timeout=10000)
        return dialog

    return make


def files_of(dialog) -> list[tuple[str, str]]:
    tree = dialog._files
    return [(tree.topLevelItem(i).text(0), tree.topLevelItem(i).text(1)) for i in range(tree.topLevelItemCount())]


def rows_of(dialog) -> list[tuple[str, str, str]]:
    tree = dialog._tree
    return [tuple(tree.topLevelItem(i).text(c) for c in range(3)) for i in range(tree.topLevelItemCount())]


def select(dialog, row: int):
    dialog._tree.setCurrentItem(dialog._tree.topLevelItem(row))


def local(seconds: int) -> str:
    return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")


# -- the frame ---------------------------------------------------------------------------------------------------------------


def test_the_window_has_the_contract_frame(make_dialog):
    dialog = make_dialog()
    assert dialog.windowTitle() == "History - KiCad Library Manager"
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert (dialog.width(), dialog.height()) == (900, 560)
    assert (dialog.minimumWidth(), dialog.minimumHeight()) == (720, 440)
    tree = dialog._tree
    assert [tree.headerItem().text(c) for c in range(3)] == ["Date", "Message", "Commit"]
    assert (tree.columnWidth(0), tree.columnWidth(2)) == (140, 80)
    header = tree.header()
    assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Fixed
    assert header.sectionResizeMode(2) == QHeaderView.ResizeMode.Fixed
    assert header.sectionResizeMode(1) == QHeaderView.ResizeMode.Stretch
    assert not header.sectionsClickable()  # a click on a heading does nothing
    assert not tree.rootIsDecorated() and tree.selectionMode() == QTreeWidget.SelectionMode.SingleSelection
    assert tree.accessibleName() == "Commits"
    assert dialog._branch_line.full_text() == "Commits on branch main"


def test_the_list_is_newest_first_in_gits_order_with_local_time_and_a_seven_character_id(make_dialog):
    script = Script([entry(5, "Newest"), entry(4, "Older"), entry(3, "Oldest")])
    dialog = make_dialog(script)
    assert rows_of(dialog) == [
        (local(script.entries[0].time), "Newest", sha(5)[:7]),
        (local(script.entries[1].time), "Older", sha(4)[:7]),
        (local(script.entries[2].time), "Oldest", sha(3)[:7]),
    ]
    assert script.log_calls == [(Path(dialog._custom), 500)]


def test_two_commits_with_the_same_date_keep_the_order_git_gave(make_dialog):
    script = Script([
        LogEntry(sha(7), 1700000000, "A", "second in git's order", ""),
        LogEntry(sha(8), 1700000000, "A", "first in git's order", ""),
    ])
    dialog = make_dialog(script)
    assert [row[1] for row in rows_of(dialog)] == ["second in git's order", "first in git's order"]


def test_the_newest_commit_is_selected_and_the_list_has_the_first_focus(make_dialog):
    dialog = make_dialog()
    assert dialog.selected_sha() == sha(3)
    assert dialog.focusWidget() is dialog._tree
    assert dialog.script.file_calls == [sha(3)]  # its files were read at once, no click needed


def test_the_detail_shows_the_whole_message_and_the_files_of_the_selected_commit(make_dialog):
    script = Script(
        [entry(3, "Add 2 parts, update 1", body="Second paragraph.\n\nImport-Source: ultra-librarian\nImport-Part: LM324N"), entry(2)],
        {sha(3): [("Changed", AMP), ("Added", LM324), ("Added", LM324_MODEL)]},
    )
    dialog = make_dialog(script)
    assert dialog._d_title.toPlainText() == "Add 2 parts, update 1"
    assert dialog._d_meta.full_text() == f"{local(script.entries[0].time)} · Alex Example · {sha(3)[:7]}"
    assert dialog._d_body.toPlainText() == "Second paragraph.\n\nImport-Source: ultra-librarian\nImport-Part: LM324N"
    assert dialog._d_files_heading.text() == "Files changed (3)"
    assert files_of(dialog) == [("Changed", f"Custom/{AMP}"), ("Added", f"Custom/{LM324}"), ("Added", f"Custom/{LM324_MODEL}")]


def test_a_commit_without_a_body_hides_the_body_and_one_without_files_says_so(make_dialog):
    script = Script([entry(3, "Empty commit")], {sha(3): []})
    dialog = make_dialog(script)
    assert not dialog._d_body.isVisibleTo(dialog)
    assert dialog._d_files_heading.text() == "Files changed (0)"
    assert dialog._files_note.text() == "This commit changed no files." and not dialog._files.isVisibleTo(dialog)


def test_selecting_another_commit_shows_its_own_files(qtbot, make_dialog):
    script = Script(files={sha(3): [("Added", LM324)], sha(2): [("Added", AMP), ("Removed", LM324_MODEL)]})
    dialog = make_dialog(script)
    select(dialog, 1)
    qtbot.waitUntil(lambda: files_of(dialog) == [("Added", f"Custom/{AMP}"), ("Removed", f"Custom/{LM324_MODEL}")], timeout=10000)
    assert dialog._d_title.toPlainText() == "Add LM358N" and dialog._d_files_heading.text() == "Files changed (2)"


def test_a_commit_already_read_is_shown_again_without_asking_git(qtbot, make_dialog):
    dialog = make_dialog()
    select(dialog, 1)
    qtbot.waitUntil(lambda: not dialog.is_busy(), timeout=10000)
    select(dialog, 0)
    assert dialog.script.file_calls == [sha(3), sha(2)] and not dialog.is_busy()
    assert files_of(dialog)  # shown at once from what was read


def test_a_held_arrow_key_reads_only_where_it_stops(qtbot, make_dialog):
    script = Script([entry(n) for n in range(10, 0, -1)])
    dialog = make_dialog(script)
    assert script.file_calls == [sha(10)]
    for row in range(1, 6):
        select(dialog, row)
    qtbot.waitUntil(lambda: not dialog.is_busy(), timeout=10000)
    assert script.file_calls == [sha(10), sha(5)]  # rows 1 to 4 never started a read


def test_the_answer_of_an_older_selection_is_dropped(qtbot, make_dialog):
    script = Script(files={sha(3): [("Added", "old.txt")], sha(2): [("Added", "new.txt")]})
    script.gates[sha(3)] = threading.Event()
    script.gates[sha(2)] = threading.Event()
    dialog = make_dialog(script, settle=False)
    qtbot.waitUntil(lambda: sha(3) in script.entered and script.entered[sha(3)].is_set(), timeout=10000)
    select(dialog, 1)  # the user moved on while the first read still runs
    qtbot.waitUntil(lambda: sha(2) in script.entered and script.entered[sha(2)].is_set(), timeout=10000)
    script.gates[sha(2)].set()
    qtbot.waitUntil(lambda: files_of(dialog) == [("Added", "Custom/new.txt")], timeout=10000)
    script.gates[sha(3)].set()  # the older read ends now: nothing of it may show
    qtbot.wait(150)
    assert files_of(dialog) == [("Added", "Custom/new.txt")] and dialog._d_title.toPlainText() == "Add LM358N"


def test_a_file_list_that_could_not_be_read_says_so_once_and_logs_once(qtbot, make_dialog):
    script = Script()
    script.commit_file_changes = lambda ctx, repo, rev: None
    dialog = make_dialog(script)
    expected = "The files of this commit could not be read. Close this window, then open History... again."
    assert dialog._files_note.text() == "✖ " + expected and not dialog._files.isVisibleTo(dialog)
    assert [issue.text for issue in dialog.logged] == [expected] and dialog.logged[0].severity is Severity.ERROR
    select(dialog, 1)
    qtbot.waitUntil(lambda: len(dialog.logged) == 2, timeout=10000)  # the second commit failed too: one line for it
    select(dialog, 0)  # the first commit again is shown from what was read: no new read, no new line
    qtbot.wait(150)
    assert len(dialog.logged) == 2 and dialog._files_note.isVisibleTo(dialog)


# -- caps ----------------------------------------------------------------------------------------------------------------------


def test_the_cap_line_shows_only_when_there_are_more_than_500_commits(make_dialog):
    short = make_dialog(Script(more=False))
    assert not short._cap_note.isVisibleTo(short)
    capped = make_dialog(Script([entry(n % 200 + 1, f"c{n}") for n in range(500)], more=True))
    assert capped._cap_note.isVisibleTo(capped) and capped._cap_note.text() == "Showing the newest 500 commits."
    assert capped._tree.topLevelItemCount() == 500


def test_a_commit_of_more_than_200_files_shows_200_and_how_many_more(make_dialog):
    many = [("Added", f"Symbols/part_{i:04d}.kicad_sym") for i in range(1000)]
    dialog = make_dialog(Script(files={sha(3): many}))
    assert dialog._d_files_heading.text() == "Files changed (1000)"
    rows = files_of(dialog)
    assert len(rows) == 201 and rows[199] == ("Added", "Custom/Symbols/part_0199.kicad_sym")
    assert rows[200] == ("", "and 800 more")
    exactly = make_dialog(Script(files={sha(3): many[:200]}))
    assert len(files_of(exactly)) == 200 and not any("more" in row[1] for row in files_of(exactly))


def test_more_than_six_file_rows_scroll_inside_the_list_and_six_or_fewer_do_not(make_dialog):
    six = make_dialog(Script(files={sha(3): [("Added", f"f{i}.txt") for i in range(6)]}))
    assert six._files.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    seven = make_dialog(Script(files={sha(3): [("Added", f"f{i}.txt") for i in range(7)]}))
    assert seven._files.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
    assert seven._files.height() < 7 * max(seven._files.sizeHintForRow(0), 22)


# -- the other states -----------------------------------------------------------------------------------------------------------


def test_no_commit_yet_shows_the_empty_state_and_hides_the_detail(make_dialog):
    dialog = make_dialog(Script([]), state="empty")
    assert dialog._branch_line.full_text() == "Commits on branch main (no commits yet)"
    page = dialog._stack.currentWidget()
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert texts == ["No commits yet.", "Commit your parts with Git > Commit Changes... and they show up here."]
    assert not dialog._splitter.isVisibleTo(dialog)
    assert dialog.script.file_calls == []


def test_a_repository_not_on_a_branch_says_so(make_dialog):
    dialog = make_dialog(Script(branch=None))
    assert dialog._branch_line.full_text() == "Custom is not on a branch"


def test_an_unreadable_history_is_one_row_and_one_log_line_and_no_dialog(make_dialog, dialogs):
    script = Script(log_result=Issue(Severity.ERROR, "git.failed", "git log failed (git exit 128)\nfatal: bad object"))
    dialog = make_dialog(script, state="unreadable")
    sentence = (
        "The history of Custom could not be read: git log failed (git exit 128) fatal: bad object. "
        "Close this window, make sure no other program is using Custom, then open History... again."
    )
    assert dialog._unreadable.text() == "✖ " + sentence
    assert [issue.text for issue in dialog.logged] == [sentence] and dialog.logged[0].severity is Severity.ERROR
    assert dialogs.calls == []
    assert not dialog._splitter.isVisibleTo(dialog)
    assert dialog._branch_line.full_text() == ""


def test_a_long_reason_is_cut_in_the_one_row(make_dialog):
    dialog = make_dialog(Script(log_result=Issue(Severity.ERROR, "git.failed", "x" * 1000)), state="unreadable")
    assert "x" * 297 + "..." in dialog._unreadable.text() and "x" * 298 not in dialog._unreadable.text()


def test_a_git_that_cannot_be_found_is_the_unreadable_state(qtbot, tmp_path):
    core = HistoryCore(find_git=lambda root: Issue(Severity.WARNING, "git.not_found", "git was not found on PATH"))
    dialog = HistoryDialog(tmp_path, core=core)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.shown_state() == "unreadable", timeout=10000)
    assert "git was not found on PATH" in dialog._unreadable.text()


def test_the_window_opens_at_once_while_the_read_is_still_running(qtbot, make_dialog):
    script = Script()
    script.log_gate = threading.Event()
    dialog = make_dialog(script, state="loading")
    assert dialog.shown_state() == "loading" and dialog.is_busy()
    assert dialog._loading.text() == "Reading the history of Custom..."
    script.log_gate.set()
    qtbot.waitUntil(lambda: dialog.shown_state() == "list", timeout=10000)


def test_closing_while_the_read_runs_drops_its_answer(qtbot, make_dialog):
    script = Script()
    script.log_gate = threading.Event()
    dialog = make_dialog(script, state="loading")
    dialog.reject()
    script.log_gate.set()
    qtbot.wait(150)  # an answer for a closed window must neither show nor raise
    assert dialog.shown_state() == "loading" and dialog.logged == []


# -- read only ------------------------------------------------------------------------------------------------------------------


def test_the_only_buttons_are_close_and_help_and_close_is_the_default(qtbot, make_dialog):
    dialog = make_dialog()
    # the window without the undo the main window gives it (tests/test_history_undo.py has that)
    buttons = [b for b in dialog.findChildren(QAbstractButton) if b.isVisible()]
    assert sorted(b.text() for b in buttons) == ["Close", "Help"]
    close = next(b for b in buttons if isinstance(b, QPushButton))
    assert close.isDefault() and close.text() == "Close"
    assert isinstance(next(b for b in buttons if b.text() == "Help"), QToolButton)
    dialog.show()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_nothing_in_the_window_offers_a_menu_or_an_action(make_dialog):
    dialog = make_dialog()
    for widget in (dialog._tree, dialog._files, dialog._d_title, dialog._d_body, dialog._d_meta):
        assert widget.contextMenuPolicy() == Qt.ContextMenuPolicy.NoContextMenu, widget
    assert dialog.actions() == []
    for widget in (dialog._tree, dialog._files, dialog._d_body):
        assert not widget.actions()
    assert isinstance(dialog._d_body, QTextEdit) and dialog._d_body.isReadOnly()
    assert not dialog._tree.editTriggers() & QTreeWidget.EditTrigger.DoubleClicked


def test_the_tab_order_is_the_list_the_files_help_then_close(make_dialog):
    dialog = make_dialog()
    chain, widget = [], dialog._tree
    for _ in range(60):
        chain.append(widget)
        widget = widget.nextInFocusChain()
        if widget is dialog._tree:
            break
    order = [w for w in chain if w in (dialog._tree, dialog._files, dialog._help_button, dialog._close_button)]
    assert order == [dialog._tree, dialog._files, dialog._help_button, dialog._close_button]


def test_help_opens_the_git_page_through_the_host(make_dialog):
    opened = []
    dialog = make_dialog(show_guide=opened.append)
    dialog._help_button.click()
    assert opened == ["git"] and dialog._help_button.shortcut().toString() == "F1"


# -- plain text ------------------------------------------------------------------------------------------------------------------


HOSTILE = '<b>bold</b> & <i>x</i> &amp; <img src="x"> <a href="http://example.com">link</a>'


def test_markup_in_a_message_a_name_and_a_path_is_shown_as_typed(make_dialog):
    script = Script(
        [entry(3, HOSTILE, author=HOSTILE, body=HOSTILE + "\n" + HOSTILE)],
        {sha(3): [("Added", f"Symbols/{HOSTILE}.kicad_sym")]},
    )
    dialog = make_dialog(script)
    assert rows_of(dialog)[0][1] == HOSTILE
    assert dialog._d_title.toPlainText() == HOSTILE and dialog._d_body.toPlainText() == HOSTILE + "\n" + HOSTILE
    assert dialog._d_title.document().toRawText() == HOSTILE  # no markup was read into the document
    assert dialog._d_meta.full_text().count(HOSTILE) == 1
    assert files_of(dialog)[0][1] == f"Custom/Symbols/{HOSTILE}.kicad_sym"
    # every tooltip is escaped, so Qt draws it as typed even though it starts with a tag
    for tip in (
        dialog._tree.topLevelItem(0).toolTip(1), dialog._files.topLevelItem(0).toolTip(1), dialog._d_title.toolTip(),
        dialog._d_meta.toolTip(),
    ):
        assert tip.startswith("<p>") and "<b>" not in tip and "&lt;b&gt;" in tip
        assert html.unescape(re.sub(r"</?p>", "", tip)).count("bold") >= 1
    # no label of the window reads rich text, whatever it holds
    assert {label.textFormat() for label in dialog.findChildren(QLabel)} == {Qt.TextFormat.PlainText}


def test_control_characters_and_direction_marks_are_not_shown_as_they_are(make_dialog):
    odd = "evil‮gnp.exe‬ name\x01with\x1bcontrols"
    dialog = make_dialog(Script([entry(3, odd, author=odd)]))
    shown = rows_of(dialog)[0][1]
    assert "‮" not in shown and "\x01" not in shown and "\x1b" not in shown
    assert shown == "evil gnp.exe  name with controls"


def test_the_plain_tip_escapes_every_character_that_could_be_markup():
    assert plain_tip("a < b & c > d") == "<p>a &lt; b &amp; c &gt; d</p>"


# -- long text ---------------------------------------------------------------------------------------------------------------------


def test_a_150_character_message_author_and_path_widen_nothing_and_cause_no_horizontal_scroll_bar(qtbot, make_dialog):
    long_text = "L" * 150
    long_path = "/".join(["folder" + str(i) for i in range(3)] + [long_text + ".kicad_sym"])
    script = Script([entry(3, long_text, author=long_text, body=long_text * 3)], {sha(3): [("Added", long_path), ("Changed", "short.txt")]})
    dialog = make_dialog(script)
    width = dialog.width()
    qtbot.wait(100)
    assert dialog.width() == width
    for tree in (dialog._tree, dialog._files):
        assert not tree.horizontalScrollBar().isVisible()
        assert tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert not dialog._detail_scroll.horizontalScrollBar().isVisible()
    assert dialog._d_title.toPlainText() == long_text  # wrapped, never cut: nothing of it is lost
    assert dialog._d_title.width() <= dialog._detail.width()
    # at the smallest width the window still does not grow
    dialog.resize(720, 440)
    qtbot.wait(100)
    assert dialog.width() == 720
    assert dialog._files.topLevelItem(0).toolTip(1) == plain_tip("Custom/" + long_path)


def test_a_path_is_fitted_with_the_file_name_kept_and_the_folders_giving_way(qapp):
    metrics = QFontMetrics(hd._mono_font())
    path = "Custom/Footprints/Atomic_Footprints.pretty/MCP1703T-1202E_CB.kicad_mod"
    assert elide_path(metrics, path, 2000) == path
    width = metrics.horizontalAdvance(path) - 60
    shown = elide_path(metrics, path, width)
    assert shown != path and shown.endswith("/MCP1703T-1202E_CB.kicad_mod") and shown.startswith("Custom")
    assert metrics.horizontalAdvance(shown) <= width
    tight = metrics.horizontalAdvance("MCP1703T-1202E_CB.kicad_mod") + 20  # no room for any folder: the name itself is shown whole
    assert elide_path(metrics, path, tight) == "MCP1703T-1202E_CB.kicad_mod"
    name = "N" * 150 + ".kicad_sym"
    cut = elide_path(metrics, "Custom/Symbols/" + name, 300)
    assert metrics.horizontalAdvance(cut) <= 300 and cut.startswith("NNN") and cut.endswith("kicad_sym") and "…" in cut
    assert elide_path(metrics, "plain.txt", 0) == "plain.txt"  # a cell that is not laid out yet shows the whole path


def test_the_readable_part_of_a_normal_path_is_the_file_name_the_owner_looks_for(qapp):
    """The Commit Changes window cut a path to `Custom/S...icad_sym`; here the file name stays whole."""
    metrics = QFontMetrics(hd._mono_font())
    path = f"Custom/{AMP}"
    shown = elide_path(metrics, path, metrics.horizontalAdvance(path) - 40)
    assert shown.endswith("/Atomic_Amplifier_Operational.kicad_sym")


# -- the window opened by the host --------------------------------------------------------------------------------------------------


def test_open_history_window_centres_over_its_parent_logs_and_reports_the_close(qtbot, tmp_path):
    from PySide6.QtWidgets import QWidget

    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(1200, 800)
    parent.show()
    logged, closed = [], []
    script = Script(log_result=Issue(Severity.ERROR, "git.failed", "boom"))
    dialog = hd.open_history_window(tmp_path, parent, core=script.core(), on_log=logged.extend, on_closed=lambda: closed.append(1))
    qtbot.waitUntil(lambda: dialog.shown_state() == "unreadable", timeout=10000)
    assert dialog.parent() is parent and dialog.isVisible()
    assert abs(dialog.frameGeometry().center().x() - parent.frameGeometry().center().x()) <= 2
    assert [issue.severity for issue in logged] == [Severity.ERROR]
    dialog.reject()
    assert closed == [1]


def test_500_commits_fill_the_list_quickly(qtbot, make_dialog):
    import time

    script = Script([entry(n % 250 + 1, f"Commit {n}") for n in range(500)], more=True)
    started = time.perf_counter()
    dialog = make_dialog(script)
    assert dialog._tree.topLevelItemCount() == 500
    assert time.perf_counter() - started < 5  # a generous bound: the point is that it is not minutes
