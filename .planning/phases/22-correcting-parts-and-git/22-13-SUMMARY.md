---
phase: 22-correcting-parts-and-git
plan: 13
subsystem: ui
tags: [git, remote, https-address, secrets, pyside6, git-config, plain-language, pytest]

requires:
  - phase: 22-12
    provides: the Git menu with History and Git Name and Email, gitstate.menu_states, the pattern of a Git window over a fake-able Core with a module seam in main_window
  - phase: 22-10
    provides: gitconfig.run_config with its own subcommand list (config, remote, var), the scratch Git world of the slow tests, GitIdentityDialog as the model of a small Git window
  - phase: 22-08
    provides: gitstate.menu_states, MainWindow._refresh_git_controls and _refresh_git_state, the autouse guard _no_git_state_read
  - phase: 22-01
    provides: gittexts.not_pushed and the provisional Not pushed line of the Commit steps
provides:
  - kicad_lib_manager/gitaddress.py (stdlib only, imports nothing) - Address, check_address, strip_userinfo, shown, display, host_of and the three form-check sentences
  - gitconfig.Remote, read_remote, set_remote, remove_remote, sign_in_helper (local settings only, no network process)
  - kicad_lib_manager/widgets/remote_dialog.py - RemoteCore, RemoteDialog, open_remote_window
  - Git > Remote... (MainWindow._act_remote, gitstate.REMOTE, rules 1 to 3 only, no shortcut) between Commit Changes... and History..., with its own separators
  - GitState.remote and GitState.remote_host (the address as it may be shown, and its host)
  - the Not pushed line of the Commit steps that tells no remote from a remote nothing was pushed to yet
  - the User Guide section Remote, push and pull, its row in the Git menu table, the CLAUDE.md bullet and Menu Bar line
affects: [22-14, 22-15, 22-16, 22-17, git-menu, remote, commit-step]

actuals:
  tokens: 40300
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 9c2847c..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A secret is cut out of every text at the point where text becomes visible: gitaddress.shown (user part and access key) is applied to the current-remote label and tooltip, every sentence a Git reason goes into, the log sentences and the repr of Remote; a test plants a sample word in a stored address and in a Git reason and scans every label, every tooltip and every log line"
    - "A two-page window (a QStackedWidget form page and a Remove page) whose height follows the page in front: the page that is not shown gets a vertical Ignored size policy, the window sets its own minimum and maximum height, and done() turns Esc and the close box on the Remove page into Keep Remote"
    - "One line in the normal text colour that says what to do now, driven by a pure function of (saved remote, typed address): the same pattern as the identity window's Git already has your name and email line, here with a sentence for every state"
    - "The commit path reads the remote from Custom's local settings only (gitconfig, no network module): _custom_not_pushed asks read_remote when there is no tracking branch"

key-files:
  created:
    - kicad_lib_manager/gitaddress.py
    - kicad_lib_manager/widgets/remote_dialog.py
    - tests/test_gitaddress.py
    - tests/test_remote_dialog.py
  modified:
    - kicad_lib_manager/gitconfig.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/gittexts.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_gitconfig.py
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_menu_regroup.py
    - tests/test_layering.py
    - tests/test_commit_step.py
    - tests/test_help_dialog.py
    - tests/test_importer_layering.py
    - tests/test_plain_language.py

