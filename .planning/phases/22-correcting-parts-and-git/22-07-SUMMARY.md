---
phase: 22-correcting-parts-and-git
plan: 07
subsystem: importer
tags: [delete-part, transaction, backup, undo, usage-index, commit-plan, pytest]

requires:
  - phase: 22-05
    provides: importer/usage.py (users_after, FileUsers.in_use, now_used_text), the deleted-file rule of the commit gate
  - phase: 22-02
    provides: counts.names, the Commit Changes plan shape (CommitFile.deleted)
provides:
  - applier.run_ops, the install's transaction for any operation list (preflight, load check, last question, backups, writes, deletes, check, undo)
  - FileOp kind delete, InstallResult.removed, plan.KeptFile
  - importer/delete_part.py (Qt-free) - plan_delete, apply_delete, delete_commit_plan and every sentence of UI-SPEC section 8
  - commit_plan.build_commit_plan turns InstallResult.removed into deleted CommitFile entries
affects: [22-09, 22-18, 22-19, replace-part, delete-part-window]

actuals:
  tokens: 31400
  tasks: 3
  commits: 3
  # tokens: chars/4 over git diff 869f6ec..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "One transaction for every file operation of Custom: run_ops owns the guard (any Exception is undone and reported, an interrupt is undone and re-raised)"
    - "The last question is asked in before_first_write, before the backup folder is made, so a refusal leaves no backup folder and no changed file"
    - "Names from links and parts are only compared with exact folder listings; no path is ever built from them"

key-files:
  created:
    - kicad_lib_manager/importer/delete_part.py
    - tests/test_delete_part.py
    - tests/test_delete_part_git.py
  modified:
    - kicad_lib_manager/importer/plan.py
    - kicad_lib_manager/importer/applier.py
    - kicad_lib_manager/importer/verify.py
    - kicad_lib_manager/importer/commit_plan.py
    - kicad_lib_manager/importer/migration/applier.py
    - tests/test_install_apply.py
    - tests/test_commit_plan.py
    - tests/test_importer_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "A library in a subfolder of Custom/Symbols is deleted from by its exact path (skip = path relative to Custom); a library outside Custom/Symbols is refused in plain words; never a same-named part in another file"
  - "A footprint or 3D model that cannot be read in full stays (the footprint's models are then unknown, so they stay too); the kept line names the unread library or folder as given"
  - "When the footprint stays, its 3D model stays too and is listed as kept (users are the same parts, or `the footprint X` when no part links it any more)"
  - "A link or junction anywhere on the way to a file refuses the whole delete (plan time and again in run_ops); a path with .. is refused for a delete even when it lands inside Custom"
  - "uncommitted is True unless the last commit holds the very same text of the part (same block); no usable Git, or Custom not a repository of its own, counts as uncommitted"

patterns-established:
  - "OpsResult(ok, issues, touched, removed, backup_dir, gate, housekeeping, notes, warnings): a failure carries every line in issues, a success keeps the parts apart for the caller"
  - "DeleteResult.issues[0] is the line to show: delete.in_use_now / delete.stale (warning, refusals), delete.failed (error, the sentence of UI-SPEC section 8), delete.done (success)"

requirements-completed: [PART-02]

coverage:
  - id: D1
    description: "Deleting LM324N from a library of two parts removes its symbol, leaves every other byte of the library, deletes its own footprint and 3D model, and a commit of the result with the proposed message holds one changed and two deleted files, on real git"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_delete_part_git.py#test_delete_part_and_commit_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "Library edit is byte-exact for first, middle and last of three parts, LF and CRLF, with and without a BOM; the only part deletes the library file (D-15)"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_delete_part.py#test_deleting_one_of_three_parts_keeps_every_other_byte"
        status: pass
      - kind: unit
        ref: "tests/test_delete_part.py#test_deleting_the_only_part_deletes_the_library_file_too"
        status: pass
    human_judgment: false
  - id: D3
    description: "Files other parts use stay and the plan names those parts; unreadable libraries, folders and footprints keep the footprint and model; a user added after the question stops the delete before the backup folder exists"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_delete_part.py (shared footprint, derived part, other letter case, damaged, over the cap, folder that cannot be listed, Symbols folder that cannot be listed right before the write, a file that gained a user)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every changed or deleted file is in the backup first, byte for byte, and a failure injected at each write and each delete (and a failed restore, a locked file, a wrong result) puts everything back"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_install_apply.py (delete tests) and tests/test_delete_part.py#test_a_failure_at_any_step_puts_every_file_back_and_says_so"
        status: pass
    human_judgment: false
  - id: D5
    description: "Nothing outside Custom is written or deleted: links, junctions, .. paths, path characters in links and model paths are refused or never matched"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_install_apply.py (link_refused, path_outside_custom) and tests/test_delete_part.py (path characters, model path that leaves the model folder, junction library, junction footprint folder)"
        status: pass
    human_judgment: false
  - id: D6
    description: "The wording of the question, refusals, kept lines, status rows and failure of UI-SPEC section 8 is read by the owner in the window"
    verification: []
    human_judgment: true
    rationale: "The sentences are module constants and tested word for word, but how they read in the Delete Part window is for plan 22-18 and the owner's hand check"

