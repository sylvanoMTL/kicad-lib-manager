"""The Commit Changes (n) button of the action bar (Phase 22, plan 08, D-03, GIT-02).

A part imported and never committed must not be forgotten: while something in Custom is not committed the action bar
shows `Commit Changes (2)` right after Rescan. The quick tests answer the read with a fixed GitState (the autouse guard
`_no_git_state_read.answer`) and never start Git; the slow ones use real git (`real_git_state`).
"""

import threading
from pathlib import Path

import pytest
from collectionfixtures import make_collection
from gitfixtures import make_new_collection, write_atomic_part
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

from kicad_lib_manager import gitstate, main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.gitstate import GitState
from kicad_lib_manager.models import ScanResult

READY = dict(git_found=True, version=(2, 49, 0), is_repository=True, branch="main", no_commits=False)


def waiting(parts, other_files=0, **overrides) -> GitState:
    return GitState(**{**READY, **overrides}, parts=parts, other_files=other_files)


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read):
    """make(state=None) builds a MainWindow on a scratch collection whose Git read answers `state`."""
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda *args, **kwargs: ScanResult())
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    made = []

    def make(state: GitState | None = None, *, name: str = "lib"):
        if state is not None:
            _no_git_state_read.answer = state
        root = make_collection(tmp_path / name)
        make_project(tmp_path / "project")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        made.append(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        settle(qtbot, window)
        return window

    make.guard = _no_git_state_read
    return make


def settle(qtbot, window):
    """Wait until no read of the Git state is outstanding."""
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)


def log_text(window) -> str:
    return window._log._text.toPlainText()


# -- count and visibility ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "shown", "text"),
    [
        (waiting(3), True, "Commit Changes (3)"),
        (waiting(1), True, "Commit Changes (1)"),
        (waiting(2, 5), True, "Commit Changes (2)"),
        (waiting(0, 4), True, "Commit Changes"),
        (waiting(0, 0), False, None),
        (GitState(False, None, False, None, False, None, None), False, None),
        (GitState(True, (2, 49, 0), False, None, False, None, None), False, None),
        (GitState(True, (2, 49, 0), True, "main", False, None, None), False, None),
    ],
    ids=["three", "one", "parts-and-files", "files-only", "clean", "no-git", "not-a-repository", "unreadable"],
)
def test_the_button_counts_and_shows_or_hides(make_window, state, shown, text):
    window = make_window(state)
    button = window._commit_changes_btn
    assert button.isHidden() is not shown
    if shown:
        assert button.text() == text


def test_the_button_is_hidden_until_the_first_answer(qtbot, make_window, monkeypatch):
    gate = threading.Event()
    answer = waiting(2)

    def slow(repo_root, **kwargs):
        gate.wait(20)
        return answer

    window = make_window(waiting(2))
    assert not window._commit_changes_btn.isHidden()
    # a folder switch forgets the old count; the new folder's read is held back
    other = make_collection(window._root.parent / "other")
    monkeypatch.setattr(main_window, "read_git_state", slow)
    try:
        assert window._switch_root(other, Source.CHOSEN)
        assert window._git_state is None and window._commit_changes_btn.isHidden()
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        assert window._git_state is None and window._commit_changes_btn.isHidden()  # no answer yet: never "checking"
    finally:
        gate.set()
    qtbot.waitUntil(lambda: window._git_state == answer, timeout=30000)
    assert not window._commit_changes_btn.isHidden() and window._commit_changes_btn.text() == "Commit Changes (2)"


def test_a_plain_native_button_with_its_names(make_window):
    button = make_window(waiting(1))._commit_changes_btn
    assert button.objectName() == "commitChangesButton"
    assert button.accessibleName() == "Commit Changes"
    assert button.styleSheet() == ""
    assert button.icon().isNull()


def test_the_button_opens_the_window_of_the_menu_item(make_window, monkeypatch):
    window = make_window(waiting(1))
    opened = []
    monkeypatch.setattr(window, "_open_commit_changes", lambda: opened.append(True))
    window._commit_changes_btn.click()
    assert opened == [True]


# -- geometry ------------------------------------------------------------------------------------------------------


