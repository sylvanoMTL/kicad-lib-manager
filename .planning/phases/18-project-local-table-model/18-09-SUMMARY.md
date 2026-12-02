---
phase: 18-project-local-table-model
plan: 09
subsystem: project-tables
tags: [generate-tables, ticks, kicad-project, gap-closure, cr-01, wr-01, in-05]

requires:
  - phase: 18-project-local-table-model
    provides: the shared project check, the tick read-back, line A and the migration Result view (plans 18-01 to 18-08)
provides:
  - Generate Tables writes the picked project with that project's own ticks (CR-01)
  - a pick that waits for a scan is read when any scan ends and dropped for a non-project (WR-01)
  - a typed .kicad_pro that does not exist is its own missing state and a refusal (IN-05)
affects: [18-10 to 18-19 gap plans, verify-work]

actuals:
  tokens: 11400
  tasks: 3
  commits: 3
plan_head_before: 58501d814cfeeb59ad01b7a0c4d540b0c048d68e
plan_head_after: badc83721cc1868d74bcedf1f2560a0dc4f28304
commits: 3

tech-stack:
  added: []
  patterns:
    - "Generate compares the normalised .kicad_pro with the project the ticks come from before any write; a difference reads and stops"
    - "A tick read that waits for a scan is consumed in _finish_scan, which every worker ends in"

key-files:
  created: []
  modified:
    - kicad_lib_manager/kicad_project.py
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_kicad_project.py
    - tests/test_main_window_project.py
    - tests/test_main_window_migration.py
    - tests/test_help_dialog.py

key-decisions:
  - "A Generate with ticks that never came from a project (ticks_for is None) counts as another project and reads first (orchestrator decision 1, wider than the review's suggestion)"
  - "The pending tick read is consumed in _finish_scan, so a library rescan and a failed scan are covered; the existing branch in _on_scan_finished still runs first for a full scan so its log order is unchanged"
  - "A .kicad_pro path that is not a file resolves to MISSING with file set, even when its parent folder is missing or holds other projects"

requirements-completed: [TBL-03, TBL-04]

duration: 10min
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 09: Generate reads the ticks of its project first Summary

**Generate Tables compares the project it would write with the project the ticks come from and reads that project's ticks (writing nothing) when they differ; a pending tick read is consumed by any scan end; a typed missing .kicad_pro is a missing state instead of another project.**

## Performance

- **Duration:** 10 min
- **Started:** 2026-12-02T11:12:57Z
- **Completed:** 2026-12-02T11:23:00Z
- **Tasks:** 3
- **Files modified:** 8

## Accomplishments

- CR-01 closed: in `_on_generate`, right after `project = check.state` and before the start line, the normalised `project.file` is compared with `self._ticks_for`. When they differ (or no project was ever read), `_apply_project_ticks` and `_populate_tree` run, the warning `The ticks now come from the library lists of {Name}. Check them, then press Generate Tables again.` is logged (code `generate.ticks_changed`) and nothing is written or backed up. The migration Result view shows it as a warning through `_generate_outcome`. Generate on the project the ticks already come from writes at once as before.
- WR-01 closed: `_finish_scan` (where every worker ends) reads the ticks of a waiting pick when the flag is still set and the box holds a project, otherwise drops the flag. `_on_project_resolved` (non-project), `_on_project_failed` and a blank box clear the flag too.
- IN-05 closed: `resolve` returns MISSING with `file` set for a `.kicad_pro` path that is not a file; `state_line`, `state_note` and `check_write` (`generate.project_file_missing`, error) say `The project file {name} does not exist. Press Browse... and pick a KiCad project.`
- CLAUDE.md and the User Guide generating page describe the new Generate guard, the scan-end read and the missing project file.

## Task Commits

1. **Task 1 (tracer): Generate reads the ticks of the project it writes when they come from another project (CR-01)** - `17954f2` (fix)
2. **Task 2: pending tick read after any scan, typed missing .kicad_pro (WR-01, IN-05)** - `95232cb` (fix)
3. **Task 3: CLAUDE.md and the User Guide** - `badc837` (docs)

**Plan metadata:** the docs commit that carries this SUMMARY, STATE.md and ROADMAP.md.

_Note: tests were written first in each task and failed for the planned reason (the old behaviour wrote with the wrong ticks, left the flag set, fell back to another project) before the change; they are committed together with the change._

## Files Created/Modified

- `kicad_lib_manager/kicad_project.py` - `TICKS_CHANGED_TEXT`, `MISSING_FILE_TEXT`, the missing-file state in `resolve`, `state_line`, `state_note`, `check_write`
- `kicad_lib_manager/main_window.py` - the ticks comparison in `_on_generate`, `generate.ticks_changed` in `_generate_outcome`, the pending read in `_finish_scan`, the flag cleared in `_on_project_resolved`, `_on_project_failed` and the blank-box branch of `_resolve_project`
- `kicad_lib_manager/widgets/help_dialog.py`, `CLAUDE.md` - the user-facing and project description
- `tests/test_main_window_project.py` - 8 new tests (CR-01 x4, IN-05 x1, WR-01 x3), one existing test adjusted
- `tests/test_kicad_project.py` - gone-file state, line, note, check_write, remembered_projects
- `tests/test_main_window_migration.py`, `tests/test_help_dialog.py` - waits and claims

## Decisions Made

See key-decisions above. The plan's behaviour block predicted that tests in `tests/test_main_window.py` and `tests/test_checkout_warning.py` might need a second press; running them showed none do.

## Deviations from Plan

None - plan executed exactly as written.

### Existing tests that needed a change (not deviations)

- `test_typed_text_reaches_the_write` (typed folder, Generate at once): now presses Generate twice with a re-tick in between and asserts the first press writes nothing, as the plan's behaviour block says.
- `test_browse_picks_a_project_file`: waits for the pick's answer (the owner's real flow) before ticking and pressing Generate.
- `test_real_result_view_changes_the_destination_end_to_end` and `test_destination_changed_in_the_result_view_is_used_by_generate`: `_remember_project` sets the project at once but its ticks are read when the background answer arrives; both tests now wait for `_ticks_for` to name the picked project before Generate (a press before the answer is exactly the CR-01 case and now stops).

## Issues Encountered

None.

## Known Stubs

None.

## Threat Flags

None - no new network, auth or file-access surface; the changes only add refusals and an ordering check before an existing write.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for the remaining gap-closure plans. Gap 1 (CR-01), gap 2 (WR-01) and the IN-05 part of gap 8 are closed. Quick gate: 6075 passed, 4 skipped (within the skip budget), 43 corpus tests deselected.

## Self-Check: PASSED

- Commits `17954f2`, `95232cb`, `badc837` are ancestors of HEAD.
- All acceptance greps of the three tasks hold; the pre-publish scan was clean before each commit.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-02*
