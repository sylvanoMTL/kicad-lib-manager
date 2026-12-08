"""The --selftest mode and the entry's start order (Phase 21: PKG-04, PKG-02).

`--selftest` starts the real window offscreen on its own scratch collection, scans it and exits 0 or 1
with one result line; it never touches the user's settings, KiCad config or collection. The entry file
runs the Python check first, creates the running-app marker, imports PySide6 and, in a compiled build only,
takes the app folder Nuitka puts on PATH off it again, then dispatches to the selftest or to the normal start.
"""

import os
import re
import runpy
import sys
import tempfile
import types
from pathlib import Path

import pytest

from kicad_lib_manager import _pyversion, running_marker, selftest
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


def test_check_scan_accepts_the_numbers_form():
    assert selftest._check_scan("[10:00:00] Found 1 symbol library, 1 footprint library.\n[10:00:01] Done") == 1


@pytest.mark.parametrize(
    "line", ["Found 1 symbol libraries, 1 footprint libraries.", "Found 2 symbol libraries, 1 footprint library."]
)
def test_check_scan_names_any_other_found_line(line):
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_scan(f"[10:00:00] Started\n[10:00:02] {line}\n")
    assert line in str(caught.value)
    assert "Found 1 symbol library, 1 footprint library." in str(caught.value)


def test_check_scan_says_so_when_there_is_no_found_line():
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_scan("[10:00:00] Started\n[10:00:01] Scanning Found nothing")
    assert "no Found line was logged" in str(caught.value)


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


def test_entry_creates_the_marker_after_require(monkeypatch):
    events = []
    monkeypatch.setattr(running_marker, "create", lambda *a, **k: events.append("marker") or False)
    code = _run_entry(monkeypatch, ["kicad_lib_manager.py"], events)
    assert code == 0
    assert events == ["require", "marker", "startup"]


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
    # start, scan, signature, reuse, icon, guide, git, modules, notices
    assert _count(selftest_env) == 9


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


def test_notices_check_names_a_missing_file(qapp, selftest_env, monkeypatch):
    from kicad_lib_manager import notices

    real = notices.read_notices
    monkeypatch.setattr(
        notices, "read_notices",
        lambda: [(name, None if name == "LGPL-3.0.txt" else text) for name, text in real()],
    )
    assert selftest.run(_argv(selftest_env)) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: notices: LGPL-3.0.txt"), line


def test_compiled_notices_must_come_from_the_notices_folder(tmp_path, monkeypatch):
    from kicad_lib_manager import notices

    # the source tree: LICENSE is the repository file, not a file of the notices folder
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_notices(True)
    assert caught.value.check == "notices"
    assert "LICENSE" in caught.value.detail
    folder = tmp_path / "notices"
    folder.mkdir()
    for name in notices.NOTICE_FILES:
        (folder / name).write_text("text of " + name, encoding="utf-8")
    monkeypatch.setattr(notices, "NOTICES_DIR", folder)
    selftest._check_notices(True)
    selftest._check_notices(False)
    (folder / "GPL-3.0.txt").write_text("   ", encoding="utf-8")
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_notices(False)
    assert caught.value.check == "notices" and "GPL-3.0.txt" in caught.value.detail


def _app_folder(tmp_path):
    app = tmp_path / "app"
    (app / "PySide6").mkdir(parents=True)
    exe = app / "KiCadLibraryManager.exe"
    exe.write_bytes(b"")
    return app, exe


def test_folder_check(tmp_path):
    app, exe = _app_folder(tmp_path)
    sibling = tmp_path / "app2"
    sibling.mkdir()
    (sibling / "other.dll").write_bytes(b"")
    (app / "PySide6" / "QtCore.pyd").write_bytes(b"")
    path = os.pathsep.join(["", str(app / "PySide6"), str(sibling)])
    selftest._check_install_folder(str(exe), app, path)  # a .pyd only, a sibling folder and an empty entry
    (app / "PySide6" / "qt6core.dll").write_bytes(b"")
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_install_folder(str(exe), app, str(app / "PySide6"))
    assert caught.value.check == "folder" and str(app / "PySide6") in caught.value.detail
    (app / "PySide6" / "qt6core.dll").unlink()
    (app / "python314.dll").write_bytes(b"")
    with pytest.raises(selftest.CheckFailed) as caught:  # the app folder itself holds DLLs
        selftest._check_install_folder(str(exe), app, str(app))
    assert caught.value.check == "folder"
    other = tmp_path / "elsewhere"
    other.mkdir()
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_install_folder(str(exe), other, "")
    assert caught.value.check == "folder" and str(other) in caught.value.detail


