---
phase: 22-correcting-parts-and-git
plan: 14
subsystem: ui
tags: [git, network, check-remote, sign-in, secrets, pyside6, plain-language, pytest]

requires:
  - phase: 22-13
    provides: gitaddress, gitconfig.read_remote and sign_in_helper, RemoteCore.check_online (None), the Remote window, GitState.remote and remote_host, the Git menu block
  - phase: 22-08
    provides: gitstate.menu_states, MainWindow._refresh_git_controls and _refresh_git_state, the autouse guard _no_git_state_read
  - phase: 22-10
    provides: the scratch Git world of the slow tests, the shape of a small Git window
provides:
  - kicad_lib_manager/gitsync.py - SyncGit, POLICY, SYNC_SUBCOMMANDS, SyncRun, SyncOutcome, Prepared, preflight, classify, parse_heads, plain_step, check_remote, check_address_online, sync_git_for
  - widgets/git_step_dialog.py - SyncCore, GitStepDialog, open_step_window, squeeze
  - Git > Check Remote (MainWindow._act_check_remote, gitstate.CHECK_REMOTE, rules 1 to 3 with Git 2.32 and rule 9, no busy rule, no shortcut)
  - gitstate.SyncCounts(host, branch, tip, ahead, behind), kept by the main window
  - Check Address in the Remote window (RemoteCore.check_online, the network check row, Cancel Check)
  - gittexts: the network sentences as functions of step and host (network_failure, check_news, ...), the sign-in note
  - tests: the autouse guard _no_network_git, gitfixtures.make_remote_for and sync_git, tests/syncfixtures.py (Local, Recorder)
affects: [22-15, 22-16, 22-17, git-menu, remote, network]

actuals:
  tokens: 52000
  tasks: 3
  commits: 4
  # tokens: chars/4 over git diff d1ed0ab..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "One policy table (gitsync.POLICY) with config, env and absent rows: the argv and the environment are derived from it, and a test proves every absent row is missing from both"
    - "A network process is started in exactly one place (gitsync._start_process); an autouse guard replaces it in every test and fails the test unless the argv carries the test-only local permission"
    - "A step window over a SyncCore of functions: the work runs on a daemon task with a stop flag, step lines cross to the GUI thread through a queued signal, the result is delivered once and handed to the host through outcome_ready before an automatic close"
    - "A test remote needs no test-only skip of the https check: Custom's remote reads an https address and Git rewrites it to the local bare folder through url.<folder>.insteadOf"

key-files:
  created:
    - kicad_lib_manager/gitsync.py
    - kicad_lib_manager/widgets/git_step_dialog.py
    - tests/syncfixtures.py
    - tests/test_gitsync.py
    - tests/test_gitsync_git.py
    - tests/test_git_step_dialog.py
  modified:
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/remote_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - tests/conftest.py
    - tests/gitfixtures.py
    - tests/test_gitstate.py
    - tests/test_menu_regroup.py
    - tests/test_git_menu.py
    - tests/test_remote_dialog.py
    - tests/test_help_dialog.py
    - tests/test_layering.py
    - tests/test_catalog_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "gitsync is a network module: it is in NETWORK_MODULES (the commit path can never reach it), it imports nothing of the catalog, and gitstate does not import it (SyncCounts is defined in gitstate)"
  - "Preflight order follows the contract: no remote, unreadable settings, not https, a user name or password, a second address, not on a branch, an unfinished step, no sign-in helper, no commit yet; nothing starts a process before all of them pass"
  - "check_remote lists the branches first and fetches the one branch only when the remote's newest commit is not known here; with a known tip it needs no fetch, so a second check is the same answer with one process"
  - "A failure has one key (classify, the order of research A3) and one sentence per step (gittexts.network_failure); the step only changes the words 'Nothing was sent/changed' and the pointer"
  - "The step window's heading becomes the result line (one label, 10pt bold, tinted by the level): there is no second label, so the window's only Heading text is also the result"
  - "Check Address closes with the window: closing the Remote window cancels a running check and waits for the process to end"

