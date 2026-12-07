"""The Commit Changes window: everything in Custom that is not committed, part by part (Phase 22, GIT-01).

Git > Commit Changes... (Ctrl+Shift+C) lists the parts added, changed or removed in Custom with their files, a
tick per part and the files that belong to no part in their own group, and commits exactly the ticked ones. The
window builds no rule of its own: the commit plan, the probe, the atomic gate and the commit are the ones the
import's and the migration's Commit step use (CommitPanel for the state and the texts, CommitStepHost for the jobs).

Every slow call (the read of what waits, the probe, the commit) runs off the GUI thread on a TaskWorker. Nothing is
committed without a click on Commit: the button is never the default button and has no shortcut.
"""

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget,
    QStyle, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..counts import names, plural
from ..importer.commit_gate import scan_result_for
from ..importer.commit_plan import CommitPlan
from ..importer.commit_step import CommitProbe, probe_commit, run_commit, switch_to_main
from ..importer.pending import PartKey, PendingChanges, pending_commit_plan, pending_message, read_pending
from ..models import Issue, Severity
from . import theme
from .atomic_check_dialog import AtomicCheckDialog
from .commit_host import CommitStepHost
from .commit_panel import CommitPanel
from .import_dialog import TaskWorker
from .import_result import _heading

WINDOW_TITLE = "Commit Changes"
WINDOW_CAPTION = "Commit Changes - KiCad Library Manager"
HELP_TOPIC = "git"
HELP_TEXT = "Help"
_HELP_TIP = "Open the User Guide on the Git page (F1). This window stays open."
CLOSE_TEXT = "Close"
SELECT_ALL_TEXT = "Select All"
DESELECT_ALL_TEXT = "Deselect All"
CHANGES_HEADING = "Changes"
OTHER_FILES_TEXT = "Other files"
OTHER_FILES_TIP = "Files that belong to no part: the README, .gitignore and the starter files of a new collection."
EMPTY_HEADING = "Nothing to commit"
EMPTY_BODY = "Every file in Custom is already committed."
EMPTY_HINT = "Import a part, replace one or delete one, then come back."
NOTHING_TICKED = "Nothing is ticked."
COULD_NOT_READ = "Custom could not be read: {reason}. Close this window, then open Git > Commit Changes... again."
COMMITTING_NOTE = "Committing cannot be stopped halfway."
_STATUS_TEXT = {"added": "Added", "changed": "Changed", "removed": "Removed"}
_NAMES_IN_OUTCOME = 3
_WINDOW_SIZE = (900, 640)
_MINIMUM_SIZE = (760, 520)
_SPLIT_SIZES = (520, 380)
_LEFT_MINIMUM = 380
_RIGHT_MINIMUM = 340
_LIBRARY_COLUMN = 200
_STATUS_COLUMN = 120
_COMMIT_MINIMUM_WIDTH = 112
_OTHER = "other files"  # the data of the Other files group row (a part row holds its PartKey)
_LOCKED_STATES = ("committing", "unavailable", "refused")  # the panel states in which the ticks cannot change


def parts_text(count: int) -> str:
    """The muted count beside the Changes heading: `(3 parts)`, `(1 part)`, `(no parts)`."""
    return "(no parts)" if count == 0 else f"({plural(count, 'part')})"


def summary_text(parts: int, files: int, other: bool) -> str:
    """The line under the tree: what the commit will hold, or that nothing is ticked."""
    if not parts and not other:
        return NOTHING_TICKED
    counted = f"({plural(files, 'file')})"
    if parts and other:
        return f"Will commit {plural(parts, 'part')} and the other files {counted}."
    if parts:
        return f"Will commit {plural(parts, 'part')} {counted}."
    return f"Will commit the other files {counted}."


