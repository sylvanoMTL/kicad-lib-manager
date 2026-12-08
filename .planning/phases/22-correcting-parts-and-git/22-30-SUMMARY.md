---
phase: 22-correcting-parts-and-git
plan: 30
subsystem: pull-after-a-cut-off
tags: [git-pull, crash-recovery, index-lock, commit-step, delete-part, migration, git-menu]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "the update in two steps and pullfiles (22-28), the one answer to 'is the library being read' (22-29), 22-REVIEW-2.md, 22-REVIEW-UI-2.md"
provides:
  - "pullfiles.UpdateFiles.arrived: which files of an update are already there, told by content; the next Pull finishes one that was cut off"
  - "gitops.look_at_locks, drop_left_over, clear_left_over: a lock Git left behind no longer blocks Custom"
  - "gitops.without_empty_entries: one rule for Commit Changes and Pull about entries of Git's list without work of the user"
  - "Pull is never greyed out by an earlier answer"
  - "tests/test_pull_cut_off.py (the process is really ended) and tests/test_owner_steps.py (steps 5 to 12 of plan 22-23)"
affects: [22-23]

actuals:
  tokens: 30000
  tasks: 2
  commits: 2
plan_head_before: 20ed47fa457df3f9ec1585418c411b3a50b4ff28
plan_head_after: fd2e82ba3918d6d916f72cc38f309958ee5bc871

tech-stack:
  added: []
  patterns:
    - "no note about a running update: the next Pull reads the files and Git's list and decides from their content"
    - "the lock Git itself leaves is the only sign that a write was cut off; it is removed after what it explains is put right"

key-files:
  created:
    - tests/test_pull_cut_off.py
    - tests/test_owner_steps.py
  modified:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/pullfiles.py
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/procs.py
    - kicad_lib_manager/importer/applier.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/importer/pending.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - kicad_lib_manager/resources/guide/git-menu.pic
    - CLAUDE.md
    - tests/README.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md

key-decisions:
  - "Files that are already there get the incoming entry in Git's list and stay; the undo is used only for a file Git had begun or removed"
  - "A lock counts as left over after 3 minutes, when it did not change between two looks, Windows opens it for the app alone and no git.exe of this user that started before it still runs"
  - "A missing file or the beginning of a new version counts as Git's unfinished write only while such a lock is there"
  - "A commit never takes an unfinished file: it refuses and names it, and a commit without it puts it back"
  - "A failed scan after a migration ends the wait; the next Generate Tables in that window scans again first"

patterns-established:
  - "a crash test: the app's own function runs in a child inside a Windows job object, waits at one exact moment and is ended there"

requirements-completed: []

coverage:
  - id: D1
    description: "After a Pull that was ended at any of the played moments the next Pull ends on the new state with nothing left in git status"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_the_next_pull_goes_on"
        status: pass
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_a_pull_that_puts_a_cut_off_one_right_can_be_cut_off_too"
        status: pass
    human_judgment: false
  - id: D2
    description: "What the user saves or commits after the cut is kept, and Pull still works"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_a_user_who_commits_the_files_of_the_cut_off_pull_can_still_pull"
        status: pass
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_what_the_user_saves_after_the_cut_stays"
        status: pass
    human_judgment: false
  - id: D3
    description: "A left-over lock is cleared by Pull and by a commit; a lock that may have an owner stays"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_a_lock_that_may_have_an_owner_stays"
        status: pass
      - kind: integration
        ref: "tests/test_pull_cut_off.py#test_a_commit_never_takes_a_file_git_had_only_begun_and_clears_the_lock"
        status: pass
    human_judgment: false
  - id: D4
    description: "The owner's steps 5 to 12 can be pressed in order as written"
    verification:
      - kind: automated_ui
        ref: "tests/test_owner_steps.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "The sign-in at GitHub in the installed app"
    verification: []
    human_judgment: true
    rationale: "No test reaches a network; plan 22-23 has the owner's check"

duration: 85min
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 30: Findings of the Second Review Summary

**A Pull that is cut off is finished by the next one. No note is kept: the app tells every file by its content and gives Git's list the entries of the files that are already there.**

## Performance

- **Duration:** 85 min
- **Started:** 2026-12-08T14:32:33Z
- **Completed:** 2026-12-08T15:57Z
- **Tasks:** 2
- **Files modified:** 28

## The findings

Every finding was reproduced: the new or extended test was run on a copy of the code at 20ed47f and failed there.

