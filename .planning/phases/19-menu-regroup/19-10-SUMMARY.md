---
phase: 19-menu-regroup
plan: 10
subsystem: testing
tags: [regression-gate, skip-budget, prepublish-scan, owner-check, menu-bar, pin-tick, unpin, gap-closure]

requires:
  - phase: 19-menu-regroup
    provides: 19-09 the Pin item's tick and the Unpin path (gap G-01), plus 19-01..19-08
provides:
  - The whole-phase regression gate after 19-09 (full suite, skip budget, pre-publish scan of tree and history), green
  - The owner's PASS on off-desktop pictures of the real Settings menu with Pin Atomic Libraries in KiCad... ticked and of the real Unpin question
  - Gap G-01 closed
affects: [verify-work]

actuals:
  tokens: 0
  tasks: 3
  commits: 0
plan_head_before: 527d51f89d0cb32d0fcf1ab14f537960061d2523
plan_head_after: 527d51f89d0cb32d0fcf1ab14f537960061d2523

tech-stack:
  added: []
  patterns:
    - "Owner layout check by pictures: real widgets on the native platform with WA_DontShowOnScreen and grab(), a scratch root and an empty environment, the modal box's exec replaced by a grab that answers nothing"

key-files:
  created: []
  modified: []

key-decisions:
  - "The owner accepts the ticked Pin item and the Unpin question as shown (G-01 closed)"

requirements-completed: [MENU-02]

coverage:
  - id: D1
    description: "The whole build is green after plans 19-01..19-09: full suite, skip budget and pre-publish scan of the tree and the history"
    requirement: "MENU-02"
    verification:
      - kind: integration
        ref: "env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml (6628 passed, 5 skipped)"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history (clean: 716 files, 2046 blobs, 617 commits)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The Settings menu shows a tick on Pin Atomic Libraries in KiCad... when every Atomic_ library of the project is pinned, and the Unpin question reads as Amendment 2 says, in pictures of the real app"
    requirement: "MENU-02"
    verification: []
    human_judgment: true
    rationale: "Layout and wording are judged by the owner on pictures; the owner answered PASS"

duration: about 45min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 10: Gate and owner check of gap G-01 Summary

**Full gate green after 19-09 (6628 passed, 5 skipped, skip budget OK, pre-publish scan clean) and the owner passed off-desktop pictures of the real Settings menu with the Pin item ticked and of the real Unpin question; gap G-01 is closed.**

## Performance

- **Duration:** about 45 min, most of it the full suite and waiting for the owner's answer
- **Completed:** 2026-12-04
- **Tasks:** 3 (Task 1 tracer, Task 2 pictures, Task 3 owner checkpoint)
- **Files modified:** 0 (no source file; the pictures and their script live outside the repository)

## Accomplishments

- Task 1 (tracer): `pytest --full -q` gave 6628 passed, 5 skipped, 43 deselected (the corpus marker), 5 warnings, in 363 s. `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` printed `6628 passed, 5 skipped (max 10), 0 failed, 0 errors`. `scripts/prepublish_scan.py --tree --history` with the owner's deny lists printed `prepublish_scan: clean (716 files, 2046 blobs, 617 commits)`. The 5 skips are the manual UAT scratch install (needs `KICAD_IMPORT_UAT_DIR`), three symlink tests (Windows refuses symlinks here) and the roundtrip corpus (needs `KICAD_TEST_REAL_CONFIG=1`).
- Task 2: two pictures made off the desktop (see below).
- Task 3: the owner looked at the two pictures and answered PASS.

## Owner check

**How the pictures were made (placeholders only).** A script in the system temp folder (`<temp>/kicad-libmgr-19-10/`: the script `make_picture.py`, a scratch collection `lib/`, a scratch KiCad project `project/`, a scratch root `scratch/` and the PNGs) was run from the repository root with the project venv on the native Windows platform (real fonts, theme and check mark), with QT_QPA_PLATFORM unset.

