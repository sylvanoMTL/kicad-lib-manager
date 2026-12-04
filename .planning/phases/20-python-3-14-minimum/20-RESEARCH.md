# Phase 20: Python 3.14 Minimum - Research

**Researched:** 2026-12-04
**Domain:** Python version floor (pyproject metadata, entry-point guard, 3.14 annotation semantics, dead-branch removal, docs/test agreement)
**Confidence:** HIGH (everything below was run against the repo's CPython 3.14.4 interpreter, or read from the file; the few unverifiable items are in the Assumptions Log)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**The message on an older Python (PY-03, owner 2026-12-04)**
- **D-01:** A start on a Python older than 3.14 prints one plain line to the console (stderr) that names the required version and the running one, for example `KiCad Library Manager needs Python 3.14 or newer; this is Python 3.12.4. Install Python 3.14 from python.org and start it again.` (planner may polish the wording, plain language, no traceback), shows the same sentence in a small Windows message box so a start without a console (double-click, `pythonw`) shows it too, and exits with a non-zero code (1). On other systems only the console line. The box uses the Windows API through `ctypes` (no PySide6 needed, it may be missing or too new for the old Python); any failure to show the box is ignored.
- **D-02:** The check runs in the entry point `kicad_lib_manager.py` before the package is imported, so the entry file itself must parse and run on old Pythons (no syntax newer than what those Pythons read; keep the check module tiny and free of package imports). Tests cover the check by faking the version (no second interpreter needed): message text, exit code, the box called on win32 and skipped elsewhere, a box failure ignored, 3.14 passing through. Tests never open a real message box.

**The undefined-name check (PY-02, owner 2026-12-04)**
- **D-03:** Rewrite `tests/test_annotations_resolve.py` for 3.14 with the standard library's `annotationlib` (e.g. `annotationlib.get_annotations(obj, format=annotationlib.Format.VALUE)` or an equivalent that raises on an unbound name), keeping the import check of every module and the count guard; no new tool or dependency (no ruff). Drop the Python 3.10 grammar assertion. The test must still fail on a G-13-1-a kind of bug: a test (or a meta-test on a throwaway module) proves that an annotation naming an unbound class is caught.

**Python 3.10-3.13 branches (owner 2026-12-04)**
- **D-04:** Remove every branch and workaround kept for Python older than 3.14 in the package, the scripts and the tests: the `sys.version_info >= (3, 12)` branches (collection.py, fsutil.py, scripts/catalog/wurth_to_catalog.py, scripts/split/*.py, tests/gitfixtures.py, tests/test_atomic_uat.py), the 3.10 StrEnum workaround in models.py (use `enum.StrEnum`, keeping every string and format output byte-for-byte the same), the `tomllib` importorskip / 3.10 notes in the tests and tests/README.md, and comments that justify code by 3.10-3.13 (e.g. tests/test_sexpr.py). Behaviour on 3.14 stays exactly the same.
- **D-05:** The User Guide's requirement line (`Python 3.10 or newer`, help_dialog.py ~100), README, CLAUDE.md and `.planning/PROJECT.md` (Constraints "Python 3.10+", the Context and Key Decisions lines about 3.10+ and `env-py311`) say Python 3.14. The `env-py311` venv of the main checkout no longer exists (checked 2026-12-04); PROJECT.md says so instead of "kept".

**pyproject.toml (PY-01)**
- **D-06:** `pyproject.toml` gains a `[project]` table: name, version, description, `requires-python = ">=3.14"`, `dependencies` (PySide6 pinned as in requirements.txt) and a dev group (`[dependency-groups] dev` or `[project.optional-dependencies] dev`, planner's choice) holding the pytest pins of requirements-dev.txt. The existing `[tool.pytest.ini_options]` stays as it is. `requirements.txt` and `requirements-dev.txt` stay (README, CI and the hooks install from them); a test checks that the pins in pyproject and the requirements files agree, and that `requires-python`, the README and CLAUDE.md name the same minimum.

### Claude's Discretion
- The exact message wording within D-01's rules, the module that holds the version check (e.g. a tiny `kicad_lib_manager/_pyversion.py` imported without the package `__init__` side effects, or inline in the entry script), and the agreement test's location.
- Whether `[dependency-groups]` (PEP 735) or `[project.optional-dependencies]` carries the dev pins.
- The local `.claude/CLAUDE.md` (untracked) "Python 3.10+" constraint line may be updated in passing; it is not a deliverable.

### Deferred Ideas (OUT OF SCOPE)
None raised in this discussion. (Out of phase: the Windows installer and its bundled Python, Phase 21; any new feature.)
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PY-01 | `pyproject.toml` declares `requires-python >=3.14`, the dependencies and dev groups; the README states the minimum | Section "pyproject.toml": `[project]` + `[dependency-groups]` verified with pip 26.0.1 (`--group dev`) and with a `pip install .` refusal on a 3.11 pip; agreement test design; one existing test (`test_pyproject_is_pytest_config_only`) must be rewritten |
| PY-02 | PROJECT.md and CLAUDE.md constraints say 3.14; the 3.10 compatibility check is replaced by an undefined-name check that still catches the G-13-1-a kind of bug | Section "Undefined-name check": `Format.VALUE` raises, `Format.FORWARDREF` does not (PITFALLS.md 31 suggests FORWARDREF: wrong for a guard); rewritten test skeleton + meta-test proven on a throwaway module; doc inventory + agreement test |
| PY-03 | Running on an older Python shows a clear message instead of a traceback | Section "The old-Python guard": module/entry skeletons proven on real 3.11 and 3.12 interpreters, `MessageBoxW` signature and flags, pythonw `sys.stderr is None`, AST grammar guard that replaces the second interpreter |
</phase_requirements>

## Summary

All four questions have a concrete, tested answer and nothing needs a new dependency. (1) On 3.14 `annotationlib.get_annotations(obj, format=Format.VALUE)` (the same as `inspect.get_annotations(obj)` default) raises `NameError` for an annotation naming a name that is never bound, on functions, methods, static/class methods, property accessors, classes (class-level annotations), dataclasses (the field and the generated `__init__`) and modules; `Format.FORWARDREF` and `Format.STRING` never raise, so they cannot be the guard. It also raises `AttributeError` for `module.Missing`, which the existing test (it catches only `NameError`) lets through. It does NOT catch a forward reference to a class defined later in the same module, or a self-reference inside the class body: those are legal on 3.14 (read after import, the name is bound) and were the 3.10-3.13 failure mode only. After this phase the guard protects "names that are never bound" (a missing import, a `TYPE_CHECKING`-only import, a typo), which is the 3.14-relevant bug class.

(2) The entry guard is a tiny ASCII, annotation-free, f-string-free module (`kicad_lib_manager/_pyversion.py`) plus an entry file that calls it before importing `startup`. It was run on a real Python 3.11 and a real 3.12 interpreter (message printed, exit code 1, box call made) and on 3.14 (passes through). `MessageBoxW(None, text, title, 0x10 | 0x10000)`; under `pythonw` started from Explorer `sys.stderr` is `None` (verified), so the console write must be guarded. A second interpreter in CI is not available, so the tests fake `version_info` by parameter injection and an AST guard test (`ast.parse(..., feature_version=...)` plus a forbidden-node walk) keeps the two files readable by old Pythons; a one-off manual run on a real old interpreter is a UAT step, not a test (the skip budget is 10).

(3) Eleven dead-branch sites, one StrEnum swap (byte-identical for `str()`, `format()`, f-strings, `%`, json, pickle, hash; `format(member, "s")` now returns the member itself, a `str` equal to the value, and nothing in the repo uses it), two `importorskip("tomllib")`, one obsolete 3.11-syntax test, one dead codec skip, and four doc lines. Two things must NOT be removed: `from __future__ import annotations` in `kicad_lib_manager/importer/migration/symbols.py` (deliberate: `FootprintsOutcome` is intentionally unimported because of the layering rule; verified that without it the new check fails with exactly that name) and the `compression.zstd` `ImportError` guard in `importer/package.py` (the CPython `zipfile` module itself guards that import, so a 3.14 build without libzstd exists).

(4) `[project]` + `[dependency-groups]` works: `pip install --dry-run --no-deps --group dev` succeeded with the env's pip 26.0.1 (bundled by 3.14.4's ensurepip), `--group` exists since pip 25.1. Adding `[project]` changes nothing for pytest; exactly one existing test breaks (`tests/test_manifests.py::test_pyproject_is_pytest_config_only` asserts `set(data) == {"tool"}`), verified by running the three pyproject-reading test files against a copy.

**Primary recommendation:** Put the guard in `kicad_lib_manager/_pyversion.py` (parameter-injected `require()`), call it first in `main()` of the entry file, use `Format.VALUE` catching `Exception` for the annotation gate with a throwaway-module meta-test, use `[dependency-groups] dev`, and add one new `tests/test_python_minimum.py` holding the agreement and guard tests.

## Architectural Responsibility Map

Single-process desktop app; there are no client/server tiers. Responsibilities by layer:

| Capability | Primary layer | Secondary | Rationale |
|------------|---------------|-----------|-----------|
| Refuse an old Python | Entry script + `_pyversion` (runs before any package import) | Windows API via `ctypes` | Nothing else may run first; no PySide6 on an old Python |
| Declared minimum | `pyproject.toml` | README / CLAUDE.md / PROJECT.md / User Guide line (prose) | One machine-readable source; the agreement test ties the prose to it |
| Undefined-name gate | Test suite (`tests/test_annotations_resolve.py`) | stdlib `annotationlib` | No lint config exists; the test is the only guard |
| Dead 3.10-3.13 branches | Package, scripts, tests | - | Pure code removal, behaviour on 3.14 unchanged |

## Standard Stack

### Core (all standard library; nothing to install)
| Module | Version | Purpose | Why |
|--------|---------|---------|-----|
| `annotationlib` | CPython 3.14 | Read annotations in `Format.VALUE` | PEP 749 API; the documented way to force evaluation [CITED: docs.python.org/3.14/library/annotationlib.html] |
| `enum.StrEnum` | 3.11+ | Replace `class Severity(str, Enum)` + `__str__` | Same `str()`/`format()` output (probe below) |
| `tomllib` | 3.11+ | Read `pyproject.toml` in tests | Already imported unconditionally by `tests/test_isolation.py:8` |
| `ctypes` | stdlib | `MessageBoxW` for the old-Python box | Same pattern as `kicad_lib_manager/app_icon.py:63-65` |
| `ast` | stdlib | Grammar/forbidden-syntax guard for the two old-Python-readable files | `ast.parse(feature_version=(3, 7))` accepted on 3.14 |

Existing pins stay: `PySide6==6.12.0`; dev: `pytest==9.1.1`, `pytest-qt==4.5.0`, `pytest-xdist==3.8.0`, `pytest-timeout==2.4.0` [VERIFIED: requirements.txt, requirements-dev.txt read this session; also asserted by `tests/test_manifests.py:13-33`].

### Alternatives Considered
| Instead of | Could use | Tradeoff |
|------------|-----------|----------|
| `Format.VALUE` | `Format.FORWARDREF` (PITFALLS.md 31 suggests it) | FORWARDREF never raises (returns `ForwardRef('Missing')`); would pass the G-13-1-a bug. Only usable if every result is scanned for `ForwardRef` recursively (nested `list[Missing]`). Use VALUE. |
| `[dependency-groups]` | `[project.optional-dependencies]` | optional-dependencies is published in wheel metadata as an installable "extra"; a dev group should not be. Dependency groups need pip >= 25.1; verified OK here. |
| ruff F821 | the test | Locked out by D-03 (no new tool). |

**Installation:** none. No new package is introduced; `pip install -r requirements-dev.txt` stays the CI and README route.

## Package Legitimacy Audit

No external package is added or changed by this phase (stdlib modules only; the pins above are unchanged). The legitimacy gate is therefore not applicable.

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### Data flow of the old-Python guard

```
python kicad_lib_manager.py  (py launcher / python.exe / pythonw.exe / double-click)
        |
        v
entry file parses (must be readable by the OLD interpreter: ASCII, no f-strings, no annotations)
        |
        v
main(): _pyversion.require()      <-- imports only kicad_lib_manager/__init__.py (0 bytes) + _pyversion
        |
   version_info[:2] >= (3, 14)?
     |yes                          |no
     v                             v
from kicad_lib_manager.startup     message(version_info)
   import run                         |-> stderr.write (skipped when sys.stderr is None: pythonw)
sys.exit(run(sys.argv))               |-> win32 only: MessageBoxW(error icon), any failure ignored
                                      '-> sys.exit(1)
```

### Recommended structure
```
kicad_lib_manager.py                  # entry: check first, then import startup inside main()
kicad_lib_manager/_pyversion.py       # NEW, tiny, ASCII, no package imports
kicad_lib_manager/__init__.py         # stays 0 bytes (guard test asserts it)
tests/test_python_minimum.py          # NEW: guard + agreement tests
tests/test_annotations_resolve.py     # rewritten
```

Placement recommendation: module in the package, not inline in the entry file. Reason: `import kicad_lib_manager` resolves to the package directory, so an inline check in `kicad_lib_manager.py` can only be tested through `runpy`/`spec_from_file_location`; a package module is imported by tests directly. The cost (the package `__init__.py` executes on the old Python) is nil while `__init__.py` is empty (verified: 0 bytes) and a one-line test pins that. Entry file: `from kicad_lib_manager.startup import run` must move inside `main()`, otherwise it runs before the check.

### Pattern 1: the guard module (proven on real 3.11, 3.12, 3.14)
```python
# kicad_lib_manager/_pyversion.py -- ASCII only, no f-strings, no annotations, no package imports
import sys

MINIMUM = (3, 14)
TITLE = "KiCad Library Manager"
_MB_OK = 0x0
_MB_ICONERROR = 0x10
_MB_SETFOREGROUND = 0x10000


def message(version_info):
    return (
        "KiCad Library Manager needs Python %d.%d or newer; this is Python %d.%d.%d. "
        "Install Python %d.%d from python.org and start it again."
        % (MINIMUM[0], MINIMUM[1], version_info[0], version_info[1], version_info[2], MINIMUM[0], MINIMUM[1])
    )


def show_box(text):
    """A small Windows message box (works without a console); any failure is ignored."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, TITLE, _MB_OK | _MB_ICONERROR | _MB_SETFOREGROUND)
    except Exception:
        pass


def require(version_info=None, platform=None, stderr=None, box=None, exit_with=None):
    """Exit with code 1 after saying why when version_info is older than MINIMUM; return None otherwise."""
    version_info = sys.version_info if version_info is None else version_info
    if tuple(version_info[:2]) >= MINIMUM:
        return None
    text = message(version_info)
    stream = sys.stderr if stderr is None else stderr
    if stream is not None:  # pythonw has no stderr
        try:
            stream.write(text + "\n")
        except Exception:
            pass
    if (sys.platform if platform is None else platform) == "win32":
        (show_box if box is None else box)(text)  # show_box looked up at call time: patchable
    (sys.exit if exit_with is None else exit_with)(1)
```
Entry file (CRLF, Edit tool only):
```python
import sys

from kicad_lib_manager import _pyversion


def main():
    _pyversion.require()  # before anything of the app is imported
    from kicad_lib_manager.startup import run

    sys.exit(run(sys.argv))


if __name__ == "__main__":
    main()
```
[VERIFIED: ran the module on a real 3.11.3 and a real 3.12.12 interpreter with the box patched: stderr line printed with the running version, `SystemExit(1)`, box called once; on 3.14.4 returned None, box not called.] Keep the docstring of the entry file ASCII (it is today; the file is CRLF, which Python 2/3 both read).

### Pattern 2: the annotation gate (rewrite of `tests/test_annotations_resolve.py`)
```python
import annotationlib
from annotationlib import Format

def _read_annotations(module, failures: list[str]) -> int:
    seen: set[int] = set()
    examined = 0
    pending = [module] + [o for o in vars(module).values() if inspect.isfunction(o) or inspect.isclass(o)]
    while pending:
        obj = pending.pop()
        if id(obj) in seen or (not inspect.ismodule(obj) and getattr(obj, "__module__", None) != module.__name__):
            continue
        seen.add(id(obj))
        examined += 1
        try:
            annotationlib.get_annotations(obj, format=Format.VALUE)   # raises on a name that is not bound
        except Exception as exc:        # NameError for a missing name, AttributeError for module.Missing
            failures.append(f"{module.__name__}.{getattr(obj, '__qualname__', obj)}: {type(exc).__name__}: {exc}")
        if inspect.isclass(obj):
            pending.extend(_members(obj))   # unchanged helper
    return examined
```
Keep `_module_names`, `_import_all`, `_members`, `test_every_module_imports`, `MIN_OBJECTS`. Delete `ast`, `PACKAGE_DIR`, `LAUNCHER` and `test_every_module_parses_as_python_3_10`. Run against the real package this version examined 4149 objects with zero failures [VERIFIED: prototype run on the repo's package], far above `MIN_OBJECTS = 2000`; keep 2000 (guard against a broken walk, not a ratchet). New docstring: say that 3.14 defers evaluation, so a name that is never bound never fails at import, and the gate reads every annotation with `Format.VALUE`; forward references to later classes are legal on 3.14 and are not flagged; `from __future__ import annotations` modules keep strings and are not evaluated (deliberate, see Pitfall 3).

Meta-test (proves the gate still fails on a G-13-1-a kind of bug) on a throwaway module written to `tmp_path`:
```python
def _load(tmp_path, monkeypatch, name, source):
    (tmp_path / f"{name}.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    try:
        return importlib.import_module(name)     # imports fine on 3.14: that is exactly the hidden bug
    finally:
        sys.modules.pop(name, None)              # the module object stays valid for the read

def test_gate_catches_unbound_names(tmp_path, monkeypatch):
    module = _load(tmp_path, monkeypatch, "p20_bad_annotations", BAD_SOURCE)
    failures: list[str] = []
    _read_annotations(module, failures)
    text = "\n".join(failures)
    for token in ("MissingA", "MissingB", "MissingC", "MissingD", "MissingE", "MissingF", "MissingG",
                  "MissingH", "MissingI", "MissingJ", "PurePath", "NoSuchThing"):
        assert token in text, token
```
`BAD_SOURCE` (all verified to be reported by the rewritten reader; the module imports without error on 3.14): a method (`x: MissingA`), a return (`-> MissingB`), a property getter (`-> MissingC`), a `@staticmethod` (`MissingD`), a `@classmethod` (`MissingE`), a class attribute annotation (`attr: MissingF = None`), a nested class method (`MissingG`), a `@dataclass` field (`field: MissingH`), a module function (`MissingI`), a module annotation (`modvar: MissingJ = 1`), a `TYPE_CHECKING`-only import used in a hint (`PurePath`) and `os.NoSuchThing` (AttributeError). A second throwaway module with a self-reference (`def f(self, other: A) -> A`) and a later class (`def g(self, b: B)`, `class B`) must produce no failures (documents that those are legal on 3.14). 19 objects examined for the bad module; 13 failure lines (the dataclass reports both `D` and `D.__init__`).

### Pattern 3: pyproject.toml
```toml
[project]
name = "kicad-lib-manager"
version = "..."              # planner's call; no version exists in the app today (grep: no __version__/APP_VERSION)
description = "KiCad library manager: imports vendor parts, generates library tables, checks the atomic rule."
requires-python = ">=3.14"
dependencies = ["PySide6==6.12.0"]

[dependency-groups]
dev = [
    "pytest==9.1.1",
    "pytest-qt==4.5.0",
    "pytest-xdist==3.8.0",
    "pytest-timeout==2.4.0",
]

[tool.pytest.ini_options]   # unchanged
```
No `[build-system]` (nothing installs the repo as a package; `pythonpath = ["."]` keeps the tests importing from the checkout). Do not add `authors` with an e-mail (the publish scan only allows `noreply` addresses, `tests/test_docs_split.py:test_docs_hold_no_workstation_path`).

### Anti-Patterns to Avoid
- **`Format.FORWARDREF` as the gate:** never raises; the guard would be green on the bug.
- **Catching only `NameError`:** misses `AttributeError` (`os.Missing`).
- **Real `MessageBoxW` in a test:** the conftest guard (`_no_real_message_box`, tests/conftest.py:639-664) patches `QMessageBox.exec` only; a `ctypes` box is not guarded and would block the run. Always inject `box=` or patch `_pyversion.show_box`; additionally patch it to a refusing function in an autouse fixture of the new test module.
- **Writing to `sys.stderr` unguarded:** `sys.stderr` is `None` under `pythonw` (verified), the guard would die with `AttributeError` before the box.
- **Removing `from __future__ import annotations` from `importer/migration/symbols.py`** (Pitfall 3).

## Don't Hand-Roll

| Problem | Don't build | Use instead | Why |
|---------|-------------|-------------|-----|
| Forcing annotation evaluation | A custom AST name-resolver | `annotationlib.get_annotations(format=Format.VALUE)` | Handles functions, classes, dataclasses, properties, modules, closures |
| Reading pyproject | regex over TOML | `tomllib` | Stdlib on 3.14 |
| Old-Python syntax check without a second interpreter | Running a subprocess on `py -3.x` | `ast.parse(source, feature_version=...)` + a forbidden-node walk | CI has one interpreter; `feature_version` accepts (3, 4)..(3, 8) on 3.14 (probe) |
| Version comparison | string compare | tuple compare `version_info[:2] >= (3, 14)` | `"3.9" > "3.14"` as strings |

**Key insight:** every piece is stdlib; the only new code is the 40-line guard and tests.

## Question-by-question evidence

### Q1. `annotationlib` and the rewritten gate (D-03)

API [CITED: docs.python.org/3.14/library/annotationlib.html]: `annotationlib.get_annotations(obj, *, globals=None, locals=None, eval_str=False, format=Format.VALUE)`; `Format` members `VALUE` (1, evaluates, raises on an undefined name), `VALUE_WITH_FAKE_GLOBALS` (2, internal, do not pass), `FORWARDREF` (3, `ForwardRef` for undefined names), `STRING` (4, source text, no evaluation); errors from evaluation propagate.

Run against the 3.14.4 interpreter on a throwaway module [VERIFIED: probe run this session]:

| Object | `Format.VALUE` | `FORWARDREF` | `STRING` |
|--------|----------------|--------------|----------|
| function, method, `@staticmethod`/`@classmethod` (`.__func__`), property `fget` | `NameError: name 'MissingN' is not defined` | `ForwardRef(...)` | string |
| class (class-level `attr: Missing6 = None`) | `NameError` | `ForwardRef(..., is_class=True)` | string |
| `@dataclass` class and its generated `__init__` | `NameError` | `ForwardRef` | string |
| module (`modvar: Missing9 = 1`) | `NameError` | `ForwardRef` | string |
| `inspect.get_annotations(obj)` (default) | `NameError` (same as VALUE) | - | - |
| `func.__annotations__` attribute access | raises `NameError` | - | - |
| `from __future__ import annotations` module | returns the string, no error | | |
| `os.NoSuchThing` in a hint | `AttributeError` (not `NameError`) | | |
| TYPE_CHECKING-only import used in a hint | `NameError` | | |
| self-reference / class defined later in the module | succeeds (bound by read time) | | |

`__annotate__` exists on all of them (function, class, module) [VERIFIED: probe printed `__annotate__` present]; `annotationlib.call_annotate_function(m.func.__annotate__, Format.VALUE)` also raises, but `get_annotations` is the simpler entry. Conclusion: the existing test already used the raising behaviour implicitly (`inspect.get_annotations` default). The rewrite makes it explicit, adds the module object and `AttributeError`, and drops the 3.10 grammar test. What can go: `test_every_module_parses_as_python_3_10` and the `ast`/`PACKAGE_DIR`/`LAUNCHER` code. What stays: the import test, the count guard.

### Q2. Entry file syntax, the message box, testing (D-01, D-02)

- **Syntax the entry file and `_pyversion` may use:** the whole file is parsed before line 1 runs, so a single new construct anywhere (including the module's later lines) breaks the old interpreter with a `SyntaxError` traceback. Safe subset: ASCII only (Python 2 needs a coding line for anything else), `%` formatting or `.format`, no f-strings (3.6), no annotations or return hints (3.0/3.6), no walrus (3.8), no `match`, no keyword-only parameters, no `nonlocal`, no `print(file=)` (use `sys.stderr.write`), `except Exception:` without `as` is fine, `except X as e` is fine (2.6+). [VERIFIED: the two files ran on 3.11 and 3.12; `ast.parse` with `feature_version=(3,7)` rejects a walrus]. Python 2.7 readability is [ASSUMED] (no 2.7 interpreter available); a Python 2 box call would also fail (`str` vs `LPCWSTR`) and is swallowed by the `except Exception`, so on 2.7 only the console line shows. Do not spend effort beyond the forbidden-node test.
- **`MessageBoxW`** [CITED: learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-messageboxw]: `int MessageBoxW(HWND hWnd, LPCWSTR lpText, LPCWSTR lpCaption, UINT uType)`; `hWnd` NULL = no owner; `MB_OK` 0x0, `MB_ICONERROR` 0x10 (stop sign, same as `MB_ICONHAND`/`MB_ICONSTOP`), `MB_SETFOREGROUND` 0x10000, `MB_TOPMOST` 0x40000; returns 0 on failure. In ctypes: `ctypes.windll.user32.MessageBoxW(None, text, title, flags)`; pass `None` (not an int) for the owner. Signature acceptance was probed without showing a box: an invalid owner handle returned 0 with last error 1400 (`ERROR_INVALID_WINDOW_HANDLE`) [VERIFIED: probe]; the visible box itself was not shown on the workstation (A3).
- **Console-less start:** started the way Explorer does, `pythonw.exe` has `sys.stdout is None` and `sys.stderr is None` [VERIFIED: probe via `Start-Process`; `startup.py:138-150` already documents the same fact for the app]. Started from a terminal (even `pythonw` from Git Bash) the streams are inherited and not `None`, which is why the guard checks for `None` instead of assuming. A double-click on a `.py` file opens a console that closes at exit, so the box is the reliable channel.
- **Tests, no second interpreter:** `require()` takes `version_info`, `platform`, `stderr`, `box`, `exit_with` by parameter, so every D-02 case needs no monkeypatching of `sys`: (a) 3.12.4 -> exact message text, `SystemExit` code 1 (or recording `exit_with`), stderr gets the line + newline; (b) `platform="win32"` calls the box once with the same text, `platform="linux"` and `"darwin"` never; (c) a `box` that raises: for the injected one the caller sees the exception, so test the *real* `show_box` with `monkeypatch.setattr(ctypes, "windll", Boom(), raising=False)` and assert it returns None; (d) `(3, 14, 0)` and `(3, 15, 0)` return None, nothing written, box not called; (e) `stderr=None` (pythonw) writes nothing and does not raise; (f) the entry file: `runpy.run_path(LAUNCHER, run_name="__main__")` with `monkeypatch.setitem(sys.modules, "kicad_lib_manager.startup", stub)` records that `run` is called after a pass and never after a refusal (patch `_pyversion.require` to raise `SystemExit(1)` for the refusal); (g) grammar guard: parse `_pyversion.py` and `kicad_lib_manager.py` with `ast.parse(..., feature_version=(3, 7))`, assert the source is ASCII, and walk the tree rejecting `ast.JoinedStr`, `ast.AnnAssign`, `ast.NamedExpr`, `ast.AsyncFunctionDef`, `ast.Await`, `ast.Match`, any `arg.annotation`/`returns`, keyword-only arguments, and imports of `kicad_lib_manager.*` other than `_pyversion` before the check; (h) `kicad_lib_manager/__init__.py` is empty.
- **`py -3.12 kicad_lib_manager.py` in a test:** not possible in CI (one interpreter, `windows-latest` with `setup-python` 3.14, `.github/workflows/ci.yml`). A skip-if-absent test would count against the skip budget (10). Do instead: tests (a)-(h) in the suite, plus one manual UAT line ("start the app with a Python 3.11 or 3.12: one plain line and, on a double-click, a box with the same text; exit code 1"). A Python 3.11 install exists on the owner's workstation for this; this research ran exactly that on the stub (message + exit 1).

### Q3. Inventory of pre-3.14 code (D-04)

Greps run over `kicad_lib_manager/`, `scripts/`, `tests/`, entry, docs, CI for `version_info`, `StrEnum`, `tomllib`, `importorskip`, `3.10`..`3.13`, `py311`, `Python 3.1`. All files below are CRLF except `scripts/catalog/wurth_to_catalog.py` (LF) [VERIFIED: `git ls-files --eol`]. Edit with the Edit tool only; verify with `git diff --stat` that no whole-file line-ending change appears.

`rmtree` branches: each is `if sys.version_info >= (3, 12): shutil.rmtree(X, onexc=cb) else: shutil.rmtree(X, onerror=cb)`; replace with the `onexc=` call. All callbacks ignore their third argument (`_exc` / `_error` / unnamed) [VERIFIED: read each], so the exception-instance vs exc_info-tuple difference is irrelevant.

| # | File:line (verbatim anchor) | Replace with | Notes / risk |
|---|------------------------------|--------------|--------------|
| 1 | `kicad_lib_manager/collection.py:503` `if sys.version_info >= (3, 12):` (in `_remove_tree`) | `shutil.rmtree(folder, onexc=_force_remove)` | `sys` has no other use in the file (1 hit): remove `import sys` (line 6) |
| 2 | `kicad_lib_manager/fsutil.py:331` (inside the retry loop of the remove helper) | `shutil.rmtree(folder, onexc=_clear_read_only)` | `sys` still used at fsutil.py:270; keep the import. Tests patch `fsutil.shutil.rmtree` (`tests/test_fsutil.py:535,549`): their fakes must accept `onexc` (check them) |
| 3 | `scripts/catalog/wurth_to_catalog.py:211` | `onexc=_force_remove` | `sys` used 8 times; keep |
| 4 | `scripts/split/build_tool_repo.py:167` | `onexc=force_remove` | `sys.stderr` used; keep |
| 5 | `scripts/split/cutover_collection.py:181` | `onexc=_force_remove` | only `sys` use: remove `import sys` (line 34) |
| 6 | `tests/gitfixtures.py:189` | `onexc=_force_remove` | `sys.platform` used at line 217; keep |
| 7 | `tests/test_atomic_uat.py:64` | `onexc=clear` | only `sys` use: remove `import sys` (line 14) |
| 8 | `tests/test_split_export.py:493-494` `def stuck(path, onexc=None, onerror=None): (onexc or onerror)(...)` | `def stuck(path, onexc=None): onexc(...)` | fake `rmtree`; also check `tests/test_fsutil.py:535,549` and `tests/test_install_apply.py:608` fakes for an `onerror` leftover (grep found none) |
| 9 | `kicad_lib_manager/models.py:6-15` `class Severity(str, Enum)` + `__str__` with the comment "Python 3.10 has no StrEnum..." | `class Severity(StrEnum):` with the four members, no `__str__`; `from enum import StrEnum` replacing `from enum import Enum` (models.py:2; `Enum` has no other use in the file [VERIFIED: grep]) | Probed old vs new over 30 outputs: `str()`, `format()`, f-string, `f"{m:>10}"`, `%s`, `%10s`, `!s`, json, hash/eq, dict lookup, `Severity("warning") is Severity.WARNING`, pickle, deepcopy, ordering, `",".join`, `.upper()` identical. Only differences: `__mro__` (adds `StrEnum`, `ReprEnum`) and `format(member, "s")` returns the member itself (a `str` equal to the value) instead of a plain `str`; no repo consumer. Pinned by `tests/test_log_panel.py:32-33`, `tests/test_models.py:17-18`, `scan_cache.py:440` (`Severity(...)`) [VERIFIED: probe + grep]. Other enums (`LicenceClass`, `State`, `Check`, `Source`, `ConfirmAnswer`) are plain `Enum`, unrelated |
| 10 | `kicad_lib_manager/importer/package.py:59` comment `Zstandard members are readable from Python 3.14` + `try/except ImportError` | KEEP the guard, reword the comment | CPython's own `zipfile` guards `from compression import zstd` with `except ImportError` / `zstd = None` (Lib/zipfile/__init__.py lines 35-37 of the 3.14 install), so a build without libzstd is possible; the guard is a build-option guard like the `lzma` one above it, not a version branch. Reword: "Zstandard members need the optional `compression.zstd`..." |
| 11 | `kicad_lib_manager/widgets/help_dialog.py:100` `"<li><b>Python 3.10</b> or newer</li>"` | `"<li><b>Python 3.14</b> or newer</li>"` | The page key `requirements` is pinned by `tests/test_help_dialog.py:877,1565,1698` (keys/order only, no text). Optionally update the next lines (`pip install PySide6`, `python -m venv`) to the README's `py -3.14 -m venv env` + `pip install -r requirements.txt` (plain-language; no test pins them: grep found none) |
| 12 | `tests/test_manifests.py:37-38` (comment "tomllib is 3.11+; the production floor is 3.10" + `pytest.importorskip("tomllib")`); `tests/test_markers.py:47` (same) | `import tomllib` at module top, drop the comments (`tests/test_isolation.py:8` already does so) | After this, `pytest` is unused in `tests/test_manifests.py` (its only use is the `importorskip` at line 38 [VERIFIED: grep]): drop `import pytest` there; `test_markers.py` keeps it |
| 13 | `tests/test_sexpr.py:765-795`: `_regex_opcodes` (comment `Python < 3.11 keeps the parser in sre_parse` at 769) and `test_sexpr_patterns_have_no_python_3_11_syntax` (comment at 789: "re.error at import on the 3.10 floor") | Delete both (the constraint they guard no longer exists; possessive repeats and atomic groups are allowed on 3.11+) | `re` and `sexpr_module` stay used elsewhere in the file (lines 516, 574, 812). Drops the use of private `re._parser` |
| 14 | `tests/test_package_zip.py:496-500` `_codec`: `getattr(zipfile, name, None)` + `pytest.skip("this Python's zipfile has no ...")` | `return getattr(zipfile, name)` | All five codec constants exist on 3.14 (`ZIP_ZSTANDARD = 93`, zipfile source line 66; `zipfile.ZIP_ZSTANDARD` printed 93). The skip is dead; also delete the bullet `A zipfile feature missing: ...` at `tests/README.md:203` |
| 15 | `tests/README.md:207` `- tomllib missing on Python 3.10: tests/test_manifests.py skips through importorskip.` | delete the bullet | Skip list is documented as "skip only on a machine that lacks something" |
| 16 | `tests/test_annotations_resolve.py` (lines 1-7, 88, 100-104) | rewrite (Pattern 2) | |
| 17 | `kicad_lib_manager/importer/migration/symbols.py:12` `from __future__ import annotations` | KEEP | Comment at symbols.py:60-62 explains: `FootprintsOutcome` is deliberately not imported (layering, `tests/test_importer_layering.py`). Without the line the new gate fails with `plan_symbols: NameError: name 'FootprintsOutcome' is not defined` [VERIFIED: ran the gate on a copy of the package with the line removed]. This also confirms the gate finds a real name error |
| 18 | `typing.Callable`, `typing.Mapping` imports (`collection.py:11`, `library_scanner.py:14`, `startup.py:9`, `widgets/background.py:24`) | leave | Valid on 3.14; modernisation is out of scope |

No other `sys.version_info`, `StrEnum`, `py311`, `Python 3.1x` branch exists in `kicad_lib_manager/`, `scripts/` or `tests/` [VERIFIED: final grep this session returned only the rows above]. `scripts/prepublish_scan.py` and `scripts/check_skip_budget.py` are stdlib-only and carry no version branch; `.githooks/pre-push` falls back through `env/Scripts/python.exe`, `python3`, `python`, so the hooks can run on an older Python (the scan has no version dependency; leave).

Docs / planning text to change (D-05):

| File:line | Current | Change |
|-----------|---------|--------|
| `README.md:8` | "You need standard CPython 3.14 from python.org ..." | already 3.14; add one sentence that an older Python stops with a one-line message; keeps `py -3.14 -m venv env` and `requirements.txt` that `tests/test_docs_split.py:73` pins |
| `CLAUDE.md:34` (Python Environment) | `Use py -3.14 -m venv env ...` only | add: Python 3.14 is the minimum (`requires-python` in `pyproject.toml`; an older Python gets a message at start); add `_pyversion.py` to Repository Structure |
| `.planning/PROJECT.md:158` | `Tech stack: Python 3.10+ (venv on 3.14) ...` | `Python 3.14 minimum ...` (this is the line the agreement test reads) |
| `.planning/PROJECT.md:154` | "the main checkout keeps its old 3.11 venv as env-py311" | "the old 3.11 venv `env-py311` no longer exists (checked 2026-12-04)" |
| `.planning/PROJECT.md:201` | Key Decisions row: "old 3.11 venv kept as env-py311; test_annotations_resolve keeps the code importable on 3.10+" | reword: 3.14 minimum; the test now guards undefined names (G-13-1-a) on 3.14; env-py311 gone |
| `.planning/PROJECT.md:153` | "`tests/test_annotations_resolve.py` stands in for an undefined-name check after the Python 3.11 NameError" | still true; keep or add "on 3.14" |
| `.planning/PROJECT.md:102` | validated item: "the app imports on Python 3.10+ (annotation-resolution test)" | historic Phase 13 line; reword so no contradiction ("imported on 3.10+ until Phase 20") |
| `.planning/PROJECT.md:27,114` | already "Python 3.14 is the minimum ..." / `[ ]` | tick when done (GSD transition) |
| `.planning/STATE.md:174` | `[v2.0]: ... 3.11 venv is kept as env-py311` | historic decision log; leave, append a Phase 20 decision line |
| `.planning/ROADMAP.md:438` | note: "deleting the main checkout's old env-py311 venv" | already moot (D-05) |
| `.claude/CLAUDE.md:13,34,81,119` (untracked, ignored by git) | "Python 3.10+" | optional, not a deliverable |
| `tests/README.md:207`, `:203` | see rows 14-15 | |
| `kicad_lib_manager/widgets/help_dialog.py:100` | row 11 | |

### Q4. pyproject.toml, pip, pytest, agreement test (D-06)

- `pip install --dry-run --no-deps --group dev` with a scratch `pyproject.toml` holding `[project]` + `[dependency-groups]` succeeded with pip 26.0.1 (the env's; bundled by the 3.14.4 `ensurepip`) [VERIFIED: ran]. `--group` was added in pip 25.1 (2025-04-26) [CITED: pip.pypa.io/en/stable/news/]. CI installs with `python -m pip install -r requirements-dev.txt` (`.github/workflows/ci.yml`, pinned by `tests/test_ci_workflow.py:59`), unchanged, so CI's pip does not need `--group`. Caveat: `--group dev` installs only the group (pytest pins), not `PySide6`; the README keeps the `-r` route.
- `requires-python` is enforced where pip reads it: `pip install .` on a Python 3.11 pip failed with `ERROR: Package 'kicad-lib-manager' requires a different Python: 3.11.3 not in '>=3.14'`; on 3.14 the metadata step succeeded in a copy of the repo [VERIFIED: ran against a `git archive` copy with the new tables appended; nothing installed anywhere]. `pip install -r requirements*.txt` ignores `pyproject.toml` entirely, so the documented routes behave as before. No `[build-system]` is needed or added; pip would fall back to setuptools only if someone ran `pip install .` (not a supported route).
- pytest: still takes its configuration from `[tool.pytest.ini_options]`; `tests/runfixtures.py:65` passes `-c <repo>/pyproject.toml` to child runs, unaffected. Running `tests/test_manifests.py tests/test_markers.py tests/test_isolation.py -n 0` against the modified copy gave `1 failed, 23 passed`: the single failure is `test_manifests.py::test_pyproject_is_pytest_config_only` (`assert set(data) == {"tool"}`). Rewrite it as `test_pyproject_keeps_the_pytest_config` asserting `set(data) == {"project", "dependency-groups", "tool"}` and `set(data["tool"]) == {"pytest"}` plus the existing ini assertions. The `scripts/split` allow-lists and `tests/test_split_export.py` only name the file `pyproject.toml`; no content check.
- Agreement test (new `tests/test_python_minimum.py`, `tomllib`, no new dependency; do not use `packaging`):
  1. `requires-python` matches `^>=(\d+)\.(\d+)$`; `MIN = (major, minor)`.
  2. `kicad_lib_manager._pyversion.MINIMUM == MIN` (ties the code guard to the declaration).
  3. `project["dependencies"]` equals the non-comment lines of `requirements.txt`; `dependency-groups["dev"]` equals the non-comment lines of `requirements-dev.txt` minus the `-r requirements.txt` line (order-insensitive). Do not duplicate the literal-version assertions of `tests/test_manifests.py:13-33`.
  4. README contains `CPython {major}.{minor}` and `py -{major}.{minor} -m venv env`; CLAUDE.md contains `Python {major}.{minor}` and `py -{major}.{minor} -m venv env`; `.planning/PROJECT.md` `**Tech stack:**` line contains `Python {major}.{minor}`; `HELP_PAGES["requirements"]` contains `Python {major}.{minor}</b> or newer`; `.github/workflows/ci.yml` has `python-version: "{major}.{minor}"` (already pinned by `test_ci_workflow.py:42`, so a cross-check is enough).
  5. None of README, CLAUDE.md, the Tech stack line, the help page contains `3.10+`, `3.10 or newer` or `Python 3.10`.
  `.planning/PROJECT.md` ships in the public tool repo (`scripts/split/allowlist.txt` lists it), so reading it from a test is safe in a clean clone. Do not run a "no other Python 3.x anywhere" scan of PROJECT.md: it legitimately mentions 3.11 in history.

### Q5. Docs, tests that pin phrases

Docs that must change: see the table under Q3. Tests that pin the touched docs:
- `tests/test_docs_split.py:67-75` (README Install holds `py -3.14 -m venv env` and `requirements.txt`; keep both), `:132-137` (no workstation path or non-noreply address in README, LICENSE, CLAUDE.md: new sentences must be path-free), `:163` (`CLAUDE_HEADINGS` must all stay), `:479` and `:499` (Dev Workflow and Git Workflow phrases), `:117` (README Development phrases incl. `requirements-dev.txt`). Adding sentences does not break them; run the file after each doc edit.
- `tests/test_help_dialog.py`: page keys and numbering only (`:877`, `:1565`, `:1698`); no text of the `requirements` page is pinned. [VERIFIED: grep for `or newer`, `Python` found no pin.]
- `tests/test_ci_workflow.py:42` pins `python-version: "3.14"`; CI file needs no edit.
- `tests/test_importer_layering.py` only walks `importer/`; a new top-level module `_pyversion.py` needs no registration (it also asserts package `__init__.py` files hold no code, which keeps `kicad_lib_manager/__init__.py` empty).

## Common Pitfalls

### Pitfall 1: FORWARDREF "passes" the bug
**What goes wrong:** Using `Format.FORWARDREF` as PITFALLS.md 31 suggests; unbound names become `ForwardRef` objects and nothing raises. **Avoid:** `Format.VALUE`; the meta-test with unbound names proves the choice. **Warning sign:** the meta-test's `BAD_SOURCE` produces zero failures.

### Pitfall 2: the guard's own file is too new for the old Python
**What goes wrong:** one f-string or type hint in `_pyversion.py` or the entry file turns the friendly message into a `SyntaxError` traceback (the very symptom PITFALLS.md 31 names). **Avoid:** the AST forbidden-node + ASCII test; keep `from kicad_lib_manager.startup import run` inside `main()`. **Warning sign:** the grammar test is deleted together with the 3.10 one (D-03 deletes only the 3.10 grammar assertion over the whole package; this narrower guard is new and needed).

### Pitfall 3: removing the deliberate `from __future__ import annotations`
**What goes wrong:** `symbols.py` annotates `footprints: FootprintsOutcome` without importing it (layering rule). Dropping the future import makes the gate fail with that name. **Avoid:** leave it; the gate treats string hints as out of scope (`eval_str=False`, as before).

### Pitfall 4: `sys.stderr is None` under pythonw
**What goes wrong:** unguarded `stderr.write` raises before the box. **Avoid:** `if stream is not None`, plus try/except. Verified with a real `pythonw.exe` launched without inherited handles.

### Pitfall 5: a real message box blocks a test run
**What goes wrong:** `ctypes.windll.user32.MessageBoxW` is invisible to the `QMessageBox` guard and blocks until the 300 s timeout. **Avoid:** inject `box=` in every test; autouse fixture refusing `_pyversion.show_box`; the one test that calls the real `show_box` replaces `ctypes.windll` first.

### Pitfall 6: docs contradict pyproject again
**What goes wrong:** a future bump edits `pyproject.toml` only. **Avoid:** the agreement test derives the expected text from `requires-python`.

### Pitfall 7: CRLF files
**What goes wrong:** rewriting a CRLF file with the Write tool or a shell redirect converts every line (huge diff, line-ending churn). **Avoid:** Edit tool only for the CRLF files listed in Q3 (almost all existing code, tests, README, CLAUDE.md, pyproject.toml, requirements*.txt, ci.yml, PROJECT.md). New files and `.planning/` files are LF (mixed repo: `git ls-files --eol` shows 386 CRLF vs 325 LF); a new test file may be written normally. Rewriting `tests/test_annotations_resolve.py` (CRLF) is done with a series of Edit calls, not Write.

## Code Examples

The old-Python test cases (D-02), core of `tests/test_python_minimum.py`:
```python
from kicad_lib_manager import _pyversion

def test_old_python_gets_one_plain_line_and_exit_one():
    written, shown, codes = [], [], []
    class Stream:
        def write(self, text): written.append(text)
    _pyversion.require((3, 12, 4, "final", 0), platform="win32", stderr=Stream(),
                       box=shown.append, exit_with=codes.append)
    sentence = ("KiCad Library Manager needs Python 3.14 or newer; this is Python 3.12.4. "
                "Install Python 3.14 from python.org and start it again.")
    assert written == [sentence + "\n"] and shown == [sentence] and codes == [1]
```
(Exact wording is the planner's to polish; keep the test and the message in one place and assert the required version and the running one appear.)

## State of the Art

| Old | Current (3.14) | Impact |
|-----|----------------|--------|
| Annotations evaluated at definition time | Deferred (PEP 649/749); `annotationlib` | Undefined names hidden until read; gate must read them |
| `shutil.rmtree(onerror=)` | `onexc=` (3.12); `onerror` deprecated | One code path |
| `class X(str, Enum)` + `__str__` | `enum.StrEnum` (3.11) | Same output |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Python 2.7 can parse the guard files (ASCII, no f-strings/annotations) | Q2 | Only matters for 2.7; the narrower claim (3.6+) was run on 3.11/3.12 and the grammar test enforces the subset |
| A2 | The hosted runner's pip (setup-python 3.14) supports `--group` | Q4 | None: CI keeps `-r requirements-dev.txt`; the env's pip 26.0.1 supports it |
| A3 | The visible `MessageBoxW` box looks as expected (error icon, OK button, foreground) | Q2 | Cosmetic; signature acceptance was probed with an invalid owner handle (returns 0, error 1400), the box was not shown on the owner's desktop. Cover in the manual UAT step |
| A4 | A build of 3.14 without `_zstd` exists | Row 10 | If wrong the guard is merely redundant; keeping it is harmless |
| A5 | The `[project]` `version` value | pyproject | Planner/owner choice; no version exists today |

## Open Questions (RESOLVED)

*Resolved by the orchestrator at planning (planner brief, orchestrator decisions 1 and 2): Q1 `version = "3.0.0"`; Q2 delete `_regex_opcodes` and its test. Plans 20-04 and 20-03 apply them.*

1. **What `version` goes in `[project]`?** No `__version__` or app version exists (grep). Recommendation: pick one string now (the milestone is v3.0); Phase 21 (installer) will need a real one and can change it. Not covered by any test beyond presence.
2. **Delete `_regex_opcodes` + its test, or keep as a general regex-feature guard?** Recommendation: delete (D-04: constraint gone, also removes the private `re._parser` use).

## Environment Availability

| Dependency | Required by | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| CPython 3.14 (venv `env/`) | everything | yes | 3.14.4 | - |
| pip in `env/` | `--group` check | yes | 26.0.1 | - |
| pytest + plugins | tests | yes | 9.1.1 / qt 4.5.0 / xdist 3.8.0 / timeout 2.4.0 (match the pins) | - |
| An older CPython (3.11, 3.12) | manual UAT of PY-03 only | yes on the owner's workstation (a 3.11 install and an MSYS2 3.12) | 3.11.3, 3.12.12 | skip: the automated tests do not need it |
| A second interpreter in CI | - | no (`setup-python` 3.14 only) | - | fake version + AST guard |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 (+ pytest-qt 4.5.0, pytest-xdist 3.8.0, pytest-timeout 2.4.0) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` (`pythonpath = ["."]`, `addopts = "-ra --strict-markers -n 8 --dist worksteal -m 'not slow'"`) |
| Quick run command | `.\env\Scripts\python.exe -m pytest tests/test_python_minimum.py tests/test_annotations_resolve.py tests/test_manifests.py tests/test_markers.py -n 0` |
| Full suite command | `.\env\Scripts\python.exe -m pytest` (quick parallel, about 90 s per project memory, the GSD gate); `--full` for the slow ones before a publish |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PY-01 | `requires-python == ">=3.14"`, `_pyversion.MINIMUM` equal | unit | `pytest tests/test_python_minimum.py::test_pyproject_declares_the_minimum -n 0` | Wave 0 |
| PY-01 | pyproject deps/dev group agree with requirements*.txt | unit | `pytest tests/test_python_minimum.py::test_pyproject_pins_match_requirements -n 0` | Wave 0 |
| PY-01 | pyproject keeps the pytest config + new tables | unit | `pytest tests/test_manifests.py::test_pyproject_keeps_the_pytest_config -n 0` | rewrite of existing test |
| PY-01/PY-02 | README, CLAUDE.md, PROJECT.md Tech stack line, help page name the same minimum; no `3.10+` left | unit | `pytest tests/test_python_minimum.py::test_docs_name_the_minimum -n 0` | Wave 0 |
| PY-02 | every module imports | unit | `pytest tests/test_annotations_resolve.py::test_every_module_imports -n 0` | exists, keep |
| PY-02 | no annotation of the package names an unbound name; count guard | unit | `pytest tests/test_annotations_resolve.py::test_every_annotation_resolves -n 0` | exists, rewrite |
| PY-02 | the gate catches an unbound name in every object kind (meta-test) and tolerates forward refs | unit | `pytest tests/test_annotations_resolve.py::test_gate_catches_unbound_names -n 0` | Wave 0 (new test, same file) |
| PY-03 | message text, exit code 1, win32 box / other platform none, box failure ignored, pythonw (no stderr), 3.14 and newer pass | unit | `pytest tests/test_python_minimum.py -k "old_python or pythonw or box or passes" -n 0` | Wave 0 |
| PY-03 | entry calls the guard before importing `startup` | unit | `pytest tests/test_python_minimum.py::test_entry_checks_before_importing_the_app -n 0` | Wave 0 |
| PY-03 | the two guard files stay readable by old Pythons (ASCII, `feature_version`, forbidden nodes); `__init__.py` empty | unit | `pytest tests/test_python_minimum.py::test_guard_files_use_old_python_syntax -n 0` | Wave 0 |
| D-04 | Severity output unchanged | unit | `pytest tests/test_log_panel.py tests/test_models.py -n 0` | exists |
| D-04 | read-only-file removal still works (rmtree callbacks) | unit | `pytest tests/test_fsutil.py tests/test_collection.py tests/test_split_export.py tests/test_cutover_collection.py -n 0`; gitfixtures/atomic_uat are exercised by the slow git tests (`--full`) | exists |
| PY-03 (manual) | on a real Python 3.11/3.12: one line, box on double-click, exit code 1 | manual UAT | owner runs the entry file with an older interpreter | manual-only: no second interpreter in CI, skip budget |

### Sampling Rate
- **Per task commit:** the quick-run command above for the files the task touched (a few seconds to about a minute with `-n 0`).
- **Per wave merge:** `.\env\Scripts\python.exe -m pytest` (quick parallel suite, skip budget at most 10: `python scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 3500`).
- **Phase gate:** quick suite green; `--full` for the touched slow modules (`tests/gitfixtures.py` users, split/cutover tests) before `/gsd-verify-work`; `scripts/prepublish_scan.py --tree --history` clean before any commit/push.

### Wave 0 Gaps
- [ ] `tests/test_python_minimum.py` - new file: PY-01 agreement tests, PY-03 guard tests, grammar guard (autouse fixture refusing the real box).
- [ ] `tests/test_annotations_resolve.py` - rewrite + meta-test (same file).
- [ ] `tests/test_manifests.py::test_pyproject_is_pytest_config_only` - rewrite (it fails as soon as `[project]` is added; do both edits in the same plan/wave).
- [ ] Framework install: none.

## Security Domain

`security_enforcement` is enabled (absent = enabled in `.planning/config.json`, `security_asvs_level: 1`).

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication | no | - |
| V3 Session Management | no | - |
| V4 Access Control | no | - |
| V5 Input Validation | minimal | The only input is `sys.version_info`; the message is built with `%d` from integers, no user text, no path |
| V6 Cryptography | no | - |
| V14 Configuration | yes | pins stay exact (`==`); no new dependency; no secrets/e-mail in `pyproject.toml` |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Import-time code from a shadowing module before the check | Tampering | The guard imports only the stdlib (`sys`, lazily `ctypes`) and an empty package `__init__`; nothing from the app runs first |
| `ctypes` call with attacker-controlled arguments | Tampering | Fixed arguments (constant title, text from integers); failure swallowed |
| Dependency confusion via the new `[project]` metadata | Tampering | `dependencies` repeat the existing exact pins; no new package; `requirements*.txt` stay the install route |
| Leak of workstation paths/addresses into public docs | Information disclosure | New doc sentences path-free; publish scan + `test_docs_hold_no_workstation_path` |

## Project Constraints (from CLAUDE.md)

- CRLF files are edited with the Edit tool only (see Pitfall 7 for the list); `scripts/catalog/wurth_to_catalog.py` and `.planning/` files are LF.
- Tests never open a real modal box nor read the real KiCad config: the autouse `dialogs` / `_no_real_message_box` fixtures cover Qt only; the `ctypes` box needs its own guard (Pitfall 5). Every test gets its own isolated user folders.
- Test runs: `.\env\Scripts\python.exe -m pytest` (quick), `--full`, `-n 0` for debugging; a test that creates a real git repository must be `@pytest.mark.slow`; the skip budget is at most 10 skips on a fresh clone (do not add skip-based tests; removing the dead `_codec` skip helps).
- Python environment: `py -3.14 -m venv env`, standard python.org CPython, not MSYS2; never install into `env/` for experiments.
- Docs: no workstation path or non-noreply address in README, CLAUDE.md, LICENSE (`test_docs_hold_no_workstation_path`); owner-machine specifics live only in the untracked `CLAUDE.local.md`.
- Before a push: `scripts/prepublish_scan.py --tree --history` (pre-push hook and CI run it); `.planning` files written by planners must not contain absolute drive-letter paths (the scan blocks the push; grep `.planning` before commit).
- Git: commit as the noreply identity set in the clone, `Co-Authored-By` trailer stays, no `Claude-Session` line; descriptive messages naming the area.
- Project guidance conventions: stdlib only unless justified; modern typing in the package; services must not import Qt; new behaviour goes into the package, not the legacy CLI.
- `CLAUDE.md` GUI documentation describes the app; this phase adds only a Python-minimum sentence and the `_pyversion.py` structure line.

## Sources

### Primary (HIGH confidence)
- Real runs on CPython 3.14.4 in `env/`: annotation probes (`annotationlib`, `inspect`), StrEnum equivalence probe, pip `--dry-run --group` with pip 26.0.1, `pip install --dry-run .` on a repo copy (3.14 and a 3.11 pip), pytest against a `[project]`-extended copy, `ast.parse(feature_version=...)`, `pythonw` stream probe, guard module on real 3.11.3 / 3.12.12 / 3.14.4.
- Files read this session: `tests/test_annotations_resolve.py`, `kicad_lib_manager.py`, `kicad_lib_manager/models.py:1-16`, `collection.py:495-507`, `fsutil.py:322-340`, the scripts and tests listed in Q3, `pyproject.toml`, `requirements*.txt`, `.github/workflows/ci.yml`, `tests/test_manifests.py`, `tests/test_markers.py`, `tests/test_sexpr.py:760-800`, `tests/test_package_zip.py:496-500`, `tests/README.md`, `kicad_lib_manager/importer/package.py:50-65`, `importer/migration/symbols.py:1-65`, `widgets/help_dialog.py:95-105`, `tests/conftest.py:636-665`.

### Secondary (MEDIUM confidence, official docs)
- docs.python.org/3.14/library/annotationlib.html - Format members, `get_annotations` signature and exceptions.
- learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-messageboxw - signature, flag values, return value.
- pip.pypa.io/en/stable/news/ - pip 25.1 (2025-04-26) added `--group`.

### Tertiary (LOW confidence)
- Python 2.7 readability of the guard files (A1): not run.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - stdlib only, each piece run on 3.14.4
- Architecture: HIGH - guard proven on three interpreters; entry/test wiring verified by reading code, not yet by running the final tests
- Pitfalls: HIGH - each reproduced (FORWARDREF, pythonw stderr, future import, pyproject-only test failure)

**Research date:** 2026-12-04
**Valid until:** 2027-01-03 (stable; revisit if Python 3.14.x changes `annotationlib` or pip changes `--group`)
