---
phase: 22-correcting-parts-and-git
plan: 09
subsystem: importer
tags: [replace-part, usage-index, transaction, backup, undo, commit-plan, pytest]

requires:
  - phase: 22-07
    provides: applier.run_ops with before_first_write, FileOp delete, InstallResult.removed, KeptFile, delete_part.base_of_text
  - phase: 22-05
    provides: importer/usage.py (users_after, FileUsers.in_use, now_used_text)
provides:
  - kicad_lib_manager/importer/replace.py (Qt-free) - build_replace_plan, ReplacePlan, ReplaceInfo
  - InstallPlan.installed_symbols, InstallPlan.sole_use, InstallPlan.replace_skip and InstallPlan.is_replace
  - planner.default_symbol_name(candidate, options)
  - apply_plan asks users_after again for every file a replace deletes or overwrites in place, before the backup folder is made
  - CommitPlan.replaced and CommitPlan.removed; default_message writes the Replace subject and the Removed line (UI-SPEC section 7)
affects: [22-11, 22-18, 22-19, 22-20, replace-part, import-window]

actuals:
  tokens: 22700
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 011416e..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A replace is build_plan run again: the plan is built, the resolutions of this part's three items are derived from who uses the old files, and it is built again until nothing new is open (at most four rounds)"
    - "Only items this part already uses get a derived resolution (overwrite when nobody else uses the file, rename otherwise); an item that is another part's stays an ordinary open conflict"
    - "The last question is asked in before_first_write over InstallPlan.sole_use with the planned bytes as overrides and the planned deletions as None, so a user in a library outside the plan is seen"

key-files:
  created:
    - kicad_lib_manager/importer/replace.py
    - tests/test_replace_plan.py
    - tests/test_replace_git.py
  modified:
    - kicad_lib_manager/importer/plan.py
    - kicad_lib_manager/importer/planner.py
    - kicad_lib_manager/importer/applier.py
    - kicad_lib_manager/importer/commit_plan.py
    - kicad_lib_manager/importer/delete_part.py
    - tests/test_install_plan.py
    - tests/test_commit_plan.py
    - tests/test_importer_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "A footprint or 3D model another part uses is never changed: the new file is written beside it (the planner's own rename rule: <footprint>_<MPN>, then the next free number; the next free name for a model) and the symbol links to the new one"
  - "Overwrite or rename is decided by usage.users_after(...).in_use with the replaced part as skip, so a library that cannot be read counts as a user and the old files stay"
  - "InstallPlan.replace_skip = (library, part) both marks a plan as a replace (is_replace) and is the skip of the last question; build_commit_plan reads it for the Replace subject"
  - "A plan that is still blocked (an item that is another part's is open, or a refusal) carries no delete operations and an empty ReplaceInfo.removed and kept: old files are decided only for a plan that can be applied"
  - "KeptFile.new_name is filled whenever the replace writes a new file of that kind as a new file (same name renamed beside the old, or another name next to it); it is empty when the new file is reused or overwritten in place"

patterns-established:
  - "ReplaceInfo(part, library, removed: tuple[Path, ...], kept: tuple[KeptFile, ...], uncommitted): removed are the same paths as the plan's delete operations, footprints first, then models; kept is plan.KeptFile as 22-07 defined it"
  - "sole_use order: overwritten footprints, overwritten models, then the deletions; the refusal names the first of them that gained a user"

requirements-completed: []

