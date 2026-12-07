---
phase: 22-correcting-parts-and-git
plan: 17
subsystem: ui
tags: [git, pull, combine, undo, atomic-rule, pyside6, plain-language, pytest]

requires:
  - phase: 22-16
    provides: gitsync.pull (move forward), APPLY_SUBCOMMANDS, gitops.merge_base/ahead_behind/changed_between/unmerged_paths, _rescan_own, GitStepDialog.add_result_line, locked_file fixture, second_clone
provides:
  - gitsync.overlap, the combine (one commit "Combine changes from {host}"), the update judged from what Custom is now, and the undo to the commit recorded before the first write
  - APPLY_SUBCOMMANDS merge, checkout, update-ref, reset, each only in exact forms (_check_apply_args)
  - outcome kinds SAME_FILE, NO_IDENTITY, UPDATE_HALFWAY (BOTH removed); the sentences of UI-SPEC 4 and 4b for them
  - after a Pull that changed files: the atomic-rule line and the wrong-checkout sentence (step window and log)
  - User Guide Pull row and paragraphs, CLAUDE.md Pull and Wrong checkout, UI-SPEC 4b without the interim rows
affects: [22-18, git-menu, scan]

actuals:
  tokens: 40500
  tasks: 2
  commits: 3
  # tokens: chars/4 over git diff 154ed58..a0e8157 (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A finished update is judged from Custom itself (branch on the new commit, no unfinished step, every path of the update equal to it), never from Git's exit code; anything else is undone against the commit recorded before the first write"
    - "Real-Git failure injection through a runner that wraps subprocess.run: act around one call (hold a file, damage a file, make the call fail) and compare full snapshots"

key-files:
  created: []
  modified:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/git_step_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - tests/syncfixtures.py
    - tests/test_gitsync.py
    - tests/test_gitsync_pull.py
    - tests/test_main_window_pull.py
    - tests/test_git_step_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "Combine only when no file overlaps; any common path refuses (also both sides deleting the same file, the strict reading)"
  - "The undo goes to the recorded commit; the branch is moved back only from a commit this Pull made (the remote's, or a commit with parents recorded+remote); when it cannot be moved back the files are left as the newer commit holds them"
  - "The success of an update whose Git exit code was not 0 carries a second amber line; Git ignores a post-merge hook's exit code, so that case is a plain success"
  - "Files marked for a commit refuse a combine (Git refuses to combine with them) with their own sentence; a move forward is unaffected"

requirements-completed: []  # GIT-03 is shared with 22-22 and 22-23: it is marked complete when the last of them finishes

