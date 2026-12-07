# Phase 22: Correcting Parts and Git - Pattern Map

**Mapped:** 2026-12-07
**Files analyzed:** 41 (22 new, 19 modified source files, plus the test modules listed in section 6)
**Analogs found:** 22 / 22 new files have an analog (3 are partial)
**Line numbers** were read this session from the working tree (CRLF files counted by line, not by byte).
All paths are repository-relative and git-tracked (checked with `git ls-files` on the key analogs; none is a gitignored mirror).

## 1. Line endings of the existing files this phase modifies

Measured with `env/Scripts/python.exe -I` counting `\r\n` against bare `\n`. **CRLF files: edit only with the Edit tool** (never sed, never a Write of the whole file, never a heredoc). LF files may be edited with either tool. A new file takes the line ending of its neighbours; the repository has no global rule (`.gitattributes` only pins `tests/fixtures/**` as `-text` and `.githooks/*` as `eol=lf`, `core.autocrlf` is false), so a mixed directory is the planner's call: use LF for new modules in `catalog/`-style Qt-free leaf modules and CRLF for new files next to CRLF neighbours (`importer/`, `widgets/`, top-level package). Whichever is picked, do not mix inside one file.

| File | EOL |
|------|-----|
| `CLAUDE.md` | CRLF |
| `README.md` | CRLF |
| `kicad_lib_manager/gitops.py` | CRLF |
| `kicad_lib_manager/changes.py` | CRLF |
| `kicad_lib_manager/main_window.py` | CRLF |
| `kicad_lib_manager/table_generator.py` | CRLF |
| `kicad_lib_manager/library_scanner.py` | CRLF |
| `kicad_lib_manager/models.py` | CRLF |
| `kicad_lib_manager/atomic_check.py` | CRLF |
| `kicad_lib_manager/kicad_files.py` | CRLF |
| `kicad_lib_manager/sexpr.py` | CRLF |
| `kicad_lib_manager/selftest.py` | LF |
| `kicad_lib_manager/procs.py` | LF |
| `kicad_lib_manager/importer/commit_plan.py` | CRLF |
| `kicad_lib_manager/importer/commit_step.py` | CRLF |
| `kicad_lib_manager/importer/commit_gate.py` | CRLF |
| `kicad_lib_manager/importer/applier.py` | CRLF |
| `kicad_lib_manager/importer/plan.py` | CRLF |
| `kicad_lib_manager/importer/planner.py` | CRLF |
| `kicad_lib_manager/importer/form.py` | CRLF |
| `kicad_lib_manager/importer/verify.py` | CRLF |
| `kicad_lib_manager/importer/preview.py` | CRLF |
| `kicad_lib_manager/importer/content.py` | CRLF |
| `kicad_lib_manager/importer/migration/precheck.py` | CRLF |
| `kicad_lib_manager/importer/migration/applier.py` | CRLF |
| `kicad_lib_manager/importer/migration/commitplan.py` | CRLF |
| `kicad_lib_manager/catalog/ops.py` | LF |
| `kicad_lib_manager/catalog/gitnet.py` | LF |
| `kicad_lib_manager/widgets/commit_panel.py` | CRLF |
| `kicad_lib_manager/widgets/import_dialog.py` | CRLF |
| `kicad_lib_manager/widgets/import_result.py` | CRLF |
| `kicad_lib_manager/widgets/library_table.py` | CRLF |
| `kicad_lib_manager/widgets/help_dialog.py` | CRLF |
| `kicad_lib_manager/widgets/background.py` | CRLF |
| `kicad_lib_manager/widgets/catalog_dialog.py` | LF |
| `kicad_lib_manager/widgets/catalog_pages.py` | LF |
| `tests/conftest.py` | CRLF |
| `tests/gitfixtures.py` | CRLF |
| `tests/test_gitops.py` | CRLF |
| `tests/test_layering.py` | CRLF |
| `tests/test_commit_panel.py` | CRLF |
| `tests/test_commit_step.py` | CRLF |
| `tests/test_help_dialog.py` | CRLF |
| `tests/test_procs.py` | CRLF |
| `tests/test_catalog_layering.py` | LF |
| `tests/test_menu_regroup.py` | LF |
| `tests/menu_helpers.py` | LF |

Not measured because not yet seen or not edited by name: `tests/test_import_dialog.py`, `tests/test_commit_gate*.py`, `tests/test_migration_dialog_run.py` (re-measure before editing; run the same one-line script). Note: there is no `kicad_lib_manager/notify.py`; the outcome box lives in `kicad_lib_manager/widgets/notify.py`, and `kicad_lib_manager/importer/usage.py` does not exist yet.

## 2. File Classification

