---
phase: 18-project-local-table-model
plan: 14
subsystem: generate-dialogs
tags: [dialogs, generate-tables, notify, gap-closure, a4, tbl-03, tbl-05, tbl-06, tbl-07]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: notify.show_outcome, level_for, the dialogs recorder and the modal-box guard (18-13); the shared project check (18-01 to 18-12)
provides:
  - MainWindow._notify (the one caller of notify.show_outcome in main_window.py) and MainWindow._dialog_parent
  - Generate Tables dialogs for every refusal, every failed write and every write with an important warning, over the window the action started from
  - The Dialogs bullet of CLAUDE.md and the User Guide's overview "Messages" section
affects: [18-15 to 18-19 gap plans (they call _notify for Install Part, the migration and the path-variable offers)]

actuals:
  tokens: 4500
  tasks: 3
  commits: 5
plan_head_before: 437f2c31d65c81dc51695bf8b5349e6511693ccb
plan_head_after: 13cd8109e8b9dd0d36cfe1354784c702ebfdea3b
commits: 5

tech-stack:
  added: []
  patterns:
    - "Every dialog of main_window.py goes through MainWindow._notify -> notify.show_outcome (module attribute), parented by _dialog_parent(origin)"
    - "A window that asks the main window to run an action passes itself as origin (catalog window, migration window), so the box opens over it"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window_project.py
    - tests/test_main_window_migration.py
    - tests/test_main_window_catalog.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The done-with-a-warning set is a code list (_DONE_WARNING_CODES) plus the wrong-checkout text; refusals and errors are never filtered by it"
  - "The dialog comes after the log lines, the remembered project and the wrong-checkout log line, and before the path-variable question (_sync_path_vars)"
  - "_dialog_parent: the given origin, else the open migration window, else the open import window, else the main window"

patterns-established:
  - "A signal handler that forwards to an action with keyword arguments goes through a lambda, never a bound method (a bool from clicked/triggered would land in the first parameter)"

