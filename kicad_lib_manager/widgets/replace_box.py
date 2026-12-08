"""The Already installed box of the import window (Phase 22, plans 20 and 21; D-09 to D-12; UI-SPEC section 7).

The box sits at the top of the import window's left column and is shown only when the part the import would add is
already in the target library. It says so, and it holds the one tick that turns the import into a replace:
`Replace the installed part`. The tick is never set by the app: only a click sets it, and the window clears it again
when the part, the target library or the package changes. Nothing here reads or writes the collection; the window
builds the plan and hands the box the ReplaceInfo it wants shown, so the box decides nothing.

Ticked, the box grows by three blocks, all drawn from the ReplaceInfo: what differs between the installed part and the
package (a table, with a Keep mine tick on every field row), the files that will be removed and the files that stay for
other parts. The box remembers the Keep mine ticks the user changed, by key, until clear(); an empty mapping means every
default (a field only the installed part has starts kept). Every text in the box is plain text, so a part, library or
field called `R&D <note>` shows as typed, and a long one is cut in the middle with the whole text as tooltip.
"""

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPalette, QTextLayout, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..importer import delete_part
from ..importer import replace as replace_text
from ..importer.replace import Difference, ReplaceInfo
from . import theme
from .import_result import OPEN_ROWS_MAX, ListToggle, WrappedLabel, _FilesList
from .object_names import named_widgets
from .path_text import elide_path, plain_tip

TICK_TEXT = "Replace the installed part"  # public: the tests, the help page and the focus target name the tick with it
EXPLAIN_TEXT = (
    "Replace changes the symbol, the footprint and the 3D model of this part, and deletes files no other part uses."
)
DIFFERS_TITLE = "What differs"
KEEP_HEADER = "Keep mine"
KEEP_TIP = "Keep the value of the installed part instead of the one from the package."
REMOVED_TITLE = "Files that will be removed"
REMOVED_NOTE = (
    "No other part uses them after the replace. They are backed up first; if they were committed, Git still has them."
)
KEPT_TITLE = "Files kept for other parts"
KICAD_OPEN_TEXT = (
    "⚠ KiCad is open and may hold an old copy of this library. Close its Symbol Editor first, or it can write the old "
    "part back."
)
ROW_PX = 28  # a row of the table with one line in it
TABLE_ROWS = 6  # ordinary rows' height shown before the table scrolls
MAX_VALUE_LINES = 3  # a value wraps to this many lines (the row grows with it); the rest is cut at the end
CELL_PAD_X = 4
CELL_PAD_Y = 4
KEEP_COLUMN_PX = 76  # the tick and its header: narrow, so the two values get the room (plan 22-22)
ITEM_COLUMN_MAX_PX = 92  # the longest word of an item name decides, up to this
LIST_ROWS = 6  # rows of the removed list shown before it scrolls
_COLUMNS = ("Item", "Installed", "New package", KEEP_HEADER)
_MONO_ITEMS = ("Footprint", "3D model")  # rows whose values are file or library names
_FRAME_QSS = f"QFrame#replaceBox {{ background-color: {theme.SURFACE_HEADER}; border: 1px solid {theme.BORDER}; }}"


def _one_line(text: str) -> str:
    return " ".join(text.split())


