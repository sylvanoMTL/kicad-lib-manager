"""The Git menu item and the Commit Changes (n) button follow one rule list (Phase 22, plan 08, UI-SPEC section 1).

Offscreen MainWindow tests with a fixed GitState (the autouse guard `_no_git_state_read.answer`): no Git starts. The
item and the button are checked together in every state, so they cannot disagree.
"""

import threading

import pytest
from collectionfixtures import make_collection

from kicad_lib_manager import gitops, gitstate, main_window, procs
from kicad_lib_manager.collection import Source
from kicad_lib_manager.gitstate import GitState
from kicad_lib_manager.models import ScanResult

READY = GitState(True, (2, 49, 0), True, "main", False, 2, 0)
COUNT_TIP = "2 parts in Custom are not committed. Review them and commit the ones you want (Ctrl+Shift+C)."


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read):
    """make(state=READY, hold_scan=False): a MainWindow whose Git read answers state; release(window) ends a held scan."""
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    gate = threading.Event()
    held = {"on": False}

    def fake_scan(root, progress=None, kicad_fp_dir=None, **kwargs):
        if held["on"]:
            gate.wait(10)
        return ScanResult()

    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", fake_scan)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(state: GitState = READY, *, hold_scan: bool = False):
        _no_git_state_read.answer = state
        held["on"] = hold_scan
        root = make_collection(tmp_path / "lib")
        make_project(tmp_path / "project")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        if not hold_scan:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
            qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)
        return window

    def release(window):
        held["on"] = False
        gate.set()
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)

    make.release = release
    make.guard = _no_git_state_read
    yield make
    held["on"] = False
    gate.set()


def assert_agree(window, *, enabled: bool, tip: str):
    """The menu item and the button decide the same: enabled flag, tool tip and status tip."""
    action, button = window._act_commit_changes, window._commit_changes_btn
    assert action.isEnabled() is enabled
    assert action.toolTip() == action.statusTip() == tip
    if not button.isHidden():
        assert button.isEnabled() is enabled
        assert button.toolTip() == button.statusTip() == tip


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


# -- the busy states: the same tip on the item and the button, their own tips back afterwards ---------------------------


def test_a_scan_disables_the_item_and_the_button_with_the_scan_tip(make_window):
    window = make_window(hold_scan=True)
    try:
        assert window._worker is not None
        assert_agree(window, enabled=False, tip="Wait for the scan to finish.")
    finally:
        make_window.release(window)
    assert_agree(window, enabled=True, tip=COUNT_TIP)
    assert not window._commit_changes_btn.isHidden()


def test_the_import_window_disables_both_and_gives_its_tips_back(make_window):
    window = make_window()
    assert_agree(window, enabled=True, tip=COUNT_TIP)
    window._import_dialog = object()
    try:
        window._refresh_library_actions()
        assert_agree(window, enabled=False, tip="Close the import window first.")
        assert not window._commit_changes_btn.isHidden()  # shown but disabled by the busy rules
    finally:
        window._import_dialog = None
    window._refresh_library_actions()
    assert_agree(window, enabled=True, tip=COUNT_TIP)


def test_the_migration_window_disables_both_and_gives_its_tips_back(make_window):
    window = make_window()
    window._migration_dialog = object()
    try:
        window._refresh_library_actions()
        assert_agree(window, enabled=False, tip="Close the migration window first.")
    finally:
        window._migration_dialog = None
    window._refresh_library_actions()
    assert_agree(window, enabled=True, tip=COUNT_TIP)


def test_catalog_work_disables_both_and_gives_its_tips_back(make_window, monkeypatch):
    window = make_window()
    monkeypatch.setattr(window, "_catalog_busy", lambda: True)
    window._refresh_busy_controls()
    assert_agree(window, enabled=False, tip="Wait for the library catalog to finish.")
    monkeypatch.setattr(window, "_catalog_busy", lambda: False)
    window._refresh_busy_controls()
    assert_agree(window, enabled=True, tip=COUNT_TIP)


def test_a_pending_install_or_migration_counts_as_the_import_and_migration_windows(make_window):
    window = make_window()
    window._pending_post_install = object()
    try:
        window._refresh_git_controls()
        assert_agree(window, enabled=False, tip="Close the import window first.")
    finally:
        window._pending_post_install = None
    window._pending_migration = True
    try:
        window._refresh_git_controls()
        assert_agree(window, enabled=False, tip="Close the migration window first.")
    finally:
        window._pending_migration = False
    window._refresh_git_controls()
    assert_agree(window, enabled=True, tip=COUNT_TIP)


def test_the_first_busy_rule_wins(make_window, monkeypatch):
    window = make_window()
    window._import_dialog = object()
    window._migration_dialog = object()
    monkeypatch.setattr(window, "_catalog_busy", lambda: True)
    try:
        assert window._git_busy_reason() == "Close the import window first."
        window._import_dialog = None
        assert window._git_busy_reason() == "Close the migration window first."
        window._migration_dialog = None
        assert window._git_busy_reason() == "Wait for the library catalog to finish."
    finally:
        window._import_dialog = window._migration_dialog = None


# -- the other rules, from the answer of the read ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "tip", "button_shown"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP, False),
        (GitState(True, (2, 20, 1), True, "main", False, 2, 0),
         "This needs Git 2.25 or newer; Git 2.20.1 was found. Update Git for Windows.", True),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP, False),
        (GitState(True, (2, 49, 0), True, "main", False, 0, 0),
         "Nothing to commit: every file in Custom is already committed.", False),
        (GitState(True, (2, 49, 0), True, "main", False, 1, 0),
         "1 part in Custom is not committed. Review them and commit the ones you want (Ctrl+Shift+C).", True),
        (GitState(True, (2, 49, 0), True, "main", False, 0, 3),
         "Files in Custom are not committed. Review them and commit them (Ctrl+Shift+C).", True),
    ],
    ids=["no-git", "old-git", "not-a-repository", "nothing", "one-part", "other-files"],
)
def test_the_item_and_the_button_follow_the_answer(make_window, state, tip, button_shown):
    window = make_window(state)
    enabled = tip.endswith("(Ctrl+Shift+C).")
    assert_agree(window, enabled=enabled, tip=tip)
    assert window._commit_changes_btn.isHidden() is not button_shown


def test_before_the_first_answer_the_item_is_enabled_with_the_not_known_tip(make_window):
    window = make_window(hold_scan=False)
    window._forget_git_state()
    assert window._git_state is None
    assert_agree(window, enabled=True, tip="Review what is not committed in Custom and commit it (Ctrl+Shift+C).")
    assert window._commit_changes_btn.isHidden()