patterns-established:
  - "Plans 22-15 to 22-17 add push and pull to SYNC_SUBCOMMANDS, add functions to SyncCore, reuse preflight(root, git, step=...) and gittexts.network_failure(key, step, host)"
  - "A Check Remote answer is kept as SyncCounts in MainWindow._sync_counts with _sync_counts_remote (the GitState.remote text it belongs to); _drop_sync_counts is the one way to forget it"

requirements-completed: [GIT-03]

coverage:
  - id: D1
    description: "Git > Check Remote asks the linked repository, with Git's own sign-in, and says how many commits wait on each side; it changes no file, the index or the branch of Custom, and a second check gives the same answer"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_two_commits_ahead_and_one_behind_are_counted_and_nothing_of_custom_changes, #test_a_second_check_gives_the_same_answer_and_does_not_fetch_again, #test_an_empty_remote_says_how_many_commits_wait_to_be_pushed, #test_a_remote_without_this_branch_says_so, #test_an_up_to_date_custom_says_so"
        status: pass
      - kind: unit
        ref: "tests/test_gitsync.py (news, zero parts left out, up to date, empty, no branch, fetch refspec, steps)"
        status: pass
    human_judgment: false
  - id: D2
    description: "D-08: nothing contacts a remote by itself: start, scan, menu opening, the Remote window, a folder switch and a refused trigger start no network process; only a press on Check Remote or Check Address does"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_git_menu.py#test_nothing_contacts_the_remote_at_start_on_a_scan_a_menu_a_window_or_a_folder_switch, #test_a_disabled_check_remote_item_is_ignored_silently; tests/test_remote_dialog.py#test_nothing_reaches_the_network_until_check_address_is_pressed; the autouse guard _no_network_git in tests/conftest.py"
        status: pass
    human_judgment: false
  - id: D3
    description: "D-06: Git's own sign-in; the argv holds no credential option, the environment keeps the user's helper settings and drops the trace variables, core.askPass and GIT_ASKPASS are empty; a stored address with a user name or password is refused before any process starts and no secret is in any text, step line, output, log line or argument"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitsync.py#test_the_argv_holds_the_policy_and_nothing_about_a_sign_in_helper, #test_the_environment_keeps_the_users_own_settings_and_sets_the_fixed_values, #test_what_the_policy_never_sets_is_missing_from_the_argv_and_the_environment, #test_a_stored_secret_is_in_no_text_step_line_output_log_line_or_argument, #test_git_output_passes_the_cleaning_before_it_reaches_a_text_step_line_or_output"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_the_policy_blocks_every_transport_but_https_even_when_a_remote_names_one"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every refusal of UI-SPEC 4b and every network failure has its exact sentence on one surface (the step window or the Remote window's row) and the same sentence in the log; the refusals start no process"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitsync.py (15 refusals, the failure table with 21 canned texts, every step), tests/test_git_step_dialog.py, tests/test_remote_dialog.py (Check Address block), tests/test_git_menu.py#test_an_error_stays_in_the_step_window_and_the_log_and_keeps_no_counts"
        status: pass
    human_judgment: false
  - id: D5
    description: "Cancel, the close box and Esc end the process tree the app started and say 'Cancelled. Nothing was changed.'; the still-waiting line comes after 15 s; closing the app or the Remote window while a step runs cancels it and waits for the process to end"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_git_step_dialog.py (cancel, escape, close box, fifteen seconds, host cancel and wait), tests/test_git_menu.py#test_closing_the_main_window_while_a_step_runs_cancels_it_and_waits_for_the_process, tests/test_remote_dialog.py#test_closing_the_window_stops_a_running_check_and_waits_for_it_to_end"
        status: pass
      - kind: integration
        ref: "tests/test_gitsync_git.py#test_cancel_ends_the_process_and_changes_nothing"
        status: pass
    human_judgment: false
  - id: D6
    description: "Backstop: a 150-character host, address or file name elides in the middle with the whole text as tooltip, causes no horizontal scroll bar, does not widen the window, and '&' and '<' are shown as typed (step window and Check Address row)"
    verification:
      - kind: unit
        ref: "tests/test_git_step_dialog.py#test_a_150_character_host_or_file_name_elides_widens_nothing_and_shows_as_typed; tests/test_remote_dialog.py#test_a_check_with_a_150_character_host_elides_and_widens_nothing"
        status: pass
    human_judgment: false
  - id: D7
    description: "Whether the real sign-in window of Git for Windows opens from this app's console-less Git and remembers the sign-in, and whether the states look right on the owner's screen"
    verification: []
    human_judgment: true
    rationale: "No test and no experiment may contact GitHub or any host or read the real sign-in store; the executor read the offscreen pictures only"

