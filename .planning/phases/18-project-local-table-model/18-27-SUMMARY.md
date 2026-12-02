---
phase: 18-project-local-table-model
plan: 27
subsystem: ui
tags: [pyside6, main-window, action-bar, qpushbutton, gap-closure, a11, g2, tbl-04, tbl-06]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the Import Part action and the Rescan button that 18-20 placed on the Custom row and at the Symbols heading
provides:
  - "Action bar: one slim row between the KiCad project box and the trees, always shown (also above the empty page)"
  - "A green + Import Part into Custom... button (QPushButton, theme.ACCENT_BUTTON_QSS) that mirrors the one _import_part_action"
  - "Rescan at the right end of the bar; the Symbols heading keeps only Select All and Deselect All"
  - "LibraryTableWidget without any Import Part machinery"
affects: [18-28, 18-29]

actuals:
  tokens: 14000
  tasks: 3
  commits: 5
commits: 5
plan_head_before: 750c4756000b86fc994d2a8e440e3570ed7df435
plan_head_after: 07831665128b27e191757cc752b4eeac88183e51

tech-stack:
  added: []
  patterns:
    - "A button that only mirrors a QAction: copy enabled, tooltip and status tip on the action's changed signal and trigger the action on click, so the busy rules stay in one place"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/theme.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window_import.py
    - tests/test_library_table_widget.py
    - tests/test_main_window_project.py
    - tests/test_main_window_root.py
    - tests/test_main_window_catalog.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The bar's Import Part control is a QPushButton that mirrors _import_part_action through its changed signal (_sync_import_bar_button) and triggers it on click; _refresh_busy_controls is unchanged and still drives the action"
  - "The empty page holds no button; its text names the bar button as it reads on screen: Press + Import Part into Custom... (Ctrl+I) to add your first part"
  - "After a scan with no part, and before any scan, the focus goes to the bar's Import Part button"

patterns-established:
  - "ACCENT_BUTTON_QSS: green #107C10 fill, white bold text (about 5.4:1), hover #0B5A0B, PRIMARY's padding, min-height and disabled colours"

requirements-completed: [TBL-04, TBL-06]

coverage:
  - id: D1
    description: "One action bar between the KiCad project box and the trees: the green + Import Part into Custom... on the left opens the import window, Rescan on the right runs the full scan; no box, no title"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_import.py#test_action_bar_between_the_project_box_and_the_trees"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_top_of_window_layout"
        status: pass
    human_judgment: false
  - id: D2
    description: "The trees carry no Import Part button, row widget or machinery; the Symbols heading holds Select All and Deselect All only"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_the_trees_carry_no_import_button"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_action_bar_without_a_custom_row"
        status: pass
    human_judgment: false
  - id: D3
    description: "The bar button has the green accent with white text of at least 4.5:1 and PRIMARY's padding, height and disabled look; it holds no state of its own"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_import_bar_button_is_green_with_readable_text"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_import.py#test_import_bar_button_follows_the_action"
        status: pass
    human_judgment: false
  - id: D4
    description: "The bar stays above the empty page, survives every fill (Rescan, a library rescan, a folder switch), follows the scan, catalog and refresh-overlay busy rules, and takes the focus on an empty collection"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_root.py#test_action_bar_shows_above_the_empty_page"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_action_bar_survives_every_fill"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_catalog.py#test_action_bar_follows_the_busy_rules"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_catalog_jobs.py#test_refresh_disables_the_action_bar"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_focus_goes_to_import_when_empty"
        status: pass
    human_judgment: false
  - id: D5
    description: "The window's minimum width does not grow and the bar fits at 900 x 600"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_action_bar_never_widens_the_window"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_layout_fits_at_900_by_600"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide say where + Import Part into Custom... and Rescan sit"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_describes_the_library_folder"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the bar looks on the owner's real fonts and screen: the green, the bar height, the gap to the trees"
    verification: []
    human_judgment: true
    rationale: "A visual judgment; the owner looks at the bar in 18-29 (the offscreen font is about twice as wide as a real one)"

duration: 35min
completed: 2026-12-02
---

# Phase 18 Plan 27: The action bar (A11) Summary