duration: about 60min
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 869f6ec8a5e7670c56689e5763eba033a756cbe8
plan_head_after: 5dd3e294aa301a2939ebd67e44c8257fcf9c0515
---

# Phase 22 Plan 07: Delete One Part Safely, Below the Window Summary

**importer/delete_part.py decides what goes and what stays (symbol always; footprint and 3D model only when nobody else uses them and everything could be read; the library file when it was the last part), does it as one backed-up transaction through the new applier.run_ops that asks the users again before the backup folder is made, and hands the result to the Commit step with the message `Remove LM324N from Atomic_Amplifier_Operational`.**

## Performance

- **Duration:** about 60 min
- **Completed:** 2026-12-07
- **Tasks:** 3 (tracer, hardening, every case)
- **Files modified:** 12 (3 created, 9 modified)

## Accomplishments

- `applier.run_ops` (the install's transaction for any operation list) with the delete step: freshness, link refusal, retry for a locked file, undo from the backup copy under the on-disk spelling; `apply_plan` is now a thin caller of it and behaves as before (all existing install tests unchanged and green).
- `plan_delete`, `apply_delete`, `delete_commit_plan` and the UI-SPEC section 8 sentences as module constants and small functions (plain-language scan now reads the module).
- `build_commit_plan` turns `InstallResult.removed` into deleted entries (strays: `commit.unknown_file`; outside Custom: `commit.outside_custom`), for Replace Part (22-09).
- 74 tests without git, 2 on real git (delete, then commit: one changed, two deleted files), 22 new cases of the transaction in test_install_apply and 5 of the commit plan in test_commit_plan.

## Task Commits

1. **Task 1: Tracer, LM324N deleted with its footprint and 3D model, backed up, committed on real git** - `912c8f9` (feat)
2. **Task 2: The delete step can be trusted** - `01f689e` (feat)
3. **Task 3: Every delete case** - `5dd3e29` (feat)

The tracer gate (auto, automated-only verify) was re-run end to end before Task 2: `test_delete_part_git`, `test_install_apply`, `test_install_e2e`, `test_importer_layering` with `--full`: 109 passed, 1 skipped.

## Signatures for plans 22-09 and 22-18

```python
# importer/plan.py
FileOp(kind, path, data=None, source=None, base_sha256=None, listed_path=None)   # kind "delete": base_sha256 required, no data, no source (ValueError otherwise)
InstallResult(..., removed: tuple[Path, ...] = ())                                # deleted files, never in touched
KeptFile(kind, name, path, users, new_name="", unread=())                         # kind "footprint"|"model"; name: footprint name or model file name; users: display strings; unread: as given by usage

# importer/applier.py
DELETE_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.3, 0.35)    # also the migration's
link_on_path(path, custom_dir) -> bool                 # shared with the migration
run_ops(layout, ops, *, library, backup_root=None, progress=None,
        before_first_write=None,   # () -> Issue | None; an Issue refuses, nothing written, no backup folder
        load_check=None,           # (pre_images: dict[int, bytes|None]) -> list[Issue]; any ERROR refuses
        check=None,                # () -> list[Issue]; any ERROR undoes everything
        txn=None, unexpected_text=..., failed_text=...) -> OpsResult
OpsResult(ok, issues, touched, removed, backup_dir, gate, housekeeping, notes, warnings)
# Order inside: preflight, load_check, stale-name recheck, before_first_write, backups, writes (plan order), deletes (plan order),
# check + verify.deleted_files_gone, undo. Issue codes: install.in_use, install.link_refused, install.still_there,
# install.delete_failed (plus the existing install.stale_plan, install.path_outside_custom, install.rolled_back, install.rollback_failed)

# importer/verify.py
deleted_files_gone(ops) -> list[Path]        # the delete ops' files that are still on disk

# importer/delete_part.py (Qt-free)
plan_delete(layout, rel_path, part, *, git=None) -> DeletePlan | Issue     # rel_path: library file relative to Custom, under Symbols (subfolders allowed)
apply_delete(plan, *, backup_root=None, progress=None) -> DeleteResult
delete_commit_plan(result, *, today=None) -> CommitPlan                    # message supplied, pending False
DeletePlan(layout, library, rel_path, part, ops, rows, kept, last_part, remaining, uncommitted, footprint, model, library_path, remaining_names, models, skip)
DeleteRow(what, where, path)        # what: Symbol | Footprint | 3D model | Library file; where relative to the library folder, posix
DeleteResult(ok, plan, removed, issues, backup_dir, written)
# sentences: lead_text, last_part_text, PLACED_PARTS_TEXT, BACKUP_NOTE, COMMITTED_NOTE, NOT_COMMITTED_NOTE, STATUS_DELETING,
# not_in_text, base_of_text(part, names, action="deleted"), not_own_text, link_text, unreadable_text, repeated_text, changed_text,
# kept_text(item, repo_root), deleted_banner, deleted_summary(deleted, kept, backup), library_status_text(plan), delete_failed_text(plan, reason), delete_message(plan)
```

`DeleteResult.issues[0]` is the line for the window: `delete.in_use_now` (warning, `Another part now uses {file}. Nothing was changed. ...`), `delete.stale` (warning, the file that changed), `delete.failed` (error, the failure sentence of UI-SPEC section 8; the raw applier lines follow it), `delete.done` (success banner text). `plan_delete` refusals are `Issue`s with codes `delete.not_found`, `delete.not_own`, `delete.base`, `delete.repeated`, `delete.link`, `delete.unreadable` (the last is ERROR, the others WARNING).

## Decisions Made

See key-decisions. Two points later plans must keep:

- A subfolder library is deleted from by its exact path: pass `rel_path` as the disk spells it (`plan.rel_path` returns it). For a library directly in Symbols `usage` skips by stem; for a nested one by the path relative to Custom.
- The question (22-18) must run `plan_delete` **off the GUI thread**: it walks all of Custom (`usage.users_after`) and reads the library, footprint and model files; `apply_delete` walks Custom a second time in `before_first_write`.

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **delete_part.py is LF, not CRLF.** The plan says CRLF; the execution rules say new files are LF. The three new files are LF. Existing CRLF files were edited with the Edit tool only and are still CRLF.
2. **run_ops has two extra keyword parameters** beyond the plan's list: `load_check` (the install's kicad-cli check, which the plan names as the "optional load check" but not in the signature) and the sentence stems `unexpected_text` / `failed_text` (so the install keeps `The install failed (...)` and Delete says `The delete failed (...)`). `run_ops` also owns the exception guard that `apply_plan` had; `apply_plan` and `_transaction(plan, backup_root, progress)` are thin callers (`_transaction` lost its `txn` parameter; no test used it). `_make_folders` and `_write` keep their first parameter named `plan` (a test calls `_make_folders(plan, ...)`); they now take anything with `.layout`.
3. **`verify.deleted_files_gone(ops)` returns the paths still there**, not Issues; the applier words them as `install.still_there`, so the three codes the acceptance greps look for all live in applier.py.
4. **`importer.commit_plan` and the delete commit plan are built separately.** Task 1 needed `delete_commit_plan` before Task 2 touched `build_commit_plan`, so delete_part.py builds its own `CommitFile` list; Task 2 added the `result.removed` handling to `build_commit_plan` (used by Replace in 22-09). A path in `removed` that is also in `touched` is reported as `commit.unknown_file` (not silently skipped).
5. **`tests/test_plain_language.py` gained `importer/delete_part.py` in SCANNED** (one line, additive; the plan lists only the layering test, but 22-18 relies on the scan reading these sentences).
6. **Layering:** `importer.delete_part` is registered with exactly the plan's list; `importer.applier` needed no new allowed import (`importer.layout` was already there). `MODEL_DIR_VAR` from `importer.plan` replaces `atomic_check.CUSTOM_MODEL_PREFIX` so `atomic_check` is not imported.
7. **Migration applier:** `_link_on_path` is gone (now `install_applier.link_on_path`), and `_DELETE_RETRY_DELAYS` is `install_applier.DELETE_RETRY_DELAYS`; its own `_delete_with_retry` and codes are unchanged.
8. **Beyond the plan:** several models of one footprint are all handled (`DeletePlan.models`, `model` is the first); the model of a staying footprint is listed as kept; a footprint that cannot be read stays with its models (`unread=("the footprint X",)`); the stale refusal of `apply_delete` names the file that changed.

