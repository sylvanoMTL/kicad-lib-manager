---
phase: 20-python-3-14-minimum
verified: 2026-12-05T12:00:00Z
status: passed
score: 4/4 must-haves verified
covered_files:
  - .planning/phases/20-python-3-14-minimum/20-01-PLAN.md
  - .planning/phases/20-python-3-14-minimum/20-01-SUMMARY.md
  - .planning/phases/20-python-3-14-minimum/20-02-PLAN.md
  - .planning/phases/20-python-3-14-minimum/20-02-SUMMARY.md
  - .planning/phases/20-python-3-14-minimum/20-03-PLAN.md
  - .planning/phases/20-python-3-14-minimum/20-03-SUMMARY.md
  - .planning/phases/20-python-3-14-minimum/20-04-PLAN.md
  - .planning/phases/20-python-3-14-minimum/20-04-SUMMARY.md
  - .planning/phases/20-python-3-14-minimum/20-05-PLAN.md
  - .planning/phases/20-python-3-14-minimum/20-05-SUMMARY.md
  - CLAUDE.md
  - README.md
  - kicad_lib_manager.py
  - kicad_lib_manager/_pyversion.py
  - kicad_lib_manager/collection.py
  - kicad_lib_manager/fsutil.py
  - kicad_lib_manager/models.py
  - kicad_lib_manager/widgets/help_dialog.py
  - pyproject.toml
  - tests/conftest.py
  - tests/test_annotations_resolve.py
  - tests/test_python_minimum.py
covered_digest: "v4:sha256:22cdf8e575a005ec17b674273afd7c7a36cb422cc4cf9f35ef94ccf5049ac497"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 20: Python 3.14 Minimum Verification Report

**Phase Goal:** Python 3.14 is the one declared minimum everywhere, and a user on an older Python gets a clear message instead of a traceback.
**Verified:** 2026-12-05
**Status:** passed
**Re-verification:** No, initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `pyproject.toml` declares `requires-python >=3.14` with the dependencies and dev group, and the README states the minimum (PY-01) | VERIFIED | `pyproject.toml` has a `[project]` table with `requires-python = ">=3.14"`, `dependencies = ["PySide6==6.12.0"]` and `[dependency-groups] dev` with the four pytest pins. They are identical to `requirements.txt` and `requirements-dev.txt` (read both). `[tool.pytest.ini_options]` is unchanged. README line 8 says "Python 3.14 is the minimum" and line 13 gives `py -3.14 -m venv env`. |
| 2 | PROJECT.md and CLAUDE.md say Python 3.14, and a test fails if they disagree with `pyproject.toml` (PY-02, first half) | VERIFIED | CLAUDE.md "Python Environment" says "Python 3.14 is the minimum" and `py -3.14 -m venv env`. PROJECT.md Tech stack line says "Python 3.14 is the minimum". The Workstation and Key Decisions lines say the old `env-py311` venv no longer exists. The User Guide requirements page (`help_dialog.py` line 100) says "Python 3.14 or newer". CI uses `python-version: "3.14"`. `tests/test_python_minimum.py` has `test_pyproject_declares_the_minimum`, `test_pyproject_pins_match_requirements`, `test_docs_name_the_minimum` and `test_docs_drop_the_old_minimum`. They derive the minimum from `requires-python` and compare it with README, CLAUDE.md, the PROJECT.md tech-stack line, the help page and ci.yml. They also fail on "3.10+", "3.10 or newer" and "Python 3.10". All pass. |
| 3 | The Python 3.10 compatibility check is gone, and the undefined-name check that replaces it still fails on a G-13-1-a kind of bug (PY-02, second half) | VERIFIED | `tests/test_annotations_resolve.py` was rewritten around `annotationlib.get_annotations(obj, format=Format.VALUE)`. There is no 3.10 grammar assertion, and no `feature_version=(3, 10)` anywhere. The only remaining `feature_version` is the 3.7 grammar check of the guard files, which is a different thing. A throwaway-module meta-test (`test_gate_catches_unbound_names`) imports cleanly on 3.14 and must be reported for 14 unbound-name kinds: method, return, property, static, class method, field, nested class, dataclass, function, module variable, cached function, cached method, a name imported only under `TYPE_CHECKING`, and `os.NoSuchThing`, which is reported as an AttributeError. A good-source test proves forward and self references are not flagged. `MIN_OBJECTS = 2000` and an empty-walk test keep the count guard. The review findings (cached functions, 3.9 grammar) are in the code. The module import test and the whole-package annotation test pass. |
| 4 | Starting the app on an older Python shows a clear message naming the required version, not a traceback (PY-03) | VERIFIED | `kicad_lib_manager.py` calls `_pyversion.require()` first in `main()` and imports `startup` only afterwards. `_pyversion.py` is ASCII only and stdlib only, with no f-strings or annotations. On an old version it writes one line to stderr (skipped when stderr is None), shows a `ctypes` `MessageBoxW` (title "KiCad Library Manager", error icon) only on win32 with failures swallowed, and exits with code 1. I ran the real entry file in a subprocess with `sys.version_info` faked to 3.11.3 and the platform set to Linux, so no box could open. It printed `KiCad Library Manager needs Python 3.14 or newer. This is Python 3.11.3. Install Python 3.14 from python.org, then start the app again.` and exited with code 1. Importing `_pyversion` alone loads only `kicad_lib_manager` and `kicad_lib_manager._pyversion`, not PySide6; the package `__init__.py` is empty. The owner's manual check on real Python 3.11.3 passed on 2026-12-05 (console line, Windows box, red stop icon). |

