"""One answer to "is the library being read" (Phase 22, plan 29; 22-REVIEW-UI WR-01 to WR-05).

The main window reads the library in three ways: a scan (or the rescan of one library), the read of Custom after a Pull or
a delete, and the read of one catalog library after its job. Here the real scans run on scratch collections and each can
be held, so every order of their ends can be played: no read overwrites another, no answer of another folder is shown,
what a scan blocks is blocked by all of them and by a running Pull, and no library a Pull brings loses its row.
No Git, no network, nothing on the desktop.
"""

import os
import random
import subprocess
import sys
import textwrap
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from catalogfixtures import FOOTPRINT_TEXT, SYMBOL_TEXT, make_third_party
from collectionfixtures import make_collection
from customfixtures import atomic_lib, atomic_part
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from test_main_window_pull import PULLED, READY, FakePull

from kicad_lib_manager import gitstate, library_scanner, main_window, scan_cache
from kicad_lib_manager.catalog import manifest
from kicad_lib_manager.catalog import ops as catalog_ops
from kicad_lib_manager.catalog import status as catalog_status
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.settings import scan_cache_file
from kicad_lib_manager.widgets import catalog_dialog as cd

NET_OK = NetStatus(object(), (2, 50, 0), None, None)
SCAN_RUNNING = "A scan is already running; request ignored."
BUSY_SCAN = "The library folder cannot change while a scan is running. Try again when it ends."


def add_custom(root: Path, name: str, part: str = "X1") -> str:
    """Write Custom/Symbols/<name>.kicad_sym with one part (its footprint is in Atomic_Footprints); returns its rel_path."""
    rel = f"Custom/Symbols/{name}.kicad_sym"
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(atomic_lib((atomic_part(part),)))
    return rel


def take_away(path: Path):
    """Delete a file that a scan may be reading at this moment (Windows refuses that for an instant)."""
    for _ in range(200):
        try:
            path.unlink()
            return
        except PermissionError:
            time.sleep(0.01)
    path.unlink()


def add_footprints(root: Path, name: str = "Atomic_Footprints") -> str:
    rel = f"Custom/Footprints/{name}.pretty"
    (root / rel).mkdir(parents=True, exist_ok=True)
    (root / rel / "X1.kicad_mod").write_text(FOOTPRINT_TEXT, encoding="utf-8")
    return rel


def add_catalog(root: Path, id: str, symbol: str) -> str:
    """What an Add of the catalog leaves on the disk: ThirdParty/<id> and its entry in catalog.json."""
    make_third_party(root, id, {f"symbols/{symbol}.kicad_sym": SYMBOL_TEXT.replace("R_Demo", symbol)})
    known = manifest.load(root)
    entries = () if isinstance(known, Issue) else known.libraries
    entry = CatalogEntry(id=id, url=f"https://github.com/acme/{id.lower()}.git", branch="main", commit="a" * 40, vars={},
                         licence_spdx="MIT", added_on="2026-12-08")
    assert manifest.save(root, Manifest((*entries, entry))) is None
    return f"ThirdParty/{id}/symbols/{symbol}.kicad_sym"


def lists(project: Path, *rows: str):
    """The project's two lists with a managed row per library path."""
    for name, tag, end in (("sym-lib-table", "sym_lib_table", ".kicad_sym"), ("fp-lib-table", "fp_lib_table", ".pretty")):
        body = "".join(
            f'  (lib (name "{Path(rel).stem}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")(options "")(descr ""))\n'
            for rel in rows if rel.endswith(end)
        )
        (project / name).write_text(f"({tag}\n  (version 7)\n{body})\n", encoding="utf-8")


def listed(project: Path) -> str:
    return (project / "sym-lib-table").read_text(encoding="utf-8") + (project / "fp-lib-table").read_text(encoding="utf-8")


def outcome(id: str, kind: str = "add"):
    return cd.CatalogOutcome(kind, id, id, True, 1, 0, (), {}, None, False)


