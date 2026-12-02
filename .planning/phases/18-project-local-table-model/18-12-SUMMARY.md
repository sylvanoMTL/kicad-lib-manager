---
phase: 18-project-local-table-model
plan: 12
subsystem: main-window-layout
tags: [main-window, group-boxes, kicad-project-box, gap-closure, a1, tbl-04, tbl-06]

requires:
  - phase: 18-project-local-table-model
    provides: the project box, line A and line B, the off-thread project check, the recent list (plans 18-01 to 18-11)
provides:
  - Two stacked group boxes at the top of the main window, Library collection and KiCad project (gap 5, A1)
  - The Change Folder... button, the source tag and the KiCad project: label are gone; switching stays in the File menu
  - One grey source sentence under the collection folder, only when it tells the user something
  - Select All and Deselect All beside the Symbols heading (LibraryTableWidget.add_symbols_heading_widget)
  - Line A shows only the project folder; the box items read {Name}, bracketed by the parent folder's name when two share a stem (kicad_project.box_labels)
affects: [18-13 to 18-19 gap plans, verify-work, Phase 19 menus]

actuals:
  tokens: 27700
  tasks: 3
  commits: 5
plan_head_before: 03b3e55195f3f7650c79a882a8abec154a8901a9
plan_head_after: e6b37f677e9f9e618af9143200dd1ffa98c58fea
commits: 5

tech-stack:
  added: []
  patterns:
    - "Each action sits in the box it acts on: collection actions (Import Part..., Rescan) in the Library collection box, project actions (Browse..., Generate Tables) in the KiCad project box, tick actions beside the Symbols heading"
    - "A box item's text is a pure function of the files in the list (box_labels): a refill and a typed project both go through it, and the write never reads the text"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window_project.py
    - tests/test_main_window_root.py
    - tests/test_main_window_import.py
    - tests/test_main_window_catalog.py
    - tests/test_main_window.py
    - tests/test_main_window_migration.py
    - tests/test_kicad_project.py
    - tests/test_library_table_widget.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "The wrong-checkout tag and the D-26 notice stay two lines in the Library collection box (A1 allows merging them as discretion): the tag is a permanent state of the folder and is hidden with an empty text when there is none, while the notice keeps its dismiss button and is raised at Generate or Install time and stays dismissed until the next one; one line could not be both permanent and dismissible"
  - "The Footprints heading is given the height of the Symbols row (minimum height of the new buttons) so the two trees stay level"
  - "The migration Result view keeps state.display (Name (folder)); only the box items use box_labels, as A1 says"

patterns-established:
  - "A test that clicks Select All needs a collection with libraries: the buttons live with the trees, which the empty-collection page hides"

requirements-completed: [TBL-04, TBL-06]

coverage:
  - id: D1
    description: "Two stacked group boxes, Library collection above KiCad project, each action in the box it acts on, line A under the project box left-aligned with it, no Change Folder... button, no KiCad project: label"
    requirement: "TBL-04"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_top_of_window_layout"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_collection_box_has_no_change_folder_button"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_import.py#test_import_button_in_the_collection_box"
        status: pass
    human_judgment: false
  - id: D2
    description: "The source sentence (three A1 sentences, hidden for your own choice) and the amber different-folder line with its tooltip, inside the Library collection box"
    verification:
      - kind: unit
        ref: "tests/test_main_window_root.py#test_source_sentence_says_where_the_folder_came_from"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_tag_amber_when_kicad_reads_another_folder"
        status: pass
    human_judgment: false
  - id: D3
    description: "Select All and Deselect All beside the Symbols heading, in order after the label, trees kept level"
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_symbols_heading_holds_added_widgets"
        status: pass
    human_judgment: false
  - id: D4
    description: "Line A shows only the project folder in Consolas elided in the middle with the full tooltip; the other states keep their amber sentences; the trees never move"
    requirement: "TBL-04"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_project_line_states"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_long_project_names_elide"
        status: pass
    human_judgment: false
  - id: D5
    description: "Box items read {Name}, or {Name} (parent folder name) when two share a stem; tooltip the folder, data the .kicad_pro; a typed project relabels its namesake"
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_box_labels"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_recent_projects_backstop"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_project.py#test_typed_project_of_a_listed_name_relabels_both_items"
        status: pass
    human_judgment: false
  - id: D6
    description: "At 900 x 600 every control of both boxes lies inside the window and the minimum width did not grow"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_layout_fits_at_900_by_600"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_root.py#test_row_controls_fit_at_900px"
        status: pass
    human_judgment: false
  - id: D7
    description: "CLAUDE.md and the User Guide describe the window the owner sees"
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_describes_the_library_folder"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_library_folder_page"
        status: pass
    human_judgment: false
  - id: D8
    description: "How the two boxes look and read to the owner (spacing, grouping, whether the layout feels right)"
    verification: []
    human_judgment: true
    rationale: "The offscreen tests pin geometry, texts and parents; whether the arrangement is what the owner wants is for the owner check"

