---
phase: 21-windows-installer-and-release
plan: 03
subsystem: packaging
tags: [selftest, scan-cache, frozen-signature, app-dir, pyinstaller-prep]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-02: selftest.py (one offscreen check), running_marker.held(), procs.strip_bundle_from_path"
provides:
  - "scan_cache._code_signature(): frozen branch, sha256('frozen|' + _build_info.SCAN_CODE_HASH), '' when missing"
  - "collection._app_dir(frozen=None, executable=None); APP_DIR = _app_dir()"
  - "selftest: --selftest-dir, --selftest-expect-reuse, --selftest-expect-no-git and the checks signature, reuse, icon, guide, git, modules, marker"
affects: [21-04, 21-05, 21-06, 21-07, 21-08, 21-09, 21-10, 21-11, 21-12]

plan_head_before: b439e17e120c81a33c80b7b73d1899dc24424aed
plan_head_after: 7349dd35b6f29a0ae7e7118dfb0efa3f15af1c42

actuals:
  tokens: 28000
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "the generated _build_info module is only ever read through importlib.import_module inside the frozen branch, so it never joins the source-mode scan hash"
    - "a kept --selftest-dir is written once (its collection folder is only created when missing), so a later run sees unchanged files and can reuse the saved scan"

key-files:
  created: []
  modified:
    - kicad_lib_manager/scan_cache.py
    - kicad_lib_manager/collection.py
    - kicad_lib_manager/selftest.py
    - tests/test_scan_cache.py
    - tests/test_collection.py
    - tests/test_selftest.py

key-decisions:
  - "The frozen signature is sha256('frozen|' + build hash); an empty or non-text hash gives '' so a saved scan is refused, as in a source run that cannot read its files"
  - "The selftest's second pass carries the reuse, icon and guide checks in one callback run while that window is still open; git, modules and marker follow after it"
  - "No headless import in the selftest (Q4): the module check proves the importer is inside the frozen build, tests/test_install_e2e.py covers its behaviour"

requirements-completed: [PKG-04]

coverage:
  - id: D1
    description: "A frozen build's saved-scan signature is never empty, is stable for one build's hash and changes when the scan code (its build hash) changes; without build info it is empty"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_scan_cache.py#test_frozen_signature_comes_from_the_build_hash"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_frozen_signature_changes_with_the_scan_code"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_frozen_signature_is_empty_without_build_info"
        status: pass
    human_judgment: false
  - id: D2
    description: "A saved scan written by one process of a frozen build is reused by the next process; the generated build info never joins the source hash"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_scan_cache.py#test_frozen_saved_scan_is_reused_by_the_next_process"
        status: pass
      - kind: unit
        ref: "tests/test_scan_cache.py#test_build_info_is_not_part_of_the_source_hash"
        status: pass
    human_judgment: false
  - id: D3
    description: "--selftest reuses the saved scan on its second pass, keeps and reuses a --selftest-dir across runs, and fails with 'reuse:' on a new folder when reuse is expected"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_second_pass_reuses_the_saved_scan"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_selftest_dir_is_kept_and_reused"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_expect_reuse_fails_on_a_new_folder"
        status: pass
    human_judgment: false
  - id: D4
    description: "--selftest checks icon, User Guide text, Git through procs (or its absence with --selftest-expect-no-git), every module importing, and the running-app marker when frozen on Windows, each failure one line"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_selftest.py#test_full_selftest_passes_from_source"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_icon_failure_is_reported"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_missing_git_fails_unless_expected"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_module_check_names_the_module_that_fails"
        status: pass
      - kind: unit
        ref: "tests/test_selftest.py#test_frozen_windows_run_holds_the_marker_check"
        status: pass
    human_judgment: false
  - id: D5
    description: "Frozen, the install folder (the exe's folder, not only _internal) is refused as a new collection; from source APP_DIR stays the repository"
    requirement: PKG-04
    verification:
      - kind: unit
        ref: "tests/test_collection.py#test_app_dir_is_the_exe_folder_when_frozen"
        status: pass
      - kind: unit
        ref: "tests/test_collection.py#test_app_dir_is_the_repository_from_source"
        status: pass
    human_judgment: false
  - id: D6
    description: "The real frozen build's signature equals the build script's hash and the frozen selftest passes on a clean machine"
    requirement: PKG-04
    verification: []
    human_judgment: true
    rationale: "The generated _build_info and the frozen app come from plans 21-06 onward; this plan proves the rules behind a fake _build_info and from source"

