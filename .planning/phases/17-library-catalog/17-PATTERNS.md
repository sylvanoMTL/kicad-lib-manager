# Phase 17: Library Catalog - Pattern Map

**Mapped:** 2026-11-27
**Files analyzed:** 26 new/modified (plus tests)
**Analogs found:** 25 / 26 (paths are repo-relative; every analog is git-tracked)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `kicad_lib_manager/procs.py` (add `StreamedProcess`, `start_process`) | utility | streaming | `kicad_lib_manager/procs.py` `run_process` | exact (same file) |
| `kicad_lib_manager/catalog/__init__.py` | config | none | `kicad_lib_manager/importer/__init__.py` (docstring only) | exact |
| `kicad_lib_manager/catalog/urls.py` | utility | transform | `kicad_lib_manager/gitops.py` `_TAG_NAME_RE`/`_BRANCH_NAME_RE` validators | role-match |
| `kicad_lib_manager/catalog/gitnet.py` | service | request-response + streaming | `kicad_lib_manager/gitops.py` (`GitContext`, `_env`, allow-list) | role-match |
| `kicad_lib_manager/catalog/githubapi.py` | service | request-response | `gitops.py` Issue-returning style; no urllib analog | partial |
| `kicad_lib_manager/catalog/manifest.py` | service | CRUD (JSON file) | `kicad_lib_manager/scan_cache.py` + `library_scanner._read_config` | role-match |
| `kicad_lib_manager/catalog/curated.py` | config | static data | `kicad_lib_manager/manufacturers.py` (canonical table) | role-match |
| `kicad_lib_manager/catalog/validate.py` | service | file-I/O, transform | `kicad_lib_manager/library_scanner.py` (`_check_model_files`, `_walk_matches`) | role-match |
| `kicad_lib_manager/catalog/ops.py` | service | batch / plan-preview-apply | `kicad_lib_manager/library_scanner.py` `rescan_library`, `gitops.py` | role-match |
| `kicad_lib_manager/catalog/status.py` | service | transform + background | `kicad_lib_manager/widgets/background.py` (check pattern) | role-match |
| `kicad_lib_manager/widgets/catalog_dialog.py` | component | event-driven | `kicad_lib_manager/widgets/help_dialog.py` + `import_dialog.py` (`TaskWorker`, close-waits) | role-match |
| `kicad_lib_manager/library_scanner.py` (model_vars, kicad-embed, `.staging` prune, `scan_source`, `remove_source`, `extra_vars`) | service | transform | same file: `rescan_library`, `_desired_path_vars`, `sync_kicad_path_vars` | exact |
| `kicad_lib_manager/scan_cache.py` (`.staging` prune, `catalog.json` fingerprint) | service | file-I/O | same file `_walk` | exact |
| `kicad_lib_manager/table_generator.py` (`library_description` via `source_of`) | service | transform | `collection.source_of` | exact |
| `kicad_lib_manager/main_window.py` (menu, busy refusal, startup check, post-Add) | controller | event-driven | same file: `_act_import`, `_switch_refusal`, `_guide_window`, `run_in_background` uses | exact |
| `kicad_lib_manager/widgets/migration_dialog.py` (stop timers in `done()`; folded todo) | component | event-driven | `widgets/import_dialog.py` `done`/`_reap` | role-match |
| `kicad_lib_manager/importer/verify.py` (generalise Würth prefix) | service | transform | same file | exact |
| `scripts/catalog/wurth_to_catalog.py` | script | batch (dry-run/apply) | `scripts/split/cutover_collection.py` | exact |
| `tests/test_procs.py`, `tests/test_gitops.py`, `tests/test_layering.py` (register `catalog.*`) | test | n/a | same files | exact |
| `tests/test_catalog_layering.py` | test | n/a | `tests/test_importer_layering.py` | exact |
| `tests/test_catalog_gitnet.py` (slow, `file://`) | test | n/a | `tests/gitfixtures.py` + `tests/test_gitops.py` | role-match |
| `tests/test_catalog_*.py` (manifest, urls, validate, ops, status) | test | n/a | `tests/collectionfixtures.py` `make_collection` | role-match |
| `tests/test_catalog_dialog.py` | test | n/a | `tests/test_help_dialog.py`, `tests/test_import_dialog.py` | role-match |
| `tests/catalogfixtures.py` | test util | n/a | `tests/gitfixtures.py` | role-match |
| `tests/test_wurth_to_catalog.py` | test | n/a | `tests/test_cutover_collection.py` | exact |
| User Guide page, `CLAUDE.md` entries | docs | n/a | `widgets/help_dialog.py` page registry | role-match |

## Pattern Assignments

### `kicad_lib_manager/procs.py` (utility, streaming) - add `StreamedProcess`

**Analog:** `kicad_lib_manager/procs.py` lines 1-25 (whole file). Only this file may hold `Popen`/taskkill; `tests/test_procs.py::test_only_procs_starts_processes` (lines 95-125) and `tests/test_gitops.py:238` (`importers == {"gitops.py","kicad_process.py","importer/kicad_cli.py","procs.py"}`) pin that.

```python
import subprocess
from collections.abc import Callable, Sequence

def run_process(argv: Sequence[str], *, runner: Callable | None = None, **kwargs):
    kwargs.setdefault("capture_output", True)
    if "input" not in kwargs and "stdin" not in kwargs:
        kwargs["stdin"] = subprocess.DEVNULL
    kwargs["creationflags"] = kwargs.get("creationflags", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    run = runner if runner is not None else subprocess.run
    return run(list(argv), **kwargs)   # `runner` is the test seam; look up subprocess.* per call
```
Copy: argv always a list, `CREATE_NO_WINDOW` OR-ed into creationflags (plus `CREATE_NEW_PROCESS_GROUP`), `starter=` test seam mirrors `runner=`, taskkill goes through `run_process`. Update `tests/test_layering.py` ALLOWED only if `procs` imports change (it must stay `set()`).

### `kicad_lib_manager/catalog/gitnet.py` (service)

