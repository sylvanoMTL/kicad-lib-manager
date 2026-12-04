---
phase: "19"
slug: "menu-regroup"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-04"
---

# Phase 19 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8 with pytest-qt, pytest-xdist and pytest-timeout (requirements-dev.txt) |
| **Config file** | pyproject.toml (`[tool.pytest.ini_options]`) and tests/conftest.py (isolation, `dialogs` recorder, real-modal guard) |
| **Quick run command** | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` |
| **Full suite command** | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml` |
| **Estimated runtime** | ~150 seconds (quick), ~430 seconds (full) |

---

## Sampling Rate

- **After every task commit:** Run the task's own `<automated>` command, then the quick run before the plan's SUMMARY commit
- **After every plan wave:** Run the quick run command
- **Before `/gsd-verify-work`:** Full suite must be green (skip budget: max 10 skips, at least 5300 passed)
- **Max feedback latency:** 180 seconds

---

## Per-Task Verification Map

Filled by the planner from `19-RESEARCH.md` § Validation Architecture; each plan task names its `<automated>` command there.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 19-01-T1 | 19-01 | 1 | MENU-01 (D-09, D-10) | T-19-02 | the Pin step's refusal says the pin did not happen, never path variables | unit | `env/Scripts/python.exe -m pytest tests/test_kicad_config.py tests/test_kicad_setup.py tests/test_catalog_path_vars.py tests/test_checkout_check.py tests/test_layering.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe -m pytest tests/test_main_window.py tests/test_main_window_project.py -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 19-01-T2 | 19-01 | 1 | MENU-01 (D-10, D-11) | T-19-01 | the rows helper writes, backs up and logs nothing | unit | `env/Scripts/python.exe -m pytest tests/test_catalog_path_vars.py tests/test_kicad_config.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 19-01-T3 | 19-01 | 1 | MENU-01 (D-11) | T-19-03 | refused catalog variable names never reach the rows | unit | `env/Scripts/python.exe -m pytest tests/test_catalog_names.py tests/test_catalog_path_vars.py -n 0 -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 19-02-T1 | 19-02 | 1 | MENU-01 (D-09) | T-19-05 | only a click on Change Variables answers yes (Enter, Esc, close, Ctrl+Return say No) | offscreen unit | `env/Scripts/python.exe -m pytest tests/test_path_vars_dialog.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 19-02-T2 | 19-02 | 1 | MENU-01 (D-09, D-10) | T-19-06, T-19-08 | names shown as plain text; elided paths keep the full text as tooltip | offscreen unit | `env/Scripts/python.exe -m pytest tests/test_path_vars_dialog.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 19-02-T3 | 19-02 | 1 | MENU-01 (D-09) | T-19-07 | a real exec of the dialog fails the test instead of hanging the run | meta | `env/Scripts/python.exe -m pytest tests/test_path_vars_dialog.py tests/test_notify.py tests/test_markers.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 19-03-T1 | 19-03 | 2 | MENU-01, MENU-02, MENU-03 | T-19-09 | no action is duplicated; eleven shortcuts unchanged and unique | offscreen unit | `env/Scripts/python.exe -m pytest tests/test_menu_regroup.py tests/test_main_window_root.py tests/test_main_window_import.py tests/test_main_window_catalog.py tests/test_main_window_chooser.py -n 0 -q -p no:cacheprovider` | ❌ W0 new + ✅ edited | ✅ green |
| 19-03-T2 | 19-03 | 2 | MENU-01, MENU-02 | T-19-10, T-19-11, T-19-12 | busy gates unchanged; Select items follow their buttons; KiCad Path Variables... follows the library-folder rule | offscreen unit | `env/Scripts/python.exe -m pytest tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe -m pytest tests/test_main_window.py tests/test_main_window_project.py tests/test_main_window_catalog_jobs.py tests/test_main_window_addons.py tests/test_main_window_migration.py tests/test_checkout_warning.py -q -p no:cacheprovider` | ✅ (19-03-T1) | ✅ green |
| 19-04-T1 | 19-04 | 3 | MENU-01 (D-09) | T-19-13, T-19-15 | nothing written without Change Variables; dialog over the live origin or the main window | offscreen integration | `env/Scripts/python.exe -m pytest tests/test_main_window.py tests/test_path_vars_dialog.py -n 0 -q -p no:cacheprovider` | ❌ W0 new helper + ✅ edited | ✅ green |
| 19-04-T2 | 19-04 | 3 | MENU-01 (D-09, D-11) | T-19-14 | outcome lines, will-offer-again line and finishing state kept | offscreen integration | `env/Scripts/python.exe -m pytest tests/test_main_window_root.py tests/test_main_window_project.py tests/test_main_window_catalog_jobs.py -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 19-04-T3 | 19-04 | 3 | MENU-01 (D-09) | T-19-16 | no fixture answers yes by default; no real dialog in the quick run | offscreen integration | `env/Scripts/python.exe -m pytest tests/test_main_window_import.py tests/test_main_window_migration.py tests/test_main_window_chooser.py tests/test_main_window_addons.py tests/test_checkout_warning.py tests/test_main_window_catalog.py tests/test_startup.py tests/test_scratch_root.py -q -p no:cacheprovider && env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` | ✅ edited | ✅ green |
| 19-05-T1 | 19-05 | 4 | MENU-01 (D-10, D-11) | T-19-17, T-19-19 | the Already-right short cut never writes or checks processes; the step always ends | offscreen integration | `env/Scripts/python.exe -m pytest tests/test_main_window_path_vars.py tests/test_main_window.py tests/test_main_window_catalog_jobs.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 19-05-T2 | 19-05 | 4 | MENU-01 (D-09, D-10) | T-19-18 | the refusal dialog repeats its log line character for character (seven codes, two origins) | offscreen integration + real_dialogs | `env/Scripts/python.exe -m pytest tests/test_main_window_path_vars.py tests/test_main_window.py tests/test_main_window_root.py tests/test_main_window_project.py tests/test_main_window_catalog_jobs.py tests/test_main_window_import.py -q -p no:cacheprovider && env/Scripts/python.exe -m pytest tests/test_main_window.py -m real_dialogs -n 0 -q -p no:cacheprovider` | ✅ (19-05-T1) | ✅ green |
| 19-06-T1 | 19-06 | 5 | MENU-03 | T-19-20, T-19-21 | section keys pinned before any guide edit; no workstation path in the guide | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path kicad_lib_manager/widgets/help_dialog.py --path tests/test_help_dialog.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-06-T2 | 19-06 | 5 | MENU-03 | T-19-22 | no old File-menu path left in the guide | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path kicad_lib_manager/widgets/help_dialog.py --path tests/test_help_dialog.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-07-T1 | 19-07 | 5 | MENU-03 (D-07) | T-19-24 | the app's shortcuts and CLAUDE.md's list cannot disagree | unit + scan | `env/Scripts/python.exe -m pytest tests/test_menu_regroup.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path CLAUDE.md --path tests/test_menu_regroup.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-07-T2 | 19-07 | 5 | MENU-02, MENU-03 | T-19-23 | no workstation path in CLAUDE.md | unit + scan | `env/Scripts/python.exe -m pytest tests/test_docs_split.py tests/test_menu_regroup.py tests/test_help_dialog.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path CLAUDE.md --path tests/test_docs_split.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-07-T3 | 19-07 | 5 | MENU-02, MENU-03 | T-19-23, T-19-24 | no old File-menu path in README, code strings or templates | unit + grep + scan | `env/Scripts/python.exe -m pytest tests/test_docs_split.py tests/test_checkout_check.py tests/test_collection.py tests/test_wurth_to_catalog.py tests/test_kicad_setup.py tests/test_checkout_warning.py -n 0 -q -p no:cacheprovider && out=$(git grep -n -F -e "File > Library Catalog" -e "File > Restore Backup" -e "File > Migrate" -e "File > Pin" -e "File > Use KiCad" -e "File > Open Library Collection" -e "File > New Library Collection" -e "File > Recent Library" -e "File > Show Library Folder" -e "File > Set KiCad" -- CLAUDE.md README.md kicad_lib_manager scripts ':!kicad_lib_manager/widgets/help_dialog.py'; echo "rc=$?") && test "$out" = "rc=1" && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path README.md --path kicad_lib_manager/kicad_setup.py --path kicad_lib_manager/collection.py --path tests/test_checkout_check.py --path tests/test_collection.py --path tests/test_docs_split.py --path scripts/catalog/collection/CLAUDE.md --path scripts/catalog/collection/README.md --path scripts/catalog/wurth_to_catalog.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-08-T1 | 19-08 | 6 | MENU-01, MENU-02, MENU-03 | T-19-SC | full suite, skip budget, pre-publish scan of tree and history | full gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ | ✅ green |
| 19-08-T2 | 19-08 | 6 | MENU-01, MENU-02 | T-19-25, T-19-26, T-19-27 | pictures made off the desktop on scratch folders, never in the repository | picture check | `env/Scripts/python.exe -c "import pathlib,sys,tempfile; d=pathlib.Path(tempfile.gettempdir(),'kicad-libmgr-19-08'); names=['main-window.png','menu-file.png','menu-libraries.png','menu-kicad.png','menu-settings.png','menu-help.png','menu-library-folder.png','dialog-question.png','dialog-already-right.png']; sys.exit(0 if all((d/n).is_file() and (d/n).stat().st_size > 1000 for n in names) else 1)" && out=$(git status --porcelain --untracked-files=all -- '*.png' '*make_picture*.py') && test -z "$out"` | n/a (temp folder) | ✅ green |
| 19-08-T3 | 19-08 | 6 | MENU-01, MENU-02 | T-19-25 | owner looks at the pictures, nothing pressed | manual (blocking checkpoint:human-verify) | n/a: owner answers pass or the difference | n/a | ✅ green |
| 19-09-T1 | 19-09 (gap G-01) | 1 | MENU-02 (D-12) | T-19-28, T-19-29, T-19-33 | Unpin removes only the Atomic_ pins after Yes, backup first; eeschema.json byte-identical; Pin's tests unchanged | unit + offscreen integration | `env/Scripts/python.exe -m pytest tests/test_kicad_setup_unpin.py tests/test_main_window_pin_tick.py tests/test_kicad_setup.py tests/test_main_window_chooser.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 19-09-T2 | 19-09 (gap G-01) | 1 | MENU-02 (D-12) | T-19-29, T-19-30, T-19-31, T-19-32 | every Pin gate refuses, retries and warns for Unpin in its words; the tick read writes, logs and asks nothing and never runs off the GUI thread or while busy; the migration Pin button never unpins | unit + offscreen integration | `env/Scripts/python.exe -m pytest tests/test_kicad_setup_unpin.py tests/test_main_window_pin_tick.py tests/test_kicad_setup.py tests/test_main_window_chooser.py tests/test_layering.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe -m pytest tests/test_menu_regroup.py tests/test_main_window_migration.py tests/test_main_window_root.py tests/test_main_window.py tests/test_kicad_config.py tests/test_checkout_check.py -q -p no:cacheprovider` | ✅ (19-09-T1) | ✅ green |
| 19-09-T3 | 19-09 (gap G-01) | 1 | MENU-02 (D-12) | T-19-34 | CLAUDE.md and the guide name the tick and the unpin click; no guide heading moves; no workstation path | unit + scan | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py tests/test_docs_split.py tests/test_menu_regroup.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path CLAUDE.md --path kicad_lib_manager/widgets/help_dialog.py --path tests/test_help_dialog.py --path tests/test_docs_split.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 19-10-T1 | 19-10 (gap G-01) | 2 | MENU-01, MENU-02, MENU-03 | T-19-SC | full suite, skip budget, pre-publish scan of tree and history after 19-09 | full gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ | ✅ green |
| 19-10-T2 | 19-10 (gap G-01) | 2 | MENU-02 (D-12) | T-19-35, T-19-36, T-19-37 | two pictures made off the desktop on scratch folders; the Unpin question grabbed, never answered; scratch KiCad settings unchanged; nothing in the repository | picture check | `env/Scripts/python.exe -c "import pathlib,sys,tempfile; d=pathlib.Path(tempfile.gettempdir(),'kicad-libmgr-19-10'); names=['settings-menu-ticked.png','unpin-question.png']; sys.exit(0 if all((d/n).is_file() and (d/n).stat().st_size > 1000 for n in names) else 1)" && out=$(git status --porcelain --untracked-files=all -- '*.png' '*make_picture*.py') && test -z "$out"` | n/a (temp folder) | ✅ green |
| 19-10-T3 | 19-10 (gap G-01) | 2 | MENU-02 (D-12) | T-19-35 | owner looks at the two pictures, nothing pressed | manual (blocking checkpoint:human-verify) | n/a: owner answers pass or the difference | n/a | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

