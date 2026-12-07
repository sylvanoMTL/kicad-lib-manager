"""The Remote window with a fake core (Phase 22-13, GIT-03): frame, form checks, save, change, remove, secrets, geometry.

No Git runs here: the core's read, set and remove are fakes that record their calls, so the window is driven exactly as
it is with Git and no setting of the machine is read or written; the real Git is in tests/test_gitconfig.py. The core has
no network function at all (check_online is None in this plan), so a test that passes proves nothing in the window can
reach the network. Made-up `example.com` addresses and an obvious sample secret only.
"""

import threading
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QScrollBar, QWidget

from kicad_lib_manager import gitaddress, gitconfig
from kicad_lib_manager.gitconfig import Remote
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import remote_dialog as rd
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.remote_dialog import RemoteCore, RemoteDialog

GOOD = "https://example.com/owner/repository"
OTHER = "https://example.com/other/place"
PLANTED = "sample-word-1234"


class Script:
    """The fake core: what it answers, and what it was asked."""

    def __init__(self, remote=None, set_result=None, remove_result=None, read_result=None):
        self.remote = remote
        self.set_result = set_result
        self.remove_result = remove_result
        self.read_result = read_result
        self.reads = 0
        self.sets: list[str] = []
        self.removes = 0
        self.gate: threading.Event | None = None  # a write waits here until the test lets it go

    def read_remote(self, ctx, repo):
        self.reads += 1
        return self.read_result if self.read_result is not None else self.remote

    def set_remote(self, ctx, repo, address):
        if self.gate is not None:
            self.gate.wait(10)
        self.sets.append(address)
        if self.set_result is None:
            self.remote = Remote(address)  # what a real save leaves behind: one address, no second one
        return self.set_result

    def remove_remote(self, ctx, repo):
        if self.gate is not None:
            self.gate.wait(10)
        self.removes += 1
        if self.remove_result is None:
            self.remote = None
        return self.remove_result

    def core(self) -> RemoteCore:
        return RemoteCore(
            read_remote=self.read_remote, set_remote=self.set_remote, remove_remote=self.remove_remote,
            find_git=lambda root: GitContext(Path("git")),
        )


@pytest.fixture
def make_dialog(qtbot, tmp_path):
    def make(script: Script | None = None, **kwargs) -> RemoteDialog:
        script = script or Script()
        dialog = RemoteDialog(tmp_path, core=script.core(), **kwargs)
        qtbot.addWidget(dialog)
        dialog.script = script
        dialog.logged = []
        dialog.changed = []
        dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
        dialog.remote_changed.connect(lambda: dialog.changed.append(1))
        dialog.show()
        qtbot.waitUntil(lambda: script.reads >= 1 and dialog._read_task is None, timeout=10000)
        return dialog

    return make


def type_into(field, text):
    """What the user typing the text does: the box changes and says it was edited."""
    field.setText(text)
    field.textEdited.emit(text)


def wait_idle(qtbot, dialog):
    qtbot.waitUntil(lambda: not dialog._busy(), timeout=10000)


def save(qtbot, dialog):
    assert dialog._save_button.isEnabled()
    dialog._save_button.click()
    wait_idle(qtbot, dialog)


def visible_texts(dialog) -> list[str]:
    """Every text a user can read in the window: labels, tips of every widget, button texts, the window title (never the box)."""
    texts = [dialog.windowTitle()]
    for widget in dialog.findChildren(QWidget):
        texts.extend([widget.toolTip(), widget.statusTip(), widget.accessibleName()])
        if isinstance(widget, QLabel):
            texts.append(widget.text())
        if isinstance(widget, QPushButton):
            texts.append(widget.text())
    return [text for text in texts if text]


# -- the frame ---------------------------------------------------------------------------------------------------