**Score:** 4/4 truths verified (0 present, behavior-unverified)

### Decisions D-01 to D-06

| Decision | Status | Evidence |
|----------|--------|----------|
| D-01 message and box | Honoured | See truth 4. |
| D-02 check runs before the package import, tested by faking the version, no real box | Honoured | `tests/test_python_minimum.py` covers the text, exit 1, the box on win32 only, a box failure ignored, a console failure ignored, the pythonw case, and 3.14 and newer passing through. The old-syntax test, the stdlib-only import test and the import-isolation subprocess test are present. The autouse `_no_real_windows_box` guard in `conftest.py` fails any test that reaches the real box. |
| D-03 undefined-name gate with annotationlib, no ruff | Honoured | See truth 3. |
| D-04 remove 3.10-3.13 branches | Honoured | See "Leftover branches" below. |
| D-05 docs say 3.14 | Honoured | See truth 2. |
| D-06 pyproject `[project]`, agreement tests | Honoured | See truths 1 and 2. |

### Leftover branches (grep of the package, scripts and tests)

- `sys.version_info` appears only in `_pyversion.py`, which is the guard itself.
- `onerror=` is gone. Every `shutil.rmtree` call uses `onexc=`: `collection.py`, `fsutil.py`, `scripts/catalog/wurth_to_catalog.py`, `scripts/split/build_tool_repo.py`, `scripts/split/cutover_collection.py`, `tests/gitfixtures.py` and `tests/test_atomic_uat.py`. The `test_split_export.py` fake `rmtree` takes `onexc`.
- No `(3, 1x)` tuples, `python_version`, `sys.version` or `env-py311` references remain in code. In tests, `tomllib` is imported plainly with no `importorskip`. In `tests/README.md` the `tomllib` skip line and the zipfile-feature skip line are removed.
- The 3.11-syntax regex test in `tests/test_sexpr.py` is removed.
- `Severity` in `models.py` is `class Severity(StrEnum)` with the same four values. The `__str__` workaround is gone, and `tests/test_models.py` gains a test for the string and format output.
- `from __future__ import annotations` in `importer/migration/symbols.py` is deliberate. It is older than this phase, and the gate documents it.
- The `importer/package.py` zstd comment was reworded to a true reason (the optional `compression.zstd` module), not a version claim.

### Requirements Coverage

| Requirement | Description | Status | Evidence |
|-------------|-------------|--------|----------|
| PY-01 | pyproject declares `>=3.14`, dependencies and dev group; README states it | SATISFIED | Truth 1. |
| PY-02 | PROJECT.md and CLAUDE.md say 3.14; the 3.10 check is replaced by an undefined-name check that still catches G-13-1-a | SATISFIED | Truths 2 and 3. |
| PY-03 | An older Python shows a clear message, not a traceback | SATISFIED | Truth 4. |

No orphaned requirements. REQUIREMENTS.md maps only PY-01 to PY-03 to Phase 20.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| The guard, the gate, models, manifests, markers, docs and help tests | `env/Scripts/python.exe -m pytest -n 0 -q -p no:cacheprovider` on `test_python_minimum`, `test_annotations_resolve`, `test_models`, `test_manifests`, `test_markers`, `test_docs_split` and `test_help_dialog` | 224 passed | PASS |
| The real entry file on a faked 3.11.3 (Linux, so no box) | `runpy.run_path("kicad_lib_manager.py")` in an isolated subprocess | One sentence on stderr, exit 1 | PASS |
| The guard imports without the app or PySide6 | Isolated import of `kicad_lib_manager._pyversion` | Only the package and `_pyversion` loaded | PASS |
| Quick suite, run by the orchestrator just before this | `env/Scripts/python.exe -m pytest -q -p no:cacheprovider` | 6416 passed, 4 skipped (within the skip budget of 10) | PASS (reported, not re-run) |

### Probe Execution

None declared by the phase. SKIPPED.

### Anti-Patterns Found

None. The phase's changed code has no `TBD`, `FIXME` or `XXX` markers and no stubs. The guard module does real work, and the tests exercise it.

### Advisory notes (not gaps)

- `.planning/PROJECT.md` "Active" section still lists `[ ] Python 3.14 minimum declared in pyproject and the README`. The earlier completed v3.0 items (catalog, table model, menus) are also still unticked there. This looks like milestone-level bookkeeping and has no effect on the goal. It can be ticked when the milestone is closed.
- The guard's old-syntax test checks the 3.7 grammar. The guard files are written so a 3.7+ interpreter can parse them. That is more conservative than needed and harmless.

### Human Verification Required

None. The owner ran the entry file on real Python 3.11.3 on 2026-12-05 and saw the console line and the Windows box (title "KiCad Library Manager", red stop icon, full sentence). Exit code 1 was confirmed by the scripted check in 20-05 and again here.

### Gaps Summary

No gaps. All four ROADMAP success criteria and decisions D-01 to D-06 hold in the code. The minimum is declared once in pyproject and checked by tests against the requirements files, README, CLAUDE.md, PROJECT.md, the User Guide and CI. The 3.10-3.13 branches are gone, and `Severity` is a `StrEnum`. The old-Python guard works from the real entry file and imports nothing of the app. The undefined-name gate uses `annotationlib` VALUE and is proven by a meta-test to catch the G-13-1-a class of bug.

---

_Verified: 2026-12-05_
_Verifier: Claude (gsd-verifier)_