| New / Modified File | Role | Data Flow | Closest Analog | Match |
|---------------------|------|-----------|----------------|-------|
| `kicad_lib_manager/counts.py` (new) | utility | transform | `table_generator.library_counts` (`:40`), `catalog_pages.kind_count` | role-match |
| `kicad_lib_manager/pending.py` (new) | service | transform (git status to parts) | `kicad_lib_manager/changes.py` (`symbol_changes`) + `importer/migration/commitplan.py` | role-match |
| `kicad_lib_manager/gitconfig.py` (new) | service | request-response (local config) | `kicad_lib_manager/gitops.py` (`run_git`, `identity_known`) | role-match |
| `kicad_lib_manager/gitsync.py` (new) | service | streaming / network | `kicad_lib_manager/catalog/gitnet.py` (runner shape only; different policy) | partial |
| `kicad_lib_manager/importer/usage.py` (new) | utility | file-I/O (reverse link scan) | `importer/planner._linking_symbols` (`:595-624`) | exact (move) |
| `kicad_lib_manager/importer/delete_part.py` (new) | service | CRUD (transaction) | `importer/migration/applier.py` + `importer/applier.py` | role-match |
| `kicad_lib_manager/importer/replace.py` (new) | service | transform | `importer/planner.build_plan` + `_suggest_footprint_rename` (`:627`) | role-match |
| `kicad_lib_manager/gitops.py` (mod) | service | request-response | itself (`status_entries`, `log_range`, `commit_paths`) | exact |
| `kicad_lib_manager/importer/applier.py` (mod: `delete` op) | service | CRUD | `importer/migration/applier._delete_with_retry` (`:417`) | exact |
| `kicad_lib_manager/importer/plan.py` (mod: `FileOp.kind`, `installed_symbols`) | model | n/a | itself (`FileOp`, `:115`) | exact |
| `kicad_lib_manager/importer/commit_plan.py` (mod) | service | transform | `importer/migration/commitplan.py:59-107` | exact |
| `kicad_lib_manager/importer/commit_step.py` (mod) | service | request-response | itself (`probe_commit` `:340`, `_custom_unavailable` `:175`) | exact |
| `kicad_lib_manager/importer/form.py` (mod: `noop_text`) | utility | transform | itself (`:339`) | exact |
| `kicad_lib_manager/widgets/commit_changes_dialog.py` (new) | component | event-driven | `widgets/commit_panel.py` + `widgets/migration_dialog.py` | role-match |
| `kicad_lib_manager/widgets/remote_dialog.py`, `git_step_dialog.py`, `history_dialog.py`, `git_identity_dialog.py` (new) | component | request-response | `widgets/import_dialog.py` (`ImportCore` seam) | role-match |
| `kicad_lib_manager/widgets/delete_part_dialog.py` (new) | component | request-response | catalog Remove page (Keep Library default) in `widgets/catalog_pages.py` | role-match |
| `kicad_lib_manager/widgets/library_table.py` (mod: context menu) | component | event-driven | itself (`_build_context_menu` `:708-724`) | exact |
| `kicad_lib_manager/main_window.py` (mod: Git menu, button, busy list) | controller | event-driven | itself (`_build_menu`, `_refresh_busy_controls`, `_notify`) | exact |
| `kicad_lib_manager/widgets/help_dialog.py` (mod: `git` page) | component | n/a | itself (`HELP_PAGES[...] = _wrap(...)`) | exact |
| `kicad_lib_manager/selftest.py` (mod: pinned scan line) | utility | n/a | itself (`:124-129`) | exact |
| new tests (section 6) | test | n/a | `tests/test_commit_step.py`, `tests/test_gitops.py`, `tests/test_menu_regroup.py` | exact |

## 3. Pattern Assignments

### `kicad_lib_manager/gitops.py` additions (`status_changes`, `commit_log`) (service, request-response)

**Analog:** itself. Keep the docstring contract: Qt-free, imports only `models` and `procs`, no shell, subcommand allow-list, hooks always run.

**Header and allow-list** (`gitops.py:1-27`):
```python
"""The only module that starts a git process (Phase 6, GIT-05).
Every git call goes through run_git: a fixed argv shape, no shell, no inherited GIT_* variable except the author and committer name and email
and a subcommand allow-list that holds nothing which talks to another repository.
Hooks always run and --no-verify is never passed (D-06). ...
"""
from .models import Issue, Severity
from .procs import run_process

ALLOWED_SUBCOMMANDS = frozenset({
    "--version", "rev-parse", "symbolic-ref", "status", "merge-base", "rev-list", "log", "ls-tree",
    "cat-file", "var", "add", "reset", "switch", "commit", "ls-files", "diff-tree", "check-ignore",
    "tag", "init",
})
```
Do NOT add `push`, `fetch`, `merge`, `config`, `remote` here: `tests/test_gitops.py:36-50` pins the set (`EXPECTED_ALLOWED`) and lists them as `FORBIDDEN_SUBCOMMANDS` / `FORBIDDEN_CONSTANTS`.

