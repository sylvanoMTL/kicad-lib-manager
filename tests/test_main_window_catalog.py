"""The library catalog in the main window (Phase 17 plan 12; CAT-01, CAT-05, CAT-06, CAT-07, D-12, D-16, D-17, D-19, D-32).

Every test builds MainWindow on a scratch collection under tmp_path. The scan, the Git check and the update
check are fakes (no git process, no network); the catalog window gets a CatalogServices of fakes through the
CATALOG_SERVICES seam. Nothing is shown on the desktop (offscreen platform of the conftest).
"""

import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from catalogfixtures import SAMPLE_CURATED, make_third_party, use_sample_curated
from collectionfixtures import make_collection
from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox

from kicad_lib_manager import main_window
from kicad_lib_manager.catalog import curated, manifest
from kicad_lib_manager.catalog import ops as catalog_ops
from kicad_lib_manager.catalog import status as catalog_status
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.catalog.status import Check, UpdateState
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import Issue, ScanResult, Severity
from kicad_lib_manager.widgets import catalog_dialog as cd

SHA = "a" * 40
NEWER = "b" * 40
NOW = datetime(2026, 11, 27, 12, 0, 0)
NET_OK = NetStatus(object(), (2, 50, 0), None, None)
SPARKFUN = SAMPLE_CURATED
WURTH = curated.curated_by_id("WurthElektronik")

PLAIN_TEXT = "Library &Catalog..."
PLAIN_TIP = "Add, update or remove third-party KiCad libraries from GitHub"


@pytest.fixture(autouse=True)
def _sample_curated(monkeypatch):
    """D-44: SparkFun is no longer curated; the tests keep its old entry as their curated sample."""
    use_sample_curated(monkeypatch)


def entry(id, *, commit=SHA):
    return CatalogEntry(
        id=id,
        url=f"https://github.com/acme/{id.lower()}.git",
        branch="main",
        commit=commit,
        licence_spdx="MIT",
        added_on="2026-11-20",
    )


def state(id, check, sha=None):
    return UpdateState(id, check, sha, NOW)


def write_collection(base: Path, entries=(), *, folders=None) -> Path:
    """A scratch collection with catalog.json for entries and an installed folder for each id in folders."""
    root = make_collection(base)
    for id in (folders if folders is not None else [e.id for e in entries]):
        make_third_party(root, id, {"a.kicad_sym": "(kicad_symbol_lib)"})
    if entries:
        assert manifest.save(root, Manifest(tuple(entries))) is None
    return root


def log_lines(window) -> list[str]:
    """The text of every log line, oldest first, without its time stamp."""
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def catalog_lines(window) -> list[str]:
    return [line for line in log_lines(window) if "catalog librar" in line]


@pytest.fixture
def harness(qtbot, monkeypatch, tmp_path, make_project):
    h = SimpleNamespace()
    h.scan_calls = []  # keyword arguments of every scan_all call
    h.scan_gate = None  # a scan waits on this event while it is set
    h.net = NET_OK
    h.net_calls = []
    h.check_calls = []  # SimpleNamespace(root, mf, cancel, thread) of every update check
    h.check_gate = None  # an update check waits on this event while it is set
    h.states_for = lambda root, mf: {}
    h.tmp_path = tmp_path

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()

    def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
        h.scan_calls.append({"root": Path(root), "model_vars": model_vars})
        if h.scan_gate is not None:
            h.scan_gate.wait(10)
        return ScanResult()

    def fake_net_status(root, **kwargs):
        h.net_calls.append(Path(root))
        return h.net

    def fake_check_updates(root, mf, net, *, cancel=None, on_one=None, now=datetime.now):
        call = SimpleNamespace(root=Path(root), mf=mf, cancel=cancel, thread=threading.get_ident())
        h.check_calls.append(call)
        if h.check_gate is not None:
            h.check_gate.wait(10)
        return h.states_for(Path(root), mf)

    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", fake_scan)
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    monkeypatch.setattr(catalog_ops, "net_status", fake_net_status)
    monkeypatch.setattr(catalog_status, "check_updates", fake_check_updates)
    h.services = replace(
        cd.CatalogServices(),
        net_status=lambda root: h.net,
        clean_staging=lambda root: [],
        current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 1,
        check_updates=fake_check_updates,
    )
    monkeypatch.setattr(main_window, "CATALOG_SERVICES", h.services, raising=False)

    def make(root=None, *, wait=True):
        if root is None:
            root = write_collection(tmp_path / "lib")
        make_project(tmp_path / "project")  # Generate Tables needs a KiCad project (D-06), kept out of the collection
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        if wait:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    def settle(window):
        """Wait until the startup check (if one runs) has ended."""
        qtbot.waitUntil(lambda: window._catalog_check is None, timeout=10000)

    make.h = h
    make.settle = settle
    make.wait = lambda predicate: qtbot.waitUntil(lambda: bool(predicate()), timeout=10000)
    return make


