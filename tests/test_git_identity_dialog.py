"""The Git Name and Email window with a fake core (Phase 22-10, GIT-04): frame, fields, scopes, texts, results.

No Git runs here: the core's read and write are fakes that record their calls, so the window is driven exactly as it
is with Git and no setting of the machine is read or written. The real Git is in tests/test_gitconfig.py and in
tests/test_commit_changes_git.py. Made-up names and `example.com` addresses only.
"""

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QScrollArea, QScrollBar

from kicad_lib_manager import gitconfig, userdirs
from kicad_lib_manager.gitconfig import Identity
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import git_identity_dialog as gid
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.git_identity_dialog import GitIdentityDialog, IdentityCore

NOT_SET = Identity("", "", gitconfig.SOURCE_NOT_SET)
OWN = Identity("Alex Example", "alex@example.com", gitconfig.SOURCE_CUSTOM, "Alex Example", "alex@example.com")
ACCOUNT = Identity(
    "Ann Account", "ann@example.com", gitconfig.SOURCE_ACCOUNT, account_name="Ann Account", account_email="ann@example.com"
)


class Script:
    """The fake core: what it answers, and what it was asked."""

    def __init__(self, identity=NOT_SET, write_result=None):
        self.identity = identity
        self.write_result = write_result
        self.reads = 0
        self.writes: list = []

    def read_identity(self, ctx, repo, **kwargs):
        self.reads += 1
        return self.identity

    def write_identity(self, ctx, repo, name, email, *, everywhere=False, account_file=None):
        self.writes.append((repo, name, email, everywhere))
        if self.write_result is None:
            # what a real save leaves behind, so the re-read after it shows it
            if everywhere:
                self.identity = Identity(name, email, gitconfig.SOURCE_ACCOUNT, "", "", name, email)
            else:
                self.identity = Identity(
                    name, email, gitconfig.SOURCE_CUSTOM, name, email, self.identity.account_name, self.identity.account_email
                )
        return self.write_result

    def core(self) -> IdentityCore:
        return IdentityCore(
            read_identity=self.read_identity, write_identity=self.write_identity,
            find_git=lambda root: GitContext(Path("git")),
        )


@pytest.fixture
def make_dialog(qtbot, tmp_path):
    def make(script: Script | None = None, **kwargs) -> GitIdentityDialog:
        script = script or Script()
        dialog = GitIdentityDialog(tmp_path, core=script.core(), **kwargs)
        qtbot.addWidget(dialog)
        dialog.script = script
        dialog.logged = []
        dialog.issues_logged.connect(lambda issues: dialog.logged.extend(issues))
        dialog.show()
        qtbot.waitUntil(lambda: script.reads >= 1 and dialog._read_task is None, timeout=10000)
        return dialog

    return make


def type_into(field, text):
    """What the user typing the text does: the field changes and says it was edited (QTest.keyClicks with a non-ASCII
    letter takes the offscreen platform down, so the user's edit is stood in for here; the Enter key test uses real keys)."""
    field.setText(text)
    field.textEdited.emit(text)


def now_texts(dialog):
    return dialog._now_name.full_text(), dialog._now_email.full_text(), dialog._now_source.text()


# -- the frame ---------------------------------------------------------------------------------------------------


