---
phase: 22-correcting-parts-and-git
plan: 28
subsystem: pull-undo-and-remote-counts
tags: [git-pull, git-push, undo, data-safety, process-tree, git-lfs, remote]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "Check Remote, Push and Pull (22-14 to 22-17), the remote settings (22-13), the importer's transaction (22-07, 22-27), the code review 22-REVIEW.md"
provides:
  - "pullfiles.py: whose content a file of Custom holds during a Pull (old version, update, user) and an undo that never touches the user's"
  - "fsutil.put_back: the one rule of every undo of import, replace, delete, migration and atomic fixes; fsutil.atomic_write_bytes(guard=...) looks again before every attempt"
  - "gitsync._combine: the combining commit is made in a folder outside Custom"
  - "gitsync._add_new_files: the files an update adds are written before Git checks and replaces the others"
  - "procs.run_to_end: a time limit that ends the whole process tree (a Windows job object); used by Pull and by every commit"
  - "true counts after the remote was changed, removed or set again"
affects: [22-29, 22-23]

actuals:
  tokens: 102000
  tasks: 2
  commits: 3
plan_head_before: fa6ea1ca1f989b1c799d85082caabade2e519954
plan_head_after: 9947edd8e777387bd0ecfdedb3d7c5a4dc7ceabc

tech-stack:
  added: []
  patterns:
    - "after another program may have saved a file, the file is told by its content (Git ids, hashes), never by a status or an exit code"
    - "the last look at a file is made directly before the one system call that replaces or deletes it, and again after every wait"
    - "a Git step that can take files back is run in a folder of its own, never in the user's"

key-files:
  created:
    - kicad_lib_manager/pullfiles.py
    - tests/test_pull_user_files.py
    - tests/test_undo_user_files.py
  modified:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gitconfig.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/procs.py
    - kicad_lib_manager/fsutil.py
    - kicad_lib_manager/atomic_fixes.py
    - kicad_lib_manager/importer/applier.py
    - kicad_lib_manager/importer/migration/applier.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/importer/replace.py
    - kicad_lib_manager/importer/plan.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/git_step_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/README.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - .planning/phases/22-correcting-parts-and-git/deferred-items.md

key-decisions:
  - "A finished update is never taken back: Git moves the branch last, so a file that differs after it was saved by somebody since"
  - "The combining commit is made in a temporary folder joined to the same repository, because git merge in Custom resets every tracked file when it fails; the user's scripts for a commit run there"
  - "The undo writes each file back itself (read, compare, one replace) instead of git checkout, which overwrites whatever a file holds"
  - "A file that is missing is put back also when the app did not delete it: no content is at risk and the original belongs there"
  - "Without a note of what the remote holds the Commit step gives no number (Custom has commits that wait)"
  - "Another address drops the old tracking branches with remote remove and remote add, except while Custom is on no branch, where the remote's main can be the only main"

patterns-established:
  - "a test of every moment: the same three files, the same user actions, at each step of a write, judged by one rule"

requirements-completed: []

coverage:
  - id: D1
    description: "What the user saves, makes or deletes at any moment of a Pull is on the disk afterwards, and the answer names it"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_pull_user_files.py#test_what_the_user_saves_survives_at_every_moment"
        status: pass
      - kind: integration
        ref: "tests/test_pull_user_files.py#test_a_combine_that_fails_never_takes_back_a_file_that_has_nothing_to_do_with_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "The undo of an import, a replace, a delete, a migration and an atomic fix keeps a save of another program and names it with the backup folder"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_undo_user_files.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "A Pull and a commit always end at their time limit, with everything they started, and leave no lock"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_pull_user_files.py#test_an_update_ended_in_the_middle_is_undone_and_leaves_no_lock"
        status: pass
      - kind: integration
        ref: "tests/test_gitops.py#test_a_commit_whose_script_never_ends_stops_at_the_limit_and_leaves_no_lock"
        status: pass
    human_judgment: false
  - id: D4
    description: "A rename by letter case only is taken over and can be undone; files Git LFS keeps elsewhere are refused before the first write"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_a_rename_by_letter_case_only_is_taken_over_with_the_new_spelling"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_an_update_with_files_git_lfs_keeps_elsewhere_is_refused_before_the_first_write"
        status: pass
    human_judgment: false
  - id: D5
    description: "The counts of Push, Check Remote and the Commit step are right after the remote was changed, removed, set again or made anew, and after a commit made during a push"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_after_the_remote_was_removed_and_set_again_only_the_new_commit_waits"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_a_commit_made_while_the_push_runs_is_neither_sent_nor_counted_as_sent"
        status: pass
    human_judgment: false
  - id: D6
    description: "Check Remote, Push and Pull against a real https host with its sign-in"
    verification: []
    human_judgment: true
    rationale: "No test reaches a network; the owner's hand test (22-23) covers the sign-in"

