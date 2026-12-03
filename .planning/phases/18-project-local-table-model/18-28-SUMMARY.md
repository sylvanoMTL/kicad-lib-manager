---
phase: 18-project-local-table-model
plan: 28
subsystem: ui
tags: [pyside6, library-tree, tick-lock, item-delegate, gap-closure, a12, g3, tbl-03, tbl-04]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the tick lock (set_ticks_locked, ticks_locked, _apply_tick_lock) of 18-21 and the action bar of 18-27
provides:
  - "_LockedTickDelegate on column 0 of both trees: a locked tick box is drawn greyed, nothing else changes"
  - "_apply_tick_lock repaints both viewports when the lock is applied or lifted"
affects: [18-29]

actuals:
  tokens: 9000
  tasks: 2
  commits: 4
commits: 4
plan_head_before: f9987ea953ae373a4e65075369c05aa82596c840
plan_head_after: f28db4e67bc07061360e6803371f1ce26b778d33

tech-stack:
  added: []
  patterns:
    - "A paint-only item delegate that reads the lock from its widget when it paints and paints the cell in two clipped passes (the cell without the box, the box from a disabled option)"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/library_table.py
    - tests/test_library_table_widget.py
    - tests/test_main_window_project.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The greyed look is drawn by two clipped paint passes, not by copying the palette: the planner's probe showed the palette copy leaves the Fusion box unchanged"
  - "The delegate keeps no per-item state; greyed() reads LibraryTableWidget.ticks_locked() at paint time, so every populate, rescan and catalog refresh needs no bookkeeping"
  - "The pixel test grabs the widgets without showing them: on a shown offscreen window the windowsvista theme cannot open and gives an empty tick-box rectangle"

patterns-established:
  - "Locked or unlocked, the pixels outside the tick-box rectangles are identical (compared after filling the rectangles with one colour)"

requirements-completed: [TBL-03, TBL-04]

coverage:
  - id: D1
    description: "While the ticks are locked the tick boxes of both trees are drawn greyed in Fusion, windows11 and windowsvista, every other pixel of the rows is unchanged, and unlocking restores the first look"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_locked_ticks_are_drawn_greyed"
        status: pass
    human_judgment: false
  - id: D2
    description: "The delegate greys only rows with a tick box outside the add-ons group, follows the lock, and changes no flag beyond ItemIsUserCheckable, no check state and no font; columns 1 and 2 have no delegate"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_greyed_ticks_follow_the_lock"
        status: pass
    human_judgment: false
  - id: D3
    description: "In the window the first row of each tree reads greyed with no project in the box and normal after a project is picked, and the trees and rows stay enabled"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_locked_ticks_look_greyed_until_a_project_is_picked"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md and the User Guide say the locked tick boxes look greyed while the names and status stay readable"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_selecting_page_says_locked_ticks_look_greyed"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_says_locked_ticks_look_greyed"
        status: pass
    human_judgment: false
  - id: D5
    description: "How the greyed boxes look on the owner's real fonts, theme and screen"
    verification: []
    human_judgment: true
    rationale: "A visual judgment; the owner looks at the locked trees in 18-29"

duration: 30min
completed: 2026-12-03
---

# Phase 18 Plan 28: Greyed locked tick boxes (A12) Summary

**While the KiCad project box holds no usable project, the tick boxes of both trees are drawn greyed by a column-0 delegate that paints each row in two clipped passes; names, sources and status keep their colours, and unlocking restores the normal look.**

## Performance

- **Duration:** about 30 min (the run was interrupted once by an API limit and continued)
- **Completed:** 2026-12-03
- **Tasks:** 2 (a tracer, a docs task)
- **Files modified:** 7

## The delegate as coded

`_LockedTickDelegate(QStyledItemDelegate)` in `library_table.py`, one per tree (`_sym_tick_delegate`, `_fp_tick_delegate`), set with `setItemDelegateForColumn(0, ...)`. Columns 1 to 3 have no delegate.

- **Row rule, `greyed(index)`:** True only when `ticks_locked()` is true, the column is 0, the index has `CheckStateRole` data (a group row or a library row) and `_ADDON_ROLE` is not set. Symbol rows, problem rows, footprint change rows and every row of the KiCad add-ons group give False and are painted by the base class.
- **`indicator_rect(option, index)`:** a copy of the option filled by `initStyleOption`, then `subElementRect(SE_ItemViewItemCheckIndicator, ...)` of the widget's style (the application style when the option has no widget).
- **`paint`, two clipped passes:** pass one paints the row with the view's option, clipped to the cell minus the indicator rectangle; pass two paints it again with `State_Enabled` cleared and the Disabled colour group, clipped to the indicator rectangle. No item flag, check state, tooltip or font is touched for the drawing.
- **Repaint:** `_apply_tick_lock` calls `viewport().update()` on both trees, so locking and unlocking show at once; the delegate reads the lock when it paints, so every populate keeps the look.

