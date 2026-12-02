---
phase: 18-project-local-table-model
plan: 18
subsystem: install-part-tables
tags: [install-part, dry-run, project-check, dialogs, notify, dead-code, gap-closure, a4, wr-04, in-02, tbl-03, tbl-06, tbl-07]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: MainWindow._notify, _dialog_parent, notify.level_for and the dialogs recorder (18-13 to 18-17)
provides:
  - add_project_entries(..., dry_run=True): names the rows a write would add or repoint and writes, backs up and creates nothing
  - MainWindow._install_tables: the table step of Install Part; the shared project check runs only before a write that adds or repoints a row
  - One Install Part dialog per install over the import window (the main window once the import window is closed)
  - table_generator without the two production-dead wrappers; tests/tablefixtures.py shorthands over the project writers
affects: []

actuals:
  tokens: 31000
  tasks: 3
  commits: 4
plan_head_before: 304e8703088f5a8693c60b3d87c698e0cd3b07be
plan_head_after: d1f47ca72d9e1329fd8cc6cc7cd97c041416a66a
commits: 4

tech-stack:
  added: []
  patterns:
    - "A table writer's dry run returns the outcome of each entry right before any template write, backup or file write; the success lines are not appended, the warnings, read issues, already_listed and not_listed are"
    - "A step that must show one dialog returns (refusal or ERROR Issues, done-with-warning sentences) and its caller makes the single _notify call; the path-variable offer waits for the dialog"

key-files:
  created:
    - tests/tablefixtures.py
  modified:
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/importer/applier.py
    - tests/test_table_add_entries.py
    - tests/test_write_tables.py
    - tests/test_table_descriptions.py
    - tests/test_main_window_root.py
    - tests/test_main_window_import.py
    - tests/test_main_window_project.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "An install into an existing library with no project in the box (empty, missing folder, KiCad's global folder, no .kicad_pro, several) refuses nothing, writes nothing and gives no Generate hint: there are no lists to read, so nothing is known about the library"
  - "The path-variable offer (_sync_path_vars) moved out of the table step: _install_tables sets _PostInstall.sync_path_vars and _finish_post_install offers it after the Install Part dialog, so the question never opens over a half-shown dialog"
  - "Name-clash texts (table.path_clash, table.external_clash) are done-with-warning sentences; only the check's refusal and ERROR Issues set the dialog's level"

