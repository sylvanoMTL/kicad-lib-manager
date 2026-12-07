"""The History window: what each commit of Custom held, read-only (Phase 22, GIT-04).

Git > History... lists the newest 500 commits of Custom, newest first as Git lists them, with the date, the first line
of the message and the 7-character id, and shows the whole message and the files of the selected commit. The newest
commit is selected when the window opens, so the question "which parts did my last commit hold?" is answered at once.
The window holds no control that changes anything: no checkout, revert, reset or copy, and no context menu.

Both Git reads (the list, and the files of the selected commit) run off the GUI thread on a daemon task, so the window
opens at once on a new collection with no commit yet and on a history of thousands of commits (only 500 are read). A
commit's message, author name and file names come from Git and can hold anything: every one of them is shown as plain
text, in widgets that never read markup, and in tooltips that are escaped (a tooltip that starts with a tag would be
drawn as rich text by Qt).
"""

import html
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QResizeEvent, QTextOption
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem, QTextEdit, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from .. import gitops
from ..collection import OWN_DIR
from ..models import Issue, Severity
from . import theme
from .background import BackgroundTask, run_in_background
from .import_result import ElidedLabel, _heading

WINDOW_TITLE = "History"
WINDOW_CAPTION = "History - KiCad Library Manager"
HELP_TOPIC = "git"
HELP_TEXT = "Help"
_HELP_TIP = "Open the User Guide on the Git page (F1). This window stays open."
CLOSE_TEXT = "Close"
HEADING_TEXT = "History of Custom"
BRANCH_TEXT = "Commits on branch {branch}"
BRANCH_EMPTY_TEXT = "Commits on branch {branch} (no commits yet)"
NO_BRANCH_TEXT = "Custom is not on a branch"
LOADING_TEXT = "Reading the history of Custom..."
EMPTY_HEADING = "No commits yet."
EMPTY_HINT = "Commit your parts with Git > Commit Changes... and they show up here."
CAP_NOTE = "Showing the newest {count} commits."
UNREADABLE = (
    "The history of Custom could not be read: {reason}. "
    "Close this window, make sure no other program is using Custom, then open History... again."
)
FILES_UNREADABLE = "The files of this commit could not be read. Close this window, then open History... again."
FILES_LOADING = "Reading the files of this commit..."
FILES_HEADING = "Files changed ({count})"
NO_FILES_TEXT = "This commit changed no files."
MORE_FILES = "and {count} more"
GLYPH_ERROR = "✖ "
DATE_COLUMN = "Date"
MESSAGE_COLUMN = "Message"
COMMIT_COLUMN = "Commit"
UNKNOWN_DATE = "unknown date"
LIST_NAME = "Commits"
FILES_NAME = "Files of the selected commit"
COMMIT_LIMIT = 500  # the newest commits read
FILE_LIMIT = 200  # the files of one commit shown
MAX_FILE_ROWS = 6  # more rows than this scroll inside the files list
BODY_LINES = 6  # more lines of message than this scroll inside the message
TITLE_LINES = 3
WINDOW_SIZE = (900, 560)
MINIMUM_SIZE = (720, 440)
DATE_WIDTH = 140
COMMIT_WIDTH = 80
STATUS_WIDTH = 80
MIN_PANE = 110  # the least height of the list and of the detail
LIST_MAX = 220  # the most height the list is given when the window opens
SHORT_ID = 7
_FILES_QUIET_MS = 50  # a selection that moves on within this time never starts a read of its own
_REASON_CHARS = 300  # a reason from Git is cut to this many characters in the one row that shows it
_PATH_PREFIX = OWN_DIR + "/"  # Git reports paths from inside Custom; the Commit Changes window names them the same way
# control characters, and the marks that turn text around (a name that reads backwards is a way to hide what it is)
_CONTROL_RE = re.compile("[\x00-\x1f\x7f-\x9f‪-‮⁦-⁩]")
_BODY_CONTROL_RE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f‪-‮⁦-⁩]")  # a tab and line breaks stay in a message


def one_line(text: str) -> str:
    """text as one line of plain text: control characters and direction marks become spaces, the ends are trimmed."""
    return _CONTROL_RE.sub(" ", text).strip()


def plain_tip(text: str) -> str:
    """A tooltip that shows text exactly as typed: Qt draws a tooltip that looks like markup as rich text, so it is escaped."""
    return f"<p>{html.escape(text)}</p>"


