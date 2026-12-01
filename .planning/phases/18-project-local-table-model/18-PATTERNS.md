# Phase 18: Project-Local Table Model - Pattern Map

**Mapped:** 2026-12-01
**Files analyzed:** 14 (1 new foundation module, 2 new test files, 11 modified)
**Analogs found:** 14 / 14 (all tracked source; all paths repo-relative)

Line numbers are from the tree at the start of this phase. `main_window.py`, `table_generator.py`, `settings.py`, `kicad_process.py`, `collection.py`, `widgets/migration_dialog.py`, `widgets/backup_dialog.py`, `widgets/help_dialog.py`, `tests/conftest.py` and `tests/test_layering.py` are CRLF: edit with the Edit tool only. The new module is written LF.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `kicad_lib_manager/kicad_project.py` (NEW) | service (Qt-free foundation) | request-response (judge text -> state/Issue) | `kicad_lib_manager/catalog/pcm_ops.py` (`_kicad_state`, `closed_check`) + `kicad_lib_manager/collection.py` (`check_folder`, `FolderCheck`) | role-match |
| `kicad_lib_manager/table_generator.py` (mod) | service | file-I/O, batch | itself: `write_tables` (331-405), `add_library_entries` (525-) | exact |
| `kicad_lib_manager/library_scanner.py` (mod: `kicad_global_folders`) | utility | file-I/O (read) | `find_kicad_config_dir` / `newest_version_dirs` (55-90) | exact |
| `kicad_lib_manager/settings.py` (mod: history semantics) | utility | CRUD (QSettings) | `load_dest_history` / `add_dest_to_history` (162-179) | exact |
| `kicad_lib_manager/main_window.py` (mod: Destination -> project row, shared check, read-back, shadow line) | controller | event-driven, request-response | itself: `_prune_dest_items` (1272), `_on_generate` (2712), `_apply_existing_selection` (1796), `_refresh_busy_controls` (1397), `_on_browse_dest` (2797) | exact |
| `kicad_lib_manager/widgets/migration_dialog.py` (mod) | component | request-response | `_pick_model_file` (164-172) and `_pick_destination_folder` (175-180) in the same file | exact |
| `kicad_lib_manager/widgets/backup_dialog.py` (mod: one muted note) | component | request-response | itself | exact |
| `kicad_lib_manager/widgets/help_dialog.py` (mod: new h3) | component (static text) | transform | `HELP_PAGES["generating"]` (316-363) | exact |
| `tests/test_kicad_project.py` (NEW) | test | request-response | `tests/test_layering.py` style + the pcm_ops tests (injected `running=`) | role-match |
| `tests/test_main_window_project.py` (NEW) | test | event-driven | `tests/test_main_window_root.py`, `tests/test_main_window.py` (`make_window`) | role-match |
| `tests/conftest.py` (mod: project helper) | test fixture | config | `_isolated_user_state` (519-548) | exact |
| `tests/test_layering.py` (mod) | test | config | itself (`ALLOWED`, `_CODE`) | exact |
| `tests/test_write_tables.py`, `test_table_add_entries.py`, `test_table_merge.py`, `test_help_dialog.py`, `test_main_window_*.py` (mod: pinned wording) | test | - | list in RESEARCH "Existing tests that pin wording" | exact |

## Pattern Assignments

### `kicad_lib_manager/kicad_project.py` (NEW; service, request-response)

**Analog 1 (refusal shape, injected process check):** `kicad_lib_manager/catalog/pcm_ops.py`

