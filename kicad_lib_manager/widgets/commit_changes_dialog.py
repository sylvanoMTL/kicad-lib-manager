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

from PySide6.QtCore import QEvent, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QIcon, QKeyEvent, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..counts import names, plural
from ..importer.commit_gate import GateResult, scan_result_for
from ..importer.commit_plan import CommitPlan, sanitize_line
from ..importer.commit_step import CommitOutcome, CommitProbe, pending_diff, probe_commit, run_commit, switch_to_main
from ..importer.content import ContentText
from ..importer.pending import (
    OTHER, PartKey, PendingChanges, linked_toggle_note, not_checked, old_failure_notes, pending_commit_plan,
    pending_message, read_pending, reason_rows,
)
from ..models import Issue, Severity
from . import theme
from .atomic_check_dialog import AtomicCheckDialog
from .commit_host import CommitStepHost, failed_view
from .commit_panel import CommitPanel
from .content_view import ContentViewDialog
from .git_identity_dialog import GitIdentityDialog, IdentityCore, open_identity_window
from .import_dialog import TaskWorker
from .import_result import _heading
from .object_names import named_widgets
from .path_text import plain_tip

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
# the last look at the press of Commit found another plan or message than the window shows (22-REVIEW-UI CR-01)
TICKS_CHANGED = "Nothing was committed: the list had changed. Check the ticks and the message, then press Commit again."
WRITE_AGAIN_TEXT = "Write Message Again"
WRITE_AGAIN_TIP = "Replace the message with one built from the ticked parts. Your own text is lost."
UNTICK_ONE = "Untick it to commit the others, or fix it first."
UNTICK_MANY = "Untick them to commit the others, or fix them first."
OTHER_CHANGE_ONE = "1 other change in Custom stays uncommitted"
OTHER_CHANGES = "{count} other changes in Custom stay uncommitted"
NOT_CHECKED_TEXT = "not checked"
CHANGED_MARK = "changed since this window read it"  # a file that changed after the plan was made (no install happened here)
_STATUS_TEXT = {"added": "Added", "changed": "Changed", "removed": "Removed"}
_TICK_QUIET_MS = 250  # a tick change starts the new probe after this quiet time
_REASON_ROLE = Qt.ItemDataRole.UserRole + 1  # the gate's sentence on a reason row
_FILE_ROLE = Qt.ItemDataRole.UserRole + 2  # the CommitFile.rel of a file row
_SUFFIX_ROLE = Qt.ItemDataRole.UserRole + 3  # the muted words at the end of a file row's text
_NAMES_IN_OUTCOME = 3
_WINDOW_SIZE = (900, 640)
_MINIMUM_SIZE = (760, 520)
_SPLIT_SIZES = (560, 340)  # the right pane opens at its minimum, so the left one has room for all three columns
_LEFT_MINIMUM = 380
_RIGHT_MINIMUM = 340
_LIBRARY_COLUMN = 200  # the Library column's width when there is room; it gives way first (see _ChangesTree)
_LIBRARY_FLOOR = 56
_STATUS_COLUMN = 120
_PART_MINIMUM = 190  # px: the indent and tick box in front of a part name (about 55) and 20 characters of it (about 6.5 px each)
_COMMIT_MINIMUM_WIDTH = 112
_OTHER = "other files"  # the data of the Other files group row (a part row holds its PartKey)
_LOCKED_STATES = ("committing", "switching", "unavailable", "refused")  # the panel states in which the ticks cannot change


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
    pending_diff: Callable = pending_diff