duration: about 62min
completed: 2026-12-07
status: complete
commits: 4
plan_head_before: d1ed0abf54932ad3ad62a85b82a787fc80163720
plan_head_after: 096f53a5d5cdda5a739ef14112594f422e173051
---

# Phase 22 Plan 14: Check Remote Summary

**Git > Check Remote asks the repository Custom is linked to what is waiting on each side with Git's own sign-in (one policy table, https only, no password or token ever seen, stored secrets refused before any process starts), in a small step window with Cancel and one plain sentence for every outcome; Check Address in the Remote window tests an address before it is saved; nothing contacts a remote until the user presses one of the two.**

## Performance

- **Duration:** about 62 min (2026-12-07 start about 21:00Z, last code commit about 21:50Z, then the gate and this summary)
- **Tasks:** 3 (a tracer and two auto tasks), committed as four commits
- **Files:** 22 changed (6 created), 3317 insertions and 40 deletions (.planning excluded)

## Accomplishments

- **The policy (`gitsync.POLICY`).** One table of config, env and absent rows. Argv items: `protocol.allow=never`, `protocol.https.allow=always`, `core.askPass=`, `core.fsmonitor=false`, `submodule.recurse=false`, `http.lowSpeedLimit=1000`, `http.lowSpeedTime=120`, `core.quotepath=false` (and `protocol.file.allow=always` only with the test permission). Environment: gitops' (identity variables kept, other `GIT_*` stripped) minus `GCM_TRACE*`, plus `GIT_TERMINAL_PROMPT=0`, `GIT_ASKPASS=`, `GIT_OPTIONAL_LOCKS=0`, `GIT_LFS_SKIP_SMUDGE=1`, `LC_ALL=C`. Never set: `credential.*`, `GCM_INTERACTIVE`, `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM` (a user's own `GCM_*` values pass through).
- **`check_remote`.** Preflight (9 refusals, no process), `ls-remote --heads`, a one-branch fetch only when the remote's newest commit is not known yet, merge-base (no common history gives the "not made from Custom" sentence and nothing is joined), then the counts. Texts: `github.com: you have 2 commits to push and 1 commit to pull.` (a part that is 0 is left out), `{host}: Custom is up to date.`, `{host} is empty: you have {n} to push.`, `{host} has no branch {branch} yet: you have {n} to push.`
- **`classify` and `gittexts.network_failure`.** The failure keys in the order of research A3 (not reachable, stall, sign-in refused, not found, push rejected with news, private email, protected branch, too large, other rejection, unsupported address, another program, other) and one sentence per key and step (check, push, pull, address).
- **The step window.** Heading and indeterminate bar, a muted step line (`Contacting {host}...`, `Receiving changes...`), the 15 s still-waiting line, the sign-in note, Cancel (first focus; Esc and the close box act as Cancel while it runs). The heading becomes the result line in a tinted block, Show holds at most 8 lines, Close is the default, no message box, and a good Check Remote closes itself after the host has the answer.
- **The menu.** `Chec&k Remote` before `Remote...` (rules 1 to 3 with Git 2.32, rule 9, no busy rule, no shortcut); the main window keeps `SyncCounts` until the remote or the folder changes, logs the sentence at its level, shows it 5 s in the status bar, and cancels and waits for a running step when it closes.
- **Check Address.** The Remote window gets a plain **Check Address** button and a network check row (busy line, bar, **Cancel Check**, then `✓` / `⚠` / `✖` rows, the amber note for a repository that holds commits, one log line per row). It saves nothing.
- **Docs.** CLAUDE.md (Check Remote bullet, Remote bullet, Menu Bar line, Dialogs rule), the User Guide (menu row, Check Address and Check Remote paragraphs), UI-SPEC (the new Create-it-empty wording marked as added after 22-13).