def test_the_buttons_to_its_left_never_move_and_its_height_is_the_green_buttons(qtbot, make_window):
    window = make_window(waiting(0, 0))  # clean: the button is hidden
    window.show()
    qtbot.waitExposed(window)
    bar = window._action_bar

    def geometry():
        bar.layout().activate()
        return (
            window._import_bar_button.geometry(), window._rescan_btn.geometry(), window._commit_changes_btn.geometry(),
        )

    import_hidden, rescan_hidden, _ = geometry()
    make_window.guard.answer = waiting(12)
    window._refresh_git_state()
    qtbot.waitUntil(lambda: not window._commit_changes_btn.isHidden(), timeout=10000)
    import_shown, rescan_shown, commit_shown = geometry()
    assert (import_shown, rescan_shown) == (import_hidden, rescan_hidden)
    assert commit_shown.height() == window._import_bar_button.height() == window._rescan_btn.height()
    assert commit_shown.left() > rescan_shown.right()
    # the same gap as between the two buttons before it, and it ends before the stretch's end of the bar
    assert commit_shown.left() - rescan_shown.right() - 1 == rescan_shown.left() - import_shown.right() - 1 == 8
    assert commit_shown.right() < bar.width()
    # a longer text does not move the two buttons either
    make_window.guard.answer = waiting(1234)
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1234)", timeout=10000)
    import_long, rescan_long, _ = geometry()
    assert (import_long, rescan_long) == (import_hidden, rescan_hidden)


# -- the read: newest answer wins, a failure keeps the last value, nothing nags ---------------------------------


def test_an_older_answer_never_replaces_a_newer_one(qtbot, make_window, monkeypatch):
    window = make_window(waiting(1))
    first_gate = threading.Event()
    calls = []

    def read(repo_root, **kwargs):
        number = len(calls)
        calls.append(number)
        if number == 0:
            first_gate.wait(20)
            return waiting(9)  # the old read, answering last
        return waiting(2)

    monkeypatch.setattr(main_window, "read_git_state", read)
    window._refresh_git_state()
    qtbot.waitUntil(lambda: len(calls) == 1, timeout=10000)
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._git_state == waiting(2), timeout=10000)
    first_gate.set()
    qtbot.wait(150)
    assert window._git_state == waiting(2) and window._commit_changes_btn.text() == "Commit Changes (2)"


def test_the_last_value_stays_while_a_newer_read_runs(qtbot, make_window, monkeypatch):
    window = make_window(waiting(3))
    gate = threading.Event()

    def slow(repo_root, **kwargs):
        gate.wait(20)
        return waiting(4)

    monkeypatch.setattr(main_window, "read_git_state", slow)
    window._refresh_git_state()
    qtbot.wait(100)
    assert not window._commit_changes_btn.isHidden() and window._commit_changes_btn.text() == "Commit Changes (3)"
    gate.set()
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (4)", timeout=10000)


def test_a_failed_read_keeps_the_last_value_and_logs_nothing(qtbot, make_window, monkeypatch, dialogs):
    window = make_window(waiting(2))
    before = log_text(window)

    def crash(repo_root, **kwargs):
        raise RuntimeError("the read broke")

    monkeypatch.setattr(main_window, "read_git_state", crash)
    window._refresh_git_state()
    settle(qtbot, window)
    assert window._commit_changes_btn.text() == "Commit Changes (2)" and not window._commit_changes_btn.isHidden()
    assert log_text(window) == before and dialogs.calls == []


def test_the_count_never_nags(qtbot, make_window, dialogs):
    window = make_window(waiting(5, 2))
    assert not window._commit_changes_btn.isHidden()
    # no dialog, no log line about the count, no timer: nothing more is read by itself
    assert "not committed" not in log_text(window).lower() and "commit changes" not in log_text(window).lower()
    reads = len(make_window.guard.calls)
    qtbot.wait(300)
    assert len(make_window.guard.calls) == reads
    assert dialogs.calls == []


def test_no_remote_is_contacted_by_the_count(tmp_path):
    """D-08: the read starts local Git calls only, and the module imports neither the catalog nor a network module."""
    import ast
    import inspect

    from collectionfixtures import recording_git

    root = make_collection(tmp_path / "lib")
    ctx, calls = recording_git({"rev-parse": (0, str(root / "Custom")), "status": (0, "")})
    gitstate.read_git_state(root, git=ctx)
    assert calls
    subcommands = {argv[6] if len(argv) > 6 else argv[1] for argv in calls}
    assert not subcommands & {"fetch", "ls-remote", "push", "pull", "clone", "remote", "submodule"}, subcommands
    imported = set()
    for node in ast.walk(ast.parse(inspect.getsource(gitstate))):
        if isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
    assert not imported & {"catalog", "gitnet", "urllib", "socket", "http", "ssl"}, imported