requirements-completed: [TBL-03, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "add_project_entries(dry_run=True) names the rows a real call would add or repoint, appends no success or backup line and leaves bytes, modification times and the file list unchanged, including for a missing table file"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_table_add_entries.py#test_dry_run_writes_nothing_and_names_the_rows"
        status: pass
    human_judgment: false
  - id: D2
    description: "An install into a library the project's lists already hold runs no project check while the project is open in KiCad: no refusal, the row keeps Not needed: existing libraries, no dialog, lists unchanged"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_install_into_a_listed_library_needs_no_project_check"
        status: pass
    human_judgment: false
  - id: D3
    description: "With the project open in KiCad and the library missing from its lists, the Generate hint is kept (row, log and one done-with-a-warning Install Part dialog) instead of a refusal"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_install_keeps_the_generate_hint_with_the_project_open"
        status: pass
    human_judgment: false
  - id: D4
    description: "A stale row that must be repointed runs the shared project check: with the project open the row and one Install Part warning dialog show the refusal and the lists stay byte-identical"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_install_repoint_runs_the_project_check"
        status: pass
    human_judgment: false
  - id: D5
    description: "An install into an existing library with no usable project in the box refuses nothing and writes nothing, for an empty box, a missing folder, KiCad's global folder, a folder with no project and a folder with several"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_install_into_an_existing_library_without_a_project_refuses_nothing"
        status: pass
    human_judgment: false
  - id: D6
    description: "A new library still runs the check before its rows are added, and the refusal also shows as one Install Part dialog at its level over the import window"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_main_window_import.py#test_install_refusals_fill_the_row"
        status: pass
    human_judgment: false
  - id: D7
    description: "Install Part shows one Install Part dialog per install: over the import window, or the main window once it is closed; the shadowing line and the wrong-checkout warning are lines of one done-with-a-warning call, and a refusal plus the wrong-checkout warning are one warning call"
    requirement: "TBL-07"
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_install_dialog_over_the_import_window"
        status: pass
    human_judgment: false
  - id: D8
    description: "table_generator no longer holds the whole-table and one-library wrappers; no production module calls them; their tests run through tests/tablefixtures.py"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "tests/test_write_tables.py, tests/test_table_add_entries.py, tests/test_table_descriptions.py, tests/test_main_window_root.py, tests/test_layering.py"
        status: pass
    human_judgment: false
  - id: D9
    description: "CLAUDE.md and the User Guide say an install into a listed library writes nothing and needs no project, that a row to add or repoint needs one, and that the table step has its own message box"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_importing_page_says_when_install_needs_a_project"
        status: pass
    human_judgment: false

duration: 13min
completed: 2026-12-02
---

# Phase 18 Plan 18: Install Part checks the project only when it writes a row, and its table step shows one dialog Summary

Install Part now looks at the project's lists with a write-free dry run and runs the shared project check only when a row must be added or repointed, so the owner keeps the "press Generate Tables" hint while the project is open in KiCad (WR-04); the table step shows one `Install Part` dialog over the import window, completing the dialog rule (A4); and the two production-dead table wrappers are gone (IN-02).

## What was built

### The order of the Install Part table step as coded (`MainWindow._install_tables`)

1. A new library (`pending.new_library`): `kicad_project.check_write` first (a refusal: logged, shown in the Library tables row, returned), then `add_project_entries` (adding), the Library tables row, `_after_install_write` (remembers the project, logs and returns the shadowing Issue) and the path-variable offer flag.
2. An existing library: `kicad_project.resolve(box text)`. A state that is not a project returns with nothing written and no refusal; the row keeps `Not needed: existing libraries`.
3. A project: `add_project_entries(state.folder, add_missing=False, dry_run=True)`. When the dry run names a row to repoint (`sym_written` or `fp_written`) the shared check runs (a refusal: logged, shown in the row, returned) and then the real `add_project_entries(add_missing=False)` writes; otherwise the dry run's own issues are used.
4. In every existing-library case the `table.not_listed` to `import.not_in_tables` hint and the `generate_hint` row follow as before.

`_finish_post_install` then makes the one dialog call: refusal or ERROR Issues give `Install Part` at `notify.level_for` of them with the done-with-warning sentences after their texts; without those, the sentences alone give a done-with-a-warning dialog. The sentences, in order: the shadowing line, the `table.path_clash` and `table.external_clash` texts, the Generate hint and `pending.checkout_text` (new `_PostInstall` field set in `_on_import_installed`). The path-variable offer comes after the dialog (new `_PostInstall.sync_path_vars`, set by the step), so the question never opens over a half-shown box. The row and the log keep every line they had.

### The dry-run contract (`table_generator.add_project_entries(..., dry_run=False)`)

- `_add_entry(..., dry_run=True)` returns the outcome a real call would give (`added`, `updated`, `listed`, `skipped`, `missing`) right before any template write, backup or file write; the clash warnings and read issues it finds are still appended.
- `add_project_entries` fills `sym_written` / `fp_written` with the rows that would be added or repointed and appends no success line (`table.entries_added`, `table.entry_added`, `table.entry_updated`); `table.already_listed` and `table.not_listed` stay.
- It creates, backs up and writes nothing, also for a missing table file; `test_dry_run_writes_nothing_and_names_the_rows` compares bytes, modification times and the file list.

### Dead code removed (IN-02)

`write_tables` and `add_library_entries` are deleted from `table_generator.py`. Proof that no production module calls them:

```
$ grep -rn -E "\bwrite_tables\(|add_library_entries\(" kicad_lib_manager --include=*.py
(no output)
```

`importer/applier.py` names `table_generator.write_project_tables` as the seam. `tests/tablefixtures.py` holds `write_tables_issues` and `add_entries_issues`; the four test modules that called the wrappers use them with no assertion changed.

### The dialog lines of an install

| Case | Title | Lines | Level | done |
|------|-------|-------|-------|------|
| New library, no project, folder that is no project, project open | Install Part | the check's sentence (+ wrong-checkout text) | warning or error by the refusal | no |
| Repoint refused with the project open | Install Part | the open-project sentence | warning | no |
| A table that cannot be read or written | Install Part | the ERROR text(s) | error | no |
| Shadowing line, a name clash, the Generate hint, the wrong-checkout warning | Install Part | those sentences, in that order | warning | yes |
| Listed library, or no project for an existing library, or a plain success | none | | | |

### Docs

CLAUDE.md names `write_project_tables` and `add_project_entries` as the guarded writers, says Install Part runs the shared check only for a row to add or repoint (found by a dry run), and lists the `Install Part` table-step dialog in the Dialogs bullet. The User Guide's importing page says an install into a library the lists hold writes nothing and needs no project, and that the Library tables step has its own message box.

## Task Commits

1. Task 1 RED: `520a6a2` test(18-18): Install Part checks the project only when it repoints a row and shows one Install Part dialog (failing)
2. Task 1 GREEN: `bbb2e3a` feat(18-18): Install Part checks the project only when it repoints a row and shows one Install Part dialog
3. Task 2: `3350506` refactor(18-18): remove the dead whole-table and one-library table wrappers (IN-02)
4. Task 3: `d1f47ca` docs(18-18): CLAUDE.md and the User Guide say Install Part checks the project only when it writes a row

Tracer gate: the tracer's `<verify>` (the three test modules, 179 passed) and the other main-window modules (353 passed) were run end to end before the expansion tasks; passed, expansion continued.

## TDD notes

RED evidence: the dry-run test failed with `TypeError: add_project_entries() got an unexpected keyword argument 'dry_run'` (the planned missing interface); the main-window tests failed on their assertions (the project-open refusal text in the log and row where the hint belongs, no `Install Part` dialog recorded, the existing-library refusal where none belongs). Semantic assessment: each target test executed and failed for the planned reason, none for an import, fixture or syntax fault.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Existing tests asserted the refusal the plan removes**
- **Found during:** Task 1 (RED)
- **Issue:** `test_install_refusals_fill_the_row` and `test_tables_blank_destination_writes_nothing` were parametrized over an existing library and expected the project refusal; WR-04 says an existing library refuses nothing unless a row must be repointed.
- **Fix:** both tests keep the new-library case; the existing-library cases moved to the new tests (`test_install_into_an_existing_library_without_a_project_refuses_nothing` for the non-project states, the project-open tests for the lock).
- **Files modified:** tests/test_main_window_import.py
- **Commit:** 520a6a2

**2. [Rule 3 - Blocking] tests/test_table_descriptions.py also called the one-library wrapper**
- **Found during:** Task 2
- **Issue:** the plan names only `tg.write_tables(` for that module; two tests also call `tg.add_library_entries(`, which failed once the wrapper was gone.
- **Fix:** they use `add_entries_issues` from tablefixtures.
- **Files modified:** tests/test_table_descriptions.py
- **Commit:** 3350506

**3. [Plan note] The path-variable offer moved after the dialog**
- The plan keeps the offer inside the step; it now follows the dialog through `_PostInstall.sync_path_vars`, so a real box and the question never nest. The offer's conditions are unchanged.

**Total deviations:** 2 auto-fixed (1 test expectation, 1 missed call site), 1 plan note. **Impact:** none on the plan's behaviour.

## Verification

- Task commands: tracer modules 179 passed; the other main-window modules and test_layering 353 passed; writers and layering 235 passed; help dialog and docs split 124 passed.
- Quick gate (`pytest -x -q`): 6162 passed, 4 skipped (symlink privilege and real-config skips); green.
- Acceptance greps: `dry_run` 10 lines in table_generator.py, `def _install_tables` 1, `dry_run=True` 1 in main_window.py, `"Install Part"` 2, `notify.show_outcome(` still 1, the four install test names 4, `def write_tables`/`def add_library_entries` 0, `add_library_entries` in CLAUDE.md 0, `writes nothing and needs no project` 1 in help_dialog.py.
- Line endings kept: every CRLF file has equal CR and line counts; tests/tablefixtures.py is LF.
- `prepublish_scan` clean before every commit.

## Known Stubs

None.

## Threat Flags

None. T-18-49 is mitigated (the dry run returns before any template write, backup or write; a row to repoint runs `check_write` before the real call; both tests compare bytes). T-18-50 is mitigated (the grep for the wrappers in `kicad_lib_manager` is empty and `write_project_tables` and `add_project_entries` keep their `table.global_folder` guard).

## Self-Check: PASSED

tests/tablefixtures.py and the SUMMARY exist; commits 520a6a2, bbb2e3a, 3350506 and d1f47ca are ancestors of HEAD.
