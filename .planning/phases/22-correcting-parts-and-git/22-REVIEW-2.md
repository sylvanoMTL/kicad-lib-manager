---
phase: 22-correcting-parts-and-git
reviewed: 2026-12-08T00:00:00Z
depth: deep
diff_base: a1b9b47
files_reviewed: 21
files_reviewed_list:
  - kicad_lib_manager/pullfiles.py
  - kicad_lib_manager/gitsync.py
  - kicad_lib_manager/gitops.py
  - kicad_lib_manager/gitconfig.py
  - kicad_lib_manager/gitstate.py
  - kicad_lib_manager/gittexts.py
  - kicad_lib_manager/procs.py
  - kicad_lib_manager/fsutil.py
  - kicad_lib_manager/scan_cache.py
  - kicad_lib_manager/atomic_fixes.py
  - kicad_lib_manager/importer/applier.py
  - kicad_lib_manager/importer/usage.py
  - kicad_lib_manager/importer/replace.py
  - kicad_lib_manager/importer/delete_part.py
  - kicad_lib_manager/importer/verify.py
  - kicad_lib_manager/importer/plan.py
  - kicad_lib_manager/importer/commit_step.py
  - kicad_lib_manager/importer/commit_plan.py
  - kicad_lib_manager/importer/commit_gate.py
  - kicad_lib_manager/importer/pending.py
  - kicad_lib_manager/importer/migration/applier.py
findings:
  critical: 1
  warning: 6
  info: 2
  total: 9
status: issues_found
---

# Phase 22: Second Code Review Report (the fixes of 22-27, 22-28 and 22-29, non-GUI code)

**Reviewed:** 2026-12-08
**Depth:** deep (cross-file, call chains, experiments)
**Files Reviewed:** 21
**Status:** issues_found

## Summary

No way was found to lose or damage a file the user saved. Both critical findings of the first review are closed, and so are its other findings in the variants tried here. Two fixes have a gap, WR-02 (after IN-03 and WR-01 of the first review) and WR-05 (after WR-01 of the first review).

One new problem should be fixed before the release. The update is now written in two steps. When the app ends between them, Custom is left in a state that the app cannot leave again, and its own advice makes it worse (CR-01). The code before the fixes did not have this problem. WR-01 reaches the same dead end without a crash, and one fix covers both.

| Finding | Blocks the release? | New with the fixes? |
|---|---|---|
| CR-01 App ends during a Pull: Custom is stuck | **Yes** | Yes |
| WR-01 "Press Git > Pull again" leads to the same dead end | Fix with CR-01 | Not checked |
| WR-02 Pull names files that Commit Changes does not show | Can wait | Partly |
| WR-03 Combining fails where Git needs `safe.directory` | Can wait | Yes |
| WR-04 New files get the wrong line ends when `.gitattributes` changes | Can wait, small fix | Yes |
| WR-05 Deleting a part that was renamed after its commit | Can wait | Yes |
| WR-06 A lock left by a Git that was ended blocks Custom for good | Can wait | No |
| IN-01 Scripts of the user in a combine | Can wait | Yes |
| IN-02 Leftovers of a combine that was ended | Can wait | Yes |

Every finding was reproduced with the real functions on scratch repositories, with local remotes and empty Git settings. "New" means that the same experiment was also run with the code of `a1b9b47` and ended well there, except IN-02, whose temporary folder did not exist before. Necessity was not assessed.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: The app ends during a Pull, and Custom cannot be updated or pushed any more

**Classification:** BLOCKER
**Blocks the release:** yes
**File:** `kicad_lib_manager/gitsync.py:1160-1163`, `:1198` (the two steps); `:930-957` (`uncommitted_in_the_way`); `:900-927` (`overlap`)
**Issue:** `_add_new_files` first writes the added files with `read-tree -m -u`, which also enters them in Git's list. Only then does `merge --ff-only` replace the other files and move the branch. Nothing records that an update is under way. When the app ends during the first step, Git finishes that step alone and the second one never starts.

Scenario: the remote has 80 new 3D models and a changed library. The user presses Pull, and the app is ended in Task Manager or crashes while the models are written. After a normal start:

