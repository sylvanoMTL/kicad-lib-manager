# Phase 19: Menu Regroup - Pattern Map

**Mapped:** 2026-12-04
**Files analyzed:** 14 (3 new source/test, 11 modified groups)
**Analogs found:** 14 / 14 (all tracked; checked with `git ls-files`)

Line numbers for `main_window.py` and `library_scanner.py` come from 19-RESEARCH.md (read this session) and the excerpts read here; re-check before editing. CRLF files (main_window.py, library_scanner.py, kicad_setup.py, collection.py, help_dialog.py, CLAUDE.md, README.md, tests/conftest.py and most tests/test_main_window*.py) are edited with the Edit tool only. New files are LF.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `kicad_lib_manager/widgets/path_vars_dialog.py` (new) | component (modal dialog) | request-response | `kicad_lib_manager/widgets/choose_folder_dialog.py` + `ElidedLabel` in `widgets/import_result.py` | role-match |
| `kicad_lib_manager/main_window.py` (menus) | controller/config | event-driven | itself: `_build_menu`, `_add_library_menu_items`, `_refresh_tick_lock` | exact |
| `kicad_lib_manager/main_window.py` (path-var wiring) | controller | request-response | itself: `_confirm_path_var_changes`, `_ask_path_var_changes`, `_question` | exact |
| `kicad_lib_manager/library_scanner.py` | service | transform | itself: `would_change_path_vars`, `_desired_path_vars`, `_plan_changes` | exact |
| `kicad_lib_manager/kicad_setup.py`, `collection.py` | service (strings) | transform | themselves | exact |
| `kicad_lib_manager/widgets/help_dialog.py` | component (docs text) | static | itself | exact |
| `CLAUDE.md`, `README.md`, `scripts/split/**`, `scripts/catalog/**` | docs/templates | static | themselves | exact |
| `tests/menu_helpers.py` (new, or in conftest) | test utility | transform | `file_menu()` helper in `tests/test_main_window_root.py:244` | role-match |
| `tests/test_menu_regroup.py` (new) | test | event-driven | `tests/test_main_window_catalog.py:157-170`, `tests/test_main_window_import.py:243-256` | role-match |
| `tests/test_path_vars_dialog.py` (new) | test | request-response | `tests/test_main_window.py:2321-2359` (real-dialog test), `tests/test_notify.py` | role-match |
| `tests/test_main_window_path_vars.py` (new) | test | request-response | `tests/test_main_window_catalog_jobs.py` harness, `tests/test_main_window.py:485-498, 673-688` | role-match |
| `tests/conftest.py` | test infra | guard | `_no_real_message_box` fixture (lines 639-664) | exact |
| existing tests (list in RESEARCH "Tests that index the menu bar") | test | - | themselves | exact |

## Pattern Assignments

### `kicad_lib_manager/widgets/path_vars_dialog.py` (component, request-response)

**Analog:** `kicad_lib_manager/widgets/choose_folder_dialog.py` (layout, theme tokens, window-modal, buttons) and `kicad_lib_manager/widgets/first_run_dialog.py:138-142` (QDialogButtonBox roles).

**Imports / conventions** (choose_folder_dialog.py 10-24): relative imports, `from . import theme`, module docstring explains modality and who reads the result.
```python
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QTableWidget, QVBoxLayout, ...
)
from . import theme
from .import_result import ElidedLabel
```
Must not import `main_window`; takes plain data (rows, folder, settings file, catalog names).

**Dialog skeleton** (choose_folder_dialog.py 45-78):
```python
super().__init__(parent)
self.setWindowTitle("Open Library Collection")
self.setMinimumWidth(560)
self.setWindowModality(Qt.WindowModality.WindowModal)
outer = QVBoxLayout(self)
outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
outer.setSpacing(theme.SP_SM)
self._heading = QLabel("Open a library collection")
font = self._heading.font()
font.setPointSize(theme.HEADING_PT)
font.setBold(True)
self._heading.setFont(font)
self._body.setStyleSheet(f"color: {theme.MUTED};")
```
Add `setTextFormat(Qt.TextFormat.PlainText)` on lead and consequence labels (catalog names are untrusted; `A&B` must render as typed). Minimum width 560, `resize(640, ...)`.

**Elided folder / settings-file lines** (`widgets/import_result.py` 32-62):
```python
ElidedLabel(text, parent, mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
label.set_full_text(text)
```
Set Mono via `theme.MONO_FAMILY`/`theme.MONO_PT`; grey via `theme.MUTED`.