Constants as sentence text, `Issue` returned (never raised), `running` injected so no test starts `tasklist` (lines 26-32, 74-87):
```python
KICAD_RUNNING_TEXT = (
    "KiCad is open. Close KiCad, then try again: it keeps its own list of installed add-ons and would undo this change."
)
KICAD_UNKNOWN_TEXT = (
    "The app could not check whether KiCad is open, so it changes nothing in KiCad's folders. "
    "Close KiCad if it is open, then try again."
)

def _kicad_state(running: Callable[[], list[str] | None]) -> tuple[Issue | None, tuple[str, ...]]:
    names = running()
    if names is None:
        return Issue(Severity.ERROR, "catalog.kicad_unknown", KICAD_UNKNOWN_TEXT), ()
    if names:
        found = tuple(names)
        return Issue(Severity.ERROR, "catalog.kicad_running", KICAD_RUNNING_TEXT), found
    return None, ()

def closed_check(running):
    return _kicad_state(running)[0]
```
Signature convention for the injected check (pcm_ops.py 264, 575, ...):
```python
running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
```
`None` from the process list means "cannot tell" and refuses (D-05). The lock-judgement decision table (RESEARCH section 4, rows 1-7) goes on top of this: only call `running()` when a `~*.kicad_pro.lck` exists (row 1 spawns nothing).

**Analog 2 (state record + folder check):** `kicad_lib_manager/collection.py` `FolderCheck` / `check_folder` (121-235), and the "never touch the disk on the GUI thread" helpers `spelling_key` / `same_spelling` (55-65), `folder_key` (34-37, resolves links; use for the write path). Header and docstring style (collection.py 1-17): module docstring ends "Qt-free."; imports `from .models import Issue, Severity`.

**Imports pattern** (derived from `kicad_process.py` 1-13, `table_generator.py` 1-11):
```python
"""KiCad project judgement for the library lists (Phase 18): state, global folder, lock, shadowing. Qt-free."""
import getpass, json, os, socket
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import kicad_files
from .kicad_process import kicad_running_strict   # only if used as a default
from .models import Issue, Severity
from .table_generator import capped_names          # allowed: table_generator imports no kicad_project
```
**Layering:** add `"kicad_project": {...}` to `ALLOWED` in `tests/test_layering.py` listing exactly the relative modules imported (likely `{"kicad_files", "kicad_process", "library_scanner", "models", "table_generator"}`) and add `kicad_lib_manager.kicad_project` to `_CODE`. No `PySide6` import. Note `table_generator` must not import `kicad_project` (it would cycle); the writer guard (below) should use `kicad_files`/`os` only or a tiny shared constant.

**Core shapes to copy** (full code in RESEARCH "Code Examples": `ProjectState`, `_clean`, `list_projects`, `check_write`, `read_lock`/`lock_files`, `global_nicknames`/`shadowed`). Issue codes and sentences come from UI-SPEC "Refusals" (`generate.no_destination`, `generate.destination_missing`, `generate.global_folder`, `generate.not_a_project`, `generate.several_projects`, `generate.project_open`, `generate.project_open_unknown`).

**Error handling:** reads return `None`/empty on `OSError`/`ValueError`, never raise; `os.path.samefile` wrapped in `try/except OSError` meaning "not the same".

---

### `kicad_lib_manager/table_generator.py` (mod; service, file-I/O)

**Analog:** itself. Keep `write_tables(...) -> list[Issue]` and `add_library_entries(...)` signatures (15 direct test calls); add `write_project_tables(...) -> WriteResult` that holds the loop, and make `write_tables` a thin wrapper returning `.issues` (RESEARCH Pattern 3).