key-decisions:
  - "The window tells the user, in plain words and without a click, what a remote is for (the contract's lead), whether there is something to do now (one line between the current remote and the box that has a sentence for no remote, a valid address, the same address, a different address, a refused address, an empty box and a stored address another tool wrote), and what each button will do (tooltips on Save Remote, Remove Remote and Close, and the saved-remote line says that Remove Remote unlinks and deletes nothing on GitHub); this answers the owner's question 'What does this do?' on the identity window"
  - "Save Remote is on only when pressing it would change something: the typed address passes the checks and differs from the saved one (spelling differences of the host's case and a trailing slash do not count), or the saved remote has a second sending address or several reading addresses that a save clears; its tooltip says why it is off"
  - "read_remote returns Remote | Issue | None (the plan said Remote | None): a failed read must not read as 'no remote', the window shows it as an unreadable row, the Commit step falls back to the no-remote sentence"
  - "strip_userinfo removes everything up to the last @ before the path (a password that holds an @ leaves no rest) and is case-insensitive on the scheme; it agrees with catalog.gitnet.strip_userinfo on every shared sample that has no @ inside the password, and a test pins both facts"
  - "shown() also masks the common access-key shapes (ghp_, github_pat_, glpat-, xox) by their fixed beginnings; a stored address with a key in its path shows it masked and the box is not prefilled with it, so a masked address is never offered for saving"
  - "set_remote with several reading addresses uses config --replace-all (git remote set-url refuses it with 'has multiple values'); it always drops a second sending address and checks the result by reading it again"
  - "Esc and the close box on the Remove page return to the form (Keep Remote) and keep the window open, which is the contract's 'answer of Esc and the close box'; Enter and Ctrl+Return never remove, because the Remove button is never the default and never autoDefault"
  - "A remote that is set and nothing pushed to it yet (no tracking branch) counts every commit of Custom for the Not pushed line; with a remote and a count that cannot be read the line says 'Custom has commits that wait', never 'no remote'"
  - "Remote... carries no busy rule and no shortcut: it writes a Git setting of Custom, never a file of it, and contacts nobody"

patterns-established:
  - "A later plan adds Check Remote, Push and Pull above Remote... in the same block: the menu is Commit Changes..., ---, [Check Remote, Push, Pull,] Remote..., ---, History..., Git Name and Email..., and the separators already exist"
  - "A later plan that adds a network function sets RemoteCore.check_online and adds the Check Address button and the network check row to the form page (_build_form, _refresh_checks); nothing in the window starts a network process today"
  - "A text that may carry an address goes through gitaddress.shown (or display) before a label, a tooltip, a log line or an Issue text"

requirements-completed: [GIT-03]

