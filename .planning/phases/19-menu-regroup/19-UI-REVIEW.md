# Phase 19 - UI Review

**Audited:** 2026-12-04
**Baseline:** 19-UI-SPEC.md (Amendments 1 and 2 win where they differ)
**Screenshots:** captured off-screen with Qt (`QT_QPA_PLATFORM=offscreen`, `grab()`) in `<temp>/kicad-libmgr-19-uireview/` (main window, the five menus, the Library Folder submenu, the Libraries menu with `(2 updates)`, four path-variables dialogs). The offscreen platform draws no glyphs (every character is a box, and loading Segoe UI did not change that), so the pictures prove geometry only: widths, heights, row counts, scroll bars, focus. Text content was audited from code and from the geometry read-outs. There is no dev server (desktop app).
**Interaction captures:** off (workflow.ui_interaction_capture is false; the app is not a web page). Interaction findings are code-derived and read from live widget state in the offscreen run.

---

## Pillar Scores

| Pillar | Score | Key Finding |
|--------|-------|-------------|
| 1. Copywriting | 3/4 | Menu, dialog and refusal text match the contract; the ticked Pin item's tip never says a click unpins |
| 2. Visuals | 3/4 | Menu layout and dialog focal point are as designed; pictures could not show real glyphs, and the Pin tick has no visible cue in the menu text |
| 3. Color | 4/4 | No new colour, no accent in the menu or the dialog; only the two muted lines use `MUTED` |
| 4. Typography | 4/4 | Only the lead is bold 10pt; Consolas for folders, variables and paths; no `setPointSize` on body text |
| 5. Spacing | 4/4 | 640 px dialog, 28 px header and rows, table stops at 6 rows with a vertical scroll bar, no horizontal one |
| 6. Experience Design | 3/4 | Safe default, busy rules and tick lock are sound; two accepted gaps (Pin tooltip, no route to the columns) remain |

**Overall: 21/24**

---

## Top 3 Priority Fixes

1. **WARNING: The Pin item does not say that it unpins** - A user who sees the ticked `Pin Atomic Libraries in KiCad...` and clicks it expects "already done", then gets the Unpin question. This was found in review (IN-02) and accepted as owner-approved, but it is the one place the new toggle is not self-explaining. Fix: while the item is ticked, set its tooltip and status tip to `Every Atomic_ library is pinned. Click to unpin them.`; keep the current tip while unticked.
2. **WARNING: After Pin or Unpin there is no menu route that sets only the MPN / Manufacturer columns** (IN-03, accepted) - once every pin is set the item only offers Unpin, so a project whose columns were removed cannot get them back from the menu. Fix: either tick the item only when pins and columns are both present (so a click pins again), or say in the User Guide's Pin section how to restore the columns.
3. **WARNING: Select All and Deselect All show the plain text as tooltip while enabled** - the contract says "status tip only". Qt falls back to the action text (`Select All`) as tooltip because no tooltip is set, so the tooltip repeats the label. Fix: set the tooltip to the status-tip sentence (`Tick every symbol library and the footprint libraries they link to`) or leave it empty by setting a single space, in `_refresh_tick_lock` for the enabled state.

---

## Detailed Findings