def test_the_frame_texts_and_keys(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog.windowTitle() == "Git Name and Email - KiCad Library Manager"
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.minimumWidth() == 520 and dialog.width() == 560
    assert dialog._name.accessibleName() == "Name" and dialog._email.accessibleName() == "Email"
    assert dialog._name.minimumHeight() >= 28 and dialog._email.minimumHeight() >= 28
    assert dialog._close_button.isDefault() and not dialog._save_button.isDefault()
    assert dialog._close_button.text() == "Close"
    assert dialog._name.hasFocus()  # the first editable control
    assert not dialog._tick.isChecked()  # never pre-ticked
    assert dialog._tick.text() == "Use these for all my repositories on this Windows account"
    assert dialog._tick.isEnabled()
    labels = [label.text() for label in dialog.findChildren(type(dialog._now_source))]
    assert gid.LEAD_TEXT in labels and gid.TICK_HINT_CUSTOM in labels and gid.PRIVACY_TEXT in labels
    assert gid.HEADING_TEXT == "Who signs your commits"


def test_the_window_resizes_in_width_only(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    dialog.resize(700, 900)
    qtbot.waitUntil(lambda: dialog.width() == 700, timeout=5000)
    assert dialog.minimumHeight() == dialog.maximumHeight() == dialog.height()
    assert dialog.height() < 900


def test_one_accent_button_and_it_is_save(qtbot, make_dialog):
    dialog = make_dialog()
    assert theme.PRIMARY_BUTTON_QSS == dialog._save_button.styleSheet()
    assert dialog._close_button.styleSheet() == ""


def test_escape_closes_and_enter_neither_closes_nor_saves(qtbot, make_dialog):
    dialog = make_dialog(Script(OWN))
    type_into(dialog._email, "other@example.com")
    QTest.keyClick(dialog._email, Qt.Key.Key_Return)
    assert dialog.isVisible() and dialog.script.writes == []
    QTest.keyClick(dialog._name, Qt.Key.Key_Return)
    assert dialog._email.hasFocus() and dialog.isVisible()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_the_close_button_closes(qtbot, make_dialog):
    dialog = make_dialog()
    dialog._close_button.click()
    assert not dialog.isVisible() and dialog.result() == QDialog.DialogCode.Rejected


# -- the Now block and the four sources ----------------------------------------------------------------------------


def test_not_set_reads_muted_and_the_fields_start_empty(qtbot, make_dialog):
    dialog = make_dialog()
    assert now_texts(dialog) == ("not set", "not set", "Set for: not set")
    assert theme.MUTED in dialog._now_name.styleSheet() and theme.MUTED in dialog._now_email.styleSheet()
    assert dialog._name.text() == "" and dialog._email.text() == ""


@pytest.mark.parametrize(
    "source",
    [
        "Custom only",
        "all your repositories",
        "Git's own settings outside this app (your Windows account or the computer)",
        "not set",
    ],
)
def test_the_four_source_phrases(qtbot, make_dialog, source):
    dialog = make_dialog(Script(Identity("Alex Example", "alex@example.com", source)))
    assert now_texts(dialog) == ("Alex Example", "alex@example.com", f"Set for: {source}")
    assert dialog._name.text() == "Alex Example" and dialog._email.text() == "alex@example.com"
    assert gitconfig.SOURCE_CUSTOM == "Custom only" and gitconfig.SOURCE_ACCOUNT == "all your repositories"


def test_nothing_is_prefilled_from_anywhere_but_gits_answer(qtbot, make_dialog, monkeypatch):
    for name in ("USERNAME", "USER", "GITHUB_USER", "EMAIL"):
        monkeypatch.setenv(name, "Somebody Else")
    dialog = make_dialog()
    assert dialog._name.text() == "" and dialog._email.text() == ""


def test_values_are_plain_text_and_long_ones_elide_with_the_full_tooltip(qtbot, make_dialog):
    long_name = "R&D <Team> " + "n" * 150
    long_email = "x" * 150 + "@example.com"
    dialog = make_dialog(Script(Identity(long_name, long_email, gitconfig.SOURCE_OUTSIDE)))
    width = dialog.width()
    assert dialog._now_name.full_text() == long_name  # & and < are shown as typed (plain text, never markup)
    assert dialog._now_name.textFormat() == Qt.TextFormat.PlainText
    assert dialog._now_name.toolTip() == long_name and dialog._now_email.toolTip() == long_email
    assert dialog._now_name.text() != long_name  # shown elided in the middle
    assert dialog.width() == width and dialog.sizeHint().width() <= width
    assert dialog.findChildren(QScrollArea) == []
    assert not any(bar.isVisible() for bar in dialog.findChildren(QScrollBar))


# -- fields, messages and the Save button ---------------------------------------------------------------------------


def test_save_is_off_until_both_fields_are_valid_and_something_differs(qtbot, make_dialog):
    dialog = make_dialog()
    assert not dialog._save_button.isEnabled()
    type_into(dialog._name, "Alex Example")
    assert not dialog._save_button.isEnabled()  # the email is still blank
    type_into(dialog._email, "alex@example.com")
    assert dialog._save_button.isEnabled() and dialog.save_text() == "Save for Custom"


def test_saving_what_is_already_set_for_that_scope_is_not_offered(qtbot, make_dialog):
    dialog = make_dialog(Script(OWN))
    assert not dialog._save_button.isEnabled()  # the fields start with what Custom already has
    type_into(dialog._name, "Alex Example")
    assert not dialog._save_button.isEnabled()
    type_into(dialog._name, "Alex E.")
    assert dialog._save_button.isEnabled()


@pytest.mark.parametrize(
    ("name", "email", "name_message", "email_message"),
    [
        ("Alex <A>", "alex@example.com", "✖ The name cannot contain < or > or line breaks. Remove them.", ""),
        ("Alex>", "alex@example.com", "✖ The name cannot contain < or > or line breaks. Remove them.", ""),
        ("Alex", "alex", "", "✖ Enter an email address such as you@example.com."),
        ("Alex", "a@b@c", "", "✖ Enter an email address such as you@example.com."),
        ("Alex", "al ex@example.com", "", "✖ Enter an email address such as you@example.com."),
    ],
)
def test_field_messages_for_text_that_cannot_be_saved(qtbot, make_dialog, name, email, name_message, email_message):
    dialog = make_dialog()
    type_into(dialog._name, name)
    type_into(dialog._email, email)
    assert (dialog._name_message.text() if dialog._name_message.isVisibleTo(dialog) else "") == name_message
    assert (dialog._email_message.text() if dialog._email_message.isVisibleTo(dialog) else "") == email_message
    assert not dialog._save_button.isEnabled()
    assert theme.ERROR in dialog._name_message.styleSheet()


def test_blank_fields_are_refused_with_their_message_once_touched(qtbot, make_dialog):
    dialog = make_dialog(Script(OWN))
    type_into(dialog._name, "")
    type_into(dialog._email, "")
    assert dialog._name_message.isVisibleTo(dialog) and dialog._name_message.text() == "✖ Enter your name."
    assert dialog._email_message.isVisibleTo(dialog) and dialog._email_message.text() == "✖ Enter your email address."
    assert not dialog._save_button.isEnabled()
    type_into(dialog._name, "Alex")
    assert not dialog._name_message.isVisibleTo(dialog)  # hidden when fine


def test_a_blank_form_does_not_scold_before_it_is_touched(qtbot, make_dialog):
    dialog = make_dialog()
    assert not dialog._name_message.isVisibleTo(dialog) and not dialog._email_message.isVisibleTo(dialog)


def test_every_other_character_is_kept_as_typed(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._name, "Zoë Müller & Co")
    type_into(dialog._email, "zoe@example.com")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: bool(dialog.script.writes), timeout=10000)
    assert dialog.script.writes[0][1:] == ("Zoë Müller & Co", "zoe@example.com", False)


def test_a_space_at_either_end_is_dropped(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._name, "  Alex Example ")
    type_into(dialog._email, " alex@example.com ")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: bool(dialog.script.writes), timeout=10000)
    assert dialog.script.writes[0][1:3] == ("Alex Example", "alex@example.com")