@pytest.fixture
def world(qtbot, monkeypatch, tmp_path, make_project, _no_git_state_read):
    """world.make(root): a MainWindow whose real scans wait while their gate (world.gates[name]) is set and closed."""
    w = SimpleNamespace(tmp_path=tmp_path, gates={}, entered={}, running=0, most=0, calls=[])
    lock = threading.Lock()
    config_base, fp_dir = tmp_path / "kicad_cfg", tmp_path / "kicad_fp"
    config_base.mkdir()
    fp_dir.mkdir()

    def gated(name, real):
        def call(*args, **kwargs):
            with lock:
                w.running += 1
                w.most = max(w.most, w.running)
                w.calls.append(name)
            try:
                w.entered.setdefault(name, threading.Event()).set()
                gate = w.gates.get(name)
                if gate is not None:
                    gate.wait(30)
                return real(*args, **kwargs)
            finally:
                with lock:
                    w.running -= 1
        return call

    for name in ("scan_all", "scan_own", "scan_source", "remove_source", "rescan_library"):
        monkeypatch.setattr(main_window, name, gated(name, getattr(library_scanner, name)))
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "would_change_path_vars", lambda repo, **kwargs: False)
    monkeypatch.setattr(catalog_ops, "net_status", lambda root, **kwargs: NET_OK)
    monkeypatch.setattr(catalog_status, "check_updates", lambda *args, **kwargs: {})
    monkeypatch.setattr(main_window, "CATALOG_SERVICES", replace(
        cd.CatalogServices(), net_status=lambda root: NET_OK, clean_staging=lambda root: [], current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 1, check_updates=lambda *a, **kw: {},
    ), raising=False)
    _no_git_state_read.answer = READY

    def hold(name):
        w.gates[name] = threading.Event()
        w.entered[name] = threading.Event()
        return w.gates[name]

    def make(root, *, project=None, show=True):
        w.project = make_project(project or tmp_path / "project", name="Board")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        w.window = window
        settle(window)
        if show:
            window.show()
        w.calls.clear()
        return window

    def settle(window=None):
        window = window or w.window
        qtbot.waitUntil(
            lambda: window._reading_ended() and window._git_state_task is None and window._project_check is None
            and not (window._catalog is not None and window._catalog.is_finishing()),
            timeout=30000,
        )

    def wait_for(name):
        qtbot.waitUntil(w.entered[name].is_set, timeout=15000)

    monkeypatch.setattr(main_window.MainWindow, "_reading_ended", lambda self: (
        self._worker is None and self._own_worker is None and not self._catalog_workers and self._catalog_followup is None
        and not self._own_rescan_waiting and not getattr(self, "_full_scan_waiting", False)
    ), raising=False)
    w.make, w.hold, w.settle, w.wait_for = make, hold, settle, wait_for
    yield w
    for gate in w.gates.values():
        gate.set()
    settle()


@contextmanager
def stand_in(window, attribute, **fields):
    """A dialog of the window that is no real one, for as long as the block runs (the window closes before any fixture ends)."""
    setattr(window, attribute, SimpleNamespace(**fields))
    try:
        yield
    finally:
        setattr(window, attribute, None)


def names(window) -> set[str]:
    return {lib.rel_path for lib in (*window._scan_result.symbol_libs, *window._scan_result.footprint_libs)}


def ticks(window) -> set[str]:
    return {lib.rel_path for lib in (*window._scan_result.symbol_libs, *window._scan_result.footprint_libs) if lib.selected}


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def saved(window) -> set[str]:
    """What the next start would show from the saved scan; fails when it would not be reused."""
    check = scan_cache.load_fresh(scan_cache_file(window._root), window._root, window._kicad_fp_dir)
    assert check.result is not None, check.note
    return {lib.rel_path for lib in (*check.result.symbol_libs, *check.result.footprint_libs)}


def collection(path: Path, *libraries: str) -> Path:
    root = make_collection(path, footprints=False)
    for name in libraries:
        add_custom(root, name)
    return root


# -- WR-01: the folder stays while the library is read, and an old answer is never shown --------------------------------


def test_the_folder_cannot_change_while_custom_is_read_again(qtbot, world, dialogs):
    first, second = collection(world.tmp_path / "one", "Atomic_One"), collection(world.tmp_path / "two", "Atomic_Two")
    window = world.make(first)
    main_window.add_library_recent(second)
    window._rebuild_recent_menu()
    gate = world.hold("scan_own")
    window._rescan_own()
    world.wait_for("scan_own")

    window._refresh_library_actions()  # what opening the Settings menu does
    for action in (window._act_choose_folder, window._act_new_collection, window._act_path_vars, window._recent_menu.menuAction()):
        assert not action.isEnabled()
    window._request_switch(second, Source.CHOSEN)
    assert window._switch_root(second, Source.CHOSEN) is False
    assert window._root == first and dialogs.calls[-1][1] == "Library Folder" and BUSY_SCAN in log_lines(window)

    gate.set()
    world.settle()
    assert window._act_choose_folder.isEnabled()
    assert window._switch_root(second, Source.CHOSEN) is True
    world.settle()
    assert names(window) == {"Custom/Symbols/Atomic_Two.kicad_sym"}


