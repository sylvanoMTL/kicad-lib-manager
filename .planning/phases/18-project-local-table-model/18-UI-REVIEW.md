# Phase 18 — UI Review

**Audited:** 2026-12-04
**Baseline:** `18-UI-SPEC.md` (approved 2026-12-01) including amendments 1-4 (A1-A14); amendment 4 (A14) wins where they overlap.
**Screenshots:** not captured (Qt desktop app, no dev server; code-level audit only, no offscreen render was run)
**Interaction captures:** off (`interaction_capture: false`; not a web app)

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Refusal, line A, Generate and read-back strings match the contract; the migration Result view and the dialog titles are not all traced to a contract row |
| 2. Visuals | 3/4 | Green Import Part button and blue Generate Tables are both filled primaries in one window, weakening the single focal point the contract declares |
| 3. Color | 3/4 | The contract reserves the 10% accent for one element; the main window now has two saturated filled buttons (green added by A11, not in the Color table) |
| 4. Typography | 3/4 | Bold is applied to the green Import Part button, but the contract says bold appears only on Generate Tables |
| 5. Spacing | 3/4 | Button heights are matched by sizeHint, but the project row height is derived from font metrics rather than the declared 4 px gap; ACCENT_BUTTON_QSS pads differently from PRIMARY_BUTTON_QSS |
| 6. Experience Design | 3/4 | State coverage is strong (disabled Generate with reason, locked ticks drawn greyed, refusal lines and dialogs); the dialog routing is not fully single-path |

**Overall: 18/24**

Scores are not averaged upward. Every pillar is 3 because each has a concrete deviation from the contract; none has a defect that breaks a user task, so no BLOCKER is recorded.

---

## Top 3 Priority Fixes

1. **Bold on the green Import Part button breaks the typography contract** — the contract allows bold only on Generate Tables, and a bold label adds weight that competes with it — Fix: in `kicad_lib_manager/widgets/theme.py`, remove `font-weight: bold;` from `ACCENT_BUTTON_QSS` (keep 400 weight, as the rest of the action bar).
2. **Two filled primary buttons compete for the focal point** — the contract names `Generate Tables` the one primary action of the phase (`18-UI-SPEC.md` Color section); the green button from A11 is authorised in A11 but a second solid colour in the same row dilutes it — Fix: either keep the green but drop its filled look (outline or the normal button style with a green text cue), or add a one-line amendment to the Color table naming the green as the second action-bar accent so the contract and the code agree.
3. **Dialog routing is not a single path** — A4 requires one overridable `MainWindow` method for every action-started dialog, and the done-with-a-warning switch (`notify.SHOW_DONE_WARNING_DIALOGS`) must cover them all — the migration Retry / Run anyway prompt builds its own `QMessageBox` (`kicad_lib_manager/widgets/migration_dialog.py:183`) and `import_dialog.py:1064` and `catalog_dialog.py:2862` call `notify.show_outcome` directly, so the switch cannot silence every warning dialog — Fix: route each direct call through one helper per window that checks the switch, or record in A4 which windows keep their own routing.

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)

Matches the contract:
- `kicad_lib_manager/kicad_project.py:42` `No KiCad project picked, so the library lists were not changed. Press Browse... and pick a project.` (Refusals row 1).
- `kicad_lib_manager/kicad_project.py:45`, `:46`, `:48`, `:52`, `:59`, `:60`: not-a-project, several-projects, missing folder, global folder, missing `.kicad_pro`, project-open refusals match the Refusals table and A2/A6 wording.
- `kicad_lib_manager/kicad_project.py:51` `No KiCad project is picked. Press Browse... to pick the project the library lists go into.` matches the migration note table.
- `kicad_lib_manager/main_window.py:204`, `:206`, `:207`: `Pick a KiCad project first: ...`, `Checking the folder...`, `Library lists are written into this KiCad project.` match.
- `kicad_lib_manager/main_window.py:2269`, `:2275`: read-back and no-lists lines match.
- `kicad_lib_manager/main_window.py:3453`, `:3458`: `Wrote the library lists of ...` and `already up to date` match.
- `kicad_lib_manager/table_generator.py:28`, `:29`: global folder and missing folder text match.
- `kicad_lib_manager/widgets/project_picker.py:5-6`: title `Pick a KiCad project` and filter `KiCad projects (*.kicad_pro)` match the Browse dialog table.
- `kicad_lib_manager/widgets/migration_dialog.py:121`: Next text matches.
- `kicad_lib_manager/widgets/backup_dialog.py:14`: global note matches.

