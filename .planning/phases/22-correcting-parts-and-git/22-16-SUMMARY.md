---
phase: 22-correcting-parts-and-git
plan: 16
subsystem: ui
tags: [git, pull, fast-forward, scan, pyside6, plain-language, pytest]

requires:
  - phase: 22-15
    provides: gitsync (preflight, classify, _exec, SyncOutcome, push), GitStepDialog and SyncCore, SyncCounts kept by the main window, make_remote_for, the _no_network_git guard
  - phase: 22-14
    provides: Check Remote, the fetch of the one branch, the step window
provides:
  - gitsync.pull (the simple case of D-07: only the remote has news) with APPLY_SUBCOMMANDS, APPLY_POLICY, uncommitted_in_the_way, locked_files
  - gitops.merge_base, ahead_behind, changed_between, unmerged_paths (read-only)
  - Git > Pull (MainWindow._act_pull, gitstate.PULL, pull_state, BUSY_PULL, BUSY_COMMIT)
  - GitStepDialog: Cancel off from the first written file, add_result_line, action
  - library_scanner.scan_own and MainWindow._rescan_own (Custom read again, other sources kept)
  - tests: second_clone and locked_file fixtures, tests/test_gitsync_pull.py (real Git), tests/test_main_window_pull.py
affects: [22-17, 22-18, git-menu, scan]

