---
phase: 20-python-3-14-minimum
plan: 01
subsystem: startup
tags: [python-version-guard, entry-file, ctypes-messagebox, pytest-guards]

requires:
  - phase: 19
    provides: the autouse dialog guards in tests/conftest.py that the new Windows-box guard copies
provides:
  - "kicad_lib_manager/_pyversion.py: MINIMUM (3, 14), message(), show_box(), require(); ASCII, LF, old-Python syntax, stdlib only"
  - "kicad_lib_manager.py main() runs the version check before anything of the app is imported"
  - "autouse conftest guard _no_real_windows_box and tests/test_python_minimum.py"
affects: [20-02, 20-03, 20-04, 20-05]

actuals:
  tokens: 4800
  tasks: 3
  commits: 3
plan_head_before: 14f909c78895d6e0cb619ebcb6fac95c22586574
plan_head_after: 7e8bdf5e286f4bdfda1d1cb05a8610bdc500559e

tech-stack:
  added: []
  patterns:
    - "A version guard module with injectable version, platform, stream, box and exit, so no test needs a second interpreter"
    - "Old-Python grammar guard: ASCII bytes + ast feature_version=(3, 7) + a forbidden-node walk"

key-files:
  created:
    - kicad_lib_manager/_pyversion.py
    - tests/test_python_minimum.py
  modified:
    - kicad_lib_manager.py
    - tests/conftest.py
    - tests/test_layering.py
    - tests/README.md

key-decisions:
  - "The no_ctypes case of the box-failure test is one parametrize id (setitem ctypes to None) so the test names match the plan's acceptance count"
  - "RED for Task 1 was the import error of the missing module (plan type is execute, not tdd), observed before the module was written"

requirements-completed: [PY-03]

coverage:
  - id: D1
    description: "Started on a Python older than 3.14, the entry file writes one plain ASCII line to stderr, shows the same sentence in a Windows message box (win32 only) and exits with code 1, with no traceback"
    requirement: PY-03
    verification:
      - kind: unit
        ref: "tests/test_python_minimum.py#test_old_python_gets_one_plain_line_a_box_and_exit_one"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_refusal_exits_with_code_one"
        status: pass
    human_judgment: false
  - id: D2
    description: "The check runs in main() before anything of the app is imported; on 3.14 startup.run is reached as before"
    requirement: PY-03
    verification:
      - kind: unit
        ref: "tests/test_python_minimum.py#test_entry_checks_before_importing_the_app"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_entry_stops_before_importing_the_app_on_an_old_python"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_guard_files_import_only_the_standard_library"
        status: pass
    human_judgment: false
  - id: D3
    description: "The guard accepts exactly 3.14.0 and newer, compared as integer tuples; works with no stderr, a broken console, other systems and a failing box"
    requirement: PY-03
    verification:
      - kind: unit
        ref: "tests/test_python_minimum.py#test_older_pythons_are_refused"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_python_3_14_and_newer_pass_through"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_box_failures_are_ignored"
        status: pass
    human_judgment: false
  - id: D4
    description: "The guard files stay ASCII and parse with the Python 3.7 grammar; importing _pyversion loads nothing of the app or PySide6"
    requirement: PY-03
    verification:
      - kind: unit
        ref: "tests/test_python_minimum.py#test_guard_files_use_old_python_syntax"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_guard_import_loads_nothing_of_the_app"
        status: pass
    human_judgment: false
  - id: D5
    description: "No test can show a real Windows message box (autouse guard, no marker turns it off)"
    verification:
      - kind: unit
        ref: "tests/test_python_minimum.py#test_a_real_windows_box_fails_the_test"
        status: pass
    human_judgment: false
  - id: D6
    description: "The visible look of the box on a real old Python start (error icon, OK button, in front) and the console line on a double-click start"
    verification: []
    human_judgment: true
    rationale: "The box is never shown in a test by design; its look needs one start on a Python 3.11 or 3.12 (manual UAT line in the research)"

duration: 8min
completed: 2026-12-04
status: complete
---

# Phase 20 Plan 01: Python version guard Summary

**An old Python gets one plain ASCII sentence, a Windows error box and exit code 1 from `_pyversion.require()`, called first in `main()` before the app is imported, with grammar, import-order and no-real-box tests that run on the one interpreter CI has.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-12-04T20:26:38Z
- **Completed:** 2026-12-04T20:31:00Z
- **Tasks:** 3
- **Files modified:** 6

