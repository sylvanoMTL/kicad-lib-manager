# Phase 19: Menu Regroup - Research

**Researched:** 2026-12-04
**Domain:** PySide6 menu bar regroup (QAction moves), one new modal QDialog replacing a QMessageBox in an existing synchronous confirm flow, CRLF documentation and test rewrites
**Confidence:** HIGH (everything is in-repo code read this session; the Qt behaviours the plan leans on were probed offscreen this session)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Menu bar layout (owner decisions 2026-11-13, 2026-12-02 and 2026-12-04)**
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

**KiCad Path Variables dialog (folded todo, owner-confirmed 2026-11-27, plus 2026-12-04 answers)**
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

### Claude's Discretion
- The exact widget structure of the new dialog (QDialog with a QTableWidget or a grid), the elide width and the Mono font, within the D-09 layout.
- Whether the on-demand item and the automatic offer share one entry point in `main_window.py` (preferred) and how `sync_kicad_path_vars` reports the Now / After rows.
- The menu object names and the test helper that walks the menu bar.

### Deferred Ideas (OUT OF SCOPE)
None raised in this discussion.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| MENU-01 | Menus are regrouped into File / Libraries / KiCad / Help with the layout decided on 2026-11-13 (CONTEXT D-01 supersedes: five menus, File / Libraries / KiCad / Settings / Help) | "Menu code" section: every QAction is created once in `_build_menu` and only its `addAction` placement changes; skeleton and ordering pitfalls below |
| MENU-02 | The new actions (Choose library folder, Recent folders, Open in Explorer, Library Catalog) sit in the agreed menus | Settings > Library Folder submenu (`_recent_menu` moves in as a submenu, its own `aboutToShow`), Library Catalog in Libraries with the live `(n updates)` text |
| MENU-03 | Every shortcut is unchanged; the User Guide and CLAUDE.md menu paths are updated | Shortcut enumeration test against the CLAUDE.md `### Menu Shortcuts` list, docs surface inventory with line numbers, tests that pin old phrases |
| (D-09..D-11, folded todo, no REQ id) | One Now / After dialog for every caller, on-demand item | "Path-variable step" section: flow, seam, `Issue` rewrites, the shared `_read_config` trap, test fixtures to rewire |

Note for the orchestrator: ROADMAP.md Phase 19 success criterion 1 and REQUIREMENTS.md MENU-01 still describe the 2026-11-13 four-menu layout (Pin and Set KiCad Footprint Path under KiCad). D-01 supersedes it; update both texts when the phase completes.
</phase_requirements>

## Summary

This phase is mostly a placement change plus one new widget. All 14 menu QActions already exist as attributes created in `MainWindow._build_menu` and `_add_library_menu_items`; today every one of them is added to the File menu. The regroup is: create the four new menus, `addAction` each existing action to its new menu once (never to two menus, never recreated), add three genuinely new actions (`_act_select_all`, `_act_deselect_all`, `_act_path_vars`) and one new submenu (`_library_folder_menu`), and move the `aboutToShow` hooks from File to the Library Folder submenu. Shortcut behaviour is carried by the QAction objects, so it survives the move (probed: a moved action keeps `Ctrl+Shift+R` and can be listed in two menus at once, which is why a duplicate would cause an ambiguous shortcut).

The path-variable step is already a synchronous callback flow: `sync_kicad_path_vars(..., confirm=...)` calls `MainWindow._confirm_path_var_changes(changes, names)`, which today ends in `MainWindow._question(...)` building a `QMessageBox`. The new dialog plugs in at exactly that point: `_ask_path_var_changes` builds the new `PathVarsDialog` from `changes` plus data MainWindow already owns (the library folder, the newest `kicad_common.json` path, the catalog library names) and `exec()`s it window-modal over `_question_parent or self`. The KiCad-open Retry/Change anyway/Not now box, `_end_path_var_step`, `_catalog_finish_after_vars` and the origin rules need no change. The one genuinely new logic is the on-demand "Already right" short-circuit, which needs a read-only helper returning every covered row; the Error variant for the menu item is already what a `requested=True` step does today (`_notify_issues` over the origin), so the work there is rewriting five `Issue` texts, not building a dialog.

The expensive part is not the code, it is the blast radius in tests and docs: roughly ten test files patch `MainWindow._question` as the path-variable seam, six tests index the File menu by position, five docs surfaces name `File >` paths, and two traps need a decision (the `config.bad_json` / `config.bad_shape` texts are shared with the Pin Atomic Libraries step, and the new dialog class is not covered by the existing `QMessageBox.exec` guard).

**Primary recommendation:** Build in four sequential-by-file slices: (1) Qt-free `library_scanner` text rewrites and read-only rows helper, (2) `widgets/path_vars_dialog.py` with its own tests and a conftest exec guard, (3) `main_window.py` menu regroup and path-var wiring with the fixture rewiring, (4) docs (help_dialog, CLAUDE.md, README, in-app strings, script templates). Keep one plan owner per file: `main_window.py`, `tests/test_main_window_root.py` and `tests/test_main_window.py` are touched by both the menu and the path-var work, so those two must not run in parallel.

## Project Constraints (from CLAUDE.md)

- CRLF files (`main_window.py`, `library_scanner.py`, `kicad_setup.py`, `collection.py`, `help_dialog.py`, `CLAUDE.md`, `README.md`, `tests/conftest.py`, `tests/test_help_dialog.py`, `tests/test_docs_split.py`, `tests/test_kicad_config.py`, `tests/test_checkout_check.py`, `tests/test_collection.py`, `tests/test_main_window.py`, `tests/test_main_window_root.py`, `tests/test_main_window_import.py`, `tests/test_main_window_chooser.py`, `tests/test_main_window_migration.py`, `scripts/split/collection/CLAUDE.md`) are edited with the Edit tool only. LF files: `tests/test_main_window_project.py`, `tests/test_main_window_catalog_jobs.py`, `tests/test_main_window_catalog.py`, `tests/test_main_window_addons.py`, `tests/test_catalog_path_vars.py`, `tests/test_notify.py`, `widgets/notify.py`, `scripts/catalog/**`. New files are LF (the newest modules, for example `widgets/notify.py`, are LF). [VERIFIED: byte count of `\r\n` per file this session; `git ls-files --eol` shows `widgets/notify.py` and `tests/test_notify.py` as `i/lf w/lf`]
- Tests never open a real modal box, never read the real KiCad config, never spawn the real tasklist; `dialogs` recorder and the conftest guard are autouse. [CITED: CLAUDE.md "Running the Tests"]
- Dialogs rule (Phase 18 A4): every refusal or failure of an action the user starts shows one dialog with the sentence the log line holds; background messages never open a dialog; `MainWindow._notify` is the only caller of `notify.show_outcome` in `main_window.py`. [CITED: CLAUDE.md GUI Behavior, Dialogs bullet]
- No new `QMessageBox` for this phase, no new theme constant, no new glyph (UI-SPEC). [CITED: 19-UI-SPEC.md header]
- Plain-language UI: no jargon or raw field names in user-facing text. The settings file's name appears only on the grey `KiCad settings file:` line. [CITED: 19-UI-SPEC.md]
- Never copy workstation paths from `CLAUDE.local.md` into a `.planning` file (the pre-publish scan and `tests/test_docs_split.py::test_docs_hold_no_workstation_path` guard the tracked docs). [CITED: task brief; tests/test_docs_split.py:131-132]
- Quick gate: `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (pytest addopts already carry `-n 8 --dist worksteal -m 'not slow'`). A two-file smoke run took 5 s this session. [VERIFIED: ran `tests/test_notify.py tests/test_docs_split.py`, 35 passed]
- Git: commits end with the Co-Authored-By trailer given in the session; never a `Claude-Session:` line. This research file is not committed (task brief).

## Architectural Responsibility Map

The app is a single-process desktop app; "tiers" here are its layers (CLAUDE.md Architecture).

| Capability | Primary Layer | Secondary Layer | Rationale |
|------------|---------------|-----------------|-----------|
| Menu bar structure, mnemonics, shortcuts, busy/enabled rules | `main_window.py` (MainWindow) | tests (`menu_actions` helper) | QActions already live here; `_refresh_busy_controls`, `_refresh_library_actions`, `_refresh_tick_lock` own the enabled rules |
| Select All / Deselect All menu items | `main_window.py` `_refresh_tick_lock` | `widgets/library_table.py` (`select_all`, `deselect_all`) | One list sets buttons and actions so they cannot disagree (D-03, UI-SPEC) |
| Path-variable rows (Now / After), refusal texts | `library_scanner.py` (Qt-free service) | `catalog/manifest.py`, `catalog/names.py` (library names and folders) | Service layer computes and reports; no Qt import there |
| Path-variable dialog (question, already-right) | `widgets/path_vars_dialog.py` (new, takes plain data) | `widgets/import_result.py` `ElidedLabel`, `widgets/theme.py` | Widget layer; must not import `main_window` |
| Dialog orchestration (origin window, KiCad-open check, finishing state) | `main_window.py` `_sync_path_vars`, `_on_path_var_check` | `catalog_dialog.py` (emits `path_vars_requested`) | Existing step state machine, reused unchanged |
| Error variant dialog | `widgets/notify.py` via `MainWindow._notify_issues` | n/a | Already what `requested=True` does; only texts change |
| User Guide, CLAUDE.md, README, in-app sentences, script templates | docs / string constants | tests that pin phrases | Same-plan update rule (PITFALLS 32) |

## Standard Stack

No new packages. PySide6 6.12.0 is the pinned dependency already in use. [VERIFIED: 19-UI-SPEC.md "Component Inventory" enumerated it on this install on 2026-12-04; `requirements.txt` pins PySide6]

### Core (all existing)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| PySide6 (QtWidgets, QtGui) | 6.12.0 | `QMenuBar`, `QMenu`, `QAction`, `QDialog`, `QDialogButtonBox`, `QTableWidget` | The app's GUI toolkit |
| pytest + pytest-qt + pytest-xdist + pytest-timeout | per `requirements-dev.txt` | Offscreen GUI tests (`QT_QPA_PLATFORM=offscreen` is set in `tests/conftest.py:17`) | Existing gate |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `QDialog.exec()` inside the confirm callback | `open()` plus a signal | `sync_kicad_path_vars` calls `confirm` synchronously and needs the bool back; `exec()` is the existing pattern (`QMessageBox.exec` in `_question`). Do not restructure the flow to async. |
| A second `QAction` for Select All | Reuse the buttons' slots | Two actions with one shortcut cause ambiguity; Select/Deselect have no shortcut, so new actions connected to the existing `_on_select_all` / `_on_deselect_all` are safe |

**Installation:** none.

## Package Legitimacy Audit

No external packages are installed or recommended by this phase. Audit not applicable. **Packages removed due to [SLOP] verdict:** none. **Packages flagged [SUS]:** none.

## Architecture Patterns

### System Architecture Diagram

```
 trigger sources                          MainWindow                                   services / widgets
 -----------------                        ----------                                   ------------------
 Settings > KiCad Path Variables... --\                                              
 catalog "Set Path Variables..." ------+-> _sync_path_vars(origin, requested=True)    
 folder switch (scan end) -------------+-> _sync_path_vars()  [_offer_from_switch]   
 Generate Tables / Install Part -------+-> _sync_path_vars(origin=...)               
 catalog Add/Reinstall follow-up -------/-> _sync_path_vars(origin=catalog)  [_catalog_finish_after_vars]
                                                |
                                  requested? --yes--> path_var_rows(...) --no row differs--> PathVarsDialog "Already right" (Close) --> end step
                                                |                      \--differs / Issue (not found, unreadable)--> continue
                                                v
                                    _start_path_var_check (TaskWorker: kicad_running, off GUI thread)
                                                v
                                       _on_path_var_check(names)
                                                v
                              library_scanner.sync_kicad_path_vars(root, running, confirm, extra_vars)
                                  |  reads kicad_common.json (_read_config) -> Issue (5 refusal codes) -> log + _notify_issues (requested/asked)
                                  |  worktree refusal ( _path_var_refusal )
                                  v  changes = [(var, old|None, new)]
                              confirm(changes) = _confirm_path_var_changes
                                  |-- names (KiCad open) --> _ask_kicad_open  (QMessageBox Retry / Change anyway / Not now, UNCHANGED)
                                  `-- no names ---------> _ask_path_var_changes -> PathVarsDialog(question).exec()  window-modal over _question_parent or self
                                                              True = Change Variables ; everything else = No
                                  v  backup + atomic write + log lines (UNCHANGED)
                              _end_path_var_step ; _refresh_root_tag ; _refresh_library_actions ; _end_catalog_finishing if finishing
```

