---
phase: 18-project-local-table-model
plan: 06
subsystem: main-window
tags: [install-part, shadowing, pin-atomic, restore-backup, write-path-invariant, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.check_write, shadowed_names, shadow_issue, is_global_folder, _remember_project, _global_folders, add_library_entries with the global-folder refusal (plans 18-01 to 18-05)
provides:
  - table_generator.AddResult and add_project_entries (the libraries added or repointed, per table); add_library_entries returns its issues
  - Install Part's Library tables row with the shadowing sentence (warning) and the project put at the top of the recent list after a write
  - test_every_write_goes_through_the_project_check, the assumption-delta invariant for Generate, the migration's Generate and Install Part
  - Pin Atomic Libraries in KiCad... asking for a project when none is picked
  - BackupDialog(global_folders=) with GLOBAL_FOLDER_NOTE; Restore Backup passes the window's global folders
affects: [18-07, 18-08]

actuals:
  tokens: 14000
  tasks: 3
  commits: 3
plan_head_before: 9d4ebd0b2afc78c3a3143370bb7913407ff18e38
plan_head_after: c915373182d6f9fe0d4317cda16d5f4740388842
commits: 3

tech-stack:
  added: []
  patterns:
    - "A writer reports what it changed (AddResult names the added or repointed libraries), and the window decides the shadowing line from that, never from what the table already held"
    - "The note in the backup dialog follows the scanned folder (is_global_folder), not the folder the dialog opened on; the dialog refuses nothing"

key-files:
  created: []
  modified:
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/backup_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_table_add_entries.py
    - tests/test_main_window_import.py
    - tests/test_main_window_project.py
    - tests/test_main_window_chooser.py
    - tests/test_backup_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "The shadowing line at Install Part is judged only on the names add_project_entries added or repointed; an install that changes nothing (already listed, not listed with add_missing false, a clash, a refusal) adds no line and leaves the recent list alone"
  - "Install Part does not set _ticks_for after remembering the project: its lists now hold the new library, so a later confirmation of the same project reads accurate ticks"
  - "The Pin refusal keeps the _dest_path() is None condition (kicad_setup.chooser_tables reads the Atomic_ names from the box's lists, orchestrator decision 5) and only changes its sentence"

patterns-established:
  - "Row text = the existing outcome text, a space, then the shadowing sentence; severity raised to WARNING (same rule as Generate's appended lines)"

requirements-completed: [TBL-03, TBL-07]

coverage:
  - id: D1
    description: "Install Part writes through add_project_entries into the picked project only; its refusals keep the 18-02 texts"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_table_add_entries.py#test_add_project_entries_reports_the_added_names"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_install_writes_the_picked_project"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_install_refusals_fill_the_row"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every write entry point (Generate, the migration's Generate, Install Part) refuses a non-project folder and writes only into the resolved project's folder"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_every_write_goes_through_the_project_check"
        status: pass
    human_judgment: false
  - id: D3
    description: "Install Part's Library tables row and the log carry the shadowing sentence as a warning; the project goes to the top of the recent list after a write"
    requirement: TBL-07
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_install_names_a_shadowed_global_library"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_import.py#test_install_repointing_a_row_names_a_shadowed_global_library"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_install_that_changes_nothing_adds_no_shadowing_line"
        status: pass
    human_judgment: false
  - id: D4
    description: "Pin Atomic Libraries in KiCad... with no project says 'No KiCad project picked, so the Atomic_ libraries were not pinned in KiCad. Press Browse... and pick a project.'"
    verification:
      - kind: integration
        ref: "tests/test_main_window_chooser.py#test_no_destination_writes_nothing"
        status: pass
    human_judgment: false
  - id: D5
    description: "Restore Backup opens on the project's folder, stays allowed in KiCad's global settings folder and shows one muted line there only"
    verification:
      - kind: unit
        ref: "tests/test_backup_dialog.py#test_global_folder_note"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_restore_backup_opens_on_the_project_and_knows_the_global_folders"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide describe the Install Part shadowing note, Pin without a project and Restore Backup in the global folder"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_user_guide_describes_install_pin_and_restore_with_the_project_rules"
        status: pass
    human_judgment: true
    rationale: "Wording of the User Guide and CLAUDE.md reads well only to a human; the test checks the claims are present and the wording rule holds"

duration: 40min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 06: Install Part, Pin and Restore Backup on the project rules Summary

**Install Part names a library KiCad's global lists also hold in its Library tables row (amber, after the outcome text) and puts the project on top of the recent list; Pin asks for a project; Restore Backup stays allowed in KiCad's global folder and says so there with one muted line; one test proves all three write entry points go through the project check.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-12-01
- **Tasks:** 3
- **Files modified:** 11

## Accomplishments

- `table_generator.add_project_entries` returns an `AddResult` (issues plus the libraries added or repointed per table); `add_library_entries` is now a one-line wrapper returning its issues, so its older tests and callers are unchanged.
- Install Part's tables step (`_finish_post_install`, both the new-library and the existing-library branch) calls `add_project_entries`, then `_after_install_write`: when a row was added or repointed it calls `_remember_project` and, if `shadowed_names(...)` over every KiCad version folder finds a clash, logs the shadowing line (warning) and appends it to the row text after a space, raising the row to a warning. Refusals keep the 18-02 texts and severities.
- The Library tables row texts as coded: `Added {sym} to sym-lib-table and {fp} to fp-lib-table` (success), the `Updated: ...` / clash / already-listed parts joined by `; ` as before, and with a shadowed name `... KiCad's global lists also hold 1 of these libraries; this project uses its own row: {name}.` (warning; plural `{n} of these libraries; this project uses its own rows: ...`).
- `test_every_write_goes_through_the_project_check` drives Generate (`_on_generate`), the migration's Generate (`_run_migration_generate`) and Install Part (`_on_import_installed`) with the box on a plain folder (nothing written in the plain folder, the library folder or KiCad's global folder; the refusal logged three times) and on a project (list files appear in the project folder only; the library folder and the global folder keep their bytes and modification times).
- Pin Atomic Libraries in KiCad... with no project: log line and migration status read `No KiCad project picked, so the Atomic_ libraries were not pinned in KiCad. Press Browse... and pick a project.` (`_NO_DEST_CHOOSER_TEXT`); the condition and everything after it are unchanged, because `kicad_setup.chooser_tables` already reads the Atomic_ names from the box's folder.
- `BackupDialog(default_folder, parent, *, global_folders=())` gains `GLOBAL_FOLDER_NOTE` (`This is KiCad's global settings folder. Restoring here undoes an earlier write by this app.`) in a muted, plain-text, word-wrapped label under the folder row, shown by `_scan` exactly when the folder exists and `is_global_folder` is true. No refusal; `restore_backup_pair` is untouched. `_on_restore_backup` passes `self._global_folders()`.
- CLAUDE.md (Import Result view, Pin, Project library lists) and the User Guide (importing page's Library tables section, generating page's Pin paragraph, restoring page step 1 and its added sentence) describe all of it, in names the user sees only.

