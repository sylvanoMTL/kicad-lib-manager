---
phase: 22-correcting-parts-and-git
plan: 10
subsystem: ui
tags: [git, identity, git-config, pyside6, test-isolation, run-level-guard, pytest]

requires:
  - phase: 22-08
    provides: gitstate.menu_states and MainWindow._refresh_git_controls, _git_busy_reason, _refresh_git_state (the rule list a Git item joins)
  - phase: 22-04
    provides: the Commit Changes window, CommitStepHost and take_section("gate")
  - phase: 22-01
    provides: the no_identity state of CommitPanel and the one identity sentence (gittexts.IDENTITY_UNKNOWN)
provides:
  - kicad_lib_manager/gitconfig.py (Qt-free) - CONFIG_SUBCOMMANDS, Identity, read_identity, write_identity, name_problem, email_problem, run_config
  - kicad_lib_manager/widgets/git_identity_dialog.py - IdentityCore, GitIdentityDialog, open_identity_window
  - CommitPanel.identity_requested and CommitPanel.offer_identity; the button Git Name and Email... beside Check again in the no_identity strip of the import window, the migration window and Commit Changes
  - Git > Git Name and Email... (MainWindow._act_git_identity, gitstate.GIT_IDENTITY, rules 1 to 3 only)
  - tests/customfixtures.git_settings_files and git_settings_digest, and the run-level guard in tests/conftest.py that fails a run which changed the real account-wide Git settings
affects: [22-12, 22-13, 22-16, 22-19, git-menu, commit-step, identity, test-isolation]

actuals:
  tokens: 41200
  tasks: 2
  commits: 3
  # tokens: chars/4 over git diff 64e40b4..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A module with its own exact subcommand list beside gitops (gitconfig: config, remote, var): the argv and environment shape is gitops', the list is its own, a test pins it, and a subcommand outside it raises before a process starts"
    - "A window that reads and writes off the GUI thread through run_in_background, with an isValid guard on every answer, a fake core (IdentityCore) for tests and open_identity_window(on_log, on_closed) as the one way a host opens it"
    - "A Commit step host that cannot sign: panel.offer_identity(True), connect identity_requested, open the window, and on close emit panel.check_again_requested"
    - "A scratch Git world for real-git tests: GIT_CONFIG_GLOBAL and GIT_CONFIG_SYSTEM added by a runner wrapper on GitContext, user.useConfigOnly so Git never guesses a name"

key-files:
  created:
    - kicad_lib_manager/gitconfig.py
    - kicad_lib_manager/widgets/git_identity_dialog.py
    - tests/test_gitconfig.py
    - tests/test_git_identity_dialog.py
  modified:
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/conftest.py
    - tests/customfixtures.py
    - tests/test_commit_changes_dialog.py
    - tests/test_commit_changes_git.py
    - tests/test_commit_panel.py
    - tests/test_customfixtures.py
    - tests/test_git_menu.py
    - tests/test_gitstate.py
    - tests/test_help_dialog.py
    - tests/test_import_dialog.py
    - tests/test_isolation.py
    - tests/test_layering.py
    - tests/test_main_window_migration.py
    - tests/test_menu_regroup.py
    - tests/test_migration_dialog_run.py
    - tests/test_plain_language.py

