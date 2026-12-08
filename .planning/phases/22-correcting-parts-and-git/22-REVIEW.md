---
phase: 22-correcting-parts-and-git
reviewed: 2026-12-08T00:00:00Z
depth: deep
diff_base: 41dbf6d
files_reviewed: 27
files_reviewed_list:
  - kicad_lib_manager/gitsync.py
  - kicad_lib_manager/gitaddress.py
  - kicad_lib_manager/gitconfig.py
  - kicad_lib_manager/gitstate.py
  - kicad_lib_manager/gitops.py
  - kicad_lib_manager/gittexts.py
  - kicad_lib_manager/counts.py
  - kicad_lib_manager/library_scanner.py
  - kicad_lib_manager/kicad_files.py
  - kicad_lib_manager/table_generator.py
  - kicad_lib_manager/selftest.py
  - kicad_lib_manager/importer/delete_part.py
  - kicad_lib_manager/importer/replace.py
  - kicad_lib_manager/importer/usage.py
  - kicad_lib_manager/importer/pending.py
  - kicad_lib_manager/importer/applier.py
  - kicad_lib_manager/importer/commit_step.py
  - kicad_lib_manager/importer/commit_gate.py
  - kicad_lib_manager/importer/commit_plan.py
  - kicad_lib_manager/importer/planner.py
  - kicad_lib_manager/importer/plan.py
  - kicad_lib_manager/importer/form.py
  - kicad_lib_manager/importer/downloads.py
  - kicad_lib_manager/importer/verify.py
  - kicad_lib_manager/importer/migration/applier.py
  - kicad_lib_manager/importer/migration/commitplan.py
  - kicad_lib_manager/importer/migration/precheck.py
findings:
  critical: 2
  warning: 11
  info: 3
  total: 16
  necessity: 0
status: issues_found
---

# Phase 22: Code Review Report (non-GUI code)

**Reviewed:** 2026-12-08
**Depth:** deep (cross-file, call chains)
**Files Reviewed:** 27
**Status:** issues_found

## Summary

The scope is the phase's Git, delete, replace and commit code below the windows (`41dbf6d..HEAD`). Every finding was reproduced by an experiment with the real functions in scratch folders, with local repositories only and no network. Where a fault had to be injected, the finding says so.

Two findings lose or remove files the user needs:

- **CR-01:** the undo of a Pull overwrites or deletes a file the user saved during the update, although Git itself had refused to touch it, and then says nothing was changed.
- **CR-02:** a Replace that keeps an existing footprint deletes the 3D model that footprint still links.

WR-01 is the most visible functional fault. After deleting or replacing a part that was never committed, the Commit step offers Commit and then fails with a raw Git error. That is the case the phase was built for.

No way was found for a password or key in a well-formed https address to reach a label, log or process argument, and no network step runs without a call from a click handler. The https sign-in against a real host was not exercised.

## Narrative Findings (AI reviewer)

## Critical Issues

### CR-01: The undo of a Pull destroys a file the user saved during the update

**Classification:** BLOCKER
**File:** `kicad_lib_manager/gitsync.py:1163-1169`, `:1112-1117`, `:1123-1129`
**Issue:** `_update` reads the status once (line 990), then runs more checks and starts the merge. When the merge fails, `_after_update` compares the status with the recorded one. A difference the *user* made counts as damage by the update, so `_undo` runs over every path of the update. It never checks that a file holds what the update wrote.

Scenarios, all ending in `Git could not finish the update, so it was undone and nothing was changed.`:

1. The update changes a library, and the user saves that library in KiCad after the status read. Git refuses correctly (`Your local changes ... would be overwritten by merge`). `_undo` then runs `checkout <before> -- <library>` and the edit is gone. The combine route does the same.
2. The update adds `3DModels/new.step`, and a file of that name appears after the check. Git refuses, and `_undo` deletes the user's file with `os.unlink`.
3. The user saves a file after Git wrote it, while the merge or a post-merge script still runs. `_complete` sees a changed path, and the whole update is undone with the user's save.

