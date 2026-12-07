"""Git > Pull in the main window (Phase 22-16): a fake core answers, nothing starts Git or reaches a network.

The step window, the menu item, the busy rules, the counts the next Push and Pull read, and what follows a Pull: Custom is
read again quietly when files changed (no Loading Libraries window, the ticks kept), and the count of what is not
committed is read again after every Pull, whatever its outcome (D-08: nothing pulls by itself).
"""

import threading
from types import SimpleNamespace

import pytest
from collectionfixtures import make_collection

from kicad_lib_manager import gitstate, gittexts, gitsync, main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.gitstate import GitState
from kicad_lib_manager.models import Issue, ScanResult, Severity, SymbolLibrary
from kicad_lib_manager.settings import scan_cache_file
from kicad_lib_manager.widgets.git_step_dialog import SyncCore

READY = GitState(True, (2, 49, 0), True, "main", False, 2, 0, "example.com/owner/repository", "example.com")
HOST = "example.com"
TIP = "b" * 40


def outcome(kind, level, text, *, ahead=None, behind=None, files=()):
    return gitsync.SyncOutcome(kind, level, text, HOST, "main", ahead, behind, TIP if ahead is not None else "", files=files)


PULLED = outcome(gitsync.PULLED, Severity.SUCCESS, "Pulled 2 commits from example.com. 3 files changed in Custom.",
                 ahead=0, behind=0, files=("Symbols/A.kicad_sym", "Symbols/B.kicad_sym", "3DModels/c.step"))
NOTHING = outcome(gitsync.NOTHING_TO_PULL, Severity.INFO, "Nothing to pull: Custom already has everything from example.com.",
                  ahead=0, behind=0)
IN_THE_WAY = outcome(gitsync.UNCOMMITTED, Severity.ERROR, gittexts.pull_uncommitted(["Symbols/A.kicad_sym"]),
                     ahead=0, behind=2, files=("Symbols/A.kicad_sym",))
BOTH = outcome(gitsync.SAME_FILE, Severity.ERROR, gittexts.pull_same_file(HOST, ["Symbols/A.kicad_sym"]), ahead=1, behind=2,
               files=("Symbols/A.kicad_sym",))
FAILED = outcome(gitsync.UPDATE_FAILED, Severity.ERROR, gittexts.PULL_UNDONE, ahead=0, behind=2)
NOT_REACHABLE = gitsync.SyncOutcome(
    gittexts.NOT_REACHABLE, Severity.ERROR, gittexts.network_failure(gittexts.NOT_REACHABLE, "pull", HOST), HOST,
)


class FakePull:
    """A SyncCore whose pull answers `answer` (or answer(stop)); it may tell the window the update begins first."""

    def __init__(self, answer=PULLED, *, applies=False):
        self.answer = answer
        self.applies = applies
        self.calls = 0
        self.gate = None
        self.returned = False

    def pull(self, root, *, stop, on_step, on_apply):
        self.calls += 1
        if self.applies:
            on_apply()
        if self.gate is not None:
            for _ in range(1000):
                if self.gate.is_set():
                    break
                threading.Event().wait(0.01)
        self.returned = True
        return self.answer(stop) if callable(self.answer) else self.answer

    def core(self):
        return SyncCore(pull=self.pull)


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read):
    """make(state=READY, libraries=(...)): a MainWindow whose scan lists `libraries` (change world.libraries between scans)."""
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    world = SimpleNamespace(
        libraries=["Atomic_A"], scans=0, own_scans=0, progress_windows=0, hold_scan=None, hold_own=None, own_answer=None,
        own_args=[],
    )

    def libraries():
        return ScanResult(symbol_libs=[
            SymbolLibrary(nickname=name, rel_path=f"Custom/Symbols/{name}.kicad_sym", source="Custom")
            for name in world.libraries
        ])

    def fake_scan(root, progress=None, kicad_fp_dir=None, **kwargs):
        world.scans += 1
        if world.hold_scan is not None:
            world.hold_scan.wait(10)
        return libraries()

    def fake_scan_own(root, previous, kicad_fp_dir=None, **kwargs):
        world.own_scans += 1
        world.own_args.append((root, previous, kwargs))
        if world.hold_own is not None:
            world.hold_own.wait(10)
        if callable(world.own_answer):
            return world.own_answer(previous)
        return world.own_answer if world.own_answer is not None else libraries()

    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", fake_scan)
    monkeypatch.setattr(main_window, "scan_own", fake_scan_own)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(state: GitState = READY):
        _no_git_state_read.answer = state
        root = make_collection(tmp_path / "lib")
        make_project(tmp_path / "project")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)
        window.show()

        real = main_window.ScanProgressDialog

        def counting(*args, **kwargs):
            world.progress_windows += 1
            return real(*args, **kwargs)

        monkeypatch.setattr(main_window, "ScanProgressDialog", counting)  # the Loading Libraries window of any later scan
        world.scans = world.own_scans = 0
        return window

    make.world = world
    return make


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def pressed(qtbot, window, steps, monkeypatch):
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window._act_pull.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    return dialog