Findings:
- WARNING: The `Library tables` row title is retained (`kicad_lib_manager/widgets/import_result.py:23`), which the contract keeps on purpose, but the migration row label and dialog titles (`Pin Atomic Libraries in KiCad`, `Generate Tables`, `Install Part`) were not each traced to a contract row in this audit, so their exact wording is unverified. The `Restoring Backups` and `Library Folder` help-page pointers were found (`kicad_lib_manager/widgets/help_dialog.py:1011`, `:1025`).
- The `Project library lists` h3 section exists (`kicad_lib_manager/widgets/help_dialog.py:342`) with the library-lists paragraph and the moving-over and add-ons paragraphs (`:394`, `:397`). The outline items 1-3 were not compared line by line against the contract.

### Pillar 2: Visuals (3/4)

- WARNING: The main window carries two solid primary buttons in one row band: the green `+ Import Part into Custom...` (`kicad_lib_manager/widgets/theme.py` `ACCENT_BUTTON_QSS`, `kicad_lib_manager/main_window.py:1103`) and the blue `Generate Tables` (`main_window.py:1061`, `PRIMARY_BUTTON_QSS`). The contract declares Generate Tables the single focal point of this phase. A11 authorises the green, but the visual hierarchy now has two competing solid targets.
- Positive: the Rescan button is placed after the green button at matching height (`main_window.py:1112`), as A14 asks, with no stylesheet.
- Positive: the project line and model line sit under the box as specified (`main_window.py:1076-1087`).

### Pillar 3: Color (3/4)

- WARNING: The Color table says the accent (`#0078D4`) is reserved for one element, the main window's Generate Tables. The code adds a second saturated filled button (`#107C10`, `theme.py` `ACCENT_BUTTON_QSS`) that is not in the Color table; A11 permits "a green" but does not state the 60/30/10 consequence.
- Positive: amber (`#8A5200`), error (`#CC0000`) and muted (`#595959`) are used through theme constants: `main_window.py:998`, `:1188`, `:1527`, `:1087`. No hardcoded hex in the phase's new labels.
- Positive: the tick-lock greying is drawn by the delegate in `kicad_lib_manager/widgets/library_table.py:44-86` (disabled palette group on the check box only), matching A12.

### Pillar 4: Typography (3/4)

- WARNING: `ACCENT_BUTTON_QSS` sets `font-weight: bold;` (`kicad_lib_manager/widgets/theme.py`). The contract (Typography section) says "Bold appears only on the existing `Generate Tables` primary button." The green Import Part button is bold, which is a second bold element.
- Positive: the project folder uses `QFont(MONO_FAMILY, MONO_PT)` (Consolas 9pt, `main_window.py:1076-1080`); line B uses body size with `PlainText` format. Only the two declared sizes are used in the phase's new elements.

### Pillar 5: Spacing (3/4)

- WARNING: The project row height is computed as `max(fontMetrics().height(), QFontMetrics(mono).height()) + 4` (`main_window.py:1083`), not the declared 4 px xs gap between lines A and B. The contract says about 40 px total; the derived value is font-dependent and was not measured.
- WARNING: The two primary buttons use different padding: `PRIMARY_BUTTON_QSS` `padding: 8px 16px`, `ACCENT_BUTTON_QSS` `padding: 8px 16px` (same) but Rescan has no style sheet and is set to the green button's `sizeHint().height()` (`main_window.py:1112`). Heights match by construction; the padding of Rescan is the native one. Acceptable, recorded for the owner.
- Positive: the action bar and project block use `setContentsMargins(0, 0, 0, 0)` and `SP_SM` spacing (`main_window.py:1086`, `:1116`), matching the scale.

### Pillar 6: Experience Design (3/4)

