---
phase: 19-menu-regroup
plan: 08
subsystem: testing
tags: [regression-gate, skip-budget, prepublish-scan, owner-check, menu-bar, path-variables-dialog]

requires:
  - phase: 19-menu-regroup
    provides: 19-01..19-07 the five-menu bar, the Now / After path-variables dialog, the KiCad Path Variables item, the docs and in-app menu paths
provides:
  - The whole-phase regression gate (full suite, skip budget, pre-publish scan of tree and history), green
  - The owner's PASS on off-desktop pictures of the real menu bar, the five menus, the Library Folder submenu and both variants of the KiCad Path Variables dialog
  - Gap G-01 (a tick on Pin Atomic Libraries in KiCad... that unpins) recorded for a 19-09 gap plan
affects: [19-09, verify-work]

actuals:
  tokens: 0
  tasks: 3
  commits: 0
plan_head_before: d4c15bd75862eef845fac2ca45a28155efe30e7a
plan_head_after: d4c15bd75862eef845fac2ca45a28155efe30e7a

tech-stack:
  added: []
  patterns:
    - "Owner layout check by pictures: real widgets on the native platform with WA_DontShowOnScreen and grab(), a scratch root and an empty environment, nothing shown on the desktop"

key-files:
  created: []
  modified: []

key-decisions:
  - "The owner accepts the Würth consequence line wrapping in the Question dialog as it is"
  - "Pin Atomic Libraries in KiCad... gets a tick and a second click that unpins: planned as gap G-01, not built in this plan"

requirements-completed: [MENU-01, MENU-02, MENU-03]

coverage:
  - id: D1
    description: "The whole build is green after plans 19-01..19-07: full suite, skip budget and pre-publish scan of the tree and the history"
    requirement: "MENU-01"
    verification:
      - kind: integration
        ref: "env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml (6600 passed, 5 skipped)"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history (clean: 708 files, 2018 blobs, 609 commits)"
        status: pass
    human_judgment: false
  - id: D2
    description: "The menu bar (File / Libraries / KiCad / Settings / Help), each of the five menus, the Library Folder submenu and both variants of the KiCad Path Variables dialog look right in pictures of the real app"
    requirement: "MENU-02"
    verification: []
    human_judgment: true
    rationale: "Layout and wording are judged by the owner on pictures; the owner answered PASS"

duration: 84min
completed: 2026-12-04
status: complete
---

# Phase 19 Plan 08: Gate and owner check Summary

**Full gate green (6600 passed, 5 skipped, skip budget OK, pre-publish scan clean) and the owner passed off-desktop pictures of the five menus, the Library Folder submenu and both KiCad Path Variables dialog variants; one follow-up (a tick that unpins on Pin Atomic Libraries in KiCad...) is recorded as gap G-01.**

## Performance

- **Duration:** about 84 min, most of it waiting for the owner's answer
- **Started:** 2026-12-04T14:44:28Z
- **Completed:** 2026-12-04T16:08Z
- **Tasks:** 3 (Task 1 tracer, Task 2 pictures, Task 3 owner checkpoint)
- **Files modified:** 0 (no source file; the pictures and their script live outside the repository)

## Accomplishments

- Task 1 (tracer): `pytest --full -q` gave 6600 passed, 5 skipped, 43 deselected (the corpus marker), 5 warnings, in 363 s. `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` printed `6600 passed, 5 skipped (max 10), 0 failed, 0 errors`. `scripts/prepublish_scan.py --tree --history` with the owner's deny lists printed `prepublish_scan: clean (708 files, 2018 blobs, 609 commits)`. The 5 skips are the manual UAT scratch install (needs `KICAD_IMPORT_UAT_DIR`), three symlink tests (Windows refuses symlinks here) and the roundtrip corpus (needs `KICAD_TEST_REAL_CONFIG=1`).
- Task 2: nine pictures made off the desktop (see below).
- Task 3: the owner looked at the pictures and answered PASS.

## Owner check

