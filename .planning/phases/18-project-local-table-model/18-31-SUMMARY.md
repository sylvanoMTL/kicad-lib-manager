---
phase: 18-project-local-table-model
plan: 31
subsystem: testing
tags: [gate, owner-check, a14, action-bar, gap-closure, tbl-03, tbl-04, tbl-05, tbl-06, tbl-07]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the fourth gap round code (18-30: A14, WR-01, IN-01..IN-04)
provides:
  - "The regression gate over 18-01..18-30: full suite, skip budget and pre-publish scan of tree and history, all green"
  - "A14 owner check: the owner looked at one picture of the real main window and passed it"
affects: [verify-work]

actuals:
  tokens: 0
  tasks: 3
  commits: 0
commits: 0
plan_head_before: 35ff7c60f0b64c6e3a8aa27d3c7b1679f3d6e914
plan_head_after: 35ff7c60f0b64c6e3a8aa27d3c7b1679f3d6e914

tech-stack:
  added: []
  patterns:
    - "Owner picture made off the desktop: start_window with --library-root and --scratch-root on scratch folders, an empty environment, WA_DontShowOnScreen and QWidget.grab(), the folder dialog replaced, a 90 s quit timer"

key-files:
  created: []
  modified: []

key-decisions:
  - "No source or test file changed in this plan: it is the gate and the owner look, so commits is 0 by design (docs-only)"
  - "The picture script takes the repository root as its one argument instead of finding it from its own place in the temp folder"

requirements-completed: [TBL-03, TBL-04, TBL-05, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "The whole build is green before the owner looks: full suite 6524 passed and 5 skipped, skip budget within 10 skips and above 5300 passed, pre-publish scan of tree and history clean"
    requirement: TBL-07
    verification:
      - kind: integration
        ref: "env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml"
        status: pass
      - kind: other
        ref: "env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300"
        status: pass
      - kind: other
        ref: "env/Scripts/python.exe scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file <deny terms file>"
        status: pass
    human_judgment: false
  - id: D2
    description: "A14: Rescan right after the green Import Part into Custom button, same height, normal look, nothing at the right end of the action bar, seen in a picture of the real window"
    requirement: TBL-04
    verification:
      - kind: automated_ui
        ref: "<temp>/kicad-libmgr-18-31/action-bar.png (bar geometry printed by make_picture.py)"
        status: pass
    human_judgment: true
    rationale: "A visual layout check: the owner looked at the picture and answered pass"

duration: 45min
completed: 2026-12-04
---

# Phase 18 Plan 31: Gate and A14 owner check Summary

**The build is green (6524 passed, 5 skipped, scan clean) and the owner passed A14 on one picture of the real main window: Rescan right after the green Import button, same height, nothing at the right end of the bar.**

## Performance

- **Duration:** about 45 min (the full run took 7 min 8 s of it)
- **Completed:** 2026-12-04
- **Tasks:** 3 (1 tracer, 1 auto, 1 owner checkpoint)
- **Files modified:** 0 in the repository (this SUMMARY and the tracking files only)

## Accomplishments

- Task 1, the gate. `pytest --full -q -p no:cacheprovider --junitxml=junit.xml`: **6524 passed, 5 skipped, 0 failed, 0 errors, 43 deselected** in 427.93 s, exit 0. The 43 deselected are the `corpus` tests (`KICAD_TEST_CORPUS` not set). The 5 skips are one manual-UAT opt-in (`KICAD_IMPORT_UAT_DIR`), three symlink refusals of this Windows account (`WinError 1314`) and one real-KiCad-config opt-in (`KICAD_TEST_REAL_CONFIG`). `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` printed `skip budget: 6524 passed, 5 skipped (max 10), 0 failed, 0 errors`, exit 0. `scripts/prepublish_scan.py --tree --history` with the owner's deny lists printed `prepublish_scan: clean (678 files, 1884 blobs, 554 commits)`, exit 0.
- Task 2, the picture. Made with the real Windows fonts in a window never shown on the desktop. The script `make_picture.py` ran from the repository root. It built a scratch collection with the tests' `make_collection` plus `tests/fixtures/sexpr/lf.kicad_sym` as `Atomic_Device`, replaced `QFileDialog.getExistingDirectory`, armed a 90 s quit timer and called `startup.start_window(["kicad_lib_manager.py", "--library-root", <lib>, "--scratch-root", <scratch>], {})` with an empty environment. It set `WA_DontShowOnScreen`, resized to 1100x750, waited for the start scan and saved `window.grab()`. No button was pressed and KiCad was not started. Everything (script, scratch collection, scratch root, picture) is in `<temp>/kicad-libmgr-18-31/` and nothing is in the repository.
- Bar geometry the script printed (bar coordinates): `_import_bar_button x=0 y=0 w=191 h=36`; `_rescan_btn x=197 y=0 w=81 h=36`; bar width 1082, height 36. Rescan starts 6 px right of the green button's right edge (limit 12 px), the two heights are equal, and the free space right of Rescan is 1082 - 278 = 804 px (limit: more than a third of the bar).
- Task 3, the owner look. The owner answered **pass** ("all good") on `<temp>/kicad-libmgr-18-31/action-bar.png`: the green "+ Import Part into Custom..." is on the left, Rescan follows it at the same height in its normal grey look, and the right end of the bar is empty. The greyed Generate Tables, Select All, Deselect All and tick boxes in the picture (no KiCad project picked) are expected and were not part of the check. Nothing from 18-29 was checked again. No gap is recorded for `/gsd-verify-work`.

## Task Commits

No task of this plan changes a source file, so none has a commit of its own (`commits: 0`, docs-only). The code of the round is in the 18-30 commits (A14, WR-01, IN-01..IN-04).

**Plan metadata:** the docs commit that holds this SUMMARY, STATE.md, ROADMAP.md and REQUIREMENTS.md.

## Files Created/Modified

- `.planning/phases/18-project-local-table-model/18-31-SUMMARY.md` - this record

## Decisions Made

- None beyond the plan. The picture script takes the repository root as an argument so it does not guess the path from its own place in the temp folder.

## Deviations from Plan

None - plan executed exactly as written. (The picture script takes the repository root as one command-line argument; the plan put the root on `sys.path` without saying how the script finds it. This changes no outcome.)

## Issues Encountered

None. The full run was moved to the background by the tool after 180 s and finished normally; the result was read only after it ended.

## Known Stubs

None.

## Threat Flags

None. The picture run stayed inside its scratch folders (T-18-83), nothing was written into the repository (T-18-82: the verify's `git status` check on PNG and script files was empty) and this SUMMARY holds placeholders only (T-18-84).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The fourth gap round of Phase 18 is closed: the gate is green and A14 is passed by the owner. Phase 18 is ready for `/gsd-verify-work`; no open gap comes from this plan.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-04*

## Self-Check: PASSED

- Gate chain recorded above: all three commands exited 0.
- `git status --porcelain --untracked-files=all -- '*.png' '*make_picture.py'` was empty after the picture was made.
- No task commit exists to verify; `plan_head_before` equals `plan_head_after`.
