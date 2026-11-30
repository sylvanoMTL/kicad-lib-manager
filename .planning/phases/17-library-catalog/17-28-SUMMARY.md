---
phase: 17-library-catalog
plan: 28
subsystem: catalog
tags: [kicad, plugin-content-manager, installed_packages.json, add-on-folder, test-isolation]

requires:
  - phase: 17-library-catalog
    provides: "17-25 status rows with a listing, 17-27 add-on list reader (addons.parse_packages, Listing)"
provides:
  - "catalog/kicad_pcm.py: KiCad's settings, add-on folder and installed_packages.json (locate, documents_folder, read_installed, kicad_package, record_entry, render, backup_installed, write_installed, kicad_view)"
  - "catalog/pcm_zip.py (first cut) and catalog/pcm_ops.py: plan_install, stage_install, apply_install, closed_check"
  - "kicad_process.kicad_running_strict (None when the process list cannot be read)"
  - "Row.kicad and row_statuses(kicad=): a listing KiCad has recorded reads Installed or Folder missing"
  - "userdirs.documents_base, fsutil.prune_backups, the autouse _isolated_addon_folder fixture (D-49)"
affects: [17-29, 17-30, 17-31, 17-32, 17-33, 17-34, 17-35, 17-38]

actuals:
  tokens: 21000
  tasks: 3
  commits: 3
plan_head_before: f5334495b5f0a6a2ce360f9d1133d5f815bb5c10
plan_head_after: e372af9955c60c3eb6565173091fb3ef3e88d8cd
commits: 3

tech-stack:
  added: []
  patterns:
    - "plan -> stage -> apply for a KiCad-way install; the record is written last and the moved folders go back to the staged tree when the write fails"
    - "a KiCad write refused while KiCad runs and when the process list cannot be read (fail closed, D-43)"
    - "status reads KiCad's record by attribute (no import of kicad_pcm)"

key-files:
  created:
    - kicad_lib_manager/catalog/kicad_pcm.py
    - kicad_lib_manager/catalog/pcm_zip.py
    - kicad_lib_manager/catalog/pcm_ops.py
    - tests/pcmfixtures.py
    - tests/test_pcm_ops.py
    - tests/test_kicad_pcm.py
  modified:
    - kicad_lib_manager/catalog/status.py
    - kicad_lib_manager/kicad_process.py
    - kicad_lib_manager/userdirs.py
    - kicad_lib_manager/fsutil.py
    - kicad_lib_manager/library_scanner.py
    - tests/conftest.py
    - tests/customfixtures.py
    - tests/test_catalog_layering.py
    - tests/test_fsutil.py

key-decisions:
  - "The autouse isolation patches kicad_pcm._known_documents_folder (the Windows known-folder lookup) and clears KICAD_DOCUMENTS_HOME and KICAD<n>_3RD_PARTY, instead of replacing documents_folder, so the rest of documents_folder (scratch first, home rules) runs for real in every test"
  - "apply_install on a failed record write moves the placed folders back into the staged tree (newest first), so the staged package survives for a retry"
  - "A plan refuses an identifier outside kicad_pcm.IDENTIFIER_RE (the add-on list's rule, copied because pcm_ops may not import addons) and apply re-checks every target resolves inside <3rdparty>/<kind>"

requirements-completed: [CAT-10, CAT-09]

coverage:
  - id: D1
    description: "A fake package zip of a listed library is unpacked into an isolated add-on folder (four library folders, no metadata.json, staging empty) and recorded in installed_packages.json in KiCad's byte-exact shape"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_tracer_install_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D2
    description: "No library-table row or KiCad settings file is written by an install (sha256 sentinel on sym-lib-table, fp-lib-table, kicad_common.json, kicad.json)"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_tracer_install_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D3
    description: "catalog status shows a recorded listing as Installed and, with its folders gone, as Folder missing"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_tracer_install_the_kicad_way"
        status: pass
    human_judgment: false
  - id: D4
    description: "An install is refused while KiCad runs and when the process list cannot be read; kicad_running still answers [] on that failure for its other callers"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_pcm_ops.py#test_unknown_kicad_state_refuses_every_write"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_process.py#test_failure_to_list_processes_is_silent"
        status: pass
    human_judgment: false
  - id: D5
    description: "KiCad's newest settings folder, the add-on folder order, the Documents rules, the scratch rule and kicad.json defaults"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_add_on_folder_order"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_scratch_isolates_the_add_on_folder"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_pcm_settings"
        status: pass
    human_judgment: false
  - id: D6
    description: "No test reaches the real Documents folder, a real KICAD<n>_3RD_PARTY or the real installed_packages.json (autouse fixture and run-level digest)"
    requirement: CAT-09
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_tests_never_see_the_real_documents"
        status: pass
    human_judgment: false
  - id: D7
    description: "KiCad's record: required keys checked before anything is written, unknown layouts refused, byte-exact CRLF/LF/BOM round trip, backups kept to ten, atomic write that keeps the old file on failure"
    requirement: CAT-10
    verification:
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_round_trip_is_byte_exact"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_unknown_layout_refuses_writes"
        status: pass
      - kind: unit
        ref: "tests/test_kicad_pcm.py#test_backup_before_write"
        status: pass
    human_judgment: false

