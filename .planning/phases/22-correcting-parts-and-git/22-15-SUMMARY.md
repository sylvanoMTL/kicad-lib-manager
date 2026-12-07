---
phase: 22-correcting-parts-and-git
plan: 15
subsystem: ui
tags: [git, network, push, sign-in, pyside6, plain-language, pytest]

requires:
  - phase: 22-14
    provides: gitsync (preflight, classify, _exec, SyncOutcome), GitStepDialog and SyncCore, SyncCounts kept by the main window, the _no_network_git guard, make_remote_for
provides:
  - gitsync.push (read from Git's status line) and push in SYNC_SUBCOMMANDS
  - gitsync.PUSH_POLICY (settings that could widen a push are switched off for a push only)
  - Git > Push (MainWindow._act_push, gitstate.PUSH, push_state, push_text, rules 9 to 11 with the kept counts)
  - GitState.ahead_of_tip and read_git_state(tip=...) (Push's count follows a commit without the network)
  - gittexts: pushed, nothing_to_push, push_scope, push_unknown, push_cancelled_unknown, network_failure for the Push refusals (with a branch)
  - GitStepDialog: scope line, on_count heading, Push cancel tip, neutral block for nothing to push
affects: [22-16, 22-17, git-menu, network]

actuals:
  tokens: 36000
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 3525247..f2d3f3d (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A push result is read from the porcelain status line of the one branch; prose is never parsed for the outcome"
    - "Certain or honest: a push ended after the commits began to be sent (a Writing objects line was seen) says it is not known whether they arrived and points to Check Remote; the kept counts are forgotten (SyncOutcome.uncertain)"
    - "A refusal because of news asks the remote what it has (check_remote, one more ls-remote and fetch inside the same step) so the menu can show both sides"

key-files:
  created: []
  modified:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/widgets/git_step_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - kicad_lib_manager/main_window.py
    - CLAUDE.md
    - tests/syncfixtures.py
    - tests/test_gitsync.py
    - tests/test_gitsync_git.py
    - tests/test_git_step_dialog.py
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_menu_regroup.py
    - tests/test_help_dialog.py

key-decisions:
  - "A Cancel, a stall or a lost connection after the commits began to be sent never says `Nothing was sent`: the outcome is `uncertain`, says so, points to Git > Check Remote, and the main window drops what it kept"
  - "The status line of the branch wins over everything: a push that finished right before Cancel was noticed is reported as sent"
  - "PUSH_POLICY (push.followTags=false, push.recurseSubmodules=no, remote.origin.mirror=false) is added to a push only, so the pinned policy list of fetch and ls-remote is unchanged"
  - "No second call for the count of commits sent: it is counted before (rev-list HEAD --not --remotes=origin), and again from the two ids Git printed when the old one is known here"
  - "The step window says what is sent and to which repository (a muted line, gone when the step ends): Parts that are not committed yet are not sent"

patterns-established:
  - "Plans 22-16 and 22-17 add pull to SYNC_SUBCOMMANDS and SyncCore.pull; menu_states takes counts=, so Pull reads the same SyncCounts"

requirements-completed: [GIT-03]

coverage:
  - id: D1
    description: "Git > Push sends the commits of the current branch to the branch of the same name; the first push to an empty repository creates the branch and links it; the result reads `Pushed 2 commits to github.com (branch main).`"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_push_creates_the_branch_on_an_empty_remote_and_links_it, #test_push_sends_only_the_new_commits"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py#test_push_argv_is_exact, #test_a_new_branch_is_pushed_and_says_how_many_commits_were_sent, #test_a_fast_forward_counts_the_commits_between_the_two_ids_git_printed"
        status: pass
    human_judgment: false
  - id: D2
    description: "Push never forces, deletes, pushes a tag, another branch or the parent repository, and never overwrites work on the remote (also when the remote gains a commit between the count and the push)"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitsync.py#test_push_argv_is_exact (whole list, no forcing word), #test_what_a_push_adds_to_the_policy_switches_off_the_settings_that_could_widen_it"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_push_sends_the_one_branch_and_no_tag_no_other_branch_even_with_settings_that_would_widen_it, #test_a_remote_that_moved_on_refuses_and_its_branch_is_unchanged_and_the_counts_show_both_sides, #test_a_remote_that_gains_a_commit_between_the_count_and_the_push_is_not_overwritten, #test_a_repository_that_was_not_made_from_custom_gets_the_other_sentence_and_receives_nothing"
        status: pass
    human_judgment: false
  - id: D3
    description: "A second Push with nothing new says `Nothing to push: {host} already has all your commits.` and changes nothing"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_push_twice_says_nothing_to_push_and_changes_nothing"
        status: pass
    human_judgment: false
  - id: D4
    description: "D-08: the menu reads `Push (2 commits)` after Check Remote; a commit recounts it without the network; a good push, a changed or removed remote and a folder switch reset it; nothing pushes by itself"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (push_state rows, read_git_state tip), tests/test_git_menu.py#test_after_check_remote_answered_push_reads_the_table_row, #test_a_commit_recounts_push_from_the_answer_last_read_without_the_network, #test_a_press_pushes_logs_the_sentence_and_resets_the_texts, #test_a_changed_or_removed_remote_and_a_folder_switch_put_push_back_to_its_plain_text, #test_nothing_pushes_by_itself_after_a_commit_an_import_a_scan_a_menu_or_a_folder_switch"
        status: pass
    human_judgment: false
  - id: D5
    description: "Both sides have news: Push is disabled with `{host} has commits you do not have yet. Pull first, then push.`; the refused push says the same, and the kept counts then show both sides"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_a_remote_that_moved_on_refuses_and_its_branch_is_unchanged_and_the_counts_show_both_sides"
        status: pass
      - kind: unit
        ref: "tests/test_git_menu.py#test_a_refusal_because_the_remote_has_news_is_kept_and_push_waits_for_a_pull"
        status: pass
    human_judgment: false
  - id: D6
    description: "UI-SPEC 4 and 4b: private email, protected branch and file too large each say what to do; any other refusal shows the host's lines behind Show"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_the_three_refusals_of_a_host_are_told_apart_and_nothing_reaches_the_remote (hooks of a local bare repository), #test_a_hook_of_the_remote_that_refuses_gives_the_other_sentence_with_the_hosts_lines"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py (the private email, protected branch, file too large, other refusal tests, word for word)"
        status: pass
    human_judgment: false
  - id: D7
    description: "After a Cancel or a lost connection the app claims only what it knows: before the commits began to go `Nothing was sent.`; after that it does not know and points to Check Remote; Cancel during the sign-in sets the stop flag once and the window waits for the end of the process"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitsync.py (cancel before and after sending, lost connection, stall, answered refusals certain), tests/test_git_step_dialog.py#test_cancel_while_the_sign_in_runs_sets_the_stop_flag_once_and_the_result_waits_for_the_process_to_end"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_cancel_after_the_commits_began_to_go_does_not_claim_what_it_cannot_know_and_check_remote_tells"
        status: pass
    human_judgment: false
  - id: D8
    description: "Backstop: with `Push (1204 commits)` and a very long host the Git menu at minimum width 320 px clips no item text"
    verification:
      - kind: unit
        ref: "tests/test_git_menu.py#test_the_git_menu_fits_a_push_of_1204_commits_and_the_longest_tips_without_clipping"
        status: pass
    human_judgment: false
  - id: D9
    description: "Whether the real sign-in of Git for Windows opens from a push to a real GitHub repository, the real GitHub refusal texts (GH006, GH007, GH001 prefixes are research A3 assumptions) and how the windows look on the owner's screen"
    verification: []
    human_judgment: true
    rationale: "No test and no experiment may contact GitHub; the host's texts were exercised through hooks of local bare repositories that print the researched phrases"

duration: about 40min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 3525247009ce9fdd71fc6ae9b0b4df50979ef7e0
plan_head_after: f2d3f3df85ba93e12ef44af70ad053cd8ac15a1d
---

# Phase 22 Plan 15: Push Summary

**Git > Push sends the commits of Custom's current branch to the remote with Git's own sign-in (one push of `refs/heads/<b>:refs/heads/<b>`, result read from Git's status line, never forcing, deleting or sending tags, never overwriting the remote), shows `Push (2 commits)` after Check Remote and recounts it after a commit without the network, refuses every news, private-email, protected-branch and too-large case in plain words, and after a Cancel or a lost connection says only what is certain.**

## Performance

- **Duration:** about 40 min
- **Tasks:** 2 (a tracer and an auto task), committed as two commits
- **Files:** 15 changed, 1769 insertions and 52 deletions (.planning excluded)

## Accomplishments

- **The push argument list.** The whole list is pinned by `test_push_argv_is_exact` (main and `parts`, linked and unlinked):
  `git --literal-pathspecs <the policy -c items> -c push.followTags=false -c push.recurseSubmodules=no -c remote.origin.mirror=false -C <Custom> push --porcelain --progress [-u] origin refs/heads/<branch>:refs/heads/<branch>`.
  `-u` only while the branch is not linked to the same branch of the remote (the first push), so later counts work. The limit is 1800 s; the stall guard of the policy still ends a dead line. The test also fails for any of `--force`, `-f`, `--force-with-lease`, `--delete`, `--tags`, `--mirror`, `--all`, `--prune`, `--follow-tags`, `--no-verify`, a `+` refspec or a `:` delete.
- **The outcome table.**

| What Git said | Kind | Sentence (level) |
|---|---|---|
| status `*` or ` ` (new branch, fast-forward) | `PUSHED` | `Pushed {n} commits to {host} (branch {b}).` (success; n from the two ids Git printed when the old one is known, else counted before) |
| status `=` | `NOTHING_TO_PUSH` | `Nothing to push: {host} already has all your commits.` (info, neutral block) |
| `!` fetch first / non-fast-forward | `REJECTED_NEWS` | `... did not accept the push because it holds commits you do not have. Nothing was sent. Use Git > Pull first, then push again.` (error; the remote is asked what it has, so the outcome carries both counts; unrelated history gives the 4b "not made from Custom" sentence) |
| `[remote rejected]` + GH007 | `PRIVATE_EMAIL` | the 4b private-email sentence (error) |
| `[remote rejected]` + GH006 | `PROTECTED_BRANCH` | `{host} does not let you push straight to {branch}. ...` (error) |
| `[remote rejected]` + GH001 | `TOO_LARGE` | `... a file is larger than it accepts (100 MB on GitHub). ... Press Show to see which file.` (error) |
| any other `!` line or remote rejection | `REJECTED_OTHER` | `{host} refused the push. Nothing was sent. Press Show for the reason it gave.` (the status line and the host's lines are in Show, at most 8, progress left out) |
| not reachable / sign-in / not found, no commit had begun to go | the Check Remote keys | the 22-14 sentences with `Nothing was sent.` |
| Cancel, no commit had begun to go | `CANCELLED` | `Cancelled. Nothing was sent.` (info) |
| Cancel after a `Writing objects` line | `CANCELLED`, `uncertain` | `Cancelled while your commits were being sent, so it is not known whether {host} received them. Press Git > Check Remote to see what {host} has.` (warning) |
| lost connection, stall or any failure after a `Writing objects` line (not an answered refusal) | its key, `uncertain` | `The connection to {host} stopped while your commits were being sent, so it is not known whether they arrived. Press Git > Check Remote to see what {host} has, then push again if commits are still waiting.` (error) |

  The status line of the branch is read first: a push that finished right before Cancel was noticed is reported as sent. Exit code 0 without a status line claims nothing.
- **How SyncCounts is kept.** Unchanged type `SyncCounts(host, branch, tip, ahead, behind)` in `MainWindow._sync_counts` (with `_sync_counts_remote`). Check Remote sets it; a good push or an up-to-date answer sets `(0, 0, tip = HEAD)`; a refusal because of news sets `(ahead, behind, tip)` learned from the question after the refusal (Push then reads disabled with the pull-first tip); an `uncertain` outcome drops it; a refusal that knows nothing new (not reachable, sign-in ...) keeps it. A commit (every `_refresh_git_state`) passes the kept `tip` to `read_git_state(root, tip=tip)`, which counts `tip..HEAD` (or all commits for `tip == ""`) from Custom's own history and returns it as `GitState.ahead_of_tip`; the main window replaces `ahead` only when the kept answer's tip is still the one the read was asked with. `_drop_sync_counts` now also refreshes the controls. A count for another branch than the current one is ignored by `push_state`.
- **The menu.** `Chec&k Remote`, `&Push` (`&Push (2 commits)` / `(1 commit)`), `&Remote...`; rules 1 to 3 (Git 2.32), 9, 10 and 11 as the contract says, no busy rule, no shortcut. Tips: before a check `Send your commits to {host}. If GitHub asks you to sign in, a browser window opens.`, with a count `Send your 2 new commits to {host}.`, nothing to send `Nothing to push: {host} has all your commits.`, both sides `{host} has commits you do not have yet. Pull first, then push.`
- **The step window.** Heading `Pushing 2 commits to {host}...` (the push counts the commits before it starts and tells the window through `on_count`, so the number is never guessed on the GUI thread), a muted line `This sends the commits of Custom (branch main) to github.com/owner/repository. Parts that are not committed yet are not sent.` while it runs, and a Cancel tip that does not claim "Nothing is changed" for a push. Success and nothing-to-push stay open (nothing-to-push as a neutral block).
- **Docs.** CLAUDE.md (a new Push bullet, the Menu Bar line), the User Guide (menu row, Push paragraphs: what is sent, what is not, the refusals, what Cancel means for a push).

## Task Commits

1. **Task 1 (tracer): gitsync.push, the Push item with its counts, the recount after a commit, the step window changes, CLAUDE.md** - `d06eb8d` (feat)
2. **Task 2: every refusal, honest Cancel, the event table and width tests, the User Guide** - `f2d3f3d` (test)

The tracer gate (interactive, automated-only verify) was re-run after Task 1: `test_gitsync_git.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (63 passed) and the second command (455 passed). Tracer verified end to end, then Task 2.

## Tests Run

- Tracer verify: `--full` on the three modules 63 passed; `test_git_step_dialog.py`, `test_gitstate.py`, `test_menu_regroup.py`, `test_gitsync.py`, `test_layering.py`, `test_catalog_layering.py`, `test_plain_language.py`, `test_git_menu.py` with `-n 0`: 455 passed.
- Task 2 verify: `test_gitsync.py`, `test_git_step_dialog.py`, `test_git_menu.py`, `test_help_dialog.py`, `test_plain_language.py`, `test_docs_split.py` with `-n 0`: 443 passed; `test_gitsync_git.py --full`: 22 passed (13 of them real Git against local bare repositories, about 25 s).
- New and changed modules were also run once with workers (323 passed).
- **Quick gate (`pytest -x -q`): 8060 passed, 4 skipped** (three symlink privilege skips, one real-KiCad-config skip; budget 10), 141 s.
- Pre-publish scan of the files of each commit: clean.

## Picture

`shots22/push.png` in the session scratchpad (never committed), with `push_1.png` to `push_17.png`: offscreen, Segoe UI 9, made-up `github.com/example-owner/example-parts` addresses. Read with the Read tool: running (scope line and count), still waiting after 15 s, pushed, nothing to push (neutral), remote has news, private email, protected branch, file too large (Show open), any other refusal (Show open), cancelled before sending, cancelled while sending (amber), connection lost while sending (red, Show collapsed), not reachable, and the Git menu with Push plain, `Push (2 commits)`, `Push (1204 commits)` disabled and plain disabled. Nothing clipped; no defect found.

## Deviations from Plan

### Auto-fixed Issues

None needed fixing after the fact; the one test-writing slip (a hook script echoing a message with an apostrophe through single quotes) was a test bug found by its own run.

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **Honest Cancel (brief over plan text).** The plan and UI-SPEC give `Cancelled. Nothing was sent.` for every Cancel. The brief asked the app not to claim what it does not know, so that sentence is kept only when no `Writing objects` line was seen; after it the outcome is `uncertain` with the two sentences above (not in the contract; each says what is certain and how to find out). The same rule covers a lost connection or stall. Answered refusals (the remote said no for this branch) stay `Nothing was sent`, since the branch is certainly unchanged.
- **`PUSH_POLICY` and the policy tests.** The plan's argv test says "the policy, then push ... and nothing else". Three config items are added for a push only (`push.followTags=false`, `push.recurseSubmodules=no`, `remote.origin.mirror=false`), because a user's own settings could otherwise send tags or every branch (the prohibitions). The pinned policy list of `ls-remote` and `fetch` is unchanged. A real-Git test sets all three (and a forcing `remote.origin.push`) and proves the remote gets only `refs/heads/main`.
- **A refusal because of news asks the remote what it has.** The plan says the kept counts then show both sides, which needs the network; the push step runs `check_remote` once after the refusal (same sign-in), so the answer carries ahead and behind, and an unrelated history gives the "not made from Custom" sentence. If that question fails or is cancelled the refusal stands without counts.
- **`SyncOutcome.uncertain`** is a new field (default False). `Severity.SUCCESS` is used for a good push (the dialog already tints it).
- **Count wording.** The count in the sentence comes from `rev-list --count HEAD --not --remotes=origin` before the push (no tracking branch of the remote means all commits), refined by `old..new` when the old id is known here. The plan said "from the tracking branch, or all commits for a new branch".
- **`on_count` and `scope`** are additions to `gitsync.push` (the keyword) and to `GitStepDialog`/`open_step_window` (the muted line); the main window passes the display address (`host/owner/repository`, never a secret) and the branch from the kept GitState. The brief asked that the window or guide say what is sent and to which repository, and what Push does not send.
- **Pinned tests changed by the plan:** `test_the_subcommand_list_is_exact_and_anything_else_raises_before_a_start` (`push` is now allowed; `pull` and `send-pack` are the refused names), `test_an_unknown_action_and_an_action_without_a_function_are_refused` (Pull is the action without a function) and `test_the_default_core_is_the_real_check_and_push_and_has_no_pull_yet`, `test_menu_states_has_one_key_per_item...` (adds `push`), `test_the_item_sits_before_push_and_remote_in_the_same_block`, the Git layout in `test_git_menu.py`, and `tests/test_menu_regroup.py` (LAYOUT 36 entries, SAME_OBJECTS, MNEMONICS `C K P R H N`, ENABLED_DURING_SCAN). `Local` in `tests/syncfixtures.py` answers the new count read.
- **Tests outside the plan's file list:** `tests/syncfixtures.py` (one answer). `tests/test_git_menu.py` and `tests/test_help_dialog.py` hold the menu and guide tests as listed.
- **New files are none; CRLF files** (`main_window.py`, `help_dialog.py`, `CLAUDE.md`, `tests/test_help_dialog.py`) were edited with the Edit tool or a CRLF-preserving script; the line-ending counts equal the line counts.
- **Not run:** no test or experiment used the network, GitHub or the real sign-in store; every push went to a bare repository in a pytest folder, and the executor never pushed this repository.

**Total deviations:** none auto-fixed; the notes above record the choices. **Impact:** none on the planned behaviour except the two added uncertain sentences.

## What only the owner's hand test can prove

- That the real sign-in of Git for Windows opens during a push to a real, new, empty private GitHub repository and is remembered (research assumption A1), and that Cancel then ends the helper and the process tree.
- That GitHub's real refusal texts match the researched phrases (`GH007`, `GH006`, `GH001`, `[rejected] (fetch first)`; the `remote: error: GH00x:` prefixes were assumptions) and that a real private-email refusal ends in the 4b sentence.
- That a lost connection on a large first push is reported as "not known" and that Git > Check Remote then tells the truth.
- How the windows and the menu look on the real screen.

## Issues Encountered

- The sentence `Use Git > Pull first` is the contract's, but the Pull item arrives in plans 22-16 and 22-17; until then the sentence points to an item that is not in the menu yet (the User Guide says the same). Nothing to do before those plans land.

## Known Stubs

None. `SyncCore.pull` stays None by design until 22-16 and 22-17.

## Threat Flags

None beyond the plan's register. T-22-35: no forcing option in the argv builder and the whole list pinned; slow tests prove the remote branch unchanged after a refusal, after news appeared between the count and the push, and for an unrelated repository. T-22-36: one explicit branch name plus `PUSH_POLICY`; a slow test with a tag, a second branch and three widening settings finds only `refs/heads/main` on the bare repository. T-22-37: the private-email refusal points to Git Name and Email... (tested word for word, real hook). T-22-38: Show is a plain-text box of at most 8 lines, every line passes `gitaddress.shown`; a test plants a secret in a host line and finds it nowhere.

## Signatures for later plans

```python
# kicad_lib_manager/gitsync.py (LF)
SYNC_SUBCOMMANDS = frozenset({"ls-remote", "fetch", "push"})     # 22-16/22-17 add what a pull needs
PUSH_TIMEOUT = 1800.0; PUSH_POLICY: tuple[(name, value, why)]   # added to a push only
PUSHED = "pushed"; NOTHING_TO_PUSH = "nothing_to_push"          # in _OK_KINDS
SyncOutcome(..., uncertain: bool = False)
push(root, *, git=None, stop=None, on_step=None, on_count=None) -> SyncOutcome
_ref_status(stdout, branch) -> (flag, reason) | None; _show_lines(run); _commits_to_send(ctx, custom); _branch_linked(ctx, custom, branch)

# kicad_lib_manager/gittexts.py
network_failure(key, step, host, branch="")   # now also REJECTED_NEWS, REJECTED_OTHER, PRIVATE_EMAIL, PROTECTED_BRANCH, TOO_LARGE
pushed(host, branch, count|None), nothing_to_push(host), push_scope(address, branch), push_unknown(host), push_cancelled_unknown(host)

# kicad_lib_manager/gitstate.py
PUSH = "push"; PUSH_ITEM_TEXT; push_text(count); push_state(state, counts=None)
menu_states(state, *, busy=None, counts=None)     # Pull (22-16) reads the same counts
GitState(..., ahead_of_tip=None); read_git_state(root, *, git=None, tip=None)

# widgets/git_step_dialog.py
SyncCore(push=gitsync.push, pull=None); GitStepDialog(root, action, *, host, count, scope="", core, parent); open_step_window(..., scope="")

# main_window.py (CRLF)
_act_push, _open_push, _open_sync_step(key, action, count=); _on_sync_outcome keeps counts for ok outcomes and for REJECTED_NEWS, drops them for uncertain ones; _on_git_state(seq, state, tip=None)

# tests
tests/test_git_menu.py FakeSteps(push_answer, push_calls); tests/test_gitsync.py pushing()/run_push()/learns(); tests/test_gitsync_git.py run_push()/remote_heads()/write_hook hooks on the bare repository
```

## What later plans must know

- **Pull (22-16, 22-17):** add the names to `SYNC_SUBCOMMANDS`, give `SyncCore.pull` its function (called as `fn(root, stop=, on_step=)`), use `preflight(root, git, step=gittexts.STEP_PULL)` and `gittexts.network_failure(key, step, host)`; `menu_states(..., counts=)` already hands the kept `SyncCounts` to the rules, and a Pull that ends fine should set the counts to `(ahead recomputed, 0)` and call `_drop_sync_counts` or set new ones (the same way `_on_sync_outcome` does for a push). The Pull item belongs between Push and Remote... (mnemonics `C K P L R H N`).
- After a Pull the Push count follows the same recount (`read_git_state(tip=...)`) when the kept tip is updated.
- The Cancel-disabled stage of a Pull still needs a hook in `GitStepDialog` (`_cancel_button` with the tooltip `The update cannot be stopped halfway.`).
- The parent repository is never pushed by this plan; the window and the guide say so for uncommitted parts.

## Self-Check: PASSED

- Modified files exist; commits `d06eb8d` and `f2d3f3d` are on `main`; `git rev-list --count 3525247..HEAD` was 2 before this summary.
- Acceptance: `grep -c "^def push" gitsync.py` 1; `grep -c "_act_push" main_window.py` 9; `grep -c "users.noreply.github.com" gittexts.py` 1; `grep -c "larger than it accepts" gittexts.py` 1; `pytest tests/test_gitsync.py -k push_argv` passes; both automated commands of both tasks pass; the quick run is green (8060 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