**Buttons / default / Esc (safety contract)** (first_run_dialog.py 138-142 and choose_folder_dialog.py 132-134 for `setAutoDefault(False)`):
```python
box = QDialogButtonBox()
self._quit_btn = box.addButton("Quit", QDialogButtonBox.ButtonRole.RejectRole)
button.setAutoDefault(False); button.setDefault(False)
```
For this dialog: `Change Variables` = `AcceptRole`, `setAutoDefault(False)`; `Keep Current Variables` = `RejectRole`, `setDefault(True)`; Already-right variant only `Close` (`RejectRole`, default). RESEARCH probe: Enter, Esc, close box all return Rejected; Ctrl+Return does nothing. Do NOT add the `Ctrl+Return` QShortcut used in choose_folder_dialog.py:141. Tests assert `keep.isDefault()`, not `focusWidget()` (offscreen not activated).

**Public surface for tests:** `rows()`, `lead_text()`, `consequence_texts()`, `settings_file_text()`, `variant`, button box; a pure copy-builder function (lead case by which variables changed; at most 3 catalog lines then `also find {n} more libraries added from the catalog.`). Table: `NoEditTriggers`, `NoSelection`, `setWordWrap(False)`, `setTextElideMode(ElideMiddle)`, 28 px rows, 6 visible rows then scroll, per-item tooltip, `not set` in `theme.MUTED`.

---

### `kicad_lib_manager/main_window.py` (menu regroup, controller, event-driven)

**Analog:** itself. Move placement only; never recreate a QAction (identity pinned by `_saved_tips` and `_refresh_busy_controls`, main_window.py ~1755-1766).

**Existing library-action block to re-home** (`_add_library_menu_items`, lines 828-866) now targets a `QMenu("&Library Folder", self)` submenu (parent = window, like `_recent_menu`). Order per D-05: Open, New, Use KiCad's Folder, Recent submenu, separator, Show. Copy as is:
```python
self._act_choose_folder = QAction(OPEN_COLLECTION_TEXT, self)
self._act_choose_folder.setToolTip(_OPEN_TIP)
self._act_choose_folder.setStatusTip(_OPEN_TIP)
self._act_choose_folder.triggered.connect(self._open_choose_folder)
...
self._recent_menu = QMenu(RECENT_COLLECTIONS_TEXT, self)
self._recent_menu.setToolTipsVisible(True)
recent_action = self._recent_menu.menuAction()
```
Move the two hooks from `file_menu` to the submenu:
```python
self._library_folder_menu.aboutToShow.connect(self._rebuild_recent_menu)
self._library_folder_menu.aboutToShow.connect(self._refresh_library_actions)
self._rebuild_recent_menu()   # keep the direct call at the end
```
`_act_path_vars` must exist before that final `_rebuild_recent_menu()` call because `_refresh_library_actions` gains `self._act_path_vars.setEnabled(not busy)` (busy = `_library_actions_busy`, which already includes `_path_var_busy`).

