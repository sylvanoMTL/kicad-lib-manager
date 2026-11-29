---
phase: quick-261129-kvy
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/main_window.py
  - tests/test_table_merge.py
  - tests/test_write_tables.py
  - tests/test_main_window.py
autonomous: true
requirements: [CAT-12]

estimate:
  tokens: 100000
  raw_tokens: 100000
  tasks: 2
  confidence: low

must_haves:
  truths:
    - "A managed entry that KiCad marks (disabled) keeps (disabled) after Generate Tables when its library is still at the same path"
    - "A managed entry whose library moved to a new folder under the same nickname is written at the new path with its options, its non-blank description (D-20) and every flag and extra field, in KiCad's layout after descr"
    - "A moved entry is not listed as removed and gives no stale warning; the log shows one info line 'Moved N entries of <table> to their new folder: <names>' with at most 5 names, then 'and N more'"
    - "Generate Tables no longer warns that a regenerated entry lost its settings, because nothing is dropped"
    - "An old entry is never used twice: a match by path wins, and a leftover entry under the same nickname is removed or reported stale exactly as before"
    - "External entries, stale-entry removal, the duplicate-nickname refusal and the external-clash rule behave as before; a deselected library with no selected library of the same name is still removed"
  artifacts:
    - path: kicad_lib_manager/table_generator.py
      provides: "_merge_table matching by path then by nickname, carried-over settings, MergeResult.moved, capped_names, the table.moved line in write_tables"
      contains: "table.moved"
    - path: tests/test_table_merge.py
      provides: "merge tests: same-path flags kept, moved entry kept, verbatim extras, no double use, rules unchanged"
    - path: tests/test_write_tables.py
      provides: "write_tables tests: table.moved line, capped names, no table.removed for a move"
    - path: tests/test_main_window.py
      provides: "Generate Tables logs the moved line at info level and keeps (disabled) on disk"
  key_links:
    - from: kicad_lib_manager/table_generator.py
      to: kicad_lib_manager/kicad_files.py
      via: "LibEntry.node children and value_nodes give the source text of every carried flag and extra field"
      pattern: "value_nodes"
    - from: kicad_lib_manager/main_window.py
      to: kicad_lib_manager/table_generator.py
      via: "_on_generate logs write_tables issues (table.moved at Severity.INFO) and imports capped_names"
      pattern: "capped_names"
---

<objective>
Generate Tables keeps the KiCad settings of every managed entry it rewrites, also when the library moved to a new
folder under the same nickname (owner decision 2026-11-29, before plan 17-20, the live Würth conversion: the real
KiCad 10.0 sym-lib-table marks all 246 managed Würth entries (disabled) and they must stay disabled).

Today `_merge_table` in kicad_lib_manager/table_generator.py matches an old managed entry to a generated library only
by its repo-relative path (`_tail`). A matched entry loses its flags and extra fields (with a warning) and its
options are reset to "". A library whose path moved (`WurthElektronik/KiCad-Library/...` ->
`ThirdParty/WurthElektronik/...` after the catalog Add) is not matched at all: the old entry lands in
`MergeResult.removed`, the log says "Removed from sym-lib-table (deselected): <240 names>", and a fresh entry is
written without (disabled), options or the kept description (D-20). See
.planning/phases/17-library-catalog/17-19-SUMMARY.md, findings 1 and 3.

Purpose: the live Würth conversion (17-20, CAT-12) must not turn on 246 libraries the owner turned off in KiCad,
and the log must not call a move a removal.
Output: the two-pass match and carry-over in table_generator.py, `MergeResult.moved`, the `table.moved` info line,
and tests in the existing table test modules and tests/test_main_window.py.
</objective>

<execution_context>
@.claude/gsd-core/workflows/execute-plan.md
@.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@CLAUDE.md
@kicad_lib_manager/table_generator.py
@tests/test_table_merge.py

Facts checked at HEAD 369fbc3 (the executor can rely on them without re-reading):

- kicad_lib_manager/kicad_files.py: `LibEntry` has `node`, `name`, `type`, `uri`, `options`, `descr`, `flags`
  (head strings only, no nodes), `extras` (nodes), `value_nodes` (dict head -> the value token node of the first
  usable `name`/`type`/`uri`/`options`/`descr` field). `_lib_entry` walks `lib.children[1:]`: a known field with a
  token value goes into value_nodes, a field with only a head is a flag, everything else (including a second known
  field or a known field without a token value) is an extra; a child with head None is skipped. Node offsets
  (`start`, `end`) index `existing.source.text`.