1. All 80 models are marked for a commit (`A `), and the branch has not moved.
2. Pull refuses: `These files have changes that are not committed, and the update would overwrite them ... Commit them first (Git > Commit Changes...), then pull.`
3. The user does that. Commit Changes commits the 80 files.
4. Pull now refuses for good: `You and {host} both changed ...`, although both sides hold the same bytes. Push refuses too and says to pull first.

Deleting the files in Explorer instead does not help. Git then lists them as `AD`, Pull still names them, and Commit Changes says `Nothing to commit: every file in Custom is already committed.`

No file is lost, but the user needs another Git tool. The time at risk is as long as the new files take to write.
**Confirmed by experiment:** yes. The process was really ended (`TerminateProcess`) while 22 of 80 models were on the disk. With the code of `a1b9b47` the same kill did no harm: Git finished its one step and the next Pull said there was nothing to pull.
**Fix:** Two changes, both in the decisions before the write.

1. At the start of `_update`, find the files of the update whose content on the disk, and whose entry in Git's list if there is one, are already exactly the incoming version. Take them back with the existing undo, then go on. Their content comes back with the same update, so nothing is at risk:

```python
files = pullfiles.UpdateFiles(ctx, custom, before, tip, changes)
leftover = {item.path for item in files.files if files.look(item) is State.NEW and is_in_status(item)}
if leftover:
    put the index entries of exactly these paths back to `before`
    files.put_back(only=frozenset(leftover))
    status = gitops.status_changes(ctx, custom)   # then decide as today
```

   An `AD` entry whose index id is the incoming one needs the same treatment. This must run after the overlap and LFS refusals, so that a refused Pull still changes nothing.

2. Let `overlap` ignore a path that both sides changed to the same blob id and mode. Git combines those cleanly (checked), and no two versions are mixed. This also frees a user who already followed the advice.

Add a test that ends the process between the two steps and then pulls again.

## Warnings

### WR-01: After an update that stopped halfway, "press Git > Pull again" leads to the same dead end

**Classification:** WARNING
**Blocks the release:** fix it with CR-01; the same change covers it
**File:** `kicad_lib_manager/gittexts.py:437-442`; `kicad_lib_manager/gitsync.py:1122-1124`
**Issue:** When the undo cannot put a file back, that file keeps the new version while the branch stays on the old commit. The sentence says `Close the programs that use them, then press Git > Pull again.` Pull then refuses, because the file differs from the last commit.

Scenario: the update changes two libraries. A program has the second one open for reading, so Git cannot replace it. The check before the write passes, because it only tries to open the file for writing. KiCad reads the first library, which just changed, while the undo runs. The user closes both programs and presses Pull again: `These files have changes that are not committed ... Commit them first`. After that commit, Pull answers `You and {host} both changed ...` every time.
**Confirmed by experiment:** yes, both steps. The two open files were injected at those moments.
**Fix:** Fix 1 of CR-01 recognises the file as the incoming version and takes it back, so the sentence becomes true.

### WR-02: Pull asks the user to commit files that Commit Changes does not show

**Classification:** WARNING
**Blocks the release:** no, it can wait (it needs a second Git tool)
**File:** `kicad_lib_manager/gitsync.py:977-979`, `:1126-1129`; `kicad_lib_manager/importer/pending.py:153-161`, `:382-396`
**Issue:** Pull reads every entry of `git status`. Commit Changes leaves out two kinds on purpose: a file that was marked for a commit and then deleted (`AD`), and a file taken out of Git's list whose content did not change (`D ` and `??`, hidden since the fix of IN-03). When such an entry exists, Pull cannot combine both sides, and its advice cannot be followed.

Scenario: the user marks a wrong import for a commit in another program, then removes the part with Delete Part or Replace Part. The app treats the file as never committed and leaves the `AD` entry in Git's list. Later both sides have commits. Pull says `These files are waiting for a commit ...: 3DModels/wrong.step. Commit them first (Git > Commit Changes...)`, and the menu item is greyed out with `Nothing to commit: every file in Custom is already committed.`
**Confirmed by experiment:** yes, for both kinds. The second kind also stops a plain move forward that touches the file.
**Fix:** These entries hold no work of the user. Before the decision, give exactly these paths their entry of the last commit again (the `reset -q <before>` with paths that Pull already uses), or leave them out of `staged_paths` and `uncommitted_in_the_way`. The commit step could also clear the `AD` entry of a file it took out of its plan.

