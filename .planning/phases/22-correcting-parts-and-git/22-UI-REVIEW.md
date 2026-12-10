# Phase 22 — UI Review

**Audited:** 2026-12-10 (HEAD e77c746)
**Baseline:** 22-UI-SPEC.md (findings of 22-REVIEW-UI.md and 22-REVIEW-UI-2.md, closed in plans 22-27 to 22-32, are not repeated)
**Screenshots:** not captured as a web app (PySide6 desktop app). The windows were rendered from the real widgets on made-up data by `scripts/guide/capture_pictures.py --png-out` into a scratch folder outside the repository: commit-changes-list, commit-changes-commit, history, undo-commit, remote, git-step, git-identity, replace-box, delete-question, part-deleted-result.
**Interaction captures:** off (no browser; interaction findings are code- or picture-derived)

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Plain and consistent; `Added · 1 rule` and the raw git output behind Show are the remaining jargon |
| 2. Visuals | 3/4 | Clear focal points; Part Deleted cuts the file name it should keep whole |
| 3. Color | 3/4 | No hardcoded hex in the phase's widgets; the step window's open `Hide` toggle is filled with the accent |
| 4. Typography | 3/4 | Sizes and weights match the contract; table header alignment differs between windows |
| 5. Spacing | 3/4 | Token-based; Undo question leaves a large void, Files deleted rows double-spaced |
| 6. Experience Design | 3/4 | Safe defaults everywhere; a disabled Commit shows its reason only in the strip, away from the button |

**Overall: 18/24**

---

## Top 3 Priority Fixes

1. **Part Deleted elides the file name** (WARNING) — `Custom/Footprints/Atomic_Footp…mm_LongPads.kicad_mod: Deleted` hides which footprint went, against the rule that a Files row keeps the file name whole and lets the folders give way — elide the folder part first (as the import's Files rows do) and drop the redundant `: Deleted` suffix inside a list already headed `Files deleted`.
2. **Step window `Hide` toggle uses the accent fill** (WARNING) — after a Push the expanded Show/Hide toggle is a filled blue button, a second accent beside the default Close, so it reads as the main action — style the checked `ListToggle` as plain (UI-SPEC Color: the bar chunk is the only accent of this window).
3. **`Added · 1 rule` in Commit Changes** (WARNING) — "1 rule" does not say "breaks 1 rule" to a non-programmer — `Added · breaks 1 rule` (and `breaks {n} rules`), here and in the main trees' form the spec borrows.

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)
- WARNING: Commit Changes status `Added · 1 rule` (commit_changes_dialog.py:859) is terse to the point of ambiguity; the amber reason row under it helps only once expanded (failing rows do start expanded).
- WARNING: The step window's Show box prints Git verbatim: `refs/heads/main:refs/heads/main [new branch]`, `Branch 'main' set up to track remote branch 'main' from 'origin'.` The spec allows Git output behind Show, but `ref`/`origin` are on its own jargon list; consider leaving the box closed by default after a success (it was open in the picture) or adding one plain line above it.
- Good: Undo question (`The undo is saved as a new commit, so the history stays complete ...`), Delete question, Remote lead and sign-in note, Git Name and Email privacy line are plain and name next steps.

### Pillar 2: Visuals (3/4)
- WARNING: Part Deleted, Files deleted row 2 cuts the file name (see Fix 1).
- WARNING: Replace box `What differs`: Footprint and 3D model rows have an empty Keep mine cell with no hint why they cannot be kept; a muted dash or tooltip would answer the question.
- Good: one clear focal point per window (history list, red Delete Part, green banner, result block); destructive and default buttons are distinct.

### Pillar 3: Color (3/4)
- 0 hardcoded `#rrggbb` in the nine phase widget modules (theme tokens only).
- WARNING: filled-accent `Hide` toggle in git_step_dialog (Fix 2).
- Note: Remote shows Save Remote (accent) plus Close (default, blue outline): matches the contract.

### Pillar 4: Typography (3/4)
- Sizes seen: body, 10pt bold headings, 12pt bold green banner only in Part Deleted, Consolas for paths and ids: as contracted.
- WARNING (minor): table headers are left-aligned in History and Commit Changes but centred in the Undo question, the Delete question and the replace table; pick one (left, matching the cells).
- Minor: the Part Deleted `Backup folder:` label is in Consolas with its path; only the path should be Mono.

### Pillar 5: Spacing (3/4)
- WARNING (minor): Undo question page leaves about 40% of the 900 x 560 History window empty between the note and the buttons; acceptable but the page could hold the commit's file list there.
- WARNING (minor): Part Deleted `Files deleted` rows are spaced about twice as far apart as the `Files kept` row in the same window.
- Badges/rows otherwise sit on the 4/8/16 grid; controls are at least 28 px.

### Pillar 6: Experience Design (3/4)
- WARNING: Commit Changes with a failing part shows Commit disabled with empty space above it; the reason lives in the strip at the top. A tooltip on the disabled Commit carrying the strip sentence would put the reason where the eye is.
- Good: Keep Commit / Keep Part / Keep Remote are default and the Esc answer; Delete is red and click-only; Undo is a page, not a modal box; the Remote form check is live and non-blocking.
- Note (process): re-rendering `remote.pic` produced a file different from the committed one (31,388 vs 31,718 bytes); the working copy was restored. Either the committed guide picture of Remote is stale or the capture is not byte-stable; re-run the capture for `remote` and compare before the release.

---

## Files Audited
- kicad_lib_manager/widgets/commit_changes_dialog.py, history_dialog.py, undo_commit_page.py, remote_dialog.py, git_step_dialog.py, git_identity_dialog.py, replace_box.py, delete_part_dialog.py, part_deleted_dialog.py
- scripts/guide/pictures.json; the ten pictures listed above, rendered to PNG outside the repository
- .planning/phases/22-correcting-parts-and-git/22-UI-SPEC.md
