---
phase: 22-correcting-parts-and-git
plan: 08
subsystem: ui
tags: [git, commit-changes, action-bar, menu-rules, pyside6, background-read, pytest]

requires:
  - phase: 22-06
    provides: the Commit Changes window the button opens; pending.read_pending (about 0.4 s of Git processes)
  - phase: 22-04
    provides: the Git menu, _act_commit_changes, the COMMIT_CHANGES_CORE seam and the busy refusals this plan folds into one rule list
  - phase: 22-02
    provides: importer/pending.py (PendingChanges.count, other_files) and tests/gitfixtures.make_new_collection
provides:
  - kicad_lib_manager/gitstate.py (GitState, read_git_state, ItemState, menu_states, commit_button_shown, commit_button_text, LOCAL_MIN_GIT, NET_MIN_GIT, the busy sentences and the rule tips)
  - the Commit Changes (n) button of the action bar (object name commitChangesButton) and its refresh points
  - one rule list for the Git menu item and the button (rules 1 to 8), with the refused stale shortcut
  - the not-committed line of the import window names Git > Commit Changes...; User Guide and CLAUDE.md describe the button
  - the autouse guard _no_git_state_read and the fixture real_git_state
affects: [22-10, 22-12, 22-16, 22-18, 22-19, 22-20, commit-changes-button, git-menu]

actuals:
  tokens: 25400
  tasks: 3
  commits: 3
  # tokens: chars/4 over git diff 2d9e93d..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A generation-guarded background read through run_in_background: a counter, the last value kept until the newer answer arrives, a failed read keeps the value and logs nothing, closeEvent cancels it"
    - "One pure rule table (menu_states) decides text, enabled flag and tip; one method (_refresh_git_controls) is the only place that applies it to the item and the button"
    - "A test guard that answers a fixed GitState for main_window.read_git_state, with a fixture as the way out for the slow tests on real git"

key-files:
  created:
    - kicad_lib_manager/gitstate.py
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_main_window_commit_button.py
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/import_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/conftest.py
    - tests/test_commit_changes_git.py
    - tests/test_layering.py
    - tests/test_menu_regroup.py
    - tests/test_plain_language.py
    - tests/test_import_dialog.py
    - tests/test_help_dialog.py
    - tests/test_main_window_import.py

key-decisions:
  - "GitState(git_found, version, is_repository, branch, no_commits, parts, other_files): parts and other_files are counts (ints) and both None when the read of Custom answered an Issue (an unfinished Git step, a failed status); the button is hidden for that answer, the item stays enabled with the not-known tip"
  - "Before the first answer (state None) the item is enabled with the not-known tip and the button is hidden; rules 1 to 3 and 8 need an answer, the busy rules 4 to 7 do not"
  - "Rule 2 (Git older than 2.25) disables the item but leaves the button shown when something waits: the count was read, and the tip tells the owner why it cannot be opened"
  - "The button is not gated through the saved-tip list any more: the item and the button leave _refresh_busy_controls' lists, and _refresh_git_controls (called from _refresh_busy_controls, _refresh_library_actions, _on_git_state and the Git menu's aboutToShow) sets text, enabled state, tool tip and status tip of both"
  - "The count is read at every scan end (when no scan started right after), after the import, migration and Commit Changes windows close, on the Commit Changes window's committed signal and after a folder switch (which forgets the old state first); never on a timer, never when the menu opens"
  - "The action bar layout spacing is SP_SM (8 px) as the contract says; the style's 6 px gap between Import Part and Rescan became 8, the two buttons never move when the new one is shown or hidden"

patterns-established:
  - "A later plan adds a Git item by adding a key and its rules to menu_states (and its busy sentence to the tuple the main window passes); the main window applies every key through _refresh_git_controls"
  - "Every slow test that opens a Git item or reads the count from a real MainWindow asks for real_git_state; every quick test that needs an enabled item sets _no_git_state_read.answer to a ready GitState"

requirements-completed: [GIT-01, GIT-02]