### WR-03: Combining both sides fails where Git trusts Custom only through `safe.directory`

**Classification:** WARNING
**Blocks the release:** no, it can wait
**File:** `kicad_lib_manager/gitsync.py:1266-1302`
**Issue:** On a network share or an exFAT stick, Git does not see the user as the owner, and the user has to add Custom to `safe.directory`. The combining commit is now made in a new temporary folder that belongs to the same repository. Git checks the path of that folder against `safe.directory`, and it is never listed there.

Scenario: Custom is on a NAS and is listed in `safe.directory`. Check Remote, Push and a plain Pull work. Once both sides have commits, every Pull ends with `Git could not finish the update. Nothing was changed. Press Show to see what Git said, then try again.` Show names a temporary folder that no longer exists, so the advice Git prints there does not help either.
**Confirmed by experiment:** yes, with Git's own switch that assumes another owner (`GIT_TEST_ASSUME_DIFFERENT_OWNER`) and Custom listed as safe. No real share was used. The code of `a1b9b47` combined in the same setting.
**Fix:** Custom has already passed Git's check at this point, so the app may trust the folder it has just made. Pass `-c safe.directory=<that folder>` with the calls that run in it, and with the reads there (`head_commit`, `_parents`, the `rev-parse` in `_drop_aside`). Git 2.56 accepts the setting on the command line (checked); older versions were not tried. The user's own settings do not change.

### WR-04: New files get the wrong line ends when the same update changes `.gitattributes`

**Classification:** WARNING
**Blocks the release:** no, but the fix is one condition
**File:** `kicad_lib_manager/gitsync.py:1171-1199`
**Issue:** The first step writes the added files while the old `.gitattributes` still applies. The second step changes `.gitattributes` but does not write those files again.

Scenario: `core.autocrlf` is `true`, the usual setting of Git for Windows. On another computer the user adds `*.step -text` to an existing `.gitattributes` and commits a new 3D model. After the Pull the model on this computer has Windows line ends, so it is not the file that was sent. The Pull reports plain success, and the model is then listed as changed. Commit Changes offers to commit it, which would store the altered bytes for everybody, and the next update of that model is refused.
**Confirmed by experiment:** yes. The code of `a1b9b47` gives the exact bytes and a clean status.
**Fix:** Write everything in one step when the update touches a `.gitattributes` file that exists:

```python
if any(c.path.rpartition("/")[2] == ".gitattributes" and c.letter != "A" for c in rec.changes):
    return frozenset(), None  # the added files must be written under the new rules
```

### WR-05: Deleting a part that was renamed after its commit cannot be committed, with a false reason

**Classification:** WARNING
**Blocks the release:** no, it can wait (Git > Commit Changes... lists the part as removed)
**File:** `kicad_lib_manager/importer/delete_part.py:367-381`, `:539`, `:677-679`; `kicad_lib_manager/gittexts.py:36`
**Issue:** `is_never_committed` looks for the part's present name in the last commit. A part renamed in KiCad is not found, so the library file is left out of the commit plan. Its footprint and 3D model were committed and stay in the plan. The plan then removes files that the committed library still uses.

Scenario: `LM324N` is committed. The user renames it in KiCad, does not commit, and then deletes it with Delete Part.

- The Commit step of the Part Deleted window refuses: `LM324N.kicad_mod was deleted, but LM324N still uses it.` No such part exists any more.
- When another part shares the footprint, nothing is left in the plan, and the window says `Nothing to commit: the deleted files were never committed, so Git has nothing to record`. That is false: in the run, the library file itself had been committed and was now deleted.

**Confirmed by experiment:** yes, both. The code of `a1b9b47` commits the first case correctly.
**Fix:** Leave the library file out only when the rest of the library shows no removal. If a part of the committed library is missing from the new one, keep the library file in the plan:

```python
gone = committed_names - set(plan.remaining_names)   # names in the last commit's copy of this library
never_committed = uncommitted and part not in committed_names and not gone
```

### WR-06: A lock left by a Git that was ended blocks Custom for good

