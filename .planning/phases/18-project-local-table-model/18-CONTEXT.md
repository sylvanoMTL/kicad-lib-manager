# Phase 18: Project-Local Table Model - Context

**Gathered:** 2026-12-01
**Status:** Ready for planning

<domain>
## Phase Boundary

Generate Tables writes `sym-lib-table` and `fp-lib-table` into the KiCad project the user picked, and never into KiCad's global lists. The user sees which project the lists go into and which table model applies. A library that leaves the collection or is unticked drops out of the project's lists at the next Generate, and the log names it. The app warns when KiCad's global lists also hold a library that the project's list now shadows. Requirements: TBL-03 to TBL-07.

Not in this phase:
- copying libraries into a project, client bundles and revisions (see Deferred);
- the catalog itself (Phase 17);
- the menu regroup (Phase 19).

</domain>

<decisions>
## Implementation Decisions

### The owner's existing global rows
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

### Picking the project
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

### What a project list holds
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

### Telling the user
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase scope and requirements
- `.planning/ROADMAP.md` §"Phase 18: Project-Local Table Model": goal, success criteria, research flags (D5 project-local only, owner 2026-11-22; verify on KiCad 10 that a project table wins over the global one; `.lck` behaviour).
- `.planning/REQUIREMENTS.md`: TBL-03 to TBL-07.
- `.planning/research/PITFALLS.md` Pitfall 23 (project tables shadow global ones by nickname; `${KIPRJMOD}` rows are project-owned; rows KiCad wrote are not managed) and Pitfall 24 (writing while KiCad runs, lock files, nickname stability). Pitfall 23's "global as default" advice is overridden by D5 and D-01 above.

### Prior decisions that bind this phase
- `.planning/phases/17-library-catalog/17-CONTEXT.md`, D-38 to D-49: KiCad-list libraries live in KiCad's add-on folder and KiCad writes their `PCM_` rows into its global lists. The app writes no rows for them (D-41), and Generate keeps KiCad's rows.
- The D-26 wrong-checkout rule in `CLAUDE.md` (GUI Behavior, "Wrong checkout"): Generate and Install Part warn when `KICAD_LIB_GITHUB` names another folder. That warning stays.

### Project instructions
- `CLAUDE.md`: GUI Behavior (Destination box, Generate Tables, Restore Backup, Install Part's Library tables row, the migration Result view, D-26), the generated table format and the managed marker.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `table_generator.write_tables(dest_folder, sym_libs, fp_libs, stock=...)`:
  - the verbatim-preserving merge (`_merge_table`), numbered backups, and the removed-names reporting (TBL-05 is mostly there);
  - `_is_managed` and `_MANAGED_MARKER` decide ownership.
- `table_generator.add_library_entries(...)`: Install Part's table write; it must take the same project check.
- `table_generator.table_info`, `list_backup_pairs` and `restore_backup_pair`: Restore Backup, still allowed in KiCad's global folder (D-02).
- `kicad_files.LibEntry` / table parsing: read the global lists for the shadowing check (D-12).
- `kicad_process.kicad_running_strict`: the fallback when an open project cannot be judged (D-05).
- `settings.add_dest_to_history` / `_MAX_DEST_HISTORY = 10`: the recent list (D-06).
- `library_scanner.find_kicad_config_dir` and the scratch-root aware KiCad config lookup: identify KiCad's global folder (D-02).
- `capped_names`: the name list in the shadowing line.

### Established Patterns
- Side effects return `list[Issue]`, and the caller logs them. Refusals are Issues with a code (`generate.*`), never dialogs.
- D-26 `_check_checkout("generate")`: warn, never block. The new project checks block before any write instead.
- `MainWindow._apply_existing_selection(result)` already reads ticks back from the Destination's tables, so D-07 extends it to run on every project change.

### Integration Points
- `main_window.py`, a CRLF file edited with the Edit tool only: `_dest_path`, `_populate_dest_combo`, `_on_browse_dest`, `_on_dest_changed`, `_on_dest_existence`, `_on_generate`, the Install Part tables step (around `add_library_entries`), the folder-switch rule for the Destination, and `_on_restore_backup`.
- `widgets/migration_dialog.py`: `_pick_destination_folder`, `NO_DESTINATION_NOTE`, and its Generate Tables button.
- `widgets/help_dialog.py`, a CRLF file: the new User Guide section.

</code_context>

<specifics>
## Specific Ideas

- Würth parts are atomic. A Würth symbol library and the footprint libraries it links to are on or off together, and a split is warned about (owner memory, 2026-11-30).
- A Reddit thread on KiCad library portability (owner, 2026-11-30) asked for per-project lists. That is this phase. Revisions and client bundles are later ideas.
- Example wording: "Wrote the library lists of MyBoard: 14 symbol and 3 footprint libraries." The shadowing line reads "KiCad's global lists also hold 12 of these libraries; this project uses its own rows: ...".

</specifics>

<deferred>
## Deferred Ideas

- A one-time clean-up of the app's old rows in KiCad's global lists. The owner chose to leave them (D-01), so this could become a later quick task if wanted.
- Copying libraries into a project (`${KIPRJMOD}` paths), client bundles and library revisions per project, from the Reddit thread: a later milestone.

### Reviewed Todos (not folded)
- `.planning/todos/pending/2026-11-27-path-variable-question-dialog.md`: replace the "Change KiCad path variables?" message box with a Now / After dialog. It is about KiCad's path variables, not project lists, so it was kept separate (owner, 2026-12-01). It is for a quick task or Phase 19.

</deferred>

---

*Phase: 18-project-local-table-model*
*Context gathered: 2026-12-01*