## Task Commits

1. **Task 1 (tracer): Check Remote, the policy, the step window, the menu item, Check Address, fixtures and the layering pins** - `62e5012` (feat)
2. **Task 2: the policy and failure-table tests, the plain-language scan of the new modules, the step window's Show re-fit** - `4ef3bd8` (test)
3. **Task 3: the User Guide, the UI-SPEC wording** - `645314e` (docs)
4. **A test path through the collection constant (the corpus audit)** - `096f53a` (test)

The tracer gate (interactive, automated-only verify) was re-run after Task 1: `test_gitsync_git.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (54 passed) and the second command (473 passed). Tracer verified end to end, then the rest.

## Tests Run

- Tracer verify: `--full` on the three modules: 54 passed (also run again at the end: 54 passed); `test_git_step_dialog.py`, `test_gitstate.py`, `test_menu_regroup.py`, `test_layering.py`, `test_catalog_layering.py`, `test_procs.py` (with `test_remote_dialog.py`, `test_git_menu.py`, `test_gitsync.py`) with `-n 0`: 473 passed.
- New modules: `test_gitsync.py` 78 passed, `test_gitsync_git.py` 8 passed (`--full`, 31 s), `test_git_step_dialog.py` 27 passed, the Check Address block of `test_remote_dialog.py` (67 in the module), 13 new tests in `test_git_menu.py`. Run once with `-n 0` each; the quick gate ran them with workers.
- Task 3 verify: `test_help_dialog.py` (128 passed), `test_plain_language.py`, `test_docs_split.py`, `test_menu_regroup.py`.
- **Quick gate (`pytest -x -q`): 7964 passed, 4 skipped** (three symlink privilege skips, one real-KiCad-config skip; budget 10), 125 s. The first gate run stopped at one failure (the corpus audit found `ROOT / "Custom"` in `test_gitsync.py`); fixed in `096f53a` and the whole gate re-run green.
- Pre-publish scan on the files of each commit and on the Phase 22 folder: clean every time.

## Picture

`shots22/check_remote.png` in the session scratchpad (never committed), with `check_remote_1.png` to `check_remote_15.png`: offscreen, Segoe UI 9, made-up `github.com/example-owner/example-parts` addresses. Read with the Read tool: running; still waiting after 15 s; not reachable (Show collapsed and open); sign-in refused; not made from Custom; cancelled (neutral block); stored address with a user name; 150-character host and file name (elided, window width unchanged); the Remote window with Check Address on, checked empty, checked with commits (amber warning row), asked for a sign-in, does not exist, and the busy line with the bar and Cancel Check. The picture showed one real bug: opening Show did not re-fit the window height (the result line was clipped); fixed in `4ef3bd8` and pinned by a test. The new Create-it-empty line reads cleanly under the link.

## Signatures for later plans

```python
# kicad_lib_manager/gitsync.py (LF; imports models, procs, collection, gitops, gitaddress, gitconfig, gittexts)
SYNC_SUBCOMMANDS = frozenset({"ls-remote", "fetch"})      # 22-15/22-16 add "push" (and what a pull needs) here and to the policy argv
POLICY: tuple[(kind, name, value, why)]                   # kind: config | env | absent
@dataclass(frozen=True) SyncGit(exe, allow_file=False, starter=None, runner=None); .local() -> GitContext
@dataclass(frozen=True) SyncRun(returncode, stdout, lines=(), cancelled=False, timed_out=False, started=True)
@dataclass(frozen=True) SyncOutcome(kind, level, text, host="", branch="", ahead=None, behind=None, tip="", files=(), output=(), note=""); .ok
@dataclass(frozen=True) Prepared(custom, ctx, url, host, branch)
preflight(root, git, *, step="check") -> Prepared | SyncOutcome   # every refusal that needs no network; Push and Pull call it
classify(run) -> key of gittexts (NOT_REACHABLE, STALLED, SIGN_IN, NOT_FOUND, REJECTED_NEWS, PRIVATE_EMAIL, PROTECTED_BRANCH, TOO_LARGE, REJECTED_OTHER, UNSUPPORTED, IN_USE, OTHER_FAILURE)
check_remote(root, *, git=None, stop=None, on_step=None) -> SyncOutcome
check_address_online(address, *, git=None, stop=None, on_step=None, root=None) -> SyncOutcome
sync_git_for(root, *, find_git=...) -> SyncGit | SyncOutcome
_exec(git, sub, args, *, repo, stop, on_line=None, timeout=600.0) -> SyncRun   # the one runner; _start_process is the one place a process starts
plain_step(line) -> str | None; parse_heads(stdout) -> {branch: sha}