## Pixel results per style

The pixel test grabs `tree.viewport()` unlocked, locked and unlocked again in each style that draws a tick box, with a checked row, an unchecked row and a partly checked group. Per row it requires: the box differs between unlocked and locked, and after filling every box rectangle with one colour the unlocked and locked images are equal (every other pixel unchanged), and the grab after unlocking equals the first grab.

| Style | Offscreen platform (CI style) | Native Windows platform (read-only probe, nothing shown) |
|-------|-------------------------------|-----------------------------------------------------------|
| Fusion | symbols tree 5 of 5 boxes greyed, footprints tree 3 of 3; pixels outside the boxes identical | same |
| windows11 | 5 of 5 and 3 of 3; outside identical | same |
| windowsvista | 5 of 5 and 3 of 3; outside identical | same |
| Windows (classic) | 5 of 5 and 3 of 3; outside identical (probe only, not in the test) | same |

The pytest run compared `windows11`, `windowsvista` and `fusion`. The test still skips a style whose box rectangle comes out empty and requires that Fusion was compared.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test fault] windowsvista gave empty tick-box rectangles on a shown offscreen window**
- **Found during:** Task 1, first green run
- **Issue:** the plan shows the widget before the grabs. On the offscreen platform the windowsvista theme cannot open on a shown window (`OpenThemeData() failed ... The handle is invalid`), so `subElementRect` returned empty rectangles and the test's own assertion failed (not the delegate).
- **Fix:** the test no longer shows the widget (`grab()` paints a hidden widget, and then all three styles draw), keeps a guard that skips a style with empty rectangles, and asserts that Fusion was compared.
- **Files modified:** tests/test_library_table_widget.py
- **Verification:** the three styles are compared in the test run; the probe above confirms the numbers.
- **Commit:** bc3f952

**Total deviations:** 1 auto-fixed (Rule 1, test only). **Impact:** none on the delegate or the scope.

## TDD Gate Compliance

- Task 1 RED `a794d8a`: `test_locked_ticks_are_drawn_greyed` and `test_locked_ticks_look_greyed_until_a_project_is_picked` failed with `'NoneType' object has no attribute 'indicator_rect'` / `'greyed'` (no delegate on column 0), `test_greyed_ticks_follow_the_lock` with `ImportError: cannot import name '_LockedTickDelegate'`. Semantic assessment: they fail for the planned reason, the feature does not exist yet, not on a fixture or import fault of the module (the import sits inside the test so the other tests of the module stayed collected and green). GREEN `bc3f952`.
- Task 2 RED `58520f3`: the two new docs tests failed on the missing sentences; GREEN `f28db4e`.

## Docs changed

CLAUDE.md, the `**Select All / Deselect All**:` bullet: the check marks stay visible, drawn greyed (the look of a tick box that cannot be clicked) while the library names, sources and status keep their normal colours. User Guide, selecting page: "Meanwhile the tick boxes look greyed; the library names and their status stay as they are." between the two existing sentences, the pinned phrase kept on one source line.

## Known Stubs

None.

## Threat Flags

None. T-18-73 is mitigated (the delegate reads the lock at paint time, both viewports repaint, the unlock grab is compared); T-18-74 is mitigated (paint-only; `test_greyed_ticks_follow_the_lock` compares flags, check states and fonts, and the 18-21 `test_tick_lock_changes_no_selection` stays green).

## Verification

- Task 1 command (library table widget, atomic and project window modules): 183 passed. Task 2 command: 132 passed; `prepublish_scan` clean before each commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6236 passed, 4 skipped** (123 s).
- Acceptance greps: `class _LockedTickDelegate(QStyledItemDelegate)` 1; `setItemDelegateForColumn(0` 2; `State_Enabled` 1; `setCurrentColorGroup(QPalette.ColorGroup.Disabled)` 1; `viewport().update()` 1; the new widget tests 2 and the window test 1; the four 18-21 lock tests 4; docs greps 1 each; `notify.show_outcome(` in main_window.py 1.
- Line endings: library_table.py, tests/test_library_table_widget.py, CLAUDE.md, help_dialog.py, tests/test_help_dialog.py and tests/test_docs_split.py keep CR count equal to line count; tests/test_main_window_project.py stays LF (0 CR). Every CRLF file was edited with the Edit tool.

## Next

Ready for 18-29: the owner looks at the greyed boxes on the real fonts and theme (D5).

## Self-Check: PASSED

Commits a794d8a, bc3f952, 58520f3 and f28db4e are on main; the modified files exist; the quick gate is green.