def time_text(seconds: int) -> str:
    """`YYYY-MM-DD HH:MM` in local time; a commit time that is not a date gives UNKNOWN_DATE."""
    try:
        return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return UNKNOWN_DATE


def short_id(sha: str) -> str:
    return sha[:SHORT_ID]


def elide_path(metrics: QFontMetrics, path: str, width: int) -> str:
    """path fitted into width pixels, the file name kept whole when there is room: `Custom/Sy.../Atomic_Amplifier.kicad_sym`.

    The folders in front give way first (elided in the middle); only a file name that is too long for the row on its
    own is elided itself, in the middle. The whole path is the tooltip.
    """
    if width <= 0 or metrics.horizontalAdvance(path) <= width:
        return path
    head, slash, name = path.rpartition("/")
    if slash:
        room = width - metrics.horizontalAdvance(name) - metrics.horizontalAdvance("/")
        if room >= metrics.horizontalAdvance("Cu…"):
            return metrics.elidedText(head, Qt.TextElideMode.ElideMiddle, room) + "/" + name
    return metrics.elidedText(name or path, Qt.TextElideMode.ElideMiddle, width)


@dataclass(frozen=True)
class HistoryRead:
    """What the first read brings: the branch Custom is on (None when it is on none), the newest commits and whether older ones exist."""

    branch: str | None
    entries: list
    more: bool


@dataclass(frozen=True)
class HistoryCore:
    """The Git functions the window calls; tests replace single fields with fakes (no git in a window test)."""

    find_git: Callable = gitops.find_git
    commit_log: Callable = gitops.commit_log
    commit_file_changes: Callable = gitops.commit_file_changes
    current_branch: Callable = gitops.current_branch


def _muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    label.setStyleSheet(f"color: {theme.MUTED};")
    return label


def _mono_font() -> QFont:
    font = QFont(theme.MONO_FAMILY)
    font.setPointSize(theme.MONO_PT)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