duration: 181min
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 28: Review Findings in Check Remote, Push and Pull Summary

**After Git has run, a file of Custom is changed only while it holds exactly what this update put there. Finished updates stay, failed ones are undone file by file around the user's saves, and the same rule covers every undo of the importer.**

## Performance

- **Duration:** 181 min
- **Started:** 2026-12-08T09:30:29Z
- **Completed:** 2026-12-08T12:32:04Z
- **Tasks:** 2
- **Files modified:** 41

## The findings

All eight, and the importer case, were reproduced: the new tests were run on a copy of the code at fa6ea1c and failed there.

| Finding | Reproduced | What changed | Test |
|---|---|---|---|
| CR-01 | yes, all three scenarios; in 33 of the 89 cases of the final matrix the user's save was gone, 75 of the 89 failed in some way | `pullfiles.UpdateFiles` tells the old version, the update's and the user's content apart by Git id. Git refused: no undo, the sentence about files that are not committed. Finished: the update stays, the save is an uncommitted change on top, second line. Halfway: only files that hold the update go back, the others stay and are named | `test_pull_user_files.py::test_what_the_user_saves_survives_at_every_moment` and the tests below it |
| WR-05 | yes, with the LFS pointer text, for added, changed and deleted files (no git-lfs program needed) | `gitops.lfs_files` (filter setting or pointer text on either side), own sentence before the first write | `test_gitsync_pull.py::test_an_update_with_files_git_lfs_keeps_elsewhere_is_refused_before_the_first_write` |
| WR-07 | yes: limit 2 s, the old runner returned after 8.2 s and the script still wrote its file | `procs.run_to_end` for a Pull (its reads too) and for commit, switch, add and reset | `test_pull_user_files.py::test_a_script_that_never_ends_*`, `test_procs_stream.py::test_the_time_limit_of_run_to_end_ends_everything_the_child_started`, `test_gitops.py::test_a_commit_whose_script_never_ends_stops_at_the_limit_and_leaves_no_lock` |
| WR-04 | yes, and for a file that becomes a folder and the reverse | what the same update deletes never stands in its own way; one file with two spellings is one file in the undo | `test_gitsync_pull.py`: `test_a_rename_by_letter_case_only_*`, `test_the_undo_of_a_rename_by_letter_case_*`, `test_a_file_that_becomes_a_folder_and_the_reverse` |
| WR-06 | yes, both scenarios | another address drops the old tracking branches; Check Remote, Push and Pull set the tracking branch to what the remote said; a new branch counts every commit; the Commit step gives no number when nothing is known | `test_gitsync_git.py`: six tests from `test_after_the_address_changed_to_an_empty_repository_push_counts_every_commit` on; `test_commit_step.py::test_ahead_counts_and_not_pushed_lines` |
| WR-10 | yes, with insteadOf and pushInsteadOf | own sentence that names the setting to remove | `test_gitsync_git.py::test_an_https_address_that_a_setting_rewrites_to_ssh_is_named_as_that` |
| WR-11 | yes | `config --get-urlmatch credential.helper <address>` | `test_gitconfig.py::test_a_sign_in_helper_set_for_the_host_only_is_found` |
| IN-01 | yes, with a pre-push script that commits | Push writes the commit down, sends `<commit>:refs/heads/<branch>` and reports it; newer commits still wait | `test_gitsync_git.py::test_a_commit_made_while_the_push_runs_is_neither_sent_nor_counted_as_sent` |
| Importer undo (deferred in 22-27) | yes, for import, replace, delete and migration | `fsutil.put_back`; the answer names the file and the backup folder | `test_undo_user_files.py` (39 tests, 31 failed before) |

`merge --abort`: Git refuses it when a file of the merge was saved meanwhile and leaves the merge open. It is no longer needed, because no merge is ever open in Custom.

## The moments the test plays

