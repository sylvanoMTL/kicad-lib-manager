---
phase: "17"
slug: "library-catalog"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-11-27"
---

# Phase 17 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.x + pytest-qt + pytest-xdist + pytest-timeout (`requirements-dev.txt`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `env/Scripts/python.exe -m pytest tests/<module>.py -n 0` (one module); whole quick run `env/Scripts/python.exe -m pytest` |
| **Full suite command** | `env/Scripts/python.exe -m pytest --full` (one slow module: `env/Scripts/python.exe -m pytest tests/<module>.py --full -n 0`) |
| **Estimated runtime** | ~90 seconds (quick), ~7 min (`--full`) |

Real git (`file://` bare repositories) only runs in `@pytest.mark.slow` tests (the conftest tripwire fails any non-slow test that starts `git init` / `git clone`). The quick run covers the catalog logic through pure functions, a `FakeNet` for the add / update / remove / reinstall state machines, recording-starter argv tests for `catalog/gitnet.py`, and real Python child processes for `procs.StreamedProcess`. See `17-RESEARCH.md` § Validation Architecture.

---

## Sampling Rate

- **After every task commit:** Run the task's own test module(s) with `-n 0`
- **After every plan wave:** Run `env/Scripts/python.exe -m pytest` (quick run); after a wave that adds or edits slow modules, also run those modules with `--full -n 0`
- **Before `/gsd-verify-work`:** `env/Scripts/python.exe -m pytest --full` must be green
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
One row per plan (the tasks of a plan share its test modules; every automated task carries its `<automated>` command in the PLAN). Commands run from the repo root with `env/Scripts/python.exe -m pytest ... -n 0`; slow modules add `--full`. Threat refs are the plan's own `<threat_model>` rows, verified in `17-SECURITY.md`.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 17-01-T1..T2 | 01 | 1 | CAT-02, CAT-05, CAT-11 | 17-01 TM | streamed child killed as a tree, no console | unit + slow | `tests/test_procs_stream.py tests/test_catalog_tracer.py` (tracer slow) | ✅ | ✅ green |
| 17-02-T1..T2 | 02 | 1 | (todo: migration timers) | — | — | qtbot | `tests/test_migration_dialog.py` | ✅ | ✅ green |
| 17-03-T1..T2 | 03 | 2 | CAT-11, CAT-07, CAT-04 | 17-03 TM | https only, hooks/credentials/recursion off, allow-list | unit (argv, AST) + slow | `tests/test_gitnet.py tests/test_catalog_layering.py`; slow `tests/test_catalog_gitnet_git.py --full` | ✅ | ✅ green |
| 17-04-T1..T2 | 04 | 2 | CAT-03, CAT-05, CAT-06, CAT-09, CAT-10 | 17-04 TM | URL / id / branch / variable-name rules, typed manifest | unit | `tests/test_catalog_urls.py tests/test_catalog_manifest.py tests/test_catalog_curated.py tests/test_catalog_vars.py tests/test_catalog_licences.py` | ✅ | ✅ green |
| 17-05-T1..T3 | 05 | 3 | CAT-05, CAT-06, CAT-08, CAT-12 | 17-05 TM | `.staging` skipped, catalog sources scanned | unit | `tests/test_scan_catalog.py tests/test_scan_source.py tests/test_table_descriptions.py tests/test_catalog_path_vars.py tests/test_layering.py` | ✅ | ✅ green |
| 17-06-T1..T2 | 06 | 4 | CAT-02, CAT-03, CAT-08, CAT-10 | 17-06 TM | staging refusals (links, LFS, KiCad 5, PCM-only), collisions | unit | `tests/test_catalog_validate.py tests/test_catalog_detect_vars.py` | ✅ | ✅ green |
| 17-07-T1..T2 | 07 | 5 | CAT-02, CAT-03, CAT-05, CAT-06, CAT-08, CAT-09, CAT-10 | 17-07 TM | nothing written before Add; API answer typed and capped | unit (FakeNet) | `tests/test_catalog_ops.py tests/test_catalog_githubapi.py tests/test_fsutil.py` | ✅ | ✅ green |
| 17-08-T1..T2 | 08 | 5 | CAT-12, CAT-05 | 17-08 TM | — | unit | `tests/test_third_party_sources.py tests/test_install_verify.py tests/test_importer_layering.py` | ✅ | ✅ green |
| 17-09-T1..T2 | 09 | 5 | CAT-12 | 17-09 TM | three pass checks, rollback tag | unit + slow | `tests/test_wurth_to_catalog.py --full` | ✅ | ✅ green |
| 17-10-T1..T3 | 10 | 6 | CAT-01, CAT-04, CAT-07, CAT-10, CAT-11 | 17-10 TM | update refused on local changes, containment before delete | unit + slow | `tests/test_catalog_status.py tests/test_catalog_ops_update.py`; slow `tests/test_catalog_ops_git.py --full` | ✅ | ✅ green |
| 17-11-T1..T3 | 11 | 7 | CAT-01, CAT-07, CAT-06 | 17-11 TM | — | qtbot | `tests/test_catalog_dialog.py tests/test_catalog_dialog_geometry.py` | ✅ | ✅ green |
| 17-12-T1..T2 | 12 | 8 | CAT-07, CAT-01, CAT-05, CAT-06 | 17-12 TM | startup check never blocks, silent offline | qtbot | `tests/test_main_window_catalog.py tests/test_main_window.py tests/test_startup.py` | ✅ | ✅ green |
| 17-13-T1..T2 | 13 | 8 | CAT-02, CAT-03, CAT-08, CAT-09 | 17-13 TM | licence before download, Cancel deletes the copy | qtbot | `tests/test_catalog_dialog_add.py tests/test_catalog_pages.py` | ✅ | ✅ green |
| 17-14-T1..T2 | 14 | 9 | CAT-05, CAT-06, CAT-08, CAT-12, CAT-04 | 17-14 TM | path variables only through the confirm | qtbot | `tests/test_main_window_catalog_jobs.py tests/test_catalog_selection.py` | ✅ | ✅ green |
| 17-15-T1..T2 | 15 | 9 | CAT-04, CAT-06, CAT-01 | 17-15 TM | Keep Library default, Ctrl+Return never removes | qtbot | `tests/test_catalog_dialog_update.py` | ✅ | ✅ green |
| 17-16-T1..T2 | 16 | 10 | CAT-01, CAT-10, CAT-11 | — | — | unit | `tests/test_help_dialog.py tests/test_docs_split.py` | ✅ | ✅ green |
| 17-17-T1..T2 | 17 | 11 | CAT-09, CAT-02, CAT-03, CAT-07, CAT-11 | — | — | owner check | manual-only (see below) | — | ✅ owner PASS |
| 17-18-T1..T2 | 18 | 17 | CAT-09 | 17-18 TM | — | unit | `tests/test_catalog_curated.py tests/test_catalog_status.py` | ✅ | ✅ green |
| 17-19-T1..T3 | 19 | 18 | CAT-12, CAT-06, CAT-09 | — | — | owner rehearsal (+ fixes covered by `tests/test_gitnet.py tests/test_wurth_to_catalog.py`) | manual-only (see below) | ✅ | ✅ owner PASS |
| 17-20-T1..T2 | 20 | 19 | CAT-12, CAT-06, CAT-09 | — | — | owner live run (+ fix covered by `tests/test_wurth_to_catalog.py`) | manual-only (see below) | ✅ | ✅ owner PASS |
| 17-21-T1..T3 | 21 | 12 | CAT-02, CAT-01, CAT-04 | 17-21 TM | — | unit + qtbot | `tests/test_catalog_ops.py tests/test_catalog_ops_update.py tests/test_catalog_names.py tests/test_catalog_dialog.py tests/test_catalog_dialog_add.py tests/test_catalog_dialog_update.py` | ✅ | ✅ green |
| 17-22-T1..T3 | 22 | 13 | CAT-01, CAT-09, CAT-11 | 17-22 TM | fixed host, SHA-256 checked list, size cap | unit | `tests/test_catalog_addons.py tests/test_catalog_layering.py tests/test_catalog_licences.py` | ✅ | ✅ green |
| 17-23-T1..T3 | 23 | 13 | CAT-02, CAT-05, CAT-01 | 17-23 TM | — | unit + qtbot | `tests/test_refresh_overlay.py tests/test_scanner_issues.py tests/test_main_window_catalog_jobs.py tests/test_scan_source.py` | ✅ | ✅ green |
| 17-24-T1..T3 | 24 | 14 | CAT-05, CAT-08, CAT-10, CAT-06 | 17-24 TM | — | unit | `tests/test_catalog_names.py tests/test_catalog_manifest.py tests/test_catalog_validate.py tests/test_scan_catalog.py` | ✅ | ✅ green |
| 17-25-T1..T3 | 25 | 15 | CAT-01, CAT-02, CAT-03, CAT-09 | 17-25 TM | — | qtbot | `tests/test_catalog_dialog.py tests/test_catalog_pages.py tests/test_catalog_status.py tests/test_catalog_ops.py` | ✅ | ✅ green |
| 17-26-T1..T2 | 26 | 16 | CAT-01, CAT-09, CAT-10 | — | — | unit | `tests/test_help_dialog.py tests/test_docs_split.py` | ✅ | ✅ green |
| 17-27-T1..T3 | 27 | 15 | CAT-12, CAT-09 | 17-27 TM | scratch root isolates all app state | unit | `tests/test_scratch_root.py tests/test_startup.py tests/test_layering.py` | ✅ | ✅ green |
| 17-28-T1..T3 | 28 | 20 | CAT-10, CAT-09 | 17-28 TM | backup + atomic write of KiCad's record, refusal while KiCad runs | unit | `tests/test_kicad_pcm.py tests/test_pcm_ops.py tests/test_catalog_layering.py` | ✅ | ✅ green |
| 17-29-T1..T3 | 29 | 21 | CAT-09, CAT-01, CAT-10 | — | — | unit + qtbot | `tests/test_catalog_curated.py tests/test_catalog_status.py tests/test_third_party_sources.py tests/test_main_window_catalog.py` | ✅ | ✅ green |
| 17-30-T1..T3 | 30 | 21 | CAT-10, CAT-11, CAT-02 | 17-30 TM | SHA-256 checked zip, pre-scan refuses traversal / links / bombs | unit | `tests/test_pcm_zip.py tests/test_pcm_download.py tests/test_package_zip.py` | ✅ | ✅ green |
| 17-31-T1..T3 | 31 | 21 | CAT-10, CAT-05 | 17-31 TM | read-only KiCad add-ons group | unit + qtbot | `tests/test_scan_addons.py tests/test_main_window_addons.py tests/test_library_table_widget.py` | ✅ | ✅ green |
| 17-32-T1..T3 | 32 | 22 | CAT-09, CAT-10, CAT-01, CAT-07 | 17-32 TM | — | unit | `tests/test_catalog_addons.py tests/test_catalog_status.py tests/test_kicad_pcm.py` | ✅ | ✅ green |
| 17-33-T1..T3 | 33 | 23 | CAT-10, CAT-04, CAT-09, CAT-08 | 17-33 TM | rollback when the record write fails, pinned never updated | unit | `tests/test_pcm_ops.py tests/test_kicad_pcm.py` | ✅ | ✅ green |
| 17-34-T1..T3 | 34 | 24 | CAT-09, CAT-10, CAT-01, CAT-02, CAT-08 | 17-34 TM | re-check KiCad closed at apply | qtbot | `tests/test_catalog_dialog_kicad.py tests/test_catalog_dialog_add.py` | ✅ | ✅ green |
| 17-35-T1..T3 | 35 | 25 | CAT-01, CAT-03, CAT-09, CAT-10 | 17-35 TM | — | unit + qtbot | `tests/test_catalog_dialog_kicad.py tests/test_catalog_ops.py tests/test_catalog_status.py tests/test_kicad_pcm.py` | ✅ | ✅ green |
| 17-36-T1..T3 | 36 | 26 | CAT-04, CAT-07, CAT-10, CAT-09 | 17-36 TM | — | unit + qtbot | `tests/test_catalog_dialog_kicad.py tests/test_kicad_pcm.py tests/test_main_window_addons.py` | ✅ | ✅ green |
| 17-37-T1..T3 | 37 | 27 | CAT-09, CAT-10, CAT-01 | — | — | unit | `tests/test_help_dialog.py tests/test_docs_split.py` | ✅ | ✅ green |
| 17-38-T1..T3 | 38 | 28 | CAT-09, CAT-10, CAT-04, CAT-07 | — | — | owner check (T1 gate: `pytest --full`) | manual-only (see below) | — | ✅ owner PASS |
| 17-39-T1..T3 | 39 | 29 | CAT-01 | — | — | qtbot | `tests/test_catalog_dialog.py tests/test_catalog_dialog_kicad.py tests/test_catalog_dialog_geometry.py tests/test_catalog_pages.py tests/test_main_window_addons.py` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