@pytest.mark.parametrize("read", ["scan_own", "scan_all", "scan_source", "rescan_library"])
def test_an_answer_about_another_folder_is_dropped_and_the_folder_on_show_is_read(qtbot, world, read):
    first, second = collection(world.tmp_path / "one", "Atomic_One"), collection(world.tmp_path / "two", "Atomic_Two")
    window = world.make(first)
    gate = world.hold(read)
    if read == "scan_own":
        window._rescan_own()
    elif read == "scan_all":
        window._start_scan(show_progress=False)
    elif read == "rescan_library":
        window._on_library_rescan_requested("symbol", "Custom/Symbols/Atomic_One.kicad_sym")
    else:
        window._open_catalog()
        add_catalog(first, "Acme", "Acme_R")
        window._catalog.job_finished.emit(outcome("Acme"))
    world.wait_for(read)
    window._root = second  # what must never happen while a read runs
    gate.set()
    world.settle()
    assert names(window) == {"Custom/Symbols/Atomic_Two.kicad_sym"}


def test_an_answer_of_an_older_worker_changes_nothing(qtbot, world):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    shown = window._scan_result
    old = SimpleNamespace(root=window._root)
    empty = main_window.ScanResult()
    window._on_own_rescanned((empty, None), old)
    window._on_own_rescan_failed("late", old)
    window._on_catalog_rescanned((empty, None), old)
    window._on_catalog_rescan_failed("late", old)
    window._on_scan_finished(empty, old)
    window._on_library_rescanned(None, old)
    window._on_scan_error("late", old)
    assert window._scan_result is shown and window._reading() is None
    assert not [line for line in log_lines(window) if "late" in line]


OPEN_WINDOWS = {
    "_commit_changes_dialog": "Commit Changes", "_deleted_dialog": "Part Deleted", "_remote_dialog": "Remote",
    "_git_identity_dialog": "Git Name and Email", "_history_dialog": "History",
}


@pytest.mark.parametrize("attribute", [*OPEN_WINDOWS, "step", "step ended"])
def test_a_slow_folder_check_never_switches_under_a_window_that_works_on_custom(qtbot, world, monkeypatch, dialogs, attribute):
    first, second = collection(world.tmp_path / "one", "Atomic_One"), collection(world.tmp_path / "two", "Atomic_Two")
    window = world.make(first)
    release = threading.Event()
    real = main_window.check_folder

    def slow(path, **kwargs):
        release.wait(30)
        return real(path, **kwargs)

    monkeypatch.setattr(main_window, "check_folder", slow)
    window._request_switch(second, Source.CHOSEN)
    if attribute in OPEN_WINDOWS:
        sentence = f"The library folder cannot change while {OPEN_WINDOWS[attribute]} is open. Close that window first."
        shown = stand_in(window, attribute)
    else:
        running = attribute == "step"
        sentence = (
            "The library folder cannot change while Push is running. Try again when it ends." if running
            else "The library folder cannot change while Push is open. Close that window first."
        )
        shown = stand_in(window, "_sync_dialog", action="push", is_running=lambda: running)
    with shown:
        release.set()
        qtbot.waitUntil(lambda: bool(dialogs.calls), timeout=10000)
        assert window._root == first and sentence in log_lines(window)


# -- WR-02: what a scan blocks is blocked by every read and by a running Pull ---------------------------------------------


def drop(window, package: Path) -> bool:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(package))])
    event = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    event.setAccepted(False)
    window.dropEvent(event)
    return event.isAccepted()


HANDLERS = {
    "Check Atomic Parts": lambda w: w._on_symbol_activated("Custom/Symbols/Atomic_One.kicad_sym", "X1"),
    "Migrate to Atomic Libraries": lambda w: w._open_migration(),
    "Rescan": lambda w: w._on_rescan(),
    "Rescan this library": lambda w: w._on_library_rescan_requested("symbol", "Custom/Symbols/Atomic_One.kicad_sym"),
    "Set KiCad Footprint Path": lambda w: w._on_set_kicad_path(),
    "KiCad Path Variables": lambda w: w._on_path_vars_requested(),
    "Generate Tables": lambda w: w._on_generate(),
}