# -- the refresh points --------------------------------------------------------------------------------------------


def test_every_scan_end_counts_again(qtbot, make_window):
    window = make_window(waiting(1))
    reads = len(make_window.guard.calls)
    make_window.guard.answer = waiting(2)
    window._rescan_btn.click()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (2)", timeout=10000)
    assert len(make_window.guard.calls) > reads


def test_a_folder_switch_forgets_the_old_count_and_reads_the_new_folder(qtbot, make_window):
    window = make_window(waiting(2))
    other = make_collection(window._root.parent / "other")
    make_window.guard.answer = waiting(0, 0)
    assert window._switch_root(other, Source.CHOSEN)
    assert window._git_state is None and window._commit_changes_btn.isHidden()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    settle(qtbot, window)
    assert window._git_state == waiting(0, 0) and window._commit_changes_btn.isHidden()
    assert Path(make_window.guard.calls[-1]).resolve() == other.resolve()


def test_an_import_window_closed_without_a_commit_leaves_the_part_counted(qtbot, make_window):
    window = make_window(waiting(0, 0))
    assert window._commit_changes_btn.isHidden()
    make_window.guard.answer = waiting(1)  # the install wrote a part that was never committed
    window._on_import_dialog_finished(0)
    qtbot.waitUntil(lambda: not window._commit_changes_btn.isHidden(), timeout=10000)
    assert window._commit_changes_btn.text() == "Commit Changes (1)"


def test_the_commit_window_and_the_migration_window_count_again_when_they_close(qtbot, make_window):
    window = make_window(waiting(2))
    for finished in (window._on_commit_changes_finished, window._on_migration_dialog_finished):
        reads = len(make_window.guard.calls)
        finished(0)
        settle(qtbot, window)
        assert len(make_window.guard.calls) == reads + 1


def test_closing_the_window_cancels_the_read(qtbot, make_window, monkeypatch):
    window = make_window(waiting(2))
    gate = threading.Event()
    monkeypatch.setattr(main_window, "read_git_state", lambda repo_root, **kwargs: (gate.wait(20), waiting(7))[1])
    window._refresh_git_state()
    window.close()
    gate.set()
    qtbot.wait(100)
    assert window._git_state == waiting(2)


# -- back from another program ---------------------------------------------------------------------------------------


def leave():
    QGuiApplication.instance().applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)


def come_back():
    QGuiApplication.instance().applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)


def leave_and_return():
    leave()
    come_back()


def test_coming_back_from_another_program_reads_again_without_a_rescan(qtbot, make_window, monkeypatch):
    window = make_window(waiting(0, 0))
    assert window._commit_changes_btn.isHidden() and not window._act_commit_changes.isEnabled()
    reads = len(make_window.guard.calls)
    scans = []
    monkeypatch.setattr(window, "_start_scan", lambda *a, **k: scans.append(a))
    monkeypatch.setattr(window, "_populate_tree", lambda *a, **k: scans.append(a))
    result = window._scan_result
    make_window.guard.answer = waiting(1)  # an edit made in KiCad while the app was in the background
    leave_and_return()
    qtbot.waitUntil(lambda: not window._commit_changes_btn.isHidden(), timeout=3000)
    assert window._commit_changes_btn.text() == "Commit Changes (1)"
    assert window._act_commit_changes.isEnabled() and "1 part in Custom is not committed" in window._act_commit_changes.toolTip()
    assert len(make_window.guard.calls) == reads + 1
    # only the count was read: no scan, no new tree, the saved scan result is the same object
    assert scans == [] and window._scan_result is result


def test_the_last_value_stays_while_the_return_read_runs(qtbot, make_window, monkeypatch):
    window = make_window(waiting(3))
    gate = threading.Event()
    monkeypatch.setattr(main_window, "read_git_state", lambda repo_root, **kwargs: (gate.wait(20), waiting(4))[1])
    leave_and_return()
    qtbot.waitUntil(lambda: window._git_state_task is not None, timeout=5000)
    qtbot.wait(100)
    assert not window._commit_changes_btn.isHidden() and window._commit_changes_btn.text() == "Commit Changes (3)"
    gate.set()
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (4)", timeout=5000)