| Finding | What changed | Test that failed before |
|---|---|---|
| 22-REVIEW-2 CR-01 | `UpdateFiles.arrived` and `_take_over`: a file that holds the incoming version gets the incoming entry and stays. A path both sides changed to the same content and mode, or both deleted, is left out of the same-file rule | `test_pull_cut_off.py::test_the_next_pull_goes_on` (all 14 cases), `test_a_user_who_commits_the_files_of_the_cut_off_pull_can_still_pull`, `test_what_the_user_saves_after_the_cut_stays` |
| WR-01 | closed by the same change: `press Git > Pull again` is true now | `test_gitsync_pull.py::test_a_file_still_held_while_the_update_is_undone_*` (extended by that second Pull) |
| WR-02 (and 22-REVIEW-UI-2 WR-02) | one rule, `gitops.without_empty_entries`, for Commit Changes and Pull. Delete Part and Replace clear the entries they cause, in the same step | `test_entries_without_work_of_the_user_stop_no_pull`; two tests of `test_correct_and_commit_git.py` (replace and delete of a part another tool had marked) |
| WR-03 | the calls in the folder of a combine get `-c safe.directory=<that folder>` | `test_gitsync_pull.py::test_both_sides_are_combined_where_git_trusts_custom_only_through_a_setting` |
| WR-04 | one step when an existing `.gitattributes` changes or goes | `test_gitsync_pull.py::test_new_files_follow_the_rules_for_line_ends_that_come_with_them` |
| WR-05 | the library file stays in the commit when a part of the last commit is missing from the library | `test_delete_part_git.py::test_a_part_renamed_after_its_commit_can_be_deleted_and_committed` |
| WR-06 | left-over locks are cleared before a Pull or a commit writes; plain sentences otherwise | `test_a_lock_that_may_have_an_owner_stays`, `test_a_commit_never_takes_a_file_git_had_only_begun_and_clears_the_lock` |
| IN-01 | the merge in that folder gets `-c core.hooksPath=<the resolved folder of Custom>`. A post-merge script still runs twice: there is a note in the code why | `test_gitsync_pull.py::test_a_script_in_a_folder_of_custom_that_is_not_committed_can_still_refuse` |
| IN-02 | `_drop_old_asides` at the start of a combine: own prefix only, older than a day | `test_a_combine_that_was_cut_off_leaves_nothing_for_good` |
| 22-REVIEW-UI-2 WR-01 | `_on_scan_error` ends the wait; the next Generate Tables of that window scans again | `test_main_window_reads.py::test_a_scan_that_fails_after_a_migration_ends_the_wait_for_it` |
| 22-REVIEW-UI-2 IN-01 | Pull stays enabled after an answer of 0, with a tip about the last check | `test_owner_steps.py` (it stopped at step 11: Pull was greyed out) |

## What `merge --ff-only` accepts

Tried on scratch repositories with Git 2.56.1, with both values of `core.autocrlf` and the same answers:

| Git's list | On the disk | Answer |
|---|---|---|
| the incoming entry | anything | accepted; the file is left as it is, also a missing one |
| the old entry | the old version, or no file | accepted; the new version is written |
| the old entry | the incoming version | refused |
| no entry | a copy of an added file | refused |
| no entry | the old version (`D ` and `??`) | refused |
| another entry | no file (`AD`) | refused when the update adds that path |
| any entry of a path outside the update | anything | accepted and kept |

So the app changes only Git's list, with `update-index --index-info` for single paths: the incoming entry for a file that holds the incoming version (a rename by letter case and a file that becomes a folder included), the old entry for a file that holds the old one. Nothing is deleted or written for these. The undo is used only for a file Git had begun or removed: it goes back to its old version and Git writes it anew. Content that is neither version is never touched. When Git's list already has the incoming entry, the update passes around it and it stays as a change on top.

## Where the process is really ended

The app's own Pull runs in a child process inside a Windows job object. "App" ends that process alone, and Git finishes its step by itself. "All" ends every process of it.

| Moment | Ended | The next Pull |
|---|---|---|
| while Git writes the new files (step 1) | app; all | finishes the update |
| between the two steps | app | finishes the update |
| while Git replaces files (step 2) | app; all | app: says there is nothing to pull, Git had finished; all: finishes the update |
| in the middle of one file | all | puts that file back first, then finishes the update |
| right before the branch moves (Git holds the locks of the branch) | all | clears those locks, finishes the update |
| while the combining commit is made | all | combines again; a day later the old folder goes |
| only Git, in the middle of one file, the app lives | Git | the same Pull undoes everything at once and leaves no lock; the next one finishes |
| the next Pull itself, before it removes the lock, before it writes Git's list, before it starts Git | all | the third one finishes the update |

Each of the first five rows ran for an update that moves forward (with Windows line ends) and for a combine. All combinations of kind and line ends passed once while the fix was made; the kept tests leave out the ones that go through the same code.

After a Pull that ended everything, the app has to wait until the lock is three minutes old. Until then it says that another program is using Custom and to wait a few minutes.

## When a left-over lock is removed

Only when all of this is true: it is older than 3 minutes; its time did not change between two looks half a second apart; Windows opens it for the app alone; no `git.exe` of this user that started before the lock was made still runs. Each file is looked at once more directly before it is deleted. It happens right before the first write of a Pull or a commit, never when the state is only read: reading works with a lock (the tests read Custom with one). Looked at are the locks of Git's list, HEAD, the branch, its tracking branch and the packed branches. On other systems than Windows nothing is removed and the sentence says what to do.

## The states this adds, and what happens when the process ends in them

| State | When the app ends there |
|---|---|
| unfinished files put back, lock still there | the next Pull finds less to put back and goes on |
| lock removed, Git's list not yet written | every file holds one whole version, which the next Pull recognises |
| Git's list has the incoming entries, the branch has not moved | the next Pull finds nothing to prepare and moves forward |
| `_migration_scan_failed` (memory only) | gone with the app; the next start scans |