### Recommended Project Structure
```
kicad_lib_manager/
├── library_scanner.py            # rewrite 5 Issue texts; add read-only rows helper; _read_config gains a consequence parameter
├── catalog/manifest.py (or names.py)  # helper: variable -> (display name, folder) for the dialog's consequence lines
├── main_window.py                # menu regroup, _act_select_all/_deselect_all/_act_path_vars, _library_folder_menu, dialog wiring
├── widgets/path_vars_dialog.py   # NEW, LF: PathVarsDialog + pure copy/lead builder (no main_window import)
├── widgets/help_dialog.py        # text only, no <h3> change
├── kicad_setup.py, collection.py # two in-app sentences each
tests/
├── menu_helpers.py (or in conftest)   # menu_actions(window)
├── test_menu_regroup.py          # NEW
├── test_path_vars_dialog.py      # NEW
├── test_main_window_path_vars.py # NEW (callers, on-demand item, five-code equality)
```

### Pattern 1: Move actions by placement only
**What:** `_build_menu` keeps every `QAction(...)` creation block verbatim (text, shortcut, tooltip, status tip, `triggered.connect`), and only the `<menu>.addAction(...)` target changes. Delete `_add_library_menu_items` as a File helper and re-home its five items into the Library Folder submenu.
**When to use:** all 14 existing actions. Never `QAction(...)` a second time for Import, Rescan, Generate, etc.
**Why:** tooltips, status tips, enabled states, `_saved_tips` keys (control objects) and `_refresh_busy_controls`' control list all key on the action objects. [VERIFIED: main_window.py:1755-1766 lists `self._act_rescan`, `self._act_set_kicad_path`, `self._act_generate`, `self._act_import`, `self._act_check_atomic`, `self._act_setup_chooser` by object]
**Example (skeleton, mnemonics and order per UI-SPEC):**
```python
# Source: derived from kicad_lib_manager/main_window.py:718-827 (current _build_menu) and 19-UI-SPEC.md "Menu bar"
def _build_menu(self):
    bar = self.menuBar()
    self._file_menu = bar.addMenu("&File")
    self._libraries_menu = bar.addMenu("&Libraries")
    self._kicad_menu = bar.addMenu("&KiCad")
    self._settings_menu = bar.addMenu("&Settings")
    self._help_menu = bar.addMenu("&Help")
    for menu, name in ((self._file_menu, "menuFile"), (self._libraries_menu, "menuLibraries"),
                       (self._kicad_menu, "menuKiCad"), (self._settings_menu, "menuSettings"),
                       (self._help_menu, "menuHelp")):
        menu.setObjectName(name)
        menu.setToolTipsVisible(True)
    # ... create every action exactly as today (text/shortcut/tips/connect), then place:
    self._file_menu.addAction(self._act_import); self._file_menu.addSeparator(); self._file_menu.addAction(exit_action)
    self._libraries_menu.addAction(self._act_rescan)
    self._libraries_menu.addAction(self._act_select_all); self._libraries_menu.addAction(self._act_deselect_all)
    self._libraries_menu.addSeparator()
    self._libraries_menu.addAction(self._act_check_atomic); self._libraries_menu.addAction(self._act_migrate)
    self._libraries_menu.addSeparator()
    self._libraries_menu.addAction(self._act_catalog)
    self._kicad_menu.addAction(self._act_generate); self._kicad_menu.addAction(self._act_restore)
    self._library_folder_menu = QMenu("&Library Folder", self)   # parent = window, like _recent_menu today
    self._library_folder_menu.setObjectName("menuLibraryFolder")
    self._settings_menu.addMenu(self._library_folder_menu)
    # Library Folder: Open, New, Use KiCad's Folder, Recent (submenu), separator, Show
    self._settings_menu.addSeparator()
    self._settings_menu.addAction(self._act_set_kicad_path)
    self._settings_menu.addAction(self._act_path_vars)
    self._settings_menu.addAction(self._act_setup_chooser)
    self._libraries_menu.setMinimumWidth(352); self._settings_menu.setMinimumWidth(352)
```

### Pattern 2: One source of truth for Select All / Deselect All
`_refresh_tick_lock` (main_window.py:1831-1849) sets the two buttons from `locked`, `busy = self._scan_running or self._refreshing` and `shown` (the lock tip). Extend the same loop to the two QActions, creating the actions in `_build_menu` (which runs at line 680, before `_build_ui` at 681). Keep the existing guard `getattr(self, "_select_all_btn", None) is None` (the actions exist earlier, the buttons do not).
- Enabled: `not busy and not locked`, exactly the buttons' rule.
- Locked and not busy: tooltip and status tip = the same `shown` text the buttons get (`_TICKS_LOCKED_TEXT` or `_CHECKING_TEXT`).
- Enabled: status tip only (`Tick every symbol library and the footprint libraries they link to` / `Untick every symbol and footprint library`), tooltip empty.
- Busy (scan or refresh): no tip, like the buttons; clear the status tip too.
- Triggers: connect to the existing `_on_select_all` / `_on_deselect_all` (main_window.py:3577-3581), which call `self._tree.select_all()` / `deselect_all()`.
Existing button tests (`tests/test_main_window_project.py:620, 2556-2702`, `tests/test_main_window_catalog_jobs.py:686-736`) stay valid; add the action side next to them.

### Pattern 3: Dialog fits the existing synchronous confirm
`_ask_path_var_changes(changes, names)` (main_window.py:2999-3018) is the only place to replace. Keep `_confirm_path_var_changes(changes, names=())` (many tests call it directly: tests/test_main_window.py:678) and the `if names: return self._ask_kicad_open(...)` branch. Replace the `self._question(...)` call with a small overridable method, for example `self._exec_path_var_dialog(dialog) -> bool`, so tests have one seam. Parent: `self._question_parent or self`, `setWindowModality(WindowModal)` before `exec()` (the pattern `_question` uses, main_window.py:2971-2973). Window-modal exec keeps the User Guide usable; this is asserted today for the QMessageBox by `tests/test_main_window.py:2321-2359` (`test_main_window_dialogs_are_window_modal_and_leave_the_guide_usable`, marker `real_dialogs`); add a `PathVarsDialog` case to that parametrized test.

Data the dialog needs and where it comes from:
| Need | Source |
|------|--------|
| rows (var, now or None, after) | `changes` handed to `confirm` (Question), or the new read-only rows helper (Already right) |
| library folder | `self._root` |
| settings file path | `library_scanner.find_kicad_config_dir(CHECKOUT_CONFIG_BASE) / "kicad_common.json"` (the same file `sync_kicad_path_vars` writes, `library_scanner.py:312-320`) |
| catalog variable -> library name and folder | new helper over `catalog.manifest.load(root)` using `names.display_name(entry.id, entry)` and `manifest.path_vars`; `manifest.path_vars` returns only `VAR -> folder` and loses the owner (manifest.py:142-156), so the helper must walk `entry.vars` itself |

