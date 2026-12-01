---
phase: 18-project-local-table-model
plan: 03
subsystem: table-generation
tags: [kicad-project, lib-table, generate-report, shadowing, split-pair, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.check_write, write_project_tables, library_counts, capped_names, kicad_global_folders (plans 18-01, 18-02)
provides:
  - Removed-row log lines by reason (unticked, left the collection), the numbered backup made first
  - MergeResult.gone, WriteResult unticked and gone names, write_project_tables(name=...)
  - kicad_project.global_nicknames, shadowed_names, shadow_issue, split_footprints, split_issue
  - The Generate report order (per-file, removed, split, success, shadowing) and the migration Result view's outcome line
  - User Guide section Project library lists (first section of Generating Tables) and the CLAUDE.md report bullet
affects: [18-04, 18-05, 18-06, 18-07, 18-08]

actuals:
  tokens: 16100
  tasks: 3
  commits: 3
plan_head_before: ad08475f5a33963e3af7c367752c0197153d4219
plan_head_after: c72529206183e222a4370bd2c3e047fe07814102
commits: 3

tech-stack:
  added: []
  patterns:
    - "The merge keeps its per-entry stale Issue; write_project_tables replaces the per-entry lines by one line per reason and kind"
    - "Advice checks that read KiCad's global lists never raise and never block: an unreadable list counts as empty"

key-files:
  created: []
  modified:
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_write_tables.py
    - tests/test_table_merge.py
    - tests/test_kicad_project.py
    - tests/test_main_window_project.py
    - tests/test_main_window_migration.py
    - tests/test_help_dialog.py

key-decisions:
  - "A managed row whose tail is the rel_path of a selected library is never reported as removed, even when an external row of the same nickname blocked it: the table.external_clash warning tells that case alone"
  - "The relink note of the migration keys on the writer's table.removed_gone Issue, not on the per-entry stale Issue, so the note and the new line come from one source"
  - "global_nicknames catches (OSError, ValueError, RecursionError) rather than a bare Exception: kicad_files.load already turns parse failures into an Issue"

patterns-established:
  - "The Result view's status text is built by _generate_outcome(issues) from codes only: first error, first refusal (warning), generate.written or generate.unchanged, then split and shadowing sentences appended after a space and raised to warning"

requirements-completed: [TBL-05, TBL-07, TBL-06]

coverage:
  - id: D1
    description: "At Generate a managed row of an unticked or gone library leaves the project's list after the numbered backup and the log names it by reason, per kind, with singular and capped forms"
    requirement: TBL-05
    verification:
      - kind: unit
        ref: "tests/test_write_tables.py#test_removed_rows_are_named_by_reason_after_the_per_file_lines"
        status: pass
      - kind: unit
        ref: "tests/test_write_tables.py#test_gone_lines_pluralise_and_cap_their_names"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_names_removed_libraries"
        status: pass
    human_judgment: false
  - id: D2
    description: "Only managed rows are removed: ${KIPRJMOD} rows, PCM_ rows and a user row named like a removed library stay byte for byte and in order; a selected library blocked by an external row is not reported as removed; a table that could not be written reports no removal"
    requirement: TBL-05
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_names_removed_libraries"
        status: pass
      - kind: unit
        ref: "tests/test_table_merge.py#test_a_selected_library_blocked_by_an_external_row_is_not_reported_as_removed"
        status: pass
      - kind: unit
        ref: "tests/test_write_tables.py#test_a_table_that_could_not_be_written_reports_no_removal"
        status: pass
    human_judgment: false
  - id: D3
    description: "With nothing ticked Generate refuses with No libraries selected. and changes no list and makes no backup"
    requirement: TBL-05
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_nothing_ticked_changes_nothing"
        status: pass
    human_judgment: false
  - id: D4
    description: "One amber shadowing line after the success line names the written libraries KiCad's global lists also hold (every version folder, enabled or disabled, PCM_ rows included, exact compare, once per name), silent when nothing clashes, never blocking"
    requirement: TBL-07
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_shadowed_names_counts_enabled_disabled_and_pcm_rows_of_the_global_lists"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_shadowed_names_reads_every_version_folder_once"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_shadowed_names_skips_a_list_it_cannot_read_and_never_raises"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_shadow_issue_wording"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_shadowing_never_blocks"
        status: pass
    human_judgment: false
  - id: D5
    description: "After Generate a footprint library listed while every symbol library of its source that links to it is unticked gives one amber split line (assumption A5)"
    requirement: TBL-05
    verification:
      - kind: unit
        ref: "tests/test_kicad_project.py#test_split_footprints_returns_listed_footprint_libraries_whose_symbols_are_all_absent"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_project.py#test_split_issue_wording"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_log_order"
        status: pass
    human_judgment: false
  - id: D6
    description: "The Generate report runs in the fixed order per-file lines, removed lines, split warning, success line, shadowing line, then the checkout and path-variable steps; no row is written for a KiCad add-on"
    requirement: TBL-07
    verification:
      - kind: integration
        ref: "tests/test_main_window_project.py#test_generate_log_order"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_project.py#test_kicad_addons_are_not_written"
        status: pass
    human_judgment: false
  - id: D7
    description: "The migration Result view's status shows the project success or up-to-date line, a refusal in its severity, the split or shadowing sentence appended as a warning, and the relink note follows the removed-gone line"
    requirement: TBL-07
    verification:
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_shadowing_line_is_appended_to_the_result_views_status"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_open_project_is_reported_in_the_result_view_in_its_severity"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_migration.py#test_generate_after_migration_keeps_atomic_libraries"
        status: pass
    human_judgment: false
  - id: D8
    description: "The User Guide page Generating Tables opens with the section Project library lists (why per project, what Generate does, old global rows and shadowing, KiCad's add-ons stay global); CLAUDE.md records the report"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_generating_page_explains_project_lists"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_user_guide_names_only_what_the_user_sees"
        status: pass
    human_judgment: false
  - id: D9
    description: "Whether the new guide section reads clearly in plain words to the owner"
    requirement: TBL-06
    verification: []
    human_judgment: true
    rationale: "Plain-language quality of prose is a judgement; the owner check of plan 18-08 covers it"

duration: 13min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 03: Generate Report, Shadowing and the Project Library Lists Guide Summary

**Generate now names every library that left a project's lists and why (unticked or gone from the collection, backup first), warns about a footprint library left without its symbol library and about written libraries KiCad's global lists also hold, shows the same outcome in the migration Result view, and the User Guide opens its Generating Tables page with a Project library lists section.**

## Performance

- **Duration:** about 13 min (plus the 97 s quick gate)
- **Started:** 2026-12-01T16:48Z (approximate)
- **Completed:** 2026-12-01T17:02Z
- **Tasks:** 3 (a tracer and two auto tasks)
- **Files modified:** 11

## Accomplishments

- The merge reports `gone` (managed rows whose library is not in the scan) beside `removed` (scanned but unticked); `write_project_tables(name=...)` replaces the old deselected line and the per-entry stale lines by one line per reason and kind, only for a table that was written.
- `kicad_project` gained the shadowing and split helpers; the Generate report runs in the fixed order and the migration Result view reuses the same Issues through `_generate_outcome(issues)`.
- The User Guide section and the CLAUDE.md bullet say what the report means.

## The sentences as coded

Removed (table_generator, after the per-file lines; symbols before footprints, unticked before gone; names `capped_names(..., 5)` in file order):

- INFO `table.removed_unticked`: `Removed {n} symbol libraries from the library lists of {Name} because they are not ticked: {names}.` and `Removed 1 footprint library from the library lists of {Name} because it is not ticked: {name}.`
- WARNING `table.removed_gone`: `Removed {n} symbol libraries from the library lists of {Name} because they are no longer in your collection: {names}. Parts from them stop loading in this project.` and `Removed 1 footprint library from the library lists of {Name} because it is no longer in your collection: {name}. Parts from it stop loading in this project.`

Split (WARNING `generate.split_pair`, after the writer's issues, before the success line):

- `{n} footprint libraries are listed in {Name} without a symbol library that uses them: {names}. Symbol and footprint libraries belong on or off together.`
- `1 footprint library is listed in {Name} without a symbol library that uses it: {name}. Symbol and footprint libraries belong on or off together.`

Shadowing (WARNING `generate.shadowed`, after the success line):

- `KiCad's global lists also hold {n} of these libraries; this project uses its own rows: {names}.`
- `KiCad's global lists also hold 1 of these libraries; this project uses its own row: {name}.`

Outcome line of the migration Result view (`_generate_outcome(issues)`): the first ERROR Issue text (error); else the first of `generate.no_destination`, `generate.nothing_selected`, `generate.project_open`, `generate.project_open_unknown` (warning); else `generate.written` (success) or `generate.unchanged` (info), fallback `Library tables checked` (info); then the `generate.split_pair` and `generate.shadowed` texts appended after a space, which raise success or info to warning. Relink note: `The old library names were removed from the library lists; KiCad projects that used them need the relink steps in MIGRATION-ATOMIC.md`, keyed on `table.removed_gone`.

## The A5 split rule as implemented

`split_footprints(result, sym_paths, fp_paths)`: for every footprint library of the scan whose rel_path is in `fp_paths`, take the symbol libraries of the same `source` whose `footprint_refs` name its nickname; the footprint library is a split when that set is not empty and none of those symbol libraries has its rel_path in `sym_paths`. A footprint library no symbol library links to is never a split. The result is each nickname once, sorted without regard to letter case. Generate passes the rel_paths of the ticked symbol and footprint libraries.

## Test per edge truth

| Truth | Test |
|-------|------|
| Removed lines by reason, singular, plural, capped, order | `tests/test_write_tables.py#test_removed_rows_are_named_by_reason_after_the_per_file_lines`, `#test_gone_lines_pluralise_and_cap_their_names`, `#test_deselecting_a_library_is_reported_once_as_removed` |
| `MergeResult.gone`, blocked selected library not removed | `tests/test_table_merge.py#test_gone_lists_managed_entries_whose_library_is_not_in_the_scan`, `#test_a_selected_library_blocked_by_an_external_row_is_not_reported_as_removed` |
| Unmanaged rows byte for byte and in order, backup first, log order | `tests/test_main_window_project.py#test_generate_names_removed_libraries` |
| Nothing ticked changes nothing | `tests/test_main_window_project.py#test_nothing_ticked_changes_nothing` |
| A table that was not written reports no removal | `tests/test_write_tables.py#test_a_table_that_could_not_be_written_reports_no_removal` |
| Global clash: enabled, disabled, PCM_, exact compare, by kind, every version once | `tests/test_kicad_project.py#test_shadowed_names_*` (four tests) |
| Unreadable global lists never block | `tests/test_kicad_project.py#test_shadowed_names_skips_a_list_it_cannot_read_and_never_raises`, `tests/test_main_window_project.py#test_shadowing_never_blocks` |
| Silent when nothing clashes | `tests/test_main_window_project.py#test_no_shadowing_line_when_nothing_clashes` |
| Report order | `tests/test_main_window_project.py#test_generate_log_order` |
| Wording singular, plural, cap | `tests/test_kicad_project.py#test_shadow_issue_wording`, `#test_split_issue_wording` |
| Split rule | `tests/test_kicad_project.py#test_split_footprints_*` |
| No row for a KiCad add-on | `tests/test_main_window_project.py#test_kicad_addons_are_not_written` |
| Migration status and relink note | `tests/test_main_window_migration.py` (four tests named in D7 and the updated Result view tests) |
| Guide section | `tests/test_help_dialog.py#test_generating_page_explains_project_lists` |

## Task Commits

1. **Task 1 (tracer): removed rows named by reason** - `6bb0ee7` (feat)
2. **Task 2: shadowing line, split warning, outcome line** - `47e8e26` (feat)
3. **Task 3: User Guide section and CLAUDE.md** - `c725292` (docs)

The tracer verify (`tests/test_write_tables.py`, `tests/test_table_merge.py`, `tests/test_main_window_project.py`, `tests/test_main_window_migration.py`, 114 passed with `tests/test_table_add_entries.py`) was re-run green before expansion.

## Decisions Made

- A selected library blocked by an external row is excluded from `removed` (the plan's rule); its managed row is still replaced by the merge, and `table.external_clash` is the one line that tells it.
- `global_nicknames` catches `OSError`, `ValueError` and `RecursionError` only; `kicad_files.load` already returns an Issue for a missing, empty or unparseable list, so no broad `except Exception` is needed.

## Deviations from Plan

None - plan executed exactly as written.

Notes (not deviations): `tests/test_help_dialog.py#test_help_outline_numbers_follow_the_menu_order` counts the h3 sections of the other pages as a fixed number; the new section raised it from 25 to 26. The existing Result view tests that read `Library tables written to {folder}` now read `Wrote the library lists of proj: 2 symbol and 1 footprint library.` as the plan and the UI-SPEC require. The `Co-Authored-By` trailer is `Claude Opus 5.5` as the dispatch instructs.

## Issues Encountered

None. Quick gate: 6023 passed, 4 skipped (about 97 s); the skips are the three symlink tests (no privilege) and the real-config roundtrip.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: T-18-08 (only managed rows removed) is covered by `test_generate_names_removed_libraries`, T-18-09 (backup first, every removed library named) by the same test and `test_removed_rows_are_named_by_reason_after_the_per_file_lines`, T-18-10 (an unreadable global list never blocks) by `test_shadowing_never_blocks`, T-18-11 (exact compare) by `test_shadowed_names_compare_exactly_and_by_kind`.

## Next Phase Readiness

- The Generate report is complete for TBL-05 and TBL-07; 18-04 adds the Browse box and the tick read-back (the split warning after a read-back reuses `split_footprints` and `split_issue`), 18-06 adds the shadowing line at Install Part (reuses `shadowed_names` and `shadow_issue`).
- Requirements: only TBL-05 was marked complete in REQUIREMENTS.md (the shared-ID gate holds TBL-07 for 18-06 and 18-08, and TBL-06 for 18-05 and 18-08, which declare them too).
- The User Guide sections 2 (Picking a project), 5 (Moving an old project over) and the read-back sentence still come with 18-04 and 18-05; the step 2 text of the page still says Destination until 18-04.

## Self-Check: PASSED

- Commits `6bb0ee7`, `47e8e26` and `c725292` are ancestors of HEAD.
- Every created or modified file exists; every acceptance criterion of the three tasks was re-run and passes (greps, CRLF check, automated commands, prepublish scan clean before each commit).
- Quick gate green: 6023 passed, 4 skipped.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-01*
