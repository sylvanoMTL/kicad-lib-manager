---
phase: 22-correcting-parts-and-git
reviewed: 2026-12-09T00:00:00Z
depth: deep
diff_base: f96fa53
diff_head: d3bd181
files_reviewed: 14
files_reviewed_list:
  - kicad_lib_manager/gitops.py
  - kicad_lib_manager/gitstate.py
  - kicad_lib_manager/gitsync.py
  - kicad_lib_manager/gittexts.py
  - kicad_lib_manager/gitundo.py
  - kicad_lib_manager/importer/commit_step.py
  - kicad_lib_manager/importer/delete_part.py
  - kicad_lib_manager/kicad_setup.py
  - kicad_lib_manager/main_window.py
  - kicad_lib_manager/pullfiles.py
  - kicad_lib_manager/widgets/delete_part_dialog.py
  - kicad_lib_manager/widgets/help_dialog.py
  - kicad_lib_manager/widgets/history_dialog.py
  - kicad_lib_manager/widgets/undo_commit_page.py
findings:
  critical: 0
  warning: 7
  info: 5
  total: 12
status: issues_found
---

# Phase 22: Third Code Review Report (Undo This Commit, and line ends that block a Pull)

**Reviewed:** 2026-12-09
**Depth:** deep (call chains, experiments with real Git in scratch repositories)
**Files Reviewed:** 14
**Status:** issues_found

## Summary

No way was found to lose uncommitted work, a file saved meanwhile or a commit through the undo. No real edit was hidden from Commit
Changes by the line-end rule. Both were tested with many generated cases (see "What was checked and held").

What remains are seven warnings. Three are states or sentences that send the user to something that does not work (WR-01, WR-05,
WR-06). Two are advice that ends with a part gone again (WR-02, WR-03). One is an undo that changes the footprint of a part nobody
mentioned (WR-04). One is an undo after which the app no longer opens the collection (WR-07).

WR-05 and WR-06 existed before this change. They are listed because the undo now gives the same advice (WR-05), and because the
line-end fix hides the file the migration asks about (WR-06).

Necessity of code was not assessed.

## Narrative Findings (AI reviewer)

## Warnings

### WR-01: Files that differ only in line ends still block Pull, the undo and Commit Changes in three common setups

**File:** `kicad_lib_manager/gitops.py:767-786` (`other_line_ends`), used by `kicad_lib_manager/pullfiles.py` (`arrived`)
**Reproduced:** yes

**Issue:** The fix accepts a file only when its bytes equal a form Git would check out, or the form it stores. That covers
`core.autocrlf=true` with a file that is Windows or Unix throughout. Git also calls a file unchanged in these cases, and the app
does not:

| Setup | What was saved | Result |
|---|---|---|
| `.gitattributes` with `* text=auto eol=lf` (any `core.autocrlf`) | Windows line ends | stuck |
| `core.autocrlf=input` | Windows line ends | stuck |
| `core.autocrlf=true` | both kinds of line ends in one file | stuck |

**Scenario:** A collection cloned from GitHub has `* text=auto eol=lf`. A program saves a library again with Windows line ends.

- Commit Changes lists the library. Its commit fails with `Commit in Custom failed (git exit 1); nothing was committed`.
- Pull says `Commit them first (Git > Commit Changes...)`.
- The undo says the same in its own words.
- Committed together with a real part, the commit is made, but the window shows a red error: `its files differ from the list shown:
  [] added, ['Symbols/...'] missing`. Git then knows the file again and the block is gone, but nothing
  tells the user to do that.

**Fix:** Ask Git instead of comparing forms. For the ` M` entries, a path that `git diff --name-only --no-renames --no-ext-diff -z`
does not list holds nothing to commit. This was compared with what `git add` really records, for 18 combinations of `core.autocrlf`
and `.gitattributes` with 121 files each: no edit was hidden and no file stayed stuck. `diff` has to join `ALLOWED_SUBCOMMANDS`.
`arrived` must then treat such a file as the old version too: `look` calls a file with both kinds of line ends `OTHER` today.