def wrap_text(font: QFont, text: str, width: int, max_lines: int = MAX_VALUE_LINES) -> tuple[list[str], bool]:
    """text broken into at most max_lines lines of `width` pixels, and whether the end had to be cut.

    A line breaks at a space; a word that is longer than a line breaks anywhere. When the text needs more lines than
    max_lines the last line holds the rest of the text cut at its end with an ellipsis, so only the end is lost.
    """
    if not text:
        return [""], False
    layout = QTextLayout(text, font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    spans: list[tuple[int, int]] = []
    layout.beginLayout()
    while True:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(max(width, 12))
        spans.append((line.textStart(), line.textLength()))
    layout.endLayout()
    lines = [text[start:start + length].rstrip() for start, length in spans]
    if len(lines) <= max_lines:
        return lines, False
    rest = text[spans[max_lines - 1][0]:]
    shown = lines[:max_lines - 1] + [QFontMetrics(font).elidedText(rest.rstrip(), Qt.TextElideMode.ElideRight, max(width, 12))]
    return shown, True


def _shown_values(diff: Difference) -> tuple[str, str]:
    """The two cells of a row as drawn: one line each, and a footprint link without the library both share.

    `Atomic_Footprints:SOIC-8` against `Atomic_Footprints:SOIC-14` is `SOIC-8` against `SOIC-14`: the column is narrow and the
    part that differs is the name. The tooltip of each cell keeps the whole link.
    """
    installed, new = _one_line(diff.installed), _one_line(diff.new)
    if diff.item == "Footprint":
        installed_lib, colon_a, installed_rest = installed.partition(":")
        new_lib, colon_b, new_rest = new.partition(":")
        if colon_a and colon_b and installed_lib == new_lib:
            return installed_rest, new_rest
    return installed, new


class _WrapDelegate(QStyledItemDelegate):
    """Draws a value on up to MAX_VALUE_LINES lines inside its cell (see wrap_text); the style draws the cell itself."""

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        rect = opt.rect.adjusted(CELL_PAD_X, CELL_PAD_Y, -CELL_PAD_X, -CELL_PAD_Y)
        lines, _cut = wrap_text(opt.font, text, rect.width())
        spacing = QFontMetrics(opt.font).lineSpacing()
        brush = index.data(Qt.ItemDataRole.ForegroundRole)
        color = brush.color() if isinstance(brush, QBrush) else opt.palette.color(QPalette.ColorRole.Text)
        top = opt.rect.top() + max((opt.rect.height() - spacing * len(lines)) // 2, CELL_PAD_Y // 2)
        painter.save()
        painter.setFont(opt.font)
        painter.setPen(color)
        for number, line in enumerate(lines):
            painter.drawText(QRect(rect.left(), top + number * spacing, rect.width(), spacing),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), line)
        painter.restore()


class _DiffTable(QTableWidget):
    """The What differs table: it never asks for width, its rows grow to hold up to three lines of a value, and it shows the
    height of TABLE_ROWS ordinary rows at most before it scrolls on its own."""

    def __init__(self, parent=None):
        super().__init__(0, len(_COLUMNS), parent)
        self._height = ROW_PX * 2
        self._fitting = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        wrapper = _WrapDelegate(self)
        for column in (0, 1, 2):
            self.setItemDelegateForColumn(column, wrapper)

    def _row_needs(self, row: int) -> int:
        """The height row `row` needs: its tallest cell of the three text columns, never under one ordinary row."""
        need = ROW_PX
        for column in (0, 1, 2):
            item = self.item(row, column)
            if item is None:
                continue
            font = item.font()
            lines, _cut = wrap_text(font, item.text(), self.columnWidth(column) - 2 * CELL_PAD_X)
            need = max(need, len(lines) * QFontMetrics(font).lineSpacing() + 2 * CELL_PAD_Y)
        return need

    def fit_rows(self):
        """Set every row to the height its values need and the table to the height of at most TABLE_ROWS ordinary rows."""
        if self._fitting:
            return
        self._fitting = True
        try:
            for _pass in range(3):  # a taller row can bring the scrollbar, which narrows the columns once more
                total = 0
                changed = False
                for row in range(self.rowCount()):
                    need = self._row_needs(row)
                    total += need
                    if self.rowHeight(row) != need:
                        self.setRowHeight(row, need)
                        changed = True
                shown = min(max(total, ROW_PX), ROW_PX * TABLE_ROWS)
                self._height = ROW_PX + shown + 2 * self.frameWidth()
                self.setFixedHeight(self._height)
                if not changed:
                    break
        finally:
            self._fitting = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_rows()

    def updateGeometries(self):
        super().updateGeometries()  # also runs when the scrollbar comes or goes, which narrows the two value columns
        if getattr(self, "_fitting", True) is False:
            self.fit_rows()

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self._height)

    def sizeHint(self) -> QSize:
        return QSize(240, self._height)