coverage:
  - id: D1
    description: "Both sides changed different files: Pull combines them in one new commit (two parents, message Combine changes from {host}), the user's commits keep their ids, unrelated uncommitted and untracked work stays, the result says how many commits and files and points to Push"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_different_files_changed_on_both_sides_are_combined_in_one_new_commit, #test_a_folder_renamed_on_one_side_with_a_new_file_added_in_it_on_the_other_combines_without_a_conflict, #test_an_unrelated_uncommitted_edit_and_an_untracked_file_stay_through_a_combine"
        status: pass
    human_judgment: false
  - id: D2
    description: "The same file changed on both sides (letter case, file against folder, deletion against change, rename names) changes nothing, names the file and tells a KiCad user the next step; no conflict mark reaches a file; no Git name and email, or a file marked for a commit, refuses a combine before any write"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py (same file, deletion against change, letter case, file against folder, no identity, marked for a commit, uncommitted in the way: each against a full snapshot)"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py (overlap, staged_paths and the fake-runner refusals)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Whatever fails after the first write, Custom is exactly as before (branch, Git's list of files, every file and folder, the user's own work) or the answer names what could not be put back: a file locked after the check, a failure after the move forward and after the combine, scripts that stop the combining commit, and each undo step failing"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_a_file_locked_after_the_check_puts_everything_back_and_names_the_file, #test_a_file_still_held_while_the_update_is_undone_is_named_and_nothing_claims_all_is_well, #test_failure_after_the_branch_moved, #test_a_failure_of_each_undo_step_is_told_and_never_claims_all_is_well, #test_a_script_that_refuses_the_combining_commit_is_undone_and_the_merge_is_aborted, #test_an_abort_that_fails_leaves_a_step_open_and_the_pull_says_so_instead_of_claiming_all_is_well, #test_a_commit_another_program_made_meanwhile_is_never_moved_by_the_undo"
        status: pass
    human_judgment: false
  - id: D4
    description: "A complete update that Git did not end well is a success with a warning; a post-merge script that fails is a plain success; another Git program holding Custom is reported with nothing changed"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_the_same_runner_without_the_damage_gives_the_success_and_the_warning, #test_a_post_merge_script_that_fails_does_not_change_a_combine_either, #test_another_git_program_holding_custom_is_reported_and_nothing_changes"
        status: pass
    human_judgment: false
  - id: D5
    description: "After a Pull that changed files the step window and the log name the parts that no longer pass the atomic rule (also a footprint or 3D model the other side deleted, found by the real check) and, when KiCad reads another folder, the wrong-checkout sentence; an undone update reads only the count again"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_main_window_pull.py (the atomic line tests, the wrong-checkout tests, #test_a_footprint_or_model_the_other_side_deleted_while_a_part_uses_it_is_named_by_the_real_atomic_check, the combine and undone-update tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the new and changed step-window states read and look for a KiCad user"
    verification:
      - kind: manual_procedural
        ref: "shots22/pull_2.png (offscreen, Segoe UI 9): read with the Read tool, no defect found"
        status: pass
    human_judgment: true
    rationale: "The wording and the look on the owner's screen, and a real Pull against a real GitHub repository, are for the owner"

duration: about 3h
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 154ed5807db6af8c9ff06d2899cccb9c2a3b9d9d
plan_head_after: 2e560f936e1332f50f91e7dfa1d6e3b08ea49576
---

# Phase 22 Plan 17: Pull, both sides and the undo Summary

**Git > Pull now also takes an update when both computers changed different files (one new commit `Combine changes from {host}`), refuses and names a file changed on both sides, and, whatever fails after the first write, puts Custom back to the commit recorded before it (branch, Git's list of files, files, folders) or names exactly what it could not put back.**

## Accomplishments

- **Decision table of pull (final).**

| What it finds | Kind | Written? |
|---|---|---|
| preflight refusals, empty remote, fetch failure, Cancel, no common history, behind 0 | as in 22-16 | no |
| both sides changed a common file (case, file/folder, delete vs change, rename names) | `same_file` (files) | no |
| combine needed, no Git name and email | `no_identity` | no |
| uncommitted work where the update writes | `uncommitted_files` | no |
| combine needed, a file marked for a commit | `uncommitted_files` (own sentence) | no |
| a file held open, an unfinished step, Cancel right before | `files_in_use`, `unfinished_step`, `cancelled` | no |
| update complete (branch on the new commit or a commit with parents recorded+remote, no open step, every path equal) | `pulled` (plain, or with the warning line when Git's exit code was not 0) | yes |
| failed, branch and status as recorded | `update_failed` ("Nothing was changed", or the lock of another Git program) | no |
| failed, state differs, undo succeeds | `update_failed` (undone; a file named when it could not be replaced) | restored |
| failed, undo leaves files differing | `update_halfway` (files named) | partly |
| failed, branch could not be moved back (not our commit, update-ref fails) | `update_halfway` (branch sentence; files left as the newer commit holds them) | partly |
| failed, Git still has a merge open | `update_halfway` (open-step sentence) | partly |

- **The undo, in this order, always against the recorded commit:** `merge --abort` only when a merge is in progress; `update-ref refs/heads/<b> <recorded> <current>` only when `current` is the remote's commit (move forward) or a commit whose parents are recorded+remote (combine), and only from that commit; if the commit is still not the recorded one the undo stops (files untouched); `reset -q <recorded> -- <added paths>` then deletion of added files that were not on the disk before and of folders the update created; `checkout <recorded> -- <changed and deleted paths>` (one by one when the whole fails). Paths go on stdin, NUL-separated. Then the check against the recorded branch, commit, unfinished step and status list.
- **APPLY_SUBCOMMANDS** is exactly merge, checkout, update-ref, reset, each only in the forms of `_check_apply_args`: a full commit id, never `--hard`/`--merge`/`HEAD`, checkout and reset only with a non-empty path list, update-ref only for one `refs/heads/...` branch with both ids. `merge.directoryRenames=false` joined APPLY_POLICY.
- **Main window:** `_after_pull` rescans Custom for a changed or half-changed Custom and adds, after the read, the atomic line (`parts_no_longer_pass`, by library path and part name, only parts that passed before) and, for a Pull that changed files, the wrong-checkout sentence through `_check_checkout("install")`; the lines go to the log always and under the result only while the same step window is open. An undone update and every refusal only read the count again. The warning line of a complete-but-noisy update is shown by the step window (and logged).
- **Docs:** User Guide (Pull row and five paragraphs, busy sentence), CLAUDE.md (Pull bullet, Wrong checkout), UI-SPEC 4b (interim rows removed; added rows marked 22-17).

## Task Commits

1. **Task 1 (tracer): overlap, the combine, the judging of the update and the undo, sentences, unit and real-Git tests** - `8cc6b16` (feat)
2. **Task 2: fault-injection tests, branch-stays rule, main window lines, docs** - `a0e8157` (feat)
3. **The combining message moved into gittexts (plan acceptance grep)** - `2e560f9` (refactor)

Tracer gate (interactive, automated-only verify) re-run after Task 1: test_gitsync_pull, test_gitsync_git, test_commit_changes_git, test_main_window_commit_button with `--full` (103 passed), then the unit group (561 passed). Verified end to end, then Task 2.

## Tests Run

- Task 1: `tests/test_gitsync.py tests/test_plain_language.py` (210 passed); `tests/test_gitsync_pull.py --full` (35 passed, with workers and with `-n 0` for the fault tests); the three Git slow modules with `--full`: 103 passed.
- Task 2: `--full` on test_gitsync_pull, test_gitsync_git, test_commit_changes_git, test_main_window_commit_button: 122 passed (54 in test_gitsync_pull); test_gitsync, test_main_window_pull, test_git_step_dialog, test_git_menu, test_help_dialog, test_plain_language, test_docs_split, test_menu_regroup: 578 passed. New tests run with workers and with `-n 0`.
- **Quick gate (`pytest -x -q`): 8207 passed, 4 skipped** (three symlink-privilege skips, one real-KiCad-config skip; budget 10), 140 s.
- Pre-publish scan of the files of each commit and of the Phase 22 folder: clean.

## Picture

`shots22/pull_2.png` (13 states, offscreen, Segoe UI 9) in the session scratchpad, never committed, with `pull2_1.png` to `pull2_13.png`. Read with the Read tool: combined with the two added lines, the same file (one and seven files, five named then `and 2 more`), no Git name, files waiting for a commit, one and several files in use (undone), undone for another reason (Show open), halfway with files, halfway with the branch, halfway with a step open, complete with the warning line (Show open), another Git program. No defect found; long made-up folder names elide in the middle as in 22-16.

## Deviations from Plan

### Auto-fixed Issues

None needed beyond what is below. Two of my own first versions were corrected while writing the tests: a test fixture script had written LF files as CRLF (`Path.write_text` on Windows; the three LF source files were converted back to LF before the first commit, no CRLF file was touched), and the first undo moved files back even when the branch could not be moved back (a state a later commit could record by mistake): it now stops and says so (key decision above).

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **The undo was built in Task 1**, not Task 2: the plan said the first step of the undo (`merge --abort`) would stand in until Task 2, but a combine without a working undo is not safe to test, so Task 1 already holds the whole undo. Task 2 adds the fault injection, the branch-stays rule, the open-step sentence, the main window and the docs.
- **Order of the undo steps:** reset of the added paths and the deletion of added files come before the checkout of the other paths (the plan listed checkout first): a file that became a folder (or the reverse) can only be put back once the added paths are gone.
- **Kinds:** `BOTH` is gone (replaced by `SAME_FILE`/`NO_IDENTITY` and the combine); `UPDATE_HALFWAY` is new. `_after_pull` now rescans only for `PULLED` with files and `UPDATE_HALFWAY`; an `UPDATE_FAILED` (everything as before) only reads the count again (22-16 rescanned for it). This follows the brief ("the count is read again after an update that was undone").
- **Not in UI-SPEC, added (marked in 4b):** the several-files undone sentence, the sentence for a combine with files marked for a commit, the branch-could-not-be-moved-back sentence and the Git-still-has-a-step-open sentence. The branch sentence differs from the 22-17 sketch of the plan: it says Custom stays on the newer commit.
- **Warning line:** the plan said the warning for a noisy complete update is "second line" (4b); it is `SyncOutcome.note`, drawn by the step window and logged by the main window.
- **Pinned tests changed by the plan or by the replaced texts:** the apply-list test and the argv test of the policy (`merge.directoryRenames=false`) in test_gitsync.py; the interim tests of both sides, of a failed update that may have changed files and of the exit-code success in test_gitsync.py and test_gitsync_pull.py; `BOTH`/`PULL_FAILED_CHANGED` in test_main_window_pull.py (now `SAME_FILE`, `PULL_UNDONE`, and the failed-update-rescans test now covers `UPDATE_HALFWAY`). `Local` in tests/syncfixtures.py records stdin and stderr for the new calls. tests/gitfixtures.py needed no change (`locked_file` exists since 22-16, so no edit there; the plan's acceptance count is 1).
- **Not run:** no test or experiment used the network; every remote is a bare repository in a pytest folder, every "other computer" a second scratch clone.
- **CRLF files** (`main_window.py`, `CLAUDE.md`, `help_dialog.py`, `tests/test_help_dialog.py`) were edited with the Edit tool only; the CRLF count equals the line count in each.

**Total deviations:** 0 auto-fixed plus the notes above. **Impact:** none on the planned safety behaviour; the undo stops when the branch cannot be moved back (safer than the plan).

## Cases in which a failed Pull could still leave something changed

- An undo step fails (a file still held open, `index.lock` held by another program, `update-ref` refused): the answer says `update_halfway`, names the files, or says Custom stays on the newer commit, or that Git has a step open. The files are then not as before; nothing claims otherwise.
- Another program writes or edits a file at a path the update writes, in the milliseconds between the check and the write or the undo: the undo overwrites it (it cannot tell that edit from Git's half-written file). The check before the write catches everything older than that.
- The app or the computer is killed in the middle of the update stage (Cancel is off and the app's close waits, but a crash or a power cut cannot be waited for): Custom is left half-updated; the next Pull then refuses because of an unfinished step or files in the way, naming them.
- A script of the user that runs into the 300 s limit: the process is stopped but a child of the script may keep running; the undo may then find Custom locked and says so.
- A Git that is not SHA-1 and an exotic `.gitattributes`/LFS setup were not exercised.

## What only the owner's hand test can prove

- A real Pull and combine against a real GitHub repository with the real sign-in.
- That a file open in KiCad really holds the lock the tests used (Windows sharing depends on how KiCad opens files), and what KiCad does when files change under it.
- How the step window reads on the owner's screen, and whether the KiCad-user wording of the refusals is clear.

## Known Stubs

None.

## Next Phase Readiness / for later plans

- `GitStepDialog.add_result_line`, `_rescan_own(on_done)` and `_add_lines_after_pull` are the pattern for the lines after a change of Custom from outside; plan 22-18 (delete) can reuse `_failing_parts()` for the same atomic line.
- `gitsync` Pull kinds: `PULL_KINDS` now holds pulled, nothing_to_pull, same_file, no_identity, uncommitted_files, files_in_use, update_failed, update_halfway.
- Plan 22-23 (owner check with a real account) should include: a combine, a same-file refusal, a held file, and the wrong-checkout line.

```python
# kicad_lib_manager/gitsync.py (LF)
APPLY_SUBCOMMANDS = {"merge", "checkout", "update-ref", "reset"}; _check_apply_args(sub, args, paths)
SAME_FILE, NO_IDENTITY, UPDATE_HALFWAY
overlap(ours, theirs) -> [path]; staged_paths(status) -> [path]
_update(git, prepared, tip, base, ahead, behind, stop, step, on_apply); _after_update(...); _undo(git, prepared, tip, rec)
_apply(git, sub, args, *, repo, timeout, paths=()) -> GitRun | Issue
# kicad_lib_manager/gittexts.py
pulled_combined(host, new, mine, files), pull_same_file(host, files), PULL_NO_IDENTITY, pull_waiting_for_a_commit(files),
update_undone_in_use(files), update_halfway(files), UPDATE_HALFWAY_BRANCH, UPDATE_HALFWAY_OPEN, UPDATE_WARNING, PULL_UNDONE,
parts_no_longer_pass(count, parts)
# kicad_lib_manager/main_window.py (CRLF)
_failing_parts(), _add_lines_after_pull(outcome, before, dialog)
# tests: Injected / pull_with / after_merge / state_of in tests/test_gitsync_pull.py; Local.stdin and Local.errors in tests/syncfixtures.py
```

## Self-Check: PASSED

- Modified files exist; commits `8cc6b16`, `a0e8157` and `2e560f9` are on `main`; `git rev-list --count 154ed58..HEAD` was 3 before this summary.
- Acceptance: `grep -c "def overlap" gitsync.py` 1; `grep -c "Combine changes from" gittexts.py` 1; `grep -c "def locked_file" tests/gitfixtures.py` 1; `grep -c add_result_line main_window.py` 2; both automated commands of both tasks pass; quick run green.
