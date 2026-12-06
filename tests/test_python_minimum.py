"""The Python version check of the entry file (Phase 20: PY-03, D-01, D-02).

The app needs Python 3.14 or newer. Started on an older Python, the entry file says so in one plain
sentence (console, plus a Windows message box on Windows) and exits with code 1, before anything of the
app is imported. The check takes the version, the platform, the stream, the box and the exit as
parameters, so no test needs a second interpreter and none reaches the real Windows API.
"""

import ast
import os
import re
import runpy
import subprocess
import sys
import tomllib
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from kicad_lib_manager import _pyversion, collection, procs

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


SHORT = "C:\\Apps\\KICADL~1"  # a made-up 8.3 spelling of the app folder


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


def _entry_run(monkeypatch, app, entries):
    """Run the entry with the app folder faked and PATH set; return the events and the PATH it ended with."""
    import PySide6  # noqa: F401  (the package's own one-time PATH prepend happens here, not in the entry)

    events = []
    real_require, real_strip = _pyversion.require, procs.drop_app_dir_from_path

    def require(*args, **kwargs):
        events.append("require")
        return real_require(*args, **kwargs)

    def strip(*args, **kwargs):
        events.append("strip")
        return real_strip(*args, **kwargs)

    monkeypatch.setattr(_pyversion, "require", require)
    monkeypatch.setattr(procs, "drop_app_dir_from_path", strip)
    monkeypatch.setattr(collection, "APP_DIR", app)
    monkeypatch.setenv("PATH", os.pathsep.join(str(entry) for entry in entries))
    _stub_startup(monkeypatch, events)
    with pytest.raises(SystemExit) as caught:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert caught.value.code == 0
    return events, os.environ["PATH"]


def test_a_compiled_entry_run_drops_the_app_folder_from_path(monkeypatch, tmp_path):
    app = _app_folder(tmp_path)
    other = tmp_path / "tools"
    other.mkdir()
    _short_names(monkeypatch, app)
    monkeypatch.setattr(procs, "__compiled__", True, raising=False)
    events, path = _entry_run(monkeypatch, app, [app / "PySide6", SHORT, other])
    assert events == ["require", "strip", "import run", "run"]
    assert path == os.pathsep.join([str(app / "PySide6"), str(other)])


def test_a_source_entry_run_leaves_path_alone(monkeypatch, tmp_path):
    app = _app_folder(tmp_path)
    _short_names(monkeypatch, app)
    assert "__compiled__" not in vars(procs)
    entries = [app, app / "PySide6", SHORT, tmp_path]
    events, path = _entry_run(monkeypatch, app, entries)
    assert events == ["require", "strip", "import run", "run"]
    assert path == os.pathsep.join(str(entry) for entry in entries)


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


def _old_syntax_problems(source_bytes):
    """One line per construct an old Python cannot read: non-ASCII bytes, a SyntaxError on the 3.7 grammar, newer nodes."""
    try:
        text = source_bytes.decode("ascii")
    except UnicodeDecodeError as error:
        return ["not ASCII at byte offset %d" % error.start]
    problems = []
    try:
        ast.parse(text, feature_version=(3, 7))
    except SyntaxError as error:
        problems.append("SyntaxError on the Python 3.7 grammar: %s (line %s)" % (error.msg, error.lineno))
    tree = ast.parse(text)
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, (ast.JoinedStr, ast.AnnAssign, ast.NamedExpr, ast.AsyncFunctionDef, ast.Await)):
            problems.append("%s at line %d" % (type(node).__name__, line))
        elif isinstance(node, ast.Match):
            problems.append("Match at line %d" % line)
        elif isinstance(node, (ast.With, ast.AsyncWith)) and len(node.items) > 1:
            # the AST does not tell `with (a, b):` (3.9+) from `with a, b:`; the guard files need neither
            problems.append("with of several items at line %d" % line)
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and any(
            isinstance(element, ast.Starred) for element in node.value.elts
        ):
            problems.append("starred return at line %d" % line)
        elif isinstance(node, ast.arg) and node.annotation is not None:
            problems.append("annotation on argument %s at line %d" % (node.arg, line))
        elif isinstance(node, (ast.FunctionDef, ast.Lambda)):
            if getattr(node, "returns", None) is not None:
                problems.append("return hint on %s at line %d" % (node.name, line))
            if node.args.kwonlyargs or node.args.posonlyargs:
                problems.append("keyword-only or positional-only parameter at line %d" % line)
            for decorator in getattr(node, "decorator_list", []):
                target = decorator.func if isinstance(decorator, ast.Call) else decorator
                while isinstance(target, ast.Attribute):
                    target = target.value
                if not isinstance(target, ast.Name):  # 3.9+ allows any expression as a decorator
                    problems.append("decorator expression at line %d" % decorator.lineno)
    return problems


