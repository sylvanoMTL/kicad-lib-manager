---
phase: 18-project-local-table-model
plan: 10
subsystem: project-tables
tags: [generate-tables, kicad-project, line-a, gap-closure, a2, tbl-04]

requires:
  - phase: 18-project-local-table-model
    provides: line A, the shared project check and the resolved project state (plans 18-01 to 18-09)
provides:
  - Generate Tables and Ctrl+G are greyed out while line A shows an unusable folder, with line A's sentence (no warning sign) as tooltip and status tip
  - Generate Tables and Ctrl+G are greyed out while the box is checked, with "Checking the folder..." as tooltip and status tip
  - _project_text, the box text the shown state was resolved for
affects: [18-11 to 18-19 gap plans, verify-work]

actuals:
  tokens: 3600
  tasks: 2
  commits: 3
plan_head_before: f54d2241613fdcdaebf085dae3441a6064fa3b01
plan_head_after: 401822a0c3889fcd0bba0b3d000e87d4c5b93849
commits: 3

tech-stack:
  added: []
  patterns:
    - "A control follows the resolved state only while the box still holds the text that state was resolved for; unconfirmed typed text counts as no state"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - tests/test_main_window_project.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py

key-decisions:
  - "Generate Tables is disabled by the resolved state, not by a disk read: _refresh_generate_controls reads only the box text, _project, _project_text and _project_check, so it stays safe on every keystroke"
  - "Text typed and not yet confirmed keeps Generate enabled (today's rule); the press is decided by check_write and the 18-09 ticks guard, so nothing is written for a folder that is not the project the ticks come from"
  - "check_write and every writer keep their refusals: the migration Result view, the catalog and Install Part are not gated by these two controls"

patterns-established:
  - "The tip of a disabled Generate is the first that applies: blank box, folder being checked, resolved unusable folder; the catalog's wait text is set elsewhere and wins"

requirements-completed: [TBL-04]

coverage:
  - id: D1
    description: "Generate Tables and Ctrl+G are disabled with line A's sentence as tooltip and status tip for KiCad's global settings folder, a folder with no .kicad_pro, several, a missing folder and a typed .kicad_pro that does not exist; unconfirmed typed text enables them; a project enables them with the existing tooltips"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_disabled_for_an_unusable_folder"
        status: pass
    human_judgment: false
  - id: D2
    description: "Generate Tables and Ctrl+G are disabled with 'Checking the folder...' while the box is checked off the GUI thread and enabled after the answer"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_generate_disabled_while_checking"
        status: pass
    human_judgment: false
  - id: D3
    description: "Busy reasons (the catalog's wait text, a running scan) keep winning over the folder state, and the folder sentence returns when they end"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_main_window_project.py#test_busy_reasons_win_over_the_folder_state"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md and the User Guide generating page describe when Generate is available"
    requirement: TBL-04
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_generating_page_explains_project_lists"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 10: Generate follows the resolved box Summary

**Generate Tables and Ctrl+G are greyed out while the KiCad project box holds an unusable folder or is being checked, with line A's sentence (or "Checking the folder...") as tooltip and status tip.**

## Performance

- **Duration:** 16 min
- **Tasks:** 2 (a tracer task with RED and GREEN commits, one docs task)
- **Files modified:** 5
- **Commits:** 3 (`a2a7b31` RED, `530ab5a` GREEN, `401822a` docs)

## Accomplishments

- `_refresh_generate_controls` now decides by resolved state. Order of terms as coded: a running scan or a busy catalog disables both controls (the catalog's wait text is set by `_refresh_busy_controls` and the tips are left alone); otherwise the tip of a disabled control is the first that applies: a blank box (`Pick a KiCad project`), a folder being checked (`self._project_check is not None`, `Checking the folder...`), a resolved unusable folder (`self._project.kind` neither PROJECT nor EMPTY and the cleaned box text equal to the cleaned `_project_text`; tip `kicad_project.state_line(self._project)`, no warning sign); else enabled with the normal tips (`_GENERATE_TIP` on the action, empty on the button).
- `_project_text` (the box text the shown state was resolved for) is set in: `__init__` (empty), `_populate_dest_combo`, the blank branch of `_resolve_project` (empty), `_on_project_resolved` (the text of the answer), `_on_project_failed` (empty), `_remember_project` and `_adopt_project_item` (both `self._dest_text()` after the box changed).
- `_show_project` and the end of `_resolve_project` call `_refresh_generate_controls`, so the checking state disables Generate at once and an answer enables or keeps it disabled without waiting for another box change.
- The function reads no disk and touches only the two controls, so it stays safe on every keystroke.
- CLAUDE.md (Startup bullet and Project library lists bullet) and the User Guide generating page ("greyed out until the box holds a usable KiCad project") describe the new rule.

## TDD record

- **RED** (`a2a7b31`): seven tests failed (five parametrised states of `test_generate_disabled_for_an_unusable_folder`, `test_generate_disabled_while_checking`, `test_busy_reasons_win_over_the_folder_state`), each on the planned `assert not control.isEnabled()` (Generate was enabled for an unusable or checked folder). Semantic assessment: the target tests ran and failed on the planned assertion; no import, fixture or syntax fault.
- **GREEN** (`530ab5a`): the three test functions pass (61 tests in `tests/test_main_window_project.py`); `test_empty_start_disables_generate` stays green unchanged.
- No REFACTOR commit.

## Verification

- `tests/test_main_window_project.py`: 61 passed.
- The nine neighbouring main-window modules named by the plan: 400 passed.
- `tests/test_help_dialog.py` and `tests/test_docs_split.py`: 119 passed.
- Quick gate (`pytest -x -q`): 6082 passed, 4 skipped (symlink privilege and real-config skips), 43 corpus tests deselected.
- Acceptance greps: `state_line(self._project)` 1 hit; `_project_text` 8 code lines; 3 new test functions; "greyed out until the box holds a usable KiCad project" 1 hit in help_dialog.py; "Checking the folder..." on 2 lines of CLAUDE.md; CRLF kept in the three CRLF files.
- `scripts/prepublish_scan.py` clean on every committed file before each commit.

## Deviations from Plan

None - plan executed exactly as written. (The plan's acceptance grep needs the User Guide phrase on one source line, so the page paragraph was re-wrapped; wording unchanged.)

## Known Stubs

None.

## Threat surface

T-18-37 mitigated: both controls are disabled for every unusable resolved state and while checking; `check_write` still refuses every caller. No new endpoint, file access or trust boundary.

## Next

Ready for 18-11.

## Self-Check: PASSED

- Files modified exist: main_window.py, test_main_window_project.py, CLAUDE.md, help_dialog.py, test_help_dialog.py.
- Commits `a2a7b31`, `530ab5a`, `401822a` are ancestors of HEAD.