### Anti-Patterns to Avoid
- **Re-creating a QAction to put it in the new menu.** Breaks `_saved_tips`, `_refresh_busy_controls` object identity and the identity assertion UI-SPEC check 1 requires.
- **Adding one action to two menus.** Verified: Qt does not remove it from the first menu, and a shortcut on an action reachable twice is not the issue (same object) but a *second* QAction with the same shortcut is "ambiguous" and fires neither. Never add a duplicate Select All action with a shortcut; this phase gives them none. [VERIFIED: probe this session, a moved action stayed in both menus; `Ctrl+Shift+R` kept]
- **Deleting `_PATH_VAR_SEPARATE`, `_PATH_VAR_EFFECT`, `_PATH_VAR_WOULD_CHANGE`.** The unchanged KiCad-open box still uses them (`_kicad_open_box`, main_window.py:3035-3039) and `tests/test_main_window.py:641-670` pins them.
- **Putting the Error variant in the new dialog.** UI-SPEC routes it through `_notify_issues` and one `QMessageBox` titled `KiCad Path Variables`; `_path_var_requested` already does this (main_window.py:3132-3136).

## Menu Code Inventory (what exists today)

All values below were read this session from `kicad_lib_manager/main_window.py`.

### Current construction (all in File today)
`_build_menu` (718-827) calls `_add_library_menu_items(file_menu)` first (829-865), so today's File order is: New, Open, Use KiCad's Folder, Recent (submenu), Show, separator, Import, Catalog, separator, Generate, Restore, Rescan, Check Atomic, Migrate, Pin, Set KiCad Path, separator, Exit. `file_menu.setMinimumWidth(350)` and `setToolTipsVisible(True)` at 809-810. Help menu: `&User Guide` (F1) separator `&About`.

| Attribute | Text constant / literal | Shortcut | Connection | Gate |
|-----------|-------------------------|----------|------------|------|
| `_act_import` | `"&Import Part..."` | Ctrl+I | `lambda: self._open_import()` | `_refresh_busy_controls` (scan, and catalog gated with `_WAIT_FOR_CATALOG`) |
| `_act_catalog` | `CATALOG_TEXT = "Library &Catalog..."` | Ctrl+Shift+L | `lambda: self._open_catalog()` | always enabled; text/tips set by `_refresh_catalog_action` (3792-3812) |
| `_act_generate` | `"&Generate Tables"` | Ctrl+G | `lambda: self._on_generate()` | `_refresh_generate_controls` + busy list |
| `_act_restore` | `"&Restore Backup..."` | Ctrl+R | `self._on_restore_backup` | always |
| `_act_rescan` | `"Re&scan Libraries"` (becomes `&Rescan Libraries`) | Ctrl+Shift+R | `self._on_rescan` | busy list + catalog gate |
| `_act_check_atomic` | `"Check &Atomic Parts..."` | Ctrl+Shift+A | `lambda: self._open_atomic_check()` | busy list (scan) |
| `_act_migrate` | `MIGRATE_TEXT = "&Migrate to Atomic Libraries..."` | Ctrl+Shift+M | `self._open_migration` | `_refresh_migrate_action` (1851-1871) + scan + catalog |
| `_act_setup_chooser` | `SETUP_CHOOSER_TEXT = f"&{PIN_ACTION_TEXT}..."` | Ctrl+Shift+K | `self._on_setup_chooser` | busy list (scan) |
| `_act_set_kicad_path` | `"Set KiCad &Footprint Path..."` | Ctrl+K | `self._on_set_kicad_path` | busy list (scan) |
| exit (local, `exit_action`) | `"E&xit"` | Ctrl+Q | `self.close` | always |
| help (local) | `"&User Guide"` | F1 | `self._on_help` | always |
| about (local) | `"&About"` | none | `self._on_about` | always |
| `_act_new_collection` | `NEW_COLLECTION_TEXT = "&New Library Collection..."` | none | `_open_new_collection` | `_refresh_library_actions` (`_library_actions_busy`) |
| `_act_choose_folder` | `OPEN_COLLECTION_TEXT = "&Open Library Collection..."` | none | `_open_choose_folder` | same |
| `_act_use_kicad` | `USE_KICAD_FOLDER_TEXT = "Use &KiCad's Folder"` | none | `_on_use_kicad_folder` | `_refresh_library_actions` (needs configured folder, not current, not busy) |
| `_recent_menu` (QMenu, parent `self`) | `RECENT_COLLECTIONS_TEXT = "Recent &Library Collections"` | none | n/a, entries via `_rebuild_recent_menu` | `menuAction().setEnabled(bool(actions) and not busy)` |
| `_act_open_folder` | `SHOW_FOLDER_TEXT = "S&how Library Folder in Explorer"` (File Manager off Windows) | none | `_open_library_folder` | always (read-only) |

[VERIFIED: main_window.py:118, 130, 135, 141-150 for the constants; 726-827 and 833-865 for the creations]. `_import_part_action` (1099-1107) is a *second*, menu-less Import action for the action-bar button with no shortcut; leave it alone (D-08).

### Hooks and rules that move with the menu
- `file_menu.aboutToShow.connect(self._rebuild_recent_menu)` and `.connect(self._refresh_library_actions)` (863-864). They must move to `self._library_folder_menu.aboutToShow`. Keep the direct `self._rebuild_recent_menu()` call at the end of the build (865): it runs `_refresh_library_actions`, which touches `_act_new_collection`, `_act_choose_folder`, `_recent_menu`, `_act_use_kicad`, `_act_open_folder` (928-956). **`_act_path_vars` must be created before that call** because `_refresh_library_actions` will gain `self._act_path_vars.setEnabled(not busy)`.
- `_refresh_library_actions(running=None)` is called from `_set_scan_running` (1746) and many other places; `_library_actions_busy` (1192-1199) / `_switch_refusal` (1201-1220) already include `self._path_var_busy or self._chooser_busy`, so KiCad Path Variables... is disabled for the whole step automatically once it is in `_refresh_library_actions`. `_sync_path_vars` already calls `_refresh_library_actions()` right after setting `_path_var_busy` (3078).
- Catalog count text: `_refresh_catalog_action` sets `self._act_catalog.setText(text)` with `CATALOG_TEXT`, `f"{CATALOG_TEXT} (1 update)"`, `f"{CATALOG_TEXT} ({count} updates)"` and the tip. In place, so it needs no change; the move only changes which menu displays it. Mnemonic `Alt+C` is already pinned by `tests/test_main_window_catalog.py:167`.
- Busy rule for KiCad Path Variables... when triggered while disabled: `QAction.trigger()` on a disabled action does nothing (probed this session), so the UI-SPEC "trigger during a scan logs `A scan is already running; request ignored.` and shows an information dialog" is reachable only by calling the handler directly. Mirror `_on_set_kicad_path` (3528-3531: log `_SCAN_RUNNING_TEXT` at info, `_notify(_KICAD_PATH_TITLE, [_SCAN_RUNNING_TEXT], "info")`) using `_PATH_VARS_TITLE`. Tests call the slot, not `.trigger()`.
- Quoted constants used above: `_PATH_VARS_TITLE = "KiCad Path Variables"` (line 125), `_SCAN_RUNNING_TEXT = "A scan is already running; request ignored."` (198), `_WAIT_FOR_CATALOG = "Wait for the library catalog to finish."` (187), `CHECKOUT_CONFIG_BASE: Path | None = None` (109).

### Tests that index the menu bar or find actions by text (rewrite list)
| File:line | What it does | Rewrite |
|-----------|--------------|---------|
| `tests/test_main_window_root.py:244-245` | `file_menu(window)` = `window.menuBar().actions()[0].menu()`; used at 1089, 1366, 1383, 2031 | split into a File helper and `library_folder_menu(window)` (the submenu) |
| `tests/test_main_window_root.py:1087-1101` `test_menu_order` | File order New, Open, Use, Recent, Show, separator, Import; mnemonics N O K L h | becomes the Library Folder submenu order Open, New, Use, Recent, separator, Show (D-05/UI-SPEC: Open first); mnemonics O N K L H |
| `tests/test_main_window_root.py:1364-1383` `test_new_and_open_actions_head_the_file_menu` | `actions()[:5]` unpack, `actions()[5].isSeparator()` | same: Library Folder submenu, order and the separator index change (separator is index 4) |
| `tests/test_main_window_root.py:2031` | `file_menu(window).aboutToShow.emit()` | emit on `_library_folder_menu` |
| `tests/test_main_window_import.py:243-256` `test_import_action_first_in_file_menu` | finds first separator, expects Import then Catalog then separator | File = `[Import, separator, Exit]`; Catalog moves to Libraries |
| `tests/test_main_window_catalog.py:157-170` `test_menu_entry_text_shortcut_place` | `window._file_menu.actions()`, Import then Catalog then separator | Catalog is last item of `_libraries_menu`, preceded by a separator |
| `tests/test_main_window_catalog.py:468-482` `test_menu_fits_twelve_updates` | `window._file_menu`, `minimumWidth() == 350`, `actionGeometry(window._act_catalog)` | `window._libraries_menu`, `== 352` |
| `tests/test_main_window_chooser.py:203-205` | `menuBar().actions()[0].menu()` contains `_act_setup_chooser` | `_settings_menu` |
| `tests/test_main_window.py:2053` | finds the `&User Guide` QAction via `findChildren(type(w.menuBar().actions()[0]))` | still valid (the actions are children of the window); check that it does not match Help twice |
| `tests/test_main_window_root.py:1390`, `tests/test_docs_split.py:218` | comments/strings "switching stays in the File menu" | wording only |
Other menu-ish matches (`tests/test_library_table_widget.py`, `tests/test_catalog_dialog_update.py:557`, `tests/test_import_dialog.py`) concern other widgets and are unaffected. [VERIFIED: grep of `menuBar()|_file_menu|\.menu()|aboutToShow` over `tests/`]

Tests that reference actions by attribute (`_act_*`) and so survive a pure move: `test_main_window.py`, `test_main_window_addons.py`, `test_main_window_catalog.py`, `test_main_window_chooser.py`, `test_main_window_import.py`, `test_main_window_migration.py`, `test_main_window_project.py`, `test_main_window_root.py`. Run them after the move; none should need edits beyond the table above.

