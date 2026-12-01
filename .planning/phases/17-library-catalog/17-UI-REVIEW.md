# Phase 17 - UI Review

**Audited:** 2026-12-01
**Baseline:** 17-UI-SPEC.md (approved) with the Qt Widgets token set in kicad_lib_manager/widgets/theme.py
**Screenshots:** NOT captured - desktop Qt app, code-only audit (no dev server, GUI not started)
**Interaction captures:** off (workflow.ui_interaction_capture is false)

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Copy matches the spec almost verbatim; "git" is still user-facing in two catalog_pages.py strings, against the plain-language rule |
| 2. Visuals | 3/4 | Layout follows the spec shell (header, strips, list, detail pane, job strip); visual hierarchy not verifiable without a render |
| 3. Color | 3/4 | Accent reserved as specified, but a disabled-button style hard-codes two hex values outside theme.py |
| 4. Typography | 3/4 | Only 9pt body, 10pt heading (HEADING_PT) and Consolas mono are used; no setPointSize outside the spec sizes |
| 5. Spacing | 3/4 | Spacing is taken from theme SP_* tokens; the destructive button stylesheet sets min-height 12px, which conflicts with the 28px control minimum |
| 6. Experience Design | 3/4 | Busy, refusal, offline, missing Git, unreadable record and Stop-the-job states are all coded; focus order, Esc and Keep Library default are not verified by reading |

**Overall: 18/24**

---

## Top 3 Priority Fixes

1. **"git" appears in user-facing text** - the plain-language rule (owner feedback, binding) forbids git command and option names in the UI; the copy `so git does not treat the downloaded libraries as part of your collection` appears in the Add preview - user impact: the owner's explicit rule is broken on the one page where a user reads the .gitignore row - fix: reword to `so the downloaded libraries are not treated as part of your collection` in catalog_pages.py (lines 97 and 100), and reword the same sentence in 17-UI-SPEC.md so the contract and the code agree.
2. **Disabled Remove-style button colours are literals outside the theme** - catalog_pages.py line 290 (`destructive_button_qss`) hard-codes `#E1E1E1` and `#595959` - user impact: none on a single theme, but the contract says no colour is added outside theme.py and a theme change would leave this button behind - fix: add the two values as tokens in theme.py (or derive them from QPalette) and reference them from destructive_button_qss.
3. **Destructive button min-height may override the 28px control minimum** - catalog_pages.py lines 288-289 set `min-height: 12px` in the stylesheet, while the other buttons of the page call `setMinimumHeight(CONTROL_HEIGHT)` - user impact: the Remove Library button may render shorter than its neighbours and below the 28px rule in 17-UI-SPEC.md (Spacing, interactive controls) - fix: set `min-height` to the CONTROL_HEIGHT value (28px) or drop the stylesheet min-height and rely on setMinimumHeight, then check the page in a real run.

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)

- Strings checked against the spec's copy: status texts (`Not installed`, `⚠ Update available`, `✖ Problem: folder missing`, `⚠ Problem: not in the catalog`, `Cannot be added yet`) in kicad_lib_manager/widgets/catalog_dialog.py lines 73-115 match UI-SPEC.md Status table.
- Search, Check for Updates, Add by URL..., Remove This Library, Keep Library, Stop the current job?, Keep Working and the refresh text (`Refreshing the library list after {verb} {name}. Large libraries can take a minute.`, refresh_overlay.py line 14) match the spec.
- Plain-language rule: no SPDX code, no Python identifier, no KICAD<n>_3RD_PARTY in user text. Exception found: `git` appears in the Add preview row text (catalog_pages.py lines 97 and 100). The UI-SPEC copy contains the same word, so this is a contract conflict as well as a code deviation.
- `catalog.json` is shown by name where the user must commit it; this is allowed by the spec.
- Help page `catalog` (help_dialog.py lines 568-584) exists and names the menu entry with its count example. It was not checked line by line against the spec outline.
- Remaining check (not done here): the Remove confirmation and the Stop dialog copy were checked only by name, not by full text.

### Pillar 2: Visuals (3/4)

- Window shell follows the spec: header with Heading and Help tool button, path line as an elided Mono label (catalog_dialog.py lines 583-607), toolbar, list stack, detail pane, job strip, Close.
- Minimum sizes are coded (catalog_dialog.py `WINDOW_MINIMUM`, `LIST_MINIMUM_HEIGHT`, `PANE_MINIMUM_HEIGHT = 200`), matching the spec's 760 x 520 minimum and 200 px detail minimum.
- The list is the only Base-coloured block in the idle view and the only coloured text is in the Status cells, as specified (`tree.setRootIsDecorated(False)`, single selection, header clicks disabled).
- Not verified: the spec's focal-point and 45/55 split are visual results. A render is needed to confirm them.

### Pillar 3: Color (3/4)