class _SpanDelegate(QStyledItemDelegate):
    """Draws the text of a file row and of a reason row across the Part and the empty Library column.

    Column 0 of a child row is painted over columns 0 and 1; column 1 of a child row paints nothing, so it cannot
    cover the long text; the Status column keeps its own text. The text is elided in the middle, but the muted
    suffix of a file row (`(shared with LM358N)`, `(changed since this window read it)`) is always drawn whole after it, so the
    path is what gives way. Every other row is painted as usual.
    """

    def __init__(self, tree: QTreeWidget):
        super().__init__(tree)
        self._tree = tree

    @staticmethod
    def _split(index) -> tuple[str, str]:
        full = index.data(Qt.ItemDataRole.DisplayRole) or ""
        suffix = index.data(_SUFFIX_ROLE) or ""
        if suffix and full.endswith(suffix):
            return full[: -len(suffix)].rstrip(), suffix
        return full, ""

    def layout(self, option, index) -> tuple[QStyleOptionViewItem, str, str, QRect]:
        """(the option widened over column 1, the path as drawn, the muted suffix, the rectangle of the text).

        Painting and the tests of the look both read this, so what the test measures is what is drawn.
        """
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.rect.setRight(opt.rect.right() + self._tree.columnWidth(1))
        text, suffix = self._split(index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget)
        metrics = QFontMetrics(opt.font)
        taken = metrics.horizontalAdvance(f"  {suffix}") if suffix else 0
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, max(rect.width() - taken, 0))
        return opt, shown, suffix, rect

    def paint(self, painter, option, index):
        if not index.parent().isValid() or index.column() == 2:
            super().paint(painter, option, index)
            return
        if index.column() == 1:
            return  # the Library cell of a child row belongs to the text of the Part cell
        opt, shown, suffix, rect = self.layout(option, index)
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)  # row, selection, focus; no text
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        group = QPalette.ColorGroup.Active if opt.state & QStyle.StateFlag.State_Active else QPalette.ColorGroup.Inactive
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        metrics = QFontMetrics(opt.font)
        flags = int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        painter.save()
        painter.setFont(opt.font)
        painter.setPen(opt.palette.color(group, role))
        painter.drawText(rect, flags, shown)
        if suffix:
            painter.setPen(opt.palette.color(group, role) if selected else QColor(theme.MUTED))
            after = rect.adjusted(metrics.horizontalAdvance(f"{shown}  "), 0, 0, 0)
            painter.drawText(after, flags, suffix)
        painter.restore()


class _ChangesTree(QTreeWidget):
    """The part tree. Enter activates the current row and stops there, so it never reaches the default button.

    The Part column keeps `_PART_MINIMUM` px (its indent, a tick box and a part number of 20 characters), so the part
    names stay readable at the window's minimum size: the Library column gives way first (down to `_LIBRARY_FLOOR`;
    its text is elided in the middle and the whole name is its tooltip), and the Status column keeps its own width.
    """

    def __init__(self):
        super().__init__()
        self.viewport().installEventFilter(self)  # a change of the viewport's width (also a scroll bar appearing) refits

    def eventFilter(self, watched, event):
        if watched is self.viewport() and event.type() == QEvent.Type.Resize:
            self.fit_columns()
        return super().eventFilter(watched, event)

    def fit_columns(self) -> None:
        """Part takes what the Library and Status columns leave; Library is `_LIBRARY_COLUMN` wide when there is room."""
        header = self.header()
        room = self.viewport().width() - header.sectionSize(2) - _PART_MINIMUM
        library = max(_LIBRARY_FLOOR, min(_LIBRARY_COLUMN, room))
        if header.sectionSize(1) != library:
            header.resizeSection(1, library)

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


