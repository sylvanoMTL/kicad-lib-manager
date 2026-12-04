---
phase: 18-project-local-table-model
plan: 29
subsystem: verification
tags: [gate, owner-look, gap-closure, a11, a12, a13, a14, tbl-03, tbl-04, tbl-05, tbl-06, tbl-07]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the Toolhelp process read (18-26, A13), the action bar (18-27, A11) and the greyed locked ticks (18-28, A12)
provides:
  - "the green regression gate of the third gap round: full suite, skip budget, pre-publish scan of tree and history"
  - "the owner's confirmation of A11, A12 and A13 on the real app and the real KiCad 10, with KiCad's real global lists unchanged"
  - "A14, a new owner layout request (Rescan beside the Import button), recorded for a fourth gap round"
affects: [18-VERIFICATION]

actuals:
  tokens: 0
  tasks: 2
  commits: 0
commits: 0
plan_head_before: 1952ca9e888bf9a984574d796912f7a72abb58de
plan_head_after: 1952ca9e888bf9a984574d796912f7a72abb58de

tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified: []

key-decisions:
  - "A14 (owner request, layout only): Rescan moves to the left of the action bar, right after the green Import button, at the same height, with nothing on the right; it is not part of this plan and goes to a fourth gap round"
  - "Owner feedback: future owner looks skip trivial re-checks that tests or earlier looks already cover"

