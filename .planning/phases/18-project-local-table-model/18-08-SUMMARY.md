---
phase: 18-project-local-table-model
plan: 08
subsystem: phase-gate
tags: [owner-check, kicad-10, project-tables, lock-file, scratch-root, full-suite, skip-budget, prepublish-scan]

requires:
  - phase: 18-project-local-table-model
    provides: the project-local table model, the shared project check, the project block under the toolbar, Install Part, Pin, Restore and the migration Result view (plans 18-01 to 18-07)
provides:
  - the green gate of Phase 18 (full suite, skip budget, pre-publish scan of the tree and the history)
  - the owner's confirmation with the real KiCad 10.0.7 that the project's rows win over a global row of the same nickname (TBL-03, TBL-07)
  - the owner's confirmation that an open project refuses Generate and that a lock left by a killed KiCad of the same user does not block once KiCad is closed (D-05, RESEARCH assumption A1)
  - proof that KiCad's real global lists stayed byte-identical during the rehearsal
affects: [19, gap plans of phase 18, verify-work]

actuals:
  tokens: 0
  tasks: 2
  commits: 0
plan_head_before: caac44443597c2a3530acec07a202164d0becd50
plan_head_after: caac44443597c2a3530acec07a202164d0becd50
commits: 0

tech-stack:
  added: []
  patterns:
    - "Owner rehearsal on scratch copies only: --scratch-root for the app, KICAD_CONFIG_HOME for KiCad, a hash and byte comparison of the real global lists before and after"

key-files:
  created:
    - .planning/phases/18-project-local-table-model/18-08-SUMMARY.md
  modified: []

key-decisions:
  - "Step 2 of the rehearsal was adapted: the real global sym-lib-table holds no Atomic_ row, so a scratch global row Atomic_LED pointing at a missing file was ADDED to the scratch copy instead of repointing Atomic_Device (the real lists were never touched)"
  - "Owner follow-ups (layout redo, findings 6a and 6b, a dialog for refusals, the Phase 19 Settings menu) are recorded as gaps for gap plans, not as failures of this plan's truths"

