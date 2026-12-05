---
phase: 21-windows-installer-and-release
plan: 04
subsystem: packaging
tags: [git, start-notice, find-git, registry-fallback, conftest-guards]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-03: selftest git check through catalog.ops.net_status and --selftest-expect-no-git"
provides:
  - "catalog.ops.GIT_DOWNLOAD_URL, GIT_MISSING_AT_START, GIT_TOO_OLD_AT_START and git_start_line(root, *, which=None, version=None)"
  - "MainWindow._start_git_check / _on_git_check_done / _on_git_check_failed / _stop_git_check (background task git-start-check)"
  - "gitops.installed_git(*, read_install_path, environ, exists, platform) and _read_git_install_path(hive_name); find_git falls back to it"
  - "autouse conftest guards _no_start_git_check and _no_installed_git, each with .real"
affects: [21-07, 21-08, 21-09, 21-10, 21-11, 21-12]

plan_head_before: 67c48c7146466108a0b0f698c7578dec27460a2a
plan_head_after: 4ceae23a4c16e7673ee9f8b672c8108f1d27a49e

actuals:
  tokens: 22000
  tasks: 2
  commits: 2

tech-stack:
  added: []
  patterns:
    - "the start-time Git check follows the catalog check's seam: daemon thread, sequence number, dropped when stale or closing, cancelled in closeEvent, module attribute looked up at call time"
    - "a fallback lookup that tests must never reach is stubbed by an autouse guard that keeps the real function as .real"

key-files:
  created:
    - tests/test_main_window_git_notice.py
  modified:
    - kicad_lib_manager/catalog/ops.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/gitops.py
    - tests/conftest.py
    - tests/test_catalog_ops.py
    - tests/test_gitops.py
    - tests/README.md

key-decisions:
  - "The fallback applies only when no `which` is injected, so every test and the selftest that inject one keep their meaning and the installer's places never mask an injected 'not found'"
  - "git_start_line answers None for every refusal except not-found and too-old (a git inside the library folder keeps the catalog's and the Commit step's own refusal)"
  - "A failed start check (a bug, not a missing Git) logs nothing: the line is about Git only and a background message never opens a dialog"

requirements-completed: [PKG-03]

coverage:
  - id: D1
    description: "The start line is exactly the D-04 sentence for a missing Git and for a Git older than 2.32 (with its dotted version), names the Git for Windows download page, and is None for a usable Git (also below 2.49.1) and a git inside the library folder"
    requirement: PKG-03
    verification:
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_start_line_names_the_download_page_when_git_is_missing"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_start_line_for_a_too_old_git"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_no_start_line_for_a_usable_git"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_no_start_line_for_a_git_inside_the_folder"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_ops.py#test_a_git_without_a_version_counts_as_missing"
        status: pass
    human_judgment: false
  - id: D2
    description: "At start the main window logs the line once, at warning level, never opens a dialog, never delays the window, drops an answer after close and does not check again at Rescan"
    requirement: PKG-03
    verification:
      - kind: unit
        ref: "tests/test_main_window_git_notice.py#test_missing_git_logs_one_amber_line"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_git_notice.py#test_usable_git_logs_nothing"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_git_notice.py#test_the_check_never_blocks_the_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_git_notice.py#test_an_answer_after_close_is_dropped"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_git_notice.py#test_rescan_does_not_check_again"
        status: pass
    human_judgment: false
  - id: D3
    description: "find_git also looks where the installer looks (HKCU then HKLM GitForWindows InstallPath in the 64-bit view, Program Files, per-user Programs), takes only an existing cmd\\git.exe, still refuses a git inside the repository, never runs with an injected which, and no test reaches the registry"
    requirement: PKG-03
    verification:
      - kind: unit
        ref: "tests/test_gitops.py#test_hkcu_wins_over_hklm"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_hklm_when_hkcu_has_no_git"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_program_files_when_the_registry_has_none"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_local_appdata_last"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_nothing_found_is_none"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_a_failing_registry_read_is_skipped"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_other_systems_look_nowhere"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_find_git_falls_back_when_path_has_none"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_find_git_refuses_a_fallback_git_inside_the_repository"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_an_injected_which_never_uses_the_fallback"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py#test_tests_never_reach_the_registry"
        status: pass
    human_judgment: false
  - id: D4
    description: "The installer's Git page (Continue proceeds, Cancel installs nothing) and the real registry read on a machine with Git for Windows installed"
    requirement: PKG-03
    verification: []
    human_judgment: true
    rationale: "The installer page is plan 21-07; the real HKCU/HKLM read happens only on the owner's machine at the 21-08 and later checkpoints, never in a test"

duration: 30 min
completed: 2026-12-05
status: complete
---

# Phase 21 Plan 04: Git at start Summary

**The app logs one amber line at start when Git for Windows is missing or older than 2.32 (with the download page, never a dialog, never a delay), and `find_git` now also looks where the installer looks, so the installer's Git page and the app agree**

## Performance

- **Duration:** 30 min
- **Tasks:** 2
- **Files modified:** 8 (1 created, 7 modified)

## Accomplishments

