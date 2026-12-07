---
phase: 22-correcting-parts-and-git
plan: 05
subsystem: git
tags: [usage-index, commit-gate, deleted-files, fail-closed, reason-rows, pytest]

requires:
  - phase: 22-02
    provides: importer/pending.py (PendingChanges, PendingPart, PendingFile, shared_with), the footprint reader this plan moves
  - phase: 11-commit-gate
    provides: run_gate, AtomicFailure, GateResult, the one atomic gate (D-02)
provides:
  - kicad_lib_manager/importer/usage.py, who uses a footprint or a 3D model, read from disk and failing closed (PartRef, LinkScan, FileUsers, footprint_of, symbols_linking, footprints_linking_model, users_after, still_used_text, now_used_text)
  - commit_gate.BrokenLink, GateResult.broken and the Issue code commit.still_used (a ticked deletion of a file a part still uses is refused)
  - AtomicFailure.via (the committed file that brought an outside part into the check)
  - pending.OTHER, pending.reason_rows, pending.not_checked (every gate sentence on exactly one row of the Commit Changes tree)
affects: [22-06, 22-07, 22-09, 22-11, 22-18, delete-part, replace-part, commit-changes-window]

actuals:
  tokens: 18900
  tasks: 2
  commits: 4

tech-stack:
  added: []
  patterns:
    - "Anything that cannot be read in full is an `unread` entry and counts as a user of every file; callers test FileUsers.in_use only"
    - "users_after(layout, files, overrides) answers for a state that is not written yet; overrides map a path to its future bytes (None: gone)"
    - "The links found in a library or footprint are cached by the SHA-256 of its bytes (bounded), so a second question costs a read and no parse"

key-files:
  created:
    - kicad_lib_manager/importer/usage.py
    - tests/test_usage.py
  modified:
    - kicad_lib_manager/importer/commit_gate.py
    - kicad_lib_manager/importer/pending.py
    - kicad_lib_manager/importer/planner.py
    - tests/test_commit_gate.py
    - tests/test_pending.py
    - tests/test_importer_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "The deleted-file rule judges the state the commit leaves: the last commit's copy of every library and footprint that is not in the plan (None when it is new and untracked), the folder's copy of the ones that are; one git status call, only when the plan deletes a footprint or 3D model"
  - "A footprint no part links is itself a user of its 3D model and is named `the footprint {name}`; a footprint whose only part is `skip` is no user"
  - "A footprint that cannot be read, a library that cannot be read and a folder that cannot be listed are unread entries on every file asked about"
  - "Model links match the CUSTOM_3DMODEL_DIR form and, to be safe, any path that ends in /3DModels/<name>; both with letter case and slash direction ignored"

patterns-established:
  - "FileUsers(parts, unread): parts are display texts (`LM358N`, `LM358N (Atomic_A)` when a name repeats, `the footprint X`), unread are `Atomic_X`, `the Symbols folder`, `the Footprints folder`, `the footprint library X`, `the footprint X`"
  - "reason_rows returns dict[PartKey, tuple[str, ...]]; the Other files group has the key pending.OTHER (an empty library file path)"

requirements-completed: []

