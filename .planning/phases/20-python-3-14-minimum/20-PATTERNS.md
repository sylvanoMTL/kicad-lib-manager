# Phase 20: Python 3.14 Minimum - Pattern Map

**Mapped:** 2026-12-04
**Files analyzed:** 27 new/modified
**Analogs found:** 27 / 27 (the two new files have partial analogs; the guard module has none for its old-Python constraint)

Line endings (git index): every file below is CRLF and edited with the Edit tool only, EXCEPT `scripts/catalog/wurth_to_catalog.py` (LF), the `.planning/` files (LF) and the two new files (LF, Write tool fine). After each edit run `git diff --stat` and check no whole-file change shows.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `kicad_lib_manager/_pyversion.py` (new, LF) | utility (guard) | request-response | `kicad_lib_manager/app_icon.py` `set_app_user_model_id` (ctypes, platform param) | role-match |
| `kicad_lib_manager.py` (CRLF) | entry point | request-response | itself (thin entry) | exact |
| `tests/test_python_minimum.py` (new, LF) | test | transform | `tests/test_manifests.py` (pin/doc agreement) + `tests/test_app_icon.py` lines 337-360 (windll fake) | role-match |
| `tests/test_annotations_resolve.py` (CRLF) | test | transform | itself (rewrite) | exact |
| `tests/test_manifests.py` (CRLF) | test | transform | itself | exact |
| `tests/test_markers.py` (CRLF) | test | transform | `tests/test_isolation.py:8` (top-level `import tomllib`) | exact |
| `pyproject.toml` (CRLF) | config | n/a | itself (`[tool.pytest.ini_options]`) | exact |
| `kicad_lib_manager/models.py` | model | n/a | `enum.StrEnum` swap | exact |
| `kicad_lib_manager/collection.py` | service | file-I/O | rmtree branch | exact |
| `kicad_lib_manager/fsutil.py` | utility | file-I/O | rmtree branch | exact |
| `scripts/catalog/wurth_to_catalog.py` (LF), `scripts/split/build_tool_repo.py`, `scripts/split/cutover_collection.py` | script | file-I/O | rmtree branch | exact |
| `tests/gitfixtures.py`, `tests/test_atomic_uat.py`, `tests/test_split_export.py` | test | file-I/O | rmtree branch | exact |
| `tests/test_sexpr.py`, `tests/test_package_zip.py`, `tests/README.md` | test/doc | n/a | dead-branch removal | exact |
| `kicad_lib_manager/importer/package.py` | service | file-I/O | comment reword only | exact |
| `kicad_lib_manager/widgets/help_dialog.py`, `README.md`, `CLAUDE.md`, `.planning/PROJECT.md` | docs | n/a | text edits | exact |

## Pattern Assignments

### `kicad_lib_manager/_pyversion.py` (new utility, request-response)

**Analog:** `kicad_lib_manager/app_icon.py:58-67` (platform injected by parameter, lazy `import ctypes`, failure swallowed):
```python
def set_app_user_model_id(platform: str | None = None) -> bool:
    if (sys.platform if platform is None else platform) != "win32":
        return False
    try:
        import ctypes

        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID) == 0
    except Exception:
        return False
```
Copy the shape (parameter-injected platform, lazy ctypes, `except Exception: pass`) but NOT the syntax: the new file must be ASCII, no f-strings, no annotations/return hints, no walrus, no package imports (use `%` formatting). Full proven skeleton: 20-RESEARCH.md "Pattern 1" (`MINIMUM = (3, 14)`, `message()`, `show_box()` with `MessageBoxW(None, text, TITLE, 0x10 | 0x10000)`, `require(version_info, platform, stderr, box, exit_with)`; guard `sys.stderr is None` for pythonw; `show_box` looked up at call time so it is patchable). Keep `kicad_lib_manager/__init__.py` empty.

### `kicad_lib_manager.py` (entry, CRLF, Edit only)