**Run-and-check primitive** (`gitops.py:178-211`): `run_git(ctx, repo, *args, stdin_data=None, timeout=..., literal=True) -> GitRun | Issue`, argv is `[exe, "--literal-pathspecs", "-c", "core.quotepath=false", "-C", repo, *args]`; `_ok(run)` tests `GitRun` with returncode 0. A `-c` option such as `i18n.logOutputEncoding=UTF-8` for `commit_log` must be added in the argv builder, before the subcommand (RESEARCH E3).

**Core pattern to extend: `status_entries`** (`gitops.py:355-376`) returns bare paths and skips the second NUL field of a rename. `status_changes` is the same parse returning `(xy, path)` with `--no-renames` so a rename is delete plus add:
```python
run = run_git(ctx, repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
if isinstance(run, Issue):
    return run
if run.returncode != 0:
    return Issue(Severity.ERROR, "git.failed", f"git status failed (git exit {run.returncode})\n{run.output}")
fields = run.stdout.split("\0")
...
    if len(entry) < 4:  # the empty field after the last NUL
        continue
    paths.append(entry[3:])      # xy = entry[:2]
```

**List-parse analog for `commit_log`** (`gitops.py:379-389`, `log_range`): `run_git(ctx, repo, "log", "--reverse", "--format=%h%x09%s", ...)`, `if not _ok(run): return None`, then `line.partition("\t")`.

**Commit** (`gitops.py:477-483`): `commit_paths(ctx, repo, message, rels)` commits exactly the listed paths via `--pathspec-from-file=-`; Commit Changes reuses it, never `add -A`.

**Environment** (`gitops.py:151-169`): all `GIT_*` stripped except the four identity names, then `GIT_TERMINAL_PROMPT=0, GIT_OPTIONAL_LOCKS=0, GIT_EDITOR=true, LC_ALL=C`. `gitsync` copies this shape with the A1 policy (see below), never `catalog.gitnet._env`.

---

### `kicad_lib_manager/gitsync.py` (service, streaming / network) - NEW

**Analog:** `kicad_lib_manager/catalog/gitnet.py` for the *shape* (argv builder, env builder, `strip_userinfo`, `NetRun`), with a different policy. Per RESEARCH A1 do not import `catalog.gitnet` (the commit path must not reach it); copy the one-line regex and add a test that both agree.

**Argv builder shape** (`gitnet.py:117-129`):
```python
def _argv(net: NetGit, sub: str, args, *, clone: Path | None = None) -> list[str]:
    if sub not in NET_SUBCOMMANDS:
        raise ValueError(f"git {sub} is not allowed")
    items = list(_BASE_CONFIG)
    if net.allow_file:
        items.append("protocol.file.allow=always")
    argv = [str(net.exe), "--literal-pathspecs"]
    for item in items:
        argv += ["-c", item]
    if clone is not None:
        argv += ["-C", str(clone)]
    return [*argv, sub, *args]
```
Keep `allow_file` as the test-only seam for local bare repositories.

**What NOT to copy** (`gitnet.py:26-46`, `:140-147`): `credential.helper=`, `GCM_INTERACTIVE=Never` and `GIT_CONFIG_GLOBAL=os.devnull` make sign-in impossible and hide the identity. Keep from it: `protocol.allow=never`, `protocol.https.allow=always`, `core.askPass=`, `core.fsmonitor=false`, `submodule.recurse=false`, `http.lowSpeedLimit`/`Time`, `core.quotepath=false`; env adds `GIT_ASKPASS=""`, `GIT_LFS_SKIP_SMUDGE=1`, `LC_ALL=C`, strips `GCM_TRACE*`.

**Credential stripping** (`gitnet.py:60`, `:153-155`):
```python
_USERINFO_RE = re.compile(r"(https?://)[^/@\s]+@")
def strip_userinfo(text: str) -> str:
    return _USERINFO_RE.sub(r"\1", text)
```
Apply to every output line shown or logged.

**Process starting:** only through `procs.start_process` / `run_process` (`CREATE_NO_WINDOW`, tree kill, `StreamedProcess.run(stop=, timeout=, on_line=)`); `tests/test_procs.py` forbids other starters. Register `"gitsync"` in `NETWORK_MODULES` of `tests/test_catalog_layering.py` and in `tests/test_layering.py` `ALLOWED` (`{"models", "procs", "gitops"}`).

---

### `kicad_lib_manager/pending.py` (service, transform) - NEW

**Analog:** `kicad_lib_manager/changes.py` for the per-symbol diff and `importer/migration/commitplan.py` for turning rows into a `CommitPlan`.

**Symbol-level diff to generalise** (`changes.py:81-111`): returns `{name: new|changed}` only for work-tree symbols, via `_read_head` / `_head_symbols` and `sexpr.token_stream(ref.node)` (whitespace and EOL insensitive, safe under `core.autocrlf=true`):
```python
in_head, head_root = _read_head(ctx, custom_dir, rel)
if not in_head:
    before = {}                      # a new file: every symbol is new
elif head_root is None:
    before = None                    # HEAD's version cannot be compared: every symbol counts as changed
else:
    before = _head_symbols(head_root)
for ref in kicad_files.find_symbols(root):
    ...
    elif before[ref.name] != sexpr.token_stream(ref.node):
        status = STATUS_CHANGED
```
The gap to fill is `changes.py:117-119`: `if not path.is_file(): return []  # deleted since the last commit: there is no row for something that is gone`. `pending` returns a third status (removed) for a file absent from the work tree.