coverage:
  - id: D1
    description: "A commit that deletes a footprint or 3D model a part still uses is refused by the existing gate, on real git, naming the part (one, two users, a model reached through a footprint, `the footprint X` when no part links it); a deletion no part uses passes"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_commit_gate.py#test_a_deleted_footprint_a_part_still_uses_is_refused_and_names_the_part"
        status: pass
      - kind: integration
        ref: "tests/test_commit_gate.py (11 new tests, slow)"
        status: pass
    human_judgment: false
  - id: D2
    description: "Anything that cannot be read in full counts as a possible user of every file: over the byte cap, over the node cap, damaged, not readable, a Symbols folder that cannot be listed, a footprint that is damaged; each is one test"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_usage.py#test_the_only_user_cannot_be_read"
        status: pass
      - kind: unit
        ref: "tests/test_usage.py#test_the_only_footprint_that_links_a_model_is_damaged"
        status: pass
      - kind: integration
        ref: "tests/test_commit_gate.py#test_a_deletion_with_no_known_user_and_a_library_that_cannot_be_read_is_refused"
        status: pass
    human_judgment: false
  - id: D3
    description: "Users are read from the disk, inheritance included, letter case ignored; the same bytes are parsed once; a library changed but not in the plan is judged by its last committed copy"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_usage.py (24 tests)"
        status: pass
      - kind: integration
        ref: "tests/test_commit_gate.py#test_a_deletion_is_judged_by_the_last_commit_of_a_changed_library_that_is_not_in_the_plan"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every sentence of the gate is on exactly one row: the failing part's, the row that owns the file, or Other files; a library that could not be checked marks its parts not checked"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_pending.py#test_every_sentence_of_the_gate_is_on_exactly_one_row"
        status: pass
    human_judgment: false

duration: 70min
completed: 2026-12-07
status: complete
commits: 4
plan_head_before: 82c02acf124239fe646e040d6a16632f2cde8cc7
plan_head_after: 930e2b9 (the follow-up fix; the commit that records this line follows it)
---

# Phase 22 Plan 05: Who Uses a File, and the Deleted-File Rule of the Gate Summary

**importer/usage.py answers "who uses this footprint or 3D model" from the disk, failing closed (anything unreadable is a user), the commit gate now refuses a ticked deletion of a file a part still uses, and pending.reason_rows puts each gate sentence on one row of the Commit Changes tree.**

## Performance

- **Duration:** about 70 min
- **Tasks:** 2
- **Files modified:** 9 (2 created, 7 modified)

## Accomplishments

- `usage.py` (new, Qt-free, git-free): `symbols_linking`, `footprints_linking_model`, `users_after`; own and inherited Footprint links, letter case folded, repeated Footprint fields all counted, every library of Custom parsed under the existing caps (a damaged one is noticed), folders listed exactly, no path ever built from link text.
- The gate (`commit_gate.run_gate`) adds `BrokenLink` entries for a deleted footprint or model that a part still uses or that an unreadable library might still use; `refused`, `failure_lines`, `refusal_summary` and `gate_issues` (ERROR `commit.still_used`) carry them. When Git cannot list the changes the check cannot run and the commit is refused with its own problem line.
- `planner.linking_parts` now formats `usage.symbols_linking(...).found`; the private `_linking_symbols` is gone and the planner's warning texts are unchanged.
- `pending.reason_rows`, `pending.not_checked` and `pending.OTHER` for plan 22-06.

## Task Commits

1. **Task 1: Tracer, the gate refuses a deletion a part still uses, on real git** - `3b7dff6` (feat)
2. **Task 2: The planner uses the one users index and every reason finds its row** - `7c949c9` (feat)

The tracer gate (auto, automated-only verify) was re-run end to end before Task 2: `test_usage`, `test_commit_gate`, `test_commit_deletions`, `test_migration_commit`, `test_pending_git`, `test_importer_layering`, `test_plain_language` with `--full`: 111 passed.

## Signatures for plans 22-06, 22-07, 22-09, 22-11 and 22-18

