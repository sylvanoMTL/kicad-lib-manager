---
phase: 19-menu-regroup
plan: 05
subsystem: ui
tags: [pyside6, path-variables, on-demand, already-right, status-bar, real-dialogs, tdd]

requires:
  - phase: 19-menu-regroup
    provides: 19-01 path_var_rows and the seven refusal sentences, 19-02 PathVarsDialog (Already-right variant), 19-03 the Settings item, 19-04 the _exec_path_var_dialog seam and tests/path_var_seam.py
provides:
  - MainWindow._show_path_vars_already_right(), the D-10 on-demand short cut (no process check, no write, no backup)
  - _sync_path_vars(requested=True) shows the Already-right dialog when no covered row would change
  - _CHECKING_KICAD_TEXT on the status bar while the KiCad-open check of a path-variable step runs
  - tests/test_main_window_path_vars.py, and the real-dialog case of Phase 12 moved onto the real PathVarsDialog
affects: [19-06, 19-07, 19-08]

actuals:
  tokens: 5000
  tasks: 2
  commits: 3
plan_head_before: ad4930f7a508d5ddcda78f0e34855867b2ce6579
plan_head_after: 464e2a5994bd1da3e5b5dc0d8209f75ac3769a77

tech-stack:
  added: []
  patterns:
    - "A user-started step reads before it checks: the short cut returns True when it handled the step, so the caller returns early and the normal step is untouched"
    - "A temporary status-bar line gives back the message it replaced"

key-files:
  created:
    - tests/test_main_window_path_vars.py
  modified:
    - kicad_lib_manager/main_window.py
    - tests/test_main_window.py

key-decisions:
  - "The Already-right short cut runs for every requested=True step (menu item and catalog button) and never for an automatic offer, so an offer that comes by itself still asks only when a row would change (D-11)"
  - "The status-bar line of the KiCad-open check restores the message it replaced instead of always clearing the bar (an Installed ... message of Install Part was lost otherwise); with nothing replaced the bar is cleared, as the plan says"
  - "A library folder that is a git worktree and whose variables already match shows Already right: that is true, and the worktree refusal of 19-01 applies only when something would change"

patterns-established:
  - "Refusal tests compare the dialog line with the log line by membership (sentence in log_lines) for every code, so a reworded dialog fails"

requirements-completed: []

coverage:
  - id: D1
    description: "Settings > KiCad Path Variables... shows the Already-right dialog at once when every covered row (KICAD_LIB_GITHUB, CUSTOM_3DMODEL_DIR, one row per catalog variable) already matches: no KiCad check, the settings file bytes unchanged, no backup, the info line in the log, the step ended"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_menu_item_shows_already_right_when_kicad_matches"
        status: pass
    human_judgment: false
  - id: D2
    description: "The catalog's Set Path Variables... gets the same Already-right dialog over the catalog window; an automatic offer never shows it"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_catalog_button_shows_already_right_over_its_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_automatic_offers_never_show_already_right"
        status: pass
    human_judgment: false
  - id: D3
    description: "When a row differs the status bar says 'Checking whether KiCad is open...' and the library-folder items stay disabled until the check answers, then the question shows only the changing rows; No leaves the file, Yes writes the variable"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_menu_item_asks_when_a_row_differs"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_the_check_line_gives_the_status_bar_back"
        status: pass
    human_judgment: false
  - id: D4
    description: "A step that cannot run shows one KiCad Path Variables dialog whose line is the logged sentence, at the right level, for seven refusal codes and both origins; an automatic offer that cannot ask stays in the log"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_each_refusal_dialog_repeats_its_log_line"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_automatic_offer_that_cannot_ask_stays_in_the_log"
        status: pass
    human_judgment: false
  - id: D5
    description: "The folder-switch offer, Generate Tables, the catalog button and the menu item each reach the same question dialog over their own window; the already-right step ends when its dialog raises"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_every_caller_reaches_the_same_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_path_vars.py#test_already_right_step_ends_when_its_dialog_raises"
        status: pass
    human_judgment: false
  - id: D6
    description: "The real path-variables dialog is window-modal over the main window and the User Guide stays usable while it is open; the Pin question keeps its own case"
    requirement: MENU-01
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window.py#test_main_window_dialogs_are_window_modal_and_leave_the_guide_usable (cases path dialog, pin question)"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the Already-right and Error flows look and feel to the owner (wording, timing of the status-bar line)"
    verification: []
    human_judgment: true
    rationale: "Offscreen tests assert texts and state, not the visual impression; the owner's UAT covers it"

