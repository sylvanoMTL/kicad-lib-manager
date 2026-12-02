---
phase: 18-project-local-table-model
plan: 19
subsystem: phase-gate-and-owner-look
tags: [regression-gate, owner-look, rehearsal, scratch-root, gap-closure, a1, a2, a3, a4, tbl-03, tbl-04, tbl-05, tbl-06, tbl-07]
status: complete

requires:
  - phase: 18-project-local-table-model
    provides: the gap work of 18-09 to 18-18 (two boxes, Generate availability, honest log, dialogs for every refusal and warning)
provides:
  - The gate over the whole build (full suite, skip budget, pre-publish scan of tree and history) before the owner looked
  - The owner's confirmation of A1, A2, A3 and A4 on the real KiCad 10.0, with KiCad's real global lists byte-identical before and after
  - The follow-ups the owner asked for after the look, recorded for the next gap plan
affects: []

actuals:
  tokens: 6000
  tasks: 2
  commits: 0
plan_head_before: 5deaeb4404bcadef7deb16f5452944155801a361
plan_head_after: 5deaeb4404bcadef7deb16f5452944155801a361
commits: 0

tech-stack:
  added: []
  patterns:
    - "The owner look runs on scratch copies only: the app with --scratch-root, KiCad with KICAD_CONFIG_HOME on the scratch copy, and the folder typed in the box is the scratch settings folder; the real global lists are compared by hash and byte before and after"

key-files:
  created: []
  modified: []

key-decisions:
  - "No source file changed in this plan: the gate and the owner look found no failing step, so no gap commit was made; the owner's layout wishes and two findings are recorded as follow-ups for the next gap plan"

requirements-completed: [TBL-03, TBL-04, TBL-05, TBL-06, TBL-07]

coverage:
  - id: D1
    description: "The whole build is green before the owner looks: full run, skip budget and the pre-publish scan of tree and history"
    requirement: "TBL-03"
    verification:
      - kind: unit
        ref: "pytest --full; scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300; scripts/prepublish_scan.py --tree --history"
        status: pass
    human_judgment: false
  - id: D2
    description: "Started with --library-root and --scratch-root the main window shows the Library collection and KiCad project boxes, the --library-root sentence, no Change Folder button, Select All and Deselect All beside the Symbols heading, line A under the project box (A1)"
    requirement: "TBL-04"
    verification:
      - kind: manual
        ref: "owner look, step 2"
        status: pass
    human_judgment: true
  - id: D3
    description: "KiCad's scratch settings folder typed in the box greys out Generate Tables and Ctrl+G with the tooltip and the log holds no Existing sym-lib-table or fp-lib-table line (A2, A3)"
    requirement: "TBL-05"
    verification:
      - kind: manual
        ref: "owner look, step 3"
        status: pass
    human_judgment: true
  - id: D4
    description: "Generate Tables on the scratch project shows the Generate Tables dialog with the shadowing line about Atomic_LED, and the log holds the same line (A4)"
    requirement: "TBL-06"
    verification:
      - kind: manual
        ref: "owner look, step 4"
        status: pass
    human_judgment: true
  - id: D5
    description: "With the project open in KiCad, Generate Tables shows the Close this project in KiCad first dialog and the board lists keep their modification times (A4)"
    requirement: "TBL-07"
    verification:
      - kind: manual
        ref: "owner look, steps 5 and 6"
        status: pass
    human_judgment: true
  - id: D6
    description: "KiCad's real global sym-lib-table and fp-lib-table are byte-identical to the copy taken before"
    requirement: "TBL-03"
    verification:
      - kind: manual
        ref: "owner look, steps 1 and 7 (Get-FileHash and a byte comparison)"
        status: pass
    human_judgment: true

duration: owner look
completed: 2026-12-02
---

# Phase 18 Plan 19: The gate and the owner look Summary

The build is green (6445 passed, 5 skipped) and the owner confirmed on the real KiCad 10.0 the two boxes, Generate greyed out for KiCad's settings folder without misleading log lines, and the dialogs for the shadowing line and for a project open in KiCad, with KiCad's real global lists unchanged.

## Task 1: the gate (tracer)

The chained command passed, every part with exit 0:

| Check | Result |
|-------|--------|
| `pytest --full -q -p no:cacheprovider --junitxml=junit.xml` | 6445 passed, 5 skipped, 5 warnings in 337 s; 43 corpus tests deselected (no `KICAD_TEST_CORPUS`) |
| `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300` | 6445 passed, 5 skipped (max 10), 0 failed, 0 errors |
| `scripts/prepublish_scan.py --tree --history` with the owner's deny lists | clean (653 files, 1712 blobs, 486 commits) |

