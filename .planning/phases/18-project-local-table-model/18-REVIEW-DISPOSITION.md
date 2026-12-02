---
phase: 18
review: 18-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "A message box shown from inside `dropEvent` holds the drag source (Explorer) until it is closed"
  - id: WR-02
    severity: warning
    disposition: open
    title: "Path-variable dialogs started from the catalog window open over the main window, not over the catalog window"
  - id: WR-03
    severity: warning
    disposition: open
    title: "A second \"KiCad Path Variables\" box opens after every Generate Tables and new-library Install Part on a machine where the step cannot run"
  - id: WR-04
    severity: warning
    disposition: open
    title: "A failed \"Discard Download\" or \"Keep Current Version\" is logged as an error with no dialog"
  - id: IN-01
    severity: info
    disposition: open
    title: "Missing space in the User Guide sentence about refused switches"
  - id: IN-02
    severity: info
    disposition: open
    title: "`_ticks_for` is not reset when the library folder changes"
  - id: IN-03
    severity: info
    disposition: open
    title: "Two projects of one name can still read the same in the box"
  - id: IN-04
    severity: info
    disposition: open
    title: "Each outcome dialog stays behind as a hidden child of its parent window"
  - id: CR-01
    severity: critical
    disposition: deferred
    title: "A typed or pasted project is written with the previous project's ticks (Ctrl+G does not confirm the box)"
  - id: IN-05
    severity: info
    disposition: deferred
    title: "A typed `.kicad_pro` that does not exist silently resolves to another project"
open: 8
total: 10
recorded: 2026-12-02T15:16:12.519Z
---

# Phase 18: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| WR-03 | warning | open | - |
| WR-04 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| CR-01 | critical | deferred | to the Phase 18 gap-closure plans (with the owner-check findings) (not in the current review) |
| IN-05 | info | deferred | to the Phase 18 gap-closure plans (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