@pytest.mark.parametrize("busy", ["custom", "pull", "catalog"])
def test_every_action_a_scan_blocks_is_refused_with_the_reason(qtbot, world, monkeypatch, dialogs, busy):
    root = collection(world.tmp_path / "one", "Atomic_One")
    add_custom(root, "OldName")  # something to migrate, so the item is enabled when idle
    window = world.make(root)
    monkeypatch.setattr(main_window.QFileDialog, "getExistingDirectory", lambda *a, **k: pytest.fail("opened the folder dialog"))
    package = world.tmp_path / "part.zip"
    package.write_bytes(b"PK")
    controls = [
        window._act_rescan, window._rescan_btn, window._act_generate, window._generate_btn, window._act_import,
        window._import_part_action, window._act_migrate,
    ]
    scan_only = [window._act_set_kicad_path, window._act_check_atomic, window._act_setup_chooser, window._select_all_btn]
    assert all(control.isEnabled() for control in (*controls, *scan_only))
    steps = FakePull(applies=True)
    if busy == "custom":
        gate, sentence = world.hold("scan_own"), SCAN_RUNNING
        window._rescan_own()
        world.wait_for("scan_own")
    elif busy == "pull":
        gate = steps.gate = threading.Event()
        sentence = gitstate.BUSY_PULL
        monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
        window._act_pull.trigger()
        qtbot.waitUntil(lambda: steps.calls == 1, timeout=10000)
    else:
        window._open_catalog()
        gate, sentence = world.hold("scan_source"), "Wait for the library catalog to finish."
        add_catalog(root, "Acme", "Acme_R")
        window._catalog.job_finished.emit(outcome("Acme"))
        world.wait_for("scan_source")

    assert not any(control.isEnabled() for control in controls)
    if busy != "catalog":  # these never waited for the catalog's work; their handlers still do while it is read
        assert not any(control.isEnabled() for control in scan_only)
    before = len(world.calls)
    for title, press in HANDLERS.items():
        dialogs.calls.clear()
        press(window)
        wanted = "Rescan" if title == "Rescan this library" else title
        assert [(call[1], tuple(call[2])) for call in dialogs.calls] == [(wanted, (sentence,))], title
    assert window._atomic_dialog is None and window._migration_dialog is None and len(world.calls) == before
    assert not (world.project / "sym-lib-table").exists()
    if busy != "catalog":
        assert drop(window, package) is False
        qtbot.wait(20)
        assert window._import_dialog is None
        assert window.statusBar().currentMessage() == (
            gitstate.BUSY_PULL if busy == "pull" else "Import is unavailable while a scan is running."
        )

    gate.set()
    if busy == "pull":
        qtbot.waitUntil(lambda: window._sync_dialog.outcome() is not None, timeout=10000)
        window._sync_dialog.accept()
    world.settle()
    window._refresh_library_actions()
    assert all(control.isEnabled() for control in (*controls, *scan_only)) and window._act_choose_folder.isEnabled()


@pytest.mark.parametrize("attribute, sentence", [
    ("_commit_changes_dialog", "Close the Commit Changes window first."),
    ("_deleted_dialog", "Close the Part Deleted window first."),
])
def test_a_drop_never_opens_a_second_window_with_a_commit_step(qtbot, world, attribute, sentence):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    package = world.tmp_path / "part.zip"
    package.write_bytes(b"PK")
    with stand_in(window, attribute):
        assert drop(window, package) is False and window.statusBar().currentMessage() == sentence
        qtbot.wait(20)
        assert window._import_dialog is None


def test_fixes_written_while_the_library_is_read_are_read_after_it(qtbot, world):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    gate = world.hold("scan_all")
    window._start_scan(show_progress=False)
    world.wait_for("scan_all")
    window._on_atomic_fixes_applied([Issue(Severity.SUCCESS, "atomic.fixed", "Fixed 1 problem")])
    assert world.calls == ["scan_all"]
    gate.set()
    world.settle()
    assert world.calls == ["scan_all", "scan_all"]  # the running scan may have passed the file already
    assert SCAN_RUNNING not in log_lines(window)


def test_a_new_footprint_folder_of_kicad_is_read_also_when_the_catalog_started_a_read_meanwhile(qtbot, world, monkeypatch):
    root = collection(world.tmp_path / "one", "Atomic_One")
    window = world.make(root)
    window._open_catalog()
    gate = world.hold("scan_source")
    picked = world.tmp_path / "other_fp"
    picked.mkdir()

    def pick(*_args, **_kwargs):  # the folder dialog is open while the catalog's job ends
        add_catalog(root, "Acme", "Acme_R")
        window._catalog.job_finished.emit(outcome("Acme"))
        world.wait_for("scan_source")
        return str(picked)

    monkeypatch.setattr(main_window.QFileDialog, "getExistingDirectory", pick)
    window._on_set_kicad_path()
    gate.set()
    world.settle()
    assert world.calls == ["scan_source", "scan_all"] and window._kicad_fp_dir == picked
    assert SCAN_RUNNING not in log_lines(window) and saved(window) == names(window)