# -- the scope tick and the three Save texts --------------------------------------------------------------------------


def test_the_button_texts_follow_the_tick_and_the_existing_account_identity(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))
    type_into(dialog._name, "New Nia")
    type_into(dialog._email, "nia@example.com")
    assert dialog.save_text() == "Save for Custom" and not dialog._replace_line.isVisibleTo(dialog)
    dialog._tick.setChecked(True)
    assert dialog.save_text() == "Replace for All Repositories"
    assert dialog._replace_line.isVisibleTo(dialog)
    assert dialog._replace_line.text() == (
        "⚠ This replaces the name and email Git uses for all your repositories: Ann Account <ann@example.com>."
    )
    assert theme.AMBER in dialog._replace_line.styleSheet()
    dialog._tick.setChecked(False)
    assert dialog.save_text() == "Save for Custom" and not dialog._replace_line.isVisibleTo(dialog)


def test_with_no_account_identity_the_tick_reads_save_for_all_repositories(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._name, "New Nia")
    type_into(dialog._email, "nia@example.com")
    dialog._tick.setChecked(True)
    assert dialog.save_text() == "Save for All Repositories" and not dialog._replace_line.isVisibleTo(dialog)


def test_the_amber_line_shows_only_when_the_old_identity_differs(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))
    dialog._tick.setChecked(True)
    type_into(dialog._name, "Ann Account")
    type_into(dialog._email, "ann@example.com")
    assert not dialog._replace_line.isVisibleTo(dialog) and dialog.save_text() == "Save for All Repositories"
    assert not dialog._save_button.isEnabled()  # equal to what is set for that scope
    type_into(dialog._email, "ann@example.org")
    assert dialog._replace_line.isVisibleTo(dialog) and dialog.save_text() == "Replace for All Repositories"


