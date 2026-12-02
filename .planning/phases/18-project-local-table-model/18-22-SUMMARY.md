---
phase: 18-project-local-table-model
plan: 22
subsystem: ui
tags: [pyside6, main-window, dialogs, path-variables, drag-and-drop, gap-closure, wr-01, wr-02, wr-03, in-04, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the one outcome-dialog route (MainWindow._notify, 18-13) and its A4 routing (18-16) that the re-review found four hazards in
provides:
  - "_sync_path_vars(origin=None, requested=False) with _path_var_origin, _path_var_requested, _path_var_asked, _question_parent and _end_path_var_step"
  - The path-variable question and dialog open over the window the step started from (catalog window, migration window, else the main window)
  - A path-variable offer that came by itself and never asked stays in the log
  - The drop's Import Part dialog and the accepted drop's import window come on the next loop turn
  - notify.show_outcome deletes its box after exec()
affects: [18-23, 18-24, 18-25]

actuals:
  tokens: 10150
  tasks: 3
  commits: 5
commits: 5
plan_head_before: 0d4af816df3c2dcb342b2b3a58cdf18183fc2ea1
plan_head_after: 8cd828a2513e5b9be005a0fc6741b9987b66cdba

tech-stack:
  added: []
  patterns:
    - "The window a modal question opens over travels in an attribute (_question_parent) set around the call, so the fixed-signature test stand-ins of _question and _ask_kicad_open stay valid"
    - "A modal box that a drop would start is posted with QTimer.singleShot(0, self, ...) after the event has been decided"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/notify.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_main_window_project.py
    - tests/test_main_window_import.py
    - tests/test_notify.py
    - tests/test_help_dialog.py

key-decisions:
  - "The rule for the path-variable dialog keys on whether the confirm was called (_path_var_asked), not on the issue code, because several codes arise on both sides of the question"
  - "A step the user asked for (the catalog's Set Path Variables... button) keeps showing every warning and error; an offer after Generate Tables, Install Part, a folder switch or a catalog job shows a dialog only after its question was asked"
  - "_question_parent is set and cleared inside _confirm_path_var_changes (a finally), and _question and _kicad_open_box read it; the chooser step never sets it, so its boxes stay over the main window"

requirements-completed: [TBL-06]

coverage:
  - id: D1
    description: "Set Path Variables... in the catalog and the offer after an Add or Reinstall ask over the catalog window; a step that cannot run says so in a dialog over the catalog window when the user asked for it"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_catalog_jobs.py#test_set_path_variables_asks_over_the_catalog_window"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_catalog_jobs.py#test_catalog_offer_asks_over_the_catalog_window"
        status: pass
    human_judgment: false
  - id: D2
    description: "Generate Tables pressed in the migration window opens the path-variable question and dialog over that window; from the main window they open over the main window"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_passes_its_window_to_the_path_variable_step"
        status: pass
    human_judgment: false
  - id: D3
    description: "A path-variable offer that came by itself and never asked (settings not found, kicad_common.json missing or unreadable, a git worktree) shows no second dialog after Generate Tables; a requested step or one that asked still shows its warnings and errors, and the state of the step is gone when it ends"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window.py#test_path_variable_dialogs_follow_the_asked_rule"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_without_kicad_settings_shows_only_its_own_dialogs"
        status: pass
    human_judgment: false
  - id: D4
    description: "A drop that is ignored logs at once and shows its Import Part dialog after the drop; an accepted drop opens the import window after the drop; a drop refused while busy stays a status-bar message"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_import.py#test_ignored_drop_shows_its_dialog_after_the_drop"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_accepted_drop_opens_the_import_window_after_the_drop"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_drop_refused_while_busy"
        status: pass
    human_judgment: false
  - id: D5
    description: "An outcome box is deleted once it closes and does not stay behind as a hidden child of its window"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_notify.py#test_box_is_deleted_after_it_closes"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide say when the path-variable step shows a dialog, over which window its question opens, and that a drop's box comes after the drop"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_path_variable_section_says_when_it_stays_quiet"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py"
        status: pass
    human_judgment: false
  - id: D7
    description: "That a real drop from Explorer is no longer held by the box, and that the question really opens over the catalog window on the owner's desktop"
    verification: []
    human_judgment: true
    rationale: "The offscreen tests pin the order of events and the parent; only a real drag from Explorer and a real catalog window show the felt behaviour"

duration: 40min
completed: 2026-12-02
---

# Phase 18 Plan 22: Dialog hazards of the re-review (WR-01, WR-02, WR-03, IN-04) Summary

**The path-variable question and its dialog open over the window the step started from, an automatic offer that never asked stays in the log, a drop shows its box and opens the import window only after the drop has ended, and an outcome box is deleted when it closes.**

## Performance

- **Duration:** about 40 min (start time not recorded exactly)
- **Completed:** 2026-12-02
- **Tasks:** 3
- **Files modified:** 10

## The path-variable dialog rule as coded

- **State** on `MainWindow`: `_path_var_origin` (the window the running step started from, None for the main window), `_path_var_requested` (the user asked for the step), `_path_var_asked` (the confirm was called during this step), `_question_parent` (the window the open question is over).
- **Which steps are requested:** only the catalog's Set Path Variables... button (`path_vars_requested` is connected to `_sync_path_vars(origin=dialog, requested=True)`). Every other caller is an offer by itself: `_on_generate` passes `origin=origin` (the migration window or the catalog window when Generate Tables was pressed there, else None), `_offer_catalog_path_vars` passes `origin=self._catalog`, `_offer_path_vars_after_switch` and `_finish_post_install` pass nothing.
- **When `_path_var_asked` is set:** `_confirm_path_var_changes` sets it first thing, before either the Yes/No question or the KiCad-open variant. `sync_kicad_path_vars` calls the confirm only when a variable would change, so an up-to-date Generate asks nothing.
- **What is shown:** `_on_path_var_check` still logs every issue; it calls `_notify_issues(..., origin=self._path_var_origin)` only when `_path_var_requested or _path_var_asked`. A Retry keeps all four values for the second look.
- **Where the state resets:** `_end_path_var_step()` (busy False, origin None, requested and asked False, `_question_parent` None) at the two places that used to clear `_path_var_busy`: the close-after-check early return and the normal end. `_question_parent` is also cleared in a `finally` around each question.
- **Windows:** the question (`_question`, and `_kicad_open_box` for the KiCad-open variant) opens over `_question_parent or self`; the dialog over `_dialog_parent(origin)`. `_question` and `_ask_kicad_open` keep their signatures (the fixtures replace them with fixed ones). The chooser step never sets `_question_parent`, so its boxes stay over the main window.

## The drop's order of events

1. `dropEvent` decides: busy refusal (status bar, no box), several URLs, not a local file, not a zip or folder, or accept.
2. An ignored drop writes its warning line to the log at once, ignores the event and returns; `QTimer.singleShot(0, self, ...)` shows the `Import Part` dialog on the next loop turn.
3. An accepted drop calls `acceptProposedAction()` and returns; `QTimer.singleShot(0, self, lambda p=path: self._open_import(p))` opens the import window (or the information box `_open_import` shows while the migration window is open or the catalog works) afterwards. `_open_import` already refuses while busy, so a scan that starts in between is handled.

`notify.show_outcome` now calls `box.exec()` in a try and `box.deleteLater()` in its finally.

## Tests moved to the new rule

- `tests/test_main_window.py::test_path_variable_outcomes_show_dialogs` was replaced by `test_path_variable_dialogs_follow_the_asked_rule`: the old expectations now run with `requested=True`; the new quiet and asked cases are added. No other existing test expected a `KiCad Path Variables` dialog after an offer that never asked, so none else moved and no code was loosened.
- `tests/test_main_window_import.py`: `test_drop_one_zip_opens_dialog` and `test_ignored_drop_shows_a_dialog` now wait for the event loop before reading `opened` and `dialogs.calls`; two new tests pin the order.

## Task Commits

1. **Task 1: Tracer, path-variable origin and the asked rule** - `649d407` (test, RED), `bb9aeb8` (feat, GREEN)
2. **Task 2: deferred drop, deleted box** - `856860d` (test, RED), `0b405c2` (feat, GREEN)
3. **Task 3: CLAUDE.md and the User Guide** - `8cd828a` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

## RED evidence

- Task 1 command: `env/Scripts/python.exe -m pytest tests/test_main_window_catalog_jobs.py tests/test_main_window_project.py tests/test_main_window.py -n 0 -q -k "asks_over_the_catalog or asked_rule or passes_its_window or without_kicad_settings"`: 5 failed. The two catalog tests and the Generate tests failed on assertions for the planned behaviour (`['missing'] == [<catalog window>]` for the question's parent, a `KiCad Path Variables` dialog recorded where none was expected); `test_path_variable_dialogs_follow_the_asked_rule` failed with `TypeError: _sync_path_vars() got an unexpected keyword argument 'requested'`, the missing feature.
- Task 2 command: `env/Scripts/python.exe -m pytest tests/test_notify.py tests/test_main_window_import.py -n 0 -q`: 3 failed. The two drop tests failed on `assert opened == []` / `assert dialogs.calls == []` inside the drop; `test_box_is_deleted_after_it_closes` ran its control (the box is a child after exec) and failed on the deletion assertion.
- Semantic assessment: each target test executed up to its planned assertion, so each fails for a missing feature, not for a setup, import or fixture fault. The classifier `gsd_run check tdd-red-evidence` was not run (earlier plans of this phase recorded RED the same way, as pytest text).

## Deviations from Plan

None - plan executed exactly as written. (The plan's `grep -c "deleteLater"` count of 1 held after one docstring rewording; the file has exactly one call.)

## Issues Encountered

None.

## Verification

- Task 1 verify (ten window modules): 509 passed. Task 2 verify: 90 passed. Task 3 verify: tests/test_help_dialog.py and tests/test_docs_split.py 126 passed; `prepublish_scan` clean before every commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6193 passed, 4 skipped** (114 s; the four skips are the symlink-privilege and real-config skips already in the budget).
- Acceptance greps: `_path_var_origin` 5, `_question_parent` 6, `requested=True` 1, `_path_var_asked` 5, `notify.show_outcome(` 1, `def _question(self, title, text, buttons, default)` 1, `QTimer.singleShot(0, self` 5, `deleteLater` in notify.py 1.
- Line endings: main_window.py, tests/test_main_window.py, tests/test_main_window_import.py, CLAUDE.md, help_dialog.py and tests/test_help_dialog.py keep CR count equal to line count; notify.py, tests/test_notify.py, tests/test_main_window_project.py and tests/test_main_window_catalog_jobs.py stay LF.

## Known Stubs

None.

## Threat Flags

None. T-18-57 (no modal box inside dropEvent), T-18-58 (the question's parent is the step's origin, No stays the default) and T-18-59 (boxes deleted after exec) are mitigated as the plan says.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 18-23. The owner can check D7: drop a wrong file from Explorer (Explorer should not hang behind the box) and press Set Path Variables... in the catalog (the question should open over the catalog window).

## Self-Check: PASSED

- Commits 649d407, bb9aeb8, 856860d, 0b405c2 and 8cd828a exist on main.
- Modified files exist; no new source file was created.
- The quick gate is green.
