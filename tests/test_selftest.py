"""The --selftest mode and the entry's start order (Phase 21: PKG-04, PKG-02).

`--selftest` starts the real window offscreen on its own scratch collection, scans it and exits 0 or 1
with one result line; it never touches the user's settings, KiCad config or collection. The entry file
runs the Python check first, then keeps the bundle folders off PATH and creates the running-app marker,
then dispatches to the selftest or to the normal start.
"""

import re
import runpy
import sys
import tempfile
import types
from pathlib import Path

import pytest

from kicad_lib_manager import _pyversion, procs, running_marker, selftest
from kicad_lib_manager.widgets.log_panel import LogPanel

REPO_ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = REPO_ROOT / "kicad_lib_manager.py"


@pytest.fixture
def selftest_env(tmp_path, monkeypatch):
    """Offscreen Qt and a temp folder the selftest's work folder is made in; returns the report file."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    work_parent = tmp_path / "temp"
    work_parent.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(work_parent))
    return types.SimpleNamespace(report=tmp_path / "report.txt", work_parent=work_parent)


def _argv(env):
    return ["kicad_lib_manager.py", "--selftest", "--selftest-report", str(env.report)]


def test_selftest_passes_from_source(qapp, selftest_env):
    assert selftest.run(_argv(selftest_env)) == 0
    lines = selftest_env.report.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert re.fullmatch(r"selftest passed: \d+ checks", lines[0]), lines
    assert [p.name for p in selftest_env.work_parent.iterdir() if p.name.startswith("kicad-libmgr-selftest-")] == []


def test_selftest_touches_no_user_folder(qapp, selftest_env):
    import os

    appdata, local, kicad = (Path(os.environ[name]) for name in ("APPDATA", "LOCALAPPDATA", "KICAD_CONFIG_HOME"))
    assert selftest.run(_argv(selftest_env)) == 0
    for folder in (appdata, local):
        assert not (folder / "KiCadExtLibManager").exists()
    assert list(kicad.iterdir()) == []


def test_selftest_failure_is_one_line_and_exit_one(qapp, selftest_env, monkeypatch):
    def write_nothing(folder):
        (folder / "Custom" / "Symbols").mkdir(parents=True)
        (folder / "Custom" / "Footprints").mkdir(parents=True)

    monkeypatch.setattr(selftest, "_write_collection", write_nothing)
    assert selftest.run(_argv(selftest_env)) == 1
    lines = selftest_env.report.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("selftest failed: scan: "), lines
    assert [p.name for p in selftest_env.work_parent.iterdir() if p.name.startswith("kicad-libmgr-selftest-")] == []


def _run_entry(monkeypatch, argv, events):
    """Run the entry file as __main__ with recorders for require and stub selftest and startup modules."""
    monkeypatch.setattr(_pyversion, "require", lambda *a, **k: events.append("require"))

    selftest_stub = types.ModuleType("kicad_lib_manager.selftest")

    def run_stub(argv):
        events.append("selftest")
        return 0

    selftest_stub.run = run_stub
    monkeypatch.setitem(sys.modules, "kicad_lib_manager.selftest", selftest_stub)

    startup_stub = types.ModuleType("kicad_lib_manager.startup")

    def getattr_(name):
        # the import machinery probes names such as __path__: only `run` is answered
        if name != "run":
            raise AttributeError(name)
        events.append("startup")
        return lambda argv: 0

    startup_stub.__getattr__ = getattr_
    monkeypatch.setitem(sys.modules, "kicad_lib_manager.startup", startup_stub)
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as caught:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    return caught.value.code


def test_entry_dispatches_the_selftest(monkeypatch):
    events = []
    assert _run_entry(monkeypatch, ["kicad_lib_manager.py", "--selftest"], events) == 0
    assert events == ["require", "selftest"]


def test_entry_without_selftest_starts_the_app(monkeypatch):
    events = []
    assert _run_entry(monkeypatch, ["kicad_lib_manager.py"], events) == 0
    assert events == ["require", "startup"]
    assert "selftest" not in events


def test_log_panel_plain_text(qtbot):
    panel = LogPanel()
    qtbot.addWidget(panel)
    panel.log("a")
    panel.log("b", "warning")
    lines = panel.plain_text().splitlines()
    assert len(lines) == 2
    assert lines[0].endswith("a") and lines[1].endswith("b")


def test_entry_strips_path_and_creates_the_marker_after_require(monkeypatch):
    events = []
    monkeypatch.setattr(procs, "strip_bundle_from_path", lambda *a, **k: events.append("strip") or [])
    monkeypatch.setattr(running_marker, "create", lambda *a, **k: events.append("marker") or False)
    code = _run_entry(monkeypatch, ["kicad_lib_manager.py"], events)
    assert code == 0
    assert events == ["require", "strip", "marker", "startup"]


# ── the saved scan across passes and runs (Phase 21 plan 03) ─────────

def _count(env) -> int:
    line = env.report.read_text(encoding="utf-8").splitlines()[0]
    return int(re.fullmatch(r"selftest passed: (\d+) checks", line).group(1))


def test_second_pass_reuses_the_saved_scan(qapp, selftest_env):
    assert selftest.run(_argv(selftest_env)) == 0
    assert _count(selftest_env) >= 4


def test_selftest_dir_is_kept_and_reused(qapp, selftest_env, tmp_path):
    work = tmp_path / "work"
    argv = _argv(selftest_env) + [selftest.DIR_OPTION, str(work)]
    assert selftest.run(argv) == 0
    kept = sorted(p for p in (work / "collection").rglob("*") if p.is_file())
    assert kept
    before = {p: p.stat().st_mtime_ns for p in kept}
    assert selftest.run(argv + [selftest.EXPECT_REUSE]) == 0
    assert work.is_dir()
    assert {p: p.stat().st_mtime_ns for p in kept} == before


def test_expect_reuse_fails_on_a_new_folder(qapp, selftest_env, tmp_path):
    argv = _argv(selftest_env) + [selftest.DIR_OPTION, str(tmp_path / "fresh"), selftest.EXPECT_REUSE]
    assert selftest.run(argv) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: reuse: "), line
    assert line.startswith("selftest failed: reuse: No saved scan"), line


# ── the rest of the checks (Phase 21 plan 03) ────────────────────────

def test_full_selftest_passes_from_source(qapp, selftest_env):
    assert selftest.run(_argv(selftest_env)) == 0
    # start, scan, signature, reuse, icon, guide, git, modules
    assert _count(selftest_env) == 8


def test_icon_failure_is_reported(qapp, selftest_env, monkeypatch):
    from kicad_lib_manager import app_icon

    monkeypatch.setattr(app_icon, "load_app_icon", lambda: None)
    assert selftest.run(_argv(selftest_env)) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: icon: "), line


def test_missing_git_fails_unless_expected(qapp, selftest_env, monkeypatch):
    import shutil

    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None)
    assert selftest.run(_argv(selftest_env)) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: git: "), line
    assert selftest.run(_argv(selftest_env) + [selftest.EXPECT_NO_GIT]) == 0


def test_found_git_fails_when_none_is_expected(qapp, selftest_env):
    assert selftest.run(_argv(selftest_env) + [selftest.EXPECT_NO_GIT]) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: git: Git was found although"), line


def test_module_check_names_the_module_that_fails():
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_modules(["kicad_lib_manager.models", "kicad_lib_manager.no_such_module"])
    assert caught.value.check == "modules"
    assert "kicad_lib_manager.no_such_module" in caught.value.detail
    assert "1 modules do not import" in caught.value.detail


def test_module_names_from_source_cover_the_package():
    names = selftest._module_names(frozen=False)
    assert {"kicad_lib_manager.selftest", "kicad_lib_manager.main_window", "kicad_lib_manager.catalog.ops"} <= set(names)
    assert not any(name.endswith("__init__") for name in names)
    assert "kicad_lib_manager.catalog" in names and "kicad_lib_manager.widgets" in names
    assert not any(name.endswith("_build_info") for name in names)


def test_module_names_when_frozen_come_from_build_info(monkeypatch):
    fake = types.SimpleNamespace(MODULES=("kicad_lib_manager.models",))
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", fake)
    assert selftest._module_names(frozen=True) == ("kicad_lib_manager.models",)
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", None)
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._module_names(frozen=True)
    assert caught.value.check == "modules"
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", types.SimpleNamespace())
    with pytest.raises(selftest.CheckFailed):
        selftest._module_names(frozen=True)


def test_short_guide_is_reported(qapp, selftest_env, monkeypatch):
    monkeypatch.setattr(selftest, "GUIDE_MIN_CHARS", 10**9)
    assert selftest.run(_argv(selftest_env)) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: guide: "), line


def test_frozen_windows_run_holds_the_marker_check(qapp, selftest_env, monkeypatch):
    # The frozen branch of the run: modules come from the build info and the marker must be held
    names = ("kicad_lib_manager.models",)
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", types.SimpleNamespace(
        MODULES=names, SCAN_CODE_HASH="ab" * 32))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    from kicad_lib_manager import scan_cache

    scan_cache._code_signature.cache_clear()
    try:
        monkeypatch.setattr(running_marker, "held", lambda: False)
        assert selftest.run(_argv(selftest_env)) == 1
        line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
        assert line.startswith("selftest failed: marker: "), line
        scan_cache._code_signature.cache_clear()
        monkeypatch.setattr(running_marker, "held", lambda: True)
        assert selftest.run(_argv(selftest_env)) == 0
        assert _count(selftest_env) == 9
    finally:
        scan_cache._code_signature.cache_clear()