## Path-Variable Step Inventory

### Current flow (read this session)
1. Entry points of `_sync_path_vars(origin=None, requested=False)` (main_window.py:3065-3079; sets `_path_var_busy`, `_path_var_origin`, `_path_var_requested`, `_path_var_asked=False`, calls `_refresh_library_actions()`, then `_start_path_var_check()`):
   - folder switch after the scan: `_offer_path_vars_after_switch` (2037-2053) gated by `would_change_path_vars(self._root, config_base=CHECKOUT_CONFIG_BASE, extra_vars=self._catalog_vars())`, sets `_offer_from_switch = True`;
   - Generate Tables: `self._sync_path_vars(origin=origin)` at 3493; Install Part: `if pending.sync_path_vars: self._sync_path_vars()` at 2385-2386;
   - catalog Add/Reinstall: `_offer_catalog_path_vars` (4049-4065), sets `_offer_from_switch = True` and `_catalog_finish_after_vars = True`, `_sync_path_vars(origin=self._catalog)`;
   - catalog button: `dialog.path_vars_requested.connect(lambda _id, d=dialog: self._sync_path_vars(origin=d, requested=True))` (3595-3597).
2. `_start_path_var_check` runs `kicad_running` on a `TaskWorker` (lookup at call time so tests patch `main_window.kicad_running`), result goes to `_on_path_var_check(names)` (3107-3164).
3. `_on_path_var_check` calls `sync_kicad_path_vars(self._root, running=lambda: names, confirm=lambda changes: self._confirm_path_var_changes(changes, names), extra_vars=self._catalog_vars())` (3115-3120), logs every issue, restarts the check on `config.retry`, then `_notify_issues(_PATH_VARS_TITLE, issues, ("config.kicad_running",), ("config.retry", "config.declined"), origin=self._live_origin())` only `if self._path_var_requested or self._path_var_asked` (3132-3136), then the will-offer-again log line when `_offer_from_switch` and a `config.declined` issue, then `_end_path_var_step`, `_refresh_root_tag`, `_refresh_library_actions`, `_end_catalog_finishing` if `_catalog_finish_after_vars`, and focus. The `except BaseException` block (3156-3164) resets `_offer_from_switch` and ends the step even when a dialog raises (WR-01).
4. `_confirm_path_var_changes(changes, names=())` (2989-2997) sets `_path_var_asked = True`, `_question_parent = self._live_origin()`, calls `_ask_path_var_changes`, always clears `_question_parent`.
5. `_ask_path_var_changes` (2999-3018): `names` truthy -> `_ask_kicad_open`; else builds the Yes/No text and calls `self._question("Change KiCad path variables?", text, Yes|No, No)`.
6. `_live_origin` (3081-3090) returns `_path_var_origin` while `shiboken6.isValid`, else None; `_dialog_parent(origin)` (3357-3370) falls back to the migration window, then the import window, then the main window; `_notify` / `_notify_issues` (3372-3399).

### What `sync_kicad_path_vars` already offers
- `_desired_path_vars(repo_root, extra_vars)` (library_scanner.py:230-245) gives the ordered dict: `KICAD_LIB_GITHUB`, `CUSTOM_3DMODEL_DIR`, then extras sorted by name (an extra named like one of the two is dropped). This is the row order UI-SPEC wants.
- `_plan_changes(old_vars, desired)` (188-213) returns `changes: list[tuple[str, str | None, str]]`; `confirm` receives exactly that list (`confirm(changes)` at 353). Keep the `confirm(changes)` signature: test fakes call `confirm([("KICAD_LIB_GITHUB", None, "C:/x")])` and catalog harness builds `changes = [(var, None, value) ...]` (tests/test_main_window_catalog_jobs.py:135-140).
- Already-existing read-only helpers: `current_path_vars(*, config_base)` (248-264, `environment.vars` or None) and `would_change_path_vars(repo_root, *, config_base, extra_vars)` (267-284). The new rows helper generalises the second one: return the settings-file path plus every covered row `(variable, current value or None, wanted value)`, or the `Issue` that blocks reading, without writing, logging or asking.
- **Recommended on-demand logic (simplest that meets D-10):** in `_sync_path_vars`, when `requested` is true, call the rows helper first. If it returns rows and none differs, show the Already-right `PathVarsDialog` (Close only) and end the step (`_end_path_var_step`, `_refresh_root_tag`, `_refresh_library_actions`, end catalog finishing if set); no process check, no write. In every other case (some row differs, or the helper returned an Issue because settings are missing or unreadable) fall through to the existing worker + `sync_kicad_path_vars`, whose own Issues already produce the Error dialog for a requested step. That means the Error variant needs no new dialog code and no new flag: reuse `requested` as the "user started it" flag (the catalog button and the menu item are both `requested=True`; UI-SPEC lists both for the Already-right variant). One caveat the planner should state in the plan: `config.worktree_refused` is only produced when something *would change* (`_path_var_refusal` runs after `if not set_issues: return issues`, library_scanner.py:337-343), so a worktree whose variables already match shows Already right, which is truthful.
- Catalog harness impact: `tests/test_main_window_catalog_jobs.py` uses an empty `config_base`, so the new helper returns an Issue there and the flow falls through to the fake sync exactly as today, keeping `len(h.synced) == 1` (test_set_path_variables_button_runs_the_question, line 503-508). No change needed beyond the dialog seam.

### The five `Issue` texts (current, verbatim) and their consumers
[VERIFIED: library_scanner.py lines read this session]
| Code | Severity | Current text (verbatim) | Defined at |
|------|----------|-------------------------|------------|
| `config.dir_not_found` | `Severity.WARNING` | `"Could not find KiCad config directory; path variables were not set"` | 314-318 |
| `config.not_found` | `Severity.WARNING` | `f"KiCad config not found: {config_file} " f"(start and close KiCad {config_dir.name} once, then Generate again)"` | 322-327 |
| `config.bad_json` | `Severity.ERROR` | `f"Could not read KiCad's settings file: invalid JSON at line {e.lineno}, " f"col {e.colno}; nothing was written"` | 163-168 (in `_read_config`) |
| `config.bad_shape` | `Severity.ERROR` | `"KiCad's settings file has an unexpected structure " "(its path variables section cannot be read); nothing was written"` | 179-184 (in `_read_config`) |
| `config.worktree_refused` | `Severity.WARNING` | `f"Not changing KiCad path variables: the library folder {repo_str} is a git " f"worktree. KICAD_LIB_GITHUB stays {shown}. Choose the library checkout " f"itself as the library folder to update them."` | 142-148 (in `_path_var_refusal`) |
New sentences are in 19-UI-SPEC.md "Error variant (D-10)" (copy exact). The `{folder}` of the worktree sentence is `repo_str` today (forward slashes); keep `repo_str`.