def test_the_amber_line_names_a_missing_old_value_as_not_set(qtbot, make_dialog):
    dialog = make_dialog(Script(Identity("Ann Account", "", gitconfig.SOURCE_ACCOUNT, account_name="Ann Account")))
    dialog._tick.setChecked(True)
    type_into(dialog._name, "Nia")
    type_into(dialog._email, "nia@example.com")
    assert dialog._replace_line.text() == (
        "⚠ This replaces the name and email Git uses for all your repositories: Ann Account <not set>."
    )


def test_a_long_old_identity_is_shortened_in_the_amber_line_and_whole_in_its_tooltip(qtbot, make_dialog):
    old = "O" * 150
    dialog = make_dialog(Script(Identity(old, "old@example.com", gitconfig.SOURCE_ACCOUNT, account_name=old, account_email="old@example.com")))
    width = dialog.width()
    dialog._tick.setChecked(True)
    type_into(dialog._name, "Nia")
    type_into(dialog._email, "nia@example.com")
    assert old not in dialog._replace_line.text() and old in dialog._replace_line.toolTip()
    assert dialog.width() == width


def test_the_tick_is_off_with_its_tooltip_in_a_rehearsal(qtbot, make_dialog, tmp_path, monkeypatch):
    monkeypatch.setattr(userdirs, "_scratch_root", tmp_path)
    dialog = make_dialog()
    assert not dialog._tick.isEnabled() and not dialog._tick.isChecked()
    assert dialog._tick.toolTip() == "Not available in a rehearsal: your account-wide Git settings are not touched."
    type_into(dialog._name, "Alex")
    type_into(dialog._email, "alex@example.com")
    assert dialog.save_text() == "Save for Custom"


# -- saving ---------------------------------------------------------------------------------------------------------


def test_save_for_custom_calls_the_core_once_with_the_typed_values_and_says_so(qtbot, make_dialog, tmp_path, dialogs):
    dialog = make_dialog()
    saved = []
    dialog.saved.connect(lambda: saved.append(True))
    type_into(dialog._name, "Alex Example")
    type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    assert dialog.script.writes == [(tmp_path / "Custom", "Alex Example", "alex@example.com", False)]
    sentence = "Git will sign your next commits as Alex Example <alex@example.com> (set for Custom only)."
    assert dialog._result.text() == f"✓ {sentence}"
    assert theme.SUCCESS in dialog._result.styleSheet()
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.SUCCESS, sentence)]  # the log: no glyph
    assert saved == [True] and dialogs.calls == []  # no dialog opens
    qtbot.waitUntil(lambda: now_texts(dialog)[:2] == ("Alex Example", "alex@example.com"), timeout=10000)  # read again
    assert dialog.script.reads == 2
    assert not dialog._save_button.isEnabled()  # now equal to what is set


def test_save_for_all_repositories_passes_the_scope_and_says_so(qtbot, make_dialog):
    dialog = make_dialog()
    type_into(dialog._name, "New Nia")
    type_into(dialog._email, "nia@example.com")
    dialog._tick.setChecked(True)
    dialog._save_button.click()
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    assert dialog.script.writes[0][3] is True
    assert dialog._result.text() == (
        "✓ Git will sign your next commits as New Nia <nia@example.com> (set for all your repositories)."
    )
    assert not dialog._tick.isChecked()  # the choice is not kept for the next save


def test_a_failed_save_says_why_changes_nothing_and_opens_no_dialog(qtbot, make_dialog, dialogs):
    script = Script(write_result=Issue(Severity.ERROR, "gitconfig.write_failed", "could not lock config file"))
    dialog = make_dialog(script)
    type_into(dialog._name, "Alex")
    type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    sentence = (
        "The name and email could not be saved: could not lock config file. Nothing was changed. "
        "Close any program that is using Custom, then press Save again."
    )
    assert dialog._result.text() == f"✖ {sentence}" and theme.ERROR in dialog._result.styleSheet()
    assert [(i.severity, i.text) for i in dialog.logged] == [(Severity.ERROR, sentence)]
    assert dialogs.calls == []
    assert dialog._name.isEnabled() and dialog._save_button.isEnabled()  # press Save again
    assert now_texts(dialog)[:2] == ("not set", "not set")


