---
phase: 22-correcting-parts-and-git
plan: 12
subsystem: ui
tags: [git, history, pyside6, read-only, plain-text, background-read, pytest]

requires:
  - phase: 22-10
    provides: the Git Name and Email item and window (the pattern this window copies), gitstate.menu_states with its key list, the scratch Git world of the slow tests
  - phase: 22-08
    provides: gitstate.menu_states, MainWindow._refresh_git_controls, the autouse guard _no_git_state_read and the fixture real_git_state
  - phase: 22-04
    provides: the Commit Changes window whose file rows (_SpanDelegate) the path fitting of this window improves on
provides:
  - gitops.LogEntry, gitops.commit_log and gitops.commit_file_changes (both reads use subcommands that were already allowed)
  - kicad_lib_manager/widgets/history_dialog.py - HistoryCore, HistoryDialog, open_history_window, elide_path, plain_tip, one_line, time_text, short_id
  - Git > History... (MainWindow._act_history, gitstate.HISTORY, rules 1 to 3 only, no shortcut), placed between the separator and Git Name and Email...
  - the User Guide section History and its row in the Git menu table, the CLAUDE.md bullet and Menu Bar line
affects: [22-13, 22-16, 22-18, 22-19, git-menu, history]

actuals:
  tokens: 31400
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 7bf4640..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A read-only window whose two Git reads run off the GUI thread: the list once at open, the files of the selected commit after a 50 ms quiet time, a generation counter and a cancelled task drop an older answer, and the files of a commit already read are kept (64 at most)"
    - "Plain text from Git everywhere: painted or plain-text widgets only (a QTextEdit that only ever gets setPlainText, a QWidget that paints the author line, QTreeWidget items), every tooltip escaped through plain_tip, control and direction characters turned into spaces by one_line"
    - "A path fitted into a cell keeps its file name whole and gives up the folders first (elide_path); a name too long for the cell is elided itself in the middle"

key-files:
  created:
    - kicad_lib_manager/widgets/history_dialog.py
    - tests/test_history.py
    - tests/test_history_dialog.py
  modified:
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_gitops.py
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_menu_regroup.py
    - tests/test_help_dialog.py
    - tests/test_plain_language.py

key-decisions:
  - "The newest commit is selected and its files are read at once when the window opens, and a short history gets a short list pane (the contract's 900 x 560 window is kept), so the owner's question - which parts did the last commit hold - is answered by looking at the window, with no click"
  - "A file path is shown as Custom/<path from Git> in Consolas and is fitted with the file name kept whole (elide_path); the Commit Changes window's middle elision cut it to Custom/S...icad_sym, which hid exactly what the owner looks for"
  - "The author line is painted by a small widget (_MetaLine) instead of a rich-text label, so a name with markup is plain text by construction, the author is elided in the middle and the 7-character id is drawn in Consolas right behind it"
  - "Every tooltip of the window is escaped (<p>...</p> around html.escape): Qt draws a tooltip that starts with a tag as rich text, and the escaped form shows the text as typed"
  - "The files of a commit that Git could not list show one extra sentence in the files area (not in the contract) with its next step, logged once per commit; the contract's one row for an unreadable history is unchanged"
  - "Detached HEAD (no branch) reads `Custom is not on a branch` in the header, the words of the Commit step's branch line"

patterns-established:
  - "A later plan's read-only window follows HistoryCore/HistoryDialog: a Core dataclass of the Git functions with fakes in tests, open_<name>_window(root, parent, core=, show_guide=, on_log=, on_closed=), a module seam HISTORY_CORE in main_window, and no entry in _git_busy_reason"
  - "A test that holds a Git read back uses a threading.Event per commit id in the fake core (Script.gates, Script.entered of tests/test_history_dialog.py)"

requirements-completed: []
# GIT-04 is declared by 22-01, 22-10, 22-12, 22-22 and 22-23; the shared-ID gate (requirements.ready-ids) blocks it until the last of them has a SUMMARY