**How the pictures were made (placeholders only).** A script in the system temp folder (`<temp>/kicad-libmgr-19-08/`, the script, a scratch collection `lib/`, a scratch root `scratch/` and the PNGs) was run with the project venv on the native Windows platform (real fonts and theme), with QT_QPA_PLATFORM unset. It built a scratch collection with `tests/collectionfixtures.make_collection` and one small symbol library, called `startup.start_window` with `--library-root` and `--scratch-root` and an empty environment, stubbed `QFileDialog.getExistingDirectory`, armed a 90 s quit timer and set `WA_DontShowOnScreen` on the window, every menu and both dialogs before `grab()`. No `popup()`, no `exec()`, no button pressed, KiCad not started, the real app settings and KiCad's real settings neither read nor written. The Libraries picture was made with the catalog count set to two so the longest item text `Library Catalog... (2 updates)` shows. The dialogs were filled with made-up rows only (a made-up collection folder, a made-up settings file, the catalog library Würth Elektronik owning `WE_3DMODEL_DIR`).

**The nine pictures:** `main-window.png`, `menu-file.png`, `menu-libraries.png`, `menu-kicad.png`, `menu-settings.png`, `menu-help.png`, `menu-library-folder.png`, `dialog-question.png`, `dialog-already-right.png`. They are in the system temp folder, outside the repository; `git status --porcelain --untracked-files=all -- '*.png' '*make_picture*.py'` is empty.

**Note (T-19-25).** The main-window picture shows the temp folder path (which holds the user name) in the Library collection box. This is acceptable because the pictures are seen by the owner only and never enter the repository (the git-status check above); this SUMMARY names the folder only as `<temp>/kicad-libmgr-19-08/`.

**Owner answer: PASS.** The menus, the Library Folder submenu and both dialog variants were accepted. The wrapping of the Würth consequence line in the Question dialog is accepted as it is.

## Owner feedback / follow-up

**G-01 (gap for a 19-09 gap plan, not implemented here).** The owner asks that **Pin Atomic Libraries in KiCad...** carries a tick, and that clicking it again unpins. Owner decisions:

- Unpin removes only the `Atomic_` pins; hand pins and the `MPN` / `Manufacturer` columns stay.
- The tick shows only when every `Atomic_` library of the picked project is pinned. A partial state shows no tick, and a click pins the rest.

This is a new behaviour (a checkable menu item with an unpin path), so it goes to a later Phase 19 gap round for `/gsd-verify-work` to carry.

## Task Commits

No task made a commit: Task 1 and Task 3 write no file, and Task 2's output lives outside the repository by design.

**Plan metadata:** the docs commit of this SUMMARY with STATE.md, ROADMAP.md and REQUIREMENTS.md.

## Files Created/Modified

None in the source tree. This plan's only tracked output is this SUMMARY and the tracking files.

## Decisions Made

- The owner accepts the Würth line wrap in the Question dialog.
- G-01 (tick and unpin on the Pin item) is deferred to a 19-09 gap plan.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Plan check too strict] 1 kB size check of Task 2**
- **Found during:** Task 2 (picture set)
- **Issue:** The automated check requires each picture to be larger than 1000 bytes. `menu-help.png` is 996 bytes: it is a 119 x 57 picture of a two-item menu (User Guide F1, a line, About).
- **Fix:** None needed in the app. The picture was viewed and is valid; the other eight pictures pass the size check and the repository git-status guard passes. The threshold was wrong for the smallest menu.
- **Files modified:** none
- **Verification:** the picture was opened and shows User Guide, F1 and About as specified; the owner passed it.
- **Committed in:** not applicable

---

**Total deviations:** 1 (a plan check threshold, no code change)
**Impact on plan:** none; the picture set is complete and accepted.

## Issues Encountered

- The generic executor bundle was read up to its checkpoint text (line 1300 of 2422); the rest is generic checkpoint, worktree-safety and example text that this sequential plan on main does not use.

## Known Stubs

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 19 plans 01..08 are done. The one open item is G-01 for a 19-09 gap plan; then `/gsd-verify-work 19`.

## Self-Check: PASSED

- The nine pictures exist in the system temp folder; the repository holds no PNG or picture script.
- No task commits were made (`commits: 0`); `plan_head_before` equals `plan_head_after` (d4c15bd), as expected for a gate plan with no source change.
- The gate counts above are from this plan's own run.

---
*Phase: 19-menu-regroup*
*Completed: 2026-12-04*