- Semantic colours come from theme.py tokens: AMBER, ERROR, SUCCESS, MUTED, LINK, SURFACE, BORDER, AMBER_TINT (catalog_dialog.py lines 687-697, 1619; catalog_pages.py lines 274-280, 590).
- Accent is applied only to primary buttons through PRIMARY_BUTTON_QSS (catalog_dialog.py lines 911, 1437; catalog_pages.py line 757), so the accent is not spread beyond the spec's list.
- Deviation: catalog_pages.py line 290 hard-codes `#E1E1E1` and `#595959` in the disabled state of the destructive button. The contract says no colour is added outside theme.py.
- The Remove confirm button uses ERROR fill with white text, as specified (catalog_pages.py line 1640).

### Pillar 4: Typography (3/4)

- Body text uses the system default size; no setPointSize call in the catalog widgets except `font.setPointSize(theme.HEADING_PT)` (catalog_pages.py line 265) and `HEADING_PT` in refresh_overlay.py line 91, which are the spec's Heading size.
- Mono text is used for paths and commit ids as specified (the Consolas family is set through MONO_FAMILY).
- Bold is only on the heading and on primary and destructive buttons, as the spec allows.
- Not verified: that every Mono element listed in the spec (licence text box, `.gitignore` line, path variable names) uses MONO_FAMILY; a grep found the family set in the shared helpers, not in every label.

### Pillar 5: Spacing (3/4)

- Margins and spacing use the theme SP_* tokens throughout (catalog_dialog.py lines 583-604, 628-647, 754-770; catalog_pages.py lines 400-403, 535-560, 644-684).
- Literal zeros are used for container margins, which the spec allows.
- Deviation: the destructive button stylesheet sets `padding: 8px 16px` (on-scale) and `min-height: 12px` (off the 28px control minimum that the spec requires for buttons). See Top 3 Fix 3.
- `SP_XL * 2` is used as a search-field minimum width (catalog_dialog.py line 635). It is on the 4-multiple scale (64px) but is not a declared spacing role; it is a width, so it is a minor note only.

### Pillar 6: Experience Design (3/4)

- State coverage found in code: busy state (catalog_pages.py `set_busy`, busy bar), refusal rows, offline line for the update check, missing Git strip (catalog_dialog.py `GIT_MISSING_TIP`), unreadable record strip, the `Stop the current job?` window-modal question (catalog_dialog.py lines 3214-3237, Keep Working as default), refreshing overlay (refresh_overlay.py), empty pane text, search no-match body (catalog_dialog.py line 71).
- Destructive action: Remove shows a confirm page with Keep Library as the default and no accent button (catalog_pages.py line 1640 and the Remove page); Ctrl+Return is reported in the code as never removing.
- Git-version strip: the warning (under 2.49.1) is amber and does not block (spec order 3). The refusal below 2.32 is a separate ERROR strip, which is a reasonable addition not in the spec.
- Not verified by reading: Tab order, Esc behaviour on review pages, Ctrl+Return on each page. These need an interactive run.
- Registry audit: not applicable (no shadcn components.json).

---

## Files Audited

- kicad_lib_manager/widgets/catalog_dialog.py
- kicad_lib_manager/widgets/catalog_pages.py
- kicad_lib_manager/widgets/refresh_overlay.py
- kicad_lib_manager/widgets/background.py (scanned for threading only; no UI styling)
- kicad_lib_manager/widgets/library_table.py (refresh and disabled-state wiring only)
- kicad_lib_manager/widgets/help_dialog.py (Library Catalog page, lines 568-584)
- kicad_lib_manager/main_window.py (CATALOG_TEXT, the update-count text at line 3043, the catalog open action at line 2846, the question helper at line 2405)
- kicad_lib_manager/widgets/theme.py (token reference, not changed)
- .planning/phases/17-library-catalog/17-UI-SPEC.md (contract, lines 1-404 read in full; the Remove, Reinstall, Busy rules and Log lines sections of the second half were not re-read for this review)

---

## Orchestrator check (2026-12-01)

Spot-check of the top fixes against the code, scores left as the auditor gave them:

- Fix 1 (the word "git" in `GITIGNORE_APPEND_TEXT` / `GITIGNORE_CREATE_TEXT`, `kicad_lib_manager/widgets/catalog_pages.py:96-101`): confirmed; the same wording is in 17-UI-SPEC.md, so a reword touches both.
- Fix 2 (disabled colours `#E1E1E1` / `#595959` in `destructive_button_qss`): low value as stated. The function copies `theme.PRIMARY_BUTTON_QSS` (`kicad_lib_manager/widgets/theme.py:28-32`), which carries the same two literals; `#595959` already exists as `theme.MUTED`. A token for the disabled fill would fix both buttons at once.
- Fix 3 (`min-height: 12px`): likely a false positive. With `padding: 8px 16px` the content height of 12px gives a 28px button, the same as `PRIMARY_BUTTON_QSS`; confirm in a render before changing anything.