**Plan builder shape to copy** (`importer/migration/commitplan.py:59-107`): `CommitFile(rel, display, path, kind, expected_sha256, base_sha256, deleted=...)`, sorted by `(display.casefold(), display)`, `CommitPlan(..., symbol="", footprint=None, model=None, message=<built text>)`; a removed file is `CommitFile(rel, op.rel, op.path, _kind_of(rel), "", op.base_sha256, deleted=True)` (`:85`). The plan-supplied `message` is returned as-is by `default_message` (`commit_plan.py:56`, `:272-302`).

**Resolver reuse** (do not rewrite): `commit_gate._footprint_text` (`:126-139`), `commit_gate.linked_custom_files` (`:429-475`), `atomic_check.CUSTOM_MODEL_PREFIX` (`atomic_check.py:32`), `_kind_of` (`migration/commitplan.py:33-41`). Resolve names only against exact `os.listdir` results (Pitfall 10, pattern of `commit_gate._custom_model_names` `:420-426`).

**Layering:** register in `tests/test_layering.py` `ALLOWED` (`{"models", "gitops", "changes", "kicad_files", "sexpr", "atomic_check", "importer..."}`: check that lower modules do not import the `importer` package upward; if `pending` needs `importer.commit_plan`, it belongs in `importer/` instead).

---

### `kicad_lib_manager/gitconfig.py` (service, request-response) - NEW

**Analog:** `gitops.py` (`run_git` with its own tiny allow-list `{"config", "remote", "var"}`; `identity_known` at `gitops.py:237-239` already uses `git var GIT_AUTHOR_IDENT`). `config` and `remote` stay out of `gitops` (forbidden by `tests/test_gitops.py:42-46`), so copy `run_git`'s argv/env shape into this module (or import `gitops.GitContext`/`_env`), and add a subcommand-set test like `tests/test_gitops.py:76-78`.

---

### `kicad_lib_manager/importer/usage.py` (utility, file-I/O) - NEW (move)

**Analog:** `importer/planner._linking_symbols` (`planner.py:595-624`); move it and leave `planner` importing from `usage`. No test references the private name (RESEARCH D2).
```python
needle = quote(link).encode("utf-8")
cap = _package.MAX_KICAD_TEXT_BYTES
...
paths = sorted(p for p in layout.symbols_dir.iterdir() if p.name.casefold().endswith(".kicad_sym") and p.is_file())
for path in paths:
    with open(path, "rb") as handle:
        data = handle.read(cap + 1)
    if len(data) > cap or needle not in data:
        continue
    loaded = parse_bytes(data, path.name, max_nodes=_package.MAX_KICAD_TEXT_NODES)
    ...
    for ref in find_symbols(loaded.root):
        prop = find_property(ref.node, "Footprint")
        if prop is None or prop.value != link or (path.stem, ref.name) == skip:
            continue
```
Extend with `commit_gate._footprint_text` for derived symbols and a case-folded `footprints_linking_model`. Always read from disk, never from the (possibly saved) scan result.

---

### `kicad_lib_manager/importer/applier.py` (`delete` op) (service, CRUD)

**Analog:** `importer/migration/applier.py:417-433` for the delete, the file's own `_preflight` for containment and freshness, and `_Undo("file", ...)` for rollback.

**Delete with retry** (`migration/applier.py:417-433`):
```python
def _delete_with_retry(path: Path) -> Issue | None:
    for delay in _DELETE_RETRY_DELAYS:
        try:
            path.unlink(); return None
        except FileNotFoundError:
            return None
        except PermissionError:
            time.sleep(delay)
    ...
    except PermissionError as e:
        return _err("migration.locked", f"{path.name} is in use and could not be deleted ({e.strerror or e})")
```
Re-code messages for the install context (`install.*`), do not call the migration applier. Add the link/junction refusal of `migration/applier._link_on_path` (`:140-152`).

**Containment and freshness to reuse** (`applier.py:266-290`): `path.resolve().is_relative_to(custom)`; an op with `base_sha256` is compared to the current bytes and `install.stale_plan` is returned on mismatch.

**Write branch to mirror** (`applier.py:477-505`): `_write(plan, op, source_bytes, undo, touched, pre_image, expected)`: `_still_fresh(op, expected)` first, then act, then `expected[key] = ...` and `undo.append(_Undo("file", op.listed_path or op.path, op.path, pre_image))`. A `delete` branch records `expected[key] = None`, appends the same undo (restores the pre-image), and appends to a new `InstallResult.removed`, not `touched`.