duration: 35min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 05: On-demand KiCad Path Variables, Already-right and Error flows Summary

**Settings > KiCad Path Variables... now always answers: the Already-right dialog at once when KiCad already uses the right folders (no check, no write, no backup), else the status-bar line `Checking whether KiCad is open...` and the Now / After question, or one plain refusal dialog that repeats its log line character for character.**

## Performance

- **Duration:** about 35 min
- **Completed:** 2026-12-04
- **Tasks:** 2 (1 tracer, 1 auto; both TDD)
- **Files modified:** 3 (1 created, 2 changed)

## Accomplishments

- **The on-demand flow as coded:** `_sync_path_vars(requested=True)` calls `_show_path_vars_already_right()` right after `_refresh_library_actions()` and returns when it handled the step. The method reads `path_var_rows(self._root, config_base=CHECKOUT_CONFIG_BASE, extra_vars=self._catalog_vars())`; an Issue or any changing row returns False and the old step follows (KiCad check, then the question or the logged refusal and its dialog). With no change it builds the Already-right `PathVarsDialog` (parent `_live_origin() or self`), logs `KiCad already uses these folders.` at info, runs it through `_exec_path_var_dialog`, and in a `finally` deletes the dialog, ends the step, refreshes the root tag and the library actions and ends the catalog finishing state. An exception from the dialog propagates after that (WR-01 rule). It never calls `sync_kicad_path_vars` and never starts the process check.
- **Both user-started entries share it:** the menu item and the catalog's Set Path Variables... button (`requested=True`, origin the catalog window). Automatic offers keep `requested=False` and never see the variant.
- **Status bar:** `_CHECKING_KICAD_TEXT = "Checking whether KiCad is open..."` is shown by `_start_path_var_check` and removed in `_on_path_var_check` when the answer arrives. The library-folder items are already disabled by `_path_var_busy` (19-03), a test asserts it. A Retry shows the line again.
- **The seven refusal cases:** `config.dir_not_found`, `config.not_found` and `config.worktree_refused` give a `warning` dialog; `config.bad_json`, `config.bad_shape`, `fs.read_failed` and `fs.bad_encoding` give an `error` dialog. Each is checked from the menu item and from the catalog button stand-in: exactly one `KiCad Path Variables` dialog over the origin, one line equal to a log line, no path-variables dialog. No code needed to change: `_notify_issues` already passes the logged issue texts.
- **Every caller:** one test drives the folder-switch offer, Generate Tables (project picked, one library ticked), the catalog button stand-in and the menu item, and asserts four question dialogs, each over its own window.
- **Real dialog:** `REAL_EXEC_PATH_VAR` is captured at import in tests/test_main_window.py; the `path question` case became `path dialog` (the real Question variant through the real seam: window-modal, parent the main window, the guide row clickable meanwhile, `False` on close) and a new `pin question` case keeps the Pin confirm on `REAL_QUESTION`.
- **Worktree note:** a library folder that is a git worktree whose variables already match shows Already right (true: nothing would change); the worktree refusal of 19-01 applies only when a row would change, as `sync_kicad_path_vars` has it.

## Task Commits

1. **Task 1 (tracer): the Already-right dialog and the status-bar line** - `597dc35` (feat; the five tests were written first and failed 4 of 5 before the code, the fifth is a guard that holds before and after)
2. **Task 2: refusal dialogs, every caller, the status-bar restore** - `59a4efb` (test, with the one production fix below)
3. **Task 2: the real dialog beside the User Guide** - `464e2a5` (test)

