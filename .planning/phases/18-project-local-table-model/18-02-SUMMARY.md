---
phase: 18-project-local-table-model
plan: 02
subsystem: table-generation
tags: [kicad-project, lib-table, install-part, layering, user-guide, pyside6, pytest]

requires:
  - phase: 18-project-local-table-model
    provides: kicad_project.check_write, write_project_tables, GLOBAL_LISTS_TEXT, MISSING_FOLDER_TEXT, make_project fixture (plan 18-01)
provides:
  - Install Part's Library tables step on the shared check_write (refusals in the row and the log, nothing written)
  - _settings_folder_refusal in both table writers (table.global_folder), whoever calls them
  - table.dest_missing with the project wording
  - kicad_project in the layering check
  - CLAUDE.md Project library lists bullet and the User Guide refusal text under a plain-words rule
affects: [18-03, 18-04, 18-05, 18-06, 18-07, 18-08]

actuals:
  tokens: 7400
  tasks: 3
  commits: 3
plan_head_before: d0e717bf9a6210a122cf19cb1a035ac5a4852850
plan_head_after: 43a86bf83a52d355bd39a69419f655c3d52ee146
commits: 3

tech-stack:
  added: []
  patterns:
    - "Every table write runs kicad_project.check_write first; the writers keep their own kicad_common.json guard as defence in depth"
    - "The User Guide names only what the user sees (sym-lib-table, fp-lib-table, .kicad_pro, KICAD_LIB_GITHUB), guarded by a test"

key-files:
  created: []
  modified:
    - kicad_lib_manager/main_window.py
    - kicad_lib_manager/table_generator.py
    - kicad_lib_manager/widgets/help_dialog.py
    - CLAUDE.md
    - tests/test_main_window_import.py
    - tests/test_write_tables.py
    - tests/test_table_add_entries.py
    - tests/test_layering.py
    - tests/test_help_dialog.py

key-decisions:
  - "Install Part's refusal sets the Library tables row for a new and for an existing library (before, an existing library's missing folder only reached the log)"
  - "The kicad_project layering entry is the plan's literal set {kicad_files, kicad_process, models, table_generator}; the module imports only the last three today, and the check is a subset check, so a later plan may import kicad_files without touching the entry"
  - "restore_backup_pair has no project or settings-folder guard, so an earlier global write can still be undone (D-02)"

patterns-established:
  - "_settings_folder_refusal(dest_folder) -> Issue | None is the writer-level guard; the content rule (kicad_common.json present) is the same one is_global_folder uses"

requirements-completed: [TBL-03, TBL-06]

coverage:
  - id: D1
    description: "Install Part's Library tables step refuses an empty box, a missing folder, KiCad's settings folder, a folder with no or several .kicad_pro and a project open in KiCad; the row and the log show the sentence in its severity, no list file is created or changed, the part stays installed (new and existing library)"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_import.py#test_install_refusals_fill_the_row"
        status: pass
    human_judgment: false
  - id: D2
    description: "A picked project gets its rows from the install; a project with no lists gets one-library lists"
    requirement: TBL-03
    verification:
      - kind: integration
        ref: "tests/test_main_window_import.py#test_install_writes_the_picked_project_lists"
        status: pass
    human_judgment: false
  - id: D3
    description: "write_tables, write_project_tables and add_library_entries refuse a folder holding kicad_common.json (one table.global_folder error, bytes and times unchanged, no backup); Restore Backup still works there"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_write_tables.py#test_writers_refuse_kicads_settings_folder"
        status: pass
      - kind: unit
        ref: "tests/test_table_add_entries.py#test_add_entries_refuse_kicads_settings_folder"
        status: pass
    human_judgment: false
  - id: D4
    description: "add_library_entries into a missing folder reads the project wording (table.dest_missing)"
    requirement: TBL-03
    verification:
      - kind: unit
        ref: "tests/test_table_add_entries.py#test_add_entries_missing_destination"
        status: pass
    human_judgment: false
  - id: D5
    description: "kicad_project is in the layering check: Qt-free, imports only allowed foundation modules"
    verification:
      - kind: unit
        ref: "tests/test_layering.py#test_imports_point_only_downward"
        status: pass
      - kind: unit
        ref: "tests/test_layering.py#test_foundation_modules_load_no_qt"
        status: pass
    human_judgment: false
  - id: D6
    description: "CLAUDE.md and the User Guide state that Generate Tables and Install Part write only into the picked KiCad project and why a write is refused, in words the user sees"
    requirement: TBL-06
    verification:
      - kind: unit
        ref: "tests/test_help_dialog.py#test_help_describes_phase_12_behaviour"
        status: pass
      - kind: unit
        ref: "tests/test_help_dialog.py#test_user_guide_names_only_what_the_user_sees"
        status: pass
    human_judgment: false
  - id: D7
    description: "Whether the guide's refusal wording reads clearly to the owner"
    verification: []
    human_judgment: true
    rationale: "Plain-language quality of prose is a judgement; the owner check of plan 18-08 covers it"

duration: 14min
completed: 2026-12-01
status: complete
---

# Phase 18 Plan 02: Install Part on the Shared Project Check Summary

**Install Part's Library tables step now runs the same `check_write` as Generate Tables, both table writers refuse KiCad's settings folder themselves, `kicad_project` joins the layering check, and CLAUDE.md and the User Guide say where the lists are written and why a write is refused.**

## Performance