**Analog:** `kicad_lib_manager/gitops.py` lines 1-40 and `_env` (93-111).

Imports to copy (gitnet imports only `models` and `procs`, never `subprocess`, never `gitops`):
```python
from .models import Issue, Severity
from .procs import run_process
```
(inside `catalog/` use `from ..models import Issue, Severity` and `from ..procs import ...`.)

Env pattern to copy and invert (strip every `GIT_*`, then set fixed vars):
```python
env = {k: v for k, v in source.items() if not k.upper().startswith("GIT_")}
env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_EDITOR": "true", "LC_ALL": "C"})
```
Differences (RESEARCH "The git command lines"): add `GIT_CONFIG_GLOBAL=<devnull>`, `GCM_INTERACTIVE=Never`, `GIT_LFS_SKIP_SMUDGE=1`, and `GIT_DIR`/`GIT_WORK_TREE` for any in-clone call (C10). Do NOT widen `gitops.ALLOWED_SUBCOMMANDS` (pinned by `tests/test_gitops.py` lines 35-39, 75-77). Own constant `NET_SUBCOMMANDS`; decisions on exit codes and plumbing output, never stderr text. Return `Issue(Severity.ERROR, "git.unreachable", ...)` instead of raising, per gitops.

### `catalog/urls.py`, `catalog/manifest.py` validators (utility)

**Analog:** `gitops.py` lines 36-39:
```python
_TAG_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_BRANCH_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
```
Use `re.fullmatch` on module-private compiled constants (`_ID_RE`, `_BRANCH_RE`, `_VAR_RE`); values passed to git come only from these validators.

### `catalog/manifest.py` (service, JSON CRUD)

**Analog:** `library_scanner._read_config` (returns `Issue` on bad file) and `fsutil.atomic_write_text`/`read_source`. Pattern: `load()` returns `Manifest | Issue`, missing file = empty manifest, bad JSON = Issue, never raises; `save()` writes atomically via `fsutil` (UTF-8, LF). Path variables use `str(root).replace("\\", "/")` as in `_desired_path_vars` (below). Dataclasses `@dataclass(frozen=True)` for entries; `field(default_factory=...)` for mutables (CONVENTIONS).

### `catalog/curated.py` (config, static data)

**Analog:** `kicad_lib_manager/manufacturers.py` (canonical table as a Python module, frozen-safe, imports `models` only). Register in `tests/test_layering.py` ALLOWED.

### `catalog/validate.py` (service, file-I/O)

**Analog:** `library_scanner._check_model_files` (the rule to extend; non-Custom paths starting `${` are currently skipped, line ~659) and `collection.source_of`:
```python
# collection.py:22 and 81-88
THIRD_PARTY_DIR = "ThirdParty"
def source_of(rel_path: str) -> str:
    ...
    if parts and parts[0] == THIRD_PARTY_DIR and len(parts) > 1 and parts[1]:
        return parts[1]
```
Imports allowed: `models`, `kicad_files`, `collection` (register in ALLOWED).

### `catalog/ops.py` (service, plan -> preview -> apply)

**Analog:** `library_scanner.rescan_library` (lines 873+): copy the "return an `Issue` instead of raising", `copy.deepcopy(previous)` and `previous is never mutated` conventions; and `sync_kicad_path_vars` docstring shape: functions that write return `list[Issue]`, writes only after a confirm callback answers, a `running()` callable injected for KiCad-open checks (`kicad_process.kicad_running`, D-14).

### `kicad_lib_manager/library_scanner.py` (extend)

**Analog (path vars)** lines 217-262:
```python
def _desired_path_vars(repo_root: Path) -> dict[str, str]:
    repo_str = str(repo_root).replace("\\", "/")
    return {"KICAD_LIB_GITHUB": repo_str,
            "CUSTOM_3DMODEL_DIR": f"{repo_str}/{OWN_DIR}/{MODELS_DIR}"}

def would_change_path_vars(repo_root: Path, *, config_base: Path | None = None) -> bool:
    ...
    return bool(_plan_changes(old_vars, _desired_path_vars(repo_root))[0])

def sync_kicad_path_vars(repo_root, *, config_base=None, backup_root=None, running=None, confirm=None) -> list[Issue]:
```
Add keyword `extra_vars: Mapping[str, str] | None = None`, merge into `desired` before `_plan_changes`; keyword-only, default None keeps existing callers/tests unchanged.

**Analog (scan_source/remove_source)** `rescan_library` lines 873-935: signature `(repo_root, previous, ..., kicad_fp_dir=None) -> X | Issue`, `merged = copy.deepcopy(previous)`, `_full_needed(msg)` Issue with code `rescan.full_needed` when only a full scan is right.

### `kicad_lib_manager/scan_cache.py` and `_walk_matches`

**Analog:** `scan_cache._walk(start, rel_dir, *, skip_top)` (line 64): iterative stack walk with `os.scandir`, `complete` flag on `OSError`. Add the `ThirdParty/.staging` prune in this and in `library_scanner._walk_matches` identically (RESEARCH C5).

### `kicad_lib_manager/widgets/catalog_dialog.py` (component, event-driven)

**Analog 1 (non-modal, parentless window):** `main_window.py` lines 2420-2450:
```python
def _guide_window(self) -> HelpDialog:
    if self._guide is None:
        self._guide = HelpDialog()  # no parent: a parent would let a window-modal dialog block it
        centre_window(self._guide, self)
    return self._guide
```
Same for `show()`, `raise_()`, `activateWindow()`; theme constants from `widgets/theme.py` (`SP_MD`, `AMBER`, `ACCENT`, ...), never raw colours (UI-01). Imports pattern from `help_dialog.py` lines 1-27 (`from PySide6.QtWidgets import (...)`, `from .theme import ...`).