## The owner's steps 5 to 12

Played in order with the real main window, real scans, the real import window and a local bare repository: every item was enabled when its step came, every sentence was the one the steps announce, and no message box appeared. Two things differ from the hand test: a script that waits stands in for the sign-in window of step 6, and in step 9 the corrected package differs by itself, so no word is typed into Description.

## Task Commits

1. **Task 1: the next Pull goes on** - `cbc5fb3` (fix)
2. **Task 2: the other findings** - `fd2e82b` (fix)

## Tests

- Task 1's modules with `--full` (and six more): 1160 passed, 1 failed (`test_commit_step.py::test_index_lock_reported`, a pinned raw message); changed, then green.
- Task 2's modules with `--full` (and five more): 1049 passed, 1 failed (a quote in the User Guide); corrected, then green with its module.
- Quick gate on the final code: 8893 passed, 4 skipped.
- On the final code with `--full` too: `test_pull_user_files.py` 116 passed; `test_commit_changes_git`, `test_main_window_commit_button`, `test_replace_git`, `test_import_dialog_replace` and `test_collection_git` 94 passed.
- **The full suite was not run**: the owner wants it once, in plan 22-23. Slow tests this plan can affect and that did not run here: `test_migration_commit`, `test_migration_full`, `test_migration_precheck`, `test_commit_gate`, `test_commit_gate_panel`, `test_commit_deletions`, `test_files_never_taken`, `test_line_ends_git`, `test_atomic_uat`, `test_history`, `test_gitconfig`, and the slow tests of `test_import_dialog` and `test_main_window_delete`. `test_commit_step`, `test_gitops` and `test_pending_git` ran on the code of Task 1; Task 2 changed only a setting list in `gitops.GitContext` there.

## Pinned tests and sentences changed

- `IN_USE`: `(or wait a moment)` is now `(or wait a few minutes)`, in three tests and the UI-SPEC: after a cut-off a moment is not enough.
- `test_commit_step.py::test_index_lock_reported`: the plain sentence before any write instead of Git's message after `git add`.
- `test_gitsync.py`: `update-index` is in `APPLY_SUBCOMMANDS`, with two forbidden forms; the stand-in answers the files of this side with their ids.
- `test_gitstate.py` (one test) and `test_main_window_pull.py` (two): Pull is enabled after an answer of 0, with the new tip.
- `test_correct_and_commit_git.py`: two tests are stricter (no entry of Git's list is left).
- `test_importer_layering.py`: `applier` may use `gitops`, `commit_step` may use `pullfiles`.
- New sentences, marked in 22-UI-SPEC.md: an earlier step that was cut off (Pull and commit), a commit that holds a file of a cut-off Pull, the failed scan after a migration, the tip of Pull.
- The picture of the Git menu in the User Guide was made again: Pull is no longer grey there.

## Deviations from Plan

**1. [Rule 2 - Missing critical] A commit never takes a file Git had only begun**
- **Issue:** clearing the lock for a commit would have let the user commit half a library, and then no Pull could repair it
- **Fix:** the commit refuses and names the file; a commit without it puts it back
- **Commit:** cbc5fb3

**2. [Rule 2 - Missing critical] Git ended while the app lives**
- **Issue:** the undo took the half-written file for a save of the user and left the lock
- **Fix:** a Git that ends with an error code and no word counts as ended, like the time limit
- **Commit:** cbc5fb3

**3. [Rule 1 - Bug] A change that was marked for a commit and then undone (`MM`)**
- **Issue:** the library file after Delete Part of a marked part is such an entry; it is the same fault as WR-02
- **Fix:** the same rule covers it
- **Commit:** cbc5fb3

**4. Files outside the plan's list:** `procs.py` (the two questions to Windows), `importer/applier.py` (the one place Delete and Replace share).

**Total deviations:** 3 auto-fixed (2 missing critical, 1 bug). **Impact:** a Pull and a commit start two more short Git processes.

## What remains

- A library the user edits after the cut, and that the update changes too, is the normal same-file case: Pull names it and changes nothing.
- A power cut can leave a file of the right length with other content than was written (zero bytes). It is neither version, so it counts as the user's and is named. This was not played.
- The lock does not tell which Git step was cut off. After a cut-off commit, a file the user deleted and the update changes comes back with the update; no content is lost.
- A `git.exe` that runs all the time (Git's file watcher) keeps an old lock from being removed. The sentence says to close other Git programs or restart Windows.
- `-c safe.directory` was tried with Git 2.56.1 only.

## Issues Encountered

`cbc5fb3` alone fails `tests/test_importer_layering.py`: the two new imports were not in its list, and that module is not among the task's commands. `fd2e82b` corrects it. Nothing was pushed by this plan.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

Plan 22-23 can be repeated: its Task 1 (full suite, scan, build) on this code, then the owner's check.

## Self-Check: PASSED

`tests/test_pull_cut_off.py` and `tests/test_owner_steps.py` exist; `cbc5fb3` and `fd2e82b` are in the history of `main`.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*
