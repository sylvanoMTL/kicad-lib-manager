"""kicad_running() with subprocess.run replaced; no real process list is read."""

import ctypes
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from kicad_lib_manager import kicad_process
from kicad_lib_manager.kicad_process import kicad_running

# The real Toolhelp reader, taken at import time: the autouse fixture below replaces the module's own name
_REAL_SNAPSHOT = getattr(kicad_process, "_snapshot_process_names", None)


@pytest.fixture(autouse=True)
def _no_snapshot(monkeypatch):
    """The snapshot gives None unless a test says otherwise, so the tasklist / ps tests keep testing those reads."""
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", lambda: None, raising=False)


def _fake_run(stdout, calls=None):
    def run(args, **kwargs):
        if calls is not None:
            calls.append((args, kwargs))
        return SimpleNamespace(stdout=stdout, returncode=0)

    return run


_CSV = (
    '"System","4","Services","0","144 K"\r\n'
    '"kicad.exe","1234","Console","1","200,000 K"\r\n'
    '"eeschema.exe","2345","Console","1","100,000 K"\r\n'
    '"notepad.exe","3456","Console","1","10,000 K"\r\n'
)


def test_windows_rows_give_sorted_kicad_names(monkeypatch):
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run(_CSV))
    assert kicad_running(platform="win32") == ["eeschema", "kicad"]


def test_kicad_cli_alone_is_not_an_editor(monkeypatch):
    out = '"kicad-cli.exe","99","Console","1","1 K"\r\n'
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run(out))
    assert kicad_running(platform="win32") == []


def test_no_tasks_info_line_gives_empty_list(monkeypatch):
    out = "INFO: No tasks are running which match the specified criteria.\r\n"
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run(out))
    assert kicad_running(platform="win32") == []


@pytest.mark.parametrize(
    "error",
    [OSError("no tasklist"), subprocess.TimeoutExpired("tasklist", 5)],
)
def test_failure_to_list_processes_is_silent(monkeypatch, error):
    def boom(args, **kwargs):
        raise error

    monkeypatch.setattr(kicad_process.subprocess, "run", boom)
    assert kicad_running(platform="win32") == []
    assert kicad_running(platform="linux") == []


def _fake_run_rc(stdout, returncode):
    def run(args, **kwargs):
        return SimpleNamespace(stdout=stdout, returncode=returncode)

    return run


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize(
    "stdout, returncode",
    [
        ("", 1),  # the command started but failed with nothing on its output
        ("ERROR: Access denied\r\n", 1),  # the command failed with one error line
        ("", 0),  # a list with no process at all is not a real process list
        ("   \r\n", 0),
    ],
)
def test_strict_check_reads_a_failed_listing_as_unknown_never_as_closed(monkeypatch, platform, stdout, returncode):
    """WR-01: a listing that failed or came back empty is None (unknown), never [] (KiCad closed)."""
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc(stdout, returncode))
    assert kicad_process.kicad_running_strict(platform=platform) is None
    # The lenient check keeps its documented meaning for its callers: unknown reads as none running
    assert kicad_running(platform=platform) == []


def test_strict_check_reads_a_non_zero_exit_as_unknown_even_with_kicad_listed(monkeypatch):
    """WR-01: a failed command is never trusted, whatever it printed."""
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc(_CSV, 1))
    assert kicad_process.kicad_running_strict(platform="win32") is None


def test_strict_check_reads_a_windows_message_line_as_unknown(monkeypatch):
    """WR-01: an "ERROR:" or "INFO:" line with a zero exit code is not a process list."""
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc("ERROR: Access denied\r\n", 0))
    assert kicad_process.kicad_running_strict(platform="win32") is None
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc("INFO: No tasks are running.\r\n", 0))
    assert kicad_process.kicad_running_strict(platform="win32") is None


def test_strict_check_reads_a_good_listing_without_kicad_as_closed(monkeypatch):
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc('"notepad.exe","3456","Console","1","10,000 K"\r\n', 0))
    assert kicad_process.kicad_running_strict(platform="win32") == []
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run_rc("bash\n", 0))
    assert kicad_process.kicad_running_strict(platform="linux") == []


