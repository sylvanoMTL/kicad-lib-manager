---
phase: 18-project-local-table-model
plan: 16
subsystem: main-window-dialogs
tags: [pin, path-variables, dialogs, catalog-follow-up, notify, gap-closure, a4, a6, in-04, tbl-03, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: MainWindow._notify, _dialog_parent, notify.show_outcome and the dialogs recorder (18-13 to 18-15)
provides:
  - Pin Atomic Libraries in KiCad resolves the KiCad project box at the press and needs a real project (IN-04, A6)
  - One Pin Atomic Libraries in KiCad dialog, one KiCad Path Variables dialog and one Library Catalog error dialog for a failed follow-up rescan
  - MainWindow._notify_issues, the one helper that turns the issues of a step into a dialog
affects: []

actuals:
  tokens: 14000
  tasks: 3
  commits: 5
plan_head_before: c836c8507cce88b367c3e893c482c38483d65fde
plan_head_after: 64ccf88a9651930609fa6579d41777d52a852796
commits: 5

tech-stack:
  added: []
  patterns:
    - "A step that returns Issue lists shows its dialog through _notify_issues(title, issues, done_codes, quiet_codes): quiet codes are the user's own answers, an ERROR makes an error dialog, a step whose shown issues are all done codes is a done-with-warning dialog"
    - "The Pin check resolves the box once at the press (kicad_project.resolve) and keeps the folder in _chooser_folder for the worker's result handler, which the Retry loop re-enters"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - tests/test_main_window_chooser.py
    - tests/test_main_window.py
    - tests/test_main_window_catalog_jobs.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "_on_setup_chooser tests the busy flag first, then resolves the box: a second press while a check runs says nothing, as before"
  - "The three catalog follow-up call sites use the literal title Library Catalog (the plan's acceptance grep names the literal); the pin and path-variable titles are the constants _PIN_TITLE and _PATH_VARS_TITLE"

requirements-completed: [TBL-03, TBL-06]

coverage:
  - id: D1
    description: "Pin refuses an empty box, KiCad's global settings folder, a plain folder and a folder with two projects: the sentence (line A's, without the warning mark) is logged, shown in one Pin Atomic Libraries in KiCad dialog and on the migration status line; no check starts and KiCad's settings and the backup folder stay untouched"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_chooser.py#test_pin_refuses_a_box_without_a_usable_project"
        status: pass
  - id: D2
    description: "A project typed into the box but not confirmed is resolved at the press and its folder reaches sync_kicad_chooser"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_chooser.py#test_pin_reads_the_resolved_project"
        status: pass
  - id: D3
    description: "Pin outcomes: no_tables or kicad_running alone is a done-with-warning dialog, any other warning a warning dialog, an error an error dialog, Not now / declined and a success show nothing"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_chooser.py#test_pin_outcomes_show_dialogs"
        status: pass
  - id: D4
    description: "The path-variable step shows one KiCad Path Variables dialog for its warnings and errors; KiCad open alone is done-with-warning; Retry, No and a success show nothing"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_path_variable_outcomes_show_dialogs"
        status: pass
  - id: D5
    description: "A failed catalog follow-up rescan shows one Library Catalog error dialog over the catalog window; the full scan still starts and the log line stays"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_catalog_jobs.py#test_failed_follow_up_shows_a_dialog_over_the_catalog"
        status: pass
  - id: D6
    description: "CLAUDE.md and the User Guide say Pin needs a project and name the new dialogs"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_pin_section_says_it_needs_a_project"
        status: pass
---

# Phase 18 Plan 16: Pin needs a project, and the pin, path-variable and catalog follow-up steps show dialogs Summary

Pin Atomic Libraries in KiCad now resolves the KiCad project box at the press and refuses anything but a real project; the pin step, the path-variable step and a failed catalog follow-up each show one dialog through `MainWindow._notify`, with the log lines unchanged.

## What was built

### The Pin check as coded (Task 1)

`_on_setup_chooser` returns at once while a check runs. Otherwise it calls `kicad_project.resolve(self._dest_text(), self._global_folders())`. For any state but PROJECT the sentence is `_NO_DEST_CHOOSER_TEXT` (empty box) or `kicad_project.state_line(state)` (missing folder, KiCad's global settings folder, no `.kicad_pro`, several projects). That sentence is logged as a warning, set on the migration Result view's status line (`_set_migration_status`), shown in one `Pin Atomic Libraries in KiCad` dialog (over the migration window when it is open, through `_dialog_parent`) and the method returns: no worker starts and nothing is written. For a project it stores `state.folder` in `_chooser_folder` and starts the check as before; `_on_chooser_check` passes `_chooser_folder` to `sync_kicad_chooser`, so the Atomic_ names are read from the resolved project's folder, also across the Retry loop. The resolve (a stat and one scandir) runs on the GUI thread at the press, the accepted user-initiated exception to WR-02 named in the plan.

### The dialogs (Tasks 1 and 2)

`_notify_issues(title, issues, done_codes, quiet_codes)` picks the WARNING and ERROR issues without the quiet codes; none means no dialog; an ERROR gives an error dialog; otherwise a warning dialog that is done-with-warning when every shown code is a done code.

| Step | Title | Done-with-warning codes | Quiet (the user's own answer) |
|------|-------|-------------------------|-------------------------------|
| Pin | Pin Atomic Libraries in KiCad | `chooser.kicad_running`, `chooser.no_tables` | `chooser.retry`, `chooser.declined` |
| Path variables | KiCad Path Variables | `config.kicad_running` | `config.retry`, `config.declined` |
| Catalog follow-up failure | Library Catalog (error, over the catalog window) | none | none |

The Retry branch of both steps returns before the dialog call, so a Retry shows nothing and the second look is the one that answers. The three follow-up call sites are the two `STEP_FAILED` except branches of `_on_catalog_rescanned` and `_on_catalog_rescan_failed`; the full scan that follows a failed rescan still starts.

### Left log-only

The catalog's update checks, the add-on folder read and the start scan stay log-only (background messages). The user's own Retry, No and Not now, and every success or info issue, show nothing. The Pin step's Yes/No question and KiCad-open question are the existing confirms, unchanged.

### Docs (Task 3)

The Dialogs bullet of CLAUDE.md names the three titles and the done-with-warning rule; the Pin bullet says it resolves the box at the press and refuses an empty box or a non-project folder with line A's sentence (log, dialog, migration status line). The User Guide's Pin section says that with no project or a folder that is not one nothing is pinned and a message says why.

## Task Commits

1. Task 1 RED: `623c344` test(18-16): Pin resolves the box at the press ... (failing)
2. Task 1 GREEN: `af1c0a6` feat(18-16): Pin resolves the box at the press and needs a KiCad project
3. Task 2 RED: `1df0c52` test(18-16): the path-variable step and a failed catalog follow-up expect their dialogs (failing)
4. Task 2 GREEN: `f1bcc5c` feat(18-16): the path-variable step and a failed catalog follow-up show one dialog each
5. Task 3: `64ccf88` docs(18-16): CLAUDE.md and the User Guide say Pin needs a KiCad project

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] An existing User Guide test asserted the old wording**
- **Found during:** Task 3
- **Issue:** `test_user_guide_describes_install_pin_and_restore_with_the_project_rules` asserted the phrase `pins nothing`, which the new Pin sentence replaces.
- **Fix:** the assertion now reads `nothing is pinned` (the other assertion of that test, `a message and the log say why`, is unchanged and still passes).
- **Files modified:** tests/test_help_dialog.py
- **Commit:** 64ccf88

**2. [Plan note] tests/test_main_window_catalog_jobs.py is CRLF**
- The plan lists it as LF; `file` reports it as ASCII, but every line ends in CRLF. The Edit tool kept the CRLF endings (checked by counting carriage returns after every edit).

**Total deviations:** 1 auto-fixed (1 test wording), 1 plan note. **Impact:** none on behaviour.

## Verification

- Task commands: chooser + migration tests 28 passed; test_main_window + catalog_jobs 128 passed; the seven other main-window modules 349 passed; help dialog + docs split 122 passed.
- Quick gate (`pytest -x -q`): 6129 passed, 4 skipped (symlink privilege and real-config skips), 43 corpus tests deselected; green.
- Acceptance greps: `_chooser_folder` 3 non-comment lines, `_PIN_TITLE = "Pin Atomic Libraries in KiCad"` 1, `"Library Catalog", [` 3, `notify.show_outcome(` still 1, `KiCad Path Variables` in CLAUDE.md 1, the Pin sentence in help_dialog.py 1; CRLF kept in all CRLF files.
- `scripts/prepublish_scan.py` clean on every committed file before each commit.

## Known Stubs

None.

## Threat Flags

None. T-18-45 (Pin reading Atomic_ names from a folder that is no project) is mitigated: the resolved state must be PROJECT, `sync_kicad_chooser` gets the resolved folder, and the test checks KiCad's settings bytes and the backup folder stay untouched on a refusal.

## Self-Check: PASSED

All seven modified files exist; commits 623c344, af1c0a6, 1df0c52, f1bcc5c and 64ccf88 are ancestors of HEAD.
