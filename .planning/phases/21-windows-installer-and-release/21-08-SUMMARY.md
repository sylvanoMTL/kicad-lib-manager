---
phase: 21-windows-installer-and-release
plan: 08
subsystem: packaging
tags: [nuitka, compiled-detection, selftest, notices, app-dir, path]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-02 procs.run_process, running_marker, the entry's start order; 21-03 scan_cache frozen signature, selftest checks, collection._app_dir; 21-01 notices.py and THIRD-PARTY-NOTICES.txt"
provides:
  - "the one compiled detection: \"__compiled__\" in globals(), in scan_cache._code_signature and selftest._run_checks only"
  - "selftest checks notices (every run) and folder (compiled): 9 checks from source, 11 compiled on Windows"
  - "collection._app_dir() without a frozen branch"
  - "THIRD-PARTY-NOTICES.txt for a Nuitka build"
  - "tests/test_compiled_detection.py, the guard against a second freeze-tool detection"
affects: [21-09, 21-10, 21-11, 21-12]

plan_head_before: 7696c9f473ae7d6203327077b7212f66f408e1a9
plan_head_after: 83e75e21fc44fcddcd7768c309116afce76e92a2

actuals:
  tokens: 9600
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "a compiled module is faked in a test with monkeypatch.setattr(<module>, \"__compiled__\", True, raising=False), because a module's globals are its attributes"
    - "an AST test over the package and the entry file keeps a banned detection (sys.frozen, sys._MEIPASS, sys.executable) from coming back"

key-files:
  created:
    - tests/test_compiled_detection.py
  modified:
    - kicad_lib_manager/scan_cache.py
    - kicad_lib_manager/selftest.py
    - kicad_lib_manager/notices.py
    - kicad_lib_manager/procs.py
    - kicad_lib_manager.py
    - kicad_lib_manager/collection.py
    - kicad_lib_manager/resources/notices/THIRD-PARTY-NOTICES.txt
    - tests/test_scan_cache.py
    - tests/test_selftest.py
    - tests/test_procs.py
    - tests/test_python_minimum.py
    - tests/test_collection.py
    - tests/test_notices.py

key-decisions:
  - "The PyInstaller detection is replaced, not kept beside Nuitka's; sys.frozen alone is a source run (tested in scan_cache and in the selftest)"
  - "The entry no longer edits PATH: Nuitka leaves it as it was and PySide6 adds its folder later at its own import; the selftest folder check guards the real invariant (no DLL in a PATH folder of the app)"
  - "In selftest._run_checks the collection module is imported as collection_module because a local variable already holds the scratch collection folder"

requirements-completed: [PKG-07]

coverage:
  - id: D1
    description: "A compiled build's saved-scan signature comes from the build hash, is stable for one build, changes with the scan code and is empty without build info; sys.frozen alone is a source run"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_scan_cache.py#test_compiled_signature_comes_from_the_build_hash"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_compiled_signature_is_empty_without_build_info"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_compiled_saved_scan_is_reused_by_the_next_process"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_sys_frozen_alone_is_a_source_run"
        status: pass
    human_judgment: false
  - id: D2
    description: "The selftest counts 9 checks from source and 11 compiled on Windows; notices names a missing or empty file and, compiled, a file not read from the notices folder; folder fails when APP_DIR is not the exe's folder or a PATH folder of the app holds a DLL"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_full_selftest_passes_from_source"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_notices_check_names_a_missing_file"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_compiled_notices_must_come_from_the_notices_folder"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_folder_check"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_compiled_windows_run_holds_the_folder_and_marker_checks"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_sys_frozen_alone_does_not_switch_the_selftest"
        status: pass
    human_judgment: false
  - id: D3
    description: "The entry runs the Python check, creates the marker and dispatches, editing no PATH; children keep CREATE_NO_WINDOW through procs.run_process"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_entry_creates_the_marker_after_require"
        status: pass
      - kind: unit
        ref: "tests/test_python_minimum.py#test_guard_files_import_only_the_standard_library"
        status: pass
      - kind: unit
        ref: "tests/test_compiled_detection.py#test_entry_imports_nothing_from_procs"
        status: pass
    human_judgment: false
  - id: D4
    description: "No PyInstaller attribute and no sys.executable in the app; the compiled check lives in scan_cache.py and selftest.py only; APP_DIR is the folder above the package in every run"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_compiled_detection.py#test_only_nuitka_detection_is_used"
        status: pass
      - kind: unit
        ref: "tests/test_compiled_detection.py#test_compiled_check_lives_in_two_modules"
        status: pass
      - kind: unit
        ref: "tests/test_collection.py#test_app_dir_is_the_repository_from_source"
        status: pass
    human_judgment: false
  - id: D5
    description: "THIRD-PARTY-NOTICES.txt names Nuitka, the Nuitka Runtime Library Exception and the real Qt file layout, and no PyInstaller or _internal wording"
    requirement: PKG-07
    verification:
      - kind: unit
        ref: "tests/test_notices.py#test_third_party_notice_names_qt_and_the_source"
        status: pass
      - kind: unit
        ref: "tests/test_notices.py#test_third_party_notice_names_no_pyinstaller_folder"
        status: pass
    human_judgment: false
  - id: D6
    description: "The real Nuitka build passes the selftest with 11 checks and its notices come from the shipped folder"
    requirement: PKG-04
    verification: []
    human_judgment: true
    rationale: "This plan builds nothing; the first real build and the compiled selftest are plans 21-09 onward and the owner's checkpoint. The Nuitka licence reading (Assumption A14) is the owner's to accept at the release checkpoint"

