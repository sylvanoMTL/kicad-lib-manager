"""Git > Pull in the main window (Phase 22-16): a fake core answers, nothing starts Git or reaches a network.

The step window, the menu item, the busy rules, the counts the next Push and Pull read, and what follows a Pull: Custom is
read again quietly when files changed (no Loading Libraries window, the ticks kept), and the count of what is not
committed is read again after every Pull, whatever its outcome (D-08: nothing pulls by itself).
"""

import dataclasses
import threading
from types import SimpleNamespace

import pytest
from collectionfixtures import make_collection

from kicad_lib_manager import gitstate, gittexts, gitsync, main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.gitstate import GitState
from kicad_lib_manager.models import Issue, ScanResult, Severity, SymbolEntry, SymbolLibrary, Violation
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
HALFWAY = outcome(gitsync.UPDATE_HALFWAY, Severity.ERROR, gittexts.update_halfway(["Symbols/A.kicad_sym"]), ahead=0, behind=2,
                  files=("Symbols/A.kicad_sym",))
COMBINED = outcome(gitsync.PULLED, Severity.SUCCESS, gittexts.pulled_combined(HOST, 1, 1, 2), ahead=2, behind=0,
                   files=("Symbols/A.kicad_sym", "3DModels/c.step"))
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
        own_args=[], parts={},
    )

    def libraries():
        """The scan: a library with parts (world.parts: {nickname: [(part, fails the atomic rule)]}) is an atomic one."""

        def entries(name):
            return [
                SymbolEntry(part, violations=[Violation("footprint", "No footprint")] if fails else [])
                for part, fails in world.parts.get(name, ())
            ]

        return ScanResult(symbol_libs=[
            SymbolLibrary(nickname=name, rel_path=f"Custom/Symbols/{name}.kicad_sym", source="Custom",
                          atomic=name in world.parts, symbols=entries(name))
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
    assert window._act_pull.text() == "Pu&ll" and window._act_pull.isEnabled()  # an old answer never disables it (22-30)
    assert window._act_pull.toolTip() == "The last check found nothing to pull. Press to ask example.com again and bring what is new."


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
    assert window._act_pull.text() == "Pu&ll" and window._act_pull.isEnabled()  # an old answer never disables it (22-30)
    assert window._act_pull.toolTip() == "The last check found nothing to pull. Press to ask example.com again and bring what is new."
    assert window._act_push.text() == "&Push" and not window._act_push.isEnabled()


def test_an_update_that_stopped_halfway_reads_custom_again_because_files_are_not_as_they_were(qtbot, make_window, monkeypatch):
    window = make_window()
    pressed(qtbot, window, FakePull(HALFWAY, applies=True), monkeypatch)
    settled(qtbot, window)
    assert (make_window.world.own_scans, make_window.world.scans, make_window.world.progress_windows) == (1, 0, 0)
    assert HALFWAY.text in log_lines(window)


@pytest.mark.parametrize("answer", [PULLED, HALFWAY], ids=["complete", "halfway"])
def test_the_line_about_a_file_saved_meanwhile_is_in_the_window_and_in_the_log(qtbot, make_window, monkeypatch, answer):
    """22-28: a complete update keeps the save of another program; an update that stopped halfway can have one too."""
    note = gittexts.changed_since_the_update(HOST, ["Symbols/A.kicad_sym"])
    window = make_window()
    dialog = pressed(qtbot, window, FakePull(dataclasses.replace(answer, note=note), applies=True), monkeypatch)
    settled(qtbot, window)
    assert log_lines(window).count(note) == 1
    assert dialog.extra_lines()[0] == f"⚠ {note}"


def test_an_update_that_was_undone_reads_the_count_again_but_not_custom(qtbot, make_window, monkeypatch, _no_git_state_read):
    window = make_window()
    reads = len(_no_git_state_read.calls)
    pressed(qtbot, window, FakePull(FAILED, applies=True), monkeypatch)
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert (make_window.world.own_scans, make_window.world.scans) == (0, 0)  # Custom is as before: nothing to read
    assert len(_no_git_state_read.calls) == reads + 1  # the count of what is not committed is read again
    assert gittexts.PULL_UNDONE in log_lines(window)


def test_a_combine_reads_custom_again_and_the_count_is_read_again(qtbot, make_window, monkeypatch, _no_git_state_read):
    window = make_window()
    reads = len(_no_git_state_read.calls)
    dialog = pressed(qtbot, window, FakePull(COMBINED, applies=True), monkeypatch)
    settled(qtbot, window)
    assert make_window.world.own_scans == 1 and len(_no_git_state_read.calls) == reads + 1
    assert dialog._heading.text() == "✓ " + COMBINED.text
    assert window._sync_counts == gitstate.SyncCounts(HOST, "main", TIP, 2, 0)  # the combining commit waits for a push
    assert window._act_push.text() == "&Push (2 commits)" and window._act_push.isEnabled()


def spy_log(window):
    lines = []
    real = window._log.log

    def log(text, level="info", *args, **kwargs):
        lines.append((text, level))
        return real(text, level, *args, **kwargs)

    window._log.log = log
    return lines


def test_a_part_that_no_longer_passes_the_atomic_rule_after_the_update_is_named_and_not_one_that_failed_before(
    qtbot, make_window, monkeypatch
):
    world = make_window.world
    world.parts = {"Atomic_A": [("LM324N", False), ("OLD-FAILING", True), ("FINE", False)]}
    window = make_window()
    lines = spy_log(window)
    # the other side deleted a footprint that LM324N uses: the scan after the update finds it failing
    world.parts = {"Atomic_A": [("LM324N", True), ("OLD-FAILING", True), ("FINE", False)]}
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    sentence = (
        "After this update 1 part no longer passes the atomic rule: LM324N. Open Libraries > Check Atomic Parts... to see why."
    )
    assert dialog.extra_lines() == ["⚠ " + sentence]
    assert (sentence, "warning") in lines
    assert "OLD-FAILING" not in sentence


def test_several_parts_are_named_in_the_same_line_and_nothing_is_undone(qtbot, make_window, monkeypatch):
    world = make_window.world
    world.parts = {"Atomic_A": [(f"P{n}", False) for n in range(7)]}
    window = make_window()
    world.parts = {"Atomic_A": [(f"P{n}", True) for n in range(7)]}
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    (line,) = dialog.extra_lines()
    assert line.startswith("⚠ After this update 7 parts no longer pass the atomic rule: P0, P1, P2, P3, P4 and 2 more.")
    assert dialog._heading.text() == "✓ " + PULLED.text  # the update itself stays a success


def test_no_atomic_line_when_nothing_got_worse_and_none_for_a_pull_that_changed_no_file(qtbot, make_window, monkeypatch):
    world = make_window.world
    world.parts = {"Atomic_A": [("OLD-FAILING", True)]}
    window = make_window()
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    assert dialog.extra_lines() == []
    dialog.close()
    qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=10000)
    window._drop_sync_counts()  # the next press is a new question
    world.parts = {"Atomic_A": [("OLD-FAILING", True), ("NEW", True)]}
    dialog = pressed(qtbot, window, FakePull(NOTHING), monkeypatch)
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert dialog.extra_lines() == [] and make_window.world.own_scans == 1  # nothing was read again for it


def write_wrong_checkout(tmp_path, window):
    base = main_window.CHECKOUT_CONFIG_BASE
    folder = base / "10.0"
    folder.mkdir(parents=True, exist_ok=True)
    elsewhere = tmp_path / "the_folder_kicad_reads"
    (folder / "kicad_common.json").write_text(
        '{"environment": {"vars": {"KICAD_LIB_GITHUB": "' + str(elsewhere).replace("\\", "/") + '"}}}', encoding="utf-8"
    )


def test_the_wrong_checkout_sentence_follows_a_pull_that_changed_files_and_never_an_unchanged_custom(
    qtbot, make_window, monkeypatch, tmp_path
):
    window = make_window()
    lines = spy_log(window)
    write_wrong_checkout(tmp_path, window)
    dialog = pressed(qtbot, window, FakePull(NOTHING), monkeypatch)
    qtbot.waitUntil(lambda: window._git_state_task is None, timeout=10000)
    assert dialog.extra_lines() == [] and not [text for text, _level in lines if text.startswith("KiCad reads its libraries")]
    dialog.close()
    qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=10000)
    window._drop_sync_counts()  # the next press is a new question
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    (line,) = dialog.extra_lines()
    assert line.startswith("⚠ KiCad reads its libraries from ") and "this app is working on" in line
    assert [level for text, level in lines if text.startswith("KiCad reads its libraries")] == ["warning"]