# -- the menu entry ------------------------------------------------------------------------------


def test_menu_entry_text_shortcut_place(harness):
    window = harness()
    # Phase 19 (D-03): the last item of Libraries, after a separator
    actions = window._libraries_menu.actions()
    assert actions[-1] is window._act_catalog
    assert actions[-2].isSeparator()
    act = window._act_catalog
    assert act.text() == PLAIN_TEXT
    assert act.shortcut() == QKeySequence("Ctrl+Shift+L")
    assert QKeySequence.mnemonic(act.text()) == QKeySequence("Alt+C")
    assert act.toolTip() == PLAIN_TIP
    assert act.statusTip() == PLAIN_TIP
    assert act.isEnabled()


def test_menu_entry_is_enabled_while_a_scan_runs(harness):
    harness.h.scan_gate = threading.Event()
    try:
        window = harness(wait=False)
        assert window._worker is not None
        assert window._act_catalog.isEnabled()
    finally:
        harness.h.scan_gate.set()


# -- the one window ------------------------------------------------------------------------------


def test_one_window_raised_again(harness):
    window = harness()
    assert window._catalog is None
    window._act_catalog.trigger()
    first = window._catalog
    assert isinstance(first, cd.CatalogDialog)
    assert first.parent() is None
    assert first.isVisible()
    first.hide()
    window._act_catalog.trigger()
    assert window._catalog is first
    assert first.isVisible()
    window._open_catalog()
    assert window._catalog is first


def test_window_is_centred_over_the_main_window(harness):
    window = harness()
    window.show()
    window._open_catalog()
    dialog = window._catalog
    delta = dialog.frameGeometry().center() - window.frameGeometry().center()
    assert abs(delta.x()) <= 2 and abs(delta.y()) <= 2


def test_window_gets_the_guide_and_the_last_scan(harness):
    window = harness()
    window._open_catalog()
    dialog = window._catalog
    assert dialog._show_guide == window.show_guide
    assert dialog._scan is window._scan_result
    assert dialog._root == window._root


def test_window_signals_are_connected(harness, monkeypatch):
    window = harness()
    seen = []
    monkeypatch.setattr(window._log, "log", lambda text, level="info": seen.append((text, level)))
    window._open_catalog()
    dialog = window._catalog
    dialog.log_line.emit("hello from the catalog", "warning")
    assert ("hello from the catalog", "warning") in seen
    generated = []
    monkeypatch.setattr(window, "_on_generate", lambda **kwargs: generated.append(kwargs) or [])
    dialog.generate_requested.emit()
    assert generated == [{"origin": dialog}]


def test_catalog_generate_dialog_is_over_the_catalog_window(harness, dialogs):
    window = harness()
    window._open_catalog()
    dialog = window._catalog
    window._dest_combo.setEditText("")
    dialogs.calls.clear()

    dialog.generate_requested.emit()

    assert len(dialogs.calls) == 1
    call = dialogs.calls[0]
    assert (call.parent, call.title, call.done) == (dialog, "Generate Tables", False)
    assert len(call.lines) == 1  # the refusal of the empty box, which the log holds as well
    assert call.lines[0] in window._log._text.toPlainText()


# -- the startup check and the count -------------------------------------------------------------


def two_libraries(tmp_path):
    return write_collection(tmp_path / "lib", [entry("SparkFun"), entry("WurthElektronik")])