duration: 35 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 08: Nuitka-ready detection, selftest checks and notices Summary

**The app tells a Nuitka build from a source run by `"__compiled__" in globals()` in two modules only; the selftest gains the `notices` and (compiled) `folder` checks, the PATH strip and the frozen `APP_DIR` branch are gone, and the notices name Nuitka and the real Qt file layout**

## Performance

- **Duration:** 35 min
- **Tasks:** 3
- **Files modified:** 14 (1 created, 13 modified)

## Accomplishments

- Detection: `scan_cache._code_signature` and `selftest._run_checks` use `"__compiled__" in globals()`; the rest of the compiled branch (import of `kicad_lib_manager._build_info` by name, the `frozen|` prefix, `""` for a missing module, attribute, empty or non-text value) is unchanged. `import sys` left `scan_cache.py` and `collection.py` (no other use). `tests/test_compiled_detection.py` walks the package and the entry file and fails on `sys.frozen`, `sys._MEIPASS`, `sys.executable` (also through `getattr`, `hasattr` or `from sys import`), on the string `_MEIPASS`, on a third module holding the compiled check, and on any import from `procs` in the entry.
- Selftest: the checks are start, scan, signature, reuse, icon, guide, git, modules, notices (9 from source), then, compiled, folder, and on Windows marker (11). `notices` needs the five texts from `notices.read_notices()` non-empty (`CheckFailed("notices", "<name> is missing or empty")`) and, compiled, every file read from `notices.NOTICES_DIR`. `folder` (`_check_install_folder(exe, app_dir, path)`) refuses an `APP_DIR` that is not the exe's folder and any PATH entry at or under it that holds a DLL; a sibling folder with a similar name and an empty entry are ignored.
- Removed: `procs.strip_bundle_from_path`, its `MutableMapping` import, its docstring sentence, its call and import in `main()`, its four tests and `_bundle` helper; the `_app_dir(frozen, executable)` parameters and the frozen branch (`test_app_dir_is_the_exe_folder_when_frozen`). The entry's order is `_pyversion.require()`, the running-marker create, the `--selftest` dispatch, the startup run.
- Notices: section 2 names the Qt DLLs (qt6core.dll, qt6gui.dll, qt6widgets.dll, qt6network.dll, qt6svg.dll) beside the exe and the PySide6 and Shiboken6 `.pyd` modules in the PySide6 and shiboken6 folders; section 3 is "Nuitka" (the runtime library under the AGPL version 3 with the Nuitka Runtime Library Exception version 1.0, the compiler not shipped, the two web addresses); sections 4 and 5 say where python314.dll, the standard library and the Visual C++ runtime files sit. About and the Licences window are unchanged.

## Task Commits

1. **Task 1 (tracer): compiled detection, notices and folder checks in the selftest** - `df4efc0` (feat)
2. **Task 2: the entry and procs stop editing PATH** - `963308a` (refactor)
3. **Task 3: APP_DIR without a frozen branch, Nuitka notices, the detection guard** - `83e75e2` (feat)

**Plan metadata:** the docs commit with this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and `.planning/state.json` (plain `git commit`).

TDD: for each task the new tests were written and run first. RED evidence: Task 1, 14 failures (the renamed compiled-signature tests, `test_sys_frozen_alone_is_a_source_run`, the 9-check count, the notices and folder tests with `AttributeError` on the missing `_check_install_folder`); Task 2, `test_guard_files_import_only_the_standard_library` failed on the pinned imports of `main()` (the entry test of the marker order already passed, because the old strip was a no-op from source); Task 3, `test_only_nuitka_detection_is_used` and the two notices tests failed (`test_app_dir_is_the_repository_from_source` already passed with the old default arguments). Each RED failed on the planned assertion, not on a load error. The tests and code of a task went into one commit, as the plan's atomic task commits.

