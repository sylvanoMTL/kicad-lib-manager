---
phase: 17-library-catalog
plan: 33
subsystem: catalog
tags: [kicad, plugin-content-manager, install, update, remove, rollback, names-preview]

requires:
  - phase: 17-library-catalog
    provides: "17-28 pcm_ops install tracer, kicad_pcm record I/O, closed_check and kicad_running_strict; 17-30 the checked download and unpack (DOWNLOAD_STEP, CHECK_STEP, extract_checked); 17-32 KiCad's version rules (preferred_version, update_version, install_reason, find_version, keep_on_update)"
provides:
  - "pcm_ops: full plan_install / stage_install / apply_install (reinstall too), UpdatePlan, plan_update, stage_update, apply_update, LibraryChanges, update_changes, RemovePlan, plan_remove, apply_remove, discard, clean_staging, Staged.names"
  - "kicad_pcm: library_names, taken_names, NamesPreview, names_preview (clashes through validate.find_collisions)"
  - "pcmfixtures: version_entry, library_files, place_folders, installed_entry, free_space, make_package(versions=, package_type=, keep_on_update=)"
affects: [17-34, 17-35, 17-36]

actuals:
  tokens: 27000
  tasks: 3
  commits: 6
plan_head_before: 226af088e2602b985c58333026ee530d209b9683
plan_head_after: 3851c4cbb9d31877ce377e2bc2b3de1fe7eefaa6
commits: 6

tech-stack:
  added: []
  patterns:
    - "plan -> stage -> apply for every KiCad-way job: plan checks without writing; apply asks KiCad's state again first, re-reads the record, backs it up, moves folders (set aside before moving in), writes the record last, undoes every move in reverse on any failure"
    - "deletes only after the record write, and only of folders already set aside into <3rdparty>/.lib-manager-staging (fsutil.remove_tree inside the staging folder)"
    - "a refused or failed apply keeps the staged download; discard deletes it"

key-files:
  created: []
  modified:
    - kicad_lib_manager/catalog/pcm_ops.py
    - kicad_lib_manager/catalog/kicad_pcm.py
    - tests/pcmfixtures.py
    - tests/test_pcm_ops.py
    - tests/test_kicad_pcm.py
    - tests/test_catalog_layering.py

key-decisions:
  - "Issue codes are written as literal strings (catalog.kicad_*) so later plans and greps find them; the refusal order of plan_install is KiCad state, settings, record, version rules, package, record/folder, space"
  - "Reinstall goes through plan_install(reinstall=True): refused when not recorded (catalog.kicad_not_installed), of another repository (catalog.kicad_other_repository) or when a folder is still there (catalog.kicad_present); success code catalog.kicad_reinstalled"
  - "An update's added and removed counts are of library names across both kinds (one per name, like ops.RemovePlan.nicknames); update_changes(plan, staged) gives them by kind too"
  - "names_preview takes folder= so a row that already points into the package's own folder (update, reinstall) is not reported as taken"
  - "keep_on_update refuses an update when the package, the new version or the installed version asks for it"

patterns-established:
  - "The update sets the old <kind>/<id_> folders aside into the staged download's own folder (old-<kind>), so one discard deletes both a rolled-back update and its leftovers"

requirements-completed: [CAT-10, CAT-04, CAT-09, CAT-08]