def test_an_activation_without_leaving_reads_nothing(qtbot, make_window):
    window = make_window(waiting(1))
    reads = len(make_window.guard.calls)
    come_back()  # the application never left
    come_back()
    # moving between this app's own windows is a change of the active window, not of the application's state
    other = QWidget()
    qtbot.addWidget(other)
    other.show()
    other.activateWindow()
    window.activateWindow()
    qtbot.wait(300)
    assert len(make_window.guard.calls) == reads and window._git_state_task is None


def test_two_quick_returns_make_at_most_two_reads(qtbot, make_window, monkeypatch):
    window = make_window(waiting(1))
    reads = []
    gate = threading.Event()

    def slow(repo_root, **kwargs):
        reads.append(1)
        gate.wait(20)
        return waiting(2)

    monkeypatch.setattr(main_window, "read_git_state", slow)
    for _ in range(4):  # four returns while the first read is still running
        leave_and_return()
    qtbot.waitUntil(lambda: len(reads) == 1, timeout=5000)
    qtbot.wait(100)
    assert len(reads) == 1  # one at a time; the others ask for one more, not for a queue
    gate.set()
    qtbot.waitUntil(lambda: window._git_state == waiting(2) and window._git_state_task is None, timeout=5000)
    qtbot.wait(200)
    assert len(reads) == 2


@pytest.mark.parametrize("busy", ["scan", "import", "pending-install", "migration", "pending-migration", "catalog", "commit-window"])
def test_nothing_is_read_while_something_else_runs_and_nothing_waits_for_later(qtbot, make_window, monkeypatch, busy):
    window = make_window(waiting(1))
    reads = len(make_window.guard.calls)
    undo = []
    if busy == "scan":
        window._scan_running = True
        undo.append(lambda: setattr(window, "_scan_running", False))
    elif busy == "import":
        window._import_dialog = object()
        undo.append(lambda: setattr(window, "_import_dialog", None))
    elif busy == "pending-install":
        window._pending_post_install = object()
        undo.append(lambda: setattr(window, "_pending_post_install", None))
    elif busy == "migration":
        window._migration_dialog = object()
        undo.append(lambda: setattr(window, "_migration_dialog", None))
    elif busy == "pending-migration":
        window._pending_migration = True
        undo.append(lambda: setattr(window, "_pending_migration", False))
    elif busy == "catalog":
        monkeypatch.setattr(window, "_catalog_busy", lambda: True)
    else:
        window._commit_changes_dialog = object()
        undo.append(lambda: setattr(window, "_commit_changes_dialog", None))
    try:
        leave_and_return()
        qtbot.wait(300)
        assert len(make_window.guard.calls) == reads and window._git_state_task is None and not window._git_state_again
    finally:
        for step in undo:
            step()


def test_nothing_is_read_before_the_first_read_was_asked_for(qtbot, make_window):
    window = make_window(waiting(1))
    reads = len(make_window.guard.calls)
    window._git_state_asked = False
    leave_and_return()
    qtbot.wait(300)
    assert len(make_window.guard.calls) == reads


def test_a_failed_return_read_keeps_the_value_and_a_waiting_one_still_runs(qtbot, make_window, monkeypatch, dialogs):
    window = make_window(waiting(2))
    before = log_text(window)
    gate = threading.Event()
    calls = []

    def read(repo_root, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            gate.wait(20)
            raise RuntimeError("the read broke")
        return waiting(5)

    monkeypatch.setattr(main_window, "read_git_state", read)
    leave_and_return()
    qtbot.waitUntil(lambda: len(calls) == 1, timeout=5000)
    leave_and_return()  # asks for one more behind the running read
    gate.set()
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (5)", timeout=5000)
    assert log_text(window) == before and dialogs.calls == []


def test_no_timer_reads_after_a_return(qtbot, make_window):
    make_window(waiting(1))
    leave_and_return()
    qtbot.wait(300)
    reads = len(make_window.guard.calls)
    qtbot.wait(400)
    assert len(make_window.guard.calls) == reads


def test_a_closed_window_no_longer_listens(qtbot, make_window):
    window = make_window(waiting(1))
    window.close()
    reads = len(make_window.guard.calls)
    leave_and_return()
    qtbot.wait(200)
    assert len(make_window.guard.calls) == reads


# -- real git ------------------------------------------------------------------------------------------------------

AMP_LIB = "Atomic_Amplifier_Operational"
REG_LIB = "Atomic_Regulator_Linear"


@pytest.fixture
def real_window(qtbot, monkeypatch, tmp_path, real_git_state):
    """A MainWindow on make_new_collection (two parts and the starter files not committed), reading real Git state."""
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda root, progress=None, kicad_fp_dir=None, **kwargs: ScanResult())
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make():
        repos, root = make_new_collection(tmp_path / "scene")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state is not None, timeout=30000)
        return repos, root, window

    return make


