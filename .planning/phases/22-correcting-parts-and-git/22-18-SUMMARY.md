---
phase: 22-correcting-parts-and-git
plan: 18
subsystem: ui
tags: [delete-part, question, result-window, commit-step, busy-rules, pyside6, pytest]

requires:
  - phase: 22-07
    provides: importer/delete_part.py (plan_delete, apply_delete, delete_commit_plan, every sentence of UI-SPEC section 8)
  - phase: 22-08
    provides: gitstate.menu_states, _git_busy_reason, _refresh_git_state, _refresh_git_controls, the real_git_state guard
  - phase: 22-16
    provides: _rescan_own(on_done), the quiet read of Custom
  - phase: 22-04
    provides: CommitStepHost, CommitPanel
provides:
  - Libraries > Delete Part... (Delete &Part..., no shortcut) and the right-click entry of part rows of Custom
  - gitstate.delete_part_state / BUSY_DELETE and the key delete_part of menu_states (busy rules 4 to 7, then the selection; never rules 1 to 3)
  - widgets/delete_part_dialog.DeletePartDialog (the question, Keep Part as default)
  - widgets/part_deleted_dialog.PartDeletedDialog and DeleteCore (the result window with the Commit step)
  - ImportResultView.show_deleted (Files deleted, Files kept, Library list row, always-shown backup row)
  - MainWindow delete flow: planning, question, running, quiet rescan, result window; the close of the window waits
affects: [22-19, owner-hand-test]

actuals:
  tokens: 34500
  tasks: 2
  commits: 3
  # tokens: chars/4 over git diff 7c4af0e..HEAD (code and tests; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "One phase attribute (_delete_phase: planning, question, running) locks the window like a scan (_set_scan_running) and gives the busy sentence of the Git rules, so every guard of the window (scan start, import, migration, folder switch, catalog, close) reads one flag"
    - "A wrapped label that must never widen its window: Ignored horizontal policy, minimum width 0, the full text as tooltip; a line that may be long is an ElidedLabel (middle)"
    - "A widget added to an already shown window is shown by hand before its height is read (Qt shows it on the next turn)"

key-files:
  created:
    - kicad_lib_manager/widgets/delete_part_dialog.py
    - kicad_lib_manager/widgets/part_deleted_dialog.py
    - tests/deletefixtures.py
    - tests/test_delete_part_dialog.py
    - tests/test_main_window_delete.py
  modified:
    - kicad_lib_manager/gitstate.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/widgets/import_result.py
    - CLAUDE.md
    - tests/test_gitstate.py
    - tests/test_git_menu.py
    - tests/test_library_table_widget.py
    - tests/test_menu_regroup.py
    - tests/test_plain_language.py

key-decisions:
  - "Delete Part runs _set_scan_running(True) in every phase of the delete: the actions are locked as during a scan, and the busy sentence is the new gitstate.BUSY_DELETE `Wait for the delete to finish.` (checked first in _git_busy_reason, _switch_refusal and the catalog block)"
  - "The question asks plan_delete and the wrong-checkout read in one background task; the wrong-checkout sentence is read with checkout_mismatch (no log) for the question and with _check_checkout(\"install\") (logged once) for the result"
  - "The delete is one run_in_background job; the close of the main window sets _close_after_delete and waits (an open question is answered Keep Part first); a delete that ends while a close waits opens no result window"
  - "The right-click entry follows the busy rules only (the row under the cursor is the part); the menu item also needs exactly one part of Custom selected"
  - "Files deleted lists the rows of `What will be deleted` (Symbol: `{library file}: Deleted {part}`, the files `{path}: Deleted`), so n counts what went, not only whole files"
  - "PART-02 is not marked complete: plan 22-19 lists it too and finishes the window and the docs"

patterns-established:
  - "gitstate.menu_states(..., part_selected=...) gives the delete item; a later plan keeps rules 1 to 3 out of it"
  - "tests/deletefixtures.py: make_layout, write_library, write_files, plan_of (real scratch plans) and synthetic_plan (any name or count, no disk)"