**`FileOp`** (`plan.py:115-123`): `kind: str  # "mkdir" | "model" | "footprint" | "symbol_lib"`; add `"delete"` and update that comment. `verify.verify_install` loads ops of kind `symbol_lib`/`footprint` (`verify.py:105-106`), so a delete op must not use those kinds.

---

### `kicad_lib_manager/importer/commit_plan.py` and `commit_step.py` (mod)

**Analog:** `commit_plan.CommitFile`/`CommitPlan` (`commit_plan.py:30-56`, field `deleted`, `message`) and the migration plan builder above. Add to `CommitPlan` a `pending: bool = False` (skip the per-file HEAD compares: `_dirty_before`, `_identical_to_head`, measured about 56 ms per `cat-file`) and `replaced`/`removed` for the message.

**Identity sentence to reword and share** (`commit_step.py:175-185`, duplicated in `migration/precheck.py:80-85`):
```python
if top is None or not _same_dir(top, custom):
    return "Custom is not a git work tree"
busy = gitops.busy_operation(ctx, custom)
if busy:
    return f"{busy} is in progress in Custom"
if not gitops.identity_known(ctx, custom):
    return ("git does not know who you are: set user.name and user.email, or "
            "GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, GIT_COMMITTER_NAME and GIT_COMMITTER_EMAIL")
```
One shared constant in `gitops.py` (both modules import `gitops`; `migration/precheck.py` may not import the widget layer). The words follow UI-SPEC section 9b; `tests/test_gitops.py` `GIT_MODULES` scans `commit_step.py`, `commit_plan.py`, `commit_panel.py`, `import_dialog.py`, `migration/precheck.py` for forbidden whole-string constants.

**Branch line nit** (`commit_step.py:340-365` `probe_commit`): it returns `_unavailable(...)` before reading the branch; read `current_branch` and `head_commit` first so `Custom branch: main (no commits yet)` shows even when the identity is missing.

---

### `kicad_lib_manager/importer/form.py` (mod) - Replace entry point

`importer/form.py:339`: `return f"Nothing to install: this part is already in {library}."`; the dialog branch is `widgets/import_dialog.py` `_update_install_state` (about `:3071-3099`), `_render_strip` (`:3110-3135`), `_on_install_clicked` (`:3161-3180`). Pinned by `tests/test_import_dialog.py:387-388`, `:2024-2033`, `tests/test_import_form.py:581` (all must change in the same plan).

---

### `kicad_lib_manager/importer/delete_part.py` / `replace.py` (service, CRUD)

**Analog for edit-one-symbol:** `kicad_files.unit_library_text` (`kicad_files.py:604-621`):
```python
edits = []
for lib in loaded.root.children:
    if lib.head != "kicad_symbol_lib":
        continue
    for index, child in enumerate(lib.children):
        if child.head != "symbol" or len(child.children) < 2 or not _is_token(child.children[1]):
            continue
        if unquote(child.children[1].text) in keep:
            continue
        previous = lib.children[index - 1]
        edits.append(Edit(previous.end, child.end, ""))
return apply_edits(loaded.source.text, edits)
```
Write with `fsutil.encode_source(text, loaded.source.bom)`; when `find_symbols` is empty afterwards, delete the file instead (D-15). **Analog for the rename rule:** `planner._suggest_footprint_rename(default, mpn, taken)` (`planner.py:627-631`). **Keep mine:** existing `_TEXT_OVERRIDES` (`plan.py:42`) via `form.build_options` (`form.py:376-414`) for Datasheet, Description, Manufacturer and Keywords; every other field is carried over with the property helpers of `kicad_files.py` (plan 22-11).

---

### `kicad_lib_manager/widgets/library_table.py` (mod) - Delete Part... context entry

**Analog:** itself, `_build_context_menu` (`library_table.py:708-724`):
```python
lib = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
if isinstance(lib, (SymbolLibrary, FootprintLibrary)) and not item.data(0, _ADDON_ROLE):
    kind = "symbol" if isinstance(lib, SymbolLibrary) else "footprint"
    rel_path = lib.rel_path
    menu.addSeparator()
    action = menu.addAction("Rescan this library")
    action.setEnabled(self._library_rescan_enabled)
    action.triggered.connect(lambda _checked=False: self.library_rescan_requested.emit(kind, rel_path))
```
Add the part-row case: `item.data(0, UserRole)` is a `SymbolEntry` (set near `:486`), parent group `_SOURCE_ROLE == "Custom"`, `_ADDON_ROLE` unset; emit a new signal `delete_part_requested(rel_path, name)`, enabled by `set_library_rescan_enabled` rules (`:704-706`).

---

### `kicad_lib_manager/main_window.py` (mod) - Git menu, action-bar button, busy list, state cache

