---
phase: 18-project-local-table-model
plan: 11
subsystem: project-tables
tags: [kicad-project-box, recent-list, off-thread, gap-closure, a3, tbl-03, tbl-04]

requires:
  - phase: 18-project-local-table-model
    provides: the off-thread project check, line A, the shared project check and the Generate rules (plans 18-01 to 18-10)
provides:
  - No "Existing ... table found" line is logged on any box change, at the start or at Rescan (finding 6a, A3)
  - A Browse pick is resolved by the same off-thread check as a typed folder; only a project is stored in the recent list (IN-03)
  - The recent list is refilled from what the box already holds without disk access, then checked for gone projects off the GUI thread (WR-02)
  - The dead 18-04 existence-check code is gone (WR-03)
  - A Generate whose write failed leaves the recent list alone (IN-01)
affects: [18-12 to 18-19 gap plans, verify-work]

actuals:
  tokens: 6700
  tasks: 3
  commits: 5
plan_head_before: af2bb83f4c48720b271370db5328ce4ff4f680cc
plan_head_after: e50a283bbda8917e6fdbd025c644a813645cbd02
commits: 5

tech-stack:
  added: []
  patterns:
    - "A box handler never resolves a folder or lists the stored recent list on the GUI thread: the answer comes from run_in_background, the refill from project_from_file (path only)"
    - "A live recent-list check keeps what the user sees: the project shown, else the typed text, else the first item with line A following"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/kicad_project.py
    - CLAUDE.md
    - tests/test_main_window_project.py
    - tests/test_main_window.py
    - tests/test_main_window_migration.py
    - tests/test_main_window_root.py
    - tests/test_kicad_project.py

key-decisions:
  - "_use_destination no longer resolves anything: it puts the pick in the box as typed text and calls _resolve_project(remember=True); only a PROJECT answer for the text the box still holds is remembered, so a pick that is no project keeps its line A state and is never stored"
  - "_remember_project refills the box from the project plus the items already in it (project_from_file, no disk) and starts the project-list-check task; _set_dest_items (stored list resolved in place) is used only by the construction, before the window is shown"
  - "The live recent-list check does nothing when the box's item data already equal the answer's files in order; otherwise it refills and keeps the current project, or the typed text, or falls to the first item and re-resolves line A"

patterns-established:
  - "Remember after the answer, not before: the recent list changes when the off-thread check or a successful write says the project is real"

requirements-completed: [TBL-03, TBL-04]

coverage:
  - id: D1
    description: "No Existing ... table found line on a box change (global folder confirmed or activated, a project with lists, a Browse pick), at a Rescan or at the start"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_no_existing_tables_line_on_a_box_change"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_destination_change_logs_no_table_lines_and_never_on_keystrokes"
        status: pass
    human_judgment: false
  - id: D2
    description: "A Browse pick shows Checking the folder... and is resolved off the GUI thread; the recent list is stored only after the answer; the box handlers and the refill read no disk on the GUI thread"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_browse_pick_resolves_off_the_gui_thread"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_box_handlers_read_no_disk_on_the_gui_thread"
        status: pass
    human_judgment: false
  - id: D3
    description: "A Browse pick that is no project is never stored; a failed Generate does not move the project to the top; gone projects leave the list through the live check"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_a_browse_pick_that_is_no_project_is_not_stored"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_failed_generate_does_not_remember_the_project"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_recent_projects_backstop"
        status: pass
    human_judgment: false
  - id: D4
    description: "project_from_file gives the PROJECT state of a stored path with no disk access"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_project_from_file"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 11: Box handlers off the GUI thread, recent list truthful Summary

**The KiCad project box no longer logs misleading "Existing ... table found" lines, resolves Browse picks and the recent-list refill off the GUI thread (new `project-list-check` task plus the disk-free `project_from_file`), stores only real projects, and remembers a project only after a Generate whose write did not fail.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-12-02
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 8

## Accomplishments