coverage:
  - id: D1
    description: "On the new-collection fixture, Git > History... opens with the first commit (LM358N_NOPB) selected and lists exactly its three files (symbol library, footprint, 3D model) as Added, none of LM324N's or MCP1703T-1202E_CB's own files"
    requirement: "GIT-04"
    verification:
      - kind: e2e
        ref: "tests/test_history.py#test_history_from_the_git_menu"
        status: pass
      - kind: e2e
        ref: "tests/test_history.py#test_two_commits_of_one_part_show_which_files_each_held"
        status: pass
    human_judgment: false
  - id: D2
    description: "commit_log and commit_file_changes on every commit shape: newest first, subject and whole message with several paragraphs and trailers, a merge (files it brought in, against the first parent), a name with an umlaut, a message in another encoding, a repository with no commit (empty list), 501 commits (500 and more=True), ties in the date keep Git's order, a commit of 1000 files, Added/Changed/Removed"
    requirement: "GIT-04"
    verification:
      - kind: integration
        ref: "tests/test_history.py (13 tests, real git, slow)"
        status: pass
      - kind: unit
        ref: "tests/test_gitops.py (commit_log and commit_file_changes with a fake runner: argv, limit+1, unborn, stray separator, damaged bytes, full-id check)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The window frame, list columns and fixed widths, first row selected and first focus, detail pane, Files changed (n), the 200-file cap line, the 500-commit line, the 6-row scroll, the empty state, the unreadable state (one row, one log line, no dialog), loading, an older selection's answer dropped, only Close and Help, no context menu, tab order"
    requirement: "GIT-04"
    verification:
      - kind: unit
        ref: "tests/test_history_dialog.py (33 tests, offscreen, fake core)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Backstops: a 150-character message, author or path widens nothing and causes no horizontal scroll bar (also at the minimum width); '&', '<' and a whole line of markup are shown as typed in the list, the title, the message, the author line, the paths and the tooltips; control and direction characters never show; 500 commits and a 1000-file commit open at once and show the caps"
    verification:
      - kind: unit
        ref: "tests/test_history_dialog.py#test_a_150_character_message_author_and_path_widen_nothing_and_cause_no_horizontal_scroll_bar, #test_markup_in_a_message_a_name_and_a_path_is_shown_as_typed"
        status: pass
      - kind: integration
        ref: "tests/test_history.py#test_the_window_opens_at_once_on_500_commits_and_a_1000_file_commit_and_shows_the_caps"
        status: pass
    human_judgment: false
  - id: D5
    description: "Git > History... follows rules 1 to 3 only (no busy rule, no shortcut), sits between the separator and Git Name and Email..., opens one window, logs a failed read once, never opens a dialog, closes with the main window, and counts nothing again when it closes"
    requirement: "GIT-04"
    verification:
      - kind: unit
        ref: "tests/test_gitstate.py (history rules), tests/test_git_menu.py (7 history tests), tests/test_menu_regroup.py (32-entry layout, mnemonics C H N, enabled during a scan)"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the window looks (several commits, a second commit with a two-paragraph message, no commits, long texts and markup, unreadable, 500 commits and a 1000-file commit), offscreen with Segoe UI 9, and whether a KiCad user who does not know Git understands every word"
    verification: []
    human_judgment: true
    rationale: "The executor read the picture twice (the first one led to the painted author line and the adaptive list pane); the owner may still want to look at the window once, and the words Commit, branch and Files changed are the ones the contract allows"

duration: about 85min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 7bf4640b31fa7c561a9baae845420ebc786bd611
plan_head_after: 420c8d4d54a027ab14bc5244a17deed0fd24b75e
---

# Phase 22 Plan 12: History Summary

**Git > History... lists the newest 500 commits of Custom (newest first, as Git lists them) and shows, for the selected one, its whole message and every file it added, changed or removed with the file name kept readable; the newest commit is selected at once, so the owner sees at a glance that LM358N_NOPB's commit held only LM358N_NOPB's three files. Read-only, all Git reads off the GUI thread, everything from Git shown as plain text.**

## Performance

- **Duration:** about 85 min (start 2026-12-07T20:22Z, last code commit 20:44Z plus the picture and the summary)
- **Tasks:** 2 (a tracer and an auto task), plus a one-line fix found by the quick gate (in the second commit)
- **Files modified:** 14 (3 created, 11 modified), 2026 insertions and 10 deletions (.planning excluded)

## Accomplishments