### Pillar 1: Copywriting (3/4)
- Menu titles read `File, Libraries, KiCad, Settings, Help`; the 27-entry layout is pinned by `tests/test_menu_regroup.py` (`LAYOUT`) and matches the UI-SPEC block entry for entry, with Open before New in Library Folder.
- Dialog copy is as specified: title `Change KiCad path variables?` / `KiCad Path Variables`, buttons `Change Variables` / `Keep Current Variables` / `Close`, grey lines, `not set`. A library called `A&B` is plain text (`Qt.TextFormat.PlainText`).
- The refusal sentences carry the caller's consequence (`so the path variables were not changed`, `so the Atomic libraries were not unpinned in KiCad`) per Amendments 1 and 2. A grep of `README.md`, `CLAUDE.md`, `kicad_lib_manager/` and `scripts/` finds no stale `File > Library Catalog`, `File > Restore Backup`, `File > Use KiCad's Folder` or `Change Folder` path.
- Finding (WARNING): the Pin item's tooltip stays `Pin ...` while ticked, so nothing in the menu says a click unpins (IN-02, accepted). Select All / Deselect All echo their own label as tooltip (see fix 3). `KiCad Path Variables...` tip is plain and matches the contract.

### Pillar 2: Visuals (3/4)
- Focal point of the dialog is the Variable / Now / After table, directly under the single bold lead; nothing competes. Question variant opens 640 px wide: collection rows 307 px tall, one catalog row 265 px, Already-right 259 px, seven rows 589 px. Heights come from content, so a one-row dialog is not padded.
- Header row and every body row measure 28 px; the table has no horizontal scroll bar in any variant; at 7 rows the vertical scroll bar appears and the table is 198 px (6 rows plus header, as specified).
- Menu widths: Libraries and Settings carry the 352 px minimum (`main_window.py:763-764`). In the offscreen run they opened at 533 px because the glyph-less font is wide; I could not confirm real-font clipping from pictures, and the geometry check found no text wider than its menu once fonts were counted. The overflow backstop of the UI-SPEC stays the evidence.
- Finding (WARNING): the Pin item is checkable (`main_window.py:874`); on Windows a ticked item shows a check in the left gutter, but an unticked one has only the empty gutter, so the toggle nature is visible only when it is already on. Pair this with fix 1.
- The picture limitation (no glyphs offscreen) means the owner's own look at the real menus remains the only check of kerning, shortcut alignment and the tick's drawing.

### Pillar 3: Color (4/4)
- No new constant in `theme.py`, no accent in the menus or the dialog; `Change Variables` is a plain button and is not the default, `Keep Current Variables` is. The two grey lines and `not set` use `MUTED` (`path_vars_dialog.py` stylesheet on the settings label, the note and the label). The error variant uses the standard critical or warning icon through `notify.show_outcome`.

### Pillar 4: Typography (4/4)
- One bold run only (the lead, `HEADING_PT` 10pt bold); body and menu text keep the platform size; folders, variable names, Now / After cells and the settings-file path use Consolas via `_mono_font()`. No second size or weight was found in the dialog module.

### Pillar 5: Spacing (4/4)
- Content margins `SP_MD` (16), block gap `SP_SM` (8), lead to folder and label to value `SP_XS` (4), minimum width 560 / opening 640, rows 28 px. No arbitrary value outside the declared tokens was found in `path_vars_dialog.py`.

### Pillar 6: Experience Design (3/4)
- Safe default confirmed live: `Keep Current Variables` has the focus in the Question variant, `Close` in the Already-right one; the tests pin Esc, Enter, Ctrl+Return and the close box (answer No, Ctrl+Return does nothing).
- The tick lock is one source of truth: `_refresh_tick_lock` sets both buttons and both menu actions from one list; in the scratch window (project picked) all four were enabled together. `KiCad Path Variables...` carries `_library_actions_busy`.
- Settings menu refreshes its Pin tick and library actions from `aboutToShow`; the Library Folder submenu has its own `aboutToShow` (`main_window.py:879-880, 941-942`). The review fixes landed (WR-01 to WR-06, IN-01): the Pin and Unpin step always clears its busy flag, the tick no longer reads the disk on the GUI thread on every open, the status message comes back timed.
- Finding (WARNING): IN-02 and IN-03 were accepted rather than fixed, see the priority fixes. IN-04 was only partly fixed: Unpin keeps the Pin gates by owner decision, with its refusals reworded.
- Registry audit: not applicable (no `components.json`).

---

## Files Audited
- `kicad_lib_manager/main_window.py` (menu build, tick lock, Pin tick)
- `kicad_lib_manager/widgets/path_vars_dialog.py`
- `tests/test_menu_regroup.py`, `tests/menu_helpers.py`, `tests/test_path_vars_dialog.py`, `tests/conftest.py`
- `.planning/phases/19-menu-regroup/19-UI-SPEC.md`, `19-CONTEXT.md`, `19-REVIEW.md`
- `README.md`, `CLAUDE.md`, `scripts/` (stale menu-path grep)
- Pictures: `<temp>/kicad-libmgr-19-uireview/` (main, menu-*, dlg-*)

## Orchestrator disposition (2026-12-04)

- Fix 1 (the ticked Pin item does not say that a click unpins): accepted as is. The owner approved UI-SPEC Amendment 2, which keeps the item's tooltip and status tip unchanged (review IN-02, accepted); CLAUDE.md and the User Guide describe the tick and the unpin click.
- Fix 2 (no menu route that sets only the MPN / Manufacturer columns once every pin is set): accepted as is. The owner chose "the tick follows the Atomic_ pins only" (D-12, review IN-03, accepted).
- Fix 3 (Select All / Deselect All fall back to their label as tooltip while enabled): no visible effect, no change. `_refresh_tick_lock` sets an empty tooltip while the items are enabled; the menus do enable `toolTipsVisible`, but QMenu shows only an explicitly set tooltip (the label fallback of `QAction.toolTip()` is not shown in a menu), so the status tip is what the user sees, as the contract says.
- Minor (owner look at the real menus for glyphs, the tick and widths): already done. The 19-08 and 19-10 owner pictures were drawn with the native Windows platform (only the offscreen auditor pictures lack glyphs), and the owner passed them.