## Accomplishments

- The sentence as coded: `KiCad Library Manager needs Python 3.14 or newer. This is Python 3.12.4. Install Python 3.14 from python.org, then start the app again.` (running version = first three parts of `sys.version_info`; `3.14` comes from `MINIMUM`).
- The box: `ctypes.windll.user32.MessageBoxW(None, text, "KiCad Library Manager", 0x10 | 0x10000)` (`MB_ICONERROR | MB_SETFOREGROUND`, owner `None`), only on win32, every failure swallowed; stderr is written only when it is not `None` (pythonw) and failures there are swallowed too; then exit code 1.
- The entry's new order: module level imports only `sys` and `from kicad_lib_manager import _pyversion`; `main()` calls `_pyversion.require()` first, then `from kicad_lib_manager.startup import run`, then `sys.exit(run(sys.argv))`.
- Conftest guard `_no_real_windows_box` (autouse, no marker turns it off) replaces `_pyversion.show_box` with a refusal that records the text, raises AssertionError with the nodeid and fails the test at teardown when any text was recorded; `guard.real` keeps the real function for the tests that call it behind a fake `ctypes.windll`.
- Tests added (41 in `tests/test_python_minimum.py`, 19 test functions): message and exit code, entry order via `runpy` with a stub `startup`, the guard's meta-test, version boundary (3.14.0, 3.14.4, 3.15, 4.0 pass; 3.13.0, 3.13.9, 3.12, 3.10, 3.9 sorted-as-text case, 2.7 refused), no stderr, broken console (OSError, UnicodeEncodeError), linux/darwin, four box-failure cases, box arguments, ASCII message, the 3.7-grammar and forbidden-node check (with a catches-new-syntax test), the import allow-list and the subprocess test that importing `_pyversion` loads only `kicad_lib_manager` and `kicad_lib_manager._pyversion`.
- `tests/test_layering.py` has the `"_pyversion": set()` entry; `tests/README.md` has the guard bullet.

## Task Commits

1. **Task 1: Tracer - entry file, guard module, conftest guard, first five tests** - `1112d14` (feat)
2. **Task 2: Every edge of the guard** - `5b8429d` (test)
3. **Task 3: Old-Python grammar, import isolation, layering entry, README bullet** - `7e8bdf5` (test)

**Plan metadata:** the docs commit that carries this SUMMARY.

## Files Created/Modified

- `kicad_lib_manager/_pyversion.py` - the version check (new, LF, ASCII, old syntax)
- `kicad_lib_manager.py` - main() runs the check before importing startup (CRLF kept)
- `tests/test_python_minimum.py` - the guard tests (new, LF)
- `tests/conftest.py` - the `_no_real_windows_box` autouse guard (CRLF kept)
- `tests/test_layering.py` - `_pyversion` in ALLOWED (CRLF kept)
- `tests/README.md` - the guard bullet (CRLF kept)

## Decisions Made

- The `no_ctypes` box-failure case is a parametrize id of `test_box_failures_are_ignored` (a `None` marker means `sys.modules["ctypes"] = None`), keeping the plan's nine test names and its acceptance count exact.
- Verification run: quick gate `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`: 6404 passed, 4 skipped (all four are the existing "needs symlink privilege / real KiCad config" skips; none from the new file), 43 corpus tests deselected.

## Deviations from Plan

None - plan executed exactly as written. (The plan frontmatter is `type: execute`, so the RED/GREEN commit gate does not apply; the Task 1 RED state was the `ImportError: cannot import name '_pyversion'` observed before the module existed, and tests and code went into one commit per task.)

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None - the only new surface is the `MessageBoxW` call with a constant title, an integer-built text and constant flags, as the plan's threat model (T-20-03) describes.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- 20-02 can delete the 3.10 grammar test of `tests/test_annotations_resolve.py`; the narrower guard-file grammar test is in place here.
- Manual UAT line left for the phase verifier: start the app with a Python 3.11 or 3.12 (one plain line, and on a double-click a box with the same text, exit code 1).

## TDD Gate Compliance

Not a `type: tdd` plan; the gate is not enforced.

## Self-Check: PASSED

- FOUND: kicad_lib_manager/_pyversion.py, tests/test_python_minimum.py
- FOUND commits: 1112d14, 5b8429d, 7e8bdf5
- All acceptance criteria of the three tasks re-run and passing; quick gate green.

---
*Phase: 20-python-3-14-minimum*
*Completed: 2026-12-04*