- **Duration:** about 14 min
- **Started:** 2026-12-01T16:32Z (approximate)
- **Completed:** 2026-12-01T16:47Z
- **Tasks:** 3 (a tracer and two auto tasks)
- **Files modified:** 9

## Accomplishments

- `_finish_post_install` calls `kicad_project.check_write` before `add_library_entries`; a refusal is logged, shown in the Library tables row for a new and an existing library, and nothing is written. The old blank-box constant and the old missing-folder text are gone from `main_window.py`.
- `_settings_folder_refusal` in `table_generator.py` guards `write_project_tables` (so `write_tables` too) and `add_library_entries`; `restore_backup_pair` has no guard.
- `tests/test_layering.py` holds `kicad_project` in `ALLOWED` and in the Qt-free import `_CODE`.
- CLAUDE.md has the Project library lists bullet, the refusal sentence in the Import Result view bullet and a Dev Workflow line; the `generating` and `importing` User Guide pages carry the project rule and the open-project refusal.

## Library tables row per refusal

| Case | Text (constant) | Severity |
|------|-----------------|----------|
| Box empty | `kicad_project.NO_PROJECT_TEXT` | WARNING |
| Folder missing | `kicad_project.MISSING_TEXT` with the folder | ERROR |
| KiCad's global settings folder | `table_generator.GLOBAL_LISTS_TEXT` | ERROR |
| Folder without `.kicad_pro` | `kicad_project.NOT_A_PROJECT_TEXT` | ERROR |
| Several `.kicad_pro` | `kicad_project.SEVERAL_TEXT` with the stems | ERROR |
| Project open in KiCad | `kicad_project.PROJECT_OPEN_TEXT` | WARNING |

(The unreadable-lock fallbacks of 18-01 pass through the same two lines.) The same line goes to the log; no path-variable question is asked.

## Writer guard per writer

| Writer | Settings folder (holds `kicad_common.json`) |
|--------|---------------------------------------------|
| `write_project_tables` | one ERROR `table.global_folder` with `GLOBAL_LISTS_TEXT`, `failed` True, `changed` False, before the `mkdir` |
| `write_tables` | same single Issue (thin wrapper) |
| `add_library_entries` | same single Issue, after the missing-folder test |
| `restore_backup_pair` | no guard: a backup pair is restored there (D-02) |

In every refused case the folder's files keep their bytes and modification times and no backup file appears.

## Layering entry as coded

`"kicad_project": {"kicad_files", "kicad_process", "models", "table_generator"}` in `ALLOWED`, and `kicad_lib_manager.kicad_project` in `_CODE`.

## User Guide wording rule: banned patterns

`test_user_guide_names_only_what_the_user_sees`, on the pages `library_folder`, `generating`, `importing`, `migrating` and `restoring` (case-folded text): no word of the form `generate.x`, `table.x`, `fs.x` or `chooser.x` (regex `(?<![\w.-])(generate|table|fs|chooser)\.[a-z_]{3,}\b`), no identifier call such as `check_write(` (regex `\b[a-z]+(?:_[a-z0-9]+)+\(`), and none of `kicad_common`, `.kicad_pro.lck`, `dest_history`, `check_write`. The names `sym-lib-table`, `fp-lib-table` and `.kicad_pro` may appear. The earlier no-`ki_`/`kicad-cli`/`kicad_common` check of the `generating` and `importing` pages is kept.

## Task Commits

1. **Task 1 (tracer): Install Part through the shared check** - `667b0d8` (feat)
2. **Task 2: Writer guard, missing-folder sentence, layering entry** - `85a58f2` (feat)
3. **Task 3: CLAUDE.md and the User Guide** - `43a86bf` (docs)

The tracer verify (`tests/test_main_window_import.py` and `tests/test_main_window_project.py`, 84 passed) was re-run green before expansion.

## Decisions Made

- An existing library's refusal now also fills the Library tables row (it only reached the log before), as the UI-SPEC asks.
- The layering entry keeps the plan's literal set including `kicad_files`; the module does not import it today (the check is a subset check).

## Deviations from Plan

None - plan executed exactly as written.

The `Co-Authored-By` trailer is `Claude Opus 5.5` as the dispatch instructs (the session's attribution reminder names another model; the dispatch and the owner's standing rule win).

## Issues Encountered

None. Quick gate before this commit: 6001 passed, 4 skipped (about 97 s); skips are the symlink tests (no privilege), the real-config roundtrip and the corpus-deselected group.

## Known Stubs

None.

## Threat Flags

None beyond the plan's register: T-18-28 and T-18-29 are covered by `test_install_refusals_fill_the_row` (no list file created or changed anywhere, open project with a patched process list), T-18-30 by `test_writers_refuse_kicads_settings_folder`, T-18-31 by the same test restoring a pair in a folder holding `kicad_common.json`.

## Next Phase Readiness

- The one-wave interim of 18-01 is closed: no table write of the app bypasses the shared check, and the writers refuse KiCad's settings folder on their own.
- Still open for later plans: the shadowing line at Install Part and the write-path invariant test (18-06), the `.kicad_pro` Browse box (18-04), the migration Result view (18-07), the remaining User Guide sections (18-08).

## Self-Check: PASSED

- Commits `667b0d8`, `85a58f2` and `43a86bf` are ancestors of HEAD.
- Every acceptance criterion of the three tasks re-run and passes (greps, CRLF check, automated commands, prepublish scan clean before each commit).
- Quick gate green: 6001 passed, 4 skipped.

---
*Phase: 18-project-local-table-model*
*Completed: 2026-12-01*
