---
phase: 18
review: 18-REVIEW.md
titles: json
findings:
  - id: CR-01
    severity: critical
    disposition: deferred
    title: "A typed or pasted project is written with the previous project's ticks (Ctrl+G does not confirm the box)"
  - id: WR-01
    severity: warning
    disposition: deferred
    title: "`_ticks_pending` is never consumed after a per-library rescan or a failed scan"
  - id: WR-02
    severity: warning
    disposition: deferred
    title: "The off-thread project check is undone by synchronous disk access in the same handlers"
  - id: WR-03
    severity: warning
    disposition: deferred
    title: "`_prune_dest_items`, `_on_dest_existence` and `_dest_check` are dead in production (necessity)"
  - id: WR-04
    severity: warning
    disposition: deferred
    title: "Install Part refuses the Library tables row (and hides the Generate hint) for installs that need no list write"
  - id: IN-01
    severity: info
    disposition: deferred
    title: "`_remember_project` runs after a failed Generate"
  - id: IN-02
    severity: info
    disposition: deferred
    title: "`write_tables` and `add_library_entries` have no production caller"
  - id: IN-03
    severity: info
    disposition: deferred
    title: "Non-project paths are saved into the 10-slot recent history"
  - id: IN-04
    severity: info
    disposition: deferred
    title: "The pin action only checks that the box is non-blank"
  - id: IN-05
    severity: info
    disposition: deferred
    title: "A typed `.kicad_pro` that does not exist silently resolves to another project"
---

# Phase 18: Code Review Disposition

| Finding | Severity | Disposition | Source |
|---------|----------|-------------|--------|
| CR-01 | critical | deferred | to the Phase 18 gap-closure plans (with the owner-check findings) |
| WR-01 | warning | deferred | to the Phase 18 gap-closure plans |
| WR-02 | warning | deferred | to the Phase 18 gap-closure plans (also the owner's duplicated "Existing ... table found" log lines) |
| WR-03 | warning | deferred | to the Phase 18 gap-closure plans (remove the dead code and its tests) |
| WR-04 | warning | deferred | to the Phase 18 gap-closure plans |
| IN-01 | info | deferred | to the Phase 18 gap-closure plans |
| IN-02 | info | deferred | to the Phase 18 gap-closure plans (decide keep or remove) |
| IN-03 | info | deferred | to the Phase 18 gap-closure plans |
| IN-04 | info | deferred | to the Phase 18 gap-closure plans |
| IN-05 | info | deferred | to the Phase 18 gap-closure plans |

Dispositions: `open` (recorded, not yet triaged), `fixed`, `skipped`, `deferred`.
Set `deferred` by hand and put the reason in the Source cell; both are preserved. A `|` in the reason is kept as prose and escaped on the next run.