# -- the menu -------------------------------------------------------------------------------------------------------


def test_the_git_menu_itself_is_never_disabled(make_window, monkeypatch):
    for state in (READY, GitState(False, None, False, None, False, None, None)):
        window = make_window(state)
        assert window._git_menu.menuAction().isEnabled()
        window._import_dialog = object()
        try:
            window._refresh_library_actions()
            assert window._git_menu.menuAction().isEnabled()
        finally:
            window._import_dialog = None
    held = make_window(hold_scan=True)
    try:
        assert held._git_menu.menuAction().isEnabled()
    finally:
        make_window.release(held)


def test_opening_the_menu_refreshes_from_the_kept_state_and_starts_no_process(make_window, monkeypatch):
    window = make_window()
    started = []
    monkeypatch.setattr(procs, "run_process", lambda *a, **k: started.append(a) or (_ for _ in ()).throw(AssertionError))
    monkeypatch.setattr(gitops, "run_git", lambda *a, **k: started.append(a) or (_ for _ in ()).throw(AssertionError))
    reads = len(make_window.guard.calls)
    # the kept state changes (a later answer); opening the menu shows it, nothing else happens
    window._git_state = GitState(True, (2, 49, 0), True, "main", False, 0, 0)
    window._act_commit_changes.setEnabled(True)
    window._act_commit_changes.setToolTip("stale")
    window._git_menu.aboutToShow.emit()
    assert_agree(window, enabled=False, tip="Nothing to commit: every file in Custom is already committed.")
    assert started == [] and len(make_window.guard.calls) == reads and window._git_state_task is None


# -- a trigger that arrives while the item is disabled -----------------------------------------------------------------


def test_a_trigger_while_busy_gives_one_information_dialog_and_one_log_line(make_window, dialogs):
    window = make_window(hold_scan=True)
    try:
        before = log_lines(window)
        window._open_commit_changes()
        assert [(c.title, c.lines, c.level) for c in dialogs.calls] == [
            ("Commit Changes", ("Wait for the scan to finish.",), "info")
        ]
        assert log_lines(window)[len(before):] == ["Wait for the scan to finish."]
        assert window._commit_changes_dialog is None
    finally:
        make_window.release(window)


@pytest.mark.parametrize(
    "state",
    [
        GitState(False, None, False, None, False, None, None),
        GitState(True, (2, 20, 1), True, "main", False, 2, 0),
        GitState(True, (2, 49, 0), False, None, False, None, None),
        GitState(True, (2, 49, 0), True, "main", False, 0, 0),
    ],
    ids=["no-git", "old-git", "not-a-repository", "nothing"],
)
def test_a_stale_shortcut_is_refused_with_the_tip_of_the_rule(make_window, dialogs, state):
    window = make_window(state)
    tip = window._act_commit_changes.toolTip()
    assert not window._act_commit_changes.isEnabled()
    before = log_lines(window)
    window._open_commit_changes()
    assert [(c.title, c.lines, c.level) for c in dialogs.calls] == [("Commit Changes", (tip,), "info")]
    assert log_lines(window)[len(before):] == [tip]
    assert window._commit_changes_dialog is None


def test_the_button_click_while_disabled_is_refused_the_same_way(make_window, dialogs):
    window = make_window(hold_scan=True)
    try:
        window._commit_changes_btn.setEnabled(True)  # a click that still arrives (a test, a stale press)
        window._commit_changes_btn.click()
        assert [c.title for c in dialogs.calls] == ["Commit Changes"]
    finally:
        make_window.release(window)


# -- Git > Git Name and Email... (plan 22-10): rules 1 to 3 only, one window, closing counts again ----------------------


def make_identity_core(saved):
    from kicad_lib_manager import gitconfig
    from kicad_lib_manager.widgets.git_identity_dialog import IdentityCore

    return IdentityCore(
        read_identity=lambda ctx, repo, **kw: gitconfig.Identity("", "", gitconfig.SOURCE_NOT_SET),
        write_identity=lambda ctx, repo, name, email, *, everywhere=False, account_file=None: saved.append((name, email, everywhere)),
        find_git=lambda root: gitops.GitContext(__import__("pathlib").Path("git")),
    )


@pytest.mark.parametrize("busy", ["scan", "import", "catalog"])
def test_the_identity_item_has_no_busy_rule(make_window, monkeypatch, busy):
    window = make_window(hold_scan=busy == "scan")
    try:
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", object())
        if busy == "catalog":
            monkeypatch.setattr(window, "_catalog_busy", lambda: True)
        window._refresh_git_controls()
        assert window._git_busy_reason() is not None
        item = window._act_git_identity
        assert item.isEnabled()
        assert item.toolTip() == item.statusTip() == "See and set the name and email Git puts on your commits."
    finally:
        if busy == "scan":
            make_window.release(window)
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", None)


@pytest.mark.parametrize(
    ("state", "tip"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP),
        (GitState(True, (2, 1), True, "main", False, 0, 0), "This needs Git 2.25 or newer; Git 2.1 was found. Update Git for Windows."),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP),
    ],
)
def test_the_identity_item_follows_rules_1_to_3(make_window, state, tip):
    window = make_window(state)
    item = window._act_git_identity
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == tip


def test_the_identity_item_has_no_shortcut_and_its_menu_text(make_window):
    window = make_window()
    assert window._act_git_identity.shortcut().isEmpty()
    assert window._act_git_identity.text() == "Git &Name and Email..."


def test_the_item_opens_one_window_and_closing_it_counts_again(qtbot, make_window, monkeypatch):
    saved: list = []
    monkeypatch.setattr(main_window, "IDENTITY_CORE", make_identity_core(saved))
    window = make_window()
    window.show()
    reads_before = len(make_window.guard.calls)
    window._act_git_identity.trigger()
    dialog = window._git_identity_dialog
    assert dialog is not None and dialog.isVisible() and dialog.parent() is window
    window._act_git_identity.trigger()  # a second trigger raises the same window
    assert window._git_identity_dialog is dialog
    qtbot.waitUntil(lambda: dialog.identity() is not None, timeout=10000)
    dialog._close_button.click()
    assert window._git_identity_dialog is None
    qtbot.waitUntil(lambda: len(make_window.guard.calls) > reads_before, timeout=10000)