**Classification:** WARNING
**Blocks the release:** no, it can wait (not new)
**File:** `kicad_lib_manager/gitops.py:241-274` (`drop_own_locks`); `kicad_lib_manager/gittexts.py:260`
**Issue:** `drop_own_locks` runs only when the app's own time limit ended the step. When Git is ended together with the app (log-off, power loss), `index.lock` stays. Every later Pull says `Another program is using Custom right now. ... Close it (or wait a moment), then try again.` No such program exists, and waiting does not help. A commit fails with Git's raw message.
**Confirmed by experiment:** yes. Ending the whole process tree during a Pull left 180 of 400 models as untracked files and the lock. A lock that was a day old gave the same answer at each of two Pulls, and it was still there afterwards.
**Fix:** When a step fails because of the lock, check its age. If it is older than a few minutes, does not change and can be deleted (on Windows a lock in use cannot), either remove it after a question or say in the sentence that an earlier Git step was cut off and name the file.

## Info

### IN-01: Scripts of the user in a combine are not always run as before

**Classification:** WARNING (lowest tier)
**Blocks the release:** no
**File:** `kicad_lib_manager/gitsync.py:1266-1321`
**Issue:** Two differences, both confirmed against the code of `a1b9b47`:

- With `core.hooksPath` set to a folder inside Custom that is not committed (an ignored `.hooks/`), the scripts are not in the temporary folder. A `commit-msg` script that refuses the commit is skipped without a word, and the commit is made.
- A `post-merge` script runs twice, first in the temporary folder and then in Custom.

**Fix:** Pass the resolved scripts folder as an absolute `-c core.hooksPath=...` to the merge in the temporary folder. For the second point, a note in the code is enough.

### IN-02: A combine that was ended leaves its folder and a note in Custom's repository

**Classification:** WARNING (lowest tier)
**Blocks the release:** no
**File:** `kicad_lib_manager/gitsync.py:1266-1302`, `:1324-1339`
**Issue:** When the app ends while the combining commit is made, the temporary folder and the entry `worktrees/Custom` in the repository stay. Custom itself is untouched, and the next Pull combines normally. The app never removes the leftovers, and with a commit script present the folder holds a full copy of the files.
**Confirmed by experiment:** yes.
**Fix:** At the start of a combine, remove entries below `worktrees` whose folder begins with the app's own prefix `kicad-library-manager-pull-` and is older than a day, with that folder.

## The findings of the first review

| First review | State | What was tried |
|---|---|---|
| CR-01 undo of a Pull | closed | existing tests of saves at every moment; a held file with both values of `core.autocrlf` and with long paths |
| CR-02 model of a kept footprint | closed | existing tests; kept footprints with six forms of model link, plain import and replace, same answers as before |
| WR-01 commit after correcting an uncommitted part | closed, with gaps | see WR-02 and WR-05 |
| WR-02 "Nothing was changed" | closed | code read, existing tests |
| WR-03 other path forms of a model | closed | 16 forms; every one that can name the file keeps it |
| WR-04 letter case | closed | existing tests, files and folders |
| WR-05 Git LFS | closed | existing tests |
| WR-06 counts after a changed remote | closed | code read, existing tests |
| WR-07 time limit | closed | orphaned programs, a child that cannot join a job |
| WR-08 many files | closed | existing tests with a thousand files |
| WR-09 letter case in a commit | closed | the rest is in `deferred-items.md` |
| WR-10, WR-11 rewrite setting, sign-in helper | closed | code read |
| IN-01, IN-02 | closed | code read, existing tests |
| IN-03 | closed for the commit | Pull still trips over the entry, see WR-02 |

## What was checked and held

- Pull and its undo with spaces and umlauts, paths of 392 characters, both values of `core.autocrlf`, forward and combining, in a Custom that is a submodule of a parent repository. A detached HEAD is refused with a true sentence.
- The process runner: 250 MB of output, 60 MB of input, input nobody reads, a program left running on purpose (2 s wait, not ended), a time limit with an orphaned program, and 120 calls in parallel. No hang.
- Cancel of a Push while a `pre-push` script runs: it ended after 8 s and nothing arrived at the remote.
- 453 tests of the six related modules pass, the slow ones included.

Not covered: the windows, a real https host, a real network share or exFAT drive, a full disk, a signing program, a computer where Windows long paths are switched off, and systems other than Windows. The migration, `atomic_fixes.py` and `scan_cache.py` changes were read but not run.

---

_Reviewed: 2026-12-08_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