**Import Part and Rescan now live in one slim bar between the KiCad project box and the trees: a green `+ Import Part into Custom...` button on the left (a QPushButton that mirrors the one Import Part action) and Rescan on the right, always shown, also above the empty-collection page; the 18-20 Custom-row, heading and empty-page buttons are gone.**

## Performance

- **Duration:** about 35 min
- **Completed:** 2026-12-02
- **Tasks:** 3 (a tracer, a test-and-backstop task, a docs task)
- **Files modified:** 13

## Widget tree as coded

Central layout (top to bottom): `_collection_box` (Library collection, folder line, source sentence, tag and notice; no button), `_project_box` (KiCad project: combo, Browse..., Generate Tables, line A, line B), **`_action_bar`** (plain QWidget, QHBoxLayout with zero margins, no group box, no title), then `list_area` (stack of the trees and the empty page, with the refresh overlay), then the log panel.

`_action_bar`: `_import_bar_button` (QPushButton `+ Import Part into Custom...`, StrongFocus, style `ACCENT_BUTTON_QSS`, click triggers `_import_part_action`), a stretch, `_rescan_btn` (QPushButton `Rescan`, tooltip `Rescan repository for libraries (Ctrl+Shift+R)`, click runs `_on_rescan`).

`_import_part_action` (QAction `Import Part...`, tooltip `Import a vendor package (Ctrl+I)`) is the single source of truth: `_refresh_busy_controls` still lists it with `_act_import` (disable, tooltip and status tip `Wait for the library catalog to finish.`, saved tips restored), and `_sync_import_bar_button` copies its enabled state, tooltip and status tip onto the bar button on every `changed`. `_apply_focus` focuses the Symbols tree when a library holds a part, else the bar's button (an empty collection after a scan, or no scan yet).

Symbols heading (`LibraryTableWidget._sym_heading`): the Symbols label, Select All, Deselect All, a stretch. `LibraryTableWidget` lost `set_import_action`, `import_button`, `_make_import_button`, `_place_import_button`, `_IMPORT_COLUMN`, the four Import Part attributes and the QToolButton/QAction imports. The empty page is the heading, the body text and two stretches.

## Accent colours and contrast

`ACCENT_BUTTON_QSS` (theme.py): plain `#107C10` with white bold text, hover `#0B5A0B`, `padding: 8px 16px`, `min-height: 12px`, and PRIMARY's disabled line (`#E1E1E1` on `#595959`). White on `#107C10` is about 5.4:1 and white on `#0B5A0B` is higher; the test computes both from the sRGB formula and requires at least 4.5.

## Minimum size before and after (offscreen `make_window(ticked_scan())`, shown, layouts activated)

| Value | Before (750c475) | After (0783166) |
|-------|------------------|-----------------|
| `MainWindow.minimumSizeHint()` | 686 x 415 | 686 x 451 |
| `window._tree._sym_heading.minimumSize().width()` | 487 | 395 |

The width did not grow (686 both); the height grows by the bar (36 px), as the plan intends. The project row sets the 686. The bar's own minimum width is smaller than the project box's (asserted by `test_action_bar_never_widens_the_window`).

## Tests rewritten or removed (the 18-20 truths they pinned)

| Removed or rewritten | Pinned (18-20) | Now |
|----------------------|----------------|-----|
| `test_import_part_on_the_custom_row` (import) | Import Part... on the Custom row; Rescan at the heading | `test_action_bar_between_the_project_box_and_the_trees` (the box checks of the Library collection stay) |
| `test_import_button_on_the_custom_row`, `test_import_button_beside_the_heading_without_a_custom_row`, `test_import_button_is_none_before_an_action_is_set`, `_import_action` helper (widget) | row button, heading fallback, no action | `test_the_trees_carry_no_import_button` |
| `test_heading_buttons_never_widen_the_window` (project) | heading buttons keep the minimum width | `test_action_bar_never_widens_the_window` |
| `test_empty_page_holds_an_import_part_button` (root) | button under the empty page's text | `test_action_bar_shows_above_the_empty_page` |
| `test_import_part_beside_the_heading_without_a_custom_row` (root) | heading fallback | `test_action_bar_without_a_custom_row` |
| `test_import_button_comes_back_after_every_fill` (root) | row button made again by every populate | `test_action_bar_survives_every_fill` |
| `test_every_import_part_button_follows_the_busy_rules` (catalog) | busy rules on the empty-page and row buttons | `test_action_bar_follows_the_busy_rules`; `controls()` also lists the bar button |
| updated | `test_busy_state_controls`, `test_top_of_window_layout`, `test_layout_fits_at_900_by_600`, `test_new_collection_skeleton_shows_the_empty_page`, `test_empty_collection_page` (new body text), `test_focus_goes_to_import_when_empty`, `test_row_controls_fit_at_900px` | read the bar button |
| new | | `test_import_bar_button_is_green_with_readable_text`, `test_import_bar_button_follows_the_action`, `test_refresh_disables_the_action_bar` |

