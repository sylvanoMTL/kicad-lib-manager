---
phase: 18-project-local-table-model
plan: 25
subsystem: verification
tags: [regression-gate, owner-look, gap-closure, a7, a8, a9a, a10, tbl-03, tbl-04, tbl-05, tbl-06, tbl-07]
status: gaps_found

requires:
  - phase: 18-project-local-table-model
    provides: the second gap round 18-20..18-24 (moved buttons, locked ticks, dialog routes, process-list retry)
provides:
  - "The gate over 18-01..18-24: pytest --full, the skip budget and the pre-publish scan of tree and history, all green"
  - "The owner's look on KiCad 10.0 for A7, A8/A10 and A9a: six of seven steps passed, step 5 failed"
  - "Three new gaps for the next gap round: G1 (process list stalls while KiCad starts), G2 (action bar), G3 (greyed locked ticks)"
affects: [next gap round]

actuals:
  tokens: 0
  tasks: 1
  commits: 0
commits: 0
plan_head_before: d2f82971dabb1d454e4687f8522a658c061342b5
plan_head_after: d2f82971dabb1d454e4687f8522a658c061342b5

tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified: []

key-decisions:
  - "G2 (owner decision, replaces the A7 placement): Import Part... and Rescan move to their own slim action bar between the KiCad project box and the trees; Import Part into Custom... is a green filled button with a + sign on the left, Rescan is on the right, Select All and Deselect All stay at the Symbols heading, and the bar is always visible, also above the empty-collection page"
  - "G3 (owner decision): while the ticks are locked the check marks must look greyed (a disabled look); the library names and the status stay readable"
  - "G1 (planned fix): read the process image names with the Windows Toolhelp snapshot (ctypes CreateToolhelp32Snapshot, Process32FirstW, Process32NextW; names only, milliseconds, no subprocess); tasklist stays only as the fallback; the strict check keeps its None-on-failure meaning"

requirements-completed: []

coverage:
  - id: D1
    description: "The whole build is green before the owner looks: pytest --full, the skip budget on its junit file and the pre-publish scan of the tree and the history"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "pytest --full -q -p no:cacheprovider --junitxml=junit.xml"
        status: pass
      - kind: integration
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300"
        status: pass
      - kind: integration
        ref: "scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file ..."
        status: pass
    human_judgment: false
  - id: D2
    description: "Owner look steps 1, 2, 3, 4, 6, 7: KiCad's real global lists are unchanged, the buttons are where A7 put them and work, the ticks lock and unlock, the app and KiCad close cleanly"
    requirement: TBL-04
    verification: []
    human_judgment: true
    rationale: "Only the owner can drive the real app and the real KiCad 10; recorded below per step"
  - id: D3
    description: "Generate Tables right after KiCad starts says 'Close this project in KiCad first' and not the could-not-check sentence"
    requirement: TBL-03
    verification: []
    human_judgment: true
    rationale: "FAILED at owner step 5 (gap G1): tasklist stalled while KiCad started and both 5 s reads fell inside the stall"

duration: owner look
completed: 2026-12-02
---

# Phase 18 Plan 25: Regression gate and owner look on the second gap round Summary

**The build is green (6506 passed, 5 skipped, scan clean) and six of the seven owner steps pass on KiCad 10.0, but step 5 still shows the could-not-check box while KiCad starts, and the owner asked for two layout changes; all three go to the next gap round, and TBL-03..TBL-07 stay open.**

## Task 1: the gate (tracer, no commit)

Run at plan head d2f8297 (the tree was clean; nothing was written but the git-ignored junit.xml):

| Check | Result |
|-------|--------|
| `pytest --full -q -p no:cacheprovider --junitxml=junit.xml` | **6506 passed, 5 skipped**, 5 warnings, 400.60 s (0:06:40), exit 0 |
| Deselected | 43 tests marked `corpus` (set `KICAD_TEST_CORPUS` to run them) |
| `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` | 6506 passed, 5 skipped (max 10), 0 failed, 0 errors, exit 0 |
| `scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file ...` | clean (665 files, 1803 blobs, 524 commits), exit 0 |

The 5 skips: the manual UAT scratch install (needs `KICAD_IMPORT_UAT_DIR`), the corpus roundtrip over the real KiCad config (needs `KICAD_TEST_REAL_CONFIG=1`) and three symlink tests (this OS refuses a symlink without the privilege). The known timing-flaky `test_install_verify.py::test_elsewhere_real_stock` passed, so no rerun was needed.

## Task 2: the owner look (KiCad 10.0, everything on the scratch copies of `<r>`)

`<r>` is the rehearsal folder under `<backup folder>`; the app ran with `--library-root <main checkout> --scratch-root <r>\scratch`, KiCad with `KICAD_CONFIG_HOME` on `<r>\scratch\kicad`.