- Scratch data: `tests/collectionfixtures.make_collection` plus a copy of `tests/fixtures/sexpr/lf.kicad_sym` as `Atomic_Device.kicad_sym`; a project holding `proj.kicad_pro`, a `sym-lib-table` row `Atomic_Device` and an `fp-lib-table` row `Atomic_Footprints`; a scratch KiCad settings file `<scratch>/kicad/10.0/kicad_common.json` with `KICAD_LIB_GITHUB` and `CUSTOM_3DMODEL_DIR` already right (so no path-variable offer could come), `pinned_symbol_libs = ["power", "Atomic_Device"]` and `pinned_fp_libs = ["Atomic_Footprints"]` (the hand pin `power` shows that Unpin keeps it), and a scratch `eeschema.json` as the tests write it.
- Start: `startup.start_window` with `--library-root` and `--scratch-root` and an empty environment, so the real settings, saved scans, backups and KiCad's real settings were neither read nor written.
- Guards: `QFileDialog.getExistingDirectory`, `main_window.kicad_running` (an empty answer, so the process list is never read), `PathVarsDialog.exec`, `QMessageBox.exec` and the static `QMessageBox` boxes were replaced; a 90 s timer ends a stuck run; `WA_DontShowOnScreen` was set on the window, the menu and the box before `grab()`. No `popup()`, no button pressed, KiCad not started.
- Picture 1: the project was put in the KiCad project box, the Settings menu's `aboutToShow` read the tick, the script checked the Pin item was ticked, then grabbed the menu.
- Picture 2: the Pin item was triggered; the real step built the Unpin question; the replaced `exec` grabbed it and answered nothing, so the step read No.
- Script checks, all passed (exit 0): the item ticked before the menu picture; the question title, text start, both pin lines and default No as Amendment 2 says; `kicad_common.json` and `eeschema.json` byte-identical afterwards; no backup file; the Pin item still ticked; no other box or dialog recorded.

**The two pictures:** `settings-menu-ticked.png` (3015 bytes) and `unpin-question.png` (7666 bytes), in `<temp>/kicad-libmgr-19-10/`, outside the repository; `git status --porcelain --untracked-files=all -- '*.png' '*make_picture*.py'` is empty.

**The Unpin question as the script read it.** Title: `Unpin Atomic libraries in KiCad?`. Text: `These KiCad settings would change to unpin the Atomic_ libraries:`, then `Pinned symbol libraries: power, Atomic_Device -> power` and `Pinned footprint libraries: Atomic_Footprints -> (none)`, then `KiCad shows them after a restart. Change them?`. Buttons: Yes and No, No the default.

**Owner answer: PASS.** The ticked Pin item and the Unpin question are accepted as shown. No difference, so no new gap.

## Task Commits

No task made a commit: Task 1 and Task 3 write no file, and Task 2's output lives outside the repository by design.

**Plan metadata:** the docs commit of this SUMMARY with STATE.md, ROADMAP.md and REQUIREMENTS.md.

## Files Created/Modified

None in the source tree. This plan's only tracked output is this SUMMARY and the tracking files.

## Decisions Made

- The owner accepts the ticked Pin item and the Unpin question; gap G-01 is closed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Script folder cleanup keeps the script**
- **Found during:** Task 2
- **Issue:** the plan has the script delete the picture folder first, but the script itself lives in that folder.
- **Fix:** the script removes everything in `<temp>/kicad-libmgr-19-10/` except itself before building the scratch data. It also records the static `QMessageBox` boxes, and checks `eeschema.json` byte-identical, as extra guards.
- **Files modified:** none in the repository
- **Committed in:** not applicable

---

**Total deviations:** 1 (a script detail outside the repository, no code change)
**Impact on plan:** none.

## Issues Encountered

- The harness moved the full-suite command to the background after 180 s; its result was read only after it finished.
- The generic executor bundle was read up to its checkpoint text (line 400 of its length); the rest is generic text that this sequential plan on main does not use.

## Known Stubs

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 19 plans 01..10 are done; gap G-01 is closed. Next: `/gsd-verify-work 19`.

## Self-Check: PASSED

- The two pictures exist in the system temp folder; the repository holds no PNG or picture script.
- No task commits were made (`commits: 0`); `plan_head_before` equals `plan_head_after` (527d51f), as expected for a gate plan with no source change.
- The gate counts above are from this plan's own run.

---
*Phase: 19-menu-regroup*
*Completed: 2026-12-04*