def test_windows_call_is_absolute_list_without_shell(monkeypatch):
    calls = []
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run(_CSV, calls))
    kicad_running(platform="win32")
    (args, kwargs), = calls
    assert isinstance(args, list)
    exe = args[0].replace("\\", "/")
    assert exe.endswith("System32/tasklist.exe")
    assert exe.startswith("C:/Windows")
    assert args[1:] == ["/NH", "/FO", "CSV"]
    assert kwargs.get("timeout")
    assert not kwargs.get("shell")


def test_posix_parses_ps_output(monkeypatch):
    calls = []
    out = "/usr/bin/pcbnew\nbash\nkicad-cli\n"
    monkeypatch.setattr(kicad_process.subprocess, "run", _fake_run(out, calls))
    assert kicad_running(platform="linux") == ["pcbnew"]
    (args, kwargs), = calls
    assert args == ["ps", "-A", "-o", "comm="]
    assert not kwargs.get("shell")


def _scripted_run(answers, calls):
    """A run_process stand-in that answers per call: an exception is raised, anything else is returned."""

    def run(args, **kwargs):
        calls.append((args, kwargs))
        answer = answers[len(calls) - 1]
        if isinstance(answer, BaseException):
            raise answer
        return answer

    return run


def _listing(stdout, returncode=0):
    return SimpleNamespace(stdout=stdout, returncode=returncode)


@pytest.mark.parametrize(
    "first",
    [
        subprocess.TimeoutExpired("tasklist", 5),
        OSError("cannot start"),
        _listing("", 1),
        _listing("INFO: No tasks are running which match the specified criteria.\r\n", 0),
    ],
    ids=["timeout", "cannot-start", "non-zero-exit", "no-process"],
)
def test_strict_check_reads_once_more_after_a_failed_read(monkeypatch, first):
    """A9a: a first read that fails is read once more, each read with its own 5 s limit."""
    calls = []
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run([first, _listing(_CSV)], calls))
    assert kicad_process.kicad_running_strict(platform="win32") == ["eeschema", "kicad"]
    assert len(calls) == 2
    assert [kwargs["timeout"] for _, kwargs in calls] == [5, 5]


def test_strict_check_gives_none_after_two_failed_reads(monkeypatch):
    calls = []
    answers = [subprocess.TimeoutExpired("tasklist", 5), subprocess.TimeoutExpired("tasklist", 5)]
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run(answers, calls))
    assert kicad_process.kicad_running_strict(platform="win32") is None
    assert len(calls) == 2


@pytest.mark.parametrize("stdout, expected", [('"notepad.exe","3456","Console","1","10,000 K"\r\n', []), (_CSV, ["eeschema", "kicad"])])
def test_strict_check_reads_once_after_a_good_listing(monkeypatch, stdout, expected):
    calls = []
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run([_listing(stdout)], calls))
    assert kicad_process.kicad_running_strict(platform="win32") == expected
    assert len(calls) == 1


def test_lenient_check_shares_the_retry(monkeypatch):
    calls = []
    answers = [subprocess.TimeoutExpired("tasklist", 5), _listing(_CSV)]
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run(answers, calls))
    assert kicad_running(platform="win32") == ["eeschema", "kicad"]
    assert len(calls) == 2


def test_every_strict_caller_uses_the_retrying_check():
    """Every strict caller binds kicad_running_strict, so each one gets the second read."""
    import inspect

    from kicad_lib_manager import kicad_project
    from kicad_lib_manager.catalog import pcm_ops
    from kicad_lib_manager.widgets.catalog_dialog import CatalogServices

    for name in (
        "plan_install", "apply_install", "plan_update", "apply_update", "plan_remove", "apply_remove",
    ):
        default = inspect.signature(getattr(pcm_ops, name)).parameters["running"].default
        assert default is kicad_process.kicad_running_strict, name
    assert CatalogServices.kicad_running_strict is kicad_process.kicad_running_strict
    # conftest replaces the module value for every test, so the default is read from the source
    source = inspect.getsource(kicad_project)
    assert "process_check: Callable[[], list[str] | None] = kicad_process.kicad_running_strict" in source


