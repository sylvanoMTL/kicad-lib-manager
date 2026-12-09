"""The two parts Undo This Commit adds to the History window: the question page and the rows of its result (plan 22-31, D-17).

The question names the commit, what would change part by part and what that means, and has two buttons: **Keep Commit** is
the default and the first focus, **Undo Commit** answers only a click (or Tab to it and Space). Nothing is undone here: the
page only asks, and the History window starts the work.

The window reaches the undo itself through UndoCore, which the main window fills. This module is read by the User Guide and so
by the windows that commit, which must never reach a module that talks to the remote (tests/test_catalog_layering.py). Every
text that comes from a commit or a file is shown as plain text.
"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import gittexts
from ..counts import names
from ..models import Severity
from . import theme
from .delete_part_dialog import ROW_PX, what_where_table
from .import_result import OPEN_ROWS_MAX, ElidedLabel, ListToggle, WrappedLabel, _heading
from .path_text import plain_tip

HEADING_TEXT = "Undo this commit?"
CHANGES_HEADING = "What will change"
UNDO_TEXT = "Undo Commit"
KEEP_TEXT = "Keep Commit"
KEEP_TIP = "Go back to the list. Nothing is changed."
UNDO_TIP = "Add the new commit that gives these files their earlier version again."
MISSING_SYMBOL = "KiCad projects that use {parts} will show a missing symbol."
KICAD_OPEN_TEXT = (
    "KiCad is open and may hold a copy of these files from before the undo. "
    "Close its Symbol Editor and Footprint Editor first, or they can write that copy back."
)
VISIBLE_ROWS = 8  # more rows than this scroll inside the table
LEAST_ROWS = 3  # the table gives way to the notes below it down to this many rows
OUTPUT_LINES = 5  # what Git said is at most 8 lines; more than this scroll inside the box
BUTTON_PX = 28
_LOOK = {
    Severity.ERROR: ("✖ ", theme.ERROR_TINT, theme.ERROR),
    Severity.WARNING: ("⚠ ", theme.AMBER_TINT, theme.AMBER),
    Severity.SUCCESS: ("✓ ", theme.SUCCESS_TINT, theme.SUCCESS),
}


@dataclass(frozen=True)
class UndoCore:
    """What the History window needs to undo a commit.

    plan(root, id) and undo(root, id) are gitundo's two functions; plan, checkout_text and kicad_running run off the GUI
    thread. refusal gives the reason why nothing may be undone right now (the tip of the button), or None. checkout_text gives
    the sentence about a KiCad that reads another folder, or None.
    """

    plan: Callable
    undo: Callable
    refusal: Callable[[], str | None] = lambda: None
    has_remote: Callable[[], bool] = lambda: False
    checkout_text: Callable[[], str | None] = lambda: None
    kicad_running: Callable[[], object] = lambda: False


def _plain(label: QLabel) -> QLabel:
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def _wrapped(color: str = "") -> WrappedLabel:
    label = WrappedLabel()
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    if color:
        label.setStyleSheet(f"color: {color};")
    return label


class _Scroller(QScrollArea):
    """Its content in a frameless area that scrolls up and down only, when there is too little height for it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(QWidget())