## Task Commits

1. **Task 1: Install Part reports what it wrote, names a shadowed global library, remembers the project; write-path invariant** - `af6fa82` (feat)
2. **Task 2: Pin speaks of the project; Restore Backup note in KiCad's global folder** - `75c9d49` (feat)
3. **Task 3: CLAUDE.md and the User Guide** - `c915373` (docs)

**Plan metadata:** the docs commit that follows this SUMMARY (SUMMARY, STATE, ROADMAP, REQUIREMENTS).

## Files Created/Modified

- `kicad_lib_manager/table_generator.py` - `AddResult`, `add_project_entries`; `add_library_entries` wrapper
- `kicad_lib_manager/main_window.py` - Install Part through `add_project_entries`, `_after_install_write`, the reworded Pin refusal, `global_folders=` for Restore Backup
- `kicad_lib_manager/widgets/backup_dialog.py` - `GLOBAL_FOLDER_NOTE`, `global_folders`, the muted note
- `kicad_lib_manager/widgets/help_dialog.py`, `CLAUDE.md` - the docs
- `tests/test_table_add_entries.py`, `tests/test_main_window_import.py`, `tests/test_main_window_project.py`, `tests/test_main_window_chooser.py`, `tests/test_backup_dialog.py`, `tests/test_help_dialog.py` - the new tests

## Decisions Made

- The shadowing line is judged only on the libraries this install added or repointed; an install that changes nothing adds no line and leaves the recent list as it is.
- `_ticks_for` is not set after an install write (Generate sets it because it writes the whole tick set): the project's lists now hold the new library, so confirming the same project later reads accurate ticks.
- The Pin condition stays `_dest_path() is None` (orchestrator decision 5, Pin depends on the box); only the sentence changed.

## Deviations from Plan

None - plan executed exactly as written.

Process notes, not plan deviations: three tests of the plan's Task 1 (the invariant test, the tracer's recent-list assertion and the "nothing changed" test) already passed before the code change, because they lock behavior 18-02 and 18-05 had already delivered (the check and the recent list); the RED evidence of the task is the failing `add_project_entries` tests and the two shadowing tests. Test files that are CRLF were extended by appending the new tests with a small script that keeps CRLF, and every existing line was edited with the Edit tool.

## Issues Encountered

None. A first attempt to append test code with escaped newlines produced a syntax error in `tests/test_table_add_entries.py`; the file was restored with `git checkout --` and the tests were appended again before any commit.

## User Setup Required

None - no external service configuration required.

## Known Stubs

None.

## Threat Flags

None. T-18-20 and T-18-21 are held by the 18-02 check and proven for all three write entry points by the invariant test; T-18-22 (Restore Backup in the global folder) is accepted as planned and the dialog says which folder it is.

## Verification

- Quick gate (`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`): 6062 passed, 4 skipped (symlink privilege on this machine, and the real-KiCad-config corpus test), 43 corpus tests deselected, 104 s.
- Task verify commands: Task 1 (`test_table_add_entries`, `test_main_window_project`, `test_main_window_import`) 143 passed before the extra import tests, 157 with them; Task 2 103 passed; Task 3 119 passed plus a clean prepublish scan of CLAUDE.md and help_dialog.py.
- Acceptance criteria of all three tasks re-run: `def add_project_entries` 1, `add_project_entries(` in main_window 2, `shadowed_names(` in main_window 2, `def test_every_write_goes_through_the_project_check` 1, old Pin text 0, `GLOBAL_FOLDER_NOTE` in backup_dialog 2, `def test_global_folder_note` 1, the two old help sentences 0, CRLF kept in the CRLF files.
- Pre-publish scan clean before every commit.

## Next Phase Readiness

18-07 and 18-08 can rely on every table write of the app going through the shared project check (one invariant test) and on Install Part, Pin and Restore Backup speaking of the project.

## Self-Check: PASSED

- Commits `af6fa82`, `75c9d49`, `c915373` are ancestors of HEAD.
- The files listed under key-files exist.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-01*