Strengths:
- Generate Tables and `Ctrl+G` are disabled with the matching tooltip for each reason (`main_window.py:1796-1840`, `_project_box_reason`, `_refresh_generate_controls`), per A2.
- The ticks are locked with the greyed check box look while no project is picked (`main_window.py:1842`, `library_table.py:44-86`), per A8 and A12.
- The read-back and no-lists info lines are logged with the contract's text (`main_window.py:2269`, `:2275`).
- `_question` and `_notify` route the dialogs; `notify.show_outcome` is called once in `main_window.py:3378`.
- The old `Existing ... table found` line is no longer logged on a box change (A3): no match for `_log_existing_tables` or `found at` in `main_window.py`.

Gaps:
- WARNING: The dialog routing rule (A4) says one overridable method shows every action-started dialog and the done-with-a-warning switch covers all of them. Three windows call `notify.show_outcome` directly (`widgets/import_dialog.py:1064`, `widgets/catalog_dialog.py:2862`), and the migration window has its own `QMessageBox` for Retry / Run anyway (`widgets/migration_dialog.py:183`). The switch therefore does not cover every done-with-a-warning dialog.
- WARNING: With Generate Tables disabled for a non-project folder (A2), the refusal sentence is no longer reachable by a press in that state. The log line for a refused press is produced only through typed text that is not yet confirmed (`_project_box_reason` returns `""` for unconfirmed text). This is consistent with the contract, but the refusal rows of the Refusals table for the disabled states are now shown only by the amber line A and the tooltip; the owner should confirm this is the intended reading of A2.

---

## Registry Safety

Not applicable: no shadcn, no component registry; PySide6 is the only dependency (`18-UI-SPEC.md` Registry Safety).

---

## Files Audited

- `.planning/phases/18-project-local-table-model/18-UI-SPEC.md`
- `.planning/phases/18-project-local-table-model/18-CONTEXT.md` (read by reference only)
- `kicad_lib_manager/main_window.py` (project box, action bar, generate state, read-back, notify routing)
- `kicad_lib_manager/widgets/theme.py` (colour, typography and button stylesheets)
- `kicad_lib_manager/widgets/library_table.py` (tick-lock delegate)
- `kicad_lib_manager/widgets/notify.py` (dialog routing)
- `kicad_lib_manager/widgets/project_picker.py` (Browse title and filter)
- `kicad_lib_manager/widgets/help_dialog.py` (User Guide section and pointers)
- `kicad_lib_manager/widgets/migration_dialog.py` (migration Result view copy, Retry prompt)
- `kicad_lib_manager/widgets/backup_dialog.py` (global folder note)
- `kicad_lib_manager/widgets/import_result.py` (Library tables row title)
- `kicad_lib_manager/widgets/catalog_dialog.py` (direct notify calls)
- `kicad_lib_manager/widgets/import_dialog.py` (direct notify call)
- `kicad_lib_manager/kicad_project.py` (shared refusal and line-A sentences)
- `kicad_lib_manager/table_generator.py` (global and missing folder sentences)

Not verified in this audit: rendered geometry (no offscreen render was run), the 900 x 600 long-text backstop, and the `18-29`/`18-31` owner looks, which the owner already passed.

## Orchestrator disposition (2026-12-04)

- **Top fix 1 (bold green button) and top fix 2 (two solid primaries):** not defects. The green, filled Import Part button is the owner's own request (A11, "color the import part button"), and the owner passed its look, bold text included, in the 18-29 and 18-31 owner checks. The single-focal-point rule of the original Color table is superseded by A11 for this one button. No change; the owner may still ask for plain-weight text.
- **Top fix 3 (dialog routing):** not confirmed. `SHOW_DONE_WARNING_DIALOGS` is checked inside `notify.show_outcome` itself (widgets/notify.py:47), so every caller passes through the switch, the import and catalog windows included. `migration_dialog.py:183` is the Retry / Run anyway / Cancel question for KiCad being open, not an outcome dialog. CLAUDE.md requires `MainWindow._notify` to be the only caller in `main_window.py`, which holds (count 1).
- **Row height and the refusal sentence reachable only through line A and the tooltip:** as A2 specifies (Generate greyed with line A's sentence as tooltip and status tip); no change.