def test_the_item_saves_for_custom_only_and_logs_the_sentence(qtbot, make_window, monkeypatch):
    saved: list = []
    monkeypatch.setattr(main_window, "IDENTITY_CORE", make_identity_core(saved))
    window = make_window()
    window.show()
    window._act_git_identity.trigger()
    dialog = window._git_identity_dialog
    qtbot.waitUntil(lambda: dialog.identity() is not None, timeout=10000)
    dialog._name.setText("Alex Example")
    dialog._name.textEdited.emit("Alex Example")
    dialog._email.setText("alex@example.com")
    dialog._email.textEdited.emit("alex@example.com")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: bool(saved), timeout=10000)
    qtbot.waitUntil(lambda: dialog._result.isVisibleTo(dialog), timeout=10000)
    assert saved == [("Alex Example", "alex@example.com", False)]
    assert "Git will sign your next commits as Alex Example <alex@example.com> (set for Custom only)." in log_lines(window)
    dialog._close_button.click()


def test_a_disabled_identity_item_is_ignored_silently(make_window, dialogs):
    window = make_window(GitState(False, None, False, None, False, None, None))
    window._open_git_identity()
    assert window._git_identity_dialog is None and dialogs.calls == []


# -- Git > History... (plan 22-12): rules 1 to 3 only, one window, no busy rule, no shortcut --------------------------


def make_history_core(calls=None):
    from pathlib import Path

    from kicad_lib_manager.widgets.history_dialog import HistoryCore

    return HistoryCore(
        find_git=lambda root: gitops.GitContext(Path("git")),
        commit_log=lambda ctx, repo, limit=500: ([], False),
        commit_file_changes=lambda ctx, repo, sha: [],
        current_branch=lambda ctx, repo: "main",
    )


@pytest.mark.parametrize("busy", ["scan", "import", "catalog"])
def test_the_history_item_has_no_busy_rule(make_window, monkeypatch, busy):
    window = make_window(hold_scan=busy == "scan")
    try:
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", object())
        if busy == "catalog":
            monkeypatch.setattr(window, "_catalog_busy", lambda: True)
        window._refresh_git_controls()
        assert window._git_busy_reason() is not None
        item = window._act_history
        assert item.isEnabled()
        assert item.toolTip() == item.statusTip() == "Look at the commits of Custom. Nothing can be changed there."
    finally:
        if busy == "scan":
            make_window.release(window)
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", None)


@pytest.mark.parametrize(
    ("state", "tip"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP),
        (GitState(True, (2, 1), True, "main", False, 0, 0), "This needs Git 2.25 or newer; Git 2.1 was found. Update Git for Windows."),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP),
    ],
)
def test_the_history_item_follows_rules_1_to_3(make_window, state, tip):
    window = make_window(state)
    item = window._act_history
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == tip


def test_the_history_item_has_no_shortcut_and_sits_between_the_second_separator_and_git_name_and_email(make_window):
    from menu_helpers import menu_layout

    window = make_window()
    assert window._act_history.shortcut().isEmpty()
    assert window._act_history.text() == "&History..."
    git = [path for path in menu_layout(window) if path.startswith("Git > ")]
    # plan 22-13 put its own block (Remote...) and a second separator before History...; plan 22-14 put Check Remote in it
    # and plan 22-15 Push after it, plan 22-16 Pull after Push
    assert git == [
        "Git > Commit Changes...", "Git > ---", "Git > Check Remote", "Git > Push", "Git > Pull", "Git > Remote...",
        "Git > ---", "Git > History...", "Git > Git Name and Email...",
    ]


def test_the_item_opens_one_window_and_closing_it_changes_nothing_in_the_count(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "HISTORY_CORE", make_history_core())
    window = make_window()
    window.show()
    reads_before = len(make_window.guard.calls)
    window._act_history.trigger()
    dialog = window._history_dialog
    assert dialog is not None and dialog.isVisible() and dialog.parent() is window
    window._act_history.trigger()  # a second trigger raises the same window
    assert window._history_dialog is dialog
    qtbot.waitUntil(lambda: dialog.shown_state() == "empty", timeout=10000)
    dialog._close_button.click()
    assert window._history_dialog is None
    qtbot.wait(100)
    assert len(make_window.guard.calls) == reads_before  # it reads only: nothing in Custom changed


def test_a_failed_history_read_is_logged_once_and_opens_no_dialog(qtbot, make_window, monkeypatch, dialogs):
    from kicad_lib_manager.models import Issue, Severity

    core = make_history_core()
    monkeypatch.setattr(main_window, "HISTORY_CORE", core.__class__(
        find_git=core.find_git, commit_log=lambda ctx, repo, limit=500: Issue(Severity.ERROR, "git.failed", "git log failed"),
        commit_file_changes=core.commit_file_changes, current_branch=core.current_branch,
    ))
    window = make_window()
    window.show()
    window._act_history.trigger()
    dialog = window._history_dialog
    qtbot.waitUntil(lambda: dialog.shown_state() == "unreadable", timeout=10000)
    assert [line for line in log_lines(window) if line.startswith("The history of Custom could not be read: git log failed.")]
    assert dialogs.calls == []
    dialog._close_button.click()


def test_closing_the_main_window_closes_the_history_window(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "HISTORY_CORE", make_history_core())
    window = make_window()
    window.show()
    window._act_history.trigger()
    dialog = window._history_dialog
    qtbot.waitUntil(lambda: dialog.shown_state() == "empty", timeout=10000)
    window.close()
    assert not dialog.isVisible()


def test_a_disabled_history_item_is_ignored_silently(make_window, dialogs):
    window = make_window(GitState(False, None, False, None, False, None, None))
    window._open_history()
    assert window._history_dialog is None and dialogs.calls == []


# -- Git > Remote... (plan 22-13): rules 1 to 3 only, one window, no busy rule, no shortcut -----------------------------


def make_remote_core(script=None):
    """A RemoteCore of fakes: `script` is a list the set and remove calls append to; the remote starts as none."""
    from pathlib import Path

    from kicad_lib_manager.gitconfig import Remote
    from kicad_lib_manager.widgets.remote_dialog import RemoteCore

    calls = script if script is not None else []
    held = {"remote": None}

    def set_remote(ctx, repo, address):
        calls.append(("set", address))
        held["remote"] = Remote(address)

    def remove_remote(ctx, repo):
        calls.append(("remove",))
        held["remote"] = None

    return RemoteCore(
        read_remote=lambda ctx, repo: held["remote"], set_remote=set_remote, remove_remote=remove_remote,
        find_git=lambda root: gitops.GitContext(Path("git")),
    )


def test_the_remote_item_has_no_shortcut_and_its_menu_text_and_tip(make_window):
    window = make_window()
    assert window._act_remote.shortcut().isEmpty()
    assert window._act_remote.text() == "&Remote..."
    assert window._act_remote.isEnabled()
    tip = "Set up a copy of Custom on GitHub, so your parts are saved off this computer."
    assert window._act_remote.toolTip() == window._act_remote.statusTip() == tip


