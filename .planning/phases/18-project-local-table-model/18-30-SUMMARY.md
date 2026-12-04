---
phase: 18-project-local-table-model
plan: 30
subsystem: ui
tags: [action-bar, a14, wr-01, path-variables, shiboken6, gap-closure, tbl-03, tbl-04, tbl-05, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the action bar (18-27, A11), the path-variable step and its origin window (18-22), the KiCad process check (18-26)
provides:
  - "A14: Rescan right after the green + Import Part into Custom... button at the same height, nothing at the right end of the action bar"
  - "WR-01: a path-variable step whose origin window was deleted opens its question and dialogs over the main window and always ends"
  - "IN-01..IN-04: plan.refusals read directly, Source members with auto() values, the kicad_process docstring, the two Import Part actions explained and pinned in step"
affects: [18-31]

actuals:
  tokens: 11399
  tasks: 3
  commits: 3
commits: 3
plan_head_before: 6067cb5eef2c317146dd989555fe37daf0b3b919
plan_head_after: adbbf4b7b1ba58b67f0faf318bef731d79e35068

tech-stack:
  added: []
  patterns:
    - "shiboken6.isValid guard before a Qt object is handed to Qt as a parent (WR-01)"
    - "except BaseException cleanup that ends a step and re-raises, instead of a finally, so a normal Retry keeps the step busy"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/catalog_dialog.py
    - kicad_lib_manager/collection.py
    - kicad_lib_manager/kicad_process.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window_import.py
    - tests/test_main_window_project.py
    - tests/test_main_window.py
    - tests/test_main_window_catalog.py
    - tests/test_main_window_root.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "A14 is layout only: the bar order is the green button, Rescan, a stretch; Rescan's minimum height is the green button's size hint and it gets no style sheet, so it keeps the native look and the window's minimum size does not grow"
  - "WR-01: _live_origin() and _dialog_parent hand Qt the origin only while shiboken6.isValid is True; _on_path_var_check ends the step and re-raises on any exception (an except, not a finally, because the Retry branch returns normally and must keep the step busy)"
  - "IN-04: both Import Part actions stay (their tips differ by contract); a comment says so and test_import_actions_stay_in_step pins the same enabled state in every busy state"
  - "IN-02: Source keeps its four members with auto() values; the old tag strings live on only as _OLD_SOURCE_TAGS in the start-log test"

requirements-completed: [TBL-03, TBL-04, TBL-05, TBL-06]

coverage:
  - id: D1
    description: "A14: Rescan follows the green Import Part button directly at the same height, nothing at the right end of the action bar; tooltips, shortcuts, busy rules and actions unchanged; the window's minimum size is unchanged"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_rescan_follows_the_import_button"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_action_bar_never_widens_the_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_top_of_window_layout"
        status: pass
    human_judgment: true
    rationale: "The owner looks at one picture of the window in plan 18-31 (A14 is the owner's layout request)"
  - id: D2
    description: "WR-01: a deleted origin window never parents the question, the KiCad-open box or the outcome dialog, and the step always ends even when a box raises"
    requirement: TBL-05
    verification:
      - kind: unit
        ref: "tests/test_main_window.py#test_deleted_origin_sends_the_question_to_the_main_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_deleted_origin_builds_the_kicad_open_box_on_the_main_window"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_path_variable_step_ends_when_its_question_raises"
        status: pass
    human_judgment: false
  - id: D3
    description: "IN-01..IN-04 closed with no behaviour change: catalog plan.refusals, Source auto() values, kicad_process docstring, the two Import Part actions pinned in step"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_main_window_catalog.py#test_import_actions_stay_in_step"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_start_log_names_the_source_with_its_sentence"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md and the User Guide say Rescan sits right after the Import Part button, and that the path-variable question opens over the main window when its window was closed"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_describes_the_library_folder"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_path_variable_section_says_when_it_stays_quiet"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-12-04
---

# Phase 18 Plan 30: Fourth gap round code (A14, WR-01, IN-01..IN-04) Summary

**Rescan now follows the green Import Part button at the same height with nothing at the right end of the action bar, and a path-variable step whose origin window was deleted opens over the main window and always ends (shiboken6.isValid guard plus an end-and-re-raise cleanup), with the four review notes closed.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-12-04T10:35:41Z
- **Completed:** 2026-12-04T10:44:37Z
- **Tasks:** 3
- **Files modified:** 13

## Accomplishments

- **Action bar as coded (A14):** `_build_ui` adds `_import_bar_button`, `_rescan_btn`, then `addStretch(1)`; `_rescan_btn.setMinimumHeight(self._import_bar_button.sizeHint().height())` raises Rescan to the green button's height (size hints offscreen: green 30, Rescan native 20, bar minimum height 30); Rescan has no style sheet. Tooltips, shortcuts, `_refresh_busy_controls`, `_sync_import_bar_button` and drag and drop are untouched.
- **MainWindow.minimumSizeHint() (offscreen project harness, `ticked_scan()`):** before 686 x 451, after 686 x 451 (after <= before in width and height).
- **18-27 assertions rewritten for A14:** the right-edge assertion (`bar.width() - (left(w._rescan_btn) + w._rescan_btn.width()) <= 12`) is gone from `test_action_bar_between_the_project_box_and_the_trees`; `test_top_of_window_layout` now also checks that Rescan's left edge is 0 to 12 px right of the green button's right edge; `test_action_bar_never_widens_the_window` also checks that hiding and showing Rescan leaves `minimumSizeHint()` unchanged in both dimensions and that the bar's minimum height is not above the green button's size-hint height.
- **WR-01 as coded:** `import shiboken6`; `_live_origin()` returns the step's origin only while `shiboken6.isValid(origin)`; `_confirm_path_var_changes` sets `_question_parent` from it; `_on_path_var_check` passes `origin=self._live_origin()` to `_notify_issues` and wraps everything after the close-after-check return in a try whose `except BaseException` resets `_offer_from_switch`, calls `_end_path_var_step()` and `_refresh_library_actions()`, ends the catalog's finishing state when it was a catalog offer, and re-raises; `_dialog_parent` treats a deleted origin like none.
- **IN-01:** `_notify_plan_refusals` reads `plan.refusals` directly. **IN-02:** `Source` members are `auto()`; the only reader of a member's value was `tests/test_main_window_root.py` (grep recorded: startup.py, first_run_dialog.py, tests/test_collection.py, tests/hungcheckchild.py and the window use members only), which now loops over `_OLD_SOURCE_TAGS`. **IN-03:** the kicad_process module docstring now reads: "Stdlib only, no shell is used. `kicad_running_strict` never maps a failed listing to "KiCad closed": it returns None (unknown), and the callers that write into KiCad's folders refuse on it (D-43). `kicad_running` returns an empty list for a failed listing, for the warn-only callers (the path-variable step and the import hint, D-15). On Windows the program names are read with the Toolhelp snapshot (A13); the tasklist / ps read, made once more when the first read fails (A9a), is the fallback." (docstring lines only; `git diff --stat` shows 5 insertions, 3 deletions). **IN-04:** the no-op `setIconText` line is gone; a comment above `_import_part_action` explains the two actions; `test_import_actions_stay_in_step` pins the same enabled state idle, during a scan, a catalog job and the catalog's finishing, and the tips.
- **Docs:** CLAUDE.md Action bar bullet ("and right after it **Rescan** ... at the same height ... the rest of the row is empty") and Dialogs bullet ("over the main window when that window was closed before they show"); User Guide library_folder page (A14 clause and the WR-01 sentence "If you close that window before it shows, it opens over the main window.") and selecting page (Rescan right after the green button).

## RED failures of the new tests

- `test_rescan_follows_the_import_button` (at 6067cb5): the layout's second item was the stretch, not Rescan (`assert None is <QPushButton>` on `layout.itemAt(1).widget()`).
- `test_deleted_origin_sends_the_question_to_the_main_window`: the question recorder saw the dead origin wrapper instead of None (the `_confirm_path_var_changes` line was reverted for the RED run).
- `test_deleted_origin_builds_the_kicad_open_box_on_the_main_window`: `QMessageBox(self._question_parent or self)` on the deleted wrapper raised inside the slot (the traceback ends at `_kicad_open_box`) and the step stayed busy, so the 5 s wait failed.
- `test_path_variable_step_ends_when_its_question_raises`: `_path_var_busy` stayed True, so the wait timed out.
- The docs tests (`test_help_library_folder_page`, `test_claude_md_describes_the_library_folder`) failed on the new A14 phrases before the docs were edited.

## Task Commits

1. **Task 1: Rescan right after the green Import button (A14)** - `36c89b7` (feat)
2. **Task 2: path-variable step never parents a box on a deleted window and always ends (WR-01)** - `642a97f` (fix)
3. **Task 3: IN-01..IN-04 cleanups** - `adbbf4b` (refactor)

**Plan metadata:** this SUMMARY's docs commit (see git log).

## Files Created/Modified

See the frontmatter `key-files`. No file was created.

## Decisions Made

See `key-decisions`. The tracer gate of Task 1 passed (all four modules green) before Task 2 started.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Line endings of three "LF" files**
- **Found during:** Task 1 and Task 3 (checking line endings before editing)
- **Issue:** the plan says `tests/test_main_window_project.py`, `kicad_lib_manager/widgets/catalog_dialog.py` and `tests/test_main_window_catalog.py` are LF and must stay LF (no CR). All three are CRLF at 6067cb5 (CR count equals line count).
- **Fix:** kept each file's existing line endings (edited with the Edit tool, which preserves CRLF); nothing was converted, so the diffs stay line-minimal. The acceptance criterion "no CR" for those three files is therefore not met by design: it contradicted the files' real state.
- **Files modified:** tests/test_main_window_project.py, kicad_lib_manager/widgets/catalog_dialog.py, tests/test_main_window_catalog.py
- **Verification:** CR count equals line count in every file I touched, before and after.

---

**Total deviations:** 1 auto-fixed (1 blocking, a wrong premise in the plan)
**Impact on plan:** none on behaviour; only the plan's line-ending note was wrong.

## Issues Encountered

None.

## Verification

- Task commands: Task 1 306 passed; Task 2 424 passed; Task 3 597 passed.
- Quick gate before the SUMMARY commit: `pytest -x -q --tb=short -p no:cacheprovider` gave 6241 passed, 4 skipped (symlink privilege and real-KiCad-config skips), within the skip budget of 10.
- Pre-publish scan (`--tree` on every changed file) was clean before each commit.

## Known Stubs

None.

## Threat Flags

None: no new endpoint, auth path or file access; the plan's T-18-77 to T-18-81 mitigations are the tests listed above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 18-31 (the gate and the owner's one-picture check of A14).

## Self-Check: PASSED

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-04*
