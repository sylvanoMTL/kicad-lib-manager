---
phase: 18-project-local-table-model
plan: 13
subsystem: outcome-dialogs
tags: [dialogs, notify, test-guard, gap-closure, a4, tbl-06]

requires:
  - phase: 18-project-local-table-model
    provides: the shared project check and the Issue model (plans 18-01 to 18-12)
provides:
  - kicad_lib_manager.widgets.notify with show_outcome, level_for and the SHOW_DONE_WARNING_DIALOGS switch (A4)
  - The autouse test fixture dialogs (recorder) and the autouse guard _no_real_message_box, with the real_dialogs marker
  - The rule texts (kicad_project.py docstring, CONVENTIONS.md, tests/README.md, CLAUDE.md Running the Tests) say the dialog rule
affects: [18-14 to 18-19 gap plans, every later plan that shows an outcome dialog]

actuals:
  tokens: 4200
  tasks: 3
  commits: 3
plan_head_before: 234d1884e92e479a4f6705788f0f1c71d027448a
plan_head_after: 665b7565510a27252912cbe3cab75569257b9b13
commits: 3

tech-stack:
  added: []
  patterns:
    - "Callers reach the one dialog function through the module attribute (notify.show_outcome), so one monkeypatch in conftest replaces it for the main, import, migration and catalog windows alike"
    - "A test-level guard on QMessageBox.exec that fails at once and again at teardown, so a box opened in a Qt slot or behind a broad except still fails the test"

key-files:
  created:
    - kicad_lib_manager/widgets/notify.py
    - tests/test_notify.py
  modified:
    - tests/conftest.py
    - pyproject.toml
    - tests/test_main_window.py
    - kicad_lib_manager/kicad_project.py
    - .planning/codebase/CONVENTIONS.md
    - tests/README.md
    - CLAUDE.md

key-decisions:
  - "The one override point is a module function (notify.show_outcome), not a MainWindow method (orchestrator decision 6), so every window shares it and one fixture covers all"
  - "The guard replaces QMessageBox.exec and also records the title for a teardown failure; a test that patches QMessageBox.exec or the opening method itself overrides it because its monkeypatch runs later"

patterns-established:
  - "A test that opens a real modal box on purpose carries @pytest.mark.real_dialogs"

requirements-completed: [TBL-06]

coverage:
  - id: D1
    description: "show_outcome builds one window-modal QMessageBox: title, icon of the level, plain text of the lines joined by blank lines, OK only, parented to the given window; blank and repeated lines dropped; no line, no box"
    requirement: "TBL-06"
    verification:
      - kind: unit
        ref: "tests/test_notify.py#test_show_outcome_builds_one_window_modal_box"
        status: pass
      - kind: unit
        ref: "tests/test_notify.py#test_levels_give_icons"
        status: pass
      - kind: unit
        ref: "tests/test_notify.py#test_no_lines_no_box"
        status: pass
      - kind: unit
        ref: "tests/test_notify.py#test_level_for"
        status: pass
    human_judgment: false
  - id: D2
    description: "The done-with-a-warning dialogs follow the one switch SHOW_DONE_WARNING_DIALOGS, read at call time"
    verification:
      - kind: unit
        ref: "tests/test_notify.py#test_done_dialogs_follow_the_switch"
        status: pass
      - kind: unit
        ref: "tests/test_notify.py#test_done_dialogs_show_while_the_switch_is_on"
        status: pass
    human_judgment: false
  - id: D3
    description: "Every test records outcome dialogs through the dialogs fixture instead of showing them"
    verification:
      - kind: unit
        ref: "tests/test_notify.py#test_the_recorder_stands_in"
        status: pass
    human_judgment: false
  - id: D4
    description: "A real modal QMessageBox.exec in a test fails it at once with its name; the two tests that open real boxes on purpose carry real_dialogs; the whole quick run passes with the guard on"
    verification:
      - kind: unit
        ref: "tests/test_notify.py#test_unexpected_modal_box_fails_the_test"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_main_window_dialogs_are_window_modal_and_leave_the_guide_usable"
        status: pass
      - kind: unit
        ref: "tests/test_main_window.py#test_dialog_helper_leaves_no_timer_for_a_later_dialog"
        status: pass
    human_judgment: false
  - id: D5
    description: "The rule texts say a refusal is logged and shown in a dialog by the window that started the action"
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py"
        status: pass
    human_judgment: false