**Trap 1 (decide before planning): `_read_config` is shared with the Pin Atomic Libraries step.** `kicad_setup.py` imports `_read_config` (line 22) and `sync_kicad_chooser` returns `[read]` for its `Issue` at 446-448 and 522-524; `kicad_setup.py` tests assert `config.bad_json` / `config.bad_shape` there (`tests/test_kicad_setup.py:619, 628`). The UI-SPEC sentences end "so the path variables were not changed", which would be false in the Pin step ("the Atomic_ libraries were not pinned"). Recommended fix: give `_read_config` a keyword such as `consequence="the path variables were not changed"` and let `kicad_setup.py` pass `"the Atomic_ libraries were not pinned in KiCad"` at its two call sites in `sync_kicad_chooser`; the other two call sites (`checkout_mismatch`, `configured_library_folder`) discard the Issue. This is a judgement call beyond "exactly five rows"; flag it to the owner in the plan or record it as a deviation [ASSUMED: no owner statement covers the Pin step's wording].
**Trap 2:** `fs.read_failed` (`"Could not read {path.name}: {e.strerror or e}"`) and `fs.bad_encoding` (`"Could not read {name}: not valid UTF-8 (byte {e.start})"`) also come out of `_read_config` for an unreadable settings file, name `kicad_common.json`, and are not among the five rewrites. D-10 says an unreadable file shows an Error dialog; the dialog will show those sentences as logged (consistent, but not plain). Leave them (UI-SPEC says "exactly the five rows") and record it as an Open Question. [VERIFIED: fsutil.py:67-77, 37-41]
**Trap 3:** `kicad_setup.py` has its own `chooser.dir_not_found` text `"Could not find KiCad config directory; the Atomic_ libraries were not pinned in KiCad"` (line 434). It is a different code and must not be changed; grep hits for `Could not find KiCad config directory` in tests may belong to either step (see below).

### Tests that pin the old texts or the old question (full rewrite list)
Old-text pins:
| File:line | Pinned | New expectation |
|-----------|--------|-----------------|
| `tests/test_kicad_config.py:263-267` | `bad.text.startswith("Could not read KiCad's settings file")` | new `config.bad_json` sentence (keep `"kicad_common.json" not in bad.text`) |
| `tests/test_kicad_config.py:278-283` | `startswith("KiCad's settings file has an unexpected structure")`, `"environment.vars" not in` | new `config.bad_shape` sentence |
| `tests/test_kicad_config.py:289-295` | `config.not_found` with `"10.0" in warn.text` | new sentence carries `{version}` = `config_dir.name`; keep the `10.0` assertion |
| `tests/test_kicad_config.py:305-311` | `startswith("Could not find KiCad config directory")` | new `config.dir_not_found` sentence |
| `tests/test_kicad_config.py:497-511` | `_desired(repo)["KICAD_LIB_GITHUB"] in refused.text`, `"the library folder" in`, `"is a git worktree" in`, the configured folder or `"(not set)" in` | new worktree sentence (names the folder, "second working copy"); drop the KICAD_LIB_GITHUB-stays assertions |
| `tests/test_main_window.py:466-482` | log line containing `"git worktree"` coloured warning | new sentence no longer contains `git worktree`; search for the new wording |
| `tests/test_main_window.py:501-514` | `text.count("Could not find KiCad config directory") == 1` and the coloured line | new `config.dir_not_found` sentence |
| `tests/test_main_window_project.py:2504-2526` | `"Could not find KiCad config directory" in log_text(window)` | new sentence |
| `tests/test_catalog_path_vars.py:218`, `tests/test_kicad_setup.py:619,628` | codes and severities only | unchanged |
`tests/test_main_window.py:2519-2527` and `tests/test_main_window_catalog_jobs.py:538-545` use stand-in `Issue` texts (not the real ones) and keep passing; extend with a per-code equality test (log line == dialog text, UI-SPEC check 6).

Old-question pins (the seam): the path-variable question today goes through `MainWindow._question`, which tests replace at fixture level (all patch `main_window.MainWindow._question`): `tests/test_main_window.py:115-121`, `tests/test_main_window_root.py:70-80`, `tests/test_main_window_import.py:134-140`, `tests/test_main_window_chooser.py:123-129`, `tests/test_main_window_migration.py:177-183`, `tests/test_main_window_project.py:65-71, 2474-2483`, `tests/test_main_window_catalog_jobs.py:175-178, 393-398, 511-519`, and silent guards in `tests/test_startup.py:64`, `tests/test_scratch_root.py:40`, `tests/test_checkout_warning.py:113`, `tests/test_main_window_addons.py:105, 321`, `tests/test_main_window_catalog.py:488`. `_question` stays (Pin confirm still uses it, main_window.py:3208), so the guard-only patches keep compiling but **stop protecting against a real dialog**: a path-variable offer in those tests would now hit `PathVarsDialog.exec()` for real. Hence the conftest guard in the Test Infrastructure section is mandatory.
Assertions on the old question text/args that must move to the new dialog's rows: `tests/test_main_window.py:485-498` (`args[0] is w`, `"KICAD_LIB_GITHUB: (not set) -> {repo_str}" in args[2]`, `args[4] == No`), `673-688` (`test_path_var_question_names_the_settings_file`), `2321-2359` (real `REAL_QUESTION` in the guide-stays-usable test), `tests/test_main_window_root.py:1135-1140` (`title == "Change KiCad path variables?"`), `tests/test_main_window_catalog_jobs.py:354-357, 559` (title, `"ACME_3D" in h.questions[0][1]`, the will-offer-again log line), `tests/test_main_window_project.py:2489, 2500` (title plus `_question_parent` is the stand-in migration window or None). Also `tests/test_main_window.py:2552-2626` assert `w._question_parent is None` after a step: keep that attribute and its reset in `_end_path_var_step`.
Fixture seam recommendation: add one overridable method (for example `MainWindow._exec_path_var_dialog(self, dialog) -> bool`) and rewire each fixture's fake to append `(title, plain text of the rows)` to `make.questions` and return `make.answer`-derived bool, ideally through one shared helper in `tests/` so the six fixtures do not drift. Keep `make.questions`/`make.answer` names to limit churn.

### Catalog variables, D-11
`MainWindow._catalog_vars()` (3814-3819) returns `catalog_manifest.path_vars(self._root, record.libraries) or {}` for every entry of `catalog.json` (returns `{}` for an unreadable record). `manifest.path_vars` skips names failing `valid_var_name` and folders failing `safe_var_folder`, sorted by id (manifest.py:142-156). That is "every library in the catalog record"; it does not check that the folder exists, so a `Problem: folder missing` library still yields a row. D-11 says "installed"; keeping `_catalog_vars()` unchanged keeps the automatic offers and the on-demand rows identical (one source of truth). Flag as a minor open point rather than filtering. [VERIFIED: manifest.py:69-83, 142-156]
Names for consequence lines: `catalog.names.display_name(id, entry, *, url, curated)` returns `entry.name` when recorded, else the curated name, else `owner/repo`, else the id (names.py:18-48). The curated Würth name is `Würth Elektronik` per UI-SPEC. `catalog.status.row_statuses` also exposes `Row.name` but needs disk reads; use `display_name`.
The dialog consequence text must show catalog names as plain text (`QLabel.setTextFormat(PlainText)`): `catalog.json` is hand-editable and untrusted (manifest.py docstring), and a name such as `A&B` or `<b>` must render as typed (UI-SPEC check 5).

## Dialog Design Notes (PathVarsDialog)

Verified offscreen this session (probe scripts in the session scratchpad, results quoted):
- A `QDialogButtonBox` with `Change Variables` (`AcceptRole`, `setAutoDefault(False)`) and `Keep Current Variables` (`RejectRole`, `setDefault(True)`) reports default flags `change=False keep=True`.
- With `exec()` window-modal: Enter -> result `0` (Rejected, so No), Esc -> `0`, window close -> `0`, clicking Change -> `1`; Ctrl+Return did nothing (neither accepted nor rejected). Modality printed `WindowModal`.
- Without `exec()` (`open()`): Enter -> result 0, Esc -> 0, close -> 0, click Change -> 1. Roles read back as `AcceptRole` / `RejectRole`.
- `dialog.focusWidget() is keep` is **False** offscreen (window not activated), so tests must assert `keep.isDefault()` / `not change.isDefault()` and may call `dialog.activateWindow()` and `QApplication.processEvents()` before asserting focus.
Therefore the safety contract holds with a standard `QDialogButtonBox`, no custom key handling needed; keep `change.setAutoDefault(False)` (QDialogButtonBox may promote the first AcceptRole button to default otherwise; do not rely on it, assert it).

Structure per UI-SPEC: lead `QLabel` (10pt bold via `HEADING_PT`, `PlainText`), folder `ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)` in Mono (`ElidedLabel` signature verified: `__init__(text="", parent=None, *, mode=..., full_tooltip=False)`, `set_full_text`; import_result.py:32-62), read-only 3-column `QTableWidget` (`NoEditTriggers`, `NoSelection`, `setWordWrap(False)`, `setTextElideMode(ElideMiddle)`, vertical header hidden, rows 28 px, header 28 px, at most 6 visible rows then vertical scroll, no horizontal scroll bar), consequence `QLabel`s (wrapped, `PlainText`), grey settings-file line (`ElidedLabel` Mono `MUTED`), second grey line (Question only), `QDialogButtonBox`. Minimum width 560, opens at 640 (`resize`), `theme.py` constants `MUTED`, `SP_XS..SP_XL`, `HEADING_PT`, `MONO_FAMILY`, `MONO_PT` exist. [VERIFIED: theme.py lines 12, 19, 22, 24-25]
Keep the copy builder (lead choice, folder line, consequence lines, at most 3 catalog lines then `also find {n} more libraries added from the catalog.`) in a pure function so it is unit-tested without Qt. The three lead cases of UI-SPEC depend on which changed variables are collection variables (`KICAD_LIB_GITHUB`, `CUSTOM_3DMODEL_DIR`) versus catalog ones.
Public surface to make tests cheap: `rows()` (list of `(var, now_text, after_text)`), `lead_text()`, `consequence_texts()`, `settings_file_text()`, `answer()` / `changed` bool, the button box, a `variant` constant. The dialog class takes plain data (rows, folder, settings file, catalog names) and imports nothing from `main_window` (UI-SPEC).
Window-modal exec over `self._question_parent or self` mirrors `_question`; QDialog `exec()` of a WindowModal dialog keeps the User Guide usable (existing test asserts this for the QMessageBox, which is a QDialog).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Middle elision with tooltip | a second elision widget | `ElidedLabel` (import_result.py) for folder and settings-file lines; `QTableWidget.setTextElideMode(ElideMiddle)` plus per-item tooltip for cells | UI-SPEC "do not write a second elision widget" |
| Outcome dialogs for the Error variant | a new QMessageBox or QDialog | `MainWindow._notify` / `_notify_issues` -> `notify.show_outcome` | One dialog per refusal, recorded by the `dialogs` fixture |
| Which variables to cover / order / wanted values | new path logic | `_desired_path_vars` + `_plan_changes` in `library_scanner.py`, `MainWindow._catalog_vars()` | Single source of truth for automatic offers and the menu item |
| Shortcut/duplicate detection | a manual loop | one test enumerating `QAction.shortcut()` over all menus vs the CLAUDE.md list | PITFALLS 32 |
| Busy state | new flags | `_library_actions_busy` / `_switch_refusal` (already includes `_path_var_busy`) | Item disables for the whole step for free |
| Atomic write / backup of `kicad_common.json` | anything | existing `fsutil.atomic_write_text`, `fsutil.backup_file`, `_prune_backups` inside `sync_kicad_path_vars` | Untouched by this phase |

**Key insight:** every behaviour here already exists; the phase re-homes it. Anything that tempts a rewrite (the KiCad-open box, the finishing state, the dialog parent rules, the atomic write) is out of scope by D-09.

## Common Pitfalls

### Pitfall 1: Shared `_read_config` texts leak into the Pin step
See Trap 1 above. **Avoid:** parameterise the consequence clause; test the Pin step's text separately. **Warning sign:** a Pin refusal log line saying "the path variables were not changed".

### Pitfall 2: Ordering inside `_build_menu`
`_rebuild_recent_menu()` is called at the end of the library-items block and runs `_refresh_library_actions()`, which dereferences every library action. Creating `_act_path_vars` after that call raises `AttributeError` at window construction. Also `_build_menu` runs before `_build_ui` (main_window.py:680-681): `_refresh_tick_lock` must keep its `getattr(self, "_select_all_btn", None) is None` guard and the new actions must exist before it can run.

### Pitfall 3: QAction moved or duplicated and shortcuts
Moving an action keeps its shortcut (default `WindowShortcut` context; the actions are children of the window and are in a menu of its menu bar). Failure mode is a *duplicate* action with the same shortcut: Qt reports an ambiguous shortcut and neither fires. Never create `QAction`s a second time; do not give Select All / Deselect All / KiCad Path Variables... any shortcut (not Ctrl+A: text widgets use it). Test: enumerate all actions of all menus and assert no two share a non-empty shortcut. [VERIFIED: probe this session for move/shortcut retention; ambiguous-shortcut behaviour is documented Qt behaviour, ASSUMED beyond that probe]

### Pitfall 4: Mnemonic clashes
UI-SPEC table (verified unique per menu by hand and by `QKeySequence.mnemonic` probes): bar F L K S H; File I X; Libraries R S D A M C; KiCad G R; Settings L F V P; Library Folder O N K L H; Help U A. `Library &Catalog...` already carries the C. `Re&scan` becomes `&Rescan`. The existing test `test_menu_order` pins `["N","O","K","L","h"]` and must be rewritten to O N K L H (Open first). A literal `&` in a shown text must be doubled; `_rebuild_recent_menu` already does `.replace("&", "&&")`.

### Pitfall 5: Disabled actions ignore `.trigger()`
A test (or a stale shortcut) cannot reach the busy-refusal branch of the KiCad Path Variables handler through `.trigger()` while the item is disabled (probed). Test the slot directly for the refusal, and `.trigger()` for the enabled path.

### Pitfall 6: Offscreen focus and menu width
`focusWidget()` is not the keep button offscreen; assert `isDefault()`. The natural `sizeHint()` of a 4-item menu was 711 px in the offscreen fusion style (not a representative metric), so the UI-SPEC "no clipped item text at 352" backstop must be written like the existing `test_menu_fits_twelve_updates` (compare `actionGeometry(action).right() <= menu.width()` after `ensurePolished()`/`resize(sizeHint())`), not as an absolute pixel claim. [VERIFIED: probe_menu output]

### Pitfall 7: Help section keys (PITFALLS 32)
The saved last section is `help/last_topic`-style data keyed by `{page}#{anchor}` where the anchor is `section_anchor(<h3> text)`. `TOC_STRUCTURE` keys and every `<h3>` text must stay byte-identical; only paragraph/list/table text changes. Save/restore is `save_help_topic(entry.key)` / `load_help_topic()` and `show_topic(saved)` with a `partition("#")` page fallback (help_dialog.py:1292-1295, 1376-1378). Add the "pinned list of (page key, h3 anchor) pairs" test first, generated from `help_outline()` *before* any edit (so it records today's pairs), then edit text. Note: the Keyboard Shortcuts page has no `<h3>` and its text can grow freely; the Library Folder page's `<h3>KiCad path variables after a switch</h3>` must keep its exact text.

### Pitfall 8: CLAUDE.md slicing tests
`tests/test_docs_split.py` slices `### GUI Behavior` -> `### Menu Shortcuts` and `### Menu Shortcuts` -> `## Running the Tests`. A new `### Menu Bar` heading placed just above `### Menu Shortcuts` lands inside the GUI Behavior slice (fine for presence checks, and `Change Folder...` / `on the right **Rescan**` absence checks still pass). The Menu Shortcuts slice must not contain `Library Folder` or `Library Collection` (test_docs_split.py:247-250), so the shortcut list rows may name only the five menu titles. The existing assertion `"- `Ctrl+Shift+L` — Library Catalog..." in shortcuts` (line 289) fixes the row prefix: write rows as `` - `Ctrl+X` — Action text (Menu) ``, with the em dash, so the roadmap-criterion-3 test can parse `` `key` — text (Menu...) ``. Compare action text after stripping `&` and trailing `...`/dots (`Set KiCad Footprint Path` vs the action's `Set KiCad &Footprint Path...`). `test_claude_md_names_the_new_actions` reads `MIGRATE_TEXT` and `SETUP_CHOOSER_TEXT` (with `&` removed) in CLAUDE.md: keep those strings verbatim in the doc.

### Pitfall 9: Tests that must not pass by accident after the docs edit
`tests/test_help_dialog.py:735` asserts `"No is the default"` in the catalog page's Path variables section; `:671` asserts `"File"` and `"Library Catalog..."` among the catalog page's words; `:88-98` the shortcuts page rows; `:1512-1518` keep `"asks nothing and only the log says so"`, `"Set Path Variables..."`, `"The question opens over the window you used."`, `"If you close that window before it shows, it opens over the main window."` (UI-SPEC keeps the automatic-offer meaning of the first). Update the first two for the new wording and keep the last three phrases in the page text.

### Pitfall 10: In-app sentences with `File >`
`kicad_setup.py:259-260` and `270` (`Switch with File > Use KiCad's Folder`), `collection.py:473` (`Use File > Open Library Collection... to open it.`) are pinned by `tests/test_checkout_check.py:132, 149` (`"File > Use KiCad's Folder" in text`) and `tests/test_collection.py:486, 690`. Change source and tests together. Docstrings in `main_window.py` (134, 139, 959, 967, 1096, 1315, 1332, 3612) say `File >`; update the comments in the same edit so the final grep is clean.

## Docs and Strings Inventory (every `File >` surface)

[VERIFIED: grep of `File > | File &rarr; | File menu` over code, scripts and docs this session; counts exclude `.planning`]

| Surface | Lines | Change |
|---------|-------|--------|
| `kicad_lib_manager/widgets/help_dialog.py` (CRLF) | 142-159 (four+one bullets, order New, Open, Use, Recent, Show), 161-165, 182-194 (path variables h3 body), 226 (`File &rarr; Set KiCad Footprint Path`), 428 and 603 (`switch with File &rarr; Use KiCad's Folder`), 435 (`File &rarr; " + CHOOSER_TEXT`), 459 (`File &rarr; Import Part...` stays), 526 (`Set KiCad Footprint Path in the File menu`), 675 (Library Catalog), 925-928 (catalog Path variables paragraph), 936 (Migrate), 1012 (Restore Backup), 1060-1069 (shortcuts table, add a Menu column and the paragraph), selecting page (317-322, add the Libraries > Select All / Rescan Libraries sentence), Check Atomic Parts paragraph (~303, add `Libraries &rarr; Check Atomic Parts...`) | Text only; no `<h3>` and no `TOC_STRUCTURE` change. Table arrow style is `&rarr;`. |
| `CLAUDE.md` (CRLF, very long lines) | line 28 (`File > Import Part...`, stays), 55-57 (switching "in the File menu (...)", Use KiCad's Folder / Recent / Show), 57 (`Change KiCad path variables?`, No is the default), 67 (Library Catalog bullet; remove "right under Import Part..."), 72 (Change KiCad path variables question), 90 (`File > Import Part...`, `Rescan ... also in the File menu`), 105 (`Ctrl+K — Set KiCad Path`) plus Migrate/Check Atomic/Generate/Restore/Pin paths, Dialogs bullet (`KiCad Path Variables` titles), new bullet for the on-demand item, new `### Menu Bar` block, `### Menu Shortcuts` becomes the full 11-row list with menus | Use Edit with exact substrings from `grep -o -n` output; the file has 144 lines, some ~10k chars. |
| `README.md` (CRLF) | 39 (`Change KiCad path variables?`. No is the default), 43 (`Open Library Collection... (File menu)` plus stale `Change Folder...` button sentence to delete), 44 (`New Library Collection... (File menu)`), 79 (`File > Library Catalog...`) | `Settings > Library Folder > ...`, `Libraries > Library Catalog...`, name the dialog and `Keep Current Variables`. `tests/test_docs_split.py` slices README by headings (`## Choosing or creating a collection`, `## Libraries and licences`) and reads tokens `Library Catalog...`, `ThirdParty`, `catalog.json`, `own licence`. |
| `kicad_lib_manager/kicad_setup.py` (CRLF) | 259-260, 270 | `Settings > Library Folder > Use KiCad's Folder`; tests `tests/test_checkout_check.py:132, 149` |
| `kicad_lib_manager/collection.py` (CRLF) | 473 | `Settings > Library Folder > Open Library Collection...`; tests `tests/test_collection.py:486, 690` |
| `scripts/catalog/collection/CLAUDE.md` (LF) | 11, 44, 54 | `File > Library Catalog...` -> `Libraries > Library Catalog...`; `File > Import Part...` stays |
| `scripts/catalog/collection/README.md` (LF) | 33 | `**File > Library Catalog...` -> `**Libraries > Library Catalog...` |
| `scripts/split/collection/CLAUDE.md` (CRLF) | 43 | `File > Import Part...` stays (verify no other path) |
| `scripts/catalog/wurth_to_catalog.py` (LF) | 612 | `File > Restore Backup (Ctrl+R)` -> `KiCad > Restore Backup (Ctrl+R)`; `tests/test_wurth_to_catalog.py` has no `Restore` match (grepped), re-run it |
No match in `tests/` for the scripts' output files except `tests/test_docs_split.py:155` (a comment) and `tests/test_wurth_to_catalog.py` (loads the script). The final acceptance grep (UI-SPEC check 7): no `File > Library Catalog`, `File > Restore Backup`, `File > Migrate`, `File > Pin`, `File > Use KiCad's Folder`, `File > Open Library Collection`, `File > Set KiCad Footprint Path` in CLAUDE.md, the guide, README, code strings or script templates.
The User Guide picture question (CONTEXT "Specifics"): the guide shows no menu-bar picture today (page text is HTML strings; the Keyboard Shortcuts page is a table), so no `qt-doc-pictures` refresh is required; UI-SPEC says none is required.

## Test Infrastructure

### The `dialogs` recorder and the real-modal guard (verified)
- `dialogs` (autouse, tests/conftest.py:621-636) replaces `notify.show_outcome` with a recorder; `dialogs.calls` holds `OutcomeCall(parent, title, lines, level, done)`; `dialogs.real` is the real function.
- `_no_real_message_box` (autouse, 639-664) monkeypatches **`QMessageBox.exec`** to raise `AssertionError` and records titles; `@pytest.mark.real_dialogs` switches it off for a test that opens one on purpose (marker registered in `pyproject.toml`). A test that patches `QMessageBox.exec` itself overrides it.
- The guard does **not** cover a `QDialog` subclass: `PathVarsDialog.exec()` would block (until the 300 s thread timeout) in any test whose flow reaches it. Required addition to `tests/conftest.py` (CRLF, Edit tool): an autouse fixture that patches `PathVarsDialog.exec` to raise unless `real_dialogs`, plus a recorder of the dialog's variant/rows if useful. Also reword the `real_dialogs` marker description in `pyproject.toml` (CRLF) to mention the path-variables dialog.
- Existing tests that "protect" with `monkeypatch.setattr(MainWindow, "_question", lambda ...: No)` (test_startup, test_scratch_root, test_checkout_warning, test_main_window_addons, test_main_window_catalog) rely on the question being the seam; after this phase the conftest guard plus a default answer for the new seam should cover them so they need no edits. Run the quick suite; any test that now trips the guard reveals an unmocked offer.

### Testing the dialog offscreen without blocking
1. Layout, roles and content: construct `PathVarsDialog(...)` directly, `qtbot.addWidget(dialog)`, `dialog.show()` or `dialog.open()`, assert (no `exec`). Esc/Enter/close/click give `result()` 0/0/0/1 (probed). Use `QTest.keyClick(dialog, Qt.Key_Escape)` and `Qt.Key_Return`.
2. Geometry backstop (UI-SPEC long-text): resize to 640 and `qtbot.waitExposed`, check no horizontal scroll bar (`table.horizontalScrollBar().isVisible()` false), the 150-character path's cell text is elided (`"…"` in the displayed text) with the full text as tooltip, dialog width unchanged.
3. The real `exec()` path through `MainWindow`: use the existing probe pattern of `tests/test_main_window.py:2273-2318` (`_owned_single_shot`, `QApplication.activeModalWidget()`, `box.reject()` as the safety net) under `@pytest.mark.real_dialogs`; assert `windowModality() == WindowModal` and `parent() is w` and that the User Guide row can be clicked meanwhile.
4. Through the app flow without a real dialog: the shared seam fake (see above) records the dialog instance; assertions read its `rows()` and `variant`.
5. No test may use a real `QMessageBox` for the Error variant: it goes through `dialogs.calls` (title `KiCad Path Variables`, parent = origin window, level by `notify.level_for`).

### Menu test helper
A `menu_actions(window)` helper (UI-SPEC) returning an ordered mapping `"Settings > Library Folder > Open Library Collection..." -> QAction` with separators as sentinels, mnemonic `&` removed and `&&` read as `&`; walk `window.menuBar().actions()` recursively through `action.menu()`. Put it in a small importable `tests/` module (the suite already imports sibling helpers, `pythonpath = ["."]`) or in `conftest.py`.

## Validation Architecture

> Required: `workflow.nyquist_validation` is `true` in `.planning/config.json`.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + pytest-qt (`qt_api = "pyside6"`), pytest-xdist (`-n 8 --dist worksteal`), pytest-timeout (300 s, thread method) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`; offscreen via `os.environ["QT_QPA_PLATFORM"] = "offscreen"` in `tests/conftest.py:17` |
| Quick run command | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (add file paths for a slice) |
| Full suite command | `env/Scripts/python.exe -m pytest --full` (about 7 min; the quick run is about 90 s per project memory) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| MENU-01 | Menu bar titles `File, Libraries, KiCad, Settings, Help`; each menu's items, order and separators exactly as UI-SPEC; moved actions are the same objects | offscreen unit | `env/Scripts/python.exe -m pytest tests/test_menu_regroup.py -x -q --tb=short -p no:cacheprovider` | ❌ Wave 0 (new) |
| MENU-01 | Mnemonics unique per menu and across the bar, equal to the UI-SPEC table; Select/Deselect enabled-state and tip parity with the two buttons in every state (locked, checking, scan, refresh); Library Catalog stays enabled during a scan and keeps `(n updates)`; menu width backstop at 352 | offscreen unit | `... pytest tests/test_menu_regroup.py tests/test_main_window_catalog.py tests/test_main_window_project.py tests/test_main_window_catalog_jobs.py -x -q ...` | ❌ new + ✅ existing files edited |
| MENU-02 | Library Folder submenu order (Open, New, Use KiCad's Folder, Recent, separator, Show); Recent rebuilds on the submenu's `aboutToShow`; Library Catalog is last in Libraries; library-folder items and KiCad Path Variables... disabled by `_library_actions_busy` | offscreen unit | `... pytest tests/test_main_window_root.py tests/test_main_window_catalog.py tests/test_menu_regroup.py ...` | ✅ edit `test_main_window_root.py:244, 1087, 1364, 2031`; ❌ new cases |
| MENU-03 | The (shortcut, text, menu) triples of all actions equal the CLAUDE.md `### Menu Shortcuts` list (11 shortcuts unchanged), no action carries Ctrl+A, no duplicate shortcuts, the three new items carry none | offscreen + doc parse | `... pytest tests/test_menu_regroup.py tests/test_docs_split.py ...` | ❌ new; ✅ `test_docs_split.py` edited |
| MENU-03 | No `File >` path survives in CLAUDE.md, README, guide, in-app strings, script templates; guide `(page, h3 anchor)` pairs unchanged; guide reopens on a saved section after the edit; shortcuts page names the five menus and has the Menu column | unit | `... pytest tests/test_help_dialog.py tests/test_docs_split.py tests/test_checkout_check.py tests/test_collection.py tests/test_wurth_to_catalog.py ...` | ✅ edit all; ❌ new pinned-anchor test |
| D-09 | `PathVarsDialog` (Question): buttons/roles, Keep default and Esc, Change not default, Enter answers No, rows for collection and catalog variables, `not set`, elided paths with tooltip, settings-file line, `A&B` as typed, 7 rows scroll at 6, one-row not padded | offscreen unit (no exec) | `... pytest tests/test_path_vars_dialog.py -x -q ...` | ❌ Wave 0 (new) |
| D-09 | Every caller reaches the same dialog (switch, Generate Tables, Install Part, catalog Add/Reinstall, catalog Set Path Variables, menu item); No keeps log lines, will-offer-again line, `_catalog_finish_after_vars`; origin parent rules; real window-modal exec leaves the guide usable | offscreen integration | `... pytest tests/test_main_window_path_vars.py tests/test_main_window.py tests/test_main_window_root.py tests/test_main_window_project.py tests/test_main_window_catalog_jobs.py ...` | ❌ new; ✅ fixtures rewired |
| D-10 | Menu item: Already right variant (Close only, `KiCad already uses these folders.`) when nothing differs; Error dialog `KiCad Path Variables` for missing / unreadable / worktree; for each of the five codes the dialog text equals the logged line character for character, also from the catalog button; refusal while a scan runs via the slot | offscreen integration | `... pytest tests/test_main_window_path_vars.py tests/test_kicad_config.py ...` | ❌ new; ✅ `test_kicad_config.py` edited |
| D-11 | Rows are `KICAD_LIB_GITHUB`, `CUSTOM_3DMODEL_DIR` and one per catalog library variable (e.g. `WE_3DMODEL_DIR`), in `_desired_path_vars` order; automatic offers still ask only when a row would change | unit + integration | `... pytest tests/test_catalog_path_vars.py tests/test_main_window_path_vars.py ...` | ✅ edit; ❌ new rows-helper test |
| Pin side effect | Pin step's `config.bad_json` / `config.bad_shape` text says "not pinned", not "path variables" (Trap 1) | unit | `... pytest tests/test_kicad_setup.py -x ...` | ✅ add assertion |

### Sampling Rate
- **Per task commit:** the touched slice (`pytest <files> -x -q --tb=short -p no:cacheprovider`), under about 30 s.
- **Per wave merge:** the quick suite (`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider`, about 90 s).
- **Phase gate:** quick suite green, plus `--full` once before `/gsd-verify-work`, plus `scripts/prepublish_scan.py --tree` (the guide and CLAUDE.md must hold no workstation path).

### Wave 0 Gaps
- [ ] `tests/test_menu_regroup.py` (new, LF): MENU-01/02/03 menu tree, shortcuts-vs-CLAUDE.md, mnemonics, busy states, select-all parity, width.
- [ ] `tests/menu_helpers.py` (or `conftest.py` fixture) with `menu_actions(window)`.
- [ ] `tests/test_path_vars_dialog.py` (new, LF) for the widget and the pure copy builder.
- [ ] `tests/test_main_window_path_vars.py` (new, LF) for callers, on-demand item and five-code equality.
- [ ] `tests/conftest.py` autouse guard for `PathVarsDialog.exec` (Edit tool; CRLF) and the shared fake for the path-variable seam (used by the six fixtures).
- [ ] Pinned `(page key, h3 anchor)` list test in `tests/test_help_dialog.py`, **generated from `help_outline()` before the guide edit**.
- [ ] Framework install: none.

## Security Domain

`security_enforcement` is true, ASVS level 1, block on high. [VERIFIED: .planning/config.json]

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2 Authentication / V3 Session / V4 Access Control | no | local single-user desktop app |
| V5 Input Validation | yes | The dialog displays strings from `catalog.json` (hand-editable, may come from another machine) and KiCad's settings file: render every label and cell as plain text (`Qt.TextFormat.PlainText`, `QTableWidgetItem` text is plain), never rich text; library names and variable names are already validated at load (`valid_var_name`, `safe_var_folder` in `catalog/manifest.py`, 110-139) |
| V6 Cryptography | no | none |
| V12 Files and Resources (write safety) | yes | The write itself is unchanged: backup first, re-parse to prove only `environment.vars` changed, atomic replace (`sync_kicad_path_vars`); the dialog adds no write path. `Change Variables` must be a deliberate click: not default, no mnemonic, no shortcut (verified Enter and Ctrl+Return do not accept) |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Rich-text injection through a library name (`<a href>`, `&` entities) in the consequence line | Spoofing / Tampering | `setTextFormat(PlainText)`; test with `A&B` and `<b>x</b>` names |
| An accidental write to KiCad's settings file by Enter or Space | Tampering | `Keep Current Variables` default and initial focus; `Change Variables` `autoDefault` off; tests assert Enter/Esc/close return No |
| A path-variable name that targets a system variable via a hand-edited catalog | Elevation | existing allow-rules in `manifest.valid_var_name` (system names and prefixes refused); unchanged |

## Code Examples

### Rows helper (shape, discretion on the name)
```python
# library_scanner.py (Qt-free). Reuses _desired_path_vars/_read_config; never writes, logs or asks.
@dataclass(frozen=True)
class PathVarRows:
    config_file: Path
    rows: tuple[tuple[str, str | None, str], ...]   # (variable, current value or None, wanted value), _desired_path_vars order

    @property
    def changes(self) -> list[tuple[str, str | None, str]]:
        return [(var, old, new) for var, old, new in self.rows if old != new]

def path_var_rows(repo_root: Path, *, config_base: Path | None = None,
                  extra_vars: Mapping[str, str] | None = None) -> PathVarRows | Issue:
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return Issue(Severity.WARNING, "config.dir_not_found", DIR_NOT_FOUND_TEXT)
    config_file = config_dir / "kicad_common.json"
    if not config_file.exists():
        return Issue(Severity.WARNING, "config.not_found", not_found_text(config_dir.name))
    read = _read_config(config_file)
    if isinstance(read, Issue):
        return read
    _src, _config, old_vars = read
    desired = _desired_path_vars(repo_root, extra_vars)
    return PathVarRows(config_file, tuple((k, old_vars.get(k), v) for k, v in desired.items()))
```
Factor the five sentences into module constants/functions so `sync_kicad_path_vars`, the helper and the tests use one definition (the dialog and log then cannot drift).

### Menu walk helper
```python
# tests/menu_helpers.py (new, LF)
from PySide6.QtGui import QAction

def _plain(text: str) -> str:
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")

def menu_actions(window) -> dict[str, QAction | None]:
    """Ordered 'Menu > Sub > Item' -> QAction; a separator maps to None under 'Menu > ---<n>'."""
    found: dict[str, QAction | None] = {}
    def walk(menu_action, prefix):
        menu = menu_action.menu()
        for index, action in enumerate(menu.actions()):
            if action.isSeparator():
                found[f"{prefix} > ---{index}"] = None
            elif action.menu() is not None:
                found[f"{prefix} > {_plain(action.text())}"] = action
                walk(action, f"{prefix} > {_plain(action.text())}")
            else:
                found[f"{prefix} > {_plain(action.text())}"] = action
    for top in window.menuBar().actions():
        walk(top, _plain(top.text()))
    return found
```

### Shortcut test (roadmap criterion 3), outline
Parse CLAUDE.md `### Menu Shortcuts` rows with `r"^- `([^`]+)` — (.+?)(?: \(([A-Za-z]+)[;)])"`, collect `{shortcut: (text, menu)}`; build the same from `menu_actions` for every action with a non-empty `shortcut()`; compare normalised text (`&` stripped, trailing dots stripped, `Library Catalog... (n updates)` compared at count 0), the top-level menu, and assert the set of shortcuts equals the eleven of D-07. Optionally compare the guide shortcuts page rows too (three-way).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| All actions in File | Five menus by subject | this phase | tests and docs name new paths |
| `Change KiCad path variables?` QMessageBox (Yes/No, No default) | Now / After QDialog (Keep Current Variables default, Change Variables clicked) | this phase | seam moves from `_question` to a dialog seam |
| Settings step silent when KiCad settings unreadable | menu item says why (Error variant) | this phase | `requested=True` flow, no new dialog |

**Deprecated/outdated:** `ROADMAP.md` Phase 19 criterion 1 and `REQUIREMENTS.md` MENU-01/MENU-02 wording (four menus, Pin/Set Path under KiCad, "Choose library folder..." naming); update at phase completion.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Giving `_read_config` a consequence parameter and letting the Pin step say "the Atomic_ libraries were not pinned in KiCad" is acceptable to the owner (UI-SPEC rewrites only the path-variable wording and says "exactly the five rows") | Path-Variable Step Inventory, Trap 1 | A Pin refusal would otherwise misleadingly say "path variables were not changed", or the owner may want it left alone; low impact, one-line change either way |
| A2 | Reusing `requested=True` as the on-demand flag (instead of a separate flag) is acceptable; UI-SPEC says "an on-demand flag" and lists the catalog button for Already right | Flow recommendation | If a separate flag is wanted, add `_path_var_on_demand` cleared in `_end_path_var_step`; tests assert the cleared state |
| A3 | A second QAction with the same shortcut causes an ambiguous-shortcut non-firing in this app (documented Qt behaviour, not reproduced here) | Pitfall 3 | The no-duplicate-shortcut test is cheap insurance regardless |
| A4 | Leaving `fs.read_failed` / `fs.bad_encoding` texts (which name `kicad_common.json`) unrewritten satisfies D-10 | Trap 2 | The Error dialog for an unreadable file may show a non-plain sentence; the owner may want these rewritten too |
| A5 | Keeping `_catalog_vars()` unfiltered (a catalog entry whose folder is gone still yields a row) satisfies "every library installed" | Catalog variables, D-11 | A row for a missing library appears in the table; filtering by `entry_folder(...).is_dir()` is a small change if wanted |

## Open Questions

1. **Pin step wording for the shared `config.bad_json` / `config.bad_shape` texts (Trap 1).**
   - What we know: the two issues are produced in `_read_config` and returned unchanged by `sync_kicad_chooser`.
   - What's unclear: whether the owner wants the Pin step to get its own consequence clause.
   - Recommendation: parameterise (default = path variables) and pass the pin clause from `kicad_setup.py`; mention it in the plan summary.
2. **`fs.read_failed` / `fs.bad_encoding` plain wording.**
   - Unreadable settings file by permission or encoding gives a sentence naming `kicad_common.json`.
   - Recommendation: out of scope per "exactly these five rows"; note it in the plan as known.
3. **ROADMAP.md / REQUIREMENTS.md text for MENU-01/MENU-02 and Phase 19 criteria** should be brought in line with D-01 when the phase completes (owner-visible docs).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Project venv `env/Scripts/python.exe` | all tests | ✓ | CPython 3.14 (per CLAUDE.md; ran pytest here) | none needed |
| PySide6 offscreen platform | dialog and menu tests | ✓ | 6.12.0 (UI-SPEC inventory; probes ran offscreen this session) | none needed |
| pytest, pytest-qt, pytest-xdist, pytest-timeout | gate | ✓ | smoke run of 35 tests passed in 5 s | none needed |
| KiCad install | not needed (tests build their own config) | n/a | n/a | `KICAD_TEST_HIDE_KICAD=1` reproduces CI |
| Network, git | not needed by this phase | n/a | n/a | n/a |

**Missing dependencies with no fallback:** none. **With fallback:** none.

## Sources

### Primary (HIGH confidence, read this session)
- `kicad_lib_manager/main_window.py` (lines 100-240 constants, 590-690 init, 718-956 menus and library actions, 1090-1230 action bar and busy, 1380-1395, 1742-1871 busy and tick lock, 2025-2053, 2370-2390, 2955-3399 path-var step, 3480-3615, 3792-3819, 4040-4084)
- `kicad_lib_manager/library_scanner.py` (1-430: `_read_config`, `_plan_changes`, `_desired_path_vars`, `current_path_vars`, `would_change_path_vars`, `sync_kicad_path_vars`, `_path_var_refusal`)
- `kicad_lib_manager/kicad_setup.py` (14-30, 250-275, 286-316, 428-452), `kicad_lib_manager/fsutil.py` (read_source and Issue texts), `kicad_lib_manager/catalog/manifest.py` (1-160), `kicad_lib_manager/catalog/names.py`, `kicad_lib_manager/catalog/status.py` (Row, row_statuses), `kicad_lib_manager/widgets/import_result.py` (`ElidedLabel`), `kicad_lib_manager/widgets/help_dialog.py` (136-230, 296-325, 905-935, 1040-1203), `kicad_lib_manager/widgets/theme.py` (constants)
- `tests/conftest.py` (596-666), `tests/test_main_window.py`, `tests/test_main_window_root.py`, `tests/test_main_window_project.py`, `tests/test_main_window_catalog_jobs.py`, `tests/test_main_window_catalog.py`, `tests/test_main_window_import.py`, `tests/test_help_dialog.py`, `tests/test_docs_split.py`, `tests/test_kicad_config.py`, `tests/test_notify.py` (excerpts cited by line)
- `.planning/phases/19-menu-regroup/19-CONTEXT.md`, `19-UI-SPEC.md`, `.planning/research/PITFALLS.md` pitfall 32, `.planning/todos/pending/2026-11-27-path-variable-question-dialog.md`, `.planning/ROADMAP.md` Phase 19, `.planning/config.json`
- Offscreen Qt probes written to the session scratchpad and run with the project venv (`env/Scripts/python.exe -I`): button box default/Esc/Enter/close/click results (exec and non-exec), moved-action shortcut retention and two-menu membership, disabled `trigger()` no-op, menu sizeHint behaviour, `QKeySequence.mnemonic` results

### Secondary / Tertiary
- None. No web sources were needed; the phase is in-repo and Qt behaviour was probed directly.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, nothing new is installed.
- Architecture: HIGH, every call site and line was read this session.
- Pitfalls: HIGH for the in-repo traps (shared `_read_config`, `_question` seam, ordering, docs slices); MEDIUM for Qt ambiguous-shortcut behaviour (documented behaviour, not reproduced).
- Test blast radius: HIGH for the files listed (grep-verified), MEDIUM for completeness of tests that only fail at runtime when the new guard trips; the first quick run after the guard lands will list any stragglers.

**Research date:** 2026-12-04
**Valid until:** 2026-12-18 (code is moving; re-grep `_question`, `File >` and menu indexing before planning if other phases land first)
