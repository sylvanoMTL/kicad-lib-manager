# Phase 19: Menu Regroup - Context

**Gathered:** 2026-12-04
**Status:** Ready for planning

<domain>
## Phase Boundary

The main window's menu bar is regrouped by what each action works on: File / Libraries / KiCad / Settings / Help. Every v3.0 action sits in one agreed place, every shortcut is unchanged, and the User Guide and CLAUDE.md name the new menu paths. The existing QAction objects are moved, not rebuilt; their tooltips, status tips, enabled states and busy rules stay as they are.

Folded into this phase by the owner (2026-12-02): a new on-demand **KiCad Path Variables...** item in the Settings menu. It opens the Now / After path-variable dialog that the todo `2026-11-27-path-variable-question-dialog` describes. That same dialog replaces today's `Change KiCad path variables?` message box everywhere it is asked.

</domain>

<decisions>
## Implementation Decisions

### Menu bar layout (owner decisions 2026-11-13, 2026-12-02 and 2026-12-04)
- **D-01:** The menu bar reads **File / Libraries / KiCad / Settings / Help**. The owner's Settings menu of 2026-12-02 adds a fifth menu to the four of MENU-01; it supersedes the 2026-11-13 placement of Pin Atomic Libraries in KiCad and Set KiCad Footprint Path under KiCad. — **Reversibility:** reversible
- **D-02:** **File:**
  - Import Part... (Ctrl+I)
  - separator
  - Exit (Ctrl+Q)
- **D-03:** **Libraries:**
  - Rescan Libraries (Ctrl+Shift+R)
  - Select All
  - Deselect All
  - separator
  - Check Atomic Parts... (Ctrl+Shift+A)
  - Migrate to Atomic Libraries... (Ctrl+Shift+M)
  - separator
  - Library Catalog... (Ctrl+Shift+L). The owner picked the Libraries menu on 2026-12-04; the menu text keeps its `(n updates)` count and tooltip.
  - Select All / Deselect All in the menu follow the same enabled rules and tooltips as the two buttons at the Symbols heading (greyed while the ticks are locked, Phase 18 A8), with one source of truth. They have no shortcut.
- **D-04:** **KiCad:**
  - Generate Tables (Ctrl+G)
  - Restore Backup... (Ctrl+R)
- **D-05:** **Settings** (owner, 2026-12-02):
  - **Library Folder** submenu:
    - Open Library Collection...
    - New Library Collection...
    - Use KiCad's Folder
    - Recent Library Collections (submenu)
    - separator
    - Show Library Folder in Explorer
  - separator
  - Set KiCad Footprint Path... (Ctrl+K)
  - **KiCad Path Variables...** (new, no shortcut)
  - Pin Atomic Libraries in KiCad... (Ctrl+Shift+K)
- **D-06:** **Help**, unchanged:
  - User Guide (F1)
  - separator
  - About
- **D-07:** Every shortcut stays exactly as today: Ctrl+I, Ctrl+G, Ctrl+R, Ctrl+K, Ctrl+Shift+M, Ctrl+Shift+K, Ctrl+Shift+A, Ctrl+Shift+R, Ctrl+Shift+L, Ctrl+Q, F1. A test enumerates the menu actions against the CLAUDE.md shortcut table (roadmap criterion 3). The CLAUDE.md shortcut table gains the missing rows (Ctrl+I, Ctrl+Shift+A, Ctrl+Shift+R, F1), and its Ctrl+K row reads `Set KiCad Footprint Path`.
- **D-08:** The green **+ Import Part into Custom...** button and the Rescan button of the action bar (Phase 18 A11/A14) are untouched. The menu items and the buttons share their QActions or their existing single source of truth.

### KiCad Path Variables dialog (folded todo, owner-confirmed 2026-11-27, plus 2026-12-04 answers)
- **D-09:** One dialog replaces the `Change KiCad path variables?` QMessageBox for every caller:
  - the offer after a folder switch;
  - the offer after Generate Tables and Install Part;
  - the offer after a catalog Add or Reinstall;
  - the catalog's Set Path Variables...;
  - the new Settings > KiCad Path Variables... item.

  Layout, as confirmed in the todo:
  - title `Change KiCad path variables?`;
  - a bold lead `Point KiCad at this library folder?` with the folder in Mono under it;
  - a table Variable | Now | After, one row per variable (an unset one reads `not set`), paths elided in the middle and never wrapped, with the full path as tooltip;
  - the consequence line `After KiCad restarts, all your KiCad projects use the libraries in this folder.` For a catalog variable it names that library and its folder, for example `After KiCad restarts, all your KiCad projects find the SparkFun libraries in <its ThirdParty folder>.`;
  - grey lines `KiCad settings file: <path to kicad_common.json>` and `Not needed for Install Part or Generate Tables; your answer does not undo anything they did.`;
  - buttons `Keep Current Variables` (default, Esc) and `Change Variables` (must be clicked).
  - It keeps today's log lines of the question's outcome (set, updated, backup, declined, will-offer-again) verbatim; the five refusal lines (config.dir_not_found, config.not_found, config.bad_json, config.bad_shape, config.worktree_refused) are rewritten in plain words so the dialog can repeat its log line exactly (UI-SPEC check, 2026-12-04). It also keeps the "will offer the change again" behaviour on a No, the catalog's finishing state (`_catalog_finish_after_vars`), the KiCad-open Retry question and the Phase 18 dialog-parent rules (origin window, deleted-origin fallback).
