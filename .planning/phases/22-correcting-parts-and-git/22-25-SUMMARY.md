---
phase: 22-correcting-parts-and-git
plan: 25
subsystem: git-compare-and-window-fixes
tags: [git, autocrlf, line-ends, pyside6, qt-mnemonics, ui]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "Delete Part, Replace Part, the Commit step and Commit Changes (22-07 to 22-18), the guide pictures that exposed the faults (22-24)"
provides:
  - "gitops.committed_forms / head_matches / head_matches_digest / head_blob_like: one answer to 'is this file what the last commit holds' whatever core.autocrlf says"
  - "Delete Part, Replace Part, the import Commit step (dirty before, already committed, Check again, the three diff views) agree with git status under autocrlf true and false"
  - "widgets/mnemonics.literal and a test that scans every string of the package for a lost & (Preview & apply, Skip {source}, the derive tick box)"
  - "theme.fit_button_heights: padded style-sheet buttons are never squeezed below their size hint (Delete Part label no longer cut)"
  - "Commit Changes keeps the part names at its minimum size; Part Deleted lists a last part's library file once; the first-run band is gone"
affects: [22-26, 22-23]

actuals:
  tokens: 16100
  tasks: 2
  commits: 2
plan_head_before: 4265b046b192411bf1f20d1dadda01a59ae5a053
plan_head_after: ac9aaf4fbffeda52144cd89a421c8049306f107c

tech-stack:
  added: []
  patterns:
    - "compare a work-tree file with every byte form the commit can have on disk (filtered, then stored only when the first holds a CR), never with 'equal apart from line ends'"
    - "a text that a button, tick box, menu item or tab draws and that holds a name from the user's data goes through mnemonics.literal"

key-files:
  created:
    - kicad_lib_manager/widgets/mnemonics.py
    - tests/test_line_ends_git.py
    - tests/test_literal_texts.py
  modified:
    - kicad_lib_manager/gitops.py
    - kicad_lib_manager/importer/commit_step.py
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/widgets/atomic_check_dialog.py
    - kicad_lib_manager/widgets/commit_changes_dialog.py
    - kicad_lib_manager/widgets/delete_part_dialog.py
    - kicad_lib_manager/widgets/first_run_dialog.py
    - kicad_lib_manager/widgets/git_identity_dialog.py
    - kicad_lib_manager/widgets/import_result.py
    - kicad_lib_manager/widgets/migration_dialog.py
    - kicad_lib_manager/widgets/new_collection_dialog.py
    - kicad_lib_manager/widgets/remote_dialog.py
    - kicad_lib_manager/widgets/scan_progress.py
    - kicad_lib_manager/widgets/theme.py
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
    - .planning/phases/22-correcting-parts-and-git/deferred-items.md

key-decisions:
  - "Only byte equality with a form of the committed blob counts (T-22-65); no hash-object fallback, so ALLOWED_SUBCOMMANDS and its pinned test stay as they are"
  - "The second form is looked up (cat-file blob) only when the filtered form holds a CR and the first comparison failed"
  - "Commit Changes opens with the splitter at 560 / 340 (the right pane at its minimum) so the Library column keeps 200 px at the opening size while the Part column keeps 190 px at every size"
  - "One fit_button_heights helper in theme gives padded buttons what their size hint needs; applied to Delete Part and to the other windows that pair an accent button with a computed height"

patterns-established:
  - "tests for a Git comparison run the two core.autocrlf settings and edit with LF and with CRLF, with LF files written the way the app writes them"

requirements-completed: [GIT-01, GIT-02, PART-01, PART-02]