**Analog 2 (worker, close-waits):** `widgets/import_dialog.py`:
```python
class TaskWorker(QThread):                       # line 343
    progress = Signal(str, int, int); result = Signal(object); failed = Signal(str)
    def run(self):
        try:
            self.value = self._fn(self.progress.emit)
            self.result.emit(self.value)
        except Exception as e:  # thread boundary only
            self.failed.emit(f"{type(e).__name__}: {e}")

def _spawn(self, fn, tag=None):                  # line 1590
    worker = TaskWorker(fn, parent=self, tag=tag)
    self._workers.append(worker)
    worker.finished.connect(lambda w=worker: self._reap(w))
    return worker
# _reap: worker.wait(2000) bounded; never deleteLater a finished worker (access violation observed)
```
Close rule (lines 3662-3694): `done()` returns without closing while a job runs, enters a Finishing state and closes by itself later; `closeEvent` calls `done(Rejected)` and `event.ignore()` when busy. Catalog: ask to cancel the running job, set the cancel `threading.Event`, then close once the worker finished; stop every `QTimer` in `done()` before `super().done(r)` (D-16 and folded todo). Reuse `TaskWorker` by import (do not copy it).

### `kicad_lib_manager/widgets/migration_dialog.py` (folded todo)

**Analog:** `import_dialog.py` `done()` (3662): stop `_draft_timer` and `_rebuild_timer` first, then run the existing close-waits path so a pending draft save still runs as a worker. Test: close with a pending timer, assert no worker starts.

### `kicad_lib_manager/main_window.py` (controller)

**Menu analog** lines 435-440:
```python
self._act_import = QAction("&Import Part...", self)
self._act_import.setShortcut(QKeySequence("Ctrl+I"))
self._act_import.setToolTip("Import a vendor package (.zip or folder) into Custom/")
self._act_import.setStatusTip("Import a vendor package (.zip or folder) into Custom/")
self._act_import.triggered.connect(lambda: self._open_import())
file_menu.addAction(self._act_import)
```
New `_act_catalog` with `Ctrl+Shift+L`, placed beside it; add it to the enable/disable group near line 1153 only if it must grey out.

**Busy refusal analog** lines 847-860: add one branch `if self._catalog_busy(): return _BUSY_CATALOG` (new module constant beside `_BUSY_IMPORT`, `_BUSY_MIGRATION`); the window being open does NOT refuse, only a running job does (D-16).

**Startup background check analog** line 886 / 1064 / 592: `task = run_in_background(work, on_result, on_failed, name="recent-folder-check")` from `widgets/background.py`. Use a daemon thread (module docstring: never a QThread for a check that can block). Keep `self._catalog_check: BackgroundTask | None` and `.cancel()` it in the close path like `_dest_check`.

### `kicad_lib_manager/table_generator.py`

**Analog:** line 58 `source = rel_path.split("/", 1)[0]` becomes `collection.source_of(rel_path)`; add `collection` to the `table_generator` entry in `tests/test_layering.py` ALLOWED (line 19: currently `{"fsutil","kicad_files","models","sexpr"}`), or pass the source in (RESEARCH C4).

### `scripts/catalog/wurth_to_catalog.py` (script, dry-run/apply)

**Analog:** `scripts/split/cutover_collection.py` (lines 13-36, 395-436):
```python
parser.add_argument("--repo", required=True, ...)
parser.add_argument("--apply", action="store_true", help="... without it the plan is only printed")
parser.add_argument("--pre-split-tag", metavar="NAME", ...)   # rename: --rollback-tag
if args.apply and not args.pre_split_tag:
    print("cutover: --apply needs ..."); return 2
found = plan(repo, tag)
if found.problems:
    for p in found.problems: print(f"cutover: refused: {p}")
    print("cutover: nothing was written"); return 1
_report(found, args.apply)
if not args.apply:
    print("cutover: dry run only, nothing was written; run again with --apply ..."); return 0
return apply(repo, found, message)
```
Copy: module docstring with usage and exit codes (0 done/dry run, 1 refused, 2 unusable input), `plan()` returning a dataclass with `problems`, `_remove_tree` with `_force_remove` (read-only `.git` files on Windows), `_post_checks`, `_print_way_back`. This script is stdlib-only and may use `subprocess` (scripts are outside `kicad_lib_manager/`, so the pinned-importer test does not scan it). It must move `.git/modules/WurthElektronik/...` to a `--backup-dir` argument (D-27), print the stale KiCad 9.0 `WE_3DMODEL_DIR` line (D-30), and reuse `scripts/split/uri_diff.py` for pass check (1).

## Test Patterns

### `tests/test_catalog_layering.py`
**Analog:** `tests/test_importer_layering.py` (docstring rules, `ALLOWED` dict keyed by dotted module, `ast` reading, synthetic-tree `test_guard_*` proofs in `tmp_path`). Rules: every `catalog.*` module registered; `catalog.gitnet` imports only `{models, procs}`; no module in `gitops`, `importer.*`, `install`/commit path imports `catalog.gitnet`; no `import subprocess` in `catalog/*`; `catalog/__init__.py` docstring only.

### Register in `tests/test_layering.py`
```python
ALLOWED = {
    "models": set(), "fsutil": {"models"}, "procs": set(),
    "gitops": {"models", "procs"},   # catalog.gitnet analog: {"models", "procs"}
    ...
}
```
Add `catalog.*` keys there or in the new layering test (pick one; the foundation test also asserts no-Qt for foundation modules: `test_foundation_modules_load_no_qt`, line 60).

### Process-start guards
`tests/test_procs.py:95-125` (`_starter_references`, `test_only_procs_starts_processes`) needs no change if gitnet stays subprocess-free; add a procs test for `StreamedProcess` using the `starter=` seam, and a pinned-argv quick test for gitnet modeled on `tests/collectionfixtures.py` `recording_git` (lines 23-37: runner that appends argv and returns `subprocess.CompletedProcess(argv, code, stdout=bytes, stderr=b"")`). Real-git `file://` tests use `tests/gitfixtures.py` (`_build`, `remove_tree`, `commit_file`, `advance_remote_main`) and MUST carry `@pytest.mark.slow`; they add `protocol.file.allow=always` through `NetGit(allow_file=True)`.

### Dialog tests
`tests/test_help_dialog.py` (non-modal window, parentless), `tests/test_import_dialog.py` (worker close-waits, "Finishing"); fake the net with `NetGit.starter` so no process starts. Collections for scans: `tests/collectionfixtures.py::make_collection`.

