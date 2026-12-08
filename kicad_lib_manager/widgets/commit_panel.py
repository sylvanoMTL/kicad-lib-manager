"""The commit panel of the Result view (Phase 6, D-01): branch, files, message, parent checkbox, Commit.

The panel owns layout and state only; it never starts git. It emits commit_requested, switch_requested
and file_activated, and the dialog runs the jobs. Every string that comes from git, a package or an
Issue is shown as plain text.
"""

import math

from PySide6.QtCore import QEvent, QMimeData, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeyEvent, QResizeEvent, QShowEvent, QTextCursor, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..importer.commit_gate import failure_lines, old_notes
from ..importer.commit_plan import (
    NOTE_ADDED, NOTE_CHANGED, CommitPlan, default_message, parent_only_preview, parent_preview, subject_of,
)
from ..importer.commit_step import MANUAL_LABEL, CommitOutcome, CommitProbe
from ..models import Issue, Severity
from . import theme
from .import_result import ElidedLabel, ListToggle, _heading, _plain_label
from .object_names import named_widgets

_FILES_ROWS = 6  # rows shown before the file list scrolls
_MESSAGE_LINES = 4  # fewest lines of the message box
_MESSAGE_MAX_LINES = 12  # most lines of the message box; a longer message scrolls inside
_COMMAND_MAX_LINES = 8  # most lines of the box with the command to finish by hand; a longer one scrolls inside
_PREVIEW_LINES = 3
_OUTPUT_LINES = 8  # lines of git output shown before the box scrolls
_EARLIER_SHOWN = 10  # earlier Custom commits listed before "...and k more"
_GATE_LINES_SHOWN = 10  # refusal lines listed before "...and k more"
_PARENT_TEXT = "Also record this version of Custom in the parent repository"
_COMMITTED_CUSTOM_ONLY = "Committed in Custom only"  # the button text after a partial result (D-17)
_MANUAL_PREFIX = "Finish it by hand"  # starts both manual labels (with and without the PowerShell words)
_WARNING_NOISE = "warning: in the working copy of"  # line-ending notices git prints for every file (Pitfall 6)
_GLYPHS = {Severity.SUCCESS: "✓ ", Severity.ERROR: "✖ ", Severity.WARNING: "⚠ "}
_STRIP_PREFIX = {"unavailable": "Commit unavailable: ", "refused": "Commit refused: ", "gated": "Commit refused: "}
IDENTITY_BUTTON_TEXT = "Git Name and Email..."  # the button of the no_identity strip (the window of plan 22-10)
_PARENT_ONLY_LABEL = "Commit in Parent Only"  # the button when only the parent repository can be committed (D-14)
_CHANGED_MARK = "changed since install"  # bare words; the row adds the parentheses
_ADDED_MARK = "added: linked by a committed part"
_DIRTY_MARK = "also changed before this import"
_DELETED_MARK = "deleted"  # bare word; the row adds the parentheses (MIG-04)
_DELETED_TOOLTIP = "Removed from Custom by this commit"
_CHANGED_HINT = (
    "⚠ Marked files changed after the install, or are committed because a committed part links them. "
    "Double-click one to see it."
)
_DIRTY_HINT = (
    "⚠ Amber files also contain uncommitted changes made before this import. "
    "They are committed too; double-click one to see them."
)


class _CommitFilesList(QListWidget):
    """The fixed list of files to commit. Enter activates the current row and stops there.

    A stock list view ignores Enter after activating, which would hand it to the dialog's default button.
    """

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            item = self.currentItem()
            if item is not None:
                self.itemActivated.emit(item)
            event.accept()
            return
        super().keyPressEvent(event)


def _wrapped_label() -> QLabel:
    """A plain wrapped label that never widens the layout it sits in."""
    label = _plain_label()
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def _muted_label() -> QLabel:
    label = _wrapped_label()
    label.setStyleSheet(f"color: {theme.MUTED};")
    return label


def _amber_label() -> QLabel:
    label = _wrapped_label()
    label.setStyleSheet(f"color: {theme.AMBER};")
    return label


def _mono_font() -> QFont:
    font = QFont(theme.MONO_FAMILY, theme.MONO_PT)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def _lines_height(box: QPlainTextEdit, lines: int) -> int:
    """The height of a plain-text box that shows `lines` lines, with its frame, margins and scroll bar."""
    metrics = box.fontMetrics()
    margins = int(box.document().documentMargin()) * 2
    return metrics.lineSpacing() * lines + margins + 2 * box.frameWidth() + box.horizontalScrollBar().sizeHint().height()


def _message_box_height(box: QPlainTextEdit, lines: int) -> int:
    """The height of the wrapping message box that shows `lines` lines: no scroll bar allowance, the box wraps."""
    margins = int(box.document().documentMargin()) * 2
    return box.fontMetrics().lineSpacing() * lines + margins + 2 * box.frameWidth()


def _outcome_tint(severities) -> str | None:
    """The background of the outcome strip: set by its strongest line (D-18)."""
    if Severity.ERROR in severities:
        return theme.ERROR_TINT
    if Severity.WARNING in severities:
        return theme.AMBER_TINT
    if Severity.SUCCESS in severities:
        return theme.SUCCESS_TINT
    return None


def _readonly_box(lines: int) -> QPlainTextEdit:
    box = QPlainTextEdit()
    box.setReadOnly(True)
    box.setFont(_mono_font())
    box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    box.setTabChangesFocus(True)
    box.setFixedHeight(_lines_height(box, lines))
    return box