coverage:
  - id: D1
    description: "Install with KiCad's preferred version: stable 1.0 chosen over testing 2.0, the record entry at 1.0, the library folders in place"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_install_end_to_end_with_kicads_version"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every install refusal, each leaving the add-on folder and installed_packages.json unchanged and fetching nothing"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_install_refusals (10 cases)"
        status: pass
    human_judgment: false
  - id: D3
    description: "KiCad started (or its state unknown) between the preview and the write: apply refuses, nothing moved, staged download kept; the same at update and remove apply"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_kicad_started_after_the_preview"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_refused_when_kicad_runs_at_apply"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_refused_when_kicad_runs_at_apply"
        status: pass
    human_judgment: false
  - id: D4
    description: "Rollback: a failed record write or a failed move leaves KiCad's folders and record exactly as before, for install, update and remove"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_rollback_when_the_record_write_fails"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_rollback"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_restores_on_failure"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_restores_when_a_folder_cannot_be_set_aside"
        status: pass
    human_judgment: false
  - id: D5
    description: "No library-table row and no KiCad settings file is written by install, update, reinstall or remove (D-46); success texts follow lib_auto_add and lib_auto_remove"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_tables_are_never_written"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_no_table_is_written_by_update_reinstall_or_remove"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_success_text_follows_lib_auto_add"
        status: pass
    human_judgment: false
  - id: D6
    description: "Update the safe way (D-49): new version staged, old set aside, record written (pinned and repository kept), old deleted last; refusals for not recorded, pinned, other repository, no newer version, keep_on_update, KiCad running or unknown; counts in the number's form"
    requirement: CAT-04
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_end_to_end"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_lists_libraries_added_and_removed"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_refusals"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_update_never_deletes_first"
        status: pass
    human_judgment: false
  - id: D7
    description: "Remove is narrow: only the package's own folders of KiCad's eight kinds and its entry; neighbour package kept; links never followed; plugin and other-repository records refused"
    requirement: CAT-04
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_end_to_end"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_refusals"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_remove_never_follows_a_link"
        status: pass
    human_judgment: false
  - id: D8
    description: "Reinstall of a recorded library with its folders gone installs the preferred version and keeps pinned and the repository; refused with a folder present"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_reinstall"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_reinstall_is_refused_while_a_folder_is_there"
        status: pass
    human_judgment: false
  - id: D9
    description: "discard deletes a waiting or rolled-back download and refuses a folder outside the staging folder; leftovers older than an hour are cleaned at the start of every stage"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_discard_and_clean"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_stage_install_cleans_old_leftovers_first"
        status: pass
    human_judgment: false
  - id: D10
    description: "KiCad's names preview (lib_prefix + stem, names already in KiCad's tables) and the clashes with stock, Atomic_/Custom and other catalog libraries (CAT-08, D-20), nothing renamed"
    requirement: CAT-08
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_names_preview"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_names_preview_lists_clashes"
        status: pass
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_stage_install_passes_the_clash_maps"
        status: pass
    human_judgment: false

duration: 16min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 33: The KiCad-way install, update, remove and reinstall Summary

**Install, reinstall, update and remove of a library of KiCad's add-on list now run as plan -> stage -> apply in `catalog/pcm_ops.py`: KiCad's version rules, every refusal with a plain reason, KiCad's state asked at the plan and again at the start of every apply (a check that fails counts as open), a backup of KiCad's record, folders set aside before anything moves in, the record written last, every step undone on failure, nothing deleted before the new version is in place (D-49), and no library-table row written (D-46). `kicad_pcm.names_preview` gives KiCad's names, the names already in its tables and the clashes with other libraries (CAT-08).**

## Performance

- **Duration:** about 16 min
- **Started:** 2026-11-30T15:42:25Z
- **Completed:** 2026-11-30T15:58Z
- **Tasks:** 3 (1 tracer, 2 auto), each RED then GREEN
- **Files modified:** 6

## Accomplishments

- Tracer (Task 1): the full install path, with KiCad's preferred version (the 17-32 carry-over is closed: `plan_install` no longer picks the first stable version), every refusal of the must-haves, the re-check after the preview, rollback on a failed write or a failed move, the lib_auto_add text, and the table sentinel.
- Update (Task 2, D-49): new version staged, old folders set aside into the staged download's folder, new folders moved in, record written with the old entry's `pinned`, `repository_id` and `repository_name`, old folders deleted last; a recording test proves the order.
- Remove, reinstall, discard, staging cleanup and the names preview (Task 3).

## Module surface as coded (for 17-34 to 17-36)

**`catalog/pcm_ops.py`** (every `running` defaults to `kicad_process.kicad_running_strict`; every plan and every apply starts with `closed_check(running)`)