**Menu skeleton** (RESEARCH Pattern 1): five `bar.addMenu("&File"...)` with `setObjectName("menuFile"...)`, `setToolTipsVisible(True)`; `setMinimumWidth(352)` on Libraries and Settings (replaces File's 350). Rescan text becomes `&Rescan Libraries`. New object names: `menuLibraries`, `menuKiCad`, `menuSettings`, `menuLibraryFolder`, `menuRecentCollections`, `menuHelp`. Keep `_refresh_catalog_action` untouched (sets `_act_catalog` text in place).

**Select All / Deselect All: one source of truth** - extend the loop in `_refresh_tick_lock` (lines 1831-1849):
```python
busy = self._scan_running or self._refreshing
shown = tip if locked and not busy else ""
for button in (self._select_all_btn, self._deselect_all_btn):
    button.setEnabled(not busy and not locked)
    button.setToolTip(shown)
    button.setStatusTip(shown)
```
Add `self._act_select_all` / `self._act_deselect_all` (created in `_build_menu`, no shortcut, connected to `_on_select_all` / `_on_deselect_all`) to the same loop; when enabled set only the status tip (`Tick every symbol library and the footprint libraries they link to` / `Untick every symbol and footprint library`). Keep the `getattr(self, "_select_all_btn", None) is None` guard (actions are created before the buttons).

**Busy slot for the new item:** mirror `_on_set_kicad_path` (~3528-3531): log `_SCAN_RUNNING_TEXT` at info and `self._notify(_PATH_VARS_TITLE, [_SCAN_RUNNING_TEXT], "info")`; tests call the slot, not `.trigger()`.

---

### `kicad_lib_manager/main_window.py` (path-variable wiring, request-response)

**Analog:** `_confirm_path_var_changes` / `_ask_path_var_changes` / `_question` (lines 2969-3018). Keep `_confirm_path_var_changes(changes, names=())`, the `if names: return self._ask_kicad_open(...)` branch and the `_question_parent` set/clear. Replace only the `self._question(...)` call:
```python
def _confirm_path_var_changes(self, changes, names=()):
    self._path_var_asked = True
    self._question_parent = self._live_origin()
    try:
        return self._ask_path_var_changes(changes, names)
    finally:
        self._question_parent = None
```
New seam: `_exec_path_var_dialog(self, dialog) -> bool`: build `PathVarsDialog(parent=self._question_parent or self)`, `setWindowModality(WindowModal)`, `exec()`, return True only for `Change Variables` (same shape as `_question`, lines 2969-2978). Keep `_PATH_VAR_SEPARATE`, `_PATH_VAR_EFFECT`, `_PATH_VAR_WOULD_CHANGE` (the KiCad-open box still uses them).

**Entry point:** `_sync_path_vars(origin=None, requested=False)` (~3065-3079). On-demand: when `requested`, call the new read-only rows helper first; rows present and none differs -> show Already-right `PathVarsDialog`, then `_end_path_var_step`, `_refresh_root_tag`, `_refresh_library_actions`, end catalog finishing if set; otherwise fall through to `_start_path_var_check`. The Error variant is already `_notify_issues(_PATH_VARS_TITLE, issues, ("config.kicad_running",), ("config.retry", "config.declined"), origin=self._live_origin())` at 3132-3136; no new dialog code. The menu item connects `triggered` to `lambda: self._sync_path_vars(requested=True)`; catalog button already does `self._sync_path_vars(origin=d, requested=True)` (3595-3597). Settings-file path: `library_scanner.find_kicad_config_dir(CHECKOUT_CONFIG_BASE) / "kicad_common.json"`. Catalog names/folders: new helper walking `entry.vars` of `catalog.manifest.load(root)` with `names.display_name`; `self._catalog_vars()` stays the row source.

---

### `kicad_lib_manager/library_scanner.py` (service, transform)

**Analog:** itself. Row order and wanted values: `_desired_path_vars` (230-245); changes shape: `_plan_changes` (188-213) -> `list[tuple[str, str | None, str]]` (keep `confirm(changes)` signature); read-only generalisation of `would_change_path_vars` (267-284) and `current_path_vars` (248-264) -> new helper returning (settings file path, rows `(var, current|None, wanted)`) or the blocking `Issue`; no write, log or prompt.

**Issue rewrites** (codes, severities unchanged; exact new texts in 19-UI-SPEC "Error variant" table): `config.dir_not_found` (314-318), `config.not_found` (322-327; `{version}` = `config_dir.name`), `config.bad_json` (163-168), `config.bad_shape` (179-184), `config.worktree_refused` (142-148; `{folder}` = `repo_str`). Trap: `_read_config` is shared with `kicad_setup.py` (imports it, line 22; used at 446-448 and 522-524 for the Pin step). Add a keyword (for example `consequence="the path variables were not changed"`) and pass `"the Atomic_ libraries were not pinned in KiCad"` from `kicad_setup.sync_kicad_chooser`; leave `chooser.dir_not_found` (kicad_setup.py:434) alone. `fs.read_failed` / `fs.bad_encoding` are out of the five rewrites (open question).

---

### `tests/conftest.py` (test infra, guard) - mandatory

**Analog:** `_no_real_message_box` (lines 639-664). The existing guard patches only `QMessageBox.exec`; the new dialog is a plain `QDialog`, so fixtures that patch `MainWindow._question` as a silent guard stop protecting. Copy the pattern for `PathVarsDialog.exec`:
```python
from kicad_lib_manager.widgets.path_vars_dialog import PathVarsDialog
guard = SimpleNamespace(titles=[])
if request.node.get_closest_marker("real_dialogs") is None:
    def refuse(self, *args, **kwargs):
        guard.titles.append(self.windowTitle())
        raise AssertionError(f"{nodeid} opened a real modal message box ({title!r}): ...")
    monkeypatch.setattr(PathVarsDialog, "exec", refuse)
yield guard
if guard.titles:
    pytest.fail(f"{request.node.nodeid} opened a real modal message box: {guard.titles!r}")
```
Either extend `_no_real_message_box` or add a sibling; tests that exercise the dialog patch `MainWindow._exec_path_var_dialog` or `PathVarsDialog.exec` themselves (the guard runs earlier, so their patch overrides it). Rewire the fixtures that patch `main_window.MainWindow._question` as the path-var seam (list in RESEARCH: test_main_window.py:115-121, test_main_window_root.py:70-80, test_main_window_import.py:134-140, test_main_window_chooser.py:123-129, test_main_window_migration.py:177-183, test_main_window_project.py:65-71 and 2474-2483, test_main_window_catalog_jobs.py:175-178, 393-398, 511-519) to the new seam through one shared helper, keeping `make.questions` / `make.answer`.

---

### `tests/menu_helpers.py` and `tests/test_menu_regroup.py` (test, event-driven)

**Analogs:** `file_menu(window)` at `tests/test_main_window_root.py:244-245` (`window.menuBar().actions()[0].menu()`), `tests/test_main_window_catalog.py:157-170` (shortcut/place), `tests/test_main_window_catalog.py:468-482` (menu width via `actionGeometry`), `tests/test_main_window_import.py:243-256` (order with separators). Helper `menu_actions(window)` returns `{"Settings > Library Folder > Open Library Collection...": QAction}` with `&` stripped and `&&` read as `&`, plus separator positions. Tests: tree and order per UI-SPEC, identity of moved actions, shortcut set equals the CLAUDE.md `### Menu Shortcuts` list, mnemonic uniqueness, busy states with a scan running, `(n updates)` survives.

### `tests/test_path_vars_dialog.py`, `tests/test_main_window_path_vars.py`

**Analogs:** `tests/test_main_window.py:2321-2359` (`real_dialogs` marker, window-modal and guide stays usable; add a `PathVarsDialog` case), `tests/test_main_window.py:485-498, 673-688` (old question assertions to port), `tests/test_main_window_catalog_jobs.py:135-140, 503-508` (fake `changes = [(var, None, value)]`, `len(h.synced) == 1`), `tests/test_notify.py` (LF, dialog recorder). Include the five-code equality check (log line == dialog text) and the 7-row scroll / 150-char elide checks.

### Docs and strings

- `kicad_lib_manager/widgets/help_dialog.py` (CRLF): text only, no `<h3>` or `TOC_STRUCTURE` change; pin the `(page key, h3 anchor)` pairs in `tests/test_help_dialog.py`. Phrase pins live in `tests/test_help_dialog.py` and `tests/test_docs_split.py` (line 218 "File menu" wording; `test_docs_hold_no_workstation_path` at 131-132).
- `CLAUDE.md`: every `File >` path per UI-SPEC "CLAUDE.md"; new `### Menu Bar` block above `### Menu Shortcuts`; the shortcut test reads that list.
- Tests that pin old refusal text: `tests/test_kicad_config.py:263-311, 497-511`, `tests/test_main_window.py:466-482, 501-514`, `tests/test_main_window_project.py:2504-2526`.

## Shared Patterns

### Outcome dialogs (Error variant)
**Source:** `MainWindow._notify` / `_notify_issues` over `notify.show_outcome`; recorded by the `dialogs` fixture (`tests/conftest.py:621-636`, `dialogs.calls` of `OutcomeCall(parent, title, lines, level, done)`).
**Apply to:** the KiCad Path Variables... refusals; tests read `dialogs.calls`, never a real box.

### Window-modal over the origin window
**Source:** `_question` (main_window.py 2969-2978), `_live_origin` (~3081-3090), `_dialog_parent` (~3357-3370).
**Apply to:** `PathVarsDialog` (parent `self._question_parent or self`, deleted-origin fallback unchanged).

### Busy rules
**Source:** `_library_actions_busy` / `_switch_refusal` (~1192-1220), `_refresh_library_actions` (~928-956), `_refresh_busy_controls` (~1755-1766).
**Apply to:** `_act_path_vars` and every moved action; no new flags.

### Theme tokens
**Source:** `widgets/theme.py` (`MUTED`, `SP_XS..SP_XL`, `HEADING_PT`, `MONO_FAMILY`, `MONO_PT`); no new constant, glyph or colour.

## No Analog Found

None. The Now / After table dialog has no exact analog (no existing QTableWidget confirm dialog); use the structure above and the UI-SPEC layout.

## Metadata

**Analog search scope:** `kicad_lib_manager/widgets/`, `kicad_lib_manager/main_window.py`, `kicad_lib_manager/library_scanner.py`, `tests/conftest.py`, `tests/test_main_window*.py`
**Files scanned:** about 10 read or sampled; all analog paths verified in `git ls-files` output (`widgets/*`)
**Pattern extraction date:** 2026-12-04