### WR-02: Undoing a commit that is already undone tells the user to bring the mistake back

**File:** `kicad_lib_manager/gitundo.py:169-171`, `kicad_lib_manager/gittexts.py:580`
**Reproduced:** yes

**Issue:** When a commit was already undone, its files differ from what it left, so the answer is the one about later commits:
`... changed again in later commits, so this commit cannot be undone by itself. Undo those commits first, the newest one first.` The
only "later commit" is the undo itself.

**Scenario:** LM1 was deleted by mistake and the delete undone. Later the user selects the delete again and presses Undo This Commit.
Following the sentence, they undo the newest commit, and LM1 is deleted again. The User Guide leads to the same place after a
cut-off: `undo the same commit again`, although Git may have completed the undo alone (one of the rows in the table of 22-31-SUMMARY).

**Fix:** Before the check for later commits, compare the last commit with the parent of the chosen one for exactly the files it
changed. When all are equal, answer for example: `This commit is already undone: its files have their earlier version. Nothing was
changed.`

### WR-03: The advice to undo later commits first removes a newer part, and the app cannot bring it back

**File:** `kicad_lib_manager/gittexts.py:580-585` and `588-594`, `kicad_lib_manager/widgets/help_dialog.py:1556-1558`
**Reproduced:** yes, up to the refusal that begins the circle

**Issue:** The sentence and the guide say to undo the newer import first, then the delete. Neither says that the newer part is then
gone and has to be imported again.

**Scenario:** LM1 is deleted from a library, then LM3 is imported into the same library, both committed. The user wants LM1 back and
does what the guide says: undo the import of LM3, undo the delete of LM1. LM1 is back and LM3 is gone. Undoing the undo of the import
is refused, because the library changed again: `Undo those commits first`. Following that removes LM1 again. The user can have
either part, never both, and goes in circles. Nothing is lost from the history, but this user cannot reach it. The sentence about
changes that are not committed (`commit them, then undo the commits one by one`) leads to the same place.

That an undo works on whole files is decided (D-17); this is about what the user is told.

**Fix:** Say the consequence and the other way in both sentences and in the guide, for example: `Undoing those commits also takes back
what they added; import those parts again afterwards. To get one part back, you can also import it again.` For an import the user
wants to take back, name Libraries > Delete Part..., which needs no undo of later commits.

### WR-04: The undo changes the footprint or 3D model of another part without a word

**File:** `kicad_lib_manager/gitundo.py:212-236` (`_still_used`), `239-251` (`_effects`)
**Reproduced:** yes

**Issue:** Only files that go away are checked for other users. A footprint or 3D model that goes back to its earlier content is not,
although a later part can depend on the newer content.

**Scenario:** A commit corrects the footprint `SOIC` of LM1 from 2 to 4 pads. Later LM9 is imported and uses `SOIC` as it is now; that
commit does not touch the footprint. The user undoes the correction. The question lists `SOIC.kicad_mod goes back to its earlier
version`, and LM9 now has a footprint with 2 pads. Neither the question nor the result names LM9. The atomic rule does not look at pads, so
no line follows either. The mistake shows on a board.

**Fix:** Ask `users_after` about footprints and models with the letters M and T too. Name the parts that the undone commit did not
change in the question, in amber: `LM9 uses SOIC.kicad_mod too and gets the earlier version.` A refusal is not needed.

### WR-05: "Switch Custom to main (Git > Commit Changes... offers it)" points to a greyed-out item

**File:** `kicad_lib_manager/gittexts.py:554` (new) and `:190` (Check Remote, Push, Pull), `kicad_lib_manager/gitstate.py:280`
**Reproduced:** yes (the refusal and the state of the menu item)

**Issue:** When Custom is on no branch, the undo sends the user to Commit Changes. That item is disabled while nothing waits for a
commit (`Nothing to commit: every file in Custom is already committed.`), which is the normal state of a Custom on no branch.

