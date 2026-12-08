"""Widgets for the end of an import (Phase 5): the install step text and the Result view.

Every string that comes from a package or an Issue is shown as plain text, never as markup.
"""

import re
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QAction, QDesktopServices, QFont, QGuiApplication, QKeyEvent, QKeySequence, QPainter, QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea,
    QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .. import counts
from ..importer import delete_part, replace
from ..importer.delete_part import DeleteResult
from ..importer.plan import InstallPlan, InstallResult
from ..models import Severity
from . import theme
from .object_names import named_widgets
from .path_text import plain_tip

_FILES_ROWS = 8  # Files written rows shown before the list scrolls
OPEN_ROWS_MAX = 3  # a list with at most this many rows is always shown; a longer one starts collapsed
_SUMMARY_MIN_LINES = 3  # text lines of each column that stay visible however short the window is
_COLUMN_MIN_WIDTH = theme.SP_XL * 10  # narrowest a column gets (320 px); the window's minimum keeps both
_STATUS_TITLES = {"library_list": "Library list", "tables": "Library tables"}
_HINT_ROWS = ("generate_hint", "checkout_hint")  # standalone lines, hidden until set
_NO_WARNINGS = "No warnings."
_QWIDGETSIZE_MAX = 16777215  # Qt's "no maximum height"
# Appended to the primary style on the moved Commit button: the same side padding, no vertical padding, so the
# bar sets the height (the button is fixed to Close's height) and the two buttons match
_BAR_BUTTON_QSS = "\nQPushButton { padding: 0px 16px; }"


def copy_menu(parent: QWidget, copy, select_all) -> QMenu:
    """The right-click menu of a text that is shown cut: the two entries Qt gives a selectable text, with its own copy.

    copy is None when nothing is selected.
    """
    menu = QMenu(parent)
    action = menu.addAction("&Copy")
    action.setShortcut(QKeySequence(QKeySequence.StandardKey.Copy))
    action.setEnabled(copy is not None)
    if copy is not None:
        action.triggered.connect(lambda _checked=False: copy())
    menu.addSeparator()
    menu.addAction("Select All", select_all)
    return menu


class _CutLabel(QLabel):
    """A label that may show its text cut and never hands the cut text out (22-REVIEW-UI WR-07).

    _pieces are (shown, whole) pairs, in order: joined they are the shown text and the whole text. A copy takes every
    cut piece the selection touches whole, so a copied path is the path. Nothing changes for a text shown as it is.
    """

    _pieces: tuple[tuple[str, str], ...] = ()

    def _is_cut(self) -> bool:
        return any(shown != whole for shown, whole in self._pieces)

    def selected_whole(self) -> str:
        """The selected text with every cut piece whole; "" without a selection."""
        if not self.hasSelectedText():
            return ""
        shown_text = QLabel.text(self)
        raw = shown_text.encode("utf-16-le")  # Qt counts in UTF-16 units
        start = len(raw[: 2 * self.selectionStart()].decode("utf-16-le", "ignore"))
        end = start + len(self.selectedText())
        copied, at = [], 0
        for shown, whole in self._pieces:
            first, last = max(start - at, 0), min(end - at, len(shown))
            if first < last:
                copied.append(shown[first:last] if shown == whole else whole)
            at += len(shown)
        return "".join(copied)

    def _copy_whole(self):
        QGuiApplication.clipboard().setText(self.selected_whole())

    def keyPressEvent(self, event: QKeyEvent):
        if event.matches(QKeySequence.StandardKey.Copy) and self.hasSelectedText() and self._is_cut():
            self._copy_whole()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if not self._is_cut() or not self.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse:
            super().contextMenuEvent(event)
            return
        copy = self._copy_whole if self.hasSelectedText() else None
        units = len(QLabel.text(self).encode("utf-16-le")) // 2
        copy_menu(self, copy, lambda: self.setSelection(0, units)).exec(event.globalPos())
        event.accept()


