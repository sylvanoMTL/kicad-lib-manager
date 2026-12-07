---
phase: 22-correcting-parts-and-git
plan: 11
subsystem: importer
tags: [replace-part, keep-mine, differences, preview, hide-flag, pytest]

requires:
  - phase: 22-09
    provides: importer/replace.py build_replace_plan, ReplaceInfo, ReplacePlan, InstallPlan.replace_skip and sole_use
provides:
  - importer/replace.py - Difference rows, build_replace_plan(keep=...), ReplaceInfo.differences / identical / details_only / mpn_differs / base_of, the replace sentences
  - kicad_files.hide_node, field_is_hidden, set_hidden_edit (the hide flag in either place)
  - importer/preview.py - the Removed row of a delete operation, FileCounts.removed, the reason `kept`
affects: [22-20, 22-21, replace-part, import-window]

actuals:
  tokens: 22500
  tasks: 3
  commits: 3
  # tokens: chars/4 over git diff 1a19052..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "Keep mine of the four named fields is an install option (the atomic check judges the part as it will be), then the exact installed value token and visibility are written over what build_plan wrote; every other kept field is its installed block copied whole"
    - "The field rows come from the plan the package alone would write; Pins, Footprint and 3D model rows come from the final plan, so a kept field that changes the generated footprint text is reflected"
    - "A symbol that equals the installed one (whitespace, field order and field numbers ignored) is replaced by the installed block, so a part whose only differences are kept fields has no write"

key-files:
  created:
    - tests/test_replace_fields.py
  modified:
    - kicad_lib_manager/importer/replace.py
    - kicad_lib_manager/kicad_files.py
    - kicad_lib_manager/importer/preview.py
    - tests/test_replace_plan.py
    - tests/test_kicad_files_write.py
    - tests/test_import_preview.py

key-decisions:
  - "A package with another MPN than the installed part is refused (ERROR replace.mpn, no operations, info.mpn_differs); an installed blank MPN never counts as different"
  - "Keep mine covers every field that differs; MPN, Value, Footprint, Reference, every ki_ field and the other spellings of the MPN and the manufacturer have no row and no tick (the importer folds those spellings into MPN and Manufacturer)"
  - "A kept Manufacturer that the library would spell otherwise (the importer writes the table spelling) blocks the plan with replace.spelling instead of being written differently from what the user kept"
  - "Pins, Footprint and 3D model rows are never keepable (replaced as a whole); a field row's `new` always shows the package's value, also when kept"

patterns-established:
  - "keep is `Mapping[str, bool]`: only the ticks the user changed; the default of a row is ticked exactly when the package has no value for the field"
  - "Difference.kept is the state of the tick; ReplaceInfo.kept (22-09) still holds the kept FILES - the two names are different things"

requirements-completed: []