requirements-completed: []  # PART-02 is shared with 22-19 and is marked complete when the last of them finishes

coverage:
  - id: D1
    description: "A right-click or Libraries > Delete Part... on a part of Custom asks with everything that goes and stays, and only a click on Delete Part deletes the right part (its library file by exact path, also in a subfolder; its own footprint and 3D model; never the same-named part elsewhere); the trees, ticks and count are right afterwards without a Loading Libraries window"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py#test_delete_without_git_removes_the_files_keeps_the_backup_and_the_commit_step_says_it_is_unavailable, #test_only_the_part_of_the_row_goes_never_one_of_the_same_name_elsewhere, #test_the_last_part_takes_the_library_with_it_and_every_surface_agrees, #test_a_shared_footprint_stays_and_the_result_says_which_parts_use_it"
        status: pass
    human_judgment: false
  - id: D2
    description: "Keep Part is the default button, has the first focus and answers Esc, Enter and the close box; Ctrl+Return, Return in the table, a double click and a closed window delete nothing; Keep Part writes nothing, makes no backup and logs nothing"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_delete_part_dialog.py (default and focus, Enter Esc close box, Ctrl+Return, double click, only a click deletes) and tests/test_main_window_delete.py#test_the_question_lists_what_goes_and_keep_part_writes_nothing_and_logs_nothing, #test_closing_the_window_with_the_question_open_answers_keep_part"
        status: pass
    human_judgment: false
  - id: D3
    description: "Parts of ThirdParty, Wurth Elektronik and KiCad add-ons, library rows, problem rows and the footprint tree never offer Delete Part"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_library_table_widget.py#test_delete_part_is_offered_on_a_part_row_of_custom_only, #test_selected_part_is_the_one_selected_part_row_of_custom, #test_an_addon_row_never_offers_delete_part"
        status: pass
    human_judgment: false
  - id: D4
    description: "A delete that runs cannot be stopped halfway and nothing else starts: the actions are locked, no scan, import or migration starts, the window's close waits and goes on when it ends; the item needs no Git in any Git state and follows rules 4 to 7"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py#test_while_the_delete_runs_nothing_else_starts_and_the_close_of_the_window_waits and tests/test_git_menu.py#test_delete_part_needs_no_git_in_any_git_state"
        status: pass
    human_judgment: false
  - id: D5
    description: "Every refusal and failure is one Delete Part dialog at its level with the same line in the log, nothing changed and no result window: part no longer in the file, base of other parts, a file that gained a user after the question, a library file changed after the question, a failed write or delete (every file back), a broken plan or delete, a stale trigger while busy"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py (the refusal, failure, crash and stale-trigger tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "On real Git: right-click LM324N, Delete Part, Delete: its three files go, the count reads Commit Changes (1), the Part Deleted window commits `Remove LM324N from Atomic_Amplifier_Operational` as one commit with one changed and two removed files, and the button is hidden after it; skipping the commit leaves the count"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py#test_tracer_right_click_lm324n_delete_part_and_commit_the_removal, #test_skipping_the_commit_leaves_the_deletion_for_commit_changes (slow, real_git_state)"
        status: pass
    human_judgment: false
  - id: D7
    description: "Long names (150 characters) and & or < in names elide in the middle, widen nothing and show as typed; the look of the question and the result window"
    verification:
      - kind: unit
        ref: "tests/test_delete_part_dialog.py#test_long_names_elide_in_the_middle_widen_nothing_and_keep_their_full_text"
        status: pass
      - kind: manual_procedural
        ref: "shots22/delete.png (offscreen, Segoe UI 9): read with the Read tool"
        status: pass
    human_judgment: true
    rationale: "How the question and the wording read on the owner's screen is for the owner; a real delete in the real collection is the owner's check"

duration: about 2h
completed: 2026-12-08
status: complete
commits: 3
plan_head_before: 7c4af0e8b78c13e28b4f8c57e008489ebb856c0f
plan_head_after: fd09ed17750ffe50173f2b8655d967e2d5878cc4
---

# Phase 22 Plan 18: Delete Part from the Tree Summary

**Right-click a part of Custom (or Libraries > Delete Part...) opens a question that lists everything that goes and everything that stays, with Keep Part as the default, first focus and answer of Esc, Enter and the close box; a click on Delete Part runs plan and delete off the GUI thread behind a lock like a scan, reads Custom again quietly and opens the Part Deleted window with the Commit step `Remove LM324N from Atomic_Amplifier_Operational`.**

## Accomplishments

- **The item and the entry.** `Delete &Part...` sits between Migrate and the second separator of Libraries (mnemonic P, no shortcut); `gitstate.delete_part_state(busy, part_selected)` is the one rule (busy rules 4 to 7, then `Select one part of Custom in the Symbols list first.`) and never rules 1 to 3, so it works with no Git and in a collection whose Custom is not a repository. The tree's right-click menu shows `Delete Part...` only on a part row of the own folder (never a library row, a problem row, Wurth, ThirdParty, the KiCad add-ons or the footprint tree), greyed with the busy tip when it applies.
- **The question** (`DeletePartDialog`): lead, `What will be deleted` table (28 px rows, at most 6, middle-elided cells with tooltips, Mono `Where`), `Files that stay` (at most 3 lines then `and {k} more`), the missing-symbol line, the last-part line, the muted backup note or the amber not-committed line, the amber wrong-checkout sentence, and the amber KiCad-is-open line that arrives from an off-thread check and refuses nothing. Delete Part is the one coloured element (the catalog's destructive qss), never the default.
- **The flow** (`MainWindow`): `_delete_phase` = planning (plan_delete and the wrong-checkout read in one background task), question (window-modal, `open()`), running (apply_delete in a background task, `Deleting {part}...` and a busy cursor). Every phase calls `_set_scan_running(True)` and `gitstate.BUSY_DELETE` is the busy sentence of every Git rule, the folder switch and the catalog; no scan, import, migration, commit, pull or catalog job starts, and the window's close waits (an open question is answered Keep Part first). A refusal, a failure or a crash is one `Delete Part` dialog at its level with the same line in the log and no result window.
- **The result** (`PartDeletedDialog` around `ImportResultView.show_deleted`): banner `Deleted {part} from {library}`, `Files deleted (n)`, `Files kept (n)` (hidden when none), the `Library list:` row (the library is gone, or `now holds {n} parts`), the always-shown backup row, the wrong-checkout sentence as a status row, and the import's Commit step on the right (CommitStepHost, Close the default button, Close waits while a commit runs).
- **After the delete** `_rescan_own(on_done)` reads Custom quietly: trees, ticks (kept), count (`_finish_scan` reads it again) and footprint list are right with no Loading Libraries window, also when the last part took the library with it.

## Task Commits

1. **Task 1 (tracer): the item, the entry, the question, the flow, the result window, the real-Git proof** - `d9c7f2b` (feat)
2. **Task 2: the question in every case, the crash paths, the result window and its commit** - `c0400a9` (test)
3. **The two new test files are LF** - `fd09ed1` (style)

The tracer gate (interactive, automated-only verify) was re-run end to end after Task 1: `test_main_window_delete`, `test_commit_changes_git`, `test_main_window_commit_button` with `--full` (70 passed), then the unit group (358 passed). Verified end to end, then Task 2.

## Tests Run

- Task 1: `tests/test_main_window_delete.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full`: 70 passed; `tests/test_library_table_widget.py tests/test_library_table_atomic.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_dialog_geometry.py tests/test_delete_part_dialog.py tests/test_git_menu.py -n 0`: 358 passed.
- Task 2: `tests/test_main_window_delete.py tests/test_delete_part_dialog.py tests/test_git_menu.py tests/test_plain_language.py --full`: 187 passed (with workers); each new module also alone with `-n 0` (22 quick tests in test_delete_part_dialog, 28 in test_main_window_delete, and the two real-Git tracer tests with `--full`).
- **Quick gate (`pytest -x -q`): 8284 passed, 4 skipped** (three symlink-privilege skips, one real-KiCad-config skip; budget 10), 138 s.
- Pre-publish scan of the files of every commit: clean.

## Picture

`shots22/delete.png` in the session scratchpad (offscreen, Segoe UI 9, made-up parts, never committed), with `delete_1.png` to `delete_8.png` (the question and the menus) and `delete_result.png` (the Part Deleted window; a ready probe stands in for Git). Read with the Read tool: (1) footprint and 3D model go, committed note; (2) a shared footprint and model stay, not committed; (3) last part with the Library file row, the last-part line, amber not-committed and wrong-checkout lines; (4) five files that stay (three lines then `and 2 more`) and the KiCad-is-open line; (5) 150-character names elided in the middle, `&` and `<` as typed; (6) the right-click menu on a Custom part; (7) the same while a scan runs (greyed); (8) a Wurth part (no entry); (9) the Part Deleted window. Two defects were found in the first renders and fixed before the first commit: the height was taken from a size hint that ignores wrapped lines (large gaps), and the KiCad line added after the window was shown squeezed the content (the new label was not shown yet when the height was read).

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **New files are LF** (the plan says CRLF for `delete_part_dialog.py` and `part_deleted_dialog.py`; the execution rules say new files LF). The two new test files were first written CRLF by a text-mode rewrite and converted to LF in `fd09ed1`.
2. **Task 2's production work is inside the Task 1 commit.** The dialog, its refusals, the KiCad line and the wrong-checkout line were built with the tracer because the tracer test needs them; Task 2 added the tests, the crash paths and the harness checks (`d9c7f2b` holds the code, `c0400a9` the Task 2 tests).
3. **The delete runs on `run_in_background` (a daemon task), not a `TaskWorker` QThread.** The plan says "tracked like an install"; the close of the window waits through `_delete_phase` and `_close_after_delete`, which is the same guarantee for the user. `plan_delete` and `apply_delete` run in two tasks.
4. **Busy sentence.** UI-SPEC has no sentence for "a delete is running"; `gitstate.BUSY_DELETE = "Wait for the delete to finish."` was added (also used for the catalog block, the folder switch gets a longer sentence `_BUSY_DELETE`, and a scan request while a delete runs logs the same short sentence).
5. **`ImportResultView.show_deleted`** has its own `Files kept` section and shares with `show_result` the banner, warnings, status rows, Files list, backup row and commit slot; `show_result` now calls `_leave_deleted_mode` first so a reused view is as before.
6. **Names in `Files that stay` are plain text, not Mono** (the contract says Mono for names): a Mono run inside a sentence needs rich text, and the plain-text rule and the elision of long names matter more; the table's `Where` column and the result lists are Mono.
7. **The atomic-rule line after the delete** (reusing `_failing_parts`, as 22-17 did for Pull) was not added: a delete never removes a footprint or model another part uses (plan_delete refuses the other way round), so no part can start to fail because of it.
8. **Pinned tests changed by the plan:** `test_other_rows_and_empty_spots_have_no_rescan_entry` (the part row of Custom now also has `Delete Part...`), `test_menu_states_has_one_key_per_item...` (the key `delete_part`), `test_menu_regroup` (LAYOUT 38 entries, SAME_OBJECTS, MNEMONICS `R S D A M P C`, DISABLED_DURING_SCAN) and the Menu Bar line of `CLAUDE.md`. `tests/test_plain_language.py` gained the two new widget modules (additive).
9. **Not done here (22-19):** the User Guide section `Deleting a part`, the CLAUDE.md GUI Behavior bullet and the Dialogs-bullet titles for Delete Part, the proof that Generate Tables drops the row of an emptied library, and the fit/size rules of the Part Deleted window beyond the first fit.

### Auto-fixed Issues

None needed beyond the two render defects above.

**Total deviations:** 0 auto-fixed, 9 notes. **Impact:** none on the planned safety behaviour.

## Issues Encountered

None. A real delete is only ever done in a collection a test built; the backups go to a folder the test owns (`main_window.DELETE_BACKUP_ROOT`); no test starts the real KiCad process list (`main_window.kicad_running` is replaced).

## Known Stubs

None.

## Threat Flags

None. No network endpoint, auth path or schema; T-22-44 (Keep Part default and focus, no shortcut, key tests), T-22-45 (the entry only on part rows of the own folder; plan_delete refuses every other path again), T-22-46 (plan_delete reads the disk when the question is built and again before the first change) and T-22-47 (the close of the window waits for the delete) are mitigated and tested.

## Next Phase Readiness / for later plans (22-19)

- `PartDeletedDialog(result, kicad_fp_dir, *, core=None, identity_core=None, show_guide=None, checkout_text=None, parent=None)`; `result_view()`, `commit_panel()`, `is_committing()`, `is_busy()`; Help opens `show_guide("library_tree")` (22-19 adds the anchor `Deleting a part`). The window sizes itself with `_fit_height` (never above 940 x 480 opening size).
- The log lines: `Deleted {part} from {library}` (success), the last-part sentence (warning), the wrong-checkout sentence once; failures log the first issue's text.
- Seams: `main_window.DELETE_CORE` (None = real commit step) and `main_window.DELETE_BACKUP_ROOT`; tests patch `main_window.kicad_running`.
- Still to add before the feature is complete (22-19): the User Guide section and CLAUDE.md bullets, the Generate Tables proof for an emptied library, `tests/test_part_deleted_dialog.py` (every row of the result), the long-name backstop of the result window, and marking PART-02.

```python
# kicad_lib_manager/gitstate.py (LF)
DELETE_PART = "delete_part"; BUSY_DELETE; DELETE_PART_ITEM_TEXT = "Delete &Part..."; DELETE_PART_TIP; SELECT_PART_TIP
delete_part_state(busy=None, part_selected=False) -> ItemState
menu_states(state, *, busy=None, counts=None, part_selected=False)
# kicad_lib_manager/widgets/library_table.py (CRLF)
delete_part_requested = Signal(str, str)      # (library rel_path from the library folder, part name)
part_selection_changed = Signal(); selected_part() -> (rel_path, name) | None; set_delete_part_state(enabled, tip)
# kicad_lib_manager/widgets/delete_part_dialog.py (LF)
DeletePartDialog(plan, *, checkout_text=None, parent=None): deleted(), plan(), delete_button(), keep_button(), table(), rows(), kept_lines(), consequence_texts(), note_texts(), set_kicad_open()
# kicad_lib_manager/widgets/part_deleted_dialog.py (LF)
DeleteCore(commit_plan, probe_commit, recheck_commit, run_commit, switch_to_main, pre_import_diff, changed_diff); PartDeletedDialog
# kicad_lib_manager/widgets/import_result.py (CRLF)
ImportResultView.show_deleted(result: DeleteResult)
# kicad_lib_manager/main_window.py (CRLF)
_act_delete_part, _open_delete_part, _on_delete_part_requested, _request_delete_part, _set_delete_phase, _delete_phase,
_on_delete_planned, _on_delete_answered, _on_delete_done, _after_delete_rescan, _refresh_delete_part_action; DELETE_CORE, DELETE_BACKUP_ROOT
# tests: deletefixtures.py (make_layout, part, write_library, write_files, plan_of, synthetic_plan, committed_git, not_a_repository)
```

## Self-Check: PASSED

- Created files exist: widgets/delete_part_dialog.py, widgets/part_deleted_dialog.py, tests/deletefixtures.py, tests/test_delete_part_dialog.py, tests/test_main_window_delete.py.
- Commits `d9c7f2b`, `c0400a9` and `fd09ed1` are on `main` and ancestors of HEAD; `git rev-list --count 7c4af0e..HEAD` was 3 before this summary.
- Acceptance: `grep -c delete_part_requested library_table.py` 2; `grep -c _act_delete_part main_window.py` 7; `grep -c "Delete Part" CLAUDE.md` 1; `grep -c destructive_button_qss delete_part_dialog.py` at least 1; both automated commands of both tasks pass; the quick run is green.