class ElidedLabel(_CutLabel):
    """One-line plain-text label that elides its text to fit the width; the full text stays available.

    The size policy is Ignored horizontally, so a long text never widens the layout it sits in.
    """

    def __init__(
        self,
        text: str = "",
        parent=None,
        *,
        mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
        full_tooltip: bool = False,
    ):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._mode = mode
        self._full_tooltip = full_tooltip
        self._full = ""
        self.set_full_text(text)

    def set_full_text(self, text: str):
        self._full = text
        if self._full_tooltip:
            self.setToolTip(plain_tip(text))
        self._refresh()

    def full_text(self) -> str:
        """The text before eliding."""
        return self._full

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self):
        width = self.contentsRect().width()
        # width < 40: not laid out yet; show everything and elide on the first real resize
        shown = self._full if width < 40 else self.fontMetrics().elidedText(self._full, self._mode, width)
        self._pieces = ((shown, self._full),)
        if self.text() != shown:
            self.setText(shown)


class WrappedLabel(_CutLabel):
    """A wrapped plain-text label that never widens its column (plan 22-19).

    A word that is wider than the label (a long path, part or library name has no space to break at) is cut in the
    middle where it is shown and the whole text is the tooltip; text() always returns the whole text, so a caller
    never sees the cut, and neither does a copy. Text that fits is shown as it is, and every line keeps its own words
    and its line break. Its minimum width is 0, so the column sets the width.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self._full = ""

    def setText(self, text: str):
        self._full = text
        self._refresh()

    def text(self) -> str:
        return self._full

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self):
        width = self.contentsRect().width()
        words = re.split(r"([ \n])", self._full)  # the words and, between them, the space or line break that follows
        pieces = [(word, word) for word in words]
        # width < 40: not laid out yet; show everything and cut on the first real resize
        if width >= 40:
            metrics = self.fontMetrics()
            room = width - 8  # a little less than the line, so a cut word is never wrapped again
            # three dots, not the one-character ellipsis: a line may break after that character, in the middle of the word
            pieces = [
                (metrics.elidedText(word, Qt.TextElideMode.ElideMiddle, room).replace("…", "..."), word)
                if metrics.horizontalAdvance(word) > width
                else (word, word)
                for word in words
            ]
        self._pieces = tuple(pieces)
        shown = "".join(piece for piece, _word in pieces)
        self.setToolTip(plain_tip(self._full) if shown != self._full else "")
        if QLabel.text(self) != shown:
            super().setText(shown)


class _FilesList(QListWidget):
    """The Files written list. Enter opens the current file and stops there.

    A stock list view ignores Enter after activating, which hands it to the dialog's default button
    (Close) and would close the Result view as the file opens.
    """

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            item = self.currentItem()
            if item is not None:
                self.itemActivated.emit(item)
            event.accept()
            return
        super().keyPressEvent(event)


class ListToggle(QToolButton):
    """A Show / Hide button that folds one list widget away; hidden when the list is short.

    A list of up to OPEN_ROWS_MAX rows is always shown and the button is hidden. A longer list starts
    collapsed. A heading that carries the row count stays outside, so the count is always visible.
    """

    def __init__(self, list_widget: QWidget, name: str, parent=None):
        super().__init__(parent)
        self._list = list_widget
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setAccessibleName(f"Show or hide {name}")
        self.toggled.connect(self._on_toggled)
        self._set_look(False)
        self.hide()

    def set_rows(self, count: int, keep_state: bool = False):
        """Fit the toggle to a list of `count` rows: few rows show the list, many collapse it (unless keep_state)."""
        if count <= OPEN_ROWS_MAX:
            self.hide()
            self._list.setVisible(True)
            return
        self.show()
        if not keep_state:
            self.setChecked(False)
        self._list.setVisible(self.isChecked())

    def open(self):
        """Show the list now (a marked file must never stay hidden)."""
        if not self.isHidden():
            self.setChecked(True)

    def _set_look(self, checked: bool):
        self.setText("Hide" if checked else "Show")
        self.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)

    def _on_toggled(self, checked: bool):
        self._set_look(checked)
        if not self.isHidden():
            self._list.setVisible(checked)


class _CommitScroll(QScrollArea):
    """The pinned commit region. Its size hint is the panel's full height.

    A stock QScrollArea caps its hint at 24 text lines, which would let the layout squeeze a taller
    commit panel; here the panel gets its full height first and scrolls only when the window is shorter.
    """

    def sizeHint(self) -> QSize:
        widget = self.widget()
        if widget is None:
            return super().sizeHint()
        hint = widget.sizeHint()
        height = hint.height()
        # wrapped labels make the panel taller at the real width than its default hint says
        width = self.viewport().width()
        if width > 0 and widget.hasHeightForWidth():
            height = max(height, widget.heightForWidth(width))
        height = max(height, widget.minimumSizeHint().height())
        frame = 2 * self.frameWidth()
        return QSize(hint.width() + frame, height + frame)


def _content_height(scroll: QScrollArea) -> int:
    """The height a scroll area's widget needs at the scroll area's full inner width (no scroll bar), 0 without one."""
    widget = scroll.widget()
    if widget is None:
        return 0
    width = scroll.width() - 2 * scroll.frameWidth()
    height = widget.heightForWidth(width) if widget.hasHeightForWidth() else widget.sizeHint().height()
    return max(height, widget.minimumSizeHint().height())


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    font = label.font()
    font.setBold(True)
    font.setPointSize(theme.HEADING_PT)
    label.setFont(font)
    return label


def _plain_label(*, wrap: bool = True) -> QLabel:
    if wrap:
        return WrappedLabel()
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(False)
    return label


class _BannerLabel(QLabel):
    """The success line: one plain-text line that asks for its whole width and never widens the window.

    A word-wrap label would hint at a squarish block and wrap a short line in a wide row, and its wrapped
    height is not part of a window's minimum size. This one keeps one line and, when the row is too narrow,
    shows the line cut in the middle (a long part or library name keeps its start and its end); text() and
    the tooltip hold the whole line.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event):
        rect = self.contentsRect()
        metrics = self.fontMetrics()
        if metrics.horizontalAdvance(self.text()) <= rect.width():
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(rect, int(self.alignment()), metrics.elidedText(self.text(), Qt.TextElideMode.ElideMiddle, rect.width()))