def test_the_remote_item_names_the_remote_in_its_tip(make_window):
    window = make_window(GitState(True, (2, 49, 0), True, "main", False, 2, 0, "example.com/owner/repository", "example.com"))
    tip = "Custom is linked to example.com/owner/repository. Change or remove the link."
    assert window._act_remote.toolTip() == window._act_remote.statusTip() == tip


@pytest.mark.parametrize("busy", ["scan", "import", "catalog"])
def test_the_remote_item_has_no_busy_rule(make_window, monkeypatch, busy):
    window = make_window(hold_scan=busy == "scan")
    try:
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", object())
        if busy == "catalog":
            monkeypatch.setattr(window, "_catalog_busy", lambda: True)
        window._refresh_git_controls()
        assert window._git_busy_reason() is not None
        assert window._act_remote.isEnabled()
    finally:
        if busy == "scan":
            make_window.release(window)
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", None)


@pytest.mark.parametrize(
    ("state", "tip"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP),
        (GitState(True, (2, 1), True, "main", False, 0, 0), "This needs Git 2.25 or newer; Git 2.1 was found. Update Git for Windows."),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP),
    ],
)
def test_the_remote_item_follows_rules_1_to_3(make_window, state, tip):
    window = make_window(state)
    item = window._act_remote
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == tip


def test_the_item_opens_one_window_and_closing_it_reads_the_state_again(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core())
    window = make_window()
    window.show()
    reads_before = len(make_window.guard.calls)
    window._act_remote.trigger()
    dialog = window._remote_dialog
    assert dialog is not None and dialog.isVisible() and dialog.parent() is window
    window._act_remote.trigger()  # a second trigger raises the same window
    assert window._remote_dialog is dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    dialog._close_button.click()
    assert window._remote_dialog is None
    qtbot.waitUntil(lambda: len(make_window.guard.calls) > reads_before, timeout=10000)  # the tip names the remote


def test_a_save_in_the_window_is_logged_and_opens_no_dialog(qtbot, make_window, monkeypatch, dialogs):
    calls: list = []
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core(calls))
    window = make_window()
    window.show()
    window._act_remote.trigger()
    dialog = window._remote_dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    dialog._address.setText("https://example.com/owner/repository")
    dialog._address.textEdited.emit("https://example.com/owner/repository")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: not dialog._busy(), timeout=10000)
    assert calls == [("set", "https://example.com/owner/repository")]
    sentence = "Custom is linked to example.com/owner/repository. Press Git > Check Remote to see what is waiting."
    assert sentence in log_lines(window)
    assert dialogs.calls == []
    dialog._close_button.click()


def test_closing_the_main_window_closes_the_remote_window(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core())
    window = make_window()
    window.show()
    window._act_remote.trigger()
    dialog = window._remote_dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    window.close()
    assert not dialog.isVisible()


def test_a_disabled_remote_item_is_ignored_silently(make_window, dialogs):
    window = make_window(GitState(False, None, False, None, False, None, None))
    window._open_remote()
    assert window._remote_dialog is None and dialogs.calls == []


# -- Git > Check Remote (plan 22-14): asks the remote only after a press (D-08), rules 1 to 3 and 9, no busy rule ----------

WITH_REMOTE = GitState(True, (2, 49, 0), True, "main", False, 2, 0, "example.com/owner/repository", "example.com")
CHECK_TIP = "Ask example.com what is waiting. Nothing is sent or changed here."


class FakeSteps:
    """A SyncCore of fakes: the check answers `answer` (or what `answer(stop)` returns) and records every call."""

    def __init__(self, answer=None):
        from kicad_lib_manager import gitsync
        from kicad_lib_manager.models import Severity

        self.answer = answer or gitsync.SyncOutcome(
            gitsync.NEWS, Severity.INFO, "example.com: you have 2 commits to push and 1 commit to pull.", "example.com",
            "main", 2, 1, "a" * 40,
        )
        self.calls = 0
        self.stops = []
        self.gate = None
        self.push_answer = None
        self.push_calls = 0
        self.push_counts = []

    def push(self, root, *, stop, on_step, on_count):
        self.push_calls += 1
        self.stops.append(stop)
        on_count(2)
        if self.gate is not None:
            for _ in range(1000):
                if self.gate.is_set() or stop():
                    break
                threading.Event().wait(0.01)
        answer = self.push_answer
        return answer(stop) if callable(answer) else answer

    def check_remote(self, root, *, stop, on_step):
        self.calls += 1
        self.stops.append(stop)
        if self.gate is not None:
            for _ in range(1000):
                if self.gate.is_set() or stop():
                    break
                threading.Event().wait(0.01)
        return self.answer(stop) if callable(self.answer) else self.answer

    def core(self):
        from kicad_lib_manager.widgets.git_step_dialog import SyncCore

        return SyncCore(check_remote=self.check_remote, push=self.push)


def recorded_log(window, monkeypatch):
    lines: list = []
    monkeypatch.setattr(window._log, "log", lambda message, level="info": lines.append((message, level)))
    return lines


def test_the_check_remote_item_has_no_shortcut_its_text_and_its_tip(make_window):
    window = make_window(WITH_REMOTE)
    assert window._act_check_remote.shortcut().isEmpty()
    assert window._act_check_remote.text() == "Chec&k Remote"
    assert window._act_check_remote.isEnabled()
    assert window._act_check_remote.toolTip() == window._act_check_remote.statusTip() == CHECK_TIP


def test_rule_9_without_a_remote_disables_check_remote_with_its_sentence(make_window):
    window = make_window()  # READY holds no remote
    item = window._act_check_remote
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == "No remote is set. Use Git > Remote... to add one."


@pytest.mark.parametrize(
    ("state", "tip"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP),
        (GitState(True, (2, 31, 0), True, "main", False, 0, 0, "example.com/o/r", "example.com"),
         "This needs Git 2.32 or newer; Git 2.31.0 was found. Update Git for Windows."),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP),
    ],
)
def test_check_remote_follows_rules_1_to_3(make_window, state, tip):
    item = make_window(state)._act_check_remote
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == tip


@pytest.mark.parametrize("busy", ["scan", "import", "catalog"])
def test_check_remote_has_no_busy_rule(make_window, monkeypatch, busy):
    window = make_window(WITH_REMOTE, hold_scan=busy == "scan")
    try:
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", object())
        if busy == "catalog":
            monkeypatch.setattr(window, "_catalog_busy", lambda: True)
        window._refresh_git_controls()
        assert window._git_busy_reason() is not None
        assert window._act_check_remote.isEnabled()
    finally:
        if busy == "scan":
            make_window.release(window)
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", None)