# kicad_lib_manager/widgets/git_step_dialog.py (LF)
@dataclass(frozen=True) SyncCore(check_remote=gitsync.check_remote, push=None, pull=None, clock=time.monotonic)   # fn(root, stop=callable, on_step=callable) -> SyncOutcome
GitStepDialog(root, action, *, host="the remote", count=None, core=None, parent=None)   # action "check" | "push" | "pull"
  signal outcome_ready(SyncOutcome); start(); is_running(); outcome(); request_cancel(); wait_for_end(seconds); close_now()
open_step_window(root, parent, action, *, host, count, core, on_outcome, on_closed) -> GitStepDialog
squeeze(text, limit=48) -> str

# kicad_lib_manager/gitstate.py
CHECK_REMOTE = "check_remote"; CHECK_REMOTE_ITEM_TEXT = "Chec&k Remote"; check_remote_state(state); NO_REMOTE_TIP; CHECK_REMOTE_TIP
@dataclass(frozen=True) SyncCounts(host, branch, tip, ahead, behind)

# main_window.py (CRLF)
SYNC_CORE seam; _act_check_remote, _open_check_remote, _on_sync_outcome, _on_sync_closed, _drop_sync_counts, _sync_dialog, _sync_counts, _sync_counts_remote

# tests
conftest._no_network_git (autouse; .started, .refused), gitfixtures.make_remote_for(repos, *, shared=False, later=0, branch="main"), gitfixtures.sync_git(), tests/syncfixtures.py (Local, Recorder, out, sync_git, heads)
```

## What later plans must know

- **Push and Pull** (22-15 to 22-17): add the subcommand names to `SYNC_SUBCOMMANDS`; call `preflight(root, git, step=gittexts.STEP_PUSH)` first; use `gittexts.network_failure(key, step, host)` for every failure (the contract's Push and Pull rows that say `Nothing was sent.` / `Nothing was changed.` are produced by the step word); `classify` already reads Push's porcelain lines (`!`, `*`, `=`), GH006, GH007 and GH001 texts; give `SyncCore.push` / `.pull` their functions (same keyword signature as `check_remote`); `GitStepDialog` takes `count` for `Pushing {n} commits to {host}...`; Pull's Cancel-disabled stage needs a hook in the dialog (it has none yet: `_cancel_button` can be disabled with the tooltip `The update cannot be stopped halfway.`).
- **`gittexts.NOT_PUSHED...` and the Push / Pull item texts** read `MainWindow._sync_counts` (host, branch, tip, ahead, behind); they are never invented: drop through `_drop_sync_counts`. A commit made after a check should recompute Push's count from `ahead` plus the new commits (plan 22-15).
- The step window closes itself only for `STEP_CHECK` with `outcome.ok`; Push and Pull stay open on success to show their result.
- The tests' remote is an https address that Git rewrites to a bare folder (`make_remote_for`); with `allow_file=True` a local-address remote also works (host label `the remote`).
- Every Git output line is cleaned in `_exec` (`gitaddress.shown`); keep any new text that may carry an address on that path.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Opening Show left the step window too short**
- **Found during:** Task 3 (the picture of the error states)
- **Issue:** the window's height was fixed to its content when the result arrived, so the heading was clipped when Show was opened.
- **Fix:** the toggle re-fits the height after the layout has seen the change; a test pins it.
- **Files modified:** kicad_lib_manager/widgets/git_step_dialog.py, tests/test_git_step_dialog.py
- **Commit:** `4ef3bd8`

**2. [Rule 1 - Bug] A path built from the repository's data name tripped the corpus audit**
- **Found during:** the quick gate (`tests/test_corpus_audit.py`)
- **Fix:** `ROOT / OWN_DIR` instead of the literal folder name.
- **Commit:** `096f53a`

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **New files are LF** (the orchestrator's rule); the plan said CRLF for `gitsync.py` and `git_step_dialog.py`. `main_window.py`, `CLAUDE.md`, `help_dialog.py`, `tests/conftest.py`, `tests/gitfixtures.py`, `tests/test_layering.py` and `tests/test_help_dialog.py` were edited with the Edit tool; the line-ending count equals the line count in each (the Python-script edits of the LF files `gittexts.py`, `gitstate.py`, `remote_dialog.py`, `test_*.py` kept LF).
- **Three commits became four and the work is split by kind, not task by task:** the tracer commit holds the whole network core, the window, the menu item, Check Address and CLAUDE.md (the layout test pins the CLAUDE.md Menu Bar line), because preflight, classify and the window are one piece; the second holds the policy tests and the pins, the third the docs.
- **`SyncOutcome` has a field `note`** (the amber second line of a Check Address row) and `SyncRun` exists as the result of one call; the plan's field list is otherwise kept.
- **Sentences the contract does not hold** (each says what is wrong and what to do next, one surface, same sentence in the log): the stall / timeout (`{host} did not answer in time, so the step was stopped. ...`), the other failure (`Git could not finish with {host}. Nothing was changed. Press Show ...`; for Check Address `Git could not check {host}. Check the address, then press Check Address again.`), Git not started (`Git could not be started. Restart the app, then try again.`), an unreadable remote (`The remote of Custom could not be read: {reason}. ...`), a crashed worker (`The Git step stopped unexpectedly: {reason}. Nothing was changed. Close this window, then try again.`), `Cancelling...` on the step line, and `Cancelled. Nothing was saved.` for Check Address.
- **Refusals shared by all three steps include `no commit yet`** (rule 10's sentence), as Task 2 lists it for the shared preflight; the menu keeps Check Remote enabled without commits (rule 10 names only Push and Pull), so a Check Remote in such a Custom ends in that sentence in the step window.
- **No git version check in preflight:** the menu's rule 2 (2.32) stands; `gitsync` itself needs nothing from 2.32 (it does not use `GIT_CONFIG_GLOBAL`).
- **The test-only permission skips the https check only for an address that does not start with `https://`** (a local folder); the secret check, the second-address check and the branch checks are never skipped (a test pins this). The real-Git tests do not need the skip at all: Custom's remote reads an https address and `url.<folder>.insteadOf` rewrites it.
- **`gitfixtures.make_remote_for(repos, *, shared=False, later=0, branch="main")`** replaces the plan's `make_remote_for(custom, *, commits=0)`: `shared` pushes Custom's history, `later` adds commits from a clone, so ahead, behind, empty, no branch and unrelated are all one call. `sync_git()` is as planned.
- **Tests outside the plan's file list:** `tests/syncfixtures.py` (the fakes), the `_no_network_git` guard in `tests/conftest.py`, `tests/test_git_menu.py` (13 tests, beside the other Git item tests because `make_window` lives there) and `tests/test_remote_dialog.py` (the Check Address block).
- **Pinned tests changed by the plan:** `tests/test_menu_regroup.py` (35 entries, mnemonics `C K R H N`, SAME_OBJECTS, ENABLED_DURING_SCAN, the window fixture's GitState gets a remote), `tests/test_gitstate.py` (the key set of `menu_states`), `tests/test_git_menu.py` (the Git block of the layout test), `tests/test_remote_dialog.py` (`CREATE_HINT`; the `check_online is None` tests stay for a core without it), `tests/test_help_dialog.py` (`Nothing in that window contacts GitHub` became `nothing in that window contacts GitHub by itself`), `tests/test_layering.py`, `tests/test_catalog_layering.py`, `tests/test_plain_language.py` (SCANNED gains `gitsync.py` and `widgets/git_step_dialog.py`).
- **The orchestrator's text change** (`Create it empty: no README, no .gitignore, no licence. Choose Private there if only you should see your parts.`) is in the window, the User Guide sentence, UI-SPEC (marked as added after 22-13), CLAUDE.md and the pins; the old second sentence `Then paste its address here.` is gone.
- **Not run:** no test and no experiment used the network, GitHub, a loopback server or the real sign-in store; the real-Git tests use local bare repositories in scratch folders, the pytest-per-test user folders and the guard that refuses any start without the local permission.

**Total deviations:** 2 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour; the additions are the sentences the contract left out.

## What only the owner's hand test can prove

- That Git for Windows' sign-in window (browser) actually opens from this app's console-less Git when GitHub asks for a sign-in during Check Remote or Check Address, that the sign-in is remembered, and that `GIT_TERMINAL_PROMPT=0` with an empty `GIT_ASKPASS` does not suppress it (research assumption A1).
- That Cancel ends the helper and the Git process tree in that real situation, and that the user's browser is left alone.
- That the real GitHub answers match the canned texts (`classify`: `Repository not found.`, the 401 and 403 forms) for a private repository, a missing one, a wrong sign-in and an offline machine.
- That the repository created empty on GitHub with Private chosen gives `... exists and is empty` and that one created with a README gives the "not made from Custom" sentence in Check Remote.
- How the windows look on the real screen.

## Issues Encountered

- The picture showed the Show box clipped (fixed above); the first quick gate stopped on the corpus audit (fixed above).
- A Check Remote on a Custom with no commit ends in a refusal sentence rather than being disabled in the menu (contract rule 10 names only Push and Pull); noted for the hand test.

## Known Stubs

None. `SyncCore.push` and `.pull` are None by design until plans 22-15 to 22-17; the dialog raises a clear error for them and no menu item depends on them.

## Threat Flags

None beyond the plan's register. T-22-31: trace variables dropped, no verbose option, tests for both. T-22-32: `core.askPass=` and `GIT_ASKPASS=` emptied, pinned. T-22-33: stall guard, 600 s, Cancel ends the tree (real-Git cancel test). T-22-34: `gitsync` in NETWORK_MODULES. T-22-62 and T-22-56: `preflight` checks the stored address again before any process (https only, no user part, no second address); a planted secret is searched in every text, step line, output, log line and argument.

## Next Phase Readiness

- **Plan 22-15** (Push) can start from `preflight`, `_exec`, `classify`, `GitStepDialog` and `SyncCounts`; the menu block has room for `Push` and `Pull` between `Check Remote` and `Remote...` (mnemonics become `C K P L R H N`; LAYOUT, SAME_OBJECTS and ENABLED_DURING_SCAN grow).

## Self-Check: PASSED

- Created files exist: gitsync.py, widgets/git_step_dialog.py, tests/syncfixtures.py, tests/test_gitsync.py, tests/test_gitsync_git.py, tests/test_git_step_dialog.py.
- Commits `62e5012`, `4ef3bd8`, `645314e` and `096f53a` are on `main`; `git rev-list --count d1ed0ab..HEAD` was 4 before this summary.
- Acceptance: `grep -c "def check_remote" gitsync.py` 1; `grep -c '"gitsync"' tests/test_catalog_layering.py` 1; `grep -c "_act_check_remote" main_window.py` 7; `grep -c "def classify\|def preflight" gitsync.py` 2; `grep -c "def check_address_online" gitsync.py` 1; `grep -c "Check Address" widgets/remote_dialog.py` 6; both automated commands of every task pass; the quick run is green (7964 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