## Files Created/Modified

See the frontmatter. Line endings kept: `scan_cache.py`, `collection.py`, `kicad_lib_manager.py`, `tests/test_scan_cache.py`, `tests/test_collection.py`, `tests/test_procs.py` CRLF (counted through Python: carriage returns equal the line count after each edit); the other files LF. All CRLF files were edited with the Edit tool.

## Decisions Made

- sys.frozen alone no longer switches anything; two tests keep that.
- The module-level alias `collection_module` in `selftest._run_checks` avoids shadowing by the scratch `collection` folder variable.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The faked compiled run must keep the real PATH**
- **Found during:** Task 1 (writing `test_compiled_windows_run_holds_the_folder_and_marker_checks`)
- **Issue:** emptying PATH in the test would hide Git and make the `git` check fail before `folder` is reached; the DLL case had to add the app's PySide6 folder to the real PATH instead of replacing it.
- **Fix:** the test leaves PATH alone and prepends the fake PySide6 folder for the failing case.
- **Files modified:** tests/test_selftest.py
- **Committed in:** df4efc0

**2. [Rule 1 - Bug] A `\k` escape in a new docstring would have been a SyntaxWarning on Python 3.14**
- **Found during:** Task 3
- **Issue:** the first docstring of `_app_dir` quoted the Windows path `<install>\kicad_lib_manager\<module>.py` with single backslashes, and also named `sys.executable`, which the acceptance count of 0 forbids.
- **Fix:** the docstring describes the layout in words.
- **Files modified:** kicad_lib_manager/collection.py
- **Committed in:** 83e75e2

---

**Total deviations:** 2 auto-fixed (1 blocking test setup, 1 docstring bug). **Impact on plan:** none on behaviour.

## Issues Encountered

- The quick gate (`pytest -x -q --tb=short -p no:cacheprovider`) was green on the first run: 6650 passed, 4 skipped (the symlink-privilege and real-KiCad-config skips, within the budget of 10), 131.63 s. No timing test stopped it.
- The pre-publish scan was clean before each of the three commits (and the SUMMARY commit).

## Known Stubs

None.

## Requirements

PKG-07 (notices, already marked complete) is unchanged in status. PKG-04 is deliberately not marked complete here: "the frozen app behaves like the source app" is only proven by a real Nuitka build and its compiled selftest (D6 above, plans 21-09 onward), so REQUIREMENTS.md keeps it pending.

## Threat Flags

None. T-21-48 (a DLL in a PATH folder of the app) is mitigated by the `folder` check and `test_folder_check`; T-21-49 (a wrong detection) by one expression in two modules and `tests/test_compiled_detection.py`; T-21-50 (the notice) by the Nuitka text from the research addendum and the "not legal advice" sentence kept (Assumption A14 stays the owner's to accept).

## User Setup Required

None.

## Next Phase Readiness

- Plans from 21-09 on can build with Nuitka: `scripts/build_installer.py` must write the generated `_build_info` (`SCAN_CODE_HASH`, `MODULES`) that the compiled branch reads, include `kicad_lib_manager/resources/notices/` (and copy `LICENSE` there) through its `--include-data` options so the compiled `notices` check passes, and run the selftest expecting 11 checks (the old frozen note said 9).
- `scripts/build_installer.py`, `packaging/` and `tests/test_build_installer.py` still describe PyInstaller (21-06, 21-07); their rewrite is the later plans' work, not this one's.

## Self-Check: PASSED

- Created and modified files exist on disk (`tests/test_compiled_detection.py` and the 13 modified files).
- Commits `df4efc0`, `963308a` and `83e75e2` are ancestors of HEAD.
- Acceptance criteria re-run: `"__compiled__" in globals()` once in scan_cache.py and once in selftest.py; both `_check_*` functions defined; `getattr(sys, "frozen"` 0 in scan_cache.py and selftest.py; `spec copies` 0 in notices.py; `strip_bundle_from_path` 0 in the entry, procs.py and the three test files; `MutableMapping` 0 in procs.py; `create_running_marker()` once in the entry; `sys.executable` 0 in collection.py; the notices file holds `Nuitka Runtime Library Exception` and `qt6core.dll`; `-k no_pyinstaller_folder` passes; CRLF and LF kept as listed.

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-05*