duration: 62min
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 12: Two stacked boxes at the top of the main window Summary

**The main window now opens on a Library collection box (folder, one grey source sentence, the amber different-folder line, the wrong-checkout notice, Import Part... and Rescan) above a KiCad project box (the project box with Browse... and Generate Tables, line A with only the folder, line B), with Select All and Deselect All beside the Symbols heading and project items reading just the project name.**

## Performance

- **Duration:** 62 min
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 15 (production: 4, tests: 9, docs: 2 counted inside; no file created)
- **Commits:** 5 (two RED test commits, two GREEN feat commits, one docs commit), then the SUMMARY commit

## Minimum width (A1: it must not grow)

`MainWindow.minimumSizeHint().width()`, measured offscreen with the project test harness (make_window, a one-library scan):

| When | Width | Height |
|------|-------|--------|
| Before Task 1 (at 03b3e55) | 1440 | 348 |
| After Task 1 (two boxes, heading buttons) | 686 | 439 |
| After Task 2 (box labels, the final code) | 686 | 439 |

The after value is not larger than before and is at most 900. The plan's text assumed a baseline under 900; the measured baseline was 1440 (the old single toolbar row carried Import Part..., Select All, Deselect All, the label, the box, Browse..., Rescan and Generate Tables at their size hints). The two-row split removes that.

## Final widget tree of both boxes

```
central QVBoxLayout
+- _collection_box  QGroupBox "Library collection"  (QVBoxLayout, spacing SP_XS)
|    +- _root_path      ElidedLabel (Consolas, ElideMiddle, full tooltip, accessible name "Library folder", no focus)
|    +- _root_source    QLabel (PlainText, wrapped, MUTED; hidden when empty)
|    +- _root_tag       QLabel (PlainText, wrapped, AMBER; hidden with an empty text when there is no mismatch)
|    +- _checkout_banner QFrame (D-26 notice: _checkout_label + dismiss QToolButton; hidden until a mismatch)
|    +- QHBoxLayout: stretch, _import_btn "Import Part...", _rescan_btn "Rescan"
+- _project_box     QGroupBox "KiCad project"  (QVBoxLayout, spacing SP_XS)
|    +- QHBoxLayout: _dest_combo (stretch 1), _browse_btn "Browse...", _generate_btn "Generate Tables" (primary)
|    +- _project_row   QWidget (line A, fixed height): _project_folder ElidedLabel + _project_state ElidedLabel
|    +- _model_line    QLabel (line B, MUTED, tooltip)
+- list_area (stack: the LibraryTableWidget, the empty page; the refresh overlay)
|    LibraryTableWidget: "Symbols" heading row = label, _select_all_btn, _deselect_all_btn, stretch
+- LogPanel
```

Tab order inside the project box is the combo, Browse..., Generate Tables. `_refresh_busy_controls` still lists the buttons (it kept working unchanged); `_refresh_library_actions` no longer looks up a Change Folder button.

## Why the tag and the notice stay two lines