There is no backup and no Git object for the lost content. The window before the merge starts was 0.28 s (move forward) and 0.39 s (combine) on a tiny repository. It then lasts as long as the merge and its scripts run.
**Confirmed by experiment:** yes, all three. The save was injected through `on_apply` (1, 2) and a post-merge script (3).
**Fix:** Let the undo touch only what the update itself wrote:

```python
# per path of rec.changes, before any unlink or checkout
disk = read_bytes_or_none(custom / path)
if disk is None or disk in forms_of(tip, path):   # what the update wrote (CRLF and LF form), or missing
    restore(path)
elif disk not in forms_of(rec.before, path):
    foreign.append(path)                           # the user's own content: never touched, named in the answer
```

When HEAD is still `rec.before` and no path holds the new commit's content, Git refused before writing. Skip `_undo` and answer with `pull_uncommitted(foreign)`. In scenario 3, keep the finished update and the user's edit on top of it.

### CR-02: Replace deletes the 3D model that the replaced part still uses

**Classification:** BLOCKER
**File:** `kicad_lib_manager/importer/replace.py:730-731`, `:749-754`; `kicad_lib_manager/importer/usage.py:524-528`; `kicad_lib_manager/importer/applier.py:423-424`
**Issue:** `_settle` asks `users_after(..., skip=(library, part))` whether the old 3D model is still used. The part has the same name after the replace, so its *new* footprint link is skipped too. A model used only through the new footprint therefore has no user. The last check, `_ask_sole_use`, passes the same `skip` and has the same blind spot. `verify_install` checks the model only when `plan.model_file` is set, and it is `None` for a kept footprint.

Scenario: a part links `FP`, which names `OLDNAME.step`. The user has drawn a corrected footprint `FIXED` in KiCad with the same 3D model. They import the package again, tick Replace, type `FIXED` as the footprint name and choose Skip to keep the existing footprint. The plan is not blocked. It deletes `FP.kicad_mod` **and** `OLDNAME.step`, and reports success. The part now links `FIXED`, whose model file is gone. The model is in the list of files to be removed and in the backup folder, but nothing says the part needs it.
**Confirmed by experiment:** yes, with `build_replace_plan` and `apply_plan`.
**Fix:** The overrides already hold the library as it will be, so a *deletion* must be judged without `skip`. Only a file overwritten in place needs it:

```python
# replace._settle.decide: the planned symbol is a real user of what it links
users = usage.users_after(layout, [path], overrides)[path]

# applier._ask_sole_use: ask in two groups
deleted = {op.path for op in plan.ops if op.kind == "delete"}
found = usage.users_after(plan.layout, [p for p in plan.sole_use if p in deleted], overrides)
found |= usage.users_after(plan.layout, [p for p in plan.sole_use if p not in deleted], overrides, skip=skip)
```

When the symbol is not rewritten, the library on disk gives the same answer. Also let `verify_install` check the 3D model of a kept footprint.

## Warnings

### WR-01: The Commit step fails after deleting or replacing a part that was never committed