def _fitting_height(box: QPlainTextEdit, fewest: int, most: int) -> int:
    """The height a wrapping box needs for its text: `fewest` to `most` visual lines (a long line counts as it wraps)."""
    document = box.document()
    layout = document.documentLayout()
    lines, text_height, block = 0, 0.0, document.begin()
    while block.isValid():
        text_height += layout.blockBoundingRect(block).height()  # lays the block out when it has no lines yet
        lines += max(1, block.lineCount())
        block = block.next()
    lines = max(lines, 1)
    line_height = max(text_height / lines, float(box.fontMetrics().lineSpacing()))  # real lines can be fractional
    shown = max(fewest, min(most, lines))
    margins = int(document.documentMargin()) * 2 + 2 * box.frameWidth()
    # one pixel more than the lines need: the box counts a line as visible only when its viewport is
    # strictly taller, and a text that fits must not get a scroll bar
    return math.ceil(line_height * shown) + margins + 1


class _CommandBox(QPlainTextEdit):
    """A command to copy: the whole command, wrapped where it must be, never shortened; a copy is exactly its text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(_mono_font())
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # no bar while everything fits: a bar that comes and goes with the height would wrap the text anew each time
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTabChangesFocus(True)

    def setPlainText(self, text: str):
        super().setPlainText(text)
        self._fit()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        if event.oldSize().width() != event.size().width():
            self._fit()

    def _fit(self):
        """As tall as the command at this width, up to _COMMAND_MAX_LINES; a longer one gets a scroll bar."""
        if self.viewport().width() < theme.SP_XL:
            return
        height = _fitting_height(self, 1, _COMMAND_MAX_LINES)
        if self.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff and (
            _fitting_height(self, 1, _COMMAND_MAX_LINES + 1) > height
        ):
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        if height != self.height():
            self.setFixedHeight(height)

    def createMimeDataFromSelection(self) -> QMimeData:
        # Qt's own copy turns a no-break space into a space, which names another folder
        data = QMimeData()
        data.setText(self.textCursor().selectedText().replace(" ", "\n"))
        return data


class _ManualStep(QWidget):
    """How to finish a commit by hand: the words that name the shell, and under them the command alone in its own box.

    Selecting everything in the box (a triple click, Ctrl+A) gives the command and nothing else (22-REVIEW-UI WR-07).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        self._words = _wrapped_label()
        self._words.setObjectName("manualWords")
        lay.addWidget(self._words)
        self._command = _CommandBox()
        self._command.setObjectName("manualCommand")
        self._command.setAccessibleName("Command to finish by hand")
        lay.addWidget(self._command)

    def set_step(self, words: str, command: str):
        self._words.setText(words)
        self._command.setPlainText(command)

    def text(self) -> str:
        """The words and the command as one line; "" when there is nothing to do by hand."""
        return f"{self._words.text()} {self.command()}".strip()

    def command(self) -> str:
        """The command as it must be typed."""
        return self._command.document().toRawText().replace(" ", "\n")

    def textInteractionFlags(self) -> Qt.TextInteractionFlag:
        return self._command.textInteractionFlags()