**Menu** (`main_window.py:770-778`, `:893-896`): objects are named in one tuple with `setObjectName` and `setToolTipsVisible(True)`; wide menus use `setMinimumWidth(352)`; actions are `QAction("&Name...", self)` with `setShortcut(QKeySequence(...))`, `setToolTip`, `setStatusTip`, `triggered.connect(...)`, and refresh from `aboutToShow`:
```python
for menu, name in ((file_menu, "menuFile"), (libraries_menu, "menuLibraries"), (kicad_menu, "menuKiCad"), ...):
    menu.setObjectName(name); menu.setToolTipsVisible(True)
settings_menu.aboutToShow.connect(self._refresh_library_actions)
```
The Git menu goes between Libraries and KiCad (`menuGit`); `Delete Part...` goes into `libraries_menu` between Migrate and the second separator. Only `Ctrl+Shift+C` is new (Commit Changes...).

**Action bar** (`main_window.py:1212-1223`): new button after `_rescan_btn`:
```python
self._rescan_btn = QPushButton("Rescan")
self._rescan_btn.setMinimumHeight(self._import_bar_button.sizeHint().height())
action_bar_layout.addWidget(self._import_bar_button)
action_bar_layout.addWidget(self._rescan_btn)
action_bar_layout.addStretch(1)
```
Same minimum height; `setVisible` from a cached count (never a "checking" state).

**Busy list** (`main_window.py:1853-1892`, `_refresh_busy_controls`): the one list. Add `_act_commit_changes`, the new button, `_act_pull`, `_act_delete_part` to the scan-disabled tuple and `catalog_gated`; saved tips use `self._saved_tips.setdefault(control, (control.toolTip(), control.statusTip()))` with `_WAIT_FOR_CATALOG`. Check Remote, Push, Remote..., History..., Git Name and Email... stay out of the busy rules.

**Off-thread state cache:** `widgets/background.run_in_background(fn, on_result, on_failed=None, *, name=...)` (`background.py:147-190`; GUI thread only; failure text is `"ExceptionName: message"`), guarded by a generation counter like `_git_check_seq` (`main_window.py:4052-4088`). Triggered at the end of `_finish_scan` (`:2116-2151`), after commit, replace, delete, pull, window close, folder switch.

**Refusals:** `self._notify(title, lines, level, *, done=False, origin=None)` (`main_window.py:3636-3642`) is the only caller of `notify.show_outcome` (`widgets/notify.py:38`); `_notify_issues` (`:3644`) for lists of `Issue`. The D-26 sentence comes from `_check_checkout` (`:3064-3083`); only Pull-with-changes, Replace and Delete end with it.

---

### New dialogs (`commit_changes_dialog`, `remote_dialog`, `git_step_dialog`, `history_dialog`, `git_identity_dialog`, `delete_part_dialog`)

**Analog (seam):** `ImportCore` (`widgets/import_dialog.py:369-394`): a frozen dataclass of callables defaulting to the real functions; tests use `dataclasses.replace(ImportCore(), **fields)` (`tests/test_import_dialog.py:66`, `:483`). Define a `GitCore` the same way (`probe_pending`, `check_remote`, `push`, `pull`, `read_identity`, `commit_log`, `run_commit`, ...) so offscreen tests never start real git.
```python
@dataclass(frozen=True)
class ImportCore:
    """The import core functions the dialog calls; tests replace single fields with fakes."""
    build_plan: Callable = build_plan
    apply_plan: Callable = apply_plan
    probe_commit: Callable = probe_commit
    recheck_commit: Callable = recheck_commit
    run_commit: Callable = run_commit
    ...
```
`CommitPanel` stays the one commit implementation (`widgets/commit_panel.py:131-849`); Commit Changes generalises it (hidden file list, `set_message_text`, `no_identity` state) rather than forking. Windows with their own message area show the dialog over themselves and keep the sentence in their line and the log (CLAUDE.md "Dialogs").

---

### `kicad_lib_manager/selftest.py` (mod)

`selftest.py:124-129`: pinned `wanted = "Found 1 symbol libraries, 1 footprint libraries."` and filter `"footprint libraries" in line`; new pin `Found 1 symbol library, 1 footprint library.`. `scripts/build_installer.py` runs `--selftest` twice, so run it once locally after the change. LF file.

## 4. Shared Patterns

### One outcome dialog
**Source:** `kicad_lib_manager/main_window.py:3636-3663` (`_notify`, `_notify_issues`) and `kicad_lib_manager/widgets/notify.py:38-60` (`show_outcome(parent, title, lines, level, *, done=False)`).
**Apply to:** every refusal or failure of a user-started action in the main window; windows with their own message area (import, migration, catalog, Commit Changes, Remote, step window) show it over themselves.

### Qt-free core with `Issue` results
**Source:** `gitops.py:210-211` (`_ok`), `models.Issue(Severity.X, "code", "text")`. Reads return `None` or an `Issue`, never raise; side-effecting helpers return messages.
**Apply to:** `pending.py`, `gitconfig.py`, `gitsync.py`, `usage.py`, `delete_part.py`, `replace.py`.