**Existing loop to extend** (lines 331-405, abridged to the touch points):
```python
def write_tables(dest_folder, sym_libs, fp_libs, *, stock=None) -> list[Issue]:
    issues: list[Issue] = []
    try:
        dest_folder.mkdir(parents=True, exist_ok=True)      # line 337: must not create a "project"
    except OSError as e:
        return [Issue(Severity.ERROR, "fs.write_failed",
                      f"Could not create {dest_folder}: {e.strerror or e}")]
    backup_number = _next_backup_number(dest_folder)
    for tag, libs in (("sym_lib_table", sym_libs), ("fp_lib_table", fp_libs)):
        ...
        result = _merge_table(tag, existing, libs, stock=stock)
        ...
        backup = fsutil.backup_file(path, path.parent, number=backup_number)
        ...
        failure = fsutil.atomic_write_text(path, result.content, bom=bom)
        ...
        issues.append(Issue(Severity.SUCCESS, "table.written", ...))
        if result.removed:
            issues.append(Issue(
                Severity.INFO, "table.removed",
                f"Removed from {filename} (deselected): {', '.join(result.removed)}",
            ))
        issues.extend(result.issues)
```
Changes: collect `sym_written`/`f_written` counts (`len(generated)` in `_merge_table`, Pitfall 12); split the removed line into `table.removed_unticked` (INFO, from `result.removed`) and `table.removed_gone` (WARNING, aggregated from the per-entry `table.stale_managed` Issues at `_merge_table` 264-278). Keep `table.stale_managed` at merge level so `tests/test_table_merge.py` stays green, and switch `_run_migration_generate` to the new code in the same task (Pitfall 8). Use `capped_names(names, 5)` (line 26-31) for every name list:
```python
def capped_names(names: list[str], limit: int) -> str:
    shown = ", ".join(names[:limit])
    if len(names) > limit:
        shown += f" and {len(names) - limit} more"
    return shown
```
`MergeResult` (111-124) has `__slots__ = ("content", "preserved", "added", "removed", "issues", "moved")`; add `gone` there if needed.

**Writer guard (defence in depth):** refuse in `write_tables` and `add_library_entries` when `dest_folder / "kicad_common.json"` exists (a project folder never holds it). Mirror the existing early return in `add_library_entries` (line 543-545):
```python
if not dest_folder.is_dir():
    return [Issue(Severity.ERROR, "table.dest_missing",
                  f"Destination folder does not exist: {dest_folder}")]
```
New `table.dest_missing` text follows UI-SPEC ("The folder {folder} does not exist. Press Browse... and pick a KiCad project."); `tests/test_table_add_entries.py:161` pins the old `startswith`.

---

### `kicad_lib_manager/library_scanner.py` (mod: `kicad_global_folders`)

**Analog:** `find_kicad_config_dir` and `newest_version_dirs` in the same file (55-90). Do not change `find_kicad_config_dir`; add a sibling that returns every version folder.
```python
def newest_version_dirs(parent: Path) -> list[Path]:
    """Version-named subfolders of parent, newest first by numeric order."""
    ...

def find_kicad_config_dir(base: Path | None = None) -> Path | None:
    if base is None:
        base = userdirs.kicad_config_base()          # scratch-aware first
    if base is None:
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA")
            if not appdata:
                return None
            base = Path(appdata) / "kicad"
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Preferences" / "kicad"
        else:
            base = Path.home() / ".config" / "kicad"
    versions = newest_version_dirs(base)
    return versions[0] if versions else None
```
New function: same base computation (extract it so both share it), return `newest_version_dirs(base)` plus `KICAD_CONFIG_HOME` when set (RESEARCH Open Question 4; refusal test only). Test seam: `main_window.CHECKOUT_CONFIG_BASE` (main_window.py:102) is what window tests patch for a synthetic KiCad config; the main window must pass it as `base=`.

---

### `kicad_lib_manager/settings.py` (mod: history semantics)

**Analog:** itself, lines 162-179. Key `dest_history` and `_MAX_DEST_HISTORY = 10` unchanged.
```python
def load_dest_history() -> list[str]:
    s = get_settings()
    val = s.value("dest_history", [])
    if isinstance(val, str):
        return [val] if val else []
    return list(val) if val else []

def add_dest_to_history(path: str) -> list[str]:
    history = load_dest_history()
    if path in history:
        history.remove(path)
    history.insert(0, path)
    history = history[:_MAX_DEST_HISTORY]
    s = get_settings()
    s.setValue("dest_history", history)
    return history
```
Keep these string-in/string-out (the main window and `tests/test_main_window_root.py:264` use them). Filtering of non-projects belongs in the main window read path (off-thread for the existence check), not in `settings.py`, which must stay free of project logic. Decide the stored value (folder vs `.kicad_pro` path) per RESEARCH Open Question 1.

---

### `kicad_lib_manager/main_window.py` (mod; controller, event-driven; CRLF, Edit tool only)

**Analog:** itself. Excerpts to copy:

**Background check, newest answer wins** (1272-1306). The shape for line A (project line): cancel the previous task, start a new one, only the newest delivers.
```python
if self._dest_check is not None:
    self._dest_check.cancel()
# On failure the box keeps its entries
self._dest_check = run_in_background(
    work, self._on_dest_existence, lambda _text: None, name="destination-check"
)
...
def _on_dest_existence(self, found: dict):
    if self._closing:
        return
```
Replace the `kept = [str(self._root)]` fallback (line 1297) and the `if not items: items = [str(self._root)]` (line 1265) with "empty box" (D-06). Keep the `blockSignals(True)` ... `blockSignals(False)` pairs and the typed-text-survives rule (1302-1305). Import: `from .widgets.background import BackgroundTask, run_in_background` (line 62).

**Refusal path** (2712-2760): an early stop is an Issue logged at its own level and returned, never a dialog.
```python
dest = self._dest_path()
if dest is None:
    return self._generate_stop(Issue(Severity.WARNING, "generate.no_destination", _NO_DEST_TEXT))
if not dest.exists():
    return self._generate_stop(Issue(
        Severity.ERROR, "generate.destination_missing", f"Destination folder does not exist: {dest}",
    ))
...
def _generate_stop(self, issue: Issue) -> list[Issue]:
    self._log_issues([issue])
    return [issue]
```
Replace the two checks with ONE call to the shared `kicad_project.check_write(...)` returning `Issue | None`, in the UI-SPEC order (no folder, missing, global, not a project/several, nothing ticked, lock). Note "nothing ticked" sits before the lock check in UI-SPEC; keep `generate.nothing_selected` between them. After a successful write keep, in order: `_check_checkout("generate")`, `_sync_path_vars()`, `_set_dest_items(add_dest_to_history(...))` (lines 2746-2754). A refusal returns before `_sync_path_vars()` (no path-variable question after a refusal).

**Busy-control override (Pitfall 1)** (1397-1431): add the "no project in the box" term inside the existing loop, never elsewhere:
```python
for control in (self._rescan_btn, ..., self._act_generate, self._generate_btn, ...):
    waiting = catalog and any(control is gated for gated in catalog_gated)
    control.setEnabled(not scan and not waiting)
```
and re-run `_refresh_busy_controls` whenever the box changes. Busy tooltips (`_WAIT_FOR_CATALOG`, saved in `_saved_tips`) win over `Pick a KiCad project`.

**Tick read-back** (1796-1832, `_apply_existing_selection`): today it returns silently with no lists and only runs on the first scan. Reuse the `table_info(dest / name)` loop (`TableInfo.managed` = rel_path tails) and the `lib.selected` writes; add (a) the Atomic_ default for a list-less project via the existing `_select_atomic_libraries` (2237-2260, ticks only) plus `_select_linked_footprints` (1765-1794), (b) clearing ticks first, (c) the new info lines from UI-SPEC replacing `Pre-selected ...`, (d) the split warning (RESEARCH A5). Call it on every project change, not at startup only.

**Browse** (2797-2812): `_on_browse_dest` uses `QFileDialog.getExistingDirectory`; replace with `getOpenFileName` through a replaceable seam (see migration analog). Keep `_use_destination(folder: str)` name and signature (`tests/test_main_window_root.py:264`):
```python
def _use_destination(self, folder: str):
    self._set_dest_items(add_dest_to_history(folder))
    self._log_existing_tables(self._dest_path())
```
**Folder-switch rule** (1138-1165): delete the `follow = not dest_text or same_spelling(dest_text, self._root)` branch (D-06); a switch only re-reads ticks at scan end.

**Install Part tables step** (~1895-1985) and `_tables_outcome` (1992-2020): call the same shared check before `add_library_entries`; the refusal text goes in the Library tables row with its severity; append the singular shadowing sentence and raise to WARNING.

---

### `kicad_lib_manager/widgets/migration_dialog.py` (mod; component, request-response; CRLF)