**Current** (the whole body):
```python
import sys

from kicad_lib_manager.startup import run


def main():
    sys.exit(run(sys.argv))
```
**Change:** import `_pyversion` at top (`from kicad_lib_manager import _pyversion`), move `from kicad_lib_manager.startup import run` inside `main()` after `_pyversion.require()`. Keep the docstring ASCII and the file free of new syntax.

### `tests/test_python_minimum.py` (new)

**Analog (windll fake):** `tests/test_app_icon.py:337-339`:
```python
def install_windll(monkeypatch, shell32=None, bare=False):
    windll = SimpleNamespace() if bare else SimpleNamespace(shell32=shell32)
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)
```
Use the same `monkeypatch.setattr(ctypes, "windll", ..., raising=False)` to test the real `show_box` ignoring a failure. **Analog (pin agreement):** `tests/test_manifests.py:9-13` `REPO_ROOT` and `_requirement_lines(name)` (reuse the helper shape, do not import across tests). Add an autouse fixture that replaces `_pyversion.show_box` with a function that fails the test (the conftest guard covers only QMessageBox). Cases: see 20-RESEARCH.md "Q2 Tests" (a)-(h) and "Q4 Agreement test" 1-5; use `tomllib` imported at top.

### `tests/test_annotations_resolve.py` (rewrite, CRLF: series of Edit calls)

**Analog:** itself. Keep verbatim: `_module_names`, `_import_all`, `_members` (lines 27-56), `test_every_module_imports` (79-81), `MIN_OBJECTS = 2000`. Change:
- `_read_annotations` (lines 59-76): replace `inspect.get_annotations(obj)` / `except NameError` (lines 71-73) with `annotationlib.get_annotations(obj, format=Format.VALUE)` / `except Exception` and seed `pending` with the module itself (Pattern 2 in research).
- Delete `import ast`, `PACKAGE_DIR`, `LAUNCHER` (13, 22-23) and `test_every_module_parses_as_python_3_10` (94-104); rewrite the docstring (1-11) and the assert message at 88.
- Add the meta-test `test_gate_catches_unbound_names` with `tmp_path`/`monkeypatch.syspath_prepend` throwaway module (research Pattern 2) plus a no-failure case for self/forward references.

### `tests/test_manifests.py` (CRLF)

**Edit** lines 35-48: rename `test_pyproject_is_pytest_config_only` to `test_pyproject_keeps_the_pytest_config`; drop the `# tomllib is 3.11+...` comment and `pytest.importorskip("tomllib")`; add top-level `import tomllib`; change `assert set(data) == {"tool"}` to `{"project", "dependency-groups", "tool"}`; keep the ini assertions. Remove `import pytest` (line 3; only use was the importorskip). Do this in the same plan as the pyproject edit.

### `tests/test_markers.py` (CRLF)
Line ~47: same importorskip/comment removal; `import pytest` stays. Analog: `tests/test_isolation.py:8` `import tomllib` at top.

### `pyproject.toml` (CRLF)
**Current:** only `[tool.pytest.ini_options]`. Insert above it `[project]` (name, version, description, `requires-python = ">=3.14"`, `dependencies = ["PySide6==6.12.0"]`) and `[dependency-groups] dev = [pytest==9.1.1, pytest-qt==4.5.0, pytest-xdist==3.8.0, pytest-timeout==2.4.0]`. No `[build-system]`, no author e-mail. Pins must equal `requirements.txt` / `requirements-dev.txt` (minus `-r requirements.txt`).