- `InstallPlan(identifier, folder_id, name, package_json, version, version_status, download_url, download_sha256, download_size, install_size, setup: KicadSetup | None, refusals, kicad_open, reinstall=False)` (`setup` is None only when KiCad's settings were not found).
- `Staged(plan, folder, tree, kinds, symbol_names, footprint_names, warnings, names: NamesPreview | None = None)`; `symbol_names` / `footprint_names` are stems, `names` holds KiCad's names.
- `plan_install(setup: KicadSetup | Issue, package: dict, installed: InstalledFile | Issue, *, running, free_space=shutil.disk_usage, reinstall=False) -> InstallPlan`.
- `stage_install(plan, *, fetch=None, progress=None, cancel=None, stock_sym=frozenset(), stock_fp=frozenset(), own=None, other_catalog=None) -> Staged | Issue`: returns `plan.refusals[0]` when there are refusals (no fetch); then `clean_staging(third_party)` (its Issues go into `Staged.warnings`); then as before; `Staged.names` from `kicad_pcm.names_preview(..., folder=plan.folder_id)`.
- `apply_install(staged, *, running, backup_root=None, now=time.time) -> list[Issue]`.
- `UpdatePlan(identifier, folder_id, name, installed: InstalledPackage | None, install: InstallPlan, old_symbols, old_footprints, refusals, kicad_open)` (`old_*` are stems of the installed version on disk; `install.refusals == refusals`).
- `plan_update(setup, package, installed, *, running, free_space) -> UpdatePlan`; `stage_update(plan, **same keywords as stage_install) -> Staged | Issue`; `apply_update(staged, plan, *, running, backup_root=None, now=time.time) -> list[Issue]`.
- `LibraryChanges(added_symbols, added_footprints, removed_symbols, removed_footprints)` with properties `added` and `removed` (names across both kinds, one per name); `update_changes(plan, staged) -> LibraryChanges` (KiCad's names, `lib_prefix` + stem).
- `RemovePlan(identifier, folder_id, name, version, folders, symbol_names, footprint_names, size_bytes, auto_remove, refusals, kicad_open, setup=None)` (`symbol_names` / `footprint_names` here are KiCad's names with the prefix; `folders` are `<3rdparty>/<kind>/<folder_id>` in KINDS order, links never).
- `plan_remove(setup, identifier, installed, *, running) -> RemovePlan`; `apply_remove(plan, *, running, backup_root=None) -> list[Issue]`.
- `discard(staged) -> Issue | None`; `clean_staging(third_party, *, older_than_s=3600.0, now=time.time) -> list[Issue]`.

**Issue codes and texts (ERROR unless noted)**

| Code | Where | Text |
|------|-------|------|
| `catalog.kicad_running` | every plan and apply | `KICAD_RUNNING_TEXT` with the process names |
| `catalog.kicad_unknown` | every plan and apply | `KICAD_UNKNOWN_TEXT` |
| `kicad.not_found`, `kicad.no_addon_folder`, `kicad.installed_unknown`, ... | plans | the Issue of `locate` / `read_installed` itself |
| `catalog.kicad_not_installable` | install, update | the `kicad_pcm.install_reason` text |
| `catalog.kicad_no_check` | install, update | `kicad_pcm.NO_CHECK_TEXT` |
| `catalog.kicad_not_library` | install, update, remove | `NOT_LIBRARY_TEXT` "This package is not a library, so the catalog leaves it to KiCad's Plugin and Content Manager." |
| `catalog.bad_identifier`, `kicad.package_incomplete` | install, update | as in 17-28 |
| `catalog.kicad_installed` | install plan and apply | "{name} is already installed in KiCad." |
| `catalog.kicad_folder_exists` | install plan and apply | `FOLDER_EXISTS_TEXT` "KiCad's add-on folder already has a folder for {name}, but KiCad has no record of it. Open KiCad's Plugin and Content Manager first, or delete the folder {folder}." (folder as posix path; names compared with casefold over KINDS) |
| `catalog.no_space` | install, update | ops wording: "There is not enough free space on {drive} for {name}. It needs about {needs} plus a safety margin of {margin}, and {drive} has {free} free. Free some space, then try again." (needs = download + 2 x install size; margin max(500 MB, 25 %)) |
| `catalog.kicad_not_installed` | reinstall, update, remove | "{name} is not installed in KiCad, so there is nothing to {reinstall/update/remove}." |
| `catalog.kicad_other_repository` | reinstall, update, remove | "{name} was installed from {repository}. {Reinstall/Update/Remove} it with KiCad's Plugin and Content Manager." |
| `catalog.kicad_present` | reinstall plan and apply | `PRESENT_TEXT` "The folders of {name} are still in KiCad's add-on folder, so there is nothing to reinstall." |
| `catalog.kicad_pinned` | update | `PINNED_TEXT` |
| `catalog.kicad_current` | update | `CURRENT_TEXT` "{name} {version} is the newest version on KiCad's add-on list for this KiCad, so there is nothing to update." |
| `catalog.kicad_keeps_files` | update | `KEEPS_FILES_TEXT` |
| `catalog.kicad_link` | update apply, remove plan and apply | `LINK_TEXT` |
| `catalog.kicad_record_changed` | every apply | `RECORD_CHANGED_TEXT` "KiCad's record of {name} changed since the preview, so nothing was changed. Look at it again, then try again." |
| `catalog.move_failed` | install, update apply | "Could not move the download into place: ..." / update set-aside: `SET_ASIDE_TEXT` |
| `catalog.kicad_remove_failed` | remove apply | `REMOVE_FAILED_TEXT` (a folder could not be set aside) or `REMOVE_UNWRITTEN_TEXT` (record write failed; the write's Issue follows); both end "KiCad's record of it was kept." |
| `catalog.kicad_added` (SUCCESS) | install | "Added {name} {version} to KiCad's add-on folder. " + `AUTO_ADD_TEXT` or `NO_AUTO_ADD_TEXT` |
| `catalog.kicad_reinstalled` (SUCCESS) | reinstall | "Reinstalled {name} {version} in KiCad's add-on folder. " + the same tail |
| `catalog.kicad_updated` (SUCCESS) | update | `UPDATED_TEXT` "Updated {name} to {version}: {n library/libraries} added, {n} removed. KiCad sees the new version the next time it starts." |
| `catalog.kicad_removed` (SUCCESS) | remove | "Removed {name} from KiCad's add-on folder. " + `AUTO_REMOVE_TEXT` or `NO_AUTO_REMOVE_TEXT` |
| `catalog.kicad_leftover` (WARNING) | update, remove | `LEFTOVER_TEXT`, `REMOVE_LEFTOVER_TEXT`, `NOT_PUT_BACK_TEXT` |
| `fs.remove_outside` | discard | "{folder} is not a download folder of the catalog, so it was left alone." |

**`catalog/kicad_pcm.py`**: `library_names(third_party, folder) -> (symbol stems, footprint stems)`; `SYMBOL_TABLE`, `FOOTPRINT_TABLE`; `taken_names(setup) -> frozenset[str]` (row names of both global tables, read only; unreadable gives empty); `NamesPreview(prefix, symbols, footprints, taken, auto_add, collisions=())`; `names_preview(setup, symbols, footprints, *, stock_sym=frozenset(), stock_fp=frozenset(), own=None, other_catalog=None, folder="")`. Layering: `catalog.kicad_pcm` may import `kicad_files` and `catalog.validate`.

## Task Commits

1. **Task 1 (tracer): the full install path** - `0c192ae` (test, RED), `47ecbf7` (feat, GREEN)
2. **Task 2: the safe update** - `0a2f324` (test, RED), `4339394` (feat, GREEN)
3. **Task 3: remove, reinstall, discard, cleanup, names preview** - `89808a3` (test, RED), `3851c4c` (feat, GREEN)

**Plan metadata:** the docs commit that holds this file, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/catalog/pcm_ops.py` - install (full), reinstall, update, remove, discard, clean_staging
- `kicad_lib_manager/catalog/kicad_pcm.py` - library_names, taken_names, NamesPreview, names_preview
- `tests/pcmfixtures.py` - version and record builders, library files, folder placing, a free-space fake
- `tests/test_pcm_ops.py`, `tests/test_kicad_pcm.py` - the behaviour tests; `tests/test_catalog_layering.py` - the kicad_pcm entry

## Decisions Made

See `key-decisions` above.

## Deviations from Plan

### Auto-fixed Issues

1. **[Rule 2 - Missing critical] Reinstall refusals.** The plan says reinstall needs a record and no folder; the plan also refuses a reinstall of another repository's record (D-40: never touch it) and gives the cases their own codes (`catalog.kicad_not_installed`, `catalog.kicad_other_repository`, `catalog.kicad_present`). Committed in `47ecbf7`.
2. **[Rule 2 - Missing critical] `names_preview(..., folder=)`.** Without it the package's own rows (after an update or a reinstall) would be listed as taken, although KiCad keeps them (same URI). Committed in `3851c4c`.
3. **[Rule 2 - Missing critical] Links refused at update apply** (`catalog.kicad_link`), as at remove: a link in place of a package folder is never moved or followed. Committed in `4339394`.
4. **[Rule 3 - Blocking] Test fixes during GREEN:** two test worlds wrote their zip before their folder existed (mkdir added); a shell round-trip halved backslashes in an inline script (applied through a script file instead).

### Notes

- **Key link `remove_tree(folder, inside=<3rdparty>/<kind>)`:** as Task 3's action says, nothing is deleted in place; every delete is of folders already set aside into `<3rdparty>/.lib-manager-staging`, through `fsutil.remove_tree(..., inside=<3rdparty>/.lib-manager-staging)` (`_remove`).
- **`stage_install` now returns the plan's first refusal** without fetching (it did not before); `test_install_refusals` pins it.
- **`RemovePlan` has an extra `setup` field** (apply needs it); its library names carry the prefix, unlike `Staged`'s stems.
- **The quick parallel run** (Task 3 acceptance) was left to the orchestrator's post-wave gate, as instructed; the plan's three automated commands pass (272 tests across `test_pcm_ops`, `test_pcm_download`, `test_pcm_zip`, `test_kicad_pcm`, `test_catalog_layering`), as do `test_catalog_validate`, `test_catalog_status`, `test_catalog_addons`, `test_custom_literals`.

**Total deviations:** 3 auto-fixed (Rule 2) and 1 blocking test fix. **Impact:** safety additions within the plan's threat model; no scope creep.

## Issues Encountered

None beyond the test fixes above.

## Known Stubs

None.

## Threat Flags

None. The surface is the plan's threat model (T-17-95 to T-17-99): set aside before moving in and undo in reverse, narrow remove with links refused, no table writer, KiCad's state asked first in every apply with `kicad_running_strict`, space checked in every plan.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-34 can wire `CatalogServices` to `plan_install` / `stage_install` / `apply_install`, `plan_update` / `stage_update` / `apply_update`, `plan_remove` / `apply_remove`, `discard`, and show `Staged.names` (KiCad's names, `taken`, `auto_add`, `collisions`) and `update_changes` on the preview pages. The window still uses none of this, so nothing the owner sees has changed. `CLAUDE.md` is untouched.

## TDD Gate Compliance

Each task has a `test(17-33)` RED commit followed by a `feat(17-33)` GREEN commit. Task 1's RED failed on the refusal and lib_auto_add assertions; Tasks 2 and 3 failed because the update, remove and names-preview functions did not exist yet (the tests ran and failed on the missing behaviour; one collection error in Task 2's first RED run was fixed before the commit). `test_reinstall` passed at Task 3's RED because reinstall landed with the Task 1 install path.

## Self-Check: PASSED

- Modified files exist; commits `0c192ae`, `47ecbf7`, `0a2f324`, `4339394`, `89808a3`, `3851c4c` are ancestors of HEAD on `main`
- Acceptance greps: `def test_rollback_when_the_record_write_fails` (1), `def test_tables_are_never_written` (1), `catalog.kicad_folder_exists` in pcm_ops.py (1), `def apply_update` (1), `def test_update_never_deletes_first` (1), `def apply_remove` (1), `def names_preview` (1), `def test_remove_restores_on_failure` (1), `find_collisions` in kicad_pcm.py (2), `def test_names_preview_lists_clashes` (1)
- The three automated commands pass; the quick parallel run is left to the orchestrator

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