# A13: on Windows the program names come from the Toolhelp snapshot, the process list is only the fallback


def _snapshot_stub(names, calls):
    def snapshot():
        calls.append(1)
        return names

    return snapshot


def _recording_run(calls):
    def run(args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("no process may be started when the snapshot answers")

    return run


def test_snapshot_names_are_read_first_and_no_process_is_started(monkeypatch):
    snapshot_calls, run_calls = [], []
    names = ["System", "kicad.exe", "eeschema.exe", "kicad-cli.exe", "notepad.exe"]
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", _snapshot_stub(names, snapshot_calls))
    monkeypatch.setattr(kicad_process, "run_process", _recording_run(run_calls))
    assert kicad_process.kicad_running_strict(platform="win32") == ["eeschema", "kicad"]
    assert len(snapshot_calls) == 1
    assert kicad_running(platform="win32") == ["eeschema", "kicad"]
    assert len(snapshot_calls) == 2
    # A snapshot with no KiCad name is a closed KiCad
    snapshot_calls.clear()
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", _snapshot_stub(["System", "notepad.exe"], snapshot_calls))
    assert kicad_process.kicad_running_strict(platform="win32") == []
    assert len(snapshot_calls) == 1
    assert run_calls == []


def test_failed_snapshot_falls_back_to_tasklist_with_its_retry(monkeypatch):
    snapshot_calls, run_calls = [], []
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", _snapshot_stub(None, snapshot_calls))
    answers = [subprocess.TimeoutExpired("tasklist", 5), _listing(_CSV)]
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run(answers, run_calls))
    assert kicad_process.kicad_running_strict(platform="win32") == ["eeschema", "kicad"]
    assert len(run_calls) == 2
    assert [kwargs["timeout"] for _, kwargs in run_calls] == [5, 5]
    assert len(snapshot_calls) == 1


def test_strict_check_gives_none_when_snapshot_and_tasklist_fail(monkeypatch):
    snapshot_calls, run_calls = [], []
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", _snapshot_stub(None, snapshot_calls))
    answers = [subprocess.TimeoutExpired("tasklist", 5), subprocess.TimeoutExpired("tasklist", 5)]
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run(answers, run_calls))
    assert kicad_process.kicad_running_strict(platform="win32") is None
    assert len(snapshot_calls) == 1
    assert len(run_calls) == 2
    # The lenient meaning is unchanged: unknown reads as none running
    answers.extend([subprocess.TimeoutExpired("tasklist", 5)] * 2)
    assert kicad_running(platform="win32") == []


def test_other_systems_never_take_a_snapshot(monkeypatch):
    snapshot_calls, run_calls = [], []
    monkeypatch.setattr(kicad_process, "_snapshot_process_names", _snapshot_stub(["kicad.exe"], snapshot_calls))
    monkeypatch.setattr(kicad_process, "run_process", _scripted_run([_listing("/usr/bin/kicad\n/usr/bin/bash\n")], run_calls))
    assert kicad_process.kicad_running_strict(platform="linux") == ["kicad"]
    assert snapshot_calls == []
    assert len(run_calls) == 1


def test_snapshot_reader_gives_none_off_windows(monkeypatch):
    monkeypatch.setattr(kicad_process.sys, "platform", "linux")
    assert _REAL_SNAPSHOT() is None


@pytest.mark.skipif(sys.platform != "win32", reason="the Toolhelp snapshot exists only on Windows")
def test_snapshot_reader_lists_this_interpreter():
    """Read only: the image names of the running processes, nothing is started or written."""
    expected = 568 if ctypes.sizeof(ctypes.c_void_p) == 8 else 556
    assert ctypes.sizeof(kicad_process._PROCESSENTRY32W) == expected
    names = _REAL_SNAPSHOT()
    assert isinstance(names, list) and len(names) > 1
    assert all(isinstance(name, str) for name in names)
    folded = {name.casefold() for name in names}
    assert Path(sys.executable).name.casefold() in folded or "python.exe" in folded