key-decisions:
  - "The Git Name and Email... button is offered in all three Commit steps (import window, migration window, Commit Changes), not only in Commit Changes as the plan wrote: the coordinator's brief says the owner's own case is a Commit step that goes on after the name is saved, and the hand test that found the dead end was the import window's"
  - "The button sits in the gate row beside Check again (the panel's gate section), not in the strip row: Commit Changes puts the strip across the top and the gate row in its right column, and UI-SPEC section 3 says two plain buttons"
  - "A save for all repositories also removes Custom's own name and email when they differ from what was just saved, so the sentence 'set for all your repositories' is true; an equal Custom value stays; a save for Custom never touches the account settings file, not even to create it"
  - "The source phrase is decided for the pair: Custom only when any value is Custom's own, else all your repositories when any is the account's, else outside this app (the system file or an identity variable of the session), else not set; the effective values come from Git's merged answer or the author variables"
  - "Blank fields are not scolded before the user touched them (a blank name on open would be an error before any action); a field holding text that is wrong is refused at once; a disabled Save carries the first problem as its tooltip"
  - "The typed name and email lose a space at either end before they are checked and written; every other character is kept as typed (a non-ASCII name round-trips through real Git)"
  - "A NUL or any other line-break character is refused in a name with the line-break message (an argv item cannot carry NUL)"
  - "The identity item has no busy rule and is not in _git_busy_reason: the window writes Git settings, never files of Custom, so nothing it does needs a scan, import, migration or catalog to wait (UI-SPEC section 1 rules 1 to 3 only)"
  - "gitconfig reaches the environment through gitops._env and the timeout through procs.ProcessError: the subprocess importer list of tests/test_gitops.py stays as it was"

patterns-established:
  - "A later plan's Git item that opens a window which writes in Custom is added to _git_busy_reason; an item that only reads or writes settings (this one, History, Remote...) is not"
  - "A real-git test of settings points GIT_CONFIG_GLOBAL and GIT_CONFIG_SYSTEM at scratch files through a GitContext runner wrapper and uses account_file for the one call that must name the account file"
  - "QTest.keyClicks with a non-ASCII letter takes the offscreen platform down: tests stand the user's edit in with setText plus textEdited.emit and use real keys only for Enter and Esc"

requirements-completed: []
# GIT-04 is declared by 22-01, 22-10, 22-12, 22-22 and 22-23; the shared-ID gate (requirements.ready-ids) blocks it until the last of them has a SUMMARY

coverage:
  - id: D1
    description: "A user whose account has no Git identity presses Git Name and Email... in the Commit Changes window, types a name and an email, presses Save for Custom, closes the window, and Commit is on without opening a terminal; the commit carries the saved name"
    requirement: "GIT-04"
    verification:
      - kind: e2e
        ref: "tests/test_commit_changes_git.py#test_a_commit_git_cannot_sign_goes_on_after_the_name_is_saved_without_reopening_the_window"
        status: pass
      - kind: integration
        ref: "tests/test_commit_changes_dialog.py#test_the_no_identity_strip_offers_git_name_and_email_and_closing_it_probes_again"
        status: pass
      - kind: integration
        ref: "tests/test_import_dialog.py#test_the_import_commit_step_that_cannot_sign_offers_git_name_and_email_and_checks_again_after_it"
        status: pass
      - kind: integration
        ref: "tests/test_migration_dialog_run.py#test_the_migration_commit_step_that_cannot_sign_offers_git_name_and_email_and_checks_again_after_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "The window shows what Git uses for Custom with one of the four source phrases, writes for Custom only unless the all-repositories box is ticked, replaces an existing account-wide name or email only with that tick and the amber line, names Save for Custom / Save for All Repositories / Replace for All Repositories by the rules, and never pre-ticks the box"
    requirement: "GIT-04"
    verification:
      - kind: unit
        ref: "tests/test_git_identity_dialog.py (39 tests: frame, sources, button texts, amber line, save, failed save, busy, help)"
        status: pass
      - kind: integration
        ref: "tests/test_gitconfig.py (real git on scratch settings: the four sources, a Custom-only save leaves the account file byte for byte, everywhere replaces and removes Custom's differing own value)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Values are checked before a process starts and travel as separate argv items: a name with <, > or a line break and an email that is not one @ with text on both sides are refused with their field message; a value that starts with a dash is kept; the subcommand list is exactly config, remote, var"
    verification:
      - kind: unit
        ref: "tests/test_gitconfig.py (name_problem, email_problem, argv shape, ValueError before a process)"
        status: pass
    human_judgment: false
  - id: D4
    description: "In a rehearsal (--scratch-root) the all-repositories box is disabled with its tooltip and the writer refuses it too; no test writes the account-wide Git settings of the machine and a run that changed the real files fails"
    verification:
      - kind: unit
        ref: "tests/test_git_identity_dialog.py#test_the_tick_is_off_with_its_tooltip_in_a_rehearsal and tests/test_gitconfig.py#test_everywhere_is_refused_in_a_rehearsal_before_any_process_starts"
        status: pass
      - kind: integration
        ref: "tests/test_isolation.py#test_git_settings_guard_fails_the_run_for_a_changed_or_a_created_file, test_git_settings_guard_quiet_run_passes, test_a_test_that_writes_the_isolated_home_does_not_trip_the_git_guard"
        status: pass
      - kind: integration
        ref: "tests/test_gitconfig.py#test_the_default_account_file_lies_in_the_tests_own_home"
        status: pass
    human_judgment: false
  - id: D5
    description: "Git > Git Name and Email... follows rules 1 to 3 of the Git rule list only (no busy rule, no shortcut), opens one window, saves for Custom only, logs the sentence, and counts again when it closes"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (identity rules), tests/test_git_menu.py (7 identity tests), tests/test_menu_regroup.py (31-entry layout, mnemonics C N, enabled during a scan)"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the window looks in its main states (nothing set, typed, all repositories with the amber line, refused text, 150-character values, saved, rehearsal), offscreen with Segoe UI 9"
    verification: []
    human_judgment: true
    rationale: "The executor read the picture (frame, 28 px fields, one accent button, long values elide in the middle, the width never changes); the owner may still want to look at the window once"