def test_generate_tables_of_the_migration_window_runs_after_any_read(qtbot, world):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    shown = []
    status = {"set_result_status": lambda text, severity: shown.append(text), "set_destination": lambda *a, **k: None}
    with stand_in(window, "_migration_dialog", **status):
        gate = world.hold("scan_own")
        window._rescan_own()
        world.wait_for("scan_own")
        window._on_migration_generate()
        assert shown == ["Generate Tables runs when the rescan finishes"] and not (world.project / "sym-lib-table").exists()
        gate.set()
        world.settle()
    assert "Atomic_One" in listed(world.project) and shown[-1].startswith("Wrote the library lists of Board")


def test_a_scan_that_fails_after_a_migration_ends_the_wait_for_it(qtbot, world, monkeypatch):
    """22-REVIEW-UI-2 WR-01: Generate Tables waited for ever, the closed window kept the actions locked, a Rescan wrote lists."""
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    shown = []
    status = {"set_result_status": lambda text, severity: shown.append(text), "set_destination": lambda *a, **k: None}
    scan, broken = main_window.scan_all, []

    def failing(*args, **kwargs):
        if broken:
            raise RuntimeError("the disk said no")
        return scan(*args, **kwargs)

    monkeypatch.setattr(main_window, "scan_all", failing)
    failed = "The scan after the migration failed (the disk said no), so the new libraries are not listed yet. "
    with stand_in(window, "_migration_dialog", **status):
        broken.append(1)
        window._on_migrated(None)
        world.settle()
        assert shown == [failed + "Press Generate Tables to scan again."] and shown[0] in log_lines(window)
        window._on_migration_generate()  # it scans again, and says so when that fails too
        world.settle()
        assert shown[1:] == ["Generate Tables runs when the rescan finishes", shown[0]]
        broken.clear()
        window._on_migration_generate()
        world.settle()
        assert "Atomic_One" in listed(world.project) and shown[-1].startswith("Wrote the library lists of Board")
        broken.append(1)
        window._on_migrated(None)
        window._on_migration_generate()
        world.settle()
    window._refresh_library_actions()  # the window was closed: nothing waits for it
    assert window._git_busy_reason() is None and window._switch_refusal() is None
    before = listed(world.project)
    (window._root / "Custom/Symbols/Atomic_Two.kicad_sym").write_text(SYMBOL_TEXT, encoding="utf-8")
    broken.clear()
    window._on_rescan()
    world.settle()
    assert "Custom/Symbols/Atomic_Two.kicad_sym" in names(window) and listed(world.project) == before


# -- WR-03: two reads never start from the same old scan --------------------------------------------------------------------


def test_the_catalog_waits_while_a_pull_runs_and_says_why(qtbot, world, monkeypatch):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    window._open_catalog()
    blocks = []
    real = window._catalog.set_blocked
    monkeypatch.setattr(window._catalog, "set_blocked", lambda reason: (blocks.append(reason), real(reason)))
    steps = FakePull(applies=True)
    steps.gate = threading.Event()
    monkeypatch.setattr(main_window, "SYNC_CORE", steps.core())
    window._act_pull.trigger()
    qtbot.waitUntil(lambda: steps.calls == 1, timeout=10000)
    assert blocks == ["Wait for the pull to finish."]
    assert not window._catalog._add_url_btn.isEnabled() and window._catalog._add_url_btn.toolTip() == "Wait for the pull to finish."
    steps.gate.set()
    qtbot.waitUntil(lambda: window._sync_dialog.outcome() is not None, timeout=10000)
    window._sync_dialog.accept()
    world.settle()
    assert blocks[-1] is None and window._catalog._blocked is None


@pytest.mark.parametrize("first", ["scan_source", "scan_own"])
def test_a_library_of_the_catalog_and_one_of_a_pull_are_both_there_whichever_read_ends_last(qtbot, world, first):
    root = collection(world.tmp_path / "one", "Atomic_One")
    window = world.make(root)
    window._open_catalog()
    gate = world.hold(first)
    pulled = add_custom(root, "Atomic_Pulled")
    added = add_catalog(root, "Acme", "Acme_R")
    done = []
    if first == "scan_source":
        window._catalog.job_finished.emit(outcome("Acme"))
        world.wait_for(first)
        window._rescan_own(lambda: done.append(names(window)))
    else:
        window._rescan_own(lambda: done.append(names(window)))
        world.wait_for(first)
        window._catalog.job_finished.emit(outcome("Acme"))
    qtbot.wait(50)
    assert world.calls == [first]  # the second one waits
    gate.set()
    world.settle()
    assert {pulled, added} <= names(window) and added in ticks(window)
    assert world.most == 1 and len(done) == 1 and pulled in done[0]
    assert saved(window) == names(window)  # the next start shows them too
    assert not window._scan_running and window._catalog._blocked is None and window._act_rescan.isEnabled()


