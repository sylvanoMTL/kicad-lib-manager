---
phase: 22-correcting-parts-and-git
plan: 29
subsystem: windows-and-library-reads
tags: [commit-changes, main-window, qthread, scan, pull, catalog, clipboard, git-state]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "Commit Changes and its host (22-04), Delete Part (22-18), Pull (22-16, 22-28), the Git menu state (22-08), the code review 22-REVIEW-UI.md"
provides:
  - "Commit Changes: ticks locked while Git works, late reads made again, and a last look at the press (_is_on_screen)"
  - "MainWindow._reading(): the one answer to 'is the library being read'; _start_waiting_read: one read at a time"
  - "MainWindow._tick_listed: a library that was not there and that the project's lists name is ticked"
  - "scan_cache.update_source: a read of one source saves only that source's part"
  - "gitstate.keep_known and GitContext.strict: 'could not be read' is never told as 'is not there'"
  - "labels that show a text cut copy it whole; the command to finish a commit by hand has its own box"
affects: [22-23]

actuals:
  tokens: 71600
  tasks: 2
  commits: 2
plan_head_before: b176b22351f6164fe6e2fca990bf3d2d1695f7e4
plan_head_after: e439f9a6bf8424dda15fdafe56dd543119ab924a

tech-stack:
  added: []
  patterns:
    - "held workers and a seeded random order of clicks and answers: the invariant is checked, not one scenario"
    - "an answer carries its worker; it is used only while that worker is the current one, for this folder, before the close"

key-files:
  created:
    - tests/test_main_window_reads.py
    - tests/test_copied_text.py
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/scan_cache.py
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/commit_host.py
    - kicad_lib_manager/widgets/commit_panel.py
    - kicad_lib_manager/widgets/import_result.py
    - kicad_lib_manager/widgets/part_deleted_dialog.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - .planning/phases/22-correcting-parts-and-git/deferred-items.md

key-decisions:
  - "The last look at the press reads the boxes of the tree itself, not what the window noted; a difference commits nothing on that press"
  - "Two reads never overlap: the second waits and starts from the first one's result, instead of merging two results"
  - "A running Pull blocks what a running scan blocks, because it changes the files a scan reads"
  - "Outside a Pull, a Rescan ticks only a library whose row was in the lists when the ticks were read, or that was ticked and went away: an existing test pins that a Rescan ignores lists that changed since"
  - "A failed read of the Git state gives None instead of a half-filled state; only what could not be read is kept from the last answer"

patterns-established:
  - "a label that can cut its text knows its shown and whole pieces, so a copy takes the whole ones"

requirements-completed: []

coverage:
  - id: D1
    description: "A commit holds exactly the parts ticked on the screen when Commit is pressed"
    requirement: "GIT-01"
    verification:
      - kind: automated_ui
        ref: "tests/test_commit_changes_dialog.py#test_no_order_of_clicks_and_answers_commits_anything_but_the_ticks_on_the_screen"
        status: pass
      - kind: automated_ui
        ref: "tests/test_commit_changes_dialog.py#test_the_ticks_are_locked_while_custom_switches_to_main"
        status: pass
    human_judgment: false
  - id: D2
    description: "While Custom is read again or a Pull runs, what a scan blocks is blocked, and no read overwrites another"
    requirement: "GIT-03"
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window_reads.py#test_every_action_a_scan_blocks_is_refused_with_the_reason"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_reads.py#test_no_order_of_reads_loses_a_library"
        status: pass
    human_judgment: false
  - id: D3
    description: "A library that a Pull brings and the project's lists already name keeps its row"
    requirement: "GIT-03"
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window_reads.py#test_a_library_a_pull_brings_keeps_its_row_in_the_lists_of_the_project"
        status: pass
    human_judgment: false
  - id: D4
    description: "Closing the app while Custom is read again ends with exit code 0"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_reads.py#test_closing_the_app_while_custom_is_read_again_ends_cleanly"
        status: pass
    human_judgment: false
  - id: D5
    description: "The command to finish a commit by hand is copied as it must be typed"
    requirement: "GIT-01"
    verification:
      - kind: automated_ui
        ref: "tests/test_copied_text.py#test_the_command_to_finish_by_hand_is_copied_as_it_must_be_typed"
        status: pass
    human_judgment: false