- `_merge_table` today: classify (managed / externals / unclassified), drop external clashes from `generated`,
  build the D-20 `kept` description dict by tail, build `block` from `generated`, then a report loop over `managed`
  (stale when the tail is not scanned, removed when scanned but not generated, else the dropped-settings warning
  when the entry had flags or extras), then edits: the block replaces the whole line of the first managed entry and
  every other managed entry is deleted.
- `write_tables` (not main_window) makes the "Removed from {filename} (deselected): ..." line as an INFO Issue with
  code `table.removed`; main_window `_on_generate` logs every Issue through `_log_issues` -> `LogPanel.log_issue`,
  whose colour comes from `Issue.severity` alone. No message-substring severity rule exists in main_window any
  more (the "contains removed -> warning" rule in .claude/CLAUDE.md is out of date), so the moved line is info
  because it is a `Severity.INFO` Issue. Keep its text free of the words "removed" and "Warning:" anyway.
- main_window.py has a module-level helper (defined above `_CatalogFollowup`, used twice in
  `_select_catalog_source` with `_CLASH_NAMES_SHOWN = 5`) that joins the first `limit` names and adds
  "and {n} more". table_generator cannot import main_window (lower module), so this plan moves that helper.
- tests/test_third_party_sources.py fails when any module under kicad_lib_manager/ other than catalog/curated.py,
  importer/verify.py and widgets/help_dialog.py contains the vendor folder name (any case). Tests may name it.
- The User Guide (kicad_lib_manager/widgets/help_dialog.py) and CLAUDE.md say nothing about dropped flags or a move
  being reported as removed (checked with grep for disabled, hidden, deselected, Removed from); the Würth carry-over
  paragraph ("Press Generate Tables so the tables point at the new folder") stays true. No doc change is needed.
- Baseline: tests/test_table_merge.py, tests/test_write_tables.py, tests/test_table_descriptions.py: 59 passed.
</context>

<tasks>