Three files (one the update changes, one it adds, one it deletes), two actions of the user (save, also as a new file; delete), two kinds of update (move forward, combine). 89 cases. After each: the user's bytes are on the disk, the user's other changed, untracked and ignored files are as they were, every other file of the update is of one version, the answer is true and names the file, and no lock, open step or extra folder is left.

| Moment | Changed file | Added file | Deleted file |
|---|---|---|---|
| after the checks | nothing written, named | nothing written, named | nothing written, named |
| while both sides are combined | nothing written, named | nothing written, named | nothing written, named |
| as the update starts | Git refuses, named | Git refuses, named | Git refuses, named |
| while Git adds the new files | new files taken back, named | update stays, save on top | new files taken back, named |
| before Git replaces a file | new files taken back, named | update stays, save on top | new files taken back, named |
| while Git replaces files (after this one) | update stays, save on top | update stays, save on top | update stays, save on top |
| the same, and then Git fails | undone around the save | undone around the save | undone around the save |
| in a post-merge script | update stays, save on top | update stays, save on top | update stays, save on top |
| during the undo | undone around the save | undone around the save | undone around the save |

Further tests: a save before each single read of the undo, a save while the undo waits for a held file, Windows line ends, an ignored file that appears at the last moment, a commit or a branch switch by another program, a save that is the beginning of the new version.

## What remains possible

- **Our own undo and the importer:** between the last look at a file and the one call that replaces or deletes it. Measured: 0.3 ms, at most 1 ms.
- **Inside Git, for a file the update replaces or deletes:** Git checks all these files and then writes them. Measured with 3 libraries of 0.5 MB: 13 to 17 ms. Before the new files went first, 300 new models made this 2.0 s, because libraries are written last. An update that *changes* hundreds of large files still has the longer window (2.1 s for 300 files of 1 MB).
- **Inside Git, for a file the update adds:** a file of exactly that new name, made by the user while Git writes the new files (2 s for 300 models), is overwritten. This also goes for the few files left to the last step.

## Further cases of the same cause, closed here

- **Git itself, in a combine:** when `git merge --no-ff` cannot finish, it resets every tracked file and brings back what it had noted at its start. A save of a file that has nothing to do with the update was destroyed. Reproduced with a file held open by another program.
- A file the ignore rules hide was overwritten without a word when it appeared after the checks.
- The user's save of any other file during a failed Pull was reported as damage that could not be put back.
- The importer, the migration and the atomic fixes waited up to a second for a file another program held, then overwrote or deleted what that program had just saved. Not only in the undo, also in the write itself.
- The atomic fixes had the same undo.
- Ending a commit at its time limit would have left Git's lock file and blocked Custom, so it is removed.
- A file goes back with the line ends it had: with the other ones `git status` would show it as changed.
- A commit another program made right after the update was called a failed update.

## Task Commits

1. **Task 1: a Pull and the importer's undo never take a save** - `8c48dc8` (fix; WR-04 is in it too, because the undo has to know two spellings)
2. **Task 2: true counts and answers** - `3904ce0` (fix)
3. **Two test changes after the first full run** - `9947edd` (test)

## Tests

- Task 1 command, `--full`: 536 passed.
- Task 2 command, `--full`: 1032 passed.
- Quick gate: 8805 passed, 4 skipped.
- Full suite on the final code: 9483 passed, 5 skipped.
- An earlier full run had one failure (`test_git_state_changes_only_after_click`, below) and reported a change of the real app state: two saved scans written at 12:04 and 12:07. No test writes there, and the second full run reported nothing, so the app was probably used meanwhile.

## Pinned argument lists, tests and sentences changed

**Argument lists**

- `APPLY_SUBCOMMANDS`: `merge, checkout, update-ref, reset` is now `merge, reset, update-ref, read-tree, worktree`. `merge` in Custom is only `--ff-only --no-overwrite-ignore <id>`; `checkout` and `merge --abort` are gone; `update-ref` only touches `refs/remotes/origin/<branch>`.
- New exact lists `ASIDE_SUBCOMMANDS` (the folder of a combine) and `OWN_INDEX_SUBCOMMANDS` (a temporary index), never started in Custom.
- `gitops.ALLOWED_SUBCOMMANDS`: `check-attr` added (reads only).
- Push: no `-u`, and `<commit>:refs/heads/<branch>` instead of the branch name. `gitconfig.link_branch` writes the link.
- Sign-in helper: `--get-urlmatch credential.helper <address>` instead of `--get credential.helper`. Setting a remote may also ask `symbolic-ref`.