**Scenario:** The collection holds Custom as a submodule and was fetched with `git submodule update`, which leaves Custom on no
branch. History opens, Undo This Commit is enabled, and its answer names a menu item that cannot be pressed. Check Remote, Push and
Pull give the same advice. The only way out in the app is to change a file first.

**Fix:** Keep Commit Changes enabled when `GitState.branch` is None, also with nothing to commit, and make sure its page then offers
Switch to main. Or offer the switch where the refusal is shown.

### WR-06: The migration asks to commit or delete a library that only has other line ends

**File:** `kicad_lib_manager/importer/migration/precheck.py:90-98`
**Reproduced:** yes (`check_custom`); open in `deferred-items.md`, where it was only read in the code

**Issue:** The migration reads `status_entries`, so it still counts a file that Commit Changes leaves out since 4eda735. Its sentence
is `Custom has uncommitted changes. Commit or delete them first, then open the migration again: Symbols/Atomic_B.kicad_sym`.

**Scenario:** `core.autocrlf` is true and a program saved one library with the other line ends. Commit Changes says there is nothing to
commit. The only remaining advice is to delete the file, which is a good library of the user. Whoever follows it and commits has
removed the library. This concerns people who bring an existing collection, and those are the ones who need the migration.

**Fix:** Use `status_changes` with `without_empty_entries` in the precheck (with WR-01 fixed there), and drop `or delete`. Check the
later Git steps of the migration with such a file. `importer/commit_step.py:345` (`_other_changes`) has the same difference: it
counted 1 other change in Custom where Commit Changes shows none.

### WR-07: After the undo of the first parts, the app no longer accepts the folder as a collection

**File:** `kicad_lib_manager/gitundo.py` (`undo_commit`), `kicad_lib_manager/collection.py:88`
**Reproduced:** yes (the undo and `check_folder`)

**Issue:** Git removes folders that become empty. When the undone commit held everything in `Symbols` and `Footprints`, both folders
go, and `is_collection` needs one of them.

**Scenario:** A Custom made outside the app, without `.gitkeep` files: the first commit is a README, the second adds the first parts.
The user undoes the second. At the next start the folder is skipped and the first-run window opens. Open Library Collection... says
`This is not a library collection`, and New Library Collection... needs an empty or new folder. The history with the parts is there,
but the app cannot open it. A collection the app made keeps its `.gitkeep` files and is not affected.

**Fix:** After a complete move forward, create `Symbols` and `Footprints` again when they were there before. The same place serves a
Pull. Alternatively `is_collection` also accepts a Custom that is a Git repository of its own.

## Info

### IN-01: An undo can bring back a link to a 3D model that is gone, and says so only afterwards

**File:** `kicad_lib_manager/gitundo.py:212`
**Reproduced:** yes
**Issue:** LM1 and LM2 share a model. LM1 gets its own model (commit A), then LM2 is deleted with the shared model (commit B). Undoing A
is possible, because B changed other files. LM1 then names a model that no longer exists. By the code, the line `After this undo 1 part
no longer passes the atomic rule` follows, and undoing the undo repairs it. The question gives no hint.
**Fix:** Check in the plan whether the files that come or go back name a footprint or model that is missing after the undo, and show
that in the question.

### IN-02: A file hidden by the ignore rules cannot be committed, but the undo asks for it

**File:** `kicad_lib_manager/gittexts.py:588`
**Reproduced:** yes
**Issue:** With `*.step` in `.gitignore` and a new file where a deleted model would come back, the undo refuses, which is right: the file
stays. Its advice is `commit them (Git > Commit Changes...)`, and Commit Changes does not list the file.
**Fix:** For a path Git does not list, say `Move or rename {file}, then try again.` Pull shares the case.

### IN-03: A script that refuses without a word is reported as another program

**File:** `kicad_lib_manager/gittexts.py:560`, `kicad_lib_manager/gitundo.py` (`_failed`)
**Reproduced:** yes
**Issue:** A `pre-commit` script that ends with 1 and prints nothing gives `Close other programs that use Custom, then try again.`
Closing programs never helps.
**Fix:** Add the script as a possible reason: `... or a script for commits in Custom refused it.`