coverage:
  - id: D1
    description: "A description corrected by hand is kept when ticked and written exactly (also blank, also with quotes, backslashes, line breaks, µ and Ω); the difference row still shows the package's value with kept True; Keywords, Datasheet and Manufacturer work the same, and a Manufacturer the library would spell otherwise is said and blocks the plan"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py#test_kept_description_survives_the_replace"
        status: pass
      - kind: unit
        ref: "tests/test_replace_fields.py#test_a_kept_description_full_of_special_characters_is_written_exactly"
        status: pass
    human_judgment: false
  - id: D2
    description: "A field added by hand (House PN) survives a replace by default and goes when its tick is taken off, in LF and CRLF files, in every place of the hide flag, with a name and value that hold quotes, a backslash, & and <, in derived symbols (the parent stays byte for byte) and with unique numbers in an old format; every other symbol of the file is byte-identical"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_fields.py (37 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "A different MPN, a part other parts are built on and an identical package refuse or give nothing to replace; a part whose only differences are kept fields is identical with its rows still there; a package that differs only in the drawing has details_only"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py (the plan 11 tests) and tests/test_replace_fields.py#test_a_part_whose_only_difference_is_a_kept_field_is_identical_and_keeps_its_row"
        status: pass
    human_judgment: false
  - id: D4
    description: "The preview lists every file a replace removes as a Removed row and counts them (FileCounts.removed); a kept field is a Set row `kept from the installed part`; every plain import fixture is unchanged"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_import_preview.py#test_a_deleted_file_is_a_removed_row_after_the_written_files_and_is_counted"
        status: pass
    human_judgment: false

duration: about 30min
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 1a1905212c38eddf353184f004df76296364a36e
plan_head_after: b228be18bb08a41d3d32369caacfd7b81fa47970
---

# Phase 22 Plan 11: Replace Below the Window, What Differs and Keep Mine Summary

**importer/replace.py now says what differs between the installed part and the package (pins, footprint, 3D model, then every field), lets the user keep each field with its visibility exactly as it was, treats a field only the installed part has as kept by default, refuses another MPN, and the preview lists the Removed files and the kept fields.**

## Performance

- **Duration:** about 30 min
- **Completed:** 2026-12-07
- **Tasks:** 3 (tracer, every other field, the preview)
- **Files modified:** 7 (1 created, 6 modified)

## Accomplishments

- `build_replace_plan(..., keep=None)`: after the plan settles, the field rows are read from the planned symbol, a kept named field (Datasheet, Description, Manufacturer, Keywords) is passed through the existing `InstallOptions` overrides (blank values through `cleared`) so the atomic check judges the part as it will be, and the plan is settled again; then `_finish_symbol` writes every kept field into the planned library text (the exact installed value token and visibility for a field the new symbol has, the installed block for one it does not have), parses the result again, and drops the symbol write when the symbol equals the installed one.
- `ReplaceInfo` gained `differences`, `identical`, `details_only`, `mpn_differs` and `base_of`; `Difference(item, installed, new, detail, keepable, key, kept)` is one table row.
- `kicad_files.hide_node`, `field_is_hidden` and `set_hidden_edit` read and write the hide flag in either place (bare, `(hide yes)`, `(hide no)`, directly in the field as KiCad 10 writes it, no flag, no effects).
- `preview.py`: a delete operation is a `- path` row (detail `removed`, warning tone) after the written files, `FileCounts.removed`, and the reason `kept`.
- 52 new test functions (22 in the new test_replace_fields.py, which runs 37 cases, 16 in test_replace_plan.py, 10 in test_kicad_files_write.py, 4 in test_import_preview.py); the quick gate is 7542 passed, 4 skipped.

## Task Commits

1. **Task 1 (tracer): the named fields, the differences and every refusal** - `2c11d8f` (feat; it also carries the Task 2 code, see the deviations)
2. **Task 2: every other field, identical, the hide-flag helpers' tests** - `17175cf` (test)
3. **Task 3: Removed rows, the fourth count, kept rows** - `b228be1` (feat)

The tracer gate (auto, automated-only verify) was re-run end to end before expansion: `test_replace_plan test_install_options_clear test_importer_layering test_plain_language`: 104 passed.

## API for plans 22-20 and 22-21

```python
# importer/replace.py (Qt-free, LF)
build_replace_plan(candidate, options, layout, tools=ToolContext(), *, package_issues=(), build=planner.build_plan,
                   git=None, progress=None, keep: Mapping[str, bool] | None = None) -> ReplacePlan
Difference(item, installed, new, detail="", keepable=False, key="", kept=False)   # frozen
ReplaceInfo(part, library, removed=(), kept=(), uncommitted=False,
            differences: tuple[Difference, ...] = (), identical=False, details_only=False,
            mpn_differs=False, base_of: tuple[str, ...] = ())
# sentences (plain words): MPN_DIFFERS_TEXT, MPN_DIFFERS_REASON, NOTHING_DIFFERS_TEXT, DETAILS_ONLY_TEXT, KEPT_TOOLTIP,
# installed_heading(part, library), not_committed_text(part), already_installed_text(part, library),
# identical_text(part, library), failed_text(part, library, reason, folder), spelling_text(part, value),
# kept_unwritable_text(part, library); 22-09's unreadable_text, repeated_text, link_text stay
# Issue codes (ERROR; the plan is blocked with no operation): replace.mpn, replace.base (22-09), replace.spelling (kept manufacturer),
# replace.kept (the edited library did not parse again), replace.unreadable, replace.repeated, replace.link

# importer/preview.py
FileCounts(new, modified, unchanged, removed=0); file_counts(...).removed; the Files row of a delete: text `- {path}`, detail `removed`,
# glyph `-`, tone `warning`, kind `file`, path and op_index set; the Field changes row of a kept field: `Set {name}`, `{old} → {new}: kept from the installed part`

# kicad_files.py
hide_node(prop) -> Node | None; field_is_hidden(prop) -> bool; set_hidden_edit(text, prop, hidden, *, version) -> Edit | None
```

**The `keep` keys and defaults.** `keep` holds only the ticks the user changed, from `Difference.key` to ticked or not. Keys: `datasheet`, `description`, `manufacturer`, `keywords`, and `field:<exact field name>` for every other field. A row's default is ticked exactly when the package has no value for the field (`new` shows `none`); otherwise it is not kept. A key without a row is ignored (the row can go while the user edits the form). `mpn`, `value`, `field:MPN`, `field:Value`, `field:Footprint`, `field:Reference` and any `field:ki_...` raise `ValueError`. Call `build_replace_plan` again on every tick (it reads the disk and builds the plan up to about eight times; run it off the GUI thread as plan 22-09 said); `Difference.kept` is the state the window shows.

**What the table holds (the window only has to show it).** Rows in this order, only what differs: `Pins` (`8 pins` / `14 pins`, or `8 pins` / `3 pins differ`; `detail` is the full list `pin 3: IN1+  ->  pin 3: IN1-`, a missing pin reads `pin 3: none`), `Footprint` (the link; `... (changed)` when the same footprint name is overwritten with other content), `3D model` (file name, `none`, `... (changed)`), then `Datasheet`, `Description`, `Manufacturer`, `Keywords`, then every other field of the installed symbol in its own order (inherited ones last), by its own name. `keepable` is True and `key` is set only for field rows. `new` is always the package's value, also for a ticked row (grey it with `KEPT_TOOLTIP`); `installed` and `new` read `none` for a field with no value (also `~` for a datasheet). Pins, Footprint and 3D model rows come from the final plan; field rows from the plan without any kept field.

**Gates for the window.** `info.mpn_differs` -> show `MPN_DIFFERS_TEXT` and disable Replace Part (reason link `MPN_DIFFERS_REASON`); `info.base_of` non-empty -> the plan carries `replace.base`; `info.identical` -> disable Replace Part and show `identical_text`, with the table still shown when rows exist (the `Nothing differs` line only when `differences` is empty); `info.details_only` -> show `DETAILS_ONLY_TEXT`; a plan that is `blocked` by an atomic ERROR after a tick (for example a kept blank Description, or a kept Manufacturer spelled otherwise) says why in its own Issue, so the strip's reason list already carries it.

## Files Created/Modified

- `kicad_lib_manager/importer/replace.py` - the differences, Keep mine, the refusals and the sentences
- `kicad_lib_manager/kicad_files.py` - the hide-flag helpers (CRLF file, edited with the Edit tool, CRLF kept)
- `kicad_lib_manager/importer/preview.py` - Removed rows, `FileCounts.removed`, the reason `kept` (CRLF kept)
- `tests/test_replace_fields.py` (new), `tests/test_replace_plan.py`, `tests/test_kicad_files_write.py`, `tests/test_import_preview.py`

## Decisions Made

See key-decisions. Further points:

- The rows of fields the package alone would not write (a hand-hidden or moved field) are not offered when only their visibility or position differs: a row is about values (UI-SPEC section 7). Such a difference is `details_only` when nothing else differs.
- A field whose value is blank or a placeholder (`none`, `n/a`, `~` for a datasheet) on both sides is no difference, so such a field is not a row and not kept.
- A symbol with another field order, other line breaks or other field numbers than the installed one is identical; the installed block goes back in as it was written.

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **Issue code names.** The plan says `install.replace_mpn` and `install.replace_base`; plan 22-09 already registered `replace.base`, so the MPN refusal is `replace.mpn` (same family). `replace.spelling` and `replace.kept` are new.
2. **Nine tests of plan 22-09 changed (the plan's own rule makes them contradict it).** They installed the part under `mpn="OLDMPN"` so its model file is `OLDMPN.step`, then replaced it with a package whose MPN is `PART`; with the refusal of another MPN they would stop at `replace.mpn`. `Scene.install` gained `mpn_now=PART`, which corrects the installed MPN and Value by hand after the install (the file names keep the old MPN, as in real life), and the nine calls pass it. No assertion of those tests changed. `Scene.replace` gained `keep`, `Scene.candidate` takes the vendor symbol arguments (`datasheet=`, `pins=`), and `Scene.set_fields` and `Scene.fields` are new helpers.
3. **Task 2's code is in the Task 1 commit.** The tracer already needs the field model and `field_is_hidden`, so replace.py and kicad_files.py landed together in `2c11d8f`; the Task 2 commit holds their tests (test_replace_fields.py and the hide-flag cases).
4. **Extra public helper** `kicad_files.field_is_hidden` (the plan names `hide_node` and `set_hidden_edit`); the importer's `property_is_hidden` and its callers are untouched.
5. **The other spellings of the MPN and the manufacturer have no row** (the importer renames or drops them, and keeping one would break the atomic rule); the plan lists MPN, Value, Footprint, Reference and ki_ fields only.
6. **A kept field that changes the generated footprint text** (a kept Manufacturer or Datasheet changes the footprint's description and tags) settles this part's own footprint and model items again; without it the plan stayed blocked by a new footprint conflict. Found while writing the manufacturer test.
7. **Layering:** no change, as planned; `importer.replace` imports `counts`, `fsutil`, `kicad_files`, `sexpr`, `importer.fieldrules` and `importer.verify`, all already registered.
8. **`requirements-completed` is empty.** PART-01 needs the window (plans 22-20 and 22-21).

### Auto-fixed Issues

None needed fixing beyond note 6. One slip of my own: a `sed -i` on the CRLF file `tests/test_import_preview.py` turned it to LF; I noticed it at once, restored every line ending to CRLF before staging (`git diff` shows only the added lines) and made all other edits to CRLF files with the Edit tool or a byte-level append.

**Total deviations:** 0 auto-fixed, 8 notes. **Impact:** none on the planned behaviour; the nine adapted tests keep their assertions.

## Issues Encountered

None open. One run-level warning about real app state appeared in an earlier plan's note and did not appear here.

## Known Stubs

None.

## Threat Flags

None. No network endpoint, auth path or schema; the module reads Custom through the existing readers and writes only through `apply_plan`. T-22-21 (another MPN refuses; tested with nothing written) and T-22-59 (every differing field is a row, a field only the installed part has is kept by default; tested on disk for LF and CRLF, derived symbols and every hide style) and T-22-60 (installed blocks and value tokens are copied whole, a name and value full of quotes, a backslash, `&` and `<` are written exactly, and the edited library is parsed again before it enters the plan) are mitigated as the register says.

## Next Phase Readiness

- Plans 22-20 and 22-21 build the Already installed box, the What differs table, Replace Part and the result on `build_replace_plan(..., keep=...)`, `ReplaceInfo` and the sentences above.
- Quick gate: 7542 passed, 4 skipped (skip budget 10). Slow modules with `--full` (`test_replace_git test_install_plan test_commit_plan test_install_e2e test_plain_language test_importer_layering`): 265 passed, 1 skipped.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Self-Check: PASSED

- Created and changed files exist: tests/test_replace_fields.py, importer/replace.py, kicad_files.py, importer/preview.py.
- Commits 2c11d8f, 17175cf and b228be1 are on `main` and ancestors of HEAD; `git rev-list --count 1a19052..HEAD` was 3 before the docs commit.
- Acceptance: `grep -c "details_only\|mpn_differs\|base_of"` in replace.py is above 3; `grep -c "^def hide_node\|^def set_hidden_edit"` in kicad_files.py prints 2; `grep -c "House PN"` in test_replace_fields.py is 25 and `eol` is parametrized there (not slow); `grep -c removed` in preview.py is 8.
- Plan automated commands: task 1 (104 passed), task 2 (262 passed, 2 deselected), task 3 (128 passed).