A1 lets the amber tag and the D-26 banner text merge into one line as a discretion. They stay two: the tag (`⚠ KiCad reads a different folder`, tooltip `KiCad reads {folder}.`) is a permanent state of the folder, recomputed by every start, switch and path-variable answer, and the notice is raised at Generate/Install time with the full both-folders text and a dismiss button that stays dismissed until the next raise. One line cannot be both permanent and dismissible without changing what the dismiss button does. Both sit inside the Library collection box, and the existing tests keep asserting their texts, colour, tooltip and visibility (threat T-18-40).

## Tests changed by the layout

- tests/test_main_window_project.py: `test_top_of_window_layout` (new tracer), `test_layout_fits_at_900_by_600` (new backstop), `test_typed_project_of_a_listed_name_relabels_both_items` (new); `test_the_box_reads_kicad_project` (no `KiCad project:` label, the box title instead), `test_project_line_states`, `line_a_is_hidden`, `test_project_line_checks_off_the_gui_thread`, `test_project_name_shown_as_typed`, `test_long_project_names_elide` (line A shows only the folder, the name leaves it), `test_recent_items_show_name_and_folder`, `test_recent_projects_backstop` (ten projects, two named board read `board (f6)` and `board (f3)`, each with its folder as tooltip), `test_typed_project_becomes_an_item`, `test_typed_text_reaches_the_write`, the Browse pick tests and `test_box_handlers_read_no_disk_on_the_gui_thread` (item texts).
- tests/test_main_window_root.py: the tag tests now assert `_root_source` and `_root_tag` (sentence per Source, amber line hidden with an empty text), `test_title_and_row_show_the_folder`, `test_collection_box_has_no_change_folder_button` (replaces `test_change_folder_button_ends_the_row`), `test_choose_dialog_opens_window_modal` (action only), the busy test, `test_root_row_never_takes_focus`, `test_row_controls_fit_at_900px` (Import Part... and Rescan), `test_project_stays_on_a_switch` and the neighbouring project test (item `proj` / `board`); the `change_button` helper is gone.
- tests/test_main_window_import.py: `test_import_button_in_the_collection_box` (replaces `test_toolbar_import_button_first`).
- tests/test_main_window_catalog.py: one comment.
- tests/test_main_window.py: `test_destination_history_skips_folders_that_no_longer_exist` and the Install Part item text (items read `a`, `b`, `proj`); `test_main_window_and_guide_both_take_clicks` clicks Select All on a collection that has a library (see Deviations).
- tests/test_main_window_migration.py: two assertions on the box text read `proj (picked)` and `proj (newdest)` because the fixture's own project is also named `proj`; the migration field keeps `proj (full folder)`.
- tests/test_library_table_widget.py: `test_symbols_heading_holds_added_widgets`. tests/test_kicad_project.py: `test_box_labels`.
- tests/test_help_dialog.py and tests/test_docs_split.py: the `Change Folder...` token is replaced by `Library collection` and its absence is asserted; the generating-page claims follow the new item names and `a line under the project box`.

## D-03 row-level reading checked against amendment A1