def test_a_save_in_progress_locks_the_form_and_ignores_close(qtbot, make_dialog):
    import threading

    gate = threading.Event()
    script = Script()
    real = script.write_identity

    def slow(*args, **kwargs):
        gate.wait(10)
        return real(*args, **kwargs)

    script.write_identity = slow
    dialog = make_dialog(script)
    type_into(dialog._name, "Alex")
    type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    assert dialog.is_busy() and not dialog._name.isEnabled() and not dialog._save_button.isEnabled()
    dialog.reject()
    assert dialog.isVisible()  # a save cannot be stopped halfway
    gate.set()
    qtbot.waitUntil(lambda: not dialog.is_busy(), timeout=10000)
    dialog.reject()
    assert not dialog.isVisible()


def test_a_second_press_while_saving_starts_no_second_write(qtbot, make_dialog):
    import threading

    gate = threading.Event()
    script = Script()
    real = script.write_identity
    script.write_identity = lambda *a, **k: (gate.wait(10), real(*a, **k))[1]
    dialog = make_dialog(script)
    type_into(dialog._name, "Alex")
    type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    dialog._on_save()
    gate.set()
    qtbot.waitUntil(lambda: not dialog.is_busy(), timeout=10000)
    assert len(script.writes) == 1


def test_git_that_cannot_be_asked_shows_one_row_and_logs_it(qtbot, tmp_path):
    from kicad_lib_manager.models import Issue

    core = IdentityCore(
        read_identity=lambda ctx, repo, **k: Issue(Severity.ERROR, "x", "the settings file is unreadable"),
        write_identity=lambda *a, **k: None,
        find_git=lambda root: GitContext(Path("git")),
    )
    dialog = GitIdentityDialog(tmp_path, core=core)
    qtbot.addWidget(dialog)
    logged = []
    dialog.issues_logged.connect(lambda issues: logged.extend(issues))
    dialog.show()
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    sentence = (
        "The name and email could not be read: the settings file is unreadable. "
        "Close this window, then open Git > Git Name and Email... again."
    )
    assert dialog._result.text() == f"✖ {sentence}"
    assert [i.text for i in logged] == [sentence]
    assert not dialog._save_button.isEnabled()


def test_git_missing_is_the_same_one_row(qtbot, tmp_path):
    core = IdentityCore(
        read_identity=lambda ctx, repo, **k: pytest.fail("no Git, no read"),
        write_identity=lambda *a, **k: None,
        find_git=lambda root: Issue(Severity.WARNING, "git.not_found", "git was not found on PATH"),
    )
    dialog = GitIdentityDialog(tmp_path, core=core)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    assert "git was not found on PATH" in dialog._result.text()


def test_help_opens_the_git_page_through_the_shared_guide(qtbot, make_dialog):
    topics = []
    dialog = make_dialog(show_guide=topics.append)
    dialog._help_button.click()
    assert topics == ["git"]


def test_the_window_never_writes_the_account_wide_settings_by_itself(qtbot, make_dialog):
    """Save for Custom passes everywhere=False and no account file: the real writer cannot reach the account settings."""
    dialog = make_dialog()
    type_into(dialog._name, "Alex")
    type_into(dialog._email, "alex@example.com")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: bool(dialog.script.writes), timeout=10000)
    assert [write[3] for write in dialog.script.writes] == [False]


# -- after the owner's look: say that nothing needs doing, enable Save only for a real change, say what the box reaches --

ALREADY = "Git already has your name and email, so you can close this window. Change them only if you want different ones."
NOTHING = "Nothing to save: Git already uses this name and email."
HINT_CUSTOM = "Only your Custom library will use them. Your other repositories keep theirs."
HINT_ACCOUNT = (
    "Every Git repository on this Windows account will use them, Custom included, also in other programs. "
    "Other repositories with their own name and email keep them."
)


def test_the_window_says_nothing_needs_doing_while_the_fields_equal_what_git_has(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))
    assert dialog._already_set.isVisibleTo(dialog) and dialog._already_set.text() == ALREADY
    assert dialog._already_set.styleSheet() == ""  # the normal text colour: not muted, not amber
    assert dialog._already_set.textFormat() == Qt.TextFormat.PlainText
    type_into(dialog._name, "Ann Accounts")
    assert not dialog._already_set.isVisibleTo(dialog)  # gone when a field is edited
    type_into(dialog._name, "Ann Account")
    assert dialog._already_set.isVisibleTo(dialog)  # and back when they are equal again


