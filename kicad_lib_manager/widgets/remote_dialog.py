"""The Remote window: link Custom to a copy of it on GitHub, change the link or remove it (Phase 22-13, GIT-03).

Git > Remote... shows the address Custom is linked to (the remote), takes the https address of a repository the user
created on GitHub and saves it as the remote of Custom. Saving and removing are local and instant: nothing in this
window contacts the remote (D-08), and the app creates, renames and deletes nothing on GitHub (D-05). The window says
by itself what a remote is for, whether there is anything to do now, and what each button will do.

The address is checked as it is typed (gitaddress.check_address): an address with a user name, a password or an access
key is refused and never stored, and no label, tooltip or log line shows one (D-06); a stored address that another
tool wrote with a user part is shown without it. Every Git call runs off the GUI thread on a daemon task; the window
builds no Git rule of its own (gitconfig reads and writes the settings; this window validates, shows and asks).
Check Address (plan 22-14) is the one thing here that reaches the network, and only when pressed (D-08): it asks the
repository at the typed address whether it exists and whether it is empty, with Git's own sign-in, and saves nothing.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFont, QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLayout, QLineEdit, QProgressBar, QPushButton, QSizePolicy, QStackedWidget, QStyle,
    QToolButton, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from .. import gitaddress, gitconfig, gitops, gittexts
from ..collection import OWN_DIR
from ..models import Issue, Severity
from . import theme
from .background import BackgroundTask, run_in_background
from .catalog_pages import LinkLabel
from .import_result import ElidedLabel, _heading
from .object_names import named_widgets
from .path_text import plain_tip

WINDOW_TITLE = "Remote"
WINDOW_CAPTION = "Remote - KiCad Library Manager"
HELP_TOPIC = "git"
HELP_TEXT = "Help"
_HELP_TIP = "Open the User Guide on the Git page (F1). This window stays open."
HEADING_TEXT = "Remote for Custom"
LEAD_TEXT = (
    "A remote is a copy of Custom kept on GitHub, so your parts are saved off this computer. "
    "Push sends your commits to it; Pull brings back changes made on another computer."
)
CURRENT_LABEL = "Current remote"
NONE_SET = "None set yet"
READING = "Reading the remote of Custom..."
ADDRESS_LABEL = "Web address"
ADDRESS_PLACEHOLDER = "https://github.com/owner/repository"
NEW_REPOSITORY_URL = "https://github.com/new"
NEW_REPOSITORY_LINK = "Create an empty repository on GitHub"
CREATE_HINT = (
    "Create it empty: no README, no .gitignore, no licence. "
    "Choose Private there if only you should see your parts."
)
SIGN_IN_NOTE = gittexts.SIGN_IN_NOTE  # one wording, also the step window's
CHECK_TEXT = "Check Address"
CANCEL_CHECK_TEXT = "Cancel Check"
SAVE_TEXT = "Save Remote"
REMOVE_TEXT = "Remove Remote"
KEEP_TEXT = "Keep Remote"
CLOSE_TEXT = "Close"

# What to do now, in plain words (the one line between the current remote and the box; the contract's lead, link and
# hint stay as they are)
NEXT_NONE = (
    "Nothing is linked yet, so your parts are only on this computer. To keep a copy on GitHub, create an empty "
    "repository there, paste its web address below and press Save Remote."
)
NEXT_NONE_READY = (
    "Press Save Remote to link Custom to this address. Nothing is sent now: this app contacts GitHub only when "
    "you push, pull or check."
)
NEXT_SAME = (
    "Custom is linked to this repository, so there is nothing to change here. You can close this window, or press "
    "Remove Remote to unlink Custom (nothing on GitHub is deleted)."
)
NEXT_CHANGE = (
    "Press Save Remote to link Custom to this address instead of the current one. "
    "Your commits stay in Custom, and nothing on GitHub changes."
)
NEXT_SET_EMPTY = "Type or paste a new web address to change the link, or press Remove Remote to unlink Custom."
NEXT_FIX = "Save Remote stays off until the address below is fixed."
NEXT_FIX_SET = "Save Remote stays off until the address below is fixed. The current remote stays as it is."
NEXT_STORED_SECRET = (
    "The address now saved holds a user name or password. Press Save Remote to save the address below, which has none."
)
NEXT_STORED_OTHER = (
    "The address now saved is not an https web address, so this app cannot use it. "
    "Press Save Remote to save the address below instead."
)
NEXT_STORED_TWO = (
    "Custom now sends to a different address than it reads from. "
    "Press Save Remote to use the address below for both."
)

# What each button will do (its tooltip and status tip)
SAVE_TIP = "Link Custom to the address in the box. Nothing is sent to GitHub."
SAVE_TIP_SAME = "Nothing to save: Custom is already linked to this address."
SAVE_TIP_BLANK = "Type or paste the web address of the repository first."
SAVE_TIP_WAIT = "Wait a moment: the window is reading or writing the settings of Custom."
CHECK_TIP = "Ask the repository at this address whether it exists and is empty. Nothing is saved."
CHECK_TIP_BLANK = "Type or paste the web address of the repository first."
CHECK_TIP_WAIT = "Wait a moment: the window is reading, writing or checking."
CANCEL_CHECK_TIP = "Stop this check. Nothing is changed."
CHECKING = "Checking {host}..."
REMOVE_TIP = "Unlink Custom from its remote. Your commits stay, and nothing on GitHub is deleted. You are asked first."
REMOVE_CONFIRM_TIP = "Unlink Custom from its remote now. Nothing on GitHub is deleted."
KEEP_TIP = "Keep the link as it is and go back."
CLOSE_TIP = "Close this window. An address you typed but did not save is not kept."

SAVED = "Custom is linked to {address}. Press Git > Check Remote to see what is waiting."
REMOVED = "Custom is no longer linked to a remote."
SAVE_FAILED = (
    "The remote could not be saved: {reason}. Nothing was changed. "
    "Close any program that is using Custom, then press Save Remote again."
)
REMOVE_FAILED = (
    "The remote could not be removed: {reason}. Nothing was changed. "
    "Close any program that is using Custom, then press Remove Remote again."
)
READ_FAILED = (
    "The remote of Custom could not be read: {reason}. "
    "Close this window, then open Git > Remote... again."
)
REMOVE_HEADING = "Remove the remote?"
REMOVE_BODY = (
    "Custom will no longer be linked to {address}. Your commits stay in Custom, and nothing on GitHub is deleted. "
    "You can add the remote again at any time."
)
GLYPH_OK = "✓ "
GLYPH_ERROR = "✖ "
GLYPH_WARNING = "⚠ "
MIN_WIDTH = 560
OPEN_WIDTH = 640
_FIELD_MIN_HEIGHT = 28
_SHORT = 60  # characters of an address named inside a sentence; the whole address is the tooltip
_PAGE_FORM, _PAGE_REMOVE = 0, 1


def _short(text: str, limit: int = _SHORT) -> str:
    """text, or its head and tail around "..." when it is longer than limit characters (a long address never widens a line)."""
    if len(text) <= limit:
        return text
    keep = max(limit - 3, 0)
    head = (keep + 1) // 2
    tail = keep - head
    return text[:head] + "..." + (text[len(text) - tail:] if tail else "")


@dataclass(frozen=True)
class RemoteCore:
    """The functions the window calls; tests replace single fields with fakes (no git in a window test).

    check_online is called as check_online(address, stop=callable, root=collection root) and returns a
    gitsync.SyncOutcome; while it is None the window has no Check Address button, so no button is dead. The main
    window gives it gitsync.check_address_online.
    """

    read_remote: Callable = gitconfig.read_remote
    set_remote: Callable = gitconfig.set_remote
    remove_remote: Callable = gitconfig.remove_remote
    check_online: Callable | None = None
    find_git: Callable = gitops.find_git


def _wrapped(colour: str | None = None, text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    if colour:
        label.setStyleSheet(f"color: {colour};")
    return label


def _muted(text: str = "") -> QLabel:
    return _wrapped(theme.MUTED, text)


def _coloured(colour: str) -> QLabel:
    label = _wrapped(colour)
    label.hide()
    return label


@named_widgets(
    "remoteDialog",
    {
        "_stack": "pages", "_help_button": "helpButton", "_current": "currentRemote", "_next_step": "nextStepLine",
        "_address": "webAddress", "_link": "repositoryLink", "_check_row": "addressCheckRow", "_net_busy": "networkBusy",
        "_net_busy_label": "networkBusyLabel", "_net_progress": "networkProgress", "_net_cancel": "cancelCheckButton",
        "_net_row": "networkResultRow", "_net_note": "networkNote", "_result": "resultRow",
        "_remove_button": "removeRemoteButton", "_check_button": "checkAddressButton",
        "_save_button": "saveRemoteButton", "_close_button": "closeButton", "_form": "formPage",
        "_remove_body": "removeBody", "_confirm_button": "confirmRemoveButton", "_keep_button": "keepRemoteButton",
        "_confirm_page": "removePage"
    },
)
class RemoteDialog(QDialog):
    """Window-modal Remote window (over the window that opened it).

    issues_logged(list[Issue]) carries the sentence of a save or a removal for the log, remote_changed() follows a
    change that worked, and the window's own result row is the one surface of a failure: no dialog opens.
    """

    issues_logged = Signal(list)
    remote_changed = Signal()

    def __init__(
        self,
        root: Path,
        *,
        core: RemoteCore | None = None,
        show_guide: Callable[[str], None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._custom = Path(root) / OWN_DIR
        self._core = core or RemoteCore()
        self._show_guide = show_guide
        self._help_dialog = None
        self._remote: gitconfig.Remote | None = None  # what Git holds, as read (a user part and all: shown only through gitaddress)
        self._loaded = False  # the first read answered
        self._read_task: BackgroundTask | None = None
        self._write_task: BackgroundTask | None = None
        self._check_task: BackgroundTask | None = None  # Check Address: the one network call of this window, only when pressed
        self._check_stop = threading.Event()
        self._closing = False
        self._fitting = False
        self._touched = False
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
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)  # the height follows the page shown, by _fit_height
        self._stack = QStackedWidget()
        outer.addWidget(self._stack)
        self._stack.addWidget(self._build_form())
        self._stack.addWidget(self._build_remove_page())
        self._show_page(_PAGE_FORM)

    def _page_layout(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        layout.setSpacing(theme.SP_SM)
        return page, layout

    def _heading_row(self, text: str) -> QHBoxLayout:
        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        head.addWidget(_heading(text), 1, Qt.AlignmentFlag.AlignVCenter)
        return head

    def _build_form(self) -> QWidget:
        page, outer = self._page_layout()
        head = self._heading_row(HEADING_TEXT)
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

        current = QHBoxLayout()
        current.setSpacing(theme.SP_SM)
        caption = QLabel(CURRENT_LABEL)
        caption.setTextFormat(Qt.TextFormat.PlainText)
        font = caption.font()
        font.setBold(True)
        caption.setFont(font)
        caption.setMinimumWidth(self.fontMetrics().horizontalAdvance(CURRENT_LABEL) + theme.SP_SM)
        current.addWidget(caption, 0)
        self._current = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        current.addWidget(self._current, 1)
        outer.addLayout(current)

        # in the normal text colour: it tells the user whether there is anything to do now, and what the next press does
        self._next_step = _wrapped()
        outer.addWidget(self._next_step)

        line = QHBoxLayout()
        line.setSpacing(theme.SP_SM)
        label = QLabel(ADDRESS_LABEL)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setMinimumWidth(caption.minimumWidth())
        line.addWidget(label, 0)
        self._address = QLineEdit()
        self._address.setAccessibleName(ADDRESS_LABEL)
        self._address.setPlaceholderText(ADDRESS_PLACEHOLDER)
        self._address.setClearButtonEnabled(True)
        self._address.setMinimumHeight(_FIELD_MIN_HEIGHT)
        line.addWidget(self._address, 1)
        outer.addLayout(line)
        self._link = LinkLabel()
        self._link.set_url(NEW_REPOSITORY_URL, NEW_REPOSITORY_LINK)
        outer.addWidget(self._link)
        outer.addWidget(_muted(CREATE_HINT))

        self._check_row = _coloured(theme.SUCCESS)  # the form check of the address: it never reaches the network
        outer.addWidget(self._check_row)
        # the network check row (Check Address): a busy line with a bar and Cancel Check while it runs, then one row
        self._net_busy = QWidget()
        busy_row = QHBoxLayout(self._net_busy)
        busy_row.setContentsMargins(0, 0, 0, 0)
        busy_row.setSpacing(theme.SP_SM)
        self._net_busy_label = _wrapped()
        busy_row.addWidget(self._net_busy_label, 1)
        self._net_progress = QProgressBar()
        self._net_progress.setRange(0, 0)
        self._net_progress.setTextVisible(False)
        self._net_progress.setFixedSize(theme.SP_XL * 4, theme.SP_MD)
        busy_row.addWidget(self._net_progress, 0)
        self._net_cancel = QPushButton(CANCEL_CHECK_TEXT)
        self._net_cancel.setAutoDefault(False)
        self._net_cancel.setToolTip(CANCEL_CHECK_TIP)
        self._net_cancel.setStatusTip(CANCEL_CHECK_TIP)
        self._net_cancel.clicked.connect(self._on_cancel_check)
        busy_row.addWidget(self._net_cancel, 0)
        self._net_busy.hide()
        outer.addWidget(self._net_busy)
        self._net_row = _coloured(theme.SUCCESS)
        outer.addWidget(self._net_row)
        self._net_note = _coloured(theme.AMBER)
        outer.addWidget(self._net_note)
        self._result = _coloured(theme.SUCCESS)  # a save, a removal or a failure: the one surface, no dialog
        outer.addWidget(self._result)
        outer.addWidget(_muted(SIGN_IN_NOTE))

        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        self._remove_button = QPushButton(REMOVE_TEXT)
        self._remove_button.setAutoDefault(False)
        self._remove_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._remove_button.setToolTip(REMOVE_TIP)
        self._remove_button.setStatusTip(REMOVE_TIP)
        self._remove_button.clicked.connect(lambda: self._show_page(_PAGE_REMOVE))
        bar.addWidget(self._remove_button)
        bar.addStretch(1)
        self._check_button = QPushButton(CHECK_TEXT)  # plain; the one button that reaches the network, only when pressed
        self._check_button.setAutoDefault(False)
        self._check_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._check_button.clicked.connect(self._on_check)
        self._check_button.setVisible(self._core.check_online is not None)
        bar.addWidget(self._check_button)
        self._save_button = QPushButton(SAVE_TEXT)
        self._save_button.setAutoDefault(False)
        self._save_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._save_button.setStyleSheet(theme.PRIMARY_BUTTON_QSS)  # the one accent button of this window
        self._save_button.clicked.connect(self._on_save)
        bar.addWidget(self._save_button)
        self._close_button = QPushButton(CLOSE_TEXT)
        self._close_button.setAutoDefault(True)
        self._close_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        theme.fit_button_heights(_FIELD_MIN_HEIGHT, self._save_button, self._close_button)  # the padded accent button needs more
        self._close_button.setToolTip(CLOSE_TIP)
        self._close_button.setStatusTip(CLOSE_TIP)
        self._close_button.clicked.connect(self.reject)
        bar.addWidget(self._close_button)
        outer.addLayout(bar)

        self._address.textEdited.connect(self._edited)
        self._address.installEventFilter(self)  # Enter in the box never closes the window or saves
        QWidget.setTabOrder(self._address, self._remove_button)
        QWidget.setTabOrder(self._remove_button, self._check_button)
        QWidget.setTabOrder(self._check_button, self._save_button)
        QWidget.setTabOrder(self._save_button, self._close_button)
        QWidget.setTabOrder(self._close_button, self._help_button)
        self._form = page
        return page

    def _build_remove_page(self) -> QWidget:
        page, outer = self._page_layout()
        outer.addLayout(self._heading_row(REMOVE_HEADING))
        self._remove_body = _wrapped()
        outer.addWidget(self._remove_body)
        outer.addStretch(1)
        bar = QHBoxLayout()
        bar.setSpacing(theme.SP_SM)
        bar.addStretch(1)
        # plain, not destructive-coloured: nothing is deleted. Keep Remote is the default, the first focus and the answer of Esc
        self._confirm_button = QPushButton(REMOVE_TEXT)
        self._confirm_button.setAutoDefault(False)
        self._confirm_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._confirm_button.setToolTip(REMOVE_CONFIRM_TIP)
        self._confirm_button.setStatusTip(REMOVE_CONFIRM_TIP)
        self._confirm_button.clicked.connect(self._on_remove_confirmed)
        bar.addWidget(self._confirm_button)
        self._keep_button = QPushButton(KEEP_TEXT)
        self._keep_button.setAutoDefault(True)
        self._keep_button.setMinimumHeight(_FIELD_MIN_HEIGHT)
        self._keep_button.setToolTip(KEEP_TIP)
        self._keep_button.setStatusTip(KEEP_TIP)
        self._keep_button.clicked.connect(lambda: self._show_page(_PAGE_FORM))
        bar.addWidget(self._keep_button)
        outer.addLayout(bar)
        QWidget.setTabOrder(self._keep_button, self._confirm_button)
        self._confirm_page = page
        return page

    def _show_page(self, index: int):
        if index == _PAGE_REMOVE:
            current = self._remote
            if current is None or self._busy():
                return
            self._remove_body.setText(REMOVE_BODY.format(address=_short(gitaddress.display(current.url))))
            self._remove_body.setToolTip(plain_tip(gitaddress.shown(current.url)))
        self._stack.setCurrentIndex(index)
        # a page that is not shown takes no height: the window is as tall as the page in front
        for page_index, page in enumerate((self._form, self._confirm_page)):
            page.setSizePolicy(
                QSizePolicy.Policy.Preferred,
                QSizePolicy.Policy.Preferred if page_index == index else QSizePolicy.Policy.Ignored,
            )
        if index == _PAGE_REMOVE:
            self._keep_button.setDefault(True)
            self._close_button.setDefault(False)
            self._keep_button.setFocus()
        else:
            self._close_button.setDefault(True)
            self._keep_button.setDefault(False)
            self._address.setFocus()
        self._fit_height()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return True  # nothing is saved or closed by Enter in the box
        return super().eventFilter(obj, event)

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._fit_height()

    def _fit_height(self):
        """The window is resizable in width only: its height follows the page in front at the current width."""
        if self._fitting:
            return
        page = self._stack.currentWidget()
        layout = page.layout() if page is not None else None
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

    # -- reading the remote -------------------------------------------------------------------------------

    def _spawn(self, work: Callable, on_result: Callable, on_failed: Callable, name: str) -> BackgroundTask:
        return run_in_background(work, on_result, on_failed, name=name)

    def _context(self):
        found = self._core.find_git(self._custom)
        if isinstance(found, Issue):
            return found
        return gitops.GitContext(found) if not isinstance(found, gitops.GitContext) else found

    def _load(self):
        """Read the remote of Custom off the GUI thread; only the newest read is shown."""
        if self._read_task is not None:
            self._read_task.cancel()
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            return core.read_remote(ctx, custom)

        self._read_task = self._spawn(work, self._on_read_done, self._on_read_failed, "git-remote-read")
        self._refresh()

    def _on_read_done(self, result):
        if not isValid(self):
            return
        self._read_task = None
        if self._closing:
            return
        if isinstance(result, Issue):
            self._show_unreadable(result.text)
            return
        self._remote = result
        self._loaded = True
        # the box starts from the saved address (a user part cut out); text the user already typed is left alone
        if not self._touched:
            self._address.setText(self._prefill(result))
        self._refresh()

    def _on_read_failed(self, text: str):
        if not isValid(self):
            return
        self._read_task = None
        if not self._closing:
            self._show_unreadable(text)

    @staticmethod
    def _prefill(remote: "gitconfig.Remote | None") -> str:
        """The saved address without its user part; nothing when an access key would have to be hidden too."""
        if remote is None:
            return ""
        cleaned = gitaddress.strip_userinfo(remote.url)
        return cleaned if gitaddress.shown(remote.url) == cleaned else ""

    def _show_unreadable(self, reason: str):
        """Git could not be asked: the result row says why (one surface, no dialog) and the log keeps the sentence."""
        sentence = READ_FAILED.format(reason=gitaddress.shown(reason))
        self._remote = None
        self._loaded = False
        self._show_result(sentence, Severity.ERROR)
        self.issues_logged.emit([Issue(Severity.ERROR, "gitconfig.read_failed", sentence)])
        self._refresh()

    # -- the form ----------------------------------------------------------------------------------------

    def _edited(self, _text: str = ""):
        self._touched = True
        self._result.hide()  # the check rows come back with the next edit
        self._hide_network_row()  # an answer about the old text says nothing about this one
        self._refresh()

    def _busy(self) -> bool:
        return self._read_task is not None or self._write_task is not None or self._check_task is not None

    def _typed(self) -> "gitaddress.Address | str | None":
        """The typed text judged by the form checks: an Address, the first failing sentence, or None for a blank box."""
        text = self._address.text().strip()
        return gitaddress.check_address(text) if text else None

    def _saved_url(self) -> str | None:
        """The saved address in its stored form when it passes the checks, else None."""
        if self._remote is None:
            return None
        checked = gitaddress.check_address(self._remote.url)
        return checked.url if isinstance(checked, gitaddress.Address) else None

    def _next_step_text(self, typed) -> str:
        remote = self._remote
        address = typed if isinstance(typed, gitaddress.Address) else None
        problem = typed if isinstance(typed, str) else None
        if remote is None:
            if address is not None:
                return NEXT_NONE_READY
            return NEXT_FIX if problem is not None else NEXT_NONE
        saved = gitaddress.check_address(remote.url)
        if isinstance(saved, str):  # what another tool stored cannot be used as it is
            if address is None:
                return NEXT_FIX_SET if problem is not None else NEXT_SET_EMPTY
            return NEXT_STORED_SECRET if saved == gitaddress.HAS_SECRET else NEXT_STORED_OTHER
        if remote.push_url or remote.more_urls:
            if address is None:
                return NEXT_FIX_SET if problem is not None else NEXT_SET_EMPTY
            return NEXT_STORED_TWO
        if address is None:
            return NEXT_FIX_SET if problem is not None else NEXT_SET_EMPTY
        return NEXT_SAME if address.url == saved.url else NEXT_CHANGE

    def _differs(self, address: "gitaddress.Address") -> bool:
        """True when saving address would change the remote (a second sending address or several reading ones count)."""
        remote = self._remote
        if remote is None:
            return True
        if remote.push_url or remote.more_urls:
            return True
        return address.url != self._saved_url()

    def _refresh(self, *_args):
        """Rebuild what depends on the box and on the saved remote: the current row, the what-to-do line, the checks, the buttons."""
        busy = self._busy()
        remote = self._remote
        if not self._loaded:
            self._set_current("", READING)
        elif remote is None:
            self._set_current("", NONE_SET)
        else:
            shown = gitaddress.shown(remote.url)
            self._set_current(shown, shown)
        typed = self._typed()
        if self._loaded:
            self._next_step.setText(self._next_step_text(typed))
        else:
            self._next_step.setText("")
        self._next_step.setVisible(self._loaded)
        self._refresh_checks(typed)
        address = typed if isinstance(typed, gitaddress.Address) else None
        ready = self._loaded and not busy
        can_save = ready and address is not None and self._differs(address)
        self._save_button.setEnabled(can_save)
        if can_save:
            tip = SAVE_TIP
        elif busy or not self._loaded:
            tip = SAVE_TIP_WAIT if busy else ""
        elif typed is None:
            tip = SAVE_TIP_BLANK
        elif isinstance(typed, str):
            tip = GLYPH_ERROR + typed
        else:
            tip = SAVE_TIP_SAME
        self._save_button.setToolTip(tip)
        self._save_button.setStatusTip(tip)
        can_check = address is not None and not busy
        self._check_button.setEnabled(can_check)
        if can_check:
            check_tip = CHECK_TIP
        elif busy:
            check_tip = CHECK_TIP_WAIT
        elif typed is None:
            check_tip = CHECK_TIP_BLANK
        else:
            check_tip = GLYPH_ERROR + typed if isinstance(typed, str) else ""
        self._check_button.setToolTip(check_tip)
        self._check_button.setStatusTip(check_tip)
        self._remove_button.setVisible(self._loaded and remote is not None)
        self._remove_button.setEnabled(ready)
        # the box stays usable while the first read runs; not while a save or a check works on the text in it
        self._address.setEnabled(self._write_task is None and self._check_task is None)
        self._fit_height()

    def _set_current(self, full: str, shown: str):
        if full:
            font = QFont(theme.MONO_FAMILY)
            font.setPointSize(theme.MONO_PT)
            self._current.setFont(font)
            self._current.setStyleSheet("")
        else:
            self._current.setFont(self.font())
            self._current.setStyleSheet(f"color: {theme.MUTED};")
        self._current.set_full_text(shown)

    def _refresh_checks(self, typed):
        """The form check row: one line for the first failing check, or the tick for an address that passes."""
        if self._result.isVisible() or typed is None:
            self._check_row.hide()
            return
        if isinstance(typed, str):
            self._check_row.setStyleSheet(f"color: {theme.ERROR};")
            self._check_row.setText(GLYPH_ERROR + typed)
        else:
            self._check_row.setStyleSheet(f"color: {theme.SUCCESS};")
            self._check_row.setText(GLYPH_OK + gitaddress.ADDRESS_OK)
        self._check_row.show()

    def _show_result(self, sentence: str, severity: Severity, tooltip: str = ""):
        glyph = GLYPH_OK if severity in (Severity.SUCCESS, Severity.INFO) else GLYPH_ERROR
        colour = theme.SUCCESS if glyph == GLYPH_OK else theme.ERROR
        self._result.setStyleSheet(f"color: {colour};")
        self._result.setText(glyph + sentence)
        self._result.setToolTip(plain_tip(tooltip or sentence))
        self._result.show()
        self._check_row.hide()
        self._hide_network_row()
        self._fit_height()

    # -- Check Address (the one network call of this window; only when pressed, D-08) --------------------------------

    def _hide_network_row(self):
        self._net_row.hide()
        self._net_note.hide()

    def _on_check(self):
        typed = self._typed()
        core = self._core
        if (
            core.check_online is None or self._busy() or self._closing or not isinstance(typed, gitaddress.Address)
            or not self._check_button.isEnabled()
        ):
            return
        url, root = typed.url, self._custom.parent
        self._result.hide()
        self._hide_network_row()
        self._check_stop = stop = threading.Event()
        self._net_busy_label.setText(CHECKING.format(host=_short(typed.host)))
        self._net_busy_label.setToolTip(plain_tip(typed.host))
        self._net_cancel.setEnabled(True)
        self._net_busy.show()

        def work():
            return core.check_online(url, stop=stop.is_set, root=root)

        self._check_task = self._spawn(
            work, self._on_check_done,
            lambda text: self._on_check_done(None, failure=text), "git-check-address",
        )
        self._refresh()
        self._net_cancel.setFocus()

    def _on_cancel_check(self):
        """Cancel Check: the process tree this app started ends; the answer is `Cancelled. Nothing was saved.`."""
        if self._check_task is None:
            return
        self._check_stop.set()
        self._net_cancel.setEnabled(False)

    def _on_check_done(self, outcome, failure: str = ""):
        if not isValid(self):
            return
        self._check_task = None
        if self._closing:
            return
        self._net_busy.hide()
        if outcome is None:
            sentence = gittexts.STEP_STOPPED.format(reason=gitaddress.shown(failure)[:200])
            self._show_network_row(sentence, Severity.ERROR)
        else:
            self._show_network_row(outcome.text, outcome.level, outcome.note, ok=outcome.ok)
            if outcome.output and outcome.level == Severity.ERROR:
                self._net_row.setToolTip(plain_tip(outcome.text))
        self._address.setFocus()
        self._refresh()

    def _show_network_row(self, sentence: str, level: Severity, note: str = "", *, ok: bool = False):
        """One row for the answer of a check, and one log line of the same sentence without its glyph (the one surface)."""
        sentence, note = gitaddress.shown(sentence), gitaddress.shown(note)  # nothing that names an address shows a secret
        if level == Severity.ERROR:
            glyph, colour, log_level = GLYPH_ERROR, theme.ERROR, Severity.ERROR
        elif level == Severity.WARNING:
            glyph, colour, log_level = GLYPH_WARNING, theme.AMBER, Severity.WARNING
        elif ok:
            glyph, colour, log_level = GLYPH_OK, theme.SUCCESS, Severity.INFO
        else:
            glyph, colour, log_level = "", theme.MUTED, Severity.INFO  # a cancelled check: neither a success nor a failure
        self._net_row.setStyleSheet(f"color: {colour};")
        self._net_row.setText(glyph + _short(sentence, 200))
        self._net_row.setToolTip(plain_tip(sentence))
        self._net_row.show()
        issues = [Issue(log_level, "gitsync.check_address", sentence)]
        if note:
            self._net_note.setText(GLYPH_WARNING + note)
            self._net_note.setToolTip(plain_tip(note))
            self._net_note.show()
            issues.append(Issue(Severity.WARNING, "gitsync.check_address_note", note))
        else:
            self._net_note.hide()
        self.issues_logged.emit(issues)

    def _stop_check(self, *, wait: bool):
        """End a running check: the process tree is stopped; the answer is dropped. wait lets the worker return first."""
        task = self._check_task
        if task is None:
            return
        self._check_stop.set()
        if wait:
            deadline = time.monotonic() + 20.0
            while task.is_running() and time.monotonic() < deadline:
                time.sleep(0.02)
        task.cancel()
        self._check_task = None

    # -- saving and removing ------------------------------------------------------------------------------

    def _on_save(self):
        typed = self._typed()
        if self._busy() or self._closing or not isinstance(typed, gitaddress.Address) or not self._save_button.isEnabled():
            return
        url = typed.url
        self._result.hide()
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            return core.set_remote(ctx, custom, url)

        self._write_task = self._spawn(
            work,
            lambda outcome: self._on_save_done(outcome, url),
            lambda text: self._on_save_done(Issue(Severity.ERROR, "gitconfig.write_failed", text), url),
            "git-remote-save",
        )
        self._refresh()

    def _on_save_done(self, outcome, url: str):
        if not isValid(self):
            return
        self._write_task = None
        if self._closing:
            return
        if isinstance(outcome, Issue):
            sentence = SAVE_FAILED.format(reason=gitaddress.shown(outcome.text))
            self._show_result(sentence, Severity.ERROR)
            self.issues_logged.emit([Issue(Severity.ERROR, outcome.code, sentence)])
            self._refresh()
            return
        address = gitaddress.display(url)
        sentence = SAVED.format(address=address)
        self._show_result(SAVED.format(address=_short(address)), Severity.SUCCESS, sentence)
        self.issues_logged.emit([Issue(Severity.SUCCESS, "gitconfig.remote_saved", sentence)])
        self.remote_changed.emit()
        self._address.setFocus()
        self._load()  # the current row shows what Git answers after the save

    def _on_remove_confirmed(self):
        if self._busy() or self._closing or self._remote is None:
            return
        self._show_page(_PAGE_FORM)
        self._result.hide()
        core, custom = self._core, self._custom

        def work():
            ctx = self._context()
            if isinstance(ctx, Issue):
                return ctx
            return core.remove_remote(ctx, custom)

        self._write_task = self._spawn(
            work,
            self._on_remove_done,
            lambda text: self._on_remove_done(Issue(Severity.ERROR, "gitconfig.write_failed", text)),
            "git-remote-remove",
        )
        self._refresh()

    def _on_remove_done(self, outcome):
        if not isValid(self):
            return
        self._write_task = None
        if self._closing:
            return
        if isinstance(outcome, Issue):
            sentence = REMOVE_FAILED.format(reason=gitaddress.shown(outcome.text))
            self._show_result(sentence, Severity.ERROR)
            self.issues_logged.emit([Issue(Severity.ERROR, outcome.code, sentence)])
            self._refresh()
            return
        self._address.clear()  # the old address would offer to link Custom again at once
        self._touched = False
        self._show_result(REMOVED, Severity.SUCCESS)
        self.issues_logged.emit([Issue(Severity.INFO, "gitconfig.remote_removed", REMOVED)])
        self.remote_changed.emit()
        self._address.setFocus()
        self._load()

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
        """True while a save or a removal runs: it is a moment long and cannot be stopped halfway."""
        return self._write_task is not None

    def remote(self) -> "gitconfig.Remote | None":
        """What the window last read (None: no remote, or not read yet)."""
        return self._remote

    def page(self) -> str:
        """`form` or `remove`: the page in front."""
        return "remove" if self._stack.currentIndex() == _PAGE_REMOVE else "form"

    def done(self, r: int):
        if self._write_task is not None:
            return  # a save is a moment long and cannot be stopped halfway
        if self._closing:
            return
        self._stop_check(wait=True)  # a check still asking the repository ends with the window: no process is left running
        if self._stack.currentIndex() == _PAGE_REMOVE and int(r) == int(QDialog.DialogCode.Rejected):
            self._show_page(_PAGE_FORM)  # Esc and the close box answer Keep Remote
            return
        self._closing = True
        if self._read_task is not None:
            self._read_task.cancel()
        self._read_task = None
        super().done(r)

    def closeEvent(self, event):
        if self._write_task is not None:
            event.ignore()
            return
        super().closeEvent(event)


def open_remote_window(
    root: Path,
    parent,
    *,
    core: RemoteCore | None = None,
    show_guide: Callable[[str], None] | None = None,
    on_log: Callable[[list], None] | None = None,
    on_closed: Callable[[], None] | None = None,
) -> RemoteDialog:
    """Open the window over `parent` (window-modal), centred on it; on_closed runs when it is closed, after the last change."""
    from .import_dialog import centre_window  # the import window imports the panel; keep this module a leaf of the widgets

    dialog = RemoteDialog(root, core=core, show_guide=show_guide, parent=parent)
    if on_log is not None:
        dialog.issues_logged.connect(on_log)
    if on_closed is not None:
        dialog.finished.connect(lambda _result: on_closed())
    dialog.finished.connect(dialog.deleteLater)
    centre_window(dialog, parent)
    dialog.open()
    return dialog