coverage:
  - id: D1
    description: "With core.autocrlf=true and LF library files, a committed unchanged part is not called 'not committed' by Delete Part, Replace Part or the import's Commit step"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_delete_part_calls_a_committed_part_committed"
        status: pass
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_replace_calls_a_committed_part_committed_and_an_edited_one_uncommitted"
        status: pass
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_a_second_import_into_a_committed_library_flags_no_file_changed_before"
        status: pass
    human_judgment: false
  - id: D2
    description: "A real edit (LF or CRLF) that is not committed is still found, for both settings"
    requirement: "GIT-01"
    verification:
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_delete_part_still_finds_an_edit_that_is_not_committed"
        status: pass
      - kind: integration
        ref: "tests/test_line_ends_git.py#test_an_edit_made_before_the_import_is_still_flagged"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every button label is drawn as written: no & is lost (Preview & apply, Skip {source}, derive tick box); a test scans the package"
    requirement: "GIT-02"
    verification:
      - kind: unit
        ref: "tests/test_literal_texts.py#test_no_text_of_the_app_has_a_lone_ampersand_that_a_button_would_swallow"
        status: pass
    human_judgment: false
  - id: D4
    description: "Delete Part's red button is no longer squeezed below its size hint; Commit Changes shows the part names at its minimum size; Part Deleted lists the library file once; the first-run band is gone"
    requirement: "PART-01"
    verification:
      - kind: automated_ui
        ref: "tests/test_delete_part_dialog.py#test_the_buttons_are_never_squeezed_below_what_their_text_needs"
        status: pass
      - kind: automated_ui
        ref: "tests/test_commit_changes_dialog.py#test_the_part_names_stay_readable_at_the_minimum_size_and_the_opening_size_is_as_before"
        status: pass
      - kind: automated_ui
        ref: "tests/test_part_deleted_dialog.py#test_the_library_row_of_a_last_part_says_the_library_is_gone_and_to_press_generate_tables"
        status: pass
      - kind: automated_ui
        ref: "tests/test_first_run_dialog.py#test_no_empty_band_between_the_heading_and_its_sentence"
        status: pass
    human_judgment: true
    rationale: "The look of the five windows at real fonts and scaling was checked from offscreen pictures drawn here, not by the owner; plan 22-26 draws the guide pictures again"

duration: 40min
completed: 2026-12-08
status: complete
---

# Phase 22 Plan 25: Line ends, lost ampersands and five window corrections Summary

**A committed part now counts as committed under Git for Windows' default `core.autocrlf=true` (the app compares with every byte form the commit can have on disk), and five small window faults the guide pictures exposed are corrected.**

## Performance

- **Duration:** 40 min
- **Started:** 2026-12-08T04:59:00Z
- **Completed:** 2026-12-08T05:39:00Z
- **Tasks:** 2
- **Files modified:** 25 (15 code files, 8 test files, 2 planning files)

## Accomplishments