@pytest.mark.parametrize(
    "identity",
    [
        NOT_SET,
        Identity("Ann Account", "", gitconfig.SOURCE_ACCOUNT, account_name="Ann Account"),
        Identity("", "ann@example.com", gitconfig.SOURCE_ACCOUNT, account_email="ann@example.com"),
    ],
)
def test_the_notice_is_off_when_a_name_or_an_email_is_missing(qtbot, make_dialog, identity):
    dialog = make_dialog(Script(identity))
    assert not dialog._already_set.isVisibleTo(dialog)


def test_the_notice_also_shows_for_a_custom_only_or_outside_identity(qtbot, make_dialog):
    own = make_dialog(Script(OWN))
    outside = make_dialog(Script(Identity("Sam System", "sam@example.com", gitconfig.SOURCE_OUTSIDE)))
    assert own._already_set.isVisibleTo(own) and outside._already_set.isVisibleTo(outside)


def test_save_is_off_with_its_reason_when_the_fields_equal_what_git_uses(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))  # the account's identity and Save for Custom: it would change nothing
    assert not dialog._save_button.isEnabled() and dialog.save_text() == "Save for Custom"
    assert dialog._save_button.toolTip() == NOTHING
    type_into(dialog._email, "ann@example.org")
    assert dialog._save_button.isEnabled() and dialog._save_button.toolTip() == ""


def test_a_wrong_text_keeps_its_own_tooltip_not_the_nothing_to_save_one(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))
    type_into(dialog._email, "ann")
    assert dialog._save_button.toolTip() == "✖ Enter an email address such as you@example.com."


def test_ticking_the_box_enables_save_only_when_the_account_values_differ_or_are_not_set(qtbot, make_dialog):
    equal = make_dialog(Script(ACCOUNT))
    equal._tick.setChecked(True)
    assert not equal._save_button.isEnabled() and equal._save_button.toolTip() == NOTHING
    assert equal.save_text() == "Save for All Repositories"
    # a name that Custom has for itself only, the account has none: the box makes a change
    own_only = make_dialog(Script(OWN))
    assert not own_only._save_button.isEnabled()
    own_only._tick.setChecked(True)
    assert own_only._save_button.isEnabled() and own_only.save_text() == "Save for All Repositories"
    # the account holds other values: ticking the box with the fields as they are changes nothing, edited it replaces
    other = make_dialog(Script(Identity("Ann Account", "ann@example.com", gitconfig.SOURCE_CUSTOM, "Own Olga", "olga@example.com",
                                        "Ann Account", "ann@example.com")))
    assert other._name.text() == "Ann Account"
    other._tick.setChecked(True)
    assert other._save_button.isEnabled()  # Custom's own differing values would be removed: a change


def test_a_save_for_custom_with_the_fields_equal_to_custom_s_own_values_is_off(qtbot, make_dialog):
    dialog = make_dialog(Script(OWN))
    assert not dialog._save_button.isEnabled() and dialog._save_button.toolTip() == NOTHING


def test_the_line_under_the_box_says_what_the_current_choice_reaches(qtbot, make_dialog):
    dialog = make_dialog()
    assert dialog._tick_hint.text() == HINT_CUSTOM
    dialog._tick.setChecked(True)
    assert dialog._tick_hint.text() == HINT_ACCOUNT
    assert "Custom included" in dialog._tick_hint.text()
    dialog._tick.setChecked(False)
    assert dialog._tick_hint.text() == HINT_CUSTOM
    assert theme.MUTED in dialog._tick_hint.styleSheet()
    assert dialog._tick.text() == "Use these for all my repositories on this Windows account"  # the box keeps its text


def test_in_a_rehearsal_the_line_under_the_box_says_custom_only(qtbot, make_dialog, tmp_path, monkeypatch):
    monkeypatch.setattr(userdirs, "_scratch_root", tmp_path)
    dialog = make_dialog()
    assert dialog._tick_hint.text() == HINT_CUSTOM


def test_the_amber_line_and_the_three_save_texts_are_as_before(qtbot, make_dialog):
    dialog = make_dialog(Script(ACCOUNT))
    type_into(dialog._name, "New Nia")
    assert dialog.save_text() == "Save for Custom"
    dialog._tick.setChecked(True)
    assert dialog.save_text() == "Replace for All Repositories" and dialog._replace_line.isVisibleTo(dialog)