```python
# importer/usage.py (Qt-free; layout is importer.layout.RepoLayout; overrides: Mapping[Path, bytes | None])
@dataclass(frozen=True) class PartRef:   library: str; part: str
@dataclass(frozen=True) class LinkScan:  found: tuple[PartRef, ...] = (); unread: tuple[str, ...] = ()
@dataclass(frozen=True) class FileUsers: parts: tuple[str, ...] = (); unread: tuple[str, ...] = ();  .in_use -> bool

footprint_of(ref: SymbolRef, index: dict[str, SymbolRef]) -> str          # moved from commit_gate._footprint_text
symbols_linking(layout, link, *, skip=None, overrides=None) -> LinkScan     # skip = (library stem, symbol)
footprints_linking_model(layout, model, *, overrides=None) -> LinkScan      # model relative to 3DModels; found = PartRef(footprint library, footprint name)
users_after(layout, files, overrides, *, skip=None) -> dict[Path, FileUsers]  # files: absolute paths in Custom
still_used_text(file_name, users) -> str       # the gate's sentence (UI-SPEC section 4b)
now_used_text(file_name, users) -> str         # the refusal at the click of Delete Part / Replace Part (both UI-SPEC section 4b sentences)

# importer/commit_gate.py
BrokenLink(rel, display, users: tuple[str, ...], text);  GateResult.broken: tuple[BrokenLink, ...]
AtomicFailure(library, rel_path, part, rule, text, via="")   # via: compare=False, set only for outside parts brought in by a committed footprint or model

# importer/pending.py
OTHER: PartKey = ("", "")
reason_rows(changes, gate) -> dict[PartKey, tuple[str, ...]]
not_checked(changes, gate) -> frozenset[PartKey]
```

What `users_after` decides: `parts` are the texts to show (`LM358N`; `LM358N (Atomic_A)` when two found parts share a name; `the footprint X` for a footprint no part links that names the 3D model). `unread` is the same for every file asked about: the library stems that could not be read, `the Symbols folder`, `the Footprints folder`, `the footprint library {name}`, and, for a 3D model only, `the footprint {name}` for each footprint file that could not be read. `in_use` is `bool(parts or unread)`: delete, overwrite or commit away a file only when it is False. A path that is neither a footprint file directly in a `.pretty` folder of Custom/Footprints nor a file below Custom/3DModels has no users. Library files that overrides add (a new path) are included and ones mapped to None are left out.

## Files Created/Modified

- `kicad_lib_manager/importer/usage.py` - the module above
- `kicad_lib_manager/importer/commit_gate.py` - BrokenLink, `GateResult.broken`, `_deleted_in_use`, `AtomicFailure.via`, the summary, line and issue texts; `_footprint_text` removed
- `kicad_lib_manager/importer/pending.py` - imports `footprint_of` from usage; OTHER, reason_rows, not_checked
- `kicad_lib_manager/importer/planner.py` - `linking_parts` uses usage; `_linking_symbols` and the `quote` import removed
- `tests/test_usage.py` (24 tests, quick), `tests/test_commit_gate.py` (+11 slow tests), `tests/test_pending.py` (+7), `tests/test_importer_layering.py`, `tests/test_plain_language.py` (`importer/usage.py` in SCANNED)

## Decisions Made

- The gate answers for the state after the commit, not for the folder: a library or footprint that changed in the folder but is not in the plan counts with the last commit's bytes (new and untracked: not at all, because the commit will not hold it). This is why a deletion whose only user is an uncommitted edit of an unticked library is still refused.
- A footprint that no part links counts as a user of its 3D model (`the footprint X`), so deleting a model that only an orphan footprint links is refused until the footprint goes too; with the footprint in the plan as a deletion it passes.
- `users_after` reads the library folder once per call, so a question about many files costs one pass over Custom/Symbols.

## Deviations from Plan

### Auto-fixed Issues

None needed fixing during the run; the notes below are plan-versus-code differences.

### Plan-versus-code notes (behaviour as planned)

