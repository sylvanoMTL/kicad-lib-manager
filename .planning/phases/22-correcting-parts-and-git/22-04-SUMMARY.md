---
phase: 22-correcting-parts-and-git
plan: 04
subsystem: ui
tags: [git, commit, pyside6, commit-changes, part-tree, menu, user-guide, pytest]

requires:
  - phase: 22-02
    provides: importer/pending.py (read_pending, pending_commit_plan, pending_message, ties) and tests/gitfixtures.make_new_collection
  - phase: 22-01
    provides: gittexts (plain Git sentences), counts (plural, names), the plain-language scan
  - phase: 06-commit-step
    provides: CommitPlan, probe_commit, run_commit and the atomic gate the window reuses unchanged
provides:
  - Git menu (menuGit) with Commit Changes... (Ctrl+Shift+C) and the module seam COMMIT_CHANGES_CORE
  - widgets/commit_changes_dialog.py, the Commit Changes window and its CommitChangesCore seam
  - widgets/commit_host.py, CommitStepHost, the one commit-step glue shared by the migration window and the new window
  - CommitPanel.take_section / set_message_text / show_idle / keep_outcome and the typed-message flag
  - User Guide page git (The Git menu, Committing your changes) and the CLAUDE.md lines
affects: [22-05, 22-06, 22-08, 22-10, 22-18, commit-changes-window, git-menu]

actuals:
  tokens: 41000
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 4c60bf0..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A host takes named groups of the panel's own widgets (take_section) and the panel keeps driving them; the panel without a host looks as before"
    - "One CommitStepHost drives any CommitPanel through hooks (log, run_content, open_check, notify, probe_applied, commit_done, recheck); notify=None makes the window's own strip the one surface"
    - "A tick change rebuilds plan, message and summary, then replace_plan re-probes (older probes dropped by generation); only a fresh probe can enable Commit"

key-files:
  created:
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/commit_host.py
    - tests/test_commit_changes_git.py
    - tests/test_commit_changes_dialog.py
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_commit_panel.py
    - tests/test_menu_regroup.py
    - tests/test_help_dialog.py
    - tests/test_plain_language.py
    - tests/test_catalog_layering.py

key-decisions:
  - "take_section moves the panel's existing widgets and rows out of its flat column into one container per call (header, strip, gate, files, message, parent, step, outcome), instead of rebuilding the panel from section widgets: the import's and the migration's Commit step keep exactly their old layout"
  - "The step and outcome groups sit above the splitter, under the strip, so the outcome of a commit stays on show over the empty page; the right column holds message, parent option and gate lines"
  - "After a commit that made a commit the outcome stays through the next probes until the next Commit click (CommitPanel keep_outcome), and the message is regenerated for the next plan even if the user typed in the old one"
  - "Ticks are locked only in committing, unavailable and refused states; a tick change in ready or gated re-probes without locking"
  - "Enter outside the tree is the default button, Close, so it closes the window and commits nothing; the tree swallows Enter itself"

patterns-established:
  - "CommitChangesCore is a frozen dataclass of callables (read_pending, pending_commit_plan, pending_message, probe_commit, run_commit, switch_to_main); the host gets dataclasses.replace(core, run_commit=wrapper) so the window can add the outcome's `Committed: ...` info line"
  - "Tests that drive the real window on real git use tests/test_commit_changes_git.py::make_window (MainWindow on make_new_collection, scan and KiCad detection faked), about 10 s for both tests"

requirements-completed: [GIT-01]