def test_the_item_sits_before_push_and_remote_in_the_same_block(make_window):
    window = make_window(WITH_REMOTE)
    menu = window._act_check_remote.associatedObjects()[0]
    actions = [a.text() for a in menu.actions()]
    assert actions.index("Chec&k Remote") + 1 == actions.index("&Push") == actions.index("Pu&ll") - 1
    assert actions.index("Pu&ll") == actions.index("&Remote...") - 1  # plan 22-16: Pull sits between Push and Remote...
    assert [a.isSeparator() for a in menu.actions()][actions.index("Chec&k Remote") - 1]


def test_nothing_contacts_the_remote_at_start_on_a_scan_a_menu_a_window_or_a_folder_switch(
    qtbot, make_window, monkeypatch, tmp_path, _no_network_git
):
    steps = FakeSteps()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core())
    window = make_window(WITH_REMOTE)  # the start and its scan have run
    window.show()
    menu = window._act_check_remote.associatedObjects()[0]
    menu.aboutToShow.emit()  # opening the menu
    window._start_scan()  # a rescan
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    window._act_remote.trigger()  # opening the Remote window
    dialog = window._remote_dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    dialog._close_button.click()
    window._forget_git_state()  # a folder switch
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert steps.calls == 0  # the fake core was never asked
    assert _no_network_git.started == [] and _no_network_git.refused == []


def test_a_press_asks_the_remote_logs_the_answer_shows_it_for_five_seconds_and_keeps_the_counts(
    qtbot, make_window, monkeypatch, dialogs
):
    steps = FakeSteps()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    logged = recorded_log(window, monkeypatch)
    window._act_check_remote.trigger()
    dialog = window._sync_dialog
    assert dialog is not None and dialog.parent() is window and dialog.windowTitle() == "Check Remote"
    qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=10000)  # a good answer closes the window by itself
    sentence = "example.com: you have 2 commits to push and 1 commit to pull."
    assert steps.calls == 1
    assert (sentence, "info") in logged
    assert window.statusBar().currentMessage() == sentence
    assert window._sync_counts == gitstate.SyncCounts("example.com", "main", "a" * 40, 2, 1)
    assert dialogs.calls == []  # the step window is the one surface


def test_a_second_trigger_while_the_window_is_open_raises_the_same_window(qtbot, make_window, monkeypatch):
    steps = FakeSteps()
    steps.gate = threading.Event()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_check_remote.trigger()
    dialog = window._sync_dialog
    window._act_check_remote.trigger()
    assert window._sync_dialog is dialog and steps.calls <= 1
    steps.gate.set()
    qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=10000)


def test_an_error_stays_in_the_step_window_and_the_log_and_keeps_no_counts(qtbot, make_window, monkeypatch, dialogs):
    from kicad_lib_manager import gitsync, gittexts
    from kicad_lib_manager.models import Severity

    sentence = gittexts.network_failure(gittexts.NOT_REACHABLE, "check", "example.com")
    answer = gitsync.SyncOutcome(gittexts.NOT_REACHABLE, Severity.ERROR, sentence, "example.com")
    monkeypatch.setattr(main_window, "SYNC_CORE", FakeSteps(answer).core())
    window = make_window(WITH_REMOTE)
    window.show()
    logged = recorded_log(window, monkeypatch)
    window._act_check_remote.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    assert dialog.isVisible() and (sentence, "error") in logged
    assert window._sync_counts is None and dialogs.calls == []
    dialog._close_button.click()
    assert window._sync_dialog is None


def test_the_counts_are_dropped_when_the_remote_changes_or_the_folder_does(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "SYNC_CORE", FakeSteps().core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_check_remote.trigger()
    qtbot.waitUntil(lambda: window._sync_counts is not None, timeout=10000)
    # the same remote read again keeps them
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert window._sync_counts is not None
    # another remote drops them
    make_window.guard.answer = GitState(True, (2, 49, 0), True, "main", False, 2, 0, "example.com/other/place", "example.com")
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._sync_counts is None, timeout=10000)
    # a folder switch drops them too
    make_window.guard.answer = WITH_REMOTE
    window._sync_counts = gitstate.SyncCounts("example.com", "main", "", 1, 0)
    window._sync_counts_remote = WITH_REMOTE.remote
    window._forget_git_state()
    assert window._sync_counts is None


def test_a_saved_changed_or_removed_remote_drops_the_counts_at_once(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._sync_counts = gitstate.SyncCounts("example.com", "main", "", 1, 0)
    window._sync_counts_remote = WITH_REMOTE.remote
    window._act_remote.trigger()
    dialog = window._remote_dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    dialog._address.setText("https://example.com/owner/other")
    dialog._address.textEdited.emit("https://example.com/owner/other")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: not dialog._busy(), timeout=10000)
    assert window._sync_counts is None
    dialog._close_button.click()


def test_the_real_remote_window_gets_the_check_address_function_a_fake_core_keeps_its_own(qtbot, make_window, monkeypatch):
    from kicad_lib_manager import gitsync

    window = make_window(WITH_REMOTE)
    window.show()
    window._act_remote.trigger()
    dialog = window._remote_dialog
    assert dialog._core.check_online is gitsync.check_address_online
    assert dialog._check_button.isVisibleTo(dialog)
    dialog.reject()


def test_closing_the_main_window_while_a_step_runs_cancels_it_and_waits_for_the_process(qtbot, make_window, monkeypatch):
    from kicad_lib_manager import gitsync
    from kicad_lib_manager.models import Severity

    seen = {"stopped": False, "returned": False}

    def waits_for_stop(stop):
        for _ in range(1000):
            if stop():
                seen["stopped"] = True
                break
            threading.Event().wait(0.01)
        seen["returned"] = True
        return gitsync.SyncOutcome(gitsync.CANCELLED, Severity.INFO, "Cancelled. Nothing was changed.", "example.com")

    steps = FakeSteps(waits_for_stop)
    steps.gate = threading.Event()  # held until the stop flag is set
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_check_remote.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: bool(steps.stops), timeout=10000)
    window.close()
    assert seen == {"stopped": True, "returned": True}  # the process was ended and waited for before the window closed
    assert not dialog.isVisible() and not window.isVisible()


def test_a_disabled_check_remote_item_is_ignored_silently(make_window, dialogs, monkeypatch):
    steps = FakeSteps()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()  # no remote: rule 9
    window._open_check_remote()
    assert window._sync_dialog is None and dialogs.calls == [] and steps.calls == 0


# -- Git > Push (plan 22-15) -------------------------------------------------------------------------------------------

PUSH_TIP = "Send your commits to example.com. If GitHub asks you to sign in, a browser window opens."