def test_folder_check_sees_a_short_path_entry(tmp_path, monkeypatch):
    from kicad_lib_manager import procs

    short = "C:\\Apps\\KICADL~1"  # a made-up 8.3 spelling of the app folder
    app, exe = _app_folder(tmp_path)
    (app / "PySide6" / "QtCore.pyd").write_bytes(b"")
    real = procs._long_path

    def long_path(path):
        if path == short or path.startswith(short + "\\"):
            return real(str(app) + path[len(short):].replace("\\", os.sep))
        return real(path)

    monkeypatch.setattr(procs, "_long_path", long_path)
    (app / "python314.dll").write_bytes(b"")
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_install_folder(str(exe), app, os.pathsep.join(["C:\\Windows", short]))
    assert caught.value.check == "folder" and short in caught.value.detail
    # PySide6's own entry stays while it holds no DLL directly, short spelling included
    selftest._check_install_folder(str(exe), app, short + "\\PySide6")
    (app / "PySide6" / "qt6core.dll").write_bytes(b"")
    with pytest.raises(selftest.CheckFailed) as caught:
        selftest._check_install_folder(str(exe), app, short + "\\PySide6")
    assert caught.value.check == "folder" and short + "\\PySide6" in caught.value.detail


def _fake_compiled(tmp_path, monkeypatch, env):
    """Fake a compiled Windows run: build info, __compiled__, an exe in a tmp app folder with the five notice files."""
    from kicad_lib_manager import collection, notices, scan_cache

    names = ("kicad_lib_manager.models",)
    monkeypatch.setitem(sys.modules, "kicad_lib_manager._build_info", types.SimpleNamespace(
        MODULES=names, SCAN_CODE_HASH="ab" * 32))
    monkeypatch.setattr(selftest, "__compiled__", True, raising=False)
    monkeypatch.setattr(scan_cache, "__compiled__", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    app, exe = _app_folder(tmp_path)
    folder = app / "kicad_lib_manager" / "resources" / "notices"
    folder.mkdir(parents=True)
    for name in notices.NOTICE_FILES:
        (folder / name).write_text("text of " + name, encoding="utf-8")
    monkeypatch.setattr(notices, "NOTICES_DIR", folder)
    monkeypatch.setattr(collection, "APP_DIR", app)
    scan_cache._code_signature.cache_clear()
    return app, exe


def test_compiled_windows_run_holds_the_folder_and_marker_checks(qapp, selftest_env, tmp_path, monkeypatch):
    from kicad_lib_manager import scan_cache

    app, exe = _fake_compiled(tmp_path, monkeypatch, selftest_env)
    argv = [str(exe), "--selftest", "--selftest-report", str(selftest_env.report)]
    try:
        monkeypatch.setattr(running_marker, "held", lambda: False)
        assert selftest.run(argv) == 1
        line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
        assert line.startswith("selftest failed: marker: "), line
        scan_cache._code_signature.cache_clear()
        monkeypatch.setattr(running_marker, "held", lambda: True)
        assert selftest.run(argv) == 0
        # start, scan, signature, reuse, icon, guide, git, modules, notices, folder, marker
        assert _count(selftest_env) == 11
        (app / "PySide6" / "qt6core.dll").write_bytes(b"")
        monkeypatch.setenv("PATH", os.pathsep.join([str(app / "PySide6"), os.environ["PATH"]]))
        scan_cache._code_signature.cache_clear()
        assert selftest.run(argv) == 1
        line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
        assert line.startswith("selftest failed: folder: "), line
    finally:
        scan_cache._code_signature.cache_clear()


def test_sys_frozen_alone_does_not_switch_the_selftest(qapp, selftest_env, monkeypatch):
    # PyInstaller's marker is no detection any more: the module names come from the files, no marker or folder check
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(running_marker, "held", lambda: False)
    assert selftest.run(_argv(selftest_env)) == 0
    assert _count(selftest_env) == 9


def test_a_missing_guide_picture_is_reported(qapp, selftest_env, monkeypatch, tmp_path):
    from kicad_lib_manager.widgets import pic_browser

    empty = tmp_path / "no_pictures"
    empty.mkdir()
    monkeypatch.setattr(pic_browser, "GUIDE_DIR", empty)
    assert selftest.run(_argv(selftest_env)) == 1
    line = selftest_env.report.read_text(encoding="utf-8").splitlines()[0]
    assert line.startswith("selftest failed: guide: the picture "), line
    assert "is missing from" in line, line