## Shared Patterns

### Issue returns, no raising
**Source:** `kicad_lib_manager/gitops.py`, `library_scanner._read_config`, `rescan_library`. Services return `X | Issue` or `list[Issue]` (`Issue(Severity.ERROR, "code.dotted", "plain text")`); `except Exception` only at the thread boundary (`TaskWorker.run`). Keep message phrases plain-language (no raw field names; memory: plain-language UI).

### Qt-free services, downward imports
**Source:** `tests/test_layering.py` lines 14-30: `models` <- `fsutil` <- `kicad_files`/`collection` <- scanner/generator; widgets import services, never the reverse; `main_window` imports nothing back.

### Background work
**Source:** `widgets/background.py` (daemon thread + module queue + dispatcher) for the startup `ls-remote` check; `TaskWorker` + `_spawn`/`_reap` for user-triggered jobs. Never `deleteLater` a finished worker; bound `wait(2000)`.

### Atomic file writes
**Source:** `kicad_lib_manager/fsutil.py` `atomic_write_text`, `read_source`, `backup_file` for `catalog.json` and `.gitignore`.

### Paths
`str(root).replace("\\", "/")` for path-variable values; `Path.as_posix()` for table URIs; `pathlib.Path` everywhere.

### Tests
Per-test isolation of git config, ini and KiCad config is in `tests/conftest.py`; a test creating a real repo needs `@pytest.mark.slow` or it fails; skip budget is 10 on a quick run, so avoid new skips.

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `kicad_lib_manager/catalog/githubapi.py` | service | No HTTP client exists in the app; `urllib.request` is new. Follow RESEARCH signatures (`repo_info(owner, repo, *, opener=None, timeout=10.0) -> RepoInfo | Issue`), with `opener=` as the test seam like `runner=` in procs. Offline or 403 returns an `api.unknown` Issue and never blocks Add. |
| `procs.StreamedProcess` reader thread and taskkill cancel | utility | Nothing streams a child process today; use RESEARCH Pattern 1 (verified experiment) with the `run_process`-style seam. |

## Metadata

**Analog search scope:** `kicad_lib_manager/` (procs, gitops, library_scanner, scan_cache, table_generator, collection, main_window, widgets/background, help_dialog, import_dialog), `scripts/split/`, `tests/`.
**Files scanned:** about 20 read or grepped; RESEARCH.md read to line 409 (module signatures and git argv), CONTEXT.md in full.
**Pattern extraction date:** 2026-11-27


---

## Addendum 2026-11-30: KiCad-list libraries the KiCad way (D-38 to D-49)

**Mapped:** 2026-11-30
**Scope:** new modules `catalog/kicad_pcm.py`, `pcm_zip.py`, `pcm_download.py`, `pcm_ops.py`; changes to existing catalog, scanner, window, userdirs, fsutil, importer and test files. Paths are repo-relative and every analog named here is git-tracked source. Line numbers are of the tree at mapping time and will drift; grep the symbol.
**Rule for the planner:** the sections above stay valid for Würth and Add by URL. Nothing here changes `ops.py`'s git path except the `check_repository` branch and the legacy-entry state.

### File Classification (D-38 to D-49)

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `kicad_lib_manager/catalog/kicad_pcm.py` (new) | service (Qt-free) | file-I/O + transform (JSON) | `library_scanner.py` `current_path_vars` / `_read_config` / `sync_kicad_path_vars` + `fsutil.py` writers | role-match |
| `kicad_lib_manager/catalog/pcm_zip.py` (new) | service | file-I/O (zip check + extract) | `kicad_lib_manager/importer/package.py` `_hostile_reason`, `_ratio_exceeded`, `_prescan` | exact (reuses it) |
| `kicad_lib_manager/catalog/pcm_download.py` (new) | service (network) | streaming | `catalog/addons.py` `_get`, `_default_opener`, `_SameHostRedirect`; `ops.stage_add` for cancel/progress | role-match |
| `kicad_lib_manager/catalog/pcm_ops.py` (new) | service | batch, plan -> stage -> apply | `catalog/ops.py` (`plan_add`, `stage_add`, `register_add`, `discard_staging`, `clean_staging`, `_move`, `plan_remove`, `apply_remove`) | exact |
| `kicad_lib_manager/catalog/addons.py` (mod) | service (network) | transform | same file: `Listing`, `_listing`, `parse_packages` | exact |
| `kicad_lib_manager/catalog/status.py` (mod) | service | transform | same file: `State`, `Row`, `row_statuses` | exact |
| `kicad_lib_manager/catalog/ops.py` (mod: `check_repository` only) | service | request-response | same file `check_repository` (line ~297) | exact |
| `kicad_lib_manager/catalog/curated.py` (mod: delete SparkFun) | config | static data | same file | exact |
| `kicad_lib_manager/library_scanner.py` (mod: `scan_addons`; `_prune_backups` moves out) | service | transform | same file `_symbol_libs_from`, `_footprint_libs_from`, `_check_model_files`, `scan_source` | exact |
| `kicad_lib_manager/fsutil.py` (mod: `prune_backups`) | utility | file-I/O | `library_scanner._prune_backups` (line ~99) | exact (move) |
| `kicad_lib_manager/userdirs.py` (mod: `documents_base`) | utility | config | same file `kicad_config_base`, `backup_base` | exact |
| `kicad_lib_manager/importer/package.py` (mod: make two helpers public) | service | transform | same file | exact |
| `kicad_lib_manager/widgets/library_table.py` (mod: add-ons group) | component | event-driven | same file `populate`, `_make_problem_row` (inert, non-checkable rows) | exact |
| `kicad_lib_manager/widgets/catalog_dialog.py`, `catalog_pages.py` (mod) | component | event-driven | same files: `CatalogServices`, `_Flow`, `CatalogOutcome`, `AddPreviewPage`, `UpdatePreviewPage`, `RemovePage`, `LicencePage` | exact |
| `kicad_lib_manager/main_window.py` (mod) | controller | event-driven | same file `CatalogRescanWorker` (line ~419), `_begin_catalog_followup` (~2904) | exact |
| `tests/test_catalog_layering.py` (mod) | test | n/a | same file `ALLOWED`, `NETWORK_MODULES` | exact |
| `tests/conftest.py`, `tests/customfixtures.py` (mod) | test util | n/a | `_no_addon_list_network`, `_isolated_user_state`, `_scratch_switch_reset`; `_KICAD_CONFIG_FILES` | exact |
| `tests/catalogfixtures.py` (mod: `SAMPLE_CURATED`, `make_pcm_zip`, `make_kicad_list`, `make_kicad_config`) | test util | n/a | same file `make_upstream`, `fake_net` | role-match |
| `tests/test_catalog_kicad_pcm.py`, `test_catalog_pcm_zip.py`, `test_catalog_pcm_download.py`, `test_catalog_pcm_ops.py` (new) | test | n/a | `tests/test_catalog_ops.py`, `tests/test_catalog_addons.py` | role-match |
| 18 `tests/test_catalog_*.py` / `test_main_window_catalog.py` modules that name SparkFun (migrate) | test | n/a | `tests/catalogfixtures.py` (new `SAMPLE_CURATED`) | mechanical |