duration: 20min
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 13: The outcome dialog function, the test recorder and the modal-box guard Summary

**One module function, `notify.show_outcome`, shows any refusal, failure or important warning in one window-modal box with a switch for the done-with-warning kind; an autouse `dialogs` recorder stands in for it in every test and an autouse guard fails a test that opens a real modal `QMessageBox` instead of letting it hang.**

## Performance

- **Duration:** about 20 min
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files:** 9 touched, 2 created (notify.py, test_notify.py); no window uses the function yet (18-14 onward wire it)
- **Commits:** 3, then the SUMMARY commit

## The notify API as coded

`kicad_lib_manager/widgets/notify.py` (LF, Qt widget module; Qt-free modules never import it):

- `SHOW_DONE_WARNING_DIALOGS = True`: read at call time inside `show_outcome`.
- `level_for(issues: list[Issue]) -> str`: `"error"` when any issue is `Severity.ERROR`, else `"warning"` when any is `WARNING`, else `"info"`.
- `show_outcome(parent, title, lines, level, *, done=False) -> None`: returns at once when `done` and the switch is off; drops blank and repeated lines keeping the order and returns when none is left; builds `QMessageBox(parent)` with icon Critical / Warning / Information for `error` / `warning` / `info` (any other level is Warning), the title, `Qt.TextFormat.PlainText`, the lines joined by a blank line, `Ok` as only and default button, `WindowModal`, then `exec()`. It logs nothing.

Callers must call it as `notify.show_outcome(...)` (the module attribute), never `from ...notify import show_outcome`, or the recorder cannot replace it.

## Fixtures and records

- `dialogs` (autouse, function scope, tests/conftest.py): replaces `notify.show_outcome` with a recorder and returns a `SimpleNamespace(calls, real)`. Each entry of `calls` is an `OutcomeCall` named tuple with the fields `parent`, `title`, `lines` (a tuple), `level`, `done`. `real` is the real function, for a test of the box itself.
- `_no_real_message_box` (autouse, function scope): unless the test carries `real_dialogs`, replaces `QMessageBox.exec` with a function that records the box's title and raises `AssertionError("<nodeid> opened a real modal message box (<title>): record it through the dialogs fixture or patch the method that opens it")`; after the test it calls `pytest.fail` when any title was recorded. It yields `SimpleNamespace(titles=[...])`.
- Marker `real_dialogs` registered in pyproject.toml.

## Tests marked real_dialogs

Only the two named in the plan: `test_main_window_dialogs_are_window_modal_and_leave_the_guide_usable` and `test_dialog_helper_leaves_no_timer_for_a_later_dialog`. The quick run had no other test opening a real modal box, and the catalog tests that patch `QMessageBox.exec` themselves kept working.

## Gate

Quick run before Task 2's commit: 6104 passed, 4 skipped (the three symlink skips of this machine and one real-config skip), 43 corpus tests deselected, 106.8 s.

## Deviations from Plan

None - plan executed exactly as written. One note: Task 1 and Task 2 were each committed as one commit (test and code together) rather than a separate RED test commit; the RED state was observed before the code (an import error for notify, then a missing `_no_real_message_box` fixture error) but not committed on its own.

## Known Stubs

None. `show_outcome` has no caller yet by design: the call sites (Generate Tables first) are the next plans (18-14 onward).

## Threat Flags

None. T-18-41 (a modal box blocking a test) and T-18-44 (markup in a folder name) are mitigated as the plan says: the guard plus `test_unexpected_modal_box_fails_the_test`, and `Qt.TextFormat.PlainText` asserted in `test_show_outcome_builds_one_window_modal_box`.

## Self-Check: PASSED

- notify.py, test_notify.py exist; the commits 5fb4ea5, 386c309 and 665b756 are on main.
- CRLF kept in conftest.py, pyproject.toml, test_main_window.py, tests/README.md, CONVENTIONS.md and CLAUDE.md (line counts of CRLF and LF equal); the two new files and kicad_project.py are LF.
- The prepublish scan was clean before each commit.