- **The two reads.** `gitops.commit_log(ctx, repo, limit=500)` asks for one more than the limit, reads NUL-separated records with unit separators, asks Git to re-encode to UTF-8 (`--encoding=UTF-8`), decodes with replacement characters and returns `(entries, more)`; a branch with no commit yet is `([], False)` (found with `head_commit` then `current_branch`), a failure is an `Issue`. `gitops.commit_file_changes(ctx, repo, sha)` returns `(Added | Changed | Removed, path)` for a full commit id against the first parent, no renames; any other text than a full id returns None before a process starts.
- **The window.** `HistoryDialog` (window-modal, 900 x 560, minimum 720 x 440): header (Heading, `Commits on branch main`, Help), the list (Date 140, Message stretch and elided in the middle, Commit 80 in Consolas), a splitter with the detail pane (title, a painted author line, the whole message, `Files changed (n)`, the file rows), `Showing the newest 500 commits.`, and Close as the only default button. Loading (`Reading the history of Custom...`), empty (`No commits yet.` and its next step), unreadable (one `✖` row, one log line, no dialog) are pages of one stack.
- **Readable files.** A path is `Custom/...` in Consolas and is fitted by `elide_path`: the file name stays whole and the folders give way first, so `Custom/Footprints/.../LM358N_NOPB.kicad_mod` and not `Custom/S...icad_sym`; the whole path is the tooltip. A short history gets a short list pane so the files below it are in view without scrolling.
- **Plain text.** The title and the message are a `QTextEdit` that only gets `setPlainText` (wraps anywhere, so a long unbroken word is neither cut nor widens the window); the author line is painted; list and file rows are plain items; every tooltip is `plain_tip` (escaped); control and direction characters become spaces (`one_line`). A test feeds a line of markup everywhere and compares what each widget holds.
- **Caps and speed.** 500 commits; a commit of more than 200 files shows 200 and `and {k} more`; more than 6 file rows scroll inside the list; a held arrow key reads only where it stops (50 ms quiet time); the files of a commit already read are shown again without Git; an answer for an older selection is dropped; closing cancels both reads.
- **The menu.** `Git > History...` (`&History...`, no shortcut) follows rules 1 to 3 only through `gitstate.menu_states` (key `history`), applied in `_refresh_git_controls`; one window at a time; closing the main window closes it; closing it counts nothing again (it reads only).
- **Docs.** User Guide section `History` between `Committing your changes` and `Git name and email` and a row in the Git menu table; CLAUDE.md Menu Bar line and a **History...** bullet; `widgets/history_dialog.py` joins the plain-language scan.

## Task Commits

1. **Task 1 (tracer): the two reads, the window, the menu item, the owner's case on real git** - `34ead29` (feat)
2. **Task 2: the window in every state, readable files, painted author line, User Guide, CLAUDE.md, plain-language scan** - `420c8d4` (feat)

The tracer gate (auto mode, automated-only verify) was re-run after Task 1: `test_history.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full` (59 passed) and the second command (208 passed, 5 deselected). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1 verify: `test_history.py`, `test_commit_changes_git.py`, `test_main_window_commit_button.py` with `--full`: 59 passed; `test_gitops.py`, `test_gitstate.py`, `test_menu_regroup.py`, `test_layering.py`, `test_git_menu.py` with `-n 0`: 208 passed, 5 deselected (the slow ones). `test_history.py` alone with `--full`: 13 passed.
- Task 2 verify: `test_history_dialog.py`, `test_git_menu.py`, `test_help_dialog.py`, `test_plain_language.py`, `test_menu_regroup.py` with `-n 0`: 244 passed. After it, the slow set with `--full` (`test_history`, `test_commit_changes_git`, `test_main_window_commit_button`, `test_history_dialog`, `test_git_menu`): 134 passed.
- `test_markers.py`, `test_plain_language.py`: 31 passed. `test_custom_literals.py` and `test_history_dialog.py` after the fix: 164 passed.
- Quick gate (`pytest -x -q`): the first run stopped at `test_custom_literals.py::test_no_custom_literal[widgets/history_dialog.py]` (7041 passed before it; the literal `"Custom/"`, fixed in the second commit by `OWN_DIR + "/"`); the second run: **7623 passed, 4 skipped** (three symlink privilege skips, one real-KiCad-config skip; budget 10), 43 corpus deselected, 129 s.
- Pre-publish scan on the files of each commit: clean.

## Picture

