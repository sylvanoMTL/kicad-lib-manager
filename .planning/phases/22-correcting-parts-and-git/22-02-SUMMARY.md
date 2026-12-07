---
phase: 22-correcting-parts-and-git
plan: 02
subsystem: git
tags: [git-status, pending-changes, commit-plan, parts, ties, commit-message, pytest]

requires:
  - phase: 22-01
    provides: gittexts (UNFINISHED_STEP, NOT_A_REPOSITORY, GIT_NOT_FOUND), counts (plural, names), the SCANNED list of the plain-language scan
  - phase: 06-commit-step
    provides: CommitPlan, probe_commit, run_commit and the atomic gate that judge the plan this module builds
provides:
  - kicad_lib_manager/importer/pending.py, what is not committed in Custom by part (read_pending, classify, pending_commit_plan, pending_message and the tie helpers)
  - gitops.StatusEntry and gitops.status_changes (one status call with the code of every path)
  - CommitPlan.pending and commit_plan.kind_of
  - tests/gitfixtures.make_new_collection, write_atomic_part and plan_of (the owner's hand-test case on real git)
affects: [22-03, 22-04, 22-05, 22-06, 22-08, commit-changes-window, commit-changes-button, replace-part, delete-part]

actuals:
  tokens: 17600
  tasks: 2
  commits: 4

tech-stack:
  added: []
  patterns:
    - "classify(entries, work, head, ...) is a pure function over status entries and two readers; read_pending only gathers the bytes"
    - "A file is found by comparing link text with the paths git listed (letter case folded), never by joining the text onto a folder"
    - "A plan built from git status carries pending=True, so the commit step reads status once instead of asking Git about every file"

key-files:
  created:
    - kicad_lib_manager/importer/pending.py
    - tests/test_pending.py
    - tests/test_pending_git.py
  modified:
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/importer/commit_plan.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/migration/commitplan.py
    - tests/gitfixtures.py
    - tests/test_gitops.py
    - tests/test_importer_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "Parts whose changes are in the same .kicad_sym are tied (never separated in this phase); a footprint or 3D model two parts share does not tie them and is committed with whichever of them is ticked"
  - "A part owns its library file, the footprint its Footprint field names (own or the nearest extends ancestor) and that footprint's ${CUSTOM_3DMODEL_DIR} model, but only when git listed those paths; a changed or removed part also owns the footprint and model its last committed version linked when git lists them as deleted"
  - "A folder git lists with a trailing slash (a repository inside Custom) goes to PendingChanges.problems only and never into other_files or a plan"
  - "The generated message lists body lines adds first, then updates, then removals (the UI-SPEC example order), and names the README before the other files"

patterns-established:
  - "pending_commit_plan(changes, keys, other, message=None): keys are (library file rel, part name) pairs, other is a bool for the Other files group"
  - "gitfixtures.make_new_collection(root, autocrlf=False, commit_first=True) -> (GitRepos, collection root) builds the owner's case with the app's own create_collection"

requirements-completed: [GIT-01]

coverage:
  - id: D1
    description: "The owner's acceptance case on real git: in a new collection whose first commit holds LM358N_NOPB, the later imports LM324N (same library file) and MCP1703T-1202E_CB read as two added parts, LM358N_NOPB is not listed, and a commit of the two ticked parts holds exactly their six files (with core.autocrlf false and true)"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_pending_git.py#test_hand_test_case_is_read_by_part_and_committed"
        status: pass
      - kind: integration
        ref: "tests/test_pending_git.py#test_first_commit_on_a_branch_without_commits"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every uncommitted path of Custom is under the part that owns it, shared between named parts, or in Other files; changed, removed, emptied and renamed parts, layout-only changes, shared footprints, hostile link text and unreadable libraries are decided as the plan lists"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_pending.py#test_every_path_git_lists_is_somewhere"
        status: pass
      - kind: unit
        ref: "tests/test_pending.py (51 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The proposed commit message follows UI-SPEC section 3 rule by rule (single sentence, names up to 3 and 72 characters, counts, one body line per part, the other files line, no trailers, control characters cleaned)"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_pending.py#test_the_full_example_of_the_ui_contract"
        status: pass
      - kind: unit
        ref: "tests/test_pending.py#test_a_longer_name_list_falls_back_to_counts_at_73_characters_and_not_at_72"
        status: pass
    human_judgment: false
  - id: D4
    description: "A pending plan starts no git process per file in probe_commit and run_commit; a file that changes after the read is caught by the stale rule and nothing is committed; an unfinished Git step refuses the read with its plain sentence"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_pending_git.py#test_a_pending_plan_reads_status_once_and_never_asks_for_a_file"
        status: pass
      - kind: integration
        ref: "tests/test_pending_git.py#test_a_file_that_changes_after_the_read_commits_nothing"
        status: pass
      - kind: integration
        ref: "tests/test_pending_git.py#test_an_unfinished_git_step_refuses_the_read"
        status: pass
    human_judgment: false

duration: 29min
completed: 2026-12-07
status: complete
commits: 4
plan_head_before: 7d50af4e625bcb4a3cc677ddede8982d1a0c600d
plan_head_after: a9c9355e552d9601e3b923f263e5b98216a79211
---

# Phase 22 Plan 02: What Is Not Committed, by Part Summary

**importer/pending.py turns one `git status --no-renames` of Custom into added, changed and removed parts with their library, footprint and 3D model files, ties by library file, the Other files group, the proposed commit message and the CommitPlan the existing commit step runs; the owner's LM324N and MCP1703T-1202E_CB case commits exactly its six files on real git.**

## Performance

- **Duration:** 29 min
- **Started:** 2026-12-07T14:41:56Z
- **Completed:** 2026-12-07T15:10:25Z
- **Tasks:** 2
- **Files modified:** 11 (3 created, 8 modified)

## Accomplishments

- `gitops.status_changes` returns `StatusEntry(code, path)` for every path in git's order with one process (`status --porcelain=v1 -z --untracked-files=all --no-renames`), so a rename is a removed and an added path.
- `read_pending` finds git, refuses a Custom that is not a repository of its own (`gittexts.NOT_A_REPOSITORY`) and an unfinished step or unmerged codes (`gittexts.UNFINISHED_STEP`), reads the status once, and hands `classify` the bytes. Added, changed and removed parts, derived symbols, renames, emptied and deleted libraries, header-only and line-ending-only changes, and files that belong to no part are all decided in `classify` without git.
- `pending_commit_plan` builds the plan the commit step runs (exact paths, removed files marked deleted, each path once, `pending=True`); `CommitPlan.pending` makes `_dirty_before` empty and `_identical_to_head` one `status_entries` call instead of one `cat-file` per file.
- `pending_message` implements the message rules of UI-SPEC section 3, including the full example, and cleans control characters in every name.
- The owner's hand-test case passes on real git with `core.autocrlf` false and true; the first commit of a branch with no commit works with all parts at once.

## Task Commits

1. **Task 1: Tracer, the owner's hand-test case on real git** - `14692d7` (feat)
2. **Task 2: Every kind of change reads as the right part** - `b059c1a` (test)
3. Follow-ups found by the quick gate: `800d5fa` (test: keep test_pending.py clear of the repository-data audit), `a9c9355` (fix: the plan's label from `collection.OWN_DIR`, not a Custom literal)

The tracer gate (auto, automated-only verify) was re-run end to end after Task 1: 89 tests passed (`test_pending_git`, `test_gitops`, `test_importer_layering`, `test_migration_commit` with `--full`) before Task 2 began.

## Public names of importer/pending.py (plans 22-04 to 22-08 use these)

```python
ADDED, CHANGED, REMOVED = "added", "changed", "removed"
PartKey = tuple[str, str]   # (library file path relative to Custom, part name)

@dataclass(frozen=True)
class PendingFile: rel, display, path, kind, status, sha256     # rel posix under Custom; display "Custom/<rel>"; sha256 "" when removed
@dataclass(frozen=True)
class PendingPart: library, rel_path, name, status, files       # files: library file first, then footprint, then model; key -> (rel_path, name)
@dataclass(frozen=True)
class PendingChanges:
    repo_root, custom_dir, parts, other_files, problems         # parts sorted by library, part (no case), then spelling; problems: tuple[str]
    count -> int; is_empty -> bool; part(key) -> PendingPart | None
    ties() -> tuple[frozenset[PartKey], ...]                    # only groups of 2+ parts in one .kicad_sym
    tied_with(key) -> tuple[PartKey, ...]                       # the other parts of the same library file, in part order
    shared_with(key, rel) -> tuple[str, ...]                    # names of the OTHER parts that list file rel (case ignored)
    tie_note(key) -> str                                        # the muted tie sentence, "" for a part alone in its file

read_pending(repo_root, *, git=None, cancelled=None) -> PendingChanges | Issue
classify(entries, work, head, custom_dir, repo_root=None, digest=None) -> PendingChanges   # pure; work/head: rel -> bytes | None
pending_commit_plan(changes, keys, other, *, message=None) -> CommitPlan | None            # other: bool (tick of the Other files group)
pending_message(changes, keys, other) -> str                                               # "" when nothing is ticked
linked_toggle_note(name, others, ticked) -> str                                            # the live note after a tick moves tied parts
```

`read_pending` Issue codes: `git.not_found` (text `gittexts.GIT_NOT_FOUND`), `pending.not_repository`, `pending.unfinished_step`, `pending.cancelled`, `git.failed`. Also new: `gitops.StatusEntry(code, path)`, `gitops.status_changes(ctx, repo)`, `commit_plan.kind_of(rel)`, `CommitPlan.pending`.

Measured time of `read_pending` on the hand-test fixture (real git, Windows, about 10 git processes): 421 ms with `core.autocrlf` false, 390 ms with true; git start-up dominates (one `status`, one `cat-file` for the one changed library, six `rev-parse` for the unfinished-step markers). Plan 22-08 must call it off the GUI thread.

## Files Created/Modified

- `kicad_lib_manager/importer/pending.py` - the module above (Qt-free, imports gitops, gittexts, counts, kicad_files, sexpr, atomic_check, collection, models, importer.commit_gate, commit_plan, package)
- `kicad_lib_manager/gitops.py` - `StatusEntry`, `status_changes`
- `kicad_lib_manager/importer/commit_plan.py` - `CommitPlan.pending`, `kind_of` (moved from the migration)
- `kicad_lib_manager/importer/commit_step.py` - `_dirty_before` and `_identical_to_head` for a pending plan
- `kicad_lib_manager/importer/migration/commitplan.py` - imports `kind_of`
- `tests/gitfixtures.py` - `make_new_collection`, `write_atomic_part`, `plan_of`, `AMPLIFIER_LIBRARY`, `REGULATOR_LIBRARY`
- `tests/test_pending.py` (51 tests, quick), `tests/test_pending_git.py` (9 tests, slow), `tests/test_gitops.py` (status_changes, `GIT_MODULES`), `tests/test_importer_layering.py` (`importer.pending`), `tests/test_plain_language.py` (`SCANNED`)

## Decisions Made

- Ties by library file only, as research Open Question 2 resolved; `PendingChanges.ties()` returns frozensets of keys, so the window never offers a half tick. The gate judges whole library files, so an unticked part that shares a file with a ticked failing part is still judged: this is the reason the tie exists.
- A part claims a footprint or model only when git listed that exact path (compared with letter case folded); nothing is joined from link text and no folder is listed on disk, so the traversal link `Atomic_Footprints:..\..\Symbols\x` resolves to no file (T-22-03).
- The proposed message is built whole by `pending_message` and stored in `CommitPlan.message`, so `default_message` returns it unchanged and the existing parent preview follows its subject.
- Other-file names in a message: README first, then by name; two files with one name (two `.gitkeep`) are shown with their folder; mixed statuses give `Update {n} collection files`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Two repository audits failed on the new test and module**
- **Found during:** quick gate after Task 2
- **Issue:** `tests/test_corpus_audit.py` read `REPO / "Custom"` in test_pending.py as a path from the repository root to Custom; `tests/test_custom_literals.py` read `vendor="Custom"` in pending.py as the Custom literal that must live only in collection.py.
- **Fix:** scratch paths written as `Path("scratch/lib/Custom")`; `vendor=OWN_DIR`.
- **Files modified:** tests/test_pending.py, kicad_lib_manager/importer/pending.py
- **Verification:** both audits and the quick gate green
- **Committed in:** `800d5fa`, `a9c9355`

### Plan-versus-code notes (behaviour as planned)

- New files are LF (the orchestrator's instruction), although the plan said "CRLF like its folder" for pending.py; every existing file edited kept its CRLF (edited with the Edit tool only).
- The plan's `PendingFile(rel, display, path, kind, status, sha256)` is kept; `display` is `Custom/<rel>` (relative to the library folder, as the commit step shows it).
- `classify` takes `custom_dir`, `repo_root` and an optional `digest` besides the two readers, because each PendingFile needs its path and content hash; the tests pass dict `.get` as the readers.
- `pending.py` imports the private `commit_gate._footprint_text` (plan 22-05 moves it to `importer/usage.py`; change the import then).
- A nested repository (an entry ending with a slash) is listed in `problems` only, not in `other_files`, because it is never committed from here; `is_empty` ignores `problems`.
- `tests/gitfixtures.py` gained `write_atomic_part` and `plan_of` beside `make_new_collection` (the parts the case needs and the plan of the first commit); `make_new_collection(commit_first=False)` leaves LM358N_NOPB uncommitted for the unborn-branch test.
- `importer/pending.py` was added to `GIT_MODULES` in tests/test_gitops.py (the forbidden-constant scan) and to `SCANNED` in tests/test_plain_language.py; the `EXPECTED_ALLOWED` set is unchanged.

**Total deviations:** 1 auto-fixed (Rule 1) plus the notes above. **Impact:** none on behaviour.

## Issues Encountered

None beyond the two audits above. A first attempt to append the `status_changes` tests with a script wrote NUL characters (backslash escapes were expanded by the tool's shell); the file was restored with `git checkout -- tests/test_gitops.py` (only my own uncommitted edit) and the tests added with the Edit tool.

## Known Stubs

None.

## Next Phase Readiness

For plans 22-03 to 22-08 and the later Git plans:

- Call `read_pending` off the GUI thread (about 0.4 s of mostly process start-up); the count of `Commit Changes (n)` is `PendingChanges.count`, the button shows when `not is_empty` (parts or other files).
- Rebuild the plan and the message on every tick change with `pending_commit_plan(changes, keys, other)` and `pending_message(changes, keys, other)`; the window enforces ties with `tied_with(key)` and `linked_toggle_note(name, other_names, ticked)`. `pending_commit_plan` does not expand ties itself.
- Run the gate on the plan the window builds: `probe_commit(plan, ...)` and `run_commit(plan, ...)` work unchanged (verified on real git, also first commit on a branch with no commit). Reason rows per part map `AtomicFailure(library, part, ...)` to `PendingPart.library` and `.name`.
- Not done here (a later plan): Pitfall 8, a ticked deletion of a footprint or 3D model that a remaining part still links is not blocked by the gate (RESEARCH Open Question 6 says add the check); a model whose footprint is unchanged and unlisted, but whose own file changed, is an Other file (a part claims files only through footprints git lists).
- `PendingFile.sha256` is computed at read time for every listed file, models included; the stale rule compares it at commit time. A very large collection of changed models costs one read each.
- In tests: `gitfixtures.make_new_collection` and `write_atomic_part` build atomic parts that pass the gate (Footprint `Atomic_Footprints:<name>` and a linked existing `.step`); mark any test that uses them `@pytest.mark.slow`.

## Threat Flags

None. No new network endpoint, auth path or schema; the module reads files git itself listed and the existing path-limited commit writes them.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Self-Check: PASSED

- Created files exist: importer/pending.py, tests/test_pending.py, tests/test_pending_git.py.
- Commits 14692d7, b059c1a, 800d5fa, a9c9355 are on `main` and ancestors of HEAD.
- Quick gate: 6908 passed, 4 skipped (skip budget 10). Plan modules with `--full`: 323 passed (test_commit_step, test_commit_deletions, test_commit_plan, test_migration_commit, test_gitops, test_pending_git, test_pending, test_importer_layering).
