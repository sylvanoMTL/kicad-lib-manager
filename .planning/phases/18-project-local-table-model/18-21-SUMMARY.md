---
phase: 18-project-local-table-model
plan: 21
subsystem: ui
tags: [pyside6, library-tree, tick-lock, gap-closure, a8, a10, tbl-03, tbl-04]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the A2 reasons that grey out Generate Tables (18-10) and the Import Part... button on the Custom row (18-20), which the lock must leave alone
provides:
  - LibraryTableWidget.set_ticks_locked / ticks_locked / _apply_tick_lock, a lock that survives every populate
  - MainWindow._project_box_reason (the A2 reason, shared) and _refresh_tick_lock (the one place that decides Select All and Deselect All)
  - The A10 tooltip on the tick column, Select All and Deselect All while the box holds no usable project
affects: [18-22, 18-23, 18-24, 18-25]

actuals:
  tokens: 14400
  tasks: 3
  commits: 4
commits: 4
plan_head_before: 660e824e80e664bdedd70cb69e1db6b7ed8f7956
plan_head_after: 25de47f3080bc96aecd39bdaca965aec80e1c4ea

tech-stack:
  added: []
  patterns:
    - "A tick lock is ItemIsUserCheckable cleared on the rows, applied under the widget's _updating flag, with the row's own tooltip kept in a role"
    - "One reason string (_project_box_reason) drives both Generate Tables and the tick lock"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_library_table_widget.py
    - tests/test_main_window_project.py
    - tests/test_help_dialog.py

key-decisions:
  - "The lock clears ItemIsUserCheckable on group and library rows and leaves the rows enabled, so selection, scrolling, expand and collapse, the right-click menu and the drawn check marks all keep working (A8 discretion: marks not greyed)"
  - "Select All and Deselect All left _refresh_busy_controls' loop and refreshing block: _refresh_tick_lock, reached last through _refresh_generate_controls, is the one place that decides them"
  - "Text typed and not yet confirmed unlocks the ticks, because _project_box_reason already counts it as no state"

patterns-established:
  - "Locking or unlocking never changes lib.selected and never runs the footprint sync: _apply_tick_lock runs under _updating"

requirements-completed: [TBL-03, TBL-04]

coverage:
  - id: D1
    description: "With no usable project in the box the tick boxes of both trees cannot be changed by mouse, keyboard or double-click, the check marks stay visible, and Select All / Deselect All are disabled with the A10 tooltip and status tip; picking a project gives them back"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_locked_ticks_cannot_be_changed_and_stay_visible"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_ticks_locked_until_a_project_is_picked"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every box state that greys out Generate Tables (empty, Checking the folder..., missing folder, global settings folder, no .kicad_pro, several, missing .kicad_pro) locks the ticks with the right tooltip; typed unconfirmed text keeps them editable"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_ticks_lock_follows_the_project_box_states"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_ticks_lock_while_the_folder_is_checked"
        status: pass
    human_judgment: false
  - id: D3
    description: "A running scan or the catalog refresh keeps winning over the lock for Select All / Deselect All, and the lock's tooltip comes back when the busy reason ends"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_busy_reasons_win_over_the_tick_lock"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_catalog_jobs.py#test_refresh_controls_stay_off_while_a_scan_runs"
        status: pass
    human_judgment: false
  - id: D4
    description: "Programmatic ticks (read-back, Rescan, populate, Select All of the widget) still work while locked, the lock survives every populate, and applying or lifting it changes no tick and runs no footprint sync"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_tick_lock_survives_populate"
        status: pass
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_tick_lock_changes_no_selection"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_programmatic_ticks_work_while_locked"
        status: pass
    human_judgment: false
  - id: D5
    description: "The add-on group, the right-click menu, expand and collapse, and the Import Part... button on the Custom row are not locked"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_tick_lock_keeps_the_addon_group_and_the_menu"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide say the ticks wait for a picked project"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_selecting_page_says_the_ticks_wait_for_a_project"
        status: pass
      - kind: unit
        ref: "tests/test_docs_split.py"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the locked state looks and feels on the owner's real fonts and theme (check marks drawn at full strength, tooltip on the Library Name column)"
    verification: []
    human_judgment: true
    rationale: "A visual judgment; the lock keeps the rows enabled so the marks are not greyed, which the owner may want changed (A8 allows greyed marks)"