`shots22/history.png` in the session scratchpad (offscreen, Segoe UI, Segoe UI Symbol, Consolas files added with `addApplicationFont`, application font Segoe UI 9, never committed), with `shots22/history_1.png` (the first window alone): six windows with made-up names: three commits with the newest selected; the second commit with a two-paragraph message; no commits yet; 150-character-style texts, markup in a name and 11 files; an unreadable history; 500 commits with a 1000-file commit. Read with the Read tool. What the first picture taught: the author line with the id far to the right and a stray dot looked broken (now a painted line, `date · author · id`), and the files sat half below the fold at the default size (now a short list pane for a short history). Final picture: the files of the newest commit are all in view at the opening size, the path of every file is whole, markup shows as typed, long text elides or wraps, the empty page says what to do next. The Help icon shows the offscreen platform's broken stand-in and the `✖` shows in the symbol font's colour, as in the other windows.

## Signatures for later plans

```python
# kicad_lib_manager/gitops.py (CRLF)
@dataclass(frozen=True) class LogEntry: sha, time (int seconds), author, subject, body
commit_log(ctx, repo, limit=500) -> tuple[list[LogEntry], bool] | Issue     # (entries[:limit], more); ([], False) for a branch with no commit
commit_file_changes(ctx, repo, sha) -> list[tuple[str, str]] | None          # ("Added" | "Changed" | "Removed", path from repo); None for a bad id or a failed read

# kicad_lib_manager/widgets/history_dialog.py (LF)
@dataclass(frozen=True) class HistoryCore: find_git, commit_log, commit_file_changes, current_branch   # tests replace single fields
HistoryDialog(root, *, core=None, show_guide=None, parent=None)   # signal issues_logged(list); is_busy(), shown_state() ("loading"|"list"|"empty"|"unreadable"), selected_sha()
open_history_window(root, parent, *, core=None, show_guide=None, on_log=None, on_closed=None) -> HistoryDialog
elide_path(metrics, path, width) -> str; plain_tip(text) -> str; one_line(text) -> str; time_text(seconds) -> str; short_id(sha) -> str
COMMIT_LIMIT = 500; FILE_LIMIT = 200; MAX_FILE_ROWS = 6

# gitstate.py
HISTORY = "history"; history_state(state) -> ItemState; HISTORY_ITEM_TEXT = "&History..."; HISTORY_TIP; menu_states(...) now returns three keys

# main_window.py (CRLF)
_act_history, _history_dialog, _open_history(), _on_history_closed(), module seam HISTORY_CORE
```

## Decisions Made