duration: 40min
completed: 2026-11-30
status: complete
---

# Phase 17 Plan 28: KiCad add-on install slice Summary

**A library of KiCad's add-on list installs the KiCad way end to end through the services: unpacked into the add-on folder, recorded in installed_packages.json byte-exact in KiCad's own layout (no library-table row written), read back by the catalog status as Installed, with KiCad's folder-finding order, scratch/test isolation and a fail-closed KiCad-running check.**

## Performance

- **Duration:** about 40 min
- **Completed:** 2026-11-30
- **Tasks:** 3 (1 tracer, 2 auto)
- **Files modified:** 15 (6 created, 9 modified)

## Accomplishments

- Tracer (D-38): `plan_install` -> `stage_install` -> `apply_install` takes a fake package zip into `<3rdparty>/<kind>/<identifier with . as _>/` for symbols, footprints, 3dmodels and resources, leaves no `metadata.json` and an empty staging folder, and records the package last. The four-file D-46 sentinel (`sym-lib-table`, `fp-lib-table`, `kicad_common.json`, `kicad.json`) keeps its bytes.
- The record: `installed_packages.json` equals `json.dumps(data, indent=4, ensure_ascii=False, sort_keys=True)` plus one newline in the file's own EOL and BOM, entries sorted by identifier in code-point order; the entry has exactly the six keys of KiCad (`repository_id` 46f88614eade3439). Unknown layouts and missing required keys are refused before a write; a backup goes to the app's `installed_packages/<major.minor>` folder (newest 10 kept) first; the write is atomic and re-parsed.
- Finding KiCad (D-42, D-49): newest settings folder only; add-on folder from `KICAD<major>_3RD_PARTY` in `kicad_common.json`, any other `KICAD<digits>_3RD_PARTY` there, the environment, else `<Documents>/KiCad/<major.minor>/3rdparty` (KICAD_DOCUMENTS_HOME, Windows known folder, `~/Documents`, XDG rules). While `--scratch-root` is set Documents is `<scratch>/documents` and a configured folder outside the scratch folder is ignored.
- Fail closed (D-43): `kicad_process.kicad_running_strict` returns `None` when the process list cannot be read; `kicad_running` still answers `[]` there (git catalog, path-variable writes, main_window unchanged). `pcm_ops.closed_check` turns `None` into the `catalog.kicad_unknown` refusal, at plan time and again at the start of apply.
- Status: `row_statuses(..., kicad=view)` gives a listing KiCad recorded the row id = identifier, `Row.kicad` = the `InstalledPackage`, state INSTALLED, or FOLDER_MISSING when its folders are gone.

## Module surface as coded (for 17-30 to 17-35)