D-03 says the box shows the project and its folder. Read at row level, the item was `Name (folder)` and line A repeated the same folder. A1's `{Name}` items with its discretion clause ("never show the folder twice") resolve it: the name is in the box item, the folder is on line A and as the item's tooltip, and the two never appear together in the same text. Qt made `{Name}` workable (an editable combo shows the item text, `setItemText` relabels items without touching data), so the discretion fallback (keep `Name (folder)`, drop the folder from line A) was not used. Checked by `test_recent_projects_backstop` (labels, tooltips, data), `test_project_line_states` (line A holds only the folder) and `test_typed_text_reaches_the_write` (the write follows the item's data, an edited label is typed text). The two-projects-one-name case is the only place a bracket carries a folder name, and it carries the parent folder's name, not the full folder.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug in a test of the old layout] Select All is hidden on an empty collection**
- **Found during:** Task 1 (the plan's own verify command, the second module list)
- **Issue:** `test_main_window_and_guide_both_take_clicks` clicked Select All on a window built from an empty scan. The buttons now sit with the trees, and an empty collection shows the empty page instead of the trees, so the button is not visible and the click did nothing. Previously the button was on the toolbar and always visible.
- **Fix:** the test builds its window from a one-library scan (`_new_lib_scan()`); the point of the test (main window and guide both take clicks) is unchanged. This is a small behaviour change worth the owner's eye: in a collection with no libraries Select All and Deselect All are not shown, which is consistent with there being nothing to tick.
- **Files modified:** tests/test_main_window.py
- **Commit:** efd9479

**2. [Rule 2 - missing detail] The trees would have been unlevel**
- **Found during:** Task 1 (screenshot check of the offscreen window)
- **Issue:** the Symbols heading row grew by the buttons' height while the Footprints heading stayed one label high, so the two trees started at different heights.
- **Fix:** `add_symbols_heading_widget` also raises the Footprints label's minimum height to the added widget's size hint.
- **Files modified:** kicad_lib_manager/widgets/library_table.py
- **Commit:** efd9479

**3. [Plan assumption] Migration test texts**
- **Found during:** Task 2
- **Issue:** the plan expected the migration tests to keep `proj (folder)` in the box; in those tests two projects share the stem `proj`, so the box item correctly reads `proj (picked)` / `proj (newdest)` while the migration field keeps the full `Name (folder)`.
- **Fix:** the two box assertions state the bracketed label. No production change.
- **Files modified:** tests/test_main_window_migration.py
- **Commit:** e02d21a

**4. [Plan assumption] Baseline minimum width**
- The plan's wording "at most 900 and no larger than before" assumed a baseline of 900 or less; the measured baseline was 1440 (see the table). Both conditions hold after the change (686).

**Total deviations:** 4 (1 test fix of the old layout, 1 missing-detail addition, 2 plan assumptions corrected). **Impact:** none on scope; one visible behaviour note (Select All hidden in an empty collection).

## Known Stubs

None.

## Threat Flags

None. No new network, auth, file or trust-boundary surface; T-18-39 (two projects of one name) and T-18-40 (wrong-checkout visibility) are covered by `test_box_labels`, `test_recent_projects_backstop`, `test_typed_text_reaches_the_write`, the tag tests and the tracer's parent checks.

## Verification

- Task verify commands: `tests/test_main_window_project.py tests/test_main_window_root.py tests/test_library_table_widget.py` (218 passed), the eight-module window list (294 passed), `tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window_migration.py` (145 passed, 1 skipped), `tests/test_help_dialog.py tests/test_docs_split.py` (119 passed), `prepublish_scan` clean on every commit.
- Quick gate before this commit: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave 6092 passed, 4 skipped (the four symlink and real-config skips of this Windows machine, within the budget of 10).
- Acceptance greps of Tasks 1 to 3 all print their expected values (zero for the removed names, 2 for `QGroupBox(`, 1 for the new functions and tests).
- CRLF kept in main_window.py, library_table.py, help_dialog.py, CLAUDE.md, test_main_window_root.py, test_main_window_import.py, test_library_table_widget.py, test_help_dialog.py, test_docs_split.py, test_main_window.py and test_main_window_migration.py; LF kept in the rest.

## Task Commits

| Task | Commit | Content |
|------|--------|---------|
| 1 RED | 9b718bb | failing layout, heading and source-sentence tests; the old Change Folder, tag and name tests updated |
| 1 GREEN | efd9479 | two group boxes, source sentence, heading buttons, Change Folder button and tag gone, line A folder only |
| 2 RED | bc87103 | failing box_labels, backstop and item-text tests |
| 2 GREEN | e02d21a | `box_labels`, used by the box refill and the typed-project adoption |
| 3 | e6b37f6 | CLAUDE.md, User Guide and the two doc tests |

## Self-Check: PASSED

All five task commits are ancestors of HEAD, every modified file listed above exists, the plan's acceptance criteria were re-run after the last code commit, and the quick gate was green.