requirements-completed: [TBL-03, TBL-05, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "A refused Generate Tables (each check_write refusal, no scan result, the 18-09 ticks warning) shows one Generate Tables dialog over the main window for the menu action and the button; the log line stays"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_refusal_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_ticks_warning_shows_one_dialog"
        status: pass
  - id: D2
    description: "A failed write shows one error dialog with the error lines; a write with removed-gone, name-clash, split, shadowing or wrong-checkout text shows one warning dialog with done=True in log order; a clean write shows none; the dialog is before the path-variable question"
    requirement: "TBL-05"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_warnings_show_one_done_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_write_failure_shows_an_error_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_success_shows_no_dialog"
        status: pass
  - id: D3
    description: "The dialog of the catalog window's Generate Tables opens over the catalog window and the one of the migration Result view over the migration window; a background update check opens none"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_catalog.py#test_catalog_generate_dialog_is_over_the_catalog_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_migration.py#test_migration_generate_dialog_is_over_the_migration_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_catalog.py#test_no_popup_for_an_update"
        status: pass
  - id: D4
    description: "CLAUDE.md names the dialog rule and the User Guide's overview explains messages"
    requirement: "TBL-07"
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_names_the_dialog_rule"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_overview_explains_messages"
        status: pass
---

# Phase 18 Plan 14: Generate Tables dialogs Summary

**Generate Tables now says every refusal, failed write and important warning in one `Generate Tables` dialog over the window it was started from, through the new `MainWindow._notify`, while the log keeps every line.**

## What was built

- `_notify(title, lines, level, *, done=False, origin=None)`: the only place `main_window.py` calls `notify.show_outcome`.
- `_dialog_parent(origin=None)`: the given origin, else the open migration window, else the open import window (both are window-modal, so an action of the main window that runs while one is open came from it), else the main window.
- `_on_generate(*, origin=None)` and `_generate_stop(issue, origin=None)`: a refusal (`generate.no_scan`, the `check_write` refusals, `generate.ticks_changed`) logs as before and then shows one dialog at `notify.level_for([issue])`.
- The menu action and the button connect through lambdas (they pass a bool otherwise); the catalog window's `generate_requested` passes `origin=self._catalog`; the migration Result view's Generate passes `origin=self._migration_dialog`.

## Generate outcome rules as coded

- Refusal: one dialog, lines = [issue text], level from the issue (error for the global folder, no project file and the like, warning for an open project and the ticks warning), done False.
- Write finished, after the issues are logged, the project remembered (18-11) and `_check_checkout("generate")` has logged its line: errors = the texts of the ERROR issues; warnings = the texts of issues whose code is in `_DONE_WARNING_CODES` (`table.removed_gone`, `table.path_clash`, `table.external_clash`, `generate.split_pair`, `generate.shadowed`), in order, plus the wrong-checkout text when there is one.
  - With errors: one `error` dialog holding errors + warnings, done False.
  - Else with warnings: one `warning` dialog, `done=True`, holding the warnings (so `notify.SHOW_DONE_WARNING_DIALOGS = False` silences it).
  - Else: no dialog.
- The dialog comes before `_sync_path_vars()` (the path-variable question).

## Task commits

| Task | Phase | Commit | Message |
| ---- | ----- | ------ | ------- |
| 1 | RED | 9bc28e2 | test(18-14): a refused Generate Tables shows one dialog over the window (failing) |
| 1 | GREEN | 3a0cc00 | feat(18-14): a refused Generate Tables shows one dialog through MainWindow._notify |
| 2 | RED | 515dc26 | test(18-14): Generate's failed write, its done-with-a-warning dialog and the origin window (failing) |
| 2 | GREEN | 87ddf06 | feat(18-14): Generate Tables says a failed write or an important warning in a dialog, over its own window |
| 3 | docs | 13cd810 | docs(18-14): CLAUDE.md and the User Guide describe the dialog rule |

## TDD Gate Compliance

- RED (task 1): `test_generate_refusal_shows_one_dialog` and `test_generate_ticks_warning_shows_one_dialog` failed on the planned assertion (`assert [] == [(window, "Generate Tables", ...)]`: no dialog recorded). Semantic assessment: the target tests ran and failed for the intended reason, no import or fixture fault.
- RED (task 2): `test_generate_warnings_show_one_done_dialog` (`0 == 1` calls), `test_generate_write_failure_shows_an_error_dialog` (`[] != [error call]`), `test_catalog_generate_dialog_is_over_the_catalog_window` (parent was the main window, not the catalog window) and the two stand-in tests (`origin` keyword) failed on their planned assertions. `test_generate_success_shows_no_dialog` and `test_migration_generate_dialog_is_over_the_migration_window` already passed at RED: the first is the guard against a dialog for a clean write, the second is satisfied by `_dialog_parent` picking the open migration window since the tracer.
- GREEN: all of them pass after `87ddf06`. No REFACTOR commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Two catalog-window stand-ins took no keyword argument**
- **Found during:** Task 2
- **Issue:** `test_window_signals_are_connected` (test_main_window_catalog.py) and `test_generate_button_runs_generate` (test_main_window_catalog_jobs.py) replace `_on_generate` with `lambda: ...`; the catalog connection now calls `_on_generate(origin=self._catalog)`.
- **Fix:** the stand-ins take `**kwargs` and assert `origin` is the catalog window.
- **Files modified:** tests/test_main_window_catalog.py, tests/test_main_window_catalog_jobs.py (the second is not in the plan's file list)
- **Commit:** 515dc26

**2. [Rule 3 - Blocking] The User Guide outline count grew by one section**
- **Found during:** Task 3
- **Issue:** the new overview `<h3>Messages</h3>` is a menu section, so `test_help_outline_numbers_follow_the_menu_order` counted 27 anchors, not 26.
- **Fix:** the expected count is 27.
- **Files modified:** tests/test_help_dialog.py
- **Commit:** 13cd810

**Total deviations:** 2 auto-fixed (both Rule 3, tests only). **Impact:** none on the shipped behaviour.

## Verification

- `tests/test_main_window_project.py tests/test_main_window_migration.py tests/test_main_window_catalog.py` (-n 0): 139 passed.
- `tests/test_main_window.py tests/test_main_window_root.py tests/test_main_window_import.py tests/test_main_window_chooser.py tests/test_checkout_warning.py tests/test_main_window_catalog_jobs.py tests/test_main_window_addons.py`: 336 passed.
- `tests/test_help_dialog.py tests/test_docs_split.py` (-n 0): 121 passed.
- Quick gate (`pytest -x -q`): 6113 passed, 4 skipped (symlink privilege on Windows, one real-config test), 43 corpus deselected.
- `scripts/prepublish_scan.py` clean on every committed file set; CRLF kept in the CRLF files (`file` checked).

## Known Stubs

None.

## Threat Flags

None. The only new surface is a message box built from texts the log already shows (T-18-42, T-18-43 mitigated: every Generate path logs first, only the user's Generate presses call `_notify`, `test_no_popup_for_an_update` stays green).

## Self-Check: PASSED

All commits above are ancestors of HEAD; the modified files exist; the quick gate is green.