def kept(window, ahead, behind, *, tip="a" * 40, branch="main"):
    """Pretend the last Check Remote answered `ahead` and `behind` (the window keeps it as its counts)."""
    window._sync_counts = gitstate.SyncCounts("example.com", branch, tip, ahead, behind)
    window._sync_counts_remote = WITH_REMOTE.remote
    window._refresh_git_controls()


def good_push(count=2):
    from kicad_lib_manager import gitsync
    from kicad_lib_manager.models import Severity

    return gitsync.SyncOutcome(
        gitsync.PUSHED, Severity.SUCCESS, f"Pushed {count} commits to example.com (branch main).", "example.com", "main", 0, 0,
        "b" * 40,
    )


def refused_news():
    from kicad_lib_manager import gitsync, gittexts
    from kicad_lib_manager.models import Severity

    text = gittexts.network_failure(gittexts.REJECTED_NEWS, "push", "example.com", "main")
    return gitsync.SyncOutcome(gittexts.REJECTED_NEWS, Severity.ERROR, text, "example.com", "main", 2, 1, "c" * 40)


def test_the_push_item_has_no_shortcut_its_text_and_its_tip(make_window):
    window = make_window(WITH_REMOTE)
    assert window._act_push.shortcut().isEmpty()
    assert window._act_push.text() == "&Push"
    assert window._act_push.isEnabled()
    assert window._act_push.toolTip() == window._act_push.statusTip() == PUSH_TIP


def test_rules_9_and_10_disable_push_with_their_sentences(make_window):
    item = make_window()._act_push  # READY holds no remote
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == "No remote is set. Use Git > Remote... to add one."
    empty = GitState(True, (2, 49, 0), True, "main", True, 0, 0, "example.com/owner/repository", "example.com")
    item = make_window(empty)._act_push
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == "Custom has no commits yet. Commit your parts first."


@pytest.mark.parametrize(
    ("state", "tip"),
    [
        (GitState(False, None, False, None, False, None, None), gitstate.GIT_MISSING_TIP),
        (GitState(True, (2, 31, 0), True, "main", False, 0, 0, "example.com/o/r", "example.com"),
         "This needs Git 2.32 or newer; Git 2.31.0 was found. Update Git for Windows."),
        (GitState(True, (2, 49, 0), False, None, False, None, None), gitstate.NOT_A_REPOSITORY_TIP),
    ],
)
def test_push_follows_rules_1_to_3(make_window, state, tip):
    item = make_window(state)._act_push
    assert not item.isEnabled()
    assert item.toolTip() == item.statusTip() == tip


@pytest.mark.parametrize("busy", ["scan", "import", "catalog"])
def test_push_has_no_busy_rule(make_window, monkeypatch, busy):
    window = make_window(WITH_REMOTE, hold_scan=busy == "scan")
    try:
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", object())
        if busy == "catalog":
            monkeypatch.setattr(window, "_catalog_busy", lambda: True)
        window._refresh_git_controls()
        assert window._git_busy_reason() is not None
        assert window._act_push.isEnabled()
    finally:
        if busy == "scan":
            make_window.release(window)
        if busy == "import":
            monkeypatch.setattr(window, "_import_dialog", None)


def test_a_press_pushes_logs_the_sentence_and_resets_the_texts(qtbot, make_window, monkeypatch, dialogs):
    steps = FakeSteps()
    steps.push_answer = good_push()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    assert window._act_push.text() == "&Push (2 commits)"
    assert window._act_push.toolTip() == "Send your 2 new commits to example.com."
    logged = recorded_log(window, monkeypatch)
    window._act_push.trigger()
    dialog = window._sync_dialog
    assert dialog is not None and dialog.windowTitle() == "Push" and dialog.parent() is window
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    assert steps.push_calls == 1 and steps.calls == 0  # the push alone: no Check Remote
    assert ("Pushed 2 commits to example.com (branch main).", "success") in logged
    assert window.statusBar().currentMessage() == "Pushed 2 commits to example.com (branch main)."
    # the window stays open to show the result; the menu reads what a good push left
    assert dialog.isVisible() and dialog._heading.text() == "✓ Pushed 2 commits to example.com (branch main)."
    assert window._sync_counts == gitstate.SyncCounts("example.com", "main", "b" * 40, 0, 0)
    assert window._act_push.text() == "&Push" and not window._act_push.isEnabled()
    assert window._act_push.toolTip() == "Nothing to push: example.com has all your commits."
    assert dialogs.calls == []  # the step window is the one surface
    dialog._close_button.click()
    assert window._sync_dialog is None


def test_the_push_window_says_what_is_sent_and_where_before_the_first_push(qtbot, make_window, monkeypatch):
    steps = FakeSteps()
    steps.gate = threading.Event()
    steps.push_answer = good_push()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_push.trigger()
    dialog = window._sync_dialog
    assert dialog._scope.text() == (
        "This sends the commits of Custom (branch main) to example.com/owner/repository. "
        "Parts that are not committed yet are not sent."
    )
    qtbot.waitUntil(lambda: dialog._heading.text() == "Pushing 2 commits to example.com...", timeout=5000)
    steps.gate.set()
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    dialog._close_button.click()


def test_a_commit_recounts_push_from_the_answer_last_read_without_the_network(
    qtbot, make_window, monkeypatch, _no_network_git
):
    asked = []

    def read(repo_root, **kwargs):
        asked.append(kwargs)
        return GitState(True, (2, 49, 0), True, "main", False, 1, 0, WITH_REMOTE.remote, WITH_REMOTE.remote_host, 3)

    window = make_window(WITH_REMOTE)
    kept(window, 2, 0)
    monkeypatch.setattr(main_window, "read_git_state", read)
    window._refresh_git_state()  # what every commit of the app ends with
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert asked == [{"tip": "a" * 40}]
    assert window._sync_counts == gitstate.SyncCounts("example.com", "main", "a" * 40, 3, 0)
    assert window._act_push.text() == "&Push (3 commits)"
    assert window._act_push.toolTip() == "Send your 3 new commits to example.com."
    assert _no_network_git.started == []


def test_without_a_kept_answer_the_read_asks_for_no_count_and_invents_none(qtbot, make_window, monkeypatch):
    asked = []

    def read(repo_root, **kwargs):
        asked.append(kwargs)
        return WITH_REMOTE

    window = make_window(WITH_REMOTE)
    monkeypatch.setattr(main_window, "read_git_state", read)
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert asked == [{}] and window._sync_counts is None and window._act_push.text() == "&Push"


