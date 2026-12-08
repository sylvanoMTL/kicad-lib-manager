"""The Git Name and Email window: who signs the commits, and a way to change it (Phase 22, GIT-04).

Git > Git Name and Email... (and the button of a Commit step that cannot sign) shows the name and email Git uses for
Custom and where they come from, and saves new ones for Custom only unless the all-repositories box is ticked. An
existing account-wide name or email is replaced only with that tick and a visible warning line, and never inside a
rehearsal (a scratch folder is set: the box is off). The window builds no Git rule of its own: gitconfig reads and
writes the settings; this window validates, shows and asks.

Every Git call (the read, the save) runs off the GUI thread on a daemon task. Nothing is prefilled from anywhere but
Git's own settings. Every text that comes from Git or from the user is shown as plain text.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QStyle, QToolButton, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from .. import gitconfig, gitops, userdirs
from ..collection import OWN_DIR
from ..models import Issue, Severity
from . import theme
from .background import BackgroundTask, run_in_background
from .import_result import ElidedLabel, _heading
from .object_names import named_widgets
from .path_text import plain_tip

WINDOW_TITLE = "Git Name and Email"
WINDOW_CAPTION = "Git Name and Email - KiCad Library Manager"
HELP_TOPIC = "git"
HELP_TEXT = "Help"
_HELP_TIP = "Open the User Guide on the Git page (F1). This window stays open."
CLOSE_TEXT = "Close"
HEADING_TEXT = "Who signs your commits"
LEAD_TEXT = "Git puts a name and an email on every commit. This app writes them only when you press Save."
NOW_TEXT = "Now"
NAME_LABEL = "Name"
EMAIL_LABEL = "Email"
NOT_SET = "not set"
SET_FOR = "Set for: {source}"
TICK_TEXT = "Use these for all my repositories on this Windows account"
ALREADY_SET = (
    "Git already has your name and email, so you can close this window. "
    "Change them only if you want different ones."
)
NOTHING_TO_SAVE = "Nothing to save: Git already uses this name and email."
# what the current choice of the box reaches (UI-SPEC section 6, item 4, changed after the owner looked at the window)
TICK_HINT_CUSTOM = "Only your Custom library will use them. Your other repositories keep theirs."
TICK_HINT_ACCOUNT = (
    "Every Git repository on this Windows account will use them, Custom included, also in other programs. "
    "Other repositories with their own name and email keep them."
)
REHEARSAL_TIP = gitconfig.REHEARSAL_REFUSAL
REPLACE_WARNING = "This replaces the name and email Git uses for all your repositories: {name} <{email}>."
PRIVACY_TEXT = (
    "The email appears in every commit you push to GitHub. "
    "GitHub offers a private address ending in @users.noreply.github.com if you prefer."
)
SAVE_CUSTOM = "Save for Custom"
SAVE_ACCOUNT = "Save for All Repositories"
SAVE_REPLACE = "Replace for All Repositories"
SAVED_CUSTOM = "Git will sign your next commits as {name} <{email}> (set for Custom only)."
SAVED_ACCOUNT = "Git will sign your next commits as {name} <{email}> (set for all your repositories)."
SAVE_FAILED = (
    "The name and email could not be saved: {reason}. Nothing was changed. "
    "Close any program that is using Custom, then press Save again."
)
READ_FAILED = (
    "The name and email could not be read: {reason}. "
    "Close this window, then open Git > Git Name and Email... again."
)
GLYPH_OK = "✓ "
GLYPH_ERROR = "✖ "
GLYPH_WARNING = "⚠ "
MIN_WIDTH = 520
OPEN_WIDTH = 560
_FIELD_MIN_HEIGHT = 28
_SHORT = 40  # characters of a name or email named inside a sentence; the full text is the tooltip


def _short(text: str, limit: int = _SHORT) -> str:
    """text, or its head and tail around "..." when it is longer than limit characters (a long value never widens a line)."""
    if len(text) <= limit:
        return text
    keep = max(limit - 3, 0)
    head = (keep + 1) // 2
    tail = keep - head
    return text[:head] + "..." + (text[len(text) - tail:] if tail else "")


@dataclass(frozen=True)
class IdentityCore:
    """The functions the window calls; tests replace single fields with fakes (no git in a window test)."""

    read_identity: Callable = gitconfig.read_identity
    write_identity: Callable = gitconfig.write_identity
    find_git: Callable = gitops.find_git


def _muted(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    label.setStyleSheet(f"color: {theme.MUTED};")
    return label


def _coloured(colour: str) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    label.setStyleSheet(f"color: {colour};")
    label.hide()
    return label


@named_widgets(
    "gitIdentityDialog",
    {
        "_help_button": "helpButton", "_already_set": "alreadySetNote", "_now_name": "currentName",
        "_now_email": "currentEmail", "_now_source": "currentSource", "_name": "nameField",
        "_name_message": "nameMessage", "_email": "emailField", "_email_message": "emailMessage",
        "_tick": "allRepositoriesTick", "_tick_hint": "tickHint", "_replace_line": "replaceWarning",
        "_result": "resultRow", "_save_button": "saveButton", "_close_button": "closeButton"
    },
)
class GitIdentityDialog(QDialog):
    """Window-modal Git Name and Email window (over the window that opened it).

    issues_logged(list[Issue]) carries the sentence of a save for the log, saved() follows a save that worked, and
    the window's own result row is the one surface of a refusal or a failure: no dialog opens.
    """

    issues_logged = Signal(list)
    saved = Signal()

    def __init__(
        self,
        root: Path,
        *,
        core: IdentityCore | None = None,
        show_guide: Callable[[str], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._custom = Path(root) / OWN_DIR
        self._core = core or IdentityCore()
        self._show_guide = show_guide
        self._help_dialog = None
        self._identity: gitconfig.Identity | None = None
        self._read_task: BackgroundTask | None = None
        self._save_task: BackgroundTask | None = None
        self._closing = False
        self._fitting = False
        self._touched = {"name": False, "email": False}
        self._rehearsal = userdirs.scratch_root() is not None
        self.setWindowTitle(WINDOW_CAPTION)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(MIN_WIDTH)
        self._build_ui()
        self._refresh()
        self.resize(OPEN_WIDTH, self.sizeHint().height())
        self._fit_height()
        self._load()

    # -- layout ----------------------------------------------------------------------------------------

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        head.addWidget(_heading(HEADING_TEXT), 1, Qt.AlignmentFlag.AlignVCenter)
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
        outer.addWidget(_muted(LEAD_TEXT))
        # in the normal text colour: it tells the user that nothing needs doing; shown only while it is true
        self._already_set = QLabel(ALREADY_SET)
        self._already_set.setTextFormat(Qt.TextFormat.PlainText)
        self._already_set.setWordWrap(True)
        self._already_set.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._already_set.hide()
        outer.addWidget(self._already_set)

        # the Now block: read-only, from Git's own answer for Custom
        now = QHBoxLayout()
        now.setSpacing(theme.SP_SM)
        now_label = QLabel(NOW_TEXT)
        now_label.setTextFormat(Qt.TextFormat.PlainText)
        font = now_label.font()
        font.setBold(True)
        now_label.setFont(font)
        now.addWidget(now_label, 0, Qt.AlignmentFlag.AlignTop)
        values = QVBoxLayout()
        values.setSpacing(theme.SP_XS)
        row = QHBoxLayout()
        row.setSpacing(theme.SP_SM)
        self._now_name = self._now_value()
        self._now_email = self._now_value()
        for label_text, value in ((NAME_LABEL, self._now_name), (EMAIL_LABEL, self._now_email)):
            caption = QLabel(label_text)
            caption.setTextFormat(Qt.TextFormat.PlainText)
            row.addWidget(caption, 0)
            row.addWidget(value, 1)
        values.addLayout(row)
        self._now_source = _muted()
        values.addWidget(self._now_source)
        now.addLayout(values, 1)
        outer.addLayout(now)

        self._name = self._field(NAME_LABEL)
        self._name_message = _coloured(theme.ERROR)
        self._email = self._field(EMAIL_LABEL)
        self._email_message = _coloured(theme.ERROR)
        for caption, field, message in (
            (NAME_LABEL, self._name, self._name_message),
            (EMAIL_LABEL, self._email, self._email_message),
        ):
            line = QHBoxLayout()
            line.setSpacing(theme.SP_SM)
            label = QLabel(caption)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setMinimumWidth(self.fontMetrics().horizontalAdvance(EMAIL_LABEL) + theme.SP_SM)
            line.addWidget(label)
            line.addWidget(field, 1)
            outer.addLayout(line)
            outer.addWidget(message)

        self._tick = QCheckBox(TICK_TEXT)
        self._tick.setChecked(False)  # never pre-ticked
        self._tick.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._tick.toggled.connect(self._refresh)
        outer.addWidget(self._tick)
        self._tick_hint = _muted(TICK_HINT_CUSTOM)  # follows the box: what the current choice reaches
        outer.addWidget(self._tick_hint)
        self._replace_line = _coloured(theme.AMBER)
        outer.addWidget(self._replace_line)
        outer.addWidget(_muted(PRIVACY_TEXT))

        self._result = _coloured(theme.SUCCESS)
        outer.addWidget(self._result)

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        bar.addStretch(1)
        self._save_button = QPushButton(SAVE_CUSTOM)
        self._save_button.setAutoDefault(False)
        self._save_button.setDefault(False)
        self._save_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._save_button.setStyleSheet(theme.PRIMARY_BUTTON_QSS)  # the one accent button of this window
        self._save_button.clicked.connect(self._on_save)
        bar.addWidget(self._save_button)
        self._close_button = QPushButton(CLOSE_TEXT)
        self._close_button.setAutoDefault(True)
        self._close_button.setDefault(True)  # the answer of Esc and the close box
        self._close_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        theme.fit_button_heights(_FIELD_MIN_HEIGHT, self._save_button, self._close_button)  # the padded accent button needs more
        self._close_button.clicked.connect(self.reject)
        bar.addWidget(self._close_button)
        outer.addLayout(bar)

        if self._rehearsal:
            self._tick.setEnabled(False)
            self._tick.setToolTip(REHEARSAL_TIP)
            self._tick.setStatusTip(REHEARSAL_TIP)
        self._name.textEdited.connect(lambda _text: self._edited("name"))
        self._email.textEdited.connect(lambda _text: self._edited("email"))
        for field in (self._name, self._email):
            field.installEventFilter(self)  # Enter in a field never closes the window through its default button
        QWidget.setTabOrder(self._name, self._email)
        QWidget.setTabOrder(self._email, self._tick)
        QWidget.setTabOrder(self._tick, self._save_button)
        QWidget.setTabOrder(self._save_button, self._close_button)
        QWidget.setTabOrder(self._close_button, self._help_button)
        self._name.setFocus()

    @staticmethod
    def _now_value() -> ElidedLabel:
        return ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)

    @staticmethod
    def _field(accessible: str) -> QLineEdit:
        field = QLineEdit()
        field.setAccessibleName(accessible)
        field.setMinimumHeight(_FIELD_MIN_HEIGHT)
        return field

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if obj is self._name:
                self._email.setFocus()
            return True  # nothing is saved or closed by Enter
        return super().eventFilter(obj, event)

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

    # -- reading and showing the identity ---------------------------------------------------------------------

    def _spawn(self, work: Callable, on_result: Callable, on_failed: Callable, name: str) -> BackgroundTask:
        return run_in_background(work, on_result, on_failed, name=name)

    def _load(self):
        """Read what Git uses for Custom off the GUI thread; only the newest read is shown."""
        if self._read_task is not None:
            self._read_task.cancel()
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            return core.read_identity(ctx, custom)

        self._read_task = self._spawn(work, self._on_read_done, self._on_read_failed, "git-identity-read")

    def _context(self):
        found = self._core.find_git(self._custom)
        if isinstance(found, Issue):
            return found
        return gitops.GitContext(found) if not isinstance(found, gitops.GitContext) else found

    def _on_read_done(self, result):
        if not isValid(self):
            return
        self._read_task = None
        if self._closing:
            return
        if isinstance(result, Issue):
            self._show_unreadable(result.text)
            return
        self._identity = result
        # the fields start from Git's own answer; text the user already typed is left alone
        if not self._touched["name"]:
            self._name.setText(result.name)
        if not self._touched["email"]:
            self._email.setText(result.email)
        self._refresh()

    def _on_read_failed(self, text: str):
        if not isValid(self):
            return
        self._read_task = None
        if not self._closing:
            self._show_unreadable(text)

    def _show_unreadable(self, reason: str):
        """Git could not be asked: the result row says why (one surface, no dialog) and the log keeps the sentence."""
        sentence = READ_FAILED.format(reason=reason)
        self._identity = None
        self._show_result(sentence, Severity.ERROR)
        self.issues_logged.emit([Issue(Severity.ERROR, "gitconfig.read_failed", sentence)])
        self._refresh()

    def _set_now(self, label: ElidedLabel, text: str):
        if text:
            label.set_full_text(text)
            label.setStyleSheet("")
        else:
            label.set_full_text(NOT_SET)
            label.setStyleSheet(f"color: {theme.MUTED};")

    # -- the form ----------------------------------------------------------------------------------------

    def _edited(self, which: str):
        self._touched[which] = True
        self._refresh()

    def _values(self) -> tuple[str, str]:
        """The typed name and email, a space at either end dropped (it is never meant; every other character stays)."""
        return self._name.text().strip(), self._email.text().strip()

    def _everywhere(self) -> bool:
        return self._tick.isChecked() and self._tick.isEnabled()

    def _replaced_account(self, name: str, email: str) -> tuple[str, str] | None:
        """The account-wide name and email that saving for all repositories would replace, or None when it replaces none."""
        identity = self._identity
        if identity is None:
            return None
        differs = (identity.account_name and identity.account_name != name) or (
            identity.account_email and identity.account_email != email
        )
        return (identity.account_name, identity.account_email) if differs else None

    def _differs(self, name: str, email: str) -> bool:
        """True when saving the typed values for the chosen scope would change something."""
        identity = self._identity
        if identity is None:
            return False
        if not self._everywhere():
            # Git already uses these values (from Custom, the account or the computer): saving them for Custom changes nothing
            if (name, email) == (identity.name, identity.email):
                return False
        if self._everywhere():
            if (name, email) != (identity.account_name, identity.account_email):
                return True
            # Custom's own different values would be removed, so Custom follows the account
            return bool(
                (identity.own_name and identity.own_name != name) or (identity.own_email and identity.own_email != email)
            )
        return (name, email) != (identity.own_name, identity.own_email)

    def _refresh(self, *_args):
        """Rebuild what depends on the fields, the tick and the identity: the Now block, messages, the amber line, Save."""
        identity = self._identity
        if identity is not None:
            self._set_now(self._now_name, identity.name)
            self._set_now(self._now_email, identity.email)
            self._now_source.setText(SET_FOR.format(source=identity.source))
        else:
            self._set_now(self._now_name, "")
            self._set_now(self._now_email, "")
            self._now_source.setText("")
        name, email = self._values()
        name_problem = gitconfig.name_problem(name)
        email_problem = gitconfig.email_problem(email)
        # a blank field is not scolded before the user has touched it; a field that holds something wrong always is
        self._set_message(self._name_message, name_problem, self._touched["name"] or bool(name))
        self._set_message(self._email_message, email_problem, self._touched["email"] or bool(email))
        replaced = self._replaced_account(name, email) if self._everywhere() else None
        if replaced is not None:
            old_name, old_email = (_short(text) if text else NOT_SET for text in replaced)
            self._replace_line.setText(GLYPH_WARNING + REPLACE_WARNING.format(name=old_name, email=old_email))
            self._replace_line.setToolTip(plain_tip(REPLACE_WARNING.format(name=replaced[0] or NOT_SET, email=replaced[1] or NOT_SET)))
        self._replace_line.setVisible(replaced is not None)
        if self._everywhere():
            self._save_button.setText(SAVE_REPLACE if replaced is not None else SAVE_ACCOUNT)
        else:
            self._save_button.setText(SAVE_CUSTOM)
        busy = self._save_task is not None
        ready = identity is not None and not busy and name_problem is None and email_problem is None
        self._save_button.setEnabled(ready and self._differs(name, email))
        problem = name_problem or email_problem
        if self._save_button.isEnabled():
            tip = ""
        elif problem is not None:
            tip = GLYPH_ERROR + problem
        elif identity is not None and not busy:
            tip = NOTHING_TO_SAVE
        else:
            tip = ""
        self._save_button.setToolTip(tip)
        self._tick_hint.setText(TICK_HINT_ACCOUNT if self._everywhere() else TICK_HINT_CUSTOM)
        # the fields still equal what Git already has: nothing needs doing
        already = bool(identity is not None and identity.name and identity.email and (name, email) == (identity.name, identity.email))
        self._already_set.setVisible(already)
        for widget in (self._name, self._email, self._tick):
            widget.setEnabled(not busy and (widget is not self._tick or not self._rehearsal))
        self._fit_height()

    def _set_message(self, label: QLabel, problem: str | None, show: bool):
        label.setText(GLYPH_ERROR + problem if problem is not None else "")
        label.setVisible(problem is not None and show)

    def _show_result(self, sentence: str, severity: Severity):
        glyph = GLYPH_OK if severity is Severity.SUCCESS else GLYPH_ERROR
        colour = theme.SUCCESS if severity is Severity.SUCCESS else theme.ERROR
        self._result.setStyleSheet(f"color: {colour};")
        self._result.setText(glyph + sentence)
        self._result.setToolTip(plain_tip(sentence))
        self._result.show()
        self._fit_height()

    # -- saving ------------------------------------------------------------------------------------------

    def _on_save(self):
        if self._save_task is not None or self._closing or not self._save_button.isEnabled():
            return
        name, email = self._values()
        everywhere = self._everywhere()
        self._result.hide()
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            return core.write_identity(ctx, custom, name, email, everywhere=everywhere)

        self._save_task = self._spawn(
            work,
            lambda outcome: self._on_save_done(outcome, name, email, everywhere),
            lambda text: self._on_save_done(Issue(Severity.ERROR, "gitconfig.write_failed", text), name, email, everywhere),
            "git-identity-save",
        )
        self._refresh()

    def _on_save_done(self, outcome, name: str, email: str, everywhere: bool):
        if not isValid(self):
            return
        self._save_task = None
        if self._closing:
            return
        if isinstance(outcome, Issue):
            sentence = SAVE_FAILED.format(reason=outcome.text)
            self._show_result(sentence, Severity.ERROR)
            self.issues_logged.emit([Issue(Severity.ERROR, outcome.code, sentence)])
            self._refresh()
            return
        template = SAVED_ACCOUNT if everywhere else SAVED_CUSTOM
        sentence = template.format(name=name, email=email)
        shown = template.format(name=_short(name), email=_short(email))
        self._show_result(shown, Severity.SUCCESS)
        self._result.setToolTip(plain_tip(sentence))
        self.issues_logged.emit([Issue(Severity.SUCCESS, "gitconfig.saved", sentence)])
        self._touched = {"name": False, "email": False}
        self._tick.setChecked(False)
        self.saved.emit()
        self._load()  # the Now block shows what Git answers after the save
        self._refresh()

    # -- help, state for the host and tests, closing ------------------------------------------------------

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
        return self._save_task is not None

    def identity(self) -> "gitconfig.Identity | None":
        """What the window last read, or None before the first answer (or when Git could not be asked)."""
        return self._identity

    def save_text(self) -> str:
        return self._save_button.text()

    def done(self, r: int):
        if self._save_task is not None:
            return  # a save is a moment long and cannot be stopped halfway
        if self._closing:
            return
        self._closing = True
        for task in (self._read_task,):
            if task is not None:
                task.cancel()
        self._read_task = None
        super().done(r)

    def closeEvent(self, event):
        if self._save_task is not None:
            event.ignore()
            return
        super().closeEvent(event)


def open_identity_window(
    root: Path,
    parent,
    *,
    core: IdentityCore | None = None,
    show_guide: Callable[[str], None] | None = None,
    on_log: Callable[[list], None] | None = None,
    on_closed: Callable[[], None] | None = None,
) -> GitIdentityDialog:
    """Open the window over `parent` (window-modal), centred on it; on_closed runs when it is closed, after the last save."""
    from .import_dialog import centre_window  # the import window imports the panel; keep this module a leaf of the widgets

    dialog = GitIdentityDialog(root, core=core, show_guide=show_guide, parent=parent)
    if on_log is not None:
        dialog.issues_logged.connect(on_log)
    if on_closed is not None:
        dialog.finished.connect(lambda _result: on_closed())
    dialog.finished.connect(dialog.deleteLater)
    centre_window(dialog, parent)
    dialog.open()
    return dialog