### Auto-fixed Issues

None needed fixing during the run (a first draft of two own tests had wrong expectations and was corrected before any commit).

**Total deviations:** 0 auto-fixed, 8 notes. **Impact:** none on behaviour beyond the additive items.

## Issues Encountered

None. Residual window, by design of the plan: the users are asked again before the backup folder is made, and the freshness hashes are checked again right before each unlink, but a part that links a footprint in the few milliseconds between the second question and the unlink is not seen (the other party would have to write a library file in that window; the files are in the backup).

## Known Stubs

None.

## Threat Flags

None. No network endpoint, auth path or schema; T-22-13 (links only matched against exact listings, run_ops refuses links, junctions, `..` and anything resolving outside Custom), T-22-14 (backups first, undo, retries, a failure injected at every write and delete) and T-22-15 (users asked again in before_first_write) are mitigated and tested as the register says.

## Next Phase Readiness

- Plan 22-09 (Replace): `run_ops` takes any op list, `FileOp("delete", ...)` is backed up and undone with the writes, `InstallResult.removed` reaches `build_commit_plan`, `KeptFile.new_name` is free for the file Replace writes beside the old one, `delete_part.base_of_text(part, names, "replaced")` gives the Replace sentence.
- Plan 22-18 (window): show `plan.rows`, `kept_text(item, plan.repo_root...)` lines (`kept_text(item, plan.layout.repo_root)`), `lead_text`, `PLACED_PARTS_TEXT`, `last_part_text`, `BACKUP_NOTE` plus `COMMITTED_NOTE` or the amber `NOT_COMMITTED_NOTE` (the window adds the warning sign), and after the job `deleted_banner`, `deleted_summary(n, k, backup)`, `library_status_text(plan)`; the failure dialog is `result.issues[0].text`.
- `unread` entries can be `the folder {path}`; they are shown as given by `kept_text`.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Self-Check: PASSED