### IN-04: An undo is not recorded in the parent repository, and the app offers no step for it

**File:** `kicad_lib_manager/gitundo.py`, `kicad_lib_manager/gitstate.py:280`
**Reproduced:** partly (the parent lists Custom as changed and Commit Changes has nothing to commit; the rest was read in the code)
**Issue:** In a collection with a parent repository, the delete can be recorded there with the option of the Commit step. The undo cannot:
Commit Changes is off with nothing to commit. Another computer that fetches the parent gets the version without the part until the
next commit. A Pull has the same gap.
**Fix:** One line in the result when there is a parent repository, or the parent option for this case.

### IN-05: Two sentences that are not true in rare setups

**File:** `kicad_lib_manager/importer/delete_part.py:44`, `kicad_lib_manager/gittexts.py:547`
**Reproduced:** the second one yes, the first one read in the code
**Issue:** The Delete Part question promises that `Git > History... can undo it`. With Git 2.25 to 2.31 commits work, but the undo is
disabled (it needs 2.32). In a clone that holds only the newest commits (`--depth`), the oldest one present is called `the first
commit`, although there are earlier ones.
**Fix:** Leave the promise out below Git 2.32. For the second, `This is the oldest commit here, so ...` is true in both cases.

## What was checked and held

**The undo and the user's work**
- 108 undos on generated histories (three seeds, `core.autocrlf` true and false): files added, changed, deleted, with other line ends,
  binary, a file that becomes a folder and the reverse, with and without changes that are not committed or are marked for a commit. 52
  were done. Each gave exactly the earlier files as one commit on top, and no other file changed. The 56 refusals changed neither a
  file, nor Git's list, nor the branch.
- Undo and redo of a commit that deletes every file, a rename by letter case only, a Custom that is a submodule with a `pre-commit`
  script, and an uncommitted new part that uses a footprint the undo would delete (refused, the part is named).
- The checks are made again after the answer, and the folder is looked at once more directly before the write. The note of a running
  undo counts only with a left-over lock, on the same starting commit, within 15 minutes.

**Line ends**
- 2178 files (18 combinations of `core.autocrlf` and `.gitattributes`, 121 pairs of committed and saved content: Unix, Windows, mixed,
  binary, single carriage returns, no last line end, real edits, changed back): no file that `git add` would record was left out by
  Commit Changes. The fix errs only to the other side (WR-01).
- Pull, a combining Pull and the undo, each with files of other line ends that the step changes, deletes or does not touch, under
  `core.autocrlf=true`: all complete, and the untouched file stayed as it was.

**The window and the app around it**
- With the real undo in the window: Esc, the close box and a close from outside do nothing while it runs. The undone commit stays
  selected until the list is read again, and the result row stays.
- Read in the code: the folder switch is refused while History is open. A delete in any phase, a scan, the import, migration and Commit
  Changes windows and the catalog stop an undo at the button, after the check and at the answer. The catalog window is blocked while an
  undo runs. Closing the app waits for the undo, then closes.
- Every text from a commit or a file goes into plain-text widgets and escaped tooltips.

**Code shared with Pull, commit, delete and replace**
- `move_to`, `commit_aside`, `_after_update` and `_finished` were compared with the code they came from. For a Pull the order of the
  steps, the sentences and the counts are the same. The wanted differences are the files of a cut-off undo that go back first, and the
  line ends of a file that goes back.
- `run_commit` refuses and puts back the files of a cut-off Pull as before. The What | Where table of Delete Part was moved unchanged.
- Test modules run one at a time with `-n 0 --full`, all green: `test_line_ends_git` (46), `test_pending_git` (9),
  `test_correct_and_commit_git` (24), `test_pull_cut_off` (32), `test_git_undo_cut_off` (18), `test_history_undo` (16). The first three had
  not been run with the line-end fix before.

The whole suite was not run, as asked. The sign-in, the network and an installed app were not part of this review.

---

_Reviewed: 2026-12-09_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
