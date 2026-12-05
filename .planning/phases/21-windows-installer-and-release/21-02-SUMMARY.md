---
phase: 21-windows-installer-and-release
plan: 02
subsystem: packaging
tags: [selftest, running-marker, mutex, path-hygiene, entry, pyinstaller-prep]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-01: _version.py, notices, the displayed name"
provides:
  - "kicad_lib_manager/selftest.py: run(argv) -> int, the --selftest mode (offscreen, own scratch folders, one result line, exit 0/1)"
  - "kicad_lib_manager/running_marker.py: MUTEX_NAME, create(platform=None), held()"
  - "procs.strip_bundle_from_path(environ=None, bundle=None) -> list[str]"
  - "LogPanel.plain_text()"
  - "autouse conftest guard _no_real_running_marker"
affects: [21-03, 21-04, 21-05, 21-06, 21-07, 21-08, 21-09, 21-10, 21-11, 21-12]

plan_head_before: baa1e4f5bb6f91ba2f1e9e6484b39086bdf57faa
plan_head_after: 49353f4fb38bb9efff314ac1d0701cfbf507000d

actuals:
  tokens: 7000
  tasks: 2
  commits: 3

tech-stack:
  added: []
  patterns:
    - "a win32-only ctypes call that never raises (app_icon shape) holds the named mutex for the life of the process"
    - "the selftest seeds the scratch root and the KiCad footprint folder before the window exists, so no folder dialog can open"
    - "the entry file stays old-Python readable; new imports in main() use the from kicad_lib_manager.X import name form"

key-files:
  created:
    - kicad_lib_manager/selftest.py
    - kicad_lib_manager/running_marker.py
    - tests/test_selftest.py
    - tests/test_running_marker.py
  modified:
    - kicad_lib_manager.py
    - kicad_lib_manager/procs.py
    - kicad_lib_manager/widgets/log_panel.py
    - tests/conftest.py
    - tests/test_procs.py
    - tests/test_layering.py
    - tests/test_python_minimum.py
    - tests/README.md

key-decisions:
  - "main() order is require, strip_bundle_from_path, create the running marker, the --selftest branch, then startup.run (orchestrator decision 4)"
  - "The selftest has one check (the scan found 1 symbol library and 1 footprint library); the result line counts checks, so a pass reads 'selftest passed: 1 checks'"
  - "The selftest reads the collection folder names from collection.py (the Custom-literal guard allows the literal nowhere else)"

requirements-completed: [PKG-04, PKG-02]

coverage:
  - id: D1
    description: "--selftest starts the real window offscreen on its own scratch collection, scans it, writes one result line and exits 0 or 1"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_selftest_passes_from_source"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_selftest_failure_is_one_line_and_exit_one"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_entry_dispatches_the_selftest"
        status: pass
    human_judgment: false
  - id: D2
    description: "The selftest writes nothing to the user's real settings, KiCad config or collection and removes its temporary folder"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_selftest_touches_no_user_folder"
        status: pass
    human_judgment: false
  - id: D3
    description: "A frozen start removes the bundle folders from PATH (sibling prefix kept, case rule of the system, empty entries kept); a source start changes nothing"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_procs.py#test_strip_removes_the_bundle_entries"
        status: pass
      - kind: unit
        ref: "tests/test_procs.py#test_strip_does_nothing_from_source"
        status: pass
    human_judgment: false
  - id: D4
    description: "The app creates the named mutex Local\\KiCadLibraryManager.Running once at start on Windows, holds it, and never raises; no test creates the real one"
    requirement: PKG-02
    verification:
      - kind: unit
        ref: "tests/test_running_marker.py"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_entry_strips_path_and_creates_the_marker_after_require"
        status: pass
    human_judgment: false
  - id: D5
    description: "The real mutex is seen by the installer's running-app check on the owner's machine"
    requirement: PKG-02
    verification: []
    human_judgment: true
    rationale: "Only the installer plans (21-0x) can read the mutex from outside the process; this plan proves the app side behind a fake ctypes.windll"

duration: 17 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 02: Selftest, PATH hygiene and the running-app marker Summary

**`kicad_lib_manager.py --selftest` starts the real window offscreen on its own temporary collection and exits 0 or 1 with one line; the entry also strips the bundle folders from PATH and creates the `Local\KiCadLibraryManager.Running` mutex before anything starts a child process**

## Performance

- **Duration:** 17 min
- **Started:** 2026-12-05T17:44:00Z
- **Completed:** 2026-12-05T18:01:00Z
- **Tasks:** 2
- **Files modified:** 12 (4 created, 8 modified)

## Accomplishments