@named_widgets(
    "resultView",
    {
        "_banner": "resultBanner", "_warnings_summary": "warningsSummary", "help_button": "helpButton",
        "_warnings_heading": "warningsHeading", "_kicad_notice": "kicadOpenNotice", "_files_heading": "filesHeading",
        "_files_list": "filesList", "_files_toggle": "filesToggle", "_removed_heading": "removedHeading",
        "_removed_list": "removedList", "_removed_toggle": "removedToggle", "_kept_heading": "keptHeading",
        "_kept_list": "keptList", "_kept_toggle": "keptToggle", "_backup_label": "backupFolder",
        "open_folder_button": "openFolderButton", "close_button": "closeButton", "_commit_button": "commitButton",
    },
)
class ImportResultView(QWidget):
    """What the dialog shows after a successful install (D-15, D-16, D-18).

    One banner row on top, two columns below it and one bottom bar. The banner row is the success line. The
    left column (a scroll area) is the install summary: the KiCad-running notice (hidden until the dialog
    finds KiCad running), Warnings, Files written, the post-install status rows the main window updates and
    the backup folder. The right column is the commit slot (hidden until the dialog puts the Phase 6 commit
    panel in it). Each column scrolls vertically on its own, only when the window is too short, and keeps at
    least three text lines. The bottom bar holds Commit (moved there from the commit panel, so it is in view
    without scrolling) and Close. With no commit step the left column takes the full width and the bar
    holds Close only.
    """

    file_activated = Signal(object)  # the absolute Path of a written file, on double click or Enter
    content_changed = Signal()  # the height the view needs may have changed (a column's layout was redone)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._backup_dir: Path | None = None
        self._warning_labels: list[QLabel] = []
        self._commit_button: QPushButton | None = None  # the panel's Commit button while it sits in the bottom bar

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(theme.SP_MD)

        # the banner row: what was installed, the warnings summary, then Help at the right edge
        banner_row = QHBoxLayout()
        self._banner_row = banner_row
        banner_row.setSpacing(theme.SP_MD)
        self._banner = _BannerLabel()
        font = self._banner.font()
        font.setBold(True)
        font.setPointSize(theme.DISPLAY_PT)
        self._banner.setFont(font)
        self._banner.setStyleSheet(f"color: {theme.SUCCESS};")
        valign = Qt.AlignmentFlag.AlignVCenter  # a label takes its own height, never the row's
        banner_row.addWidget(self._banner, 0, valign)
        self._warnings_summary = _plain_label(wrap=False)
        banner_row.addWidget(self._warnings_summary, 0, valign)
        banner_row.addStretch(1)
        self.help_button = QToolButton()
        self.help_button.setAutoRaise(True)
        self.help_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.help_button.hide()  # until set_help_action gives it the dialog's Help action
        banner_row.addWidget(self.help_button, 0, valign)
        outer.addLayout(banner_row)

        columns = QHBoxLayout()
        columns.setSpacing(theme.SP_LG)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_MD)

        # the Warnings list is the first section of the left column and shows only when there are warnings
        self._warnings_box = QWidget()
        warnings = QVBoxLayout(self._warnings_box)
        warnings.setContentsMargins(0, 0, 0, 0)
        warnings.setSpacing(theme.SP_XS)
        self._warnings_heading = _heading("Warnings")
        warnings.addWidget(self._warnings_heading)
        self._warnings_layout = QVBoxLayout()
        self._warnings_layout.setSpacing(theme.SP_XS)
        warnings.addLayout(self._warnings_layout)
        lay.addWidget(self._warnings_box)

        self._kicad_notice = _plain_label()
        self._kicad_notice.setStyleSheet(
            f"background-color: {theme.AMBER_TINT}; padding: {theme.SP_SM}px;"
        )
        self._kicad_notice.setAccessibleName("KiCad is running")
        self._kicad_notice.hide()
        lay.addWidget(self._kicad_notice)

        files = QVBoxLayout()
        files.setSpacing(theme.SP_XS)
        self._files_heading = _heading("Files written (0)")
        self._files_list = _FilesList()
        self._files_toggle = ListToggle(self._files_list, "Files written")
        heading_row = QHBoxLayout()
        heading_row.setSpacing(theme.SP_SM)
        heading_row.addWidget(self._files_heading)
        heading_row.addWidget(self._files_toggle)
        heading_row.addStretch(1)
        files.addLayout(heading_row)
        self._files_list.setAccessibleName("Files written")
        self._files_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._files_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._files_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._files_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._files_list.itemActivated.connect(self._on_item_activated)
        files.addWidget(self._files_list)
        lay.addLayout(files)

        # Files removed (a replace only, plan 22-20): the old files the replace deleted; hidden for an install
        self._removed_box = QWidget()
        removed = QVBoxLayout(self._removed_box)
        removed.setContentsMargins(0, 0, 0, 0)
        removed.setSpacing(theme.SP_XS)
        self._removed_heading = _heading("Files removed (0)")
        self._removed_list = _FilesList()
        self._removed_toggle = ListToggle(self._removed_list, "Files removed")
        removed_row = QHBoxLayout()
        removed_row.setSpacing(theme.SP_SM)
        removed_row.addWidget(self._removed_heading)
        removed_row.addWidget(self._removed_toggle)
        removed_row.addStretch(1)
        removed.addLayout(removed_row)
        self._removed_list.setAccessibleName("Files removed")
        self._removed_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._removed_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._removed_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._removed_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        removed.addWidget(self._removed_list)
        self._removed_box.hide()
        lay.addWidget(self._removed_box)

        # Files kept (Part Deleted window only, plan 22-18): the files other parts still use; hidden until show_deleted
        self._kept_box = QWidget()
        kept = QVBoxLayout(self._kept_box)
        kept.setContentsMargins(0, 0, 0, 0)
        kept.setSpacing(theme.SP_XS)
        self._kept_heading = _heading("Files kept (0)")
        self._kept_list = _FilesList()
        self._kept_toggle = ListToggle(self._kept_list, "Files kept")
        kept_row = QHBoxLayout()
        kept_row.setSpacing(theme.SP_SM)
        kept_row.addWidget(self._kept_heading)
        kept_row.addWidget(self._kept_toggle)
        kept_row.addStretch(1)
        kept.addLayout(kept_row)
        self._kept_list.setAccessibleName("Files kept")
        self._kept_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._kept_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._kept_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._kept_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        kept.addWidget(self._kept_list)
        self._kept_box.hide()
        lay.addWidget(self._kept_box)

        status = QVBoxLayout()
        status.setSpacing(theme.SP_XS)
        self._status_labels: dict[str, QLabel] = {}
        for row in ("library_list", "tables", *_HINT_ROWS):
            label = _plain_label()
            label.setObjectName({"library_list": "libraryListRow", "tables": "libraryTablesRow", "generate_hint": "generateHint", "checkout_hint": "checkoutHint"}[row])
            self._status_labels[row] = label
            status.addWidget(label)
        for row in _HINT_ROWS:
            self._status_labels[row].hide()
        lay.addLayout(status)

        # Backup folder: shown only when the install replaced an existing file (it made a backup)
        self._backup_row = QWidget()
        backup_lay = QHBoxLayout(self._backup_row)
        backup_lay.setContentsMargins(0, 0, 0, 0)
        backup_lay.setSpacing(theme.SP_SM)
        self._backup_label = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._backup_label.setFont(QFont(theme.MONO_FAMILY, theme.MONO_PT))
        self._backup_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._backup_label.setAccessibleName("Backup folder")
        backup_lay.addWidget(self._backup_label, stretch=1)
        self.open_folder_button = QPushButton("Open folder")
        self.open_folder_button.clicked.connect(self._on_open_folder)
        backup_lay.addWidget(self.open_folder_button)
        self._backup_row.hide()
        lay.addWidget(self._backup_row)

        lay.addStretch(1)
        self._scroll.setWidget(body)
        body.installEventFilter(self)  # a layout request in the left column asks the dialog to fit again
        # each column scrolls on its own and keeps three text lines however short the window is
        self._scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        self._scroll.setMinimumHeight(self._column_min_height())
        self._scroll.setMinimumWidth(_COLUMN_MIN_WIDTH)
        columns.addWidget(self._scroll, 1)

        # The Phase 6 commit step is the right column, beside the summary: hidden at zero height until
        # set_commit_panel puts a panel in. Its Commit button is moved into the bottom bar.
        self.commit_slot = QWidget()
        self.commit_slot.setObjectName("commitSlot")
        slot_lay = QVBoxLayout(self.commit_slot)
        slot_lay.setContentsMargins(0, 0, 0, 0)
        self._commit_scroll = _CommitScroll()
        self._commit_scroll.setWidgetResizable(True)
        self._commit_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._commit_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._commit_scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        slot_lay.addWidget(self._commit_scroll)
        self._commit_panel: QWidget | None = None
        self.commit_slot.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        self.commit_slot.setFixedHeight(0)
        self.commit_slot.hide()
        columns.addWidget(self.commit_slot, 1)
        outer.addLayout(columns, 1)

        self._button_row = QHBoxLayout()
        self._button_row.setSpacing(theme.SP_SM)
        self._button_row.addStretch(1)
        self.close_button = QPushButton("Close")
        self._button_row.addWidget(self.close_button)
        outer.addLayout(self._button_row)

        self._set_warnings(())
        self._reset_status()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Tell the dialog when a column's layout was redone; the event itself is never consumed."""
        if event.type() == QEvent.Type.LayoutRequest and (
            watched is self._scroll.widget() or (self._commit_panel is not None and watched is self._commit_panel)
        ):
            self.content_changed.emit()
        return False

    def fitting_height(self) -> int:
        """The view height that shows the banner row, the taller column in full and the bottom bar at the current width.

        Neither column scrolls at this height.
        """
        outer = self.layout()
        outer.activate()
        columns = max(
            _content_height(self._scroll),
            _content_height(self._commit_scroll) if self._commit_panel is not None else 0,
            self._column_min_height(),
        )
        margins = outer.contentsMargins()
        return (
            self._banner_row.sizeHint().height()
            + columns
            + self._button_row.sizeHint().height()
            + 2 * outer.spacing()
            + margins.top()
            + margins.bottom()
        )

    # -- filling the view ------------------------------------------------------------------------

    def show_result(self, result: InstallResult, plan: InstallPlan, repo_root: Path):
        """Fill every block from a successful install. The status rows start without a state."""
        self.clear_commit_panel()
        self._leave_deleted_mode()
        # A replace (plan 22-20, UI-SPEC section 7) differs from an install in the banner, the Files removed list and the
        # backup row, which is always shown; every other block is the install's own
        replaced = bool(getattr(plan, "is_replace", False))
        if replaced:
            self._banner.setText(f"✓ {replace.replaced_text(plan.symbol_name, result.library)}")
        else:
            self._banner.setText(f"✓ Installed {plan.symbol_name} into {result.library}")
        self._banner.setToolTip(plain_tip(self._banner.text()))
        self._kicad_notice.hide()
        self._set_warnings(result.issues)
        self._reset_status()
        self._fill_files(result.touched, Path(repo_root))
        if replaced:
            rows = [(self._shown_path(path, Path(repo_root)), path) for path in result.removed]
            self._removed_box.setVisible(bool(rows))
            self._fill_rows(self._removed_list, self._removed_toggle, self._removed_heading, "Files removed", rows)
        self._backup_dir = result.backup_dir
        if result.backup_dir is None and not replaced:
            self._backup_row.hide()
        else:
            # a replace always shows where its backup is; a folder that is not known says so and offers none to open
            self._backup_label.set_full_text(f"Backup folder: {result.backup_dir or 'not made'}")
            self._backup_row.show()
            self.open_folder_button.setEnabled(result.backup_dir is not None)

    def show_deleted(self, result: DeleteResult):
        """Fill every block from a delete that was done (plan 22-18, UI-SPEC section 8): the Part Deleted window.

        The banner says what was deleted; the left column lists Files deleted (with Deleted), Files kept (each with the
        parts that use it, hidden when none), the Library list row (the library is gone, or says how many parts it
        holds) and the backup folder, which is always shown. Library tables and the hint rows are install rows and stay
        hidden. The commit step is the right column, put in by the window as for an install.
        """
        plan = result.plan
        repo_root = Path(plan.layout.repo_root)
        self.clear_commit_panel()
        self._banner.setText(f"✓ {delete_part.deleted_banner(plan.part, plan.library)}")
        self._banner.setToolTip(plain_tip(self._banner.text()))
        self._kicad_notice.hide()
        self._set_warnings([issue for issue in result.issues if issue.severity in (Severity.WARNING, Severity.ERROR)])
        self._reset_status()
        self._removed_box.hide()
        self._status_labels["tables"].hide()
        self._files_heading.setText("Files deleted (0)")
        self._files_list.setAccessibleName("Files deleted")
        self._fill_rows(
            self._files_list, self._files_toggle, self._files_heading, "Files deleted",
            self._deleted_rows(plan, repo_root),
        )
        kept = [(self._kept_text(item, repo_root), item.path) for item in plan.kept]
        self._kept_box.setVisible(bool(kept))
        self._fill_rows(self._kept_list, self._kept_toggle, self._kept_heading, "Files kept", kept)
        severity = Severity.WARNING if plan.last_part else Severity.INFO
        self.set_status("library_list", delete_part.library_status_text(plan), severity)
        self._backup_dir = result.backup_dir
        # always shown (the files are copied first); a backup folder that is not known says so and offers no folder to open
        self._backup_label.set_full_text(f"Backup folder: {result.backup_dir or 'not made'}")
        self._backup_row.show()
        self.open_folder_button.setEnabled(result.backup_dir is not None)

    def _leave_deleted_mode(self):
        """Put back what show_deleted changed, for a view that shows an install again."""
        self._status_labels["tables"].show()
        self._files_list.setAccessibleName("Files written")
        self._kept_box.hide()
        self._removed_box.hide()
        self.open_folder_button.setEnabled(True)

    @staticmethod
    def _shown_path(path: Path, repo_root: Path) -> str:
        try:
            return Path(path).relative_to(repo_root).as_posix()
        except ValueError:
            return Path(path).as_posix()

    @classmethod
    def _deleted_rows(cls, plan, repo_root: Path) -> list[tuple[str, Path]]:
        """The Files deleted rows (text, path): one per file. The last part of a library lists the library file as the
        Symbol row and again as the Library file row of the question; here it stands once, as the deleted part's file."""
        seen: set[Path] = set()
        rows = []
        for row in plan.rows:
            if row.path in seen:
                continue
            seen.add(row.path)
            rows.append((cls._deleted_text(row, plan.part, repo_root), row.path))
        return rows

    @classmethod
    def _deleted_text(cls, row, part: str, repo_root: Path) -> str:
        shown = cls._shown_path(row.path, repo_root)
        return f"{shown}: Deleted {part}" if row.what == "Symbol" else f"{shown}: Deleted"

    @classmethod
    def _kept_text(cls, item, repo_root: Path) -> str:
        shown = cls._shown_path(item.path, repo_root)
        if item.users:
            return f"{shown}: also used by {counts.names(list(item.users), 3)}"
        return f"{shown}: {counts.names(list(item.unread), 3)} could not be read"

    def _fill_rows(self, widget, toggle, heading, title: str, rows):
        """Fill one of the lists of the left column with (text, path) rows; the heading keeps the count (Show rule)."""
        widget.clear()
        mono = QFont(theme.MONO_FAMILY, theme.MONO_PT)
        for text, path in rows:
            item = QListWidgetItem(text)
            item.setToolTip(plain_tip(text))
            item.setFont(mono)
            item.setData(Qt.ItemDataRole.UserRole, Path(path))
            widget.addItem(item)
        heading.setText(f"{title} ({widget.count()})")
        row = widget.sizeHintForRow(0) if widget.count() else widget.fontMetrics().height() + 8
        widget.setFixedHeight(row * min(max(widget.count(), 1), _FILES_ROWS) + 2 * widget.frameWidth())
        toggle.set_rows(widget.count())

    def set_help_action(self, action: QAction):
        """Show the dialog's Help action on the banner row; its F1 shortcut keeps working through the button."""
        self.help_button.setDefaultAction(action)
        self.help_button.show()

    def _column_min_height(self) -> int:
        return self._scroll.fontMetrics().lineSpacing() * _SUMMARY_MIN_LINES

    def set_commit_panel(self, panel: QWidget):
        """Put the Phase 6 commit panel into the right column and its Commit button into the bottom bar."""
        self.clear_commit_panel()
        self._commit_panel = panel
        self._commit_scroll.setWidget(panel)
        panel.installEventFilter(self)
        self.commit_slot.setMinimumWidth(_COLUMN_MIN_WIDTH)
        self.commit_slot.setMinimumHeight(self._column_min_height())
        self.commit_slot.setMaximumHeight(_QWIDGETSIZE_MAX)
        self.commit_slot.show()
        self._commit_scroll.verticalScrollBar().setValue(0)
        button = panel.take_commit_button()
        button.setParent(self)
        self._button_row.insertWidget(self._button_row.count() - 1, button)  # just left of Close
        button.setStyleSheet(theme.PRIMARY_BUTTON_QSS + _BAR_BUTTON_QSS)
        button.setFixedHeight(self.close_button.sizeHint().height())
        button.show()
        self._commit_button = button
        QWidget.setTabOrder(button, self.close_button)

    def clear_commit_panel(self):
        """Remove any panel and collapse the slot again: hidden, zero height (a failed or empty install has none)."""
        button, self._commit_button = self._commit_button, None
        if button is not None:  # reparented away from the panel, so deleting the panel would not delete it
            self._button_row.removeWidget(button)
            button.hide()
            button.setParent(None)
            button.deleteLater()
        panel, self._commit_panel = self._commit_panel, None
        if panel is not None:
            self._commit_scroll.takeWidget()
            panel.removeEventFilter(self)
            panel.hide()
            panel.setParent(None)
            panel.deleteLater()
        self.commit_slot.setFixedHeight(0)
        self.commit_slot.hide()

    def _set_warnings(self, issues):
        for label in self._warning_labels:
            self._warnings_layout.removeWidget(label)
            label.hide()
            label.setParent(None)
            label.deleteLater()
        self._warning_labels = []
        shown = [issue for issue in issues if issue.severity in (Severity.WARNING, Severity.ERROR)]
        self._warnings_box.setVisible(bool(shown))
        errors = sum(issue.severity is Severity.ERROR for issue in shown)
        warns = len(shown) - errors
        if not shown:
            self._warnings_summary.setText(_NO_WARNINGS)
            self._warnings_summary.setStyleSheet(f"color: {theme.MUTED};")
        else:
            parts = []
            if errors:
                parts.append(f"{errors} {'error' if errors == 1 else 'errors'}")
            if warns:
                parts.append(f"{warns} {'warning' if warns == 1 else 'warnings'}")
            self._warnings_summary.setText(f"{'✖' if errors else '⚠'} {', '.join(parts)}")
            self._warnings_summary.setStyleSheet(f"color: {theme.ERROR if errors else theme.AMBER};")
        for issue in shown:
            warning = issue.severity is Severity.WARNING
            label = _plain_label()
            label.setText(f"{'⚠' if warning else '✖'} {issue.text}")
            label.setStyleSheet(f"color: {theme.AMBER if warning else theme.ERROR};")
            self._add_warning(label)

    def _add_warning(self, label: QLabel):
        self._warning_labels.append(label)
        self._warnings_layout.addWidget(label)

    def _reset_status(self):
        for row, title in _STATUS_TITLES.items():
            label = self._status_labels[row]
            label.setText(title)
            label.setStyleSheet("")
        for row in _HINT_ROWS:
            hint = self._status_labels[row]
            hint.setText("")
            hint.hide()

    def _fill_files(self, touched, repo_root: Path):
        files = self._files_list
        files.clear()
        for path in touched:
            try:
                shown = Path(path).relative_to(repo_root).as_posix()
            except ValueError:
                shown = Path(path).as_posix()
            item = QListWidgetItem(shown)
            item.setToolTip(plain_tip(shown))
            item.setData(Qt.ItemDataRole.UserRole, Path(path))
            files.addItem(item)
        self._files_heading.setText(f"Files written ({files.count()})")
        # Up to eight rows tall, then the list scrolls
        row = files.sizeHintForRow(0) if files.count() else files.fontMetrics().height() + 8
        files.setFixedHeight(row * min(max(files.count(), 1), _FILES_ROWS) + 2 * files.frameWidth())
        self._files_toggle.set_rows(files.count())

    # -- updates from the dialog and the main window ---------------------------------------------

    def set_kicad_running(self, text: str):
        """Show the notice that KiCad is open and must reopen its editors (POST-05, D-18); the dialog words it."""
        self._kicad_notice.setText(f"⚠ {text}")
        self._kicad_notice.show()

    def set_status(self, row: str, text: str, severity: Severity):
        """Set one post-install status row: library_list, tables, generate_hint, or
        checkout_hint (D-16, D-17, D-26).

        The first two read "{Row title}: {text}"; a hint is a line of its own and appears when set.
        """
        label = self._status_labels[row]
        title = _STATUS_TITLES.get(row)
        label.setText(f"{title}: {text}" if title else text)
        color = {Severity.SUCCESS: theme.SUCCESS, Severity.ERROR: theme.ERROR, Severity.WARNING: theme.AMBER}.get(severity)
        label.setStyleSheet(f"color: {color};" if color else "")
        label.show()

    def status_text(self, row: str) -> str:
        return self._status_labels[row].text()

    # -- actions ---------------------------------------------------------------------------------

    def _on_item_activated(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path is not None:
            self.file_activated.emit(path)

    def _on_open_folder(self):
        # Only the folder the app made for this install; nothing taken from a package is ever opened (T-05-34)
        if self._backup_dir is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._backup_dir)))