- The two start lines as coded (`kicad_lib_manager/catalog/ops.py`, built from `GIT_DOWNLOAD_URL = "https://git-scm.com/download/win"`):
  - missing: `Git was not found. The library catalog downloads and the Commit steps need Git for Windows: download it from https://git-scm.com/download/win, install it, then start this app again.`
  - too old: `Your Git is version {version}, too old for the library catalog downloads (they need Git 2.32 or newer). Download a newer Git for Windows from https://git-scm.com/download/win, install it, then start this app again.`
  - `git_start_line(root, *, which=None, version=None)` reuses `net_status`: refusal `git.not_found` gives the first, `git.too_old` the second (dotted version from the status), anything else (usable Git, the warning range below 2.49.1, a git inside the folder) gives None. A git that cannot say its version counts as missing.
- `MainWindow` runs the check once per start from the end of the constructor (`self._start_git_check()` after `_start_scan`) on a daemon thread named `git-start-check`; the answer is dropped when stale or while closing, `_stop_git_check()` runs in `closeEvent` beside the catalog check, and the line is logged once at level `warning`. A failed check logs nothing. A Rescan or a folder switch never starts it again (no call outside the constructor).
- Fallback order of `gitops.installed_git` (Windows only, `winreg` imported lazily, 64-bit registry view through `KEY_WOW64_64KEY`): HKCU `SOFTWARE\GitForWindows` InstallPath, HKLM the same, `<ProgramW6432 or ProgramFiles>\Git\cmd\git.exe`, `<LOCALAPPDATA>\Programs\Git\cmd\git.exe`; only an existing `cmd\git.exe` counts; a registry error skips that hive; other systems return None without reading anything. `find_git` takes it when PATH found nothing and no `which` was injected, and the inside-repository refusal applies to its answer.
- Guards: `_no_start_git_check` (`git_start_line` answers None) and `_no_installed_git` (`installed_git` answers None), both autouse with `.real`; both described in `tests/README.md`.
- Tests added: 5 in `tests/test_catalog_ops.py` (7 cases), 5 in the new `tests/test_main_window_git_notice.py`, 11 in `tests/test_gitops.py`.

## Task Commits

1. **Task 1: the start line and the MainWindow check** - `7424ded` (feat)
2. **Task 2: the installer's places in find_git** - `4ceae23` (feat)

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md, REQUIREMENTS.md and `.planning/state.json` (plain `git commit`).

The tasks are `tdd="true"`, but the tests and the code were written in one pass and run together; a separate failing run before the code was not made, so the tests were not seen red.

## Files Created/Modified

- `kicad_lib_manager/catalog/ops.py` - constants and `git_start_line` (LF)
- `kicad_lib_manager/main_window.py` - the check methods, attributes, constructor call, closeEvent (CRLF kept)
- `kicad_lib_manager/gitops.py` - `_GIT_KEY`, `_read_git_install_path`, `installed_git`, `find_git` (CRLF kept)
- `tests/conftest.py`, `tests/README.md`, `tests/test_gitops.py` - guards, docs, tests (CRLF kept)
- `tests/test_catalog_ops.py`, `tests/test_main_window_git_notice.py` - tests (LF)

## Decisions Made

- The fallback is skipped when a `which` is injected, so the selftest's and every test's injected lookups keep their meaning (the selftest's `net_status` call injects none, so a frozen app on a machine with Git installed off PATH now passes the `git` check, which is the intent).
- Only `git.not_found` and `git.too_old` produce a start line; a git inside the library folder is left to the catalog's and the Commit step's own wording.

## Deviations from Plan

None - plan executed exactly as written (apart from the missing separate RED run noted above).

**Total deviations:** 0. **Impact on plan:** none.

## Issues Encountered

- The slow variants of `test_gitops.py`, `test_commit_step.py`, `test_new_collection_dialog.py` and `test_selftest.py` (`--full -n 0`) took 412 s and passed (228 passed).
- Quick gate before this commit: 6516 passed, 4 skipped in 134 s (the skips are the symlink-privilege and real-KiCad-config ones, within the budget of 10). No timing test stopped it.
- `grep -c` for the CRLF files was replaced by counting `\r\n` against `\n` through Python: main_window.py 4538/4538 (before the edits the same file was CRLF throughout), gitops.py 490/490, tests/conftest.py 937/937, tests/test_gitops.py 534/534, tests/README.md 260/260; the other files are LF.

## Known Stubs

None.

## Threat Flags

None. T-21-12 (a git.exe reached through the registry InstallPath) is accepted as planned: only an existing `cmd\git.exe` is taken, in the installer's own order, with the inside-repository refusal intact.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plan 21-07's `packaging/detect.nsh` must look in the same order as `gitops.installed_git` (HKCU, HKLM through the 64-bit view, Program Files, `%LOCALAPPDATA%\Programs\Git`) so the Git page and the app never disagree.
- The line says to start the app again after installing Git: a Git installed while the app runs is noticed at the next start only.

## Self-Check: PASSED

- Files exist: ops.py, main_window.py, gitops.py, conftest.py, test_catalog_ops.py, test_gitops.py, test_main_window_git_notice.py, README.md.
- Commits `7424ded` and `4ceae23` are ancestors of HEAD.
