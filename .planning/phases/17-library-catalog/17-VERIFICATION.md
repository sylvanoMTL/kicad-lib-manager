---
phase: 17-library-catalog
verified: 2026-12-01T12:00:00Z
status: passed
score: 5/5 must-haves verified
covered_files: [".planning/phases/17-library-catalog/17-01-PLAN.md", ".planning/phases/17-library-catalog/17-01-SUMMARY.md", ".planning/phases/17-library-catalog/17-02-PLAN.md", ".planning/phases/17-library-catalog/17-02-SUMMARY.md", ".planning/phases/17-library-catalog/17-03-PLAN.md", ".planning/phases/17-library-catalog/17-03-SUMMARY.md", ".planning/phases/17-library-catalog/17-04-PLAN.md", ".planning/phases/17-library-catalog/17-04-SUMMARY.md", ".planning/phases/17-library-catalog/17-05-PLAN.md", ".planning/phases/17-library-catalog/17-05-SUMMARY.md", ".planning/phases/17-library-catalog/17-06-PLAN.md", ".planning/phases/17-library-catalog/17-06-SUMMARY.md", ".planning/phases/17-library-catalog/17-07-PLAN.md", ".planning/phases/17-library-catalog/17-07-SUMMARY.md", ".planning/phases/17-library-catalog/17-08-PLAN.md", ".planning/phases/17-library-catalog/17-08-SUMMARY.md", ".planning/phases/17-library-catalog/17-09-PLAN.md", ".planning/phases/17-library-catalog/17-09-SUMMARY.md", ".planning/phases/17-library-catalog/17-10-PLAN.md", ".planning/phases/17-library-catalog/17-10-SUMMARY.md", ".planning/phases/17-library-catalog/17-11-PLAN.md", ".planning/phases/17-library-catalog/17-11-SUMMARY.md", ".planning/phases/17-library-catalog/17-12-PLAN.md", ".planning/phases/17-library-catalog/17-12-SUMMARY.md", ".planning/phases/17-library-catalog/17-13-PLAN.md", ".planning/phases/17-library-catalog/17-13-SUMMARY.md", ".planning/phases/17-library-catalog/17-14-PLAN.md", ".planning/phases/17-library-catalog/17-14-SUMMARY.md", ".planning/phases/17-library-catalog/17-15-PLAN.md", ".planning/phases/17-library-catalog/17-15-SUMMARY.md", ".planning/phases/17-library-catalog/17-16-PLAN.md", ".planning/phases/17-library-catalog/17-16-SUMMARY.md", ".planning/phases/17-library-catalog/17-17-PLAN.md", ".planning/phases/17-library-catalog/17-17-SUMMARY.md", ".planning/phases/17-library-catalog/17-18-PLAN.md", ".planning/phases/17-library-catalog/17-18-SUMMARY.md", ".planning/phases/17-library-catalog/17-19-PLAN.md", ".planning/phases/17-library-catalog/17-19-SUMMARY.md", ".planning/phases/17-library-catalog/17-20-PLAN.md", ".planning/phases/17-library-catalog/17-20-SUMMARY.md", ".planning/phases/17-library-catalog/17-21-PLAN.md", ".planning/phases/17-library-catalog/17-21-SUMMARY.md", ".planning/phases/17-library-catalog/17-22-PLAN.md", ".planning/phases/17-library-catalog/17-22-SUMMARY.md", ".planning/phases/17-library-catalog/17-23-PLAN.md", ".planning/phases/17-library-catalog/17-23-SUMMARY.md", ".planning/phases/17-library-catalog/17-24-PLAN.md", ".planning/phases/17-library-catalog/17-24-SUMMARY.md", ".planning/phases/17-library-catalog/17-25-PLAN.md", ".planning/phases/17-library-catalog/17-25-SUMMARY.md", ".planning/phases/17-library-catalog/17-26-PLAN.md", ".planning/phases/17-library-catalog/17-26-SUMMARY.md", ".planning/phases/17-library-catalog/17-27-PLAN.md", ".planning/phases/17-library-catalog/17-27-SUMMARY.md", ".planning/phases/17-library-catalog/17-28-PLAN.md", ".planning/phases/17-library-catalog/17-28-SUMMARY.md", ".planning/phases/17-library-catalog/17-29-PLAN.md", ".planning/phases/17-library-catalog/17-29-SUMMARY.md", ".planning/phases/17-library-catalog/17-30-PLAN.md", ".planning/phases/17-library-catalog/17-30-SUMMARY.md", ".planning/phases/17-library-catalog/17-31-PLAN.md", ".planning/phases/17-library-catalog/17-31-SUMMARY.md", ".planning/phases/17-library-catalog/17-32-PLAN.md", ".planning/phases/17-library-catalog/17-32-SUMMARY.md", ".planning/phases/17-library-catalog/17-33-PLAN.md", ".planning/phases/17-library-catalog/17-33-SUMMARY.md", ".planning/phases/17-library-catalog/17-34-PLAN.md", ".planning/phases/17-library-catalog/17-34-SUMMARY.md", ".planning/phases/17-library-catalog/17-35-PLAN.md", ".planning/phases/17-library-catalog/17-35-SUMMARY.md", ".planning/phases/17-library-catalog/17-36-PLAN.md", ".planning/phases/17-library-catalog/17-36-SUMMARY.md", ".planning/phases/17-library-catalog/17-37-PLAN.md", ".planning/phases/17-library-catalog/17-37-SUMMARY.md", ".planning/phases/17-library-catalog/17-38-PLAN.md", ".planning/phases/17-library-catalog/17-38-SUMMARY.md", ".planning/phases/17-library-catalog/17-39-PLAN.md", ".planning/phases/17-library-catalog/17-39-SUMMARY.md", "kicad_lib_manager/catalog/curated.py", "kicad_lib_manager/catalog/gitnet.py", "kicad_lib_manager/catalog/ops.py", "kicad_lib_manager/catalog/pcm_ops.py", "kicad_lib_manager/catalog/status.py", "kicad_lib_manager/catalog/validate.py", "kicad_lib_manager/main_window.py", "kicad_lib_manager/widgets/catalog_dialog.py", "scripts/catalog/wurth_to_catalog.py"]
covered_digest: "v4:sha256:842217a70843d4a0c5f8208d7bd816852df17e5cfc3a40ff7bd86dafeae45604"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 17: Library Catalog Verification Report