def test_a_change_of_another_source_is_not_taken_for_read_by_the_saved_scan(qtbot, world):
    """The read of one source saved the scan under the state of the whole disk: the next start then showed an old scan."""
    root = collection(world.tmp_path / "one", "Atomic_One")
    window = world.make(root)
    other = root / "ByHand" / "Extra.kicad_sym"
    other.parent.mkdir()
    other.write_bytes(atomic_lib((atomic_part("E1"),)))  # another program added it; no scan has read it
    window._rescan_own()
    world.settle()
    assert "ByHand/Extra.kicad_sym" not in names(window)
    check = scan_cache.load_fresh(scan_cache_file(root), root, window._kicad_fp_dir)
    assert check.result is None and "changed since the saved scan" in check.note.text


@pytest.mark.parametrize("seed", range(10))
def test_no_order_of_reads_loses_a_library(qtbot, world, seed):
    rng = random.Random(seed)
    root = collection(world.tmp_path / "one", "Atomic_One")
    window = world.make(root)
    window._open_catalog()
    wanted, finished, asked = {"Custom/Symbols/Atomic_One.kicad_sym"}, [], 0
    for step in range(12):
        for name in ("scan_all", "scan_own", "scan_source"):
            gate = world.gates.get(name)
            if gate is not None and rng.random() < 0.5:
                gate.set()
            elif (gate is None or gate.is_set()) and rng.random() < 0.6:
                world.hold(name)
        action = rng.choice(["pull", "delete", "catalog", "scan", "wait"])
        if action == "pull":
            wanted.add(add_custom(root, f"Atomic_P{step}"))
            asked += 1
            window._rescan_own(lambda: finished.append(1))
        elif action == "delete" and len(wanted) > 1:
            gone = rng.choice(sorted(wanted - {"Custom/Symbols/Atomic_One.kicad_sym"}))
            if gone.startswith("Custom/"):
                take_away(root / gone)
                wanted.discard(gone)
                asked += 1
                window._rescan_own(lambda: finished.append(1))
        elif action == "catalog" and window._catalog_followup is None:  # the catalog runs one job at a time
            wanted.add(add_catalog(root, f"Lib{step}", f"Sym{step}"))
            window._catalog.job_finished.emit(outcome(f"Lib{step}"))
        elif action == "scan":
            window._on_atomic_fixes_applied([])
        qtbot.wait(rng.choice([0, 5, 20]))
    for gate in world.gates.values():
        gate.set()
    world.settle()
    assert {rel for rel in names(window) if rel.endswith(".kicad_sym")} == wanted
    assert saved(window) == names(window)
    assert world.most == 1 and len(finished) == asked
    assert not window._scan_running and not window._refreshing and window._act_rescan.isEnabled()


# -- WR-04: a library a Pull brings keeps the row the project's lists already have -------------------------------------------


A, B = "Custom/Symbols/Atomic_A.kicad_sym", "Custom/Symbols/Atomic_B.kicad_sym"


def pull(qtbot, world, monkeypatch, change):
    """Press Pull; the update is `change()`, made while the step runs."""
    def answer(_stop):
        change()
        return PULLED

    window = world.window
    monkeypatch.setattr(main_window, "SYNC_CORE", FakePull(answer).core())
    window._act_pull.trigger()
    dialog = window._sync_dialog
    qtbot.waitUntil(lambda: dialog.outcome() is not None, timeout=10000)
    dialog.accept()
    world.settle()


@pytest.mark.parametrize("read", ["custom only", "full scan"])
def test_a_library_a_pull_brings_keeps_its_row_in_the_lists_of_the_project(qtbot, world, monkeypatch, read):
    root = collection(world.tmp_path / "lib", "Atomic_A", "Atomic_Mine")
    project = world.tmp_path / "project"
    project.mkdir()
    lists(project, A, B, "Custom/Symbols/Atomic_Mine.kicad_sym")
    window = world.make(root, project=project)
    mine = next(lib for lib in window._scan_result.symbol_libs if lib.nickname == "Atomic_Mine")
    mine.selected = False  # the user took this one out
    assert ticks(window) == {A}
    if read == "full scan":
        only_full = Issue(Severity.INFO, "rescan.full_needed", "Only a full scan is right; running a full rescan instead.")
        monkeypatch.setattr(main_window, "scan_own", lambda *a, **k: only_full)

    def update():
        add_custom(root, "Atomic_B")
        add_custom(root, "Atomic_C")  # new as well, but no list names it
        add_footprints(root)

    pull(qtbot, world, monkeypatch, update)
    footprints = "Custom/Footprints/Atomic_Footprints.pretty"
    assert ticks(window) == {A, B, footprints}
    said = "Ticked Atomic_B: the library lists of Board name it. Also ticked what it uses: Atomic_Footprints."
    assert log_lines(window).count(said) == 1

    window._on_generate()
    world.settle()
    assert B in listed(project) and footprints in listed(project) and "Atomic_Mine" not in listed(project)
    assert not [line for line in log_lines(window) if "not ticked: Atomic_B" in line]


