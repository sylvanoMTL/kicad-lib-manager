"""Settings > KiCad Path Variables... on demand: the Already-right variant, the question, the refusals.

Offscreen MainWindow tests (Phase 19). The window works on a tmp collection that is also its KiCad project and
reads and writes a tmp KiCad tree only: the scan, the KiCad process check and the dialog are replaced before
the window exists (the dialog through tests/path_var_seam.py), so nothing touches the owner's machine.
"""

import json
import threading

import path_var_seam
import pytest
from collectionfixtures import make_collection
from PySide6.QtWidgets import QMessageBox, QWidget

from kicad_lib_manager import library_scanner, main_window
from kicad_lib_manager.catalog import manifest
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.models import Issue, ScanResult, Severity
from kicad_lib_manager.widgets.path_vars_dialog import ALREADY_RIGHT, QUESTION

TITLE = "KiCad Path Variables"
ALREADY_RIGHT_LINE = "KiCad already uses these folders."
CHECKING = "Checking whether KiCad is open..."
DECLINED = "KiCad path variables left unchanged (change declined)"


@pytest.fixture
def make_path_window(qtbot, monkeypatch, tmp_path, make_project):
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()

    def fake_sync(repo_root, **kwargs):
        kwargs.setdefault("running", lambda: [])
        return library_scanner.sync_kicad_path_vars(
            repo_root, **kwargs, config_base=config_base, backup_root=tmp_path / "backups"
        )

    def fake_running():
        make.checks += 1
        if make.gate is not None:
            make.gate.wait(10)
        return list(make.running)

    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda *args, **kwargs: make.scan())
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", fake_sync)
    monkeypatch.setattr(main_window, "kicad_running", fake_running)
    path_var_seam.install(monkeypatch, calls := [], lambda: make.answer)

    def make(root=None):
        if root is None:
            root = make_collection(tmp_path / "lib")
        make_project(root)  # the library folder is also the KiCad project
        window = main_window.MainWindow(root)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    make.calls = calls
    make.scan = ScanResult  # builds the scan result of every scan
    make.answer = QMessageBox.StandardButton.No
    make.running = []  # the KiCad programs the open check finds
    make.checks = 0  # how many times the open check ran
    make.gate = None  # the open check waits on this event while it is set
    make.config_base = config_base
    make.tmp_path = tmp_path
    return make


def posix(path) -> str:
    return str(path).replace("\\", "/")


def write_common(config_base, values, version="10.0"):
    """A KiCad settings file holding exactly these path variables (null when none)."""
    folder = config_base / version
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "kicad_common.json"
    path.write_text(json.dumps({"environment": {"vars": values or None}}, indent=2) + "\n", encoding="utf-8")
    return path


def write_catalog(root, id="WurthElektronik", **catalog_vars):
    """catalog.json with one library whose KiCad path variables are catalog_vars (variable -> folder in the clone)."""
    entry = CatalogEntry(
        id=id, url=f"https://github.com/acme/{id.lower()}.git", branch="main", commit="a" * 40,
        vars=dict(catalog_vars), licence_spdx="MIT", added_on="2026-11-20",
    )
    assert manifest.save(root, Manifest((entry,))) is None


def wanted(root) -> dict[str, str]:
    """What the window would set for the collection and its catalog library (WE_3DMODEL_DIR)."""
    base = posix(root)
    return {
        "KICAD_LIB_GITHUB": base,
        "CUSTOM_3DMODEL_DIR": f"{base}/Custom/3DModels",
        "WE_3DMODEL_DIR": f"{base}/ThirdParty/WurthElektronik/3DModels",
    }


def matching_window(make):
    """A window whose KiCad settings already hold every wanted variable, and the settings file."""
    window = make()
    write_catalog(window._root, WE_3DMODEL_DIR="3DModels")
    path = write_common(make.config_base, wanted(window._root))
    return window, path


def log_lines(window) -> list[str]:
    """The text of every log line, oldest first, without its time stamp."""
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def settle(qtbot, window):
    qtbot.waitUntil(lambda: not window._path_var_busy, timeout=30000)


def test_menu_item_shows_already_right_when_kicad_matches(qtbot, make_path_window, dialogs):
    window, path = matching_window(make_path_window)
    before = path.read_bytes()

    window._act_path_vars.trigger()
    settle(qtbot, window)

    (call,) = make_path_window.calls
    assert call.variant == ALREADY_RIGHT
    assert call.title == TITLE
    assert call.parent is window
    expected = wanted(window._root)
    assert call.rows == [(name, value, value) for name, value in expected.items()]
    assert ALREADY_RIGHT_LINE in call.text
    assert f"KiCad settings file: {path}" in call.text
    assert make_path_window.checks == 0  # no KiCad process check
    assert path.read_bytes() == before
    assert not (make_path_window.tmp_path / "backups").exists()
    assert window._path_var_busy is False
    assert dialogs.calls == []
    assert ALREADY_RIGHT_LINE in log_lines(window)