| Step | Result | Detail |
|------|--------|--------|
| 1. Real global lists equal the copy | PASS (checked by the orchestrator) | KiCad closed. `<KiCad config>\10.0\sym-lib-table` sha256 `02a3bf609921966814ad99d31222568cbf813c92c789e1a246f78cd20393c47b`; `fp-lib-table` sha256 `a427ffcf96b0f639259f2ece87eb03535f8671e86ecae28122741070fc528350`; both equal the copies in `<r>\before`. No `<r>\before-1825` needed. |
| 2. Library collection box, Rescan, Import Part... | PASS as built, new owner decision G2 | The box shows only the folder and the `--library-root` sentence, no empty row and no button. Rescan sits beside Select All and Deselect All and rescans. Import Part... on the Custom row opens the import window. The owner finds the button on the Custom row "not that visible" and decided on a different place (G2). |
| 3. Locked ticks without a project | PASS on behaviour, new owner decision G3 | With `<r>\scratch\kicad\10.0` in the box, a click on a tick changes nothing, Select All and Deselect All are greyed with the A10 tooltip, groups collapse and expand, and right-click Rescan this library works. The owner: "The ticks are not grayed." (G3). |
| 4. Pick board | PASS | The ticks change again after picking board. |
| 5. Generate Tables while KiCad loads | **FAIL** (G1) | The owner opened board in KiCad and pressed Generate Tables right after KiCad started. The box said "The app could not check whether KiCad has this project open. Close KiCad, then try again." (`CHECK_FAILED_TEXT`), despite the 18-24 retry. The files in `<r>\board` kept their modification times. |
| 6. Quit KiCad, close the app | PASS | |
| 7. Real global lists unchanged | PASS (checked by the orchestrator) | The real lists give the same two sha256 values as step 1 and are byte-identical to `<r>\before` (`cmp`); the board lists were untouched. |

KiCad's real global lists: before = after (same two hashes above). T-18-65 held.

## Gaps for the next gap round

**G1 (blocker, A9a not closed): the process list stalls while KiCad starts.** A probe read `tasklist` every 0.5 s while the owner restarted KiCad. Normal reads take 1.1 to 1.5 s. At KiCad's start one read timed out (more than 5 s) and the next took 2.2 s. `tasklist` queries each process and stalls while KiCad starts, so both 5 s reads of the 18-24 retry can fall inside the stall and the strict check gives None. With KiCad fully loaded the "Close this project in KiCad first" box was already confirmed in 18-19. Planned fix: read the process image names with the Windows Toolhelp snapshot (`ctypes` `CreateToolhelp32Snapshot`, `Process32FirstW`, `Process32NextW`: names only, milliseconds, no subprocess). Keep `tasklist` only as the fallback, and keep the None-on-failure meaning of the strict check (a failed snapshot also gives None after the fallback fails). Tests stub the snapshot reader; none starts a real tasklist.

**G2 (owner decision, replaces the A7 placement of Import Part... and Rescan).** Import Part... on the Custom row "is not that visible". The owner chose a slim action bar of its own between the KiCad project box and the trees:

- on the left, a coloured (green, filled, with a + sign) button **Import Part into Custom...**;
- on the right, **Rescan**;
- Select All and Deselect All stay at the Symbols heading;
- the bar is always visible, including above the empty-collection page.

The Custom row and heading buttons of 18-20 go away; the one `_import_part_action` keeps driving state, tooltip and status tip. The User Guide and CLAUDE.md say where the buttons are, and the 18-20 D6 check (size and place on real fonts) is replaced by the owner's look at the new bar.

**G3 (owner decision, A8 discretion reversed).** While the ticks are locked the check marks must look greyed (a disabled look), so the owner sees they cannot be clicked. The library names and the status stay readable (the rows stay enabled for selection, expand, collapse and the right-click menu). This answers the 18-21 D7 question.

These three are for `/gsd-verify-work` and a third gap round; no source file was changed in this plan.

## Deviations from Plan

None - the plan executed as written. Task 1 passed on the first run; Task 2 ran with the owner and its failing step is recorded as a gap, as the plan's acceptance criteria say.

## Authentication Gates

None.

## Known Stubs

None.

## Threat Flags

None. T-18-65 (KiCad's real lists written during the look) held: the hashes before and after are equal. T-18-66 (workstation paths in this summary) is mitigated by placeholders only and the pre-publish scan before the commit.

## Next Phase Readiness

Not ready to close Phase 18. Plan a third gap round for G1, G2 and G3, then repeat the owner look (step 5 above and the new action bar). TBL-03..TBL-07 are not marked complete again: step 5 failed.

## Self-Check: PASSED

- Plan head d2f8297 unchanged by this plan (commits: 0); the gate files and the scan ran on it.
- The gate counts above are from the run output and `junit.xml` (git-ignored).
- No workstation path, user name, computer name or e-mail address is in this file.
