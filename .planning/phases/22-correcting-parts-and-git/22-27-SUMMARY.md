---
phase: 22-correcting-parts-and-git
plan: 27
subsystem: delete-replace-commit-safety
tags: [delete, replace, git-commit, 3d-models, data-safety, random-test]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "Delete Part (22-07, 22-18), Replace Part (22-09 to 22-21), the Commit step and Commit Changes (22-02 to 22-05), the code review 22-REVIEW.md"
provides:
  - "one rule for every deletion: a file goes only when no part uses it afterwards, the replaced part included; the plan, the last question before the backup and Delete Part ask it the same way"
  - "usage._ModelRule: a 3D model path read the way KiCad reads it; a path that cannot be shown to name another file keeps the model"
  - "commit_step.settled: the commit plan as Git sees it (Git's spelling, no removed file the last commit never had), used by the probe, the file list, the message and run_commit"
  - "true answers: a delete, replace or install says nothing was changed only when every file is back, else Custom is read again"
  - "a random test over many small collections with a judge that does not use the app's own rule"
affects: [22-28, 22-29, 22-23]

actuals:
  tokens: 55400
  tasks: 2
  commits: 3
plan_head_before: a1b9b47683ee5d9db5f57335dce3ac8ee70a4e22
plan_head_after: 2338e2e501602749369649a3c2cbe88bd2859e19

tech-stack:
  added: []
  patterns:
    - "a deletion is judged against the state it leaves, with no part left out; only an overwrite in place asks 'does anyone else use it'"
    - "path text from a footprint file is compared as text and never looked up on the disk (it can name a network share)"
    - "a question to Git about many paths is answered from one whole list, never from paths on the command line"

key-files:
  created:
    - tests/test_files_never_taken.py
    - tests/test_correct_and_commit_git.py
  modified:
    - kicad_lib_manager/importer/usage.py
    - kicad_lib_manager/importer/replace.py
    - kicad_lib_manager/importer/applier.py
    - kicad_lib_manager/importer/verify.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/commit_plan.py
    - kicad_lib_manager/importer/commit_gate.py
    - kicad_lib_manager/importer/pending.py
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/README.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md

key-decisions:
  - "Doubt about a 3D model path is decided from the text alone; an absolute path with the file's name always counts as a user, because looking it up could reach a network share"
  - "KIPRJMOD counts as doubt, not as one of KiCad's own folders: a project can lie anywhere (the safe side of the plan's wording)"
  - "A removed file is part of a commit only when the last commit holds it (not when Git merely lists it), which also covers a file another tool had marked"
  - "Deleting a part the last commit never held leaves the library file out of the proposed commit: what still differs there is another part's change and belongs to Commit Changes"
  - "Git's spelling is used for a path that differs only by letter case, as the plan asks; the rename itself is not recorded (deferred item)"

patterns-established:
  - "a random safety test is first run against the old code and tuned until the old code fails it"

requirements-completed: []

coverage:
  - id: D1
    description: "Replace never deletes a 3D model or footprint the replaced part links afterwards"
    requirement: "PART-01"
    verification:
      - kind: unit
        ref: "tests/test_replace_plan.py#test_the_3d_model_of_a_kept_footprint_stays_when_the_replaced_part_links_that_footprint"
        status: pass
      - kind: unit
        ref: "tests/test_files_never_taken.py#test_no_delete_and_no_replace_takes_a_file_away_from_a_part"
        status: pass
    human_judgment: false
  - id: D2
    description: "A 3D model that another footprint may name in any path form stays"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_usage.py#test_a_model_path_that_may_name_the_file_counts_as_a_user"
        status: pass
      - kind: unit
        ref: "tests/test_delete_part.py#test_a_model_another_footprint_names_in_another_path_form_stays_and_names_the_part"
        status: pass
    human_judgment: false
  - id: D3
    description: "A part imported wrong and never committed can be replaced and committed; deleting it ends in Nothing to commit"
    requirement: "GIT-01"
    verification:
      - kind: e2e
        ref: "tests/test_import_dialog_replace.py#test_acceptance_a_wrong_part_that_was_never_committed_is_replaced_and_committed"
        status: pass
      - kind: e2e
        ref: "tests/test_main_window_delete.py#test_deleting_a_part_that_was_never_committed_says_that_nothing_is_left_to_commit"
        status: pass
    human_judgment: false
  - id: D4
    description: "The app says nothing was changed only when every file is back, and reads Custom again otherwise"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_delete_part.py#test_a_failure_that_cannot_put_a_file_back_names_the_backup_and_does_not_say_nothing_was_changed"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_delete.py#test_a_delete_that_cannot_put_a_file_back_says_so_and_the_trees_show_what_custom_holds"
        status: pass
    human_judgment: false
  - id: D5
    description: "1000 files, another letter case, a file saved during the commit and a file taken out of Git's list all commit correctly or say why not"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_correct_and_commit_git.py"
        status: pass
    human_judgment: false