duration: 25 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 03: Frozen scan signature and the full selftest Summary

**A frozen build hashes the build script's `SCAN_CODE_HASH` for its saved-scan signature (stable per build, never joined to the source hash), and `--selftest` now proves start, scan, signature, saved-scan reuse across passes and runs, icon, User Guide, Git through procs and every module importing, with the frozen `APP_DIR` being the exe's folder**

## Performance

- **Duration:** 25 min
- **Started:** 2026-12-05T17:57:00Z
- **Completed:** 2026-12-05T18:25:00Z
- **Tasks:** 2
- **Files modified:** 6 (0 created, 6 modified)

## Accomplishments

- Frozen signature: `_code_signature()` (still `lru_cache`d) returns, when `sys.frozen` is set, `sha256("frozen|" + SCAN_CODE_HASH)` with the value read through `importlib.import_module("kicad_lib_manager._build_info")`; a missing module, a missing attribute, an empty value or a non-text value gives `""`, so `load_fresh` refuses the saved scan exactly as it does today for an empty signature. The source branch is unchanged, and `_build_info` is never reached by a relative import, so a generated file in the package leaves the source hash alone (tested on a package copy).
- Selftest check list, in order (one count each): `start`, `scan` (1 symbol and 1 footprint library), `signature` (non-empty), `reuse` (the second window's log holds `Showing the saved scan`), `icon` (`app_icon.load_app_icon()`), `guide` (the User Guide opens with more than 500 characters), `git` (`catalog.ops.net_status(collection).refusal` is None, or with `--selftest-expect-no-git` it must be a refusal), `modules` (every module imports; from `_build_info.MODULES` when frozen, from the package files otherwise), and `marker` (frozen on Windows only: `running_marker.held()`). A source run counts 8. The first failure ends the run with `selftest failed: <check>: <detail>`.
- Options: `--selftest-dir DIR` keeps the work folder (created when missing, its collection written once, never deleted); `--selftest-expect-reuse` makes the first pass itself require `Showing the saved scan` (detail: the log's `No saved scan...` or `The saved scan...` line, else `no saved-scan line`). Two runs on one DIR keep the collection files' modification times and the second reuses the first's scan.
- `collection._app_dir(frozen, executable)`: the exe's folder (resolved) when frozen, the repository otherwise; `APP_DIR = _app_dir()`, so `check_new_collection` and `create_collection` refuse the whole install folder, not only `_internal`.
- Tests added: 7 in `tests/test_scan_cache.py` (9 cases, the empty-build-info test has 4), 12 in `tests/test_selftest.py`, 2 in `tests/test_collection.py`.

## Task Commits

1. **Task 1: frozen scan signature and saved-scan reuse in the selftest** - `d4e5536` (feat)
2. **Task 2: icon, guide, git, modules and marker checks; frozen APP_DIR** - `7349dd3` (feat)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and `.planning/state.json` (plain `git commit`).

The tasks are `tdd="true"`: the RED run came first for each (the frozen-signature tests, the `DIR_OPTION` tests failed before the code), then the code made them pass.

## Files Created/Modified

- `kicad_lib_manager/scan_cache.py` - the frozen branch of `_code_signature()` (CRLF kept)
- `kicad_lib_manager/collection.py` - `_app_dir()` and `APP_DIR` (CRLF kept)
- `kicad_lib_manager/selftest.py` - options, `_pass`, the new checks and helpers
- `tests/test_scan_cache.py`, `tests/test_collection.py`, `tests/test_selftest.py` - tests

## Decisions Made

- The saved-scan signature of a frozen build is derived from the build hash with a `frozen|` prefix, so it can never equal a source-mode hash.
- The reuse, icon and guide checks run in one callback of the second pass (the guide needs that window open); the first failure still decides the line, in the plan's order.
- Q4: no headless import inside the selftest; the module check proves the importer is part of the build.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The new autouse cache-clearing fixture broke tests that replace `_code_signature` by a lambda**
- **Found during:** Task 1 (first GREEN run)
- **Issue:** `test_wrong_format_and_other_code_are_a_different_version` monkeypatches `scan_cache._code_signature` with a lambda; the fixture's teardown called `cache_clear()` on whatever the name held.
- **Fix:** the fixture keeps the real function in a local and clears that one at both ends.
- **Files modified:** `tests/test_scan_cache.py`
- **Verification:** `tests/test_scan_cache.py` passes (76 passed with the selftest module).
- **Committed in:** `d4e5536`

**2. [Rule 2 - Missing critical] Extra tests beyond the plan's list**
- **Issue:** the plan's behaviour block did not cover the guide failure line, the `--selftest-expect-no-git` refusal when Git is found, or the frozen run's marker check, which would have left those branches untested.
- **Fix:** added `test_short_guide_is_reported`, `test_found_git_fails_when_none_is_expected` and `test_frozen_windows_run_holds_the_marker_check` (a fake frozen state: build info with `MODULES` and `SCAN_CODE_HASH`, `running_marker.held` replaced).
- **Files modified:** `tests/test_selftest.py`
- **Committed in:** `7349dd3`

---

**Total deviations:** 2 auto-fixed (1 bug in a new test fixture, 1 added coverage)
**Impact on plan:** None on behaviour.

## Issues Encountered

- Two quick-gate runs with `-x` stopped at a timing test that passes alone (`tests/test_install_verify.py::test_elsewhere_real_stock`, 5 s bound; `tests/test_isolation.py::test_hung_test_fails_naming_it`); those runs took 497 s and 530 s because the machine was busy with other work. The third run, after the load ended, was green: 6493 passed, 4 skipped in 184.81 s (the skips are the symlink-privilege and real-KiCad-config ones, within the budget of 10). Neither failing test touches code this plan changed.
- `file` reports the CRLF files correctly, but `grep`/`cat -A` in this shell hide the carriage returns; line endings were counted through Python (scan_cache.py 729/729, test_scan_cache.py 749/749, collection.py 626/626, test_collection.py 873/873 CRLF; the selftest files LF).

## Known Stubs

None.

## Threat Flags

None (the plan's threat model covers the build hash trust and the install-folder refusal; the selftest only uses its own scratch folders, and its Git check runs `git --version` through procs).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The generated `_build_info.py` (`VERSION`, `SCAN_CODE_HASH`, `BUILD_STAMP`, `COMMIT`, `MODULES`) is written by plan 21-06's build script; `SCAN_CODE_HASH` must be non-empty there (T-21-09) and `MODULES` must list every module the selftest should import.
- A frozen CI step can run `--selftest --selftest-dir D` twice (the second with `--selftest-expect-reuse`) to prove the reuse across processes, and `--selftest-expect-no-git` on the clean-machine run.

## Self-Check: PASSED

- Modified files exist on disk (`scan_cache.py`, `collection.py`, `selftest.py` and the three test modules).
- Commits `d4e5536` and `7349dd3` are ancestors of HEAD.
- Acceptance criteria re-run: `import_module("kicad_lib_manager._build_info")` once in scan_cache.py; no relative `_build_info` import; both option strings in selftest.py; the five frozen-signature tests and the four selftest tests present; `def _app_dir` once and `APP_DIR = _app_dir()` once; `_module_names` and `_check_modules` defined; CRLF kept in the four CRLF files; the pre-publish scan was clean before each commit.

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-05*