**Phase Goal:** The user can add, update and remove third-party KiCad libraries from GitHub inside the app, from a curated list or by URL, and WurthElektronik is managed this way in the owner's collection. (Criteria 4 and 5 were reworded on 2026-11-30 for the KiCad way, D-38 to D-49.)
**Verified:** 2026-12-01
**Status:** passed
**Re-verification:** No, initial verification

## Goal Achievement

### Observable Truths (ROADMAP success criteria)

| #   | Truth | Status | Evidence |
| --- | ----- | ------ | -------- |
| 1 | The catalog lists curated libraries with status, licence and size; a curated library is added with the licence shown first, a shallow clone with progress and Cancel, validated before registration, recorded as a plain clone in `catalog.json` (never a submodule), and appears in the scan and in Generate Tables | VERIFIED | `kicad_lib_manager/catalog/curated.py` holds the Wurth entry (url, branch, licence, size, vars). `ops.py` has `plan_add`, `stage_add` (download to `ThirdParty/.staging`), `register_add` (move, then record), `plan_reinstall`, `discard_staging`. `gitnet.py` clones with `--depth 1 --no-tags --no-recurse-submodules --progress`. `validate.py` checks the download before registration. `collection.py` `source_of` maps `ThirdParty/<id>` to a source and `table_generator.py` line 87 describes catalog libraries by id. A read-only scan of the owner's collection found 403 Wurth symbol libraries under `ThirdParty/WurthElektronik` and 0 warnings. The flow is licence page, Download and Check, preview, Add Library (owner-approved at 17-17), not literally one click; every element the criterion lists is present. |
| 2 | Add by URL installs a KiCad library and refuses non-KiCad, KiCad 5-only, PCM-only and private repos with a reason; every Add warns about nickname collisions (KiCad stock, other catalog, `Atomic_`) and never renames | VERIFIED | `urls.py` accepts only `https://github.com/<owner>/<repo>`. `githubapi.py` `NOT_FOUND_TEXT` covers missing and private. `validate.py` refuses in fixed order: no KiCad libraries, KiCad 5 only, Plugin and Content Manager only, Git LFS, links. Collision clashes come from `validate` and are shown unticked in the Add preview (`_clash_warning` in `ops.py`). 733 tests across the catalog modules pass (layering, curated, validate, urls, manifest, status, addons, pcm, vars, dialog). |
| 3 | Update and Remove with a confirmation naming what goes; a startup check compares remote and local commits without downloading, never blocks, and shows unknown (no error) offline | VERIFIED | `ops.plan_update` / `apply_update` and `plan_remove` / `apply_remove` exist; Update refuses a dirty clone. `status.check_updates` does one `ls-remote` per installed entry, writes no file, marks the rest UNKNOWN after the first timeout (offline), and honours `cancel`. `main_window.py` runs it on a worker (line ~2974) and the menu text carries the update count (`Ctrl+Shift+L`). The owner-run 17-17 check recorded a real update (menu showed 1 update) and Cancel; offline and private-address steps were skipped by the owner there and are covered by unit tests only. |
| 4 | Path variables a library needs are set through the old -> new confirmation; KiCad-list libraries are installed, updated and removed the KiCad way (`3rdparty`, `installed_packages.json`), never touching other repositories' add-ons; network git only in the separate hardened runner, and the commit path cannot reach the network | VERIFIED | `library_scanner.sync_kicad_path_vars(extra_vars=...)` plus `main_window._confirm_path_var_changes` ("Change KiCad path variables?", `VAR: old -> new`, No default). `catalog/pcm_ops.py` `apply_install` / `apply_update` / `apply_remove` move folders into KiCad's add-on folder and write `installed_packages.json` last, behind a backup; they refuse when KiCad runs (`kicad_process.kicad_running_strict`, which now reads a failed process list as unknown, WR-01), refuse records of other repositories (`record.official`), check target containment and undo on failure. `gitnet.py` `_BASE_CONFIG` sets https only (`protocol.allow=never`), empty credential helper and askPass, no hooks, no fsmonitor, no submodule recursion, `GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=Never`, long paths on, autocrlf off; `NET_SUBCOMMANDS` is an allow-list. `tests/test_catalog_layering.py` forbids the commit-path import closure from reaching `gitnet`, `githubapi` or `addons`. 17-38 recorded the live KiCad 10 run: install, KiCad adds its own rows, update, remove on both sides, KiCad-open refusal, pinned and offline cases all PASS. |
| 5 | Wurth works end to end and forms the curated list; KiCad's reviewed libraries come from KiCad's add-on list and are installed in KiCad's folder; Espressif is rejected with its reason; in the owner's collection WurthElektronik is a catalog entry with no missing library or 3D model | VERIFIED | `curated.CURATED` holds only Wurth (D-44); `curated.REJECTED` carries Espressif with its reason; `addons.py` reads KiCad's list. In the owner's main collection (read-only check): `.gitmodules` lists only `Custom`; `git ls-files -s` shows one gitlink (`Custom`); `catalog.json` has the `WurthElektronik` entry (`WE_3DMODEL_DIR` = `3dmodels`, licence acknowledged); `ThirdParty/WurthElektronik` exists; commit `ff0efc6` replaced the submodule (the `pre-wurth-catalog` rollback tag the summary names is not present, see Warnings). `scan_all` on that collection: 413 symbol libraries, 44 footprint libraries, 0 warnings. |

