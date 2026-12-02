---
phase: 18-project-local-table-model
plan: 20
subsystem: ui
tags: [pyside6, main-window, library-tree, qtoolbutton, qaction, gap-closure, a7, tbl-04, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the two stacked boxes of 18-12 and the owner look of 18-19 whose layout wishes this plan carries out
provides:
  - Import Part... as a small button on the Custom group row of the Symbols tree (beside the Symbols heading when Custom has no row, under the text of the empty-collection page)
  - One QAction (_import_part_action) that drives the enabled state, tooltip and status tip of every Import Part... button
  - Rescan at the Symbols heading beside Select All and Deselect All
  - A Library collection box with no button row and no empty row
affects: [18-21, 18-22, 18-23, 18-24, 18-25]

actuals:
  tokens: 6600
  tasks: 3
  commits: 4
commits: 4
plan_head_before: 3da4bcffcdbc5bd156bc932ca11a550e8518656c
plan_head_after: c36d674b2e4e56b55a555ac3aa63b0dc4890a0a7

tech-stack:
  added: []
  patterns:
    - "One QAction as the single source of state for several tool buttons (setDefaultAction, text-only style, setIconText to keep the trailing dots)"
    - "A button on a tree group row is an item widget in a column sized to its contents, made again by every populate (the tree deletes it with the row)"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_library_table_widget.py
    - tests/test_main_window_import.py
    - tests/test_main_window_project.py
    - tests/test_main_window_root.py
    - tests/test_main_window_catalog.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The row button sits in the Status column (column 3, ResizeToContents) of the Custom group row, not in the Linked Footprints column (column 2) the plan named: column 2 is a Stretch column and is only 69 px wide at 900 px, so the whole button was clipped (button 69 px against a size hint of 200 px in the offscreen font)"
  - "The heading fallback button is created once by set_import_action and shown or hidden by _place_import_button; the row button is created again by every populate, never re-parented"
  - "Focus after a scan: the Symbols tree when a library holds a part, the empty page's button when the scan found no part, the tree's current Import Part... button before any scan"

patterns-established:
  - "Import Part... state lives only on _import_part_action; _refresh_busy_controls lists the action where it listed the old button, and the saved-tips logic works unchanged because QAction has the same tip methods"

requirements-completed: [TBL-04, TBL-06]

coverage:
  - id: D1
    description: "Import Part... is a small button on the Custom row of the Symbols tree and opens the import window; the row keeps its tick, tristate and expand behaviour"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_import_button_on_the_custom_row"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_import_part_on_the_custom_row"
        status: pass
    human_judgment: false
  - id: D2
    description: "Without a Custom row the button sits beside the Symbols heading; on an empty collection it sits under the page text; after every fill of the trees the row has a live button"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_import_button_beside_the_heading_without_a_custom_row"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_empty_page_holds_an_import_part_button"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_import_part_beside_the_heading_without_a_custom_row"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_import_button_comes_back_after_every_fill"
        status: pass
    human_judgment: false
  - id: D3
    description: "Rescan sits beside Select All and Deselect All at the Symbols heading; the Library collection box holds only its lines and no button"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_top_of_window_layout"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_import_part_on_the_custom_row"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every Import Part... button follows the one QAction through the scan and catalog busy rules; the heading buttons keep the window's minimum width"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_catalog.py#test_every_import_part_button_follows_the_busy_rules"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_heading_buttons_never_widen_the_window"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_busy_state_controls"
        status: pass
    human_judgment: false
  - id: D5
    description: "CLAUDE.md and the User Guide say where Import Part... and Rescan sit now"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_describes_the_library_folder"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the Custom row button looks (size, position at the right end of the row, row height) next to the group name"
    verification: []
    human_judgment: true
    rationale: "A visual judgment on the owner's real fonts; the offscreen font is about twice as wide as the real one"

duration: 17min
completed: 2026-12-02
---

# Phase 18 Plan 20: Import Part... on the Custom row and Rescan at the Symbols heading Summary

**Import Part... is now a text-only tool button on the Custom group row of the Symbols tree (one QAction drives every copy of it), Rescan joins Select All and Deselect All at the Symbols heading, and the Library collection box has no button row left.**

## Performance

- **Duration:** about 17 min
- **Started:** 2026-12-02T16:08Z (approximate: the start time was not recorded)
- **Completed:** 2026-12-02T16:25Z
- **Tasks:** 3
- **Files modified:** 11

## Widget tree as coded

Library collection box (`_collection_box`, a QVBoxLayout with no nested layout): `_root_path` (ElidedLabel), `_root_source`, `_root_tag`, `_checkout_banner` (QFrame holding `_checkout_label` and its own dismiss QToolButton). With the source sentence, the tag and the notice hidden, the folder line is the only visible child.

Symbols heading (`LibraryTableWidget._sym_heading`, a QHBoxLayout): the Symbols label, `_select_all_btn`, `_deselect_all_btn`, `_rescan_btn`, then the heading fallback `QToolButton` (Import Part...), then a stretch. The fallback is shown only when the Symbols tree has no group row for the source `Custom`.

Where Import Part... sits:

| Case | Button |
|------|--------|
| Symbols tree has a `Custom` group row | QToolButton in a container set with `setItemWidget(group, 3, container)` (Status column, sized to contents); heading fallback hidden |
| Symbols tree has no `Custom` row (libraries only elsewhere) | the heading fallback, right of Rescan |
| Collection holds no library (empty page) | `_empty_import_button`, centred under `_empty_body`, StrongFocus |

All three are text-only QToolButtons whose default action is `_import_part_action` ("Import Part...", icon text "Import Part...", tooltip "Import a vendor package (Ctrl+I)", no shortcut: Ctrl+I stays on `_act_import`). `_refresh_busy_controls` lists the action where it listed the old button, so the scan disables it and a catalog job disables it with the tooltip and status tip `Wait for the library catalog to finish.`.

## Minimum widths (offscreen harness, `make_window(ticked_scan())`, layout recalculated)

| Value | Before (3da4bcf) | After (c36d674) |
|-------|------------------|-----------------|
| `window._tree._sym_heading.minimumSize().width()` | 395 | 487 (Rescan added; Import Part... fallback hidden because Custom has a row) |
| `MainWindow.minimumSizeHint().width()` | 686 | 686 |

The window's minimum width did not grow (after <= before). The project row (combo 300 px plus Browse... and Generate Tables) sets the 686, not the heading. Worst case, no Custom row so Rescan and the fallback show together, the offscreen minimum is 847 (at most 900; the offscreen font is about twice as wide as a real one, so the real value is lower). A freshly built, never-shown window reports a stale 693 / 847 for a moment because the layout cache has not yet seen the fallback being hidden; a shown window recalculates to 487 / 686.

## Accomplishments

- `LibraryTableWidget.set_import_action(action, source)`, `import_button()` and `_place_import_button()`: the row button is created again by every populate, so it is live after the start scan, Rescan, a library rescan, a folder switch and the catalog refresh.
- `MainWindow`: one QAction, the heading Rescan, the empty page's button, the collection box without its button row, focus to the empty page's button when a scan found no part.
- Tests moved from the old collection-box button to the new places (5 modules) and 8 new tests added (three widget, one tracer window test, four in the root, catalog and project modules).
- CLAUDE.md (Library folder, Select All / Deselect All / Rescan, Importing Parts) and the User Guide (library folder, selecting and importing pages) describe the new places; tests pin the new sentences and the absence of the old ones.

## Task Commits

1. **Task 1: Tracer** - `9b9805e` (test, RED), `5d11069` (feat, GREEN)
2. **Task 2: other places, one state, width backstop** - `427283e` (test; the new tests passed against the Task 1 code, so there was no separate RED)
3. **Task 3: CLAUDE.md and the User Guide** - `c36d674` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/widgets/library_table.py` - the Import Part... button on the Custom row or beside the heading
- `kicad_lib_manager/main_window.py` - `_import_part_action`, heading Rescan, empty page button, box without a button row, busy controls and focus
- `kicad_lib_manager/widgets/help_dialog.py` - library folder, selecting and importing pages
- `CLAUDE.md` - the three bullets above
- `tests/test_library_table_widget.py`, `tests/test_main_window_import.py`, `tests/test_main_window_project.py`, `tests/test_main_window_root.py`, `tests/test_main_window_catalog.py`, `tests/test_help_dialog.py`, `tests/test_docs_split.py` - moved and new tests

## Decisions Made

See key-decisions. The one that departs from the plan text is the column: the Status column (3) instead of Linked Footprints (2).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The row button was clipped in the Linked Footprints column**
- **Found during:** Task 1 (running the plan's own 900 x 600 backstop, `test_layout_fits_at_900_by_600`)
- **Issue:** column 2 is a Stretch column and measures 69 px at 900 px, so the Import Part... button (size hint 200 px offscreen, about 95 px with a real font) was cut to 69 px, failing "each at least its size hint wide".
- **Fix:** the container goes into column 3 (Status, `ResizeToContents`, empty on a group row); Qt sizes such a column to an index widget's hint, and `resizeColumnToContents(3)` is called after `setItemWidget` so the width follows at once. The button sits at the right end of the row, which is the second placement A7 allows.
- **Files modified:** kicad_lib_manager/widgets/library_table.py, tests/test_library_table_widget.py
- **Verification:** `test_layout_fits_at_900_by_600`, `test_import_button_on_the_custom_row`
- **Committed in:** 5d11069

**2. [Rule 1 - Test adjusted to a real constraint] The "both heading buttons leave the minimum width unchanged" assertion cannot hold when both show**
- **Found during:** Task 2
- **Issue:** with no Custom row, Rescan and the heading's Import Part... button show together, five buttons in the Symbols column; with the offscreen font the window minimum is 847 instead of 686 (still at most 900). The plan's equality for this worst case is not reachable without squeezing a control.
- **Fix:** `test_heading_buttons_never_widen_the_window` asserts equality for the usual case (Rescan shown or hidden, the Custom row carries the button: 686 both ways) and `<= 900` for the worst case; the worst case at 900 px is also checked in `test_import_part_beside_the_heading_without_a_custom_row` (both buttons whole and inside the window). Nothing else was shrunk and the 900 backstop was not raised.
- **Files modified:** tests/test_main_window_project.py, tests/test_main_window_root.py
- **Committed in:** 427283e

**3. [Rule 3 - Blocking] `test_layout_fits_at_900_by_600` moved to Task 1**
- **Issue:** Task 1's verify runs tests/test_main_window_project.py whole and that test read the old button; the plan lists it under Task 2.
- **Fix:** updated in the Task 1 RED commit (it now reads `_rescan_btn` and the visible Import Part... button and checks each is at least its size hint wide).
- **Committed in:** 9b9805e

---

**Total deviations:** 3 auto-fixed (2 Rule 1, 1 Rule 3)
**Impact on plan:** no scope change; the column is the planner's own discretion area (A7 allows an item widget in a column of the row or a flat button at its right end).

## Issues Encountered

- After Task 1 and before Task 2 the tests of `test_main_window_root.py` and `test_main_window_catalog.py` still named the old button (the plan moves them in Task 2); the quick gate at the end is green.
- The Task 2 tests passed on first run, so there is no separate RED commit for them (the plan expected no production change in Task 2).

## Verification

- Task 1 verify: tests/test_library_table_widget.py, test_main_window_import.py, test_main_window_project.py: 201 passed.
- Task 2 verify (all window modules): green.
- Task 3 verify: tests/test_help_dialog.py and tests/test_docs_split.py 124 passed; `prepublish_scan` clean on every file before each commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6170 passed, 4 skipped** (125 s; the four skips are the symlink-privilege and real-config skips already in the budget).
- `grep -c "notify.show_outcome(" kicad_lib_manager/main_window.py` prints 1 (only `MainWindow._notify` calls it).
- Line endings: the CRLF files keep CR count equal to line count; tests/test_main_window_project.py and tests/test_main_window_catalog.py stay LF.

## Known Stubs

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 18-21. The owner should look at the Custom row button on his real font (D6): its size, its place at the right end of the row and the row height.

## Self-Check: PASSED

- Commits 9b9805e, 5d11069, 427283e, c36d674 exist on main.
- Modified files exist; no new source file was created.
- The quick gate is green.
