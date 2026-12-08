---
phase: "22"
slug: "correcting-parts-and-git"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-07"
---

# Phase 22 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Seeded from `22-RESEARCH.md` (Validation Architecture).

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1, pytest-qt, pytest-xdist, pytest-timeout |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` |
| **Full suite command** | `env/Scripts/python.exe -m pytest --full` |
| **Estimated runtime** | quick about 140 seconds, full about 7 minutes; one module a few seconds |

---

## Sampling Rate

- **After every task commit:** the modules the task touches, `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider -n 0 tests/test_<module>.py` (add `--full` for slow real-git modules)
- **After every plan:** the quick run
- **Before `/gsd-verify-work`:** the full suite, `scripts/check_skip_budget.py` and `scripts/prepublish_scan.py --tree --history`
- **Max feedback latency:** 140 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 22-01-01 | 22-01 | 1 | GIT-04 | T-22-02 | a commit without an identity is refused before any write | slow real git | `env/Scripts/python.exe -m pytest tests/test_commit_panel.py tests/test_migration_precheck.py tests/test_commit_step.py tests/test_layering.py tests/test_importer_layering.py --full -q -p no:cacheprovider -k "identity or branch or layering or imports or commits_yet or unavailable or unborn"` | ✅ | ⬜ pending |
| 22-01-02 | 22-01 | 1 | GIT-01 | T-22-01, T-22-02 | every refusal keeps its check; branch names are plain text | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_step.py tests/test_commit_panel.py tests/test_commit_gate_panel.py tests/test_commit_deletions.py tests/test_migration_precheck.py tests/test_migration_dialog_run.py tests/test_gitops.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_import_dialog.py -q -p no:cacheprovider -k "commit or switch or probe or parent"` | ✅ | ⬜ pending |
| 22-01-03 | 22-01 | 1 | GIT-01 | — | a scan fails on Git jargon | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_counts.py tests/test_plain_language.py tests/test_help_dialog.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-02-01 | 22-02 | 2 | GIT-01 | T-22-04 | the commit holds exactly the ticked files | slow real git | `env/Scripts/python.exe -m pytest tests/test_pending_git.py tests/test_gitops.py tests/test_importer_layering.py tests/test_migration_commit.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-02-02 | 22-02 | 2 | GIT-01 | T-22-03, T-22-05, T-22-06 | no path is built from link text; names are cleaned | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_pending.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-03-01 | 22-03 | 2 | GIT-01 | T-22-08 | the compiled self check knows the new line | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_selftest.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe kicad_lib_manager.py --selftest` | ✅ | ⬜ pending |
| 22-03-02 | 22-03 | 2 | GIT-01 | — | — | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_catalog_dialog.py tests/test_catalog_dialog_add.py tests/test_catalog_dialog_kicad.py tests/test_catalog_dialog_update.py tests/test_catalog_names.py tests/test_catalog_ops.py tests/test_catalog_pages.py tests/test_write_tables.py tests/test_layering.py tests/test_catalog_layering.py tests/test_main_window.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 22-04-01 | 22-04 | 3 | GIT-01 | T-22-09, T-22-12 | only a click on Commit commits; no way to the network | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_changes_git.py tests/test_migration_dialog_run.py tests/test_commit_gate_panel.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_commit_panel.py tests/test_menu_regroup.py tests/test_dialog_geometry.py tests/test_catalog_layering.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-04-02 | 22-04 | 3 | GIT-01 | T-22-09 | no key commits | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_changes_dialog.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_menu_regroup.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-05-01 | 22-05 | 3 | GIT-01 | T-22-07, T-22-55 | a needed file cannot be deleted by a commit | slow real git | `env/Scripts/python.exe -m pytest tests/test_usage.py tests/test_commit_gate.py tests/test_commit_deletions.py tests/test_migration_commit.py tests/test_pending_git.py tests/test_importer_layering.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-05-02 | 22-05 | 3 | GIT-01, PART-02 | T-22-55 | what cannot be read counts as a user of everything | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_usage.py tests/test_pending.py tests/test_shared_footprints.py tests/test_single_footprint.py tests/test_install_plan.py tests/test_importer_layering.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-06-01 | 22-06 | 4 | GIT-01 | T-22-10, T-22-11 | a failing part is never committed | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_changes_dialog.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_commit_step.py tests/test_commit_changes_git.py --full -q -p no:cacheprovider -k "pending or forgotten or failing or diff"` | ✅ (earlier task) | ⬜ pending |
| 22-06-02 | 22-06 | 4 | GIT-01 | T-22-10, T-22-11 | stale files are refused; names are plain text | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_changes_dialog.py tests/test_commit_panel.py tests/test_plain_language.py tests/test_dialog_geometry.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-07-01 | 22-07 | 4 | PART-02 | T-22-13, T-22-14 | backup before the first change | slow real git | `env/Scripts/python.exe -m pytest tests/test_delete_part_git.py tests/test_install_apply.py tests/test_install_e2e.py tests/test_importer_layering.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-07-02 | 22-07 | 4 | PART-02 | T-22-13, T-22-14 | undo at every step; links refused | slow real git | `env/Scripts/python.exe -m pytest tests/test_install_apply.py tests/test_install_e2e.py tests/test_install_gate.py tests/test_install_verify.py tests/test_commit_plan.py tests/test_migration_apply.py tests/test_case_sensitive_install.py --full -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 22-07-03 | 22-07 | 4 | PART-02 | T-22-15, T-22-16 | users are asked again before the write | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_delete_part.py tests/test_usage.py tests/test_importer_layering.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-08-01 | 22-08 | 5 | GIT-02 | T-22-17 | git never runs on the GUI thread | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_main_window_commit_button.py tests/test_commit_changes_git.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_layering.py tests/test_main_window.py tests/test_main_window_git_notice.py -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-08-02 | 22-08 | 5 | GIT-01, GIT-02 | T-22-18, T-22-19 | one busy rule list; no network call by itself | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitstate.py tests/test_git_menu.py tests/test_menu_regroup.py tests/test_plain_language.py tests/test_main_window_commit_button.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-08-03 | 22-08 | 5 | GIT-02 | — | — | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_import_dialog.py -q -p no:cacheprovider -k "committed or result or commit"`<br>`env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_plain_language.py tests/test_docs_split.py tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 22-09-01 | 22-09 | 5 | PART-01 | T-22-22, T-22-23, T-22-61 | one transaction with undo; users asked again before the first write | slow real git | `env/Scripts/python.exe -m pytest tests/test_replace_git.py tests/test_install_plan.py tests/test_commit_plan.py tests/test_install_e2e.py tests/test_importer_layering.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-09-02 | 22-09 | 5 | PART-01 | T-22-20, T-22-61 | files of other parts stay byte-identical, also when a user appears after the plan | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_replace_plan.py tests/test_shared_footprints.py tests/test_official_footprint.py tests/test_install_apply.py -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-10-01 | 22-10 | 6 | GIT-04 | T-22-25 | values are checked before a process starts | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitconfig.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_git_identity_dialog.py tests/test_commit_changes_dialog.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_layering.py tests/test_gitops.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-10-02 | 22-10 | 6 | GIT-04 | T-22-24, T-22-26 | the account-wide identity changes only with the tick; never from a test or rehearsal | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitconfig.py tests/test_customfixtures.py tests/test_isolation.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_git_identity_dialog.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_scratch_root.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-11-01 | 22-11 | 6 | PART-01 | T-22-21 | another part number is refused | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_replace_plan.py tests/test_install_options_clear.py tests/test_importer_layering.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-11-02 | 22-11 | 6 | PART-01 | T-22-59, T-22-60 | a field added by hand is kept unless unticked; the edited text is parsed again | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_replace_fields.py tests/test_replace_plan.py tests/test_kicad_files_write.py tests/test_atomic_fixes.py tests/test_importer_layering.py -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-11-03 | 22-11 | 6 | PART-01 | T-22-59 | every removed file and every kept field is listed | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_import_preview.py tests/test_preview_tree.py tests/test_import_form.py tests/test_replace_plan.py -q -p no:cacheprovider` | ✅ | ⬜ pending |
| 22-12-01 | 22-12 | 7 | GIT-04 | T-22-28 | read-only | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_history.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_gitops.py tests/test_gitstate.py tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-12-02 | 22-12 | 7 | GIT-04 | T-22-27, T-22-28 | caps on commits and files | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_history_dialog.py tests/test_git_menu.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-13-01 | 22-13 | 8 | GIT-03 | T-22-29 | only a checked https address is stored | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitconfig.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_remote_dialog.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-13-02 | 22-13 | 8 | GIT-03 | T-22-29, T-22-30 | a planted secret appears nowhere | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitaddress.py tests/test_remote_dialog.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_importer_layering.py tests/test_catalog_layering.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_commit_step.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-14-01 | 22-14 | 9 | GIT-03 | T-22-34 | Custom is unchanged by a check; the commit path cannot reach the network | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync_git.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_git_step_dialog.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_layering.py tests/test_catalog_layering.py tests/test_procs.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-14-02 | 22-14 | 9 | GIT-03 | T-22-31, T-22-32, T-22-33, T-22-56, T-22-62 | https only, no stored password, Git's own sign-in, no trace output | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync.py tests/test_plain_language.py tests/test_catalog_layering.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_gitsync_git.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-14-03 | 22-14 | 9 | GIT-03 | T-22-31 | Check Address saves nothing | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_remote_dialog.py tests/test_git_step_dialog.py tests/test_git_menu.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_docs_split.py tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-15-01 | 22-15 | 10 | GIT-03 | T-22-35, T-22-36 | exact argument list, one branch, never forced | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync_git.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_git_step_dialog.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_gitsync.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-15-02 | 22-15 | 10 | GIT-03 | T-22-35, T-22-37, T-22-38 | a refused push sends nothing | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync.py tests/test_git_step_dialog.py tests/test_git_menu.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_gitsync_git.py --full -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-16-01 | 22-16 | 11 | GIT-03 | T-22-41, T-22-42, T-22-57 | uncommitted work is never overwritten | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync_pull.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_main_window_pull.py tests/test_git_step_dialog.py tests/test_gitsync.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_gitops.py -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-16-02 | 22-16 | 11 | GIT-03 | — | other sources are kept | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_scan_source.py tests/test_rescan_library.py tests/test_scan_changes.py tests/test_main_window_pull.py tests/test_main_window_catalog_jobs.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-17-01 | 22-17 | 12 | GIT-03 | T-22-39, T-22-40 | the same file on both sides changes nothing | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync.py tests/test_plain_language.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_gitsync_pull.py --full -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-17-02 | 22-17 | 12 | GIT-03 | T-22-39, T-22-40, T-22-43 | a failed update is put back, branch included, whenever it fails | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_gitsync_pull.py tests/test_gitsync_git.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_gitsync.py tests/test_main_window_pull.py tests/test_git_step_dialog.py tests/test_git_menu.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_docs_split.py tests/test_menu_regroup.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-18-01 | 22-18 | 13 | PART-02 | T-22-45, T-22-47 | only parts of Custom; the app waits for the delete | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_main_window_delete.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_library_table_widget.py tests/test_library_table_atomic.py tests/test_gitstate.py tests/test_menu_regroup.py tests/test_dialog_geometry.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-18-02 | 22-18 | 13 | PART-02 | T-22-44, T-22-46 | Keep Part is the answer of every key | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_delete_part_dialog.py tests/test_git_menu.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_main_window_delete.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-19-01 | 22-19 | 14 | PART-02 | T-22-58 | the backup folder is always shown | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_part_deleted_dialog.py tests/test_dialog_geometry.py -n 0 -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_main_window_delete.py tests/test_main_window_import.py tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-19-02 | 22-19 | 14 | PART-02 | — | — | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_plain_language.py tests/test_menu_regroup.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-20-01 | 22-20 | 15 | PART-01 | T-22-48, T-22-50 | the tick is never set by the app | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_import_dialog_replace.py tests/test_import_form.py tests/test_main_window_import.py tests/test_checkout_warning.py -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_import_dialog.py -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest tests/test_commit_changes_git.py tests/test_main_window_commit_button.py --full -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-20-02 | 22-20 | 15 | PART-01 | T-22-48 | a failed replace leaves the old part | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_import_dialog_replace.py tests/test_import_dialog.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-21-01 | 22-21 | 16 | PART-01 | T-22-49 | vendor text and field names are plain text | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_replace_box.py tests/test_import_dialog_replace.py tests/test_preview_tree.py tests/test_import_form.py tests/test_gate_reasons.py tests/test_dialog_geometry.py -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-21-02 | 22-21 | 16 | PART-01 | — | — | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_plain_language.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-22-01 | 22-22 | 17 | GIT-01 to GIT-04, PART-01, PART-02 | T-22-52 | no text asks for a password | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_git_surfaces.py tests/test_plain_language.py tests/test_help_dialog.py -n 0 -q -p no:cacheprovider` | ❌ created first by this task | ⬜ pending |
| 22-22-02 | 22-22 | 17 | GIT-01 to GIT-04, PART-01, PART-02 | T-22-51 | the pre-publish scan is clean | slow real git, scan | `env/Scripts/python.exe -m pytest tests/test_docs_split.py tests/test_menu_regroup.py tests/test_app_name.py tests/test_wurth_to_catalog.py tests/test_split_export.py tests/test_build_installer.py tests/test_packaging_files.py --full -q -p no:cacheprovider`<br>`env/Scripts/python.exe scripts/prepublish_scan.py --tree --path README.md --path CLAUDE.md --path packaging/release-notes.md --path packaging/RELEASE-CHECKLIST.md --path scripts/catalog/collection/README.md --path scripts/catalog/collection/CLAUDE.md --path scripts/split/collection/README.md --path scripts/split/collection/CLAUDE.md --path tests/README.md --path tests/test_docs_split.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ | ⬜ pending |
| 22-24-01 | 22-24 | 18 | GIT-01, GIT-03, PART-01, PART-02 | T-22-63, T-22-64 | made-up data in an isolated process; only plain file names inside the guide folder | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_help_dialog.py tests/test_selftest.py -n 0 -q -p no:cacheprovider` | ❌ this task | ⬜ pending |
| 22-24-02 | 22-24 | 18 | GIT-01, GIT-03, PART-01, PART-02 | T-22-63 | every picture looked at | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_guide_matches_app.py tests/test_git_surfaces.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-24-03 | 22-24 | 18 | GIT-01, GIT-03, PART-01, PART-02 | T-22-63 | every picture looked at | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_help_dialog.py tests/test_plain_language.py tests/test_guide_matches_app.py tests/test_git_surfaces.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-24-04 | 22-24 | 18 | GIT-01, GIT-03, PART-01, PART-02 | T-22-63 | no text of a picture names this PC or its user | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_docs_split.py -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-25-01 | 22-25 | 19 | GIT-01, GIT-02, PART-01, PART-02 | T-22-65 | a real edit never counts as committed | slow real git, unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_step.py tests/test_delete_part_git.py tests/test_replace_git.py tests/test_pending_git.py tests/test_scan_changes.py tests/test_commit_changes_git.py tests/test_gitops.py --full -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-25-02 | 22-25 | 19 | GIT-01, GIT-02, PART-01, PART-02 | — | — | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_commit_changes_dialog.py tests/test_delete_part_dialog.py tests/test_part_deleted_dialog.py tests/test_git_surfaces.py tests/test_guide_pictures.py tests/test_guide_matches_app.py -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-26-01 | 22-26 | 20 | GIT-01, GIT-03, PART-01, PART-02 | T-22-66 | the sample package is made up | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_help_dialog.py tests/test_guide_matches_app.py tests/test_plain_language.py tests/test_git_surfaces.py -q -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-26-02 | 22-26 | 20 | GIT-01, GIT-03, PART-01, PART-02 | T-22-66 | every picture looked at | unit / offscreen | `env/Scripts/python.exe -m pytest tests/test_guide_pictures.py tests/test_help_dialog.py tests/test_guide_matches_app.py tests/test_plain_language.py tests/test_git_surfaces.py tests/test_docs_split.py tests/test_selftest.py -q -p no:cacheprovider`<br>`env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` | ✅ (earlier task) | ⬜ pending |
| 22-23-01 | 22-23 | 21 | GIT-01 to GIT-04, PART-01, PART-02 | T-22-53 | tree and history scanned; nothing is pushed or downloaded | gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"`<br>`env/Scripts/python.exe -c "import hashlib,pathlib,sys; sys.path.insert(0,'scripts'); import build_installer as b; z=pathlib.Path(b.NUITKA_CACHE).joinpath(*b.DEPENDS_PARTS,b.DEPENDS_ZIP); s=pathlib.Path('build-env',b.STAMP_NAME); sys.exit(0 if z.is_file() and hashlib.sha256(z.read_bytes()).hexdigest()==b.DEPENDS_SHA256 and s.is_file() and s.read_text().strip()==hashlib.sha256(pathlib.Path(b.BUILD_PINS).read_bytes()).hexdigest() else 'the build would download: the pinned Dependency Walker zip or build-env/ is missing or changed')" && env/Scripts/python.exe scripts/build_installer.py && env/Scripts/python.exe -c "import pathlib,sys; sys.exit(0 if all(pathlib.Path('build',n).read_text(encoding='utf-8').strip().startswith('selftest passed') for n in ('selftest-1.txt','selftest-2.txt')) else 1)"`<br>`env/Scripts/python.exe -c "import pathlib,re,sys; t=pathlib.Path('dist/OWNER-CHECK.md').read_text(encoding='utf-8'); sys.exit(0 if len(re.findall(r'(?m)^\d+\. \*\*',t))==14 and not re.search('(?<![A-Za-z])[A-Za-z]:[/'+chr(92)*2+']',t) else 1)"` | ✅ | ⬜ pending |
| 22-23-02 | 22-23 | 21 | GIT-01, GIT-02, GIT-03, PART-01, PART-02 | T-22-54 | a test collection, the owner's own hands | manual (owner) | checkpoint: the 14 steps of plan 22-23 Task 2 (`dist/OWNER-CHECK.md`) | — | ⬜ pending |

