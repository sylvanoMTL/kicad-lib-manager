# Phase 18: Project-Local Table Model - Research

**Researched:** 2026-12-01
**Domain:** KiCad project library lists (`sym-lib-table` / `fp-lib-table`), KiCad project lock files, a PySide6 Destination row that becomes a "KiCad project" row
**Confidence:** HIGH for the KiCad behaviour (read from KiCad's own source at release tags) and for the in-repo code map; MEDIUM for the lock-owner comparison details (Python vs wxWidgets user/host names) and for KiCad 6-8 (not read)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**The owner's existing global rows**
- **D-01:** **Leave them, warn.**
  - The app never writes KiCad's global `sym-lib-table` / `fp-lib-table` again: no clean-up action and no global mode.
  - The rows already there stay as they are, so the owner's existing projects keep working: Atomic_ rows, 241 Würth symbol and 26 Würth footprint rows (all disabled), ThirdParty rows, and KiCad's own `PCM_` rows.
  - The shadowing warning (D-12) covers the clash.
  - **Reversibility:** reversible. A later clean-up action could still be added; nothing is deleted now.
- **D-02:** **KiCad's global settings folder as Destination.**
  - Generate refuses there, in plain words: KiCad's global lists are not written; pick a KiCad project.
  - The other table writes refuse too: Install Part's Library tables row, and the migration Result view's Generate Tables.
  - Restore Backup stays allowed there, so an earlier global write can always be undone.
  - That folder is dropped from the recent Destination list.
  - "KiCad's global settings folder" means any `<KiCad config>/<version>` folder that holds KiCad's global tables. Resolve it through the existing KiCad config lookup, and honour `--scratch-root`.

**Picking the project**
- **D-03:** **Browse picks a `.kicad_pro` file.**
  - It is a file dialog filtered on `*.kicad_pro`, and the lists are written next to it, in the project folder.
  - The Destination row shows the project name (the `.kicad_pro` stem) and its folder.
  - Typing or pasting a folder path still works.
  - A folder with several `.kicad_pro` files: Claude's discretion. Ask which one, or refuse with the names.
- **D-04:** **No `.kicad_pro` means refuse.**
  - Every table write refuses with: "This folder is not a KiCad project (no .kicad_pro). Pick a project."
  - Nothing is written. KiCad ignores lists in a folder that is not a project.
- **D-05:** **Project open in KiCad means refuse.**
  - When KiCad has the project open, every table write refuses with "Close this project in KiCad first: KiCad reads its library lists when it opens the project." Nothing is written.
  - Research verifies how KiCad 10 marks an open project: the lock file name and place, and a stale lock after a crash. If the lock file cannot be judged, fall back to the existing strict KiCad-running check, `kicad_process.kicad_running_strict`.
  - The rule is the same as for the catalog's KiCad-way writes: a check that cannot be made refuses.
- **D-06:** **The Destination at start is the last project used** that still exists.
  - With none, the row is empty with "Pick a KiCad project", and Generate is disabled with that tooltip.
  - The recent list keeps up to 10 existing projects, shown as `Name (folder)`.
  - The old rule "the Destination follows the library folder after a folder switch" goes: the library folder is not a project. A Destination that is a project stays across folder switches.

**What a project list holds**
- **D-07:** **Ticks are read back from the picked project.**
  - Picking a project re-reads the ticks from that project's own lists, the rows Generate wrote there before. The existing `_apply_existing_selection` behaviour applies per project.
  - A project with no lists yet starts with only the collection's own `Atomic_` libraries ticked (the Custom source), plus their linked footprint libraries through the existing rule.
  - Switching to another project re-reads the ticks.
- **D-08:** **Footprints follow symbols, as today.**
  - Ticking a symbol library ticks the footprint libraries it links to, and unticking it unticks them.
  - The rule also applies when the ticks are read back.
  - When a project's list holds a footprint library whose linking symbol libraries are absent, the app warns about the split. This is the Würth rule: symbol and footprint libraries are on or off together (owner, 2026-11-30).
  - No strict two-way pairing.
- **D-09:** **Rows use `${KICAD_LIB_GITHUB}/...` as today.** The managed marker and the row layout are unchanged (`table_generator._format_entry`, `_MANAGED_MARKER`). Each computer sets `KICAD_LIB_GITHUB` to its own copy of the collection.
- **D-10:** **An unticked library loses its row.**
  - At Generate, a managed row whose library is unticked, or gone from the collection, leaves the project's list, and the log names it (TBL-05).
  - A backup of the list is made first, as today.
  - Rows the app does not manage stay byte for byte: `${KIPRJMOD}` rows, rows KiCad wrote, and the user's own rows (the existing verbatim-preserving merge).
- **D-11:** **KiCad add-ons (`PCM_` libraries) are not written into project lists.** KiCad adds them to its global lists itself (Phase 17 D-41), and the read-only KiCad add-ons group stays without ticks.
  - A project list that already holds `PCM_` rows keeps them untouched.
  - `[decided by Claude, reversible]`

**Telling the user**
- **D-12:** **The shadowing warning goes in the Generate result.**
  - It is one amber line per Generate, for example: "KiCad's global lists also hold 12 of these libraries; this project uses its own rows: Atomic_Device, ... and 7 more", capped like the other name lists (`capped_names`).
  - It is silent when nothing clashes.
  - "Clash" means a nickname in the project rows just written that KiCad's global symbol or footprint list also holds, enabled or disabled.
  - Install Part's table write gives the same warning.
- **D-13:** **The table model is stated in three places:**
  1. **The Destination row:** a muted line or tooltip, "Library lists are written into this KiCad project."
  2. **The Generate success line, naming the project:** "Wrote the library lists of MyBoard: 14 symbol and 3 footprint libraries."
  3. **A User Guide section "Project library lists":**
     - why the lists are per project;
     - that the old global rows stay and are shadowed;
     - how to move an old project over: pick its `.kicad_pro`, tick, Generate;
     - that KiCad's add-ons stay in KiCad's global lists.

### Claude's Discretion
- **Which writes follow the rule.** All three table writes follow D-02, D-04 and D-05 through one shared check: Generate Tables, Install Part's Library tables row (`add_library_entries`), and the migration Result view's Generate Tables with its Browse. The migration's Browse picks a `.kicad_pro` too.
- **A folder with several `.kicad_pro` files.** Ask which one, or refuse.
- **Wording.** The exact sentences, kept plain (plain-language UI rule).
- **Recent projects.** How a recent project is shown and checked for existence. Old Destination history entries that are not projects are dropped silently.
- **Leftover lists.** A project that has lists but no `.kicad_pro` (an old non-project Destination) is never written. Its lists stay where they are.

### Deferred Ideas (OUT OF SCOPE)
- A one-time clean-up of the app's old rows in KiCad's global lists. The owner chose to leave them (D-01), so this could become a later quick task if wanted.
- Copying libraries into a project (`${KIPRJMOD}` paths), client bundles and library revisions per project, from the Reddit thread: a later milestone.
- Reviewed todo, not folded: `.planning/todos/pending/2026-11-27-path-variable-question-dialog.md` (replace the "Change KiCad path variables?" message box with a Now / After dialog; about KiCad's path variables, not project lists; for a quick task or Phase 19).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TBL-03 | Generate Tables writes project-local `sym-lib-table` / `fp-lib-table` into the KiCad project folder chosen as Destination, and never writes KiCad's global tables | KiCad reads project tables from the folder of the `.kicad_pro` (see "KiCad behaviour"); the shared pre-write check (global-folder test by `samefile`, project test, lock judgement) plus a defence-in-depth guard in the writer; every writer entry point listed in "Code map" |
| TBL-04 | The Destination shows which KiCad project it is and warns when the folder has no `.kicad_pro`; recent project folders are kept | One state resolver (`ProjectState`) used by line A and the migration note; `settings.add_dest_to_history` / `_MAX_DEST_HISTORY = 10` reused; off-thread folder check pattern (`run_in_background`); history entries that are not projects are dropped at read time |
| TBL-05 | A library removed from the collection drops out of a project's table on the next Generate, reported in the log | `_merge_table` already separates "unticked" (`MergeResult.removed`) from "gone" (`table.stale_managed`); the phase splits the log into the two UI-SPEC lines; the migration's `table.stale_managed` consumer must follow any code rename |
| TBL-06 | The table model is stated at Generate and in the User Guide | Success line naming the project, model line under the toolbar, new first h3 on the `generating` page (heading numbers shift: no test pins `4.3.n`) |
| TBL-07 | The app warns when KiCad's global tables also list a managed library (the project table shadows it) | KiCad's project-over-global precedence is verified in source for 9.0.9 and 10.0.8; the check reads the newest `<KiCad config>/<version>` global lists with `kicad_files.lib_table` and intersects nicknames |
</phase_requirements>

## Summary

KiCad reads a project's own `sym-lib-table` and `fp-lib-table` from the folder that holds the `.kicad_pro`, and a row there wins over a global row of the same nickname. Both facts are read from KiCad's source: in 9.0.9 the project table is a `LIB_TABLE` whose fallback is the global table (`common/lib_table_base.cpp:250-288`, `common/project.cpp:404-406`, `eeschema/project_sch.cpp:148-150`); in 10.0.8 `LIBRARY_MANAGER::Rows()` walks the global tables first and the project tables second and keeps the last row per nickname, so the project row overrides (`common/libraries/library_manager.cpp:794`, `:833`). The tables are read when the project loads (`LIBRARY_MANAGER::ProjectChanged` calls `LoadProjectTables` with the project directory, `:671-684`); there is no reason to write while the project is open, and D-05 forbids it.

An open project is marked by a lock file named `~<stem>.kicad_pro.lck` in the project folder. Its content is a small JSON object with `username` and `hostname`, it carries no process id, and in every release read (9.0.9, 10.0.0, 10.0.8) it is a plain file that stays behind after a crash. KiCad itself recovers from a stale lock by one rule: lock owned by the same user on the same host and no other KiCad instance running means the lock is stale and is overridden silently (`kicad/kicad_manager_frame.cpp:936-943`, 10.0.8). The app can apply the same rule with the process list it already has (`kicad_running_strict`). The recommended decision table is in "Lock-file judgement"; the process list is only consulted when a lock file exists, so the common path (no lock) spawns nothing.

The code change is spread over one new Qt-free foundation module (project resolution, global-folder test, lock judgement, the one shared check, the shadowing intersection), small additive changes in `table_generator.py` (a richer write result, the unticked/gone log split, a belt-and-braces guard), and the main window, the migration Result view, the backup dialog and the User Guide. The largest hidden cost is test churn: nine window-building test fixtures default the Destination to the library folder, and about 25 tests pin the sentences UI-SPEC replaces. They are listed below.

**Primary recommendation:** Build one Qt-free `kicad_project.py` that owns every project judgement (state, global-folder test, lock judgement, shadow intersection) and returns `Issue`s with the UI-SPEC codes; call it from the three writers and the Destination line; keep `write_tables` / `add_library_entries` signatures and their ~25 existing tests intact by adding a wrapper and keyword arguments instead of changing them.

## Project Constraints (from CLAUDE.md)

- Windows 11 primary, CPython 3.14 from python.org (not MSYS2); code must stay importable on 3.10+ until Phase 20 (`tests/test_annotations_resolve.py`); stdlib only unless clearly justified. No new package is needed here.
- `kicad_lib_manager/main_window.py` and `widgets/help_dialog.py` are CRLF files: edit with the Edit tool only, never rewrite whole.
- Side effects return `list[Issue]` and the caller logs them; refusals are Issues with a code (`generate.*`, `table.*`), never dialogs. No new `QMessageBox`. Keep the phrases `Warning:` / `removed` / `Failed` / `Could not` / `not found` stable where `_on_generate` or `_sync` classify by substring (CLAUDE.md "Message severity").
- Line endings: `file` and `git ls-files --eol` show these are CRLF in the index: `main_window.py`, `table_generator.py`, `settings.py`, `kicad_process.py`, `collection.py`, `widgets/migration_dialog.py`, `widgets/backup_dialog.py`, `widgets/help_dialog.py`, `tests/conftest.py`, `tests/test_layering.py`. Newer files (`userdirs.py`, `catalog/kicad_pcm.py`) are LF. Edit the CRLF files with the Edit tool only; a new module (`kicad_project.py`) is written LF like the newest modules. A whole-file rewrite of a CRLF file would show as a full-file diff.
- Foundation layering is mechanically tested (`tests/test_layering.py`): a new foundation module must be added to `ALLOWED` and imports only downward; no Qt in foundation modules.
- Plain-language UI rule (memory + UI-SPEC): "library lists" in prose; no field names, lock-file names or Python identifiers in user-facing text.
- Never put workstation paths in docs or tests (the pre-publish scan blocks the push): tests use `tmp_path`; this document uses `<KiCad config>/<version>`, `<project folder>`.
- Tests: `.\env\Scripts\python.exe -m pytest` quick run; a test that makes a real git repository must carry `@pytest.mark.slow`; every test has its own empty user folders and KiCad config; the skip budget (10) applies. Nothing in this phase needs git, so no slow marker.
- Commit docs/messages end with the Co-Authored-By trailer; never a `Claude-Session:` line.
- The D-26 wrong-checkout warning and the path-variable question stay untouched (UI-SPEC).

## Architectural Responsibility Map

The app is a single-process desktop app; the "tiers" are the app's own layers plus KiCad and the file system.

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Project judgement: resolve typed/picked text to a project state, global-folder test, several/none `.kicad_pro` | Foundation (new Qt-free `kicad_project.py`) | Widgets (show the state) | One resolver, so line A, the migration note and the writers cannot drift (UI-SPEC "one function resolves the state for both") |
| Lock-file read and "is this project open" judgement | Foundation (`kicad_project.py`, injectable `running=`) | `kicad_process` (process list) | Pure file + process-list logic; must be testable with no Qt and no real `tasklist` |
| Writing the project's lists, removed-row reporting, backups | Foundation (`table_generator.py`) | `fsutil` (atomic write, backups) | Already there (`write_tables`, `_merge_table`); only reporting changes |
| Shadowing intersection (project nicknames vs KiCad's global lists) | Foundation (`kicad_project.py`, reads via `kicad_files.lib_table`) | `library_scanner` (finds the global folder) | Reads two small files; no Qt |
| Which `<KiCad config>/<version>` folders count as "global" | Foundation (`library_scanner`, next to `find_kicad_config_dir`) | `userdirs` (scratch) | `newest_version_dirs(base)` already lists all versions; the base is computed inline today and must be exposed |
| Destination row, project line, model line, Browse dialog, recent list | Main window (`main_window.py`) | `settings` (history) | Orchestration only; calls the resolver off the GUI thread |
| Tick read-back on project change, Atomic_ default | Main window | Model objects (`selected`) | Existing pattern: model flags, then `_populate_tree` |
| Migration Result view's destination row | Widget (`migration_dialog.py`) | Main window (owns the project) | The dialog only shows and asks (existing `destination_changed` signal) |
| User Guide section | Widget (`help_dialog.py`) | CLAUDE.md | Text only |
| Opening the project in KiCad, KiCad's own library table UI | KiCad | - | Out of the app's reach; the app only refuses while the lock is live |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`os`, `pathlib`, `json`, `getpass`, `socket`) | CPython 3.14 (code stays 3.10+ importable) | Folder listing, `samefile`, lock-file JSON, user/host names | No dependency to vet; the whole phase is file and process logic |
| PySide6 | 6.12.0 (already pinned) | Combo, labels, `QFileDialog.getOpenFileName` | Already the project's GUI library; precedent `_pick_model_file` in `migration_dialog.py` |
| `kicad_files` / `sexpr` (in-repo) | - | Parse `sym-lib-table` / `fp-lib-table` for the shadowing check and tick read-back | The verbatim-preserving parser the writer already uses |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `kicad_process.kicad_running_strict` (in-repo) | - | Process list; `None` when it cannot be read | Only when a lock file exists or cannot be judged (D-05 fallback) |
| `widgets.background.run_in_background` (in-repo) | - | Off-GUI-thread folder check for line A and the recent list | Every disk touch that could wait on a network drive |
| `table_generator.capped_names` (in-repo) | - | Name lists, limit 5 | Every name list in this phase |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Own lock-file reader | `psutil` / a lock library | A dependency for ~40 lines; the lock is KiCad's private JSON format, no library knows it |
| `os.path.samefile` for the global-folder test | Lexical `normcase(abspath())` compare | Lexical misses junctions, symlinks and 8.3 names; use `samefile` in the write path and lexical only for the cheap display path (see Pitfall 3) |
| Reading KiCad's real config to find lists | Calling `kicad-cli` | Not needed; the app already finds the config folder |

**Installation:** none. No package is added.

**Version verification:** not applicable (no external package). KiCad itself: the source was read at tags 9.0.9, 10.0.0 and 10.0.8; the installed KiCad on the workstation reports 10.0.7 and 9.0.9 (file version of `kicad.exe`, read-only).

## Package Legitimacy Audit

No external packages are installed by this phase, so the audit does not apply.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| none | - | - | - | - | - | - |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** none

## Architecture Patterns

### System Architecture Diagram

```
 User input                                   Scan result (library model objects, .selected)
 ----------                                          |
 Browse (.kicad_pro file)  \                         |
 typed / pasted text        >--> _dest_path() --+    |
 recent item (Name (folder)) /   (item data or   |    |
                                  parsed text)   v    v
                              kicad_project.resolve(text, global_folders)   <-- off GUI thread (run_in_background)
                                   |  ProjectState: EMPTY | MISSING | GLOBAL | NOT_A_PROJECT | SEVERAL | PROJECT(name, folder)
                                   |
              +--------------------+---------------------------+
              v                                                v
   Line A (project line) + Generate         ticks read back for a PROJECT state:
   enabled/disabled + migration note         table_info(project/sym-lib-table, fp-lib-table).managed
                                             -> lib.selected ; no lists -> Atomic_ of Custom
                                             -> _select_linked_footprints ; split warning (D-08)

 Generate / Install Part / Migration Generate
        |
        v
  kicad_project.check_write(text, global_folders, running=kicad_running_strict)   <-- ONE shared check, returns Issue | None
        |   order: no folder -> missing -> global folder -> not a project / several -> (nothing ticked: caller) -> lock judgement
        |-- Issue --> caller logs it (and the Result view row); NOTHING written, no path-variable question
        v
  write_tables / add_library_entries (project folder)  --backup N--> atomic write of sym-lib-table, fp-lib-table
        |   merge keeps every non-managed row byte for byte; removed rows classified: unticked | gone
        v
  log: per-file lines, removed lines (unticked info / gone warning), split warning, success line,
       then shadowing line (global lists read via kicad_files.lib_table, nickname intersection)
        v
  existing D-26 checkout warning + path-variable question (only after a write)
```

### Recommended Project Structure
```
kicad_lib_manager/
├── kicad_project.py        # NEW foundation module (Qt-free): ProjectState, resolve(), is_global_folder(),
│                           #   lock_judgement(), check_write(), shadowed_names(), shared sentences
├── table_generator.py      # + WriteResult wrapper, MergeResult.gone, removed_unticked/removed_gone lines, writer guard
├── library_scanner.py      # + kicad_global_folders(base) next to find_kicad_config_dir
├── settings.py             # dest_history semantics only (key unchanged); an optional filter helper
├── main_window.py          # Destination row -> project row; shared check calls; tick read-back; text changes
├── widgets/migration_dialog.py   # DESTINATION_LABEL, notes by state, pick_project seam
├── widgets/backup_dialog.py      # one muted line for KiCad's global settings folder
└── widgets/help_dialog.py        # new first h3 on the generating page + edits
tests/
├── test_kicad_project.py   # NEW: states, global folder (samefile, junction), lock judgement table, shadow intersection
├── test_main_window_project.py   # NEW: Destination row, Generate sequence, read-back, refusals, shadow line
└── conftest.py             # + one helper that makes a project folder and seeds the history (see Pitfall 9)
```

### Pattern 1: One resolver, three consumers
**What:** `resolve(text, global_folders) -> ProjectState` is the only place that turns text into a project judgement. Line A, the migration note and the shared check all take the same `ProjectState`.
**When to use:** every surface that says "this is / is not a project".
**Example:**
```python
# Source: derived from UI-SPEC state table + CONTEXT D-02/D-03/D-04 (this repo); stdlib only
from dataclasses import dataclass
import os
from pathlib import Path

@dataclass(frozen=True)
class ProjectState:
    kind: str                 # "empty" | "missing" | "global" | "not_a_project" | "several" | "project"
    folder: Path | None = None
    name: str | None = None   # the .kicad_pro stem when kind == "project"
    names: tuple[str, ...] = ()   # the stems when kind == "several"

def _clean(text: str) -> str:
    # Explorer's "Copy as path" wraps the path in double quotes; strip one pair and whitespace
    t = text.strip()
    if len(t) >= 2 and t[0] == t[-1] == '"':
        t = t[1:-1].strip()
    return t

def list_projects(folder: Path) -> list[str]:
    """Stems of the .kicad_pro files directly in folder (case-insensitive, no recursion)."""
    found = []
    with os.scandir(folder) as it:
        for entry in it:
            n = entry.name
            if n.lower().endswith(".kicad_pro") and entry.is_file():
                found.append(n[: -len(".kicad_pro")])
    return sorted(found, key=str.casefold)
```

### Pattern 2: Decide the lock from the file first, the process list second
**What:** Look for `~*.kicad_pro.lck` in the project folder. No file: not open, no process spawned. A file: read at most 4 KiB, parse JSON, compare owner, and only then ask the process list. See the decision table below.
**When to use:** the project-open step of the shared check.

### Pattern 3: Wrapper instead of signature change
**What:** Add `write_project_tables(...) -> WriteResult(issues, sym_written, fp_written, removed_unticked, removed_gone)` that reuses the loop of `write_tables`; keep `write_tables(...) -> list[Issue]` as a thin wrapper returning `.issues`.
**Why:** `write_tables` has 15 direct test calls and `_merge_table` ~25; the success line needs the written counts `{s}` and `{f}`, which `list[Issue]` does not carry.

### Anti-Patterns to Avoid
- **Judging the global folder lexically in the write path.** A junction or symlink to `<KiCad config>/<version>` passes a string compare. Use `os.path.samefile` there (Pitfall 3).
- **Computing the "Generate enabled" state in one place only.** `_refresh_busy_controls` re-enables the button after every scan and catalog job (`control.setEnabled(not scan and not waiting)`); a "no project" condition set elsewhere is overwritten (Pitfall 5).
- **Running `tasklist` inline on every Generate.** Only run it when a lock file exists or cannot be read.
- **Deleting or touching the lock file.** The app writes nothing but the two lists and their backups; a stale lock is left for KiCad, which overrides it itself.
- **Showing the project name through rich text.** Labels use `Qt.TextFormat.PlainText`; `LogPanel` already escapes with `html.escape` (verified, `log_panel.py:39`).

## KiCad behaviour (the research flags, answered)

### 1. A project table wins over a global row of the same nickname

| Release | Evidence | Verbatim |
|---------|----------|----------|
| KiCad 9.0.9 | `common/lib_table_base.cpp:250-288` (`LIB_TABLE::findRow`) walks `cur = this` then `cur->m_fallBack`; `common/project.cpp:404-406`; `eeschema/project_sch.cpp:148-150` | `// Build a new project specific FP_LIB_TABLE with the global table as a fallback.` and `tbl = new SYMBOL_LIB_TABLE( &SYMBOL_LIB_TABLE::GetGlobalLibTable() );` and `// not found, search fall back table(s), if any` |
| KiCad 10.0.8 | `common/libraries/library_manager.cpp:775-847` (`LIBRARY_MANAGER::Rows`) | `tables = { std::views::all( m_tables ), std::views::all( m_projectTables ) };` (line 794) and `rows[ row.Nickname() ] = &row;` (line 833): global tables first, project tables second, the last row of a nickname wins |

`[VERIFIED: gitlab.com/kicad/code/kicad at tags 9.0.9 and 10.0.8, files and lines above]`. The user documentation says the same for older releases: [CITED: docs.kicad.org/7.0/es/pcbnew/pcbnew_footprints_and_libraries.html] "Libraries in the project table take precedence over libraries with the same name in the global table".

Two details for the shadowing warning and the writer:
- KiCad 9 `findRow` returns `nullptr` when the first row found is disabled and the caller asked for enabled rows (`// We found it, but it's disabled`): a **disabled project row hides the global row and loads nothing**. The app writes enabled rows only, so it does not hit this, but D-12's "enabled or disabled" applies to the global side: a disabled global Würth row and an enabled project row of the same nickname is a clash that resolves in the project's favour.
- Nicknames are compared exactly (`std::map<wxString,...>`/`m_rowsMap.count(aNickName)`): the intersection must not casefold. `[VERIFIED: common/lib_table_base.cpp:262-263 (9.0.9) and library_manager.cpp:833 (10.0.8)]`.

### 2. Where KiCad reads the project tables
KiCad 10 loads `sym-lib-table`, `fp-lib-table` and `design-block-lib-table` from the project directory: `LoadProjectTables( Pgm().GetSettingsManager().Prj().GetProjectDirectory(), aTablesToLoad )` (`library_manager.cpp:665-668`, 10.0.8), and `ProjectChanged()` (`:671-684`) reloads them when the project changes. The file names are `FILEEXT::SymbolLibraryTableFileName` etc.: `"fp-lib-table"`, `"sym-lib-table"`, `"design-block-lib-table"` (`common/wildcards_and_files_ext.cpp:219-221`, 10.0.8). A table file with no `(version ...)` header loads (`LIBRARY_TABLE::initFromIR` sets `m_version = std::nullopt` on a failed lexical cast, `common/libraries/library_table.cpp:148-152`); KiCad's own writer always emits `version 7` (`:197`). The tables are keyed on the project **directory**, so two `.kicad_pro` files in one folder share one pair of lists. `design-block-lib-table` exists per project in 9 and 10 (`FILEEXT::DesignBlockLibraryTableFileName` is also in 9.0.9); the app never writes it and Phase 18 leaves it alone. `[VERIFIED: files and lines above]`. `grep` of `library_manager.cpp` for a file watcher found none, so a table written while the project is open is not picked up until the project is reloaded; and KiCad's own table dialog would write its in-memory copy over the app's file: that is the reason for D-05. `[ASSUMED: negative grep of one file; not exhaustive]`

### 3. The project lock file
- **Name and place:** `<project folder>/~<stem>.kicad_pro.lck`. Built by `fn.SetName( FILEEXT::LockFilePrefix + fn.GetName() ); fn.SetExt( fn.GetExt() + '.' + FILEEXT::LockFileExtension );` with `LockFilePrefix = "~"` and `LockFileExtension = "lck"` (`include/lockfile.h:54-55` in 9.0.9 and 10.0.8; `common/wildcards_and_files_ext.cpp:126-127`). A stem with dots (`my.board`) gives `~my.board.kicad_pro.lck`, which `f"~{path.name}.lck"` reproduces. `[VERIFIED]`
- **Who creates it:** `SETTINGS_MANAGER::LoadProject` for every loader that sets a project active: `LOCKFILE lockFile( fullPath );` (`common/settings/settings_manager.cpp:1005`, 10.0.8; `:919`, 9.0.9) and `project->SetProjectLock( new LOCKFILE( std::move( lockFile ) ) );` (`:1083`, 10.0.8). The same function first normalises any `.kicad_sch` / `.kicad_pcb` / legacy path to the `.kicad_pro` name (`:990-995`: `path.SetExt( FILEEXT::ProjectFileExtension );`), so the project lock exists whether the user opened the project in the project manager or opened a schematic or board standalone. The manager also locks it in `KICAD_MANAGER_FRAME::ProjectChanged` (`kicad/kicad_manager_frame.cpp:1243-1281`). Editors additionally lock their own files (`~<name>.kicad_sch.lck`, `~<name>.kicad_pcb.lck`); the project lock is the one to read. `[VERIFIED]`
- **Content:** `{"username": "<wxGetUserId()>", "hostname": "<wxGetHostName()>"}`, written once with `wxFile::write_excl` (`lockfile.h:76`, `:88-92`, 10.0.8). **No process id, no timestamp.** On Windows `wxGetHostName` is `GetComputerName` and `wxGetUserId` is `GetUserName` (`src/msw/utils.cpp:146-151` and `:244-248`, wxWidgets 3.2.8). `[VERIFIED]`
- **No lock when the folder is not writable:** `if( !fn.IsDirWritable() ) { ... m_status = true; m_removeOnRelease = false; return; }` (`lockfile.h:57-63`). A read-only folder cannot be written by the app either. `[VERIFIED]`
- **Removal:** only on a clean release: `if( m_fileCreated && checkUserAndHost() ) { if( m_removeOnRelease ) wxRemoveFile( m_lockFilename ); ...` (`lockfile.h:163-172`). Not an OS lock: **a crash, a kill or a power loss leaves the file behind.** `[VERIFIED]`
- **How KiCad treats a stale lock:** when it finds an existing lock for a project it is opening, `if( !lockFile.Valid() && lockFile.IsLockedByMe() ) { if( !Pgm().SingleInstance()->IsAnotherRunning() ) lockFile.OverrideLock(); }`, otherwise it asks the user "Project '%s' is already open by '%s' at '%s'." (`kicad_manager_frame.cpp:927-960`, 10.0.8). `IsLockedByMe()` is user **and** host equal (`lockfile.h:236-244`). So: same owner and no KiCad running means stale and is taken over silently; any other owner or a running KiCad means "open". `[VERIFIED]`
- **9.0.9 vs 10.0.x differences that matter:** the file name, content and rule are identical. 10.0.8 additionally tolerates an empty or corrupt lock file (cloud sync): the owner becomes empty and `IsLockedByMe()` returns true for an empty owner (`lockfile.h:236-244` comment "Empty owner means the lock file could not be parsed ... treat it as reclaimable"); 10.0.0 and 9.0.9 throw on parse. The installed KiCad on the workstation is 10.0.7; its header was not read (only 10.0.0 and 10.0.8), so the 10.0.7 behaviour is `[ASSUMED]` to lie between them.
- **KiCad `master` (10.99 / 11 development) is different:** an OS-held lock with a random token (`LockPathFor`, `m_token`, `Inspect()`; `include/lockfile.h` on `master`, read 2026-12-01). A leftover lock file there is not proof of an open project and the file may carry a `token` field. The conservative rule below (lock file present and KiCad running means refuse) is correct for both. Not needed for Phase 18; do not rely on it. `[CITED: master, volatile]`

### 4. Lock-file judgement: the recommended decision table
Input: the folder, the process list function, the current user and host. Output: `None` (go) or an `Issue`.

| # | Lock file `~*.kicad_pro.lck` in the folder | Owner (JSON) | KiCad process list | Result | UI-SPEC sentence |
|---|-------------------------------------------|--------------|--------------------|--------|------------------|
| 1 | none | - | not consulted | go | - |
| 2 | exists, read fails (permission, vanished, over 4 KiB) | - | `kicad_running_strict()` | `None` result: refuse (`generate.project_open_unknown`); names: refuse with names; `[]`: go | "The app could not check ..." / "KiCad is open ({names}), and the app cannot tell ..." |
| 3 | exists, not valid JSON or no `username`/`hostname` | unknown | as row 2 | as row 2 | as row 2 |
| 4 | exists, valid | other user or other host | not consulted | refuse (`generate.project_open`): it is open somewhere else (shared or synced folder); closing KiCad here cannot fix it | "Close this project in KiCad first: ..." |
| 5 | exists, valid | this user and this host | names | refuse (`generate.project_open`) | "Close this project in KiCad first: ..." |
| 6 | exists, valid | this user and this host | `[]` | go: a stale lock from a crash, which KiCad itself overrides (rule above); do not delete it | - |
| 7 | exists, valid | this user and this host | `None` (process list unreadable) | refuse (`generate.project_open_unknown`) | "The app could not check ..." |

Notes:
- Row 2/3 are the D-05 fallback "if the lock file cannot be judged, use the strict check". Row 7 is "a check that cannot be made refuses".
- Compare the user and host **case-insensitively**; host: accept either `socket.gethostname()` or `os.environ.get("COMPUTERNAME")` (the NetBIOS name `GetComputerName` returns; DNS and NetBIOS names differ in case and length). User: `getpass.getuser()`. The wx side is verified; that Python's names equal the wx ones on every machine is `[ASSUMED]` (A1). The failure of that assumption is "a stale lock is judged as open elsewhere", a false refusal that goes away when the lock is removed by hand: say so in the log sentence? The UI-SPEC sentence is fixed; keep row 4's text and put the detail in the User Guide section (see Open Question 3).
- Several `.kicad_pro` in one folder: match `~*.kicad_pro.lck` (any), not only the stem of one project; the tables are per folder, so a lock of any project in the folder counts.
- A read of the lock is one small file read inline (the write beside it is inline too). The process list (`tasklist`, 5 s timeout) only runs in rows 2, 3, 5, 6, 7.
- Time of check to time of use: KiCad can open the project between the check and the write (milliseconds); accepted, and the atomic replace keeps the file whole either way.

### 5. Other things KiCad does with project lists that the planner should know
- KiCad creates a project table in memory when it needs one (`createEmptyTable`, `library_manager.cpp:289-306`) and writes it only when the user edits it in its library table dialog. A project can therefore have no list files at all (D-07's "no lists yet" case).
- KiCad's table editor rewrites the whole file in its own format (`version 7`) and keeps unknown rows; the app's merge already preserves rows it did not write.
- KiCad expands `${KICAD_LIB_GITHUB}` from its own path-variable settings, the same for global and project rows (`ExpandURI` / `ExpandEnvVarSubstitutions( ..., &aProject )`, `library_manager.cpp:991-995`), which is what makes D-09 portable.

## Code map: every place this phase touches (all `[VERIFIED: read this session]`)

### Destination plumbing in `main_window.py` (CRLF; Edit tool only)
| Item | Lines | What it does today |
|------|-------|--------------------|
| `_NO_DEST_TEXT` | 110 | `"No destination folder set; library tables not changed"` |
| `_NO_DEST_CHOOSER_TEXT` | 114 | `"No destination folder set; the Atomic_ libraries were not pinned in KiCad"` (Pin Atomic Libraries; not in UI-SPEC, see Open Question 5) |
| toolbar label and combo | 942-950 | `toolbar.addWidget(QLabel("Destination:"))`; combo editable, min width 300; `textActivated` and `editingFinished` call `_on_dest_changed`; `editingFinished` also calls `_keep_typed_destination` |
| `_set_dest_items` | 1254-1270 | filters history by `Path(entry).is_dir()` (sync unless `check_exists=False`); `if not items: items = [str(self._root)]` (line 1265): **the library-folder fallback D-06 removes** |
| `_prune_dest_items` / `_on_dest_existence` | 1272-1306 | worker `{entry: Path(entry).is_dir()}`; keeps a typed text that is no item; `kept = [str(self._root)]` when empty (also a fallback to remove) |
| `_keep_typed_destination` | 1308-1322 | inserts typed text as item 0 when it matches no item |
| `_dest_path` | 1367-1370 | `text = self._dest_combo.currentText().strip(); return Path(text) if text else None` |
| `_log_existing_tables` | 1372-1390 | logs `Existing {name} found at {dest} (... managed) - external entries will be preserved on generate` via `table_info` |
| folder switch rule | 1138-1165 | `follow = not dest_text or same_spelling(dest_text, self._root)` then `_set_dest_items(add_dest_to_history(str(path)), check_exists=False)` + `_prune_dest_items()`; **D-06 removes the whole `follow` branch** |
| `_refresh_busy_controls` | 1397-1431 | `control.setEnabled(not scan and not waiting)` for `_act_generate` / `_generate_btn`; saves and restores tooltips in `_saved_tips` while the catalog works |
| `_on_scan_finished` | 1631-1706 | `if startup: self._apply_existing_selection(result) else: self._reapply_selection(previous, result)`; `_startup_pending` is set to True by a folder switch |
| `_apply_existing_selection` | 1796-1832 | reads `table_info(dest / name).managed` for both tables, ticks by `rel_path`, logs `Pre-selected {n} symbol and {m} footprint libraries from existing tables at {dest}`; **returns silently with no lists** (the "Atomic_ default" is new) |
| `_select_linked_footprints` | 1765-1794 | additive, per source, startup only |
| `_select_atomic_libraries` | 2237-2260 | ticks `source == OWN_DIR and is_atomic(...)`; used by the migration; reusable for D-07's default (it only ticks, it never clears) |
| Install Part tables step | 1895-1985 | `dest = self._dest_path()`; blank -> `_NO_DEST_TEXT`; not a folder -> `Destination folder does not exist: {dest}`; `new_library` calls `add_library_entries(... add_missing default True)`, an existing library `add_missing=False`; ends with `self._sync_path_vars()` for a new library |
| `_tables_outcome` | 1992-2020 | the "Library tables" row text and severity from the Issues (`table.entries_added`, `table.entry_added`, `table.entry_updated`, `table.already_listed`, `table.path_clash`, `table.external_clash`) |
| `_on_setup_chooser` | 2592-2600 | **a fourth consumer of the Destination**: `if self._dest_path() is None: ... _NO_DEST_CHOOSER_TEXT`; `sync_kicad_chooser(self._root, self._dest_path(), ...)` reads the Atomic_ names from that folder's tables (`kicad_setup.chooser_tables`, `kicad_setup.py:57-97`). Read-only; D-02 does not list it among the refused writes |
| `_open_migration` / `_mirror_destination` / `_on_migration_destination_changed` | 2192-2216 | passes `self._dest_combo.currentText().strip()` to `dialog.set_destination`; `destination_changed` goes to `_use_destination(folder)` |
| `_generate_outcome` | 2679-2692 | result line for the migration: `generate.no_destination` / `generate.nothing_selected` are WARNING; `table.written` gives `Library tables written to {dest}`; `table.unchanged` gives `The library tables in {dest} were already up to date` |
| `_run_migration_generate` | 2694-2710 | `if any(issue.code == "table.stale_managed" ...)` logs `The old library names were removed from the tables; ...`; **follows any rename of that code** |
| `_on_generate` | 2712-2759 | no-scan error; `generate.no_destination`; `generate.destination_missing`; `generate.nothing_selected`; info `Generating tables ({n} symbols, {m} footprints)...`; `write_tables(...)`; `_check_checkout("generate")`; `_sync_path_vars()` (called even when a table write failed); `self._set_dest_items(add_dest_to_history(str(dest)))`; returns the Issues |
| `_generate_stop` | 2761-2764 | logs one Issue, returns `[issue]` (the refusal path to reuse) |
| `_on_rescan` | 2766-2769 | `self._log_existing_tables(self._dest_path())` |
| `_on_restore_backup` | 2771-2777 | `BackupDialog(str(dest) if dest is not None else "", parent=self)` then `restore_backup_pair(...)` |
| `_on_browse_dest` / `_use_destination` / `_on_dest_changed` | 2797-2812 | `QFileDialog.getExistingDirectory`; `_use_destination(folder: str)` = history + box + log existing tables (**keep this name and signature**: `tests/test_main_window_root.py:264` calls it) |
| catalog `generate_requested` | 2830 | `lambda: self._on_generate()`: the catalog result line's Generate button runs the same checks |

### `table_generator.py` (CRLF, like most older package files: see "Line endings" below)
| Item | Lines | Notes |
|------|-------|-------|
| `_MANAGED_MARKER` | 14 | `_MANAGED_MARKER = f"${{{ENV_VAR}}}/"` with `ENV_VAR = "KICAD_LIB_GITHUB"` (13) |
| `capped_names` | 26-31 | `shown = ", ".join(names[:limit])`; `" and {n} more"` |
| `MergeResult` | 111-124 | `__slots__ = ("content", "preserved", "added", "removed", "issues", "moved")`; **no `gone`** |
| `_merge_table` removal classification | 264-278 | per managed entry not moved: `tail not in scanned_paths` gives Issue `table.stale_managed` (WARNING, one per entry, text `{filename}: removed stale entry '{name}' ({uri}); that library no longer exists in the repo (the backup still has it)`); `tail in scanned_paths` but `tail not in generated_paths` gives `removed.append(entry.name)` ("unticked", but also true for a selected library blocked by `table.external_clash`) |
| `write_tables` | 331-405 | `dest_folder.mkdir(parents=True, exist_ok=True)` (line 337: **creates the folder**; harmless once the shared check has run, but the writer must not be the thing that creates a "project"); backups through `fsutil.backup_file(path, path.parent, number=backup_number)`; issues `table.unchanged`, `table.backed_up`, `table.written`, `table.moved`, `table.removed` (`Removed from {filename} (deselected): {names}`) |
| `add_library_entries` | 525-576 | `if not dest_folder.is_dir(): ... "table.dest_missing", f"Destination folder does not exist: {dest_folder}"`; "never creates the destination folder (D-17)"; `_add_entry` **creates the table file** when it is missing and `add_missing` is true (line 437-447) |
| `_next_backup_number` | 316-328 | backups `sym-lib-table_backup_N` / `fp-lib-table_backup_N` are written **into the project folder**, never pruned |
| `table_info` / `TableInfo` | 636-656 | `TableInfo(entry_count, managed: frozenset[str])`: managed = URI tails (rel_paths) only, not nicknames |

### Other
- `settings.py:16` `_MAX_DEST_HISTORY = 10`; `load_dest_history` (162-167) and `add_dest_to_history(path: str)` (170-179) take and store strings; key `"dest_history"`.
- `kicad_process.py:15-17` `_KICAD_PROCESSES = frozenset({"kicad", "eeschema", "pcbnew", "pl_editor", "gerbview", "pcb_calculator"})`; `kicad_running_strict` (21) returns `None` for an unreadable list, sorted names otherwise; `kicad-cli` is deliberately absent.
- `library_scanner.py:55-66` `newest_version_dirs(parent)` lists **all** version folders newest first; `:69-90` `find_kicad_config_dir(base)` returns only the newest and computes the base inline (`userdirs.kicad_config_base()` first, else `%APPDATA%/kicad`, `~/Library/Preferences/kicad`, `~/.config/kicad`). **It does not honour `KICAD_CONFIG_HOME`, which KiCad itself does** (`common/paths.cpp:652`, 10.0.8: `wxGetEnv( wxT( "KICAD_CONFIG_HOME" ), &envstr )`).
- `userdirs.py:36-38` `kicad_config_base()` returns `<scratch>/kicad` while the scratch switch is set.
- `main_window.py:102` `CHECKOUT_CONFIG_BASE: Path | None = None`: the module-level seam tests patch to point at a synthetic KiCad config (used by `find_kicad_config_dir(config_base=...)` callers). The global-folder lookup must use the same seam, or no window test can build a "global folder" case.
- `widgets/migration_dialog.py:115-122`: `DESTINATION_LABEL = "Library tables go to:"`, `BROWSE_TEXT = "Browse..."`, `NO_DESTINATION_NOTE = "No destination folder is set. Press Browse... to choose the folder for the library tables."`, `MISSING_DESTINATION_NOTE = "This folder does not exist. Press Browse... to choose another one."`, `NEXT_STEPS_TEXT`; `_pick_destination_folder` (175-180) is the replaceable `pick_destination` field of the core (302); `set_destination(text)` (1808-1820) decides the note with `Path(text).is_dir()` **on the GUI thread**; `_on_browse_destination` (1833-1836) emits `destination_changed(folder)`. The precedent for a replaceable file dialog is `_pick_model_file` (164-172): `path, _selected_filter = QFileDialog.getOpenFileName(parent, "Add 3D model", str(Path.home()), "3D models (*.step *.stp *.wrl)")`.
- `widgets/backup_dialog.py:12-99`: `BackupDialog(default_folder: str = "", parent=None)`; an editable folder box plus Browse; `_scan` runs `folder.exists()` and `iterdir` on the GUI thread already.
- `widgets/help_dialog.py`: `HELP_PAGES["generating"]` (316-363) has `<ol>` with the Destination step (320-321), the bullet `With an empty Destination box nothing is written, and the log says so` (342), the Pin paragraph `listed in the tables of the Destination folder` (354), h3s `What happens` and `Pin Atomic libraries in KiCad`; `library_folder` page sentence 155-158; `importing` page `With an empty Destination box no table is written` (564); `migrating` page uses `DESTINATION_LABEL` and `Destination box` (883); `restoring` page step `defaults to the destination` (904). Section numbers are generated from the h3 order (`page_sections`, `_H3_RE`); `rg "4\.3\."` over tests and package found no pinned `4.3.n` number.
- `tests/test_layering.py`: `ALLOWED` maps each foundation module to its allowed relative imports (e.g. `"table_generator": {"collection", "fsutil", "kicad_files", "models", "sexpr"}`, `"kicad_setup": {"fsutil", "kicad_files", "kicad_process", "library_scanner", "models", "collection"}`) and `_CODE` imports every foundation module to prove no Qt is loaded; a new module must be added to both.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Preserving rows the app did not write | A new table writer | `_merge_table` / `write_tables` (verbatim-preserving, `Edit` splices) | Already handles `(version 7)`, flags, carried fields, `${KIPRJMOD}` rows, CRLF, BOM |
| Atomic file replace and numbered backups | `open(...).write` | `fsutil.atomic_write_text`, `fsutil.backup_file` | Same-folder temp file, `os.replace` with retry on a held lock, read-only check |
| Reading a lib table | Regex over the text | `kicad_files.load` + `lib_table(root).entries` (`LibEntry.name`, `.uri`, `.flags`) | Used by the writer and by `table_info`; handles quoting |
| Process list | `subprocess` of your own | `kicad_process.kicad_running_strict` (injected as `running=`) | Single place that starts a child process is `procs`; `None` for "cannot tell" is already the contract |
| Off-thread folder checks | `QThread` subclass | `widgets.background.run_in_background` | The pattern `_prune_dest_items` already uses; newest-answer-only discipline exists |
| Name lists in log lines | `", ".join(...)` | `capped_names(names, 5)` | UI-SPEC: limit 5 everywhere in this phase |
| Middle-elided folder label | A second elision widget | `ElidedLabel` (`widgets/import_result.py`) | UI-SPEC says do not write a second |
| A KiCad lock library | Anything | A 40-line reader of one JSON object | The format is KiCad's private one |
| Deciding "same folder" | `str.lower()` comparisons | `os.path.samefile` (with `OSError` handled) | Junctions, symlinks, 8.3 names, case |

**Key insight:** every hard part (merge, backup, parse, process list, background task) already exists; the phase is judgement, wording and wiring, and the risk is in wiring (the busy-control override, the history semantics, the many tests).

## Runtime State Inventory

This is not a rename phase, but the meaning of one stored value changes, so the five categories are answered.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `QSettings` key `dest_history` (list of folder strings) holds old Destinations: library folders, KiCad's global settings folder, throwaway folders. Per-project nothing else is stored (ticks come from the project's own lists) | Code edit on read: drop entries that are not projects silently (never logged); no data migration |
| Live service config | None - verified: no external service is configured with a Destination | None |
| OS-registered state | None - verified: nothing registers the Destination | None |
| Secrets/env vars | `KICAD_LIB_GITHUB` appears in every row (D-09, unchanged); `KICAD_CONFIG_HOME` is read by KiCad and set by the scratch switch and the test fixture, the app's lookup ignores it | Decide whether the global-folder test also honours it (Open Question 4) |
| Build artifacts / installed packages | None - verified: pure source change | None |

Also existing on the owner's disk and outside the app's reach: the old `Atomic_`/Würth/`ThirdParty` rows in KiCad's global lists (D-01 leaves them) and `sym-lib-table_backup_N` files left in whatever folder was the Destination before (never touched).

## Common Pitfalls

### Pitfall 1: The "no project" state is overwritten by the busy-control refresh
**What goes wrong:** Generate is disabled with `Pick a KiCad project`, then a scan ends and `_refresh_busy_controls` runs `setEnabled(not scan and not waiting)`: the button is enabled again with no project, or the tooltip of a catalog wait is restored over the project tooltip.
**Why it happens:** that function is "the one list" and is called from `_set_scan_running`, catalog start/finish and more.
**How to avoid:** add the "no project in the box" condition inside `_refresh_busy_controls` (a third term next to `scan` and `waiting`), and give the tooltip/status-tip order UI-SPEC states (busy reasons win; `Pick a KiCad project` shows when only the project disables it). Re-run the refresh when the box changes.
**Warning signs:** a test that empties the box, runs a scan to the end, and asserts `_generate_btn.isEnabled() is False`.

### Pitfall 2: `dest_history` entries read as "projects" with a disk touch per entry on the GUI thread
**What goes wrong:** showing `Name (folder)` needs the `.kicad_pro` stem, which needs a folder listing per history entry. At construction `_set_dest_items` already does `Path(entry).is_dir()` synchronously for up to 10 entries; a dead network drive stalls the window (the folder-switch code explicitly avoids this, WR-08).
**How to avoid:** at start, accept up to 10 `os.scandir` calls (same exposure as today's `is_dir`) **or** show the entries unresolved and let the worker fill the names; whichever, a typed or switched-to folder must resolve off the thread (UI-SPEC: line A "Checking the folder..."). Resolve `{folder: names}` in the existing `_prune_dest_items` worker. See Open Question 1 on what the history stores.
**Warning signs:** the window constructor blocks in `scandir`; a test that points a history entry at a path that hangs.

### Pitfall 3: The global-folder test is bypassed by a junction, a symlink, a short name or a case difference
**What goes wrong:** the user types a path that resolves to `<KiCad config>/<version>`; a string compare says "not global" and the writer rewrites KiCad's global lists, which is exactly what TBL-03 forbids.
**How to avoid:** in the write path (Generate, Install Part, migration Generate) compare with `os.path.samefile(folder, candidate)` against every version-named child of the KiCad config base (all of `7.0`, `8.0`, `9.0`, `10.0` exist on the workstation, not only the newest), the scratch base while the switch is set, and `KICAD_CONFIG_HOME` when set; treat `OSError` from `samefile` (a candidate vanished) as "not the same". Add a second, content-based rule: a folder that holds `kicad_common.json` is KiCad's settings folder, whatever its path (a project folder never does; the scratch rehearsal puts one in `kicad/<version>/`). Use the cheap lexical form only for the line-A display and the history filter. Put the content rule in the table writer as a guard as well (below).
**Warning signs:** a test that creates a junction/symlink to the global folder and still writes.

### Pitfall 4: A hand-typed path is not a clean path
**What goes wrong:** Explorer's "Copy as path" pastes `"<path>"` with quotes; a path to the `.kicad_pro` file itself; a relative path (resolved against the working directory by `Path(...)`); trailing spaces/dots, `..` segments, `\\?\` prefixes, an NTFS stream `x.kicad_pro:stream`, a device name.
**How to avoid:** one `_clean(text)` in the resolver: strip whitespace and one pair of double quotes; require an absolute path (a relative path is "folder does not exist"); if the text names an existing file with suffix `.kicad_pro` (case-insensitive) use its folder; otherwise require `is_dir()`; list with `os.scandir` and match names by `lower().endswith(".kicad_pro")` and `entry.is_file()` (so `.kicad_pro` directories, `x.kicad_pro-bak` and `~x.kicad_pro.lck` never count). A path longer than the path-length warning still works: `os.scandir` handles it on Python 3.14.
**Warning signs:** a project folder containing `foo.kicad_pro-bak` or a lock file reported as a second project.

### Pitfall 5: Several `.kicad_pro` in one folder breaks the "Browse picks a file" promise after a restart
**What goes wrong:** UI-SPEC accepts a `.kicad_pro` path as a project (the file is unambiguous) but the history stores the **folder** and refuses a folder with several projects: Browse works today and the same entry reads "several" after a restart. KiCad's tables belong to the folder, so two projects in one folder share them.
**How to avoid:** make the rule consistent and tell the user: either (a) the history stores the `.kicad_pro` path (see Open Question 1), or (b) the folder is the project and several files in it are always refused with the names, including after Browse. Recommendation (a) for the stored value with a folder fallback when the file is gone; the folder rule for the lock check (any `~*.kicad_pro.lck`) either way.
**Warning signs:** a test that picks one of two `.kicad_pro` files, restarts, and gets a different state.

### Pitfall 6: Install Part into a project with no lists creates a one-row list
**What goes wrong:** `_add_entry` writes a fresh table containing only the new library when the file does not exist and `add_missing` is true (`table_generator.py:437-447`). In a project that has no lists, the install makes a list of one library. The next pick of that project reads the ticks back from that file (D-07), so only that library is ticked, instead of the "all Atomic_ libraries" default a list-less project gets.
**How to avoid:** decide, and test, one of: leave as is and say so in the User Guide; or have Install Part into a list-less project seed from the same default as D-07 (more code, not in CONTEXT). Flagged as Open Question 2; do not leave it undecided in the plan.
**Warning signs:** a project that "loses" its Atomic_ libraries after the first install.

### Pitfall 7: A project copied to another computer or collection loses rows at the next Generate
**What goes wrong:** D-10 removes every managed row whose library is not in **this** collection's scan (`tail not in scanned_paths`), e.g. a `ThirdParty/...` row for a catalog library not installed on this computer. That is the design (TBL-05), and the log line says `Parts from them stop loading in this project`.
**How to avoid:** nothing to avoid; keep the backup-before-write and name the libraries (capped at 5, so the log names five and counts the rest: keep the full list reachable in the backup). Mention it in the User Guide's "Moving an old project over".

### Pitfall 8: The migration relies on the code `table.stale_managed`
**What goes wrong:** UI-SPEC splits the removed-row log into `table.removed_unticked` / `table.removed_gone` (planner may rename). `_run_migration_generate` logs `The old library names were removed from the tables; ...` when it sees `table.stale_managed`; `test_main_window_migration.py:286` asserts the per-entry text `removed stale entry 'IC_LDO_TI'`. Rename one and not the other and the migration note silently disappears.
**How to avoid:** keep `table.stale_managed` as the merge-level Issue (so `tests/test_table_merge.py` lines 278-285, 416, 462, 471 stay green) and have `write_project_tables` convert it into the aggregated `table.removed_gone`; switch the migration condition to the new code in the same task. Update the migration line to say `library lists`.

### Pitfall 9: Nine window fixtures assume the Destination defaults to the library folder
**What goes wrong:** `make_window` fixtures in `test_checkout_warning.py`, `test_main_window.py`, `test_main_window_addons.py`, `test_main_window_catalog.py`, `test_main_window_catalog_jobs.py`, `test_main_window_chooser.py` (comment: "The Destination box defaults to the library folder passed to MainWindow when no history exists"), `test_main_window_import.py`, `test_main_window_migration.py` and `test_main_window_root.py` all build `MainWindow(repo)` and many tests then press Generate or install into `repo`. After D-06 the box is empty and every such test is refused.
**How to avoid:** one shared helper in `tests/conftest.py` (for example `make_project(folder, name="proj")` that writes `<name>.kicad_pro`, and a seed of `settings.add_dest_to_history(str(folder))`), called by each fixture before `MainWindow(...)` is built, with the project folder equal to the old default so existing assertions about `repo / "sym-lib-table"` keep working. Also stub the process check and the lock reader in the shared window helper: a real `tasklist` call must never run in tests (a real KiCad open on the owner's machine would fail the suite).
**Warning signs:** dozens of tests failing with the refusal text instead of their own assertion.

### Pitfall 10: Backups pile up in the user's project folder
**What goes wrong:** `sym-lib-table_backup_N` and `fp-lib-table_backup_N` are written next to the project's files, numbered up, never pruned; a git-tracked project shows them as untracked files.
**How to avoid:** CONTEXT fixes "a backup of the list is made first, as today". Do not change it; say in the User Guide that the numbered backup files sit in the project folder and Restore Backup lists them (and optionally that `*_backup_*` can go in the project's ignore file). Not a blocker.

### Pitfall 11: `QComboBox` text vs data
**What goes wrong:** items display `Name (folder)` but `currentText()` is also what a user can edit; `textActivated` passes text, not the index; `_keep_typed_destination` inserts typed text as an item with no data; the migration view mirrors `currentText()`.
**How to avoid:** `_dest_path()` maps the text to a folder only when `itemText(currentIndex()) == currentText()` (use `itemData(UserRole)`), otherwise treats the text as a path; after a typed folder resolves to a project, replace the typed item with the display item; mirror the resolved display text to the migration view, not raw `currentText()`. Keep `blockSignals` pairs.

### Pitfall 12: Success counts the UI-SPEC wants are not in `write_tables`'s result
`{s}` and `{f}` are "the libraries now managed in the project's lists (ticked and written)". `write_tables` returns `list[Issue]` whose `table.written` text says `added {n} from selection`. Return counts from the wrapper (Pattern 3) instead of parsing text. Note `_merge_table` counts `len(generated)` = selected minus those blocked by an external row of the same nickname (`table.external_clash`).

## Code Examples

### The shared check (shape; wording from UI-SPEC "Refusals", codes are the planner's)
```python
# Source: this repo's UI-SPEC refusal table + the lock decision table above; stdlib only
def check_write(text: str, *, global_folders, running, user, host) -> Issue | None:
    state = resolve(text, global_folders)
    if state.kind == "empty":
        return Issue(Severity.WARNING, "generate.no_destination",
                     "No KiCad project picked, so the library lists were not changed. "
                     "Press Browse... and pick a project.")
    if state.kind == "missing":
        return Issue(Severity.ERROR, "generate.destination_missing",
                     f"The folder {state.folder} does not exist. Press Browse... and pick a KiCad project.")
    if state.kind == "global":
        return Issue(Severity.ERROR, "generate.global_folder",
                     "KiCad's global library lists are not written. Pick a KiCad project.")
    if state.kind == "not_a_project":
        return Issue(Severity.ERROR, "generate.not_a_project",
                     "This folder is not a KiCad project (no .kicad_pro). Pick a project.")
    if state.kind == "several":
        names = capped_names(list(state.names), 5)
        return Issue(Severity.ERROR, "generate.several_projects",
                     f"This folder holds several KiCad projects: {names}. "
                     "Press Browse... and pick the one you mean.")
    return judge_lock(state.folder, running=running, user=user, host=host)  # None or an Issue
```

### The lock reader (shape)
```python
# Source: KiCad include/lockfile.h (10.0.8) lines 54-55, 88-92; defensive reading is this phase's own
import json, os
_MAX_LOCK = 4096

def read_lock(path: str):
    """(username, hostname) | None for an unreadable or malformed lock; never raises."""
    try:
        with open(path, "rb") as f:
            raw = f.read(_MAX_LOCK + 1)
        if len(raw) > _MAX_LOCK:
            return None
        data = json.loads(raw.decode("utf-8"))
        user, host = data["username"], data["hostname"]
        if isinstance(user, str) and isinstance(host, str):
            return user, host
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None

def lock_files(folder) -> list[str]:
    with os.scandir(folder) as it:
        return [e.path for e in it
                if e.name.startswith("~") and e.name.lower().endswith(".kicad_pro.lck") and e.is_file()]
```

### Shadowing intersection (D-12)
```python
# Source: kicad_files.lib_table / LibEntry (kicad_files.py:49-59, 715-728) used as the writer uses them
def global_nicknames(table_path) -> set[str]:
    loaded = kicad_files.load(table_path)            # Issue on failure -> treat as empty, no warning
    if isinstance(loaded, Issue):
        return set()
    table = kicad_files.lib_table(loaded.root)
    return {e.name for e in table.entries if e.name} if table else set()   # enabled or disabled: both count

def shadowed(sym_ticked, fp_ticked, config_dir) -> list[str]:
    sym = global_nicknames(config_dir / "sym-lib-table") & {lib.nickname for lib in sym_ticked}
    fp = global_nicknames(config_dir / "fp-lib-table") & {lib.nickname for lib in fp_ticked}
    return sorted(sym | fp, key=str.casefold)         # distinct nicknames; {n} = len(result)
```

### The Browse seam (replaceable like `pick_destination`)
```python
# Source: precedent _pick_model_file in widgets/migration_dialog.py:164-172
def _pick_project_file(parent, start) -> str:
    path, _selected_filter = QFileDialog.getOpenFileName(
        parent, "Pick a KiCad project", start, "KiCad projects (*.kicad_pro)")
    return path
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Generate writes KiCad's global lists (and any folder) | Generate writes only the picked project's lists; global rows are left and warned about | This phase (owner D5, 2026-11-22; D-01) | Existing projects keep working; the owner sees a shadowing line until the old rows are cleaned up later |
| KiCad 9 chained `LIB_TABLE` objects (project, fallback global) | KiCad 10 `LIBRARY_MANAGER::Rows` merges global then project tables, last wins | KiCad 10 (library manager refactor) | Same observable precedence; the app reads files, not KiCad's objects |
| Project lock: a single lock in the settings manager (9.0.9, `m_project_lock`) | Per project lock object (`project->SetProjectLock`, 10.0.8) | KiCad 10 | Same file name and content |
| `master` lock | OS-held lock with a token (`Inspect()`), development only | after 10.0.x | Do not rely on lock-file presence alone for future KiCad; the rule "lock present and KiCad running means refuse" stays safe |

**Deprecated/outdated:**
- PITFALLS.md Pitfall 23's "global as default and only automatic mode" is overridden by the owner's D5 and D-01 (CONTEXT says so).
- PITFALLS.md Pitfall 24 guessed `~<project>.kicad_pro.lck`: confirmed (this research).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Python's `getpass.getuser()` and `socket.gethostname()` / `COMPUTERNAME` equal what `wxGetUserId` / `wxGetHostName` write on every machine (the wx side is verified: `GetUserName`, `GetComputerName`) | Lock-file judgement | A stale lock of this user is judged "open elsewhere" and Generate refuses until the lock is deleted by hand; mitigate by case-insensitive compare and by testing the owner's machine once |
| A2 | KiCad 6, 7 and 8 name and fill the project lock the same way as 9.0.9 / 10.0.x (read: 9.0.9, 10.0.0, 10.0.8 only) | KiCad behaviour 3 | The app misses an open project of an older KiCad; the process-list fallback still catches a running KiCad only on rows 2/3/5-7 |
| A3 | The installed 10.0.7 behaves like 10.0.0 / 10.0.8 for the lock (only the corrupt-lock tolerance differs between those two) | KiCad behaviour 3 | Row 3 (corrupt lock) judged slightly differently by KiCad than by the app; harmless, the app is the more conservative |
| A4 | KiCad has no file watcher on project tables, so an external write is not seen until the project reloads (negative grep of one file) | KiCad behaviour 2 | The risk reasoning for D-05 changes only if KiCad did reload; D-05 refuses either way |
| A5 | "Split pair" means: a footprint library in the project's list for which at least one symbol library of the collection links to it, but none of those symbol libraries is in the project's symbol list. A footprint library no symbol links to at all is not a split | Architecture / D-08 | A standalone footprint library is warned about wrongly (too noisy) or a real split is missed |
| A6 | (Superseded in revision 1: Open Question 6 resolved to every version folder.) The shadowing check reads only the newest `<KiCad config>/<version>` global lists (consistent with D-41/D-42 "newest KiCad only"); the owner also has 7.0, 8.0 and 9.0 config folders | Shadow check | A project opened in KiCad 9 still shows global rows the warning never named; D-02's refusal must cover all version folders regardless |
| A7 | `QFileDialog.getOpenFileName(parent, title, start, "KiCad projects (*.kicad_pro)")` returns a `(path, filter)` pair on PySide6 6.12 as the existing `_pick_model_file` does | Code examples | None; same API as the repo's existing call |
| A8 | `os.path.samefile` and `os.scandir` handle long (>260) Windows paths on CPython 3.14 | Pitfalls 3, 4 | A very deep project path reads as "does not exist" |

## Open Questions (RESOLVED)

1. **What does `dest_history` store: the project folder or the `.kicad_pro` file?**
   - What we know: UI-SPEC says "project folders only (the key name stays)". A folder alone needs a listing to show `Name`, cannot say which of several projects was picked, and survives a project rename; a file path needs no listing, is unambiguous, and breaks on a rename.
   - What's unclear: whether the owner's "several projects in one folder" case exists at all.
   - Recommendation: store the **file path** of the `.kicad_pro` (falls back to the folder when the file is gone and exactly one other `.kicad_pro` is there), keep the lock and shadow checks folder-wide. If the planner keeps folders, accept that several-in-folder is always refused after a restart and refuse it also after Browse (Pitfall 5).
   - RESOLVED: `dest_history` stores the `.kicad_pro` file path (orchestrator decision 1); an old folder entry and a `.kicad_pro` path whose file is gone resolve through the folder rules; entries that are not projects and KiCad's global settings folder are dropped silently from the recent list (UI-SPEC recents rules). Plans 18-01 (resolver) and 18-04 (box and history).

2. **Install Part into a project with no lists.**
   - What we know: it creates a one-library list (Pitfall 6).
   - Recommendation: keep the behaviour (no scope creep), document it in the User Guide section, and make the "Library tables" row text say what was created. Alternative: seed the default Atomic_ set (more code).
   - RESOLVED: allowed (orchestrator decision 2): after the shared project check passes, Install Part's write creates the one-library lists as today, and the D-07 read-back then sees them. Plans 18-02 (Install Part on the shared check) and 18-06.

3. **A stale lock of this user that the app judges as open elsewhere (A1).**
   - Recommendation: keep UI-SPEC's single sentence; add to the User Guide section one plain sentence ("If KiCad crashed, a leftover lock file named like `~Project.kicad_pro.lck` can remain; start the project in KiCad once and close it normally"). Row 6 already lets a same-owner stale lock through.
   - RESOLVED: the seven-row decision table of section 4 is followed (orchestrator decision 3; KiCad's own stale rule: same user and host and no KiCad running is stale and allowed); a foreign owner, a lock that cannot be judged while KiCad runs, or a process list that cannot be read refuses with the UI-SPEC sentences; no process is spawned without a lock entry; a lock entry that is not a regular file (folder, symlink, junction) is never followed and counts as unreadable (revision 1). The User Guide says a lock KiCad left after a crash does not block once KiCad is closed, without naming the lock file. Plans 18-01 and 18-02.

4. **Honour `KICAD_CONFIG_HOME` in the global-folder test?**
   - What we know: KiCad does (`paths.cpp:652`); the app's `find_kicad_config_dir` does not; the scratch switch and the test fixture both set it.
   - Recommendation: yes for the **refusal test only** (refusing more is safe), via one new `library_scanner.kicad_global_folders(base=None)` that returns every version folder under the scratch base, `KICAD_CONFIG_HOME`, and the platform default. Do not change `find_kicad_config_dir` for the other callers.
   - RESOLVED: yes (orchestrator decision 4): `library_scanner.kicad_global_folders(base=None)` returns every `<KiCad config>/<version>` folder of the scratch-aware base and of `KICAD_CONFIG_HOME`; the test is `os.path.samefile` plus the content rule "a folder holding kicad_common.json", plus a writer-level guard in `write_project_tables` / `add_library_entries`; `find_kicad_config_dir` keeps its behaviour. Plans 18-01 and 18-02.

5. **Pin Atomic Libraries in KiCad (`_on_setup_chooser`) still says "destination folder".**
   - `_NO_DEST_CHOOSER_TEXT = "No destination folder set; the Atomic_ libraries were not pinned in KiCad"` is user-visible, not in UI-SPEC, and `tests/test_main_window_chooser.py:373` references it by constant (so renaming the text is safe). It reads the Atomic_ names from the folder's lists, read-only.
   - Recommendation: reword to the project wording; keep it working with a global folder (it only reads); the User Guide Pin paragraph says "library lists of the project".
   - RESOLVED: Pin depends on the box (`kicad_setup.chooser_tables` reads the Atomic_ names from the box's lists), so its no-project text is reworded to the project wording (orchestrator decision 5). Plan 18-06.

6. **Which global lists does the shadow check read** when the box holds a project and KiCad 9 and 10 config folders both exist (A6): newest only, as recommended, or all?
   - RESOLVED (revision 1, replacing orchestrator decision 6 newest-only): the shadow check reads the global symbol and footprint lists of EVERY `<KiCad config>/<version>` folder that `kicad_global_folders` finds (7.0, 8.0, 9.0, 10.0 on the owner's machine; `KICAD_CONFIG_HOME` and `--scratch-root` honoured), enabled or disabled rows, nicknames de-duplicated across versions, one line per Generate with the count of distinct names. Plans 18-03 (Generate) and 18-06 (Install Part).

7. **Startup resolution of the remembered project:** synchronous `scandir` of at most 10 history folders at window construction (same exposure as today's `is_dir`) or asynchronous fill. Tests construct the window and read the box immediately (`test_main_window.py:318-338`), so the synchronous form keeps them deterministic; recommended for the start only.
   - RESOLVED: the remembered project is resolved synchronously at start (at most 10 entries, the same exposure as today's start); every later change of the box resolves off the GUI thread and the newest answer wins (orchestrator decision 7). Plans 18-04 and 18-05.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python venv (`env/`) with PySide6, pytest, pytest-qt, pytest-xdist | Implementation and tests | yes | CPython 3.14, PySide6 6.12.0 (per CLAUDE.md; not re-probed) | - |
| KiCad (for read-only reference) | Optional owner checkpoint on the lock behaviour | yes | 10.0.7 and 9.0.9 installed (file version of `kicad.exe`) | The source reading above |
| KiCad running now | - | no (`tasklist` shows no KiCad process) | - | - |
| KiCad config folders (names only) | Global-folder test design | yes | `7.0`, `8.0`, `9.0`, `10.0` | - |
| Network (gitlab.com raw files) | This research only | yes | - | - |

**Missing dependencies with no fallback:** none.
**A live probe was not run:** starting KiCad would create a lock but also write the owner's real KiCad settings (recent files, window state) and open a window on the desktop; the lock format, name and stale rule are read from source at three tags instead. An owner checkpoint (open a scratch project with `KICAD_CONFIG_HOME` pointed at a scratch folder, confirm `~<stem>.kicad_pro.lck` appears with the two JSON fields, kill KiCad, confirm it stays) can confirm A1 and A3 if wanted.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 with pytest-qt (`qt_api = "pyside6"`), pytest-xdist (`-n 8 --dist worksteal`), pytest-timeout (300 s, thread method); `-m 'not slow'` by default (`pyproject.toml`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`; shared fixtures in `tests/conftest.py` (autouse per-test user folders, QSettings sandbox, `KICAD_CONFIG_HOME` set per test) |
| Quick run command | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (add `-n 0` when running one file for a faster start) |
| Full suite command | `env/Scripts/python.exe -m pytest --full` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TBL-03 | Generate writes both lists into the project folder; a global folder, a junction/symlink to it, and a folder holding `kicad_common.json` are refused and the global lists' bytes are unchanged | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py -x -q --tb=short -p no:cacheprovider -n 0` | no, Wave 0 |
| TBL-03 | `add_library_entries` and the migration Generate refuse through the same check (no write) | window | `... tests/test_main_window_project.py -k "install or migration"` | no, Wave 0 |
| TBL-03 | Writer guard: `write_tables` / `add_library_entries` refuse a folder holding `kicad_common.json` | unit | `... tests/test_write_tables.py tests/test_table_add_entries.py` | partly (extend) |
| TBL-04 | Resolver states (empty, missing, global, not a project, several, project) and `.kicad_pro` case/`-bak`/`.lck` look-alikes | unit | `... tests/test_kicad_project.py` | no, Wave 0 |
| TBL-04 | Line A text/colour per state, `Checking the folder...`, Generate disabled with `Pick a KiCad project` and re-disabled after a scan ends | window | `... tests/test_main_window_project.py -k "line_a or disabled"` | no, Wave 0 |
| TBL-04 | Recent list: max 10, `Name (folder)`, same stem in two folders, non-projects and the global folder dropped silently, a library-folder switch leaves the box alone | window | `... tests/test_main_window_project.py -k recent` and updated `tests/test_main_window_root.py` | partly (rewrite 8 tests) |
| TBL-04 | Browse (`pick_project` seam) and the migration Browse take a `.kicad_pro`; Cancel changes nothing | window / dialog | `... tests/test_main_window_migration.py tests/test_migration_dialog_run.py` | yes (update) |
| TBL-04 | Backstop: 60-char name and 150-char folder elide at 900x600, `&`/`<` in a name shown as typed, 10 recents with a shared stem | widget | `... tests/test_main_window_project.py -k geometry` | no, Wave 0 |
| D-05 | Lock decision table, one case per row 1-7, injected `running=`, user and host; no process spawned for row 1 | unit | `... tests/test_kicad_project.py -k lock` | no, Wave 0 |
| TBL-05 | Unticked and gone rows removed, two log lines (info / warning, singular and plural), backup made first, external rows byte-identical | unit + window | `... tests/test_write_tables.py tests/test_table_merge.py tests/test_main_window_project.py -k removed` | partly (update 6 asserts) |
| TBL-06 | Success line names the project with correct counts (`14 symbol and 3 footprint libraries`, `1 symbol and 1 footprint library`, one-kind forms); already-up-to-date line; model line always visible | window | `... tests/test_main_window_project.py -k "wrote or model_line"` | no, Wave 0 |
| TBL-06 | User Guide: new first h3 `Project library lists` on `generating`, plain words (no `ki_`, `kicad_common`, `kicad-cli`), edited bullets, pointers on `library_folder` and `restoring`, no stale "Destination" sentence | unit | `... tests/test_help_dialog.py` | yes (update 4 tests) |
| TBL-07 | Shadow line: silent when none, singular/plural, capped at 5 with `and n more`, symbol or footprint, enabled or disabled global rows, appended to the Install Part row and raises it to WARNING | unit + window | `... tests/test_kicad_project.py -k shadow tests/test_main_window_import.py -k shadow` | no, Wave 0 |
| D-07/D-08 | Tick read-back per project (replaces ticks, one info line), list-less project ticks the Atomic_ set and linked footprints, split warning (A5 definition) | window | `... tests/test_main_window_project.py -k "ticks or split"` | no, Wave 0 |
| D-02 | Restore Backup works in the global folder; the dialog shows the muted note only there | dialog | `... tests/test_backup_dialog.py` | yes (extend) |
| Layering | New module in `ALLOWED` and `_CODE` | unit | `... tests/test_layering.py` | yes (extend) |

### Sampling Rate
- **Per task commit:** the single new/changed test file with `-n 0`, e.g. `env/Scripts/python.exe -m pytest tests/test_kicad_project.py -x -q --tb=short -p no:cacheprovider -n 0`
- **Per wave merge:** the quick run `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (about 90 s per the project memory)
- **Phase gate:** `env/Scripts/python.exe -m pytest --full` green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/test_kicad_project.py`: states, `samefile` (junction/symlink cases skip with a stated reason when the OS refuses to create them; keep inside the skip budget of 10), lock table, shadow intersection
- [ ] `tests/test_main_window_project.py`: Destination row, Generate sequence and refusals, read-back, recents, geometry backstops
- [ ] `tests/conftest.py`: one helper to make a project folder + seed history, and a stub for the process list and lock reader, adopted by the nine window fixtures (Pitfall 9)
- [ ] `tests/test_layering.py`: add `"kicad_project"` to `ALLOWED` and to `_CODE`
- [ ] Update the existing tests below that pin replaced wording

### Existing tests that pin wording or behaviour UI-SPEC replaces (to update, not to delete blindly)
| File:line | Pins | Change |
|-----------|------|--------|
| `tests/test_main_window.py:341-360` (`NO_DEST`), `:296-338` | `"No destination folder set; library tables not changed"`; history skip; **fallback to the repo folder** (`:338` asserts items == `[str(make_window.repo)]`) | New refusal text; empty box, no fallback |
| `tests/test_main_window.py:219`, `tests/test_main_window_addons.py:236` | `"Removed from sym-lib-table" not in log` / `"Removed from" not in log` | Still true with new text; recheck wording |
| `tests/test_main_window.py:307`, `:389-390` | `Existing sym-lib-table found at ...` kept; `"Pre-selected" not in log` | The "Existing ... found" line is kept by UI-SPEC; "Pre-selected" line is replaced by `Read the ticks from the library lists of ...` |
| `tests/test_main_window.py:428`, `:1094`, `:2252-2289` | `itemText(0) == str(repo)`; `"nothing was pre-selected from the destination tables"`; typed folder survives Rescan | Items are `Name (folder)`; reword marker; typed-folder rule stays (finding 12) |
| `tests/test_main_window_root.py:264`, `:275`, `:283-425` | `_use_destination`; `startswith("Pre-selected 1 symbol")`; eight `test_destination_follows_*` tests assert the box follows a library-folder switch | Rewrite: the box never follows (D-06); keep `_use_destination` |
| `tests/test_startup.py:95-97` | box falls back to the library folder | Box is empty |
| `tests/test_main_window_import.py:48`, `:665`, `:683`, `:1089-1093` | `NO_DEST`; `Destination folder does not exist: {gone}` in log and in the `tables` row (ERROR) | New refusal sentences; the part stays installed |
| `tests/test_main_window_migration.py:286-288`, `:330-332`, `:493-593` | `removed stale entry 'IC_LDO_TI'`; `The old library names were removed from the tables; ...`; `Generating tables (` once; `Destination folder does not exist`; `Library tables written to {picked}`; `No destination folder set; library tables not changed` | New sentences and codes (Pitfall 8) |
| `tests/test_migration_dialog_run.py:571-607` | `DESTINATION_LABEL == "Library tables go to:"`, `NO_DESTINATION_NOTE`, `MISSING_DESTINATION_NOTE`, `set_destination(str)` / `_dest_edit` / `_dest_note` | `Library lists go to:`, note by state, `set_destination` takes a state |
| `tests/test_main_window_chooser.py:79`, `:111`, `:373` | box defaults to the library folder; blank box via `setEditText("")` | seed a project; constant still referenced |
| `tests/test_table_add_entries.py:161` | `startswith("Destination folder does not exist:")` | New `table.dest_missing` text |
| `tests/test_write_tables.py:236`, `:310` | `code == "table.removed"`; `"table.removed" not in codes and "table.stale_managed" not in codes` | New codes (or keep both) |
| `tests/test_table_merge.py:278-285`, `:416`, `:462`, `:471` | `table.stale_managed` Issue per entry and `result.removed` | Unchanged if `_merge_table` keeps both (recommended) |
| `tests/test_help_dialog.py:262-273` | `"empty destination"` claim on the generating and importing pages; `:101-104` Pin text; `:435` `DESTINATION_LABEL` | Reworded pages |
| `tests/test_layering.py` | `ALLOWED`, `_CODE` | add the module |

## Security Domain

Security enforcement is on (ASVS level 1, block on high; `.planning/config.json`).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | - (local desktop app) |
| V3 Session Management | no | - |
| V4 Access Control | yes (file-system trust boundary: never write KiCad's global lists, never write outside the picked project) | Shared pre-write check, `samefile`, content rule on `kicad_common.json`, writer guard |
| V5 Input Validation | yes (typed/pasted path, lock-file JSON, project file names) | `_clean()`, absolute-path requirement, `scandir` name matching, 4 KiB cap and strict JSON schema on the lock |
| V6 Cryptography | no | - |
| V12 Files and Resources | yes (junctions/symlinks, atomic writes, backups) | `fsutil.atomic_write_*`, no link following for the lock, no deletion of KiCad's files |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Typed path that resolves (junction, symlink, 8.3 name, case, `..`) to KiCad's global settings folder, so Generate rewrites the global lists | Tampering | `os.path.samefile` against every `<KiCad config>/<version>` folder (scratch base, `KICAD_CONFIG_HOME`, platform default) in the write path; plus the `kicad_common.json` content rule; plus a guard inside `write_tables` / `_add_entry` so a future fourth caller cannot bypass it; Restore Backup stays allowed (separate function, D-02) |
| `sym-lib-table` in the project is itself a symlink to the global list | Tampering | `os.replace` replaces the link, not its target, so the global file is not written; the merge would read the target's rows as external rows. Treat as unsupported; note in the guard tests |
| Quoted/relative/ADS/device-name text in the Destination box | Tampering / DoS | `_clean()`; absolute path required; match on real `scandir` entries; never open a path that was not listed |
| Lock file is attacker- or sync-controlled content | Tampering / DoS | Read at most 4 KiB, `json.loads` only, require two string fields, any failure means "cannot judge" (the process-list fallback), never write or delete the lock, never follow a link (`entry.is_file()` with `follow_symlinks=False` on the scan) |
| A stale or foreign lock makes the app refuse forever | DoS (self) | Decision table rows 4-6: same-owner lock with no KiCad running is stale and allowed; a foreign owner is a real refusal; the User Guide says how to clear it |
| Process-list call hangs or fails | DoS | `kicad_running_strict` has a 5 s timeout and returns `None`; `None` refuses (D-05) |
| Project name or folder with markup shown in labels, tooltips, log | Spoofing / Tampering of display | `Qt.TextFormat.PlainText` on labels; `LogPanel` uses `html.escape` (verified); `&` in combo items is safe (no mnemonic in item text) |
| Disk touches on the GUI thread (network drive) | DoS | Line A and the recent-list check use `run_in_background`; only the write itself and the small lock read are inline |
| Time of check to time of use between the lock check and the write | Tampering | Accepted (milliseconds); the atomic replace keeps each file whole; document, do not engineer |
| Backups multiply in the project folder | Info disclosure / clutter | Numbered backups are existing behaviour; no secrets in them; mention in the guide |
| Workstation paths leaking into docs/tests (push blocked by the pre-publish scan) | Information disclosure | `tmp_path` in tests; placeholders in documents; `scripts/prepublish_scan.py --tree --history` before a push |

## Sources

### Primary (HIGH confidence)
- KiCad source, gitlab.com/kicad/code/kicad, raw files read this session: `include/lockfile.h` and `common/wildcards_and_files_ext.cpp` at tags 9.0.9, 10.0.0, 10.0.8; `common/settings/settings_manager.cpp` (9.0.9, 10.0.8); `kicad/kicad_manager_frame.cpp` (10.0.8); `common/libraries/library_manager.cpp` and `common/libraries/library_table.cpp` (10.0.8); `common/lib_table_base.cpp`, `common/project.cpp`, `eeschema/project_sch.cpp` (9.0.9); `common/paths.cpp` (10.0.8)
- wxWidgets 3.2.8 `src/msw/utils.cpp` (`wxGetHostName`, `wxGetUserId`)
- This repository, read this session: `kicad_lib_manager/main_window.py`, `table_generator.py`, `settings.py`, `kicad_process.py`, `kicad_files.py`, `fsutil.py`, `library_scanner.py`, `userdirs.py`, `kicad_setup.py`, `widgets/migration_dialog.py`, `widgets/backup_dialog.py`, `widgets/help_dialog.py`, `widgets/library_table.py`, `widgets/log_panel.py`, `tests/conftest.py`, `tests/test_layering.py`, `pyproject.toml`, `.planning/` phase and project files
- Installed KiCad 10.0 `share/kicad/template/{sym,fp}-lib-table` (read-only): KiCad's own tables carry `(version 7)`

### Secondary (MEDIUM confidence)
- docs.kicad.org 7.0 "Footprints and footprint libraries" (project table takes precedence over a same-named global row), found by web search 2026-12-01 [CITED: docs.kicad.org/7.0/es/pcbnew/pcbnew_footprints_and_libraries.html]
- KiCad `master` `include/lockfile.h` (development; OS lock and token), read 2026-12-01

### Tertiary (LOW confidence)
- None used for a claim; items that rest on absence or on equivalence of Python and wx names are in the Assumptions Log.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no external package; the reuse list was read in the code
- Architecture: HIGH for the module split and wiring (read from the code); MEDIUM for the history-storage and Install-Part decisions (Open Questions 1, 2)
- KiCad behaviour: HIGH for precedence, lock name, content, stale rule (source at three tags); MEDIUM for KiCad 6-8 and 10.0.7 (not read); the live probe was deliberately not run
- Pitfalls: HIGH (each traced to a line in this repo)

**Research date:** 2026-12-01
**Valid until:** 30 days (KiCad 10.0.x point releases keep the lock code; re-check if KiCad 11 is adopted)
