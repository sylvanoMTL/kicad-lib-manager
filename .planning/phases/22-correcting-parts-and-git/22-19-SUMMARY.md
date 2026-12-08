---
phase: 22-correcting-parts-and-git
plan: 19
subsystem: ui
tags: [delete-part, part-deleted-window, commit-step, user-guide, plain-language, pyside6, pytest]

requires:
  - phase: 22-18
    provides: DeletePartDialog, PartDeletedDialog, ImportResultView.show_deleted, the delete flow of the main window
  - phase: 22-07
    provides: importer/delete_part.py (plan_delete, apply_delete, delete_commit_plan, the sentences)
  - phase: 22-04
    provides: CommitStepHost, CommitPanel
provides:
  - the three text fixes of the question and the result (committed note, wrong-checkout sentence of a delete, Library file row)
  - kicad_setup.wrong_checkout_delete_warning and MainWindow._check_checkout("delete")
  - the not-committed warning of the Part Deleted window (logged once on close)
  - widgets/import_result.WrappedLabel (a wrapped label whose too-long word is cut in the middle) and a middle-cut banner
  - tests/test_part_deleted_dialog.py, the Generate Tables proof and the slow acceptance run
  - User Guide sections Deleting a part (library_tree) and Correcting a part (git, first half); CLAUDE.md Delete Part bullets
affects: [22-20, 22-21, owner-hand-test]

actuals:
  tokens: 30700
  tasks: 2
  commits: 2
  # tokens: chars/4 over git diff 5e456ab..HEAD (code, tests, CLAUDE.md; .planning excluded)

tech-stack:
  added: []
  patterns:
    - "WrappedLabel: text() always returns the whole text, the shown text cuts a word wider than the label in the middle with three dots (never the one-character ellipsis, after which Qt may break the line), and the tooltip holds the whole text only while a cut is shown"
    - "A banner that does not fit paints the line cut in the middle (paintEvent), text() and tooltip keep the whole line"

key-files:
  created:
    - tests/test_part_deleted_dialog.py
  modified:
    - kicad_lib_manager/importer/delete_part.py
    - kicad_lib_manager/kicad_setup.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/delete_part_dialog.py
    - kicad_lib_manager/widgets/part_deleted_dialog.py
    - kicad_lib_manager/widgets/import_result.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/deletefixtures.py
    - tests/test_delete_part.py
    - tests/test_delete_part_dialog.py
    - tests/test_main_window_delete.py
    - tests/test_checkout_check.py
    - tests/test_help_dialog.py
    - .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md

key-decisions:
  - "A committed part gets ONE muted sentence `The files are copied to a backup folder first, and Git history keeps this part too.`; an uncommitted part (or one Git cannot judge) keeps the two lines of 22-18 (the backup line and the amber not-committed line)"
  - "Delete Part has its own wrong-checkout sentence (`KiCad still shows this part until it is deleted from {kicad folder} too.`), naming both folders; the question, the result row and the log use the same one, never the install's `new libraries or parts` sentence"
  - "The Library file row of the question shows only the path; the sentence under the table says the library file is deleted too"
  - "The Part Deleted window's Help opens `library_tree#deleting-a-part` (the section key), not `git`: the explanation of what the question lists lives there, the Git page only has the first half of Correcting a part"
  - "Closing the Part Deleted window without a commit logs one warning (D-16, T-22-58); not logged after a commit, when every file already equals the last commit, or when Git cannot commit"
  - "PART-02 is NOT marked complete here: the shared-ID gate blocks it (22-22 and 22-23 list it too and have no SUMMARY yet); the last of them marks it"

patterns-established:
  - "Long names in a result view: WrappedLabel for wrapped rows (status rows, warnings, the KiCad-running notice, the question's lines), middle-cut paint for the banner, middle elision for the lists and the backup row"

requirements-completed: [PART-02]  # declared by this plan; REQUIREMENTS.md is marked by the last plan that declares it (22-22 and 22-23 still run)

