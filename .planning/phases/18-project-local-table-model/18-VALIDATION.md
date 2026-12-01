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

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_kicad_project.py` — project resolver states, `samefile` cases (junction/symlink skipped with a stated reason when the OS refuses, inside the skip budget), lock decision table, shadow intersection
- [ ] `tests/test_main_window_project.py` — Destination row, Generate sequence and refusals, tick read-back, recents, geometry backstops
- [ ] `tests/conftest.py` — one helper that makes a project folder and seeds the history, and a stub for the process list and the lock reader, adopted by the window fixtures that assumed the library folder as Destination
- [ ] `tests/test_layering.py` — the new Qt-free module in `ALLOWED` and `_CODE`
- [ ] Existing tests that pin replaced wording updated (list in `18-RESEARCH.md` § Validation Architecture)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| KiCad 10 uses the project's rows over a global row of the same name | TBL-03, TBL-07 | Needs the real KiCad opening a real project | Owner check: Generate into a scratch project, open it in KiCad 10, Preferences > Manage Symbol Libraries > Project Specific Libraries lists the rows; a symbol of an Atomic_ library resolves from the project row |
| KiCad's lock file of an open project refuses Generate | TBL-03 (D-05) | Needs KiCad running with the project open | Owner check: open the scratch project in KiCad, press Generate, see the "Close this project in KiCad first" refusal; close KiCad, Generate works |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
