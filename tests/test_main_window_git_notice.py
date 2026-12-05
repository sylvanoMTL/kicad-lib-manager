"""The Git line at start (Phase 21 plan 04; D-04, PKG-03).

MainWindow asks off the GUI thread once per start whether Git can do the catalog's work and logs at most one
amber line; no dialog, no delay. `catalog.ops.git_start_line` is replaced by a fake in each test, so no git
process starts; the scan is a fake too.
"""

import threading
from pathlib import Path

import pytest
from collectionfixtures import make_collection

from kicad_lib_manager import main_window
from kicad_lib_manager.catalog import ops as catalog_ops
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import ScanResult
from kicad_lib_manager.widgets.log_panel import LogPanel


@pytest.fixture
def start(qtbot, monkeypatch, tmp_path, make_project):
    """make(line_for=...) builds a window; `make.logged` records (message, level) of every log call."""
    logged: list[tuple[str, str]] = []
    original = LogPanel.log

    def record(self, message, level="info"):
        logged.append((message, level))
        return original(self, message, level)

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    monkeypatch.setattr(LogPanel, "log", record)
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda *args, **kwargs: ScanResult())
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(line_for, *, wait=True):
        monkeypatch.setattr(catalog_ops, "git_start_line", line_for)
        root = make_collection(tmp_path / "lib")
        make_project(tmp_path / "project")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        if wait:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    make.logged = logged
    return make


def _git_lines(logged):
    return [(message, level) for message, level in logged if "Git" in message and "git-scm.com" in message]


def test_missing_git_logs_one_amber_line(qtbot, start, dialogs):
    window = start(lambda root, **kwargs: catalog_ops.GIT_MISSING_AT_START)
    qtbot.waitUntil(lambda: window._git_check is None, timeout=10000)
    assert [(m, lv) for m, lv in start.logged if m == catalog_ops.GIT_MISSING_AT_START] == [
        (catalog_ops.GIT_MISSING_AT_START, "warning")
    ]
    assert dialogs.calls == []


def test_usable_git_logs_nothing(qtbot, start, dialogs):
    window = start(lambda root, **kwargs: None)
    qtbot.waitUntil(lambda: window._git_check is None, timeout=10000)
    assert _git_lines(start.logged) == []
    assert dialogs.calls == []


def test_the_check_never_blocks_the_window(qtbot, start):
    gate = threading.Event()

    def slow(root, **kwargs):
        gate.wait(10)
        return catalog_ops.GIT_MISSING_AT_START

    try:
        window = start(slow, wait=False)
        # The constructor has returned and the check is still asking
        assert window._git_check is not None and window._git_check.is_running()
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)  # the scan ends while the check waits
        assert _git_lines(start.logged) == []
    finally:
        gate.set()
    qtbot.waitUntil(lambda: bool(_git_lines(start.logged)), timeout=10000)
    assert _git_lines(start.logged) == [(catalog_ops.GIT_MISSING_AT_START, "warning")]


def test_an_answer_after_close_is_dropped(qtbot, start):
    gate = threading.Event()

    def slow(root, **kwargs):
        gate.wait(10)
        return catalog_ops.GIT_MISSING_AT_START

    window = start(slow, wait=False)
    window.close()
    gate.set()
    qtbot.wait(300)
    assert _git_lines(start.logged) == []


def test_rescan_does_not_check_again(qtbot, start):
    calls = []

    def counting(root, **kwargs):
        calls.append(Path(root))
        return None

    window = start(counting)
    qtbot.waitUntil(lambda: window._git_check is None, timeout=10000)
    assert len(calls) == 1
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    qtbot.wait(100)
    assert len(calls) == 1