def test_the_frame_texts_and_keys(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog.windowTitle() == "Remote - KiCad Library Manager"
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.minimumWidth() == 560 and dialog.width() == 640
    assert dialog._address.accessibleName() == "Web address" and dialog._address.minimumHeight() >= 28
    assert dialog._address.placeholderText() == "https://github.com/owner/repository"
    assert dialog._address.isClearButtonEnabled()
    assert dialog._address.hasFocus()  # the first editable control
    assert dialog._close_button.isDefault() and not dialog._save_button.isDefault()
    texts = [label.text() for label in dialog.findChildren(QLabel)]
    assert rd.LEAD_TEXT in texts and rd.CREATE_HINT in texts and rd.SIGN_IN_NOTE in texts and rd.HEADING_TEXT in texts
    assert rd.LEAD_TEXT == (
        "A remote is a copy of Custom kept on GitHub, so your parts are saved off this computer. "
        "Push sends your commits to it; Pull brings back changes made on another computer."
    )
    assert rd.SIGN_IN_NOTE == (
        "If GitHub asks you to sign in, a browser window opens. Sign in there; Git remembers it. "
        "This app never asks for, sees or stores your password."
    )
    assert rd.CREATE_HINT == "Create it empty: no README, no .gitignore, no licence. Then paste its address here."


def test_the_link_to_github_s_page_for_a_new_repository(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog._link.url() == "https://github.com/new"
    assert dialog._link.link_text() == "Create an empty repository on GitHub"
    assert "https://github.com/new" in dialog._link.text()


def test_the_window_resizes_in_width_only(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    dialog.resize(760, 900)
    qtbot.waitUntil(lambda: dialog.width() == 760, timeout=5000)
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    assert dialog.height() < 900


def test_one_accent_button_and_it_is_save_remote(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    accent = [b for b in dialog.findChildren(QPushButton) if b.styleSheet() == theme.PRIMARY_BUTTON_QSS]
    assert accent == [dialog._save_button]
    assert dialog._save_button.text() == "Save Remote" and dialog._close_button.styleSheet() == ""


def test_there_is_no_check_address_button_and_no_network_function(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    assert dialog._core.check_online is None
    assert RemoteCore().check_online is None
    shown = [b.text() for b in dialog.findChildren(QPushButton) if b.isVisibleTo(dialog)]
    assert shown == ["Remove Remote", "Save Remote", "Close"]


def test_the_help_button_opens_the_git_page(qtbot, make_dialog):
    topics = []
    dialog = make_dialog(show_guide=topics.append)
    dialog._help_button.click()
    assert topics == ["git"]
    assert dialog._help_button.shortcut().toString() == "F1"


def test_escape_closes_and_enter_neither_closes_nor_saves(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._address, GOOD)
    QTest.keyClick(dialog._address, Qt.Key.Key_Return)
    QTest.keyClick(dialog._address, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.isVisible() and dialog.script.sets == []
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_the_close_button_closes(qtbot, make_dialog):
    dialog = make_dialog()
    dialog._close_button.click()
    assert not dialog.isVisible() and dialog.result() == QDialog.DialogCode.Rejected


# -- no remote yet: the empty state, and what to do now --------------------------------------------------------------


def test_without_a_remote_the_window_says_so_and_what_to_do(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog._current.full_text() == "None set yet"
    assert dialog._next_step.text() == rd.NEXT_NONE
    assert "create an empty repository there" in rd.NEXT_NONE and "press Save Remote" in rd.NEXT_NONE
    assert not dialog._remove_button.isVisibleTo(dialog)  # Remove Remote only with a remote
    assert not dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == rd.SAVE_TIP_BLANK
    assert not dialog._check_row.isVisibleTo(dialog)  # a blank box is not scolded


def test_a_typed_https_address_enables_save_and_says_what_save_does(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._address, GOOD)
    assert dialog._check_row.isVisibleTo(dialog) and dialog._check_row.text() == "✓ This is an https address."
    assert dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == "Link Custom to the address in the box. Nothing is sent to GitHub."
    assert dialog._next_step.text() == rd.NEXT_NONE_READY
    assert "Nothing is sent now" in dialog._next_step.text()
    assert dialog.script.sets == []  # typing writes nothing


def test_save_remote_calls_the_core_once_and_says_what_happened(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._address, "  https://Example.com/owner/repository.git/  ")
    save(qtbot, dialog)
    assert dialog.script.sets == ["https://example.com/owner/repository.git"]  # the stored form, no space, no slash
    sentence = "Custom is linked to example.com/owner/repository. Press Git > Check Remote to see what is waiting."
    assert dialog._result.text() == "✓ " + sentence
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.SUCCESS, sentence)]  # the log: the same, no glyph
    assert dialog.changed == [1]
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    assert dialog._current.full_text() == "https://example.com/owner/repository.git"
    assert not dialog._check_row.isVisibleTo(dialog)  # the result row replaces the check rows


def test_after_a_save_there_is_nothing_to_do_and_save_is_off(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._address, GOOD)
    save(qtbot, dialog)
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    assert dialog._next_step.text() == rd.NEXT_SAME
    assert not dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == "Nothing to save: Custom is already linked to this address."
    assert dialog._remove_button.isVisibleTo(dialog)
    dialog._save_button.click()  # a stale click does nothing
    assert dialog.script.sets == [GOOD]


def test_a_remote_set_already_is_shown_and_there_is_nothing_to_save(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    assert dialog._current.full_text() == GOOD
    assert dialog._address.text() == GOOD  # the box starts from the saved address
    assert dialog._next_step.text() == rd.NEXT_SAME
    assert not dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == rd.SAVE_TIP_SAME
    assert dialog._remove_button.isVisibleTo(dialog)
    # the same address in another spelling is the same address
    type_into(dialog._address, "https://EXAMPLE.com/owner/repository/")
    assert not dialog._save_button.isEnabled()


def test_a_changed_address_replaces_the_remote_and_says_nothing_changes_on_github(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    type_into(dialog._address, OTHER)
    assert dialog._save_button.isEnabled()
    assert dialog._next_step.text() == rd.NEXT_CHANGE
    assert "nothing on GitHub changes" in dialog._next_step.text()
    save(qtbot, dialog)
    assert dialog.script.sets == [OTHER]
    assert dialog._result.text().startswith("✓ Custom is linked to example.com/other/place.")


def test_an_emptied_box_with_a_remote_says_how_to_change_or_remove(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    type_into(dialog._address, "")
    assert dialog._next_step.text() == rd.NEXT_SET_EMPTY
    assert not dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == rd.SAVE_TIP_BLANK


# -- the form checks: one sentence each, no network ----------------------------------------------------------------

NOT_HTTPS = (
    "Use an https:// address, for example https://github.com/owner/repository. "
    "Other kinds of address are not supported."
)
HAS_SECRET = (
    "Remove the user name and password from the address. Git asks you to sign in when you push, "
    "so paste only the web address of the repository."
)
BAD_CHARACTERS = (
    "The address has spaces or other characters a web address cannot hold. "
    "Remove them, or paste the address again from your browser."
)


@pytest.mark.parametrize(
    ("text", "sentence"),
    [
        ("git@example.com:owner/repository.git", NOT_HTTPS),
        ("ssh://example.com/owner/repository", NOT_HTTPS),
        ("http://example.com/owner/repository", NOT_HTTPS),
        ("C:/some/folder", NOT_HTTPS),
        ("example.com/owner/repository", NOT_HTTPS),
        ("https://example.com", NOT_HTTPS),
        ("https://example.com/owner/repository with space", BAD_CHARACTERS),
        ("https://example.com/owner/repository?x=1", BAD_CHARACTERS),
        ("https://example.com/owner/repository#top", BAD_CHARACTERS),
        ("https://user@example.com/owner/repository", HAS_SECRET),
        (f"https://user:{PLANTED}@example.com/owner/repository", HAS_SECRET),
        ("https://example.com/ghp_abcdefghijklmnopqrstuvwxyz", HAS_SECRET),
    ],
)
def test_each_form_row_for_its_input_with_no_network_call_and_nothing_stored(qtbot, make_dialog, text, sentence):
    dialog = make_dialog()
    type_into(dialog._address, text)
    assert dialog._check_row.isVisibleTo(dialog) and dialog._check_row.text() == "✖ " + sentence
    assert not dialog._save_button.isEnabled()
    assert dialog._save_button.toolTip() == "✖ " + sentence
    dialog._save_button.click()
    assert dialog.script.sets == [] and dialog.logged == []  # a form check is a hint: no core call, no log line


def test_a_pasted_address_with_a_password_is_refused_and_appears_nowhere(qtbot, make_dialog, dialogs):
    dialog = make_dialog()
    type_into(dialog._address, f"https://user:{PLANTED}@example.com/owner/repository")
    assert dialog._check_row.text() == "✖ " + HAS_SECRET
    assert not dialog._save_button.isEnabled()
    dialog._save_button.click()
    QTest.keyClick(dialog._address, Qt.Key.Key_Return)
    assert dialog.script.sets == [] and dialog.script.remote is None
    for text in visible_texts(dialog) + [i.text for i in dialog.logged]:
        assert PLANTED not in text and "user:" not in text
    assert dialogs.calls == []


def test_a_form_check_changes_with_each_edit(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._address, "git@example.com:o/r")
    assert dialog._check_row.text() == "✖ " + NOT_HTTPS
    type_into(dialog._address, GOOD)
    assert dialog._check_row.text() == "✓ This is an https address."
    type_into(dialog._address, "")
    assert not dialog._check_row.isVisibleTo(dialog)


def test_a_stored_address_with_a_user_part_is_shown_without_it_and_save_is_on_at_once(qtbot, make_dialog, dialogs):
    stored = Remote(f"https://user:{PLANTED}@example.com/owner/repository")
    dialog = make_dialog(Script(stored))
    assert dialog._current.full_text() == GOOD  # cut out of the row and of its tooltip
    assert dialog._address.text() == GOOD  # the box holds the cleaned address
    assert dialog._save_button.isEnabled()  # it differs from what is stored
    assert dialog._next_step.text() == rd.NEXT_STORED_SECRET
    for text in visible_texts(dialog):
        assert PLANTED not in text
    save(qtbot, dialog)
    assert dialog.script.sets == [GOOD]
    assert dialog.script.remote == Remote(GOOD)  # the stored secret is replaced
    for text in visible_texts(dialog) + [i.text for i in dialog.logged]:
        assert PLANTED not in text
    assert dialogs.calls == []


def test_a_stored_address_that_is_not_https_is_shown_and_can_be_replaced(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote("git@example.com:owner/repository.git")))
    assert dialog._current.full_text() == "git@example.com:owner/repository.git"
    assert dialog._address.text().startswith("git@")  # nothing to clean: the box shows what is stored
    assert not dialog._save_button.isEnabled()
    assert dialog._next_step.text() == rd.NEXT_FIX_SET  # the form check says why
    type_into(dialog._address, GOOD)
    assert dialog._next_step.text() == rd.NEXT_STORED_OTHER
    assert dialog._save_button.isEnabled()


def test_a_stored_second_sending_address_is_replaced_by_a_save_of_the_same_address(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD, push_url=OTHER)))
    assert dialog._save_button.isEnabled()  # the same address still differs: Save clears the second one
    assert dialog._next_step.text() == rd.NEXT_STORED_TWO
    save(qtbot, dialog)
    assert dialog.script.sets == [GOOD]


def test_a_stored_address_with_an_access_key_in_its_path_shows_no_key_and_fills_no_box(qtbot, make_dialog):
    key = "ghp_abcdefghijklmnopqrstuvwxyz"
    dialog = make_dialog(Script(Remote(f"https://example.com/{key}/repository")))
    assert key not in dialog._current.full_text() and key not in dialog._current.toolTip()
    assert dialog._address.text() == ""  # a masked address is never offered for saving
    for text in visible_texts(dialog):
        assert key not in text


# -- remove -----------------------------------------------------------------------------------------------------------


def test_the_remove_page_defaults_to_keep_remote_for_focus_enter_esc_and_the_close_box(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    dialog._remove_button.click()
    assert dialog.page() == "remove"
    assert dialog._keep_button.hasFocus() and dialog._keep_button.isDefault()
    assert not dialog._confirm_button.isDefault()
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert "Remove the remote?" in labels
    assert (
        "Custom will no longer be linked to example.com/owner/repository. Your commits stay in Custom, and nothing "
        "on GitHub is deleted. You can add the remote again at any time."
    ) in labels
    assert dialog._confirm_button.text() == "Remove Remote" and dialog._keep_button.text() == "Keep Remote"
    assert dialog._confirm_button.styleSheet() == ""  # plain: nothing is deleted
    # Enter, Ctrl+Return, Esc and the close box all keep the remote
    QTest.keyClick(dialog, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.page() == "remove" and dialog.script.removes == 0
    QTest.keyClick(dialog, Qt.Key.Key_Return)
    assert dialog.page() == "form" and dialog.script.removes == 0
    dialog._remove_button.click()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.page() == "form" and dialog.isVisible() and dialog.script.removes == 0
    dialog._remove_button.click()
    dialog.close()  # the close box
    assert dialog.page() == "form" and dialog.isVisible() and dialog.script.removes == 0


def test_enter_on_the_remove_button_never_removes(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    dialog._remove_button.click()
    dialog._confirm_button.setFocus()
    QTest.keyClick(dialog._confirm_button, Qt.Key.Key_Return)
    QTest.keyClick(dialog._confirm_button, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.script.removes == 0 and dialog.script.remote is not None


def test_keep_remote_goes_back_with_the_remote_as_it_was(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    dialog._remove_button.click()
    dialog._keep_button.click()
    assert dialog.page() == "form" and dialog._address.hasFocus()
    assert dialog._current.full_text() == GOOD and dialog.logged == []


def test_remove_remote_unlinks_custom_and_says_so(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    dialog._remove_button.click()
    dialog._confirm_button.click()
    wait_idle(qtbot, dialog)
    assert dialog.script.removes == 1
    assert dialog.page() == "form"
    assert dialog._result.text() == "✓ Custom is no longer linked to a remote."
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.INFO, "Custom is no longer linked to a remote.")]
    assert dialog.changed == [1]
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    assert dialog._current.full_text() == "None set yet"
    assert not dialog._remove_button.isVisibleTo(dialog)
    assert dialog._address.text() == ""  # the old address would offer to link Custom again at once
    assert not dialog._save_button.isEnabled()


def test_a_failed_save_changes_nothing_says_why_on_one_surface_and_opens_no_dialog(qtbot, make_dialog, dialogs):
    script = Script(Remote(GOOD), set_result=Issue(Severity.ERROR, "gitconfig.write_failed", "could not lock config file"))
    dialog = make_dialog(script)
    type_into(dialog._address, OTHER)
    save(qtbot, dialog)
    sentence = (
        "The remote could not be saved: could not lock config file. Nothing was changed. "
        "Close any program that is using Custom, then press Save Remote again."
    )
    assert dialog._result.text() == "✖ " + sentence
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.ERROR, sentence)]
    assert dialogs.calls == [] and dialog.changed == []
    assert dialog._current.full_text() == GOOD
    assert dialog._save_button.isEnabled()  # try again after closing the other program


def test_a_failed_removal_says_why_and_keeps_the_remote(qtbot, make_dialog, dialogs):
    script = Script(Remote(GOOD), remove_result=Issue(Severity.ERROR, "gitconfig.write_failed", "could not lock config file"))
    dialog = make_dialog(script)
    dialog._remove_button.click()
    dialog._confirm_button.click()
    wait_idle(qtbot, dialog)
    assert dialog._result.text().startswith("✖ The remote could not be removed: could not lock config file.")
    assert "press Remove Remote again" in dialog._result.text()
    assert dialogs.calls == [] and dialog.changed == []
    assert dialog._remove_button.isVisibleTo(dialog)


def test_a_reason_that_names_an_address_never_shows_its_secret(qtbot, make_dialog):
    reason = f"fatal: unable to access 'https://user:{PLANTED}@example.com/o/r.git/'"
    script = Script(Remote(GOOD), set_result=Issue(Severity.ERROR, "gitconfig.write_failed", reason))
    dialog = make_dialog(script)
    type_into(dialog._address, OTHER)
    save(qtbot, dialog)
    for text in visible_texts(dialog) + [i.text for i in dialog.logged]:
        assert PLANTED not in text


def test_a_read_that_fails_says_why_in_the_window_and_once_in_the_log(qtbot, make_dialog, dialogs):
    script = Script(read_result=Issue(Severity.ERROR, "gitconfig.read_failed", "not a git repository"))
    dialog = make_dialog(script)
    sentence = "The remote of Custom could not be read: not a git repository. Close this window, then open Git > Remote... again."
    assert dialog._result.text() == "✖ " + sentence
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.ERROR, sentence)]
    assert not dialog._save_button.isEnabled() and not dialog._remove_button.isVisibleTo(dialog)
    assert dialogs.calls == []


# -- while it writes: the window waits, and the close is ignored --------------------------------------------------------


def test_a_save_in_progress_blocks_the_close_and_a_second_save(qtbot, make_dialog):
    script = Script()
    script.gate = threading.Event()
    dialog = make_dialog(script)
    type_into(dialog._address, GOOD)
    dialog._save_button.click()
    try:
        assert dialog.is_busy() and not dialog._save_button.isEnabled() and not dialog._address.isEnabled()
        dialog.reject()
        dialog.close()
        assert dialog.isVisible()
    finally:
        script.gate.set()
    wait_idle(qtbot, dialog)
    assert script.sets == [GOOD]
    dialog.reject()
    assert not dialog.isVisible()


# -- the geometry backstop -----------------------------------------------------------------------------------------------


def test_a_150_character_address_elides_widens_nothing_and_shows_as_typed(qtbot, make_dialog):
    long_path = "owner-" + "x" * 80 + "/repository-" + "y" * 50  # 150 characters of path
    stored = f"https://example.com/{long_path}"
    assert len(long_path) >= 140
    dialog = make_dialog(Script(Remote(stored)))
    assert dialog.width() == 640
    assert dialog._current.full_text() == stored and dialog._current.toolTip() == stored
    assert "…" in dialog._current.text() and len(dialog._current.text()) < len(stored)
    assert dialog._current.text().startswith("https://example.") and dialog._current.text().endswith("y" * 10)  # middle
    # a long address typed and saved: the sentence is shortened, the whole address is its tooltip, the width is the same
    type_into(dialog._address, f"https://example.com/{long_path}-new")
    save(qtbot, dialog)
    assert dialog.width() == 640
    assert len(dialog._result.text()) < 140 and "..." in dialog._result.text()
    assert long_path in dialog._result.toolTip()
    assert [i.text for i in dialog.logged][0].count("-new") == 1  # the log keeps the whole address
    assert not [bar for bar in dialog.findChildren(QScrollBar) if bar.isVisible()]
    dialog.resize(560, 300)
    qtbot.wait(50)
    assert dialog.width() == 560  # narrower than opened, still no scroll bar and no wider window
    assert not [bar for bar in dialog.findChildren(QScrollBar) if bar.isVisible()]


def test_an_ampersand_in_a_stored_address_is_shown_as_typed(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote("https://example.com/a&b/c_&d")))
    assert dialog._current.text() == "https://example.com/a&b/c_&d"
    assert "&b" in dialog._current.text()


def test_the_window_is_as_tall_as_the_page_in_front(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    form_height = dialog.height()
    dialog._remove_button.click()
    assert dialog.page() == "remove"
    assert dialog.height() < form_height
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    dialog._keep_button.click()
    assert dialog.height() == form_height


# -- the words ---------------------------------------------------------------------------------------------------------


def test_every_text_is_plain_language(qtbot, make_dialog):
    banned = ("HEAD", "ref", "work tree", "origin", "upstream", "token", "staged", "fast-forward", "merge", "credential")
    dialog = make_dialog(Script(Remote(GOOD)))
    type_into(dialog._address, "git@example.com:o/r")
    sentences = visible_texts(dialog) + [
        rd.NEXT_NONE, rd.NEXT_NONE_READY, rd.NEXT_SAME, rd.NEXT_CHANGE, rd.NEXT_SET_EMPTY, rd.NEXT_FIX, rd.NEXT_FIX_SET,
        rd.NEXT_STORED_SECRET, rd.NEXT_STORED_OTHER, rd.NEXT_STORED_TWO, rd.SAVE_FAILED, rd.REMOVE_FAILED, rd.READ_FAILED,
        rd.REMOVE_BODY, rd.SAVED, rd.REMOVED, gitaddress.NOT_HTTPS, gitaddress.HAS_SECRET, gitaddress.BAD_CHARACTERS,
    ]
    import re

    for text in sentences:
        for word in banned:
            flags = 0 if word == "HEAD" else re.IGNORECASE
            assert not re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text, flags), (word, text)


def test_the_short_helper_keeps_head_and_tail():
    assert rd._short("short") == "short"
    shortened = rd._short("a" * 40 + "b" * 40, 20)
    assert len(shortened) == 20 and shortened.startswith("aaaa") and shortened.endswith("bbbb") and "..." in shortened


def test_the_real_core_is_the_default_and_names_the_gitconfig_functions():
    core = RemoteCore()
    assert core.read_remote is gitconfig.read_remote
    assert core.set_remote is gitconfig.set_remote
    assert core.remove_remote is gitconfig.remove_remote



def test_every_button_says_what_it_will_do(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    assert dialog._remove_button.toolTip() == (
        "Unlink Custom from its remote. Your commits stay, and nothing on GitHub is deleted. You are asked first."
    )
    assert dialog._close_button.toolTip() == "Close this window. An address you typed but did not save is not kept."
    type_into(dialog._address, OTHER)
    assert dialog._save_button.toolTip() == "Link Custom to the address in the box. Nothing is sent to GitHub."
    for button in (dialog._remove_button, dialog._save_button, dialog._close_button):
        assert button.toolTip() == button.statusTip()
    dialog._remove_button.click()
    assert dialog._confirm_button.toolTip() == "Unlink Custom from its remote now. Nothing on GitHub is deleted."
    assert dialog._keep_button.toolTip() == "Keep the link as it is and go back."


def test_a_window_with_the_remote_already_saved_says_so_and_offers_nothing_but_remove(qtbot, make_dialog):
    dialog = make_dialog(Script(Remote(GOOD)))
    assert "there is nothing to change here" in dialog._next_step.text()
    assert "Remove Remote to unlink Custom (nothing on GitHub is deleted)" in dialog._next_step.text()
    assert not dialog._save_button.isEnabled()