**`catalog/kicad_pcm.py`** (imports models, fsutil, userdirs, library_scanner): constants `OFFICIAL_URL`, `OFFICIAL_NAME`, `INSTALLED_FILE`, `SETTINGS_FILE`, `COMMON_FILE`, `KINDS` (pcm.h order), `LIBRARY_KINDS`, `STAGING_FOLDER` (`.lib-manager-staging`), `PACKAGE_KEYS`, `VERSION_KEYS`, `STATUS_ORDER`, `DEFAULT_PREFIX`, `BACKUP_FOLDER`, `BACKUPS_KEPT`, `IDENTIFIER_RE`, `UNKNOWN_LAYOUT_TEXT`. Functions `folder_id`, `repository_id`, `documents_folder(*, environ, platform)`, `_known_documents_folder()` (the ctypes lookup, patched by the suite), `locate(*, config_base, environ, platform) -> KicadSetup | Issue`, `read_installed(setup) -> InstalledFile | Issue`, `kicad_package(raw) -> dict | Issue`, `record_entry(package, version, setup, *, now: int) -> dict | Issue`, `render(installed, entries) -> str`, `backup_installed(installed, *, backup_root, version) -> Path | Issue | None`, `write_installed(installed, entries) -> Issue | None`, `kicad_view(setup, installed) -> KicadView`. Dataclasses `KicadSetup` (config_dir, version, third_party, third_party_from in settings / settings-other-version / environment / default, lib_auto_add, lib_auto_remove, lib_prefix, repository_id, repository_name, platform windows/macos/linux; property `var_name`), `InstalledPackage` (identifier, name, package_type, version, pinned, repository_id, repository_name, install_timestamp, official, present), `InstalledFile` (path, source or None, data, packages), `KicadView` (setup, issue, installed mapping).

**`catalog/pcm_zip.py`**: `Extracted(kinds, files, bytes, warnings)`, `extract_checked(zip_path, dest, *, install_size=None, longest_base=0)`: unpacks only the four library folders, skips folder entries and root files (metadata.json) and other top folders, refuses a target outside dest (`catalog.zip_refused`), removes dest on failure. The size, member, name and path-length checks of 17-30 and the D-48 warning/refusal are not here yet.

**`catalog/pcm_ops.py`** (never imports subprocess): `KICAD_RUNNING_TEXT`, `KICAD_UNKNOWN_TEXT`, `closed_check(running) -> Issue | None`, `InstallPlan`, `Staged`, `plan_install(setup, package, installed, *, running=kicad_running_strict, free_space=shutil.disk_usage, reinstall=False)`, `stage_install(plan, *, fetch, progress=None, cancel=None)`, `apply_install(staged, *, running=kicad_running_strict, backup_root=None, now=time.time) -> list[Issue]`. The version choice is still the first stable version at most the installed KiCad (17-32 replaces it).

**Issue codes:** `kicad.not_found`, `kicad.no_addon_folder`, `kicad.installed_unknown`, `kicad.installed_unreadable`, `kicad.package_incomplete`, `catalog.kicad_unknown`, `catalog.kicad_running`, `catalog.bad_identifier`, `catalog.no_version`, `catalog.already_installed`, `catalog.no_space`, `catalog.stage_failed`, `catalog.zip_refused`, `catalog.bad_target`, `catalog.folder_exists`, `catalog.move_failed`, `catalog.kicad_added` (SUCCESS).

**Texts:** `Added {name} {version} to KiCad's add-on folder. KiCad adds its libraries to its library lists the next time it starts.`; `KiCad's list of installed add-ons has a layout this app does not know, so the app does not change it.`; `KiCad's add-on list gives this library without its {key}, so the app cannot record it the way KiCad needs.`; `KiCad's settings were not found. Start KiCad once, then reopen the catalog.`; the two KiCad-open refusals as in the plan.

**Test helpers (`tests/pcmfixtures.py`):** `make_pcm_zip(path, identifier, files=None, *, extra=None) -> (sha256, size, install_size)`, `make_package(identifier, *, name, sha256, size, install_size, version, status, kicad_version, license, resources, extra_versions)`, `make_kicad_config(base, version="10.0", *, pcm=None, installed=None, third_party=None, eol="\r\n")` (installed entries are written sorted, as KiCad keeps them), `fake_fetch(zip_path)` (a fetch callable that copies the zip and records its calls in `.calls`). **Isolation:** autouse `_isolated_addon_folder` in `tests/conftest.py`; `installed_packages.json` and `kicad.json` added to `_KICAD_CONFIG_FILES` of the run-level digest. Layering entries for `catalog.kicad_pcm`, `catalog.pcm_zip`, `catalog.pcm_ops` are registered.

## Task Commits

1. **Task 1: tracer** - `669429a` (feat)
2. **Task 2: settings and add-on folder** - `9ce05cd` (feat)
3. **Task 3: the record** - `e372af9` (feat)

**Plan metadata:** the docs commit that holds this file, STATE.md and ROADMAP.md.

## Files Created/Modified