1. **`AtomicFailure.via` added (additive).** `reason_rows` must route a failure of a part with no row "to the row that owns the committed file", but the failure did not say which committed file brought the part in. `via` (a path relative to Custom, empty for a part of a committed library) is set in `_check_linked_symbols` and is `compare=False`, so every existing equality and `len(inspect.signature(_check_linked_symbols).parameters) == 9` still hold.
2. **Layering.** `importer.usage` is allowed `models, kicad_files, sexpr, atomic_check, importer.layout, importer.package` as planned, plus `importer.commit_plan` (for the one `sanitize_line` that cleans control characters out of part names read from files). `importer.commit_gate` gains `importer.layout` and `importer.usage` (not `counts`: it needs no count helper); `importer.pending` and `importer.planner` gain `importer.usage`.
3. **`FileUsers.parts` are display strings** (not `PartRef`s) so `KeptFile.users` of plan 22-07 can take them as they are; `LinkScan.found` keeps `PartRef`.
4. **The reason sentence of a failed check of the deletions** (Git could not list the changes) is an extra `problems` line (`{custom}: the deleted files could not be checked against the parts that use them, because Git could not list the changes. Click Check again to try once more.`) and an extra strip clause `the deleted files could not be checked`; the plan only names the still-used cases.
5. **The planner's `linking_parts` now matches letter case folded** (it matched the exact link before) and counts a repeated Footprint field; `tests/test_shared_footprints.py` and `tests/test_single_footprint.py` pass unchanged.
6. New files are LF; every CRLF file (`commit_gate.py`, `planner.py`, `tests/test_commit_gate.py`, `tests/test_importer_layering.py`) was edited with the Edit tool and is still CRLF.

**Total deviations:** 0 auto-fixed, 6 notes. **Impact:** none on behaviour beyond the additive field.

## Issues Encountered

None.

## Known Stubs

None.

## Next Phase Readiness

- Plan 22-06: `reason_rows(changes, gate)` may return the key `pending.OTHER` also when the plan has no Other files group (a failure with no owning row, a library outside the commit that could not be read, the Symbols folder that could not be listed, a deleted file that no part owns); show those sentences in the strip then. A part row is `not checked` when its key is in `not_checked(changes, gate)`; the sentence of an unreadable library is on the first part row of that library only. `gate.old`/`gate.unchecked` are not reasons (they stay with `old_notes`).
- Plans 22-07 and 22-09: call `users_after` with the planned library bytes (None for a planned deletion) as `overrides` and `skip=(library, part)` of the part being deleted or replaced; read only `in_use`; the refusal at the click is `usage.now_used_text(file_name, users)` and a file that stays names `users.parts` and `users.unread`. A footprint whose only part is the one being deleted shows as no user of its 3D model, so both go when nothing else uses them.
- Plan 22-18 (texts): the sentences are in `usage.py` (`still_used_text`, `now_used_text`, `_list`); the module is in SCANNED.
- Every slow test of the gate takes real git: the 11 new ones run with the rest of `tests/test_commit_gate.py --full` (about 4.5 minutes serial, about 1 minute with `-n 6`).

## Threat Flags

None. No new network endpoint, auth path or schema; the module reads library files of Custom under the existing size and node caps and writes nothing. T-22-07 and T-22-55 are mitigated as the register says (BrokenLink in the one gate; unreadable libraries, footprint files and folders count as users, one test each).

## Follow-up fix: libraries in subfolders of Custom (review finding, T-22-55)

`usage` first read only the files directly in `Custom/Symbols` and `Custom/Footprints/*.pretty`, but a scan of the collection (`library_scanner._walk_matches`, `os.walk`) lists every `*.kicad_sym` and every `.pretty` folder at any depth. A part in `Custom/Symbols/old/X.kicad_sym` or `Custom/Other/X.kicad_sym` that links a footprint was therefore not seen, `in_use` was False and a delete, replace or commit could remove a file it needs.

What changed in `importer/usage.py`:

- One walk of Custom (`_walk`) finds every `*.kicad_sym` and every `*.kicad_mod` whose parent folder is a `.pretty` folder, in any subfolder. Only a folder named `.git` is left out, as the scanner does (its `SKIP_DIRS` apply only at the top of the whole collection, never inside Custom). `symbols_linking`, `footprints_linking_model` and `users_after` all read from it, `overrides` apply to nested paths and to new paths anywhere below Custom, and the commit gate's last-commit state now also covers nested libraries and footprints (`usage.holds_links(rel)` decides which changed paths it reads; the gate no longer uses `kind_of` for that).
- Unread entries: a folder that cannot be listed, a folder reached a second time (identity by device and inode, so a loop ends), a link or junction to a folder (never followed out of Custom, so it is `unread`, never silently ignored) and an entry that cannot be told apart. A Custom folder that does not exist has nothing in it. These folder entries are on every file asked about, for symbol and footprint questions alike. The names are `the Symbols folder`, `the Footprints folder`, `the footprint library {name}` (direct children of Footprints, as before), `the folder {path relative to Custom}` for any other folder.
- Names: a library is its stem; when two libraries share a stem (also an unread one) every one of them is named by its path relative to Custom (`Symbols/old/Atomic_A.kicad_sym`), in `found`, in `unread` and in the display of `FileUsers.parts`. A footprint file is named by its name, or by its path when two footprint files share a name.
- `skip` still has the form `(library, symbol)` and still works for a library directly in Symbols by its stem. It now means one exact file: the stem matches only a file directly in `Custom/Symbols`, and a file anywhere else is skipped only by its exact path relative to Custom as the first element (`("Symbols/old/Atomic_A.kicad_sym", "LM358N")`). A nested library with the same stem and part name is a user.
- A footprint file anywhere below Custom in a `.pretty` folder is found by its link `{pretty stem}:{name}` (`users_after` on a nested footprint path works). Two `.pretty` folders with one name give one link; a part linking it counts as a user of both, which only errs towards keeping a file.
- Not read: a `.kicad_mod` that is not in a `.pretty` folder, as the plan said. A symlinked *file* is read as the scan reads it.

Callers: `planner.linking_parts` only builds warning texts, so it may now name more parts (and a path in brackets when two libraries share a stem); the import's own rules do not change, because `_decide_file` uses the list only in the conflict text and the `install.footprint_shared` warning, and the overwrite or rename answers still come from the user's resolution. The commit gate's atomic check of linked parts still reads only the `Atomic_` libraries directly in `Custom/Symbols` (not part of this fix; the deleted-file rule is what protects files).

Tests (16 new in `tests/test_usage.py`, all fail on the first version: 15 failed against it; 3 new slow ones in `tests/test_commit_gate.py`): a nested symbol library (two depths) that links the footprint; a nested `.pretty` that names the model (inside `Footprints/` and elsewhere); a part in a nested library that links a nested footprint that names the model; a loose `.kicad_mod` outside a `.pretty` folder not read; a nested folder and a nested `.pretty` folder that cannot be listed; a same-stem nested library against `skip` (by stem and by path); two libraries with one stem named by paths; overrides on nested paths (remove, replace, add, damage); `.git` left out; a real folder link (a junction on Windows via `mklink /J`, a symlink elsewhere; the test skips only where the OS refuses) and a folder reached twice (fake folder identity); `holds_links`; the gate refusing a deletion whose only user is in a nested library, judged by the last commit and not counting an untracked one, and a deleted model whose only user is a nested footprint.

For later plans: nothing in the signatures changed. `skip` for a nested library is its path relative to Custom; a library name in `FileUsers.parts`/`unread` may be a path. The unread folder entries can now include `the folder {path}` (and a link to a folder), so a Delete Part or Replace Part dialog text built from `unread` must show them as given.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Self-Check: PASSED

- Created files exist: importer/usage.py, tests/test_usage.py.
- Commits 3b7dff6 and 7c949c9 are on `main` and ancestors of HEAD; `git rev-list --count 82c02ac..HEAD` was 2 before the docs commit.
- Acceptance: `grep -c` of the four functions in usage.py prints 4; `commit.still_used` appears in commit_gate.py; `def _linking_symbols` is gone from planner.py (0); `def reason_rows` and `def not_checked` in pending.py (2).
- Quick gate: 6990 passed, 4 skipped (skip budget 10); after the follow-up fix 7006 passed, 4 skipped; the touched modules with `--full` 588 passed. Slow and plan modules with `--full`: test_usage, test_commit_gate, test_commit_deletions, test_migration_commit, test_pending_git, test_importer_layering, test_plain_language 111 passed; test_commit_changes_git, test_pending_git, test_commit_step, test_commit_panel 238 passed; test_commit_gate serial 42 passed.