@named_widgets(
    "commitChangesDialog",
    {
        "_help_button": "helpButton", "_committing_note": "committingNote", "_splitter": "mainSplitter",
        "_count_label": "partsCount", "_select_all": "selectAllButton", "_deselect_all": "deselectAllButton",
        "_tree": "changesTree", "_tie_label": "tieNote", "_other_label": "otherChangesNote",
        "_old_label": "oldFailuresNote", "_write_again": "writeAgainButton", "_summary": "summaryLine",
        "_commit_button": "commitButton", "_close_button": "closeButton", "_panel": "commitPanel"
    },
)
class CommitChangesDialog(QDialog):
    """Window-modal Commit Changes window (it blocks the main window, so the main window needs no busy rule for it).

    Opens at once, reads what waits in Custom off the GUI thread and fills the part tree; every row starts ticked.
    A tick change rebuilds the commit plan, the message (until the user typed over it) and the summary line and
    probes the new plan; only a fresh probe can enable Commit.

    A commit holds what is ticked on the screen (22-REVIEW-UI CR-01). While Git works (Switch to main or a commit) the
    host takes no other plan, so the ticks are locked and a read of Custom that answers then is made again afterwards.
    As a second guard the press of Commit compares the plan and the message with the tree (_is_on_screen).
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
        identity_core: IdentityCore | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._root = Path(root)
        self._kicad_fp_dir = kicad_fp_dir
        self._core = core or CommitChangesCore()
        self._show_guide = show_guide
        self._atomic_backup_root = atomic_backup_root
        self._identity_core = identity_core
        self._identity_dialog: GitIdentityDialog | None = None
        self.setWindowTitle(WINDOW_CAPTION)
        self.resize(*_WINDOW_SIZE)
        self.setMinimumSize(*_MINIMUM_SIZE)

        self._changes: PendingChanges | None = None
        self._part_by_key: dict[PartKey, object] = {}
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
        self._read_late = False  # a read of Custom answered while Git worked: it is made again when the step ends
        self._closing = False
        self._pending_result: int | None = None
        self._atomic_dialog: AtomicCheckDialog | None = None
        self._help_dialog = None
        self._focused_once = False
        self._gate: GateResult | None = None  # what the newest probe's gate found (its sentences go on the rows)
        self._stale: frozenset[str] = frozenset()  # display paths the newest probe found changed after the read
        self._reason_items: dict[PartKey, list[QTreeWidgetItem]] = {}  # the reason rows now under each row
        self._reason_texts: dict[PartKey, tuple[str, ...]] = {}
        self._file_rows: list[tuple[QTreeWidgetItem, str, str]] = []  # (file row, display path, its `(shared with ...)` note)
        self._all_rels: frozenset[str] = frozenset()  # every file the window lists, letter case folded
        self._static_ties = ""  # the muted sentence about parts that share a library file
        self._content_views: list[ContentViewDialog] = []
        self._content_session = 0
        self._warn_icon = QIcon()
        self._probe_timer = QTimer(self)
        self._probe_timer.setSingleShot(True)
        self._probe_timer.setInterval(_TICK_QUIET_MS)
        self._probe_timer.timeout.connect(self._launch_probe)

        self._panel = CommitPanel(self)
        self._panel.hide()  # a controller: its groups of widgets are placed below, the rest stays hidden
        self._panel.show_reasons_in_tree()  # the rows of the tree are the list of reasons: no second list of lines
        self._panel.offer_identity(True)  # a commit Git cannot sign offers Git Name and Email... beside Check again
        self._warn_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)
        self._build_ui()
        host_core = dataclasses.replace(self._core, run_commit=self._run_commit_noted)
        self._host = CommitStepHost(
            self._panel, host_core, kicad_fp_dir, self._spawn,
            log=lambda issues: self.issues_logged.emit(issues),
            run_content=self._run_content,
            open_check=self._open_atomic_check,
            notify=None,  # the window's own strip and outcome are the one surface (UI-SPEC section 10)
            probe_applied=self._on_probe_applied,
            commit_done=self._on_commit_finished,
            recheck=self._on_check_again,
            switch_done=self._on_git_step_ended,
            confirm=self._is_on_screen,
        )
        self._panel.commit_requested.connect(self._on_commit_requested)  # after the host's own slot
        self._panel.switch_requested.connect(self._sync_lock)
        self._panel.message_edited.connect(self._on_message_edited)
        self._panel.identity_requested.connect(self._on_identity_requested)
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
        chain = [self._select_all, self._deselect_all, self._tree, self._write_again, *panel.tab_widgets(), self._commit_button]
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
        changes_heading = _heading(CHANGES_HEADING)
        changes_heading.setObjectName("changesHeading")
        row.addWidget(changes_heading, 0, Qt.AlignmentFlag.AlignVCenter)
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
        self._tree.itemActivated.connect(self._on_item_activated)
        delegate = _SpanDelegate(self._tree)  # file rows and reason rows draw their text across the Library column
        self._tree.setItemDelegateForColumn(0, delegate)
        self._tree.setItemDelegateForColumn(1, delegate)
        self._stack.addWidget(self._tree)
        self._stack.addWidget(self._build_empty_page())
        column.addWidget(self._stack, 1)

        self._tie_label = _muted()
        self._tie_label.hide()
        column.addWidget(self._tie_label)
        self._other_label = _muted()  # what stays uncommitted: follows the ticks at once
        self._other_label.hide()
        column.addWidget(self._other_label)
        self._old_label = _muted()  # parts that fail the rule and are not in this commit: a note, never a refusal
        self._old_label.hide()
        column.addWidget(self._old_label)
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
        message_heading = _heading("Message")
        message_heading.setObjectName("messageTitle")
        row.addWidget(message_heading)
        row.addStretch(1)
        self._write_again = QPushButton(WRITE_AGAIN_TEXT)
        self._write_again.setAutoDefault(False)
        self._write_again.setDefault(False)
        self._write_again.setToolTip(WRITE_AGAIN_TIP)
        self._write_again.hide()  # until the user has typed over the message
        self._write_again.clicked.connect(self._on_write_again)
        row.addWidget(self._write_again)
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
        self._read_late = False
        generation = self._read_gen
        core, root = self._core, self._root
        worker = self._spawn(lambda progress: core.read_pending(root))
        worker.result.connect(lambda result, w=worker, g=generation: self._on_read_done(g, result))
        worker.failed.connect(lambda text, w=worker, g=generation: self._on_read_failed(g, text))
        worker.start()

    def _on_read_done(self, generation: int, result):
        if self._closing or generation != self._read_gen:
            return
        if self._host.is_committing():
            self._read_late = True
            return
        if isinstance(result, Issue):
            self._show_unreadable(result)
            return
        self._apply_changes(result)

    def _on_read_failed(self, generation: int, text: str):
        if self._closing or generation != self._read_gen:
            return
        if self._host.is_committing():
            self._read_late = True
            return
        issue = Issue(Severity.ERROR, "pending.read_failed", COULD_NOT_READ.format(reason=text))
        self._show_unreadable(issue)

    def _show_unreadable(self, issue: Issue):
        """Custom cannot be read: the panel's strip says why (Commit unavailable), the tree stays empty."""
        self.issues_logged.emit([issue])
        self._changes = None
        self._gate = None
        self._stale = frozenset()
        self._fill_tree()
        self._host.replace_plan(None)
        self._panel.apply_probe(CommitProbe(state="unavailable", reason=issue.text))
        self._refresh_summary(None)
        self._set_locked(True)

    def _apply_changes(self, changes: PendingChanges):
        """Show what waits: part rows ticked as before (new ones ticked), the Other files group, the plan and message."""
        known = self._ticks
        self._changes = changes
        self._part_by_key = {part.key: part for part in changes.parts}
        self._ticks = {part.key: known.get(part.key, True) for part in changes.parts}
        if not changes.other_files:
            self._other = True
        self._gate = None  # a gate belongs to the plan it judged: the next probe brings a new one
        self._stale = frozenset()
        self._fill_tree()
        if changes.is_empty:
            self._stack.setCurrentIndex(1)
            self._right_scroll.hide()
            self._commit_button.hide()
            self._summary.hide()
            self._other_label.hide()
            self._write_again.hide()
            self._select_all.setEnabled(False)
            self._deselect_all.setEnabled(False)
            self._probe_timer.stop()
            # on no branch the plan without files is judged, so that the strip offers Switch to main
            plan = self._core.pending_commit_plan(changes, set(), False) if changes.no_branch else None
            self._host.replace_plan(plan, keep_outcome=self._outcome_kept)
            if self._outcome_kept:
                self._commit_button.setText("Committed")  # nothing is left: the (hidden) button says so
            self._set_locked(False)
            self._close_button.setFocus()  # the only thing left to do is Close
            return
        self._stack.setCurrentIndex(0)
        self._right_scroll.show()
        self._commit_button.show()
        self._summary.show()
        self._ticks_changed(first=not self._started, immediate=True)
        self._focus_first_row()

    def _on_check_again(self):
        """Check again: read what waits once more; the ticks stay by part and the user's message stays."""
        if self._closing or self._host.is_committing():
            return
        self._panel.begin_reprobe()
        self._load()

    def _on_identity_requested(self):
        """Git Name and Email... of the no_identity strip: the window opens over this one; closing it checks again."""
        if self._closing or self._host.is_committing():
            return
        if self._identity_dialog is not None:
            self._identity_dialog.raise_()
            self._identity_dialog.activateWindow()
            return
        self._identity_dialog = open_identity_window(
            self._root, self, core=self._identity_core, show_guide=self._show_guide,
            on_log=lambda issues: self.issues_logged.emit(issues), on_closed=self._on_identity_closed,
        )

    def _on_identity_closed(self):
        """The Git Name and Email window closed: read Custom again, so a commit that could not be signed can go on."""
        if self._identity_dialog is None:
            return  # this window is closing and rejected it
        self._identity_dialog = None
        self._on_check_again()

    # -- the tree -----------------------------------------------------------------------------------

    def _fill_tree(self):
        tree = self._tree
        self._updating = True
        try:
            tree.clear()
            self._items = {}
            self._other_item = None
            self._reason_items = {}
            self._reason_texts = {}
            self._file_rows = []
            changes = self._changes
            if changes is None:
                self._count_label.setText(parts_text(0))
                self._all_rels = frozenset()
                self._static_ties = ""
                self._show_tie_note()
                return
            mono = _mono()
            muted = QBrush(QColor(theme.MUTED))
            users: dict[str, list] = {}  # every file by letter-case-folded path -> the parts that list it, in part order
            for part in changes.parts:
                for file in part.files:
                    users.setdefault(file.rel.casefold(), []).append(part)
            for part in changes.parts:
                name, library = sanitize_line(part.name), sanitize_line(part.library)
                item = QTreeWidgetItem([name, library, _STATUS_TEXT[part.status]])
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setCheckState(0, Qt.CheckState.Checked if self._ticks.get(part.key, True) else Qt.CheckState.Unchecked)
                item.setData(0, Qt.ItemDataRole.UserRole, part.key)
                item.setToolTip(0, plain_tip(name))
                item.setToolTip(1, plain_tip(library))
                item.setToolTip(2, _STATUS_TEXT[part.status])
                item.setForeground(1, muted)
                tree.addTopLevelItem(item)
                for file in part.files:
                    shared = [sanitize_line(user.name) for user in users[file.rel.casefold()] if user.key != part.key]
                    note = f"(shared with {', '.join(shared)})" if shared else ""
                    child = QTreeWidgetItem([file.display, "", _STATUS_TEXT[file.status]])
                    child.setFont(0, mono)
                    child.setToolTip(0, plain_tip(file.display))
                    child.setData(0, _FILE_ROLE, file.rel)
                    child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    item.addChild(child)
                    self._file_rows.append((child, file.display, note))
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
                    child.setToolTip(0, plain_tip(file.display))
                    child.setData(0, _FILE_ROLE, file.rel)
                    child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    other.addChild(child)
                    self._file_rows.append((child, file.display, ""))
                self._other_item = other
            self._all_rels = frozenset(
                [file.rel.casefold() for part in changes.parts for file in part.files]
                + [file.rel.casefold() for file in changes.other_files]
            )
            self._count_label.setText(parts_text(changes.count))
            notes = [changes.tie_note(group_key) for group_key in (sorted(group)[0] for group in changes.ties())]
            self._static_ties = "\n".join(notes)
            self._show_tie_note()
        finally:
            self._updating = False
        self._refresh_rows()
        self._apply_item_locks()

    def _show_tie_note(self, live: str = ""):
        """The line under the tree about shared library files: the live note of the last click, else the standing one."""
        text = live or self._static_ties
        self._tie_label.setText(text)
        self._tie_label.setVisible(bool(text))

    def _focus_first_row(self):
        if self._tree.topLevelItemCount() and self._tree.currentItem() is None:
            self._tree.setCurrentItem(self._tree.topLevelItem(0))

    def _on_item_changed(self, item: QTreeWidgetItem, column: int):
        if self._updating or column != 0 or self._changes is None or self._locked:
            return
        key = item.data(0, Qt.ItemDataRole.UserRole)
        ticked = item.checkState(0) == Qt.CheckState.Checked
        live = ""
        if key == _OTHER:
            self._other = ticked
        elif key in self._ticks:
            others = self._changes.tied_with(key)
            self._set_part_tick(key, ticked)
            if others:
                live = linked_toggle_note(
                    self._part_by_key[key].name, [self._part_by_key[member].name for member in others], ticked
                )
        else:
            return
        self._show_tie_note(live)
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
        self._show_tie_note()
        self._ticks_changed()

    def _tree_menu(self) -> QMenu:
        """The right-click menu: Expand All and Collapse All, nothing else."""
        menu = QMenu(self._tree)
        menu.addAction("Expand All", self._tree.expandAll)
        menu.addAction("Collapse All", self._tree.collapseAll)
        return menu

    def _on_tree_menu(self, position):
        self._tree_menu().exec(self._tree.viewport().mapToGlobal(position))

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
        self._write_again.setEnabled(not locked)

    def _sync_lock(self):
        """The ticks are locked while Git works and in the states no tick can change; else they are live."""
        self._set_locked(self._host.is_committing() or self._panel.state() in _LOCKED_STATES)

    # -- why a row is blocked ---------------------------------------------------------------------------

    def _visible_reasons(self) -> tuple[dict[PartKey, tuple[str, ...]], frozenset[PartKey]]:
        """The gate's sentences by row, for the rows that are ticked now (a row unticked since the probe shows none)."""
        changes, gate = self._changes, self._gate
        if changes is None or gate is None:
            return {}, frozenset()
        ticked = self._ticked_keys()
        other_shown = self._other_item is None or self._other_ticked()
        rows = {
            key: lines for key, lines in reason_rows(changes, gate).items()
            if key in ticked or (key == OTHER and other_shown)
        }
        return rows, not_checked(changes, gate) & ticked

    def _refresh_rows(self):
        """Status, colour, icon and reason rows of every row, from the newest gate and the ticks as they are now."""
        rows, unchecked = self._visible_reasons()
        amber = QBrush(QColor(theme.AMBER))
        muted = QBrush(QColor(theme.MUTED))
        self._updating = True
        try:
            for key, item in self._items.items():
                part = self._part_by_key[key]
                reasons = rows.get(key, ())
                failing = bool(reasons) or key in unchecked
                status = _STATUS_TEXT[part.status]
                if key in unchecked:
                    status += f" · {NOT_CHECKED_TEXT}"
                elif reasons:
                    status += f" · {plural(len(reasons), 'rule')}"
                item.setText(2, status)
                item.setToolTip(2, status)
                item.setIcon(2, self._warn_icon if failing else QIcon())
                for column in range(3):
                    if failing:
                        item.setForeground(column, amber)
                    elif column == 1:
                        item.setForeground(column, muted)
                    else:
                        item.setData(column, Qt.ItemDataRole.ForegroundRole, None)
                self._set_reasons(item, key, reasons, amber)
            if self._other_item is not None:
                reasons = rows.get(OTHER, ())
                item = self._other_item
                item.setIcon(2, self._warn_icon if reasons else QIcon())
                for column in range(3):
                    if reasons:
                        item.setForeground(column, amber)
                    else:
                        item.setData(column, Qt.ItemDataRole.ForegroundRole, None)
                self._set_reasons(item, OTHER, reasons, amber)
            for child, display, note in self._file_rows:
                marked = display in self._stale
                suffix = "  ".join(part for part in (note, f"({CHANGED_MARK})" if marked else "") if part)
                shown = f"{'⚠ ' if marked else ''}{display}" + (f"  {suffix}" if suffix else "")
                if child.text(0) != shown:
                    child.setText(0, shown)
                    child.setData(0, _SUFFIX_ROLE, suffix)
                    if marked:
                        child.setForeground(0, amber)
                        child.setToolTip(0, plain_tip(f"{display} changed after this window read it. Click Check again."))
                    else:
                        child.setData(0, Qt.ItemDataRole.ForegroundRole, None)
                        child.setToolTip(0, plain_tip(shown))
        finally:
            self._updating = False

    def _set_reasons(self, item: QTreeWidgetItem, key: PartKey, reasons: tuple[str, ...], amber: QBrush):
        """Put one amber reason row per sentence before the file rows; nothing changes when the sentences are the same."""
        if self._reason_texts.get(key, ()) == reasons:
            return
        for old in self._reason_items.pop(key, []):
            item.removeChild(old)
        made = []
        for index, text in enumerate(reasons):
            line = sanitize_line(text)
            child = QTreeWidgetItem([f"⚠ {line}", "", ""])
            child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            child.setForeground(0, amber)
            child.setToolTip(0, plain_tip(line))
            child.setData(0, _REASON_ROLE, text)
            item.insertChild(index, child)
            made.append(child)
        self._reason_items[key] = made
        self._reason_texts[key] = reasons
        if reasons:
            item.setExpanded(True)  # a row with a problem opens: the reason is never hidden

    def _strip_extra(self, probe: CommitProbe) -> str:
        """The window's sentence after a refusal in the strip, and the sentences that no row can carry."""
        gate = probe.gate
        if probe.state != "gated" or gate is None or not gate.refused:
            return ""
        rows, _ = self._visible_reasons()
        tickable = len([key for key in rows if key != OTHER]) + (1 if OTHER in rows and self._other_item is not None else 0)
        lines = list(rows.get(OTHER, ())) if self._other_item is None else []
        advice = "" if not tickable else UNTICK_ONE if tickable == 1 else UNTICK_MANY
        if lines:
            return advice + "\n" + "\n".join(sanitize_line(line) for line in lines)
        return advice

    # -- the plan and the message ---------------------------------------------------------------------

    def _ticked_keys(self) -> set[PartKey]:
        return {key for key, ticked in self._ticks.items() if ticked}

    def _other_ticked(self) -> bool:
        return self._other and self._changes is not None and bool(self._changes.other_files)

    def _ticks_changed(self, *, first: bool = False, immediate: bool = False):
        """The ticks decide the plan, the message, the summary and the rows at once; the new plan is probed after a quiet
        moment (at once when immediate), and only that probe can enable Commit."""
        changes = self._changes
        if changes is None:
            return
        keys, other = self._ticked_keys(), self._other_ticked()
        plan = self._core.pending_commit_plan(changes, keys, other)
        message = self._core.pending_message(changes, keys, other)
        self._remember_plan(plan, keys, other)
        self._refresh_summary(plan)
        self._refresh_rows()
        if first and plan is not None and not self._started:
            self._started = True
            self._host.start(plan)
            self._sync_lock()
            return
        if self._fresh_message:
            self._fresh_message = False
            self._panel.set_message_text(message, reset_typed=True)
            self._write_again.hide()
        elif not self._panel.message_typed():
            self._panel.set_message_text(message)
        self._probe_timer.stop()
        if immediate or plan is None:
            self._host.replace_plan(plan, keep_outcome=self._outcome_kept)
        elif self._host.begin_plan(plan, keep_outcome=self._outcome_kept):
            self._probe_timer.start()
        self._sync_lock()

    def _launch_probe(self):
        """The ticks have been quiet: probe the plan the host is showing."""
        if not self._closing:
            self._host.launch_probe()

    def _remember_plan(self, plan: CommitPlan | None, keys: set[PartKey], other: bool):
        self._plan_notes = {}
        if plan is None or self._changes is None:
            return
        shown = [part.name for part in self._changes.parts if part.key in keys]
        self._plan_notes[id(plan)] = (shown, other, len(plan.files))

    def _refresh_summary(self, plan: CommitPlan | None):
        if self._changes is None:
            self._summary.setText("")
            self._other_label.hide()
            return
        parts = sum(1 for ticked in self._ticks.values() if ticked)
        files = len(plan.files) if plan is not None else 0
        self._summary.setText(summary_text(parts, files, self._other_ticked()))
        left = len(self._all_rels - {file.rel.casefold() for file in plan.files}) if plan is not None else len(self._all_rels)
        text = "" if left == 0 else OTHER_CHANGE_ONE if left == 1 else OTHER_CHANGES.format(count=left)
        self._other_label.setText(text)
        self._other_label.setVisible(bool(text))

    def _on_message_edited(self):
        """The user typed over the message: a tick no longer rewrites it, and the way back is on show."""
        self._write_again.setVisible(True)

    def _on_write_again(self):
        """Replace the message with the one built from the ticked parts."""
        if self._changes is None:
            return
        text = self._core.pending_message(self._changes, self._ticked_keys(), self._other_ticked())
        self._panel.set_message_text(text, reset_typed=True)
        self._write_again.hide()

    def _run_commit_noted(self, plan: CommitPlan, message: str, bump_parent: bool, **kwargs):
        """The real commit, then one info line that names what was committed (runs on the worker)."""
        outcome = self._core.run_commit(plan, message, bump_parent, **kwargs)
        note = self._plan_notes.get(id(plan))
        if note is None or not outcome.committed or outcome.parent_only:
            return outcome
        line = Issue(Severity.INFO, "commit.pending_done", committed_line(note[0], note[1], note[2]))
        issues = list(outcome.issues)
        at = next((i + 1 for i, issue in enumerate(issues) if issue.severity is Severity.SUCCESS), min(1, len(issues)))
        issues.insert(at, line)
        return dataclasses.replace(outcome, issues=tuple(issues))

    # -- host hooks -----------------------------------------------------------------------------------

    def _on_probe_applied(self, probe: CommitProbe):
        judged = probe.state in ("ready", "gated")
        self._gate = probe.gate if judged else None
        self._stale = frozenset(probe.stale) if judged else frozenset()
        self._sync_lock()
        self._refresh_rows()
        self._panel.set_strip_extra(self._strip_extra(probe))
        notes = old_failure_notes(self._gate) if self._gate is not None else []
        self._old_label.setText("\n".join(notes))
        self._old_label.setVisible(bool(notes))

    def _is_on_screen(self, plan: CommitPlan, message: str) -> bool:
        """The last look at the press of Commit: the plan holds the files of the ticked rows and the message names them.

        The boxes of the tree are read again, whatever the window noted before. When something differs nothing is
        committed: the plan is built from the boxes, judged again, and the user presses Commit once more.
        """
        changes = self._changes
        if changes is None:
            return False
        checked = Qt.CheckState.Checked
        keys = {key for key, item in self._items.items() if item.checkState(0) == checked}
        other = self._other_item is not None and self._other_item.checkState(0) == checked
        wanted = self._core.pending_commit_plan(changes, keys, other)
        proposed = self._core.pending_message(changes, keys, other)
        same_message = self._panel.message_typed() or message.split() == proposed.split()
        if wanted is not None and wanted.files == plan.files and same_message:
            return True
        self._ticks = {key: key in keys for key in self._ticks}
        if self._other_item is not None:
            self._other = other
        issue = Issue(Severity.WARNING, "commit.ticks_changed", TICKS_CHANGED)
        self.issues_logged.emit([issue])
        self._outcome_kept = False
        self._panel.show_outcome(CommitOutcome(issues=(issue,)))  # stays on show through the new check
        self._ticks_changed(immediate=True)
        return False

    def _on_commit_requested(self, message: str, bump_parent: bool):
        """The host started the commit: the ticks stay as they are until it ends."""
        if self._host.is_committing():
            self._sync_lock()
            self._committing_note.show()

    def _on_git_step_ended(self):
        """Switch to main or a commit ended, well or not: the ticks are live again, and a read that came too early is made again."""
        self._sync_lock()
        switched = self._changes is not None and self._changes.no_branch and self._panel.state() != "offer_switch"
        if self._read_late or switched:
            self._load()

    def _on_commit_finished(self, outcome):
        """A commit ended: what it committed leaves the tree, the rest stays ticked as it was."""
        self._committing_note.hide()
        if self._panel.committed():
            self._sync_lock()
            self._outcome_kept = True
            self._fresh_message = True
            self.committed.emit(outcome)
            self._load()
        else:
            self._outcome_kept = False
            self._on_git_step_ended()

    # -- the file views ---------------------------------------------------------------------------------

    def _on_item_activated(self, item: QTreeWidgetItem, column: int = 0):
        """Enter or a double click on a file row opens what changed in it (last commit against now)."""
        rel = item.data(0, _FILE_ROLE)
        if rel is not None and self._changes is not None and not self._closing:
            self._open_file(rel)

    def _open_file(self, rel: str):
        changes = self._changes
        plan = self._core.pending_commit_plan(changes, {part.key for part in changes.parts}, True)  # every waiting file
        if plan is None:
            return
        core = self._core
        self._run_content(lambda cp=plan, r=rel: core.pending_diff(cp, r))

    def _run_content(self, build: Callable[[], ContentText]):
        """Build a ContentText on a worker (reading and diffing never run on the GUI thread), then show it."""
        session = self._content_session
        worker = self._spawn(lambda progress: build())
        worker.result.connect(lambda content, w=worker: self._on_content_ready(session, content))
        worker.failed.connect(lambda text, w=worker: self._on_content_failed(session, text))
        worker.start()

    def _on_content_ready(self, session: int, content: ContentText):
        if not self._closing and session == self._content_session:
            self._show_content(content)

    def _on_content_failed(self, session: int, text: str):
        if self._closing or session != self._content_session:
            return
        issue, content = failed_view(text)
        self.issues_logged.emit([issue])
        self._show_content(content)

    def _show_content(self, content: ContentText):
        view = ContentViewDialog(content, parent=self)
        self._content_views.append(view)
        view.finished.connect(lambda _result=0, v=view: self._on_view_closed(v))
        view.open()

    def _on_view_closed(self, view: ContentViewDialog):
        if view in self._content_views:
            self._content_views.remove(view)
        view.deleteLater()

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
        identity, self._identity_dialog = self._identity_dialog, None  # its closing must not read Custom again
        if identity is not None:
            identity.reject()
        self._host.shutdown()
        self._probe_timer.stop()
        self._content_session += 1  # a file view still being built is dropped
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