def test_menu_item_asks_when_a_row_differs(qtbot, make_path_window, dialogs):
    window = make_path_window()
    write_catalog(window._root, WE_3DMODEL_DIR="3DModels")
    values = wanted(window._root)
    del values["CUSTOM_3DMODEL_DIR"]
    path = write_common(make_path_window.config_base, values)
    before = path.read_bytes()
    make_path_window.gate = threading.Event()

    window._act_path_vars.trigger()

    # While KiCad is checked the status bar says so and the library-folder items wait
    assert window.statusBar().currentMessage() == CHECKING
    assert not window._act_path_vars.isEnabled()
    assert not window._act_choose_folder.isEnabled()

    make_path_window.gate.set()
    settle(qtbot, window)

    (call,) = make_path_window.calls
    assert call.variant == QUESTION
    assert call.title == "Change KiCad path variables?"
    assert [row[:2] for row in call.rows] == [("CUSTOM_3DMODEL_DIR", "not set")]
    assert window.statusBar().currentMessage() == ""
    assert window._act_path_vars.isEnabled() and window._act_choose_folder.isEnabled()
    assert path.read_bytes() == before
    assert DECLINED in log_lines(window)
    assert dialogs.calls == []

    # Yes writes the variable
    make_path_window.answer = QMessageBox.StandardButton.Yes
    window._act_path_vars.trigger()
    settle(qtbot, window)
    assert len(make_path_window.calls) == 2
    written = json.loads(path.read_text(encoding="utf-8"))["environment"]["vars"]
    assert written["CUSTOM_3DMODEL_DIR"] == wanted(window._root)["CUSTOM_3DMODEL_DIR"]
    assert any(line.startswith("Updated ") and line.endswith("(restart KiCad to apply)")
               for line in log_lines(window))


def test_the_check_line_gives_the_status_bar_back(qtbot, make_path_window):
    window = make_path_window()
    write_common(make_path_window.config_base, {})
    window.statusBar().showMessage("Installed part X into Atomic_Y")
    make_path_window.gate = threading.Event()

    window._act_path_vars.trigger()
    assert window.statusBar().currentMessage() == CHECKING
    make_path_window.gate.set()
    settle(qtbot, window)

    assert window.statusBar().currentMessage() == "Installed part X into Atomic_Y"


def test_the_given_back_status_message_is_timed_not_permanent(qtbot, make_path_window, monkeypatch):
    # IN-01: a timed message (Installed X into Y, 5 s) must not turn permanent after the check line replaced it
    monkeypatch.setattr(main_window, "_STATUS_GIVEBACK_MS", 50)
    window = make_path_window()
    write_common(make_path_window.config_base, {})
    window.statusBar().showMessage("Installed part X into Atomic_Y", 5000)
    make_path_window.gate = threading.Event()

    window._act_path_vars.trigger()
    assert window.statusBar().currentMessage() == CHECKING
    make_path_window.gate.set()
    settle(qtbot, window)
    assert window.statusBar().currentMessage() == "Installed part X into Atomic_Y"

    qtbot.waitUntil(lambda: window.statusBar().currentMessage() == "", timeout=5000)


def test_catalog_button_shows_already_right_over_its_window(qtbot, make_path_window, dialogs):
    window, _ = matching_window(make_path_window)
    stand_in = QWidget()
    qtbot.addWidget(stand_in)

    # exactly the call the catalog window's Set Path Variables... button makes
    window._sync_path_vars(origin=stand_in, requested=True)
    settle(qtbot, window)

    (call,) = make_path_window.calls
    assert call.variant == ALREADY_RIGHT
    assert call.parent is stand_in
    assert make_path_window.checks == 0
    assert dialogs.calls == []


def test_automatic_offers_never_show_already_right(qtbot, make_path_window, dialogs):
    window, path = matching_window(make_path_window)
    before = path.read_bytes()

    window._sync_path_vars()
    settle(qtbot, window)

    assert make_path_window.calls == []
    assert dialogs.calls == []
    assert make_path_window.checks == 1  # an automatic offer does check KiCad
    assert path.read_bytes() == before
    assert ALREADY_RIGHT_LINE not in log_lines(window)


def test_already_right_step_ends_when_its_dialog_raises(qtbot, make_path_window, monkeypatch):
    window, _ = matching_window(make_path_window)

    def boom(self, dialog):
        raise RuntimeError("the dialog could not open")

    monkeypatch.setattr(main_window.MainWindow, "_exec_path_var_dialog", boom)
    window._catalog_finish_after_vars = True
    with qtbot.capture_exceptions() as caught:
        window._act_path_vars.trigger()

    assert window._path_var_busy is False
    assert window._path_var_origin is None
    assert window._catalog_finish_after_vars is False
    assert [type(error[1]) for error in caught] == [RuntimeError]


# ── the refusals: the dialog says what the log says (D-10, Error variant) ──────────────────────────────────


def _no_folder(make, window):
    """KiCad's settings folder does not exist."""


def _no_file(make, window):
    (make.config_base / "10.0").mkdir()


def _bad_json(make, window):
    folder = make.config_base / "10.0"
    folder.mkdir()
    (folder / "kicad_common.json").write_text("{ not json", encoding="utf-8")


