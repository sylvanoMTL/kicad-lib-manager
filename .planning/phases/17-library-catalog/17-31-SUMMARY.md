---
phase: 17-library-catalog
plan: 31
subsystem: scan-view
tags: [kicad, add-on-folder, read-only-group, scan, library-tree]

requires:
  - phase: 17-library-catalog
    provides: "17-28 kicad_pcm.locate / read_installed / folder_id and the add-on-folder isolation of the suite"
provides:
  - "models.AddonPackage, AddonScan (kept beside ScanResult, never inside it)"
  - "library_scanner.scan_addons and summarize_addon_lines (the scanner stays catalog-free)"
  - "widgets/library_table: ADDONS_GROUP_TEXT, set_addons, the read-only 'KiCad add-ons' group in both trees"
  - "main_window: _start_addon_read / _on_addons_read, a background read after every full scan"
affects: [17-35, 17-36, 17-38]

actuals:
  tokens: 11700
  tasks: 3
  commits: 4
plan_head_before: a47aab726f5b092a231a468f7bcea39ef28dea44
plan_head_after: b78c8c0e4f98b1fd2d8814eb5e4101da1d1ccd15
commits: 4

tech-stack:
  added: []
  patterns:
    - "a read-only second source beside the scan result: its own dataclass, its own tree group marked by an item role, selection code skips the role"
    - "folder reads of the add-on folder and KiCad's stock footprint names run inside the background task; only in-memory data is captured on the GUI thread"

key-files:
  created:
    - tests/test_scan_addons.py
    - tests/test_main_window_addons.py
  modified:
    - kicad_lib_manager/models.py
    - kicad_lib_manager/library_scanner.py
    - kicad_lib_manager/widgets/library_table.py
    - kicad_lib_manager/main_window.py
    - tests/test_library_table_widget.py

key-decisions:
  - "The group is marked by an item role (_ADDON_ROLE) on every item; itemChanged handlers, Select All / Deselect All and the context menu test it, so nothing reads the group's libraries as selectable even though their SymbolLibrary objects sit in UserRole"
  - "A package is a folder with at least one library under symbols/ or footprints/; a folder only under 3dmodels/, a dot folder, plugins, colors, templates and scripts are never read; the packages are listed by KiCad's name, case-insensitively"
  - "The footprint-link line keeps the shape of the existing check ('[nick] Footprint library 'x' not found in ...') with the add-on folder named in its wording; summarize_addon_lines parses it like the catalog summary does"
  - "A footprint link line is attributed to a package by its library name; two packages with the same library file stem would share the first package's summary line (KiCad itself would see a name clash there)"

patterns-established:
  - "scan_addons(third_party, *, prefix, names, known_fp, progress): known_fp = collection footprint nicknames (GUI thread, in memory) | KiCad stock nicknames (inside the task)"

requirements-completed: [CAT-10, CAT-05]

coverage:
  - id: D1
    description: "A package in an isolated add-on folder appears after the startup scan as the last top-level group 'KiCad add-ons' of both trees, one sub-group named by KiCad's record, with KiCad's library names; the scan result holds none of it"
    requirement: CAT-10
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_tracer_kicad_add_ons_group"
        status: pass
    human_judgment: false
  - id: D2
    description: "With no KiCad settings folder there is no group and no log line"
    requirement: CAT-10
    verification:
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_no_group_and_no_log_line_without_kicad_settings"
        status: pass
    human_judgment: false
  - id: D3
    description: "Footprint links resolve in the add-on folder, KiCad's stock libraries and the collection; a link to nowhere shows Missing FP in amber and is logged once per package and kind"
    requirement: CAT-05
    verification:
      - kind: unit
        ref: "tests/test_scan_addons.py#test_links_resolve_in_the_add_on_folder_kicad_and_the_collection"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_missing_link_and_model_are_shown_and_logged_once_per_package_and_kind"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_links_see_kicads_stock_footprint_libraries"
        status: pass
    human_judgment: false
  - id: D4
    description: "A ${KICAD<digits>_3RD_PARTY}/... model path of any KiCad version is looked up by exact name (case included) in the add-on folder; other variables are not checked; no path leaves the folder; the staging, plugins, colors, templates and scripts folders are never read"
    requirement: CAT-05
    verification:
      - kind: unit
        ref: "tests/test_scan_addons.py#test_any_kicad_version_add_on_variable"
        status: pass
      - kind: unit
        ref: "tests/test_scan_addons.py#test_never_reads_staging_or_plugins"
        status: pass
      - kind: unit
        ref: "tests/test_scan_addons.py#test_summary_lines"
        status: pass
    human_judgment: false
  - id: D5
    description: "The group is read-only: no check box or check state, Select All / Deselect All and clicks leave it alone, it survives populate, no Rescan entry; Generate Tables keeps KiCad's own rows of these libraries and adds none; Rescan re-reads the folder; a late answer is dropped"
    requirement: CAT-10
    verification:
      - kind: automated_ui
        ref: "tests/test_library_table_widget.py#test_add_ons_group_is_read_only"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_generate_tables_leaves_kicad_rows_alone"
        status: pass
      - kind: automated_ui
        ref: "tests/test_main_window_addons.py#test_group_follows_rescan"
        status: pass
    human_judgment: false
  - id: D6
    description: "How the group looks in the real window next to the app's own sources (spacing, icons, wording of the tooltip)"
    verification: []
    human_judgment: true
    rationale: "Visual adequacy of the new group is not asserted by a test; the owner sees it at the live run of the phase"

