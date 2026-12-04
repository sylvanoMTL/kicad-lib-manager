---
phase: 19-menu-regroup
plan: 09
subsystem: ui
tags: [pin-atomic-libraries, unpin, checkable-menu-item, kicad-settings, gap-closure, tdd]

requires:
  - phase: 19-menu-regroup
    provides: 19-01 the plain refusal sentences and the consequence the caller supplies to _read_config, 19-03 the five-menu bar with the Settings menu, 19-08 gap G-01 (the owner's request for a tick that unpins)
provides:
  - kicad_setup.atomic_libraries_pinned, the pure Qt-free tick read, and plan_unpins
  - an unpin mode of sync_kicad_chooser (the same step: same gates, confirm protocol, backup, write and re-read) with its own texts and two new info codes
  - Settings > Pin Atomic Libraries in KiCad... as a checkable item, ticked when every Atomic_ library of the picked project is pinned, and a click on the ticked item (or Ctrl+Shift+K) unpins only the Atomic_ pins
  - CLAUDE.md's Pin bullet and the User Guide's Pin section describing the tick and the unpin click
affects: [19-10, verify-work]

actuals:
  tokens: 14600
  tasks: 3
  commits: 3
plan_head_before: 810d26ad2bfed17698a67ef56facb7a1796732d2
plan_head_after: 959e8796eeea50d4f649a4306402e821467c462c

tech-stack:
  added: []
  patterns:
    - "A reverse action is a mode of the same step (unpin=True), with one frozen table of the words that differ (_StepWords), so it cannot drift from the forward step"
    - "A checkable menu item whose tick is a read, not a toggle: the press undoes Qt's automatic toggle, decides from a fresh read and the step's end shows the real state"

key-files:
  created:
    - tests/test_kicad_setup_unpin.py
    - tests/test_main_window_pin_tick.py
  modified:
    - kicad_lib_manager/kicad_setup.py
    - kicad_lib_manager/main_window.py
    - CLAUDE.md
    - kicad_lib_manager/widgets/help_dialog.py
    - tests/test_help_dialog.py
    - tests/test_docs_split.py

key-decisions:
  - "PD-1: the tick read never applies the write gates (git worktree, other checkout): reading is never refused, so a ticked item in a worktree reaches Unpin's own worktree refusal; the reading refusals (no project, settings missing or unreadable, no Atomic_ name) give no tick"
  - "PD-2: no tick read on a KiCad project box change; the Settings menu reads before it shows and the press reads fresh, and nothing else displays the tick"
  - "PD-3: Unpin adds only chooser.unpin_declined and chooser.unpin_ok; every other Unpin issue keeps the Pin code with Unpin's words, so chooser.kicad_running stays a done-with-a-warning code and chooser.retry keeps the Retry protocol"
  - "PD-4: Unpin wording follows the 19-01 plain style: refusal prefix `Not unpinning the Atomic_ libraries in KiCad`, consequence `so the Atomic libraries were not unpinned in KiCad`, KiCad-open warning `it may pin them again when it exits`"
  - "PD-5: Unpin does not read the project's library lists inside the step (no tables_read / no_tables line): it removes every Atomic_ pin whatever the lists name; the press already resolved the project and read the tick"
  - "PD-6: the migration Result view's Pin button still calls _on_setup_chooser, which always pins"

patterns-established:
  - "_StepWords: one frozen dataclass per mode holds every text and code that differs, with the Pin field values copied character for character"

requirements-completed: [MENU-02]

coverage:
  - id: D1
    description: "The Pin item is checkable and ticked only when every Atomic_ library the picked project's lists name is pinned; the tick is read on the GUI thread when the Settings menu opens and after each step, writes, logs and shows nothing, and is off for partly pinned, no project, no Atomic_ library and unusable settings"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_kicad_setup_unpin.py#test_tick_read_needs_every_atomic_library_pinned"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_tick_follows_the_settings_menu_read"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_tick_read_runs_on_the_gui_thread_and_says_nothing"
        status: pass
    human_judgment: false
  - id: D2
    description: "A click on the ticked item unpins only the Atomic_ pins after the old -> new question and a backup, leaving hand pins in order, the MPN / Manufacturer columns and eeschema.json untouched; the press decides from a fresh read"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_click_on_ticked_item_unpins_only_the_atomic_pins"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_setup_unpin.py#test_unpin_writes_only_the_atomic_removals"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_press_decides_from_a_fresh_read"
        status: pass
    human_judgment: false
  - id: D3
    description: "Unpin refuses, retries, warns and asks where Pin does (worktree, other checkout, settings not found or unreadable, KiCad open with Retry / Change anyway / Not now, three-pass re-read), in Unpin's words and under the dialog title Unpin Atomic Libraries in KiCad; Pin and the migration Pin button are unchanged"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_kicad_setup_unpin.py#test_unpin_refusals_say_not_unpinned"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_unpin_outcomes_show_dialogs"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_setup_unpin.py#test_pin_texts_are_unchanged"
        status: pass
      - kind: unit
        ref: "tests/test_main_window_pin_tick.py#test_migration_pin_button_never_unpins"
        status: pass
    human_judgment: false
  - id: D4
    description: "CLAUDE.md's Pin bullet and the User Guide's Pin section state the tick and the unpin click; the shortcut row and the saved guide section keys are unchanged"
    requirement: MENU-02
    verification:
      - kind: unit
        ref: "tests/test_docs_split.py#test_claude_md_pin_bullet_says_the_tick_unpins"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_pin_section_says_the_tick_unpins"
        status: pass
    human_judgment: false
  - id: D5
    description: "How the tick looks in the real Settings menu (the check mark drawn beside the item)"
    requirement: MENU-02
    verification: []
    human_judgment: true
    rationale: "The look of a check mark in the native menu is a picture check for the owner; plan 19-10 carries it"

# Metrics
duration: 10min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 09: The Pin item's tick and Unpin Summary

**The Settings > Pin Atomic Libraries in KiCad... item shows a tick when every Atomic_ library of the picked project is pinned, and a click on it unpins only the Atomic_ pins through the Pin step's own gates, question, backup and write (unpin mode of sync_kicad_chooser).**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-04T16:30:00Z
- **Completed:** 2026-12-04T16:40:00Z
- **Tasks:** 3
- **Files modified:** 8 (2 created, 6 modified)

## Accomplishments

- `atomic_libraries_pinned` is a pure read: the newest kicad_common.json plus the names `chooser_tables` reads from the project's lists; any refusal, OSError or missing name gives False, and it never applies the worktree or other-checkout gates (PD-1).
- `sync_kicad_chooser(..., unpin=True)` is the same step: `plan_unpins` drops every `Atomic_` pin (hand pins stay in order), eeschema.json and the columns are not looked at, and the refusals, confirm protocol, backup, atomic write, `_only_chooser_keys_changed` guard and three-pass re-read are the shared code path. The words that differ live in one frozen `_StepWords` table (Pin's values copied character for character).
- The item is checkable. `_refresh_pin_tick` runs on the Settings menu's aboutToShow and at every end of a step (never while busy, never on a timer or thread); `_on_pin_item` undoes Qt's toggle, decides Pin or Unpin from a fresh read and starts the one step; `_on_setup_chooser` stays Pin-only for the migration window.
- Unpin's question (`Unpin Atomic libraries in KiCad?`), KiCad-open intro, success, declined and nothing-to-unpin lines follow Amendment 2 verbatim, and its dialogs use `Unpin Atomic Libraries in KiCad` through the single `_notify` caller.
- CLAUDE.md's Pin bullet and one new paragraph of the User Guide's Pin section describe the tick and the unpin click (no heading added, so the saved section keys stay).

## Task Commits

1. **Task 1: Tracer, a click on the ticked Pin item unpins only the Atomic_ pins end to end** - `db4ee6c` (feat)
2. **Task 2: Every Pin gate in Unpin's words, every tick state, the fresh read, the busy press, the Pin-only migration button** - `53cd4be` (feat)
3. **Task 3: CLAUDE.md and the User Guide name the tick and the unpin click** - `959e879` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

_Note: each task wrote its tests first and saw them fail on the planned assertion (missing `unpin` keyword and tick read in Task 1, Pin's words where Unpin's were expected in Task 2, missing sentences in Task 3) before the code; the tests and the code of a task share its commit._

## Files Created/Modified

- `kicad_lib_manager/kicad_setup.py` - `UNPIN_REFUSAL_TEXT`, `UNPIN_CONSEQUENCE`, `plan_unpins`, `atomic_libraries_pinned`, `_plan_unpins_from_common`, `_StepWords` with the two word tables, `unpin` keyword of `sync_kicad_chooser`, `refusal_text` keyword of `_chooser_refusal`
- `kicad_lib_manager/main_window.py` - `_UNPIN_TITLE`, `_chooser_unpin`, the checkable item, `_pins_all_atomic`, `_refresh_pin_tick`, `_on_pin_item`, `_start_pin_step`, the unpin question and KiCad-open intro, Unpin dialog title and quiet code
- `tests/test_kicad_setup_unpin.py` - nine Qt-free tests (tick read, plan, write, refusals, retry / running / re-read, Pin's unchanged texts)
- `tests/test_main_window_pin_tick.py` - seventeen offscreen tests through the real menu item, with its own copy of the fixture
- `CLAUDE.md`, `kicad_lib_manager/widgets/help_dialog.py`, `tests/test_help_dialog.py`, `tests/test_docs_split.py` - the sentences and the tests that pin them

## Decisions Made

PD-1 to PD-6 as listed in the frontmatter, followed as planned. In addition, the Pin step's `_StepWords` table holds the texts of both modes, so Task 2's Unpin words were mostly a table fill after Task 1's tracer had added the mode with `consequence`, `ok` and `declined` only.

## Deviations from Plan

None - plan executed exactly as written. Two small additions inside the plan's test intent: the main-window tests also cover the empty-box and no-Atomic_-library tick states as one more test (`test_tick_is_off_with_no_project_and_with_no_atomic_library`), and the KiCad-open answers are split into three tests (Retry, Change anyway, Not now) plus one for the real box text, because one test cannot build several windows from the same temporary folder.

**Total deviations:** 0 auto-fixed.
**Impact on plan:** none.

## Issues Encountered

None. In Task 2 only one of the new main-window tests (the Unpin KiCad-open intro) was red before its code, because Task 1's tracer and the words table of kicad_setup already served the other behaviours.

## TDD Gate Compliance

The plan is `type: execute` with `tdd="true"` tasks; each task's tests were run red on the planned assertion before the code, and tests and code were committed together per task as the plan's "commit each task" rule asks. There is no separate `test(...)` commit.

## Known Stubs

None.

## Threat Flags

None. The new surface is the tick read of KiCad's settings (a read on the GUI thread) and the Unpin write through the existing guarded step, both in the plan's threat model (T-19-28 to T-19-34).

## Verification

- Task 1 verify (`tests/test_kicad_setup_unpin.py`, `tests/test_main_window_pin_tick.py`, `tests/test_kicad_setup.py`, `tests/test_main_window_chooser.py`): 44 passed; tracer re-run end to end, passed.
- Task 2 verify chain: 84 passed (the four Pin / Unpin modules plus `tests/test_layering.py`), then 331 passed (`tests/test_menu_regroup.py`, migration, root, main window, config and checkout modules).
- Task 3 verify: 160 passed (`tests/test_help_dialog.py`, `tests/test_docs_split.py`, `tests/test_menu_regroup.py`); `prepublish_scan` clean on every changed file before each commit.
- Quick gate `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`: 6345 passed, 4 skipped (symlink privilege and real-config skips, within the budget of 10), 43 corpus tests deselected.
- `tests/test_kicad_setup.py`, `tests/test_main_window_chooser.py` and `tests/test_menu_regroup.py` are not edited; CRLF kept in kicad_setup.py, main_window.py, CLAUDE.md, help_dialog.py, test_help_dialog.py and test_docs_split.py; the two new test files are LF; QAction count 21, setShortcut count 11, `notify.show_outcome(` one caller.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for 19-10 (the owner's picture check of the tick in the real menu and the phase gate). The look of the check mark in the native menu (D5) is the one deliverable left to a human.

## Self-Check: PASSED

Created files and the three task commits were checked on disk and in history (see the commands run before the docs commit).

---
*Phase: 19-menu-regroup*
*Completed: 2026-12-04*