class _PathDelegate(QStyledItemDelegate):
    """Draws a path in Consolas with the file name whole: the folders give way first (see elide_path)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._font = QFont(theme.MONO_FAMILY, theme.MONO_PT)

    def initStyleOption(self, option: QStyleOptionViewItem, index):
        super().initStyleOption(option, index)
        option.font = self._font
        full = index.data(Qt.ItemDataRole.UserRole) or option.text
        option.text = elide_path(QFontMetrics(self._font), full, option.rect.width() - 14)
        option.textElideMode = Qt.TextElideMode.ElideNone


@named_widgets(
    "replaceBox",
    {
        "_heading": "installedHeading", "_check": "replaceTick", "_explain": "replaceExplain",
        "_uncommitted": "uncommittedNote", "_kicad_line": "kicadOpenLine", "_blocks": "replaceBlocks",
        "_diff_box": "differsBlock", "_diff_title": "differsTitle", "_table": "differsTable",
        "_removed_box": "removedBlock", "_removed_title": "removedTitle", "_removed_toggle": "removedToggle",
        "_removed_list": "removedList", "_kept_box": "keptBlock", "_kept_title": "keptTitle",
        "_kept_toggle": "keptToggle"
    },
)
class ReplaceBox(QFrame):
    """The heading, the tick, the muted lines of the replace offer and, ticked, the three blocks; hidden until the window shows it."""

    toggled = Signal(bool)  # the user clicked the tick (never emitted by clear() or by the window's own calls)
    keep_changed = Signal()  # the user changed a Keep mine tick

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("replaceBox")
        self.setStyleSheet(_FRAME_QSS)
        self._active = False
        self._has_info = False
        self._keep: dict[str, bool] = {}
        self._keep_boxes: dict[str, QCheckBox] = {}
        self._key_rows: dict[str, int] = {}
        self._kicad_open = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        lay.setSpacing(theme.SP_SM)
        self._heading = WrappedLabel()
        font = self._heading.font()
        font.setBold(True)
        font.setPointSize(theme.HEADING_PT)
        self._heading.setFont(font)
        lay.addWidget(self._heading)
        self._check = QCheckBox(TICK_TEXT)
        self._check.setAccessibleName(TICK_TEXT)
        self._check.setMinimumHeight(28)
        self._check.clicked.connect(self._on_tick_clicked)
        lay.addWidget(self._check)
        self._explain = self._line(EXPLAIN_TEXT, theme.MUTED)
        lay.addWidget(self._explain)
        self._uncommitted = self._line("", theme.AMBER)
        lay.addWidget(self._uncommitted)
        self._kicad_line = self._line(KICAD_OPEN_TEXT, theme.AMBER)
        lay.addWidget(self._kicad_line)
        self._notes: list[WrappedLabel] = []
        self._notes_layout = QVBoxLayout()
        self._notes_layout.setContentsMargins(0, 0, 0, 0)
        self._notes_layout.setSpacing(theme.SP_SM)
        lay.addLayout(self._notes_layout)

        # The three blocks: what differs, the files that go, the files that stay (shown once the tick is on)
        self._blocks = QWidget()
        blocks = QVBoxLayout(self._blocks)
        blocks.setContentsMargins(0, 0, 0, 0)
        blocks.setSpacing(theme.SP_MD)
        self._diff_box, self._diff_title, self._table = self._build_differs()
        blocks.addWidget(self._diff_box)
        self._removed_box, self._removed_title, self._removed_toggle, self._removed_list = self._build_removed()
        blocks.addWidget(self._removed_box)
        self._kept_box, self._kept_title, self._kept_toggle, self._kept_rows, self._kept_layout = self._build_kept()
        blocks.addWidget(self._kept_box)
        lay.addWidget(self._blocks)

        self._uncommitted.hide()
        self._kicad_line.hide()
        self._blocks.hide()
        self.hide()

    # -- building ----------------------------------------------------------------------------------------------

    @staticmethod
    def _line(text: str, color: str) -> WrappedLabel:
        label = WrappedLabel()
        label.setText(text)
        label.setStyleSheet(f"color: {color};")
        return label

    @staticmethod
    def _title(text: str) -> QLabel:
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        return label

    def _build_differs(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        title = QLabel(DIFFERS_TITLE)
        title.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(title)
        table = _DiffTable()
        table.setHorizontalHeaderLabels(list(_COLUMNS))
        table.setAccessibleName(DIFFERS_TITLE)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Tab skips the cells and reaches the ticks
        table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        table.setWordWrap(False)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(ROW_PX)
        header = table.horizontalHeader()
        header.setMinimumSectionSize(40)
        header.sectionResized.connect(lambda *_: table.fit_rows())
        header.setFixedHeight(ROW_PX)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(3, KEEP_COLUMN_PX)
        table.horizontalHeaderItem(3).setToolTip(KEEP_TIP)
        lay.addWidget(table)
        return box, title, table

    def _build_removed(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        title = self._title(f"{REMOVED_TITLE} (0)")
        listing = _FilesList()
        toggle = ListToggle(listing, REMOVED_TITLE)
        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        head.addWidget(title)
        head.addWidget(toggle)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addWidget(self._line(REMOVED_NOTE, theme.MUTED))
        listing.setAccessibleName(REMOVED_TITLE)
        listing.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        listing.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        listing.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        listing.setItemDelegate(_PathDelegate(listing))
        listing.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        listing.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        listing.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        lay.addWidget(listing)
        return box, title, toggle, listing

    def _build_kept(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        title = self._title(f"{KEPT_TITLE} (0)")
        rows = QWidget()
        rows_lay = QVBoxLayout(rows)
        rows_lay.setContentsMargins(0, 0, 0, 0)
        rows_lay.setSpacing(theme.SP_SM)
        toggle = ListToggle(rows, KEPT_TITLE)
        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        head.addWidget(title)
        head.addWidget(toggle)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addWidget(rows)
        return box, title, toggle, rows, rows_lay

    # -- what the window shows ---------------------------------------------------------------------------------

    def show_installed(self, part: str, library: str, uncommitted: bool = False):
        """Show the box for a part the library holds; the tick keeps its state (it is the user's, never the app's)."""
        self._heading.setText(replace_text.installed_heading(part, library))
        self._set_uncommitted(part, uncommitted)
        self._active = True
        self.show()

    def show_info(self, info: ReplaceInfo | None, repo_root: Path | None = None):
        """Show what a built replace plan says about the part; None (a plain import's plan) shows no extra line or block."""
        for label in self._notes:
            self._notes_layout.removeWidget(label)
            label.hide()
            label.setParent(None)
            label.deleteLater()
        self._notes = []
        self._has_info = info is not None
        if info is None:
            self._sync_blocks()
            return
        self._set_uncommitted(info.part, info.uncommitted)
        if info.mpn_differs:
            self._add_note(f"⚠ {replace_text.MPN_DIFFERS_TEXT}", theme.AMBER)
        elif info.base_of:
            self._add_note(f"⚠ {delete_part.base_of_text(info.part, info.base_of, 'replaced')}", theme.AMBER)
        elif info.identical and not info.differences:
            self._add_note(replace_text.NOTHING_DIFFERS_TEXT, theme.MUTED)
        elif info.details_only:
            self._add_note(replace_text.DETAILS_ONLY_TEXT, theme.MUTED)
        self._fill_table(info.differences)
        self._fill_removed(info, repo_root)
        self._fill_kept(info, repo_root)
        self._sync_blocks()

    def set_kicad_open(self, is_open: bool):
        """Show or hide the amber line of a running KiCad (it only warns; nothing is refused)."""
        self._kicad_open = bool(is_open)
        self._sync_blocks()

    def _set_uncommitted(self, part: str, uncommitted: bool):
        self._uncommitted.setText(f"⚠ {replace_text.not_committed_text(part)}" if uncommitted else "")
        self._uncommitted.setVisible(uncommitted)

    def _add_note(self, text: str, color: str):
        label = self._line(text, color)
        self._notes.append(label)
        self._notes_layout.addWidget(label)

    def _sync_blocks(self):
        """The blocks and the KiCad line follow the tick; the notes of the plan stay as they are."""
        replacing = self._active and self._check.isChecked()
        self._blocks.setVisible(replacing and self._has_info)
        self._kicad_line.setVisible(replacing and self._kicad_open)

    # -- block 1: what differs ---------------------------------------------------------------------------------

    def _fill_table(self, differences: tuple[Difference, ...]):
        table = self._table
        focused = next((key for key, box in self._keep_boxes.items() if box.hasFocus()), None)
        scroll = table.verticalScrollBar().value()
        table.setUpdatesEnabled(False)
        try:
            table.clearContents()
            self._keep_boxes = {}
            self._key_rows = {}
            table.setRowCount(len(differences))
            mono = QFont(theme.MONO_FAMILY, theme.MONO_PT)
            for row, diff in enumerate(differences):
                name = QTableWidgetItem(_one_line(diff.item))
                name.setToolTip(plain_tip(diff.item))
                table.setItem(row, 0, name)
                shown_installed, shown_new = _shown_values(diff)
                for column, value, shown in ((1, diff.installed, shown_installed), (2, diff.new, shown_new)):
                    cell = QTableWidgetItem(shown)
                    cell.setToolTip(plain_tip(diff.detail or value))
                    cell.setData(Qt.ItemDataRole.UserRole, diff.detail or value)
                    if diff.item in _MONO_ITEMS:
                        cell.setFont(mono)
                    table.setItem(row, column, cell)
                if diff.keepable:
                    table.setCellWidget(row, 3, self._keep_cell(diff))
                    self._key_rows[diff.key] = row
                    self._style_new(row, diff.kept)
            width = QFontMetrics(table.font()).horizontalAdvance
            wanted = max((width(_one_line(d.item)) for d in differences), default=0)  # a longer name wraps in its cell
            table.setColumnWidth(0, min(max(wanted + 2 * CELL_PAD_X + 4, 56), ITEM_COLUMN_MAX_PX))
            table.fit_rows()
        finally:
            table.setUpdatesEnabled(True)
        table.verticalScrollBar().setValue(scroll)
        self._diff_box.setVisible(bool(differences))
        if focused in self._keep_boxes:
            self._keep_boxes[focused].setFocus(Qt.FocusReason.OtherFocusReason)

    def _keep_cell(self, diff: Difference) -> QWidget:
        cell = QWidget()
        lay = QHBoxLayout(cell)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box = QCheckBox()
        box.setChecked(diff.kept)
        box.setAccessibleName(f"{KEEP_HEADER}: {_one_line(diff.item)}")
        box.setToolTip(KEEP_TIP)
        box.clicked.connect(lambda checked, key=diff.key: self._on_keep_clicked(key, checked))
        lay.addWidget(box)
        self._keep_boxes[diff.key] = box
        return cell

    def _style_new(self, row: int, kept: bool):
        """A kept row's New package cell is muted and says so in its tooltip: the package's value is not used."""
        cell = self._table.item(row, 2)
        if cell is None:
            return
        plain = cell.data(Qt.ItemDataRole.UserRole) or ""
        if kept:
            cell.setForeground(QBrush(QColor(theme.MUTED)))
            cell.setToolTip(plain_tip(f"{replace_text.KEPT_TOOLTIP}\n{plain}"))
        else:
            cell.setData(Qt.ItemDataRole.ForegroundRole, None)
            cell.setToolTip(plain_tip(plain))

    def _on_keep_clicked(self, key: str, checked: bool):
        row = self._key_rows.get(key)
        if row is not None:
            self._style_new(row, checked)
        self.set_keep(key, checked)

    # -- blocks 2 and 3: the files ------------------------------------------------------------------------------

    @staticmethod
    def _shown(path: Path, repo_root: Path | None) -> str:
        try:
            return Path(path).relative_to(repo_root).as_posix() if repo_root is not None else Path(path).as_posix()
        except ValueError:
            return Path(path).as_posix()

    def _fill_removed(self, info: ReplaceInfo, repo_root: Path | None):
        listing = self._removed_list
        listing.clear()
        for path in info.removed:
            shown = self._shown(path, repo_root)
            item = QListWidgetItem(shown)
            item.setToolTip(plain_tip(shown))
            item.setData(Qt.ItemDataRole.UserRole, shown)
            listing.addItem(item)
        count = listing.count()
        self._removed_title.setText(f"{REMOVED_TITLE} ({count})")
        row = listing.sizeHintForRow(0) if count else listing.fontMetrics().height() + 8
        listing.setFixedHeight(row * min(max(count, 1), LIST_ROWS) + 2 * listing.frameWidth())
        self._removed_toggle.set_rows(count)
        self._removed_box.setVisible(count > 0)

    def _fill_kept(self, info: ReplaceInfo, repo_root: Path | None):
        lay = self._kept_layout
        while lay.count():
            entry = lay.takeAt(0).widget()
            if entry is not None:
                entry.hide()
                entry.setParent(None)
                entry.deleteLater()
        for item in info.kept:
            first, second = replace_text.kept_lines(item, self._shown(item.path, repo_root))
            entry = QWidget()
            entry_lay = QVBoxLayout(entry)
            entry_lay.setContentsMargins(0, 0, 0, 0)
            entry_lay.setSpacing(theme.SP_XS)
            for text, color in ((first, ""), (second, theme.MUTED)):
                if not text:
                    continue
                label = WrappedLabel()
                label.setText(text)
                if color:
                    label.setStyleSheet(f"color: {color};")
                entry_lay.addWidget(label)
            lay.addWidget(entry)
        count = len(info.kept)
        self._kept_title.setText(f"{KEPT_TITLE} ({count})")
        self._kept_toggle.set_rows(count)
        self._kept_box.setVisible(count > 0)

    # -- what the window reads ---------------------------------------------------------------------------------

    def _on_tick_clicked(self, checked: bool):
        self._sync_blocks()
        self.toggled.emit(checked)

    def press_tick(self):
        """Tick the box for the user's own choice that is the tick (Overwrite for the installed part's items) and tell the window."""
        if self._active and not self._check.isChecked():
            self._check.setChecked(True)
            self._on_tick_clicked(True)

    def clear(self):
        """Untick, forget the kept fields and hide the box, without telling anyone (the window decides what follows)."""
        self._check.blockSignals(True)
        try:
            self._check.setChecked(False)
        finally:
            self._check.blockSignals(False)
        self._keep = {}
        self._kicad_open = False
        self.show_info(None)
        self._uncommitted.hide()
        self._active = False
        self._sync_blocks()
        self.hide()

    def forget_kept(self):
        """Drop the Keep mine ticks the user changed: every row is at its default again."""
        self._keep = {}

    def is_replacing(self) -> bool:
        """True while the box is on show and the user ticked Replace the installed part."""
        return self._active and self._check.isChecked()

    def is_active(self) -> bool:
        """True while the box is on show (the part is installed in the target library)."""
        return self._active

    def kept_fields(self) -> dict[str, bool]:
        """The Keep mine ticks the user changed, from a row's key to ticked or not; an empty mapping means every default."""
        return dict(self._keep)

    def set_keep(self, key: str, ticked: bool):
        """Remember one Keep mine tick the user changed and say so; the window builds the plan again."""
        self._keep[key] = bool(ticked)
        self.keep_changed.emit()

    def tick(self) -> QCheckBox:
        """The tick, for the tab order and for the reasons that point at it."""
        return self._check

    def keep_box(self, key: str) -> QCheckBox | None:
        """The Keep mine tick of the row with this key, or None."""
        return self._keep_boxes.get(key)

    def focus_chain(self) -> list[QWidget]:
        """The tick and then the Keep mine ticks in row order: what Tab reaches in the box."""
        chain: list[QWidget] = [self._check]
        if self._blocks.isVisible() or (self._active and self._check.isChecked()):
            chain.extend(self._keep_boxes.values())
        return chain

    def table(self) -> QTableWidget:
        return self._table

    def heading_text(self) -> str:
        return self._heading.text()
