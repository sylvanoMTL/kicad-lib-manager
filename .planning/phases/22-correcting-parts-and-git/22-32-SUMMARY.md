---
phase: 22-correcting-parts-and-git
plan: 32
subsystem: git-and-undo
tags: [line-ends, undo, pull, migration, data-safety, plain-language]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "Undo This Commit and the move forward it shares with Pull (22-31), the files of an update told by content (22-28, 22-30), Commit Changes (22-04)"
provides:
  - "gitops.same_as_last_commit: Git itself says which listed files a commit would find nothing new in"
  - "gitsync.uncommitted: one answer for files in the way, with its own sentence for files a .gitignore rule hides"
  - "gitundo: the kind already_undone, and the effects SHARED and UNREAD for parts that only use a file that goes back"
  - "Commit Changes opens for a Custom on no branch with nothing to commit (PendingChanges.no_branch)"
affects: [22-23]

actuals:
  tokens: 29000
  tasks: 2
  commits: 2
plan_head_before: 2c1b9083261265e2c26c2f392d34a9dfb375ce5c
plan_head_after: 808d89e02d4ad81c6aeb4f0c910452b39234e3b2

tech-stack:
  added: []
  patterns:
    - "what Git would store is asked with hash-object and compared with the id in the last commit, never guessed from lengths or forms"

key-files:
  created: []
  modified:
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/pullfiles.py
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/gitundo.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/importer/pending.py
    - kicad_lib_manager/importer/usage.py
    - kicad_lib_manager/importer/migration/precheck.py
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/delete_part_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py

key-decisions:
  - "Git is asked with hash-object and not with the review's git diff: git diff takes the lock of Git's list for a moment when it finds such a file, and the app's reads take no lock"
  - "A file a filter program works on is never called unchanged, so the question starts no program"
  - "After an undo or a Pull the app makes Symbols and Footprints again when Git removed them; the rule for what a collection is stays as it was, because an import needs the folders too"
  - "A Custom on no branch whose main is behind the remote's main is still refused (D-15 of Phase 6); its sentence names a Git tool outside the app instead of Pull, which needs a branch"

patterns-established:
  - "a file is read before and after Git is asked about it, so a save in between is never taken for what Git judged"

requirements-completed: []

coverage:
  - id: D1
    description: "A file Git would store unchanged stops no Pull, undo, commit or migration, under autocrlf true and input, eol=lf, and with both kinds of line ends"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_only_what_git_would_store_unchanged_is_left_out"
        status: pass
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_a_file_that_differs_only_in_its_line_ends_stops_nothing"
        status: pass
      - kind: integration
        ref: "tests/test_migration_commit.py#test_libraries_with_other_line_ends_are_migrated_committed_and_come_back"
        status: pass
    human_judgment: false
  - id: D2
    description: "A real edit is still listed and still protected, whatever its line ends"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_other_line_ends_hide_no_work_of_the_user"
        status: pass
      - kind: integration
        ref: "tests/test_git_undo.py#test_a_library_that_only_has_other_line_ends_stops_no_undo_and_a_real_edit_does"
        status: pass
    human_judgment: false
  - id: D3
    description: "The undo names every part that changes, says when nothing is left to undo, and its advice works"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo.py"
        status: pass
    human_judgment: false
  - id: D4
    description: "A Custom on no branch with nothing to commit can be switched to main in the app"
    requirement: "GIT-03"
    verification:
      - kind: automated_ui
        ref: "tests/test_commit_changes_git.py#test_a_custom_on_no_branch_with_nothing_to_commit_can_be_switched_to_main"
        status: pass
    human_judgment: false
  - id: D5
    description: "Whether the longer sentences of the undo are clear to the owner"
    verification: []
    human_judgment: true
    rationale: "Plan 22-23 has the owner's check in the installed app"

duration: 45min
completed: 2026-12-09
status: complete
---

# Phase 22 Plan 32: Findings of the Third Review Summary

**Git itself now says whether a listed file holds anything to commit, so other line ends block no Pull, undo, commit or migration. The undo names every part it changes, and its advice leads somewhere.**

## Performance

- **Duration:** 45 min
- **Started:** 2026-12-09T01:57Z
- **Completed:** 2026-12-09T02:42Z
- **Tasks:** 2
- **Files modified:** 30

## One row per finding