coverage:
  - id: D1
    description: "The owner's acceptance case through the real main window on real git: Git > Commit Changes... lists LM324N and MCP1703T-1202E_CB ticked (not LM358N_NOPB), and Commit makes one commit holding exactly their six files with the subject Add LM324N, MCP1703T-1202E_CB; the window then lists only Other files"
    requirement: "GIT-01"
    verification:
      - kind: e2e
        ref: "tests/test_commit_changes_git.py#test_forgotten_parts_are_committed_from_the_git_menu"
        status: pass
    human_judgment: false
  - id: D2
    description: "Nothing is committed without a click on Commit: no key commits, Close is the only default button, Esc, Close and the close box do nothing while a commit runs and the ticks are locked then"
    requirement: "GIT-01"
    verification:
      - kind: e2e
        ref: "tests/test_commit_changes_git.py#test_the_window_commits_nothing_by_itself"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_no_key_commits"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_nothing_closes_the_window_while_a_commit_runs"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_exactly_one_accent_button_and_it_is_commit"
        status: pass
    human_judgment: false
  - id: D3
    description: "The part tree (one row per part with library and status, ticks, Other files group, ties), the message built from the ticks, the summary line, the empty page, the unreadable and refused states and the first focus"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py (25 tests)"
        status: pass
    human_judgment: false
  - id: D4
    description: "The Git menu, Ctrl+Shift+C, the busy rules, the layout/mnemonic/shortcut pins and the CLAUDE.md menu and shortcut blocks"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_menu_regroup.py"
        status: pass
    human_judgment: false
  - id: D5
    description: "The migration window's Commit step works unchanged on the moved CommitStepHost; the panel's take_section, typed-message and kept-outcome API"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_migration_dialog_run.py tests/test_commit_gate_panel.py --full"
        status: pass
      - kind: unit
        ref: "tests/test_commit_panel.py#test_take_section_hands_a_group_to_a_host_and_the_panel_keeps_driving_it"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the open Git menu and the Commit Changes window look (failing part, empty page, long names) to the owner's eye"
    verification: []
    human_judgment: true
    rationale: "The contract allows one look at a picture of the open Git menu and of the window with a failing part; the failing-part rows and reason rows arrive in plan 22-06, so the look is judged after it"

duration: 27min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 4c60bf0ad516a2331add323445a3b3fadf3b95b9
plan_head_after: 435ab798aa5b86949dea240a51b38047bb4ad85b
---

# Phase 22 Plan 04: The Commit Changes Window Summary

**Git > Commit Changes... (Ctrl+Shift+C) lists the parts not committed in Custom with their files, ticks and an Other files group, builds the commit message from the ticks and commits exactly the ticked parts through the existing probe, gate and commit; the owner's forgotten LM324N and MCP1703T-1202E_CB commit end to end on real git through the real main window.**

## Performance

- **Duration:** about 27 min
- **Started:** 2026-12-07T15:26Z
- **Completed:** 2026-12-07T15:53Z
- **Tasks:** 2
- **Files modified:** 14 (4 created, 10 modified), 2082 insertions and 230 deletions

## Accomplishments

- `CommitChangesDialog`: window-modal, 900 x 640 (minimum 760 x 520), opens at once, reads Custom through `read_pending` on a worker, fills a three-column tree (Part, Library, Status) with every row ticked, ties enforced, an `Other files` group, file rows in Consolas, a right column with the message, parent option and gate lines, a summary line and Commit / Close in the bottom bar. A tick change rebuilds plan, message and summary and re-probes; the old probe is dropped.
- `CommitStepHost` moved out of the migration window (the class is gone from `migration_dialog.py`, which now passes hooks) and gained `replace_plan`, `probe_applied` / `commit_done` and a `recheck` hook.
- `CommitPanel` gained `take_section`, `set_message_text`, `message_typed` / `message_edited`, `show_idle`, `tab_widgets`, `set_title` and `begin_reprobe(keep_outcome=True)`; the import's and the migration's Commit step are unchanged (their tests pass).
- The Git menu sits between Libraries and KiCad (`menuGit`, minimum width 320) with `_act_commit_changes`; busy rules (scan, import window, migration window, catalog) refuse like Import Part with the UI-SPEC sentences, and the item joins the scan-disabled and catalog-gated lists. `closeEvent` is refused while the window commits.
- User Guide page `git` (The Git menu, Committing your changes) right after the catalog; the shortcuts page names six menus and the Ctrl+Shift+C row; the CLAUDE.md Menu Bar, Menu Shortcuts, GUI Behavior, Dialogs and New collection lines.

## Task Commits

1. **Task 1 (tracer): Git > Commit Changes... lists the two forgotten parts and commits them** - `39311e0` (feat)
2. **Task 2: the frame rules, their tests and the User Guide page Git** - `435ab79` (feat)