### Dead-branch removals (D-04), all `rmtree` sites
**Pattern (collection.py:503-506, same in all):**
```python
    if sys.version_info >= (3, 12):
        shutil.rmtree(folder, onexc=_force_remove)
    else:
        shutil.rmtree(folder, onerror=_force_remove)
```
Replace by the single `onexc=` call. Sites and import fallout:
- `kicad_lib_manager/collection.py:503` (`import sys` line 6 becomes unused: remove)
- `kicad_lib_manager/fsutil.py:331` (`onexc=_clear_read_only`; keep `import sys`, used at ~270)
- `scripts/catalog/wurth_to_catalog.py:211` (LF; keep sys)
- `scripts/split/build_tool_repo.py:167` (keep sys), `scripts/split/cutover_collection.py:181` (remove `import sys` line 34)
- `tests/gitfixtures.py:189` (keep sys), `tests/test_atomic_uat.py:64` (remove `import sys` line 14)
- `tests/test_split_export.py:493-494`: `def stuck(path, onexc=None, onerror=None): (onexc or onerror)(...)` becomes `def stuck(path, onexc=None): onexc(os.remove, str(Path(path) / "stuck.bin"), None)`. Check fakes at `tests/test_fsutil.py:535,549` and `tests/test_install_apply.py:608` accept `onexc`.

### `kicad_lib_manager/models.py` (CRLF)
**Current (lines 2, 6-15):** `from enum import Enum` / `class Severity(str, Enum)` with `__str__` returning `self.value` and the "Python 3.10 has no StrEnum" comment. **Replace with** `from enum import StrEnum` and `class Severity(StrEnum):` keeping the `# Values equal the LogPanel.COLORS keys` comment and the four members; delete `__str__`. Pinned by `tests/test_log_panel.py:32-33`, `tests/test_models.py:17-18`.

### Other edits
- `kicad_lib_manager/importer/package.py:59`: KEEP the try/except ImportError, reword the comment (optional `compression.zstd`, build option). Do NOT touch `importer/migration/symbols.py:12` `from __future__ import annotations` (deliberate).
- `tests/test_sexpr.py:765-795`: delete `_regex_opcodes` and `test_sexpr_patterns_have_no_python_3_11_syntax`; `re`/`sexpr_module` stay used.
- `tests/test_package_zip.py:496-500`: `_codec` becomes `return getattr(zipfile, name)`.
- `tests/README.md:203` and `:207`: delete the zipfile-feature and tomllib bullets.
- `kicad_lib_manager/widgets/help_dialog.py:100`: `"<li><b>Python 3.10</b> or newer</li>"` -> `3.14`.
- `README.md:8`, `CLAUDE.md` (Python Environment ~line 34, Repository Structure add `_pyversion.py`), `.planning/PROJECT.md` lines 102, 153, 154, 158, 201: see research Q3 doc table. New prose must be path-free (`tests/test_docs_split.py:132-137`) and keep the phrases pinned at `:67-75`, `:117`, `:163`.

## Shared Patterns

### Platform-injectable Windows call
**Source:** `kicad_lib_manager/app_icon.py:58-67`; **Apply to:** `_pyversion.py` (tests patch via `windll` SimpleNamespace as in `tests/test_app_icon.py:337`).

### CRLF discipline
**Apply to:** every modified file except the LF ones listed above. Edit tool only; the annotation test rewrite is a series of Edits, not Write.

### Pin agreement
**Source:** `tests/test_manifests.py:9-31` (`_requirement_lines`, exact pins). **Apply to:** the new agreement test; derive expected doc text from `requires-python` so a future bump cannot drift.

### Tests never show a real box
Conftest `_no_real_message_box` covers Qt only; a ctypes box needs its own autouse refusal in `tests/test_python_minimum.py`.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `kicad_lib_manager/_pyversion.py` syntax subset | guard | request-response | No other file must parse on old Pythons; use the research skeleton and the AST forbidden-node test |
| Meta-test on a throwaway module | test | transform | No existing test writes a throwaway module to `tmp_path` for an import gate; follow research Pattern 2 |

## Metadata

**Analog search scope:** entry file, `kicad_lib_manager/` (app_icon, models, collection, fsutil, importer/package), `tests/` (annotations, manifests, app_icon, split_export), `scripts/`, pyproject.
**Pattern extraction date:** 2026-12-04