### Requirement coverage

| Requirement | Automated coverage | Owner check |
|-------------|--------------------|-------------|
| CAT-01 | `test_catalog_status`, `test_catalog_dialog*`, `test_catalog_pages` | 17-38 |
| CAT-02 | `test_procs_stream`, `test_gitnet`, `test_catalog_ops`, `test_catalog_dialog_add`; slow `test_catalog_ops_git` | 17-17 |
| CAT-03 | `test_catalog_urls`, `test_catalog_validate`, `test_catalog_githubapi` | 17-17 |
| CAT-04 | `test_catalog_ops`, `test_catalog_ops_update`, `test_catalog_dialog_update`, `test_pcm_ops`; slow `test_catalog_ops_git` | 17-38 |
| CAT-05 | `test_catalog_manifest`, `test_scan_catalog`, `test_table_descriptions`, `test_third_party_sources` | 17-20 |
| CAT-06 | `test_catalog_vars`, `test_catalog_path_vars`, `test_catalog_detect_vars`, `test_kicad_config`, `test_main_window_catalog_jobs` | 17-19, 17-20 |
| CAT-07 | `test_catalog_status`, `test_main_window_catalog`, `test_kicad_pcm` | 17-17, 17-38 |
| CAT-08 | `test_catalog_validate`, `test_catalog_selection`, `test_main_window_catalog_jobs` | — |
| CAT-09 | `test_catalog_curated`, `test_catalog_addons`, `test_kicad_pcm` | 17-17, 17-20, 17-38 |
| CAT-10 | `test_kicad_pcm`, `test_pcm_zip`, `test_pcm_download`, `test_pcm_ops`, `test_scan_addons` | 17-38 |
| CAT-11 | `test_catalog_layering`, `test_gitnet`, `test_procs`, `test_gitops`, `test_layering`; slow `test_catalog_gitnet_git` | 17-17 (GCM window check skipped by the owner) |
| CAT-12 | `test_wurth_to_catalog` (quick + slow), `test_third_party_sources`, `test_scratch_root` | 17-19, 17-20 |

