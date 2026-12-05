"""The release notice at start (Phase 21 plan 05; D-03, PKG-06).

MainWindow asks GitHub once per start, off the GUI thread, for the latest release; a strictly newer stable
release gives one info line and a visible Help item that opens its page in the browser. Anything else gives
nothing at all. Every opener here is a fake, so no test reaches the network; the scan is a fake too.
"""

import json
import threading

import pytest
from collectionfixtures import make_collection
from PySide6.QtGui import QDesktopServices

from kicad_lib_manager import main_window, release_check
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import ScanResult
from kicad_lib_manager.widgets.log_panel import LogPanel

LINE = "KiCad Library Manager 3.1.0 is available on GitHub. Help > Download Version 3.1.0... opens its page."
PAGE = "https://github.com/sylvanoMTL/kicad-lib-manager/releases/tag/v3.1.0"


def answer(tag: str, **fields) -> bytes:
    """The body of a release answer; html_url points at another host on purpose (it must never be used)."""
    body = {"tag_name": tag, "draft": False, "prerelease": False, "html_url": "https://example.invalid/phish"}
    body.update(fields)
    return json.dumps(body).encode("utf-8")


@pytest.fixture
def start(qtbot, monkeypatch, tmp_path, make_project):
    """make(opener, wait=True) builds a window while the release lookup uses `opener`; make.logged and make.opened record."""
    logged: list[tuple[str, str]] = []
    opened: list[str] = []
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
    monkeypatch.setattr(main_window, "__version__", "3.0.0")
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString()) or True))

    def make(opener=None, *, wait=True):
        if opener is not None:
            monkeypatch.setattr(release_check, "_default_opener", opener)
        root = make_collection(tmp_path / "lib")
        make_project(tmp_path / "project")
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        if wait:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    make.logged = logged
    make.opened = opened
    return make


def _release_lines(logged):
    return [(message, level) for message, level in logged if "available on GitHub" in message]


def test_newer_release_shows_the_line_and_the_item(qtbot, start, dialogs):
    window = start(lambda request, timeout: (200, answer("v3.1.0")))
    qtbot.waitUntil(lambda: window._release_check is None, timeout=10000)
    assert _release_lines(start.logged) == [(LINE, "info")]
    action = window._act_download_version
    assert action.isVisible()
    assert action.text() == "Download &Version 3.1.0..."
    action.trigger()
    assert start.opened == [PAGE]
    assert dialogs.calls == []


@pytest.mark.parametrize("tag", ["v3.0.0", "v2.9.9"])
def test_same_or_older_release_shows_nothing(qtbot, start, dialogs, tag):
    window = start(lambda request, timeout: (200, answer(tag)))
    qtbot.waitUntil(lambda: window._release_check is None, timeout=10000)
    assert _release_lines(start.logged) == []
    assert not window._act_download_version.isVisible()
    window._act_download_version.trigger()
    assert start.opened == []
    assert dialogs.calls == []


def test_offline_shows_nothing(qtbot, start, dialogs):
    window = start()  # the conftest guard alone: no network
    qtbot.waitUntil(lambda: window._release_check is None, timeout=10000)
    assert _release_lines(start.logged) == []
    assert not window._act_download_version.isVisible()
    assert dialogs.calls == []


def test_the_check_never_blocks_the_window(qtbot, start):
    gate = threading.Event()

    def slow(request, timeout):
        gate.wait(10)
        return 200, answer("v3.1.0")

    try:
        window = start(slow, wait=False)
        # The constructor has returned and the lookup is still asking
        assert window._release_check is not None and window._release_check.is_running()
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)  # the scan ends while the lookup waits
        assert _release_lines(start.logged) == []
    finally:
        gate.set()
    qtbot.waitUntil(lambda: bool(_release_lines(start.logged)), timeout=10000)
    assert _release_lines(start.logged) == [(LINE, "info")]


def test_an_answer_after_close_is_dropped(qtbot, start):
    gate = threading.Event()

    def slow(request, timeout):
        gate.wait(10)
        return 200, answer("v3.1.0")

    window = start(slow, wait=False)
    window.close()
    gate.set()
    qtbot.wait(300)
    assert _release_lines(start.logged) == []
    assert not window._act_download_version.isVisible()