coverage:
  - id: D1
    description: "A package for an installed part gives a replace plan that changes the symbol, footprint and 3D model, removes the old files nobody uses, and the result is committed with `Replace LM324N in Atomic_Amplifier_Operational` and a Removed line, on real git; the commit holds exactly those changes"
    requirement: "PART-01"
    verification:
      - kind: integration
        ref: "tests/test_replace_git.py#test_replace_a_wrong_part_and_commit_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every combination of old and new footprint and 3D model: overwritten in place when only this part uses it, written beside it under a free name when another part uses it, reused when identical, removed when unused, kept and named when used, KiCad's own footprint, derived parts and a part whose parent stays; another part's clash stays an open conflict"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py (44 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "A user that appears in a library outside the plan after the plan was built stops the replace with the contract sentence before any backup folder or write, for a footprint or model overwritten in place and for a file to be deleted; an unreadable library, a library over the cap and a user that differs only in letter case keep the old files and write the new ones beside them"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py#test_a_part_in_another_library_that_begins_to_use_a_footprint_overwritten_in_place_stops_the_replace"
        status: pass
      - kind: unit
        ref: "tests/test_replace_plan.py#test_a_library_that_becomes_unreadable_after_the_plan_stops_the_replace_in_plain_words"
        status: pass
    human_judgment: false
  - id: D4
    description: "A failure injected at each write and each delete (and a locked file, a changed file) puts every file back byte for byte, with the old files in the backup"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py#test_a_failure_at_every_write_and_delete_puts_every_file_back_byte_for_byte"
        status: pass
    human_judgment: false
  - id: D5
    description: "A plain import is unchanged: installed_symbols is the only new field it carries, sole_use stays empty, it asks no new question, and every existing install test passes unchanged"
    verification:
      - kind: unit
        ref: "tests/test_install_plan.py (6 installed_symbols tests) and tests/test_replace_plan.py#test_a_plain_import_asks_no_such_question"
        status: pass
    human_judgment: false

duration: about 65min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 011416ed4ff75ba70f2d770a4eaf1e8a823fc757
plan_head_after: f6ee89fb866e9515cbab2a0d4ca64c250e819025
---

# Phase 22 Plan 09: Replace an Installed Part, Below the Window Summary

**importer/replace.py turns a package for a part the library already holds into one InstallPlan that changes the symbol, footprint and 3D model, writes new files beside the ones other parts use, deletes the old files nobody uses, asks who uses every overwritten or deleted file once more before the backup folder is made, and commits as `Replace LM324N in Atomic_Amplifier_Operational` with a Removed line.**

## Performance

- **Duration:** about 65 min
- **Completed:** 2026-12-07
- **Tasks:** 2 (tracer, every combination)
- **Files modified:** 12 (3 created, 9 modified)

## Accomplishments

- `build_replace_plan` (Qt-free): plans with the unchanged `build_plan`, derives the resolutions of this part's symbol, footprint and 3D model from `usage.users_after` (overwrite when only this part uses the file, rename to the planner's free name when anyone else does or something could not be read), plans again until nothing new is open, then appends `delete` operations for the old footprint and models no part uses after the replace.
- `apply_plan` asks `users_after` again for `InstallPlan.sole_use` (the files overwritten in place and the files deleted) against the disk, with the planned bytes as overrides and the replaced part as `skip`, inside `before_first_write`: a refusal leaves no backup folder and no changed file (`Another part now uses {file}. Nothing was changed. Rescan the libraries, then try again.`).
- `CommitPlan.replaced` / `removed` and the replace message of UI-SPEC section 7; a plain import keeps its message (D-04).
- 44 quick tests (no git) cover the combinations; 3 slow tests run replace then commit on real git.

## Task Commits

1. **Task 1: Tracer, a corrected package replaces LM324N and is committed on real git** - `27bdd16` (feat)
2. **Task 2: Every combination of old and new footprint and 3D model** - `f6ee89f` (test)

The tracer gate (auto, automated-only verify) was re-run end to end before Task 2: `test_replace_git test_install_plan test_commit_plan test_install_e2e test_importer_layering test_plain_language test_delete_part test_delete_part_git` with `--full`: 339 passed, 1 skipped.

## Signatures for plans 22-11, 22-18 and 22-20

```python
# importer/replace.py (Qt-free)
build_replace_plan(candidate, options, layout, tools=ToolContext(), *, package_issues=(), build=planner.build_plan,
                   git: GitContext | None = None, progress=None) -> ReplacePlan
ReplacePlan(plan: InstallPlan, info: ReplaceInfo)
ReplaceInfo(part: str, library: str, removed: tuple[Path, ...] = (), kept: tuple[KeptFile, ...] = (), uncommitted: bool = False)
# sentences (plain words, not in UI-SPEC; 22-18 reads them): unreadable_text(part, library), repeated_text(part, library), link_text(file)
# Issue codes (ERROR, the plan is blocked with no operations): replace.base (delete_part.base_of_text(part, names, "replaced")),
# replace.repeated, replace.unreadable, replace.link; the last question: replace.in_use_now (WARNING, from apply_plan)

# importer/plan.py (InstallPlan)
installed_symbols: tuple[str, ...]   # default names (before any rename) of the unit's symbols the target library already holds
sole_use: tuple[Path, ...]           # files the replace deletes or overwrites in place; apply_plan asks about them again
replace_skip: tuple[str, ...]        # (library, part) of the replaced part, else ()
is_replace -> bool                   # bool(replace_skip)

# importer/planner.py
default_symbol_name(candidate, options) -> str | None   # the chosen symbol's name with no rename applied

# importer/commit_plan.py
CommitPlan.replaced: bool = False; CommitPlan.removed: tuple[str, ...] = ()   # file names, in the order the plan deletes them
```