*Filled by the planner. Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

There is no separate Wave 0 plan. Every task is written test first (`tdd="true"`), so each missing test module is created by the task that needs it, before its code:

- [ ] plan 22-01: `tests/test_counts.py`, `tests/test_plain_language.py`
- [ ] plan 22-02: `tests/test_pending.py`, `tests/test_pending_git.py`
- [ ] plan 22-04: `tests/test_commit_changes_dialog.py`, `tests/test_commit_changes_git.py`
- [ ] plan 22-05: `tests/test_usage.py`
- [ ] plan 22-07: `tests/test_delete_part.py`, `tests/test_delete_part_git.py`
- [ ] plan 22-08: `tests/test_git_menu.py`, `tests/test_gitstate.py`, `tests/test_main_window_commit_button.py`
- [ ] plan 22-09: `tests/test_replace_git.py`, `tests/test_replace_plan.py`
- [ ] plan 22-10: `tests/test_git_identity_dialog.py`, `tests/test_gitconfig.py`
- [ ] plan 22-11: `tests/test_replace_fields.py`
- [ ] plan 22-12: `tests/test_history.py`, `tests/test_history_dialog.py`
- [ ] plan 22-13: `tests/test_gitaddress.py`, `tests/test_remote_dialog.py`
- [ ] plan 22-14: `tests/test_git_step_dialog.py`, `tests/test_gitsync.py`, `tests/test_gitsync_git.py`
- [ ] plan 22-16: `tests/test_gitsync_pull.py`, `tests/test_main_window_pull.py`
- [ ] plan 22-18: `tests/test_delete_part_dialog.py`, `tests/test_main_window_delete.py`
- [ ] plan 22-19: `tests/test_part_deleted_dialog.py`
- [ ] plan 22-20: `tests/test_import_dialog_replace.py`
- [ ] plan 22-21: `tests/test_replace_box.py`
- [ ] plan 22-22: `tests/test_git_surfaces.py`
- [ ] plan 22-24: `tests/test_guide_pictures.py`
- [ ] Shared fixtures in `tests/gitfixtures.py`: `make_new_collection` (the owner's case, plan 22-02), `make_remote_for` and `sync_git` (22-14), `second_clone` (22-16), `locked_file` (22-17); the canned outputs for the failure table live in `tests/test_gitsync.py` (22-14)
- [ ] Guards in `tests/conftest.py`: the stand-in for the Git state read (22-08) and the digest of the machine's account-wide Git settings (22-10)
- [ ] Framework install: none (already in `requirements-dev.txt`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Git's sign-in window and the browser open from the installed app, and Push and Pull work after it | GIT-03 | needs a real GitHub account; tests never use the network | Owner, installed build: Git > Remote... with a new empty private repository, Push, sign in in the browser, check the commits on GitHub |
| Cancel during the sign-in leaves no window behind and sends nothing | GIT-03 | same | Press Cancel while the sign-in window is open |
| The rest of the Git menu and both corrections in the installed app: History, Git Name and Email, the remote removed and set again, Pull with a change on both sides, replace, delete | GIT-03, GIT-04, PART-01, PART-02 | each is covered by an automated test; the owner looks at them once in the installed app | `dist/OWNER-CHECK.md`, steps 3 and 8 to 12 (plan 22-23) |
| The hand-test case: parts imported earlier without a commit are listed and committed | GIT-01, GIT-02 | the owner's own acceptance case (also covered by an automated fixture) | Open the test collection, press Commit Changes (2), commit |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 140s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