def settled(qtbot, window):
    qtbot.waitUntil(lambda: window._worker is None and window._git_state_task is None and not window._own_rescan_started,
                    timeout=30000)


def ticked(window, nickname="Atomic_A"):
    return {lib.nickname: lib.selected for lib in window._scan_result.symbol_libs}[nickname]


# -- the item ----------------------------------------------------------------------------------------------------------------


def test_the_pull_item_sits_after_push_has_no_shortcut_and_its_plain_text_and_tip(make_window):
    window = make_window()
    assert window._act_pull.shortcut().isEmpty()
    assert window._act_pull.text() == "Pu&ll" and window._act_pull.isEnabled()
    tip = "Bring changes from example.com into Custom. Only clean updates are applied."
    assert window._act_pull.toolTip() == window._act_pull.statusTip() == tip
    actions = [a.text() for a in window._git_menu.actions()]
    assert actions.index("&Push") + 1 == actions.index("Pu&ll") == actions.index("&Remote...") - 1


def test_a_check_that_found_news_shows_the_count_and_the_tip(make_window, monkeypatch):
    window = make_window()
    window._sync_counts = gitstate.SyncCounts(HOST, "main", TIP, 0, 3)
    window._sync_counts_remote = READY.remote
    window._refresh_git_controls()
    assert window._act_pull.text() == "Pu&ll (3 commits)" and window._act_pull.isEnabled()
    assert window._act_pull.toolTip() == "Bring 3 new commits from example.com into Custom. Only clean updates are applied."
    window._sync_counts = gitstate.SyncCounts(HOST, "main", TIP, 2, 0)
    window._refresh_git_controls()
    assert window._act_pull.text() == "Pu&ll" and not window._act_pull.isEnabled()
    assert window._act_pull.toolTip() == "Nothing to pull: Custom already has everything from example.com."


@pytest.mark.parametrize("busy", ["scan", "import", "migration", "catalog", "commit"])
def test_the_busy_rules_disable_pull_with_their_sentence_and_give_it_back(make_window, monkeypatch, busy):
    window = make_window()
    sentence = {
        "scan": gitstate.BUSY_SCAN, "import": gitstate.BUSY_IMPORT, "migration": gitstate.BUSY_MIGRATION,
        "catalog": gitstate.BUSY_CATALOG, "commit": gitstate.BUSY_COMMIT,
    }[busy]
    attribute = {
        "scan": "_scan_running", "import": "_import_dialog", "migration": "_migration_dialog",
        "commit": "_commit_changes_dialog",
    }.get(busy)
    if attribute is None:
        monkeypatch.setattr(window, "_catalog_busy", lambda: True)
    else:
        original = getattr(window, attribute)
        setattr(window, attribute, True if busy == "scan" else object())
    try:
        window._refresh_git_controls()
        assert not window._act_pull.isEnabled()
        assert window._act_pull.toolTip() == window._act_pull.statusTip() == sentence
    finally:
        if attribute is not None:
            setattr(window, attribute, original)
    monkeypatch.setattr(window, "_catalog_busy", lambda: False)
    window._refresh_git_controls()
    assert window._act_pull.isEnabled()