- `kicad_lib_manager/catalog/kicad_pcm.py` - KiCad's settings, add-on folder and record
- `kicad_lib_manager/catalog/pcm_zip.py` - unpack the library folders of a package zip
- `kicad_lib_manager/catalog/pcm_ops.py` - plan, stage, apply an install; the KiCad-open check
- `kicad_lib_manager/catalog/status.py` - `Row.kicad`, `row_statuses(kicad=)`
- `kicad_lib_manager/kicad_process.py` - `kicad_running_strict`; `kicad_running` answers as before
- `kicad_lib_manager/userdirs.py` - `documents_base`, `DOCUMENTS_FOLDER`
- `kicad_lib_manager/fsutil.py`, `library_scanner.py` - `prune_backups` moved, alias kept
- `tests/pcmfixtures.py`, `test_pcm_ops.py`, `test_kicad_pcm.py`, `test_fsutil.py`, `test_catalog_layering.py`, `conftest.py`, `customfixtures.py`

## Decisions Made

See `key-decisions` above. `CLAUDE.md` "Running the GUI" still lists only the settings, backups and kicad folders under `--scratch-root`; the new `documents/` folder is to be added with the docs plan (17-3x), as the plan's file list does not include `CLAUDE.md`.

## Deviations from Plan

### Auto-fixed Issues

None as bug fixes. Notes on how the plan was executed:

1. **[Plan fidelity] Validation arrived with the tracer.** `kicad_package`'s required-key check and `read_installed`'s unknown-layout refusal were written in Task 1 (the tracer needs `record_entry` to return an Issue and a readable record), so Task 3 added the backup pruning, the `fsutil.prune_backups` move and the tests for them. Same final behaviour as the plan.
2. **[Test isolation shape] The autouse fixture patches `kicad_pcm._known_documents_folder`, not `documents_folder`.** The plan said to patch `documents_folder`; patching the ctypes lookup keeps the real `documents_folder` (scratch rule, KICAD_DOCUMENTS_HOME, home rules) under test everywhere, and still gives each test its own Documents folder. `test_tests_never_see_the_real_documents` pins the result.
3. **[Test shape] The failed-write test uses a read-only file**, not a read-only folder: a folder attribute does not stop a write on Windows. `fsutil.atomic_write_bytes` reports `fs.read_only`, the old bytes stay.
4. **[Process] RED/GREEN not committed separately.** The plan is `type: execute`; each task is one commit with its tests. The tests were written with the code; no separate failing-test commit exists.
5. **[Scope] The whole quick suite was not run by me**, as the orchestrator keeps the post-wave gate; the plan's own three automated commands and the audit modules (`test_corpus_audit`, `test_custom_literals`) pass.

**Total deviations:** 0 auto-fixed bugs; 5 execution notes above. **Impact:** none on the plan's behaviour or artifacts.

## Issues Encountered

None that remain. A tool-quoting problem with heredoc scripts containing backslashes was worked around by writing the edit scripts to the scratchpad.

## Known Stubs

None. `pcm_zip.extract_checked` deliberately has only the first checks and `plan_install` the first version rule; both are scheduled (17-30, 17-32) and documented above.

## Threat Flags

None. The new surface (KiCad's installed_packages.json and add-on folder) is the one in the plan's threat model (T-17-74 to T-17-79).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

17-29 onward can build on `kicad_pcm`, `pcm_ops` and `pcm_zip`. 17-30 adds the zip checks behind `extract_checked`'s signature and the D-48 handling; 17-31 the streaming download that `stage_install`'s `fetch` takes; 17-32 KiCad's version rules in `plan_install`; 17-33 update, remove and reinstall (the `reinstall` flag and `closed_check` are in place).

## TDD Gate Compliance

The tasks carry `tdd="true"` but the plan is `type: execute`, so no plan-level gate applies. No separate `test(17-28)` commit exists; tests and code were committed together per task.

## Self-Check: PASSED

- Files created exist: kicad_pcm.py, pcm_zip.py, pcm_ops.py, tests/pcmfixtures.py, tests/test_pcm_ops.py, tests/test_kicad_pcm.py
- Commits 669429a, 9ce05cd, e372af9 are on `main`
- Plan automated commands pass (348 passed over the named modules plus layering, status, process, fsutil, scratch and isolation modules)
- Acceptance greps all print the expected counts

---
*Phase: 17-library-catalog*
*Completed: 2026-11-30*