### Pattern Assignments

#### `catalog/kicad_pcm.py` (service, file-I/O + transform)

**Analog 1:** `library_scanner.find_kicad_config_dir` (line 65) for the scratch rule; `current_path_vars` (line 244) for the read-only reader shape.

```python
def find_kicad_config_dir(base: Path | None = None) -> Path | None:
    if base is None:
        base = userdirs.kicad_config_base()      # scratch aware: an empty scratch kicad/ means "not found"
    ...
    versions = newest_version_dirs(base)
    return versions[0] if versions else None
```
Copy: `locate(*, config_base=None, documents=None, environ=None) -> KicadSetup | Issue` takes the same `config_base` keyword so tests pass a tmp folder; return an `Issue` (never raise) when settings are not found; the Documents lookup goes through `userdirs.documents_base()` first, then the OS (see userdirs below).

**Analog 2 (read and write the JSON file):** `fsutil.read_source`, `encode_source`, `atomic_write_text`, `backup_file`, `normalize_eol` (lines 67, 80, 154, 174, 251):
```python
src = fsutil.read_source(path)                       # SourceText | Issue; keeps .bom and .eol
if isinstance(src, Issue): return src
...
text = fsutil.normalize_eol(json.dumps(data, indent=4, ensure_ascii=False, sort_keys=True) + "\n", src.eol)
bak = fsutil.backup_file(path, backup_root / "installed_packages" / config_version)   # Path | Issue
if isinstance(bak, Issue): return bak
issue = fsutil.atomic_write_text(path, text, bom=src.bom)   # Issue | None
```
Copy the order used by `sync_kicad_path_vars` (read -> plan in memory -> backup -> atomic write -> re-parse check). `sync_kicad_path_vars` also keeps `_KICAD_COMMON_BACKUPS_KEPT = 10`; use `fsutil.prune_backups(dir, "installed_packages.json", keep)` after a good write (warnings only).

**Conventions:** every function returns a value or an `Issue`; messages as `Issue(Severity, "catalog.<code>", text)` with plain-language text (no "PCM" not followed by `_`, no "staging", "clone", "manifest" in UI text; say "Plugin and Content Manager"). Missing `installed_packages.json` = empty list; no `packages` list or an entry without `package.identifier`/`current_version` = refuse (D-43). Constants `PACKAGE_KEYS`, `VERSION_KEYS`, `STATUS_ORDER` are in the research "Code shapes". Round trip is pinned byte for byte: `indent=4, ensure_ascii=False, sort_keys=True`, source EOL, one trailing newline.

**Imports allowed (layering):** `models, fsutil, userdirs, library_scanner`.

#### `catalog/pcm_zip.py` (service, file-I/O)

**Analog:** `importer/package.py` lines 17-30 (caps), 152-179 (the two helpers to make public).
```python
def _hostile_reason(name: str, info: zipfile.ZipInfo) -> str | None:   # rename to hostile_reason
    n = name.replace("\\", "/")
    if not n: return "an empty name"
    if n.startswith("/"): return "an absolute or UNC path"
    ...
    if mode and stat.S_ISLNK(mode): return "a symbolic link"
def _ratio_exceeded(file_size: int, compress_size: int) -> bool:        # rename to ratio_exceeded
    return file_size > RATIO_MIN_SIZE and file_size > MAX_RATIO * max(compress_size, 1)
```
Copy: rename both to public names in the same commit and update `importer/package.py` callers (grep `_hostile_reason`, `_ratio_exceeded` in `kicad_lib_manager/` and `tests/`; a test may import the private name). Do not copy the vendor caps (`MAX_MEMBERS = 1000`, `MAX_TOTAL_BYTES = 250 MB`): `pcm_zip` has its own limits (research section 8: 20,000 members, per file 400 MB, total at most `min(1.1 * install_size + 1 MB, 1.5 GB)`). Add: case-insensitive duplicates, encrypted members (`info.flag_bits & 0x1`), top folders outside `symbols|footprints|3dmodels|resources|metadata.json` (D-48: `plugins|colors|templates|scripts` refuse the whole package; other folders ignored with a warning), longest target path above 259 chars. Extract with plain `Path` operations into `<3rdparty>/.lib-manager-staging/<id_>.<hex>/`.

**Imports allowed:** `models, fsutil, importer.package`.

#### `catalog/pcm_download.py` (service, streaming, NETWORK module)