GUARD_FILES = ["kicad_lib_manager.py", "kicad_lib_manager/__init__.py", "kicad_lib_manager/_pyversion.py"]


@pytest.mark.parametrize("name", GUARD_FILES)
def test_guard_files_use_old_python_syntax(name):
    assert _old_syntax_problems((REPO_ROOT / name).read_bytes()) == []


@pytest.mark.parametrize(
    "snippet",
    [
        'name = "x"\nprint(f"{name}")\n',
        "def f(a: int):\n    return a\n",
        "def f(a) -> int:\n    return a\n",
        "x: int = 1\n",
        "if (n := 3):\n    pass\n",
        "def f(*, key):\n    return key\n",
        "async def f():\n    pass\n",
        'text = "caf\u00e9"\n',
        "with (open('a') as a, open('b') as b):\n    pass\n",
        "def f(a):\n    return *a, 1\n",
        "@buttons[0].clicked.connect\ndef f():\n    pass\n",
    ],
    ids=["f-string", "parameter-annotation", "return-hint", "variable-annotation", "walrus", "keyword-only",
         "async", "non-ascii", "parenthesised-with", "starred-return", "decorator-expression"],
)
def test_old_syntax_check_catches_new_syntax(snippet):
    assert _old_syntax_problems(snippet.encode("utf-8")) != []


def test_old_syntax_check_accepts_the_guards_own_style():
    snippet = (
        "import sys\n\n"
        "@staticmethod\n"
        "def f(a, b=None):\n"
        "    try:\n"
        "        return 'x %d' % a\n"
        "    except Exception:\n"
        "        return None\n"
    )
    assert _old_syntax_problems(snippet.encode("ascii")) == []


def _imported_modules(nodes):
    found = []
    for node in nodes:
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.append("%s:%s" % (node.module, ",".join(alias.name for alias in node.names)))
    return found