| Finding | What became of it |
|---|---|
| WR-01 line ends block Pull, undo and commit | Fixed. `gitops.same_as_last_commit` asks Git for the id it would store the file under and compares it with the last commit. Pull and the undo take such a file for the old version |
| WR-02 undoing an undone commit | Fixed: `Nothing to undo: the files already have their earlier version.`, as information |
| WR-03 advice that removes a newer part | Fixed in both sentences and in the guide: import the part again (or delete an imported one) comes first. Undoing later commits comes second and says that what they added goes away too |
| WR-04 another part changes in silence | Fixed: `{part} gets the earlier footprint` or `3D model` in the question, and a line in the result. A library that cannot be read is named as such |
| WR-05 advice leads to a greyed-out item | Fixed: Commit Changes opens with nothing to commit while Custom is on no branch, and offers Switch to main. One case remains, see Left open |
| WR-06 the migration asks to delete a good library | Fixed: it uses the rule of Commit Changes, and `or delete` is gone. The migration, its commit and the undo of that commit were played with such files |
| WR-07 the app no longer opens an emptied Custom | Fixed: `Symbols` and `Footprints` come back empty after an undo or a Pull. Opening the folder and importing a part were played |
| IN-01 an undo brings back a link to a missing model | Not in this plan; in `deferred-items.md` |
| IN-02 a hidden file cannot be committed | Fixed for the undo and for Pull: `Move or rename it` |
| IN-03 a script that refuses without a word | Fixed: the sentence names it as a possible cause |
| IN-04 an undo is not recorded in the parent repository | Not in this plan; in `deferred-items.md` |
| IN-05 two sentences that are not always true | Fixed: the undo is promised only where Git is new enough; `the oldest commit here` |

## No real edit is taken for a line-end difference

- The review's comparison was run again with the new code: 18 combinations of settings, 121 files each, compared with what `git add` records. No edit was hidden and no file stayed stuck. The answer was the same as that of `git diff` in every case.
- A small form stays in the suite: six settings, ten kinds of files (both kinds of line ends, binary, single carriage returns, an edit that is exactly as long as a line-end change).
- Git checks each file again before it replaces it, as before.

## Task Commits

1. **Task 1: one answer to "does this file differ for Git?"** - `f4a0429` (fix)
2. **Task 2: the undo says what is true and what helps** - `808d89e` (fix)

## Tests

- Task 1's modules and `test_gitops` with `--full`: 623 passed. 41 tests of the import window about committing: passed.
- Task 2's modules, `test_commit_changes_git` and `test_usage` with `--full`: 1020 passed.
- Nine more modules the change touches, with `--full`: 652 passed and 1 failed. That one pinned the old answer of WR-02; it was changed and passes.
- Quick gate on the final code: 8927 passed, 4 skipped.
- **Not run:** the full suite (plan 22-23). `test_pull_cut_off` and `test_pull_user_files` ran with Task 1, not again after Task 2 added the two folders to the shared move forward.

## Pinned tests changed

- `test_gitops.py`: `hash-object` joins the allowed subcommands (never with `-w`).
- `test_git_undo.py`, `test_git_undo_cut_off.py`, `test_commit_step.py`: the changed sentences, and the new answer after an undo Git completed alone.
- `test_line_ends_git.py`: a test name and two comments said that Git does not convert a file with both kinds of line ends. It does; the assertions are the same.

## Deviations from Plan

1. **`hash-object` instead of `git diff`** (the review's proposal was a hint). `git diff` briefly locks Git's list when it finds such a file.
2. **[Rule 1 - Bug] A second circle beside WR-05.** When main is behind the remote's main, Commit Changes sent the user to Pull, and Pull sent them back. The sentence names a Git tool outside the app now.
3. **[Rule 1 - Bug] The wrong file was named** when a hidden file stands where a folder is wanted. The file that has to move is named now.
4. **CLAUDE.md was not changed**, although the plan lists it: the executor may not change that file on the word of another agent. See Left open.
5. **Files outside the plan's list:** `gitsync.py`, `main_window.py`, `importer/usage.py`. `collection.py` did not need a change.

**Impact on plan:** none on its scope. Each fix stays within the scenario of its finding.

## Left open

- **CLAUDE.md describes five things as they were:**
  - Commit Changes: the item stays enabled with nothing to commit while Custom is on no branch.
  - Undo This Commit: the new sentences, the rows for parts that share a file, `Nothing to undo`, and the oldest instead of the first commit.
  - Pull: `gitops.other_line_ends` is now `gitops.same_as_last_commit` and holds for every line-end setting; the sentence for hidden files; `Symbols` and `Footprints` come back empty.
  - Delete Part: the second form of the note for a committed part.
  - Migration: it leaves out the files Commit Changes leaves out.
- **Custom on no branch while its main is behind the remote's main** has no way inside the app (`deferred-items.md`).
- **After Switch to main the trees can show the older parts** until a Rescan (`deferred-items.md`).
- With a filter program set for a library, a file with other line ends stays listed, so that no program is started to find out.

## Known Stubs

None.

## User Setup Required

None.

## Self-Check: PASSED

The named files exist, and both commits are in the history of `main`. Nothing was pushed, and no test used the network.

## Next Phase Readiness

Plan 22-23 can be repeated: its Task 1 on this code, then the owner's check. No button, title or sentence its steps name has changed, so its step list stays as it is.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-09*
