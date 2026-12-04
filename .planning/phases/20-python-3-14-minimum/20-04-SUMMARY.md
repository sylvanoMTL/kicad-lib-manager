---
phase: 20-python-3-14-minimum
plan: 04
subsystem: python-compat
tags: [pyproject, requires-python, dependency-groups, docs, agreement-tests]

requires:
  - phase: 20-01
    provides: "kicad_lib_manager/_pyversion.py with MINIMUM = (3, 14) and tests/test_python_minimum.py"
  - phase: 20-03
    provides: "the pre-3.14 code paths removed"
provides:
  - "pyproject.toml [project] (requires-python >=3.14, PySide6==6.12.0) and [dependency-groups] dev (the four pytest pins)"
  - "agreement tests that fail when pyproject, the guard's MINIMUM, the requirements files, the docs or CI disagree"
  - "README, CLAUDE.md, PROJECT.md and the User Guide naming Python 3.14 as the minimum"
affects: [20-05]

actuals:
  tokens: 9000
  tasks: 2
  commits: 2
plan_head_before: b3c5803b21d1225b2897d4f027dcbad7ab4d19d2
plan_head_after: 97030f5

tech-stack:
  added: []
  patterns:
    - "Every expected minimum string in a doc test is derived from requires-python, never typed twice"

key-files:
  created: []
  modified:
    - pyproject.toml
    - tests/test_python_minimum.py
    - tests/test_manifests.py
    - tests/test_markers.py
    - tests/README.md
    - README.md
    - CLAUDE.md
    - .planning/PROJECT.md
    - kicad_lib_manager/widgets/help_dialog.py

key-decisions:
  - "pyproject has no build-system table, no authors and no URL: nothing installs the repository, requirements*.txt stay the install route"
  - "requires-python must be exactly >=M.m; the test parses it as an integer tuple and compares it with _pyversion.MINIMUM"
  - "Pins are compared as exact name==version strings between pyproject and the requirements files"

requirements-completed: [PY-01, PY-02]

duration: 25min
completed: 2026-12-04
status: complete
---

# Phase 20 Plan 04: pyproject minimum and docs Summary

**pyproject.toml declares `requires-python = ">=3.14"` with the PySide6 pin and a dev group, and tests tie it to the guard, the requirements files, README, CLAUDE.md, PROJECT.md, the User Guide and CI.**

## Performance

- **Tasks:** 2 of 2
- **Files modified:** 9
- **Commits:** 9d63a43 (task 1), 97030f5 (task 2)

## Accomplishments

- pyproject tables as written:
  - `[project]`: `name = "kicad-lib-manager"`, `version = "3.0.0"`, a one-line description, `requires-python = ">=3.14"`, `dependencies = ["PySide6==6.12.0"]`.
  - `[dependency-groups]`: `dev` = `pytest==9.1.1`, `pytest-qt==4.5.0`, `pytest-xdist==3.8.0`, `pytest-timeout==2.4.0`.
  - `[tool.pytest.ini_options]` unchanged; no `[build-system]`.
- Optional pip check: `env/Scripts/python.exe -m pip install --dry-run --no-deps --group dev` parsed the group (pip 26.0.1) and reported the four pins as already satisfied; nothing was installed.
- Tests (tests/test_python_minimum.py): `test_pyproject_declares_the_minimum`, `test_pyproject_pins_match_requirements`, `test_docs_name_the_minimum`, `test_docs_drop_the_old_minimum`, with helpers `_pyproject`, `_requirement_lines`, `_minimum_from_pyproject`. Each was seen failing first (no `[project]` table, docs still at 3.10).
- tests/test_manifests.py: `test_pyproject_is_pytest_config_only` became `test_pyproject_keeps_the_pytest_config` (tables `project`, `dependency-groups`, `tool`). `tomllib` is a plain top-level import in it and in tests/test_markers.py; the skip bullet is gone from tests/README.md.
- Doc lines: README minimum sentence; CLAUDE.md Python Environment bullet, `_pyversion.py` structure line and the `_no_real_windows_box` clause; PROJECT.md Tech stack line, the env-py311 clauses (now "no longer exists (checked 2026-12-04)"), the Phase 13 item and the annotationlib sentence; User Guide Requirements page (`<b>Python 3.14</b> or newer`, `pip install -r requirements.txt`, `py -3.14 -m venv env`).

## Deviations from Plan

None - plan executed exactly as written.

## Verification

- Task 1 command: 99 passed. Task 2 command: 191 passed; prepublish scan clean on every changed file before each commit.
- Quick gate before this commit: 6413 passed, 4 skipped (symlink privileges, real KiCad config), 43 corpus deselected, 108 s.
- CRLF kept in pyproject.toml, README.md, CLAUDE.md, PROJECT.md, help_dialog.py, tests/test_manifests.py, tests/test_markers.py and tests/README.md; tests/test_python_minimum.py stays LF.
- requirements.txt, requirements-dev.txt and .github/workflows/ci.yml unchanged.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- 9d63a43 and 97030f5 are on main; every file listed under key-files exists.