def test_guard_files_import_only_the_standard_library():
    module = ast.parse((REPO_ROOT / "kicad_lib_manager" / "_pyversion.py").read_text(encoding="ascii"))
    assert sorted(_imported_modules(ast.walk(module))) == ["ctypes", "sys"]

    entry = ast.parse(LAUNCHER.read_text(encoding="ascii"))
    assert _imported_modules(entry.body) == ["sys", "kicad_lib_manager:_pyversion"]
    main = next(n for n in entry.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    first = main.body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
    assert ast.unparse(first.value) == "_pyversion.require()"
    # Phase 21: the running-app marker is created right after the check; then the PySide6 import (in the compiled app
    # Nuitka's PySide6 support puts the app folder on PATH there) and the strip of that folder, then the startup import
    assert _imported_modules(main.body) == [
        "kicad_lib_manager.running_marker:create",
        "PySide6",
        "kicad_lib_manager.collection:APP_DIR",
        "kicad_lib_manager.procs:drop_app_dir_from_path",
        "kicad_lib_manager.startup:run",
    ]
    assert main.body.index(first) < main.body.index(
        next(n for n in main.body if isinstance(n, ast.ImportFrom))
    )
    pyside = next(n for n in main.body if isinstance(n, ast.Import) and n.names[0].name == "PySide6")
    strip = next(
        n
        for n in main.body
        if isinstance(n, ast.Expr) and ast.unparse(n.value) == "drop_app_dir_from_path(APP_DIR)"
    )
    selftest = next(n for n in main.body if isinstance(n, ast.If) and "--selftest" in ast.unparse(n.test))
    assert main.body.index(pyside) < main.body.index(strip) < main.body.index(selftest)


_IMPORT_CODE = """
import sys
sys.path.insert(0, sys.argv[1])
import kicad_lib_manager._pyversion
for name in sorted(sys.modules):
    if name.split(".")[0] in ("kicad_lib_manager", "PySide6", "shiboken6"):
        print(name)
"""


def test_guard_import_loads_nothing_of_the_app():
    result = subprocess.run(
        [sys.executable, "-I", "-c", _IMPORT_CODE, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["kicad_lib_manager", "kicad_lib_manager._pyversion"]


def _pyproject():
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _requirement_lines(name):
    lines = (REPO_ROOT / name).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def _minimum_from_pyproject():
    """The (major, minor) tuple of requires-python, which must read exactly `>=M.m`."""
    spec = _pyproject()["project"]["requires-python"]
    found = re.fullmatch(r">=(\d+)\.(\d+)", spec)
    assert found, "requires-python must be exactly >=M.m, not %r" % spec
    return int(found.group(1)), int(found.group(2))


def test_pyproject_declares_the_minimum():
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    data = tomllib.loads(text)
    project = data["project"]
    assert project["requires-python"] == ">=3.14"
    assert _minimum_from_pyproject() == _pyversion.MINIMUM
    assert project["name"] == "kicad-lib-manager"
    assert re.fullmatch(r"\d+\.\d+\.\d+", project["version"]), project["version"]
    assert project["description"].strip() and "\n" not in project["description"]
    assert "build-system" not in data
    assert "@" not in text


def test_pyproject_pins_match_requirements():
    data = _pyproject()
    dev_lines = [line for line in _requirement_lines("requirements-dev.txt") if line != "-r requirements.txt"]
    assert sorted(data["project"]["dependencies"]) == sorted(_requirement_lines("requirements.txt"))
    assert sorted(data["dependency-groups"]["dev"]) == sorted(dev_lines)
    for entry in data["project"]["dependencies"] + data["dependency-groups"]["dev"]:
        assert re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][0-9A-Za-z.]*", entry), entry


def _text(name):
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def _between(text, start, stop):
    first = text.index(start)
    return text[first : text.index(stop, first)]


def _tech_stack_line():
    lines = [line for line in _text(".planning/PROJECT.md").splitlines() if line.startswith("- **Tech stack:**")]
    assert len(lines) == 1
    return lines[0]


def test_docs_name_the_minimum():
    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    major, minor = _minimum_from_pyproject()
    short = "%d.%d" % (major, minor)
    sentence = "Python %s is the minimum" % short
    venv = "py -%s -m venv env" % short

    readme = _text("README.md")
    assert "CPython %s" % short in readme
    assert venv in readme
    assert sentence in readme

    claude = _text("CLAUDE.md")
    environment = _between(claude, "## Python Environment", "## Running the GUI")
    assert sentence in environment
    assert venv in environment
    assert "_pyversion.py" in _between(claude, "## Repository Structure", "## Importing Parts")

    assert sentence in _tech_stack_line()

    page = HELP_PAGES["requirements"]
    assert "<b>Python %s</b> or newer" % short in page
    assert venv in page

    assert 'python-version: "%s"' % short in _text(".github/workflows/ci.yml")


def test_docs_drop_the_old_minimum():
    from kicad_lib_manager.widgets.help_dialog import HELP_PAGES

    texts = {
        "README.md": _text("README.md"),
        "CLAUDE.md": _text("CLAUDE.md"),
        "PROJECT.md Tech stack line": _tech_stack_line(),
        "User Guide Requirements page": HELP_PAGES["requirements"],
    }
    for name, text in texts.items():
        for old in ("3.10+", "3.10 or newer", "Python 3.10"):
            assert old not in text, "%s still says %r" % (name, old)