<task type="tracer" tdd="true">
  <name>Task 1: A moved managed entry keeps its KiCad settings, from the table merge to the main window log</name>
  <files>kicad_lib_manager/table_generator.py, kicad_lib_manager/main_window.py, tests/test_table_merge.py, tests/test_write_tables.py, tests/test_main_window.py</files>
  <behavior>
    - Merge, moved (tests/test_table_merge.py, new test `test_moved_entry_keeps_its_settings_at_the_new_path`): an LF sym table holding one managed entry `(lib (name "WE_LED")(type "KiCad")(uri "${KICAD_LIB_GITHUB}/WurthElektronik/KiCad-Library/Symbols/WE_LED.kicad_sym")(options "x=1")(descr "My LEDs")(disabled))`, libs = the old-path WE_LED deselected plus `SymbolLibrary("WE_LED", "ThirdParty/WurthElektronik/Symbols/WE_LED.kicad_sym", "WurthElektronik", selected=True)`. The content is exactly the version line plus `(lib (name "WE_LED")(type "KiCad")(uri "${KICAD_LIB_GITHUB}/ThirdParty/WurthElektronik/Symbols/WE_LED.kicad_sym")(options "x=1")(descr "My LEDs")(disabled))` on its own line; `result.moved == ["WE_LED"]`, `result.removed == []`, `result.issues == []`; parsing the content back with `kicad_files.parse_bytes` and `kicad_files.lib_table` gives one entry with `flags == ("disabled",)`, options "x=1", descr "My LEDs".
    - Merge, same path (update `test_flags_fixture_keeps_crlf_and_regenerates_managed_entries`): Disabled_Lib selected, the other two deselected; the content line is `_fp_entry('Disabled_Lib')[:-1] + "(disabled))"` with CRLF (the fixture's blank descr gives the computed one, D-20); removed is still `["Hidden_Lib", "Future_Lib"]`; `result.moved == []`.
    - Merge, nothing dropped (replace `test_regenerated_managed_entries_that_carried_flags_warn_naming_them` with `test_regenerated_managed_entries_keep_their_flags_and_extra_fields`): all three flags-fixture libraries selected; `result.issues == []`; the content holds `_fp_entry(n)[:-1]` followed by `(disabled))`, `(hidden))` and `(future_field "x"))` for Disabled_Lib, Hidden_Lib and Future_Lib.
    - write_tables (tests/test_write_tables.py, new `test_a_moved_entry_is_reported_as_moved_not_removed`): seed a sym-lib-table with the moved WE_LED entry above; `write_tables(tmp_path, [old deselected, new selected], [])` gives one `table.moved` Issue at `Severity.INFO` with text exactly `Moved 1 entry of sym-lib-table to its new folder: WE_LED`, no `table.removed` and no `table.stale_managed` Issue; the file on disk holds the new URI and `(disabled)` and a backup was made.
    - Main window (tests/test_main_window.py, new `test_generate_logs_a_moved_entry_as_moved_and_keeps_its_settings`, placed after `test_generate_splices_table_and_logs_issues` and built the same way with `make_window`, `settle`, `_log_text` and `COLORS`): after `_on_generate` the sym-lib-table on disk holds the new URI and `(disabled)` and not the old URI; the plain log holds `Moved 1 entry of sym-lib-table to its new folder: WE_LED` and no `Removed from sym-lib-table`; the HTML line holding the moved text contains `COLORS["info"]` and not `COLORS["warning"]`.
  </behavior>
  <action>
Write the tests above first and run them red, then implement in kicad_lib_manager/table_generator.py:

1. `_entry_text(name, uri, descr="", *, options="", carried="")`: same layout as today, with `(options {quote(options)})` and, after `(descr ...)` and before the closing paren of the lib, the `carried` text as it is (KiCad's layout, for example `...(options "")(descr "...")(disabled))`). Keep the two existing positional call sites (new-file template, `_add_entry` insert) unchanged; they get the defaults.

2. New private helper `_carried_fields(text, entry) -> str`: walk `entry.node.children[1:]`; skip a child whose `head` is None; skip a child that is one of the regenerated value fields, that is `child.head in entry.value_nodes` and `len(child.children) >= 2` and `child.children[1] is entry.value_nodes[child.head]`; join `text[child.start:child.end]` of every other child (every flag and every extra field) in source order with nothing between them. Only whole parsed child nodes are copied, never text between nodes.

3. `MergeResult`: add a `moved` slot and a keyword parameter `moved: list[str] | None = None` after `issues` (both existing positional constructions stay valid); store `moved or []`.

4. `_merge_table`, existing-table branch, after `generated` is built (external clashes already left out, so a nickname owned by an external entry is never matched, as today):
   - Pass 1, by path: map each generated `rel_path` to the first managed entry (source order) whose `_tail` equals it.
   - Pass 2, by nickname, for a move: for each managed entry in source order whose `_tail` is not a generated path, find the generated library with `entry.name` as nickname (nicknames in `generated` are unique, the duplicate refusal runs first); match it only when that library has no match yet from pass 1 or an earlier pass-2 entry, and append the nickname to `moved`. This is the no-double-use rule: a path match wins, and a leftover entry stays unmatched. The old path may still be scanned (the Würth carry-over case, old library deselected) or gone from the scan; both are moves.
   - Build `block` from `generated` as today, but for a library with a matched entry pass `options=entry.options or ""`, the description by the D-20 rule (the matched entry's descr when it is non-blank, else `library_description(...)`), and `carried=_carried_fields(text, entry)`. A library without a match is written exactly as today. Replace the old tail-keyed `kept` dict by this per-match lookup.
   - Report loop over `managed`: skip the entries matched in pass 2; for the rest keep the stale branch and the removed branch exactly as they are; delete the third branch (the warning that a regenerated entry lost its flags or extra fields), since nothing is dropped any more.
   - The edits (block in place of the first managed entry's line, every other managed entry deleted) stay as they are. Return the MergeResult with `moved=moved`.

5. Move the main window's name-capping helper (the module-level function defined above `_CatalogFollowup`) into table_generator.py as the public `capped_names(names: list[str], limit: int) -> str` with the same body and docstring; in kicad_lib_manager/main_window.py delete the old definition, add `capped_names` to the existing `from .table_generator import (...)` list and update its two call sites in `_select_catalog_source`. `_CLASH_NAMES_SHOWN` stays in main_window.

6. `write_tables`: add `_MOVED_NAMES_SHOWN = 5` next to the other module constants. After the `table.written` Issue and before the `table.removed` block, when `result.moved` is not empty append `Issue(Severity.INFO, "table.moved", text)` where text is `Moved 1 entry of {filename} to its new folder: {name}` for one entry and `Moved {n} entries of {filename} to their new folder: {capped_names(result.moved, _MOVED_NAMES_SHOWN)}` for more. Leave the `table.removed` line text and every other Issue as it is. main_window needs no extra logging code: `_on_generate` already logs these Issues through `_log_issues`, and the Severity sets the colour.

Do not put the vendor folder name in any comment or docstring of table_generator.py or main_window.py (tests/test_third_party_sources.py guard). Keep comments terse and about intent.
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_table_merge.py tests/test_write_tables.py tests/test_table_descriptions.py tests/test_table_add_entries.py tests/test_third_party_sources.py "tests/test_main_window.py::test_generate_logs_a_moved_entry_as_moved_and_keeps_its_settings" "tests/test_main_window.py::test_generate_splices_table_and_logs_issues" -q</automated>
    <automated>grep -rl --include=*.py managed_flags_dropped kicad_lib_manager tests | wc -l # [HEAD=2 EXPECT==0 @369fbc3]</automated>
    <automated>grep -v '^ *#' kicad_lib_manager/table_generator.py | grep -c '"table.moved"' # [HEAD=0 EXPECT>=1 @369fbc3]</automated>
    <automated>grep -c '^def capped_names' kicad_lib_manager/table_generator.py # [HEAD=0 EXPECT==1 @369fbc3]</automated>
    <automated>grep -c '^def .*capped' kicad_lib_manager/main_window.py # [HEAD=1 EXPECT==0 @369fbc3]</automated>
  </verify>
  <done>The five behaviours above pass; a moved (disabled) entry is written at its new path with options, kept description and (disabled), reported as one `table.moved` info line, not as removed; a same-path entry keeps its flags and extra fields with no warning; the capping helper lives in table_generator.py and main_window imports it.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Lock the matching rules: verbatim fields, no double use, unchanged external, stale and removal rules</name>
  <files>tests/test_table_merge.py, tests/test_write_tables.py, kicad_lib_manager/table_generator.py</files>
  <behavior>
    - Verbatim fields: a managed entry at a generated path with `(disabled)(hidden)(future_field "a b")(future_list (x "1") (y "2"))` after its descr keeps all four in that order, byte for byte, after the regenerated descr; the same in a CRLF table keeps CRLF line ends and gives no bare LF.
    - Two-line entry: a managed entry written over two lines with a flag on the second line (like tests/fixtures/tables/reordered.fp-lib-table) is regenerated on one line with the flag carried.
    - No double use: managed `X` at `Custom/Symbols/X.kicad_sym` with `(hidden)` plus managed `X` at `Old/Symbols/X.kicad_sym` with `(disabled)` (old path scanned, deselected), only the Custom X selected: one X entry is written, carrying `(hidden)` and not `(disabled)`; `moved == []`; `removed == ["X"]` (the leftover is handled as today). With the Old path not scanned at all the leftover gives `table.stale_managed` instead, as today.
    - Stale old path is a move: managed `X` at a path no longer scanned and selected `X` at a new path: moved, no `table.stale_managed` Issue, settings carried.
    - External clash blocks a move: managed `Dup` at an old path, an external `Dup` entry, selected `Dup` at a new path: the `table.external_clash` warning as today, no managed `Dup` written, `moved == []`, and the old managed entry is removed or stale exactly as today.
    - Deselected still removed: a deselected managed library with no selected library of the same name stays in `removed` and not in `moved`, and its entry is gone.
    - Duplicate nickname refusal unchanged: two selected libraries named alike still give `table.duplicate_nickname` (existing test keeps passing untouched).
    - Capped line (tests/test_write_tables.py): seven moved entries L0..L6 give `Moved 7 entries of sym-lib-table to their new folder: L0, L1, L2, L3, L4 and 2 more`.
  </behavior>
  <action>
Add the merge tests to tests/test_table_merge.py (use its `_parse`, `_codes`, `_sym`, `_fp`, `_sym_entry` and `EXT_DUP` style helpers; build SymbolLibrary objects with explicit rel_paths for the old and new folders) and the capped-line test to tests/test_write_tables.py. Run them. Where one fails, fix `_merge_table`, `_carried_fields` or `write_tables` in kicad_lib_manager/table_generator.py so the rule holds as written in the behaviour list, without changing the external-entry, stale-entry, duplicate-nickname or external-clash rules (their existing tests must pass unmodified). Do not edit tests/fixtures/tables/; build new table text inline.

Docs: confirm with grep that kicad_lib_manager/widgets/help_dialog.py and CLAUDE.md still do not describe dropped flags or a move reported as removed, and leave both unchanged (the task allows a doc edit only when they do). Record the grep result in the SUMMARY.

Then run the quick suite from Git Bash at the repo root. tests/test_githooks.py fails only under a PowerShell PATH; from Git Bash it passes, and a failure there under PowerShell is not a regression of this plan.
  </action>
  <verify>
    <automated>./env/Scripts/python.exe -m pytest tests/test_table_merge.py tests/test_write_tables.py tests/test_table_descriptions.py tests/test_table_add_entries.py -q</automated>
    <automated>./env/Scripts/python.exe -m pytest</automated>
  </verify>
  <done>Every rule in the behaviour list has a passing test; the existing external, stale, duplicate-nickname and external-clash tests pass unmodified; the quick suite passes from Git Bash; the User Guide and CLAUDE.md are unchanged and the SUMMARY says why.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| existing table file -> merge | sym-lib-table / fp-lib-table on disk, written by KiCad, by hand or by this tool; its text is parsed and parts of it are copied into the rewritten file |
| merge -> KiCad | the rewritten table is what KiCad loads; a malformed entry or a wrongly repointed one changes which libraries KiCad shows |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-kvy-01 | Tampering | `_carried_fields` in table_generator.py | medium | mitigate | Copy only the source span of whole child nodes the parser already parsed (balanced by construction), never text between nodes; Task 1 parses the rewritten content back with `kicad_files.lib_table` and checks the entry and its flags; `write_tables` still backs the table up before every rewrite |
| T-kvy-02 | Tampering | pass 2 nickname match in `_merge_table` | low | mitigate | Only managed entries (URI holds `${KICAD_LIB_GITHUB}/`) whose path is no longer generated are matched, never an external entry, at most once each, and a path match always wins (Task 2 tests); every move is named in the `table.moved` log line and the backup keeps the old table |
| T-kvy-03 | Repudiation | Generate Tables log | low | mitigate | A move is reported as moved (info) and a removal as removed, so the log says what changed; no setting is dropped silently any more |
| T-kvy-04 | Denial of Service | `table.moved` log line | low | mitigate | The name list is capped at 5 names plus "and N more" (246 Würth entries give one short line) |
| T-kvy-SC | Tampering | package installs | low | accept | This plan installs no package; nothing to verify |
</threat_model>

<verification>
- `./env/Scripts/python.exe -m pytest tests/test_table_merge.py tests/test_write_tables.py tests/test_table_descriptions.py tests/test_table_add_entries.py tests/test_third_party_sources.py -q` passes.
- `./env/Scripts/python.exe -m pytest` (the quick suite, Git Bash, repo root) passes; a tests/test_githooks.py failure seen only under a PowerShell PATH is ignored.
- `grep -rl --include=*.py managed_flags_dropped kicad_lib_manager tests | wc -l` prints 0 (it printed 2 at 369fbc3).
</verification>

<success_criteria>
- A (disabled), (hidden) or unknown field on a managed entry survives Generate Tables, on the same path and after a move.
- A moved entry keeps its options and its non-blank description (D-20) and is written at the new path.
- The log says "Moved N entries of <table> to their new folder: ..." at info level instead of "Removed from <table> (deselected): ..." for those names.
- External, stale, duplicate-nickname and external-clash behaviour is unchanged; a deselected library is still removed.
- The quick suite is green.
</success_criteria>

<output>
Create `.planning/quick/261129-kvy-generate-tables-keeps-the-settings-of-re/261129-kvy-SUMMARY.md` when done. Note in it that the first half of the STATE.md blocker "Before 17-20 (owner): ... Generate Tables drops those flags ..." is resolved by this task (the REFLECTION.md half is not).
</output>