coverage:
  - id: D1
    description: "A part imported and closed without a commit shows as Commit Changes (2) beside Rescan on real git, a click opens the Commit Changes window, and the button goes once everything is committed and the window is closed"
    requirement: "GIT-02"
    verification:
      - kind: e2e
        ref: "tests/test_main_window_commit_button.py#test_forgotten_part_shows_and_clears"
        status: pass
      - kind: e2e
        ref: "tests/test_commit_changes_git.py (the owner's acceptance test, with real_git_state)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The count and the edges: (3), (1), no number for other files only, hidden for a clean Custom, no Git, not a repository and an unreadable answer; hidden before the first answer; the last value kept while a newer read runs or fails; an older answer dropped"
    requirement: "GIT-02"
    verification:
      - kind: unit
        ref: "tests/test_main_window_commit_button.py (count table, first answer, newer read, failed read, older answer)"
        status: pass
      - kind: unit
        ref: "tests/test_gitstate.py#test_button_text_and_visibility"
        status: pass
    human_judgment: false
  - id: D3
    description: "The count is right after everything that changes Custom: a scan end (Rescan, a library rescan, a failed scan), the import, migration and Commit Changes windows closing, a commit, a folder switch (old count forgotten at once), an edit outside the app at the next Rescan"
    requirement: "GIT-02"
    verification:
      - kind: unit
        ref: "tests/test_main_window_commit_button.py#test_every_scan_end_counts_again"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_commit_button.py#test_a_folder_switch_forgets_the_old_count_and_reads_the_new_folder"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_commit_button.py#test_an_import_window_closed_without_a_commit_leaves_the_part_counted"
        status: pass
      - kind: e2e
        ref: "tests/test_main_window_commit_button.py#test_a_change_made_outside_the_app_shows_at_the_next_rescan"
        status: pass
    human_judgment: false
  - id: D4
    description: "The item and the button are enabled and tipped from one rule list, rules 1 to 8 in order with the exact sentences, so they never disagree; a trigger while disabled gives one Commit Changes information dialog and one log line with the tip"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (30 tests, row by row)"
        status: pass
      - kind: unit
        ref: "tests/test_git_menu.py (21 tests: busy states, answers, menu, stale shortcut)"
        status: pass
    human_judgment: false
  - id: D5
    description: "The prohibitions: the count never nags (no dialog, no log line, no timer) and never contacts a remote (local Git calls only, no catalog or network import)"
    verification:
      - kind: unit
        ref: "tests/test_main_window_commit_button.py#test_the_count_never_nags"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_commit_button.py#test_no_remote_is_contacted_by_the_count"
        status: pass
    human_judgment: false
  - id: D6
    description: "The not-committed line of the import window, the User Guide sentences and the CLAUDE.md bullets name Git > Commit Changes... and the button"
    requirement: "GIT-02"
    verification:
      - kind: unit
        ref: "tests/test_import_dialog.py (D02_TEXT) and tests/test_help_dialog.py#test_the_commit_button_and_the_menu_item_are_named_where_a_part_is_left_uncommitted"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the action bar looks with the button shown, with only other files, disabled and hidden (picture, offscreen, Segoe UI 9)"
    verification: []
    human_judgment: true
    rationale: "The contract allows one look at a picture; the executor read it and the three buttons sit on one baseline with equal height and 8 px gaps, but the owner may still want to look"

duration: about 55min
completed: 2026-12-07
status: complete
commits: 3
plan_head_before: 2d9e93d578f05e412a35d3a1f3ea09d04c2d5535
plan_head_after: 8ee4058d1f782a08b1f5651288a93d7b4a2f0352
---

# Phase 22 Plan 08: The Commit Changes (n) Button and the Git Rule List Summary

**A counted Commit Changes (n) button sits right after Rescan and reminds of every part not committed, fed by one Git state read off the GUI thread (about 0.5 s, no remote, no timer), while the Git menu item and the button are enabled and tipped from one rule list (rules 1 to 8, exact tips, busy states, refused stale shortcut), and the import window's not-committed line now names Git > Commit Changes....**

## Performance