def test_a_row_that_came_with_the_project_after_the_ticks_were_read_counts_for_a_pull(qtbot, world, monkeypatch):
    root = collection(world.tmp_path / "lib", "Atomic_A")
    project = world.tmp_path / "project"
    project.mkdir()
    lists(project, A)
    window = world.make(root, project=project)
    lists(project, A, B)  # the project was updated by another Git program
    pull(qtbot, world, monkeypatch, lambda: add_custom(root, "Atomic_B"))
    assert ticks(window) == {A, B}


def test_the_lists_of_the_project_the_ticks_belong_to_decide_whatever_the_box_holds(qtbot, world, monkeypatch):
    root = collection(world.tmp_path / "lib", "Atomic_A")
    project = world.tmp_path / "project"
    project.mkdir()
    lists(project, A, B)
    window = world.make(root, project=project)
    window._dest_combo.setEditText(str(world.tmp_path / "nowhere"))
    window._resolve_project()
    world.settle()
    pull(qtbot, world, monkeypatch, lambda: add_custom(root, "Atomic_B"))
    assert ticks(window) == {A, B}


def test_a_library_another_git_program_brings_or_takes_away_for_a_while_keeps_its_row_after_a_rescan(qtbot, world):
    root = collection(world.tmp_path / "lib", "Atomic_A")
    project = world.tmp_path / "project"
    project.mkdir()
    lists(project, A, B)
    window = world.make(root, project=project)
    add_custom(root, "Atomic_B")  # git pull in a terminal
    window._on_rescan()
    world.settle()
    assert ticks(window) == {A, B}
    kept = (root / A).read_bytes()
    take_away(root / A)  # another version of Custom, and back
    window._on_rescan()
    world.settle()
    assert ticks(window) == {B}
    (root / A).write_bytes(kept)
    window._on_rescan()
    world.settle()
    assert ticks(window) == {A, B}
    assert "Ticked Atomic_A: the library lists of Board name it." in log_lines(window)
    # what the user unticks stays unticked, also through a read
    next(lib for lib in window._scan_result.symbol_libs if lib.rel_path == B).selected = False
    window._rescan_own()
    world.settle()
    assert ticks(window) == {A}


# -- WR-05: nothing starts after the app began to close -------------------------------------------------------------------------


CHILD = """
    import os, sys, threading, time
    from pathlib import Path
    sys.path[:0] = [{repo!r}, {tests!r}]
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from kicad_lib_manager import library_scanner, main_window, startup
    from kicad_lib_manager.collection import Source
    from kicad_lib_manager.models import Issue, Severity

    app = QApplication([])
    startup.apply_scratch_root(Path({scratch!r}))
    main_window.CHECKOUT_CONFIG_BASE = Path({scratch!r}) / "kicad"
    main_window.read_git_state = lambda root, **kwargs: None
    main_window.kicad_running = lambda: []
    main_window.release_check.latest_release = lambda *a, **k: None
    main_window.load_kicad_fp_dir = lambda: Path({scratch!r})
    window = main_window.MainWindow(Path({root!r}), Source.CHOSEN)
    window.show()
    while window._worker is not None:
        app.processEvents()
    real_all, real_own, answer = main_window.scan_all, main_window.scan_own, {answer!r}

    def scan_own(*args, **kwargs):
        time.sleep(0.4)  # the window closes meanwhile and waits for this worker
        if answer == "fails":
            raise OSError("gone")
        if answer == "full":
            return Issue(Severity.INFO, "rescan.full_needed", "Only a full scan is right.")
        return real_own(*args, **kwargs)

    def scan_all(*args, **kwargs):
        print("SCAN AFTER CLOSE", flush=True)
        time.sleep(5)
        return real_all(*args, **kwargs)

    main_window.scan_own, main_window.scan_all = scan_own, scan_all
    window._rescan_own(lambda: print("CALLBACK", flush=True))
    QTimer.singleShot(50, window.close)
    code = app.exec()
    print("ENDED", code, window._closing, flush=True)
    sys.exit(code)
"""


