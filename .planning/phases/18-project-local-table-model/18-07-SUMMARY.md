---
phase: 18-project-local-table-model
plan: 07
subsystem: migration-view
tags: [migration, result-view, kicad-project, state-note, elide, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.ProjectState, state_line, pick_project_file, the main window's _project, _use_destination, _generate_outcome (plans 18-01 to 18-06)
provides:
  - kicad_project.state_note and its four new note texts (the migration Result view's amber notes, one function beside state_line)
  - Migration Result view row "Library lists go to:" showing "Name (folder)" of the main window's project, the placeholder "No KiCad project picked", the note of the state, a middle-elided read-only field and Browse... on the shared Pick a KiCad project dialog (MigrationCore.pick_project)
  - MainWindow._mirror_destination fed from the resolved state, called after every show of a state
  - test_long_project_names_elide, the UI-SPEC long-text backstop
affects: [18-08]

actuals:
  tokens: 11700
  tasks: 2
  commits: 3
plan_head_before: 35c682914fbad0d31cb6b2865a341126dc7a039e
plan_head_after: 2249492ee7ea49a2e8fc75878fd39841ecc6d91c
commits: 3

tech-stack:
  added: []
  patterns:
    - "One function (state_note) resolves the amber sentence of a box state for the migration view, beside state_line for line A, so the two cannot drift"
    - "The dialog only shows what the main window sends (text, note, folder) and reads nothing from disk; while a check of the box is running the view shows what the box holds with no note, never an older answer"
    - "A read-only QLineEdit elides its text in the middle to its own width through an event filter (Resize, Show); an unshown field keeps the whole text"

key-files:
  created: []
  modified:
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_kicad_project.py
    - tests/test_migration_dialog_run.py
    - tests/test_main_window_migration.py
    - tests/test_main_window_catalog.py
    - tests/test_main_window_project.py
    - tests/test_help_dialog.py

key-decisions:
  - "Browse... in the migration view picks a .kicad_pro with the shared dialog (Claude's discretion in the plan); the main window takes the project and the view shows it once the main window has resolved it"
  - "MainWindow._show_project now paints line A (_paint_project) and then mirrors into the migration view, so every path that shows a state (start, pick, write, resolve, failed check, blank box) keeps the view in step"
  - "While a check of the box is running the view shows the box's own text with no note (T-18-23): never the answer for an older text"
  - "The field's elision was built in Task 1 (the dialog's tests need a field that fits), the backstop and the docs in Task 2"

patterns-established:
  - "A box typed programmatically needs _on_dest_changed() (what Enter or leaving the box does) before the view follows it; setCurrentText alone resolves nothing"

requirements-completed: [TBL-04, TBL-03]

coverage:
  - id: D1
    description: "The migration Result view shows the main window's project as 'Name (folder)' under 'Library lists go to:', or the placeholder, with the shared amber note of the state and the new next-steps sentence"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_result_view_shows_the_project_and_browse_picks_one"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_state_note"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_folder_without_a_project_is_noted_and_refused_in_the_result_view"
        status: pass
    human_judgment: false
  - id: D2
    description: "Browse... in the Result view opens the Pick a KiCad project dialog; the main window takes the picked project, echoes it back once resolved, and Generate Tables from the view goes through the shared check"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_real_result_view_changes_the_destination_end_to_end"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_destination_changed_in_the_result_view_is_used_by_generate"
        status: pass
    human_judgment: false
  - id: D3
    description: "A 60-character name and a 150-character folder elide in the middle on line A and in the migration field, show in full as tooltip, never push Generate Tables off the toolbar; & and < show as typed"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_long_project_names_elide"
        status: pass
      - kind: unit
        ref: "tests/test_migration_dialog_run.py#test_destination_field_elides_in_the_middle_and_follows_the_width"
        status: pass
    human_judgment: true
    rationale: "Whether the elided text reads well at the real font and screen is a visual judgment; the tests prove the geometry and the text only"
  - id: D4
    description: "CLAUDE.md and the User Guide's migrating page describe the KiCad project row, its notes and Browse..."
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_migrating_page"
        status: pass
    human_judgment: false

duration: 40min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 07: Migration Result view speaks of the KiCad project Summary

**The migration Result view shows the main window's KiCad project as "Name (folder)" (or the reason there is none, from the same state as line A), its Browse... picks a .kicad_pro with the shared dialog, and long names and folders elide in the middle everywhere.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-12-01T18:18Z
- **Tasks:** 2
- **Files modified:** 11

## Accomplishments

- `kicad_project.state_note(state)` returns the five UI-SPEC notes (empty, missing folder, global folder, no `.kicad_pro`, several), None for a project; the folder-missing note is the sentence line A already uses.
- The Result view's row reads `Library lists go to:`; the read-only field shows `Name (folder)`, the typed text of a box that holds no project, or the placeholder `No KiCad project picked`; the amber note shows the state's sentence and hides for a project. `set_destination(text, note=None, *, folder="")` reads nothing from disk; `destination_text()` gives the whole text. NEXT_STEPS_TEXT is the UI-SPEC sentence.
- Browse... calls `MigrationCore.pick_project` (default `pick_project_file`) starting in the project's folder, else the home folder, and emits the picked `.kicad_pro` path; the main window takes it through `_use_destination` and the view shows it as soon as it is resolved (a picked project is known at once). The two old note constants and the folder-dialog picker are gone.
- `MainWindow._show_project` = `_paint_project` (line A) + `_mirror_destination`, so the view follows the start, a pick, a write, a resolved or failed check and a blank box. While the box is being checked the view shows the box's text with no note.
- The field elides its text in the middle to its width (QFontMetrics.elidedText, event filter on Resize and Show), full text as tooltip and from `destination_text()`; an unshown field keeps the whole text.
- Backstop `test_long_project_names_elide` (60-character name, 150-character folder, `&` and `<` names) and a dialog test for following the width. CLAUDE.md and the User Guide migrating page describe the project row.

## Measured sizes (offscreen, Windows)

- Main window: its minimum width is 1440 here (`minimumSizeHint`), so a `resize(900, 600)` stays 1440 wide; the width and the Generate Tables right edge (1430) are the same before and after picking the long project, so the long text widens nothing. The box stays 300 wide (its minimum).
- Line A: folder label 694 px wide showing 57 characters of the 150-character folder, middle-elided, whole folder as tooltip.
- Migration dialog at 900 x 600 requested (its own minimum is 966 wide): field 532 px wide showing 41 characters (492 px of text) of the 215-character `Name (folder)`; at 1700 wide the field is 1252 px and a 90-character text shows whole.

## Task Commits

1. **Task 1: tracer - the Result view shows the project, notes from the shared state, Browse picks a .kicad_pro** - `a2d6a8f` (feat)
2. **Task 2: long-text backstop** - `581a08e` (test); docs - `2249492` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE and ROADMAP.

## Decisions Made

See key-decisions above. The tracer gate (automated `<verify>` only, end-of-phase mode) was met by re-running the Task 1 command green before Task 2 began.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] The elided field was built in Task 1, not Task 2**
- **Found during:** Task 1
- **Issue:** The dialog's own tests and the end-to-end test compare the field's text; a field with no elision logic would have been rebuilt in Task 2 with the same tests rewritten.
- **Fix:** The field's middle elision, event filter and `destination_text()` went into the Task 1 commit; Task 2 holds the backstop tests and the docs. `main_window.py` needed no change for the backstop.
- **Files modified:** kicad_lib_manager/widgets/migration_dialog.py
- **Committed in:** a2d6a8f

**2. [Rule 1 - Bug in the plan's assumption] Existing tests typed into the box with `setCurrentText` and expected the view to follow**
- **Found during:** Task 1
- **Issue:** The old mirror read the box on every call; the new one follows the resolved state, and `setCurrentText` alone triggers no resolve (only Enter or leaving the box does).
- **Fix:** Tests call `w._on_dest_changed()` after `setCurrentText`, and compare `destination_text()` where the shown text is elided.
- **Files modified:** tests/test_main_window_migration.py
- **Committed in:** a2d6a8f

**3. [Process] Test file CRLF edit made with a script**
- **Found during:** Task 1
- **Issue:** `tests/test_migration_dialog_run.py` (CRLF) had its rewritten destination test spliced in by a short Python script that wrote CRLF line ends, not by the Edit tool the plan names.
- **Fix:** None needed for content; `file` reports CRLF only for every CRLF file afterwards. Every other CRLF edit used the Edit tool.

---

**Total deviations:** 3 (1 blocking-order, 1 test-assumption fix, 1 process note)
**Impact on plan:** None on behaviour; all acceptance criteria hold.

## Issues Encountered

None beyond the deviations. The skipped tests of the quick run are the symlink tests this Windows account cannot create.

## Verification

- `tests/test_kicad_project.py tests/test_migration_dialog_run.py tests/test_main_window_migration.py tests/test_main_window_catalog.py`: 132 passed, 1 skipped (symlink).
- `tests/test_main_window_project.py tests/test_migration_dialog_run.py tests/test_help_dialog.py tests/test_docs_split.py`: 176 passed.
- Quick gate (`pytest -x -q`): 6066 passed, 4 skipped (all symlink privilege), 43 corpus tests deselected.
- `prepublish_scan.py --tree` on every changed file: clean.
- All Task 1 and Task 2 acceptance greps hold; every CRLF file still reports only CRLF line terminators.

## Known Stubs

None.

## Threat Flags

None. T-18-23 (the view showing another project than the write uses) is mitigated by the mirror following the resolved state and showing no note while a check runs; the write re-resolves in check_write. T-18-24: `set_destination` reads nothing from disk.

## Next Phase Readiness

Ready for 18-08. The migration view and the main window now share one state for the project; nothing is left open from this plan.

## Self-Check: PASSED

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-01*