def test_a_trigger_that_arrives_while_the_item_is_disabled_is_refused_with_a_dialog_and_the_log_line(
    make_window, monkeypatch, dialogs
):
    steps = FakePull()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()
    window._import_dialog = object()
    try:
        window._refresh_git_controls()
        window._open_pull()
    finally:
        window._import_dialog = None
    assert steps.calls == 0 and window._sync_dialog is None
    assert [(call.title, list(call.lines)) for call in dialogs.calls] == [("Pull", [gitstate.BUSY_IMPORT])]
    assert gitstate.BUSY_IMPORT in log_lines(window)


def test_nothing_pulls_by_itself_at_start_after_a_scan_a_commit_or_a_folder_switch(make_window, monkeypatch):
    steps = FakePull()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()
    window._start_scan()
    window._refresh_git_state()
    window._refresh_git_controls()
    assert steps.calls == 0 and window._sync_dialog is None


# -- a Pull that changed files -------------------------------------------------------------------------------------------------


def test_after_a_pull_with_changed_files_custom_is_read_again_quietly_the_ticks_stay_and_the_count_is_read_again(
    qtbot, make_window, monkeypatch, _no_git_state_read, dialogs
):
    window = make_window()
    window._scan_result.symbol_libs[0].selected = True  # the user ticked Atomic_A
    make_window.world.libraries = ["Atomic_A", "Atomic_B"]  # the update brought a library
    reads = len(_no_git_state_read.calls)
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    world = make_window.world
    assert (world.own_scans, world.scans, world.progress_windows) == (1, 0, 0)  # Custom only, no Loading Libraries window
    assert {lib.nickname for lib in window._scan_result.symbol_libs} == {"Atomic_A", "Atomic_B"}
    assert ticked(window, "Atomic_A") is True and ticked(window, "Atomic_B") is False  # the ticks stay, the new one is not ticked
    assert len(_no_git_state_read.calls) == reads + 1  # the count of what is not committed was read once more
    assert dialogs.calls == []  # the step window is the one surface
    assert dialog._heading.text() == "✓ " + PULLED.text
    assert "Pulled 2 commits from example.com. 3 files changed in Custom." in log_lines(window)


def test_after_a_pull_the_next_push_and_pull_read_the_new_counts(qtbot, make_window, monkeypatch):
    window = make_window()
    window._sync_counts = gitstate.SyncCounts(HOST, "main", "a" * 40, 0, 2)
    window._sync_counts_remote = READY.remote
    window._refresh_git_controls()
    assert window._act_pull.text() == "Pu&ll (2 commits)"
    pressed(qtbot, window, FakePull(PULLED), monkeypatch)
    settled(qtbot, window)
    assert window._sync_counts == gitstate.SyncCounts(HOST, "main", TIP, 0, 0)
    assert window._act_pull.text() == "Pu&ll" and not window._act_pull.isEnabled()
    assert window._act_pull.toolTip() == "Nothing to pull: Custom already has everything from example.com."
    assert window._act_push.text() == "&Push" and not window._act_push.isEnabled()


def test_a_failed_update_reads_custom_again_because_files_may_have_changed(qtbot, make_window, monkeypatch):
    window = make_window()
    pressed(qtbot, window, FakePull(FAILED, applies=True), monkeypatch)
    settled(qtbot, window)
    assert (make_window.world.own_scans, make_window.world.scans, make_window.world.progress_windows) == (1, 0, 0)
    assert gittexts.PULL_UNDONE in log_lines(window)


