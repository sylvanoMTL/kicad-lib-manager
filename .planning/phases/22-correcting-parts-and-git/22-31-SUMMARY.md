---
phase: 22-correcting-parts-and-git
plan: 31
subsystem: undo-of-a-commit
tags: [git-history, undo, data-safety, crash-recovery, history-window, user-guide]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "the move forward of Pull (22-28), what a cut-off Pull leaves and the left-over locks (22-30), the busy rules and the read of Custom (22-29), the History window (22-12), pending.classify and usage.users_after"
provides:
  - "gitundo.plan_undo (reads only) and gitundo.undo_commit: one new commit that gives the files of a commit their earlier version"
  - "gitsync.move_to and gitsync.commit_aside: the one checked write of Custom and the commit made outside Custom, shared by Pull and the undo"
  - "gittexts.MoveTexts: the sentences of that write, one set for Pull and one for the undo"
  - "pullfiles.note_undo, cut_off_undo, cut_off_steps: what an undo that was cut off left, for the next undo, Pull or commit"
  - "the History window: Undo This Commit..., its question page and its result rows (widgets/undo_commit_page.py)"
affects: [22-23]

actuals:
  tokens: 78000
  tasks: 2
  commits: 2
plan_head_before: f96fa532b9fbd57d926121c88f0cb3c38a0eab26
plan_head_after: 188cbd349a86c11e33269c45a89e90f1162f9379

tech-stack:
  added: []
  patterns:
    - "a step no branch or remote can tell of leaves a note in Git's folder while it writes; the note counts only together with the lock Git left"
    - "one write with two sets of sentences instead of two writes"

key-files:
  created:
    - kicad_lib_manager/gitundo.py
    - kicad_lib_manager/widgets/undo_commit_page.py
    - kicad_lib_manager/resources/guide/undo-commit.pic
    - tests/test_git_undo.py
    - tests/test_git_undo_cut_off.py
    - tests/test_history_undo.py
  modified:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/pullfiles.py
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/kicad_setup.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/widgets/history_dialog.py
    - kicad_lib_manager/widgets/delete_part_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - scripts/guide/surfaces.py
    - scripts/guide/pictures.json
    - CLAUDE.md
    - README.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md

key-decisions:
  - "Whether later commits changed the files is asked with Pull's own overlap rule on the two trees (the undone commit and the last one)"
  - "The new commit is made in the folder outside Custom that a combine uses; a commit with another parent or other files than planned is never used"
  - "The id of the new commit stands in a note in Git's folder while the undo writes, because no branch and no remote names it"
  - "With that note and a left-over lock, the files a cut-off undo had begun, replaced or removed go back before any other step writes; files it brought back whole stay"
  - "A file that is not committed cannot be committed first and then undone, so that sentence says to undo the commits one by one"

patterns-established:
  - "the window that commits never imports the undo: the main window hands it in (UndoCore), as it does for Check Address"

requirements-completed: []

coverage:
  - id: D1
    description: "A part that was deleted and committed comes back with its footprint, 3D model and every field, with or without a remote; the history only grows"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo.py#test_a_deleted_and_committed_part_comes_back_and_the_undo_can_be_undone"
        status: pass
      - kind: automated_ui
        ref: "tests/test_owner_steps.py"
        status: pass
    human_judgment: false
  - id: D2
    description: "An import, a replace, the first and the last part of a library and an undo are undone; Push sends the undo as a plain new commit"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "Each refusal leaves HEAD, Git's list and every file as they were and says what to do"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo.py#refused"
        status: pass
    human_judgment: false
  - id: D4
    description: "What is not committed and what the user saves while the undo runs stays"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo.py#test_what_the_user_saves_during_the_undo_stays"
        status: pass
    human_judgment: false
  - id: D5
    description: "After an undo that was ended at any of the played moments the next undo, Pull or commit works"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_git_undo_cut_off.py"
        status: pass
    human_judgment: false
  - id: D6
    description: "The button, the question with Keep Commit as default, the running state and the result in the History window"
    requirement: "PART-02"
    verification:
      - kind: automated_ui
        ref: "tests/test_history_undo.py"
        status: pass
    human_judgment: false
  - id: D7
    description: "Whether the question and the sentences are clear to the owner"
    verification: []
    human_judgment: true
    rationale: "Plan 22-23 has the owner's check in the installed app"

duration: 60min
completed: 2026-12-09
status: complete
---

# Phase 22 Plan 31: Undo This Commit Summary

**A committed delete (or import, or replace) is taken back in Git > History... as one new commit, written by the same checked move forward as a Pull. An undo that is cut off is finished or put back by the next step.**

## Performance