duration: 85min
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 29: Review Findings in the Windows Summary

**A commit holds what is ticked on the screen at the press, the three kinds of library reads run one after the other behind one busy rule, and a library a Pull brings keeps its row in the KiCad project.**

## Performance

- **Duration:** 85 min
- **Started:** 2026-12-08T12:37:33Z
- **Completed:** 2026-12-08T14:02:00Z
- **Tasks:** 2
- **Files modified:** 20

## The findings

All ten were reproduced on a copy of the code at b176b22: the new tests failed there, or, where a test uses a new name, a short script on the old code showed the fault.

| Finding | Reproduced | What changed | Test |
|---|---|---|---|
| CR-01 | yes; the random test committed wrong files or left ticks live in all 25 seeds tried | The ticks, Select All, Deselect All and Write Message Again are locked while Git works, and come back when the switch ends, well or not. The press of Commit compares the plan and the message with the boxes of the tree; when they differ nothing is committed, the plan is built again and the window says so. Each guard alone was checked to be enough | `test_commit_changes_dialog.py`: `test_the_ticks_are_locked_while_custom_switches_to_main`, `test_the_ticks_come_back_after_a_switch_that_failed`, `test_commit_compares_the_plan_and_the_message_with_the_screen_*`, `test_no_order_of_clicks_and_answers_*` |
| WR-01 | yes: the trees kept the old folder's library under the new folder | The switch asks `_reading()` and knows Commit Changes, Part Deleted, Remote, Git Name and Email, History and the step window; an answer carries its worker and folder | `test_main_window_reads.py`: `test_the_folder_cannot_change_while_custom_is_read_again`, `test_an_answer_about_another_folder_*`, `test_an_answer_of_an_older_worker_changes_nothing`, `test_a_slow_folder_check_never_switches_*` |
| WR-02 | yes, the drop and the double click | One rule (`_read_refusal`) for every read, a delete and a running Pull, asked by all seven handlers; a drop is also refused while Commit Changes or Part Deleted is open | `test_every_action_a_scan_blocks_is_refused_with_the_reason`, `test_a_drop_never_opens_a_second_window_with_a_commit_step` |
| WR-03 | yes, both directions | The catalog waits during a Pull with the reason; the second read waits for the first | `test_the_catalog_waits_while_a_pull_runs_and_says_why`, `test_a_library_of_the_catalog_and_one_of_a_pull_are_both_there_*`, `test_no_order_of_reads_loses_a_library` |
| WR-04 | yes | `_tick_listed` after the read, also when it falls back to the full scan; one info line | `test_a_library_a_pull_brings_keeps_its_row_*` (both reads), `test_a_row_that_came_with_the_project_*` |
| WR-05 | yes, exit code 0xC0000409 for a read that asks for a full scan and for one that fails | Answers after the close are dropped; no thread, window or dialog starts any more | `test_closing_the_app_while_custom_is_read_again_ends_cleanly` (child process, real worker), `test_nothing_starts_once_the_window_has_closed` |
| WR-06 | yes: the button went away and Push said `No remote is set` | `read_git_state` gives None for a read that broke or a Git call without an answer; `keep_known` keeps the last count or remote when only that was not read | `test_gitstate.py`: `test_a_git_call_without_an_answer_never_reads_as_no` (each call in turn), `test_keep_known_*`; `test_a_failed_read_keeps_the_button_the_counts_and_the_menu` |
| WR-07 | yes, the cut text and the lost line break | The command stands alone in a read-only box that wraps and is never shortened; `WrappedLabel` treats every line by itself | `test_copied_text.py` (15 tests) |
| IN-01 | yes | Every Git item goes through `_show_git_item` with `plain_tip` | `test_a_stored_address_with_markup_is_shown_as_typed` |
| IN-02 | yes, tried here | The view opens with the sentence and the log keeps it, as in Commit Changes | `test_part_deleted_dialog.py::test_a_file_view_that_cannot_be_built_*` |

