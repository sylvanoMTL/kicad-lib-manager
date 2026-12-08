"""The Already installed box of the import window (Phase 22, plans 20 and 21; D-09 to D-12; UI-SPEC section 7).

The box sits at the top of the import window's left column and is shown only when the part the import would add is
already in the target library. It says so, and it holds the one tick that turns the import into a replace:
`Replace the installed part`. The tick is never set by the app: only a click sets it, and the window clears it again
when the part, the target library or the package changes. Nothing here reads or writes the collection; the window
builds the plan and hands the box the ReplaceInfo it wants shown, so the box decides nothing.

The box remembers the Keep mine ticks the user changed, by key, until clear(); an empty mapping means every default
(plan 22-21 puts the table of what differs into this box and calls set_keep from its tick boxes).
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QVBoxLayout

from ..importer import replace as replace_text
from ..importer.replace import ReplaceInfo
from . import theme
from .import_result import WrappedLabel

TICK_TEXT = "Replace the installed part"  # public: the tests, the help page and the focus target name the tick with it
EXPLAIN_TEXT = (
    "Replace changes the symbol, the footprint and the 3D model of this part, and deletes files no other part uses."
)
_FRAME_QSS = f"QFrame#replaceBox {{ background-color: {theme.SURFACE_HEADER}; border: 1px solid {theme.BORDER}; }}"


class ReplaceBox(QFrame):
    """The heading, the tick and the muted lines of the replace offer; hidden until the window shows it."""

    toggled = Signal(bool)  # the user clicked the tick (never emitted by clear() or by the window's own calls)
    keep_changed = Signal()  # the user changed a Keep mine tick

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("replaceBox")
        self.setStyleSheet(_FRAME_QSS)
        self._active = False
        self._keep: dict[str, bool] = {}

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
        self._check.clicked.connect(self.toggled)
        lay.addWidget(self._check)
        self._explain = self._line(EXPLAIN_TEXT, theme.MUTED)
        lay.addWidget(self._explain)
        self._uncommitted = self._line("", theme.AMBER)
        lay.addWidget(self._uncommitted)
        self._notes: list[WrappedLabel] = []
        self._notes_layout = QVBoxLayout()
        self._notes_layout.setContentsMargins(0, 0, 0, 0)
        self._notes_layout.setSpacing(theme.SP_SM)
        lay.addLayout(self._notes_layout)
        self._uncommitted.hide()
        self.hide()

    @staticmethod
    def _line(text: str, color: str) -> WrappedLabel:
        label = WrappedLabel()
        label.setText(text)
        label.setStyleSheet(f"color: {color};")
        return label

    # -- what the window shows ---------------------------------------------------------------------------------

    def show_installed(self, part: str, library: str, uncommitted: bool = False):
        """Show the box for a part the library holds; the tick keeps its state (it is the user's, never the app's)."""
        self._heading.setText(replace_text.installed_heading(part, library))
        self._set_uncommitted(part, uncommitted)
        self._active = True
        self.show()

    def show_info(self, info: ReplaceInfo | None):
        """Show what a built replace plan says about the part; None (a plain import's plan) shows no extra line."""
        for label in self._notes:
            self._notes_layout.removeWidget(label)
            label.hide()
            label.setParent(None)
            label.deleteLater()
        self._notes = []
        if info is None:
            return
        self._set_uncommitted(info.part, info.uncommitted)
        if info.mpn_differs:
            self._add_note(f"⚠ {replace_text.MPN_DIFFERS_TEXT}", theme.AMBER)
        elif info.identical and not info.differences:
            self._add_note(replace_text.NOTHING_DIFFERS_TEXT, theme.MUTED)
        elif info.details_only:
            self._add_note(replace_text.DETAILS_ONLY_TEXT, theme.MUTED)

    def _set_uncommitted(self, part: str, uncommitted: bool):
        self._uncommitted.setText(f"⚠ {replace_text.not_committed_text(part)}" if uncommitted else "")
        self._uncommitted.setVisible(uncommitted)

    def _add_note(self, text: str, color: str):
        label = self._line(text, color)
        self._notes.append(label)
        self._notes_layout.addWidget(label)

    def clear(self):
        """Untick, forget the kept fields and hide the box, without telling anyone (the window decides what follows)."""
        self._check.blockSignals(True)
        try:
            self._check.setChecked(False)
        finally:
            self._check.blockSignals(False)
        self._keep = {}
        self.show_info(None)
        self._uncommitted.hide()
        self._active = False
        self.hide()

    def forget_kept(self):
        """Drop the Keep mine ticks the user changed: every row is at its default again."""
        self._keep = {}

    # -- what the window reads ---------------------------------------------------------------------------------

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

    def heading_text(self) -> str:
        return self._heading.text()
