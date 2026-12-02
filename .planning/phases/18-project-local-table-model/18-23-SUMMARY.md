---
phase: 18-project-local-table-model
plan: 23
subsystem: ui
tags: [pyside6, catalog-window, dialogs, notify, gap-closure, a9b, wr-04, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the catalog window's single dialog route _notify_failure and _ACTION_TITLES (18-17), the dialogs recorder (18-13)
provides:
  - "CatalogDialog._notify_plan_refusals(plan): one dialog for a licence page that opens with a refusal"
  - A failed Discard Download or Keep Current Version shows one error dialog
affects: [18-24, 18-25]

actuals:
  tokens: 9500
  tasks: 3
  commits: 5
commits: 5
plan_head_before: 189b6d85033aecb846b1bb046d98936f6d8b8262
plan_head_after: fa588f1a22e16fc8a5128fe8efa53c8603f2fe8a

tech-stack:
  added: []
  patterns:
    - "A page that opens already refused notifies right after _enter_page, so the page behind the box holds the same sentences (the 18-17 order)"
    - "A notify before _leave_pages, because _notify_failure needs the flow that _leave_pages clears"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/catalog_dialog.py
    - tests/test_catalog_dialog_add.py
    - tests/test_catalog_dialog_kicad.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "The refusals of one plan are joined with a blank line into one dialog text (the join notify.show_outcome uses) and shown at error level when any is an error, else warning; every refusal the plan builds is an error today"
  - "The plan-time refusals stay unlogged: the page and the box hold them, as the plan asks (the log is unchanged)"
  - "The no-Git behaviour needed no code change: the buttons were already disabled with the reason and _begin_flow already returned before a plan; the new test pins it"

requirements-completed: [TBL-06]

coverage:
  - id: D1
    description: "A KiCad-way licence page that opens with a refusal (KiCad open, KiCad's state not known, not enough free space) shows one Add Library error dialog over the catalog window with the sentence the page shows; a plan with no refusal shows none"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_licence_page_refusal_shows_one_dialog"
        status: pass
    human_judgment: false
  - id: D2
    description: "A git Add or Reinstall licence page that opens with a refusal (not enough free space, the folder already there) shows one Add Library or Reinstall Library dialog; the KiCad-open advice line and a plain plan show none"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_licence_page_refusals_show_one_dialog"
        status: pass
    human_judgment: false
  - id: D3
    description: "With no usable Git (missing or too old) Add This Library and Reinstall This Library are disabled with the reason as tooltip, and calling their handlers starts no plan job and records no dialog"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_no_usable_git_blocks_add_and_reinstall_before_a_plan"
        status: pass
    human_judgment: false
  - id: D4
    description: "A failed Discard Download (git Add preview, KiCad-way package preview) and a failed Keep Current Version each show one error dialog titled after the job with the line the log holds; a discard that succeeds and the deletion a closing window makes show none"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_failed_discard_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_add.py#test_successful_discard_and_a_closing_window_show_no_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_failed_kicad_discard_shows_one_dialog"
        status: pass
      - kind: unit
        ref: "tests/test_catalog_dialog_kicad.py#test_failed_keep_current_version_shows_one_dialog"
        status: pass
    human_judgment: false
  - id: D5
    description: "CLAUDE.md and the User Guide's catalog page name the licence-page refusal and the failed deletion among the catalog's dialogs"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_catalog_page_names_the_refusal_and_discard_boxes"
        status: pass
    human_judgment: false

duration: 7min
completed: 2026-12-02
---

# Phase 18 Plan 23: Catalog licence-page refusals and failed discards show a dialog (A9b, WR-04) Summary

**A catalog licence page that opens with a refusal now also shows it in one dialog titled after the job, a download the app cannot delete shows one error dialog, and the no-Git test pins that Add and Reinstall are disabled before any plan.**

## What was built

### Licence page refusals (Task 1, tracer)

`_notify_plan_refusals(plan)` runs right after `_enter_page("licence")` in `_on_planned` (git Add and Reinstall) and `_on_kicad_planned` (the KiCad way). It reads `plan.refusals`; with none it returns, otherwise it calls `_notify_failure(self._failure_kind(), joined_text, severity)` once, so the title is `Add Library` or `Reinstall Library` (a KiCad-way add keeps `Add Library`). The route to `notify.show_outcome(` is still the single call in `_notify_failure`.

Refusal codes each plan kind can carry and the dialog each gives (all are errors today, one dialog per plan, title after the job, the sentences the page shows):

| Plan | Refusal | Code |
|------|---------|------|
| git Add | library already listed | `catalog.already_listed` |
| git Add | `ThirdParty` folder already there but not in the catalog | `catalog.unlisted_in_way` |
| git Add / Reinstall | path-variable conflict | from `_var_conflict` |
| git Reinstall | folder already there | from `_folder_exists` |
| git Add / Reinstall | not enough free space | `catalog.no_space` |
| KiCad way | KiCad open, or its state not known | `catalog.kicad_running`, `catalog.kicad_unknown` |
| KiCad way | KiCad's settings not found, folder or package refusals, not enough free space | `pcm_ops` plan refusals |

The git flow's `plan.kicad_open` (the amber `KiCad is open (...)` advice line, D-14) is not a refusal and shows no box. Nothing is logged for plan-time refusals; the page and the box hold them.

### No usable Git (Task 1)

No code change was needed. `_refresh_detail_buttons` already disables the Add and Reinstall buttons with `GIT_MISSING_TIP` (`Git was not found.`) or `GIT_TOO_OLD_TIP` (`Your Git is too old for the catalog.`) through `_external_block`, and `_begin_flow` returns on `_action_block()` before any plan job starts. `test_no_usable_git_blocks_add_and_reinstall_before_a_plan` (two cases) pins the disabled buttons, the tooltips, that `_on_add_clicked` and `_on_reinstall_clicked` leave `plan_calls == 0`, no flow, no page and no job, and that no dialog is recorded.

### Failed discards (Task 2)

| Path | Dialog |
|------|--------|
| `_on_discarded` (Discard Download on the git Add preview and the KiCad-way package preview), Issue branch | error, title after the job (`Add Library`, `Reinstall Library`, `Add by URL`), the `LOG_DISCARD_FAILED` line |
| `_on_update_discarded` (Keep Current Version of a KiCad-way update), Issue branch | error, `Update Library`, the same line |
| a discard that succeeds | none |
| `_release_download` (window closing, folder switch) | none, log only |

Both handlers notify before `_leave_pages` because that call clears the flow `_notify_failure` needs.

### Docs (Task 3)

CLAUDE.md: the Library Catalog bullet names the licence page that opens with a refusal and the failed Discard Download or Keep Current Version; the Dialogs bullet's catalog clause adds that the licence page's box holds the sentences the page shows. The User Guide's catalog page says so in one added clause.

## Task Commits

1. Task 1 RED: `abf4783` test(18-23): a licence page that opens with a refusal shows one dialog; no usable Git blocks ... (failing)
2. Task 1 GREEN: `10bb5a2` feat(18-23): a catalog licence page that opens with a refusal also shows it in one dialog
3. Task 2 RED: `8baa4da` test(18-23): a failed Discard Download or Keep Current Version shows one dialog ... (failing)
4. Task 2 GREEN: `269b2df` feat(18-23): a downloaded copy that could not be deleted shows one error dialog
5. Task 3: `fa588f1` docs(18-23): CLAUDE.md and the User Guide name the two new catalog dialogs

Tracer gate: the tracer's verify (the two catalog window test modules, 94 passed, and the no-Git test, 2 passed) was re-run before Task 2; passed, expansion continued.

## RED evidence

- Task 1: `env/Scripts/python.exe -m pytest tests/test_catalog_dialog_add.py tests/test_catalog_dialog_kicad.py -n 0 -q -k "licence_page_refusal or no_usable"`: 2 failed, 3 passed. Both failures stopped at `(call,) = dialogs.calls` with `not enough values to unpack (expected 1, got 0)`, the missing dialog; the no-Git test passed, as expected, since it pins existing behaviour.
- Task 2: `... -k "discard"` plus `-k "keep_current"`: 3 failed (`test_failed_discard_shows_one_dialog`, `test_failed_kicad_discard_shows_one_dialog`, `test_failed_keep_current_version_shows_one_dialog`), each at the same unpack of `dialogs.calls`; the success-and-closing test passed.
- Semantic assessment: each failing test ran up to its planned assertion, so each fails for the missing feature, not for a setup, import or fixture fault. The classifier `gsd_run check tdd-red-evidence` was not run (earlier plans of this phase recorded RED the same way).

## Deviations from Plan

None - plan executed exactly as written. (The Task 2 tests were first written together with Task 1's and then split out, so each RED commit holds only its own task's tests.)

## Verification

- Task 1 verify: 94 passed in the two catalog window modules; the no-Git test 2 passed with `-n 0`. Task 2 verify (six catalog modules): 286 passed. Task 3 verify: `tests/test_help_dialog.py` and `tests/test_docs_split.py` 127 passed.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6202 passed, 4 skipped** (111 s; the four skips are the symlink-privilege and real-config skips already in the budget).
- Acceptance greps: `def _notify_plan_refusals` 1, `self._notify_plan_refusals(plan)` 2, `notify.show_outcome(` 1, `_notify_failure(` 13, `opens with a refusal` in CLAUDE.md 2 lines, `a downloaded copy that cannot be deleted` in help_dialog.py 1; every named test exists.
- Line endings: catalog_dialog.py and the catalog tests stay LF (0 CR); CLAUDE.md, help_dialog.py and tests/test_help_dialog.py keep CR count equal to line count (143, 1399, 1598).
- `prepublish_scan` clean before every commit.

## Known Stubs

None.

## Threat Flags

None. T-18-60 (a failed discard only in the log) is mitigated by the error dialog and its two tests; T-18-61 (markup in the refusal text) is covered because `notify.show_outcome` renders plain text.

## Self-Check: PASSED

The five commits above are ancestors of HEAD, and every file under key-files exists on disk.