@pytest.mark.parametrize("answer", [NOTHING, IN_THE_WAY, BOTH, NOT_REACHABLE], ids=["nothing", "in the way", "both", "failure"])
def test_nothing_is_scanned_when_nothing_changed_but_the_count_is_read_again(
    qtbot, make_window, monkeypatch, _no_git_state_read, answer
):
    window = make_window()
    reads = len(_no_git_state_read.calls)
    pressed(qtbot, window, FakePull(answer), monkeypatch)
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert make_window.world.scans == make_window.world.own_scans == 0 and window._worker is None
    assert len(_no_git_state_read.calls) == reads + 1  # `_refresh_git_state()` runs whatever the outcome
    assert answer.text in log_lines(window)


def test_a_refusal_that_learned_both_counts_keeps_them_for_the_menu(qtbot, make_window, monkeypatch):
    window = make_window()
    pressed(qtbot, window, FakePull(BOTH), monkeypatch)
    assert window._sync_counts == gitstate.SyncCounts(HOST, "main", TIP, 1, 2)
    assert window._act_pull.text() == "Pu&ll (2 commits)" and window._act_pull.isEnabled()
    assert window._act_push.text() == "&Push (1 commit)" and not window._act_push.isEnabled()
    assert window._act_push.toolTip() == "example.com has commits you do not have yet. Pull first, then push."


def test_a_failure_that_learned_nothing_keeps_what_was_kept(qtbot, make_window, monkeypatch):
    window = make_window()
    window._sync_counts = gitstate.SyncCounts(HOST, "main", "a" * 40, 0, 4)
    window._sync_counts_remote = READY.remote
    pressed(qtbot, window, FakePull(NOT_REACHABLE), monkeypatch)
    assert window._sync_counts == gitstate.SyncCounts(HOST, "main", "a" * 40, 0, 4)


# -- while it runs ---------------------------------------------------------------------------------------------------------------


def test_a_running_pull_makes_every_writing_item_wait_with_its_sentence_and_gives_them_back(qtbot, make_window, monkeypatch):
    steps = FakePull(applies=True)
    steps.gate = threading.Event()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()
    window._act_pull.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: steps.calls == 1, timeout=10000)
    assert window._git_busy_reason() == gitstate.BUSY_PULL
    window._refresh_git_controls()
    assert window._act_commit_changes.toolTip() == gitstate.BUSY_PULL and not window._act_commit_changes.isEnabled()
    assert window._act_pull.toolTip() == gitstate.BUSY_PULL and not window._act_pull.isEnabled()
    window._open_pull()  # a second trigger shows the open window instead of a second pull
    assert window._sync_dialog is dialog and steps.calls == 1
    steps.gate.set()
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    settled(qtbot, window)
    assert window._git_busy_reason() is None


def test_closing_the_main_window_during_the_update_waits_for_it_to_end(qtbot, make_window, monkeypatch):
    steps = FakePull(applies=True)
    steps.gate = threading.Event()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window = make_window()
    window._act_pull.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: steps.calls == 1 and not dialog._cancel_button.isEnabled(), timeout=10000)
    threading.Timer(0.4, steps.gate.set).start()
    window.close()  # Cancel is off, so the close waits for the short update instead of leaving it half done
    assert steps.returned and not dialog.isVisible() and not window.isVisible()


# -- _rescan_own: only Custom is read again (Phase 22-16, task 2) -----------------------------------------------------------


def own_rescan(qtbot, window, *callbacks):
    window._rescan_own(*callbacks) if callbacks else window._rescan_own()
    settled(qtbot, window)


def test_rescan_own_reads_custom_only_through_scan_own_with_the_last_scan_and_the_catalog_rules(qtbot, make_window):
    window = make_window()
    previous = window._scan_result
    own_rescan(qtbot, window)
    world = make_window.world
    assert (world.own_scans, world.scans, world.progress_windows) == (1, 0, 0)
    root, given, kwargs = world.own_args[0]
    assert root == window._root and given is previous
    assert set(kwargs) == {"model_vars", "progress", "prefixes"}  # the same catalog rules a one-source rescan gets