The tracer gate (auto, end-of-phase mode, automated-only verify) was re-run after Task 1: `test_commit_changes_git.py`, `test_migration_dialog_run.py` and `test_commit_gate_panel.py` with `--full` (21 passed) and `test_commit_panel.py`, `test_menu_regroup.py`, `test_dialog_geometry.py`, `test_catalog_layering.py`, `test_plain_language.py` (229 passed). Tracer verified end-to-end, then Task 2 began.

## Tests Run

- Task 1 verify: 21 passed (`--full`, xdist) and 229 passed (`-n 0`).
- Task 2 verify: `test_commit_changes_dialog.py`, `test_help_dialog.py`, `test_plain_language.py`, `test_menu_regroup.py`, `test_docs_split.py`: 216 passed.
- Quick gate (`pytest -x -q`): 6956 passed, 4 skipped (three symlink privilege skips and one real-KiCad-config skip), 43 corpus deselected.
- `tests/test_commit_changes_git.py` (2 tests, slow, real git): about 10 s.
- Pre-publish scan on the files of each commit: clean.

## Signatures for plans 22-06, 22-08, 22-10 and 22-18

```python
# widgets/commit_host.py
class CommitStepHost:
    def __init__(self, panel, core, kicad_fp_dir, spawn, *, log, run_content, open_check,
                 notify=None, probe_applied=None, commit_done=None, recheck=None)
    # log(issues: list), run_content(build), open_check(rel_path, name), notify(title, lines, level) | None,
    # probe_applied(probe), commit_done(outcome) after panel.show_outcome, recheck() replaces Check again
    def start(self, plan)                                   # show_plan + probe
    def replace_plan(self, plan | None, *, keep_outcome=False) -> bool   # re-probe, message and parent choice stay; False while committing; None = idle
    def shutdown(self); def is_committing(self) -> bool; plan / probe properties

# widgets/commit_panel.py (CommitPanel)
take_section(name) -> QWidget   # header, strip, gate, files, message, parent, step, outcome; once per name (KeyError after)
set_message_text(text, *, reset_typed=False); message_typed() -> bool; message_edited = Signal()
show_idle(*, keep_outcome=False)  # state "idle": no refusal, Commit off
begin_reprobe(cplan=None, *, keep_outcome=False); tab_widgets() -> [message, parent_check, open_check, check_again]; set_title(text)

# widgets/commit_changes_dialog.py
@dataclass(frozen=True)
class CommitChangesCore: read_pending, pending_commit_plan, pending_message, probe_commit, run_commit, switch_to_main
class CommitChangesDialog(QDialog):
    def __init__(self, root, kicad_fp_dir, *, core=None, show_guide=None, atomic_backup_root=None, parent=None)
    signals: issues_logged(list), committed(object), atomic_fixes_applied(list)
    is_committing(), is_busy(), ticked_parts()
    # internals the tests use: _tree, _items {PartKey: item}, _ticks, _other, _other_item, _panel, _host, _summary,
    # _commit_button, _close_button, _select_all, _deselect_all, _tie_label, _stack (0 tree, 1 empty page), _right_scroll,
    # _ticks_changed(), _fill_tree(), _apply_changes(changes), _load(), _on_check_again()
```

Main window: `COMMIT_CHANGES_CORE` seam, `_git_menu`, `_act_commit_changes`, `_commit_changes_refusal()`, `_open_commit_changes()`, `_commit_changes_dialog`, `_close_after_commit_changes`.

## Decisions Made

See key-decisions. The window carries all of the frame rules of Task 2 (focus, keys, Help, empty page) already in Task 1, because they are part of the dialog skeleton; Task 2 is their tests, the guide page and the plain-language scan of that page.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] setFlags on a tree item emits itemChanged and recursed without end**
- **Found during:** Task 1 (first run of the tracer test; the run hung until the 300 s timeout)
- **Issue:** `_apply_item_locks` (called from `_set_locked`, called from `_ticks_changed`) changed item flags, Qt emitted `itemChanged`, and `_on_item_changed` called `_ticks_changed` again.
- **Fix:** `_apply_item_locks` sets the `_updating` guard around its flag changes.
- **Files modified:** kicad_lib_manager/widgets/commit_changes_dialog.py
- **Verification:** tracer test passes; `test_a_refused_probe_locks_the_ticks_and_a_gated_one_does_not`
- **Committed in:** `39311e0`