- Finding 6a / A3: `_log_existing_tables` and its four calls (construction, Rescan, box change, Browse pick) are deleted; the tick read-back line is the only statement about what a picked project's lists hold.
- WR-02: `_use_destination` no longer calls `kicad_project.resolve`; the pick goes into the box as typed text and `_resolve_project(remember=True)` resolves it on the `project-check` task (line A reads `Checking the folder...` meanwhile). `_remember_project` refills the box from `project_from_file` of the items it holds and starts the `project-list-check` task, whose work is `remembered_projects(history, kicad_global_folders(config_base))`, so not even KiCad's settings folder is listed on the GUI thread.
- IN-03: a pick that is no project (a `.kicad_pro` inside KiCad's global folder, a missing file, a folder with none or several) stays as typed text with its line A state, is not stored and does not appear after a restart.
- WR-03: `_prune_dest_items`, `_on_dest_existence`, the `_dest_check` attribute (with its comment and the cancel in `closeEvent`) are gone; the tests that called them drive the live path.
- IN-01: `_remember_project(project)` in `_on_generate` runs only when `not written.failed`, right after the issues are logged and before the checkout warning and the path-variable question.
- CLAUDE.md, Project library lists bullet: says what the recent list keeps, that the refill needs no disk and the check runs off the GUI thread, and that no table lines are logged on a box change.

## The live recent-list check

`_check_project_list(history)` bumps `_project_list_seq`, cancels the previous task and runs `remembered_projects` on a background task (failures ignored, so the box keeps its items). `_on_project_list_checked(seq, states)` drops an answer that is not the newest or arrives while closing, and does nothing when the item data of the box already equal the answer's files in order. Otherwise it refills through `_fill_dest_items(states)` and keeps what the user sees: the previous current item when its project is still listed (found by `os.path.normcase`), else a typed text (an item without data) as the edit text with no item current, else the first item with `_resolve_project()` so line A follows. It runs after a Browse pick, a Generate that wrote and an Install Part that changed a row; the construction still resolves the stored list in place (`_populate_dest_combo`, before the window is shown).

## Tests rewritten from the dead existence check

- `test_recent_items_show_name_and_folder`: after the display asserts, the project `a` is deleted, `_check_project_list(history)` starts, a folder is typed before the answer, and the typed text stays while `a` leaves the box.
- `test_recent_projects_backstop` (tests/test_main_window_project.py): one of ten project folders is deleted, another is picked with `pick`; nine items remain in order with the picked one first and current, and a fresh `_populate_dest_combo()` also drops the gone one.
- `test_typed_destination_survives_rescan` (tests/test_main_window.py): the gone item is made gone on disk and `_check_project_list(items)` replaces the answer handler call; the typed folder stays in all four Rescan variants.
- Tests that relied on the synchronous Browse pick wait for `window._project_check is None`: `test_browse_picks_a_project_file`, the migration Result view's Browse test and `test_destination_changed_in_the_result_view_is_used_by_generate`, and `test_ticks_after_a_switch_come_from_the_projects_lists` in tests/test_main_window_root.py. `test_long_project_names_elide` already waited.
- `test_destination_change_only_logs_and_never_on_keystrokes` became `test_destination_change_logs_no_table_lines_and_never_on_keystrokes`; `test_blank_destination_never_reads_the_working_directory` lost only its call of the deleted helper.

No test was weakened.

## Task Commits

1. Task 1 RED: `ca8e63f` test(18-11): a Browse pick resolves off the GUI thread, no table lines on a box change
2. Task 1 GREEN: `e4acf51` feat(18-11): a Browse pick resolves through the off-thread project check and stores only a project; no table lines on a box change
3. Task 2 RED: `a8f479f` test(18-11): recent list refilled without disk access and checked off the GUI thread; only a written project is remembered
4. Task 2 GREEN: `393cae1` feat(18-11): recent list refilled without disk access and checked off the GUI thread; the dead existence check goes; only a written project is remembered
5. Task 3: `e50a283` docs(18-11): CLAUDE.md says the recent list keeps only projects and is checked off the GUI thread, and no table lines are logged on a box change

## Deviations from Plan

None - plan executed exactly as written. One small addition inside the plan's intent: a project answer is remembered only while the box still holds the text that was picked (`self._dest_text() == text`), so text the owner typed while the check ran is never overwritten by the refill; otherwise the typed-project adoption path applies.

## Tracer gate

Task 1 was `type="tracer"`; its verify command (the three window test modules, `-n 0`, 163 tests) was green before Task 2 started. The tdd RED runs failed on the planned assertions (Browse stored before its answer, an `Existing sym-lib-table` line logged); the Task 2 RED run failed on missing symbols (`project_from_file`, `_check_project_list`) and on the failed-Generate assertion.

## Verification

- Task 1, 2 and 3 automated commands: pass (tests/test_kicad_project.py, test_main_window_project.py, test_main_window.py: 212 passed, 1 skipped; the eight window modules: 315 passed; tests/test_docs_split.py: 20 passed).
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gives 6088 passed, 4 skipped (symlink privilege and real-config skips), 43 corpus tests deselected.
- `scripts/prepublish_scan.py` was clean before each commit.
- CRLF kept in main_window.py, CLAUDE.md, test_main_window.py, test_main_window_migration.py and test_main_window_root.py (edited with the Edit tool only).

## Known Stubs

None.

## Threat Flags

None. T-18-35, T-18-36 and T-18-38 are mitigated as planned.

## Self-Check: PASSED

- Files modified exist; commits ca8e63f, e4acf51, a8f479f, 393cae1, e50a283 are ancestors of HEAD.
- Acceptance greps: `_log_existing_tables`, `_prune_dest_items`, `_on_dest_existence`, `_dest_check`, `preserved on generate` all 0; `def _check_project_list`, `"project-list-check"`, `def project_from_file` each 1; the five new tests present; `is never stored` in CLAUDE.md.