- **Duration:** 60 min
- **Started:** 2026-12-09T00:12Z
- **Completed:** 2026-12-09T01:12Z
- **Tasks:** 2
- **Files modified:** 38

## What was built

- **The undo** (`gitundo.py`): the checks in the plan's order, all from reads; then the new commit in the temporary folder outside Custom, with the scripts of the user; then Pull's move forward. The checks are made twice, for the question and again after the answer.
- **Shared with Pull** (`gitsync.py`): `move_to` is the write of `_update`, `commit_aside` the folder of `_combine`. They were moved, not copied, and take their sentences from `gittexts.MoveTexts`. All tests of Pull's behaviour are unchanged and green.
- **The window:** the button, the question as a second page, the result as a row. While an undo runs the app is locked as for a Pull, the catalog window included, and closing the app waits. What follows a Pull follows here through the same functions of the main window.
- **The way back for the owner's case** is named where one looks for it: the Delete Part question, the User Guide (Git menu, Pull, History, Deleting a part, Correcting a part), the README.

## What each cut-off moment leaves

The app's own undo runs in a child process and is really ended, as in `test_pull_cut_off.py`. "All" ends every process of it, "app" only the app, and Git finishes its step alone.

| Ended | What is left | The same undo again | A Pull or a commit |
|---|---|---|---|
| while the new commit is made (all) | nothing in Custom; a temporary folder | makes a new one; the folder goes a day later | not affected |
| while Git adds the files that come back (app) | these files, marked for a commit | finishes it | they are ordinary files that are not committed |
| the same (all) | some of them, and Git's lock | finishes it | puts back a file Git had only begun |
| between the two steps (app) | as in the second row | finishes it | as in the second row |
| while Git replaces files (app) | nothing: Git completed the undo | says the files changed later (it is done) | normal |
| the same (all); in the middle of one file (all) | old and new files mixed, one perhaps half, and the lock | puts the files back, then does the whole undo | Pull puts the replaced, removed and half files back and goes on. A commit that holds one of them is refused; one without them puts them back |
| right before the branch moves (all) | all files new, locks of the branch | finishes it | as above |
| the second undo, while it puts the first one right (all) | fewer files to put back, or none | finishes it | not played |

A file the user saved after the cut is never touched; the next undo names it. Files that came back whole stay when another step follows: they replace nothing, and a part may use them by then. They show as not committed.

The note is `kicad-library-manager-undo` in Git's folder of Custom. It counts only while Custom is on the commit the undo started from, Git's lock is left over, and the lock is not more than 15 minutes younger than the note. As for a Pull, the app waits until a lock is three minutes old.

## Task Commits

1. **Task 1: the undo of a committed delete, as one new commit** - `9f7f883` (feat)
2. **Task 2: the button, the question, what follows, and the guide** - `188cbd3` (feat)

## Tests

- Task 1 command, `--area git --full`: 2184 passed (12 min), once.
- Task 2's modules with `--full`, and five more: 1021 passed; after the last small edits six modules (with `test_commit_changes_git`, `test_main_window_commit_button`, `test_owner_steps`): 249 passed.
- Quick gate on the final code: 8924 passed, 4 skipped.
- The protections were taken out one at a time and the new tests failed: the note (7 of 18 cut-off tests), the length a file goes back with (3), the later-commit check and the user check (1 each).
- **The full suite was not run:** that is plan 22-23.

## Pinned tests and sentences changed