- **Duration:** about 55 min (the start time was not recorded; estimated)
- **Completed:** 2026-12-07T18:30Z
- **Tasks:** 3 (a tracer and two auto tasks)
- **Files modified:** 16 (4 created, 12 modified), 1297 insertions and 31 deletions

## Accomplishments

- `gitstate.read_git_state(repo_root, *, git=None)` finds Git, its version, whether Custom is a repository of its own, its branch, whether it has commits and the counts of `read_pending`, never raises, starts local Git calls only. Measured on the owner's fixture (new collection, two parts, five other files, Git 2.56.1 for Windows): 0.50 to 0.55 s per read.
- The button (`commitChangesButton`, plain native, as high as the green button) is inserted before the stretch: Import Part and Rescan keep their geometry whether it is shown or not (compared in a test), a count of 1234 changes nothing to its left either. It is hidden before the first answer, for no Git, for a Custom that is not a repository, for a clean Custom and for an answer that could not count; a newer read keeps the last value; a late answer of an older read is dropped (sequence number plus `cancel`).
- Refresh points: every scan end (library rescan and failed scan included, when no scan started right after), the import, migration and Commit Changes windows closing, the Commit Changes window's `committed` signal, a folder switch (`_forget_git_state` first, so the old count is gone at once). Pull (22-16), Delete Part (22-18) and Replace Part (22-20) call `_refresh_git_state()` when they end.
- `menu_states(state, *, busy=None)` gives text, enabled flag and tip: Git missing, Git older than 2.25, not a repository, the four busy sentences, nothing to commit (known), and the part-count tips (`2 parts in Custom are not committed. ...`, `1 part ... is ...`, the other-files tip, the not-known tip). `_refresh_git_controls` is the only place that applies it; the item left the saved-tip list of 22-04; opening the Git menu refreshes from the kept state and starts no process; `_open_commit_changes` asks the same function and refuses with the tip (one `Commit Changes` information dialog and one log line).
- Import window: `Not committed yet: the imported files stay as uncommitted changes in Custom. Use Git > Commit Changes... to commit them.` (once, not when committed, not when nothing is left). User Guide: one paragraph in Selecting Libraries, one list item in the Commit section of Importing Parts, one sentence on the migration page. CLAUDE.md: the Action bar bullet describes the button; the Commit Changes bullet carries the rule list.

## Task Commits

1. **Task 1 (tracer): the button counts from a Git state read off the GUI thread, opens the window, goes once committed** - `d4d28c7` (feat)
2. **Task 2: one rule list decides the Git menu item and the button** - `05cec93` (feat)
3. **Task 3: the not-committed line, the guide and CLAUDE.md** - `8ee4058` (feat)

The tracer gate (auto mode, automated-only verify) was re-run end to end after Task 1: `test_main_window_commit_button.py`, `test_commit_changes_git.py`, `test_commit_changes_dialog.py` with `--full` (95 passed) and `test_layering.py`, `test_main_window.py`, `test_main_window_git_notice.py`, `test_menu_regroup.py` (153 passed). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1 verify: 25 and 95 passed (`--full`), 153 passed (`-n 0`).
- Task 2 verify: `test_gitstate.py` (30), `test_git_menu.py` (21), `test_menu_regroup.py`, `test_plain_language.py`, `test_main_window_commit_button.py` (25): 115 passed (`--full`); `test_commit_changes_git.py`, `test_commit_changes_dialog.py`, `test_main_window_commit_button.py`, `test_git_menu.py`: 116 passed (`--full`).
- Task 3 verify: `test_import_dialog.py -k "committed or result or commit"` 54 passed; `test_help_dialog.py`, `test_plain_language.py`, `test_docs_split.py`, `test_menu_regroup.py` 196 passed.
- Final slow run with `--full`: `test_commit_changes_git`, `test_commit_changes_dialog`, `test_main_window_commit_button`, `test_git_menu`, `test_gitstate`, `test_import_dialog`, `test_layering`, `test_menu_regroup`: 489 passed.
- Quick gate (`pytest -x -q`): 7267 passed, 4 skipped (three symlink privilege skips, one real-KiCad-config skip; budget 10), 43 corpus deselected, 138 s.
- Pre-publish scan on the files of each commit: clean.