duration: about 50min
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 64e40b4403ec5dccd38a39e2165ecfd1eb4d3ec0
plan_head_after: f331f6482715c6dcc1381d7722578454e81e12f6
---

# Phase 22 Plan 10: Git Name and Email Summary

**A Git Name and Email window (Custom only by default, account-wide only with a never-pre-ticked box and a replace warning), reachable from Git > Git Name and Email... and from the no_identity strip of every Commit step, whose closing checks again so the commit goes on; written by a new gitconfig.py with its own subcommand list, and guarded by a run-level hash of the machine's real account-wide Git settings.**

## Performance

- **Duration:** about 50 min (the start time was not recorded; estimated)
- **Completed:** 2026-12-07
- **Tasks:** 2 (a tracer and an auto task), plus one test-fix commit
- **Files modified:** 28 (4 created, 24 modified), 2510 insertions and 17 deletions (.planning excluded)

## Accomplishments

- `gitconfig.py` reads the effective name and email with five `config` reads and gives one of the four phrases of the contract (`Custom only`, `all your repositories`, `Git's own settings outside this app (your Windows account or the computer)`, `not set`); Git's own guess from the Windows account is never shown. `write_identity` checks both texts before a process starts, passes them as separate argv items (a name of `-x --global` is kept, a value after the key is never read as an option), puts an earlier change of the same save back when a later one fails, and never touches the account settings file for a Custom-only save.
- The window (`GitIdentityDialog`): Now block with `not set` in muted text, Name and Email fields, field messages, the box (disabled with its tooltip in a rehearsal), the three Save texts, the amber replace line naming the old name and email (shortened in the sentence, whole in its tooltip), a result row that is the one surface (no dialog), Help, Close default, Enter that neither closes nor saves, a height that follows the content and a width that can be changed.
- The owner's own case works end to end on real Git: no identity, Commit Changes shows the sentence with `Git Name and Email...` and `Check again`, Save for Custom, Close, the same window probes again, Commit makes the commit signed with the saved name, and the account settings of the test's home stay empty.
- The same button and the same flow are in the import window's and the migration window's Commit steps (each opens the window over itself and emits Check again when it closes).
- The run-level guard: `git_settings_files(env, platform)` names `.gitconfig` and `.config/git/config` in each home folder Git may pick and `git/config` in the configuration folder; their hashes are taken at session start and a changed or created file fails the run, naming the path and never the contents. The per-test home already keeps `config --global` away from the machine; the guard catches a leak.

