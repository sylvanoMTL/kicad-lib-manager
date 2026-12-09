"""The Delete Part question (Phase 22, plan 18; D-13 to D-15, UI-SPEC section 8).

A window-modal question over the main window, shaped like the path-variables dialog: the lead, what will be deleted
as a table, the files that stay with the parts that use them, the consequence lines and the notes, then two buttons.
**Keep Part** is the default button, has the first focus and answers Enter, Esc and the close box; **Delete Part** is
the one coloured element, is never the default and answers only a click (or Tab to it and Space). Nothing is deleted
here: the dialog only answers, the caller reads `deleted()` after the window closed.

The window takes a DeletePlan and the wrong-checkout sentence (or None) and imports nothing of the main window. A long
path, part name or library name is elided in the middle (the full text is the tooltip) or clipped in a wrapped line,
never widens the window and never brings a horizontal scroll bar. Every string that comes from a file is plain text.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel, QPushButton, QSizePolicy, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from ..importer import delete_part
from ..importer.delete_part import DeletePlan
from . import theme
from .catalog_pages import destructive_button_qss
from .import_result import ElidedLabel, WrappedLabel
from .object_names import named_widgets
from .path_text import plain_tip

WINDOW_TITLE = "Delete Part?"
DELETE_TEXT = "Delete Part"
KEEP_TEXT = "Keep Part"
DELETED_HEADING = "What will be deleted"
KEPT_HEADING = "Files that stay"
KICAD_OPEN_TEXT = (
    "KiCad is open and may hold an old copy of this library. "
    "Close its Symbol Editor first, or it can write the old part back."
)
ROW_PX = 28
VISIBLE_ROWS = 6  # table rows shown before the table scrolls
KEPT_SHOWN = 3  # files that stay named one by one, then `and {k} more`
MIN_WIDTH = 560
OPEN_WIDTH = 640


class _Wrapped(WrappedLabel):
    """A wrapped plain-text line that never widens its window: a word that does not fit is cut in the middle, the tooltip has it all."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)


def what_where_table(rows, visible_rows: int, *, share_width: bool = False) -> QTableWidget:
    """The What | Where table of a question (Delete Part, Undo This Commit): rows have `what` and `where`.

    As tall as its rows up to visible_rows, then it scrolls. The Where column gets the room What leaves; with share_width both
    get half of it, for a What that can be long.
    """
    table = QTableWidget(len(rows), 2)
    table.setHorizontalHeaderLabels(["What", "Where"])
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.setWordWrap(False)
    table.setShowGrid(False)
    table.setSortingEnabled(False)
    table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(ROW_PX)
    header = table.horizontalHeader()
    header.setSectionsClickable(False)
    header.setHighlightSections(False)
    header.setFixedHeight(ROW_PX)
    header.setSectionResizeMode(
        0, QHeaderView.ResizeMode.Stretch if share_width else QHeaderView.ResizeMode.ResizeToContents
    )
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    for row, item in enumerate(rows):
        for column, (text, mono) in enumerate(((item.what, False), (item.where, True))):
            cell = QTableWidgetItem(text)
            cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
            cell.setToolTip(plain_tip(text))
            if mono:
                cell.setFont(QFont(theme.MONO_FAMILY, theme.MONO_PT))
            table.setItem(row, column, cell)
    table.setFixedHeight(ROW_PX + min(len(rows), visible_rows) * ROW_PX + 2 * table.frameWidth())
    return table