- Entry order in `main()`: `_pyversion.require()`, `strip_bundle_from_path()`, `create_running_marker()`, then `selftest.run(sys.argv)` when `--selftest` is among the arguments, otherwise `startup.run(sys.argv)`. The file stays old-Python readable (the Phase 20 grammar guard passes); the docstring Usage line names `[--selftest [--selftest-report FILE]]`.
- `selftest.run(argv)`: sets `QT_QPA_PLATFORM=offscreen`, makes `kicad-libmgr-selftest-*` in the temp folder with `collection/` (one `Atomic_Device.kicad_sym` with symbol `R_Selftest` linking `Atomic_Footprints:R_0402`, one `R_0402.kicad_mod`, an empty `3DModels/`), `scratch/` and `scratch/kicad-footprints/`; applies the scratch root and saves the footprint folder before the window exists (no folder dialog can open); builds the window through `startup.start_window` with `--library-root` and `--scratch-root`; waits for the scan (50 ms poll, 90 s cap); checks the log holds `Found 1 symbol libraries, 1 footprint libraries.`; closes the window; deletes the work folder. One line goes to stderr (when there is one) and to the `--selftest-report` file: `selftest passed: N checks` or `selftest failed: <check>: <detail>` (checks `start`, `scan`, `crash`). Exit 0 or 1. A real run from source printed `selftest passed: 1 checks`.
- PATH rule: a frozen start removes every PATH entry equal to or under `sys._MEIPASS` (compared as `normcase(abspath)`, so letter case is ignored on Windows only), keeps a sibling folder whose name only starts with the same text and keeps empty entries; a source start returns `[]` and changes nothing.
- Marker: `running_marker.create()` calls `CreateMutexW(None, False, "Local\\KiCadLibraryManager.Running")` on win32 only, keeps the handle in a module variable for the life of the process, returns False elsewhere or on any failure and never raises; `held()` reports it.
- Guard: autouse `_no_real_running_marker` replaces `running_marker.create` with a recorder; the module's tests call `.real` behind a fake `ctypes.windll`. `running_marker` is a Qt-free leaf in `tests/test_layering.py`; `tests/README.md` has the new section `## Windows state and the network stay out`.
- Tests added: `tests/test_selftest.py` (7), `tests/test_running_marker.py` (7 cases), four in `tests/test_procs.py`.

## Task Commits

1. **Task 1: tracer - `--selftest` through the real entry** - `05d2ff5` (feat)
2. **Task 2: PATH strip and the running-app marker** - `fc6ee43` (feat)
3. **Fix found by the quick gate: selftest uses the collection folder names** - `49353f4` (fix)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md and `.planning/state.json` (plain `git commit`).

The tasks are `tdd="true"` inside a `type: execute` plan, so each task is one commit with its tests. RED was run first each time: the new test modules failed at collection because `selftest` / `running_marker` / `strip_bundle_from_path` did not exist.

## Files Created/Modified

- `kicad_lib_manager/selftest.py` - the `--selftest` mode
- `kicad_lib_manager/running_marker.py` - the named mutex
- `kicad_lib_manager/procs.py` - `strip_bundle_from_path`
- `kicad_lib_manager.py` - the new `main()` order and Usage text
- `kicad_lib_manager/widgets/log_panel.py` - `plain_text()`
- `tests/conftest.py`, `tests/test_layering.py`, `tests/README.md` - guard, layering entry, doc section
- `tests/test_selftest.py`, `tests/test_running_marker.py`, `tests/test_procs.py` - tests
- `tests/test_python_minimum.py` - the pinned import list of `main()`

## Decisions Made

- The result line counts checks; the selftest has one check today, so a pass reads `selftest passed: 1 checks` (the plan fixes the wording `N checks`).
- `selftest._write_collection` imports `collection` inside the function (stdlib-only module level, so `QT_QPA_PLATFORM` is set before PySide6 loads; `collection` is Qt-free anyway).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] tests/test_python_minimum.py pinned the old import list of main()**
- **Found during:** Task 2
- **Issue:** `test_guard_files_import_only_the_standard_library` asserted that the imports directly in `main()` are exactly `kicad_lib_manager.startup:run`; the plan puts the PATH-strip and marker imports there, so the pin failed.
- **Fix:** The pin now lists `procs:strip_bundle_from_path`, `running_marker:create`, `startup:run` in order; the "require first, before every import" assertion is unchanged.
- **Files modified:** `tests/test_python_minimum.py` (not in the plan's file list)
- **Verification:** `tests/test_python_minimum.py` passes; the `runpy` order tests pass.
- **Committed in:** `fc6ee43`

**2. [Rule 1 - Bug] The selftest wrote the literal `Custom` that only collection.py may hold**
- **Found during:** quick gate after Task 2 (`tests/test_custom_literals.py::test_no_custom_literal[selftest.py]`)
- **Issue:** `_write_collection` built `Custom/Symbols/...` from string literals.
- **Fix:** It reads `OWN_DIR`, `SYMBOLS_DIR`, `FOOTPRINTS_DIR`, `MODELS_DIR` and `SHARED_FOOTPRINT_LIBRARY` from `collection.py`.
- **Files modified:** `kicad_lib_manager/selftest.py`
- **Verification:** `tests/test_custom_literals.py`, `tests/test_selftest.py` and `tests/test_layering.py` pass; the whole quick gate is green.
- **Committed in:** `49353f4`

---

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug)
**Impact on plan:** None on behaviour; the first was a pinned test that follows the plan's own entry order.

## Issues Encountered

- The first quick-gate run (with `-x`) stopped at the Custom-literal failure after 6014 passes; the second run was complete.
- `grep -cF` with a doubled backslash returned 0 for the `MUTEX_NAME` acceptance line in this shell although the file holds `MUTEX_NAME = "Local\\KiCadLibraryManager.Running"`; the same check through Python counts 1.
- Running the entry from source with `--selftest` also creates the real mutex for the few seconds the process lives (the entry's normal order); Windows removed it at exit.

## Known Stubs

None.

## Threat Flags

None (the new surface is the one in the plan's threat model: a named mutex, PATH edit, selftest scratch folders).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The frozen build (21-06 on) can run `KiCad Library Manager.exe --selftest --selftest-report <file>` and read exit code and one line; the installer plans can look for the mutex `Local\KiCadLibraryManager.Running` (`running_marker.MUTEX_NAME`).
- Quick gate before the docs commit: 6469 passed, 4 skipped (budget 10), 167 s.

## Self-Check: PASSED

- Created files exist on disk (selftest.py, running_marker.py, test_selftest.py, test_running_marker.py).
- Commits `05d2ff5`, `fc6ee43` and `49353f4` are ancestors of HEAD.
- All acceptance criteria of both tasks were re-run and pass (the `MUTEX_NAME` line through Python, see Issues Encountered); the pre-publish scan was clean before each commit.

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-05*