**Classification:** WARNING (fix before the release: it is the phase's main scenario)
**File:** `kicad_lib_manager/importer/commit_step.py:977-985`; `kicad_lib_manager/importer/delete_part.py:607-612`; `kicad_lib_manager/importer/commit_plan.py:157-177`
**Issue:** Both commit plans list every removed file as `deleted=True`, also files Git never tracked. `run_commit` treats an untracked path as new and runs `git add -N` on a file that no longer exists.

Scenario: import a part with the wrong footprint, do not commit, import the right package with Replace, press Commit. The probe says `ready`, then: `Commit in Custom failed (git exit 128); nothing was committed` and `fatal: pathspec '.../WRONG_FP.kicad_mod' did not match any files`. Delete Part on an uncommitted part fails the same way, even when nothing is left to commit. Git > Commit Changes... still works.
**Confirmed by experiment:** yes, for both. The same replace commits fine when the old part was committed.
**Fix:** Drop `deleted` files that Git does not track, in `probe_commit` and `run_commit` alike, and count them as identical to the last commit. The delete case then reports that nothing is left to commit:

```python
gone = {f.rel for f in cplan.files if f.deleted and f.rel not in tracked}
rels = [f.rel for f in cplan.files if f.rel not in gone]
```

### WR-02: Delete Part says "Nothing was changed" when files could not be put back

**Classification:** WARNING
**File:** `kicad_lib_manager/importer/delete_part.py:562-572` (sentence at `:132-136`)
**Issue:** Every failure other than a stale plan becomes `delete_failed_text`, which claims `Nothing was changed.` `apply_delete` ignores `install.rollback_failed`. Replace handles it with `not_restored_text`.

Scenario: the 3D model is open in another program, so the delete fails, and the library file is locked when it has to be restored. The dialog says nothing was changed, but the part is gone from the library while its footprint and model stay. The main window shows only the first issue in the dialog and does not read Custom again.
**Confirmed by experiment:** yes. The open model was real and the failed restore was injected.
**Fix:** When any issue has the code `install.rollback_failed`, lead with a sentence like `not_restored_text` that names the backup folder, and rescan Custom.

### WR-03: A 3D model is deleted although another footprint names it in another path form

**Classification:** WARNING
**File:** `kicad_lib_manager/importer/usage.py:402-408`
**Issue:** `_model_matches` knows only `${CUSTOM_3DMODEL_DIR}/<file>` and paths that end in `/3dmodels/<file>`. Any other spelling is "not a user", which breaks the module's own rule that doubt keeps the file.

Scenario: part B's footprint names `$(CUSTOM_3DMODEL_DIR)/PART1.step`, `${CUSTOM_3DMODEL_DIR}/./PART1.step` or `${MY_MODELS}/PART1.step`, with the user's own variable set to the same folder. Deleting part A, whose footprint names `${CUSTOM_3DMODEL_DIR}/PART1.step`, plans to delete the file and lists nothing as kept.
**Confirmed by experiment:** yes, for all three forms. `${KICAD_LIB_GITHUB}/Custom/3DModels/...` is recognised.
**Fix:** Normalise the path (`$(X)` to `${X}`, `.` and `..` segments). For a variable that is neither `CUSTOM_3DMODEL_DIR` nor one of KiCad's own, count a footprint whose last path segment equals the model's file name as a user.

### WR-04: A rename that only changes letter case blocks Pull for good, with a false reason

**Classification:** WARNING
**File:** `kicad_lib_manager/gitsync.py:862-867`
**Issue:** For an added path, `uncommitted_in_the_way` treats any existing file as uncommitted work. On Windows the old spelling answers for the new one.

Scenario: another computer renames `3DModels/lm324n.step` to `3DModels/LM324N.step` and pushes. Custom is clean. Pull answers `These files have changes that are not committed ... Commit them first`, while Commit Changes has nothing to commit. Every later Pull fails the same way, so no later update arrives either. By the same code, a folder replaced by a file of that name (or the reverse) is refused too; that variant was not run.
**Confirmed by experiment:** yes, for the rename.
**Fix:** Skip the existence test when the update also deletes a path that equals the added one with case folded, provided that old path is clean in the status. The result still has to be checked on a case-insensitive volume. If such an update stays refused, give it its own true sentence.

### WR-05: Pull and its undo turn Git LFS models into pointer files without a word

**Classification:** WARNING
**File:** `kicad_lib_manager/gitsync.py:85`, `:792-793`, `:1126-1129`
**Issue:** `_APPLY_ENV` sets `GIT_LFS_SKIP_SMUDGE=1` for the merge and for the undo's `checkout`. With 3D models in Git LFS, Git writes the short pointer text instead of the model.

- A successful Pull of a changed model leaves a 129-byte text file where a working model was, and reports plain success.
- An undone Pull replaces the *old* model with its pointer too, although the content is in the local LFS store. The answer is `it was undone and nothing was changed`, and `git status` shows nothing.

**Confirmed by experiment:** yes, both, with git-lfs and local repositories.
**Fix:** Do not set the variable for the undo's `checkout`. Before the first write, refuse an update whose changed paths have `filter=lfs`, with a sentence that points to a Git tool, or say after the Pull which models still need a download.

### WR-06: Wrong commit counts after the remote is changed or added again

**Classification:** WARNING
**File:** `kicad_lib_manager/gitconfig.py:314-318`; `kicad_lib_manager/gitsync.py:576`, `:703`, `:486-487`; `kicad_lib_manager/importer/commit_step.py:559-563`
**Issue:** `remote set-url` keeps the tracking branches of the *old* repository, and `_commits_to_send` counts against them.

1. Custom is fully pushed to one address. The user saves the address of a new empty repository and presses Push. The heading count is 0 and the result reads `Pushed 0 commits to {host} (branch main).`, although the whole history was sent.
2. The user removes the remote and saves the same address again. Check Remote says `Custom is up to date`, but it skips the fetch because the commit is known here, so no tracking branch exists. After one new commit the Commit step says `Not pushed: 6 commits wait.` Only one does.

**Confirmed by experiment:** yes, both.
**Fix:** When the address changes, drop the old tracking branches (for example `remote remove`, then `remote add`). For a new branch (flag `*`), count all commits of HEAD when the remote was empty, or leave the count out. After a check that needed no fetch, update the tracking branch to the confirmed commit.

### WR-07: The time limit of the update does not end it

**Classification:** WARNING
**File:** `kicad_lib_manager/gitsync.py:795-798`; `kicad_lib_manager/procs.py:101-113`
**Issue:** `_apply` uses `run_process`, which is `subprocess.run` with a timeout. On Windows that ends only the process it started, then waits without a limit until every child has closed the output pipes. A user script started by Git keeps them open.

Scenario: a post-merge or commit-msg script, or a signing program, waits for input that never comes. The 300 s limit passes and Pull still does not return. Cancel is off in this stage and closing the app waits for it, so the user has to end the app by force. `run_git` uses the same runner, so the 300 s commit limit has the same weakness.
**Confirmed by experiment:** yes. With the limit set to 2 s and a script that runs 12 s, Pull returned after 13.8 s.
**Fix:** Run these calls through `procs.start_process(...).run(timeout=...)`, which ends the process tree and has a grace time for held pipes. Judge and undo only after the tree has ended.

### WR-08: Commit Changes cannot commit several hundred files at once

**Classification:** WARNING
**File:** `kicad_lib_manager/gitops.py:314` (called at `kicad_lib_manager/importer/commit_step.py:624` and `:977`)
**Issue:** `tracked_paths` passes every path as a command-line argument. Windows limits a command line to about 32,000 characters. The other path lists already go through stdin.

Scenario: a user opens a collection with about 200 uncommitted parts (three files each) and presses Commit with everything ticked, which is the default. The window says ready, then: `Commit in Custom failed: Could not run git: The filename or extension is too long; nothing was committed`.
**Confirmed by experiment:** yes. A lookup of 300 paths passes and one of 600 fails. A Commit Changes plan of 611 files was refused.
**Fix:** Ask in batches, for example at most 200 paths or 20,000 characters per call, and join the answers.

### WR-09: An import's Commit fails when a model comes back with another letter case

**Classification:** WARNING
**File:** `kicad_lib_manager/importer/commit_step.py:977-987`
**Issue:** `run_commit` uses the spelling on disk, while Git's list still has the old one. With `core.ignorecase=true`, `git add -N` keeps the old entry, and `commit --only` then does not find the new spelling.

Scenario: `LM324N.step` is committed. The user deletes the part, skips that commit, and imports another vendor's package whose model ends in `.STEP`. Commit fails with `pathspec '3DModels/LM324N.STEP' did not match any file(s) known to git`.
**Confirmed by experiment:** yes, at the level of `run_commit` with the same file states.
**Fix:** Map each planned path to the spelling Git tracks when one exists with case folded, and use it for `add`, `commit` and the check of the committed files.

### WR-10: "Not an https web address" is shown for a remote that is one

**Classification:** WARNING
**File:** `kicad_lib_manager/gittexts.py:246-247`; `kicad_lib_manager/gitsync.py:355-356`
**Issue:** Many developers have a setting that rewrites `https://github.com/` to an ssh address (`url.<ssh address>.insteadOf` or `pushInsteadOf`). The policy rightly blocks ssh, but the answer is `The remote of Custom is not an https web address ... save the https address of the repository`. It already is the https address, so saving it again changes nothing and the user is stuck.
**Confirmed by experiment:** yes, with `insteadOf`. Git stopped before any connection.
**Fix:** `preflight` has already proved that the stored address is https, so `UNSUPPORTED` after it needs its own sentence: a Git setting on this computer sends this address another way, remove that rewrite for this host.

### WR-11: A sign-in helper set for one host is not seen, so Check Remote, Push and Pull refuse

**Classification:** WARNING
**File:** `kicad_lib_manager/gitconfig.py:350-353`
**Issue:** `sign_in_helper` reads only the general `credential.helper`. The GitHub command-line tool writes its helper as `credential.https://github.com.helper`.

Scenario: Git was installed without its credential manager and the user signs in with the GitHub tool. Git works in a terminal, but the app says `Git on this computer has no sign-in helper` and starts nothing.
**Confirmed by experiment:** yes. The app answers False while `git config --get-urlmatch` returns the helper.
**Fix:** Pass the checked address and use `config --get-urlmatch credential.helper <address>`.

## Info

### IN-01: A commit made while a Push runs is counted as already sent

**File:** `kicad_lib_manager/gitsync.py:699-704`
**Issue:** After a successful push, `tip` is read from HEAD and not from what was sent. If another Git program commits during the push, the outcome names the new commit as the remote's newest, with 0 to push. Push is then greyed out with `{host} has all your commits` until the next Check Remote.
**Confirmed by experiment:** yes, for the outcome. The menu state follows from `gitstate.push_state`.
**Fix:** Record HEAD before the push, push that commit id, and report it as `tip`.

### IN-02: A file saved between the gate and the commit is committed unchecked

**File:** `kicad_lib_manager/importer/commit_step.py:590-619`, `:987`, `:1007`
**Issue:** The stale-file check runs first, then the atomic gate, then the commit. The check after the commit compares only file names. A library saved in KiCad after the gate has read it is committed as it is, and a part that breaks the atomic rule can pass with a success message.
**Confirmed by experiment:** yes. The save was injected right before `git commit`.
**Fix:** Run `changed_since_install` again directly before `commit_paths`, and compare the committed content with the expected hashes afterwards.

### IN-03: A file taken out of Git's list but still on disk can never be committed

**File:** `kicad_lib_manager/importer/pending.py:219-221`
**Issue:** After `git rm --cached <file>` in another tool, `git status` gives two entries for the path (`D ` and `??`). `setdefault` keeps the first, so the file counts as removed while it exists. Commit stays off with `changed after this window read it ... Click Check again`, and checking again gives the same answer.
**Confirmed by experiment:** yes, for the classification and the refusal.
**Fix:** When a path has both entries, classify it as changed.

## What was checked and held

- Preflight, the https-only policy and the stripping of user parts and keys from what Git prints.
- The exact argument forms of Push and Pull, with no force, no delete and no hard reset.
- Refusal of links and `..` paths before a delete, backups before the first write, and the restore when one delete fails.
- The Commit Changes file list: in the code read, it holds the ticked parts' files and nothing else.
- The alert about hidden characters in `gitconfig.py:50` is harmless. They are the line and paragraph separators the name check rejects.

Not covered: the windows themselves, a real https host with its sign-in, and systems other than Windows. `library_scanner.scan_own` and the migration changes were read but not run.

---

_Reviewed: 2026-12-08_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: deep_