- `test_gitsync.py`: `ASIDE_SUBCOMMANDS` has `update-index` and `commit` (the plan's rule: new forms only in the folder aside), with nine forbidden forms. The list for Custom is unchanged.
- `test_gitstate.py`, `test_git_menu.py`: the tip of History... (it said nothing can be changed there).
- `test_delete_part_dialog.py`: the note for a committed part.
- `test_history_dialog.py`: the buttons are the visible ones. `test_help_dialog.py`: the History section explains the undo instead of saying there is none.
- `test_layering.py`, `test_docs_split.py`, `test_plain_language.py`, `test_git_surfaces.py`, `test_guide_matches_app.py`: the new modules and texts.
- Pictures: `history` and `delete-question` redrawn, `undo-commit` new. All three were looked at.

## Deviations from Plan

### Sentences of section 5b that were corrected (each is marked there)

1. **Not committed changes in the way.** `Commit them first, then try again` led straight to the refusal about later commits. It now says to commit them and then undo the commits one by one.
2. **Later commits:** `Undo those commits first`, not all newer ones.
3. **A file in use:** it need not be KiCad.
4. **KiCad is open, wrong checkout:** the lines of Delete Part and of an import do not fit an undo, so it has its own.
5. **Added:** a commit without files, a commit that left the history, a footprint of no part, a library that cannot be read, a failure without a word of Git, the sentences of an undo that stops halfway, and a commit that holds a file of a cut-off undo.

### Auto-fixed Issues

**1. [Rule 2 - Missing critical] A cut-off undo goes back as a whole**
- **Found during:** Task 1
- **Issue:** putting back only the half-written file, as a Pull does, leaves parts without the footprint the undo had already removed, when the next step is not the same undo
- **Fix:** every file it had replaced or removed goes back; a commit never takes them
- **Commit:** 9f7f883

**2. [Rule 1 - Bug] The line ends of a file that goes back**
- **Found during:** Task 1, a cut-off test
- **Issue:** after a cut the disk no longer tells the length the file had, and Git takes another length for a change
- **Fix:** the length comes from Git's own list (`gitops.listed_sizes`)
- **Commit:** 9f7f883

**3. Files outside the plan's list:** `importer/commit_step.py` (a commit after a cut-off undo), `kicad_setup.py` (the wrong-checkout sentence), `importer/delete_part.py` (the note). New: `widgets/undo_commit_page.py`.

**Total deviations:** 2 auto-fixed (1 missing critical, 1 bug), 5 groups of sentences. **Impact:** none on Pull. A Pull or a commit asks for the note only when Git's lock is left over.

## Issues Encountered

**A fault of Pull itself, found here and fixed afterwards** (see Follow-up): after a Pull that was ended in the middle of one file, the next Pulls can stay stuck where `core.autocrlf` is true and that file had Unix line ends, as the app writes them. No content is lost.

## What remains

- An undo works on whole files (D-17). A part deleted from a library that was changed since comes back only after the later commits are undone, or by importing it again.
- The moments inside Git between its check of a file and its write are those of a Pull (22-28).
- After a cut-off undo, a Pull that has to combine both sides asks to commit the files that came back first. Undoing the same commit again is the shorter way.

## Known Stubs

None.

## User Setup Required

None.

## Next Phase Readiness

Plan 22-23 can be repeated: its Task 1 (full suite, scan, build) on this code, then the owner's check. Its step list has the undo as step 13 since the follow-up (15 steps): Git > Push, then Git > History..., **Undo This Commit...**, **Undo Commit**, the part is in the Symbols list again, Git > Push. `tests/test_owner_steps.py` plays exactly that.

## Follow-up (2026-12-09): the Pull that stayed stuck

**Cause.** With `core.autocrlf` true, Git calls a file unchanged with Windows and with Unix line ends. But it notes the length the file had, and it lists a file of another length as changed without reading it. The app writes Unix line ends. After a Pull that was ended in the middle of such a file, the next Pull put it back with Windows line ends, because the disk no longer told which ones it had. From then on Git listed it, Pull asked for a commit, and Git refused that commit because nothing had changed.

**The same state without a cut-off.** A program that saves a library again with the other line ends, and changes nothing else, leads to the same dead end: Pull refused, Commit Changes listed the file and its commit failed. The test played both directions.

**Fix** (`4eda735`):
- `UpdateFiles.redo` takes the length from Git's own list and then puts the files back. It is what the undo had, now in one place, and the next Pull (`gitsync._take_over`), a commit and an undo use it.
- `gitops.other_line_ends` finds files that differ only in this way. Commit Changes does not list them, and a Pull or an undo renews their entry in Git's list, so that Git reads the file. Nothing is written to the file before the update replaces it.
- Where Git keeps line ends as they are (`core.autocrlf` false), other line ends are still a change of the user, and are named.

**Tests.** Six new ones in `tests/test_pull_cut_off.py`, two of them with a really ended process. Four failed before the fix; the other two guard the user's work, and one of them caught a first version of the fix that went too far.
- The seven modules asked for, with `--full`: 457 passed.
- Quick gate: 8924 passed, 4 skipped. A run before it stopped at `test_markers.py`, whose child process reached its limit of 120 s under load; alone it passed in 23 s.
- Not run with this fix, by the order to leave them to 22-23: the slow tests of `test_pending_git`, `test_correct_and_commit_git`, `test_line_ends_git`, `test_commit_changes_git` and the migration.

**Plan 22-23** has the undo as step 13, and 15 steps. Its check of `dist/OWNER-CHECK.md`, its acceptance criterion and 22-VALIDATION.md count 15. The file in `dist/` still has the old 14 steps until Task 1 of 22-23 writes it again.

**Left open** (in `deferred-items.md`): the migration still refuses to start for such a file. It was seen in the code, not played.

## Self-Check: PASSED

The created files exist, and `9f7f883` and `188cbd3` are in the history of `main`. Nothing was pushed, and no test used the network.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-09*
