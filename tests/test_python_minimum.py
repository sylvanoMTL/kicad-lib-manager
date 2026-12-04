"""The Python version check of the entry file (Phase 20: PY-03, D-01, D-02).

The app needs Python 3.14 or newer. Started on an older Python, the entry file says so in one plain
sentence (console, plus a Windows message box on Windows) and exits with code 1, before anything of the
app is imported. The check takes the version, the platform, the stream, the box and the exit as
parameters, so no test needs a second interpreter and none reaches the real Windows API.
"""

import runpy
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from kicad_lib_manager import _pyversion

REPO_ROOT = Path(__file__).resolve().parent.parent
LAUNCHER = REPO_ROOT / "kicad_lib_manager.py"

SENTENCE = (
    "KiCad Library Manager needs Python 3.14 or newer. This is Python 3.12.4. "
    "Install Python 3.14 from python.org, then start the app again."
)
OLD = (3, 12, 4, "final", 0)


class Stream:
    """A console that records what is written to it."""

    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(text)

    def flush(self):
        pass


def test_old_python_gets_one_plain_line_a_box_and_exit_one():
    stream, shown, codes = Stream(), [], []
    _pyversion.require(OLD, platform="win32", stderr=stream, box=shown.append, exit_with=codes.append)
    assert stream.written == [SENTENCE + "\n"]
    assert shown == [SENTENCE]
    assert codes == [1]
    assert "Traceback" not in "".join(stream.written)


def test_refusal_exits_with_code_one():
    with pytest.raises(SystemExit) as caught:
        _pyversion.require(OLD, platform="linux", stderr=Stream())
    assert caught.value.code == 1


def _stub_startup(monkeypatch, events):
    """Replace kicad_lib_manager.startup by a module that only records the name `run` being imported."""
    stub = types.ModuleType("kicad_lib_manager.startup")

    def getattr_(name):
        # the import machinery probes names such as __path__: only `run` is answered
        if name != "run":
            raise AttributeError(name)
        events.append("import run")

        def run(argv):
            events.append("run")
            return 0

        return run

    stub.__getattr__ = getattr_
    monkeypatch.setitem(sys.modules, "kicad_lib_manager.startup", stub)


def test_entry_checks_before_importing_the_app(monkeypatch):
    events = []
    real = _pyversion.require

    def require(*args, **kwargs):
        events.append("require")
        return real(*args, **kwargs)

    monkeypatch.setattr(_pyversion, "require", require)
    _stub_startup(monkeypatch, events)
    with pytest.raises(SystemExit) as caught:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert caught.value.code == 0
    assert events == ["require", "import run", "run"]


def test_entry_stops_before_importing_the_app_on_an_old_python(monkeypatch):
    events = []

    def require(*args, **kwargs):
        events.append("require")
        raise SystemExit(1)

    monkeypatch.setattr(_pyversion, "require", require)
    _stub_startup(monkeypatch, events)
    with pytest.raises(SystemExit) as caught:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert caught.value.code == 1
    assert events == ["require"]


def test_a_real_windows_box_fails_the_test(_no_real_windows_box):
    codes = []
    with pytest.raises(AssertionError, match="tried to show a real Windows message box"):
        _pyversion.require(OLD, platform="win32", stderr=Stream(), exit_with=codes.append)
    assert _no_real_windows_box.texts == [SENTENCE]
    # the guard's teardown fails a test that left a text behind: this test provoked it on purpose
    _no_real_windows_box.texts.clear()
    assert codes == []


@pytest.mark.parametrize("version", [(3, 14, 0), (3, 14, 4), (3, 15, 0), (4, 0, 0)])
def test_python_3_14_and_newer_pass_through(version):
    stream, shown, codes = Stream(), [], []
    result = _pyversion.require(
        version + ("final", 0), platform="win32", stderr=stream, box=shown.append, exit_with=codes.append
    )
    assert result is None
    assert stream.written == [] and shown == [] and codes == []


@pytest.mark.parametrize(
    "version",
    [
        (3, 13, 0),
        (3, 13, 9),
        (3, 12, 4),
        (3, 10, 0),
        pytest.param((3, 9, 1), id="3.9-sorts-after-3.14-as-text"),
        (2, 7, 18),
    ],
)
def test_older_pythons_are_refused(version):
    stream, codes = Stream(), []
    _pyversion.require(version + ("final", 0), platform="linux", stderr=stream, exit_with=codes.append)
    assert codes == [1]
    assert len(stream.written) == 1
    line = stream.written[0]
    assert "needs Python 3.14 or newer" in line
    assert "This is Python %d.%d.%d." % version in line


def test_minimum_is_a_tuple_of_numbers():
    assert _pyversion.MINIMUM == (3, 14)
    assert all(isinstance(part, int) for part in _pyversion.MINIMUM)


def test_pythonw_without_a_console_still_shows_the_box(monkeypatch):
    monkeypatch.setattr(sys, "stderr", None)
    shown, codes = [], []
    _pyversion.require(OLD, platform="win32", box=shown.append, exit_with=codes.append)
    assert shown == [SENTENCE]
    assert codes == [1]


class BrokenStream:
    def __init__(self, error):
        self._error = error

    def write(self, text):
        raise self._error

    def flush(self):
        pass


@pytest.mark.parametrize(
    "error",
    [OSError("console gone"), UnicodeEncodeError("charmap", "x", 0, 1, "cannot encode")],
    ids=["oserror", "unicode"],
)
def test_a_console_that_cannot_be_written_is_ignored(error):
    shown, codes = [], []
    _pyversion.require(
        OLD, platform="win32", stderr=BrokenStream(error), box=shown.append, exit_with=codes.append
    )
    assert shown == [SENTENCE]
    assert codes == [1]


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_no_box_on_other_systems(platform):
    stream, shown, codes = Stream(), [], []
    _pyversion.require(OLD, platform=platform, stderr=stream, box=shown.append, exit_with=codes.append)
    assert stream.written == [SENTENCE + "\n"]
    assert shown == []
    assert codes == [1]


def _boom(*args):
    raise OSError("no window station")


@pytest.mark.parametrize(
    "windll",
    [
        pytest.param(SimpleNamespace(), id="no_user32"),
        pytest.param(SimpleNamespace(user32=SimpleNamespace(MessageBoxW=_boom)), id="oserror"),
        pytest.param(SimpleNamespace(user32=SimpleNamespace(MessageBoxW=lambda *args: 0)), id="zero_return"),
        pytest.param(None, id="no_ctypes"),
    ],
)
def test_box_failures_are_ignored(monkeypatch, _no_real_windows_box, windll):
    if windll is None:
        monkeypatch.setitem(sys.modules, "ctypes", None)  # the import itself fails
    else:
        import ctypes

        monkeypatch.setattr(ctypes, "windll", windll, raising=False)
    assert _no_real_windows_box.real(SENTENCE) is None


def test_box_is_one_error_box_with_the_sentence(monkeypatch, _no_real_windows_box):
    import ctypes

    calls = []
    user32 = SimpleNamespace(MessageBoxW=lambda *args: calls.append(args) or 1)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    assert _no_real_windows_box.real(SENTENCE) is None
    assert calls == [(None, SENTENCE, "KiCad Library Manager", 0x10 | 0x10000)]


def test_message_is_plain_ascii():
    assert _pyversion.message(OLD) == SENTENCE
    SENTENCE.encode("ascii")