class _WrappedText(QTextEdit):
    """Read-only plain text that wraps (anywhere, so a long unbroken word never runs out of the window) and is as tall as it is,
    up to a number of lines, then scrolls. It never reads markup: setPlainText only."""

    def __init__(self, max_lines: int, *, font: QFont | None = None, parent=None):
        super().__init__(parent)
        self._max_lines = max_lines
        self._fitting = False
        self.setReadOnly(True)
        self.setAcceptRichText(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("background: transparent;")
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setTabChangesFocus(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.document().setDocumentMargin(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        if font is not None:
            self.setFont(font)
        self._fit()

    def set_text(self, text: str):
        self.setPlainText(text)
        self._fit()

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.height())

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        if self._fitting:
            return
        self._fitting = True
        try:
            document = self.document()
            width = self.viewport().width()
            if width > 0:
                document.setTextWidth(width)
            lines = QFontMetrics(self.font()).lineSpacing()
            content = math.ceil(document.size().height())
            height = min(max(content, lines), lines * self._max_lines)
            if self.height() != height:
                self.setFixedHeight(height)
        finally:
            self._fitting = False


class _MetaLine(QWidget):
    """`{date} · {author} · {id}` in muted text on one line: the author is elided in the middle when the line is too long,
    the id is drawn in Consolas after it, and nothing is read as markup (the line is painted, never a rich-text label)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._date = ""
        self._author = ""
        self._sha = ""
        self._mono = _mono_font()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

    def set_parts(self, date: str, author: str, sha: str):
        self._date, self._author, self._sha = date, author, sha
        whole = " · ".join(part for part in (date, author, sha) if part)
        self.setToolTip(plain_tip(whole))
        self.update()

    def full_text(self) -> str:
        return " · ".join(part for part in (self._date, self._author, self._sha) if part)

    def shown_author(self) -> str:
        """The author as drawn at the current width (elided in the middle), or an empty text when there is no room."""
        if not self._author:
            return ""
        metrics = self.fontMetrics()
        room = (
            self.width() - metrics.horizontalAdvance(self._date + " · ") - metrics.horizontalAdvance(" · ")
            - QFontMetrics(self._mono).horizontalAdvance(self._sha)
        )
        if room < metrics.horizontalAdvance("…"):
            return ""
        return metrics.elidedText(self._author, Qt.TextElideMode.ElideMiddle, room)

    def sizeHint(self) -> QSize:
        return QSize(0, max(self.fontMetrics().height(), QFontMetrics(self._mono).height()) + 2)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QColor(theme.MUTED))
        metrics = self.fontMetrics()
        flags = int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        author = self.shown_author()
        lead = self._date + (" · " + author if author else "") + (" · " if self._sha and (self._date or author) else "")
        painter.drawText(self.rect(), flags, lead)
        painter.setFont(self._mono)
        painter.drawText(self.rect().adjusted(metrics.horizontalAdvance(lead), 0, 0, 0), flags, self._sha)
        painter.end()


class _PathDelegate(QStyledItemDelegate):
    """Draws the path of a file row in Consolas, fitted to the cell with the file name kept whole (see elide_path)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._font = _mono_font()

    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        if index.column() != 1:
            return
        option.font = self._font
        full = index.data(Qt.ItemDataRole.UserRole)  # the whole path of a file row; None for the `and n more` row
        if full is not None:
            option.text = elide_path(QFontMetrics(self._font), full, option.rect.width() - 14)
        option.textElideMode = Qt.TextElideMode.ElideNone

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(size.height(), QFontMetrics(self._font).height() + 6))


class _CommitList(QTreeWidget):
    """The flat list of commits. It reads no markup (its items are plain text) and offers no context menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setAccessibleName(LIST_NAME)
        self.setColumnCount(3)
        self.setHeaderLabels([DATE_COLUMN, MESSAGE_COLUMN, COMMIT_COLUMN])
        header = self.header()
        header.setSectionsClickable(False)  # a click on a heading does nothing
        header.setSectionsMovable(False)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(0, DATE_WIDTH)
        self.setColumnWidth(2, COMMIT_WIDTH)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


class HistoryDialog(QDialog):
    """Window-modal History window (over the window that opened it).

    issues_logged(list[Issue]) carries the one sentence of a failed read for the log; the window's own row is the one
    surface of that failure, so no dialog opens.
    """

    issues_logged = Signal(list)

    def __init__(
        self,
        root: Path,
        *,
        core: HistoryCore | None = None,
        show_guide: Callable[[str], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._custom = Path(root) / OWN_DIR
        self._core = core or HistoryCore()
        self._show_guide = show_guide
        self._help_dialog = None
        self._read_task: BackgroundTask | None = None
        self._files_task: BackgroundTask | None = None
        self._files_gen = 0
        self._files_for = ""  # the id the files list belongs to
        self._files_cache: dict[str, list | None] = {}
        self._entries: dict[str, gitops.LogEntry] = {}
        self._closing = False
        self._read: HistoryRead | None = None
        self._files_timer = QTimer(self)
        self._files_timer.setSingleShot(True)
        self._files_timer.setInterval(_FILES_QUIET_MS)
        self._files_timer.timeout.connect(self._start_files_read)
        self.setWindowTitle(WINDOW_CAPTION)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumSize(*MINIMUM_SIZE)
        self._build_ui()
        self.resize(*WINDOW_SIZE)
        self._load()

    # -- layout ----------------------------------------------------------------------------------------

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        head = QHBoxLayout()
        head.setSpacing(theme.SP_MD)
        head.addWidget(_heading(HEADING_TEXT), 0, Qt.AlignmentFlag.AlignVCenter)
        self._branch_line = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle)
        self._branch_line.setStyleSheet(f"color: {theme.MUTED};")
        head.addWidget(self._branch_line, 1, Qt.AlignmentFlag.AlignVCenter)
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

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_loading_page())
        self._stack.addWidget(self._build_list_page())
        self._stack.addWidget(self._build_empty_page())
        self._stack.addWidget(self._build_unreadable_page())
        outer.addWidget(self._stack, 1)

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        bar.addStretch(1)
        self._close_button = QPushButton(CLOSE_TEXT)
        self._close_button.setAutoDefault(True)
        self._close_button.setDefault(True)  # the one button, and the answer of Esc and the close box
        self._close_button.setMinimumHeight(28)
        self._close_button.clicked.connect(self.reject)
        bar.addWidget(self._close_button)
        outer.addLayout(bar)

        QWidget.setTabOrder(self._tree, self._files)
        QWidget.setTabOrder(self._files, self._help_button)
        QWidget.setTabOrder(self._help_button, self._close_button)

    def _build_loading_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        self._loading = _muted(LOADING_TEXT)
        self._loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._loading)
        layout.addStretch(1)
        return page

    def _build_empty_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(theme.SP_SM)
        layout.addStretch(1)
        heading = _heading(EMPTY_HEADING)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(heading)
        hint = _muted(EMPTY_HINT)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_unreadable_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self._unreadable = QLabel()
        self._unreadable.setTextFormat(Qt.TextFormat.PlainText)
        self._unreadable.setWordWrap(True)
        self._unreadable.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._unreadable.setStyleSheet(f"color: {theme.ERROR};")
        layout.addWidget(self._unreadable, 0, Qt.AlignmentFlag.AlignTop)
        layout.addStretch(1)
        return page

    def _build_list_page(self) -> QWidget:
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setChildrenCollapsible(False)

        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(theme.SP_XS)
        self._tree = _CommitList()
        self._tree.currentItemChanged.connect(self._on_current_changed)
        top_layout.addWidget(self._tree, 1)
        self._cap_note = _muted()
        self._cap_note.hide()
        top_layout.addWidget(self._cap_note)
        top.setMinimumHeight(MIN_PANE)
        self._splitter.addWidget(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(MIN_PANE)
        self._detail = QFrame()
        self._detail.setObjectName("historyDetail")
        self._detail.setStyleSheet(
            f"QFrame#historyDetail {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; }}"
        )
        detail = QVBoxLayout(self._detail)
        detail.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        detail.setSpacing(theme.SP_SM)

        heading_font = QFont(self.font())
        heading_font.setBold(True)
        heading_font.setPointSize(theme.HEADING_PT)
        self._d_title = _WrappedText(TITLE_LINES, font=heading_font)
        detail.addWidget(self._d_title)
        self._d_meta = _MetaLine()
        detail.addWidget(self._d_meta)
        self._d_body = _WrappedText(BODY_LINES)
        detail.addWidget(self._d_body)
        self._d_files_heading = QLabel()
        self._d_files_heading.setTextFormat(Qt.TextFormat.PlainText)
        detail.addWidget(self._d_files_heading)
        self._files_note = QLabel()
        self._files_note.setTextFormat(Qt.TextFormat.PlainText)
        self._files_note.setWordWrap(True)
        self._files_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._files_note.hide()
        detail.addWidget(self._files_note)
        self._files = QTreeWidget()
        self._files.setAccessibleName(FILES_NAME)
        self._files.setHeaderHidden(True)
        self._files.setRootIsDecorated(False)
        self._files.setIndentation(0)
        self._files.setUniformRowHeights(True)
        self._files.setColumnCount(2)
        self._files.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._files.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._files.setItemDelegateForColumn(1, _PathDelegate(self._files))
        self._files.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._files.header().setStretchLastSection(True)
        self._files.setColumnWidth(0, STATUS_WIDTH)
        self._files.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        detail.addWidget(self._files)
        detail.addStretch(1)
        scroll.setWidget(self._detail)
        self._splitter.addWidget(scroll)
        self._splitter.setStretchFactor(0, 3)
        self._splitter.setStretchFactor(1, 2)
        self._splitter.setSizes([230, 270])
        self._detail_scroll = scroll
        return self._splitter

    # -- reading the list ------------------------------------------------------------------------------------

    def _spawn(self, work: Callable, on_result: Callable, on_failed: Callable, name: str) -> BackgroundTask:
        return run_in_background(work, on_result, on_failed, name=name)

    def _context(self):
        found = self._core.find_git(self._custom)
        if isinstance(found, Issue):
            return found
        return gitops.GitContext(found) if not isinstance(found, gitops.GitContext) else found

    def _load(self):
        """Read the newest commits off the GUI thread; the window is already open and says so."""
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            log = core.commit_log(ctx, custom, COMMIT_LIMIT)
            if isinstance(log, Issue):
                return log
            entries, more = log
            return HistoryRead(core.current_branch(ctx, custom), list(entries), bool(more))

        self._read_task = self._spawn(work, self._on_read_done, self._on_read_failed, "git-history-read")

    def _on_read_done(self, result):
        if not isValid(self):
            return
        self._read_task = None
        if self._closing:
            return
        if isinstance(result, Issue):
            self._show_unreadable(result.text)
            return
        self._read = result
        self._show_branch(result)
        if not result.entries:
            self._stack.setCurrentIndex(2)
            return
        self._fill_list(result)
        self._stack.setCurrentIndex(1)
        self._fit_splitter(len(result.entries))
        self._tree.setCurrentItem(self._tree.topLevelItem(0))  # the newest commit, so its files are read at once
        self._tree.setFocus()

    def _on_read_failed(self, text: str):
        if not isValid(self):
            return
        self._read_task = None
        if not self._closing:
            self._show_unreadable(text)

    def _fit_splitter(self, count: int):
        """A short history gets a short list, so the detail below it (the files) gets the room; a long one gets at most
        LIST_MAX pixels and scrolls. The user can still drag the bar."""
        row = max(self._tree.sizeHintForRow(0), 20)
        wanted = self._tree.header().height() + row * count + 2 * self._tree.frameWidth() + 8
        top = max(MIN_PANE, min(LIST_MAX, wanted))
        total = self._splitter.height()
        if total < 2 * MIN_PANE:  # not laid out yet: the contract's window height less the header, the bar and the margins
            total = WINDOW_SIZE[1] - 130
        self._splitter.setSizes([top, max(total - top, MIN_PANE)])

    def _show_branch(self, read: HistoryRead):
        if read.branch is None:
            text = NO_BRANCH_TEXT
        elif read.entries:
            text = BRANCH_TEXT.format(branch=one_line(read.branch))
        else:
            text = BRANCH_EMPTY_TEXT.format(branch=one_line(read.branch))
        self._branch_line.set_full_text(text)
        self._branch_line.setToolTip(plain_tip(text))

    def _show_unreadable(self, reason: str):
        """Git could not be asked: this row is the one surface (no dialog) and the log keeps the same sentence."""
        cut = one_line(reason)
        if len(cut) > _REASON_CHARS:
            cut = cut[: _REASON_CHARS - 3] + "..."
        sentence = UNREADABLE.format(reason=cut)
        self._unreadable.setText(GLYPH_ERROR + sentence)
        self._unreadable.setToolTip(plain_tip(sentence))
        self._branch_line.set_full_text("")
        self._stack.setCurrentIndex(3)
        self.issues_logged.emit([Issue(Severity.ERROR, "history.read_failed", sentence)])

    def _fill_list(self, read: HistoryRead):
        self._tree.blockSignals(True)
        self._tree.clear()
        self._entries = {}
        mono = _mono_font()
        for entry in read.entries:
            self._entries[entry.sha] = entry
            subject = one_line(entry.subject)
            item = QTreeWidgetItem([time_text(entry.time), subject, short_id(entry.sha)])
            item.setData(0, Qt.ItemDataRole.UserRole, entry.sha)
            item.setToolTip(1, plain_tip(subject))
            item.setFont(2, mono)
            self._tree.addTopLevelItem(item)
        self._tree.blockSignals(False)
        if read.more:
            self._cap_note.setText(CAP_NOTE.format(count=COMMIT_LIMIT))
        self._cap_note.setVisible(read.more)

    # -- the selected commit -----------------------------------------------------------------------------------

    def _on_current_changed(self, current, _previous):
        if current is None:
            return
        entry = self._entries.get(current.data(0, Qt.ItemDataRole.UserRole))
        if entry is None:
            return
        self._show_commit(entry)

    def _show_commit(self, entry: gitops.LogEntry):
        subject = one_line(entry.subject)
        self._d_title.set_text(subject)
        self._d_title.setToolTip(plain_tip(subject))
        self._d_meta.set_parts(time_text(entry.time), one_line(entry.author), short_id(entry.sha))
        body = _BODY_CONTROL_RE.sub(" ", entry.body).strip("\r\n")
        self._d_body.set_text(body)
        self._d_body.setVisible(bool(body.strip()))
        self._files_gen += 1  # an answer for an older selection is dropped
        if self._files_task is not None:
            self._files_task.cancel()
            self._files_task = None
        self._files_timer.stop()
        self._files_for = entry.sha
        if entry.sha in self._files_cache:
            self._show_files(self._files_cache[entry.sha])
            return
        self._show_files_loading()
        self._files_timer.start()  # a held arrow key reads only where it stops

    def _show_files_loading(self):
        self._files.clear()
        self._files.hide()
        self._d_files_heading.setText("")
        self._files_note.setStyleSheet(f"color: {theme.MUTED};")
        self._files_note.setText(FILES_LOADING)
        self._files_note.show()

    def _start_files_read(self):
        sha = self._files_for
        if not sha or self._closing:
            return
        core, custom = self._core, self._custom
        gen = self._files_gen

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return None
            return core.commit_file_changes(ctx, custom, sha)

        self._files_task = self._spawn(
            work,
            lambda result: self._on_files_done(gen, sha, result),
            lambda _text: self._on_files_done(gen, sha, None),
            "git-history-files",
        )

    def _on_files_done(self, gen: int, sha: str, result):
        if not isValid(self):
            return
        if gen != self._files_gen or self._closing:
            return  # the selection moved on
        self._files_task = None
        if len(self._files_cache) >= 64:
            self._files_cache.pop(next(iter(self._files_cache)))
        failed = result is None
        self._files_cache[sha] = None if failed else list(result)
        self._show_files(self._files_cache[sha])
        if failed:
            self.issues_logged.emit([Issue(Severity.ERROR, "history.files_failed", FILES_UNREADABLE)])

    def _show_files(self, changes: list | None):
        self._files.clear()
        if changes is None:
            self._d_files_heading.setText("")
            self._files.hide()
            self._files_note.setStyleSheet(f"color: {theme.ERROR};")
            self._files_note.setText(GLYPH_ERROR + FILES_UNREADABLE)
            self._files_note.show()
            return
        self._d_files_heading.setText(FILES_HEADING.format(count=len(changes)))
        if not changes:
            self._files.hide()
            self._files_note.setStyleSheet(f"color: {theme.MUTED};")
            self._files_note.setText(NO_FILES_TEXT)
            self._files_note.show()
            return
        self._files_note.hide()
        muted = QColor(theme.MUTED)
        for status, path in changes[:FILE_LIMIT]:
            whole = _PATH_PREFIX + path
            shown = one_line(whole)
            item = QTreeWidgetItem([status, shown])
            item.setData(1, Qt.ItemDataRole.UserRole, shown)
            item.setToolTip(1, plain_tip(shown))
            self._files.addTopLevelItem(item)
        if len(changes) > FILE_LIMIT:
            more = QTreeWidgetItem(["", MORE_FILES.format(count=len(changes) - FILE_LIMIT)])
            more.setForeground(1, muted)
            self._files.addTopLevelItem(more)
        self._files.show()
        self._fit_files()

    def _fit_files(self):
        """The files list is as tall as its rows up to MAX_FILE_ROWS, then it scrolls inside the pane."""
        count = self._files.topLevelItemCount()
        if not count:
            return
        row = max(self._files.sizeHintForRow(0), 22)
        self._files.setFixedHeight(min(count, MAX_FILE_ROWS) * row + 2 * self._files.frameWidth())
        self._files.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if count > MAX_FILE_ROWS else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

    # -- help, state for the host and tests, closing ------------------------------------------------------------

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

    def is_busy(self) -> bool:
        """True while a read is outstanding."""
        return self._read_task is not None or self._files_task is not None or self._files_timer.isActive()

    def shown_state(self) -> str:
        """Which page shows: loading, list, empty or unreadable."""
        return ("loading", "list", "empty", "unreadable")[self._stack.currentIndex()]

    def selected_sha(self) -> str:
        item = self._tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item is not None else ""

    def done(self, r: int):
        if self._closing:
            return
        self._closing = True
        self._files_timer.stop()
        for task in (self._read_task, self._files_task):
            if task is not None:
                task.cancel()
        self._read_task = None
        self._files_task = None
        super().done(r)


def open_history_window(
    root: Path,
    parent,
    *,
    core: HistoryCore | None = None,
    show_guide: Callable[[str], None] | None = None,
    on_log: Callable[[list], None] | None = None,
    on_closed: Callable[[], None] | None = None,
) -> HistoryDialog:
    """Open the window over `parent` (window-modal), centred on it; on_closed runs when it is closed."""
    from .import_dialog import centre_window  # the import window imports the panel; keep this module a leaf of the widgets

    dialog = HistoryDialog(root, core=core, show_guide=show_guide, parent=parent)
    if on_log is not None:
        dialog.issues_logged.connect(on_log)
    if on_closed is not None:
        dialog.finished.connect(lambda _result: on_closed())
    dialog.finished.connect(dialog.deleteLater)
    centre_window(dialog, parent)
    dialog.open()
    return dialog