@named_widgets(
    "deletePartDialog",
    {
        "_lead": "questionLead", "_deleted_heading": "deletedHeading", "_table": "deletedTable",
        "_kept_heading": "keptHeading", "_buttons": "answerButtons", "_delete": "deleteButton", "_keep": "keepButton"
    },
)
class DeletePartDialog(QDialog):
    """The question: what goes, what stays, and two buttons whose safe one is the default.

    can_undo says that Undo This Commit can be used here: only then the note promises it.
    """

    def __init__(self, plan: DeletePlan, *, checkout_text: str | None = None, can_undo: bool = True, parent=None):
        super().__init__(parent)
        self._plan = plan
        self._checkout_text = checkout_text
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(MIN_WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        lead = delete_part.lead_text(plan.part, plan.library)
        self._lead = ElidedLabel(lead, mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        font = self._lead.font()
        font.setPointSize(theme.HEADING_PT)
        font.setBold(True)
        self._lead.setFont(font)
        outer.addWidget(self._lead)

        self._deleted_heading = QLabel(DELETED_HEADING)
        outer.addWidget(self._deleted_heading)
        self._table = what_where_table(plan.rows, VISIBLE_ROWS)
        outer.addWidget(self._table)

        self._kept_heading: QLabel | None = None
        self._kept_labels: list[ElidedLabel | QLabel] = []
        kept = [delete_part.kept_text(item, plan.layout.repo_root) for item in plan.kept]
        if kept:
            self._kept_heading = QLabel(KEPT_HEADING)
            outer.addWidget(self._kept_heading)
            shown = kept[:KEPT_SHOWN]
            if len(kept) > KEPT_SHOWN:
                shown.append(f"and {len(kept) - KEPT_SHOWN} more")
            for text in shown:
                label = ElidedLabel(text, mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
                self._kept_labels.append(label)
                outer.addWidget(label)

        self._consequences: list[QLabel] = [_Wrapped(delete_part.PLACED_PARTS_TEXT)]
        if plan.last_part:
            self._consequences.append(_Wrapped(delete_part.last_part_text(plan.library)))
        for label in self._consequences:
            outer.addWidget(label)

        # Notes: a committed part has one muted sentence (the backup, and Git keeps the part); an uncommitted one has the
        # muted backup sentence and the amber line that only the backup keeps it
        self._notes: list[QLabel] = []
        if plan.uncommitted:
            self._add_note(delete_part.BACKUP_NOTE, muted=True, outer=outer)
            self._add_note(f"⚠ {delete_part.NOT_COMMITTED_NOTE}", muted=False, outer=outer)
        else:
            note = delete_part.COMMITTED_NOTE if can_undo else delete_part.COMMITTED_NO_UNDO_NOTE
            self._add_note(note, muted=True, outer=outer)
        if checkout_text:
            self._add_note(f"⚠ {checkout_text}", muted=False, outer=outer)
        self._kicad_note: QLabel | None = None
        self._outer = outer

        self._buttons = QDialogButtonBox()
        self._delete = QPushButton(DELETE_TEXT)
        self._keep = QPushButton(KEEP_TEXT)
        self._buttons.addButton(self._delete, QDialogButtonBox.ButtonRole.AcceptRole)
        self._buttons.addButton(self._keep, QDialogButtonBox.ButtonRole.RejectRole)
        self._delete.setStyleSheet(destructive_button_qss())
        self._delete.setAutoDefault(False)
        self._delete.setDefault(False)
        self._keep.setAutoDefault(True)
        self._keep.setDefault(True)
        # The red button's style sheet pads it by 8 px, so with the Windows 11 style or a scaled screen it needs more than
        # ROW_PX; the window adds up minimum heights, so both buttons are given what the red one needs (or text is cut)
        theme.fit_button_heights(ROW_PX, self._delete, self._keep)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        outer.addWidget(self._buttons)
        self._keep.setFocus()

        self.resize(OPEN_WIDTH, self._height_for(OPEN_WIDTH))

    # -- public -----------------------------------------------------------------------------------------------

    def plan(self) -> DeletePlan:
        return self._plan

    def deleted(self) -> bool:
        """True only after a click on Delete Part: Enter, Esc, the close box and Ctrl+Return answer Keep Part or nothing."""
        return self.result() == QDialog.DialogCode.Accepted

    def delete_button(self) -> QPushButton:
        return self._delete

    def keep_button(self) -> QPushButton:
        return self._keep

    def table(self) -> QTableWidget:
        return self._table

    def lead_text(self) -> str:
        """The whole lead sentence (the label shows it elided when it does not fit)."""
        return self._lead.full_text()

    def rows(self) -> list[tuple[str, str]]:
        """The table as (What, Where)."""
        return [
            (self._table.item(row, 0).text(), self._table.item(row, 1).text()) for row in range(self._table.rowCount())
        ]

    def kept_lines(self) -> list[str]:
        """The Files that stay lines as shown (at most three, then `and {k} more`); empty when nothing stays."""
        return [label.full_text() if isinstance(label, ElidedLabel) else label.text() for label in self._kept_labels]

    def consequence_texts(self) -> list[str]:
        return [label.text() for label in self._consequences]

    def note_texts(self) -> list[str]:
        """The notes in reading order, the amber ones with their warning sign (the KiCad line last once it is known)."""
        return [label.text() for label in self._notes]

    def set_kicad_open(self):
        """The check found KiCad running: one amber line is added. Nothing is refused for it (research D4)."""
        if self._kicad_note is not None:
            return
        self._kicad_note = self._add_note(f"⚠ {KICAD_OPEN_TEXT}", muted=False, outer=self._outer, before=self._buttons)
        self.resize(self.width(), max(self.height(), self._height_for(self.width())))

    def summary_text(self) -> str:
        """Everything the window says, in reading order, joined by newlines (tests read it)."""
        lines = [self.lead_text(), DELETED_HEADING]
        lines.extend(f"{what}: {where}" for what, where in self.rows())
        if self._kept_heading is not None:
            lines.append(KEPT_HEADING)
            lines.extend(self.kept_lines())
        lines.extend(self.consequence_texts())
        lines.extend(self.note_texts())
        return "\n".join(lines)

    def _height_for(self, width: int) -> int:
        """The height the content needs at this width (wrapped lines make it taller than the size hint says)."""
        layout = self.layout()
        layout.invalidate()
        layout.activate()
        return max(layout.totalHeightForWidth(width), self.minimumSizeHint().height())

    # -- building ---------------------------------------------------------------------------------------------

    def _add_note(self, text: str, *, muted: bool, outer: QVBoxLayout, before=None) -> QLabel:
        label = _Wrapped(text)
        label.setStyleSheet(f"color: {theme.MUTED if muted else theme.AMBER};")
        if before is None:
            outer.addWidget(label)
        else:
            outer.insertWidget(outer.indexOf(before), label)
            label.show()  # a widget added to a shown window is only shown on the next turn; the height is read now
        self._notes.append(label)
        return label