### Plan-versus-code notes (behaviour as planned)

- New files `commit_host.py`, `commit_changes_dialog.py` and the tests are LF (the orchestrator's instruction), the plan said CRLF; every edited CRLF file was edited with the Edit tool only and stays CRLF.
- The plan's "named section widgets stacked in the present order" became `take_section` moving the existing widgets out of the flat column on demand (decision 1): same behaviour for a host that takes nothing, no layout change for the import and the migration.
- `CommitStepHost` has three optional keyword hooks beyond the plan's signature (`probe_applied`, `commit_done`, `recheck`) and `replace_plan(None)` for "nothing ticked"; the dialog adds the keyword `atomic_backup_root` (the main window passes `ATOMIC_BACKUP_ROOT`, as it does for the import window).
- The host's fallback text for a switch that fails without a sentence is now `gittexts.SWITCH_FAILED` instead of the lower-case `git could not switch Custom to main` (plain words, one source); the migration and import tests do not pin the old fallback.
- The outcome's extra line `Committed: LM324N, MCP1703T-1202E_CB (6 files).` is added by the window in a wrapper around `run_commit` (`_run_commit_noted`), after the success line; the log gets it too.
- Panel state `idle` was added (nothing ticked); the tick lock covers committing, unavailable and refused only (the plan's table also says "locked" while probing, which would block clicks during every re-probe).
- `tests/test_menu_regroup.py`: title test renamed `test_menu_bar_reads_file_libraries_git_kicad_settings_help`; LAYOUT 29 entries; twelve shortcuts; `test_every_top_level_menu_keeps_an_enabled_item_during_a_scan` keeps its five titles without Git (plan 22-10). `tests/test_help_dialog.py`: MENU_NUMBERS, outline count, PINNED_SECTIONS (52) and PINNED_KEYS (21) moved as the plan says, plus `test_the_git_page_names_the_menu_and_the_window_in_plain_words`; `tests/test_plain_language.py`: the two new modules in SCANNED and a scan of the git guide page.

**Total deviations:** 1 auto-fixed (Rule 1) plus the notes above. **Impact:** none on the planned behaviour.

## Left for later plans (as the plan says)

- Plan 22-06: reason rows and the amber failing-part row, the live tie notes, `Write Message Again`, the other-changes line, file views (double-click on a file row; the host's `run_content` is a no-op here), `pending_diff`, the strip sentence `Untick it to commit the others...`, 200-part and long-name geometry. Today a gated probe shows the panel's own gate lines in the right column and keeps Commit off; unticking the part re-probes and enables Commit for the rest.
- Plan 22-10: the `no_identity` strip's `Git Name and Email...` button (the strip text and `Check again` already show).
- Plan 22-08: Git state cache, the `Commit Changes (n)` button, tips for rules 1 to 3 and 8 to 11, tips for the busy states (the item is disabled by `_refresh_busy_controls` but keeps its normal tip, except under the catalog's wait text).

## Issues Encountered

The first tracer run hung for 300 s on the recursion above; found from the traceback in the background output and fixed before any commit.

## Known Stubs

`CommitChangesDialog` passes `run_content=lambda build: None` to the host: a double-click on a file row opens nothing until plan 22-06 adds the waiting-file view (the files list of the hidden panel is not shown, so no control reaches it).

## Threat Flags

None. No network, no new write path: the window commits through the existing `run_commit` (exact path list, stale rule, gate), and both new modules are COMMIT_ROOTS of `tests/test_catalog_layering.py`.

## Self-Check: PASSED

- Created files exist: widgets/commit_changes_dialog.py, widgets/commit_host.py, tests/test_commit_changes_git.py, tests/test_commit_changes_dialog.py.
- Commits 39311e0 and 435ab79 are on `main` and ancestors of HEAD.
- Acceptance greps: `class _CommitStepHost` in migration_dialog.py 0; `"menuGit"` 1; `Ctrl+Shift+C` in CLAUDE.md 2; `^- \*\*Git\*\*` 1; `HELP_PAGES["git"]` 1; `commit_changes_dialog` in test_plain_language.py 1; `Commit Changes` lines in CLAUDE.md 5.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