**Score:** 5/5 truths verified (0 present, behavior-unverified)

### Requirements Coverage

All 12 IDs (CAT-01 to CAT-12) appear in the `requirements:` frontmatter of at least one plan (17-02 declares none, as designed: it is the folded timer todo). No ORPHANED requirement.

| Requirement | Source plans (examples) | Status | Evidence |
| ----------- | ----------------------- | ------ | -------- |
| CAT-01 list with status, licence, size | 17-10, 17-11, 17-21, 17-25, 17-39 | SATISFIED | `status.py`, `widgets/catalog_dialog.py`, `catalog_pages.py`; dialog tests pass; 17-39 closed the owner's layout findings |
| CAT-02 add with licence, progress, Cancel, validated | 17-01, 17-07, 17-13 | SATISFIED | `ops.stage_add` / `register_add`, `gitnet.clone`, Cancel proven at 17-17 |
| CAT-03 add by URL, refusals | 17-04, 17-06, 17-07, 17-13 | SATISFIED | `urls.py`, `githubapi.py`, `validate.py` |
| CAT-04 update and remove | 17-03, 17-10, 17-15, 17-33 | SATISFIED | `ops.py` and `pcm_ops.py` plan and apply functions |
| CAT-05 plain clones in a manifest, in the scan and tables | 17-01, 17-05, 17-14 | SATISFIED | `manifest.py`, `collection.source_of`, scan of the owner's collection |
| CAT-06 path variables via old -> new | 17-05, 17-11, 17-15, 17-19, 17-20 | SATISFIED (code and live run); REQUIREMENTS.md still shows it unchecked, see Warnings | `extra_vars` in `library_scanner`, confirmation in `main_window`; 17-20 set `WE_3DMODEL_DIR` live |
| CAT-07 startup check | 17-03, 17-10, 17-12 | SATISFIED | `status.check_updates`, worker in `main_window` |
| CAT-08 collision warnings, no rename | 17-05, 17-07, 17-13 | SATISFIED | `validate` clashes, unticked in preview |
| CAT-09 Wurth verified, KiCad list, Espressif rejected | 17-17, 17-18, 17-28 and others | SATISFIED | `curated.py`, `addons.py`, owner checks 17-17, 17-19, 17-20, 17-38 |
| CAT-10 KiCad way | 17-28 to 17-38 | SATISFIED | `pcm_ops.py`, `kicad_pcm.py`, 17-38 live run on KiCad 10 |
| CAT-11 safe network git | 17-01, 17-03 | SATISFIED | `gitnet.py`, `tests/test_catalog_layering.py`, `tests/test_gitnet.py` |
| CAT-12 Wurth becomes a catalog entry | 17-08, 17-09, 17-19, 17-20 | SATISFIED (live state checked); REQUIREMENTS.md still shows it unchecked, see Warnings | owner collection state above |

