---
phase: quick-261129-kvy
plan: 01
subsystem: table_generator
tags: [lib-tables, generate-tables, catalog, wurth]
requires: []
provides:
  - "Generate Tables keeps flags, extra fields, options and the kept description of every managed entry it rewrites, also after the library moved to a new folder"
  - "table.moved info line; capped_names helper in table_generator"
affects: [kicad_lib_manager/table_generator.py, kicad_lib_manager/main_window.py]
key-files:
  modified:
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/main_window.py
    - tests/test_table_merge.py
    - tests/test_write_tables.py
    - tests/test_main_window.py
decisions:
  - "Two-pass match in _merge_table: path first, then nickname for a move; an old entry is used at most once and a path match always wins"
  - "Only whole parsed child nodes are copied as carried fields, never text between nodes"
status: complete
commits: 1
plan_head_before: 369fbc3
plan_head_after: d44af1b1c3bf3d718d2638b9716a4d8289a67dea
actuals:
  tokens: 14000
  tasks: 2
  commits: 1
---

# Phase quick-261129-kvy Plan 01: Generate Tables keeps the settings of rewritten entries Summary

`_merge_table` now matches an old managed entry to its library by path, then by nickname for a moved library, and carries over its `(disabled)`/`(hidden)`/unknown fields, options and non-blank description verbatim. A move is logged as `Moved N entries of <table> to their new folder: ...` (info, 5 names then `and N more`) instead of `Removed from ... (deselected)`.

## What changed

- `table_generator.py`: `_entry_text` takes `options` and `carried`; `_carried_fields` copies the source text of whole child nodes (flags and extras) in order; `MergeResult.moved`; pass 1 by path and pass 2 by nickname with a no-double-use rule; the "regenerated without its settings" warning (`table.managed_flags_dropped`) is gone because nothing is dropped; `write_tables` adds the `table.moved` Issue before `table.removed`.
- `capped_names` moved from `main_window.py` (`_capped_names`) to `table_generator.py` as a public function; the two call sites in `_select_catalog_source` use it.
- External entries, stale-entry reporting, the duplicate-nickname refusal and the external-clash rule are untouched.

## Tests

- `tests/test_table_merge.py`: same-path flags kept (CRLF), all-flags fixture with no issues, moved entry keeps settings (parsed back), move with the old path gone from the scan, verbatim carried fields in LF and CRLF, two-line entry, no double use (path match wins; leftover removed or stale), external entry blocks a move, deselected library with no namesake is removed not moved. The old `..._warn_naming_them` test became `test_regenerated_managed_entries_keep_their_flags_and_extra_fields`.
- `tests/test_write_tables.py`: the `table.moved` line (exact text, no `table.removed`/`table.stale_managed`, backup made) and the capped line for 7 entries.
- `tests/test_main_window.py`: Generate Tables logs the moved line at info level (not warning), no `Removed from`, and `(disabled)` stays on disk.
- Task 2's rule tests were written together with Task 1's (the merge implementation satisfied them on the first run), so both tasks went in one commit.

Quick suite (Git Bash, repo root): `5353 passed, 3 skipped, 4 warnings in 76.50s` (43 corpus tests deselected; the 3 skips are two symlink privilege skips and the real-KiCad-config test).

## Docs

grep for disabled/hidden/dropped/deselected/Removed from in `kicad_lib_manager/widgets/help_dialog.py` and `CLAUDE.md` found nothing that describes dropped flags or a move reported as removed (only unrelated uses), so both are unchanged.

## Deviations from Plan

None - plan executed as written. (One commit instead of one per task, because the Task 2 tests live in the same files as Task 1's and passed against the Task 1 implementation unchanged.)

## STATE.md blocker

The first half of the STATE.md blocker "Before 17-20 (owner): ... Generate Tables drops those flags ..." is resolved by this task. The REFLECTION.md half is not.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- kicad_lib_manager/table_generator.py, main_window.py, the three test files: modified and committed.
- Commit d44af1b exists on HEAD.