def test_the_lines_go_to_the_log_only_when_the_step_window_was_closed_before_the_read_ended(
    qtbot, make_window, monkeypatch, tmp_path
):
    world = make_window.world
    world.parts = {"Atomic_A": [("LM324N", False)]}
    window = make_window()
    lines = spy_log(window)
    write_wrong_checkout(tmp_path, window)
    world.parts = {"Atomic_A": [("LM324N", True)]}
    world.hold_own = threading.Event()
    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    qtbot.waitUntil(lambda: window._own_worker is not None, timeout=10000)
    dialog.close()
    qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=10000)
    world.hold_own.set()
    settled(qtbot, window)
    assert any(text.startswith("After this update 1 part no longer passes") for text, _level in lines)
    assert any(text.startswith("KiCad reads its libraries") for text, _level in lines)
    assert dialog.extra_lines() == []  # the window was gone: nothing was added to it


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


@pytest.mark.parametrize("deleted", ["footprint", "3D model"])
def test_a_footprint_or_model_the_other_side_deleted_while_a_part_uses_it_is_named_by_the_real_atomic_check(
    qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read, deleted
):
    """No stand-in for the scan: the atomic check itself finds the part whose footprint or 3D model is gone."""
    from customfixtures import atomic_lib, atomic_part, write_fake_kicad
    from installfixtures import vendor_footprint
    from zipfixtures import STEP_BYTES

    from kicad_lib_manager.importer.plan import MODEL_DIR_VAR

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    footprints, _models = write_fake_kicad(tmp_path)
    root = make_collection(tmp_path / "lib")
    custom = root / "Custom"
    pretty = custom / "Footprints" / "Atomic_Footprints.pretty"
    pretty.mkdir(parents=True, exist_ok=True)
    (custom / "3DModels").mkdir(parents=True, exist_ok=True)
    (pretty / "PULLED-FP.kicad_mod").write_bytes(vendor_footprint("PULLED-FP", models=(f"{MODEL_DIR_VAR}/PULLED-FP.step",)))
    (custom / "3DModels" / "PULLED-FP.step").write_bytes(STEP_BYTES)
    part = atomic_part("LM324N", replace={"Footprint": "Atomic_Footprints:PULLED-FP"})
    (custom / "Symbols").mkdir(parents=True, exist_ok=True)
    (custom / "Symbols" / "Atomic_Pulled.kicad_sym").write_bytes(atomic_lib((part,)))
    make_project(tmp_path / "project")
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: footprints)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    _no_git_state_read.answer = READY
    window = main_window.MainWindow(root, Source.CHOSEN)
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: window._worker is None and window._git_state_task is None, timeout=60000)
    assert window._failing_parts() == {}  # the part passes before the update
    # the update the other side made: it deleted the footprint (or its 3D model) while this part still uses it
    victim = pretty / "PULLED-FP.kicad_mod" if deleted == "footprint" else custom / "3DModels" / "PULLED-FP.step"
    victim.unlink()

    dialog = pressed(qtbot, window, FakePull(PULLED, applies=True), monkeypatch)
    settled(qtbot, window)
    assert dialog.extra_lines() == [
        "⚠ After this update 1 part no longer passes the atomic rule: LM324N. "
        "Open Libraries > Check Atomic Parts... to see why."
    ]