coverage:
  - id: D1
    description: "The question and the result say what is true: a committed part has one sentence (backup, and Git history keeps this part), the wrong-checkout sentence of a delete says the part stays visible in KiCad until it is deleted there too and names both folders (same sentence in the question, the result and the log once), and the Library file row shows only the path"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_delete_part_dialog.py#test_a_committed_part_gets_the_committed_note_and_an_uncommitted_one_the_amber_line, #test_the_last_part_adds_the_library_file_row_and_the_consequence_line; tests/test_checkout_check.py#test_delete_warning_text; tests/test_main_window_delete.py#test_the_wrong_checkout_sentence_is_in_the_question_the_result_and_the_log_once"
        status: pass
    human_judgment: false
  - id: D2
    description: "The Part Deleted window shows every row of the result (banner with Help, warnings summary and list, Files deleted with the Show rule, Files kept with its users, the Library list row for a remaining and an emptied library, the always-shown backup row, the wrong-checkout row) and the Commit step (message with the Library line of a last part, removed files marked (deleted), Commit and Close, Close default and focused, no close while a commit runs, nothing committed before a click)"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_part_deleted_dialog.py (20 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Closing the Part Deleted window without a commit logs the not-committed warning once; not after a commit, not when nothing is left to commit, not when Git cannot commit"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_part_deleted_dialog.py#test_closing_without_a_commit_logs_the_not_committed_line_once_as_a_warning, #test_the_line_is_not_logged_when_nothing_is_left_to_commit_or_git_cannot_commit; tests/test_main_window_delete.py#test_skipping_the_commit_leaves_the_deletion_for_commit_changes"
        status: pass
    human_judgment: false
  - id: D4
    description: "A 150-character path, part name or library name is cut in the middle with the whole text as tooltip, causes no horizontal scroll bar and does not widen the Part Deleted window; & and < are shown as typed"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_part_deleted_dialog.py#test_a_150_character_name_or_path_elides_in_the_middle_and_widens_nothing"
        status: pass
      - kind: manual_procedural
        ref: "shots22/delete_2.png (offscreen, Segoe UI 9) read with the Read tool"
        status: pass
    human_judgment: true
    rationale: "How the cut names and the new sentences read on the owner's screen is for the owner"
  - id: D5
    description: "Acceptance line of the phase through the real windows on a scratch collection: a wrong part is in and committed in Commit Changes, deleted from the tree, the Commit step of the result skipped, then Commit Changes lists the part as Removed and commits the removal, with no terminal"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py#test_acceptance_a_wrong_part_in_deleted_and_committed_without_a_terminal (slow, real_git_state)"
        status: pass
    human_judgment: false
  - id: D6
    description: "Generate Tables drops the row of a library that went with its last part, says so with its existing warning line, makes the numbered backup and keeps the user's own rows byte for byte and in order"
    requirement: "PART-02"
    verification:
      - kind: integration
        ref: "tests/test_main_window_delete.py#test_generate_tables_drops_the_row_of_a_library_that_went_with_its_last_part_and_touches_no_other_row"
        status: pass
    human_judgment: false
  - id: D7
    description: "The User Guide explains deleting a part before the user tries it (Library Tree: Deleting a part; Git: first half of Correcting a part) and CLAUDE.md documents Delete Part"
    requirement: "PART-02"
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_the_library_tree_page_explains_deleting_a_part_before_the_user_tries_it, #test_the_git_page_ends_with_the_first_half_of_correcting_a_part, #test_section_keys_are_unchanged_by_the_menu_regroup"
        status: pass
    human_judgment: false

duration: about 1h 45m
completed: 2026-12-08
status: complete
commits: 2
plan_head_before: 5e456abd116d49d459ea17534eb3c2d7a1f02f13
plan_head_after: 0de6e156a6dc1e7206272611e9edd746f18c483a
---

# Phase 22 Plan 19: Part Deleted Window Finished, Three Text Fixes and the Guide Summary

**The delete's question and result now say what is true (one sentence for a committed part, its own wrong-checkout sentence, the path alone in the Library file row), the Part Deleted window cuts long names in the middle, logs the not-committed warning when closed without a commit, and an acceptance run through the real windows proves wrong part in, deleted, skipped at the Commit step, committed from Commit Changes as Removed; the User Guide and CLAUDE.md explain deleting.**

## Accomplishments

- **The three text fixes of the orchestrator** (UI-SPEC section 8 and 10 updated and marked `changed after 22-18`):
  1. Committed: `The files are copied to a backup folder first, and Git history keeps this part too.` (muted, one line). Not committed: the two lines of 22-18 stay.
  2. Wrong checkout of a delete: `KiCad reads its libraries from {kicad folder}, but this app is working on {library folder}. KiCad still shows this part until it is deleted from {kicad folder} too. Switch with Settings > Library Folder > Use KiCad's Folder, or let the app point KiCad at this folder when Generate Tables offers to.` The same sentence is the question's amber note, the result window's status row and the one log line (`_check_checkout("delete")`).
  3. The `Library file` row shows only the path (`Custom/Symbols/{library}.kicad_sym`).
- **The window.** Closing the Part Deleted window without a commit logs `Not committed yet: the deleted part stays as an uncommitted change in Custom. Use Git > Commit Changes... to commit it.` once (T-22-58); Help opens the section `Deleting a part`. Long names: new `WrappedLabel` for the wrapped rows (status rows, warnings, the question's lines), the banner is painted cut in the middle, the lists and the backup row were already middle-elided; text() and the tooltip keep the whole text, and nothing is wider than its column.
- **Tests.** `tests/test_part_deleted_dialog.py` (20 tests: every row of the result, the Show rule, kept files, both status rows, the backup row always, the Commit step and its message with the Library line, rows marked `(deleted)`, Close default and focus, no close while a commit runs, the not-committed line, long names), the Generate Tables proof, the slow acceptance run.
- **Docs.** Library Tree page: `Deleting a part`; Git page: the delete half of `Correcting a part` (22-21 adds the replace half); pinned section pairs grew from 55 to 57 and lost none; CLAUDE.md: a Delete Part bullet, the Right-click bullet, the Dialogs titles and the Wrong checkout bullet.

## Task Commits

1. **Task 1 (tracer): window finished, three text fixes, tests, acceptance run** - `7d79659` (feat)
2. **Task 2: User Guide and CLAUDE.md** - `0de6e15` (docs)

The tracer gate (interactive, automated-only verify) was re-run end to end after Task 1: `tests/test_part_deleted_dialog.py tests/test_dialog_geometry.py -n 0` (29 passed) and the `--full` run of `test_main_window_delete`, `test_main_window_import`, `test_commit_changes_git`, `test_main_window_commit_button` (160 passed, then 581 passed with `test_import_dialog`, `test_checkout_check`, `test_delete_part`, `test_plain_language`). Verified end to end, then Task 2.

## Tests Run

- Task 1: as above; `tests/test_main_window_delete.py --full -k acceptance` alone (1 passed, 12 s).
- Task 2: `tests/test_help_dialog.py tests/test_plain_language.py tests/test_menu_regroup.py tests/test_docs_split.py -n 0`: 215 passed; `tests/test_commit_changes_git.py tests/test_main_window_commit_button.py tests/test_main_window_delete.py --full`: 78 passed.
- **Quick gate (`pytest -x -q`): 8308 passed, 4 skipped** (three symlink-privilege skips, one real-KiCad-config skip; budget 10), 137 s.
- Pre-publish scan of the files of each commit: clean.

## Picture

`shots22/delete_2.png` in the session scratchpad (offscreen, Segoe UI 9, made-up parts, never committed), with `delete_2_1.png` to `delete_2_6.png`: Q1 committed part (one sentence), Q2 last part with the Library file row as path, the not-committed line and the new wrong-checkout sentence, Q3 long names (the lead and the cells cut in the middle, the library name in the last-part line cut with three dots), R1 the Part Deleted window of a normal delete with the Commit step ready, R2 13 files (collapsed behind Show), 4 kept files, 2 warnings, a last part and the wrong-checkout row, R3 150-character names (banner, Files lists, Library list row and backup row cut in the middle; the window is no wider than R1). Read with the Read tool. Two defects found in the renders and fixed before the commit: the one-character ellipsis let Qt break the line in the middle of the cut word (three dots now, and a little less width than the line), and the question's wrapped lines clipped a long word instead of cutting it.

## Deviations from Plan

### Plan-versus-code notes (behaviour as planned)

1. **Help topic.** The plan's behaviour line says `F1 on git`; the plan's own Task 2 puts `Deleting a part` on the Library Tree page and only the first half of `Correcting a part` on the Git page, and 22-18 left the topic for this plan to anchor. The Part Deleted window's Help and F1 open `library_tree#deleting-a-part` (the outline key of that section, which `show_topic` accepts). Tests pin the key and that it exists in `help_outline()`.
2. **The section count.** The plan speaks of a fixed part `~945`; the real pin is `27 + ...` in `test_help_outline_numbers_follow_the_menu_order`, which went to `28` (and `PINNED_SECTIONS` 55 to 57).
3. **The not-committed line** has no sentence in the UI-SPEC; its text is the import window's line reworded for a delete and is now written into sections 8 and 10.
4. **The Generate Tables proof is a quick test, not slow** (the plan says slow with `real_git_state`): it needs no Git. The slow test is the acceptance run. The row of a library that stays is rewritten by Generate Tables in the app's own layout (as always); only the user's own rows (`${KIPRJMOD}`, PCM_) are byte for byte, which is what the test pins.
5. **Wider change than listed**: `import_result.py` gained `WrappedLabel` and the banner paint, `delete_part_dialog.py` now uses it, and `kicad_setup.py` gained the delete sentence (the plan listed neither file for this). The change reaches the install result view too: its wrapped rows now cut an over-long word in the middle instead of clipping it; their `text()` is unchanged.
6. **CRLF files edited through short byte-preserving scripts**, not the Edit tool, for `kicad_lib_manager/widgets/import_result.py`, `CLAUDE.md` and `tests/test_help_dialog.py` (line-ending counts were checked equal before and after: every `\n` stays `\r\n`). The brief asks for the Edit tool only; the result is the same bytes, but it is a rule bend to report. `help_dialog.py`, `main_window.py` and `kicad_setup.py` were edited with the Edit tool.
7. **Pinned tests changed by the plan:** `tests/test_delete_part.py` and `tests/test_delete_part_dialog.py` (the Library file row, the committed note), `tests/test_main_window_delete.py` (the committed note, the wrong-checkout sentence), `tests/test_help_dialog.py` (the section pairs and counts), `tests/deletefixtures.py` (the synthetic Library file row).

### Auto-fixed Issues

None beyond the two render defects above.

**Total deviations:** 0 auto-fixed, 7 notes. **Impact:** none on the safety behaviour; one rule bend (note 6).

## Issues Encountered

None. The quick gate was green on the first run after the last change.

## Known Stubs

None.

## Threat Flags

None. T-22-58 (the owner cannot see where the copy is) is mitigated and tested: the backup row is always shown (also as `not made`, with Open folder off), the log names the folder, and the not-committed line and the Commit Changes count remind of the commit.

## Next Phase Readiness / for later plans

- **22-20 (Replace) extends `show_result`**: `ImportResultView.show_deleted` shares with `show_result` the banner, the warnings (now `WrappedLabel` rows), the status rows, the Files list, the backup row and the commit slot; `show_result` calls `_leave_deleted_mode()` first, so a reused view is as before. A replace result's `Library tables` and hint rows are untouched.
- `WrappedLabel` is the label for any wrapped row that may carry a path or name: use it, read `text()` for the whole text, and read `QLabel.text(label)` only to see what is painted.
- `kicad_setup.wrong_checkout_delete_warning(m)` and `_check_checkout("delete")`: Replace keeps the install sentence (it writes new files); Pull keeps its own.
- The Git page ends with `Correcting a part`; 22-21 adds the replace half inside that section (no new h3, so the pinned pairs stay at 57).
- `PartDeletedDialog.HELP_TOPIC` is now a section key; a test pins that it exists in the outline.

## Self-Check: PASSED

- Created: tests/test_part_deleted_dialog.py exists.
- Commits `7d79659` and `0de6e15` are on `main` and ancestors of HEAD; `git rev-list --count 5e456ab..HEAD` was 2 before this summary.
- Acceptance: `grep -c "Files deleted" widgets/import_result.py` at least 1; `grep -c "<h3>Deleting a part</h3>" widgets/help_dialog.py` 1; `grep -c "delete_part" tests/test_plain_language.py` 2; both automated commands of both tasks pass; the quick run is green (8308 passed, 4 skipped).