## Picture

`shots22/action_bar.png` in the session scratchpad (offscreen, fonts Segoe UI and Consolas added from the Windows font folder, application font Segoe UI 9, shown at 2x, never committed): four rows of the action bar for 2 parts waiting, other files only (`Commit Changes`), the button disabled while the import window is open (greyed text) and hidden for a clean Custom. Read with the Read tool: the three buttons share one top and height (34 px), the gaps are 8 px, Import Part and Rescan are identical in all four rows, the disabled text is greyed, nothing is clipped. The plain offscreen platform has no fonts (tofu boxes) until the fonts are added with `QFontDatabase.addApplicationFont` before the window is built.

## Signatures for later plans

```python
# kicad_lib_manager/gitstate.py (Qt-free; imports collection, gitops, importer.pending, models, counts)
@dataclass(frozen=True)
class GitState: git_found: bool; version: tuple[int, ...] | None; is_repository: bool; branch: str | None
                no_commits: bool; parts: int | None; other_files: int | None   # counts; None when the read could not count
read_git_state(repo_root, *, git=None) -> GitState          # never raises; about 10 Git processes, 0.5 s: never on the GUI thread
@dataclass(frozen=True)
class ItemState: text: str; enabled: bool; tip: str
menu_states(state: GitState | None, *, busy: str | None = None) -> dict[str, ItemState]   # key "commit_changes" (COMMIT_CHANGES)
commit_changes_state(state, busy=None) -> ItemState
commit_button_shown(state) -> bool; commit_button_text(state) -> str
BUSY_SCAN / BUSY_IMPORT / BUSY_MIGRATION / BUSY_CATALOG   # the four sentences of rules 4 to 7
GIT_MISSING_TIP, TOO_OLD_TIP, NOT_A_REPOSITORY_TIP, NOTHING_TO_COMMIT_TIP, PARTS_TIP, OTHER_FILES_TIP, NOT_KNOWN_TIP
LOCAL_MIN_GIT = (2, 25); NET_MIN_GIT = (2, 32)  # a test compares the second with catalog.gitnet.MIN_NET_GIT; version_text(version)

# main_window.py (CRLF)
_git_state, _git_state_task, _git_state_seq
_refresh_git_state()      # off the GUI thread; last value kept; older answer dropped
_on_git_state(seq, state), _on_git_state_failed(seq), _forget_git_state(), _stop_git_state()
_git_busy_reason() -> str | None      # scan, import window (or a pending install), migration window (or a pending migration), catalog
_refresh_git_controls()               # the only place that sets the item and the button
_commit_changes_btn                   # object name commitChangesButton

# tests/conftest.py
_no_git_state_read (autouse; .answer: GitState, .real, .calls) and the fixture real_git_state (puts the real function back)
```

**How a later plan adds a Git item (22-10 to 22-18):** add its key and its rule branches to `menu_states` (rules 1 to 3 through `_first_failing(state, needed)`, with 2.32 for the network items; the busy sentence for items that write in Custom), add the `QAction` text, tips and enabled flag to `_refresh_git_controls` from `menu_states(...)[key]`, and call `_refresh_git_state()` when the step ends. Check Remote, Push, Pull and Remote... hold the remote knowledge in their own state, not in GitState.

## Rules for every later plan of this phase

