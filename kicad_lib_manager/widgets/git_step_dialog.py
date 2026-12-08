"""The step window of Check Remote, Push and Pull: the one progress and result surface of a network step (Phase 22-14 to 22-16).

A small window-modal window, titled by the action. While the step runs it shows the heading, an indeterminate bar, one
muted step line, the sign-in note and Cancel; after 15 s without an answer the step line adds that it is still waiting.
When the step ends the heading becomes the result line (a glyph and the sentence, in a block tinted by its level), an
optional Show box holds what Git said (at most 8 lines, already without any secret) and Close is the default. A Check
Remote that found its answer closes the window by itself after the main window has updated the menu, the status bar and
the log. No message box opens: this window is the one surface of these steps, and the log keeps the same sentence.

Cancel ends the Git process tree this app started (gitsync, procs) and the result is `Cancelled. Nothing was changed.`
(`Cancelled. Nothing was sent.` for Push; a Push cancelled after its commits began to be sent says it does not know
whether they arrived and points to Check Remote). A Pull is cancellable only until the update of the files begins: from
then on Cancel is disabled (`The update cannot be stopped halfway.`), Esc and the close box do nothing, and the app's own
close waits for the short update.
The close box and Esc act as Cancel while the step runs, so the window can be left only through Cancel. The work runs on
a daemon task off the GUI thread; the plain step lines cross to the GUI thread through a queued Qt signal. The window
never reads, shows or keeps a password or an access key: every text it gets passes gitaddress.shown first.
"""

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QResizeEvent
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLayout, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout,
)
from shiboken6 import isValid

from .. import gitaddress, gitsync, gittexts
from ..models import Severity
from . import theme
from .background import BackgroundTask, run_in_background
from .import_result import OPEN_ROWS_MAX, ListToggle
from .object_names import named_widgets
from .path_text import plain_tip

ACTIONS = {gittexts.STEP_CHECK: "Check Remote", gittexts.STEP_PUSH: "Push", gittexts.STEP_PULL: "Pull"}
CANCEL_TEXT = "Cancel"
CLOSE_TEXT = "Close"
CANCEL_TIP = "Stop this step. Nothing is changed."
PUSH_CANCEL_TIP = "Stop the push. If your commits had begun to be sent, Git > Check Remote shows whether they arrived."
CLOSE_TIP = "Close this window."
STILL_WAITING_SECONDS = 15.0
MIN_WIDTH = 440
OPEN_WIDTH = 480
GLYPH_OK = "✓ "
GLYPH_WARNING = "⚠ "
GLYPH_ERROR = "✖ "
_FIELD_MIN_HEIGHT = 28
_WORD_LIMIT = 48  # characters of one unbroken word (a host, an address, a file name) shown in a line; the whole text is the tooltip
_OUTPUT_LINES = 8


def squeeze(text: str, limit: int = _WORD_LIMIT) -> str:
    """text with every unbroken word longer than limit cut in the middle around "...", so a line never widens a window."""

    def cut(found: re.Match) -> str:
        word = found.group(0)
        keep = max(limit - 3, 0)
        head = (keep + 1) // 2
        return word[:head] + "..." + word[len(word) - (keep - head):]

    return re.sub(rf"\S{{{limit + 1},}}", cut, text)


@dataclass(frozen=True)
class SyncCore:
    """The functions the window calls; tests replace single fields with fakes (no Git in a window test).

    Each step function is called as fn(root, stop=callable, on_step=callable) and returns a gitsync.SyncOutcome; push is
    also given on_count=callable (the number of commits about to be sent, for the heading) and pull on_apply=callable
    (told right before the first file of Custom is written: Cancel ends there).
    clock is the time source of the still-waiting line (a test gives it a fake).
    """

    check_remote: Callable = gitsync.check_remote
    push: Callable | None = gitsync.push
    pull: Callable | None = gitsync.pull
    clock: Callable[[], float] = time.monotonic


class _StepRelay(QObject):
    """Carries a step line from the worker thread to the GUI thread: the signal is connected as a queued connection."""

    line = Signal(str)
    count = Signal(int)
    applying = Signal()