Audit run 2026-12-01: quick run 5795 passed, 3 skipped (budget 10), 43 corpus deselected; slow catalog modules (`test_catalog_ops_git`, `test_catalog_gitnet_git`, `test_wurth_to_catalog`) 47 passed with `--full`.

---

## Wave 0 Requirements

New test modules named in `17-RESEARCH.md` § "Phase Requirements -> Test Map" (`test_catalog_*.py`, `test_gitnet.py`, `test_procs_stream.py`, `test_scan_catalog.py`, `test_wurth_convert.py`, `test_main_window_catalog.py`), the `make_third_party` builder beside `tests/collectionfixtures.make_collection`, the `FakeNet` fixture and the slow `file://` bare-repo builder. New slow modules are added to the "run before every publish" list in `tests/README.md`.

**Addendum 2026-11-30 (D-38 to D-49, KiCad-list libraries the KiCad way):** new quick (non-slow) test modules `tests/test_kicad_pcm.py`, `tests/test_pcm_zip.py`, `tests/test_pcm_download.py`, `tests/test_pcm_ops.py` and `tests/test_scan_addons.py`, built on fake package zips, a fake downloader, a fake KiCad list and an isolated add-on folder (the Documents `3rdparty` folder is isolated per test like KiCad's settings folder); edits to `test_catalog_addons.py`, `test_catalog_status.py`, `test_catalog_ops.py`, `test_catalog_curated.py`, `test_catalog_layering.py`, `test_main_window_catalog.py` and `test_userdirs.py`; the SparkFun test migration (D-44) moves the tests that use SparkFun as a curated sample onto a sample curated entry in the fixtures. No new slow or skipped test. See `17-RESEARCH.md` § Phase Requirements -> Test Map, rows CAT-09 (reworded) to D-44.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real-network clone, scan, 3D paths and path variables of Würth, SparkFun, Alternate-KiCad-Library | CAT-09 | Tests never use the network (D-22, owner-run) | Add each through the real catalog on the owner's machine; record pass/fail and reason |
| Würth conversion rehearsal and live run with the three pass checks | CAT-12 | Touches the owner's main checkout KiCad reads (D-24..D-27) | Rehearsal on a `--no-local` copy with a scratch KiCad config, then the live run behind the rollback tag |
| Git Credential Manager window does not appear for a private URL | CAT-11 | Could open a window on the owner's desktop | Owner runs the command recorded in `17-RESEARCH.md` |
| KiCad-list libraries the KiCad way: the three add-ons KiCad installed read Installed; install, update and remove of a small listed library seen from both the app and KiCad's Plugin and Content Manager; refusal while KiCad runs; pinned and offline cases; the read-only KiCad add-ons group | CAT-09, CAT-10 (D-45) | Writes KiCad's own add-on folder and installed list; needs KiCad's window to confirm | Rehearsal with `--scratch-root` first, then the live run with KiCad closed, following `17-RESEARCH.md` § Owner-run UAT, Addendum 2026-11-30 steps 1-8 |

---

Results of the owner-run checks: 17-17 PASS (real-network Add, Cancel, real update; the offline and private-address / Git Credential Manager checks were skipped by the owner), 17-19 rehearsal PASS, 17-20 live Würth conversion PASS (CAT-12, CAT-06), 17-38 KiCad-way check PASS with a findings list fixed in 17-39.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies (the owner-check plans 17-17, 17-19, 17-20, 17-38 are manual by design)
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references (`test_wurth_convert` shipped as `test_wurth_to_catalog.py`, the carry-over in `test_main_window_catalog_jobs.py`, the scratch switch in `test_scratch_root.py`)
- [x] No watch-mode flags
- [x] Feedback latency < 120s (quick run about 102 s)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-01 (validate-phase audit, no gaps)

## Validation Audit 2026-12-01

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