actuals:
  tokens: 43500
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 496654b..38608df (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A Pull decides everything from local reads before the first write (shared history, uncommitted work in the way in any letter case, files held open, unfinished step) and then makes one merge --ff-only of the full commit id; HEAD at that id is the success, whatever Git's exit code said"
    - "Local commands that change files go through gitsync._apply (APPLY_SUBCOMMANDS, APPLY_POLICY, no network policy), never through gitops.run_git, whose allow-list stays unchanged"
    - "Custom is read again alone: scan_own merges like scan_source, with full-scan-needed Issues for the cases it cannot tell apart"

key-files:
  created:
    - tests/test_gitsync_pull.py
    - tests/test_main_window_pull.py
  modified:
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/git_step_dialog.py
    - CLAUDE.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - tests/gitfixtures.py
    - tests/test_gitsync.py
    - tests/test_gitops.py
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_git_step_dialog.py
    - tests/test_menu_regroup.py
    - tests/test_scan_source.py

key-decisions:
  - "Pull checks every status code (changed, staged, deleted, untracked) case-folded against the paths the update writes, a file against a folder of that name in both directions, and files on the disk that Git does not list (ignored) where the update adds one"
  - "Files held open are found by opening each file the update replaces or deletes for writing (a read-only attribute is left to Git); this runs before anything is written"
  - "The two failure sentences of an update that ended badly (nothing differs / files may have changed) are interim: plan 22-17's undo replaces the second"
  - "Counts learned by any answer are kept (a refusal that carries both counts too), so Pull and Push read the same truth"
  - "Pull waits for the Commit Changes window and for a running pull with two busy sentences of its own; the general _git_busy_reason gets only the running pull"

patterns-established:
  - "scan_own / _rescan_own are the one way a change of Custom from outside reads Custom again; plan 22-18 (delete) calls _rescan_own(on_done)"

requirements-completed: []

coverage:
  - id: D1
    description: "Git > Pull brings the remote's new commits into Custom when only the remote has news: Custom moves forward to exactly the remote's newest commit (files, index, branch), nothing is committed, unrelated uncommitted work stays; the result says how many commits and files"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_pull_moves_forward, #test_pull_brings_several_commits_and_a_deleted_file, #test_other_uncommitted_work_stays_and_the_users_auto_stash_setting_is_not_used, #test_a_script_of_the_user_that_fails_after_the_update_does_not_change_the_success"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py#test_a_pull_moves_forward_with_one_merge_call_and_tells_the_window_right_before_it, #test_the_move_forward_is_one_merge_of_the_full_id_with_the_apply_policy"
        status: pass
    human_judgment: false
  - id: D2
    description: "The pre-check stops the Pull before anything is written for uncommitted work (changed, staged, deleted, untracked, other letter case, file where a folder is wanted, ignored file), a file held open, an unfinished step and a repository not made from Custom; HEAD, index and files are byte for byte as before; the sentence names the files and the next step"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_pull.py (the uncommitted, staged, deleted, untracked, letter case, folder, ignored-file, held-open, unfinished-step and unrelated-history tests, each against a snapshot)"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py (uncommitted_in_the_way and locked_files, the refusal sentences word for word)"
        status: pass
    human_judgment: false
  - id: D3
    description: "D-08 and GIT-03 concurrency: nothing pulls by itself; Cancel works while the remote is contacted and is off from the first written file (disabled with its tip, Esc and the close box do nothing, the app's close waits); both-sides news writes nothing"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_git_step_dialog.py (Pull block), tests/test_main_window_pull.py#test_nothing_pulls_by_itself_at_start_after_a_scan_a_commit_or_a_folder_switch, #test_closing_the_main_window_during_the_update_waits_for_it_to_end"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_pull.py#test_cancel_works_until_the_update_and_nothing_changes, #test_both_sides_with_news_write_nothing_in_this_version"
        status: pass
    human_judgment: false
  - id: D4
    description: "The Pull item: Pu&ll / Pu&ll (1 commit), rules 1 to 3, busy rules 4 to 7 plus a running pull and the Commit Changes window, 9, 10, 11; the menu layout has 37 entries, mnemonics C K P L R H N, no shortcut"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (Pull block), tests/test_main_window_pull.py (item, busy rules, counts), tests/test_menu_regroup.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "After a Pull that changed files only Custom is read again (no Loading Libraries window, ticks kept, a new library unticked, other sources and their lines kept, saved scan rewritten); a state read follows every Pull whatever its outcome"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_scan_source.py (scan_own equals scan_all for an added, a changed, a removed library and an emptied Custom; reads nothing of another source; skip; progress; the full-scan-needed Issues)"
        status: pass
      - kind: integration
        ref: "tests/test_main_window_pull.py#test_rescan_own_with_the_real_scan_keeps_a_catalog_librarys_libraries_and_ticks and the _rescan_own tests"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the step window and the Git menu look for every Pull state, and whether a KiCad user understands each refusal and its next step"
    verification:
      - kind: manual_procedural
        ref: "shots22/pull.png (offscreen, Segoe UI 9): read with the Read tool, one defect found and fixed"
        status: pass
    human_judgment: true
    rationale: "The wording and the look on the owner's screen, and the first real use against a real GitHub repository, are for the owner"

duration: about 1h 50min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 496654bc56a87151d92bf60a184c575e5ca2ee5a
plan_head_after: 38608dfe3ea7afcde19bfb21ee44fb785405f1ef
---

# Phase 22 Plan 16: Pull (the simple case) Summary

**Git > Pull asks the remote with Git's own sign-in, decides from local reads whether every file it would touch is safe (uncommitted work in any letter case, files held open, unfinished step, foreign history), then moves Custom forward with one `merge --ff-only <full id>` and shows the result by reading only Custom again with the ticks kept; both-sides news and a failed update are told honestly and the undo is plan 22-17.**

## Accomplishments

- **gitsync.pull.** Preflight, `ls-remote`, fetch of the one branch (Cancel works until here), then local analysis: `merge_base` (none: the "not made from Custom" sentence, never joined), `ahead_behind` (nothing behind: `Nothing to pull: ...`; both sides: kind `both`, nothing written), `changed_between` (no renames), `status_changes`, then `uncommitted_in_the_way`, `locked_files` and the unfinished-step check. Only then `on_apply()` and `_apply(git, "merge", ["--ff-only", tip])`. Success is `HEAD == tip` and no unmerged path. The apply runs through `gitsync._apply` (`APPLY_SUBCOMMANDS = {merge, checkout}`, `APPLY_POLICY`: fsmonitor off, no submodule recursion, plain file names, the user's `merge.autoStash` off; `GIT_LFS_SKIP_SMUDGE=1`), so `gitops.ALLOWED_SUBCOMMANDS` is unchanged.
- **Decision table of pull (22-16 part).**

| What it finds | Kind | Written? |
|---|---|---|
| preflight refusals (no remote, not https, secret, two addresses, not on a branch, unfinished step, no helper, no commits) | their kinds | no |
| remote empty or without this branch | `nothing_to_pull` | no |
| fetch or listing fails / Cancel | failure keys / `cancelled` | no |
| no common history | `unrelated` | no |
| behind 0 | `nothing_to_pull` (ahead kept) | no |
| ahead > 0 and behind > 0 | `both` (interim sentence) | no |
| uncommitted work in the way | `uncommitted_files` (names, at most 5 then `and k more`) | no |
| a file held open | `files_in_use` | no |
| unfinished step right before the update | `unfinished_step` | no |
| Cancel right before the update | `cancelled` | no |
| update ends with `HEAD == tip` | `pulled` (success whatever the exit code) | yes |
| update fails, HEAD and status as before | `update_failed` ("Nothing was changed") | no |
| update fails, state differs | `update_failed` ("may have been changed") | partly (22-17 undoes) |

- **Main window.** `_act_pull` (between Push and Remote...), `_open_pull` (a trigger while disabled gives a `Pull` information dialog with the tip, as the contract says), `BUSY_PULL` in `_git_busy_reason` while the pull runs, `BUSY_COMMIT` only for Pull (`_pull_busy_reason`), counts kept from every answer that learned both (so a refusal with counts keeps them), `_after_pull` (rescan then state read for a changed or half-changed Custom, state read otherwise).
- **`_rescan_own(on_done=None)`.** Runs `scan_own` on `CatalogRescanWorker` (kind `own`): `_set_scan_running(True)`, saved scan rewritten by the worker, `_copy_selection` (ticks kept, new library unticked), `_trim_collided_selection`, catalog window told, `Rescanned Custom: no warnings` / `n warnings`; an Issue or a failed worker runs the quiet full scan; asked while a scan runs it waits and starts at that scan's end; a full-scan request during it is refused like any running scan. `on_done` callbacks run once after the read ended (the hook 22-17 uses for its added lines).
- **scan_own.** Custom's libraries, 3D model lines, atomic check, change marks and the lines that span sources are fresh; everything else is kept. Equal to `scan_all` of the same tree for an added, a changed, a removed library and an emptied Custom, with a skipped Custom, and it lists no folder or file of another source.
- **Step window.** Cancel disabled with `The update cannot be stopped halfway.` from the first written file, Esc and the close box do nothing then, no still-waiting line, `add_result_line(text, level)`, `action`.
- **Docs.** CLAUDE.md (Pull bullet, Menu Bar line), UI-SPEC sections 4 and 4b (the 22-15 Push sentences: cancel before and after the sending began, lost connection; the 22-16 Pull sentences and the two busy sentences, each marked as added).

## Task Commits

1. **Task 1 (tracer): gitsync.pull, the Pull item, the step window changes, _rescan_own as the quiet full scan, fixtures, tests, CLAUDE.md** - `6b0678f` (feat)
2. **Task 2: scan_own, _rescan_own on the one-source worker, add_result_line re-fit, UI-SPEC** - `38608df` (feat)

The tracer gate (interactive, automated-only verify) was re-run after Task 1: `test_gitsync_pull.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (67 passed) and the second command (821 passed). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1: `--full` on test_gitsync_pull.py + test_commit_changes_git.py + test_main_window_commit_button.py: 67 passed (21 of them real Git against local bare repositories, about 90 s serial); test_main_window_pull.py, test_git_step_dialog.py, test_gitsync.py, test_gitstate.py, test_menu_regroup.py, test_gitops.py (plus test_git_menu, test_plain_language, test_help_dialog, test_docs_split, test_layering, test_catalog_layering): 821 passed with `-n 0`.
- Task 2: test_scan_source.py, test_rescan_library.py, test_scan_changes.py, test_main_window_pull.py, test_main_window_catalog_jobs.py: 119 passed; the Git slow modules again with `--full` (test_gitsync_pull, test_gitsync_git, test_commit_changes_git, test_main_window_commit_button): 89 passed.
- New modules run once with `-n 0` and once with workers.
- **Quick gate (`pytest -x -q`): 8159 passed, 4 skipped** (three symlink privilege skips, one real-KiCad-config skip; budget 10), 140 s.
- Pre-publish scan of the files of each commit and of the Phase 22 folder: clean.

## Picture

`shots22/pull.png` in the session scratchpad (never committed), with `pull_1.png` to `pull_20.png`: offscreen, Segoe UI 9, made-up `github.com` addresses. Read with the Read tool: contacting (Cancel on), updating (Cancel off), pulled, pulled with two lines added under the result, nothing to pull (neutral), uncommitted files (three, and eight with `and 3 more`), one file and several files held open, both sides (interim), update failed (Show open, and the may-have-changed text), cancelled, not reachable, not made from Custom, and the Git menu in five states (plain, `Pull (1 commit)`, both sides, nothing to pull, while a pull runs). One real defect found: the lines added under a result were drawn as empty boxes (the height was fixed before the layout saw them); fixed in `38608df` and pinned by a test. No other defect; the long file names elide in the middle.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Lines added under the result were collapsed to empty boxes**
- **Found during:** Task 2 (the picture)
- **Fix:** `add_result_line` invalidates and activates the layout and fits the height now and once more after the event loop; a test checks the lines are as tall as their text
- **Commit:** `38608df`

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **The lock check and the "ignored file" check are in this plan, not 22-17.** The brief says the pre-check must stop for a file open in KiCad and for any file in the way; 22-17 keeps the undo after a failure that happens anyway. the fixture `locked_file` (planned for 22-17) exists already; 22-17 only needs to use it.
- **The pre-check sentence for a held-open file is new** (UI-SPEC has only the "undone" sentence of 22-17): `Nothing was changed. {file} is in use by another program, so the update cannot replace it. Close the program that has it open (KiCad, for example), then pull again.` Marked as added in UI-SPEC 4b.
- **Interim sentences** for both-sides news and for an update that ended badly are mine (marked as added): they claim only what is certain (HEAD and the status are compared with the state recorded before the update).
- **`APPLY_SUBCOMMANDS` runs through `gitsync._apply`, not `_exec`/`_start_process`:** the update is local, needs no sign-in, no stall guard and no cancel, and the `_no_network_git` guard (which requires the file-transport permission) must not see it. It uses `procs.run_process` with the local runner of `SyncGit`, so tests inject a fake runner the same way as for the local reads. `merge.autoStash=false` is added to the policy (the user's own setting could set files aside and bring them back).
- **`check_remote` shares a new `_fetch_tip` helper with `pull`** (the code was identical); behaviour and tests unchanged.
- **gitstate.menu_states passes `busy` to Pull too**; `BUSY_PULL` and `BUSY_COMMIT` are new sentences (UI-SPEC 4b note).
- **`_on_sync_outcome` keeps the counts of any answer that learned both** (the plan said ok answers and REJECTED_NEWS); Push's refusal tests still pass.
- **`SyncCore.pull` defaults to `gitsync.pull`;** test_git_step_dialog's "has no pull yet" tests changed by the plan.
- **Pinned tests changed by the plan:** `test_menu_states_has_one_key_per_item...` (adds `pull`), the Git layout tests in test_git_menu.py, test_menu_regroup.py (37 entries, SAME_OBJECTS, MNEMONICS `C K P L R H N`, DISABLED_DURING_SCAN has `Git > Pull`), test_git_step_dialog.py (the two Pull-less default-core tests). test_plain_language, test_gitops (subprocess import list, EXPECTED_ALLOWED) are unchanged.
- **Tests outside the plan's file list:** none beyond test_scan_source.py and the new modules listed. The plan named tests/test_gitsync.py for the locked-file case; it is there (Windows only, one `skipif` that does not skip on Windows).
- **Commit trailer:** `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` as the orchestrator's brief orders (the repository's history carries that line); this session's own model name is another.
- **CRLF files** (`main_window.py`, `gitops.py`, `library_scanner.py`, `CLAUDE.md`, `tests/gitfixtures.py`, `tests/test_gitops.py`) were edited with the Edit tool or a script that keeps CRLF; the CRLF count equals the line count in each.
- **Not run:** no test or experiment used the network, GitHub or the real sign-in store; every remote is a bare repository in a pytest folder, every "other computer" a second scratch clone.

**Total deviations:** 1 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour except the earlier lock check and the interim sentences.

## What only the owner's hand test can prove

- A real Pull from a real GitHub repository with the real sign-in, and that Cancel ends the helper during the contact stage.
- That a file open in KiCad on the owner's machine really makes the open-for-writing probe fail (Windows sharing depends on how KiCad opens its files), and what KiCad does when files change under it.
- How the step window and the menu look and read on the real screen.

## Known Stubs

None. The interim sentences (both-sides news, update failed with files possibly changed) are deliberate and are replaced by plan 22-17.

## Next Phase Readiness (what is still unsafe or missing until 22-17)

- **Pull must not be released or built for the owner before plan 22-17.** It adds the restore after a failed update: until then an update that fails after writing some files (a file locked after the check, a script, a full disk) leaves Custom half updated, and the app only says so honestly (`... some files of Custom may have been changed ...`); it does not put the files back.
- Both-sides news is refused with an interim sentence: the combine (one new commit, `Combine changes from {host}`), the same-file refusal naming the files, the identity check and the overlap rule are 22-17.
- Not yet there: the atomic-rule line after an update (`After this update n parts no longer pass ...`), the wrong-checkout sentence (D-26) after a Pull, the User Guide paragraph and menu row for Pull. `_rescan_own(on_done)` and `GitStepDialog.add_result_line` are ready for them.

## Signatures for later plans

```python
# kicad_lib_manager/gitops.py (CRLF)
merge_base(ctx, repo, a, b) -> str | None | Issue          # None: no common history
ahead_behind(ctx, repo, a, b) -> (a_only, b_only) | None
changed_between(ctx, repo, old, new) -> [(letter A|M|D|T, path)] | Issue
unmerged_paths(ctx, repo) -> [path] | Issue

# kicad_lib_manager/gitsync.py (LF)
APPLY_SUBCOMMANDS = {"merge", "checkout"}; APPLY_POLICY; APPLY_TIMEOUT = 300.0
PULLED, NOTHING_TO_PULL, BOTH, UNCOMMITTED, FILES_IN_USE, UPDATE_FAILED, PULL_KINDS
pull(root, *, git=None, stop=None, on_step=None, on_apply=None) -> SyncOutcome
_move_forward(git, prepared, tip, behind, stop, step, on_apply)      # 22-17 puts the combine beside it
_apply_argv(git, sub, args, repo); _apply(git, sub, args, *, repo, timeout) -> GitRun | Issue
uncommitted_in_the_way(custom, status, changes) -> [path]; locked_files(custom, changes) -> [path]; _ancestors(path)
_fetch_tip(git, prepared, tip, stop, step, step_name, cancelled) -> SyncOutcome | None

# kicad_lib_manager/gittexts.py
PULL_CANCELLED, PULL_UPDATING, UPDATE_NOT_STOPPABLE, FILES_SHOWN, pulled(host, commits, files), nothing_to_pull(host),
pull_both_sides(host), pull_uncommitted(files), pull_in_use(files), PULL_FAILED_UNCHANGED, PULL_FAILED_CHANGED

# kicad_lib_manager/gitstate.py
PULL, PULL_ITEM_TEXT, pull_text(count), pull_state(state, busy, counts), BUSY_PULL, BUSY_COMMIT

# kicad_lib_manager/library_scanner.py (CRLF)
scan_own(repo_root, previous, kicad_fp_dir=None, *, model_vars=None, prefixes=None, progress=None) -> ScanResult | Issue

# kicad_lib_manager/main_window.py (CRLF)
_act_pull, _open_pull, _pull_busy_reason, _after_pull(outcome)
_rescan_own(on_done=None), _start_own_rescan, _on_own_rescanned, _own_full_scan; flags _own_rescan_waiting, _own_rescan_started, _own_rescan_done, _own_worker
CatalogRescanWorker kind "own"

# kicad_lib_manager/widgets/git_step_dialog.py
SyncCore(pull=gitsync.pull) called as pull(root, stop=, on_step=, on_apply=); GitStepDialog.add_result_line(text, level), .extra_lines(), .action

# tests
gitfixtures.second_clone(repos, bare, *, name, branch) -> SecondClone(write, delete, commit, push, tip, change); gitfixtures.locked_file(path)
tests/test_gitsync.py: Pulling(Local) fake and run_pull(); tests/test_main_window_pull.py: FakePull and the make_window fixture with fake scan_all and scan_own
```

## Self-Check: PASSED

- Created files exist: tests/test_gitsync_pull.py, tests/test_main_window_pull.py; modified files listed above exist.
- Commits `6b0678f` and `38608df` are on `main`; `git rev-list --count 496654b..HEAD` was 2 before this summary.
- Acceptance: `grep -c "^def pull" gitsync.py` 1; `grep -c "_act_pull" main_window.py` at least 2; `EXPECTED_ALLOWED` of tests/test_gitops.py unchanged; `grep -c "^def scan_own" library_scanner.py` 1; `grep -c "def _rescan_own" main_window.py` 1; both automated commands of both tasks pass; the quick run is green (8159 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