duration: 64min
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 27: Review Findings in Deleting, Replacing and Committing Summary

**Delete and Replace judge every deletion against the collection as it will be, with the replaced part as a user and doubt on the side of the file, and the Commit step works on one plan settled with Git, so a wrong import that was never committed can be corrected and committed.**

## Performance

- **Duration:** 64 min
- **Started:** 2026-12-08T08:06:02Z
- **Completed:** 2026-12-08T09:10:30Z
- **Tasks:** 2
- **Files modified:** 29

## The findings

All eight were reproduced before the fix: the new tests were run against a copy of the code at a1b9b47 and failed there for the reason the review gives.

| Finding | Reproduced | Fixed how | Test |
|---|---|---|---|
| CR-02 | yes, with the old model under its own name and under the part's name | `replace._settle` and `applier._ask_sole_use` ask about a deletion without leaving the replaced part out; only a file overwritten in place keeps that exception. `verify_install` checks every 3D model of Custom the linked footprint names, also for a kept footprint. What differs shows the kept footprint's model instead of `none` | `test_replace_plan.py`: `test_the_3d_model_of_a_kept_footprint_stays_when_the_replaced_part_links_that_footprint`, `test_a_kept_footprint_that_begins_to_use_the_model_to_be_deleted_stops_the_replace`, `test_the_install_is_undone_when_a_3d_model_of_the_kept_footprint_is_gone_afterwards`, `test_the_3d_model_row_names_the_model_of_a_kept_footprint` |
| WR-03 | yes, all three forms and more | `usage._ModelRule` (see below) | `test_usage.py`: `test_a_model_path_that_may_name_the_file_counts_as_a_user` (32 forms), `test_a_model_path_that_names_another_file_is_no_user` (14 forms); `test_delete_part.py`: `test_a_model_another_footprint_names_in_another_path_form_stays_and_names_the_part` |
| WR-01 | yes, for replace (exit 128) and delete | `commit_step.settled` takes out a removed file the last commit does not hold; the probe returns that plan, the panel lists it and proposes its message, `run_commit` settles the same way. With nothing left: Commit off and `Nothing to commit: the deleted files were never committed, so Git has nothing to record` | `test_correct_and_commit_git.py`: `test_replacing_a_part_that_was_never_committed_can_be_committed`, `test_deleting_a_part_that_was_never_committed_leaves_nothing_to_commit`; through the windows: `test_import_dialog_replace.py::test_acceptance_a_wrong_part_that_was_never_committed_is_replaced_and_committed`, `test_main_window_delete.py::test_deleting_a_part_that_was_never_committed_says_that_nothing_is_left_to_commit` |
| WR-02 | yes (the failed restore injected) | `delete.not_restored` with the backup folder, whatever the first problem was; the main window reads Custom again | `test_delete_part.py::test_a_failure_that_cannot_put_a_file_back_names_the_backup_and_does_not_say_nothing_was_changed`, `test_main_window_delete.py::test_a_delete_that_cannot_put_a_file_back_says_so_and_the_trees_show_what_custom_holds` |
| WR-08 | yes (`The filename or extension is too long`) | `gitops.index_paths` reads Git's whole list, `tracked_paths` filters it. Checked: every other path list of `gitops` already goes through stdin, and no other call takes a list of paths | `test_correct_and_commit_git.py`: `test_a_thousand_files_are_committed_in_one_step`, `test_every_path_list_of_gitops_takes_a_thousand_names` |
| WR-09 | yes | `CommitFile.git_rel`: Git's spelling when the disk says it is the same file; used for add, commit, the check of the committed files, the gate and the comparisons with the last commit | `test_correct_and_commit_git.py`: `test_a_model_that_comes_back_with_another_letter_case_is_committed`, `test_a_removed_file_is_found_under_the_spelling_git_has` |
| IN-02 | yes (the save injected) | `changed_since_install` once more right before `git commit` (the marks for new files are taken back); after it `_unchecked_content` gives an amber line, nothing is undone | `test_correct_and_commit_git.py`: `test_a_file_saved_after_the_check_stops_the_commit`, `test_committed_content_that_was_not_judged_is_a_warning_and_nothing_is_undone` |
| IN-03 | yes | `D ` and `??` for one path is `changed`; a file that holds what the last commit holds is not listed at all | `test_pending.py::test_a_path_with_a_removed_and_an_untracked_entry_is_changed`, `test_correct_and_commit_git.py::test_a_file_taken_out_of_gits_list_counts_as_changed_and_can_be_committed` |

The rule for a 3D model path: `${X}`, `$(X)`, `%X%` and `$X` are one variable, `.`, `..` and both slashes are followed, letter case does not matter. The collection's own two variables are followed. A path below a folder of KiCad or of a catalog library names another file. Everything else counts as a user when its last part is the file's name.