requirements-completed: [TBL-03, TBL-04, TBL-05, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "The whole build is green before the owner looks: full suite, skip budget on its junit file, pre-publish scan of tree and history"
    verification:
      - kind: integration
        ref: "pytest --full, scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300, scripts/prepublish_scan.py --tree --history"
        status: pass
    human_judgment: false
  - id: D2
    description: "A11: the action bar (green + Import Part into Custom... on the left, Rescan on the right) sits between the KiCad project box and the trees; the Custom row and the Symbols heading carry no Import Part button and the heading no Rescan; Import opens the import window and Rescan runs the Loading Libraries scan to the end"
    requirement: TBL-04
    verification: []
    human_judgment: true
    rationale: "Owner look, step 2: pass"
  - id: D3
    description: "A12: with KiCad's scratch settings folder typed in the box the tick boxes of both trees look greyed, names, sources and status keep their colours, Generate Tables, Select All and Deselect All are greyed; picking board gives the normal tick boxes back and they change"
    requirement: TBL-03
    verification: []
    human_judgment: true
    rationale: "Owner look, steps 3 and 4: pass, with a screenshot"
  - id: D4
    description: "A13: with KiCad opening board and Generate Tables pressed while it loads, the box says the project is open in KiCad, never that the check could not be made, and the board's lists keep their modification times"
    requirement: TBL-05
    verification: []
    human_judgment: true
    rationale: "Owner look, step 5: pass"
  - id: D5
    description: "KiCad's real global sym-lib-table and fp-lib-table are byte-identical before and after the look"
    requirement: TBL-07
    verification: []
    human_judgment: false
    rationale: "Steps 1 and 7: Get-FileHash style hashes and a byte comparison against the copy, equal"

duration: about 30min of executor time, plus the owner look
completed: 2026-12-04
---

# Phase 18 Plan 29: Gate and owner look at A11, A12 and A13 Summary

**The third gap round closes green: 6519 passed and 5 skipped in the full run, the skip budget and the scan of tree and history clean, and the owner confirmed the action bar, the greyed locked ticks and the open-project refusal while KiCad loads on the real KiCad 10, with KiCad's real global lists untouched; the owner also asked for Rescan beside the Import button (A14, a fourth-round follow-up).**

## Performance

- **Duration:** about 30 min of executor time (the full gate took 7 min 45 s), plus the owner look
- **Completed:** 2026-12-04
- **Tasks:** 2 (a tracer gate, an owner checkpoint)
- **Files modified:** none (this SUMMARY and the tracking files only; no source file was written)

## Task 1: the gate

Run from the repository root with the project venv, on HEAD `1952ca9`.

| Check | Command | Result |
|-------|---------|--------|
| Full suite | `pytest --full -q -p no:cacheprovider --junitxml=junit.xml` | exit 0: **6519 passed, 5 skipped, 5 warnings in 465.82 s (0:07:45)**; 43 `corpus` tests deselected (`KICAD_TEST_CORPUS` not set) |
| Skip budget | `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` | exit 0: `skip budget: 6519 passed, 5 skipped (max 10), 0 failed, 0 errors` |
| Pre-publish scan | `scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file <deny list>` | exit 0: `prepublish_scan: clean (674 files, 1854 blobs, 545 commits)` |

- The three commands ran one after another with their own exit codes instead of one `&&` chain; all three exited 0.
- `tests/test_install_verify.py::test_elsewhere_real_stock` did not fail, so no rerun was needed. The win32 process-snapshot smoke test of 18-26 ran and was not skipped.
- The 5 skips: the manual UAT scratch install (`KICAD_IMPORT_UAT_DIR` not set), the round-trip corpus test that reads the real KiCad tables (`KICAD_TEST_REAL_CONFIG=1` not set), and three tests that need symlink privilege on Windows.
- `junit.xml` is git-ignored run output.

## Task 2: the owner look (KiCad 10.0, rehearsal copy in `<rehearsal>`)

The app ran with `--library-root <main checkout> --scratch-root <rehearsal>/scratch`; KiCad ran with `KICAD_CONFIG_HOME` on the scratch copy. Steps 1 and 7 were run by the orchestrator, steps 2 to 6 by the owner.

| Step | What | Result |
|------|------|--------|
| 1 | KiCad closed; real global `sym-lib-table` and `fp-lib-table` compared with the copy in `<rehearsal>/before` | PASS: byte-equal; hashes below |
| 2 | Action bar (A11) | PASS: between the KiCad project box and the trees, the green "+ Import Part into Custom..." on the left (text readable) and Rescan on the right; no Import button on the Custom row; only Select All and Deselect All at the Symbols heading; the import window opens; Rescan shows Loading Libraries and the scan ends. The owner then asked for a new layout, see A14 |
| 3 | Locked and greyed ticks (A12), KiCad 10.0 settings folder typed in the box | PASS (screenshot seen): the amber line "KiCad's global library lists are not written. Pick a KiCad project."; Generate Tables, Select All and Deselect All greyed; the tick boxes of both trees greyed; names, sources and status in their normal colours |
| 4 | Pick `board` | PASS: the normal look is back and the ticks change |
| 5 | Generate Tables pressed while KiCad opens `board.kicad_pro` (A13) | PASS: the `Generate Tables` box said "Close this project in KiCad first: KiCad reads its library lists when it opens the project." and never "The app could not check whether KiCad has this project open..."; `board`'s `sym-lib-table` and `fp-lib-table` kept their modification time (epoch 1796204402 for both, unchanged). One try was made; the owner agreed it was enough, so the optional second and third tries were not run |
| 6 | Quit KiCad, close the app | The owner closed the app; KiCad on the scratch config was still open when checked and the owner was asked to quit it. KiCad's own `~board.kicad_pro.lck` was present, which is expected: the app never writes, renames or deletes a lock |
| 7 | KiCad's real global lists unchanged | PASS: same hashes as step 1 and `cmp` against `<rehearsal>/before` equal for both lists |

**Global-list hashes (SHA-256, shortened), before and after, equal:** `sym-lib-table` `02a3bf60...c47b`, `fp-lib-table` `a427ffcf...8350`.

**A11, A12 and A13 are confirmed by the owner. KiCad's real global lists were not written.**

## Owner follow-up: A14 (new layout request, not a failure)

Nothing in A14 is a failure of A11's behaviour; it is a layout wish made while looking at step 2, and the owner picked it from a choice of layouts.

- **A14:** Rescan looks isolated at the right end of the action bar. Move it right after the green Import button, on the left of the action bar, at the same height, with nothing on the right.
- **Status:** recorded here as a follow-up for a fourth gap round (layout only). It is **not implemented in this plan.** It amends A11's placement of Rescan (CLAUDE.md "Action bar" bullet, the UI-SPEC amendment 3 and the tests that pin Rescan at the right end of the bar).

## Owner feedback for future looks

Future owner looks should skip trivial re-checks that tests or earlier looks already cover.

## Deviations from Plan

None - plan executed exactly as written. Two small departures that are not deviations of the code: the gate ran as three commands with their own exit codes instead of one chain, and step 5 was done once instead of three times because the owner agreed (the plan allows "if you agree").

## Auth Gates

None.

## Known Stubs

None.

## Threat Flags

None. T-18-75 is mitigated (the app ran with `--scratch-root`, KiCad with the scratch `KICAD_CONFIG_HOME`; step 7 shows the real lists byte-equal to the copy). T-18-76 is mitigated (placeholders only; the pre-publish scan of the tree and the history is clean).

## Next

The three gaps of 18-VERIFICATION.md (G1 to G3 of the 18-25 look) are closed on the real KiCad 10. A14 goes to the fourth gap round (or `/gsd-verify-work` for Phase 18).

## Self-Check: PASSED

The Task 1 logs show exit 0 for the full run, the skip budget and the scan; the owner's results are recorded for steps 1 to 7; HEAD is still `1952ca9` and no source file changed (the plan makes no code commit, so `commits: 0` is measured and legitimate).