def test_startup_check_counts_updates(harness):
    harness.h.states_for = lambda root, mf: {
        "SparkFun": state("SparkFun", Check.AVAILABLE, NEWER),
        "WurthElektronik": state("WurthElektronik", Check.AVAILABLE, NEWER),
    }
    window = harness(two_libraries(harness.h.tmp_path))
    harness.settle(window)
    act = window._act_catalog
    assert act.text() == "Library &Catalog... (2 updates)"
    assert act.toolTip() == "2 catalog libraries have updates. Open the catalog to see them."
    assert act.statusTip() == act.toolTip()
    assert catalog_lines(window) == [f"2 catalog libraries have updates: SparkFun, {WURTH.name}"]
    assert len(harness.h.check_calls) == 1
    assert harness.h.check_calls[0].thread != threading.get_ident()


def test_startup_check_singular_forms(harness):
    harness.h.states_for = lambda root, mf: {
        "SparkFun": state("SparkFun", Check.AVAILABLE, NEWER),
        "WurthElektronik": state("WurthElektronik", Check.CURRENT, SHA),
    }
    window = harness(two_libraries(harness.h.tmp_path))
    harness.settle(window)
    act = window._act_catalog
    assert act.text() == "Library &Catalog... (1 update)"
    assert act.toolTip() == "1 catalog library has an update. Open the catalog to see it."
    assert catalog_lines(window) == ["1 catalog library has an update: SparkFun"]


def test_offline_start_is_silent(harness):
    harness.h.states_for = lambda root, mf: {
        "SparkFun": state("SparkFun", Check.UNKNOWN),
        "WurthElektronik": state("WurthElektronik", Check.UNKNOWN),
    }
    window = harness(two_libraries(harness.h.tmp_path))
    harness.settle(window)
    assert len(harness.h.check_calls) == 1
    assert window._act_catalog.text() == PLAIN_TEXT
    assert window._act_catalog.toolTip() == PLAIN_TIP
    assert catalog_lines(window) == []
    assert not any(line.startswith("Could not check") for line in log_lines(window))


def test_up_to_date_start_is_silent(harness):
    harness.h.states_for = lambda root, mf: {
        "SparkFun": state("SparkFun", Check.CURRENT, SHA),
        "WurthElektronik": state("WurthElektronik", Check.CURRENT, SHA),
    }
    window = harness(two_libraries(harness.h.tmp_path))
    harness.settle(window)
    assert window._act_catalog.text() == PLAIN_TEXT
    assert catalog_lines(window) == []


def test_startup_states_reach_an_open_window(harness):
    harness.h.check_gate = threading.Event()
    harness.h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)}
    window = harness(write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")]))
    window._open_catalog()
    dialog = window._catalog
    harness.wait(lambda: harness.h.check_calls)
    assert dialog._external_check
    harness.h.check_gate.set()
    harness.settle(window)
    assert not dialog._external_check
    assert dialog._updates["SparkFun"].check is Check.AVAILABLE


def test_window_opened_later_gets_the_states(harness):
    harness.h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)}
    window = harness(write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")]))
    harness.settle(window)
    window._open_catalog()
    assert window._catalog._updates["SparkFun"].check is Check.AVAILABLE


@pytest.mark.parametrize("case", ["nothing_installed", "folder_missing", "git_missing", "record_unreadable"])
def test_check_not_started_when_nothing_installed_or_git_missing(harness, case):
    root = harness.h.tmp_path / "lib"
    if case == "nothing_installed":
        write_collection(root)
    elif case == "folder_missing":
        write_collection(root, [entry("SparkFun")], folders=[])
    elif case == "git_missing":
        write_collection(root, [entry("SparkFun")])
        harness.h.net = NetStatus(None, None, Issue(Severity.ERROR, "git.not_found", "Git was not found."), None)
    else:
        write_collection(root)
        (root / "catalog.json").write_text("{ not json", encoding="utf-8")
    window = harness(root)
    harness.settle(window)
    QTest.qWait(150)
    assert harness.h.check_calls == []
    if case != "git_missing":
        assert harness.h.net_calls == []
    assert window._act_catalog.text() == PLAIN_TEXT
    assert catalog_lines(window) == []


def test_only_one_check_runs_at_a_time(harness):
    harness.h.check_gate = threading.Event()
    window = harness(write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")]))
    harness.wait(lambda: harness.h.check_calls)
    window._start_catalog_check()
    window._start_catalog_check()
    harness.h.check_gate.set()
    harness.settle(window)
    assert len(harness.h.check_calls) == 1


def snapshot(root: Path) -> dict[str, tuple[int, int]]:
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_check_writes_nothing(harness):
    harness.h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)}
    root = write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")])
    before_bytes = (root / "catalog.json").read_bytes()
    before = snapshot(root)
    window = harness(root)
    harness.settle(window)
    assert harness.h.check_calls
    assert (root / "catalog.json").read_bytes() == before_bytes
    assert snapshot(root) == before
    assert window._catalog_states["SparkFun"].check is Check.AVAILABLE  # in memory only