class UndoPage(QWidget):
    """The question, and the running line while the answer is carried out."""

    def __init__(self, parent=None):
        super().__init__(parent)
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(theme.SP_SM)
        self.scroll = _Scroller()
        page.addWidget(self.scroll, 1)
        outer = QVBoxLayout(self.scroll.widget())
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(theme.SP_SM)
        outer.addWidget(_plain(_heading(HEADING_TEXT)))
        self.title = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        outer.addWidget(self.title)
        self.meta = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self.meta.setStyleSheet(f"color: {theme.MUTED};")
        outer.addWidget(self.meta)
        outer.addWidget(_plain(QLabel(CHANGES_HEADING)))
        self._table_place = QVBoxLayout()
        self.table = None
        outer.addLayout(self._table_place, 100)  # up to its full height, then the empty rest
        self.body = _wrapped()
        self.missing = _wrapped()
        self.kicad_note = _wrapped(theme.AMBER)
        self.checkout_note = _wrapped(theme.AMBER)
        for label in (self.body, self.missing, self.kicad_note, self.checkout_note):
            outer.addWidget(label)
        outer.addStretch(1)

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        self.running = _plain(QLabel(gittexts.UNDO_RUNNING))
        bar.addWidget(self.running)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedSize(theme.SP_XL * 6, theme.SP_MD)
        bar.addWidget(self.progress)
        bar.addStretch(1)
        self.undo_button = QPushButton(UNDO_TEXT)
        self.undo_button.setToolTip(UNDO_TIP)
        self.keep_button = QPushButton(KEEP_TEXT)
        self.keep_button.setToolTip(KEEP_TIP)
        for button in (self.undo_button, self.keep_button):
            button.setAutoDefault(False)
            button.setMinimumHeight(BUTTON_PX)
            bar.addWidget(button)
        page.addLayout(bar)
        self.set_running(False)

    def ask(self, plan, title: str, meta: str, *, has_remote: bool, checkout: str | None):
        """Show the question for a plan (gitundo.UndoPlan); title and meta name the commit."""
        self.title.set_full_text(title)
        self.meta.set_full_text(meta)
        if self.table is not None:
            self._table_place.removeWidget(self.table)
            self.table.deleteLater()
        self.table = what_where_table(plan.effects, VISIBLE_ROWS, share_width=True)
        self.table.setObjectName("undoTable")
        full = self.table.height()
        self.table.setMinimumHeight(min(full, (1 + LEAST_ROWS) * ROW_PX + 2 * self.table.frameWidth()))
        self.table.setMaximumHeight(full)
        self.table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self._table_place.addWidget(self.table)
        sentences = [gittexts.UNDO_SAVED_AS_COMMIT, *([gittexts.UNDO_NOT_SENT] if has_remote else [])]
        self.body.setText(" ".join(sentences))
        removed = plan.removed_parts
        self.missing.setText(MISSING_SYMBOL.format(parts=names(list(removed), gittexts.UNDO_NAMES)))
        self.missing.setVisible(bool(removed))
        self.scroll.verticalScrollBar().setValue(0)
        self.kicad_note.hide()
        self.checkout_note.setText(f"⚠ {checkout}" if checkout else "")
        self.checkout_note.setVisible(bool(checkout))
        self.set_running(False)

    def set_kicad_open(self):
        """The check found KiCad running: one amber line. Nothing is refused for it."""
        self.kicad_note.setText(f"⚠ {KICAD_OPEN_TEXT}")
        self.kicad_note.show()

    def set_running(self, running: bool):
        self.running.setVisible(running)
        self.progress.setVisible(running)
        self.undo_button.setEnabled(not running)
        self.keep_button.setEnabled(not running)

    def rows(self) -> list[tuple[str, str]]:
        table = self.table
        return [] if table is None else [(table.item(row, 0).text(), table.item(row, 1).text()) for row in range(table.rowCount())]


class ResultRows(_Scroller):
    """The one place of the window that says how an undo ended or why there is none: a row, what follows it, and a Show box.

    As tall as what it says, up to the room the window gives it (set_room), then it scrolls: the list above keeps its place.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._room = 0
        self._layout = QVBoxLayout(self.widget())
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(theme.SP_XS)
        self._rows: list[WrappedLabel] = []
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setAccessibleName("Git output")
        mono = QFont(theme.MONO_FAMILY)
        mono.setPointSize(theme.MONO_PT)
        self.output.setFont(mono)
        self.output.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.output.setTabChangesFocus(True)
        self.output.setFixedHeight(self.output.fontMetrics().lineSpacing() * OUTPUT_LINES + 2 * theme.SP_SM)
        self.output.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.toggle = ListToggle(self.output, "Git output")
        self.toggle.toggled.connect(lambda _checked: self._fit())
        self._layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self._layout.addWidget(self.output)
        self.clear()

    def clear(self):
        for label in self._rows:
            self._layout.removeWidget(label)
            label.hide()
            label.deleteLater()
        self._rows = []
        self.toggle.hide()
        self.output.hide()
        self.hide()

    def show_result(self, text: str, level: Severity, output=()):
        """Replace what is shown by one row in the look of its level, with what Git said behind Show."""
        self.clear()
        self.add_row(text, level)
        lines = [line for line in output if line]
        if lines:
            self.output.setPlainText("\n".join(lines))
            self.toggle.set_rows(OPEN_ROWS_MAX + 1)  # closed at first, whatever the number of lines
            self._fit()

    def add_row(self, text: str, level: Severity):
        glyph, tint, edge = _LOOK.get(level, ("", theme.SURFACE, theme.BORDER))
        label = _wrapped()
        label.setObjectName("undoResult")
        label.setStyleSheet(
            f"QLabel#undoResult {{ background-color: {tint}; border: 1px solid {edge}; padding: {theme.SP_XS}px {theme.SP_SM}px; }}"
        )
        label.setText(glyph + text)
        label.setToolTip(plain_tip(text))
        self._layout.insertWidget(len(self._rows), label)
        self._rows.append(label)
        self.show()
        self._fit()

    def set_room(self, height: int):
        """The most height this area may take."""
        self._room = height
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        self._layout.invalidate()
        self._layout.activate()
        wanted = min(self._layout.totalHeightForWidth(self.viewport().width()), self._room)
        if self.height() != wanted:
            self.setFixedHeight(wanted)

    def texts(self) -> list[str]:
        return [label.text() for label in self._rows]