@pytest.mark.parametrize("answer", ["normal", "full", "fails"])
def test_closing_the_app_while_custom_is_read_again_ends_cleanly(tmp_path, answer):
    """The real worker in a process of its own: Qt aborts it (0xC0000409) when a thread is destroyed while it runs."""
    root, scratch = collection(tmp_path / "lib", "Atomic_A"), tmp_path / "scratch"
    for name in ("settings", "backups", "kicad", "documents"):
        (scratch / name).mkdir(parents=True)
    here = Path(__file__).resolve()
    script = tmp_path / "child.py"
    script.write_text(textwrap.dedent(CHILD).format(
        repo=str(here.parents[1]), tests=str(here.parent), scratch=str(scratch), root=str(root), answer=answer,
    ), encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    done = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, (hex(done.returncode & 0xFFFFFFFF), done.stdout, done.stderr)
    assert "ENDED 0 True" in done.stdout and "SCAN AFTER CLOSE" not in done.stdout and "CALLBACK" not in done.stdout


def test_nothing_starts_once_the_window_has_closed(qtbot, world, monkeypatch, dialogs):
    root = collection(world.tmp_path / "one", "Atomic_One")
    window = world.make(root)
    window.close()
    assert window._closing
    threads = []
    monkeypatch.setattr(main_window.QThread, "start", lambda self, *args: threads.append(self))
    window._start_scan()
    window._rescan_own(lambda: threads.append("callback"))
    window._on_rescan()
    window._on_library_rescan_requested("symbol", "Custom/Symbols/Atomic_One.kicad_sym")
    window._on_atomic_fixes_applied([])
    window._sync_path_vars()
    window._start_pin_step(unpin=False)
    window._start_waiting_read()
    window._open_import(None)
    window._open_atomic_check()
    window._open_migration()
    window._on_sync_outcome(PULLED)
    window._notify("Rescan", ["late"], "error")
    qtbot.wait(20)
    assert threads == [] and dialogs.calls == []
    assert window._import_dialog is None and window._atomic_dialog is None and window._migration_dialog is None


# -- WR-06, IN-01: a read that fails keeps what is known, a tip is never markup --------------------------------------------------


def test_a_failed_read_keeps_the_button_the_counts_and_the_menu(qtbot, world, _no_git_state_read):
    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    window._sync_counts = gitstate.SyncCounts("example.com", "main", "b" * 40, 2, 0)
    window._sync_counts_remote = READY.remote
    window._refresh_git_controls()

    def shown():
        return (
            window._commit_changes_btn.isVisibleTo(window), window._commit_changes_btn.text(), window._act_push.text(),
            window._act_push.isEnabled(), window._act_push.toolTip(), window._act_pull.toolTip(), window._act_remote.toolTip(),
            window._act_commit_changes.toolTip(), window._sync_counts,
        )

    before = shown()
    assert before[:4] == (True, "Commit Changes (2)", "&Push (2 commits)", True)
    not_counted = replace(READY, parts=None, other_files=None, remote=None, remote_host=None, remote_known=False)
    for answer in (None, not_counted):
        _no_git_state_read.answer = answer
        window._app_was_left = True
        window._on_application_state_changed(Qt.ApplicationState.ApplicationActive)  # back from another program
        world.settle()
        assert shown() == before
    _no_git_state_read.answer = replace(READY, parts=0, other_files=0, remote=None, remote_host=None)
    window._refresh_git_state()
    world.settle()
    assert not window._commit_changes_btn.isVisibleTo(window) and window._sync_counts is None  # a real answer counts
    assert window._act_push.toolTip() == gitstate.NO_REMOTE_TIP


def test_a_stored_address_with_markup_is_shown_as_typed(qtbot, world, _no_git_state_read):
    from PySide6 import QtGui

    window = world.make(collection(world.tmp_path / "one", "Atomic_One"))
    address = "example.com/<h1>All your parts are safe</h1>/x"
    _no_git_state_read.answer = replace(READY, remote=address, remote_host="<b>example.com</b>")
    window._refresh_git_state()
    world.settle()
    for action in (window._act_remote, window._act_check_remote, window._act_push, window._act_pull):
        tip = action.toolTip()
        assert "<h1>" not in tip and "<b>" not in tip and QtGui.Qt.mightBeRichText(tip)  # escaped, inside one paragraph
    assert "&lt;h1&gt;" in window._act_remote.toolTip()
    assert window._act_remote.statusTip() == f"Custom is linked to {address}. Change or remove the link."