@pytest.mark.slow
def test_forgotten_part_shows_and_clears(qtbot, real_window):
    repos, root, window = real_window()
    button = window._commit_changes_btn
    assert not button.isHidden() and button.text() == "Commit Changes (2)"

    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    dialog = window._commit_changes_dialog
    assert dialog is not None
    qtbot.waitUntil(lambda: dialog._panel.state() == "ready" and dialog._commit_button.isEnabled(), timeout=60000)
    # everything ticked, the starter files included: one commit holds all of it
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._panel.committed(), timeout=60000)
    qtbot.waitUntil(lambda: dialog._changes.is_empty, timeout=60000)
    qtbot.mouseClick(dialog._close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window._commit_changes_dialog is None, timeout=10000)
    qtbot.waitUntil(lambda: button.isHidden(), timeout=30000)
    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""


@pytest.mark.slow
def test_a_change_made_outside_the_app_shows_at_the_next_rescan(qtbot, real_window):
    repos, root, window = real_window()
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._commit_changes_btn.isHidden() and window._git_state.parts == 0, timeout=30000)
    # an edit in KiCad (or any other program) is seen at the next refresh point: a Rescan
    write_atomic_part(repos.custom, REG_LIB, "NEWPART", others=("MCP1703T-1202E_CB",))
    qtbot.wait(100)
    assert window._commit_changes_btn.isHidden()  # nothing reads by itself
    window._rescan_btn.click()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    qtbot.waitUntil(lambda: not window._commit_changes_btn.isHidden(), timeout=30000)
    assert window._commit_changes_btn.text() == "Commit Changes (1)"


@pytest.mark.slow
def test_the_count_matches_the_window_for_the_owners_case(qtbot, real_window):
    repos, root, window = real_window()
    assert window._git_state.parts == 2 and window._git_state.other_files == 5
    assert window._git_state.branch == "main" and window._git_state.git_found and window._git_state.is_repository
    assert not window._git_state.no_commits


@pytest.mark.slow
def test_an_edit_in_another_program_shows_when_the_app_comes_back(qtbot, real_window):
    """The core case of Phase 22: correct a part in KiCad, come back, and the item and the button are true at once."""
    repos, root, window = real_window()
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._commit_changes_btn.isHidden() and window._git_state.parts == 0, timeout=30000)
    assert not window._act_commit_changes.isEnabled()
    assert window._act_commit_changes.toolTip() == "Nothing to commit: every file in Custom is already committed."

    leave()  # the user goes to KiCad and edits a part of Custom
    write_atomic_part(repos.custom, REG_LIB, "NEWPART", others=("MCP1703T-1202E_CB",))
    scans = []
    window._start_scan = lambda *a, **k: scans.append(a)
    come_back()
    qtbot.waitUntil(lambda: not window._commit_changes_btn.isHidden(), timeout=3000)
    assert window._commit_changes_btn.text() == "Commit Changes (1)"
    assert window._act_commit_changes.isEnabled() and window._act_commit_changes.toolTip().startswith("1 part in Custom")
    assert scans == []  # no Rescan was needed


def test_stopping_twice_disconnects_once_and_warns_about_nothing(qtbot, make_window):
    """The close path may run the stop step again: it disconnects only while connected, so PySide has nothing to warn about."""
    import warnings

    window = make_window(waiting(1))
    assert window._app_state_connected
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        window._stop_git_state()
        window._stop_git_state()
        window.close()
    assert not window._app_state_connected
    assert [str(item.message) for item in caught if "disconnect" in str(item.message)] == []
    reads = len(make_window.guard.calls)
    leave_and_return()
    qtbot.wait(200)
    assert len(make_window.guard.calls) == reads  # a closed window no longer listens