- **The comparison.** `gitops.committed_forms(ctx, repo, rel)` yields the form `cat-file --filters` gives (what Git would check out: CRLF under autocrlf=true) and, only when that form holds a carriage return, the form the repository stores (`cat-file blob`, LF: what the app writes). `head_matches` (bytes on disk), `head_matches_digest` (only a SHA-256 is known: `_dirty_before`, `_identical_to_head`) and `head_blob_like` (the form with the line ends of the file, so a diff never shows every line as changed) are built on it. `delete_part.is_committed` (also Replace's `uncommitted`) compares the part's text with each form. Check again no longer adds an untouched tracked footprint. Only byte equality with a form counts, so every real edit is still found (T-22-65), also an edit with CRLF line ends, and the backup is made in every case.
- **Cost in Git processes.** One `cat-file --filters` when the file equals the form Git checks out, and also when that form holds no CR (autocrlf false or input: a match and a mismatch both cost one process, as before). Two (`--filters`, then `cat-file blob`) only when the first form holds a CR and the first comparison fails: an LF file the app wrote under autocrlf=true, or a real edit under it. The loops over a plan's files (`_identical_to_head`, `_dirty_before`) cost up to two per file; a plan built from `git status` (Commit Changes) still reads status once and starts no process per file. No new subcommand: `cat-file` was already allowed, so `ALLOWED_SUBCOMMANDS` and its pinned test are unchanged. `test_what_the_comparison_costs_in_git_processes` pins these counts.
- **Mixed line ends.** A file that mixes CRLF and LF matches neither form, so the app calls it changed. Checked against Git itself: Git does not convert such a file either (it would damage it), so `git status` reports it modified too; the two agree and no hash-object fallback was needed (`test_mixed_line_ends_are_changed_for_git_and_for_the_app`). Not done, on purpose: "equal apart from line ends".
- **Lost `&`.** `Preview & apply N fixes` drew `Preview  apply N fixes`: now `&&`. Two more were found by reading every button, tick box, action and tab of the package and every text built from a name: the Loading Libraries window's `Skip {source}` / `Skipping {source}...` (a source or catalog name with an `&` lost it and made a shortcut key) and the migration window's derive tick box `Make it a derived symbol of {parent}` (a part name with an `&`). Both go through the new `widgets/mnemonics.literal`. The Recent Library Collections items and the Commit step's parent option already escaped. `tests/test_literal_texts.py` scans every string literal and f-string of the package for an `&` followed by a space or the end (one allow-listed table cell, `Skip - keep & link` of the preview tree, which no button draws) and drives the Skip button with `A&B`, `Würth & Co`, `&` and `x&&y`.
- **Delete Part label.** It was the window, not the recording. With the Windows 11 style and a real font the red button (style sheet padding of 8 px) needs 36 px (offscreen: 32), but the buttons had `setMinimumHeight(28)` and the window height is `totalHeightForWidth`, which adds up minimum heights, so the layout gave the button 28 px and cut the bottom of its label (reproduced at 100 and 200 percent, picture drawn before and after in the scratchpad). `theme.fit_button_heights(28, delete, keep)` now gives both buttons what the red one needs. The same helper was applied to the accent button pairs of Git Name and Email, Remote and New Library Collection, which compute their height the same way (not looked at in pictures; their tests are green).
- **Commit Changes.** The Part column keeps 190 px at every size (`_ChangesTree.fit_columns`, run on the viewport's resize), the Library column gives way first (down to 56 px, elided in the middle, its whole name as tooltip) and Status keeps 120 px. At 760 x 520 the columns are 190 / 61 / 120 and the part names read; at 900 x 640 they are 191 / 200 / 120 as before. To keep the 200 px Library column at the opening size the splitter opens at 560 / 340 (was 520 / 380): the right pane opens at its minimum width.
- **Part Deleted** lists the library file of a last part once, as `{path}: Deleted {part}`, and counts it once (`Files deleted (3)`); the question's `Library file` row, the log and the commit message are unchanged.
- **First run:** heading and sentence take their own height and a stretch sits below the choices.
- Pictures of the five corrected windows (Commit Changes at 760 x 520 and 900 x 640) are in the scratchpad folder `shots25/` and were looked at.

## Task Commits

1. **Task 1 (tracer): a committed part counts as committed under Git for Windows' line-end setting** - `0d6ba43` (fix)
2. **Task 2: labels as written, part names at every size, one line per file** - `ac9aaf4` (fix)

**Plan metadata:** the docs commit that holds this file, STATE.md, ROADMAP.md and REQUIREMENTS.md.

The tracer gate: its `<verify>` (the seven modules plus the new one, with `--full`) was run and passed before Task 2 (320 passed).

## Files Created/Modified

- `kicad_lib_manager/gitops.py` - stored_blob, committed_forms, head_matches, head_matches_digest, head_blob_like
- `kicad_lib_manager/importer/commit_step.py` - the five comparisons and the three diff views use the forms
- `kicad_lib_manager/importer/delete_part.py` - is_committed compares with every form
- `kicad_lib_manager/widgets/mnemonics.py` - `literal`
- `kicad_lib_manager/widgets/theme.py` - `fit_button_heights`
- `kicad_lib_manager/widgets/commit_changes_dialog.py`, `delete_part_dialog.py`, `import_result.py`, `first_run_dialog.py`, `atomic_check_dialog.py`, `scan_progress.py`, `migration_dialog.py`, `git_identity_dialog.py`, `remote_dialog.py`, `new_collection_dialog.py` - the window corrections
- `tests/test_line_ends_git.py` (46 tests, both settings), `tests/test_literal_texts.py`, and additions to `test_commit_changes_dialog`, `test_delete_part_dialog`, `test_first_run_dialog`, `test_migration_dialog_files`
- `22-UI-SPEC.md` (Commit Changes splitter and columns, Part Deleted list: "changed in 22-25"), `deferred-items.md` (all four items resolved)

## Decisions Made

See `key-decisions` above. Two more worth saying: the comparison never reads "equal apart from line ends" (T-22-65), and `head_blob` itself is unchanged because the content readers (gate, parse, token comparison) do not depend on line ends. `changes.py` and `importer/pending.py` compare parsed tokens, so they were not changed; `test_the_scan_highlight_is_the_same_for_a_file_written_with_lf` and `test_the_parts_waiting_are_found_whatever_the_line_end_setting` prove it for both settings with LF files.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Check again took an untouched footprint under autocrlf**
- **Found during:** Task 1 (the plan lists it: "Check again adds no untouched file")
- **Issue:** `_with_linked_files` compared the hash of the LF file with the hash of the CRLF form, so every tracked linked footprint looked modified
- **Fix:** compare with `head_blob_like`; the base hash is the form with the new content's line ends
- **Files modified:** kicad_lib_manager/importer/commit_step.py
- **Verification:** `test_check_again_adds_no_footprint_nobody_touched_and_adds_an_edited_one` (both settings)
- **Committed in:** 0d6ba43

**2. [Rule 2 - Missing critical] Same squeeze in three more windows**
- **Found during:** Task 2, item 2 (the plan: "fix the height for every button with this style sheet")
- **Issue:** Git Name and Email, Remote and New Library Collection pair a `PRIMARY_BUTTON_QSS` button with a minimum height of 28 in a window whose height is computed from `totalHeightForWidth`
- **Fix:** `theme.fit_button_heights` after the style sheet is set
- **Files modified:** git_identity_dialog.py, remote_dialog.py, new_collection_dialog.py
- **Verification:** their test modules are green; not looked at in pictures
- **Committed in:** ac9aaf4

**3. [Plan wording] Mixed line ends: no `hash-object`**
- The plan allowed Git's own rule only at no extra process in the normal case. It would need a new allowed subcommand (a pinned list) and Git itself does not clean mixed files, so nothing is lost; see Accomplishments.

**4. [Spec] Splitter 520 / 380 became 560 / 340** to keep the opening size's 200 px Library column once the Part column has its 190 px (UI-SPEC marked "changed in 22-25"). A different fix would have narrowed the Library column at the opening size.

**5. [Process] The commit ledger of step 0c was not created before the first commit**; `plan_head_before` is the base commit the orchestrator named (4265b04), which equals HEAD when the first task started.

---

**Total deviations:** 2 auto-fixed (1 bug, 1 missing critical), 3 notes
**Impact on plan:** none on scope; the splitter change touches a spec number.

### Pinned tests changed

- `tests/test_atomic_dialog.py`: three assertions of `_preview_btn.text()` now read `Preview && apply N fixes` (the text of the control; it is drawn `Preview & apply N fixes`)
- `tests/test_part_deleted_dialog.py::test_the_library_row_of_a_last_part_says_...`: the library file is listed once and `Files deleted (3)` (was a repeat and 4)
- Not changed: the Commit Changes frame test (Library 200, Status 120 at the opening size still holds), every ALLOWED_SUBCOMMANDS test

## Issues Encountered

- `git status` is not a content test: with core.autocrlf=true a work-tree file whose size differs from the index entry shows ` M` while `git diff` finds no change (seen with a CRLF copy of an LF-committed file). The fixtures therefore refresh the index (`git add`) after rewriting a file and judge cleanliness with `git status` only after that.
- Offscreen Qt has no fonts here (glyphs are boxes, twice as wide), so tests that depend on font width were made independent of it (a fixed 190 px Part minimum, not a font measurement); the pictures were drawn on the real platform plugin with the window never shown.

## Known Stubs

None.

## Next Phase Readiness

- 22-26 can draw the pictures again: the five windows now read as intended; its sample files may use LF.
- Quick gate: 8625 passed, 4 skipped, 145 s.
- `--full` run of the plan's seven modules plus `tests/test_line_ends_git.py`: 320 passed.

---
*Phase: 22-correcting-parts-and-git*
*Completed: 2026-12-08*

## Self-Check: PASSED

Found: mnemonics.py, test_line_ends_git.py, test_literal_texts.py, gitops.py, this file; commits 0d6ba43 and ac9aaf4 are in the history of HEAD.
