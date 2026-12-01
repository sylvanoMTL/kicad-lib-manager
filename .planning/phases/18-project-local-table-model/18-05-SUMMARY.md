---
phase: 18-project-local-table-model
plan: 05
subsystem: main-window
tags: [kicad-project, project-line, model-line, tick-read-back, atomic-default, split-warning, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.resolve, ProjectState, capped_names, split_footprints, split_issue, library_counts, table_info, the KiCad project box (plans 18-01 to 18-04)
provides:
  - kicad_project.state_line, MISSING_LINE_TEXT, SEVERAL_LINE_TEXT (the sentences of line A)
  - The project block under the toolbar: line A (name, folder in Consolas elided in the middle, or one amber sentence) resolved off the GUI thread, line B (the model sentence with its tooltip)
  - _resolve_project, _on_project_resolved, _show_project, _adopt_project_item, _read_ticks_for, _apply_project_ticks (replaces _apply_existing_selection)
  - Ticks read back from the picked project's own library lists, the Atomic_ default for a project without lists, footprints following symbols, the split warning
affects: [18-06, 18-07, 18-08]

actuals:
  tokens: 27000
  tasks: 3
  commits: 3
plan_head_before: ec1f60e4ee95c1354d54463e8157596e17a7035a
plan_head_after: adb284a0eba5816868ebc6d9cd4956a4e1090be1
commits: 3

tech-stack:
  added: []
  patterns:
    - "Line A is one fixed-height row; hiding its labels never moves the trees. The state label is an ElidedLabel (full text as tooltip), so a long sentence never widens the window"
    - "A background resolve carries a sequence number and the text it was started for; a stale answer is dropped and an answer for edited text never rewrites the box"
    - "_ticks_for (normcase of the .kicad_pro) remembers which project the ticks were read from or written to, so confirming it again does not read again"

key-files:
  created: []
  modified:
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_kicad_project.py
    - tests/test_main_window_project.py
    - tests/test_main_window.py
    - tests/test_main_window_root.py
    - tests/test_main_window_import.py
    - tests/test_main_window_addons.py
    - tests/test_main_window_catalog_jobs.py
    - tests/test_checkout_warning.py
    - tests/test_help_dialog.py

key-decisions:
  - "_set_dest_items now returns the projects it put in the box; at construction the first one is the shown project (resolved synchronously, no checking text); later changes resolve through run_in_background(name='project-check')"
  - "A typed project folder confirmed in the box becomes the current item 'Name (folder)' with the .kicad_pro as data, only while the box still holds exactly the text the answer is for; an existing item of the same project is used instead of a second one; the saved recent list is never touched"
  - "The read-back order: clear every tick; read the two lists (a list that cannot be read is logged as before); no list at all -> tick the collection's Atomic_ libraries, else tick the libraries the managed rows name; trim collided ticks; tick the linked footprint libraries (log=False); one info line; then the split warning"
  - "'No library lists' means neither file exists; a list that exists but cannot be read counts as a list (no Atomic_ default) and its Issue is logged"
  - "Generate Tables marks the project it wrote as the one the ticks come from (_ticks_for), so the answer of an in-flight resolve for the same project does not re-read and replace the ticks"
  - "A picked project that waits for a running scan sets _ticks_pending; the scan's end reads it only while the box still holds a project, otherwise Rescan's normal 'Kept n selections' rule applies"

patterns-established:
  - "Window test fixtures tick by hand after the start the libraries a fake scan declares ticked (the start now reads the project's lists, D-07)"

requirements-completed: [TBL-04, TBL-06]

coverage:
  - id: D1
    description: "Line A shows the resolved project (name, folder in Consolas with the full folder as tooltip) or one amber sentence for a missing folder, KiCad's global folder, a folder with no .kicad_pro and a folder with several projects; hidden for an empty box with the trees never moving"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_project_line_states"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_state_line"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_empty_start_shows_only_the_model_line"
        status: pass
    human_judgment: false
  - id: D2
    description: "The folder check runs off the GUI thread: 'Checking the folder...' in muted text, only the newest answer shows, the window stays responsive; a project name with & is shown as typed; a typed project becomes its item without joining the recent list"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_project_line_checks_off_the_gui_thread"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_project_name_shown_as_typed"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_typed_project_becomes_an_item"
        status: pass
    human_judgment: false
  - id: D3
    description: "Line B states that the library lists are written into this KiCad project, always shown in muted text with its tooltip"
    requirement: TBL-06
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_project_line_states"
        status: pass
    human_judgment: false
  - id: D4
    description: "Picking a project replaces the ticks with what its own library lists hold, without a question, with one info line; a project without lists gets the Atomic_ libraries and their linked footprint libraries and the no-lists line; the split warning follows; nothing is written or backed up"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_ticks_read_back_from_the_project"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_project_without_lists_ticks_the_atomic_libraries"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_split_warning_after_read_back"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_read_back_never_writes"
        status: pass
    human_judgment: false
  - id: D5
    description: "The read waits for a running scan and happens at its end; Rescan keeps the ticks you set; the same project confirmed again is not read again; the start and a library-folder switch read the current project's lists"
    requirement: TBL-04
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_read_back_waits_for_the_scan"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_rescan_keeps_unsaved_ticks"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_root.py#test_switch_starts_fresh_selection"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide describe the project line, the model line and how the ticks follow the picked project"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_generating_page_explains_project_lists"
        status: pass
    human_judgment: true
    rationale: "Whether the wording reads clearly to the owner is a judgement; the tests only check the sentences are present"

duration: ~20min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 05: The project line, the model line and the read-back of ticks Summary

**Under the toolbar the owner now reads which KiCad project the library lists go into (or why the folder is refused, checked off the GUI thread), a grey line says the lists are written into the project, and picking a project replaces the ticks with what that project's own lists hold.**

## Performance

- **Duration:** about 20 min
- **Started:** 2026-12-01T17:28:38Z
- **Completed:** 2026-12-01T17:50Z
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 13
- **Commits:** 3 (a1ce5f7, edc459d, adb284a)

## Accomplishments

### Line A and line B as coded

- `kicad_project.state_line(state)` returns the four sentences (missing folder, KiCad's global folder, no project, several projects with names capped at 5) and None for an empty box and a project.
- The project block sits between the toolbar and the checkout banner: a QVBoxLayout (margins 0, spacing `SP_XS`). Line A is `self._project_row` (QHBoxLayout, spacing `SP_SM`) with a fixed height taken from the larger of the body and Consolas font heights: `_project_name` (QLabel, PlainText), `_project_folder` (ElidedLabel, ElideMiddle, Consolas, full folder as tooltip) and `_project_state` (ElidedLabel, full text as tooltip). Line B is `_model_line` (QLabel, PlainText, MUTED) with the tooltip from D-13.1.
- States: a project shows name and folder; an empty box hides all three labels (the row keeps its height; a test compares the symbol tree's y in every state); any other state shows `⚠ ` + sentence in AMBER; while a check runs it shows `Checking the folder...` in MUTED. A construction-time project (the newest remembered one) is shown without the checking text.
- `_resolve_project()` is called from `_on_dest_changed` (textActivated and editingFinished), `_use_destination` (Browse) and `_on_dest_existence` (when the current item changed). The resolve runs `kicad_project.resolve(text, kicad_global_folders(CHECKOUT_CONFIG_BASE))` through `run_in_background(name="project-check")`, the previous task is cancelled, a sequence number drops a stale answer, and `closeEvent` cancels the task next to `_dest_check`. A failed check hides line A (Generate Tables says what is wrong when pressed).

### The read-back, in order

`_apply_project_ticks(result, state)` (nothing for a state that is not a project): clear every tick, remember the project file in `_ticks_for`, read `table_info` of the two lists (an Issue is logged as before), no list at all -> `_select_atomic_libraries`, otherwise tick the libraries whose rel_path a managed row names, log the trimmed collisions, `_select_linked_footprints(result, log=False)`, log the one info line (`Read the ticks from the library lists of {Name}: {counts} {are|is} ticked.` or the no-lists sentence), then `split_issue(split_footprints(...))` when it applies. `_on_scan_finished` calls it in the start branch (also after a library-folder switch) and when `_ticks_pending` is set; `_on_project_resolved` calls it through `_read_ticks_for` when the scan is done and idle. The old `_apply_existing_selection`, the `Pre-selected ... from existing tables` line and the startup-only linked-footprint call are gone; the scan-failure note now says the ticks were not read from the project's library lists.

## Task Commits

1. **Task 1 (tracer): line A, line B, off-thread resolve** - `a1ce5f7` (feat)
2. **Task 2: ticks read back from the project, Atomic_ default, footprints follow, split warning** - `edc459d` (feat)
3. **Task 3: CLAUDE.md and the User Guide** - `adb284a` (docs)

Tracer gate: the tracer's `<verify>` command (automated only) was re-run after its commit (174 passed, 1 skipped) and passed before the expansion task.

## Tests

- Task 1 verify: 174 passed, 1 skipped. Task 2 verify: 230 passed, then 206 passed for the second command. Task 3 verify: 118 passed, prepublish scan clean on CLAUDE.md and help_dialog.py.
- Quick gate before the SUMMARY commit: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` gave **6049 passed, 4 skipped** (43 corpus tests deselected), 109 s. The 4 skips are the Windows symlink privilege skips and the real-config corpus round trip, all pre-existing.
- RED evidence: `test_state_line` failed on the missing function before it existed (AttributeError). The Task 1 window tests were written in the same sitting as the code and not run in a failing state first. The Task 2 tests were run before the implementation: 7 failed on the planned assertions (for example `(['S1', 'S2', 'X'], ['FX']) == (['S2'], ['F2'])`), and `test_read_back_never_writes` passed as a guard because no writer existed.
- Tests whose meaning changed through the D-07 start rule:
  - `test_blank_destination_never_reads_the_working_directory` (both params): calls `_apply_project_ticks` with the empty state and asserts neither read line is logged.
  - `test_startup_selects_footprints_linked_to_preselected_symbols_then_rescan_keeps_flags`: asserts the one read line (`1 symbol and 2 footprint libraries are ticked`) and that the old linked-footprint line is not logged.
  - `test_startup_scan_error_then_rescan_starts_unchecked`: the note's marker text; `test_startup_finish_raising_consumes_startup_flag`: patches the new method name.
  - `test_switch_starts_fresh_selection`: the folder is now a real project (a `.kicad_pro`) picked with its file, and the check is the read line after the switch.
  - `test_generate_still_offers_after_a_declined_offer`: the scan's library is `Atomic_X`, because a project without lists ticks only Atomic_ libraries.
  - The window fixtures of the nine window modules tick by hand, after the start, the libraries their fake scan declares ticked (none is weakened: the tests still assert what they asserted).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Two window test modules outside the plan's file list needed the start rule**
- **Found during:** Task 2 (second verify command)
- **Issue:** `tests/test_main_window_addons.py` and `tests/test_main_window_catalog_jobs.py` build windows from fake scans that declare ticked libraries; the start now clears and re-reads them, so `test_generate_tables_leaves_kicad_rows_alone` and five catalog job tests failed.
- **Fix:** the same fixture-level re-tick as in the other modules.
- **Files modified:** tests/test_main_window_addons.py, tests/test_main_window_catalog_jobs.py
- **Commit:** edc459d

**2. [Rule 1 - Bug avoided] A stale resolve answer must not re-read the ticks after Generate Tables**
- **Found during:** Task 2 design
- **Issue:** Generate writes the project and `_remember_project` replaces the box items; an in-flight resolve answer for the same project would then have read the ticks back from the lists just written and could add footprint libraries the user had not ticked.
- **Fix:** `_on_generate` stores the written project's file in `_ticks_for` after a successful write, and `_read_ticks_for` skips the project the ticks already come from. `_adopt_project_item` only touches the box when it still holds exactly the text the answer is for.
- **Files modified:** kicad_lib_manager/main_window.py
- **Commit:** edc459d

**Total deviations:** 2 auto-fixed (1 blocking, 1 bug avoided). **Impact:** none on scope.

**Process note:** the fixtures of `tests/test_main_window_import.py` and `tests/test_checkout_warning.py` (CRLF) were patched with a small byte-preserving script instead of the Edit tool (the replacement texts were converted to CRLF; line counts verified equal, 1605/1605 and 278/278, and the modules pass). All edits of `main_window.py`, `help_dialog.py`, `CLAUDE.md`, `tests/test_main_window.py`, `tests/test_main_window_root.py` and `tests/test_help_dialog.py` went through the Edit tool.

## Known Stubs

None.

## Threat Flags

None. The register is covered: T-18-16 (the resolve runs through `run_in_background`, only the newest answer shows, `test_project_line_checks_off_the_gui_thread`), T-18-17 (PlainText labels, `test_project_name_shown_as_typed`), T-18-18 (the read-back only calls `table_info`, `test_read_back_never_writes` compares bytes and times of both projects and KiCad's global folder), T-18-19 (sequence number and cancel of the previous task).

## Notes for the next plans

- `_prune_dest_items` still has no caller in the window besides its backstop test; `_on_dest_existence` now re-resolves line A when the current item changes.
- The migration Result view still receives a folder and opens a folder dialog (18-07 moves it to the project display and `pick_project_file`).
- Install Part does not run the read-back for the project it writes into (its own post-install selection handles the installed library), as before.

## Self-Check: PASSED

- Files: the 13 modified files are in `git diff --stat ec1f60e..HEAD`; `file` reports CRLF for the CRLF files.
- Commits: a1ce5f7, edc459d, adb284a are ancestors of HEAD.
- Acceptance criteria of all three tasks re-run: pass (`state_line` 1, `_resolve_project` 1, model sentence 1, checking text 2, `test_project_line_states` 1, `_apply_project_ticks` 1, `_apply_existing_selection` 0, `from existing tables at` 0, `pre-selected from the` 0, `has no library lists yet` 1, `test_read_back_never_writes` 1, CLAUDE.md model sentence 1, `read from the project` 1).
- Quick gate green: 6049 passed, 4 skipped.