### Key Link Verification

| From | To | Via | Status |
| ---- | -- | --- | ------ |
| `main_window.py` (File > Library Catalog, `Ctrl+Shift+L`) | `widgets/catalog_dialog.CatalogDialog` | `_catalog_window` with `CATALOG_SERVICES` | WIRED |
| `main_window.py` | `catalog.status.check_updates` | startup worker | WIRED |
| `main_window.py` | `library_scanner.scan_source` / `remove_source` | rescan of one source after a job | WIRED |
| catalog job result | `Change KiCad path variables?` question | `_confirm_path_var_changes` | WIRED |
| `catalog/ops.py` | `gitnet` (network), `validate`, `manifest` | direct imports allowed by `ALLOWED` in the layering test | WIRED |
| commit path (gitops, importer, commit panel, migration) | `gitnet`, `githubapi`, `addons` | forbidden, enforced by AST closure test | NOT REACHABLE (as required) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Catalog and KiCad-way modules | `env/Scripts/python.exe -m pytest tests/test_catalog_layering.py tests/test_catalog_curated.py tests/test_catalog_validate.py tests/test_catalog_urls.py tests/test_catalog_manifest.py tests/test_catalog_status.py tests/test_catalog_addons.py tests/test_kicad_pcm.py tests/test_catalog_path_vars.py tests/test_catalog_vars.py tests/test_catalog_dialog.py` | 733 passed in 7.7 s | PASS |
| Owner's collection scans clean with Wurth as catalog source | `scan_all` read-only on the main collection | 413 / 44 libraries, 0 warnings | PASS |
| Full suite (orchestrator, not re-run) | `pytest --full` | 6176 passed, 4 skipped; skip budget ok | PASS (reported) |

### Probe Execution

No probe scripts (`scripts/*/tests/probe-*.sh`) exist or are declared. Skipped.

### Anti-Patterns Found

No `TBD`, `FIXME`, `XXX`, `TODO`, `HACK` or "not implemented" markers in `kicad_lib_manager/catalog/`, `widgets/catalog_*.py`, `refresh_overlay.py`, `userdirs.py` or `scripts/catalog/`. No stubs found in the files read. Code review 17-REVIEW.md: 0 critical; WR-01 to WR-07 fixed (commits 878b6fc, a8454ff, 7a6efcb, 2d835d3, 3592f08, 545b697, e0393ad exist in history; WR-01 code confirmed in `kicad_process.py`). IN-01 to IN-10 (info) remain open and are not goal-blocking.

### Human Verification Required

None outstanding. The owner-run checks the phase depends on are recorded: 17-17 (real network), 17-19 (rehearsal), 17-20 (live Wurth conversion, KiCad shows a Wurth part with its model), 17-38 (KiCad-way run on KiCad 10). The UI review scored 18/24 (advisory).

### Warnings (non-blocking)

1. **Bookkeeping not closed:** `.planning/REQUIREMENTS.md` still shows CAT-06 and CAT-12 as `[ ]` / `Pending` (lines 53, 59, 151, 157), although 17-20's SUMMARY lists both as completed and the code and the live state support them. The ROADMAP Phase 17 line is also still `[ ]`. Update these when the phase is closed.
2. **Rollback tag absent:** 17-20's SUMMARY says the tag `pre-wurth-catalog` exists locally and on origin; neither the local tag list nor `git ls-remote --tags origin` of the owner's collection shows it (only `pre-split`, `v1.0`, `v2.0`). The summary also says the backup bundles were deleted at the owner's request, so the way back is gone. This is a safety artifact, not part of the goal, but the SUMMARY claim is not true of the repository today.
3. **Offline and private-address live steps** of 17-17 were skipped by the owner; these behaviors rest on unit tests (`test_catalog_status.py`, `test_catalog_githubapi.py`) and the offline case in 17-38 (add-on list and download offline: PASS).
4. **Info findings IN-01 to IN-10** of the code review remain open by decision (17-REVIEW-DISPOSITION.md).

### Gaps Summary

No gaps. Every ROADMAP success criterion has code, wiring, tests and a recorded owner check behind it, and the owner's real collection holds WurthElektronik as a catalog entry that scans with no missing library or model.

---

_Verified: 2026-12-01_
_Verifier: Claude (gsd-verifier)_