### Transaction: plan, preview, backup, write, verify, roll back
**Source:** `importer/applier.py` (`_preflight` `:260-305`, `_write` `:477-505`, `_Undo`), backup folder scheme `installs/<stamp>_<library>` with `INSTALL_BACKUPS_KEPT = 10` (`applier.py:40`).
**Apply to:** Delete Part, Replace (never ad-hoc `unlink`).

### Commit gate reuse
**Source:** `importer/commit_gate.run_gate(ctx, cplan, kicad_fp_dir)` (`:345-417`) skips `deleted` files; a ticked deletion of a footprint a part still links needs the new reason (RESEARCH Pitfall 8, Open Question 6 resolved: add it).
**Apply to:** Commit Changes, Delete Part result commit, Replace result commit.

### Process starting
**Source:** `procs.start_process` / `run_process`; only starter allowed by `tests/test_procs.py`.
**Apply to:** `gitsync`, `gitconfig`.

### Plain-language rule
UI-SPEC bans `HEAD`, `ref`, `work tree`, `origin`, `upstream`, `token`, `staged`, `fast-forward`, `merge`, `credential` as whole words in user-facing text (section 9b rewording). A scan test (`tests/test_plain_language.py`, new) enforces it; model on `tests/test_plain_names.py`.

## 5. No Analog Found

| File / part | Role | Data Flow | Reason |
|-------------|------|-----------|--------|
| Pull analysis and restore-on-failure in `gitsync.py` | service | local git plumbing | No code applies a remote's commits; RESEARCH A4 holds the verified sequence (`rev-list --left-right`, `diff-tree --no-renames --name-status -z`, case-folded overlap, `merge --ff-only` or `-X no-renames --no-ff`, `checkout HEAD -- <paths>` restore) |
| Push result classification (`classify`) | utility | transform | No existing parser of git's push porcelain; table is RESEARCH A3 |
| Remote address validator | utility | validation | Closest is `catalog/urls.py` (public GitHub addresses only); Remote accepts any https host, so write a stricter regex per RESEARCH Security (use `urllib.parse.urlsplit`) |
| Part-level tree with ticks, ties and message rebuild | component | event-driven | `library_table.LibraryTableWidget` has per-library ticks, not per part; closest structure for tick handling is its `_updating` flag and `blockSignals` pairs |
| Windows file-lock helper for the Pull restore test | test | n/a | Not in the tests today; RESEARCH names `CreateFileW` with a share mode |

## 6. Test-side Analogs

### Fake-core seams
- **Window tests replace single core fields:** `tests/test_import_dialog.py:66` and `:483` use `replace(ImportCore(), **fields)`; `nothing_found_core(...)` (`:584`) shows a helper returning a dict of fields. Build `GitCore` and its helper the same way so the quick suite never starts git.
- **Commit panel fakes:** `tests/test_commit_panel.py` has `make_cplan(tmp_path, n=3, **overrides)` (`:28`), `make_probe(**fields)` (`:56`), `make_outcome(**fields)` (`:65`), and `new_panel(qtbot, tmp_path, probe, files=...)`; `dataclasses.replace` on `CommitFile` sets `note` (`:973`). `:113` pins `_PARENT_TEXT` and must change with 9b.
- Tests the generalisation must update together: `tests/test_commit_plan.py`, `test_commit_step.py`, `test_commit_gate.py`, `test_commit_gate_panel.py`, `test_commit_panel.py`, `test_commit_deletions.py`, `test_import_dialog.py` (`:3443`), `test_help_dialog.py` (`:423`), `test_migration_dialog_run.py`, `test_gitops.py`.

### `tests/gitfixtures.py` (real git, always slow)
- Helpers: `make_superproject(...)` (`:247`), `commit_file(repos, repo, rel, data, message)` (`:356`), `advance_remote_main(repos, n=1)` (`:366`), `write_hook(repos, repo, name, script)` (`:396`), `detach` (`:351`), `start_merge_conflict` (`:409`), `make_worktree` (`:429`), `remote_refs` (`:280`), `GitRepos` (`:42`; fields `root, parent, custom, custom_remote, parent_remote, env`, method `git(repo, *args, check=True)`), `populate_custom(custom)` (`:69`).
- Isolation: `_repos` builds an env without `GIT_*`, with `GIT_CONFIG_GLOBAL=<fixture>/gitconfig`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_TERMINAL_PROMPT=0` (`:100-110`); `_local_config` writes `user.name`, `user.email`, `commit.gpgsign`, `core.autocrlf` and a per-repo `core.hooksPath` (`:84-97`). The app's own `run_git` strips both `GIT_CONFIG_*` variables, so app-code tests rely on the repo-local config.
- New fixtures to add: an unborn "new collection" repository builder (owner's acceptance case: LM358N committed, LM324N and MCP1703T-1202E_CB not), a bare-remote helper using `allow_file`, a canned-output table for `classify`.

### The `slow` marker rule
- `gitfixtures._require_slow()` (`:171-178`) fails at once: `"<nodeid> builds a real git repository: mark it @pytest.mark.slow"`; `tests/conftest.py:446-449` fails a test that spawns git by other means: `"<nodeid> creates a real git repository (<command>): mark it @pytest.mark.slow"`. A test module that imports `gitfixtures` must import it at the top so the current item is set. The default run is `-m 'not slow'` (`addopts = "-ra --strict-markers -n 8 --dist worksteal -m 'not slow'"`); `--full` includes them. Skip budget is 10 (`scripts/check_skip_budget.py`).

### The `dialogs` recorder
`tests/conftest.py:621-636`, autouse:
```python
def record(parent, title, lines, level, *, done=False):
    calls.append(OutcomeCall(parent, title, tuple(lines), level, done))