## Docs changed

CLAUDE.md: Importing Parts (the green **+ Import Part into Custom...** button above the trees), the Library folder bullet (points to the Action bar), a new **Action bar** bullet, and **Select All / Deselect All** as a two-button bullet. User Guide: library_folder, selecting and importing pages. Tests pin the new sentences and the absence of the Custom-row and heading sentences.

## TDD Gate Compliance

- Task 1 RED `06b067c`: five tests failed on their planned assertion (`_import_bar_button` / `_action_bar` absent, `ACCENT_BUTTON_QSS` absent, `set_import_action` still present); the other 128 tests of the two modules passed. Semantic assessment: the target tests ran and failed because the bar did not exist yet, not on a fixture or import fault. GREEN `fbec8ee`.
- Task 2 `4986123` (test only): the rewritten window tests passed on the Task 1 code, as the plan expected (no production change in Task 2), so there is no separate RED commit for them; they were first run after the move and are green (612 passed over the window modules).
- Task 3 RED `d6c880f`: `test_help_library_folder_page` and `test_claude_md_describes_the_library_folder` failed on the new A11 assertions; GREEN `0783166`.

## Deviations from Plan

None - the plan executed as written. Notes:

- Between GREEN `fbec8ee` and the Task 2 test commit `4986123` the window test modules that still read the old places failed (the plan names this pairing); the commits are consecutive and the gate at the end is green.
- The two LF test modules `tests/test_main_window_project.py`, `tests/test_main_window_catalog.py` and `tests/test_main_window_catalog_jobs.py` were edited with a short script that keeps LF; every CRLF file was edited with the Edit tool only and its CR count equals its line count.

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None. The collection box is untouched (T-18-72); the bar button holds no state (T-18-70); the refresh overlay case is pinned by `test_refresh_disables_the_action_bar` (T-18-71).

## Verification

- Task 1 command (import and widget modules): 133 passed.
- Task 2 command (every window module, `-n 4`): 612 passed.
- Task 3 command (help and docs tests): 130 passed; `prepublish_scan` clean before each commit.
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6231 passed, 4 skipped** (144 s).
- Acceptance greps: `ACCENT_BUTTON_QSS` in theme.py 1; `#107C10` 1; `+ Import Part into Custom...` in main_window.py 2; `setStyleSheet(ACCENT_BUTTON_QSS)` 1; `_import_part_action.changed.connect` 1; `def _sync_import_bar_button` 1; `self._act_import, self._import_part_action` 1; old Import Part names in main_window.py 0 and in library_table.py 0 and in tests 0 (the test that checks their absence uses `hasattr`); `notify.show_outcome(` in main_window.py 1; CLAUDE.md: `**Action bar**` 1, `**+ Import Part into Custom...**` 3, `**Select All / Deselect All**:` 1, old bullet title 0, `is a small button on the` 0, the Library collection sentence 1; help_dialog.py: `+ Import Part into Custom...` 2, `Custom row` 0.
- Line endings: CR count equals line count in theme.py, main_window.py, library_table.py, help_dialog.py, CLAUDE.md and the CRLF test modules; the three LF test modules stay LF.

## Next

Ready for 18-28 and the owner look in 18-29: the green bar, its height and its place under the KiCad project box on the real fonts (D7).

## Self-Check: PASSED

Commits 06b067c, fbec8ee, 4986123, d6c880f, 0783166 are on main; the modified files exist; the quick gate is green.