def committed_line(part_names: list[str], other: bool, files: int) -> str:
    """The info line the outcome strip adds after `Committed {short} on {branch} in Custom`."""
    items = list(part_names)
    if other:
        items.append("the other files")
    return f"Committed: {names(items, _NAMES_IN_OUTCOME)} ({plural(files, 'file')})."


@dataclass(frozen=True)
class CommitChangesCore:
    """The core functions the window calls; tests replace single fields with fakes (no git in a window test)."""

    read_pending: Callable = read_pending
    pending_commit_plan: Callable = pending_commit_plan
    pending_message: Callable = pending_message
    probe_commit: Callable = probe_commit
    run_commit: Callable = run_commit
    switch_to_main: Callable = switch_to_main


class _ChangesTree(QTreeWidget):
    """The part tree. Enter activates the current row and stops there, so it never reaches the default button."""

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            item = self.currentItem()
            if item is not None:
                self.itemActivated.emit(item, 0)
            event.accept()
            return
        super().keyPressEvent(event)


def _mono() -> QFont:
    font = QFont(theme.MONO_FAMILY, theme.MONO_PT)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def _muted(text: str = "", *, wrap: bool = True) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    label.setStyleSheet(f"color: {theme.MUTED};")
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


class CommitChangesDialog(QDialog):
    """Window-modal Commit Changes window (it blocks the main window, so the main window needs no busy rule for it).

    Opens at once, reads what waits in Custom off the GUI thread and fills the part tree; every row starts ticked.
    A tick change rebuilds the commit plan, the message (until the user typed over it) and the summary line and
    probes the new plan; only a fresh probe can enable Commit.
    """

    issues_logged = Signal(list)
    committed = Signal(object)  # the CommitOutcome of a commit that made a commit
    atomic_fixes_applied = Signal(list)  # fixes written from Check Atomic Parts: the main window logs and rescans

    def __init__(
        self,
        root: Path,
        kicad_fp_dir: Path | None,
        *,
        core: CommitChangesCore | None = None,
        show_guide: Callable[[str], None] | None = None,
        atomic_backup_root: Path | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._root = Path(root)
        self._kicad_fp_dir = kicad_fp_dir
        self._core = core or CommitChangesCore()
        self._show_guide = show_guide
        self._atomic_backup_root = atomic_backup_root
        self.setWindowTitle(WINDOW_CAPTION)
        self.resize(*_WINDOW_SIZE)
        self.setMinimumSize(*_MINIMUM_SIZE)

        self._changes: PendingChanges | None = None
        self._ticks: dict[PartKey, bool] = {}
        self._other = True  # the Other files group is ticked
        self._items: dict[PartKey, QTreeWidgetItem] = {}
        self._other_item: QTreeWidgetItem | None = None
        self._updating = False  # True while the window itself changes a tick box
        self._locked = False
        self._started = False  # the host was given its first plan
        self._outcome_kept = False  # the last commit made a commit: its outcome stays through the next probes
        self._fresh_message = False  # the next plan replaces the message even though the user typed over it
        self._plan_notes: dict[int, tuple[list[str], bool, int]] = {}  # id(plan) -> (part names, other, files)
        self._workers: list[TaskWorker] = []
        self._read_gen = 0
        self._closing = False
        self._pending_result: int | None = None
        self._atomic_dialog: AtomicCheckDialog | None = None
        self._help_dialog = None
        self._focused_once = False

        self._panel = CommitPanel(self)
        self._panel.hide()  # a controller: its groups of widgets are placed below, the rest stays hidden
        self._build_ui()
        host_core = dataclasses.replace(self._core, run_commit=self._run_commit_noted)
        self._host = CommitStepHost(
            self._panel, host_core, kicad_fp_dir, self._spawn,
            log=lambda issues: self.issues_logged.emit(issues),
            run_content=lambda build: None,  # the file views of a waiting file come with plan 22-06
            open_check=self._open_atomic_check,
            notify=None,  # the window's own strip and outcome are the one surface (UI-SPEC section 10)
            probe_applied=self._on_probe_applied,
            commit_done=self._on_commit_finished,
            recheck=self._on_check_again,
        )
        self._panel.commit_requested.connect(self._on_commit_requested)  # after the host's own slot
        self._load()

    # -- layout --------------------------------------------------------------------------------------

    def _build_ui(self):
        panel = self._panel
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        panel.set_title(WINDOW_TITLE)
        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        head.addWidget(panel.take_section("header"), 1)
        self._help_button = QToolButton()
        self._help_button.setText(HELP_TEXT)
        self._help_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogHelpButton))
        self._help_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._help_button.setToolTip(_HELP_TIP)
        self._help_button.setAccessibleName(HELP_TEXT)
        self._help_button.setShortcut(QKeySequence("F1"))
        self._help_button.setAutoRaise(True)
        self._help_button.clicked.connect(self._on_help)
        head.addWidget(self._help_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)
        outer.addWidget(panel.take_section("strip"))
        outer.addWidget(panel.take_section("step"))
        self._committing_note = _muted(COMMITTING_NOTE)
        self._committing_note.hide()
        outer.addWidget(self._committing_note)
        outer.addWidget(panel.take_section("outcome"))  # above the tree, so it also stays over the empty page

        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setChildrenCollapsible(False)
        left = self._build_left()
        right = self._build_right()
        left.setMinimumWidth(_LEFT_MINIMUM)
        right.setMinimumWidth(_RIGHT_MINIMUM)
        self._splitter.addWidget(left)
        self._splitter.addWidget(right)
        self._splitter.setSizes(list(_SPLIT_SIZES))
        outer.addWidget(self._splitter, 1)

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        self._summary = _muted()
        bar.addWidget(self._summary, 1)
        self._commit_button = panel.take_commit_button()  # never the default button, no shortcut (T-22-09)
        self._commit_button.setMinimumWidth(_COMMIT_MINIMUM_WIDTH)
        bar.addWidget(self._commit_button)
        self._close_button = QPushButton(CLOSE_TEXT)
        self._close_button.setAutoDefault(True)
        self._close_button.setDefault(True)  # the one default button: the answer of Enter, Esc and the close box
        self._close_button.clicked.connect(self.reject)
        bar.addWidget(self._close_button)
        outer.addLayout(bar)

        # Tab order: Select All, Deselect All, the tree, the message, the parent option, the gate buttons, Commit, Close, Help
        chain = [self._select_all, self._deselect_all, self._tree, *panel.tab_widgets(), self._commit_button]
        chain += [self._close_button, self._help_button]
        for first, second in zip(chain, chain[1:]):
            QWidget.setTabOrder(first, second)

    def _build_left(self) -> QWidget:
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, theme.SP_SM, 0)
        column.setSpacing(theme.SP_SM)

        row = QHBoxLayout()
        row.setSpacing(theme.SP_SM)
        row.addWidget(_heading(CHANGES_HEADING), 0, Qt.AlignmentFlag.AlignVCenter)
        self._count_label = _muted(parts_text(0), wrap=False)
        row.addWidget(self._count_label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        self._select_all = QPushButton(SELECT_ALL_TEXT)
        self._deselect_all = QPushButton(DESELECT_ALL_TEXT)
        for button, ticked in ((self._select_all, True), (self._deselect_all, False)):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.clicked.connect(lambda _checked=False, value=ticked: self._tick_everything(value))
            row.addWidget(button)
        column.addLayout(row)

        self._stack = QStackedWidget()
        self._tree = _ChangesTree()
        self._tree.setAccessibleName(CHANGES_HEADING)
        self._tree.setColumnCount(3)
        self._tree.setHeaderLabels(["Part", "Library", "Status"])
        header = self._tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(1, _LIBRARY_COLUMN)
        header.resizeSection(2, _STATUS_COLUMN)
        header.setSectionsMovable(False)
        self._tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tree.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setSortingEnabled(False)
        self._tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(self._on_tree_menu)
        self._tree.itemChanged.connect(self._on_item_changed)
        self._stack.addWidget(self._tree)
        self._stack.addWidget(self._build_empty_page())
        column.addWidget(self._stack, 1)

        self._tie_label = _muted()
        self._tie_label.hide()
        column.addWidget(self._tie_label)
        return left

    def _build_empty_page(self) -> QWidget:
        page = QWidget()
        column = QVBoxLayout(page)
        column.setSpacing(theme.SP_SM)
        column.addStretch(1)
        heading = _heading(EMPTY_HEADING)
        body = QLabel(EMPTY_BODY)
        body.setTextFormat(Qt.TextFormat.PlainText)
        hint = _muted(EMPTY_HINT)
        for label in (heading, body, hint):
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(label)
        column.addStretch(2)
        return page

    def _build_right(self) -> QWidget:
        panel = self._panel
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(theme.SP_SM, 0, 0, 0)
        column.setSpacing(theme.SP_SM)
        row = QHBoxLayout()
        row.setSpacing(theme.SP_SM)
        row.addWidget(_heading("Message"))
        row.addStretch(1)
        column.addLayout(row)
        for name in ("message", "parent", "gate"):
            column.addWidget(panel.take_section(name))
        column.addStretch(1)
        self._right_body = body
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        self._right_scroll = scroll
        return scroll

    # -- workers --------------------------------------------------------------------------------------

    def _spawn(self, fn, tag=None) -> TaskWorker:
        worker = TaskWorker(fn, parent=self, tag=tag)
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._reap(w))
        return worker

    def _reap(self, worker: TaskWorker):
        worker.wait(2000)
        if worker in self._workers:
            self._workers.remove(worker)
        if self._closing and not any(w.isRunning() for w in self._workers):
            self._closing = False
            pending, self._pending_result = self._pending_result, None
            QDialog.done(self, pending if pending is not None else int(QDialog.DialogCode.Rejected))

    # -- reading what waits -----------------------------------------------------------------------------

    def _load(self):
        """Read what waits in Custom off the GUI thread; only the newest read is shown."""
        self._read_gen += 1
        generation = self._read_gen
        core, root = self._core, self._root
        worker = self._spawn(lambda progress: core.read_pending(root))
        worker.result.connect(lambda result, w=worker, g=generation: self._on_read_done(g, result))
        worker.failed.connect(lambda text, w=worker, g=generation: self._on_read_failed(g, text))
        worker.start()

    def _on_read_done(self, generation: int, result):
        if self._closing or generation != self._read_gen:
            return
        if isinstance(result, Issue):
            self._show_unreadable(result)
            return
        self._apply_changes(result)

    def _on_read_failed(self, generation: int, text: str):
        if self._closing or generation != self._read_gen:
            return
        issue = Issue(Severity.ERROR, "pending.read_failed", COULD_NOT_READ.format(reason=text))
        self._show_unreadable(issue)

    def _show_unreadable(self, issue: Issue):
        """Custom cannot be read: the panel's strip says why (Commit unavailable), the tree stays empty."""
        self.issues_logged.emit([issue])
        self._changes = None
        self._fill_tree()
        self._host.replace_plan(None)
        self._panel.apply_probe(CommitProbe(state="unavailable", reason=issue.text))
        self._refresh_summary(None)
        self._set_locked(True)

    def _apply_changes(self, changes: PendingChanges):
        """Show what waits: part rows ticked as before (new ones ticked), the Other files group, the plan and message."""
        known = self._ticks
        self._changes = changes
        self._ticks = {part.key: known.get(part.key, True) for part in changes.parts}
        if not changes.other_files:
            self._other = True
        self._fill_tree()
        if changes.is_empty:
            self._stack.setCurrentIndex(1)
            self._right_scroll.hide()
            self._commit_button.hide()
            self._summary.hide()
            self._select_all.setEnabled(False)
            self._deselect_all.setEnabled(False)
            self._host.replace_plan(None, keep_outcome=self._outcome_kept)
            self._set_locked(False)
            return
        self._stack.setCurrentIndex(0)
        self._right_scroll.show()
        self._commit_button.show()
        self._summary.show()
        self._ticks_changed(first=not self._started)
        self._focus_first_row()

    def _on_check_again(self):
        """Check again: read what waits once more; the ticks stay by part and the user's message stays."""
        if self._closing or self._host.is_committing():
            return
        self._panel.begin_reprobe()
        self._load()

    # -- the tree -----------------------------------------------------------------------------------

    def _fill_tree(self):
        tree = self._tree
        self._updating = True
        try:
            tree.clear()
            self._items = {}
            self._other_item = None
            changes = self._changes
            if changes is None:
                self._count_label.setText(parts_text(0))
                return
            mono = _mono()
            muted = QBrush(QColor(theme.MUTED))
            for part in changes.parts:
                item = QTreeWidgetItem([part.name, part.library, _STATUS_TEXT[part.status]])
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setCheckState(0, Qt.CheckState.Checked if self._ticks.get(part.key, True) else Qt.CheckState.Unchecked)
                item.setData(0, Qt.ItemDataRole.UserRole, part.key)
                item.setToolTip(0, part.name)
                item.setToolTip(1, part.library)
                item.setForeground(1, muted)
                tree.addTopLevelItem(item)
                for file in part.files:
                    shared = changes.shared_with(part.key, file.rel)
                    text = f"{file.display}  (shared with {', '.join(shared)})" if shared else file.display
                    child = QTreeWidgetItem([text, "", _STATUS_TEXT[file.status]])
                    child.setFont(0, mono)
                    child.setToolTip(0, file.display)
                    child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    item.addChild(child)
                if changes.tied_with(part.key):
                    item.setExpanded(True)  # tied parts start open: what they share is visible
                self._items[part.key] = item
            if changes.other_files:
                other = QTreeWidgetItem([OTHER_FILES_TEXT, "", plural(len(changes.other_files), "file")])
                other.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                other.setCheckState(0, Qt.CheckState.Checked if self._other else Qt.CheckState.Unchecked)
                other.setData(0, Qt.ItemDataRole.UserRole, _OTHER)
                other.setToolTip(0, OTHER_FILES_TIP)
                tree.addTopLevelItem(other)
                for file in changes.other_files:
                    child = QTreeWidgetItem([file.display, "", _STATUS_TEXT[file.status]])
                    child.setFont(0, mono)
                    child.setToolTip(0, file.display)
                    child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    other.addChild(child)
                self._other_item = other
            self._count_label.setText(parts_text(changes.count))
            notes = [changes.tie_note(group_key) for group_key in (sorted(group)[0] for group in changes.ties())]
            self._tie_label.setText("\n".join(notes))
            self._tie_label.setVisible(bool(notes))
        finally:
            self._updating = False
        self._apply_item_locks()

    def _focus_first_row(self):
        if self._tree.topLevelItemCount() and self._tree.currentItem() is None:
            self._tree.setCurrentItem(self._tree.topLevelItem(0))

    def _on_item_changed(self, item: QTreeWidgetItem, column: int):
        if self._updating or column != 0 or self._changes is None or self._locked:
            return
        key = item.data(0, Qt.ItemDataRole.UserRole)
        ticked = item.checkState(0) == Qt.CheckState.Checked
        if key == _OTHER:
            self._other = ticked
        elif key in self._ticks:
            self._set_part_tick(key, ticked)
        else:
            return
        self._ticks_changed()

    def _set_part_tick(self, key: PartKey, ticked: bool):
        """Tick or untick a part and every part tied to it: parts that share a library file are never separated."""
        group = (key, *self._changes.tied_with(key))
        self._updating = True
        try:
            for member in group:
                self._ticks[member] = ticked
                item = self._items.get(member)
                if item is not None:
                    item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
        finally:
            self._updating = False

    def _tick_everything(self, ticked: bool):
        if self._changes is None or self._locked:
            return
        self._updating = True
        try:
            for key, item in self._items.items():
                self._ticks[key] = ticked
                item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
            if self._other_item is not None:
                self._other = ticked
                self._other_item.setCheckState(0, Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
        finally:
            self._updating = False
        self._ticks_changed()

    def _on_tree_menu(self, position):
        menu = QMenu(self._tree)
        menu.addAction("Expand All", self._tree.expandAll)
        menu.addAction("Collapse All", self._tree.collapseAll)
        menu.exec(self._tree.viewport().mapToGlobal(position))

    def _apply_item_locks(self):
        """The tick boxes cannot be changed while locked; the tree still scrolls, expands and selects."""
        was, self._updating = self._updating, True  # a change of flags also emits itemChanged
        try:
            for index in range(self._tree.topLevelItemCount()):
                item = self._tree.topLevelItem(index)
                flags = item.flags()
                if self._locked:
                    item.setFlags(flags & ~Qt.ItemFlag.ItemIsUserCheckable)
                else:
                    item.setFlags(flags | Qt.ItemFlag.ItemIsUserCheckable)
        finally:
            self._updating = was

    def _set_locked(self, locked: bool):
        self._locked = locked
        self._apply_item_locks()
        enabled = not locked and self._changes is not None and not self._changes.is_empty
        self._select_all.setEnabled(enabled)
        self._deselect_all.setEnabled(enabled)

    # -- the plan and the message ---------------------------------------------------------------------

    def _ticked_keys(self) -> set[PartKey]:
        return {key for key, ticked in self._ticks.items() if ticked}

    def _other_ticked(self) -> bool:
        return self._other and self._changes is not None and bool(self._changes.other_files)

    def _ticks_changed(self, *, first: bool = False):
        """The ticks decide the plan, the message and the summary line; the new plan is probed before Commit can enable."""
        changes = self._changes
        if changes is None:
            return
        keys, other = self._ticked_keys(), self._other_ticked()
        plan = self._core.pending_commit_plan(changes, keys, other)
        message = self._core.pending_message(changes, keys, other)
        self._remember_plan(plan, keys, other)
        self._refresh_summary(plan)
        if first and plan is not None and not self._started:
            self._started = True
            self._host.start(plan)
            self._set_locked(False)
            return
        if self._fresh_message:
            self._fresh_message = False
            self._panel.set_message_text(message, reset_typed=True)
        elif not self._panel.message_typed():
            self._panel.set_message_text(message)
        self._host.replace_plan(plan, keep_outcome=self._outcome_kept)
        self._set_locked(False)

    def _remember_plan(self, plan: CommitPlan | None, keys: set[PartKey], other: bool):
        self._plan_notes = {}
        if plan is None or self._changes is None:
            return
        shown = [part.name for part in self._changes.parts if part.key in keys]
        self._plan_notes[id(plan)] = (shown, other, len(plan.files))

    def _refresh_summary(self, plan: CommitPlan | None):
        if self._changes is None:
            self._summary.setText("")
            return
        parts = sum(1 for ticked in self._ticks.values() if ticked)
        files = len(plan.files) if plan is not None else 0
        self._summary.setText(summary_text(parts, files, self._other_ticked()))

    def _run_commit_noted(self, plan: CommitPlan, message: str, bump_parent: bool, **kwargs):
        """The real commit, then one info line that names what was committed (runs on the worker)."""
        outcome = self._core.run_commit(plan, message, bump_parent, **kwargs)
        note = self._plan_notes.get(id(plan))
        if note is None or not outcome.committed or outcome.parent_only:
            return outcome
        line = Issue(Severity.INFO, "commit.pending_done", committed_line(note[0], note[1], note[2]))
        issues = list(outcome.issues)
        at = next((i + 1 for i, issue in enumerate(issues) if issue.severity is Severity.SUCCESS), 0)
        issues.insert(at, line)
        return dataclasses.replace(outcome, issues=tuple(issues))

    # -- host hooks -----------------------------------------------------------------------------------

    def _on_probe_applied(self, probe: CommitProbe):
        self._set_locked(self._panel.state() in _LOCKED_STATES)

    def _on_commit_requested(self, message: str, bump_parent: bool):
        """The host started the commit: the ticks stay as they are until it ends."""
        if self._host.is_committing():
            self._set_locked(True)
            self._committing_note.show()

    def _on_commit_finished(self, outcome):
        """A commit ended: what it committed leaves the tree, the rest stays ticked as it was."""
        self._committing_note.hide()
        self._set_locked(False)
        if self._panel.committed():
            self._outcome_kept = True
            self._fresh_message = True
            self.committed.emit(outcome)
            self._load()
        else:
            self._outcome_kept = False

    # -- Check Atomic Parts, Help ---------------------------------------------------------------------

    def _open_atomic_check(self, rel_path: str, name: str):
        """Open Check Atomic Parts over this window on the part the commit check refused."""
        if self._closing:
            return
        if self._atomic_dialog is not None:
            self._atomic_dialog.raise_()
            self._atomic_dialog.activateWindow()
            return
        probe = self._host.probe
        if probe is None or probe.gate is None:
            return
        dialog = AtomicCheckDialog(
            scan_result_for(probe.gate), self._root, focus=(rel_path, name),
            backup_root=self._atomic_backup_root, parent=self,
        )
        dialog.issues_logged.connect(lambda issues: self.issues_logged.emit(list(issues)))
        dialog.applied.connect(self._on_atomic_fixes_applied)
        dialog.finished.connect(self._on_atomic_dialog_finished)
        self._atomic_dialog = dialog
        dialog.open()

    def _on_atomic_fixes_applied(self, issues):
        """Fixes were written: the main window logs and rescans, then what waits is read again (never a commit)."""
        self.atomic_fixes_applied.emit(list(issues))
        self._on_check_again()

    def _on_atomic_dialog_finished(self, _result: int):
        dialog, self._atomic_dialog = self._atomic_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _on_help(self):
        """The User Guide on the Git page, without changing the place the owner saved."""
        if self._closing:
            return
        if self._show_guide is not None:
            self._show_guide(HELP_TOPIC)
            return
        from .help_dialog import HelpDialog  # the guide imports this window's texts: no module-level import

        if self._help_dialog is None:
            self._help_dialog = HelpDialog(topic=HELP_TOPIC)  # parentless: a window-modal window never blocks it
        else:
            self._help_dialog.show_topic(HELP_TOPIC)
        self._help_dialog.show()
        self._help_dialog.raise_()
        self._help_dialog.activateWindow()

    # -- state for the main window and tests ------------------------------------------------------------

    def is_committing(self) -> bool:
        return self._host.is_committing()

    def is_busy(self) -> bool:
        return self.is_committing() or any(w.isRunning() for w in self._workers)

    def ticked_parts(self) -> list[str]:
        """The names of the ticked part rows, in row order."""
        if self._changes is None:
            return []
        return [part.name for part in self._changes.parts if self._ticks.get(part.key)]

    # -- closing ---------------------------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        if not self._focused_once:
            self._focused_once = True
            self._tree.setFocus()

    def done(self, r: int):
        if self.is_committing():
            return  # a commit cannot be stopped halfway
        if self._closing:
            return
        self._host.shutdown()
        self._read_gen += 1  # an answer still on its way is dropped
        if any(w.isRunning() for w in self._workers):
            self._closing = True
            self._pending_result = r
            return
        super().done(r)

    def closeEvent(self, event):
        if self.is_committing():
            event.ignore()
            return
        super().closeEvent(event)