def _bad_shape(make, window):
    folder = make.config_base / "10.0"
    folder.mkdir()
    (folder / "kicad_common.json").write_text(json.dumps({"environment": 3}), encoding="utf-8")


def _worktree(make, window):
    write_common(make.config_base, {})  # KiCad's variables are unset, so a row would change
    (window._root / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")


def _read_failed(make, window):
    write_common(make.config_base, {})


def _bad_encoding(make, window):
    folder = make.config_base / "10.0"
    folder.mkdir()
    (folder / "kicad_common.json").write_bytes(b'{"environment": "\xc3\x28"}')


# (id, set-up, level, the start of the sentence)
REFUSALS = [
    ("config.dir_not_found", _no_folder, "warning", "KiCad's settings were not found, so"),
    ("config.not_found", _no_file, "warning", "KiCad's settings file was not found, so"),
    ("config.bad_json", _bad_json, "error", "KiCad's settings file cannot be read (it may be damaged near line"),
    ("config.bad_shape", _bad_shape, "error", "KiCad's settings file"),
    ("config.worktree_refused", _worktree, "warning", "This library folder ("),
    ("fs.read_failed", _read_failed, "error", "KiCad's settings file could not be read, so"),
    ("fs.bad_encoding", _bad_encoding, "error", "KiCad's settings file is not plain text"),
]


@pytest.mark.parametrize("origin_kind", ["menu", "catalog"])
@pytest.mark.parametrize("code, prepare, level, start", REFUSALS, ids=[case[0] for case in REFUSALS])
def test_each_refusal_dialog_repeats_its_log_line(
    qtbot, make_path_window, dialogs, monkeypatch, code, prepare, level, start, origin_kind
):
    window = make_path_window()
    prepare(make_path_window, window)
    if code == "fs.read_failed":
        real = library_scanner.fsutil.read_source

        def read_source(path):
            if path.name == "kicad_common.json":
                return Issue(Severity.ERROR, "fs.read_failed", "Could not read kicad_common.json: Permission denied")
            return real(path)

        monkeypatch.setattr(library_scanner.fsutil, "read_source", read_source)
    stand_in = QWidget()
    qtbot.addWidget(stand_in)

    if origin_kind == "menu":
        origin = window
        window._act_path_vars.trigger()
    else:
        origin = stand_in
        window._sync_path_vars(origin=stand_in, requested=True)  # the call the catalog's button makes
    settle(qtbot, window)

    (call,) = dialogs.calls
    assert call.title == TITLE
    assert call.parent is origin
    assert len(call.lines) == 1
    (sentence,) = call.lines
    assert sentence.startswith(start)
    assert sentence in log_lines(window)  # character for character
    assert call.level == level
    assert call.done is False
    assert make_path_window.calls == []  # no path-variables dialog opens


def test_every_caller_reaches_the_same_dialog(qtbot, make_path_window, dialogs):
    from kicad_lib_manager.collection import Source
    from kicad_lib_manager.models import FootprintLibrary, SymbolLibrary

    def ticked_scan():
        return ScanResult(
            symbol_libs=[SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=True)],
            footprint_libs=[FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom", selected=True)],
        )

    def tick_by_hand(window):
        # The start and a switch read the ticks back from the project's lists (D-07): tick as the owner would
        result = window._scan_result
        for lib in (*result.symbol_libs, *result.footprint_libs):
            lib.selected = True
        window._populate_tree(result)

    make = make_path_window
    make.scan = ticked_scan
    window = make()
    write_common(make.config_base, {})  # KiCad's variables unset: every step has rows to change
    stand_in = QWidget()
    qtbot.addWidget(stand_in)
    other = make_collection(make.tmp_path / "other")

    # 1. the folder-switch offer
    window._request_switch(other, Source.CHOSEN)
    qtbot.waitUntil(lambda: window._root == other, timeout=30000)
    qtbot.waitUntil(lambda: len(make.calls) == 1, timeout=30000)
    settle(qtbot, window)
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    # 2. Generate Tables, with the project picked and one library ticked
    tick_by_hand(window)
    window._on_generate()
    qtbot.waitUntil(lambda: len(make.calls) == 2, timeout=30000)
    settle(qtbot, window)
    # 3. the catalog's button
    window._sync_path_vars(origin=stand_in, requested=True)
    settle(qtbot, window)
    # 4. the menu item
    window._act_path_vars.trigger()
    settle(qtbot, window)

    assert [(call.variant, call.title) for call in make.calls] == [(QUESTION, "Change KiCad path variables?")] * 4
    assert [call.parent for call in make.calls] == [window, window, stand_in, window]
    assert dialogs.calls == []


def test_automatic_offer_that_cannot_ask_stays_in_the_log(qtbot, make_path_window, dialogs):
    window = make_path_window()  # no KiCad settings folder at all

    window._sync_path_vars()
    settle(qtbot, window)

    sentences = [line for line in log_lines(window) if line.startswith("KiCad's settings were not found, so")]
    assert len(sentences) == 1
    assert dialogs.calls == []
    assert make_path_window.calls == []