- **A plan that edits main_window.py, gitstate.py or the commit path runs `tests/test_commit_changes_git.py` and `tests/test_main_window_commit_button.py` with `--full`** (the owner's acceptance test needs real Git; the quick gate skips it).
- A test that opens a Git item or reads the count from a real MainWindow asks for `real_git_state` and waits for `window._git_state is not None`; the default answer of the guard is "nothing found", which disables the item with rule 1 (this was the cause of the `make_window` change in `test_commit_changes_git.py` and of the ready state in `test_menu_regroup.py`). In plans 22-12, 22-18 and 22-19: ask for it too.
- A quick test that needs the item enabled sets `_no_git_state_read.answer = GitState(True, (2, 49, 0), True, "main", False, 1, 0)` before building the window.
- The item refuses on a count that is known to be zero (rule 8) until the next refresh point; a change made outside the app is seen at the next scan end (Rescan), as the contract says; nothing refreshes by itself.

## Decisions Made

See key-decisions. The count is the number of parts only (`PendingChanges.count`); the button's tip counts parts too, and only an other-files count of zero together with zero parts reads as nothing to commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A pinned layout test counted three items in the action bar**
- **Found during:** the quick gate after Task 2 and the spacing change of Task 3 (`tests/test_main_window_import.py::test_rescan_follows_the_import_button`)
- **Issue:** the test pins "the layout order is the green button, Rescan and the stretch" (3 items); the plan adds the button to that bar, so the pinned text changes with the plan.
- **Fix:** the test now expects four items (the hidden Commit Changes (n) button before the stretch) and checks that the button is hidden there.
- **Files modified:** tests/test_main_window_import.py
- **Commit:** `8ee4058`

### Plan-versus-code notes (behaviour as planned)

- `gitstate.py` and the four new test files are LF (the orchestrator's instruction), the plan said CRLF for gitstate.py; every existing CRLF file was edited with the Edit tool, except one multi-edit of `main_window.py` (Task 2) done with a Python script that replaced exact text with `\r\n` line ends; the CRLF and LF counts of the file were equal before and after (4787 and 4787).
- Files outside the plan's list were edited: `tests/test_main_window_import.py` (the pinned layout, above) and, for Task 3 only, nothing more. `kicad_lib_manager/widgets/import_dialog.py`, `help_dialog.py`, `CLAUDE.md`, `tests/test_import_dialog.py` and `tests/test_help_dialog.py` are in the plan's list.
- Spacing: the plan's section 2 says the button sits 8 px from Rescan; the bar's layout used the style's 6 px, so the layout spacing is now `SP_SM` (8 px) for the whole row (Rescan moved 2 px to the right, geometry tests pass).
- Rule 2 shows the button disabled (see key-decisions); the contract names no behaviour for it.
- `menu_states` has one more helper family than the plan names (`commit_changes_state`, `commit_button_shown`, `commit_button_text`, `version_text`) and `GitState.other_files` is a count, not a flag.
- Task 1 mirrored the item's enabled state and tips on the button (a few lines) until Task 2 replaced them with `_refresh_git_controls`; the commits show that order.
- `_refresh_git_state` is also called from the Commit Changes window's `committed` signal (not only when it closes), so the number is right behind the modal window too.
- The guard `_no_git_state_read` also keeps `.calls` (the folders asked), which the refresh-point tests count.
- A hand-tool slip: the first screenshot used no real fonts (tofu boxes in the offscreen platform); the picture was redone after adding the Segoe UI and Consolas font files with `addApplicationFont`.

**Total deviations:** 1 auto-fixed (Rule 1, a pinned test changed by the plan) plus the notes above. **Impact:** none on the planned behaviour.

## Issues Encountered

None beyond the pinned layout test and the screenshot fonts above.

## Known Stubs

None.

## Threat Flags

None. No network and no new write path: the read starts local Git calls only (`status`, `rev-parse`, `symbolic-ref`, `--version`, `cat-file`) with `GIT_OPTIONAL_LOCKS=0`, `gitstate` imports no catalog or network module (a test reads its imports and the calls its read makes), the read runs on a daemon thread with gitops' 30 s timeout per call and is cancelled at close (T-22-17), one rule list is asked again when the window opens (T-22-18).

## Self-Check: PASSED

- Created files exist: kicad_lib_manager/gitstate.py, tests/test_gitstate.py, tests/test_git_menu.py, tests/test_main_window_commit_button.py.
- Commits `d4d28c7`, `05cec93` and `8ee4058` are on `main` and ancestors of HEAD; `git rev-list --count 2d9e93d..HEAD` was 3 before the docs commit.
- Acceptance: `grep -c "commitChangesButton" kicad_lib_manager/main_window.py` 1; `def read_git_state` in gitstate.py 1; `def real_git_state` in tests/conftest.py 1 and `real_git_state` in tests/test_commit_changes_git.py 2; `def menu_states` 1; `def _refresh_git_controls` 1; `commit manually` in import_dialog.py 0; `Commit Changes (n)` in CLAUDE.md 2; all automated commands and the quick run pass.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*

## Follow-up: the count is read again when the user comes back to the app (coordinator request, after the plan)

**Why:** with a count known to be zero the item says `Nothing to commit: every file in Custom is already committed.`, which is false after an edit of Custom in KiCad until a Rescan. Correcting a part in KiCad and committing it here is the core case of the phase (D-03).

**What changed** (commit `fix(22-08): read the Git state again when the app is active again`):

- `MainWindow._on_application_state_changed` is connected to `QGuiApplication.applicationStateChanged` at the end of `__init__` and disconnected in `_stop_git_state` (closeEvent). Any state other than active sets `_app_was_left`; `ApplicationActive` triggers only when the app was left before, so moving between the app's own windows and dialogs (the application's state does not change) reads nothing, and neither does a second activation without a leave.
- `_refresh_git_state_on_return`: nothing before the first read was asked for (`_git_state_asked`), nothing while `_git_busy_reason()` is set (scan, import window or pending install, migration window or pending migration, catalog) or the Commit Changes window is open (their end refreshes anyway). A running read gets `_git_state_again = True`: one more read after it (`_read_again_if_asked`, also after a failed read, and only if still not blocked), not a queue. Any other `_refresh_git_state()` clears the wish. The read is the same `_refresh_git_state` (worker, sequence number, last value kept, no flicker); it touches neither the saved scan nor the trees (a test spies `_start_scan` and `_populate_tree` and compares `_scan_result`). No timer.
- Optional locks: `gitops._env` already sets `GIT_OPTIONAL_LOCKS=0` for every call (after stripping every other `GIT_*` variable of the user's environment), so `read_git_state` and `read_pending` take no optional lock and nothing in gitops needed changing. `test_the_read_takes_no_optional_lock` pins it on every call of the read, with a hostile `GIT_OPTIONAL_LOCKS=1` and `GIT_INDEX_FILE` in the environment (this test passes on the code before the fix, as the property already held; the others of the follow-up fail without it).
- Docs: UI-SPEC section 2 (the refresh points, marked as added after plan 22-08), the CLAUDE.md Action bar bullet and the Selecting Libraries sentence of the User Guide.

**Tests:** `tests/test_main_window_commit_button.py` +16 (41 in all): an edit between leaving and returning turns the item on and shows the button without a Rescan (quick with the guard's `.calls`, and one slow on real git: commit everything, leave, write a part, return, `Commit Changes (1)` within the 3 s wait with no scan started); the last value stays while the return read runs; an activation without leaving and a move between own windows read nothing; four quick returns make exactly two reads; nothing in each of seven busy states and nothing waits for later; nothing before the first read was asked for; a failed read keeps the value and a waiting one still runs; no timer; a closed window no longer listens. `tests/test_gitstate.py` +1. `tests/test_help_dialog.py` pins the new guide words. Touched and related modules with `--full`: 359 passed (commit_changes_git, commit_changes_dialog, commit_button, git_menu, gitstate, help_dialog, docs_split, menu_regroup, plain_language). Quick gate: 7283 passed, 4 skipped, 152 s. Pre-publish scan clean.

**Note on method:** one multi-edit of `main_window.py` (CRLF) was again done with a Python script that replaced exact text with `\r\n` line ends (counts equal before and after, 4843 and 4843); the other edits used the Edit tool.

**What later plans must know:**
- Every end of a Git step in Custom that happens while the app is active (Pull, Delete Part, Replace Part) still calls `_refresh_git_state()` itself; the return trigger only covers edits made in other programs.
- A test that emits `applicationStateChanged` uses `Qt.ApplicationState.ApplicationInactive` then `ApplicationActive` on `QGuiApplication.instance()`; an Active alone does nothing. Windows built in tests listen until closed, so a test that leaves and returns reads once per open window; build one window per test.
- A plan that adds a state in which the app must not read (a new window that writes in Custom) adds it to `_git_busy_reason` (rules 4 to 7), which this trigger and the menu share.
