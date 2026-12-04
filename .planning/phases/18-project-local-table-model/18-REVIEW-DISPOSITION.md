---
phase: 18
review: 18-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "A path-variable step keeps a window it started from that can be deleted before the step uses it, and the step then never ends"
  - id: IN-01
    severity: info
    disposition: open
    title: "Impossible-state guard on `plan.refusals` in `_notify_plan_refusals`"
  - id: IN-02
    severity: info
    disposition: open
    title: "`Source` enum values are now unused"
  - id: IN-03
    severity: info
    disposition: open
    title: "The module docstring of `kicad_process.py` says something `kicad_running()` does not do"
  - id: IN-04
    severity: info
    disposition: open
    title: "A dead call and a stray action in the action bar"
  - id: WR-02
    severity: warning
    disposition: deferred
    title: "Path-variable dialogs started from the catalog window open over the main window, not over the catalog window"
  - id: WR-03
    severity: warning
    disposition: deferred
    title: "A second \"KiCad Path Variables\" box opens after every Generate Tables and new-library Install Part on a machine where the step cannot run"
  - id: WR-04
    severity: warning
    disposition: deferred
    title: "A failed \"Discard Download\" or \"Keep Current Version\" is logged as an error with no dialog"
  - id: CR-01
    severity: critical
    disposition: fixed
    title: "A typed or pasted project is written with the previous project's ticks (Ctrl+G does not confirm the box)"
  - id: IN-05
    severity: info
    disposition: fixed
    title: "A typed `.kicad_pro` that does not exist silently resolves to another project"
open: 5
total: 10
recorded: 2026-12-04T11:52:18.340Z
---

# Phase 18: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| WR-02 | warning | deferred | to the next Phase 18 gap-closure plans (18-20 onward, with the 18-19 owner-look decisions A7-A9) (not in the current review) |
| WR-03 | warning | deferred | to the next Phase 18 gap-closure plans (18-20 onward, with the 18-19 owner-look decisions A7-A9) (not in the current review) |
| WR-04 | warning | deferred | to the next Phase 18 gap-closure plans (18-20 onward, with the 18-19 owner-look decisions A7-A9) (not in the current review) |
| CR-01 | critical | fixed | gap plan 18-09; the re-review (0dbda8c) confirms it fixed (not in the current review) |
| IN-05 | info | fixed | gap plan 18-09; the re-review (0dbda8c) confirms it fixed (not in the current review) |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