def test_rescan_own_locks_the_window_like_a_running_scan_and_gives_it_back(qtbot, make_window):
    window = make_window()
    world = make_window.world
    world.hold_own = threading.Event()
    window._rescan_own()
    qtbot.waitUntil(lambda: world.own_scans == 1, timeout=10000)
    assert window._scan_running and window._git_busy_reason() == gitstate.BUSY_SCAN
    assert not window._act_rescan.isEnabled() and not window._import_part_action.isEnabled()
    assert not window._act_pull.isEnabled() and window._act_pull.toolTip() == gitstate.BUSY_SCAN
    world.hold_own.set()
    settled(qtbot, window)
    assert not window._scan_running and window._act_rescan.isEnabled()


def test_rescan_own_saves_the_scan_keeps_the_ticks_and_lists_a_new_library_unticked(qtbot, make_window):
    window = make_window()
    window._scan_result.symbol_libs[0].selected = True
    cache = scan_cache_file(window._root)
    before = cache.read_bytes() if cache.exists() else b""
    make_window.world.libraries = ["Atomic_A", "Atomic_B"]
    own_rescan(qtbot, window)
    assert cache.exists() and cache.read_bytes() != before  # the saved scan was rewritten
    assert b"Atomic_B" in cache.read_bytes()
    assert ticked(window, "Atomic_A") is True and ticked(window, "Atomic_B") is False
    rows = []
    stack = [window._tree._sym_tree.topLevelItem(i) for i in range(window._tree._sym_tree.topLevelItemCount())]
    while stack:  # the trees show the new library as a row, whichever group it sits in
        item = stack.pop()
        rows.append(item.text(0))
        stack.extend(item.child(i) for i in range(item.childCount()))
    assert "Atomic_B" in rows and "Atomic_A" in rows
    assert "Rescanned Custom: no warnings" in log_lines(window)


def test_rescan_own_trims_libraries_that_share_a_name_as_a_scan_does(qtbot, make_window):
    window = make_window()
    world = make_window.world

    def clash(previous):
        a = SymbolLibrary(nickname="Same", rel_path="Custom/Symbols/Same.kicad_sym", source="Custom",
                          collision_peers=["ThirdParty/L/Same.kicad_sym"])
        b = SymbolLibrary(nickname="Same", rel_path="ThirdParty/L/Same.kicad_sym", source="L",
                          collision_peers=["Custom/Symbols/Same.kicad_sym"])
        return ScanResult(symbol_libs=[a, b])

    window._scan_result = clash(None)
    for lib in window._scan_result.symbol_libs:
        lib.selected = True
    world.own_answer = clash
    own_rescan(qtbot, window)
    assert [lib.selected for lib in window._scan_result.symbol_libs] == [True, False]  # one library per name stays ticked


def test_rescan_own_hands_the_new_scan_to_the_catalog_window(qtbot, make_window, monkeypatch):
    window = make_window()
    shared = []
    monkeypatch.setattr(window, "_share_scan_with_catalog", lambda: shared.append(window._scan_result))
    own_rescan(qtbot, window)
    assert shared and shared[-1] is window._scan_result


def test_rescan_own_calls_every_callback_once_after_the_read_and_the_count_is_read_once_more(
    qtbot, make_window, _no_git_state_read
):
    window = make_window()
    order = []
    reads = len(_no_git_state_read.calls)
    window._rescan_own(lambda: order.append(("first", make_window.world.own_scans)))
    window._rescan_own(lambda: order.append(("second", make_window.world.own_scans)))  # a second ask while the first runs
    settled(qtbot, window)
    assert order == [("first", make_window.world.own_scans), ("second", make_window.world.own_scans)]
    assert make_window.world.own_scans >= 1 and len(order) == 2
    assert len(_no_git_state_read.calls) >= reads + 1


