"""The one outcome dialog (phase 18, amendment A4).

A refusal, a failure or an important warning of an action the user started is logged by the caller
and also shown here: one window-modal message box per action run, parented to the window the action
started from. Background or automatic messages (startup lines, update checks, scan warnings of the
automatic start scan) never come here; they stay in the log.

This module logs nothing itself, so the caller's log line stays as it is. Callers reach the function
through the module attribute (`notify.show_outcome(...)`), which is the one place a test replaces.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from ..models import Issue, Severity

# The "done, with a warning" dialogs pass through this one switch, read at call time, so the owner
# can turn them off without touching a call site.
SHOW_DONE_WARNING_DIALOGS = True

_ICONS = {
    "error": QMessageBox.Icon.Critical,
    "warning": QMessageBox.Icon.Warning,
    "info": QMessageBox.Icon.Information,
}


def level_for(issues: list[Issue]) -> str:
    """The dialog level of a run's issues: "error" when any is an error, else "warning" when any is, else "info"."""
    severities = {issue.severity for issue in issues}
    if Severity.ERROR in severities:
        return "error"
    if Severity.WARNING in severities:
        return "warning"
    return "info"


def show_outcome(parent, title: str, lines, level: str, *, done: bool = False) -> None:
    """Show the lines of one action run in one window-modal box with an OK button.

    `title` is the action name, `level` is "error", "warning" or "info" (anything else counts as a
    warning), `done` marks an action that was carried out but carries a warning: those are skipped
    while SHOW_DONE_WARNING_DIALOGS is False. Blank and repeated lines are dropped. The box is a child of
    `parent`, so it is deleted once exec() returns: it does not stay behind as a hidden child
    of the window for the rest of the session.
    """
    if done and not SHOW_DONE_WARNING_DIALOGS:
        return
    shown: list[str] = []
    for line in lines:
        text = str(line).strip()
        if text and text not in shown:
            shown.append(text)
    if not shown:
        return
    box = QMessageBox(parent)
    box.setIcon(_ICONS.get(level, QMessageBox.Icon.Warning))
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText("\n\n".join(shown))
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.setDefaultButton(QMessageBox.StandardButton.Ok)
    box.setWindowModality(Qt.WindowModality.WindowModal)
    try:
        box.exec()
    finally:
        box.deleteLater()
