"""procs.run_process: the one child-process starter (Phase 15, ROOT-06 note).

Pure tests use a recording runner and start no process. An AST rule holds that no other module
under kicad_lib_manager/ starts a process on its own.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

from kicad_lib_manager import procs
from kicad_lib_manager.procs import run_process

PACKAGE = Path(procs.__file__).resolve().parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_STARTERS = {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
_OS_STARTERS = ("system", "popen", "startfile", "spawn", "exec")


def _recorder():
    calls = []

    def runner(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    return runner, calls


def test_run_process_sets_the_window_flag():
    runner, calls = _recorder()
    run_process(("tool", "--x"), runner=runner)
    ((argv, kwargs),) = calls
    assert argv == ["tool", "--x"] and isinstance(argv, list)
    assert kwargs["creationflags"] == NO_WINDOW
    assert kwargs["capture_output"] is True
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert "shell" not in kwargs


def test_run_process_keeps_input():
    runner, calls = _recorder()
    run_process(["tool"], runner=runner, input=b"x")
    ((_, kwargs),) = calls
    assert kwargs["input"] == b"x"
    assert "stdin" not in kwargs


def test_run_process_keeps_caller_options():
    runner, calls = _recorder()
    run_process(["tool"], runner=runner, capture_output=False, text=True, timeout=3, env={"A": "1"}, creationflags=0x8)
    ((_, kwargs),) = calls
    assert kwargs["capture_output"] is False
    assert kwargs["text"] is True and kwargs["timeout"] == 3 and kwargs["env"] == {"A": "1"}
    assert kwargs["creationflags"] == 0x8 | NO_WINDOW


def test_run_process_looks_up_subprocess_run_at_call_time(monkeypatch):
    seen = []

    def patched(argv, **kwargs):
        seen.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", patched)
    run_process(["tool"])
    assert len(seen) == 1 and seen[0][0] == ["tool"]


def test_run_process_passes_exceptions_through():
    def timing_out(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    def failing(argv, **kwargs):
        raise OSError("no such file")

    for runner, expected in ((timing_out, subprocess.TimeoutExpired), (failing, OSError)):
        try:
            run_process(["tool"], runner=runner)
        except expected:
            pass
        else:  # pragma: no cover
            raise AssertionError("the exception was swallowed")


def _starter_references(tree: ast.AST) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "subprocess" and node.attr in _STARTERS:
                found.append(f"subprocess.{node.attr}")
            if node.value.id == "os" and node.attr.startswith(_OS_STARTERS):
                found.append(f"os.{node.attr}")
        elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            found.extend(f"from subprocess import {a.name}" for a in node.names if a.name in _STARTERS)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            found.extend(f"from os import {a.name}" for a in node.names if a.name.startswith(_OS_STARTERS))
    return found


def test_only_procs_starts_processes():
    offenders = {}
    scanned = 0
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name == "procs.py" and path.parent == PACKAGE:
            continue
        scanned += 1
        found = _starter_references(ast.parse(path.read_text(encoding="utf-8")))
        if found:
            offenders[path.relative_to(PACKAGE).as_posix()] = found
    assert scanned > 10
    assert not offenders, f"only procs.py may start a process: {offenders}"


# -- the app folder stays off the children's PATH (quick 261206-if5) --

# A made-up 8.3 spelling of the app folder; the seam below maps it onto the real tmp folder
SHORT = "C:\\Apps\\KICADL~1"
CASE_FOLDS = os.path.normcase("A") == "a"


def _app_folder(tmp_path):
    app = tmp_path / "KiCad Library Manager"
    (app / "PySide6").mkdir(parents=True)
    (app / "python314.dll").write_bytes(b"")
    (app / "PySide6" / "QtCore.pyd").write_bytes(b"")
    return app


def _short_names(monkeypatch, app):
    """Make procs read SHORT (and anything under it) as the app folder, the way a volume with 8.3 names would."""
    real = procs._long_path

    def long_path(path):
        if path == SHORT or path.startswith(SHORT + "\\"):
            return real(str(app) + path[len(SHORT):].replace("\\", os.sep))
        return real(path)

    monkeypatch.setattr(procs, "_long_path", long_path)


def _path(*entries):
    return os.pathsep.join(str(entry) for entry in entries)


def _spellings(app):
    return {
        "long": str(app),
        "short": SHORT,
        "trailing": str(app) + os.sep,
        "short-trailing": SHORT + "\\",
        "upper": str(app).upper(),
        "relative": app.name,
    }


@pytest.mark.parametrize("spelling", ["long", "short", "trailing", "short-trailing", "upper", "relative"])
def test_strip_removes_the_app_folder_in_every_spelling(tmp_path, monkeypatch, spelling):
    app = _app_folder(tmp_path)
    other = tmp_path / "tools"
    other.mkdir()
    _short_names(monkeypatch, app)
    monkeypatch.chdir(tmp_path)
    entry = _spellings(app)[spelling]
    env = {"PATH": _path(other, entry, "C:\\Windows")}
    removed = procs.drop_app_dir_from_path(app, env, compiled=True)
    if spelling == "upper" and not CASE_FOLDS:
        assert removed == [] and env["PATH"] == _path(other, entry, "C:\\Windows")
    else:
        assert removed == [entry]
        assert env["PATH"] == _path(other, "C:\\Windows")


def test_strip_keeps_everything_else_in_its_order(tmp_path, monkeypatch):
    app = _app_folder(tmp_path)
    sibling = tmp_path / "KiCad Library Manager2"
    sibling.mkdir()
    (sibling / "other.dll").write_bytes(b"")
    unrelated = tmp_path / "tools"
    unrelated.mkdir()
    _short_names(monkeypatch, app)
    pyside = app / "PySide6"
    env = {"PATH": _path(unrelated, pyside, "", SHORT, sibling, "C:\\Windows", app)}
    removed = procs.drop_app_dir_from_path(app, env, compiled=True)
    assert removed == [SHORT, str(app)]
    assert env["PATH"] == _path(unrelated, pyside, "", sibling, "C:\\Windows")


def test_strip_removes_a_duplicate_entry_twice(tmp_path):
    app = _app_folder(tmp_path)
    env = {"PATH": _path(app, "C:\\Windows", app)}
    assert procs.drop_app_dir_from_path(app, env, compiled=True) == [str(app), str(app)]
    assert env["PATH"] == "C:\\Windows"


def test_a_folder_of_the_app_goes_only_while_it_holds_a_dll(tmp_path, monkeypatch):
    app = _app_folder(tmp_path)
    _short_names(monkeypatch, app)
    pyside = app / "PySide6"
    platforms = pyside / "qt-plugins" / "platforms"
    platforms.mkdir(parents=True)
    (platforms / "qwindows.dll").write_bytes(b"")
    # a .pyd directly in it and a DLL only in a subfolder: PySide6's own entry stays
    env = {"PATH": _path(pyside, SHORT + "\\PySide6", "C:\\Windows")}
    assert procs.drop_app_dir_from_path(app, env, compiled=True) == []
    assert env["PATH"] == _path(pyside, SHORT + "\\PySide6", "C:\\Windows")
    (pyside / "qt6core.dll").write_bytes(b"")
    removed = procs.drop_app_dir_from_path(app, env, compiled=True)
    assert removed == [str(pyside), SHORT + "\\PySide6"]
    assert env["PATH"] == "C:\\Windows"


class _Watched(dict):
    """An environment that records every access to PATH."""

    def __init__(self, *args):
        super().__init__(*args)
        self.touched = []

    def __getitem__(self, key):
        self.touched.append(("get", key))
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.touched.append(("get", key))
        return super().get(key, default)

    def __setitem__(self, key, value):
        self.touched.append(("set", key))
        super().__setitem__(key, value)


def test_a_source_run_changes_nothing(tmp_path):
    app = _app_folder(tmp_path)
    text = _path(app, "C:\\Windows", app / "PySide6")
    assert "__compiled__" not in vars(procs)
    for compiled in (False, None):
        env = _Watched({"PATH": text})
        assert procs.drop_app_dir_from_path(app, env, compiled=compiled) == []
        assert dict(env) == {"PATH": text}
        assert env.touched == []


def test_compiled_none_follows_the_compiled_global_of_procs(tmp_path, monkeypatch):
    app = _app_folder(tmp_path)
    monkeypatch.setattr(procs, "__compiled__", True, raising=False)
    env = {"PATH": _path(app, "C:\\Windows")}
    assert procs.drop_app_dir_from_path(app, env) == [str(app)]
    assert env["PATH"] == "C:\\Windows"


def test_strip_uses_the_real_environment_looked_up_at_call_time(tmp_path, monkeypatch):
    app = _app_folder(tmp_path)
    monkeypatch.setenv("PATH", _path(app, "C:\\Windows"))
    assert procs.drop_app_dir_from_path(app, compiled=True) == [str(app)]
    assert os.environ["PATH"] == "C:\\Windows"


def test_strip_without_a_path_does_nothing(tmp_path):
    app = _app_folder(tmp_path)
    env = {"OTHER": "1"}
    assert procs.drop_app_dir_from_path(app, env, compiled=True) == []
    assert env == {"OTHER": "1"}


def test_the_strip_and_the_helper_agree_and_skip_empty_entries(tmp_path, monkeypatch):
    app = _app_folder(tmp_path)
    _short_names(monkeypatch, app)
    text = _path("", app, "C:\\Windows", "", SHORT + "\\")
    entries = procs.app_path_entries(text, app)
    assert entries == [str(app), SHORT + "\\"]
    env = {"PATH": text}
    assert procs.drop_app_dir_from_path(app, env, compiled=True) == entries
    assert env["PATH"] == _path("", "C:\\Windows", "")


def test_a_folder_that_cannot_be_listed_counts_as_holding_no_dll(tmp_path):
    app = _app_folder(tmp_path)
    missing = app / "gone"
    assert procs.app_path_entries(_path(missing), app) == []


def _real_short_name(path):
    """The 8.3 name the volume makes for an existing path, or None when it makes none (or off Windows)."""
    if sys.platform != "win32":
        return None
    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 1024)
    if not size or size >= 1024 or buffer.value.lower() == str(path).lower():
        return None
    return buffer.value


def test_a_real_short_name_is_seen_as_the_app_folder(tmp_path):
    app = _app_folder(tmp_path)
    assert procs.app_path_entries(_path(app), app) == [str(app)]
    short = _real_short_name(app)
    if short is None:
        return  # this volume makes no short names: the long form was all there is to check
    assert procs.app_path_entries(_path(short), app) == [short]
    env = {"PATH": _path(short, "C:\\Windows")}
    assert procs.drop_app_dir_from_path(app, env, compiled=True) == [short]
    assert env["PATH"] == "C:\\Windows"