duration: 35min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 31: KiCad add-ons group Summary

**The main window shows the libraries KiCad's manager installed as a read-only last group 'KiCad add-ons' in both trees (one sub-group per package, KiCad's names, footprint-link and ${KICAD<n>_3RD_PARTY} model checks, one log line per package and kind), read off the GUI thread after every full scan and never entering the scan result, the saved scan or Generate Tables.**

## Performance

- **Duration:** about 35 min
- **Started:** 2026-11-30T15:09:09Z
- **Completed:** 2026-11-30T15:25Z
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 7 (2 created, 5 modified)

## Accomplishments

- Tracer (D-41): a package in an isolated add-on folder appears after the startup scan as "KiCad add-ons" > "Demo Library" > `PCM_Demo` in the symbol tree and in the footprint tree, with no check box. The scan result stays empty of it.
- The checks of the group: links resolve against the add-on folder's own footprint libraries, KiCad's stock nicknames and the collection's; a model path `${KICAD<digits>_3RD_PARTY}/...` (a KiCad 9 package under KiCad 10 included) is looked up by exact name in the add-on folder, never leaving it; other variables are not checked; absolute paths and unreadable files get the usual lines.
- Read-only everywhere: the group has no check state, Select All / Deselect All, clicks and the clash trimming ignore it, it has no "Rescan this library", and Generate Tables keeps KiCad's own `PCM_` rows while adding none for these libraries.

## API as coded (for plan 17-35, the re-read after a KiCad-way job)

- `models.AddonPackage(folder_id, name, symbol_libs, footprint_libs)` and `models.AddonScan(third_party, prefix, packages, issues)`. A library's `rel_path` is posix, against `third_party` (`symbols/<id>/Demo.kicad_sym`, `footprints/<id>/Demo.pretty`); `source` is the folder id; `nickname` is `prefix + stem`.
- `library_scanner.scan_addons(third_party, *, prefix, names=None, known_fp=(), progress=None) -> AddonScan`. `names` maps a folder id to KiCad's package name (else the folder id). `known_fp` is the set of footprint nicknames a link may name besides the add-on folder's own. `progress(text, done, total)` counts symbol and footprint files.
- `library_scanner.summarize_addon_lines(scan, *, examples=5) -> list[Issue]`: one `scan.addon_summary` warning per package and kind, placed where the group's first line was; `scan.issues` is never changed.
- `LibraryTableWidget.set_addons(scan | None)` rebuilds only the group in both trees; `populate` keeps it; `ADDONS_GROUP_TEXT = "KiCad add-ons"`.
- `MainWindow._start_addon_read()` (called at the end of `_on_scan_finished`, so after the start, a folder switch and Rescan; 17-35 can call it directly after a KiCad-way job), `_stop_addon_read()`, `_on_addons_read(seq, scan)`, attribute `_addon_read` (the running `BackgroundTask` or `None`). Read: `kicad_pcm.locate()`, silent stop on an Issue, `read_installed` for the names of `library` packages, then `scan_addons` with the setup's add-on folder and `lib_prefix`. `kicad_pcm` and `get_kicad_default_fp_nicknames` are looked up at call time (patchable).

## Log line wording

Same words as the catalog's summary lines, with the package's name first, as warnings through the main window's log:

- `{name}: 1 3D model was not found (names are case-sensitive): {path}.` / `{name}: {n} 3D models were not found (names are case-sensitive), for example {first 5} and {m} more.`
- `{name}: 1 footprint points its 3D model at a fixed folder instead of a path variable: {path}.` (and the plural form)
- `{name}: 1 footprint file could not be read: {file}.` (and the plural form)
- `{name}: 1 footprint link points to a footprint library that is not in your collection or in KiCad's own libraries: {library}.` (and the plural form)
- A failing read (a bug, not a missing folder): `Reading KiCad's add-on folder failed: {text}`. No settings folder: nothing at all.