## Uses of `_worker` in main_window.py that stay

| Where | Why |
|---|---|
| `__init__` | the field |
| `_reading` | the one place that asks for it |
| `_start_scan`, `_on_library_rescan_requested` | set it for a scan and for the rescan of one library |
| `_takes_scan_answer` | compares an answer's worker with the current one |
| `_on_skip_requested` | the Skip button belongs to the scan itself; the other reads have no Skip |
| `_finish_scan` | releases the thread it waits for |
| `closeEvent` | waits for the thread; the other two kinds are waited for through `_catalog_workers` |

`_own_worker` and `_catalog_reader` are asked only by `_reading` and by the check of their own answer.

## Further cases of the same causes, closed here

- **Commit Changes:** a read of Custom (Check again) that answered during a switch or a commit replaced the tree and unlocked the ticks while Git worked.
- **Saved scan:** a read of one source saved its result under the state of the whole disk, so a change another program made in another source counted as read, and the next start showed an old scan.
- **Atomic fixes** written while a read ran were not read afterwards. The same for a new KiCad footprint folder picked while a catalog job ended.
- **Generate Tables in the migration window,** pressed while another read than the migration's own ran, said it would run later and never did, or ran on the old scan.
- **Generate Tables of the catalog window** wrote during a read or a Pull.
- **WR-04 without a Pull:** `git pull` in a terminal and a Rescan, or a library that goes away with another version of Custom and comes back.
- **Copied text:** the outcome lines, the backup folder and the project field of the migration's result were copied cut too.
- **File views** of the migration window failed in silence as well.

## Task Commits

1. **Task 1: the ticks on the screen are what is committed** - `c15d2e6` (fix)
2. **Task 2: one answer to "is the library being read"** - `e439f9a` (fix)

Each commit was made after its tests had ended green: the quick gate for the first, the full suite for the second.

## Tests

- Task 1 command, `--full`: 390 passed. With the import, migration, replace and guide modules: 1074 passed.
- Task 2 command with the new module, the guide and the language tests, `--full`: 905 passed.
- Quick gate on the final code: 8890 passed, 4 skipped.
- Full suite on the final code: 9568 passed, 5 skipped.
- The two random tests ran once with 150 seeds each: 300 passed.

## Pinned tests and sentences changed

- `test_gitstate.py::test_read_never_raises`: expected a half-filled `GitState` after an exception, which was WR-06; it is None now. No other existing test changed its expectation.
- New sentences, marked in 22-UI-SPEC.md: the list that had changed at the press of Commit, the folder that cannot change while a window is open or a step runs, the `Ticked ...` line, `Close the Part Deleted window first.`. No existing sentence changed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The further cases above**
- **Files outside the plan's list:** `gitops.py`, `scan_cache.py`, `migration_dialog.py`, `help_dialog.py`
- **Committed in:** `c15d2e6`, `e439f9a`

**2. A wider rule for WR-04 was taken back**
- A first version also kept a row that comes into the project's lists later, at every Rescan and at Generate Tables. Four existing tests pin the opposite, so it follows the plan: new lists count only after a Pull. The open case is in `deferred-items.md`.

**Total deviations:** 2. **Impact on plan:** none on scope.

## Issues Encountered

- The new random test of the reads was flaky once: it deleted a file that a scan was reading. The test waits for the file now. The full run that was going was stopped and started again.
- The full suite took 17.6 minutes.

## Known Stubs

None.

## Deferred

In `deferred-items.md`: the row above, and the other jobs of the migration window, which say nothing when they crash.

## User Setup Required

None.

## Next Phase Readiness

Ready for 22-23 again: its Task 1 (suite, scans, build) is repeated on this code, then the owner's check. No guide picture changed: the pictures show none of the changed states.

## Self-Check: PASSED

`tests/test_main_window_reads.py` and `tests/test_copied_text.py` exist; `c15d2e6` and `e439f9a` are in the history of `main`. The verify commands of both tasks ended with exit code 0.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*