The tracer's verify (`tests/test_main_window_path_vars.py`, `tests/test_main_window.py`, `tests/test_main_window_catalog_jobs.py`, 140 tests) passed end to end before the expansion task.

## TDD Gate Compliance

- **Task 1:** RED observed before the production change (4 failed on missing dialog calls, the status message and the busy flag, 1 guard passed), GREEN in the same commit `597dc35` as the tests, because the tracer commits tests and the code together once the slice is green. `gsd_run check tdd-red-evidence` was not run (pytest console output is not a supported report format, as in 19-02 and 19-04).
- **Task 2:** the refusal, every-caller and automatic-offer tests passed on first run: the code from 19-01..19-05 Task 1 already behaves as the plan states, so no RED existed to observe; the plan allows this ("RED where they find a gap"). The one gap found came from an existing test (below).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The status-bar line of the KiCad check erased the message it replaced**
- **Found during:** Task 2 (the chain run: `tests/test_main_window_import.py::test_status_rows_new_library_settle` failed, expecting `Installed CSD85301Q2 into Atomic_Sensor_Temperature` on the status bar after Install Part's table step)
- **Issue:** the plan says to clear the check line when the check answers; `_start_path_var_check` replaced Install Part's own status message with the check line, so clearing left the bar empty and the install message was lost for every automatic offer.
- **Fix:** `_start_path_var_check` remembers the message it replaces in `_status_before_check` (not when a Retry sees its own line) and `_on_path_var_check` shows it again; with nothing replaced the bar is cleared exactly as the plan says. `test_the_check_line_gives_the_status_bar_back` covers it.
- **Files modified:** kicad_lib_manager/main_window.py, tests/test_main_window_path_vars.py
- **Committed in:** 59a4efb

**Total deviations:** 1 auto-fixed (1 bug). **Impact:** a small addition to the plan's status-bar rule; the user-visible behaviour of the on-demand item is as specified.

## Issues Encountered

None open. The quick gate `pytest -x -q` is green: 6308 passed, 4 skipped (3 Windows symlink-privilege skips and the real-KiCad-config corpus test; the budget is 10). The `Write` tool wrote the new test file with CRLF; it was converted to LF with a one-line script before the first commit (the file is new, so no CRLF file was rewritten).

## Known Stubs

None.

## Threat Flags

None. Mitigations of the plan's register: T-19-17 (the short cut reads `path_var_rows` only; the test checks the settings bytes, the missing backup folder and that the KiCad check never ran), T-19-18 (the refusal test compares dialog and log sentences for seven codes and two origins), T-19-19 (the `finally` ends the step and the catalog finishing state; the raising-dialog test).

## Next Phase Readiness

MENU-01's Settings > KiCad Path Variables... item is complete: the on-demand flow, the Already-right variant, the Error dialog and the status-bar line are done and tested. MENU-01 stays open in REQUIREMENTS.md because plans 19-06 to 19-08 also declare it. The CLAUDE.md paragraphs about the path-variable question and the Settings item (still described as a Yes / No question, no Already-right variant, no status-bar line) are left for the documentation plan.

## Self-Check: PASSED

- Files exist: tests/test_main_window_path_vars.py (new, LF), kicad_lib_manager/main_window.py and tests/test_main_window.py (CRLF kept, CR count equals line count).
- Commits exist: 597dc35, 59a4efb, 464e2a5 (ancestors of HEAD).
- Acceptance greps: `def _show_path_vars_already_right`, `if requested and self._show_path_vars_already_right():`, `_CHECKING_KICAD_TEXT = "Checking whether KiCad is open..."`, `variant=ALREADY_RIGHT` and the `path_var_rows(` call each print 1; five Task 1 tests, three Task 2 tests, `REAL_EXEC_PATH_VAR`, `"path dialog"` and `"pin question"` found.
- Automated commands of both tasks pass, the `real_dialogs` run included (7 passed), then the quick run.
