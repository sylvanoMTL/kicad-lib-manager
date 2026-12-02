---
phase: "18"
slug: "project-local-table-model"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-01"
---

# Phase 18 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + pytest-qt (PySide6), pytest-xdist (`-n 8 --dist worksteal`), pytest-timeout 300 s |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`; shared fixtures in `tests/conftest.py` |
| **Quick run command** | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` |
| **Full suite command** | `env/Scripts/python.exe -m pytest --full` |
| **Estimated runtime** | ~95 seconds (quick), ~330 seconds (full) |

---

## Sampling Rate

- **After every task commit:** the task's own test files with `-n 0` (for example `env/Scripts/python.exe -m pytest tests/test_kicad_project.py -x -q --tb=short -p no:cacheprovider -n 0`)
- **After every plan wave:** the quick run command
- **Before `/gsd-verify-work`:** `--full` must be green, the skip budget (`scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300`) must pass
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

Filled by the planner from `18-RESEARCH.md` § Validation Architecture (Phase Requirements -> Test Map); each plan task names its `<automated>` command there.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 18-01-01 | 01 | 1 | TBL-03, TBL-06 | T-18-01, T-18-02, T-18-05, T-18-07 | Never writes KiCad's global lists (samefile, kicad_common.json content rule); refusal order; success line names the project | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_write_tables.py tests/test_table_merge.py tests/test_layering.py -n 0 -q -p no:cacheprovider` and the nine window modules in parallel | ❌ W0 (created by the task) | ⬜ pending |
| 18-01-02 | 01 | 1 | TBL-03 (D-05) | T-18-03, T-18-04 | Lock rows 1-7; a lock entry that is not a regular file counts as unreadable; no process list without a lock entry | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ after 18-01-01 | ⬜ pending |
| 18-02-01 | 02 | 2 | TBL-03 | T-18-28, T-18-29 | Install Part refuses through the shared check; no list file created or changed | window | `env/Scripts/python.exe -m pytest tests/test_main_window_import.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-02-02 | 02 | 2 | TBL-03 | T-18-30, T-18-31 | Writer guard for every caller; Restore Backup unguarded; layering | unit | `env/Scripts/python.exe -m pytest tests/test_write_tables.py tests/test_table_add_entries.py tests/test_layering.py tests/test_table_merge.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-02-03 | 02 | 2 | TBL-03, TBL-06 | — | User Guide wording rule | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-03-01 | 03 | 3 | TBL-05 | T-18-08, T-18-09 | Unmanaged rows byte-identical; backup before removal | unit + window | `env/Scripts/python.exe -m pytest tests/test_write_tables.py tests/test_table_merge.py tests/test_main_window_project.py tests/test_main_window_migration.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-03-02 | 03 | 3 | TBL-07 | T-18-10, T-18-11 | Shadow check over every KiCad version folder never blocks Generate; exact nickname compare | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window_migration.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-03-03 | 03 | 3 | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-04-01 | 04 | 4 | TBL-04 | T-18-12, T-18-13 | Write target is the box's data, never its display text | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window.py tests/test_main_window_import.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-04-02 | 04 | 4 | TBL-04 | T-18-14, T-18-15 | No library-folder default; recents backstop | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window_root.py tests/test_startup.py tests/test_main_window_chooser.py tests/test_main_window_catalog_jobs.py tests/test_main_window.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (rewrite) | ⬜ pending |
| 18-04-03 | 04 | 4 | TBL-04 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-05-01 | 05 | 5 | TBL-04, TBL-06 | T-18-16, T-18-17, T-18-19 | Line A resolved off the GUI thread, newest answer wins, plain-text names | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-05-02 | 05 | 5 | TBL-04 (D-07, D-08) | T-18-18 | Picking a project never writes its lists | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window.py tests/test_main_window_root.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-05-03 | 05 | 5 | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-06-01 | 06 | 6 | TBL-03, TBL-07 | T-18-20, T-18-21 | Every write entry point takes the project check (invariant test) | unit + window | `env/Scripts/python.exe -m pytest tests/test_table_add_entries.py tests/test_main_window_project.py tests/test_main_window_import.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-06-02 | 06 | 6 | TBL-03 (D-02) | T-18-22 | Restore Backup stays allowed in KiCad's global folder | dialog + window | `env/Scripts/python.exe -m pytest tests/test_main_window_chooser.py tests/test_backup_dialog.py tests/test_main_window_project.py tests/test_write_tables.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-06-03 | 06 | 6 | TBL-03 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-07-01 | 07 | 7 | TBL-04, TBL-03 | T-18-23, T-18-24 | The view shows the main window's resolved project; no disk check in the dialog | unit + dialog + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_migration_dialog_run.py tests/test_main_window_migration.py tests/test_main_window_catalog.py -n 0 -q -p no:cacheprovider` | ✅ (update) | ⬜ pending |
| 18-07-02 | 07 | 7 | TBL-04 | — | Long-text backstop at 900 x 600 | widget + scan | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_migration_dialog_run.py tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan | ✅ | ⬜ pending |
| 18-08-01 | 08 | 8 | all | T-18-SC | Full run, skip budget, pre-publish scan of tree and history | gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history ...` | ✅ | ⬜ pending |
| 18-08-02 | 08 | 8 | TBL-03, TBL-07 | T-18-25, T-18-26 | KiCad's real global lists byte-identical | owner (manual) | Manual-Only Verifications below | n/a | ⬜ pending |
| 18-09-01 | 09 | 1 (gap) | TBL-03 (CR-01, D-07) | T-18-32 | A project's lists are never written with another project's ticks; the press that re-reads them writes nothing | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_kicad_project.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-09-02 | 09 | 1 (gap) | TBL-04 (WR-01, IN-05) | T-18-33, T-18-34 | A typed missing .kicad_pro never means another project; a pending tick read is consumed by every worker end | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window_migration.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-09-03 | 09 | 1 (gap) | TBL-03 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-10-01 | 10 | 2 (gap) | TBL-04 (6b, A2) | T-18-37 | Generate and Ctrl+G disabled for every unusable resolved state and while checking; check_write still refuses every caller | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-10-02 | 10 | 2 (gap) | TBL-04 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-11-01 | 11 | 3 (gap) | TBL-04, TBL-03 (6a, A3, WR-02, IN-03) | T-18-36, T-18-38 | No existing-tables lines; a Browse pick resolves off the GUI thread and only a project is stored | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window.py tests/test_main_window_migration.py -n 0 -q -p no:cacheprovider` | ✅ (rewrite) | ⬜ pending |
| 18-11-02 | 11 | 3 (gap) | TBL-04, TBL-03 (WR-02, WR-03, IN-01) | T-18-35 | No GUI-thread folder resolution in the box handlers or the recent-list refill; a project is remembered only after a write that did not fail | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (rewrite) | ⬜ pending |
| 18-11-03 | 11 | 3 (gap) | TBL-04 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md | ✅ | ⬜ pending |
| 18-12-01 | 12 | 4 (gap) | TBL-04, TBL-06 (6c, A1) | T-18-40 | The wrong-checkout warning stays visible inside the Library collection box | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window_root.py tests/test_library_table_widget.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (update) | ⬜ pending |
| 18-12-02 | 12 | 4 (gap) | TBL-04 (A1) | T-18-39 | Item labels never become the write target; 900 x 600 and minimum-width backstops | unit + widget | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window_migration.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-12-03 | 12 | 4 (gap) | TBL-04 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-13-01 | 13 | 5 (gap) | TBL-06 (A4) | T-18-44 | One plain-text window-modal dialog per run; the recorder stands in for it in every test | unit | `env/Scripts/python.exe -m pytest tests/test_notify.py -n 0 -q -p no:cacheprovider` | ❌ W0 (test_notify.py created by the task) | ⬜ pending |
| 18-13-02 | 13 | 5 (gap) | TBL-06 (A4) | T-18-41 | A real modal box fails a test fast; the real_dialogs marker for the two tests that open one on purpose | unit + suite | `env/Scripts/python.exe -m pytest tests/test_notify.py tests/test_main_window.py tests/test_main_window_catalog.py -n 0 -q -p no:cacheprovider` then the quick run | ✅ (extend) | ⬜ pending |
| 18-13-03 | 13 | 5 (gap) | TBL-06 (A4) | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md, tests/README.md, CONVENTIONS.md | ✅ | ⬜ pending |
| 18-14-01 | 14 | 6 (gap) | TBL-03, TBL-06 (A4) | T-18-42 | A refused Generate shows one dialog over the main window; the log line stays | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-14-02 | 14 | 6 (gap) | TBL-05, TBL-07 (A4) | T-18-42, T-18-43 | Done-with-warning and failure dialogs of Generate, over the catalog and migration windows too; background stays quiet | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window_migration.py tests/test_main_window_catalog.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-14-03 | 14 | 6 (gap) | TBL-06 (A4) | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-15-01 | 15 | 7 (gap) | TBL-06 (A4) | — | A refused or failed folder switch and Explorer show their dialog; log lines kept | window | `env/Scripts/python.exe -m pytest tests/test_main_window_root.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-15-02 | 15 | 7 (gap) | TBL-06 (A4) | T-18-46 | Restore Backup, ignored drops, busy refusals and user scans show their dialog; automatic scans never do | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window_import.py tests/test_main_window.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-15-03 | 15 | 7 (gap) | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-16-01 | 16 | 8 (gap) | TBL-03, TBL-06 (IN-04, A4, A6) | T-18-45 | Pin needs a resolved project; KiCad's settings unchanged on a refusal | window | `env/Scripts/python.exe -m pytest tests/test_main_window_chooser.py tests/test_main_window_migration.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-16-02 | 16 | 8 (gap) | TBL-06 (A4) | — | The path-variable step and a failed catalog follow-up show their dialog; update checks stay quiet | window | `env/Scripts/python.exe -m pytest tests/test_main_window.py tests/test_main_window_catalog_jobs.py -n 0 -q -p no:cacheprovider` and the other window modules in parallel | ✅ (extend) | ⬜ pending |
| 18-16-03 | 16 | 8 (gap) | TBL-03, TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-17-01 | 17 | 9 (gap) | TBL-03, TBL-06 (A4) | T-18-48 | The import window's refusals and failures show one dialog over it; hints stay quiet | dialog | `env/Scripts/python.exe -m pytest tests/test_import_dialog.py -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-17-02 | 17 | 9 (gap) | TBL-06 (A4) | T-18-47 | The migration window's refusals and failures show one dialog over it | dialog + window | `env/Scripts/python.exe -m pytest tests/test_migration_dialog_run.py tests/test_migration_dialog.py tests/test_main_window_migration.py -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-17-03 | 17 | 9 (gap) | TBL-06 (A4) | T-18-47, T-18-48 | One dialog per refused or failed catalog job; update checks stay quiet | dialog + scan | `env/Scripts/python.exe -m pytest tests/test_catalog_dialog.py tests/test_catalog_dialog_add.py tests/test_catalog_dialog_update.py tests/test_catalog_dialog_kicad.py tests/test_main_window_catalog.py tests/test_main_window_catalog_jobs.py tests/test_help_dialog.py tests/test_docs_split.py -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ (extend) | ⬜ pending |
| 18-18-01 | 18 | 10 (gap) | TBL-03, TBL-07 (WR-04, A4) | T-18-49 | The dry run writes nothing; a repoint runs the project check; the Generate hint survives an open project | unit + window | `env/Scripts/python.exe -m pytest tests/test_table_add_entries.py tests/test_main_window_import.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-18-02 | 18 | 10 (gap) | TBL-03 (IN-02) | T-18-50 | No production caller of the removed wrappers; the writer guard stays | unit | `env/Scripts/python.exe -m pytest tests/test_write_tables.py tests/test_table_add_entries.py tests/test_table_descriptions.py tests/test_table_merge.py tests/test_main_window_root.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | ✅ (update) | ⬜ pending |
| 18-18-03 | 18 | 10 (gap) | TBL-03 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-19-01 | 19 | 11 (gap) | all | T-18-SC | Full run, skip budget, pre-publish scan of tree and history | gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history ...` | ✅ | ⬜ pending |
| 18-19-02 | 19 | 11 (gap) | TBL-03, TBL-04, TBL-06, TBL-07 | T-18-51, T-18-52 | KiCad's real global lists byte-identical; the owner sees A1, A2, A3 and the A4 dialogs | owner (manual) | Manual-Only Verifications below | n/a | ⬜ pending |
| 18-20-01 | 20 | 1 (gap 2) | TBL-04 (A7) | T-18-53, T-18-54 | Every Import Part button shows the one QAction and its busy rules; the wrong-checkout notice stays in the collection box | widget + window | `env/Scripts/python.exe -m pytest tests/test_library_table_widget.py tests/test_main_window_import.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-20-02 | 20 | 1 (gap 2) | TBL-04 (A7) | T-18-53 | Row, heading and empty-page buttons follow the scan and catalog busy rules; minimum width not grown; 900 x 600 backstop | window | `env/Scripts/python.exe -m pytest tests/test_main_window_root.py tests/test_main_window_catalog.py tests/test_main_window_project.py tests/test_main_window.py tests/test_main_window_catalog_jobs.py tests/test_main_window_migration.py tests/test_main_window_chooser.py tests/test_main_window_addons.py tests/test_main_window_import.py tests/test_library_table_widget.py -q -p no:cacheprovider` | ✅ (update) | ⬜ pending |
| 18-20-03 | 20 | 1 (gap 2) | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-21-01 | 21 | 2 (gap 2) | TBL-03, TBL-04 (A8, A10) | T-18-55, T-18-56 | Ticks cannot be changed while the box holds no project; applying or lifting the lock changes no tick | widget + window | `env/Scripts/python.exe -m pytest tests/test_library_table_widget.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-21-02 | 21 | 2 (gap 2) | TBL-03, TBL-04 (A8) | T-18-55 | Every A2 state locks; typed unconfirmed text does not; busy reasons win; programmatic ticks still work | window | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_main_window.py tests/test_main_window_catalog_jobs.py tests/test_main_window_catalog.py tests/test_main_window_root.py tests/test_main_window_import.py tests/test_main_window_migration.py tests/test_main_window_chooser.py tests/test_main_window_addons.py tests/test_library_table_widget.py tests/test_library_table_atomic.py -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-21-03 | 21 | 2 (gap 2) | TBL-04 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-22-01 | 22 | 3 (gap 2) | TBL-06 (WR-02, WR-03) | T-18-58 | The path-variable question and dialog open over the window the step started from; an offer that never asked shows no dialog | window | `env/Scripts/python.exe -m pytest tests/test_main_window_catalog_jobs.py tests/test_main_window.py tests/test_main_window_project.py tests/test_main_window_migration.py tests/test_main_window_import.py tests/test_main_window_root.py tests/test_main_window_chooser.py tests/test_main_window_catalog.py tests/test_main_window_addons.py tests/test_checkout_warning.py -q -p no:cacheprovider` | ✅ (rewrite) | ⬜ pending |
| 18-22-02 | 22 | 3 (gap 2) | TBL-06 (WR-01, IN-04) | T-18-57, T-18-59 | No modal box inside dropEvent; an outcome box is deleted after it closes | window + unit | `env/Scripts/python.exe -m pytest tests/test_main_window_import.py tests/test_notify.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-22-03 | 22 | 3 (gap 2) | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-23-01 | 23 | 4 (gap 2) | TBL-06 (A9b) | T-18-61 | One plain-text dialog per plan that carries refusals; none for a plan without; no usable Git disables Add and Reinstall with the reason and starts no plan (test_no_usable_git_blocks_add_and_reinstall_before_a_plan) | dialog | `env/Scripts/python.exe -m pytest tests/test_catalog_dialog_kicad.py tests/test_catalog_dialog_add.py -q -p no:cacheprovider && env/Scripts/python.exe -m pytest "tests/test_catalog_dialog_add.py::test_no_usable_git_blocks_add_and_reinstall_before_a_plan" -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-23-02 | 23 | 4 (gap 2) | TBL-06 (WR-04) | T-18-60 | A copy that could not be deleted shows one error dialog; a closing window or a folder switch stays log-only | dialog + window | `env/Scripts/python.exe -m pytest tests/test_catalog_dialog_add.py tests/test_catalog_dialog_kicad.py tests/test_catalog_dialog_update.py tests/test_catalog_dialog.py tests/test_main_window_catalog.py tests/test_main_window_catalog_jobs.py -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-23-03 | 23 | 4 (gap 2) | TBL-06 | — | N/A | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md and help_dialog.py | ✅ | ⬜ pending |
| 18-24-01 | 24 | 5 (gap 2) | TBL-03 (A9a, D-05) | T-18-62, T-18-63 | One retry of the process list, two failures still refuse; the busy cursor is always restored; no test starts the real tasklist | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_process.py tests/test_kicad_project.py tests/test_pcm_ops.py tests/test_main_window_project.py tests/test_main_window_import.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-24-02 | 24 | 5 (gap 2) | TBL-04, TBL-06 (A9c, IN-02) | — | The start log names the source with the A1 sentence; a switch resets the tick source | window | `env/Scripts/python.exe -m pytest tests/test_main_window_root.py tests/test_main_window_project.py tests/test_startup.py tests/test_collection.py -n 0 -q -p no:cacheprovider` | ✅ (extend) | ⬜ pending |
| 18-24-03 | 24 | 5 (gap 2) | TBL-04, TBL-06 (IN-03, IN-01) | T-18-64 | Box labels distinct for same-named folders; the write still uses the item's data | unit + scan | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_help_dialog.py tests/test_docs_split.py tests/test_main_window_project.py -n 0 -q -p no:cacheprovider` + prepublish_scan of CLAUDE.md, help_dialog.py and kicad_project.py | ✅ (extend) | ⬜ pending |
| 18-25-01 | 25 | 6 (gap 2) | all | T-18-SC | Full run, skip budget, pre-publish scan of tree and history | gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history ...` | ✅ | ⬜ pending |
| 18-25-02 | 25 | 6 (gap 2) | TBL-03, TBL-04, TBL-06 | T-18-65, T-18-66 | KiCad's real global lists byte-identical; the owner sees A7, A8 (A10 copy) and A9a | owner (manual) | Manual-Only Verifications below | n/a | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_kicad_project.py` — project resolver states, `samefile` cases (junction/symlink skipped with a stated reason when the OS refuses, inside the skip budget), lock decision table, shadow intersection
- [ ] `tests/test_main_window_project.py` — Destination row, Generate sequence and refusals, tick read-back, recents, geometry backstops
- [ ] `tests/conftest.py` — one helper that makes a project folder and seeds the history, and a stub for the process list and the lock reader, adopted by the window fixtures that assumed the library folder as Destination
- [ ] `tests/test_layering.py` — the new Qt-free module in `ALLOWED` and `_CODE`
- [ ] Existing tests that pin replaced wording updated (list in `18-RESEARCH.md` § Validation Architecture)
- [ ] Gap closure: `tests/test_notify.py` (created by 18-13 Task 1), the autouse `dialogs` recorder and the modal-box guard in `tests/conftest.py`, the `real_dialogs` marker in `pyproject.toml`, `tests/tablefixtures.py` (created by 18-18 Task 2)
- [ ] Gap closure 2 (18-20..18-25): no new test module or fixture file; every task extends an existing module (the run_process and process_check stubs keep the real tasklist out of every test)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| KiCad 10 uses the project's rows over a global row of the same name | TBL-03, TBL-07 | Needs the real KiCad opening a real project | Owner check: Generate into a scratch project, open it in KiCad 10, Preferences > Manage Symbol Libraries > Project Specific Libraries lists the rows; a symbol of an Atomic_ library resolves from the project row |
| KiCad's lock file of an open project refuses Generate | TBL-03 (D-05) | Needs KiCad running with the project open | Owner check: open the scratch project in KiCad, press Generate, see the "Close this project in KiCad first" refusal; close KiCad, Generate works |
| Gap closure (18-19): the two boxes, Generate greyed out for KiCad's settings folder, the shadowing and open-project dialogs | TBL-03, TBL-04, TBL-06, TBL-07 (A1-A4) | Needs the owner's eye on the real window and KiCad 10 holding the project open | Owner look on the 18-08 rehearsal folder, steps 1-7 of 18-19-PLAN.md Task 2; KiCad's real global lists compared by hash and byte before and after |
| Gap closure 2 (18-25): Import Part... on the Custom row and Rescan at the Symbols heading, the ticks locked without a project, the open-project refusal while KiCad loads | TBL-03, TBL-04, TBL-06 (A7, A8, A10, A9a) | Needs the owner's eye on the real window and KiCad 10 loading a project | Owner look on the same rehearsal folder, steps 1-7 of 18-25-PLAN.md Task 2; KiCad's real global lists compared by hash and byte before and after |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
