---
phase: 18-project-local-table-model
plan: 17
subsystem: window-dialogs
tags: [import-window, migration-window, catalog-window, dialogs, notify, gap-closure, a4, tbl-03, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: notify.show_outcome, notify.level_for and the dialogs recorder (18-13), the main window dialogs (18-14 to 18-16)
provides:
  - The import window shows Import Part, Install Part and Commit dialogs over itself
  - The migration window shows Migrate to Atomic Libraries, Run Migration and Commit dialogs over itself
  - The catalog window shows one Add Library, Reinstall Library, Update Library, Remove Library or Add by URL dialog per refused or failed job
affects: []

actuals:
  tokens: 26000
  tasks: 3
  commits: 6
plan_head_before: df37c4de3960adba61c702ada8b3c250a9475190
plan_head_after: 5dec140299d37e4c0941a5204a99be9dc972af4c
commits: 6

tech-stack:
  added: []
  patterns:
    - "A window with its own message area has one _notify (or _notify_failure) that is the only caller of notify.show_outcome in its module; the call comes after the window's own area is filled and the log line is emitted"
    - "The catalog calls _notify_failure once per branch and never from a helper that another notifying helper calls (_log_could_not, _show_refusal and the errors branches of _on_registered, _on_removed and _on_checked each notify; the callers of _log_could_not do not)"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/widgets/catalog_dialog.py
    - tests/test_import_dialog.py
    - tests/test_migration_dialog_run.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_dialog_update.py
    - tests/test_catalog_dialog_kicad.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "An Add by URL flow keeps the title Add by URL for every step after the address check (a refused download, a failed Add Library), because the plan says a flow's kind is url when flow.url is set"
  - "The licence page's plan-time refusals (KiCad open when the plan is made, no git) stay without a dialog: they are not logged, the page shows them as soon as it opens, and the plan names only the logged branches"

requirements-completed: [TBL-03, TBL-06]

coverage:
  - id: D1
    description: "The import window shows one Install Part error dialog for a failed install (the banner title, the error lines and the closing line), also for a worker that crashes; the banner and issues_logged are unchanged"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog.py#test_failed_install_shows_a_dialog_over_the_import_window"
        status: pass
      - kind: unit
        ref: "tests/test_import_dialog.py#test_install_worker_failure_shows_a_dialog"
        status: pass
    human_judgment: false
  - id: D2
    description: "The import window shows an Import Part dialog for a refused or unreadable package (error) and a package with nothing in it (warning)"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog.py#test_refused_package_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_import_dialog.py#test_failed_package_read_shows_a_dialog"
        status: pass
    human_judgment: false
  - id: D3
    description: "The import window shows a Commit dialog for a refused or failed commit and for a failed switch to main; a successful commit, the KiCad-running hint and the Not committed warning show none"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog.py#test_failed_commit_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_import_dialog.py#test_failed_switch_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_import_dialog.py#test_hints_show_no_dialog"
        status: pass
    human_judgment: false
  - id: D4
    description: "The migration window shows a Migrate to Atomic Libraries dialog for a check that refuses the start, a Run Migration dialog for a run refused for the wrong checkout or failed, and a Commit dialog for a failed switch or a refused or failed commit"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_refused_start_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_refused_run_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_failed_run_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_failed_migration_commit_shows_a_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_failed_migration_switch_shows_a_dialog"
        status: pass
    human_judgment: false
  - id: D5
    description: "The catalog window shows exactly one dialog for each refused or failed Add, Reinstall, Update, Remove and Add by URL, and for a crashed step of one of them; its message area and the log keep their lines"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_refused_add_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_refused_url_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_kicad_way_refusals_show_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_update.py#test_update_refusal_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_update.py#test_crashed_update_apply_shows_one_dialog"
        status: pass
    human_judgment: false
  - id: D6
    description: "The catalog's update checks and its reads of KiCad's add-on list show no dialog"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_update.py#test_update_check_shows_no_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_a_failed_read_of_kicads_list_shows_no_dialog"
        status: pass
    human_judgment: false
  - id: D7
    description: "CLAUDE.md and the User Guide say the import, migration and catalog windows also show a message box over themselves"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_windows_with_their_own_area_also_show_a_message"
        status: pass
    human_judgment: false

duration: 45min
completed: 2026-12-02
---

# Phase 18 Plan 17: The import, migration and catalog windows show a dialog for what they refuse or fail Summary

The three windows that have their own message area now also show one dialog over themselves when an action started there is refused or fails, through a single `_notify` / `_notify_failure` each, with their own lines and the log unchanged and background checks left quiet.

## What was built

### Import window (Task 1, tracer)

`ImportDialog._notify(title, lines, level)` is the only caller of `notify.show_outcome` in `import_dialog.py`. Call sites, all after the window's own area is filled:

| Site | Title | Level | Lines |
|------|-------|-------|-------|
| `_show_start_issues` (a package that is refused, cannot be read, or holds nothing) | Import Part | error when refused, else warning | the texts of the rows shown, or the nothing-found line |
| `_show_failure` (reached by `_on_install_done` not ok and `_on_install_failed`) | Install Part | error | the banner title, the error lines, the closing line |
| `_on_switch_done` (not ok), `_on_switch_failed` | Commit | error | the text shown by the commit panel |
| `_on_commit_done` (reached by `_on_commit_failed`) when the panel does not count the outcome as committed and it holds an ERROR or WARNING | Commit | `notify.level_for` of those issues | their texts |

`_log_not_committed` and `_on_kicad_running` stay log-only. The exception text of a worker reads `RuntimeError: ...` after `Import step failed:` and `Commit step failed:`, so the tests expect that form.

### Migration window (Task 2)

`MigrationDialog._notify` is the only caller in `migration_dialog.py`; `_CommitStepHost` reaches it through `self._dialog._notify`.

| Site | Title | Level |
|------|-------|-------|
| `_on_checked` (precheck not ok), after the refusal page is shown | Migrate to Atomic Libraries | `level_for(precheck.issues)` |
| `_show_run_banner(title, text)` (the wrong-checkout refusal and `_show_run_failure`) | Run Migration | error; lines [title, text] |
| `_CommitStepHost._on_switch_done` (not ok) | Commit | error |
| `_CommitStepHost._on_commit_done` (not committed, ERROR or WARNING present) | Commit | `level_for` |

The migration's Generate Tables and Pin outcomes keep the main window's dialogs (18-14, 18-16); nothing was added for them.

### Catalog window (Task 3)

`_ACTION_TITLES` maps the flow kind to `Add Library`, `Reinstall Library`, `Update Library`, `Remove Library` and `Add by URL`. `_failure_kind` gives `url` for a flow whose kind is `url` or whose `url` flag is set, else the verb or the flow's own kind. `_notify_failure(kind, text, severity)` shows the dialog only while a flow is in progress and no close is pending; severity ERROR gives an error dialog, anything else a warning.

The branches that notify, each once:

- `_log_could_not` (the sentence it logs): KiCad-way add errors, update refusals and failures, KiCad-way and apply failures, KiCad-way remove refusals and failures, and the crash branches of `_on_job_failed` for the KiCad-way register, apply and remove phases. `_show_update_refusal` and its callers reach it through `_log_could_not`, so a crashed apply or look is one box.
- `_show_refusal` (the `Could not add|reinstall` sentence): a refused download and a crashed stage.
- `_on_registered` errors branch (the same sentence).
- `_on_removed` errors branch (the first error's text, kind remove).
- `_on_checked` for an Issue and the `check` phase of `_on_job_failed` (kind url; the crash text is `CHECK_CRASHED_TEXT`).
- `_on_job_failed` branches that go through none of those: the `plan` and `discard` phases (the `Library catalog step failed:` line) and a non-KiCad `register` crash (`REGISTER_CRASHED_TEXT`).

`_on_check_done` and `_on_check_failed` (Check for Updates) and the reads of KiCad's add-on list never call it.

### Docs

The Dialogs bullet of CLAUDE.md lists the titles of the three windows and the hints that stay quiet; the Library Catalog bullet's message-area sentence adds the dialog. The User Guide's importing, catalog and migrating pages each carry one paragraph saying a refused or failed step is also shown in a message box over the window.

### Refusals left without a dialog

The licence pages' plan-time refusals of a KiCad-way add (KiCad open or unknown when the plan is made, no git, no free space) show on the page only. They are not logged and the plan names only the logged branches. Add them as one more `_notify_failure` call in `_on_kicad_planned` and `_on_planned` if the owner wants a box there too.

## Task Commits

1. Task 1 RED: `eb5560c` test(18-17): the import window shows a dialog ... (failing)
2. Task 1 GREEN: `43bfca1` feat(18-17): the import window shows a dialog over itself ...
3. Task 2 RED: `e1086e2` test(18-17): the migration window shows a dialog ... (failing)
4. Task 2 GREEN: `425d330` feat(18-17): the migration window shows a dialog over itself ...
5. Task 3 RED: `1904939` test(18-17): the catalog window shows one dialog ... (failing)
6. Task 3 GREEN: `5dec140` feat(18-17): the catalog window shows one dialog ...; CLAUDE.md and the User Guide say so

Tracer gate: the import window's verify (`tests/test_import_dialog.py`, 284 passed) was re-run end to end before the expansion tasks; passed, expansion continued.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Two RED-commit tests expected texts the code does not produce**
- **Found during:** Task 1 GREEN
- **Issue:** the worker failure texts read `Import step failed: RuntimeError: disk gone`, not `Import step failed: disk gone`; two tests that put a second window into one test hung on a second `install_ul`.
- **Fix:** the expected texts carry the exception name; the second-window checks became their own tests (`test_successful_commit_shows_no_dialog`, `test_switch_worker_failure_shows_a_dialog`).
- **Files modified:** tests/test_import_dialog.py
- **Commit:** 43bfca1

**2. [Rule 1 - Bug] The failed-read test could not build a catalog with no listing**
- **Found during:** Task 3 RED
- **Issue:** the `build` helper waits for KiCad's offers, which an empty list never gives.
- **Fix:** the test reads a listing together with an unreadable-issue, which is what a failed live read with a kept copy looks like.
- **Files modified:** tests/test_catalog_dialog_kicad.py
- **Commit:** 1904939

**Total deviations:** 2 auto-fixed (both in test construction). **Impact:** none on the shipped behaviour.

## Verification

- Quick gate: `6159 passed, 4 skipped` (100.8 s).
- Acceptance greps: `notify.show_outcome(self` appears once in each of the three window modules; `"Run Migration"` twice in `migration_dialog.py`; `def _notify_failure` once and `_notify_failure(` ten times in `catalog_dialog.py`; every named test exists.
- Line endings kept: the CRLF files (import and migration dialogs, their tests, CLAUDE.md, help_dialog.py, tests/test_help_dialog.py) have equal CR and line counts; `catalog_dialog.py` and the catalog tests stay LF.
- `prepublish_scan` clean before every commit.

## Known Stubs

None.

## Threat Flags

None. T-18-47 (several dialogs for one job) is covered by `test_crashed_update_apply_shows_one_dialog` and the one-call-per-branch rule; T-18-48 (markup from the network) is covered because `notify.show_outcome` renders plain text.

## Self-Check: PASSED

The six commits above are ancestors of HEAD, and every file under key-files exists on disk.