requirements-completed: [TBL-03, TBL-04, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "The whole build is green before the owner check: full suite, skip budget on its junit file, pre-publish scan of the tree and the history"
    verification:
      - kind: integration
        ref: "env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history"
        status: pass
    human_judgment: false
  - id: D2
    description: "KiCad 10.0.7 uses the project's library rows over a global row of the same nickname (TBL-03, TBL-07)"
    requirement: "TBL-03"
    verification: []
    human_judgment: true
    rationale: "Needs KiCad's own window; only the owner can drive it (18-VALIDATION Manual-Only row 1). Owner reported pass at step 8."
  - id: D3
    description: "An open project refuses Generate and a stale lock of the same user and host does not block (D-05, assumption A1)"
    requirement: "TBL-06"
    verification: []
    human_judgment: true
    rationale: "Needs KiCad's real lock file (18-VALIDATION Manual-Only row 2). Owner reported pass at steps 9, 10 and 11."
  - id: D4
    description: "KiCad's real global lists are byte-identical before and after the rehearsal"
    verification: []
    human_judgment: true
    rationale: "Hashes and fc.exe /b run by the owner on the real folder (step 12): equal."

duration: "about 12 min of executor time plus the owner check (2026-12-01 to 2026-12-02)"
completed: 2026-12-02
status: complete
---

# Phase 18 Plan 08: Owner check and phase gate Summary

**Phase 18 closes green: 6349 tests passed, and the owner confirmed with KiCad 10.0.7 that the project's rows win over global rows, that an open project refuses Generate and that KiCad's real global lists stay byte-identical.**

## Performance

- **Duration:** about 12 min of executor time (Task 1 gate 2026-12-01T18:20Z to 18:30Z), then the owner check, resumed 2026-12-02
- **Tasks:** 2 (Task 1 automated gate, Task 2 owner check)
- **Files modified:** 0 source files (this SUMMARY only)

## Accomplishments

- Task 1, the gate, passed before any owner step:
  - `pytest --full -q`: **6349 passed, 5 skipped, 4 warnings** in 334.01 s; **43 corpus tests deselected** (`KICAD_TEST_CORPUS` not set); 0 failed, 0 errors.
  - The 5 skips: the manual UAT scratch install (`KICAD_IMPORT_UAT_DIR`), three tests that need a symlink this account may not make, and the real-config round trip (`KICAD_TEST_REAL_CONFIG=1`).
  - `check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300`: "6349 passed, 5 skipped (max 10), 0 failed, 0 errors".
  - `prepublish_scan.py --tree --history` with the owner's deny lists: "prepublish_scan: clean (625 files, 1532 blobs, 420 commits)".
- Task 2, the owner check on a scratch KiCad project (KiCad **10.0.7**; the app ran with `--scratch-root <r>\scratch`, KiCad with `KICAD_CONFIG_HOME=<r>\scratch\kicad`): all 12 steps passed (below).

## Task Commits

No source file changed in this plan, so there is no task commit. The only commit is the plan metadata commit (this SUMMARY with STATE, ROADMAP and REQUIREMENTS).

## Owner check, steps 1 to 12

`<r>` is the rehearsal folder inside `<backup folder>`; `<KiCad config>` is KiCad's real 10.0 settings folder; `<main checkout>` is the library collection KiCad reads.

1. **PASS.** KiCad closed; the real global lists copied to `<r>\before`. `Get-FileHash` before:
   - sym-lib-table `02A3BF609921966814AD99D31222568CBF813C92C789E1A246F78CD20393C47B`
   - fp-lib-table `A427FFCF96B0F639259F2ECE87EB03535F8671E86ECAE28122741070FC528350`
2. **PASS (adapted).** The real global sym-lib-table holds no Atomic_ row (and there is no Atomic_Device library), so the orchestrator ADDED one scratch global row `Atomic_LED` -> `${KICAD_LIB_GITHUB}/Missing/Atomic_LED.kicad_sym` to the scratch copy only (CRLF kept; 313 rows).
3. **PASS.** Scratch project `board` created in `<r>\board` with KiCad 10 on the scratch config; KiCad quit.
4. **PASS.** The first log line names the scratch folder; the KiCad project box is empty with "Pick a KiCad project"; Generate Tables is greyed out; line B is shown; line A is hidden but keeps its height.
5. **PASS.** Browse picked `board.kicad_pro`; line A shows `board` and its folder; the log says "board has no library lists yet. Your Atomic_ libraries are ticked. Press Generate Tables to write them."
6. **PASS with findings.** Typing `<r>\scratch\kicad\10.0`: line A reads "⚠ KiCad's global library lists are not written. Pick a KiCad project."; Generate logged the same sentence as an error and wrote nothing. Findings 6a, 6b and 6c are in the gaps below.
7. **PASS.** The log shows "Generating the library lists of board (10 symbol and 1 footprint library)...", "Written sym-lib-table: preserved 0 external | added 10 from selection", the fp line (0 / 1), "Wrote the library lists of board: 10 symbol and 1 footprint library." and the amber "KiCad's global lists also hold 1 of these libraries; this project uses its own row: Atomic_LED." `<r>\board` holds sym-lib-table (10 rows) and fp-lib-table (1 row).
8. **PASS.** Preferences > Manage Symbol Libraries > Project Specific Libraries lists the 10 Atomic_ rows (`${KICAD_LIB_GITHUB}` resolved to `<main checkout>`). Atomic_LED's symbols listed and one placed although its scratch global row points at a missing file: KiCad 10 uses the project's row (TBL-03, TBL-07).
9. **PASS.** With board open: "Close this project in KiCad first: KiCad reads its library lists when it opens the project."; the list modification times were unchanged; `~board.kicad_pro.lck` present. The dialog request is a gap below.
10. **PASS.** After File > Exit (KiCad removed its locks): "sym-lib-table is already up to date; not rewritten", the fp line, "The library lists of board are already up to date: 10 symbol and 1 footprint library." and the shadowing line.
11. **PASS.** Task Manager Apps > End task closed KiCad cleanly (no lock left), so it was repeated with Details > kicad.exe > End process: `~board.kicad_pro.lck` stayed, no KiCad process ran, and Generate went ahead ("already up to date"). RESEARCH assumption A1 is confirmed: the app reads the user and host of the lock the same way KiCad writes them.
12. **PASS.** `Get-FileHash` after equals the hashes of step 1 for both files, and `fc.exe /b` against `<r>\before` says "no differences encountered" for both: KiCad's real global lists were never written.

## Decisions Made

- Step 2 was adapted as described above; the check it stands for (the project row wins over a global row of the same nickname that points at a missing file) was met with Atomic_LED.
- The follow-ups below are gap plans of the orchestrator, not failures of this plan's truths.

## Deviations from Plan

**1. [Adaptation of an owner step] Step 2 used an added scratch row**
- **Found during:** Task 2, step 2
- **Issue:** the plan repoints an Atomic_ library in the scratch copy, but the real global list holds none.
- **Fix:** the orchestrator added `Atomic_LED` to the scratch copy only; the same precedence is exercised.
- **Files modified:** none (scratch folder outside every repository)

**Total deviations:** 1 adaptation. **Impact on plan:** none; every truth was met.

## Gaps / follow-ups for verify-work

Owner findings and decisions from the check; each is handled as a gap plan by the orchestrator:

- **6a.** Typing the global folder logs, twice each, "Existing sym-lib-table found at <global folder> (313 entries, 242 managed) - external entries will be preserved on generate" and the fp line (111 / 26). It is misleading and duplicated (`_log_existing_tables`).
- **6b.** The owner wants Generate Tables and `Ctrl+G` DISABLED while line A shows an unusable folder, with the amber sentence as tooltip.
- **6c.** The owner wants line A directly under the project box.
- **9.** When Generate is refused because the project is open in KiCad, also show a dialog telling the user to close KiCad; a wider review of refusals and failures the user started should decide the same for the others.
- **Layout redo decided by the owner** (top of the main window): two stacked boxes, "Library collection" and "KiCad project"; the Change Folder button removed from the main window; the source tag replaced by a plain sentence; Select All / Deselect All beside the Symbols heading; line A under the project box.
- **Phase 19 input:** a Settings menu holding the library folder items, Set KiCad Footprint Path, a new KiCad path variables item and Pin Atomic Libraries.

## Issues Encountered

- The full run took 334 s and Bash moved it to the background after 180 s; it was waited for, not started twice.

## User Setup Required

None - no external service configuration required.

## Threat surface

Nothing new: no source file changed. T-18-25 (KiCad's real global lists written during the check) is mitigated and proven by step 12 (equal hashes and bytes). T-18-26 (workstation paths in the SUMMARY) is mitigated: placeholders only, and the pre-publish scan runs before the commit.

## Next Phase Readiness

Phase 18 has all 8 plans summarised. The gaps above feed `/gsd-verify-work` and the gap plans; the Settings menu is input for Phase 19.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-02*