See key-decisions. History is not in `_git_busy_reason`: it writes nothing, so nothing it does needs a scan, import, migration or catalog to wait.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A literal `"Custom/"` in the new module**
- **Found during:** the first quick gate (`tests/test_custom_literals.py`, Phase 15's rule that the folder name lives only in collection.py)
- **Fix:** `_PATH_PREFIX = OWN_DIR + "/"`
- **Files modified:** kicad_lib_manager/widgets/history_dialog.py
- **Commit:** `420c8d4`

### Plan-versus-code and plan-versus-research notes (behaviour as planned unless said)

- **The files of a commit come from `log -m --first-parent --name-status`, not from `diff-tree`.** RESEARCH E3 and Pitfall 11 say `diff-tree -m --first-parent` lists a merge against its first parent (marked verified). With Git 2.56.1 `diff-tree` ignores `--first-parent` and lists the files against every parent (a merge of a side branch and main listed both branches' files, which my real-git test caught). `git log -n 1 -m --first-parent --name-status --no-renames -z --format= <id> --` gives the first-parent answer for a merge, a normal commit and a first commit, and `log` is already allowed. `ALLOWED_SUBCOMMANDS` is unchanged. Later plans that list a commit's files must not rely on `diff-tree --first-parent`.
- **UTF-8 is asked for with `--encoding=UTF-8` after `log`, not with `-c i18n.logOutputEncoding=UTF-8` in the argv builder.** Many tests pin `argv[6]` as the subcommand (`-c` before it would move it); the option does the same thing and keeps `run_git`'s argv shape. With damaged bytes Git itself sometimes turns them into a Latin-1 letter before we see them; the fake-runner test pins our own replacement character, the real-git test accepts either.
- **`commit_log` finds an empty history with `head_commit` then `current_branch`** (an existing branch without a commit is `([], False)`; no branch and no commit is an Issue), not with the text of Git's error.
- **`history_dialog.py` is LF** (the orchestrator's rule for new files; the plan said CRLF). Every CRLF file (`gitops.py`, `main_window.py`, `help_dialog.py`, `CLAUDE.md`, `tests/test_gitops.py`, `tests/test_help_dialog.py`) was edited with the Edit tool only; line-ending counts equal before and after (gitops 516 to 590 all CRLF, main_window 4893 to 4929, CLAUDE.md 183 to 184).
- **Task split:** the window was written whole in the first commit (as in plans 22-08 and 22-10); the second commit holds the readable-files and painted-author-line improvements found by looking at the picture, the guide, CLAUDE.md, the plain-language scan and the offscreen tests of every state.
- **Additions the plan did not name:** a loading page (`Reading the history of Custom...`) so the window opens at once; a sentence for the files of one commit that Git could not list; a branch line for a repository not on a branch; a 50 ms quiet time before the files of a selection are read; a cache of the files already read (64 commits); control and direction characters are turned into spaces; the list pane is sized to a short history. None changes a sentence of the contract.
- **Paths are shown as `Custom/...`** (the contract's example and the Commit Changes window's naming), although Git reports them from inside Custom.
- **Pinned tests changed by the plan:** `tests/test_menu_regroup.py` (32 entries, mnemonics `C H N`, SAME_OBJECTS, ENABLED_DURING_SCAN), `tests/test_gitstate.py` (the key set of `menu_states`), `tests/test_help_dialog.py` (the Git page sections and the pinned `(page, h3)` list, 53 to 54), `tests/test_plain_language.py` (SCANNED).
- **Tool slip worth knowing:** a heredoc given to the shell turned `\n` inside a Python string into a line break again (see plan 22-10's note); the damaged lines were repaired with the Edit tool before any commit.

**Total deviations:** 1 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour; two of the plan's git details differ from RESEARCH (the listing command, the UTF-8 switch).

## Issues Encountered

- `diff-tree --first-parent` does not do what RESEARCH says (above); caught by the merge test on real Git, fixed in the first commit before it was made.
- A Qt tooltip that begins with a tag is drawn as rich text. `ElidedLabel(full_tooltip=True)` and other existing tooltips set raw text, so a name like `<b>x</b>` would be drawn as markup there. This window uses `plain_tip`; the other windows were not touched (out of this plan's scope); worth a later look.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register. T-22-27: 500 commits, 200 files, both reads off the GUI thread with Git's 30 s timeout, a held key reads once, closing cancels. T-22-28: no widget of the window reads markup (a test checks every label is plain text and feeds markup through every field), tooltips are escaped, control and direction characters are turned into spaces. The commit id passed to Git is checked against a full-id pattern first, so a value from outside can never be read as an option or a path.

## Next Phase Readiness

- **Plan 22-13 (Remote...)** adds its items between the first separator and History: the layout is `Commit Changes..., ---, Check Remote, Push, Pull, Remote..., ---, History..., Git Name and Email...`, so it adds a second separator before `&History...` and the layout list of `tests/test_menu_regroup.py` and its count (32) grow. Its User Guide section stands before `History`, and `PINNED_SECTIONS` in `tests/test_help_dialog.py` (54) gains `("git", "remote-push-and-pull")` before `("git", "history")`; the History test compares positions only, so it needs no change.
- **A plan that lists a commit's files** uses `commit_file_changes` or the `log -m --first-parent` shape, never `diff-tree --first-parent`.
- **A new read-only Git window** copies `HistoryCore`, `open_history_window` and a module seam in `main_window.py`; a test that opens it from a real `MainWindow` with fakes sets `main_window.HISTORY_CORE`, one with real Git asks for `real_git_state` and is `@pytest.mark.slow`.
- `plain_tip`, `one_line` and `elide_path` in `widgets/history_dialog.py` are the helpers for plain-text tooltips, single-line display of text from Git and path fitting; later windows that show a path or a name from Git can import them.

## Self-Check: PASSED

- Created files exist: kicad_lib_manager/widgets/history_dialog.py, tests/test_history.py, tests/test_history_dialog.py.
- Commits `34ead29` and `420c8d4` are on `main` and ancestors of HEAD; `git rev-list --count 7bf4640..HEAD` was 2 before the docs commit.
- Acceptance: `grep -c "def commit_log\|def commit_file_changes" kicad_lib_manager/gitops.py` 2; `grep -c "_act_history" kicad_lib_manager/main_window.py` 9; `grep -c "Showing the newest" kicad_lib_manager/widgets/history_dialog.py` 1; `grep -c "<h3>History</h3>" kicad_lib_manager/widgets/help_dialog.py` 1; `EXPECTED_ALLOWED` in tests/test_gitops.py unchanged (no diff to that block); both automated commands of both tasks pass; the quick run is green (7623 passed, 4 skipped).

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
