---
phase: 17
review: 17-REVIEW.md
titles: json
findings:
  - id: WR-01
    severity: warning
    disposition: open
    title: "`kicad_running_strict` answers \"KiCad is closed\" when the process list command fails"
  - id: WR-02
    severity: warning
    disposition: open
    title: "A package zip with no library folder is accepted; Add records a package with nothing in it and Update deletes the installed libraries"
  - id: WR-03
    severity: warning
    disposition: open
    title: "KiCad-way Remove uses an unvalidated identifier as a path and has no containment check"
  - id: WR-04
    severity: warning
    disposition: open
    title: "Undo failures are ignored by Add and Update, which can leave KiCad's folder and record disagreeing, or lose the installed copy"
  - id: WR-05
    severity: warning
    disposition: open
    title: "Killing a process tree by PID without checking the child is still the process that was started"
  - id: WR-06
    severity: warning
    disposition: open
    title: "Path-variable name rule is a deny-list that misses loader and library variables KiCad would export"
  - id: WR-07
    severity: warning
    disposition: open
    title: "An exception while following up a catalog job leaves the main window permanently \"finishing\""
  - id: IN-01
    severity: info
    disposition: open
    title: "`_Job.dropped` is written but never read; an abandoned download is left behind"
  - id: IN-02
    severity: info
    disposition: open
    title: "Comment in `validate.py` says the catalog never reads KiCad's add-on folder"
  - id: IN-03
    severity: info
    disposition: open
    title: "`os.path.isjunction` is used unguarded in new code, guarded elsewhere"
  - id: IN-04
    severity: info
    disposition: open
    title: "The path-variable rules exist in two copies"
  - id: IN-05
    severity: info
    disposition: open
    title: "Local variable shadows the module function `folder_id`"
  - id: IN-06
    severity: info
    disposition: open
    title: "KiCad's patch level is taken as 0 when judging `kicad_version`"
  - id: IN-07
    severity: info
    disposition: open
    title: "`wurth_to_catalog.py` treats an unreadable process list as \"KiCad is not running\""
  - id: IN-08
    severity: info
    disposition: open
    title: "Invisible byte-order-mark character in source"
  - id: IN-09
    severity: info
    disposition: open
    title: "A deselected library's table entry is treated as \"moved\" to a different library of the same nickname"
  - id: IN-10
    severity: info
    disposition: open
    title: "Redundant `AttributeError` guard in `_drops_empty_staging`"
open: 17
total: 17
recorded: 2026-12-01T11:38:05.891Z
---

# Phase 17: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| WR-01 | warning | open | - |
| WR-02 | warning | open | - |
| WR-03 | warning | open | - |
| WR-04 | warning | open | - |
| WR-05 | warning | open | - |
| WR-06 | warning | open | - |
| WR-07 | warning | open | - |
| IN-01 | info | open | - |
| IN-02 | info | open | - |
| IN-03 | info | open | - |
| IN-04 | info | open | - |
| IN-05 | info | open | - |
| IN-06 | info | open | - |
| IN-07 | info | open | - |
| IN-08 | info | open | - |
| IN-09 | info | open | - |
| IN-10 | info | open | - |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
Re-running the gate keeps every row it can. A row the current review no longer reports is kept and its Source cell flagged, so a finding does not leave this record silently. ONE exception: when a finding id is REUSED by a different finding, the earlier decision cannot keep a row — the id is taken — and it is dropped. A RECORDED decision (anything but `open`) is named on the console when that happens; a row still at `open` is replaced silently, because `open` records no decision to lose.