def test_a_late_read_for_an_older_answer_never_changes_the_count_of_a_newer_one(qtbot, make_window, monkeypatch):
    gate = threading.Event()

    def read(repo_root, **kwargs):
        gate.wait(10)
        return GitState(True, (2, 49, 0), True, "main", False, 1, 0, WITH_REMOTE.remote, WITH_REMOTE.remote_host, 9)

    window = make_window(WITH_REMOTE)
    kept(window, 2, 0, tip="a" * 40)
    monkeypatch.setattr(main_window, "read_git_state", read)
    window._refresh_git_state()
    kept(window, 1, 0, tip="d" * 40)  # a newer Check Remote answered while the read ran
    gate.set()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert window._sync_counts.tip == "d" * 40 and window._sync_counts.ahead == 1


def test_a_refusal_because_the_remote_has_news_is_kept_and_push_waits_for_a_pull(qtbot, make_window, monkeypatch):
    steps = FakeSteps()
    steps.push_answer = refused_news()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    logged = recorded_log(window, monkeypatch)
    window._act_push.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    sentence = refused_news().text
    assert (sentence, "error") in logged and dialog._heading.text() == "✖ " + sentence
    assert window._sync_counts == gitstate.SyncCounts("example.com", "main", "c" * 40, 2, 1)
    assert not window._act_push.isEnabled() and window._act_push.text() == "&Push (2 commits)"
    assert window._act_push.toolTip() == "example.com has commits you do not have yet. Pull first, then push."
    dialog._close_button.click()


def test_a_push_that_does_not_know_what_arrived_forgets_the_kept_counts(qtbot, make_window, monkeypatch):
    from kicad_lib_manager import gitsync, gittexts
    from kicad_lib_manager.models import Severity

    unknown = gitsync.SyncOutcome(
        gitsync.CANCELLED, Severity.WARNING, gittexts.push_cancelled_unknown("example.com"), "example.com", "main",
        uncertain=True,
    )
    steps = FakeSteps()
    steps.push_answer = unknown
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    logged = recorded_log(window, monkeypatch)
    window._act_push.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    assert (gittexts.push_cancelled_unknown("example.com"), "warning") in logged
    assert window._sync_counts is None  # nothing is claimed: the menu is plain again until the next Check Remote
    assert window._act_push.text() == "&Push" and window._act_push.isEnabled()
    dialog._close_button.click()


def test_a_refused_push_that_knows_nothing_new_keeps_what_was_kept(qtbot, make_window, monkeypatch):
    from kicad_lib_manager import gitsync, gittexts
    from kicad_lib_manager.models import Severity

    text = gittexts.network_failure(gittexts.NOT_REACHABLE, "push", "example.com")
    steps = FakeSteps()
    steps.push_answer = gitsync.SyncOutcome(gittexts.NOT_REACHABLE, Severity.ERROR, text, "example.com", "main")
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    window._act_push.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    assert window._sync_counts == gitstate.SyncCounts("example.com", "main", "a" * 40, 2, 0)  # certain: nothing was sent
    dialog._close_button.click()


def test_a_second_trigger_while_the_push_window_is_open_raises_the_same_window(qtbot, make_window, monkeypatch):
    steps = FakeSteps()
    steps.gate = threading.Event()
    steps.push_answer = good_push()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_push.trigger()
    dialog = window._sync_dialog
    window._act_push.trigger()
    window._act_check_remote.trigger()  # one step window at a time, whichever item asks
    assert window._sync_dialog is dialog and steps.push_calls <= 1 and steps.calls == 0
    steps.gate.set()
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    dialog._close_button.click()


def test_a_disabled_push_item_is_ignored_silently(make_window, dialogs, monkeypatch):
    steps = FakeSteps()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()  # no remote: rule 9
    window._open_push()
    assert window._sync_dialog is None and dialogs.calls == [] and steps.push_calls == 0
    window = make_window(WITH_REMOTE)
    kept(window, 0, 0)  # nothing to send: rule 11
    window._open_push()
    assert window._sync_dialog is None and dialogs.calls == [] and steps.push_calls == 0


def test_closing_the_main_window_while_a_push_runs_cancels_it_and_waits_for_the_process(qtbot, make_window, monkeypatch):
    from kicad_lib_manager import gitsync
    from kicad_lib_manager.models import Severity

    seen = {"stopped": False, "returned": False}

    def waits_for_stop(stop):
        for _ in range(1000):
            if stop():
                seen["stopped"] = True
                break
            threading.Event().wait(0.01)
        seen["returned"] = True
        return gitsync.SyncOutcome(gitsync.CANCELLED, Severity.INFO, "Cancelled. Nothing was sent.", "example.com")

    steps = FakeSteps()
    steps.push_answer = waits_for_stop
    steps.gate = threading.Event()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    window._act_push.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: bool(steps.stops), timeout=10000)
    window.close()
    assert seen == {"stopped": True, "returned": True}
    assert not dialog.isVisible() and not window.isVisible()


# -- the event table of UI-SPEC section 1, Push column (plan 22-15) --------------------------------------------------------


def check_answer(ahead, behind, branch="main"):
    from kicad_lib_manager import gitsync
    from kicad_lib_manager.models import Severity

    return gitsync.SyncOutcome(gitsync.NEWS, Severity.INFO, "example.com: answered.", "example.com", branch, ahead, behind, "a" * 40)


@pytest.mark.parametrize(
    ("ahead", "behind", "text", "enabled", "tip"),
    [
        (2, 1, "&Push (2 commits)", False, "example.com has commits you do not have yet. Pull first, then push."),
        (2, 0, "&Push (2 commits)", True, "Send your 2 new commits to example.com."),
        (1, 0, "&Push (1 commit)", True, "Send your 1 new commit to example.com."),
        (0, 0, "&Push", False, "Nothing to push: example.com has all your commits."),
    ],
)
def test_after_check_remote_answered_push_reads_the_table_row(qtbot, make_window, monkeypatch, ahead, behind, text, enabled, tip):
    steps = FakeSteps(check_answer(ahead, behind))
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    assert window._act_push.text() == "&Push" and window._act_push.isEnabled()  # remote set, nothing checked
    window._act_check_remote.trigger()
    qtbot.waitUntil(lambda: window._sync_dialog is None and window._sync_counts is not None, timeout=10000)
    item = window._act_push
    assert (item.text(), item.isEnabled(), item.toolTip(), item.statusTip()) == (text, enabled, tip, tip)