**Tests whose expectation changed**

- `test_gitsync_pull.py`: `test_failure_after_the_branch_moved`, `test_a_commit_another_program_made_meanwhile_*` (a finished update stays), `test_a_script_that_refuses_the_combining_commit_*` (asked before Custom is touched), `test_a_failure_of_each_undo_step_*` (the steps it broke are gone; `test_an_update_that_stopped_right_before_the_branch_moved_is_undone` covers the index, `test_a_file_still_held_*` a held file), `test_an_abort_that_fails_*` removed, because there is no abort any more.
- `test_gitsync.py`: the Pull stand-in has real files; the same five contracts.
- `test_gitsync_git.py::test_push_creates_the_branch_on_an_empty_remote_and_links_it` had pinned `Pushed 0 commits`, which was WR-06.
- `test_delete_part.py`, `test_install_apply.py`, `test_migration_apply.py`: one test each treated content the app had not written as its own damage; it is now kept and named. One stand-in got the `guard` argument.
- `test_commit_step.py::test_ahead_counts_and_not_pushed_lines`: no number without a note of the remote.
- `test_import_dialog.py::test_git_state_changes_only_after_click` watches every started process instead of `subprocess.run`.
- `test_layering.py`, `test_help_dialog.py`, `test_git_surfaces.py`, `test_plain_language.py`: the new module and sentences.

**Sentences** (marked in 22-UI-SPEC.md): new ones for a file that changed during the update (complete, undone, halfway), for Git LFS, for a rewritten address, for a file kept by the importer's undo, and the step line `Combining the changes of both sides...`. `UPDATE_HALFWAY_BRANCH` and `UPDATE_HALFWAY_OPEN` became one sentence about another program that moved Custom.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] The combining commit is made outside Custom**
- **Found during:** Task 1, while checking what Git does to files on its own
- **Issue:** Git's own combine resets every tracked file when it fails
- **Fix:** `_combine` runs it in a temporary folder (`worktree add`), then Custom moves forward as usual. A post-merge script of the user runs there too, and again in Custom. A script that needs untracked files of Custom does not find them there
- **Commit:** 8c48dc8

**2. [Rule 2 - Missing critical] New files first, and a look after every wait**
- **Issue:** Git's window grew with the size of the update; the importer's retry overwrote fresh saves
- **Fix:** `_add_new_files`; `guard` in `fsutil.atomic_write_bytes`
- **Commit:** 8c48dc8

**3. [Rule 1 - Bug] Files outside the plan's list**
- `fsutil.py`, `atomic_fixes.py`, `importer/migration/applier.py`, `delete_part.py`, `replace.py`, `plan.py`, `import_dialog.py`, `main_window.py` carry the importer's rule and its answers.

**Choice where the plan left room:** the plan's rule puts a missing file back only when the step deleted it. A file that vanished after the app wrote it is put back too, as the review proposes for Pull: nothing can be lost by it.

**Total deviations:** 3 auto-fixed (2 missing critical, 1 bug). **Impact:** a Pull that combines starts about ten more short Git processes.

## Issues Encountered

- One run of the matrix lost an added file once. The cause was the test: copies of its sample repository shared one hooks folder, so a deleting script of another case ran. Each copy has its own now.
- `main` was pushed to GitHub from the editor at 12:07 while the first full run was going (the editor's own Git log shows it), so `8c48dc8` and `3904ce0` are public already. The later commits are not.
- `8c48dc8` alone fails `tests/test_layering.py` (the new module was not in its list); `3904ce0` fixes it.

## Known Stubs

None.

## Deferred

In `deferred-items.md`: the undo of Pin Atomic Libraries in KiCad and the write of the library lists do not look at the file again right before they write. Both make a backup first and refuse while KiCad (or the project) is open.

## User Setup Required

None.

## Next Phase Readiness

Ready for 22-29 (the findings of the UI review), then 22-23 again (the owner's check). Worth a look there: a Pull with both sides changed, and one with a library saved in KiCad meanwhile.

## Self-Check: PASSED

The three created files exist, and `8c48dc8`, `3904ce0` and `9947edd` are in the history of `main`. The verify commands of both tasks and the full suite ended with exit code 0. No command of this plan pushed anything, and no test used the network.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*