def test_switch_cancels_check_and_drops_late_result(harness):
    h = harness.h
    h.check_gate = threading.Event()
    h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)}
    window = harness(write_collection(h.tmp_path / "lib", [entry("SparkFun")]))
    harness.wait(lambda: h.check_calls)
    old_cancel = h.check_calls[0].cancel
    assert not old_cancel.is_set()
    other = write_collection(h.tmp_path / "other", [entry("SparkFun")])
    h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.CURRENT, SHA)}
    assert window._switch_root(other, Source.CHOSEN)
    assert old_cancel.is_set()
    assert window._catalog_states == {}
    assert window._act_catalog.text() == PLAIN_TEXT
    h.check_gate.set()  # the old check answers late with an update; it must change nothing
    harness.wait(lambda: len(h.check_calls) == 2)
    harness.settle(window)
    assert h.check_calls[1].root == other
    assert window._act_catalog.text() == PLAIN_TEXT
    assert catalog_lines(window) == []
    assert window._catalog_states["SparkFun"].check is Check.CURRENT


def test_switch_tells_an_open_window_the_new_folder(harness):
    window = harness()
    window._open_catalog()
    dialog = window._catalog
    other = write_collection(harness.h.tmp_path / "other")
    assert window._switch_root(other, Source.CHOSEN)
    assert dialog._root == other
    assert not dialog._external_check