**Analog:** `catalog/addons.py` `_get` / `_default_opener` / `_SameHostRedirect` (lines 223-285): `opener(request, timeout, limit)` seam, https only, `User-Agent: kicad-lib-manager`, redirect handler class, plain-language `Issue` texts (`_unreadable`, `SLOW_TEXT`, `ODD_TEXT`).
Copy: the injectable `opener=` parameter (tests hand an object with `status`, `headers`, `read(n)`, `geturl()`); module-level `_default_opener` so `conftest` can monkeypatch it; no `subprocess`. Differences stated in research section 9: stream 256 KB chunks into `<app downloads>/<id_>.<hex>.part`, hash as it goes, `cancel` is a `threading.Event` checked per chunk, progress at most one update per whole per cent, 30 s per read, DNS-name hosts only, at most 5 redirects, delete the part file on any failure.
**Cancel and progress shape** to copy from `ops.stage_add` (line 555) and `ops._Stop` (line 521): a `progress(text, done, total)` callable and a cancel object polled by the worker; failures are `Issue` returns.
**Layering:** register in `ALLOWED` as `{"models", "fsutil"}` and add `"catalog.pcm_download"` to `NETWORK_MODULES` (line 82 of `tests/test_catalog_layering.py`).

#### `catalog/pcm_ops.py` (service, batch plan -> stage -> apply)