The 5 skips: the manual UAT scratch install (needs `KICAD_IMPORT_UAT_DIR`), three symlink-privilege skips (WinError 1314) and the real-config roundtrip (needs `KICAD_TEST_REAL_CONFIG=1`). No source file was written by this task; `junit.xml` is git-ignored.

## Task 2: the owner look (KiCad 10.0, rehearsal folder `<r>` = `<backup folder>\phase18-rehearsal`)

| Step | What | Result |
|------|------|--------|
| 1 | KiCad closed; real global lists compared with the 18-08 copy in `<r>\before` (checked by the orchestrator) | PASS: equal; no `<r>\before-1816` needed |
| 2 | App started with `--library-root <main checkout> --scratch-root <r>\scratch` | PASS: the two boxes as specified, the grey `--library-root` sentence, no Change Folder... button, Select All and Deselect All beside the Symbols heading |
| 3 | `<r>\scratch\kicad\10.0` typed in the box and confirmed | PASS: line A shows the amber KiCad-global sentence, Generate Tables and File > Generate Tables greyed out with the tooltip, no "Existing ... table found" lines |
| 4 | Generate Tables on the scratch project `board` | PASS: the `Generate Tables` dialog showed "KiCad's global lists also hold 1 of these libraries; this project uses its own row: Atomic_LED."; the log holds the same line |
| 5 | KiCad started with `KICAD_CONFIG_HOME` on the scratch copy, `board` opened, Generate Tables pressed | PASS on the third press (see below); the board lists kept their modification times throughout |
| 6 | KiCad quit, app closed | PASS |
| 7 | Real global lists compared with the copy (checked by the orchestrator) | PASS: same two hashes as step 1, byte-identical to `<r>\before` |

**Hashes of KiCad's real global lists (SHA-256), steps 1 and 7, equal (Get-FileHash):**

- `sym-lib-table`: `02a3bf609921966814ad99d31222568cbf813c92c789e1a246f78cd20393c47b`
- `fp-lib-table`: `a427ffcf96b0f639259f2ece87eb03535f8671e86ecae28122741070fc528350`

**Step 5 in detail.**

- First press, right after KiCad started: the dialog showed the check-failed text ("The app could not check whether KiCad has this project open..."). The lock was readable and belonged to this user and host, so the process list decided. `tasklist` most likely took longer than its 5 s timeout while KiCad was loading (the orchestrator measured 1.1 s afterwards). The outcome was safe: refused, nothing written.
- Second press: the owner had closed KiCad (the lock was removed 2 s before the press). Generate went ahead correctly, with both lists already up to date and not rewritten.
- Third press, with KiCad open and loaded: the dialog showed "Close this project in KiCad first: KiCad reads its library lists when it opens the project."

## Follow-ups for the next gap plan (not failures of this plan)

Owner layout decisions after the look:

- **a.** The Library collection box has no empty row: it holds the folder, the source sentence and warnings only when present.
- **b.** Import Part... becomes a small button on the Custom heading of the Symbols tree. The File menu entry, `Ctrl+I` and drag and drop stay.
- **c.** Rescan moves beside Select All and Deselect All. `Ctrl+Shift+R` stays.
- **d.** With no usable project in the box, the tick boxes, Select All and Deselect All are greyed out, with the tooltip "Pick a KiCad project first: the ticks are the libraries of that project." The trees still scroll and expand, show status, and keep the right-click Rescan this library.

Findings:

- The `kicad_process` `tasklist` timeout of 5 s is too short while KiCad loads. Use a longer limit or one retry (step 5, first press).
- The catalog licence page's plan-time refusals (KiCad open, no git, no free space, in `_on_planned` and `_on_kicad_planned`) have no dialog. This is the gap noted in 18-17.
- The `Change KiCad path variables?` offer followed a Generate that wrote nothing (already up to date). Check whether that is intended.
- The log line "Library folder: ... (set by --library-root)" still uses the old tag wording.

## Deviations from Plan

None - plan executed exactly as written. No source file changed, so there is no task commit; the plan's own output is this SUMMARY.

## Known Stubs

None.

## Threat Flags

None. T-18-51 (KiCad's real global lists written during the look) is mitigated: the app ran with `--scratch-root`, KiCad with `KICAD_CONFIG_HOME` on the scratch copy, and the hashes and bytes of steps 1 and 7 are equal. T-18-52 (workstation paths in the SUMMARY) is mitigated: placeholders only, and the pre-publish scan runs before the commit.

## Self-Check: PASSED

The gate counts above come from the run of this plan (junit.xml and the scan output); the plan made no commit of its own, so there is no commit to verify beyond the base `5deaeb4`, which is an ancestor of HEAD.
