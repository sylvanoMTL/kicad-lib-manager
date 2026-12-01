---
phase: 18-project-local-table-model
plan: 04
subsystem: main-window
tags: [kicad-project, project-box, browse, recent-projects, generate-gate, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.resolve, check_write, clean_text, make_project fixture, _global_folders (plans 18-01 to 18-03)
provides:
  - widgets/project_picker.py (pick_project_file, PICK_PROJECT_TITLE, PICK_PROJECT_FILTER): the one Browse dialog
  - kicad_project.remembered_projects (PROJECT states only, newest first, at most 10, duplicates by normcase of the file)
  - The KiCad project box: label, "Name (folder)" items with the .kicad_pro path as data and the folder as tooltip, _dest_text, _dest_path, _remember_project
  - Start rule: last remembered project that still exists, else an empty box; Generate and Ctrl+G disabled with "Pick a KiCad project"
  - A library-folder switch never changes the box or the recent list
  - make_project(remember=True) fixture seeding; CLAUDE.md and User Guide wording
affects: [18-05, 18-06, 18-07, 18-08]

actuals:
  tokens: 16000
  tasks: 3
  commits: 3
plan_head_before: b6b8031c3039e66bef670f60229d4639be0bef86
plan_head_after: 0e04c1a014fa07000144860c020c80471a92518e
commits: 3

tech-stack:
  added: []
  patterns:
    - "The box's value is read through _dest_text(): the item's data only while the text is exactly the current item's text, else the typed text (Pitfall 11)"
    - "One Generate-enable helper (_refresh_generate_controls) touches only the two Generate controls, reads no disk and runs on every text change; _refresh_busy_controls calls it last"

key-files:
  created:
    - kicad_lib_manager/widgets/project_picker.py
  modified:
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/conftest.py
    - tests/test_kicad_project.py
    - tests/test_main_window_project.py
    - tests/test_main_window.py
    - tests/test_main_window_root.py
    - tests/test_startup.py
    - tests/test_main_window_chooser.py
    - tests/test_main_window_migration.py
    - tests/test_main_window_catalog.py
    - tests/test_help_dialog.py

key-decisions:
  - "Item model: text state.display ('Name (folder)'), data str(state.file) (the .kicad_pro path, UserRole), tooltip str(state.folder); dest_history keeps its key and now gets .kicad_pro paths, old folder entries are read through the folder rules"
  - "_use_destination(folder) keeps its name and signature: a project (file or single-project folder) is stored by its .kicad_pro path; anything else is stored as given, dropped by the box, and shown as typed text so Generate says why it is no project"
  - "_dest_path() returns None for a relative path (no disk access, the working directory means nothing), and the folder of a .kicad_pro path"
  - "_on_dest_existence drops a gone item whose text was current instead of keeping its text as if typed; a text the owner typed stays (finding 12 of 17-38)"
  - "_prune_dest_items stays as the off-thread existence check the plan names; with the switch rule gone it has no caller in the window (only the backstop test), the start checks at most 10 entries inline as before"

patterns-established:
  - "Window test fixtures seed the box with make_project(..., remember=True) instead of relying on a library-folder default"

requirements-completed: [TBL-04]

coverage:
  - id: D1
    description: "Browse... picks a .kicad_pro, the box shows 'Name (folder)' (data = file, tooltip = folder), Generate writes there and the next start shows the same project; Cancel changes nothing; the dialog starts in the project folder or the home folder"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_browse_picks_a_project_file"
        status: pass
    human_judgment: false
  - id: D2
    description: "The recent list keeps up to 10 existing projects newest first as 'Name (folder)'; entries that are not projects, KiCad's global folder and gone folders are dropped silently with nothing logged; two projects with one stem are told apart by folder"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_remembered_projects_keeps_projects_once_in_order"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_recent_items_show_name_and_folder"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_recent_projects_backstop"
        status: pass
    human_judgment: false
  - id: D3
    description: "A typed or pasted folder or .kicad_pro path reaches the write; a listed item's write uses its data, an edited display text is treated as typed text"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_typed_text_reaches_the_write"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_a_typed_kicad_pro_path_means_its_folder"
        status: pass
    human_judgment: false
  - id: D4
    description: "At start the box shows the last project that still exists or is empty with the placeholder; Generate and Ctrl+G are disabled with 'Pick a KiCad project' (busy reasons keep their own tips), typing a folder enables them, the library folder is never put in the box"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_empty_start_disables_generate"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_the_library_folder_is_never_put_in_the_box"
        status: pass
      - kind: integration
        ref: "tests/test_startup.py#test_window_uses_only_the_folder_it_was_given"
        status: pass
    human_judgment: false
  - id: D5
    description: "A library-folder switch (choose, Use KiCad's Folder, refused) leaves the box and the recent list alone, logs nothing about them, and the ticks after the switch come from the current project's lists"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_root.py#test_project_stays_on_a_switch"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_ticks_after_a_switch_come_from_the_projects_lists"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_a_switch_does_not_read_a_dead_history_entry_on_the_gui_thread"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide say how to pick a project, what the box shows, what the start does, and how to move an old project over"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_generating_page_explains_project_lists"
        status: pass
    human_judgment: true
    rationale: "Whether the wording reads clearly to the owner is a judgement; the tests only check the sentences are present"

duration: ~55min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 04: The KiCad project box Summary

**The Destination box became the KiCad project box: Browse picks a `.kicad_pro`, items read `Name (folder)` with the project file as their data, the start shows the last project that still exists (else nothing and Generate disabled), and a library-folder switch no longer moves it.**

## Performance

- **Duration:** about 55 min (start time not recorded; estimated)
- **Completed:** 2026-12-01T17:25Z
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 15 (1 created)
- **Commits:** 3 (c91a975, c54967d, 0e04c1a)

## Accomplishments

- Item model: text `Name (folder)`, data the `.kicad_pro` path, tooltip the folder; a long item never widens the toolbar (`AdjustToMinimumContentsLengthWithIcon`, 30 characters). `_dest_text()` reads the item's data only while the text is exactly the current item's text, so an edited display text is typed text and never read as a path (T-18-13).
- Browse: `pick_project_file(parent, start)` (title `Pick a KiCad project`, filter `KiCad projects (*.kicad_pro)`), replaceable through the `main_window.pick_project_file` attribute; starts in the current project's folder, else the home folder, never the library folder.
- Recent list: `kicad_project.remembered_projects` keeps PROJECT states only, newest first, at most 10, one per file. `dest_history` keeps its key and holds `.kicad_pro` paths; old folder entries resolve through the folder rules. KiCad's global folder, no-project, several-project and gone entries are dropped with no log line (T-18-12, T-18-15).
- Start rule and Generate gate: `_set_dest_items` has no library-folder fallback; `_refresh_generate_controls` disables Generate Tables and Ctrl+G with tooltip and status tip `Pick a KiCad project` while the box text is blank, runs on every text change (no disk, no log), and is called last by `_refresh_busy_controls`, so the catalog wait text and scan state win while they apply.
- `_switch_root` lost the follow rule: the box and the recent list are untouched by a switch; the start-up read at the end of the scan reads the current project's lists.
- Docs: CLAUDE.md (Open Library Collection, Startup, Project library lists bullets) and the User Guide (library folder sentence, project step 2, Picking a project, Moving an old project over, Destination wording elsewhere on the guide's pages).

## Task Commits

1. **Task 1 (tracer): Browse picks a .kicad_pro, the box shows Name (folder), Generate writes there, next start shows it** - `c91a975` (feat)
2. **Task 2: start without a library-folder default, Generate waits for a project, no follow on a switch, fixtures seeded** - `c54967d` (feat)
3. **Task 3: CLAUDE.md and the User Guide** - `0e04c1a` (docs)

Tracer gate: the tracer's `<verify>` command (automated only) was re-run after the commit (237 passed, 1 skipped) and passed before the expansion task.

## Tests

- Task verify commands: all pass (Task 1: 237 passed, 1 skipped; Task 2: 308 plus 159 passed; Task 3: 118 passed).
- Quick gate before the SUMMARY commit: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6035 passed, 4 skipped** (43 corpus tests deselected, as always without `KICAD_TEST_CORPUS`), 114 s. The 4 skips are Windows symlink privilege skips and the real-config corpus round trip, all pre-existing.
- Rewritten from the old follow rule: the four `test_destination_follows_*` tests, the dead-drive switch test, the elsewhere/refused/preselection tests (now `test_project_stays_on_a_switch` and companions in `tests/test_main_window_root.py`).
- RED evidence: the `remembered_projects` tests were run before the function existed and failed (3 failed). The window tests of Task 1 and 2 were written in the same sitting as the code and were not run in a failing state first, so their RED is not recorded.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Two window test modules outside the plan's file list needed the new start rule**
- **Found during:** Task 1 (migration) and Task 2 (catalog)
- **Issue:** `tests/test_main_window_migration.py` compared the box text with a folder after a Browse; `tests/test_main_window_catalog.py`'s harness built windows with no remembered project, so Generate was disabled and `test_main_actions_disabled_during_catalog_job` failed.
- **Fix:** migration tests compare `proj (<folder>)` and the `.kicad_pro` history entry; the catalog harness remembers a project kept outside the collection folder (inside it, `test_check_writes_nothing`'s snapshot of the collection changed).
- **Files modified:** tests/test_main_window_migration.py, tests/test_main_window_catalog.py
- **Commits:** c91a975, c54967d

**2. [Rule 2 - Missing wording] Remaining "Destination box" wording in the User Guide**
- **Found during:** Task 3
- **Issue:** after the label became `KiCad project:`, three more guide sentences (the lists-are-written bullet, the Pin paragraph, the Library tables paragraph of the importing page, the migration result paragraph) still said Destination.
- **Fix:** reworded to the KiCad project box / library lists of the project.
- **Files modified:** kicad_lib_manager/widgets/help_dialog.py
- **Commit:** 0e04c1a

**3. [Rule 1 - Bug avoided] A gone item that was current is not kept as typed text**
- **Found during:** Task 1 design
- **Issue:** the old existence handler kept the current text after its item was dropped, which for a list item would leave a dead project's display text in the box as if typed.
- **Fix:** `_on_dest_existence` only keeps the current text when it was not the text of a dropped item.
- **Files modified:** kicad_lib_manager/main_window.py
- **Commit:** c91a975

**Total deviations:** 3 auto-fixed (1 blocking, 1 missing wording, 1 bug avoided). **Impact:** none on scope.

**Process note:** `tests/test_main_window_root.py` got one small substitution (fixture parameter and a helper name) through a byte-preserving script instead of the Edit tool; CRLF was verified consistent (1820 CRLF, 1820 LF) and the file's tests pass. All other CRLF edits went through the Edit tool.

## Known Stubs

None.

## Threat Flags

None. The plan's register is covered: T-18-12 (global folder dropped from the recent list, `check_write` still refuses at write time), T-18-13 (item data only for an unedited item text, `test_typed_text_reaches_the_write`), T-18-15 (silent drops, `test_recent_items_show_name_and_folder`). T-18-14 stays accepted (at most 10 entries resolved at the start).

## Notes for the next plans

- `_prune_dest_items` has no caller in the window any more (only the backstop test uses it); the start resolves up to 10 recent entries inline as it did before. 18-05 (project line) may reuse it or drop it.
- The migration Result view still receives the project's folder (`set_destination(str(folder))`) and its Browse still opens a folder dialog; 18-07 moves it to `pick_project_file` and the project display.
- The Install Part path does not add its project to the recent list (only Generate and Browse do), as before for the Destination history.

## Self-Check: PASSED

- Files: kicad_lib_manager/widgets/project_picker.py found; the 14 modified files found in `git diff --stat`.
- Commits: c91a975, c54967d, 0e04c1a are ancestors of HEAD.
- Acceptance criteria of all three tasks re-run: pass (see the task sections of this session; `file` reports CRLF for the CRLF files and project_picker.py is LF).
- Quick gate green: 6035 passed, 4 skipped.