@named_widgets(
    "commitPanel",
    {
        "_title": "commitHeading", "_branch_label": "branchLine", "_parent_label": "parentBranchLine",
        "_strip": "statusStrip", "_switch_button": "switchToMainButton", "_gate_lines": "gateLines",
        "_old_label": "panelOldNote", "_open_check_button": "openCheckButton", "_identity_button": "identityButton",
        "_check_again_button": "checkAgainButton", "_files_heading": "commitFilesHeading",
        "_files_list": "commitFilesList", "_files_toggle": "commitFilesToggle", "_changed_hint": "changedHint",
        "_dirty_hint": "dirtyHint", "_other_label": "panelOtherLine", "_message_heading": "messageHeading",
        "_message": "commitMessage", "_parent_check": "parentOption", "_parent_reason": "parentReason",
        "_earlier_label": "earlierCommitsLine", "_preview_heading": "parentPreviewHeading",
        "_parent_preview": "parentPreview", "_blank_label": "blankMessageLine", "commit_button": "panelCommitButton",
        "_step": "stepLine", "_progress": "commitProgress", "_outcome_frame": "outcomeFrame",
        "_manual_label": "manualLine", "_output": "gitOutput",
    },
)
class CommitPanel(QWidget):
    """State machine: probing, then unavailable | refused | offer_switch | ready, then committing, then done | failed.

    offer_switch goes through switching and back to probing (the dialog probes again) or to offer_switch
    again when the switch failed. An outcome with nothing committed goes to probing and keeps its refusal
    text, git's output and the manual command on top until the next Commit, Check again or Switch click:
    the dialog probes again, and only a fresh probe can enable Commit once more (D-11, D-16, D-17).
    """

    commit_requested = Signal(str, bool)  # the message, whether to commit the Custom ref in the parent too
    switch_requested = Signal()
    file_activated = Signal(str)  # CommitFile.rel of a file that had changes before the import
    check_again_requested = Signal()  # the user wants the files and the atomic rule checked again (D-07, D-11)
    identity_requested = Signal()  # the user wants the Git Name and Email window (state no_identity, offered by the host)
    open_check_requested = Signal(str, str)  # rel_path of the symbol library and the part to show first (D-07)
    message_edited = Signal()  # the user typed in the message box (never emitted for a message the panel or its host set)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "probing"
        self._committed = False
        self._plan: CommitPlan | None = None
        self._activatable: set[str] = set()  # CommitFile.rel of the rows that show a diff on double-click
        self._probe: CommitProbe | None = None
        self._outcome_labels: list[QLabel] = []
        self._outcome_severities: list[Severity] = []
        self._pending_refusal: tuple[Issue, ...] = ()  # shown again on top of the next probe (D-11)
        self._pending_output: tuple[str, ...] = ()  # the output-box lines of that refusal (D-16, D-17)
        self._pending_manual: str = ""  # the command to finish by hand of that refusal, empty when none
        self._pending_words: str = ""  # the words over that command (which shell it is for)
        self._parent_wanted: bool | None = None  # the user's parent choice; None until the first probe
        self._updating = False  # True while the panel itself changes the parent box
        self._setting_message = False  # True while the panel or its host puts a message into the box
        self._message_typed = False  # True once the user typed over the message (a host stops rewriting it)
        self._outcome_held = False  # True while an outcome stays on show through the next probe (a window that commits again)
        self._sections: dict[str, list] = {}  # section name -> its widgets and layouts, in order (take_section)
        self._reasons_in_tree = False  # a host that lists the reasons itself (Commit Changes): no gate lines, no old notes here
        self._strip_extra = ""  # a host's sentence after a refusal (Commit Changes: Untick it to commit the others ...)
        self._identity_offered = False  # a host that can open the Git Name and Email window asked for its button

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_SM)
        # the Commit heading and the branch line share one row
        title_row = QHBoxLayout()
        title_row.setSpacing(theme.SP_MD)
        self._title = _heading("Commit")
        title_row.addWidget(self._title, 0, Qt.AlignmentFlag.AlignVCenter)
        self._branch_label = _wrapped_label()
        title_row.addWidget(self._branch_label, 1, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(title_row)
        self._parent_label = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._parent_label.hide()
        lay.addWidget(self._parent_label)

        strip_row = QHBoxLayout()
        strip_row.setSpacing(theme.SP_SM)
        self._strip = _wrapped_label()
        strip_row.addWidget(self._strip, 1)
        self._switch_button = QPushButton("Switch to main")
        self._switch_button.setAutoDefault(False)
        self._switch_button.setDefault(False)
        self._switch_button.clicked.connect(self._on_switch_clicked)
        self._switch_button.hide()
        strip_row.addWidget(self._switch_button, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(strip_row)

        self._gate_lines = _amber_label()  # one "Library / Part: rule" line per broken rule (D-06)
        self._gate_lines.hide()
        lay.addWidget(self._gate_lines)
        self._old_label = _amber_label()  # libraries that held failing parts before this import (D-02)
        self._old_label.hide()
        lay.addWidget(self._old_label)
        gate_row = QHBoxLayout()
        gate_row.setSpacing(theme.SP_SM)
        # all are secondary buttons: no style sheet, never the default (D-07, D-19)
        self._open_check_button = QPushButton("Open Check Atomic Parts…")
        self._identity_button = QPushButton(IDENTITY_BUTTON_TEXT)  # beside Check again in state no_identity (GIT-04)
        self._check_again_button = QPushButton("Check again")
        for button, slot in (
            (self._open_check_button, self._on_open_check_clicked),
            (self._identity_button, self._on_identity_clicked),
            (self._check_again_button, self._on_check_again_clicked),
        ):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.clicked.connect(slot)
            button.hide()
            gate_row.addWidget(button)
        gate_row.addStretch(1)
        lay.addLayout(gate_row)

        self._files_heading = _heading("Files to commit (0)")
        self._files_list = _CommitFilesList()
        self._files_toggle = ListToggle(self._files_list, "Files to commit")
        heading_row = QHBoxLayout()
        heading_row.setSpacing(theme.SP_SM)
        heading_row.addWidget(self._files_heading)
        heading_row.addWidget(self._files_toggle)
        heading_row.addStretch(1)
        lay.addLayout(heading_row)
        self._files_list.setAccessibleName("Files to commit")
        self._files_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._files_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._files_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._files_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._files_list.itemActivated.connect(self._on_item_activated)
        lay.addWidget(self._files_list)
        self._changed_hint = _amber_label()
        self._changed_hint.setText(_CHANGED_HINT)
        self._changed_hint.hide()
        lay.addWidget(self._changed_hint)
        self._dirty_hint = _amber_label()
        self._dirty_hint.setText(_DIRTY_HINT)
        self._dirty_hint.hide()
        lay.addWidget(self._dirty_hint)
        self._other_label = _muted_label()
        self._other_label.hide()
        lay.addWidget(self._other_label)

        self._message_heading = _heading("Message")
        lay.addWidget(self._message_heading)
        self._message = QPlainTextEdit()
        self._message.setAccessibleName("Commit message")
        self._message.setTabChangesFocus(True)
        self._message_height = 0  # the fixed height _fit_message last set; 0 before the first fit
        self._message.setFixedHeight(_message_box_height(self._message, _MESSAGE_LINES))
        lay.addWidget(self._message)

        self._parent_check = QCheckBox(_PARENT_TEXT)
        self._parent_check.setChecked(True)
        # a long branch name must not widen the Result view; the tooltip keeps the full text
        self._parent_check.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        lay.addWidget(self._parent_check)
        self._parent_reason = _amber_label()
        self._parent_reason.hide()
        lay.addWidget(self._parent_reason)
        self._earlier_label = _muted_label()
        self._earlier_label.hide()
        lay.addWidget(self._earlier_label)
        self._preview_heading = _muted_label()
        self._preview_heading.setText("Parent commit message (generated)")
        self._preview_heading.hide()
        lay.addWidget(self._preview_heading)
        self._parent_preview = _readonly_box(_PREVIEW_LINES)
        self._parent_preview.setAccessibleName("Parent commit message")
        self._parent_preview.setStyleSheet(f"color: {theme.MUTED};")
        self._parent_preview.hide()
        lay.addWidget(self._parent_preview)

        self._blank_label = _amber_label()
        self._blank_label.setText("Enter a commit message")
        self._blank_label.hide()
        lay.addWidget(self._blank_label)
        self.commit_button = QPushButton("Commit")
        # Enter inside the panel must never commit (PROJECT.md Safety, RESEARCH Pitfall 9)
        self.commit_button.setAutoDefault(False)
        self.commit_button.setDefault(False)
        self.commit_button.setStyleSheet(theme.PRIMARY_BUTTON_QSS)  # the one primary action here (D-19)
        self.commit_button.clicked.connect(self._on_commit_clicked)
        lay.addWidget(self.commit_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self._step_row = QWidget()
        step_lay = QHBoxLayout(self._step_row)
        step_lay.setContentsMargins(0, 0, 0, 0)
        step_lay.setSpacing(theme.SP_SM)
        self._step = _muted_label()
        step_lay.addWidget(self._step, 1)
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setFixedSize(theme.SP_XL * 8, theme.SP_MD)
        step_lay.addWidget(self._progress, 0)
        self._step_row.hide()
        lay.addWidget(self._step_row)

        # one strip holds every outcome line; its tint follows the strongest line (D-18)
        self._outcome_frame = QFrame()
        self._outcome_frame.setObjectName("outcomeStrip")
        self._outcome_layout = QVBoxLayout(self._outcome_frame)
        self._outcome_layout.setContentsMargins(0, 0, 0, 0)
        self._outcome_layout.setSpacing(theme.SP_XS)
        self._outcome_frame.hide()
        lay.addWidget(self._outcome_frame)
        self._manual_label = _ManualStep()
        self._manual_label.hide()
        lay.addWidget(self._manual_label)
        self._output = _readonly_box(_OUTPUT_LINES)
        self._output.setAccessibleName("Git output")
        self._output.hide()
        lay.addWidget(self._output)
        # extra height from a host collects below the last section instead of spreading the rows
        lay.addStretch(1)

        # the named groups a host can take whole (take_section); the layouts are the rows built above
        self._sections = {
            "header": [title_row, self._parent_label],
            "strip": [strip_row],
            "gate": [self._gate_lines, self._old_label, gate_row],
            "files": [heading_row, self._files_list, self._changed_hint, self._dirty_hint, self._other_label],
            "message": [self._message, self._blank_label],
            "parent": [
                self._parent_check, self._parent_reason, self._earlier_label, self._preview_heading, self._parent_preview,
            ],
            "step": [self._step_row],
            "outcome": [self._outcome_frame, self._manual_label, self._output],
        }

        self._message.textChanged.connect(self._refresh_parent_and_commit)
        self._message.textChanged.connect(self._fit_message)
        self._message.textChanged.connect(self._on_message_changed)
        self._parent_check.toggled.connect(self._on_parent_toggled)
        self._parent_check.toggled.connect(self._refresh_parent_and_commit)
        self._set_state("probing")

    # -- state API -------------------------------------------------------------------------------

    def take_commit_button(self) -> QPushButton:
        """Hand the Commit button to a host bar; the panel keeps driving it."""
        self.layout().removeWidget(self.commit_button)
        self.commit_button.hide()  # the host reparents it and shows it again
        return self.commit_button

    def take_section(self, name: str) -> QWidget:
        """Hand a named group of widgets (header, strip, gate, files, message, parent, step, outcome) to a host.

        The widgets leave the panel's column and come back in one container in the same order and spacing; the
        panel keeps driving them (visibility, texts, state). A panel that gives nothing away looks as before.
        """
        members = self._sections.pop(name)  # a section can be taken once
        box = QWidget()
        inner = QVBoxLayout(box)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(theme.SP_SM)
        column = self.layout()
        for member in members:
            if isinstance(member, QWidget):
                column.removeWidget(member)
                inner.addWidget(member)
            else:
                column.removeItem(member)
                inner.addLayout(member)
        if name == "message":
            column.removeWidget(self._message_heading)  # a host writes its own heading beside the box
            self._message_heading.hide()
            self._message.installEventFilter(self)  # the panel no longer resizes with the box: fit it on its own resize
        return box

    def tab_widgets(self) -> list[QWidget]:
        """The panel's focusable controls in the order a host puts them in its Tab chain (message to Check again)."""
        return [self._message, self._parent_check, self._open_check_button, self._identity_button, self._check_again_button]

    def offer_identity(self, offered: bool):
        """Show the Git Name and Email... button beside Check again while the state is no_identity.

        A host that can open that window asks for it; the others keep the look they had (the strip's sentence names
        the menu item). Emits identity_requested when the button is pressed; the host opens the window and, when it
        closes, checks again (the panel never starts Git).
        """
        self._identity_offered = offered
        self._identity_button.setVisible(offered and self._state == "no_identity")

    def set_title(self, text: str):
        """The heading of the header (a host with a window of its own names it)."""
        self._title.setText(text)

    def show_reasons_in_tree(self):
        """A host that lists the gate's reasons on its own rows: the panel shows no gate lines and no older-failure notes."""
        self._reasons_in_tree = True
        self._gate_lines.hide()
        self._old_label.hide()

    def set_strip_extra(self, text: str):
        """One more sentence after a refusal in the strip (the strip of a gated probe only); "" removes it."""
        if text != self._strip_extra:
            self._strip_extra = text
            self._apply_strip()

    def set_message_text(self, text: str, *, reset_typed: bool = False):
        """Put a generated message into the box and open it on its first line.

        Emits no message_edited and does not mark the message as typed over; reset_typed also forgets that the
        user typed (the next generated message may replace the box again).
        """
        self._setting_message = True
        try:
            self._message.setPlainText(text)
        finally:
            self._setting_message = False
        if reset_typed:
            self._message_typed = False
        self._open_message_on_subject()

    def message_typed(self) -> bool:
        """True once the user typed in the message box since the panel last showed a plan."""
        return self._message_typed

    def show_idle(self, *, keep_outcome: bool = False):
        """No plan to judge (a host with nothing ticked): no refusal, no strip, Commit off.

        keep_outcome leaves the outcome of the last commit on show, as begin_reprobe does.
        """
        self._probe = None
        self._outcome_held = keep_outcome and bool(self._outcome_labels)
        if not self._outcome_held:
            self._clear_outcome()
        self._drop_pending()
        self._branch_label.setStyleSheet("")
        self._set_state("idle")

    def state(self) -> str:
        return self._state

    def message(self) -> str:
        return self._message.toPlainText()

    def bump_parent(self) -> bool:
        return self._parent_check.isEnabled() and self._parent_check.isChecked()

    def committed(self) -> bool:
        return self._committed

    def outcome_lines(self) -> list[str]:
        """The outcome lines shown after a commit (or a failed switch), in order."""
        return [label.text() for label in self._outcome_labels]

    def show_plan(self, cplan: CommitPlan):
        """Fill the file list and pre-fill the message (D-18); the panel waits for the probe."""
        self._plan = cplan
        self._probe = None
        self._parent_wanted = None
        self._drop_pending()
        self._fill_files(cplan)
        self._dirty_hint.hide()
        self._changed_hint.hide()
        self._activatable = set()
        self._other_label.hide()
        self._setting_message = True
        try:
            self._message.setPlainText(default_message(cplan))
        finally:
            self._setting_message = False
        self._message_typed = False
        self._open_message_on_subject()
        self._branch_label.setText("Custom branch: checking...")
        self._branch_label.setStyleSheet("")
        self._outcome_held = False
        self._clear_outcome()
        self._set_state("probing")

    def begin_reprobe(self, cplan: CommitPlan | None = None, *, keep_outcome: bool = False):
        """Wait for a fresh probe without losing the message, the parent choice or a pending refusal (D-11).

        With a new plan only the file list is refreshed; it keeps the open or closed state the user set.
        keep_outcome leaves the outcome of a commit on show through this probe and the next one: a window that
        commits again shows what the last commit did until the user starts the next one.
        """
        if cplan is not None:
            self._plan = cplan
            self._fill_files(cplan, keep_state=True)
        self._probe = None
        self._branch_label.setText("Custom branch: checking...")
        self._branch_label.setStyleSheet("")
        self._outcome_held = keep_outcome and bool(self._outcome_labels)
        if not self._outcome_held:
            self._clear_outcome()
        self._show_pending()
        self._set_state("probing")

    def _fill_files(self, cplan: CommitPlan, keep_state: bool = False):
        """The file rows, their heading and the list height; a deleted file is marked from the start (MIG-04)."""
        files = self._files_list
        files.clear()
        for commit_file in cplan.files:
            if commit_file.deleted:
                text, tooltip = f"{commit_file.display} ({_DELETED_MARK})", _DELETED_TOOLTIP
            else:
                text, tooltip = commit_file.display, commit_file.display
            item = QListWidgetItem(text)
            item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)  # read-only, no check boxes
            item.setToolTip(tooltip)
            item.setData(Qt.ItemDataRole.UserRole, commit_file.rel)
            files.addItem(item)
        self._files_heading.setText(f"Files to commit ({files.count()})")
        row = files.sizeHintForRow(0) if files.count() else files.fontMetrics().height() + theme.SP_SM
        files.setFixedHeight(row * min(max(files.count(), 1), _FILES_ROWS) + 2 * files.frameWidth())
        self._files_toggle.set_rows(files.count(), keep_state=keep_state)
        if not files.count():
            files.hide()  # the heading says 0: no empty box under it

    def _take_settled_plan(self, settled: CommitPlan | None):
        """List the files the commit will hold, as the probe found them with Git, and propose their message.

        A removed file that Git never had is not part of a commit (22-REVIEW WR-01). A message the user typed stays.
        """
        shown = self._plan
        if settled is None or shown is None or settled is shown:
            return
        self._plan = settled
        if [f.rel for f in settled.files] != [f.rel for f in shown.files]:
            self._fill_files(settled, keep_state=True)
        before, after = default_message(shown), default_message(settled)
        if before != after and not self._message_typed and self._message.toPlainText() == before:
            self.set_message_text(after)

    def apply_probe(self, probe: CommitProbe):
        """Switch to the probe's state and show what it found."""
        self._take_settled_plan(probe.plan)
        self._probe = probe
        if not self._outcome_held:
            self._clear_outcome()
        if probe.state in ("refused", "unavailable"):
            self._drop_pending()  # the probe's own reason replaces the old refusal
        else:
            self._show_pending()
        self._show_custom_line(probe)
        self._show_gate(probe)
        # a collection with no parent repo has no parent option at all: nothing is shown and nothing is explained (ROOT-09)
        no_parent = probe.parent_mode == "none"
        self._parent_check.setVisible(not no_parent)
        if probe.parent_dir is not None and not no_parent:
            where = probe.parent_dir.as_posix()
            self._parent_label.set_full_text(
                f"Parent repo: {where} ({probe.parent_branch})" if probe.parent_branch else f"Parent repo: {where}"
            )
            self._parent_label.show()
        else:
            self._parent_label.hide()
        # the box is ticked on the first probe only; later probes keep the user's choice (REV-11)
        self._updating = True
        try:
            if probe.parent_ok:
                self._parent_check.setText(f"{_PARENT_TEXT} ({probe.parent_branch})".replace("&", "&&"))
                self._parent_check.setToolTip(f"{_PARENT_TEXT} ({probe.parent_branch})")
                if self._parent_wanted is None:
                    self._parent_wanted = True
                self._parent_check.setChecked(self._parent_wanted)
            else:
                self._parent_check.setText(_PARENT_TEXT)
                self._parent_check.setToolTip("")
                self._parent_check.setChecked(False)
        finally:
            self._updating = False
        if probe.state == "ready" and not probe.parent_ok and not no_parent:
            self._parent_reason.setText(f"Parent commit unavailable: {probe.parent_reason}")
            self._parent_reason.show()
        else:
            self._parent_reason.hide()
        self._mark_files(probe)
        count = probe.other_changes
        if count > 0:
            if count == 1:
                self._other_label.setText("1 other change in Custom stays uncommitted")
            else:
                self._other_label.setText(f"{count} other changes in Custom stay uncommitted")
        self._other_label.setVisible(count > 0)
        self._set_state(probe.state)

    def set_switching(self):
        """The dialog is switching Custom to main: the button is locked until the result comes back."""
        self._set_state("switching")

    def show_switch_failed(self, text: str):
        """Back to the offer after a failed switch: git's first line as the error, the rest in the output box."""
        lines = text.splitlines() or [text]
        self._clear_outcome()
        self._add_outcome_line(f"✖ {lines[0]}", theme.ERROR, Severity.ERROR)
        self._set_output(lines[1:])
        self._set_state("offer_switch")

    def set_committing(self):
        if self._outcome_held:  # the next commit starts: the last one's outcome goes
            self._outcome_held = False
            self._clear_outcome()
        self._step.setText("Committing...")
        self._set_state("committing")

    def set_step(self, text: str):
        if self._state == "committing":
            self._step.setText(text)

    def show_outcome(self, outcome: CommitOutcome):
        """Show what the commit did: done, failed after a partial success (D-03), or waiting for a fresh probe."""
        self._outcome_held = False
        self._clear_outcome()
        extra = self._render_issues(outcome.issues)
        output = outcome.output.splitlines()
        if not output:
            output = [line for line in extra if not line.startswith(_MANUAL_PREFIX)]
        self._set_output(output)
        # a parent-only bump (D-14) has no Custom commit; its parent commit counts as the commit
        self._committed = outcome.committed or (outcome.parent_only and outcome.parent_commit is not None)
        # the late-commit warning (D-12) and the parent-only failure carry a manual command too (D-16, D-17)
        manual, words = "", outcome.manual_label or MANUAL_LABEL
        if outcome.manual_command and (outcome.committed or outcome.parent_only):
            manual = outcome.manual_command
            self._manual_label.set_step(words, manual)
            self._manual_label.show()
        if self._committed:
            self._drop_pending()
            self._set_state("failed" if outcome.failed else "done")
        else:
            # nothing was committed: never show a stale "ready"; the dialog probes again (D-11, REV-10)
            # the refusal, git's output and the manual command are kept together and shown again (D-16, D-17)
            self._pending_refusal = tuple(outcome.issues)
            self._pending_output = tuple(output)
            self._pending_manual = manual
            self._pending_words = words
            self._set_state("probing")

    # -- internals -------------------------------------------------------------------------------

    def _open_message_on_subject(self):
        """Put the cursor and the view at the start, so the box opens on the subject line."""
        box = self._message
        box.moveCursor(QTextCursor.MoveOperation.Start)
        box.verticalScrollBar().setValue(0)

    def _fit_message(self):
        """Make the message box as tall as its message: _MESSAGE_LINES to _MESSAGE_MAX_LINES visual lines.

        The box wraps, so a long line counts as the lines it wraps to. Nothing is done until the box has
        a width (the first show fits it) and the fixed height only changes when the value does.
        """
        box = self._message
        if box.viewport().width() < theme.SP_XL:
            return
        height = _fitting_height(box, _MESSAGE_LINES, _MESSAGE_MAX_LINES)
        if height != self._message_height:
            self._message_height = height
            box.setFixedHeight(height)

    def _on_message_changed(self):
        if not self._setting_message:
            self._message_typed = True
            self.message_edited.emit()

    def eventFilter(self, watched, event):
        """Only installed once a host took the message box away: its own resize refits it (the panel's no longer does)."""
        if watched is self._message and event.type() == QEvent.Type.Resize:
            self._fit_message()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._fit_message()

    def showEvent(self, event: QShowEvent):
        super().showEvent(event)
        self._fit_message()

    def _drop_pending(self):
        """Forget the kept refusal, its git output and its manual command together."""
        self._pending_refusal = ()
        self._pending_output = ()
        self._pending_manual = ""

    def _show_pending(self):
        """Show the kept refusal, git's output and the manual command again; display only, Commit follows the probe."""
        self._render_issues(self._pending_refusal)
        self._set_output(self._pending_output)
        if self._pending_manual:
            self._manual_label.set_step(self._pending_words, self._pending_manual)
            self._manual_label.show()

    def _render_issues(self, issues) -> list[str]:
        """Outcome lines for issues; returns the detail lines of error issues, for the output box."""
        extra: list[str] = []
        for issue in issues:
            line = self._issue_line(issue)
            if line is None:
                continue
            text, color = line
            first, *rest = text.splitlines() or [""]
            if issue.severity is Severity.ERROR:
                extra.extend(rest)
                text = first
            else:  # the manual command has its own selectable line (D-16)
                text = "\n".join(line for line in (first, *rest) if not line.startswith(_MANUAL_PREFIX))
            self._add_outcome_line(f"{_GLYPHS.get(issue.severity, '')}{text}", color, issue.severity)
        return extra

    @staticmethod
    def _issue_line(issue: Issue):
        """(text, colour) of one outcome line, or None for a severity the panel does not show."""
        if issue.severity is Severity.SUCCESS:
            return issue.text, theme.SUCCESS
        if issue.severity is Severity.ERROR:
            return issue.text, theme.ERROR
        if issue.severity is Severity.WARNING:
            return issue.text, theme.AMBER
        if issue.severity is Severity.INFO:
            return issue.text, None
        return None

    def _add_outcome_line(self, text: str, color: str | None, severity: Severity):
        label = _wrapped_label()
        label.setText(text)
        label.setStyleSheet(f"color: {color};" if color else "")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._outcome_labels.append(label)
        self._outcome_severities.append(severity)
        self._outcome_layout.addWidget(label)
        self._tint_outcome_frame()

    def _tint_outcome_frame(self):
        """Show the strip with the tint of its strongest line. The object-name selector keeps the labels unstyled."""
        tint = _outcome_tint(self._outcome_severities)
        if tint:
            self._outcome_frame.setStyleSheet(
                f"QFrame#outcomeStrip {{ background-color: {tint}; padding: {theme.SP_SM}px; }}"
            )
        else:
            self._outcome_frame.setStyleSheet("")
        self._outcome_frame.setVisible(bool(self._outcome_labels))

    def _clear_outcome(self):
        for label in self._outcome_labels:
            self._outcome_layout.removeWidget(label)
            label.hide()
            label.setParent(None)
            label.deleteLater()
        self._outcome_labels = []
        self._outcome_severities = []
        self._tint_outcome_frame()
        self._manual_label.hide()
        self._manual_label.set_step("", "")
        self._set_output([])

    def _set_output(self, lines):
        """Git's output in the read-only box; the line-ending notices git prints for every file are left out."""
        kept = [line for line in lines if not line.startswith(_WARNING_NOISE)]
        self._output.setPlainText("\n".join(kept))
        self._output.setVisible(bool(kept))

    def _show_custom_line(self, probe: CommitProbe):
        """The branch line, decided from what the probe read and never from words in its reason (Nit 2)."""
        label = self._branch_label
        label.setStyleSheet("")
        if probe.branch:
            if probe.not_main:
                label.setText(f"Custom branch: {probe.branch} (not main)")
                label.setStyleSheet(f"color: {theme.AMBER};")
            elif probe.no_commits:
                label.setText(f"Custom branch: {probe.branch} (no commits yet)")
            else:
                label.setText(f"Custom branch: {probe.branch}")
        elif probe.detached or probe.head:
            label.setText(f"Custom is not on a branch (old commit {probe.head[:7]})" if probe.head else "Custom is not on a branch")
        else:
            label.setText("Custom branch: could not be read")

    def _show_gate(self, probe: CommitProbe):
        """The refusal lines and the two ways forward of a gated probe (D-06, D-07)."""
        gated = probe.state == "gated"
        gate = probe.gate
        lines = failure_lines(gate) if gated and gate is not None and gate.refused and not self._reasons_in_tree else []
        if len(lines) > _GATE_LINES_SHOWN:
            lines = [*lines[:_GATE_LINES_SHOWN], f"…and {len(lines) - _GATE_LINES_SHOWN} more"]
        self._gate_lines.setText("\n".join(lines))
        self._gate_lines.setVisible(bool(lines))
        self._check_again_button.setVisible(gated or probe.state == "no_identity")  # the way forward after the name is set
        self._identity_button.setVisible(self._identity_offered and probe.state == "no_identity")
        self._open_check_button.setVisible(gated and gate is not None and bool(gate.blocking))
        # older failures are only noted; they never touch Commit (D-02)
        notes = old_notes(gate) if gate is not None and probe.state in ("ready", "gated") and not self._reasons_in_tree else []
        self._old_label.setText("\n".join(notes))
        self._old_label.setVisible(bool(notes))

    def _mark_files(self, probe: CommitProbe):
        """Mark the rows: changed since the install, added because a committed part links it, or dirty before.

        A changed or added row that also had changes before the import says so in the same row; others are plain.
        """
        any_marked = any_dirty = any_deleted = False
        self._activatable = set()
        files = self._files_list
        stale = set(probe.stale)
        for row in range(files.count()):
            item = files.item(row)
            rel = item.data(Qt.ItemDataRole.UserRole)
            cfile = self._plan.files[row] if self._plan is not None and row < len(self._plan.files) else None
            if cfile is not None and cfile.deleted:
                # keeps the "(deleted)" text _fill_files set; a deleted file is never "changed after
                # the install" while absent (RESEARCH P-05), so it is never marked amber here
                any_deleted = True
                if rel is not None:
                    self._activatable.add(rel)
                continue
            display = cfile.display if cfile is not None else item.text()
            changed = cfile is not None and (cfile.note == NOTE_CHANGED or cfile.display in stale)
            added = cfile is not None and cfile.note == NOTE_ADDED
            dirty = rel in probe.dirty_before
            if changed or added:
                any_marked = True
                any_dirty = any_dirty or dirty
                glyph, mark = ("⚠", _CHANGED_MARK) if changed else ("+", _ADDED_MARK)
                if dirty:
                    item.setText(f"{glyph} {display} ({mark}; {_DIRTY_MARK})")
                else:
                    item.setText(f"{glyph} {display} ({mark})")
                item.setForeground(QBrush(QColor(theme.AMBER)))
                if changed:
                    first = f"{display} changed after the install."
                    last = "Double-click to see the change."
                else:
                    first = f"{display} is committed because a committed part links it."
                    last = "Double-click to see it."
                if dirty:
                    item.setToolTip(
                        f"{first} It also contains uncommitted changes made before this import, "
                        "which are committed too. Double-click to see both."
                    )
                else:
                    item.setToolTip(f"{first} {last}")
            elif dirty:
                any_dirty = True
                item.setText(f"⚠ {display}")
                item.setForeground(QBrush(QColor(theme.AMBER)))
                item.setToolTip(
                    f"{display} also contains uncommitted changes made before this import. "
                    "It is committed too; double-click to see them."
                )
            else:
                item.setText(display)
                item.setData(Qt.ItemDataRole.ForegroundRole, None)
                item.setToolTip(display)
            if rel is not None and (changed or added or dirty):
                self._activatable.add(rel)
        self._changed_hint.setVisible(any_marked)
        self._dirty_hint.setVisible(any_dirty)
        if any_marked or any_dirty or any_deleted:
            self._files_toggle.open()  # a marked file is never hidden

    def _apply_strip(self):
        """The strip text and look for the current state; the Switch to main button sits beside it."""
        state, probe = self._state, self._probe
        reason = probe.reason if probe is not None else ""
        if state == "probing":
            text, alert = "Checking Custom and the parent repo...", False
        elif state == "switching":
            text, alert = "Switching Custom to main...", False
        elif state in _STRIP_PREFIX:
            text, alert = f"⚠ {_STRIP_PREFIX[state]}{reason}", True
            if state == "gated" and self._strip_extra:
                text += self._strip_extra if self._strip_extra.startswith("\n") else f" {self._strip_extra}"
        elif state == "no_identity":
            text, alert = f"⚠ {reason}", True  # the sentence is the whole message: no prefix in front of it
        elif state == "offer_switch":
            text, alert = f"⚠ {reason} Switch to main before committing.".replace("  ", " "), True
        elif state == "ready" and probe is not None and probe.all_identical:
            text, alert = f"⚠ {probe.nothing_text}", True  # D-14
        else:
            self._strip.hide()
            return
        self._strip.setText(text)
        if alert:
            self._strip.setStyleSheet(
                f"background-color: {theme.AMBER_TINT}; color: {theme.AMBER}; padding: {theme.SP_SM}px;"
            )
        else:
            self._strip.setStyleSheet(f"color: {theme.MUTED};")
        self._strip.show()

    def _set_state(self, state: str):
        self._state = state
        editable = state in ("ready", "gated", "no_identity")  # a refused commit still lets the user prepare the message (D-06)
        self._message.setReadOnly(not editable)
        self._parent_check.setEnabled(editable and self._probe is not None and self._probe.parent_ok)
        self._switch_button.setVisible(state in ("offer_switch", "switching"))
        self._switch_button.setEnabled(state == "offer_switch")
        self._step_row.setVisible(state == "committing")
        if state == "probing":
            self._old_label.hide()
        if state != "gated":  # _show_gate decides what a gated probe shows
            self._gate_lines.hide()
            self._open_check_button.hide()
            if state != "no_identity":
                self._check_again_button.hide()
                self._identity_button.hide()
        self.commit_button.setText(
            {"committing": "Committing...", "done": "Committed", "failed": _COMMITTED_CUSTOM_ONLY}.get(state, "Commit")
        )
        self._apply_strip()
        self._refresh_parent_and_commit()

    def _refresh_parent_and_commit(self):
        """Rebuild what depends on the message and the checkbox: the parent preview, the blank line, Commit (D-19, D-20)."""
        probe, cplan = self._probe, self._plan
        locked_in = self._state in ("committing", "done", "failed")  # keep the layout steady once git has started
        show_parent = (
            probe is not None and cplan is not None and self._parent_check.isChecked()
            and (self._parent_check.isEnabled() or locked_in)
        )
        # every planned file already equals HEAD: only the parent's Custom ref can still be committed (D-14)
        parent_only = probe is not None and probe.all_identical
        if show_parent:
            self._earlier_label.setText(self._earlier_text(probe))
            subject = subject_of(self._message.toPlainText())
            if parent_only:
                preview = parent_only_preview(
                    subject, cplan.custom_rel, probe.gitlink_old, probe.head, probe.earlier,
                    listed=probe.earlier_listed,
                )
            else:
                preview = parent_preview(
                    subject, cplan.custom_rel, probe.gitlink_old, probe.earlier, listed=probe.earlier_listed
                )
            if self._parent_preview.toPlainText() != preview:
                self._parent_preview.setPlainText(preview)
        self._earlier_label.setVisible(show_parent and bool(self._earlier_label.text()))
        self._preview_heading.setVisible(show_parent)
        self._parent_preview.setVisible(show_parent)
        blank = not self._message.toPlainText().strip()
        self._blank_label.setVisible(self._state == "ready" and blank)
        ready = self._state == "ready" and not blank
        if parent_only:
            behind = bool(probe.head) and probe.gitlink_old != probe.head
            bump = self._parent_check.isEnabled() and self._parent_check.isChecked() and behind
            ready = ready and bump
            if self._state == "ready":
                self.commit_button.setText(_PARENT_ONLY_LABEL if bump else "Commit")
        self.commit_button.setEnabled(ready)

    @staticmethod
    def _earlier_text(probe: CommitProbe) -> str:
        """The D-13 block: the earlier Custom commits the parent bump also carries, capped at ten lines."""
        earlier = probe.earlier
        if not probe.earlier_listed:
            if probe.gitlink_old:
                return f"The earlier Custom commits since {probe.gitlink_old[:7]} could not be listed."
            return ""
        if not earlier:
            return ""
        noun = "commit" if len(earlier) == 1 else "commits"
        lines = [f"Parent bump also includes {len(earlier)} earlier Custom {noun}:"]
        lines.extend(f"- {short} {text}" for short, text in earlier[:_EARLIER_SHOWN])
        if len(earlier) > _EARLIER_SHOWN:
            lines.append(f"…and {len(earlier) - _EARLIER_SHOWN} more")
        return "\n".join(lines)

    def _on_parent_toggled(self, checked: bool):
        if not self._updating and self._parent_check.isEnabled():
            self._parent_wanted = checked

    def _on_commit_clicked(self):
        if self._state == "ready" and self.commit_button.isEnabled():
            self._drop_pending()
            self.commit_requested.emit(self._message.toPlainText(), self.bump_parent())

    def _on_check_again_clicked(self):
        if self._state in ("gated", "no_identity"):
            self._drop_pending()
            self.check_again_requested.emit()

    def _on_identity_clicked(self):
        if self._state == "no_identity" and self._identity_offered:
            self.identity_requested.emit()

    def _on_open_check_clicked(self):
        gate = self._probe.gate if self._probe is not None else None
        if self._state == "gated" and gate is not None and gate.blocking:
            first = gate.first_failure
            self.open_check_requested.emit(first.rel_path, first.part)

    def _on_switch_clicked(self):
        if self._state == "offer_switch":
            self._drop_pending()
            self.switch_requested.emit()

    def _on_item_activated(self, item: QListWidgetItem):
        rel = item.data(Qt.ItemDataRole.UserRole)
        if rel is not None and rel in self._activatable:
            self.file_activated.emit(rel)