- **D-10:** Settings > KiCad Path Variables... runs on demand, even when nothing would change. When KiCad already points at the right folders, the same dialog shows the table with Now equal to After, the line `KiCad already uses these folders.`, the settings-file line and only a **Close** button (owner, 2026-12-04). When KiCad's settings are not found or cannot be read, or the library folder is a git worktree, the item shows a `KiCad Path Variables` dialog with the reason instead of staying silent (it is an action the user started).
- **D-11:** The variables covered, both on demand and in the automatic offers, are the collection's `KICAD_LIB_GITHUB` and `CUSTOM_3DMODEL_DIR` plus the variable of every library installed from the app's catalog in `ThirdParty` (for example `WE_3DMODEL_DIR`), one row each (owner, 2026-12-04). Libraries of KiCad's add-on list need no variable (KiCad finds their models itself) and are not listed. The automatic offers keep asking only when at least one row would change.

### Owner picture check (2026-12-04, gap G-01)
- **D-12:** Settings > Pin Atomic Libraries in KiCad... is a checkable item: ticked only when every `Atomic_` library the picked project's lists name is pinned in KiCad (partial = no tick, a click pins the rest); a click on the ticked item unpins. Unpin removes only the `Atomic_` pins from `pinned_symbol_libs` / `pinned_fp_libs`; hand pins and the MPN / Manufacturer columns stay. The Unpin flow reuses the Pin flow's gates, KiCad-open check, question, backup and write (19-UI-SPEC.md Amendment 2). — **Reversibility:** reversible

### Claude's Discretion
- The exact widget structure of the new dialog (QDialog with a QTableWidget or a grid), the elide width and the Mono font, within the D-09 layout.
- Whether the on-demand item and the automatic offer share one entry point in `main_window.py` (preferred) and how `sync_kicad_path_vars` reports the Now / After rows.
- The menu object names and the test helper that walks the menu bar.

### Folded Todos
- **2026-11-27-path-variable-question-dialog** ("Replace the Change KiCad path variables? message box with a dialog that shows a Now / After table"). Owner-confirmed layout, no hand re-test by the owner: covered by offscreen tests (button roles and default, Esc, rows for folder and catalog variables, `not set`, the settings-file line, elided paths), plus the User Guide and CLAUDE.md wording. The owner folded it into the Settings menu item on 2026-12-02. Move the todo to done when the phase completes.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and requirements
- `.planning/ROADMAP.md` § Phase 19: goal, success criteria, notes (layout with separators, PITFALLS 32, section keys).
- `.planning/REQUIREMENTS.md`: MENU-01, MENU-02, MENU-03.
- `.planning/research/PITFALLS.md` § 32: the User Guide's saved last section is keyed by name, so keep the section keys stable.

### Folded todo
- `.planning/todos/` file `2026-11-27-path-variable-question-dialog.md`: the owner-confirmed dialog layout and the catalog-variable consequence-line fix.

### Behaviour contract
- `CLAUDE.md`, § GUI Behavior and § Menu Shortcuts: every menu path named there changes (File > ..., the Library Catalog bullet, Rescan, Migrate, Pin, the dialogs bullet's titles) and so does the shortcut table.
- `.planning/phases/18-project-local-table-model/18-UI-SPEC.md` amendments 1-4: the dialog rules (one dialog per refusal or failure; titles `KiCad Path Variables`, `Library Folder`; dialog parent = origin window) and the action bar that stays.
- `.planning/phases/18-project-local-table-model/18-CONTEXT.md`: the path-variable offer rules after Generate Tables and Install Part.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `MainWindow._build_menus` area of `kicad_lib_manager/main_window.py` (around lines 715-860): every QAction already exists (`_act_import`, `_act_catalog`, `_act_generate`, `_act_restore`, `_act_rescan`, `_act_check_atomic`, `_act_migrate`, `_act_setup_chooser`, `_act_set_kicad_path`, `_act_new_collection`, `_act_choose_folder`, `_act_use_kicad`, `_recent_menu`, `_act_open_folder`). Today they all sit in File, and this phase moves them.
- `MainWindow._sync_path_vars(origin, requested)` (main_window.py ~3065), `_question` (~2969), the `Change KiCad path variables?` box (~3013), `_catalog_finish_after_vars`, `_live_origin` / `_dialog_parent` (Phase 18 WR-01): the path-variable step the new dialog plugs into.
- `library_scanner.sync_kicad_path_vars` (~287): computes and writes the variables, with a `confirm` callback that receives the (name, old, new) rows.
- `widgets/catalog_dialog.py` `SET_VARS_TEXT` (`Set Path Variables...`): the catalog caller.
- `widgets/notify.py` `show_outcome` and the `dialogs` test recorder: the outcome dialogs, never a real box in tests.

### Established Patterns
- CRLF files (main_window.py, CLAUDE.md, help_dialog.py, widgets/library_table.py, most tests/test_main_window*.py) are edited with the Edit tool only.
- Tests never open a real modal box (the `dialogs` fixture and the guard in tests/conftest.py), never read the real KiCad config and never spawn the real tasklist.
- The User Guide (`widgets/help_dialog.py`) reopens on the saved section by key; docs tests pin CLAUDE.md and help text phrases (tests/test_help_dialog.py, tests/test_docs_split.py).

### Integration Points
- The menu bar is built once in `MainWindow.__init__`. The busy rules (`_refresh_busy_controls`) enable and disable the actions wherever they sit.
- The catalog window's menu-text count (`Library Catalog... (n updates)`) updates `_act_catalog` in place.

</code_context>

<specifics>
## Specific Ideas

- The owner's 2026-11-30 request "fix the menu bar" is answered by this phase.
- Pictures for the User Guide are not required by this phase. If the guide shows the menu bar, the planner decides whether to refresh it with the qt-doc-pictures skill.

</specifics>

<deferred>
## Deferred Ideas

None raised in this discussion.

</deferred>

---

*Phase: 19-menu-regroup*
*Context gathered: 2026-12-04*
