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
    monkeypatch.setattr(main_window, "scan_all", lambda *args, **kwargs: ScanResult())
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