How `info.kept` fills `plan.KeptFile(kind, name, path, users, new_name, unread)`: one entry per old footprint or 3D model of the part that stays. `kind` is `footprint` or `model`; `name` the footprint name or model file name; `path` the old file; `users` the display strings from `usage.FileUsers.parts` (`LM358N`, `the footprint X`); `unread` the entries that could not be read (a library stem, `the Symbols folder`, `the footprint X`); `new_name` the footprint name or model file name the replace writes as a new file beside it, else `""`. The window sentence of UI-SPEC section 7 block 3 is built from these (`delete_part.kept_text` words it for a delete; a replace line adds `The new {footprint|3D model} is added as {new_name}, beside it.` when `new_name` is not empty). An item that is not kept and not overwritten in place or reused is in `info.removed` (and in the plan's delete operations).

What a later plan must know:

- **Where 22-11 hooks in.** `build_replace_plan` is a loop over `_derive` (the derived resolutions) and `make` (one `build`); Keep mine becomes a second input (the kept fields) that `make` turns into the overrides of the four text fields and a post-edit of the other fields. `_derive` returns the resolutions and the kind of each; add the differences and the `keep` input to `ReplaceInfo`. The importer layering entry of `importer.replace` already lists `importer.fieldrules`, `importer.verify`, `counts`, `fsutil` and `sexpr`.
- **A replace plan holds resolved conflicts.** `plan.conflicts` lists the symbol, footprint and model conflicts of this part with their derived resolution (`overwrite` or `rename`), so the window hides the rows of `plan.conflicts` whose `resolution` is set and shows `plan.unresolved_conflicts` (another part's clash) as ordinary rows. Passing a resolution for one of the three own items in `options.resolutions` has no effect: the derived one wins. A resolution for another part's item is kept.
- **Run it off the GUI thread.** It builds the plan up to five times and walks Custom with `usage.users_after` once per own conflict and once per old file; `git` is only asked whether the part is in the last commit (pass a `GitContext`; with none it looks for Git itself).
- **The window must treat a blocked replace plan as it treats a blocked plan.** `info.removed` and `info.kept` are empty until the plan can be applied; recompute after the user settles the open conflict.
- **A part that is not installed.** `build_replace_plan` returns `build_plan`'s own plan and `ReplaceInfo(part, library)`; the window shows the replace box only when `part in plan.installed_symbols` (the part name is `info.part`).
- **After a replace, importing the same package again.** When the first replace had to write the footprint beside one another part uses, the same package gives an open conflict for the default footprint name, because that file is now another part's. That is the ordinary conflict, not a replace of the part's own `<footprint>_<MPN>`; the UI-SPEC does not ask for more.

## Files Created/Modified

- `kicad_lib_manager/importer/replace.py` - the module above
- `kicad_lib_manager/importer/plan.py` - `installed_symbols`, `sole_use`, `replace_skip`, `is_replace`
- `kicad_lib_manager/importer/planner.py` - `installed_symbols` filled where the default names are looked up; `default_symbol_name`
- `kicad_lib_manager/importer/applier.py` - `_ask_sole_use`, passed as `before_first_write` when `sole_use` is not empty
- `kicad_lib_manager/importer/commit_plan.py` - `replaced`, `removed`, the Replace subject and the Removed line
- `kicad_lib_manager/importer/delete_part.py` - the helpers Replace shares are public (`footprint_file`, `model_files`, `find_entry`, `read_capped`, `sha256_of`, `is_link`, `is_committed`, `git_context`); no behaviour change
- `tests/test_replace_plan.py` (44 tests), `tests/test_replace_git.py` (3 slow tests), `tests/test_install_plan.py` (+6), `tests/test_commit_plan.py` (+5), `tests/test_importer_layering.py`, `tests/test_plain_language.py` (`importer/replace.py` in SCANNED)

## Decisions Made

See key-decisions. Two more points:

- Replace settles only the chosen symbol of the unit. A parent symbol that the package brings along and the library holds differently is another part's conflict and stays open.
- A model is overwritten in place only when this part's old footprint linked it and nobody else uses it. A model file the part never linked, with the same name, is another part's clash and stays an open conflict (a replace never overwrites a file it did not own).

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **replace.py is LF, not CRLF.** The plan says CRLF; the execution rules say new files are LF. The three new files are LF. Every CRLF file edited (`plan.py`, `planner.py`, `applier.py`, `commit_plan.py`, `test_install_plan.py`, `test_commit_plan.py`, `test_importer_layering.py`) is still CRLF; the two tests appended to CRLF files were added with a byte-level append that keeps CRLF.
2. **`InstallPlan.replace_skip` is a third new field.** The plan names `installed_symbols` and `sole_use`. The last question needs the replaced part as `skip`, and `build_commit_plan` needs to know a plan is a replace (a replace that changes only the symbol has an empty `sole_use`), so one field `replace_skip` carries both. `is_replace` reads it.
3. **The plan is built until nothing new is open, not exactly twice.** A renamed 3D model changes the text of the footprint that links it, which can open a footprint conflict that the first plan did not have; at most four rounds (tested through the shared-footprint case).
4. **`planner.default_symbol_name` (new, public).** The part's default name is needed to find its conflict key and to ask whether the library holds it; it uses the planner's own `_select` and name rule instead of a second copy.
5. **delete_part helpers made public** (a rename of eight module-private functions; no test used them) so replace does not import private names.
6. **Layering:** `importer.replace` also needs `importer.delete_part`, `importer.commit_plan`, `importer.package` and `importer.stems` besides the plan's list; `importer.applier` gains `importer.usage` as planned. `tests/test_plain_language.py` gained `importer/replace.py` in SCANNED (the plan lists only the layering test).
7. **Three plain-words refusals are new sentences** (`replace.unreadable`, `replace.repeated`, `replace.link`): the part could not be read, the library holds the part twice, a file is reached through a link. They mirror the Delete Part wording ("cannot be replaced"); plan 22-18 reads them. The base-of refusal is `delete_part.base_of_text(part, names, "replaced")`, UI-SPEC section 4b word for word.
8. **`requirements-completed` is empty.** PART-01 needs the window (plans 22-11 and 22-20); `requirements mark-complete` is not run for it here.

### Auto-fixed Issues

None needed fixing during the run (one test expectation was corrected before the first commit: `git show` pairs a deleted and an added file as a rename unless `--no-renames` is given, and the fixture that makes a model package must carry a STEP header or the package drops it).

**Total deviations:** 0 auto-fixed, 8 notes. **Impact:** none on behaviour beyond the additive fields.

## Issues Encountered

None. One run-level guard message appeared during a plain test run (`the test run changed the real app state: ...settings.ini` and a saved scan): these tests import no Qt and open no window; the files were written by the real app being used on the same account during the run, which the guard's own text warns about. The gate run that matters was clean.

## Known Stubs

None.

## Threat Flags

None. No network endpoint, auth path or schema; the module reads Custom through the existing readers and writes only through `apply_plan`. T-22-20 (users decide overwrite, rename or keep; another part's clash stays open; one test per combination), T-22-61 (the last question over `sole_use` is tested with a library outside the plan for a footprint and a model overwritten in place, a footprint and a model deleted, and a library that becomes unreadable), T-22-22 (one transaction with backups and undo; a failure at every write and delete restores byte for byte) and T-22-23 (delete operations only from exact listings, `run_ops` refuses links and paths outside Custom) are mitigated and tested as the register says.

## Next Phase Readiness

- Plan 22-11 adds the differences, Keep mine and the MPN refusal on top of `build_replace_plan`; plan 22-20 wires it into the import window through the `ImportCore` seam; plan 22-18 reads the three new sentences.
- Quick gate: 7340 passed, 4 skipped (skip budget 10). Slow modules with `--full`: replace, delete, install, commit plan, commit step, migration apply, usage, layering, plain language and pending git: 744 passed, 1 skipped.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Self-Check: PASSED

- Created files exist: importer/replace.py, tests/test_replace_plan.py, tests/test_replace_git.py.
- Commits 27bdd16 and f6ee89f are on `main` and ancestors of HEAD; `git rev-list --count 011416e..HEAD` was 2 before the docs commit.
- Acceptance: `grep -c "def build_replace_plan"` in replace.py prints 1; `installed_symbols` appears twice in planner.py; `grep -c "^class ReplaceInfo\|^class ReplacePlan"` prints 2; `grep -rh "^class KeptFile" kicad_lib_manager --include=*.py | wc -l` prints 1 (importer/plan.py).
- Plan automated commands: task 1 (`test_replace_git test_install_plan test_commit_plan test_install_e2e test_importer_layering --full`) passed inside the 339-test run above; task 2 (`test_replace_plan test_shared_footprints test_official_footprint test_install_apply`) 178 passed.