def test_count_recomputed_on_manual_check_and_job_end(harness):
    root = write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")])
    window = harness(root)
    harness.settle(window)
    window._open_catalog()
    dialog = window._catalog
    dialog.update_states_changed.emit({"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)})
    assert window._act_catalog.text() == "Library &Catalog... (1 update)"
    # an Update installs the newer commit: the same states no longer count
    assert manifest.save(root, Manifest((entry("SparkFun", commit=NEWER),))) is None
    dialog.job_finished.emit(None)
    assert window._act_catalog.text() == PLAIN_TEXT
    assert window._act_catalog.toolTip() == PLAIN_TIP
    # a manual check is not a startup check: no log line from the main window
    assert catalog_lines(window) == []


def test_only_libraries_confirmed_to_have_an_update_count(harness):
    root = write_collection(harness.h.tmp_path / "lib", [entry("SparkFun"), entry("WurthElektronik")])
    window = harness(root)
    harness.settle(window)
    window._catalog_window().update_states_changed.emit({
        "SparkFun": state("SparkFun", Check.UNKNOWN),
        "WurthElektronik": state("WurthElektronik", Check.BRANCH_GONE),
    })
    assert window._act_catalog.text() == PLAIN_TEXT


@pytest.mark.parametrize(
    "count, text",
    [
        (0, "Library &Catalog..."),
        (1, "Library &Catalog... (1 update)"),
        (2, "Library &Catalog... (2 updates)"),
        (12, "Library &Catalog... (12 updates)"),
    ],
)
def test_menu_text_zero_one_many(harness, count, text):
    entries = [entry(f"Lib{n:02d}") for n in range(count)]
    root = write_collection(harness.h.tmp_path / "lib", entries)
    window = harness(root)
    harness.settle(window)
    window._catalog_states = {e.id: state(e.id, Check.AVAILABLE, NEWER) for e in entries}
    window._refresh_catalog_action()
    assert window._act_catalog.text() == text


def test_menu_fits_twelve_updates(harness):
    entries = [entry(f"Lib{n:02d}") for n in range(12)]
    root = write_collection(harness.h.tmp_path / "lib", entries)
    window = harness(root)
    harness.settle(window)
    window._catalog_states = {e.id: state(e.id, Check.AVAILABLE, NEWER) for e in entries}
    window._refresh_catalog_action()
    menu = window._libraries_menu
    assert menu.minimumWidth() == 352
    menu.ensurePolished()
    menu.resize(menu.sizeHint())
    assert menu.width() >= 352
    geometry = menu.actionGeometry(window._act_catalog)
    assert geometry.width() <= menu.width()
    assert geometry.right() <= menu.width()


def test_no_popup_for_an_update(harness, monkeypatch):
    popups = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: popups.append(self.text()) or 0)
    monkeypatch.setattr(main_window.MainWindow, "_question", lambda *a, **k: popups.append("question"))
    monkeypatch.setattr(main_window.MainWindow, "_exec_path_var_dialog", lambda *a, **k: popups.append("path variables"))
    harness.h.states_for = lambda root, mf: {"SparkFun": state("SparkFun", Check.AVAILABLE, NEWER)}
    window = harness(write_collection(harness.h.tmp_path / "lib", [entry("SparkFun")]))
    harness.settle(window)
    assert popups == []


# -- busy rules, both ways (Task 2) ---------------------------------------------------------------

BUSY_CATALOG = (
    "The library folder cannot change while the library catalog is working. "
    "Wait for it to finish, or stop it with the cancel button in the catalog window."
)
BUSY_DOWNLOAD = (
    "The library folder cannot change while a downloaded library waits for your answer in the catalog window. "
    "Press Add Library or Discard Download there first."
)
WAIT_FOR_CATALOG = "Wait for the library catalog to finish."
BLOCK_SCAN = "Wait for the scan in the main window to end."
BLOCK_IMPORT = "Close the import window first."
BLOCK_MIGRATION = "Close the migration window first."


def set_job(window, monkeypatch, running: bool):
    """Make the catalog window report a running job (the jobs themselves attach in plan 17-13) and tell the main window."""
    dialog = window._catalog_window()
    monkeypatch.setattr(dialog, "is_job_running", lambda: running)
    dialog.busy_changed.emit()
    return dialog


def test_switch_refused_while_catalog_job_runs(harness, monkeypatch):
    window = harness()
    root = window._root
    set_job(window, monkeypatch, True)
    other = write_collection(harness.h.tmp_path / "other")
    assert window._switch_root(other, Source.CHOSEN) is False
    assert window._root == root
    assert log_lines(window).count(BUSY_CATALOG) == 1
    assert window.statusBar().currentMessage() == BUSY_CATALOG
    assert len(harness.h.scan_calls) == 1  # no new scan


def test_switch_refused_while_the_last_change_is_finishing(harness):
    window = harness()
    window._catalog_window().set_finishing(True)
    assert window._switch_refusal() == BUSY_CATALOG
    assert window._switch_root(write_collection(harness.h.tmp_path / "other"), Source.CHOSEN) is False
    assert log_lines(window).count(BUSY_CATALOG) == 1


def test_switch_refused_while_download_waits(harness, monkeypatch):
    window = harness()
    dialog = window._catalog_window()
    monkeypatch.setattr(dialog, "holds_download", lambda: True)
    assert window._switch_root(write_collection(harness.h.tmp_path / "other"), Source.CHOSEN) is False
    assert log_lines(window).count(BUSY_DOWNLOAD) == 1
    assert window.statusBar().currentMessage() == BUSY_DOWNLOAD
    window._open_choose_folder()
    assert window._choose_dialog is None  # Open Library Collection... refuses the same way


def test_idle_catalog_never_blocks_a_switch(harness):
    window = harness()
    window._open_catalog()
    assert window._switch_refusal() is None
    other = write_collection(harness.h.tmp_path / "other")
    assert window._switch_root(other, Source.CHOSEN) is True
    assert window._root == other


def controls(window):
    return {
        "rescan button": window._rescan_btn,
        "rescan action": window._act_rescan,
        "generate button": window._generate_btn,
        "generate action": window._act_generate,
        "import button": window._import_part_action,
        "import bar button": window._import_bar_button,
        "import action": window._act_import,
        "migrate action": window._act_migrate,
    }


def test_main_actions_disabled_during_catalog_job(harness, monkeypatch):
    window = harness()
    originals = {name: control.statusTip() for name, control in controls(window).items()}
    assert all(control.isEnabled() for name, control in controls(window).items() if name != "migrate action")
    set_job(window, monkeypatch, True)
    for name, control in controls(window).items():
        assert not control.isEnabled(), name
        assert control.statusTip() == WAIT_FOR_CATALOG, name
    assert window._act_catalog.isEnabled()
    set_job(window, monkeypatch, False)
    for name, control in controls(window).items():
        if name != "migrate action":
            assert control.isEnabled(), name
        assert control.statusTip() == originals[name], name


def test_action_bar_follows_the_busy_rules(harness, monkeypatch):
    window = harness()
    import_tip = "Import a vendor package (Ctrl+I)"
    rescan_tip = "Rescan repository for libraries (Ctrl+Shift+R)"
    buttons = {"import": window._import_bar_button, "rescan": window._rescan_btn}
    tips = {"import": import_tip, "rescan": rescan_tip}
    assert buttons["import"].parent() is window._action_bar and buttons["rescan"].parent() is window._action_bar
    for name, button in buttons.items():
        assert button.isEnabled() and button.toolTip() == tips[name], name

    set_job(window, monkeypatch, True)
    for name, button in buttons.items():
        assert not button.isEnabled(), name
        assert button.toolTip() == WAIT_FOR_CATALOG and button.statusTip() == WAIT_FOR_CATALOG, name

    set_job(window, monkeypatch, False)
    for name, button in buttons.items():
        assert button.isEnabled() and button.toolTip() == tips[name], name
    assert buttons["import"].statusTip() == ""

    # a running scan disables them as well
    window._set_scan_running(True)
    for name, button in buttons.items():
        assert not button.isEnabled(), name
    window._set_scan_running(False)
    for name, button in buttons.items():
        assert button.isEnabled(), name


def test_import_actions_stay_in_step(harness, monkeypatch):
    """IN-04: the File menu's Import Part, the bar's action and the green button share one gating list."""
    window = harness()
    trio = (window._act_import, window._import_part_action, window._import_bar_button)

    def same_state() -> bool:
        states = {control.isEnabled() for control in trio}
        assert len(states) == 1, [control.isEnabled() for control in trio]
        return states.pop()

    import_tip = "Import a vendor package (.zip or folder) into Custom/"
    bar_tip = "Import a vendor package (Ctrl+I)"
    assert same_state()
    assert window._act_import.toolTip() == import_tip and window._act_import.statusTip() == import_tip
    assert window._import_bar_button.toolTip() == bar_tip and window._import_bar_button.statusTip() == ""
    # a scan
    window._set_scan_running(True)
    assert not same_state()
    window._set_scan_running(False)
    assert same_state()
    # a catalog job: all three tips read the wait text
    set_job(window, monkeypatch, True)
    assert not same_state()
    assert [control.toolTip() for control in trio] == [WAIT_FOR_CATALOG] * 3
    set_job(window, monkeypatch, False)
    assert same_state()
    # the catalog's finishing state
    window._catalog_window().set_finishing(True)
    assert not same_state()
    window._catalog.set_finishing(False)
    assert same_state()


def test_finishing_also_disables_the_main_actions(harness):
    window = harness()
    window._catalog_window().set_finishing(True)
    assert not window._act_rescan.isEnabled()
    assert not window._act_import.isEnabled()
    window._catalog.set_finishing(False)
    assert window._act_rescan.isEnabled()
    assert window._act_import.isEnabled()


def test_scan_and_catalog_busy_rules_combine(harness, monkeypatch):
    h = harness.h
    window = harness()
    set_job(window, monkeypatch, True)
    h.scan_gate = threading.Event()
    window._start_scan()  # a programmatic start; the Rescan control itself is off
    assert window._worker is not None
    set_job(window, monkeypatch, False)  # the catalog is idle again, but the scan still runs
    assert not window._rescan_btn.isEnabled()
    h.scan_gate.set()
    harness.wait(lambda: window._worker is None)
    assert window._rescan_btn.isEnabled()
    # the other way round: the scan ends while the catalog still works
    h.scan_gate = threading.Event()
    window._on_rescan()
    set_job(window, monkeypatch, True)
    h.scan_gate.set()
    harness.wait(lambda: window._worker is None)
    assert not window._rescan_btn.isEnabled()
    assert not window._act_import.isEnabled()
    set_job(window, monkeypatch, False)
    assert window._rescan_btn.isEnabled()


class StubDialog(QDialog):
    """Stands in for the import and the migration window: opens and closes, nothing else."""

    installed = Signal(object, object)
    issues_logged = Signal(object)
    atomic_fixes_applied = Signal(object)
    leave_cancelled = Signal()
    help_requested = Signal()
    migrated = Signal(object)
    generate_requested = Signal()
    setup_chooser_requested = Signal()
    destination_changed = Signal(str)
    atomic_check_requested = Signal(str, str)

    def __init__(self, *args, parent=None, **kwargs):
        super().__init__(parent)

    def set_destination(self, text, note=None, *, folder=""):
        pass

    def is_installing(self):
        return False

    def files_unsure(self):
        return False  # the import window's answer when nothing failed: Custom need not be read again

    def is_committing(self):
        return False

    def is_running(self):
        return False

    def is_busy(self):
        return False

    def is_finishing(self):
        return False


def test_catalog_blocked_while_scan_import_or_migration(harness, monkeypatch):
    h = harness.h
    monkeypatch.setattr(main_window, "ImportDialog", StubDialog)
    monkeypatch.setattr(main_window, "MigrationDialog", StubDialog)
    monkeypatch.setattr(main_window, "migration_reason", lambda layout: "a v1 library")
    h.scan_gate = threading.Event()
    window = harness(wait=False)
    dialog = window._catalog_window()  # opened while the start scan still runs
    assert dialog._blocked == BLOCK_SCAN
    assert not dialog._add_url_btn.isEnabled()
    assert dialog._add_url_btn.toolTip() == BLOCK_SCAN
    h.scan_gate.set()
    harness.wait(lambda: window._worker is None)
    assert dialog._blocked is None

    window._open_import()
    assert dialog._blocked == BLOCK_IMPORT
    window._import_dialog.reject()
    harness.wait(lambda: window._import_dialog is None)
    assert dialog._blocked is None

    window._open_migration()
    assert dialog._blocked == BLOCK_MIGRATION
    window._migration_dialog.reject()
    harness.wait(lambda: window._migration_dialog is None)
    assert dialog._blocked is None


def test_catalog_blocked_while_an_install_is_pending(harness):
    window = harness()
    dialog = window._catalog_window()
    window._pending_post_install = main_window._PostInstall("L", "S", "a", True, None, None, False)
    window._refresh_catalog_block()
    assert dialog._blocked == BLOCK_IMPORT
    window._finish_post_install(None)
    assert dialog._blocked is None


def test_close_cancels_check_and_closes_catalog(harness):
    h = harness.h
    h.check_gate = threading.Event()
    window = harness(write_collection(h.tmp_path / "lib", [entry("SparkFun")]))
    harness.wait(lambda: h.check_calls)
    cancel = h.check_calls[0].cancel
    window.show()
    window._open_catalog()
    dialog = window._catalog
    assert dialog.isVisible()
    assert not cancel.is_set()
    assert window.close()
    assert cancel.is_set()
    assert window._catalog_check is None
    assert not dialog.isVisible()
    h.check_gate.set()


def test_close_with_a_hidden_catalog_window(harness):
    window = harness()
    window.show()
    dialog = window._catalog_window()
    assert not dialog.isVisible()
    assert window.close()
    assert window._catalog_cancel.is_set()
    assert not dialog.isVisible()


def test_close_waits_for_catalog_job(harness, monkeypatch):
    window = harness()
    window.show()
    window._open_catalog()
    dialog = window._catalog
    monkeypatch.setattr(dialog, "is_job_running", lambda: True)
    assert window.close() is False
    assert window.isVisible()
    assert window._close_after_catalog
    assert not window._closing
    monkeypatch.setattr(dialog, "is_job_running", lambda: False)
    dialog.job_finished.emit(None)
    harness.wait(lambda: not window.isVisible())
    assert window._closing


def test_close_waits_for_the_catalog_to_finish_its_change(harness):
    window = harness()
    window.show()
    window._open_catalog()
    dialog = window._catalog
    dialog.set_finishing(True)
    assert window.close() is False
    assert window.isVisible()
    dialog.set_finishing(False)
    harness.wait(lambda: not window.isVisible())


def test_reopening_the_catalog_forgets_the_pending_close(harness, monkeypatch):
    window = harness()
    window.show()
    window._open_catalog()
    dialog = window._catalog
    monkeypatch.setattr(dialog, "is_job_running", lambda: True)
    window.close()
    assert window._close_after_catalog
    window._open_catalog()
    assert not window._close_after_catalog
    monkeypatch.setattr(dialog, "is_job_running", lambda: False)
    dialog.job_finished.emit(None)
    QTest.qWait(100)
    assert window.isVisible()


# -- the catalog variables in scans and path-variable offers (Task 2) -------------------------------

VARS_ENTRY = CatalogEntry(
    id="SparkFun",
    url="https://github.com/acme/sparkfun.git",
    branch="main",
    commit=SHA,
    vars={"SF_3D": "3dmodels"},
    licence_spdx="MIT",
    added_on="2026-11-20",
)


def test_scan_worker_passes_model_vars(harness):
    h = harness.h
    root = write_collection(h.tmp_path / "lib", [VARS_ENTRY])
    window = harness(root)
    assert h.scan_calls[0]["model_vars"] == {"SparkFun": {"SF_3D": "3dmodels"}}
    window._on_rescan()
    harness.wait(lambda: window._worker is None)
    assert h.scan_calls[-1]["model_vars"] == {"SparkFun": {"SF_3D": "3dmodels"}}


@pytest.mark.parametrize("record", ["missing", "garbage", "too_new"])
def test_unreadable_record_means_no_rule_and_no_exception(harness, record):
    h = harness.h
    root = write_collection(h.tmp_path / "lib")
    if record == "garbage":
        (root / "catalog.json").write_text("{ not json", encoding="utf-8")
    elif record == "too_new":
        (root / "catalog.json").write_text('{"format": 99, "libraries": []}', encoding="utf-8")
    window = harness(root)
    assert h.scan_calls[0]["model_vars"] == {}
    assert window._scan_result is not None
    assert not any(line.startswith("Scan error") for line in log_lines(window))


def test_library_rescan_worker_passes_model_vars(harness, monkeypatch):
    from kicad_lib_manager import library_scanner
    from kicad_lib_manager.models import SymbolLibrary

    h = harness.h
    root = write_collection(h.tmp_path / "lib", [VARS_ENTRY])
    window = harness(root)
    window._scan_result = ScanResult(symbol_libs=[SymbolLibrary("A", "Custom/Symbols/A.kicad_sym", "Custom")])
    seen = []

    def fake_rescan(root, previous, kind, rel_path, kicad_fp_dir=None, *, model_vars=None, prefixes=None):
        seen.append(model_vars)
        return library_scanner.LibraryRescan(previous, [], [])

    monkeypatch.setattr(main_window, "rescan_library", fake_rescan)
    window._on_library_rescan_requested("symbol", "Custom/Symbols/A.kicad_sym")
    harness.wait(lambda: window._worker is None)
    assert seen == [{"SparkFun": {"SF_3D": "3dmodels"}}]


def test_path_var_offers_pass_extra_vars(harness, monkeypatch):
    h = harness.h
    root = write_collection(h.tmp_path / "lib", [VARS_ENTRY])
    window = harness(root)
    expected = manifest.path_vars(root, [VARS_ENTRY])
    assert expected == {"SF_3D": f"{root.as_posix()}/ThirdParty/SparkFun/3dmodels"}
    synced, asked = [], []
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo, **kw: synced.append(kw.get("extra_vars")) or [])
    monkeypatch.setattr(
        main_window, "would_change_path_vars", lambda repo, **kw: asked.append(kw.get("extra_vars")) or True
    )
    window._offer_vars_after_scan = True
    window._offer_path_vars_after_switch()
    harness.wait(lambda: not window._path_var_busy)
    assert asked == [expected]
    assert synced == [expected]
    # Generate Tables and Install Part reach the same sync
    window._sync_path_vars()
    harness.wait(lambda: not window._path_var_busy)
    assert synced == [expected, expected]


def test_path_var_offer_without_a_catalog_adds_nothing(harness, monkeypatch):
    window = harness()
    synced = []
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo, **kw: synced.append(kw.get("extra_vars")) or [])
    window._sync_path_vars()
    harness.wait(lambda: not window._path_var_busy)
    assert synced == [{}]
