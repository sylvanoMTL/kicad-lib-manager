---
phase: 22-correcting-parts-and-git
plan: 06
subsystem: ui
tags: [git, commit, pyside6, commit-changes, reason-rows, ties, delegate, pytest]

requires:
  - phase: 22-04
    provides: the Commit Changes window, CommitStepHost, CommitPanel.take_section and the seam CommitChangesCore
  - phase: 22-05
    provides: pending.reason_rows, not_checked and OTHER (the gate's sentences by row)
  - phase: 22-02
    provides: pending.py ties, tie_note, linked_toggle_note, shared_with and pending_message
provides:
  - the part tree says why a part is blocked (amber row, `Added · n rules`, one reason row per rule, `· not checked`)
  - live tie notes, `(shared with ...)` notes that stay whole, the other-changes line, the older-failures note
  - Write Message Again, the strip sentence `Untick it to commit the others, or fix it first.`
  - commit_step.pending_diff and the file views (Enter or double click on a file row)
  - ticks start the new probe after 250 ms of quiet (CommitStepHost.begin_plan / launch_probe)
  - a crashed worker is shown in the strip and the log (gittexts.STEP_CRASHED)
affects: [22-08, 22-10, 22-18, commit-changes-window, git-menu]

actuals:
  tokens: 29000
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 3617e71..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "A tick change updates summary, message, rows and strip at once and starts the probe after 250 ms of quiet; only a fresh probe can enable Commit"
    - "The tree's reason rows are the one list of the gate's sentences: CommitPanel.show_reasons_in_tree() hides its own gate lines and older-failure notes"
    - "_SpanDelegate draws child rows across the Part and Library columns; layout() is the one function that paints and that the tests measure"

key-files:
  created: []
  modified:
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/commit_host.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/pending.py
    - kicad_lib_manager/gittexts.py
    - tests/test_commit_changes_dialog.py
    - tests/test_commit_changes_git.py
    - tests/test_commit_step.py

key-decisions:
  - "The tick-to-probe path: _ticks_changed rebuilds plan, message, summary and rows at once, host.begin_plan() shows `Checking...` and drops every older probe, and a single-shot 250 ms timer calls host.launch_probe(); a load (first open, Check again, after a commit) probes at once"
  - "Reasons are filtered by the ticks as they are now: a row unticked since the last probe shows no reason and no `rules` count, and the strip is already `Checking...`; ticking it again shows its reasons only after the new probe"
  - "The strip sentence is advice only when a row can be unticked (a part row, or the Other files group when it exists); sentences that no row can carry (a library or the Symbols folder that could not be read, a failure of a part outside the commit) go into the strip on their own lines"
  - "File views read from a plan that holds every waiting file (pending_commit_plan with all parts and the group ticked), so the file of an unticked part can be viewed too"

patterns-established:
  - "Reason row text is `⚠ ` plus the gate's own sentence; its role data holds the sentence, and a file row has the CommitFile.rel in role UserRole+2 and its muted suffix in UserRole+3"
  - "A worker that crashes becomes an Issue (commit.step_crashed): a probe becomes state unavailable, a switch a failed switch, a commit a refused commit; the host has no dialog path for it"

requirements-completed: [GIT-01]

coverage:
  - id: D1
    description: "A ticked part that fails the atomic rule is amber, names its reasons in child rows and keeps Commit off; unticking it enables Commit for the rest after the new probe; the refusal goes at once (real git: a part without a description, unticked, the others commit without its files)"
    requirement: "GIT-01"
    verification:
      - kind: e2e
        ref: "tests/test_commit_changes_git.py#test_untick_the_failing_part_and_commit_the_others"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_unticking_the_failing_part_removes_the_refusal_at_once_and_the_new_probe_enables_commit"
        status: pass
    human_judgment: false
  - id: D2
    description: "No part is hidden or ticked away, and a failing part cannot be committed by any order of ticks, edits or checks"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_a_failing_part_cannot_be_committed_by_any_order_of_ticks_edits_or_checks"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_no_part_is_hidden_or_preselected_away_and_the_commit_holds_what_is_ticked"
        status: pass
    human_judgment: false
  - id: D3
    description: "Ties tick together with the live note, shared files read (shared with ...) without tying, Select All and Deselect All follow ties; message follows the ticks until typed over, Write Message Again restores it; every count in the number's form"
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py (64 tests, ties, shared files, message, summary, other-changes, older failures)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every state of the States table, the outcome strip order, one surface per failure (no dialog, same sentence in the log), a crashed worker, a stale file marked until Check again, Open Check Atomic Parts..."
    requirement: "GIT-01"
    verification:
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_state_*"
        status: pass
    human_judgment: false
  - id: D5
    description: "File views: pending_diff for a changed, added, removed, 3D model, removed model, unchanged, unknown and unreadable file; Enter and double click open it and never reach a button"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_commit_step.py#test_pending_diff_* (7 tests, slow, real git)"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_enter_and_double_click_on_a_file_row_open_the_view_and_never_a_button"
        status: pass
    human_judgment: false
  - id: D6
    description: "The two backstops: 200 parts and 1000 files open in about 0.13 s, the tree scrolls on its own, Commit stays in view; 150-character names elide, never widen the window and markup is shown as typed"
    verification:
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_200_parts_and_1000_files_open_fast_scroll_on_their_own_and_keep_commit_in_view"
        status: pass
      - kind: unit
        ref: "tests/test_commit_changes_dialog.py#test_long_names_elide_never_widen_the_window_and_markup_is_shown_as_typed"
        status: pass
    human_judgment: false
  - id: D7
    description: "How the window looks with a failing part, tied parts and Other files open (picture, offscreen, Segoe UI 9)"
    verification: []
    human_judgment: true
    rationale: "The contract allows one look at the window with a failing part; the picture was read by the executor and the owner may still want to look"

duration: 55min
completed: 2026-12-07
status: complete
commits: 2
plan_head_before: 3617e719e7de29af02eaa6a123f56932c5d7d3ec
plan_head_after: 0bf08e22946ec6615e931fd38b5a025e47a5eb9b
---

# Phase 22 Plan 06: The Commit Changes Window, Complete Summary

**The Commit Changes tree now says why a part is blocked (amber row, reason rows, `Added · 1 rule`), keeps Commit off until the failing part is unticked or fixed, shows what files two parts share, rebuilds the message from the ticks until you type over it, opens the change of any file, and shows every state, refusal and crash in the window and the log without a dialog.**

## Performance

- **Duration:** about 55 min (16:20 to 17:15 UTC)
- **Tasks:** 2 (a tracer and an auto task)
- **Files modified:** 9, 1593 insertions and 37 deletions (no file created)

## How a tick change reaches the probe

1. `_on_item_changed` (or Select All / Deselect All) sets the tick, with the tied parts, and shows the live note (`Ticking LM358N also ticked LM324N: they share a library file.`).
2. `_ticks_changed` rebuilds the plan, the message (unless typed over), the summary line and the other-changes line, and `_refresh_rows` filters the gate's sentences by the ticks as they are now (reason rows, `n rules`, `not checked`, the strip advice go at once).
3. `CommitStepHost.begin_plan(plan)` shows `Checking Custom and the parent repo...`, disables Commit and cancels every older probe (the host's generations drop a late answer); a single-shot timer of 250 ms starts `host.launch_probe()`. Three clicks in a burst make one probe.
4. The probe's answer reaches `_on_probe_applied`: the gate and the stale list are kept, the reason rows and the strip advice are written from them, and only a `ready` probe can enable Commit (the panel's own rule).
5. A load (first open, Check again, after a commit, after Check Atomic Parts fixes) probes at once (`immediate=True`).

## Accomplishments

- Part rows: `Added · 1 rule` / `n rules` / `· not checked`, amber with the warning icon, expanded; one amber reason row per sentence before the file rows (`⚠ ` + the gate's own sentence); the Other files group takes its own reasons; a stale file is marked `⚠ ... (changed since install)` until Check again.
- File rows and reason rows draw across the Part and the empty Library column (`_SpanDelegate`; the Library cell paints nothing; the Status column stays), the muted `(shared with ...)` note is always drawn whole and the path gives way.
- Strip: `⚠ Commit refused: 1 part breaks the atomic rule. Untick it to commit the others, or fix it first.` (`Untick them ...` for several); sentences no row can carry follow on their own lines.
- Write Message Again, the other-changes line, the reworded older-failures line (`Atomic_X also holds 1 part that fails the atomic rule and is not in this commit.`), the `Enter a commit message` line (moved into the panel's message section).
- `commit_step.pending_diff` and the file views (a worker builds the ContentText, a `ContentViewDialog` shows it over the window).
- `CommitStepHost`: `begin_plan` / `launch_probe`, and a crashed probe, re-read, switch or commit becomes an Issue shown in the strip and the log (`gittexts.STEP_CRASHED`).

## Task Commits

1. **Task 1 (tracer): the tree says why a part is blocked, what is shared and what the message holds** - `82276c7` (feat)
2. **Task 2: every state, the outcome strip and the two backstops** - `0bf08e2` (feat)

The tracer gate (auto mode, automated-only verify) was re-run end to end after Task 1: `test_commit_changes_dialog.py` (`-n 0`) and `test_commit_step.py` + `test_commit_changes_git.py` with `--full -k "pending or forgotten or failing or diff"` (17 passed); then `test_commit_panel`, `test_plain_language`, `test_dialog_geometry`, `test_catalog_layering`, `test_importer_layering`, `test_pending` (283 passed) and `test_commit_gate_panel`, `test_migration_dialog_run`, `test_import_dialog` with `--full` (306 passed). Tracer verified end to end, then Task 2.

## Tests Run

- Task 1 verify: `tests/test_commit_changes_dialog.py` 25 then 64 passed (`-n 0`); `tests/test_commit_step.py tests/test_commit_changes_git.py --full -k "pending or forgotten or failing or diff"` 17 then 15 passed (the second run was after the last change).
- Task 2 verify: `test_commit_changes_dialog.py test_commit_panel.py test_plain_language.py test_dialog_geometry.py` plus the layering tests and `test_pending.py`: 350 passed (`-n 0`).
- `tests/test_commit_changes_dialog.py` ends at 67 tests (42 new); `tests/test_commit_step.py` +7 (slow); `tests/test_commit_changes_git.py` +1 (slow).
- Slow and shared modules with `--full`: `test_commit_changes_git`, `test_commit_gate_panel`, `test_migration_dialog_run`, `test_pending_git`: 31 passed.
- Quick gate (`pytest -x -q`): 7049 passed, 4 skipped (three symlink privilege skips, one real-KiCad-config skip; budget 10), 43 corpus deselected.
- Pre-publish scan on the files of each commit: clean.

## Picture

`shots22/commit_failing.png` in the session scratch folder (offscreen, application font Segoe UI 9, fake core: one failing part with two rules, two tied parts, a removed part left unticked, Other files open, a typed-over message; never committed). Read after the first render and again after the delegate was rewritten. What the first look found: the shared note `(shared with LM358N)` made the elided path almost unreadable (`Custom/S...icad_sym  (shared ...)` still cut the name); the delegate now draws the path elided and the note whole after it. What remains: a shared 53-character path is shown as `Custom/Symb...l.kicad_sym  (shared with LM358N)` at the window's first size, and an unshared one as `Custom/Footprints/Atom...retty/LM324N.kicad_mod` (the last 22 characters); the contract accepts middle elision with the full path as tooltip.

## Signatures for later plans

```python
# widgets/commit_host.py (CommitStepHost)
begin_plan(plan | None, *, keep_outcome=False) -> bool   # show `Checking...`, drop older probes, start none
launch_probe()                                            # probe the plan begin_plan showed
replace_plan(plan | None, *, keep_outcome=False) -> bool  # = begin_plan + launch_probe (unchanged behaviour)
# a failed worker: probe/re-read -> state unavailable, switch -> failed switch, commit -> refused commit (all through Issue commit.step_crashed)

# widgets/commit_panel.py (CommitPanel)
show_reasons_in_tree()        # no gate lines and no older-failure notes in the panel: the host lists them
set_strip_extra(text)         # one sentence after the refusal of a gated probe; "\n..." starts further lines
take_section("message")       # now holds the message box and the `Enter a commit message` line

# importer/commit_step.py
pending_diff(cplan, rel, *, git=None) -> ContentText      # last commit against now; removed: the removed text; model: size and SHA-256

# importer/pending.py
old_failure_notes(gate) -> list[str]

# widgets/commit_changes_dialog.py
CommitChangesCore gains pending_diff; dialog internals the tests use: _items, _other_item, _write_again, _other_label,
_old_label, _tie_label, _probe_timer (250 ms), _gate, _stale, _content_views, _tree_menu(), _SpanDelegate.layout(option, index)
```

## What later plans must know

- 22-08 (action bar count, tips) and 22-10 (`Git Name and Email...` button on the `no_identity` strip): the window needs nothing more from them; `no_identity` shows the sentence and `Check again` as the contract says.
- 22-18 (texts and docs): the new window texts are in `commit_changes_dialog.py` (`UNTICK_ONE`, `UNTICK_MANY`, `OTHER_CHANGE_ONE`, `OTHER_CHANGES`, `WRITE_AGAIN_TEXT`, `WRITE_AGAIN_TIP`, `VIEW_FAILED`, `CHANGED_MARK`), `pending.old_failure_notes` and `gittexts.STEP_CRASHED`; the User Guide `git` page and CLAUDE.md `Commit Changes window` bullet (written in 22-04) still describe the window before reasons, ties notes, Write Message Again and the file view; this plan did not touch them (not in its files list).
- The migration window and the Part Deleted window use the same host: a crashed worker there is now an Issue in the log and the panel's strip (before, the host stayed `committing` for ever). Their `notify` hook still receives the commit failure as before.
- `CommitProbe.stale` marks file rows with the panel's own words `changed since install`; this window has no install, so a later text plan may want `changed since the list was read` (the contract names the old words).
- A tree rebuild (Check again, a commit) replaces every QTreeWidgetItem: tests and code must look rows up by key through `dialog._items`, never keep an item.

## Decisions Made

See key-decisions. The other-changes line counts files (every distinct file of the window that is not in the plan), because the probe's own `other_changes` counts files and cannot follow a tick at once.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] A crashed worker left the window stuck**
- **Found during:** Task 1 (the plan's "a worker that crashes is shown the same way" has no host path)
- **Issue:** `CommitStepHost` connected only `worker.result`; an exception in `run_commit`, `switch_to_main` or a probe never cleared `_git_worker`, so the window stayed `committing` and could not be closed.
- **Fix:** the host connects `worker.failed` for the probe, the re-read, the switch and the commit and turns the exception into an Issue (`gittexts.STEP_CRASHED`) that goes through the same paths as a refusal; a window with `notify=None` shows only its strip and the log.
- **Files modified:** `kicad_lib_manager/widgets/commit_host.py`, `kicad_lib_manager/gittexts.py`
- **Verification:** `test_a_worker_that_crashes_is_shown_in_the_window_and_the_log_only`, `test_a_probe_that_crashes_is_commit_unavailable_in_the_strip`
- **Commit:** `82276c7`

### Plan-versus-code notes (behaviour as planned)

- Files outside the plan's list were edited: `kicad_lib_manager/widgets/commit_host.py` (`begin_plan`, `launch_probe`, crash handling), `kicad_lib_manager/importer/pending.py` (`old_failure_notes`) and `kicad_lib_manager/gittexts.py` (`STEP_CRASHED`). The plan's file list named the dialog, the panel, `commit_step.py` and three test files.
- `commit_changes_dialog.py` and the three test files the plan marks CRLF are LF (as in 22-04); `commit_panel.py`, `commit_step.py` and `tests/test_commit_step.py` are CRLF and were edited with the Edit tool only (counts checked).
- Reason rows read `⚠ ` plus the sentence (the contract's picture and its rule that every coloured line starts with a glyph); the part row carries the warning icon in the Status column.
- `Untick them to commit the others, or fix them first.` is the several-rows form (the contract writes `Untick them ...`).
- A partial commit (an error line and no success line) gets the `Committed: ...` line after its first line instead of before it.
- `tests/test_commit_changes_dialog.py::test_parts_that_share_a_library_file_are_never_separated` was changed: after a click the tie label holds the live note (`Unticking LM324N also unticked LM358N: ...`), and the standing note is asserted before the click; this is the pinned text that the plan changes.
- The file rows' painted text is tested in pixels (the text rectangle spans at least 300 px, ends before the Status column, and a pixel comparison shows the Status cell is unchanged by the Part text), not in characters: the offscreen platform has no system fonts and draws `Consolas` with a wide stand-in (12 px for `M`). At Consolas 9pt (7 px a character) 300 px hold 42 characters, which leaves the last 20 of the name; the picture with the real fonts shows the last 22 characters of `Custom/Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod`.
- The test tool's double click needs a press first in this tree (a plain `mouseDClick` emits nothing); the test clicks once, then double-clicks.
- `Committed` as the Commit button's text when nothing is left is set on the (then hidden) button, because the contract says both `Committed` and that the right column is hidden.
- Prohibition tests (plan `prohibitions`): `test_no_part_is_hidden_or_preselected_away_and_the_commit_holds_what_is_ticked` and `test_a_failing_part_cannot_be_committed_by_any_order_of_ticks_edits_or_checks`.

**Total deviations:** 1 auto-fixed (Rule 2) plus the notes above. **Impact:** none on the planned behaviour; the host gained three methods.

## Issues Encountered

- A heredoc that wrote a Python script turned `\n` inside a string into a real newline once (in `commit_panel.py`); found at once, repaired through a byte replacement, CRLF counts verified (981 and 981).
- The font-dependent painted-text test: first written against the real file name's last 20 characters, which fails on the offscreen stand-in font; rewritten in pixels (see notes).

## Known Stubs

None.

## Threat Flags

None. No network, no new write path: the commit goes through the existing `run_commit` (exact path list, stale rule, gate, branch check), the file view only reads, every label and item is plain text and a test with `<b>` and `&` pins T-22-10; the stale mark and the unchanged `_precheck` pin T-22-11.

## Self-Check: PASSED

- Modified files exist; no file was created.
- Commits `82276c7` and `0bf08e2` are on `main` and ancestors of HEAD; `git rev-list --count 3617e71..HEAD` was 2 before the docs commit.
- Acceptance: `grep -c "def pending_diff" kicad_lib_manager/importer/commit_step.py` 1; `Write Message Again` in `commit_changes_dialog.py` 1 or more (`WRITE_AGAIN_TEXT`); `Committing cannot be stopped halfway` 1 or more; both automated verify commands pass; the quick run is green.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-07*