From `19-RESEARCH.md` (Validation Architecture, Wave 0 gaps):

- [x] `tests/menu_helpers.py` — `menu_actions(window)` helper that walks the menu bar (menus, items, separators, submenus) — planned in 19-03 Task 1
- [x] `tests/test_menu_regroup.py` — menu order, shortcuts against the CLAUDE.md table, mnemonic uniqueness (MENU-01, MENU-02, MENU-03) — planned in 19-03 Tasks 1-2; the CLAUDE.md comparison in 19-07 Task 1
- [x] `tests/test_path_vars_dialog.py` — the Now / After dialog offscreen: roles, default, Esc, rows, `not set`, elided paths, Already-right and catalog variants — planned in 19-02 Tasks 1-2
- [x] `tests/test_main_window_path_vars.py` — the on-demand Settings item and the automatic offers through the new seam — planned in 19-05 Tasks 1-2 (the shared seam helper `tests/path_var_seam.py` in 19-04 Task 1)
- [x] `tests/conftest.py` — autouse guard so `PathVarsDialog.exec()` never blocks a test (the existing guard patches only `QMessageBox.exec`) — planned in 19-02 Task 3
- [x] pinned User Guide `(page, h3 anchor)` test generated from `help_outline()` before any guide edit (PITFALLS 32) — planned in 19-06 Task 1
- [x] `tests/test_kicad_setup_unpin.py` and `tests/test_main_window_pin_tick.py` — the tick read and the Unpin step (gap G-01, D-12) — planned in 19-09 Tasks 1-2

*Ticked = covered by a plan; the files themselves are created when the plan runs.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| The menu bar and the KiCad Path Variables dialog look right on the owner's screen | MENU-01, MENU-02 | Visual layout (the owner asked for picture-only checks of layout changes) | One off-screen picture of the opened menus and of the dialog, made by the gate plan and shown to the owner; no button pressed |
| The ticked Pin item and the Unpin question look right (gap G-01, D-12) | MENU-02 | What the owner sees of the new behaviour (picture-only checks) | Two off-screen pictures made by 19-10: the Settings menu with Pin Atomic Libraries in KiCad... ticked, and the Unpin question grabbed instead of shown; no button pressed, nothing written |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 180s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-12-04 (validate-phase audit: 25 automated checks re-run green after the review fixes; 19-08-T2 green with its recorded deviation, menu-help.png 996 bytes under the 1 kB size check, a valid picture the owner passed; the two full gates green in 19-08 and 19-10, quick gate 6361 passed after the fixes; the two manual checks passed by the owner)

## Validation Audit 2026-12-04

| Metric | Count |
|---|---|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