The per-line texts of `AddonScan.issues`: `[footprints/<id>/<...>.kicad_mod] 3D model not found in KiCad's add-on folder (names are case-sensitive): {path}` and `[{nickname}] Footprint library '{lib}' not found in KiCad's add-on folder, the collection or KiCad defaults (referenced by {fp})`.

## Task Commits

1. **Task 1: tracer, the read-only group** - `8a2e87b` (feat)
2. **Task 2: links, the 3D model rule, summary lines** - `4e2ee70` (feat)
3. **Task 3: read-only everywhere, Generate Tables, rescan** - `1862f52` (test; the guards themselves came with the tracer)
4. **Test rename for the plan's single-name acceptance check** - `b78c8c0` (test)

**Plan metadata:** the docs commit that holds this file, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/models.py` - AddonPackage, AddonScan
- `kicad_lib_manager/library_scanner.py` - scan_addons, summarize_addon_lines and their helpers
- `kicad_lib_manager/widgets/library_table.py` - the group, its guards (itemChanged, Select All, context menu)
- `kicad_lib_manager/main_window.py` - the background read and its answer, cancelled at close
- `tests/test_scan_addons.py`, `tests/test_main_window_addons.py` (new), `tests/test_library_table_widget.py`

## Decisions Made

See `key-decisions`. `CLAUDE.md` "GUI Behavior" does not describe the new group yet; the plan's file list does not include it, so the documentation plan of this phase (17-3x) should add a line (the group, its read-only rule, the log lines).

## Deviations from Plan

### Auto-fixed Issues

None as bug fixes. Notes on how the plan was executed:

1. **[Plan fidelity] The Task 3 guards were written with the tracer.** The selection guards, the context-menu rule and the group tooltip are part of building the group, so Task 3 became the commit of its tests plus one ordering change (packages sorted by KiCad's name, case-insensitive). Final behaviour is the plan's.
2. **[Process] RED/GREEN not committed separately.** The plan is `type: execute`; each task is one commit with its tests. Each test file was run against the missing code first (import error), then the code was written.
3. **[Scope] The plan's quick parallel run was not run by me**, as the orchestrator keeps the post-wave gate. I ran the three automated commands, `tests/test_corpus_audit.py`, `tests/test_custom_literals.py`, `tests/test_catalog_validate.py`, `tests/test_catalog_layering.py` and every `tests/test_main_window*.py` (364 passed), since `_on_scan_finished` now starts the read in all of them.
4. **[Naming] One test was renamed** (`test_a_package_of_any_kicad_version_finds_its_model`) so the plan's acceptance grep for `def test_any_kicad_version_add_on_variable` prints 1.

**Total deviations:** 0 auto-fixed bugs; 4 execution notes above. **Impact:** none on behaviour or artifacts.

## Issues Encountered

- A Python `str.replace` script to edit CRLF files must write bytes back with CRLF; a `cat >>` append put LF lines in `library_scanner.py` once and was normalised to CRLF before the commit. Line endings of all CRLF files are unchanged (`file` checked before each commit).

## Known Stubs

None.

## Threat Flags

None. The new surface (reading KiCad's add-on folder) is the one in the plan's threat model (T-17-89, T-17-90): the group is kept beside the scan result with no check state (T-17-89), dot folders and the four non-library folders are never entered, the read runs off the GUI thread and a late answer is dropped (T-17-90).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-35 can call `_start_addon_read()` after a KiCad-way job to refresh the group; `summarize_addon_lines` gives it the log lines. Open point for the live run: the group's look next to the app's own sources (D6).

## TDD Gate Compliance

The tasks carry `tdd="true"` but the plan is `type: execute`, so no plan-level gate applies. No separate `test(17-31)` RED commit exists for Tasks 1 and 2; tests and code were committed together per task.

## Self-Check: PASSED

- Files created exist: tests/test_scan_addons.py, tests/test_main_window_addons.py
- Commits 8a2e87b, 4e2ee70, 1862f52, b78c8c0 are on `main`
- Plan automated commands pass; acceptance greps print the expected counts (scan_addons 1, AddonScan 1, KiCad add-ons >= 1, _start_addon_read 1, summarize_addon_lines 1, _3RD_PARTY >= 1, the three named tests 1 each)

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