def _muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    label.setStyleSheet(f"color: {theme.MUTED};")
    return label


@named_widgets(
    "gitStepDialog",
    {
        "_heading": "stepHeading", "_progress": "stepProgress", "_step_label": "stepLine", "_scope": "stepScope",
        "_note": "signInNote", "_output": "gitOutput", "_show_toggle": "showOutputToggle",
        "_cancel_button": "cancelButton", "_close_button": "closeButton"
    },
)
class GitStepDialog(QDialog):
    """Window-modal step window. outcome_ready(SyncOutcome) is emitted once, when the step ends, before an automatic close."""

    outcome_ready = Signal(object)

    def __init__(
        self,
        root: Path,
        action: str,
        *,
        host: str = "the remote",
        count: int | None = None,
        scope: str = "",
        core: SyncCore | None = None,
        parent=None,
    ):
        super().__init__(parent)
        if action not in ACTIONS:
            raise ValueError(f"{action!r} is not a step of this window")
        self._root = Path(root)
        self._action = action
        self._host = gitaddress.shown(host) or "the remote"
        self._core = core or SyncCore()
        self._stop = threading.Event()
        self._task: BackgroundTask | None = None
        self._relay = _StepRelay(self)
        self._relay.line.connect(self._on_step, Qt.ConnectionType.QueuedConnection)
        self._relay.count.connect(self._on_count, Qt.ConnectionType.QueuedConnection)
        self._relay.applying.connect(self._on_applying, Qt.ConnectionType.QueuedConnection)
        self._applying = False
        self._extra_lines: list[QLabel] = []
        self._started_at = 0.0
        self._step_text = gittexts.contacting(self._host)
        self._slow = False
        self._ended = False
        self._outcome: gitsync.SyncOutcome | None = None
        self._fitting = False
        self.setWindowTitle(ACTIONS[action])
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(MIN_WIDTH)
        self._build_ui(count, scope)
        self.resize(OPEN_WIDTH, self.sizeHint().height())
        self._fit_height()
        self._slow_timer = QTimer(self)
        self._slow_timer.setInterval(1000)
        self._slow_timer.timeout.connect(self._check_slow)

    # -- layout ----------------------------------------------------------------------------------------

    def _build_ui(self, count: int | None, scope: str):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)  # the height follows the content, by _fit_height
        # the one Heading of the window and the focal point: the step while it runs, then the result line
        self._heading = QLabel(gittexts.running_heading(self._action, squeeze(self._host), count))
        self._heading.setObjectName("stepHeading")
        self._heading.setTextFormat(Qt.TextFormat.PlainText)
        self._heading.setWordWrap(True)
        self._heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        font = self._heading.font()
        font.setBold(True)
        font.setPointSize(theme.HEADING_PT)
        self._heading.setFont(font)
        outer.addWidget(self._heading)
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setFixedSize(theme.SP_XL * 8, theme.SP_MD)
        outer.addWidget(self._progress, 0, Qt.AlignmentFlag.AlignLeft)
        self._step_label = _muted()
        self._step_label.setObjectName("stepLine")
        outer.addWidget(self._step_label)
        # what a Push sends and to which repository (the user may never have used Git); gone when the step ends
        self._scope = _muted(gitaddress.shown(scope))
        self._scope.setObjectName("stepScope")
        self._scope.setToolTip(plain_tip(gitaddress.shown(scope)))
        self._scope.setVisible(bool(scope))
        outer.addWidget(self._scope)
        self._note = _muted(gittexts.SIGN_IN_NOTE)
        self._note.setObjectName("signInNote")
        outer.addWidget(self._note)

        # what Git said: a Show toggle and a read-only Mono box, only when there is something to show
        self._output = QPlainTextEdit()
        self._output.setReadOnly(True)
        self._output.setAccessibleName("Git output")
        mono = QFont(theme.MONO_FAMILY)
        mono.setPointSize(theme.MONO_PT)
        self._output.setFont(mono)
        self._output.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._output.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._output.setTabChangesFocus(True)
        self._output.setFixedHeight(self._output.fontMetrics().lineSpacing() * _OUTPUT_LINES + 2 * theme.SP_SM)
        self._output.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._output.hide()
        self._show_toggle = ListToggle(self._output, "Git output")
        # opening or closing the box changes the height the window needs (after the layout has seen the change)
        self._show_toggle.toggled.connect(lambda _checked: QTimer.singleShot(0, self._fit_height))
        outer.addWidget(self._show_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addWidget(self._output)

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        bar.addStretch(1)
        self._cancel_button = QPushButton(CANCEL_TEXT)
        self._cancel_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        cancel_tip = PUSH_CANCEL_TIP if self._action == gittexts.STEP_PUSH else CANCEL_TIP
        self._cancel_button.setToolTip(cancel_tip)
        self._cancel_button.setStatusTip(cancel_tip)
        self._cancel_button.setAutoDefault(True)
        self._cancel_button.setDefault(True)
        self._cancel_button.clicked.connect(self._on_cancel)
        bar.addWidget(self._cancel_button)
        self._close_button = QPushButton(CLOSE_TEXT)
        self._close_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._close_button.setToolTip(CLOSE_TIP)
        self._close_button.setStatusTip(CLOSE_TIP)
        self._close_button.setAutoDefault(False)
        self._close_button.clicked.connect(self._on_close)
        self._close_button.hide()
        bar.addWidget(self._close_button)
        outer.addLayout(bar)
        self._cancel_button.setFocus()
        self._show_step()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._fit_height()

    def _fit_height(self):
        """The window is resizable in width only: its height follows its content at the current width."""
        if self._fitting:
            return
        layout = self.layout()
        if layout is None:
            return
        self._fitting = True
        try:
            width = max(self.width(), MIN_WIDTH)
            height = layout.totalHeightForWidth(width) if layout.hasHeightForWidth() else layout.sizeHint().height()
            self.setMinimumHeight(height)
            self.setMaximumHeight(height)
            if self.height() != height:
                self.resize(self.width(), height)
        finally:
            self._fitting = False

    # -- running -----------------------------------------------------------------------------------------

    def start(self):
        """Start the step on a daemon task (once). The work, the stop flag and the step relay are this window's."""
        if self._task is not None or self._ended:
            return
        function = {
            gittexts.STEP_CHECK: self._core.check_remote,
            gittexts.STEP_PUSH: self._core.push,
            gittexts.STEP_PULL: self._core.pull,
        }[self._action]
        if function is None:
            raise ValueError(f"the core has no function for {self._action!r}")
        root, stop, relay = self._root, self._stop, self._relay

        def on_step(text: str) -> None:
            try:
                relay.line.emit(text)
            except RuntimeError:
                pass  # the window is gone: nobody reads the line

        def on_count(number: int) -> None:
            try:
                relay.count.emit(int(number))
            except RuntimeError:
                pass  # the window is gone: nobody reads the number

        def on_apply() -> None:
            try:
                relay.applying.emit()
            except RuntimeError:
                pass  # the window is gone: nobody reads it

        def work():
            if self._action == gittexts.STEP_PUSH:
                return function(root, stop=stop.is_set, on_step=on_step, on_count=on_count)
            if self._action == gittexts.STEP_PULL:
                return function(root, stop=stop.is_set, on_step=on_step, on_apply=on_apply)
            return function(root, stop=stop.is_set, on_step=on_step)

        self._started_at = self._core.clock()
        self._task = run_in_background(work, self._on_result, self._on_failed, name=f"git-{self._action}")
        self._slow_timer.start()

    def _on_step(self, text: str):
        if self._ended:
            return
        self._step_text = gitaddress.shown(text)
        self._show_step()

    def _on_count(self, number: int):
        """The push counted the commits it is about to send: the heading says how many (a count is never guessed)."""
        if self._ended:
            return
        self._heading.setText(gittexts.running_heading(self._action, squeeze(self._host), number))
        self._fit_height()

    def _on_applying(self):
        """The files of Custom are being written: Cancel is off from here, and nothing waits for the remote any more."""
        if self._ended:
            return
        self._applying = True
        self._slow = False
        self._cancel_button.setEnabled(False)
        self._cancel_button.setToolTip(gittexts.UPDATE_NOT_STOPPABLE)
        self._cancel_button.setStatusTip(gittexts.UPDATE_NOT_STOPPABLE)
        self._note.hide()
        self._step_text = gittexts.PULL_UPDATING
        self._show_step()

    def _show_step(self):
        text = self._step_text
        if self._slow:
            text += "\n" + gittexts.STILL_WAITING.format(host=self._host)
        self._step_label.setText(squeeze(text))
        self._step_label.setToolTip(plain_tip(text))
        self._fit_height()

    def _check_slow(self):
        """After 15 s without an answer the step line says the step is still waiting (once)."""
        if self._ended or self._slow or self._applying or self._task is None:
            return
        if self._core.clock() - self._started_at >= STILL_WAITING_SECONDS:
            self._slow = True
            self._show_step()

    def _on_cancel(self):
        if self._ended or self._applying:  # the update of the files cannot be stopped halfway
            return
        self._stop.set()
        self._cancel_button.setEnabled(False)  # one press is enough; the process tree ends within a moment
        self._step_text = gittexts.CANCELLING
        self._slow = False
        self._show_step()

    def _on_close(self):
        self.done(int(QDialog.DialogCode.Accepted))

    def _on_failed(self, text: str):
        if not isValid(self):
            return
        reason = gitaddress.shown(text)[:200]
        self._on_result(gitsync.SyncOutcome(
            gittexts.OTHER_FAILURE, Severity.ERROR, gittexts.STEP_STOPPED.format(reason=reason), self._host,
        ))

    def _on_result(self, outcome):
        if not isValid(self):
            return
        self._task = None
        self._slow_timer.stop()
        self._ended = True
        self._outcome = outcome
        self._progress.hide()
        self._step_label.hide()
        self._scope.hide()
        self._note.hide()
        self._cancel_button.hide()
        self._close_button.show()
        self._close_button.setAutoDefault(True)
        self._close_button.setDefault(True)
        self._close_button.setFocus()
        self._show_result(outcome)
        self.outcome_ready.emit(outcome)
        if outcome.ok and self._action == gittexts.STEP_CHECK:
            self.done(int(QDialog.DialogCode.Accepted))  # a successful Check Remote closes itself after the host has updated

    def _show_result(self, outcome):
        """The heading becomes the result line, in a block tinted by its level; Show holds what Git said, when it said any."""
        if outcome.level == Severity.ERROR:
            glyph, tint, edge = GLYPH_ERROR, theme.ERROR_TINT, theme.ERROR
        elif outcome.level == Severity.WARNING:
            glyph, tint, edge = GLYPH_WARNING, theme.AMBER_TINT, theme.AMBER
        elif outcome.kind in (gitsync.CANCELLED, gitsync.NOTHING_TO_PUSH, gitsync.NOTHING_TO_PULL):
            glyph, tint, edge = "", theme.SURFACE, theme.BORDER
        else:
            glyph, tint, edge = GLYPH_OK, theme.SUCCESS_TINT, theme.SUCCESS
        text = glyph + outcome.text
        self._heading.setText(squeeze(text))
        self._heading.setToolTip(plain_tip(text))
        self._heading.setStyleSheet(
            f"QLabel#stepHeading {{ background-color: {tint}; border: 1px solid {edge}; padding: {theme.SP_SM}px; }}"
        )
        lines = [line for line in outcome.output if line][:_OUTPUT_LINES]
        if lines:
            self._output.setPlainText("\n".join(lines))
            self._show_toggle.set_rows(OPEN_ROWS_MAX + 1)  # a few lines more than the open limit: Show, collapsed
        else:
            self._show_toggle.hide()
            self._output.hide()
        self._fit_height()
        if outcome.note and self._action == gittexts.STEP_PULL:  # a file somebody saved meanwhile, or Git did not end normally
            self.add_result_line(outcome.note, Severity.WARNING)

    def add_result_line(self, text: str, level: Severity = Severity.WARNING):
        """Add one more line under the result (a note that follows the outcome), tinted by its level.

        Only after the step has ended; the same sentence is the host's to log. Never shows an address: the text passes
        gitaddress.shown, and a word longer than the window is cut in the middle (the whole text is the tooltip).
        """
        if level == Severity.ERROR:
            glyph, tint, edge = GLYPH_ERROR, theme.ERROR_TINT, theme.ERROR
        elif level == Severity.WARNING:
            glyph, tint, edge = GLYPH_WARNING, theme.AMBER_TINT, theme.AMBER
        else:
            glyph, tint, edge = "", theme.SURFACE, theme.BORDER
        shown = glyph + gitaddress.shown(text)
        label = QLabel(squeeze(shown))
        label.setObjectName("stepExtraLine")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        label.setToolTip(plain_tip(shown))
        label.setStyleSheet(
            f"QLabel#stepExtraLine {{ background-color: {tint}; border: 1px solid {edge}; padding: {theme.SP_SM}px; }}"
        )
        layout = self.layout()
        layout.insertWidget(1 + len(self._extra_lines), label)  # right under the result line
        self._extra_lines.append(label)
        label.show()
        layout.invalidate()
        layout.activate()
        self._fit_height()
        QTimer.singleShot(0, self._fit_height)  # again once the layout has seen the new line (as the Show box does)

    def extra_lines(self) -> list[str]:
        """The texts of the lines added under the result, in order (for the host and tests)."""
        return [label.toolTip() for label in self._extra_lines]

    # -- state for the host and tests, closing ---------------------------------------------------------------

    @property
    def action(self) -> str:
        """The step this window runs: `check`, `push` or `pull`."""
        return self._action

    def is_running(self) -> bool:
        """True from start() until the step has ended; the window can be left only through Cancel meanwhile."""
        return self._task is not None and not self._ended

    def outcome(self):
        return self._outcome

    def request_cancel(self):
        """Cancel the way the button does (the main window uses it when it closes)."""
        self._on_cancel()

    def wait_for_end(self, seconds: float = 20.0) -> bool:
        """Wait, without delivering the result, until the worker has returned; True when it has. The process tree is ended."""
        task = self._task
        if task is None:
            return True
        deadline = time.monotonic() + seconds
        while task.is_running() and time.monotonic() < deadline:
            time.sleep(0.02)
        return not task.is_running()

    def close_now(self):
        """Close at once, dropping any result: the main window cancelled the step and waited for the process to end."""
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self._ended = True
        self._slow_timer.stop()
        super().done(int(QDialog.DialogCode.Rejected))

    def done(self, r: int):
        if self.is_running():
            self._on_cancel()  # Esc and the close box act as Cancel; the window closes after the result
            return
        self._slow_timer.stop()
        super().done(r)

    def closeEvent(self, event):
        if self.is_running():
            event.ignore()
            self._on_cancel()
            return
        super().closeEvent(event)


def open_step_window(
    root: Path,
    parent,
    action: str,
    *,
    host: str = "the remote",
    count: int | None = None,
    scope: str = "",
    core: SyncCore | None = None,
    on_outcome: Callable | None = None,
    on_closed: Callable[[], None] | None = None,
) -> GitStepDialog:
    """Open the step window over `parent` (window-modal), centred on it, and start the step."""
    from .import_dialog import centre_window  # the import window imports the panel; keep this module a leaf of the widgets

    dialog = GitStepDialog(root, action, host=host, count=count, scope=scope, core=core, parent=parent)
    if on_outcome is not None:
        dialog.outcome_ready.connect(on_outcome)
    if on_closed is not None:
        dialog.finished.connect(lambda _result: on_closed())
    dialog.finished.connect(dialog.deleteLater)
    centre_window(dialog, parent)
    dialog.open()
    dialog.start()
    return dialog