- Created files exist: importer/delete_part.py, tests/test_delete_part.py, tests/test_delete_part_git.py.
- Commits 912c8f9, 01f689e and 5dd3e29 are on `main` and ancestors of HEAD; `git rev-list --count 869f6ec..HEAD` was 3 before the docs commit.
- Acceptance: `grep -c` of plan_delete/apply_delete/delete_commit_plan in delete_part.py prints 3; `def run_ops` in applier.py 1; `^class KeptFile` in plan.py 1; the three install.* codes appear in applier.py; `removed` in commit_plan.py; `is the base of` in delete_part.py 1; `eol` in tests/test_delete_part.py (parametrized, not slow).
- Plan automated commands: task 1 `test_delete_part_git test_install_apply test_install_e2e test_importer_layering --full` 109 passed, 1 skipped; task 2 `test_install_apply test_install_e2e test_install_gate test_install_verify test_commit_plan test_migration_apply test_case_sensitive_install --full` 245 passed, 1 skipped; task 3 `test_delete_part test_usage test_importer_layering` 146 passed (with test_plain_language).
- Wider `--full` run of everything the applier and commit plan feed: `tests/test_migration_*.py test_commit_deletions test_commit_step test_pending_git` 346 passed.
- Quick gate: 7190 passed, 4 skipped (skip budget 10).