def test_rescan_own_waits_for_a_running_scan_and_runs_when_it_ends(qtbot, make_window):
    window = make_window()
    world = make_window.world
    world.hold_scan = threading.Event()
    window._start_scan(show_progress=False)
    qtbot.waitUntil(lambda: world.scans == 1, timeout=10000)
    done = []
    window._rescan_own(lambda: done.append(1))
    assert world.own_scans == 0 and done == []  # not started, not lost
    world.hold_scan.set()
    settled(qtbot, window)
    assert world.own_scans == 1 and done == [1] and world.scans == 1


def test_rescan_own_falls_back_to_the_quiet_full_scan_when_only_a_full_scan_is_right(qtbot, make_window):
    window = make_window()
    world = make_window.world
    world.own_answer = Issue(Severity.INFO, "rescan.full_needed", "There is no earlier scan to update; running a full rescan instead.")
    done = []
    window._rescan_own(lambda: done.append(1))
    settled(qtbot, window)
    assert (world.own_scans, world.scans, world.progress_windows) == (1, 1, 0)  # the full scan is quiet as well
    assert done == [1] and not window._scan_running
    assert "There is no earlier scan to update; running a full rescan instead." in log_lines(window)


def test_rescan_own_falls_back_to_the_quiet_full_scan_when_the_worker_fails(qtbot, make_window):
    window = make_window()
    world = make_window.world

    def boom(previous):
        raise RuntimeError("disk gone")

    world.own_answer = boom
    window._rescan_own()
    settled(qtbot, window)
    assert (world.own_scans, world.scans, world.progress_windows) == (1, 1, 0)
    assert any("disk gone" in line for line in log_lines(window))
    assert not window._scan_running


def test_a_full_scan_requested_while_custom_is_read_again_is_refused_like_any_running_scan(qtbot, make_window):
    window = make_window()
    world = make_window.world
    world.hold_own = threading.Event()
    window._rescan_own()
    qtbot.waitUntil(lambda: world.own_scans == 1, timeout=10000)
    window._start_scan()
    assert world.scans == 0 and window._worker is None  # no second reader, no Loading Libraries window
    assert "A scan is already running; request ignored." in log_lines(window)
    world.hold_own.set()
    settled(qtbot, window)


def test_rescan_own_with_the_real_scan_keeps_a_catalog_librarys_libraries_and_ticks(
    qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read
):
    """No stand-in for the scan: a library added to Custom shows up, the catalog library beside it is untouched."""
    from catalogfixtures import make_third_party
    from customfixtures import atomic_lib, atomic_part, write_fake_kicad

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    footprints, _models = write_fake_kicad(tmp_path)
    root = make_collection(tmp_path / "lib")
    make_third_party(root, "Lib", {"symbols/Alpha.kicad_sym": '(kicad_symbol_lib (symbol "S" (property "Footprint" "Nowhere:Y")))\n'})
    make_project(tmp_path / "project")
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: footprints)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    _no_git_state_read.answer = READY
    window = main_window.MainWindow(root, Source.CHOSEN)
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: window._worker is None and window._git_state_task is None, timeout=60000)
    alpha = next(lib for lib in window._scan_result.symbol_libs if lib.nickname == "Alpha")
    alpha.selected = True
    before = [issue for issue in window._scan_result.issues if "Alpha" in issue.text]
    assert before  # the catalog library has a line of its own
    (root / "Custom" / "Symbols" / "Atomic_Pulled.kicad_sym").write_bytes(atomic_lib((atomic_part("PULLED-1"),)))

    window._rescan_own()
    settled(qtbot, window)

    names = {lib.nickname for lib in window._scan_result.symbol_libs}
    assert {"Alpha", "Atomic_Pulled"} <= names
    assert ticked(window, "Alpha") is True and ticked(window, "Atomic_Pulled") is False
    assert [issue for issue in window._scan_result.issues if "Alpha" in issue.text] == before
    assert "Rescanned Custom: no warnings" in log_lines(window) or any(line.startswith("Rescanned Custom:") for line in log_lines(window))