coverage:
  - id: D1
    description: "The user pastes an https address in Git > Remote..., presses Save Remote, and Custom is linked to it (origin, address after the option end); the window shows it the next time, the saved sentence is the window's row and the log line, and the Git state is read again when the window closes"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitconfig.py#test_the_remote_is_added_changed_and_removed_without_a_network_process"
        status: pass
      - kind: unit
        ref: "tests/test_remote_dialog.py#test_save_remote_calls_the_core_once_and_says_what_happened"
        status: pass
      - kind: integration
        ref: "tests/test_git_menu.py#test_a_save_in_the_window_is_logged_and_opens_no_dialog, #test_the_item_opens_one_window_and_closing_it_reads_the_state_again"
        status: pass
    human_judgment: false
  - id: D2
    description: "An address with a user name, a password or an access key is refused and never stored; no label, tooltip or log line shows one, also for a stored address another tool wrote and for a Git reason that names an address"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitaddress.py (96 tests: accepted, refused as not https, refused for characters, refused as secret, strip_userinfo against the catalog's, shown, display, host_of)"
        status: pass
      - kind: unit
        ref: "tests/test_remote_dialog.py#test_a_pasted_address_with_a_password_is_refused_and_appears_nowhere, #test_a_stored_address_with_a_user_part_is_shown_without_it_and_save_is_on_at_once, #test_a_reason_that_names_an_address_never_shows_its_secret, #test_a_stored_address_with_an_access_key_in_its_path_shows_no_key_and_fills_no_box"
        status: pass
      - kind: integration
        ref: "tests/test_gitconfig.py#test_a_stored_address_with_a_user_part_is_read_as_stored_and_replaced_by_a_save, #test_an_address_that_looks_like_an_option_is_refused_and_nothing_is_written, #test_a_bad_address_is_refused_before_any_process_starts"
        status: pass
    human_judgment: false
  - id: D3
    description: "Nothing in the window contacts the remote: set, change and remove are local; the recorded Git commands of a full add, change and remove are all config or remote; RemoteCore has no network function and the form has no Check Address button"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_gitconfig.py#test_the_remote_is_added_changed_and_removed_without_a_network_process"
        status: pass
      - kind: unit
        ref: "tests/test_remote_dialog.py#test_there_is_no_check_address_button_and_no_network_function"
        status: pass
    human_judgment: false
  - id: D4
    description: "Idempotency and the empty state: Save Remote with the address already saved is off (tooltip says nothing to save), Remove Remote is shown only with a remote, None set yet with the next step without one, the Remove page keeps the remote for focus, Enter, Esc and the close box and Ctrl+Return does nothing, the two result rows, the link opens GitHub's page for a new repository, first focus is the web address, one accent button"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_remote_dialog.py (50 tests, offscreen, fake core)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Backstop: a 150-character address elides in the middle with the whole address as tooltip, causes no horizontal scroll bar, does not widen the window (also at the minimum width) and an & in a stored address is shown as typed"
    verification:
      - kind: unit
        ref: "tests/test_remote_dialog.py#test_a_150_character_address_elides_widens_nothing_and_shows_as_typed, #test_an_ampersand_in_a_stored_address_is_shown_as_typed"
        status: pass
    human_judgment: false
  - id: D6
    description: "Git > Remote... follows rules 1 to 3 only (no busy rule, no shortcut), sits between the first and the second separator before History..., names the remote in its tip, opens one window, closes with the main window and is ignored silently while disabled; 34 menu entries, mnemonics C R H N"
    requirement: "GIT-03"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (remote rules), tests/test_git_menu.py (8 remote tests), tests/test_menu_regroup.py (34-entry layout, mnemonics C R H N, enabled during a scan)"
        status: pass
    human_judgment: false
  - id: D7
    description: "The Commit steps tell no remote from a remote nothing was pushed to yet: with a remote and no tracking branch every commit waits; without a remote the line names Git > Remote...; the commit path reads local settings only"
    requirement: "GIT-03"
    verification:
      - kind: integration
        ref: "tests/test_commit_step.py#test_ahead_counts_and_not_pushed_lines (three branches: tracked, remote without tracking, no remote), #test_not_pushed_line_tells_no_remote_from_a_remote_nothing_was_pushed_to"
        status: pass
    human_judgment: false
  - id: D8
    description: "How the window looks in its main states (nothing set, address typed, saved, remote already set, new address, Remove page, refused kinds, a pasted password, stored user part, 150 characters, failure, removed), offscreen with Segoe UI 9, and whether a KiCad user who does not know Git understands what a remote is for, whether there is something to do and what each button does"
    verification: []
    human_judgment: true
    rationale: "The executor read the picture; the owner asked 'What does this do?' on the identity window, so he may want to open this one once and say whether the what-to-do line and the tooltips answer the same question here"

duration: about 27min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 9c2847c57233893205453052e6dcb10345bf3aba
plan_head_after: ac76290ac2e3caac8561428e006d5edc38e9eecd
---

# Phase 22 Plan 13: Remote Summary

**Git > Remote... links Custom to a repository by its https address, changes the link and removes it, with no terminal and no network call: a strict address rule refuses any other kind of address and anything that holds a user name, a password or an access key (never stored, shown or logged), the window says in plain words what a remote is for, whether there is something to do now and what each button will do, and the Commit steps now tell "no remote" from "a remote nothing was pushed to yet".**

## Performance

- **Duration:** about 27 min (start 2026-12-07T20:57Z, last code commit about 21:20Z, then the quick gate and this summary)
- **Tasks:** 2 (a tracer and an auto task)
- **Files modified:** 20 (4 created, 16 modified), 2411 insertions and 33 deletions (.planning excluded)

## Accomplishments

- **The address rule (`gitaddress.py`).** `check_address` returns an `Address(url, host, path)` or the sentence of the first failing form check, in the contract's order: not https (any other scheme, an ssh address, a folder, no repository path, a bad host or port, `..` segments), then a user part or an access key, then spaces, control characters, a query or a fragment. A paste's spaces at either end are ignored; the stored form has the host in lower case and no trailing slash. `strip_userinfo`, `shown`, `display` and `host_of` cut secrets out of any text.
- **The remote in Git's settings (`gitconfig.py`).** `read_remote` reads `origin`'s reading and sending addresses from Custom's local settings; `set_remote` checks the address first, then `remote add -- origin <url>` or `remote set-url -- origin <url>`, drops a second sending address and reads the result again; `remove_remote` runs `remote remove -- origin` (no remote is already done); `sign_in_helper` reads `credential.helper`. A real-Git test records every command of an add, a change and a removal: only `config` and `remote` ever start.
- **The window (`remote_dialog.py`).** Form page: lead, `Current remote` (Consolas, elided in the middle, whole address as tooltip, `None set yet`), one line that says what to do now, the `Web address` box (first focus, prefilled with the saved address minus any user part), the link to GitHub's page for a new repository and the hint to create it empty, the form check row, the sign-in note, and Remove Remote / Save Remote (the one accent button) / Close. Remove page: `Remove the remote?` with Keep Remote as default, first focus and the answer of Esc and the close box. Failures show in the window's own row and the log, never in a dialog.
- **Plain-language answers to "What does this do?".** The line between the current remote and the box has a sentence for every state: nothing linked (create an empty repository, paste its address, press Save Remote), a valid address (Save Remote links Custom; nothing is sent now), the same address (nothing to change; Remove Remote unlinks Custom and deletes nothing on GitHub), a different address (what changes, and that nothing changes on GitHub), a refused address, an empty box, and a stored address another tool wrote. Save Remote is off when it would change nothing, with the reason as its tooltip; Remove Remote and Close have tooltips that say what they do.
- **The menu.** `Git > Remote...` (`&Remote...`, no shortcut) sits in its own block between Commit Changes... and History...; LAYOUT is 34 entries, mnemonics `C R H N`; the tip names the remote (`Custom is linked to {host}/{owner}/{repository}. Change or remove the link.`); `GitState.remote` is read from local settings and is the cleaned address; the Git state is read again when the window closes.
- **The Not pushed line.** After a commit, with no tracking branch, the line asks Custom's own settings: a remote means every commit waits (`Not pushed: 2 commits wait. Use Git > Push to send them.`), no remote keeps `Not pushed: Custom has no remote yet. Set one with Git > Remote...`.
- **Docs.** User Guide section `Remote, push and pull` between `Committing your changes` and `History`, a Remote... row in the Git menu table and the never-waits sentence; the CLAUDE.md Menu Bar line and a **Remote...** bullet.

## Task Commits

1. **Task 1 (tracer): the address rule, the remote in Git's settings, the state and the menu item, the window, the not-yet-pinned tests** - `eb5b0c6` (feat)
2. **Task 2: the right Not pushed line, the tooltips and the saved-remote line, the User Guide section, CLAUDE.md bullet, address tests, pins** - `ac76290` (feat)

The tracer gate (auto mode, automated-only verify) was re-run after Task 1: `test_gitconfig.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (119 passed) and the second command with `-n 0` (280 passed with `test_git_menu.py` and `test_gitconfig.py` added, 20 deselected). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1 verify: `test_gitconfig.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full`: 119 passed; `test_remote_dialog.py`, `test_gitstate.py`, `test_menu_regroup.py`, `test_layering.py` (and `test_git_menu.py`, `test_gitconfig.py`, `test_plain_language.py` with them) with `-n 0`: 280 passed, 20 deselected (the slow ones).
- Task 2 verify: `test_gitaddress.py`, `test_remote_dialog.py`, `test_help_dialog.py`, `test_plain_language.py`, `test_importer_layering.py`, `test_catalog_layering.py`, `test_docs_split.py` (with `test_markers.py`, `test_git_menu.py`, `test_menu_regroup.py`) with `-n 0`: 519 passed and one failure in `test_docs_split.py` (`git@...` in CLAUDE.md read as an email address), fixed and re-run: 161 passed with `test_help_dialog.py`; `test_commit_step.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py`, `test_gitconfig.py` with `--full`: 265 passed.
- New modules run once with `-n 0` and once with workers: `test_remote_dialog.py` 50 passed, `test_gitaddress.py` 96 passed, `test_git_menu.py` together with workers 200 passed; the 150-character test alone passed.
- Quick gate (`pytest -x -q`): **7806 passed, 4 skipped** (three symlink privilege skips, one real-KiCad-config skip; budget 10), 43 corpus deselected, 124 s.
- Pre-publish scan on the files of each commit: clean (the first scan found two `secret` findings, the test variable named `SECRET` with a 16-character sample; renamed before the first commit).

## Picture

`shots22/remote.png` in the session scratchpad (offscreen, Segoe UI, Segoe UI Symbol and Consolas files added with `addApplicationFont`, application font Segoe UI 9, never committed), with `shots22/remote_1.png` to `remote_4.png` (the first four windows alone): twelve windows with made-up `github.com/example-owner/example-parts` addresses: nothing set yet; a valid address typed; saved; remote already set (nothing to do); a new address typed; the Remove page; refused as not https; a pasted password (refused, not repeated anywhere but the box the user typed in); a stored address with a user part (shown cleaned, Save on); a 150-character address saved (elided in the middle, the sentence shortened, the width unchanged); a failed save; removed. Read with the Read tool: the state line sits between the current remote and the box and reads as the next step, the accent button is Save Remote only, the Remove page is shorter than the form (the window follows the page in front), long addresses elide in the Current remote row and shorten in the result sentence, the check row and result row never show together. The Help icon shows the offscreen platform's broken stand-in, as in the other windows.

## Signatures for later plans

```python
# kicad_lib_manager/gitaddress.py (LF; imports only re and dataclasses)
@dataclass(frozen=True) class Address: url, host, path        # url: https://host(lower)/path, no trailing slash, `.git` kept; host keeps its port; path has no leading slash
check_address(text) -> Address | str          # the sentence of the first failing form check (NOT_HTTPS, HAS_SECRET, BAD_CHARACTERS); blank gives NOT_HTTPS
strip_userinfo(text) -> str                   # user:password@ out of every http(s) address
shown(text) -> str                            # strip_userinfo and a mask for access keys: the form every shown or logged text takes
display(url) -> str                           # host/owner/repository: no scheme, trailing slash, `.git` or secret (works for any stored address)
host_of(url) -> str                           # the host with its port, "" when the text is not an https address
ADDRESS_OK, NOT_HTTPS, HAS_SECRET, BAD_CHARACTERS

# kicad_lib_manager/gitconfig.py (the remote part)
@dataclass(frozen=True) class Remote: url, push_url="", more_urls=False    # raw as stored; its repr hides secrets
REMOTE_NAME = "origin"; REMOTE_INVALID = "gitconfig.remote_invalid"
read_remote(ctx, repo) -> Remote | Issue | None          # local settings only; None: no remote; Issue: Git could not be asked
set_remote(ctx, repo, address) -> Issue | None           # check_address first (Issue code REMOTE_INVALID, the form sentence, no process); then add or set-url, drop pushurl, read again
remove_remote(ctx, repo) -> Issue | None                 # no remote set is also None
sign_in_helper(ctx, repo) -> bool                        # credential.helper is set; the "no sign-in helper" sentence of plan 22-14 asks it

# kicad_lib_manager/gitstate.py
REMOTE = "remote"; REMOTE_ITEM_TEXT = "&Remote..."; REMOTE_NONE_TIP, REMOTE_SET_TIP; remote_state(state) -> ItemState; menu_states(...) now returns four keys
GitState(..., remote: str | None = None, remote_host: str | None = None)   # remote is host/owner/repository as it may be shown (a rule 9 test: state.remote is None)

# kicad_lib_manager/widgets/remote_dialog.py (LF)
@dataclass(frozen=True) class RemoteCore: read_remote, set_remote, remove_remote, check_online=None, find_git     # tests replace single fields
RemoteDialog(root, *, core=None, show_guide=None, parent=None)   # signals issues_logged(list), remote_changed(); is_busy(), remote(), page() ("form" | "remove")
open_remote_window(root, parent, *, core=None, show_guide=None, on_log=None, on_closed=None) -> RemoteDialog

# main_window.py (CRLF)
_act_remote, _remote_dialog, _open_remote(), _on_remote_closed(), module seam REMOTE_CORE

# gittexts.py / importer/commit_step.py
gittexts.not_pushed(ahead, *, remote=False); gittexts.NOT_PUSHED_SOME
commit_step._not_pushed(upstream, *, parent=False, waiting=None, remote=False); commit_step._custom_not_pushed(ctx, custom, upstream)
```

## Decisions Made

See key-decisions. Remote... is not in `_git_busy_reason`: it writes a Git setting of Custom, never a file of it.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `git remote set-url` refuses a remote with several reading addresses**
- **Found during:** Task 1 (the real-Git test of several reading addresses)
- **Issue:** `git remote set-url -- origin <url>` fails with `warning: remote.origin.url has multiple values` when another tool added a second reading address, so Save Remote could never repair that remote.
- **Fix:** `set_remote` reads the remote first and, for more than one reading address, uses `config --local --replace-all remote.origin.url <url>` instead; the result is always read again and a mismatch is an Issue.
- **Files modified:** kicad_lib_manager/gitconfig.py, tests/test_gitconfig.py
- **Commit:** `eb5b0c6`

**2. [Rule 1 - Bug] The what-to-do line compared an `Address` with a string**
- **Found during:** Task 1 (the first run of tests/test_remote_dialog.py: after a save the window still offered to change the remote)
- **Fix:** compare `address.url` with `saved.url`.
- **Files modified:** kicad_lib_manager/widgets/remote_dialog.py
- **Commit:** `eb5b0c6`

**3. [Rule 1 - Bug] `git@...` in CLAUDE.md and the User Guide counted as an email address**
- **Found during:** Task 2 (`tests/test_docs_split.py::test_docs_hold_no_workstation_path[CLAUDE.md]`)
- **Fix:** both texts say `an ssh address` instead.
- **Files modified:** CLAUDE.md, kicad_lib_manager/widgets/help_dialog.py
- **Commit:** `ac76290`

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **`read_remote` returns `Remote | Issue | None`**, not `Remote | None` as the plan wrote: a failed read must not read as "no remote" (see key-decisions). The window shows the unreadable state (one row, one log line); the Commit step keeps the no-remote sentence for an unreadable settings file (it is a hint line, and the commit itself succeeded).
- **New files are LF** (the orchestrator's rule); the plan said CRLF for `remote_dialog.py`. Every CRLF file (`main_window.py`, `commit_step.py`, `help_dialog.py`, `CLAUDE.md`, `tests/test_layering.py`, `tests/test_commit_step.py`, `tests/test_importer_layering.py`, `tests/test_help_dialog.py`) was edited with the Edit tool; the line-ending counts equal the line counts before and after (a heredoc append to `tests/test_help_dialog.py` made the ending mixed for one step and the whole file was converted back to CRLF before the commit; its diff is the intended lines only).
- **Additions the plan did not name (none changes a sentence of the contract):** the what-to-do line and its eleven sentences; the tooltips of Save Remote, Remove Remote, Close, Keep Remote and the confirm button; a reading state (`Reading the remote of Custom...`) and an unreadable row; the failure sentences `The remote could not be saved: ... press Save Remote again.` and `... removed ... press Remove Remote again.` (the contract has none; each says what is wrong and what to do next, one surface, same sentence in the log); `GitState.remote_host`; `gitaddress.shown` and `host_of`; `gittexts.NOT_PUSHED_SOME` for a remote whose commit count cannot be read.
- **Task split:** the window was written whole in the first commit (as in plans 22-08, 22-10 and 22-12), with its frame, checks, save, remove page and failure rows; the second commit holds the Not pushed line, the tooltips and the saved-remote wording found by looking at the picture, the User Guide section, the CLAUDE.md bullet, `test_gitaddress.py` and the pins.
- **Tests outside the plan's file list:** `tests/test_git_menu.py` (its layout test pinned the Git menu without Remote...; eight new tests for the item, the one window, the log line and the main-window close live there, beside the History and identity ones, because `make_window` is defined in that module; the layout test was renamed `...sits_between_the_second_separator_and_git_name_and_email`).
- **`importer.commit_step` is registered with `gitconfig` and `gitaddress`** in `tests/test_importer_layering.py` as the plan says; only `gitconfig` is imported (the other is a forward registration).
- **`strip_userinfo` is stricter than the catalog's**, as the plan's "agrees with catalog.gitnet's on a shared list" cannot hold for a password that contains an @ (the catalog's rule stops at the first @ and leaves the rest); the shared list has no such sample and a second test pins the stricter behaviour. The catalog's function is not changed (out of scope).
- **Pinned tests changed by the plan:** `tests/test_menu_regroup.py` (34 entries, mnemonics `C R H N`, SAME_OBJECTS, ENABLED_DURING_SCAN), `tests/test_gitstate.py` (the key set of `menu_states`; the fake runner now answers the new `config` read and the pinned subcommand set excludes it), `tests/test_layering.py` (`gitaddress`, `gitconfig`, `gitstate` entries and the Qt-free import list), `tests/test_help_dialog.py` (the Git page sections, 54 to 55 pinned pairs), `tests/test_commit_step.py` (the second case of `test_ahead_counts_and_not_pushed_lines`: a branch with a remote and no tracking branch now reads `Not pushed: 2 commits wait...`; a third case removes the remote and keeps the no-remote sentence), `tests/test_importer_layering.py`, `tests/test_plain_language.py` (SCANNED gains `widgets/remote_dialog.py` and `gitaddress.py`; the sentence list gains the unknown-count line).
- **Not run:** no test and no experiment used the network or the real account-wide Git settings; the real-Git tests and the experiments used scratch repositories with `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` pointed at scratch files.
- **Tool slip worth knowing:** a heredoc given to the shell turned `\n` inside a Python string written into a test file into a real line break in two files (found by the collection error, repaired with the Edit tool before any commit), the same slip as in plans 22-10 and 22-12.

**Total deviations:** 3 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour; `read_remote` can return an Issue, and the window answers the owner's "What does this do?" in its own words.

## Issues Encountered

- `git remote set-url` refuses several reading addresses (above); found by a real-Git test.
- The first pre-publish scan treated a test variable named `SECRET` with a 16-character sample as a secret; renamed (the scan is run before every commit).

## Known Stubs

None. `RemoteCore.check_online` is None by design until plan 22-14 gives it its function; the window has no button that depends on it.

## Threat Flags

None beyond the plan's register. T-22-29: `check_address` runs before an address is written (and again inside `set_remote`, so a caller other than the window cannot skip it), the address goes after the option end (`--`), an address that starts like an option, `ext::` and `file:` forms are refused with nothing written (a real-Git test proves the settings file is byte for byte unchanged). T-22-30: a user part or an access key is refused and never stored; `shown` is applied to the current-remote label and tooltip, every Git reason, every log sentence and the repr of `Remote`; tests plant a sample word in a pasted address, in a stored address and in a Git reason and scan every label, tooltip, button text and log line. Plan 22-14 must call `gitaddress.check_address` on the stored address again before any network process and refuse a stored address that is not an Address.

## Next Phase Readiness

- **Plan 22-14 (Check Remote, Check Address)** adds its items above `Remote...` in the same block (`Commit Changes..., ---, Check Remote, Push, Pull, Remote..., ---, History..., Git Name and Email...`; the separators exist, LAYOUT of `tests/test_menu_regroup.py` grows by one entry per item, mnemonics become `C K P L R H N`, `SAME_OBJECTS` and `ENABLED_DURING_SCAN` get the new items). It reads the stored address with `gitconfig.read_remote` and refuses unless `gitaddress.check_address(remote.url)` is an Address with no `push_url` and no `more_urls` (the three stored-address sentences of UI-SPEC 4b are the three refusals). Rule 9 reads `GitState.remote is None`; the tips need `{host}`: `GitState.remote_host`. `gitconfig.sign_in_helper` is ready for the "no sign-in helper" sentence. Give `RemoteCore.check_online` its function and add the Check Address button and the network check row to the form page (`_build_form`, `_refresh_checks`); every Check Address outcome row is also a log line.
- **Every later text that may carry an address** goes through `gitaddress.shown` or `display` before a label, tooltip, log line or Issue; Git's own output lines go through `strip_userinfo` (and `shown` for keys).
- **Save Remote clears the second sending address**, so the UI-SPEC sentence `Custom sends to a different address than it reads from. Save the address again in Git > Remote...` is the right next step for plan 22-14's refusal.
- A Pull or Push step that finishes should refresh the Not pushed counts through `_refresh_git_state`; the remote's address in `GitState.remote` is read again every time the Git state is read.

## Self-Check: PASSED

- Created files exist: kicad_lib_manager/gitaddress.py, kicad_lib_manager/widgets/remote_dialog.py, tests/test_gitaddress.py, tests/test_remote_dialog.py.
- Commits `eb5b0c6` and `ac76290` are on `main` and ancestors of HEAD; `git rev-list --count 9c2847c..HEAD` was 2 before the docs commit.
- Acceptance: `grep -c "def set_remote\|def read_remote\|def remove_remote" kicad_lib_manager/gitconfig.py` 3; `grep -c "_act_remote" kicad_lib_manager/main_window.py` 9; `grep -c "https://github.com/new" kicad_lib_manager/widgets/remote_dialog.py` 1; `grep -c "Keep Remote" kicad_lib_manager/widgets/remote_dialog.py` 3; `grep -c "read_remote" kicad_lib_manager/importer/commit_step.py` 1; both automated commands of both tasks pass; the quick run is green (7806 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
