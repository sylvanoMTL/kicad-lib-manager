"""The Now / After dialog every KiCad path-variable caller shows (Phase 19-02, D-09 and D-10).

It takes plain data (the rows, the library folder, the path of KiCad's settings file and the catalog libraries by
variable) and imports nothing from the main window's module. It is window-modal over the window the step started
from (the caller uses open()). `changed()` is True only after a click on Change Variables: Enter, Esc and the close box
answer No; Ctrl+Return does nothing.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from . import theme
from .import_result import ElidedLabel
from .object_names import named_widgets

QUESTION = "question"
ALREADY_RIGHT = "already_right"

QUESTION_TITLE = "Change KiCad path variables?"
ALREADY_RIGHT_TITLE = "KiCad Path Variables"
CHANGE_TEXT = "Change Variables"
KEEP_TEXT = "Keep Current Variables"
CLOSE_TEXT = "Close"
NOT_SET_TEXT = "not set"
NOT_SET_TIP = "KiCad has no value for this variable yet."
SETTINGS_FILE_LABEL = "KiCad settings file:"
NOT_NEEDED_TEXT = "Not needed for Install Part or Generate Tables; your answer does not undo anything they did."
ALREADY_RIGHT_TEXT = "KiCad already uses these folders."

COLLECTION_LEAD = "Point KiCad at this library folder?"
ONE_LIBRARY_LEAD = "Point KiCad at the {name} libraries?"
SEVERAL_LIBRARIES_LEAD = "Point KiCad at your catalog libraries?"
ALREADY_RIGHT_LEAD = "KiCad path variables for this library folder"
COLLECTION_CONSEQUENCE = "After KiCad restarts, all your KiCad projects use the libraries in this folder."
CATALOG_CONSEQUENCE = "After KiCad restarts, all your KiCad projects find the {name} libraries in {folder}."
MORE_LIBRARIES_CONSEQUENCE = (
    "After KiCad restarts, all your KiCad projects also find {n} more {libraries} added from the catalog."
)

COLLECTION_VARS = ("KICAD_LIB_GITHUB", "CUSTOM_3DMODEL_DIR")
FOLDER_CHARS = 48  # longest folder of a catalog consequence line
MAX_CATALOG_LINES = 3
VISIBLE_ROWS = 6  # table rows shown before the table scrolls
ROW_PX = 28
MIN_WIDTH = 560
OPEN_WIDTH = 640


def elide_middle(text: str, limit: int) -> str:
    """The text, or its head and tail around '...' when it is longer than limit (limit in all)."""
    if len(text) <= limit:
        return text
    keep = max(limit - 3, 2)
    head = (keep + 1) // 2
    tail = keep - head
    return text[:head] + "..." + (text[len(text) - tail:] if tail else "")


@dataclass(frozen=True)
class PathVarsCopy:
    """The words of one dialog: title, lead, folder line ('' for none) and the consequence lines with their tooltips."""

    title: str
    lead: str
    folder: str
    consequences: tuple[tuple[str, str], ...]
    show_not_needed: bool


def path_vars_copy(
    variant: str,
    rows: Sequence[tuple[str, object, str]],
    folder: str,
    libraries: Mapping[str, tuple[str, str]],
) -> PathVarsCopy:
    """The lead, folder line and consequence lines the rules of the UI-SPEC give for these rows; no Qt."""
    if variant == ALREADY_RIGHT:
        return PathVarsCopy(
            ALREADY_RIGHT_TITLE, ALREADY_RIGHT_LEAD, folder, ((ALREADY_RIGHT_TEXT, ""),), False
        )
    if variant != QUESTION:
        raise ValueError(f"unknown path-variables variant: {variant!r}")

    collection = any(name in COLLECTION_VARS for name, _now, _after in rows)
    # The catalog libraries in table order: one (name, folder) per library, however many variables it has
    catalog: list[tuple[str, str]] = []
    for name, _now, after in rows:
        if name in COLLECTION_VARS:
            continue
        library = libraries.get(name, (name, after))
        if library not in catalog:
            catalog.append(library)

    consequences: list[tuple[str, str]] = []
    if collection or not catalog:
        lead, shown_folder = COLLECTION_LEAD, folder
        consequences.append((COLLECTION_CONSEQUENCE, ""))
    elif len(catalog) == 1:
        lead, shown_folder = ONE_LIBRARY_LEAD.format(name=catalog[0][0]), catalog[0][1]
    else:
        lead, shown_folder = SEVERAL_LIBRARIES_LEAD, ""
    for name, library_folder in catalog[:MAX_CATALOG_LINES]:
        text = CATALOG_CONSEQUENCE.format(name=name, folder=elide_middle(library_folder, FOLDER_CHARS))
        consequences.append((text, library_folder))
    more = len(catalog) - MAX_CATALOG_LINES
    if more > 0:
        libraries_word = "library" if more == 1 else "libraries"
        consequences.append((MORE_LIBRARIES_CONSEQUENCE.format(n=more, libraries=libraries_word), ""))
    return PathVarsCopy(QUESTION_TITLE, lead, shown_folder, tuple(consequences), True)


@named_widgets(
    "pathVarsDialog",
    {
        "_lead": "pathVarsLead", "_folder": "pathVarsFolder", "_table": "variablesTable",
        "_settings_label": "settingsFile", "_buttons": "answerButtons", "_change": "changeButton",
        "_keep": "keepButton", "_close": "closeButton",
    },
)
class PathVarsDialog(QDialog):
    def __init__(
        self,
        rows: Sequence[tuple[str, object, str]],
        *,
        variant: str = QUESTION,
        folder: str,
        settings_file: str,
        libraries: Mapping[str, tuple[str, str]] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.variant = variant
        copy = path_vars_copy(variant, rows, folder, libraries or {})
        self._copy = copy
        self._settings_file = settings_file
        self.setWindowTitle(copy.title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(MIN_WIDTH)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        head = QVBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(theme.SP_XS)
        self._lead = QLabel(copy.lead)
        self._lead.setTextFormat(Qt.TextFormat.PlainText)
        lead_font = self._lead.font()
        lead_font.setPointSize(theme.HEADING_PT)
        lead_font.setBold(True)
        self._lead.setFont(lead_font)
        head.addWidget(self._lead)
        self._folder = ElidedLabel(copy.folder, mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._folder.setFont(self._mono_font())
        self._folder.setVisible(bool(copy.folder))
        head.addWidget(self._folder)
        outer.addLayout(head)

        self._table = self._build_table(rows)
        outer.addWidget(self._table)

        self._consequences: list[QLabel] = []
        for text, tip in copy.consequences:
            label = QLabel(text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            if tip:
                label.setToolTip(tip)
            self._consequences.append(label)
            outer.addWidget(label)

        settings_row = QHBoxLayout()
        settings_row.setContentsMargins(0, 0, 0, 0)
        settings_row.setSpacing(theme.SP_XS)
        settings_label = QLabel(SETTINGS_FILE_LABEL)
        settings_label.setTextFormat(Qt.TextFormat.PlainText)
        settings_label.setStyleSheet(f"color: {theme.MUTED};")
        settings_row.addWidget(settings_label)
        self._settings_label = ElidedLabel(settings_file, mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._settings_label.setFont(self._mono_font())
        self._settings_label.setStyleSheet(f"color: {theme.MUTED};")
        settings_row.addWidget(self._settings_label, 1)
        outer.addLayout(settings_row)

        if copy.show_not_needed:
            note = QLabel(NOT_NEEDED_TEXT)
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {theme.MUTED};")
            outer.addWidget(note)

        self._buttons = QDialogButtonBox()
        self._change = None
        self._keep = None
        self._close = None
        if variant == QUESTION:
            self._change = self._buttons.addButton(CHANGE_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
            self._keep = self._buttons.addButton(KEEP_TEXT, QDialogButtonBox.ButtonRole.RejectRole)
            self._change.setAutoDefault(False)
            self._change.setDefault(False)
            first = self._keep
        else:
            self._close = self._buttons.addButton(CLOSE_TEXT, QDialogButtonBox.ButtonRole.RejectRole)
            first = self._close
        first.setDefault(True)
        for button in self._buttons.buttons():
            button.setMinimumHeight(ROW_PX)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        outer.addWidget(self._buttons)
        first.setFocus()

        self.resize(OPEN_WIDTH, self.sizeHint().height())

    # ── public ──────────────────────────────────────────────────────────────

    def rows(self) -> list[tuple[str, str, str]]:
        """The table as (variable, Now text, After text); an unset Now reads 'not set'."""
        return [
            (self._table.item(row, 0).text(), self._table.item(row, 1).text(), self._table.item(row, 2).text())
            for row in range(self._table.rowCount())
        ]

    def lead_text(self) -> str:
        return self._lead.text()

    def folder_text(self) -> str:
        """The full folder of the folder line; '' when the line is not shown."""
        return self._folder.full_text() if self._copy.folder else ""

    def consequence_texts(self) -> list[str]:
        return [label.text() for label in self._consequences]

    def settings_file_text(self) -> str:
        return self._settings_file

    def summary_text(self) -> str:
        """The dialog's lines in reading order, joined by newlines."""
        lines = [self.lead_text()]
        if self._copy.folder:
            lines.append(self._copy.folder)
        lines.extend(f"{name}: {now} -> {after}" for name, now, after in self.rows())
        lines.extend(self.consequence_texts())
        lines.append(f"{SETTINGS_FILE_LABEL} {self._settings_file}")
        if self._copy.show_not_needed:
            lines.append(NOT_NEEDED_TEXT)
        return "\n".join(lines)

    def change_button(self):
        return self._change

    def keep_button(self):
        return self._keep

    def close_button(self):
        return self._close

    def table(self) -> QTableWidget:
        return self._table

    def changed(self) -> bool:
        """True only after a click on Change Variables."""
        return self.variant == QUESTION and self.result() == QDialog.DialogCode.Accepted

    # ── building ────────────────────────────────────────────────────────────

    @staticmethod
    def _mono_font() -> QFont:
        return QFont(theme.MONO_FAMILY, theme.MONO_PT)

    def _build_table(self, rows: Sequence[tuple[str, object, str]]) -> QTableWidget:
        table = QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(["Variable", "Now", "After"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setWordWrap(False)
        table.setShowGrid(False)
        table.setSortingEnabled(False)
        table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(ROW_PX)
        header = table.horizontalHeader()
        header.setSectionsClickable(False)
        header.setHighlightSections(False)
        header.setFixedHeight(ROW_PX)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for row, (name, now, after) in enumerate(rows):
            table.setItem(row, 0, self._cell(name))
            shown = self._now_text(now)
            table.setItem(row, 1, self._cell(shown) if shown is not None else self._unset_cell())
            table.setItem(row, 2, self._cell(after))
        table.setFixedHeight(ROW_PX + min(len(rows), VISIBLE_ROWS) * ROW_PX + 2 * table.frameWidth())
        return table

    @staticmethod
    def _now_text(now: object) -> str | None:
        """The text of a Now value, or None for 'not set'. KiCad's settings file is hand-editable, so
        the value may be any JSON value: text shows as it is, anything else as its text, None and ''
        as not set."""
        if now is None or now == "":
            return None
        return now if isinstance(now, str) else str(now)

    def _cell(self, text: str) -> QTableWidgetItem:
        item = QTableWidgetItem(text)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setToolTip(text)
        item.setFont(self._mono_font())
        return item

    @staticmethod
    def _unset_cell() -> QTableWidgetItem:
        item = QTableWidgetItem(NOT_SET_TEXT)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setToolTip(NOT_SET_TIP)
        item.setForeground(QBrush(QColor(theme.MUTED)))
        return item