## Further cases of the same causes, closed here

- A package that brings no model but whose footprint text names one of Custom's: the old code deleted that model too (CR-02).
- A variable inside the file name (`${CUSTOM_3DMODEL_DIR}/${PART}.step`), a path that climbs out of KiCad's or a catalog folder, the search path names of older KiCad versions, a dot or blank at the end of a name (WR-03).
- A removal another tool had already marked (`git rm`) could not be committed from Commit Changes (WR-01).
- A wrong import another tool had marked for a commit, then replaced: the commit was made and then reported as an error (WR-01).
- Deleting an uncommitted part while another uncommitted part shares its library offered to commit the other part's change as `Remove ...` (WR-01).
- A delete that found a file changed meanwhile and then could not restore also said `Nothing was changed` (WR-02).
- A replace step that broke said `Nothing was changed` without knowing it, and the main window kept the old trees after an install or replace that could not restore (WR-02).
- A library taken out of Git's list showed its committed part as removed (IN-03).

## The random test

`tests/test_files_never_taken.py` builds small collections from a seed: 3 libraries (one in a subfolder) with 2 to 3 parts each and some parts built on another, 7 footprints in 3 footprint libraries (one nested), 4 models (one in a subfolder) shared by about two footprints each, named in 15 forms that reach Custom and 3 that do not. One kind deletes the parts one after the other in random order; the other replaces 4 parts with random packages, often keeping a footprint drawn by hand. After each step a judge that knows the value of every variable follows each link to the disk: every other part has every file it had with the same content, and the replaced part has its footprint and all models.

It runs 64 collections in the quick run and 320 more with `--full`; one longer run of 640 also passed. The first version of the generator passed on the old code, so it proved nothing; it was changed until the old code failed. In 20 seeds the old code now fails 6 of 40 collections, from both causes.

## Task Commits

1. **Task 1: the files a part still needs are never deleted** - `89713b2` (fix)
2. **Task 2: the commit after a correction works, and the answers are true** - `05d4fd2` (fix)
3. **Two quick tests the second commit left red** - `2338e2e` (fix)

## Tests

- Task 1 command plus the new modules, `--full`: 441 passed.
- Task 2 command, `--full`: 613 passed.
- 32 related modules with `--full`: 1321 passed, 1 failed (Commit Changes lost its `Committed: ...` line because a window swapped the plan object). The swap was taken out; the twelve modules it touches then passed (548), as did `test_import_dialog.py` with the Task 1 modules (543).
- Quick gate on the final code: 8710 passed, 4 skipped.

## Pinned tests and sentences changed

- `tests/test_importer_layering.py`: `importer.usage` may import `catalog.curated` and `catalog.manifest` (no network modules), for the variables of catalog libraries.
- `tests/test_main_window_catalog.py`: the stand-in import window got `files_unsure`.
- `tests/test_import_dialog_replace.py::test_a_worker_that_crashes_is_the_same_one_dialog`: stricter, its old assertions stay.
- New sentences, marked in 22-UI-SPEC.md: nothing to record, delete not restored, replace stopped unexpectedly, unchecked content, Git could not list the files. No existing pinned sentence changed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Further cases of the same causes**
- **Found during:** both tasks, listed above.
- **Committed in:** `89713b2`, `05d4fd2`

**2. [Rule 3 - Blocking] Files outside the plan's list**
- `commit_gate.py` (Git's spelling), `gittexts.py` (sentences), `widgets/commit_panel.py` (the settled list and message), `widgets/import_dialog.py` (WR-02 for replace).
- **Committed in:** `05d4fd2`

**3. `${KIPRJMOD}` counts as doubt**
- The plan says KiCad's own variables do not count. This one is the project folder, which can be anywhere, so the file is kept.

**4. Process: commit `05d4fd2` was made with the quick gate red**
- The gate had stopped on two failures (a guide sentence with a word that page may not use, the stand-in window) and the commit ran in the same command. Nothing was rewritten; `2338e2e` fixes both, and the gate ran again in full, without `-x`.

**Total deviations:** 4. **Impact on plan:** none on scope; every change belongs to one of the eight findings.

## Issues Encountered

Three things were found and left open, in `deferred-items.md`:

- the commit keeps Git's old spelling when a model comes back with another letter case, so a fresh clone can fail the exact-name check;
- the undo of a failed delete or install overwrites a file another program saves in that second (the pattern of CR-01, in `importer/applier.py`);
- only `Custom` is asked who uses a file, not another hand-made folder of the collection.

## User Setup Required

None.

## Next Phase Readiness

Ready for 22-28 (Pull, Push and the Git menu's answers), then 22-29 and the gate 22-23. The installer built in 22-23 is older than this code. No guide picture changed: no window shown there looks different.

## Self-Check: PASSED

Both created test files exist; `89713b2`, `05d4fd2` and `2338e2e` are in the history of `main`.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*