duration: 25min
completed: 2026-12-02
---

# Phase 18 Plan 21: The ticks wait for a project Summary

**While the KiCad project box holds no usable project, the tick boxes of both trees cannot be changed (ItemIsUserCheckable cleared on group and library rows) and Select All / Deselect All are greyed out with `Pick a KiCad project first: the ticks are the libraries of that project.`, driven by the same reason that greys out Generate Tables.**

## Performance

- **Duration:** about 25 min (start time not recorded exactly)
- **Completed:** 2026-12-02
- **Tasks:** 3
- **Files modified:** 7

## The lock as coded

- **Rows:** in both trees, every top-level group row (not the add-on group) and every direct child whose UserRole data is a `SymbolLibrary` or `FootprintLibrary`. Symbol rows, problem rows, the add-on group and the Custom row's Import Part... item widget are never touched.
- **Flag:** `Qt.ItemFlag.ItemIsUserCheckable` is cleared. Qt reads it for mouse clicks, the Space key and double-clicks alike. `ItemIsAutoTristate` and `ItemIsEnabled` stay, so rows still select, expand, scroll and keep the menu, and the check marks stay drawn at full strength (A8 discretion taken: not greyed).
- **Tooltips:** the tick column (the header item and each locked row's column 0) shows the tip passed to `set_ticks_locked`. A row's own column-0 tooltip (a collision row has one) is kept in `_TIP_ROLE` (UserRole + 3) and put back on unlock. The tip is `Pick a KiCad project first: the ticks are the libraries of that project.` or, while the box is checked, `Checking the folder...`.
- **Safety:** `_apply_tick_lock` runs under `_updating` (previous value restored in a `finally`), so a flag or tooltip change never runs the item-changed handlers and never re-syncs footprints. `set_ticks_locked` returns at once when `(locked, tip)` is unchanged, because the window calls it on every keystroke of the box.
- **Populate:** `_populate_trees` re-applies the lock after the rows are built, so a scan that ends while locked leaves the trees locked.

## Where Select All and Deselect All are decided

`MainWindow._refresh_tick_lock(reason)`, called at the end of `_refresh_generate_controls` with the reason from the new `_project_box_reason()` (the A2 rules moved out unchanged: blank, checking, a resolved non-project state for the current text, else empty). Both buttons are enabled when neither busy (`_scan_running` or `_refreshing`) nor locked; their tooltip and status tip are the lock tip when locked and not busy, else empty. They were removed from `_refresh_busy_controls` (loop and refreshing block), which keeps `self._tree.setEnabled(not self._refreshing)`. `_build_ui` ends with one more `_refresh_generate_controls()` so the lock applies as soon as the trees exist.

## Tests moved onto a picked project

None. No existing test clicked Select All, Deselect All or a tick box with an empty box (the window fixtures remember a project), so nothing was moved or loosened. The 11 window modules named by Task 2 ran green before and after the new tests (590 passed).

## Read-back paths checked against the lock

The start scan's `_apply_project_ticks`, `_read_ticks_for`, Generate's "ticks now come from" read, Rescan, Rescan this library and the catalog's `_select_catalog_source` all change `lib.selected` and then call `_populate_tree`, which reaches `LibraryTableWidget.populate` and so `_populate_trees`; the rows come out locked or unlocked from the stored state, and no handler runs while the lock is applied. `test_programmatic_ticks_work_while_locked` covers `_apply_project_ticks` plus `_populate_tree` and a Rescan with an empty box, and checks the project folder is byte-identical afterwards (no list written, no backup).

## Accomplishments

- `LibraryTableWidget.set_ticks_locked`, `ticks_locked`, `_apply_tick_lock`, `_lock_row`, `_TIP_ROLE`.
- `MainWindow._TICKS_LOCKED_TEXT`, `_project_box_reason`, `_refresh_tick_lock`.
- 5 widget tests, 5 window tests (one parametrized over 5 states) and 1 help test.
- CLAUDE.md (Select All / Deselect All / Rescan bullet, Project library lists bullet) and the User Guide (selecting page, generating page) describe the lock.

## Task Commits

1. **Task 1: Tracer** - `b16becc` (test, RED), `13ea7dc` (feat, GREEN)
2. **Task 2: every box state, busy reasons, programmatic ticks** - `7294f7c` (test; the Task 1 code already satisfied the new tests, so there is no separate RED)
3. **Task 3: CLAUDE.md and the User Guide** - `25de47f` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

## RED evidence (Task 1)

- Command: `env/Scripts/python.exe -m pytest tests/test_library_table_widget.py tests/test_main_window_project.py -n 0 -q -k lock`; 6 failed, 1 passed (the pre-existing `test_...lock...` of another subject).
- Target tests: the five new widget tests and `test_ticks_locked_until_a_project_is_picked`, each failing with `AttributeError: 'LibraryTableWidget' object has no attribute 'set_ticks_locked'` (or `ticks_locked`).
- Semantic assessment: the tests executed up to the first call of the missing API (the control half of `test_locked_ticks_cannot_be_changed_and_stay_visible`, Space toggling an unlocked row, ran and passed first), so they fail for the planned reason, a missing feature, not on a setup, import or fixture fault. The project-local `gsd_run check tdd-red-evidence` classifier was not run: the run is the project's usual pytest text and earlier plans of this phase recorded RED the same way.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Test pin] The User Guide wording had to keep an existing pinned sentence**
- **Found during:** Task 3
- **Issue:** the first wording changed "greyed out until the box holds a usable KiCad project", which `test_generating_page_explains_project_lists` pins; and the phrase "the ticks are the libraries of that project" was split across two source lines, so the plan's grep for it in help_dialog.py printed 0.
- **Fix:** the generating page keeps its sentence and adds "Until then the ticks cannot be changed either." after it; the selecting page paragraph keeps the phrase on one source line.
- **Files modified:** kicad_lib_manager/widgets/help_dialog.py, tests/test_help_dialog.py
- **Committed in:** 25de47f

**2. [Plan expectation] Task 2 had no RED step**
- **Issue:** Task 2's tests passed against the Task 1 code at once; the plan allows this ("RED where Task 1 does not satisfy them"). No production code changed in Task 2.

---

**Total deviations:** 1 auto-fixed (Rule 1), 1 noted
**Impact on plan:** none; no scope change.

## Issues Encountered

None.

## Verification

- Task 1 verify (two modules): 132 passed. Task 2 verify (11 window modules): 590 passed. Task 3 verify: tests/test_help_dialog.py and tests/test_docs_split.py 125 passed; `prepublish_scan` clean before each commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6185 passed, 4 skipped** (110 s; the four skips are the symlink-privilege and real-config skips already in the budget).
- `grep -c "notify.show_outcome(" kicad_lib_manager/main_window.py` prints 1; `grep -c "_select_all_btn.setEnabled(False)" kicad_lib_manager/main_window.py` prints 0.
- Line endings: library_table.py, main_window.py, tests/test_library_table_widget.py, tests/test_help_dialog.py, CLAUDE.md and help_dialog.py keep CR count equal to line count; tests/test_main_window_project.py stays LF.

## Known Stubs

None.

## Threat Flags

None. T-18-55 and T-18-56 are mitigated as the plan says (the lock for every A2 state; `_apply_tick_lock` under `_updating`, pinned by `test_tick_lock_changes_no_selection`).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 18-22. The owner should look at the locked trees on his real fonts (D7): the check marks stay drawn at full strength, so only the tooltip and the greyed buttons say the ticks are locked. A8 allows greyed marks if he wants that.

## Self-Check: PASSED

- Commits b16becc, 13ea7dc, 7294f7c and 25de47f exist on main.
- Modified files exist; no new source file was created.
- The quick gate is green.
</content>
