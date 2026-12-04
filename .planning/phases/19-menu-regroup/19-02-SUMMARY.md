---
phase: 19-menu-regroup
plan: 02
subsystem: ui
tags: [pyside6, dialog, path-variables, keyboard-safety, test-guard]

requires:
  - phase: 19-menu-regroup
    provides: path_var_rows and path_var_owners (19-01) whose plain data this dialog takes
provides:
  - PathVarsDialog, the Now / After dialog in a Question and an Already-right variant, taking plain data
  - path_vars_copy, the pure copy builder (leads, folder line, consequence lines), and elide_middle
  - the autouse conftest guard _no_real_path_vars_dialog so a real exec() of it fails a test at once
affects: [19-04, 19-05, 19-06, 19-07, 19-08]

actuals:
  tokens: 7700
  tasks: 3
  commits: 6
plan_head_before: ac32aa6dc5e0d35cc068f593cd9168b63c2c01ea
plan_head_after: 4de0de5c1b7cc4c8eec5270c13da30839e15b318

tech-stack:
  added: []
  patterns:
    - "A dialog that takes plain data and imports nothing from main_window.py (ast-tested)"
    - "Only a click answers yes: AcceptRole button with autoDefault and default off, the Reject button is the default"
    - "A second autouse guard beside _no_real_message_box for a custom dialog's exec()"

key-files:
  created:
    - kicad_lib_manager/widgets/path_vars_dialog.py
    - tests/test_path_vars_dialog.py
  modified:
    - tests/conftest.py
    - pyproject.toml
    - tests/README.md

key-decisions:
  - "Catalog libraries are grouped by (name, folder) in table order, so a library with several variables gets one consequence line"
  - "A catalog variable missing from the libraries mapping uses the variable name as the library name and its After value as the folder"
  - "A question whose rows hold no catalog variable and no collection variable falls back to the collection lead"
  - "The number's form of the more-libraries line is coded in path_vars_copy: 1 more library, n more libraries"

patterns-established:
  - "elide_middle lives in the widget module because widgets cannot import main_window; same rule as the main window helper"

requirements-completed: [MENU-01]

coverage:
  - id: D1
    description: "PathVarsDialog Question variant: Keep Current Variables is the default, only a click on Change Variables answers yes (Enter, Esc, Ctrl+Return and close all answer No)"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_only_a_click_on_change_answers_yes"
        status: pass
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_question_variant_buttons_roles_and_default"
        status: pass
    human_judgment: false
  - id: D2
    description: "Rows table with not set in muted text, full-text tooltips, settings-file line and the grey note; Already-right variant with Close only"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_rows_show_not_set_and_full_text_tooltips"
        status: pass
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_already_right_variant"
        status: pass
    human_judgment: false
  - id: D3
    description: "Partial and catalog copy: collection, one-library and several-libraries leads, at most 3 library lines then n more, folders elided to 48 characters, names shown as typed"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_copy_for_catalog_variables"
        status: pass
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_names_are_shown_as_typed"
        status: pass
    human_judgment: false
  - id: D4
    description: "Geometry: one row not padded, seven rows scroll, 150-character paths elide in the middle with no horizontal scroll bar and no wider dialog"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_one_row_is_not_padded_and_seven_rows_scroll"
        status: pass
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_long_paths_elide_in_the_middle_without_a_horizontal_scroll_bar"
        status: pass
    human_judgment: false
  - id: D5
    description: "A real PathVarsDialog.exec() in a test fails that test at once (T-19-07)"
    requirement: MENU-01
    verification:
      - kind: unit
        ref: "tests/test_path_vars_dialog.py#test_unexpected_path_vars_dialog_fails_the_test"
        status: pass
    human_judgment: false

duration: 15min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 02: The path-variables Now / After dialog Summary

**One PathVarsDialog class (Question and Already-right variants, plain data in, nothing from main_window) with the owner-confirmed Variable / Now / After table, a Keep Current Variables default that only a click on Change Variables can override, and a conftest guard that stops a real exec() from hanging a test.**

## Performance

- **Duration:** about 15 min
- **Completed:** 2026-12-04
- **Tasks:** 3 (1 tracer, 2 auto; all TDD)
- **Files modified:** 5 (2 created, 3 changed)

## Accomplishments