## Task Commits

1. **Task 1 (tracer) and the account-wide path of Task 2: gitconfig.py, the window, the strip's button in three windows, the menu item** - `69f4387` (feat)
2. **Task 2: the run-level guard, the User Guide section, the plain-language scan** - `f9a7a81` (feat)
3. **Test fixes found by the quick gate (the migration fake's signature, the slow mark spelled out)** - `f331f64` (test)

The tracer gate (auto mode, automated-only verify) was re-run after Task 1: `test_gitconfig.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (105 passed) and the second command (254 passed). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1 verify: `test_gitconfig.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full`: 105 passed; `test_git_identity_dialog.py`, `test_commit_changes_dialog.py`, `test_gitstate.py`, `test_menu_regroup.py`, `test_layering.py`, `test_gitops.py` with `-n 0`: 254 passed, 5 deselected (the slow ones).
- Task 2 verify: `test_gitconfig.py`, `test_customfixtures.py`, `test_isolation.py` with `--full`: 108 passed; `test_git_identity_dialog.py`, `test_help_dialog.py`, `test_plain_language.py`, `test_scratch_root.py` with `-n 0`: 201 passed.
- After the fixes: `test_markers.py`, `test_main_window_migration.py`, `test_gitconfig.py` with `--full`: 84 passed.
- Quick gate (`pytest -x -q`): 7462 passed, 4 skipped (three symlink privilege skips, one real-KiCad-config skip; budget 10), 43 corpus deselected, 145 s. The first quick run found the two failures fixed in `f331f64`.
- Pre-publish scan on the files of each commit: clean (one finding in a test string, a Windows profile path, fixed before the second commit).

## Picture

`shots22/git_identity.png` in the session scratchpad (offscreen, Segoe UI, Segoe UI Symbol and Consolas files added with `addApplicationFont`, application font Segoe UI 9, never committed): seven windows with made-up names: nothing set; typed with Save for Custom on; all repositories with the amber line and Replace for All Repositories; refused text with both field messages; 150-character values; saved; a rehearsal with the box disabled. Read with the Read tool: fields are 28 px high, the one accent button is Save, the long name and email elide in the middle in the Now block and scroll inside the fields, the window width never changes, the amber line wraps inside the window, the glyphs show once a symbol font is added (the first picture without one showed tofu boxes, the same offscreen font gap as in plan 22-08). The Help icon shows the offscreen platform's broken stand-in, as in the other windows.

## Signatures for later plans

```python
# kicad_lib_manager/gitconfig.py (Qt-free; imports gitops, models, procs, userdirs; CRLF not used, the file is LF)
CONFIG_SUBCOMMANDS = frozenset({"config", "remote", "var"})        # a test pins it; run_config raises ValueError before a process for any other
SOURCE_CUSTOM / SOURCE_ACCOUNT / SOURCE_OUTSIDE / SOURCE_NOT_SET   # the four "Set for:" phrases
NAME_BLANK, NAME_BAD, EMAIL_BLANK, EMAIL_BAD, REHEARSAL_REFUSAL     # the field sentences (no glyph)
@dataclass(frozen=True) class Identity: name, email, source, own_name="", own_email="", account_name="", account_email=""
run_config(ctx: GitContext, repo, *args, account_file: Path | None = None, timeout=30.0) -> GitRun | Issue   # plan 22-13 adds its remote calls through this
read_identity(ctx, repo, *, account_file=None) -> Identity | Issue
write_identity(ctx, repo, name, email, *, everywhere=False, account_file=None) -> Issue | None   # refuses everywhere under a scratch root
name_problem(text) -> str | None;  email_problem(text) -> str | None

# kicad_lib_manager/widgets/git_identity_dialog.py
@dataclass(frozen=True) class IdentityCore: read_identity, write_identity, find_git     # tests replace single fields
GitIdentityDialog(root, *, core=None, show_guide=None, parent=None)   # signals issues_logged(list), saved(); is_busy(), identity(), save_text()
open_identity_window(root, parent, *, core=None, show_guide=None, on_log=None, on_closed=None) -> GitIdentityDialog

# widgets/commit_panel.py
CommitPanel.identity_requested (Signal()), CommitPanel.offer_identity(bool), IDENTITY_BUTTON_TEXT

# gitstate.py
GIT_IDENTITY = "git_identity"; git_identity_state(state) -> ItemState; IDENTITY_ITEM_TEXT, IDENTITY_TIP; menu_states(...) now returns two keys

# main_window.py (CRLF)
_act_git_identity, _git_identity_dialog, _open_git_identity(), _on_git_identity_closed(), module seam IDENTITY_CORE

# tests
tests/customfixtures.git_settings_files(env, platform) -> list[Path]; git_settings_digest(files) -> dict[str, str]
tests/conftest.py: _GIT_SETTINGS stash key; _REAL also keeps HOMEDRIVE and HOMEPATH
```

**The real files the guard watches** (no path of this machine is written anywhere): the account-wide Git settings file in the home folder (`.gitconfig`), the one in the home folder's `.config/git/` folder, and `git/config` in the configuration folder named by `XDG_CONFIG_HOME`, for every home folder Git may pick (the `HOME` variable, the Windows profile folder, and the home drive plus home path). The system-wide settings file is not watched because no code of this app writes it.

## Decisions Made

See key-decisions. The identity window shares nothing with the catalog's git runner: `gitconfig` uses gitops' environment, so `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_NOSYSTEM` of the user's session never redirect it; the only way to name another account file is the `account_file` argument, which only tests use.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Two tests broke on the plan's own changes**
- **Found during:** the first quick run after Task 2
- **Issue:** `tests/test_main_window_migration.py::FakeMigrationDialog` pins the MigrationDialog constructor (`root, kicad_fp_dir, *, core, parent`), and the main window now hands the migration window `identity_core` and `show_guide`; `tests/test_markers.py` reads the literal text `pytest.mark.slow` and did not know my alias `slow = pytest.mark.slow`.
- **Fix:** the fake accepts and records the two new arguments (a pinned test changes by the plan); `@pytest.mark.slow` is spelled out in `tests/test_gitconfig.py`.
- **Files modified:** tests/test_main_window_migration.py, tests/test_gitconfig.py
- **Commit:** `f331f64`

### Plan-versus-code and plan-versus-brief notes (behaviour as planned unless said)

- **The button is also in the import and migration windows.** The plan said those two windows keep their look; the coordinator's brief names the `no_identity` state of every Commit step and says the Commit step must go on after a name is saved there. `ImportDialog` and `MigrationDialog` gained an optional `identity_core` (and the migration window `show_guide`); the main window passes `IDENTITY_CORE` and its guide. The panel hides the button unless the host asked for it, so a host that does not ask looks as before.
- **Place of the button:** the gate row beside Check again, not the strip row (the plan said "in the strip section"); see key-decisions.
- **File endings:** `gitconfig.py`, `git_identity_dialog.py` and the two new test modules are LF (the orchestrator's rule for new files; the plan said CRLF for the first two). Every existing CRLF file was edited with the Edit tool or with a Python script that kept `\r\n` (counts equal before and after; one `sed -i` converted `tests/test_import_dialog.py` to LF by mistake and it was converted back before any commit, the diff of that file is the 50 added lines only).
- **gitops names:** `gitconfig` uses `gitops._env` and `gitops._IDENTITY_VARS` (private names across modules, as the plan's interfaces list them) and `procs.ProcessError` for the timeout, because `tests/test_gitops.py` pins which modules import `subprocess`; its `EXPECTED_ALLOWED` is unchanged.
- **Task split:** the account-wide path, the four sources and every field message are in `gitconfig.py` and the window from the first commit (the module and the window were written whole); `customfixtures.git_settings_files` is in the first commit because `test_gitconfig.py` imports it. The second commit holds the run-level guard, its tests, the guide section and the plain-language scan.
- **Additions the plan did not name:** a read-failure row in the window (`The name and email could not be read: {reason}. Close this window, then open Git > Git Name and Email... again.`, one surface like History's) and `open_identity_window` (the one way the four hosts open the window); the help page, CLAUDE.md bullet and `help_dialog` section are in the words of the contract.
- **Pinned tests changed by the plan:** `tests/test_menu_regroup.py` (31 entries, mnemonics `C N`, SAME_OBJECTS, ENABLED_DURING_SCAN and Git in the keeps-an-enabled-item tuple), `tests/test_gitstate.py` (the key set of `menu_states`), `tests/test_layering.py` (the `gitconfig` entry and its Qt-free import), `tests/test_help_dialog.py` (the Git page sections, 52 to 53), `tests/test_plain_language.py` (SCANNED), `tests/test_main_window_migration.py` (the fake).
- **Not run:** nothing of the real account-wide settings was read for writing at any point; the experiments and the picture used scratch settings files and the test home.
- **Tool slip worth knowing:** a heredoc given to the shell collapses doubled backslashes, so a Python script that wrote `\\n` into a test file wrote a line break; two test files were reset with `git checkout -- <file>` (only my own additions in them) and the additions were written again from a file made with the Write tool.

**Total deviations:** 1 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour; the button reaches two more windows.

## Issues Encountered

- `QTest.keyClicks` with a non-ASCII letter ends the offscreen test process without a message; the tests stand the edit in with `setText` plus `textEdited.emit`.
- The quick gate prints `RuntimeWarning: libpyside: Failed to disconnect ... _on_application_state_changed` from `MainWindow._stop_git_state` (plan 22-08's follow-up) in a few tests; it is not from this plan and nothing fails.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register. T-22-24: the box is never pre-ticked, the amber line names what is replaced, the writer refuses everywhere under a scratch root, the per-test home and the run-level digest cover the real files. T-22-25: both texts are checked before a process starts and travel as their own argv items (a value of `-x --global` is stored as text). T-22-26: the privacy line is in the window and the guide and nothing is prefilled from outside Git.

## Next Phase Readiness

- **Plan 22-12 (History...)** adds its action in the menu before `_act_git_identity` (UI-SPEC order: separator, History..., Git Name and Email...); the layout list of `tests/test_menu_regroup.py` and its count (31) grow by one entry.
- **Plan 22-13 (Remote...)** extends `gitconfig.py` with its remote calls through `run_config` (the list already holds `remote`); its tests can reuse the scratch world of `tests/test_gitconfig.py` (`Scratch`: scratch account and system files through a `GitContext` runner wrapper, `user.useConfigOnly` so Git never guesses a name).
- **A window that writes files in Custom** (Pull, Delete Part, Replace Part) adds its state to `_git_busy_reason`; the identity window does not, because it writes Git settings only.
- **A new Commit step host** calls `panel.offer_identity(True)`, connects `identity_requested` to `open_identity_window(...)` and, when that window closes, emits `panel.check_again_requested`.
- Tests that open the identity window from a real `MainWindow` set `main_window.IDENTITY_CORE` to a fake `IdentityCore`; tests of the settings themselves use real Git on scratch files and carry `@pytest.mark.slow`.

## Self-Check: PASSED

- Created files exist: kicad_lib_manager/gitconfig.py, kicad_lib_manager/widgets/git_identity_dialog.py, tests/test_gitconfig.py, tests/test_git_identity_dialog.py.
- Commits `69f4387`, `f9a7a81` and `f331f64` are on `main` and ancestors of HEAD; `git rev-list --count 64e40b4..HEAD` was 3 before the docs commit.
- Acceptance: `grep -c CONFIG_SUBCOMMANDS kicad_lib_manager/gitconfig.py` 4; `grep -c _act_git_identity kicad_lib_manager/main_window.py` 9; `grep -c "Replace for All Repositories" kicad_lib_manager/widgets/git_identity_dialog.py` 1; `grep -c "def git_settings_files" tests/customfixtures.py` 1; `EXPECTED_ALLOWED` in tests/test_gitops.py unchanged (no diff); both automated commands of both tasks pass; the quick run is green (7462 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*


## Follow-up: say that nothing needs doing, enable Save only for a real change, say what the box reaches (coordinator request, after the owner's look)

**Why:** the owner opened the window on an account where Git already had a name and an email for all repositories: both fields were filled, Save for Custom was on, and the owner asked "What does this do?" and "will it affect all the git".

**What changed** (commit `fix(22-10): ...`):

- A line in the normal text colour under the lead while Git has a name and an email and the fields equal them: `Git already has your name and email, so you can close this window. Change them only if you want different ones.` It goes when a field is edited or when either value is missing, and returns when the fields equal Git's values again.
- Save is enabled only when pressing it would change something. Unticked: the fields must differ from the name and email Git already uses for Custom (from Custom, the account or the computer) and from Custom's own values; otherwise it is disabled with the tooltip `Nothing to save: Git already uses this name and email.` Ticked: the account-wide values must differ from the fields or be unset, or Custom must hold its own differing values (the save removes them, so a name set for Custom only plus a ticked box is a change). A wrong text keeps its own problem tooltip.
- The box keeps its text. The muted line under it follows the tick. Unticked: `Only your Custom library will use them. Your other repositories keep theirs.` Ticked: `Every Git repository on this Windows account will use them, Custom included, also in other programs. Other repositories with their own name and email keep them.` (true for what Save does to Custom itself). In a rehearsal, where the box is off, the unticked sentence shows. The amber line and the three Save texts are unchanged.
- `MainWindow._stop_git_state` disconnects `applicationStateChanged` only while connected (`_app_state_connected`), so the `RuntimeWarning: Failed to disconnect` of the quick gate is gone (a full run printed no such line).
- UI-SPEC section 6 (items 1, 4 and 6 and the picture) marked as changed after the owner's look, the User Guide section, and the CLAUDE.md bullet carry the new texts.

**Tests (each fails before the change):** `tests/test_git_identity_dialog.py` +11 (notice shown, plain colour, gone on edit and back; off for not set and for a missing name or email; shown for a Custom-only and an outside identity; Save off with its tooltip for equal fields; the wrong-text tooltip kept; ticked box cases: equal account, Custom-only name, Custom's differing own values; the line under the box in all three states; the three Save texts and the amber line as before), two older tests changed (the hint constant name; `test_an_account_value_still_has_to_be_saved_for_custom` asserted the behaviour the owner found misleading and was replaced by the Save-off test). `tests/test_main_window_commit_button.py` +1 (stopping twice disconnects once, warns about nothing, and a closed window no longer listens). `tests/test_help_dialog.py` +1.

**Tests run:** touched modules with `--full` (identity dialog, git menu, commit button, commit changes git and dialog, gitconfig, help, plain language, menu regroup, main window): 524 passed. Quick gate: 7555 passed, 4 skipped. Pre-publish scan clean.

**Picture:** `shots22/git_identity_2.png` (scratchpad, never committed): set for all and untouched (notice, Save off), ticked and untouched (Save off, account-wide line), edited (Save on), edited and ticked (amber line, Replace for All Repositories), nothing set (no notice, Save off), nothing set typed and ticked (Save for All Repositories).

**What later plans must know:** nothing changes in the signatures; `git_identity_dialog.TICK_HINT` is now `TICK_HINT_CUSTOM` and `TICK_HINT_ACCOUNT`, plus `ALREADY_SET` and `NOTHING_TO_SAVE`.