def test_a_changed_or_removed_remote_and_a_folder_switch_put_push_back_to_its_plain_text(qtbot, make_window, monkeypatch):
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    assert window._act_push.text() == "&Push (2 commits)"
    # another remote: the answer says nothing about the new one
    make_window.guard.answer = GitState(True, (2, 49, 0), True, "main", False, 2, 0, "example.com/other/place", "example.com")
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._sync_counts is None, timeout=10000)
    assert window._act_push.text() == "&Push" and window._act_push.isEnabled()
    # no remote at all: rule 9
    kept(window, 2, 0)
    make_window.guard.answer = READY
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._sync_counts is None, timeout=10000)
    assert window._act_push.text() == "&Push" and not window._act_push.isEnabled()
    assert window._act_push.toolTip() == "No remote is set. Use Git > Remote... to add one."
    # a folder switch
    make_window.guard.answer = WITH_REMOTE
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    kept(window, 2, 0)
    window._forget_git_state()
    assert window._sync_counts is None and window._act_push.text() == "&Push"


def test_a_saved_remote_in_the_remote_window_resets_push_at_once(qtbot, make_window, monkeypatch):
    monkeypatch.setattr(main_window, "REMOTE_CORE", make_remote_core())
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    window._act_remote.trigger()
    dialog = window._remote_dialog
    qtbot.waitUntil(lambda: dialog._read_task is None, timeout=10000)
    dialog._address.setText("https://example.com/owner/other")
    dialog._address.textEdited.emit("https://example.com/owner/other")
    dialog._save_button.click()
    qtbot.waitUntil(lambda: not dialog._busy(), timeout=10000)
    assert window._act_push.text() == "&Push"
    dialog._close_button.click()


def test_nothing_pushes_by_itself_after_a_commit_an_import_a_scan_a_menu_or_a_folder_switch(
    qtbot, make_window, monkeypatch, _no_network_git
):
    steps = FakeSteps()
    steps.push_answer = good_push()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window(WITH_REMOTE)
    window.show()
    kept(window, 2, 0)
    menu = window._act_push.associatedObjects()[0]
    menu.aboutToShow.emit()  # opening the menu
    window._on_commit_changes_finished(0)  # a commit of the app ends with this
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    window._start_scan()  # a rescan (an import and a migration end with one)
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    window._forget_git_state()  # a folder switch
    qtbot.wait(200)
    assert steps.push_calls == 0 and steps.calls == 0 and window._sync_dialog is None
    assert _no_network_git.started == [] and _no_network_git.refused == []


def test_no_code_path_of_the_commit_or_import_names_push():
    """The one door to a push is the menu item: nothing else in the app imports gitsync or calls push."""
    import re
    from pathlib import Path

    package = Path(main_window.__file__).parent
    found = {}
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"gitsync\.push\b|\bimport push\b|\.push\(", text):
            found[path.relative_to(package).as_posix()] = True
    assert set(found) <= {"main_window.py", "widgets/git_step_dialog.py", "gitsync.py"}, found


def test_the_git_menu_fits_a_push_of_1204_commits_and_the_longest_tips_without_clipping(make_window):
    from menu_helpers import plain_text

    long_host = "a-very-long-host-name-for-a-repository-that-nobody-uses.example.com"
    state = GitState(True, (2, 49, 0), True, "main", False, 2, 0, f"{long_host}/owner/repository", long_host)
    window = make_window(state)
    window._sync_counts = gitstate.SyncCounts(long_host, "main", "a" * 40, 1204, 3)
    window._sync_counts_remote = state.remote
    window._refresh_git_controls()
    assert window._act_push.text() == "&Push (1204 commits)"
    menu = window._git_menu
    assert menu.minimumWidth() == 320
    menu.ensurePolished()
    menu.resize(menu.sizeHint())
    assert menu.width() >= 320
    metrics = menu.fontMetrics()
    for action in menu.actions():
        if action.isSeparator():
            continue
        geometry = menu.actionGeometry(action)
        assert geometry.right() <= menu.width(), plain_text(action.text())
        assert metrics.horizontalAdvance(plain_text(action.text())) <= geometry.width(), plain_text(action.text())
    assert window._act_push.toolTip().startswith("a-very-long-host-name")  # the tip is a tool tip: never part of the item's width


# -- Libraries > Delete Part... follows no Git rule (plan 22-18) ---------------------------------------------------------

DELETE_TIP = "Delete the selected part from its library in Custom. You are asked first."
SELECT_TIP = "Select one part of Custom in the Symbols list first."


def select_part(window, name="LM324N"):
    """Put one part of Custom in the Symbols tree (the scan of these windows is empty) and select its row."""
    from kicad_lib_manager.models import SymbolEntry, SymbolLibrary

    result = ScanResult(symbol_libs=[
        SymbolLibrary("Atomic_A", "Custom/Symbols/Atomic_A.kicad_sym", "Custom", atomic=True, symbols=[SymbolEntry(name)]),
    ])
    window._populate_tree(result)
    item = window._tree._sym_items["Custom/Symbols/Atomic_A.kicad_sym"].child(0)
    window._tree._sym_tree.setCurrentItem(item)
    return item


@pytest.mark.parametrize(
    "state",
    [
        GitState(False, None, False, None, False, None, None),
        GitState(True, (2, 1), True, "main", False, 0, 0),
        GitState(True, (2, 49, 0), False, None, False, None, None),
        READY,
    ],
    ids=["no git", "old git", "not a repository", "ready"],
)
def test_delete_part_needs_no_git_in_any_git_state(make_window, state):
    window = make_window(state)
    assert window._act_delete_part.toolTip() == SELECT_TIP and not window._act_delete_part.isEnabled()
    select_part(window)
    assert window._act_delete_part.isEnabled()
    assert window._act_delete_part.toolTip() == window._act_delete_part.statusTip() == DELETE_TIP
    # the other Git items still follow their own rules: Commit Changes is off without Git, Delete Part never is
    assert window._act_commit_changes.isEnabled() is (state.git_found and state.is_repository and (state.version or (9,)) >= (2, 25))


def test_delete_part_waits_for_a_scan_and_agrees_with_commit_changes_on_the_busy_rules(make_window):
    window = make_window(hold_scan=True)
    try:
        select_part(window)
        window._refresh_delete_part_action()
        assert not window._act_delete_part.isEnabled()
        assert window._act_delete_part.toolTip() == window._act_commit_changes.toolTip() == gitstate.BUSY_SCAN
    finally:
        make_window.release(window)
    select_part(window)
    assert window._act_delete_part.isEnabled()


def test_the_libraries_menu_names_delete_part_between_migrate_and_the_catalog(make_window):
    window = make_window()
    titles = [action.text() for action in window.menuBar().actions()[1].menu().actions() if not action.isSeparator()]
    assert titles.index("Delete &Part...") == titles.index(main_window.MIGRATE_TEXT) + 1
    assert titles[titles.index("Delete &Part...") + 1] == main_window.CATALOG_TEXT
    assert window._act_delete_part.shortcut().isEmpty()  # it deletes files: no shortcut