**Analog:** `_pick_model_file` (164-172), the replaceable-dialog seam:
```python
def _pick_model_file(parent) -> str:
    """The default pick_model_file: a plain file dialog filtered to the model extensions (D-09, D-15).

    Tests replace this field with a fake so no test ever opens a real system dialog.
    """
    path, _selected_filter = QFileDialog.getOpenFileName(
        parent, "Add 3D model", str(Path.home()), "3D models (*.step *.stp *.wrl)"
    )
    return path
```
New `_pick_project_file(parent, start)` with title `Pick a KiCad project` and filter `KiCad projects (*.kicad_pro)`; replace the `pick_destination` field default (core at ~302) with a `pick_project` field; `DESTINATION_LABEL` becomes `"Library lists go to:"`; `NO_DESTINATION_NOTE`/`MISSING_DESTINATION_NOTE` become the per-state notes from UI-SPEC, produced from the same `ProjectState` the main window uses. `set_destination` (1808-1820) currently does `Path(text).is_dir()` on the GUI thread; take a resolved state instead. `destination_changed` signal stays the dialog-to-main-window seam. Mirror the resolved display text, not raw `currentText()` (Pitfall 11).

---

### `kicad_lib_manager/widgets/backup_dialog.py` (mod; component)

**Analog:** itself (`BackupDialog(default_folder: str = "", parent=None)`, editable folder box plus Browse). Add one muted `QLabel` (PlainText, `MUTED` from `widgets/theme.py`) under the folder row, shown only when the folder is KiCad's global settings folder (`library_scanner.kicad_global_folders` plus `samefile`). Copy: `This is KiCad's global settings folder. Restoring here undoes an earlier write by this app.` No refusal. Layering: widgets may import foundation modules.

---

### `kicad_lib_manager/widgets/help_dialog.py` (mod; static text; CRLF)

**Analog:** `HELP_PAGES["generating"]` (316-363): HTML strings in `<ol>`/`<h3>` style; section numbers are generated from h3 order (`page_sections`, `_H3_RE`), so a new first h3 `Project library lists` shifts numbers (no test pins `4.3.n`). Edit the existing step 2 (Destination), the empty-Destination bullet (~342), the Pin paragraph (~354), `library_folder` page (155-158), `importing` page (~564), `restoring` page (~904) with the Edit tool. Plain words; no `ki_`, `kicad_common`, `kicad-cli` (`tests/test_help_dialog.py`).

---

### `tests/test_kicad_project.py` (NEW)

**Analog:** `tests/test_layering.py` for module style (plain functions, `tmp_path`, no Qt) and the pcm_ops tests for injecting `running=lambda: [...]` / `lambda: None`. One case per lock decision row 1-7; for row 1 assert the injected `running` is never called. User/host injected as parameters (`check_write(..., user=, host=)`) so no test depends on the real machine. Junction/symlink cases `pytest.skip` with a stated reason when the OS refuses (skip budget 10). Never write a workstation path; use `tmp_path`.

### `tests/test_main_window_project.py` (NEW)

**Analog:** `make_window` fixtures in `tests/test_main_window.py` / `tests/test_main_window_root.py`. Patch `main_window.CHECKOUT_CONFIG_BASE` for a synthetic KiCad config. Replace the Browse seam, never open a real dialog. Stub the process list so no real `tasklist` runs.

### `tests/conftest.py` (mod)

**Analog:** `_isolated_user_state` (519-548): per-test home, `KICAD_CONFIG_HOME` set to `home / "kicad_config"`, QSettings redirected:
```python
(home / "kicad_config").mkdir()
monkeypatch.setenv("KICAD_CONFIG_HOME", str(home / "kicad_config"))
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(home / "qsettings"))
```
Add a helper (for example `make_project(folder, name="proj")`: writes `<name>.kicad_pro`, seeds `settings.add_dest_to_history(str(folder))`) and call it from the nine `make_window` fixtures (Pitfall 9) with the project folder equal to the old default so `repo / "sym-lib-table"` assertions keep working. Add an autouse stub for the lock reader/process list.

### `tests/test_layering.py` (mod)

Add `"kicad_project": {...}` to `ALLOWED` (14-48) and `kicad_lib_manager.kicad_project` to the `_CODE` import line (50-63). `test_imports_point_only_downward` is parametrised over `sorted(ALLOWED)`, so the new module is checked automatically.

## Shared Patterns

### Refusals are Issues, never dialogs
**Source:** `kicad_lib_manager/models.py` 18-22 (`Issue(severity, code, text)`), `kicad_lib_manager/main_window.py` `_generate_stop` (2757-2760)
**Apply to:** `kicad_project.check_write`, Generate, Install Part's tables step, the migration Generate.
```python
@dataclass(frozen=True)
class Issue:
    severity: Severity
    code: str
    text: str