- **Public surface of `PathVarsDialog(rows, *, variant=QUESTION, folder, settings_file, libraries=None, parent=None)`:** `rows()`, `lead_text()`, `folder_text()`, `consequence_texts()`, `settings_file_text()`, `summary_text()`, `change_button()`, `keep_button()`, `close_button()` (None in the Question variant's absent buttons), `table()`, `changed()`, attribute `variant`. Also `PathVarsCopy`, `path_vars_copy(variant, rows, folder, libraries)`, `elide_middle(text, limit)` and the constants (`QUESTION`, `ALREADY_RIGHT`, titles, button texts, `NOT_SET_TEXT`, `FOLDER_CHARS = 48`, `MAX_CATALOG_LINES = 3`, `VISIBLE_ROWS = 6`, `ROW_PX = 28`, `MIN_WIDTH = 560`, `OPEN_WIDTH = 640`, the lead and consequence texts).
- **Copy rules as coded:** a question with any `KICAD_LIB_GITHUB` or `CUSTOM_3DMODEL_DIR` row leads `Point KiCad at this library folder?`, shows the library folder and the line `After KiCad restarts, all your KiCad projects use the libraries in this folder.`; only one catalog library leads `Point KiCad at the {name} libraries?` with that library's folder; only several lead `Point KiCad at your catalog libraries?` with no folder line. Each catalog library (grouped by name and folder, table order) gets `... find the {name} libraries in {folder}.` with the folder elided in the middle to 48 characters and the full folder as tooltip; after 3 lines comes `... also find {n} more libraries added from the catalog.` (`1 more library` for one). The Already-right variant says `KiCad path variables for this library folder` and `KiCad already uses these folders.`, with Close as its only button and no grey note.
- **Safety contract:** Change Variables is AcceptRole with autoDefault and default off and no mnemonic; Keep Current Variables is RejectRole, the default and the initial focus. Enter, Return, Esc and the close box leave the dialog rejected; Ctrl+Return does nothing; a click on Change Variables is the only way to `changed() == True`.
- **Geometry measured offscreen** (header 28 px, rows 28 px, frame width 1, dialog opens at 640 px): table height 58 px for 1 row, 114 for 3, 198 for 6 and 198 for 7 (vertical scroll bar maximum 1, in rows); the dialog is 265 px high with one row, 373 with three, 505 with six. Horizontal scroll bar always off; 150-character paths elide with the ellipsis character in the middle and the dialog stays 640 px wide.
- **Guard:** autouse `_no_real_path_vars_dialog` in `tests/conftest.py` patches `PathVarsDialog.exec`, keeps the title and fails the test at once with `<nodeid> opened a real path-variables dialog (<title>)` and again at its end; `real_dialogs` turns it off. The `real_dialogs` marker text in `pyproject.toml` and `tests/README.md` now name both guards. The existing `_no_real_message_box` is unchanged.

## Task Commits

1. **Task 1 (tracer): Question variant** - `022ca86` (test, RED, with a skeleton module), `af213e3` (feat)
2. **Task 2: Already-right variant, catalog copy, plain text, geometry** - `0e9faaa` (test, RED), `b96beff` (feat)
3. **Task 3: the conftest guard** - `d4b9dd9` (test, RED), `4de0de5` (feat)

The tracer's tests passed end to end at GREEN, so the slice was proven before the expansion task.

## TDD Gate Compliance

- **RED of task 1:** `022ca86` holds the tests and a skeleton module (the surface the tests name, no behaviour) so the tests ran instead of failing to import. 8 of 9 tests failed on their assertions (the buttons, keys, rows and lines); the ast import-rule test passes on the skeleton by design (a standing guard). A first skeleton without a real button made the click test crash the interpreter on `mouseClick(None)`; the skeleton returns a real button now.
- **RED of task 2:** 3 tests failed on the planned assertions (`unknown path-variables variant: 'already_right'`, the catalog lead, the names as typed). The geometry tests already passed on Task 1's code, as the plan expected ("no new behaviour beyond what Task 1 built").
- **RED of task 3:** the meta-test errored with `fixture '_no_real_path_vars_dialog' not found` (a missing fixture is the planned RED for a guard fixture; no fixture existed to fail on an assertion).
- The machine classifier `gsd_run check tdd-red-evidence` was not run: pytest's console output is not one of its supported report formats, so the RED entries above are the durable record.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test expected the three-dot ellipsis from Qt's elision**
- **Found during:** Task 2
- **Issue:** the long-path test looked for `...` in the elided folder label; Qt's `elidedText` uses the ellipsis character.
- **Fix:** the test asserts the ellipsis character and that the text keeps its head and tail (`D:/` and `/end`).
- **Files modified:** tests/test_path_vars_dialog.py
- **Commit:** 0e9faaa

**2. [Rule 1 - Bug] Test arithmetic: the 70-character folder was 69**
- **Found during:** Task 2
- **Issue:** `"D:/Lib/ThirdParty/" + "a" * 51` is 69 characters.
- **Fix:** 52 repetitions (a test-only change in the GREEN commit).
- **Files modified:** tests/test_path_vars_dialog.py
- **Commit:** b96beff

**3. [Rule 1 - Bug] A shell edit stripped the CRLF of tests/conftest.py**
- **Found during:** Task 3
- **Issue:** a `sed -i` on the CRLF `tests/conftest.py` (the project facts forbid it) rewrote it with LF endings, shown by a whole-file diff.
- **Fix:** restored CRLF byte-exactly before committing; the committed diff is the 29 added lines only.
- **Files modified:** tests/conftest.py
- **Commit:** 4de0de5

**Total deviations:** 3 auto-fixed (all Rule 1, test or tooling slips, none changing behaviour). **Impact:** none on the delivered dialog.

## Issues Encountered

None open. The quick gate `pytest -x -q` is green: 6267 passed, 4 skipped (the 4 are Windows symlink-privilege skips and the real-KiCad-config corpus test; the skip budget is 10), 43 corpus tests deselected.

## Known Stubs

None. Nothing calls the dialog yet by design: 19-04 and 19-05 wire the callers.

## Threat Flags

None. The mitigations of the plan's register are in place: T-19-05 (only a click answers yes, tested for every key and the close box), T-19-06 (every label is plain text, every cell a plain item, `test_names_are_shown_as_typed`), T-19-07 (the autouse guard and its meta-test), T-19-08 (middle elision with full-text tooltips, the long-text test).

## Next Phase Readiness

Ready for 19-03. Callers use `open()` (never `exec()`) on the dialog, read `changed()` after it closes, and pass `path_var_rows` data (19-01) plus `path_var_owners` for the catalog libraries.

## Self-Check: PASSED

- Files exist: kicad_lib_manager/widgets/path_vars_dialog.py, tests/test_path_vars_dialog.py (created); tests/conftest.py, pyproject.toml, tests/README.md (modified).
- Commits exist: 022ca86, af213e3, 0e9faaa, b96beff, d4b9dd9, 4de0de5 (all ancestors of HEAD).
- `tests/test_path_vars_dialog.py` 15 tests pass; the acceptance greps of the three tasks print their expected counts; `tests/conftest.py`, `pyproject.toml` and `tests/README.md` keep CRLF, the two new files are LF.