real = notify.show_outcome
monkeypatch.setattr(notify, "show_outcome", record)
return SimpleNamespace(calls=calls, real=real)
```
Tests assert on `dialogs.calls` (title, lines, level, done); a real modal box fails the test unless it carries `real_dialogs` (`conftest.py:640-680`).

### Isolation of account-wide Git settings
`tests/conftest.py:521-549` (`_isolated_user_state`, autouse) sets `HOME`, `USERPROFILE`, `XDG_CONFIG_HOME` per test; the run-level guard is `pytest_sessionstart`/`pytest_sessionfinish` (`:265-317`). For `gitconfig` tests add an assertion that the global path is under the temp home before any write, and add the real global git files to the guard.

### Layering and subcommand tests
- `tests/test_layering.py:14-` `ALLOWED` dict: every new top-level module needs an entry (`"gitconfig": {...}`, `"gitsync": {"models", "procs", "gitops"}`, `"pending"`, `"counts": set()`); the test at `:111-114` fails with `"{module} imports upward: ..."`. `counts` must be a stdlib-only leaf so `selftest` can import it.
- `tests/test_catalog_layering.py` (LF): `NETWORK_MODULES` list plus an `ast` closure check: the commit path (gitops, every importer module, commit panel, import and migration windows, changes, atomic_fixes) must not reach `catalog.gitnet`/`githubapi`/`addons`; add `gitsync` there. `ALLOWED` at `:35-` is for catalog modules only.
- `tests/test_gitops.py:36-50`: `EXPECTED_ALLOWED`, `FORBIDDEN_SUBCOMMANDS`, `REMOTE_SUBCOMMANDS`, `FORBIDDEN_CONSTANTS`; `gitconfig` and `gitsync` need their own exact-set tests.

### Menu, shortcut and help-page enumerators
- `tests/test_menu_regroup.py` (LF): `LAYOUT` list of `"Menu > Item"` strings (`:26-55`, add the Git block and `Libraries > Delete Part...`), `EXPECTED_SHORTCUTS` (`:58-70`, add `"Ctrl+Shift+C": "Git > Commit Changes..."`), `MNEMONICS` (`:73-`, add the Git menu letter and keep every letter unique per menu), busy sets (`:335-370`), `test_menu_shortcuts_match_claude_md` (`:522`), `test_claude_md_menu_bar_block_is_the_layout` (`:546`), `test_menus_fit_the_longest_items` (`:494`). Helpers in `tests/menu_helpers.py`: `menu_layout`, `menu_actions`, `plain_text`, `top_menus`.
- `tests/test_help_dialog.py` (CRLF): `test_help_shortcuts_complete` (`:88`); the outline numbering test near `:940` hard-codes section numbers (`27 + len(CATALOG_SECTIONS) + ...`), so a new `git` page in `HELP_PAGES` (`help_dialog.py:73`, pages are `HELP_PAGES["name"] = _wrap(...)`) renumbers later pages. Update `CLAUDE.md` (menu bar, shortcuts, GUI sections) in the same plan; both are CRLF.

### Pinned old texts (grep before editing; full list in RESEARCH F2)
Counts: `main_window.py:2183`, `:2332`, `selftest.py:124-129`, `catalog/ops.py:806`, `catalog_dialog.py:256-257,1595,1598`, `catalog_pages.py:92,94,162,220`, `table_generator.library_counts :40`; tests `test_main_window.py:953`, `test_catalog_dialog.py:592,608,624`, `test_catalog_dialog_add.py:158`, `test_catalog_dialog_kicad.py:421`, `test_catalog_pages.py:445`, `test_write_tables.py:503-510`, `test_help_dialog.py:859`. Branch/9b strings: `commit_panel.py:622-636`, `commit_step.py`, `migration/precheck.py`, `gitops.py`, `help_dialog.py`.

## Metadata

**Analog search scope:** `kicad_lib_manager/` (core, `importer/`, `importer/migration/`, `catalog/`, `widgets/`), `tests/`.
**Files read or measured:** about 60 (line endings), 25 read in ranges.
**Pattern extraction date:** 2026-12-07