```
Message severity is classified by substring in `_on_generate` / `_sync`: keep `Warning:`, `removed`, `Failed`, `Could not`, `not found` stable where UI-SPEC does not replace them.

### Process check injected, `None` refuses
**Source:** `kicad_lib_manager/kicad_process.py` 21-51 (`kicad_running_strict` returns `None` for an unreadable list), `catalog/pcm_ops.py` 74-87.
**Apply to:** the lock judgement (rows 2, 3, 5, 6, 7 only; row 1 spawns nothing).

### Off-GUI-thread folder checks
**Source:** `kicad_lib_manager/widgets/background.py` `run_in_background(fn, on_result, on_failed, *, name)` (147-153); usage `main_window.py` 1284.
**Apply to:** line A (project line), the recent-list existence check. GUI thread only for the call; the callback runs on the GUI thread; cancel the previous task so only the newest answer shows. Generate's own check and the lock read run inline.

### Atomic write and numbered backup
**Source:** `kicad_lib_manager/fsutil.py` (`atomic_write_text`, `backup_file`), used at `table_generator.py` 380-394. **Apply to:** nothing new; never write a table any other way.

### Name lists
**Source:** `kicad_lib_manager/table_generator.py` `capped_names` (26-31). **Apply to:** removed, shadowed, split and several-projects lists, limit 5.

### Keep-the-row merge
**Source:** `table_generator._merge_table`, `_is_managed`, `_MANAGED_MARKER` (line 14). **Apply to:** all table writes; rows without the marker (`${KIPRJMOD}`, KiCad's `PCM_` rows, user rows) stay byte for byte.

### Scratch-aware KiCad config
**Source:** `userdirs.kicad_config_base()` via `library_scanner.find_kicad_config_dir` (69-90). **Apply to:** the global-folder test; tests patch `main_window.CHECKOUT_CONFIG_BASE`.

### Layering and Qt-free foundation
**Source:** `tests/test_layering.py` `ALLOWED`/`_CODE`. **Apply to:** `kicad_project.py` (no Qt; `main_window` is never imported from lower modules).

## No Analog Found

| File / piece | Role | Data Flow | Reason |
|--------------|------|-----------|--------|
| Lock-file reader (`read_lock`, `lock_files`) in `kicad_project.py` | utility | file-I/O | No existing code reads KiCad lock files; use RESEARCH "The lock reader (shape)" (4 KiB cap, strict JSON, never write or delete the lock). |
| Project line (line A) and model line (line B) widgets | component | event-driven | No existing "state line" under the toolbar; build from `QLabel` (PlainText) + `ElidedLabel` (`widgets/import_result.py`) per UI-SPEC; muted/amber tokens from `widgets/theme.py`. |
| `.kicad_pro` folder listing and `samefile` global-folder test | utility | file-I/O | New logic; `collection.folder_key` is the nearest identity helper but follows links lexically-only; use `os.path.samefile` in the write path (Pitfall 3). |

## Metadata

**Analog search scope:** `kicad_lib_manager/` (foundation modules, `catalog/`, `widgets/`), `tests/conftest.py`, `tests/test_layering.py`
**Files scanned:** about 12 read or excerpted, plus targeted greps for `kicad_running_strict` and `run_in_background`
**Tracked-source check:** `git ls-files` confirmed `kicad_lib_manager/catalog/kicad_pcm.py` and `kicad_lib_manager/widgets/background.py`; every other named analog is an ordinary package module, no `.gsd/capabilities` mirrors involved.
**Pattern extraction date:** 2026-12-01