**Analog:** `catalog/ops.py`. Same split and same signatures style:
```python
@dataclass(frozen=True)
class AddPlan: ...                 # source, name, folder, size_mb, needs_mb, margin_mb, free_mb, refusals, kicad_open ...
@dataclass(frozen=True)
class Staged: ...                  # a checked download waiting for register_add (or discard_staging)
def plan_add(...)  -> AddPlan
def stage_add(...) -> Staged | Issue       # download + check, cancellable
def register_add(...) -> list[Issue]       # the commit step; Issues, never exceptions
def discard_staging(staged) -> Issue | None
def clean_staging(root, *, older_than_s=3600.0, now=time.time) -> list[Issue]
def _move(source, target) -> Issue | None  # retries PermissionError (_try_move, line 674)
def plan_remove(root, target_id, mf, *, scan=None, running=kicad_process.kicad_running) -> RemovePlan
def apply_remove(root, plan, ...) -> list[Issue]
```
Copy:
- Frozen dataclasses for `InstallPlan`, `Staged`, `UpdatePlan`, `RemovePlan` (KiCad variants), all values immutable, `refusals: tuple[Issue, ...]`, `kicad_open: tuple[str, ...]` (here a refusal, D-43, not a warning: `AddPlan.kicad_open` is the git path's warning).
- `running: Callable[[], list[str]] = kicad_process.kicad_running` as a parameter; call it in the plan **and again at the start of apply** (D-43 re-check).
- Free-space check: reuse `_free_mb`, `_margin_mb`, `_no_space` style (`SPACE_FLOOR_MB = 500`), with `free_space: Callable = shutil.disk_usage` injected.
- Apply order (research section 8): re-check -> re-read the record -> backup -> rename old aside, rename new in (retry `_move`) -> `atomic_write_text` the record -> delete set-aside copies; on a failed record write, undo in reverse. The record is written last (KiCad adopts a folder with no record as version "0.0").
- Remove deletes only `<3rdparty>/<kind>/<id_>` through `fsutil.remove_tree(folder, inside=<3rdparty>/<kind>)` (it refuses links and anything not strictly inside), after setting aside so a failure restores. Mirror `apply_remove`'s guard that only a direct child is removed (`folder.parent != third or folder.name.startswith(".")`).
- Never import `subprocess`; the existing layering rule covers it.
**Imports allowed:** `models, fsutil, kicad_process, catalog.kicad_pcm, catalog.pcm_zip, catalog.pcm_download, catalog.addons, catalog.licences`.

#### `catalog/addons.py` (mod): extend `Listing`

**Analog:** the frozen dataclass at lines 65-76 and `_listing` (line 178):
```python
@dataclass(frozen=True)
class Listing:
    identifier: str; name: str; description: str; licence: str | None
    url: str; page: str; install_mb: int | None; addable: bool; reason: str
```
Add `package_json: str`, `versions: tuple[AddonVersion, ...]`, `repo_keys: tuple[str, ...]`. Hashability: no dict fields, store the package as JSON text (pitfall 9). `AddonVersion` is a new frozen dataclass parsed defensively in `_listing` the way existing fields are (`_text_field`, `_clean`). `addable` / `reason` are recomputed from versions (no version, needs newer KiCad, no download address, not https, no SHA-256, not for this system, KiCad settings not found). Reword the module docstring and the `FakeNet` assertion in `tests/test_catalog_addons.py` that forbids a package-zip request (old contract). Keep `_default_opener` module-level (conftest patches it).

#### `catalog/status.py` (mod): states, rows

**Analog:** `State` (line 29), `Row` (line 57), `row_statuses` (line 122).
Add `INSTALLED_IN_KICAD` and `SECOND_COPY` to `State`; add `kicad: KicadView | None` to `Row` and `row_statuses`. Keep the module's rule that it never imports `catalog.addons` (the listing is read by attribute: `listing: object = None`). A listing row stands on its own, keyed by identifier (stop merging via `listing_of(entry)`, pitfall 10). The dialog's `_status_cell` (catalog_dialog.py ~line 345) gets a branch per new state, with `theme.MUTED`/`theme.AMBER` tokens as now. Texts are module constants like `NOT_IN_CATALOG_TEXT`.

#### `catalog/ops.py` (mod: `check_repository`) and `curated.py`

`check_repository` (line 297): replace the `listing is not None and not listing.addable` branch with a refusal for every listing match via `_listing_keys(listing)` / `listing.repo_keys`, code `catalog.on_kicad_list`. Copy the existing `Issue(Severity.ERROR, "catalog.<code>", text)` shape. `curated.py`: delete the SparkFun entry and fix the docstring; the tuple `CURATED` keeps Würth only.

#### `library_scanner.py` (mod): `scan_addons`

**Analog:** `_symbol_libs_from(root, sym_files, progress, checking, prefixes)` (line 532) and `_footprint_libs_from` (line 562), both take a `root` and a `prefixes` mapping, so the add-on scan passes `root=<3rdparty>` and `prefixes` mapping each package folder to `lib_prefix`.
```python
libs.append(SymbolLibrary(nickname=_name_prefix(rel, prefixes) + f.stem, rel_path=rel,
                          source=source, footprint_refs=fp_refs, empty=not holds_symbol))
```
Copy: one source per package folder; walk only `symbols/`, `footprints/`, `3dmodels/`, `resources/` (never `.lib-manager-staging`, never `plugins/`); the 3D rule maps `${KICAD<digits>_3RD_PARTY}` (regex `\$\{KICAD\d+_3RD_PARTY\}`) to `<3rdparty>` and checks the exact-name set of `3dmodels/<id_>/`, via `_check_model_files(root, mod_files, custom_names, ...)` (line 751; read its signature first). Return an `AddonScan` dataclass **beside** `ScanResult`, not inside it (Generate Tables, `scan_cache` and selection walk `ScanResult`). `catalog/validate.py` already treats `.*_3RD_PARTY` names as KiCad's (line 74); keep that for the git path.
**Worker:** a `QThread` like `CatalogRescanWorker` (main_window.py line 419): `result = Signal(object)`, `failed = Signal(str)`, `run()` wraps the call in `try/except Exception -> self.failed.emit(str(e))` (the thread boundary rule).

#### `fsutil.py` (mod): `prune_backups`

Move `library_scanner._prune_backups` (line 99) to `fsutil.prune_backups(backup_dir, name, keep) -> list[Issue]` unchanged (warn-only, clears the read-only bit), leave `library_scanner._prune_backups = fsutil.prune_backups` or update its callers; `kicad_pcm` calls it. Code to move (lines 99-125): the `_backup_(\d+)$` pattern, sort by number descending, `numbered[keep:]` unlink with `os.chmod(path, stat.S_IREAD | stat.S_IWRITE)` fallback.

#### `userdirs.py` (mod): add-on folder isolation (D-49)

**Analog:** the file itself (41 lines):
```python
SETTINGS_FOLDER = "settings"; BACKUPS_FOLDER = "backups"; KICAD_FOLDER = "kicad"
def kicad_config_base() -> Path | None:
    return None if _scratch_root is None else _scratch_root / KICAD_FOLDER
```
Add `DOCUMENTS_FOLDER = "documents"` and
```python
def documents_base() -> Path | None:
    """The folder that stands in for the user's Documents (PATH/documents) while the switch is set."""
    return None if _scratch_root is None else _scratch_root / DOCUMENTS_FOLDER
```
Update the module docstring (it lists the three folders). In `kicad_pcm.locate`, while `documents_base()` is not None: default add-on folder is `documents_base()/KiCad/<major.minor>/3rdparty`, and a configured `KICAD<n>_3RD_PARTY` (file or OS) that resolves outside the scratch root is **ignored**. `CLAUDE.md` "Running the GUI" paragraph on `--scratch-root` (the `kicad/` list) gains the `documents/` folder in the same change set.
Keep the module Qt-free and import-free of the package (its docstring promises it).

#### `widgets/library_table.py` (mod): read-only "KiCad add-ons" group

**Analog:** the inert-row helpers at lines 255-320 and `populate(self, scan_result, source_names=None)` (line 115):
```python
child.setFlags(child.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
child.setData(0, Qt.ItemDataRole.UserRole, entry)
```
Copy: `populate(scan, source_names, addons=None)`; the group row and its package rows never get `ItemIsUserCheckable` / `ItemIsAutoTristate` (those are only set on source groups at lines 152 and 222); the `_updating` guard wraps the build as in `populate`; items are excluded from `select_all`, `deselect_all`, `_trim_collided_selection` and from `lib.selected` (the add-on libraries are not in `scan_result`, so nothing writes `selected`). Warning styling and tooltips reuse `warn_icon`, `AMBER` and `_rich_tip`.

#### `main_window.py` (mod)

**Analogs:** `CatalogRescanWorker` (line 419), `_begin_catalog_followup(self, outcome)` (line 2904), `_switch_refusal` (busy rules).
Copy: a new add-on read worker started at start, after a folder switch and after a KiCad-way job; result handled in an `_on_addons_*` slot named like the other `_on_<event>` handlers; `CatalogOutcome` gets `where="kicad"` (class at catalog_dialog.py line 224) and the follow-up for it does only the add-on rescan (no `scan_source`, no `extra_vars`, no `Change KiCad path variables?` question, no `catalog.json` note, no Generate Tables button). Logging goes to the log panel with the existing severity words; the menu text `Library Catalog... (n updates)` counts both git and KiCad-list updates. Startup add-on update check: `addons.read_index(...)` then `kicad_pcm.update_version` over the installed record, silent offline, one log line when updates exist (D-49), on a worker like the git `check_updates`.
**Scratch:** no new CLI flag; `--scratch-root` already calls `userdirs.set_scratch_root`, so `documents_base()` covers the new folder. The first log line that names the scratch folder (CLAUDE.md "Running the GUI") needs no change.

#### `widgets/catalog_dialog.py`, `catalog_pages.py` (mod)

**Analog:** `CatalogServices` (catalog_dialog.py line 295): a dataclass of `Callable` fields bound to the real functions, so tests replace single fields:
```python
plan_add: Callable = ops.plan_add
stage_add: Callable = ops.stage_add
register_add: Callable = ops.register_add
kicad_running: Callable = kicad_process.kicad_running
read_index: Callable = _read_addon_list
```
Add `kicad_setup`, `read_installed`, `pcm_plan_install`, `pcm_stage_install`, `pcm_apply_install`, `pcm_plan_update`, `pcm_apply_update`, `pcm_plan_remove`, `pcm_apply_remove`, `pcm_discard`, bound to `pcm_ops` / `kicad_pcm`. Pages: copy `AddPreviewPage(ReviewPage)` (line 778) for the new package preview (version and status label, size, install folder shown with `<Documents>/KiCad/<ver>/3rdparty` style text only at runtime, "Names in KiCad", the rows line, the KiCad-closed line), `UpdatePreviewPage` (line 1004) and `RemovePage` (line 1106; **Keep Library** default and first focus, `Ctrl+Return` never removes). Reuse `LicencePage` (line 654); feed it `licences.licence_class(listing.licence)`. `_Flow` (line 261) gains `kicad: bool`. Job work runs through the dialog's existing worker/`TaskWorker` pattern (see `widgets/import_dialog.py`), never on the GUI thread, with the existing close-asks `Stop the current job?` rule and `Adding cannot be stopped halfway` strip for the final record write. UI words: tests refuse `PCM` not followed by `_` and the words `staging`, `clone`, `manifest`, `spdx`; `tests/test_help_dialog.py` pins phrases about "KiCad's own entry"/"left alone" that must be reworded together with the User Guide page and `CLAUDE.md` "Library Catalog..." paragraph.

### Test patterns

**`tests/test_catalog_layering.py`:** add to `ALLOWED` (lines 35-60 shape) and to `NETWORK_MODULES` (line 82):
```python
"catalog.kicad_pcm": {"models", "fsutil", "userdirs", "library_scanner"},
"catalog.pcm_zip": {"models", "fsutil", "importer.package"},
"catalog.pcm_download": {"models", "fsutil"},
"catalog.pcm_ops": {"models", "fsutil", "kicad_process", "catalog.kicad_pcm", "catalog.pcm_zip",
                    "catalog.pcm_download", "catalog.addons", "catalog.licences"},
NETWORK_MODULES = ("catalog.gitnet", "catalog.githubapi", "catalog.addons", "catalog.pcm_download")
```
Also check that `catalog.ops`/`status`/`curated` entries do not need `kicad_pcm`; if `catalog.status` takes a `KicadView` use a plain dataclass from `kicad_pcm` only if the layering entry is updated in the same commit (rule at the top of the file).

**`tests/conftest.py`:** copy `_no_addon_list_network` (lines 467-482) for `_no_package_network` (patch `pcm_download._default_opener` to raise `urllib.error.URLError("the tests use no network")`), and add an autouse fixture, next to `_isolated_user_state` (lines 502-530), that points the Documents lookup at `<tmp>/Documents` (monkeypatch the documents function of `kicad_pcm`; `USERPROFILE` does not protect `SHGetKnownFolderPath`). Do not weaken `_scratch_switch_reset`; it already resets `userdirs.set_scratch_root(None)`.
**`tests/customfixtures.py`:** extend `_KICAD_CONFIG_FILES` (line 484) with `"installed_packages.json"` and `"kicad.json"` (digest guard, line ~546).
**`tests/catalogfixtures.py`:** new builders, no git, so no `@pytest.mark.slow`: `make_pcm_zip(path, identifier, files, *, extra=...)` with `zipfile`, returning `(sha256, size, install_size)`; `make_kicad_list(listings)`; `make_kicad_config(tmp, version="10.0", *, pcm=None, installed=None, third_party=None)` writing `<APPDATA>/kicad/10.0/{kicad.json,kicad_common.json,installed_packages.json}` with `KICAD10_3RD_PARTY` set; `SAMPLE_CURATED` (the old SparkFun entry under a neutral id). Never edit `tests/fixtures/addons/packages.json`, and use a synthetic CRLF `installed_packages.json` (no real author data).
**D-44 migration:** `CatalogServices.curated` is bound at class definition (`curated: tuple = curated_list.CURATED`), so monkeypatching `CURATED` later does not reach `CatalogServices()`; pass `curated=(SAMPLE_CURATED, ...)` explicitly and through the `curated=` parameters of `ops`/`status`. Do this first, as one mechanical plan, before the entry is deleted.
**Module tests:** copy the structure of `tests/test_catalog_ops.py` (plan/stage/apply with injected `running`, `free_space`, `opener`) and `tests/test_catalog_addons.py` (fake opener). Pin: key filter, byte-exact round trip, `repository_id("https://repository.kicad.org/repository.json") == "46f88614eade3439"`, stable-over-testing preference, deprecated never picked, no-hash refusal, `kicad_version_max`, platforms, update rule (installed status at least as stable and numerically newer), rollback when the record write fails, KiCad running refuses at apply time, hostile zip entries, zips with `plugins/`, more than 1,000 members allowed, Windows path-length refusal.

### Shared Patterns (apply to every new module in this addendum)

**Issues, not exceptions** (`models.Issue`, `Severity`): `Issue(Severity.ERROR, "catalog.<code>", plain text)`; functions return `Issue | None`, `X | Issue`, or `list[Issue]`. The only broad `except Exception` is at the QThread boundary.
**Plan -> preview -> apply:** a frozen plan dataclass with `refusals`; nothing is written before the preview is accepted; apply re-checks `kicad_running()`.
**Atomic writes and backups:** `fsutil.backup_file` then `fsutil.atomic_write_text(path, text, bom=src.bom)`; deletions only through `fsutil.remove_tree(folder, inside=...)`; backups under `fsutil.default_backup_dir()` (scratch aware).
**Scratch and test isolation:** KiCad config via `find_kicad_config_dir(base)`; add-on folder via `userdirs.documents_base()`; every test gets its own folders from `_isolated_user_state`.
**Privacy in docs and code:** no workstation path, user name or email in source, tests, `.planning` files or fixtures; write `<Documents>/KiCad/10.0/3rdparty`-style placeholders. A pre-push scan blocks otherwise.
**Style:** 4-space, double quotes, `X | None`, snake_case, `_`-prefixed private helpers, Qt enums fully qualified, one-line docstrings.

### No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `catalog/pcm_download.py` (the streaming body, hash-as-you-go, redirect chain) | service | streaming | `addons._get` reads the whole body in memory up to a cap; no streaming-to-file downloader exists. Use research section 9 for the algorithm and `addons._SameHostRedirect` for the redirect handler shape. |
| Extract-with-rollback of several folders plus a JSON record | service | batch | `ops.apply_update` / `apply_remove` rename one folder; the multi-folder undo list is new. Follow research section 8 "apply sequence". |

### Metadata

**Analog search scope:** `kicad_lib_manager/` (catalog, importer, widgets, root modules), `tests/` (conftest, fixtures, layering, catalog tests).
**Pattern extraction date:** 2026-11-30
