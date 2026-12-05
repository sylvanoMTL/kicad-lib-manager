---
phase: "21"
slug: "windows-installer-and-release"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-05"
---

# Phase 21 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (+ pytest-qt 4.5.0, pytest-xdist 3.8.0, pytest-timeout 2.4.0) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `env/Scripts/python.exe -m pytest <touched test modules> -n 0 -q -p no:cacheprovider` |
| **Full suite command** | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (quick parallel suite, the GSD gate); `--full` before the phase gate |
| **Estimated runtime** | ~140 seconds (quick suite); ~570 seconds (`--full` with the history scan) |

---

## Sampling Rate

- **After every task commit:** Run the quick run command for the test modules the task touched
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** `--full` green, skip budget at most 10 (`scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300`), `scripts/prepublish_scan.py --tree --history` clean, one real local build (`scripts/build_installer.py`), the `release.yml` dry run (`workflow_dispatch`) green, then the owner's clean-account hand test (D-05)
- **Max feedback latency:** 120 seconds per task command (the real build and CI runs are outside the per-task loop)

---

## Per-Task Verification Map

*Rows are added by the planner, one per task (see 21-RESEARCH.md § Validation Architecture for the requirement → test map).*

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 21-01-T1 | 01 | 1 | PKG-07 | T-21-04 | Licences window opens with open(), never a blocking exec; About keeps its window-modal tests | unit (tracer) | `env/Scripts/python.exe -m pytest tests/test_version.py tests/test_about.py tests/test_layering.py tests/test_main_window.py -k "version or about or licence or notice or layering or dialogs_are_window_modal or timer_for_a_later" -n 0 -q -p no:cacheprovider` | new (test_version.py, test_about.py) | ⬜ pending |
| 21-01-T2 | 01 | 1 | PKG-07 | T-21-01, T-21-02 | LGPL/GPL/Python texts fetched or copied byte for byte, sizes and headings checked | unit | `env/Scripts/python.exe -m pytest tests/test_notices.py tests/test_about.py -n 0 -q -p no:cacheprovider` | new (test_notices.py) | ⬜ pending |
| 21-01-T3 | 01 | 1 | PKG-07 (D-01, D-02) | T-21-03 | internal identifiers (settings org, backups folder, AppUserModelID) unchanged | unit | `env/Scripts/python.exe -m pytest tests/test_app_name.py tests/test_catalog_dialog.py tests/test_main_window_root.py tests/test_help_dialog.py tests/test_docs_split.py tests/test_about.py tests/test_app_icon.py tests/test_fsutil.py tests/test_isolation.py -n 0 -q -p no:cacheprovider` | new (test_app_name.py) | ⬜ pending |
| 21-02-T1 | 02 | 2 | PKG-04 | T-21-06, T-21-08 | selftest uses only its own scratch folders; footprint folder seeded so no dialog opens | unit (tracer) | `env/Scripts/python.exe -m pytest tests/test_selftest.py tests/test_python_minimum.py tests/test_startup.py tests/test_log_panel.py -n 0 -q -p no:cacheprovider` | new (test_selftest.py) | ⬜ pending |
| 21-02-T2 | 02 | 2 | PKG-04, PKG-02 | T-21-05, T-21-07 | bundle folders off the children's PATH; no test creates the real mutex | unit | `env/Scripts/python.exe -m pytest tests/test_running_marker.py tests/test_procs.py tests/test_selftest.py tests/test_python_minimum.py tests/test_layering.py -n 0 -q -p no:cacheprovider` | new (test_running_marker.py) | ⬜ pending |
| 21-03-T1 | 03 | 3 | PKG-04 | T-21-09 | frozen scan signature never empty, changes with the scan code | unit (tracer) | `env/Scripts/python.exe -m pytest tests/test_scan_cache.py tests/test_selftest.py -n 0 -q -p no:cacheprovider` | yes | ⬜ pending |
| 21-03-T2 | 03 | 3 | PKG-04 | T-21-10 | install folder (exe's folder) refused as a new collection | unit | `env/Scripts/python.exe -m pytest tests/test_selftest.py tests/test_collection.py tests/test_new_collection_dialog.py tests/test_scan_cache.py -n 0 -q -p no:cacheprovider` | yes | ⬜ pending |
| 21-04-T1 | 04 | 4 | PKG-03 | T-21-14 | D-04 line is one log line, never a dialog, never blocks the window | unit (tracer) | `env/Scripts/python.exe -m pytest tests/test_main_window_git_notice.py tests/test_catalog_ops.py tests/test_main_window_catalog.py tests/test_main_window.py -n 0 -q -p no:cacheprovider` | new (test_main_window_git_notice.py) | ⬜ pending |
| 21-04-T2 | 04 | 4 | PKG-03 | T-21-12, T-21-13 | registry fallback reads only `<InstallPath>\cmd\git.exe`; tests never read the real registry | unit | `env/Scripts/python.exe -m pytest tests/test_gitops.py tests/test_catalog_ops.py tests/test_new_collection_dialog.py tests/test_commit_step.py tests/test_layering.py tests/test_selftest.py -n 0 -q -p no:cacheprovider` | yes | ⬜ pending |
| 21-05-T1 | 05 | 5 | PKG-06 | T-21-16, T-21-19, T-21-20 | page URL built from the validated tag; no test reaches the network; nothing downloaded | unit (tracer) | `env/Scripts/python.exe -m pytest tests/test_main_window_release.py tests/test_menu_regroup.py tests/test_main_window.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` | new (test_main_window_release.py) | ⬜ pending |
| 21-05-T2 | 05 | 5 | PKG-06 | T-21-15, T-21-17, T-21-18 | strict tag fullmatch, 256 KB cap, no credentials, same-host redirects | unit | `env/Scripts/python.exe -m pytest tests/test_release_check.py tests/test_layering.py tests/test_catalog_layering.py tests/test_main_window_release.py -n 0 -q -p no:cacheprovider` | new (test_release_check.py) | ⬜ pending |
| 21-06-T1 | 06 | 6 | PKG-01, PKG-07 | T-21-21, T-21-22 | no installer or checksum left from a failed run; build refuses a missing notice | unit with fake runners (tracer) | `env/Scripts/python.exe -m pytest tests/test_build_installer.py tests/test_procs.py -n 0 -q -p no:cacheprovider` | new (test_build_installer.py) | ⬜ pending |
| 21-06-T2 | 06 | 6 | PKG-01 | T-21-SC, T-21-23, T-21-24 | exact pins, Essentials only, no UPX/onefile, build output ignored, nothing in env/ | unit (text) | `env/Scripts/python.exe -m pytest tests/test_packaging_files.py tests/test_build_installer.py tests/test_manifests.py tests/test_python_minimum.py -n 0 -q -p no:cacheprovider` | new (test_packaging_files.py) | ⬜ pending |
| 21-07-T1 | 07 | 7 | PKG-02, PKG-03 | T-21-31 | the compiled installer is never started on the owner's account | compile check (tracer) | the makensis compile of 21-07 Task 1 on a stand-in folder under `<temp>/kicad-libmgr-21-07/` with `/WX` (exit 0, setup file written, folder deleted) | n/a (no test file) | ⬜ pending |
| 21-07-T2 | 07 | 7 | PKG-02, PKG-03 | T-21-25, T-21-26, T-21-27, T-21-28, T-21-29, T-21-30 | only `_internal` and the app's settings folders removed recursively; settings only after Yes; running check first; per user; nothing touches KiCad or a collection | unit (text) | `env/Scripts/python.exe -m pytest tests/test_installer_text.py -n 0 -q -p no:cacheprovider` | new (test_installer_text.py) | ⬜ pending |
| 21-08-T1 | 08 | 8 | PKG-01 | T-21-SC | prerequisites checked before any install | read-only check (tracer) | the prerequisite one-liner of 21-08 Task 1 (prints `3.0.0 9 makensis found`) | n/a | ⬜ pending |
| 21-08-T2 | 08 | 8 | PKG-01 | T-21-SC | blocking human package-legitimacy check before the first install | manual (owner, blocking-human) | — | n/a | ⬜ pending |
| 21-08-T3 | 08 | 8 | PKG-01, PKG-04 | T-21-32, T-21-33 | real build; installer never run; build output ignored | integration (real build, not in the quick suite) | `env/Scripts/python.exe scripts/build_installer.py` + the checksum, selftest-report and untracked-file checks of 21-08 Task 3 | n/a | ⬜ pending |
| 21-09-T1 | 09 | 9 | PKG-05 | T-21-34, T-21-35, T-21-36, T-21-37 | write token only in the release job; tag equals version; no clobber; checksum checked; manual run never publishes | unit (text, tracer) | `env/Scripts/python.exe -m pytest tests/test_release_workflow.py tests/test_build_installer.py tests/test_ci_workflow.py -n 0 -q -p no:cacheprovider` | new (test_release_workflow.py) | ⬜ pending |
| 21-09-T2 | 09 | 9 | PKG-02, PKG-03, PKG-05 | T-21-38 | check_installer refuses outside the GitHub Actions Windows runner | unit with fakes | `env/Scripts/python.exe -m pytest tests/test_check_installer.py tests/test_release_workflow.py -n 0 -q -p no:cacheprovider` | new (test_check_installer.py) | ⬜ pending |
| 21-10-T1 | 10 | 10 | PKG-01, PKG-02, PKG-03, PKG-05 | T-21-40, T-21-41 | SHA-256 check documented before the SmartScreen steps; no workstation path in docs | unit (docs) | `env/Scripts/python.exe -m pytest tests/test_docs_split.py -n 0 -q -p no:cacheprovider` + the pre-publish scan of the changed files | yes | ⬜ pending |
| 21-10-T2 | 10 | 10 | PKG-03, PKG-06 | T-21-40 | the guide says the app never downloads or installs | unit (docs) | `env/Scripts/python.exe -m pytest tests/test_help_dialog.py -n 0 -q -p no:cacheprovider` | yes | ⬜ pending |
| 21-10-T3 | 10 | 10 | PKG-01..PKG-07 | T-21-41 | CLAUDE.md states the build/release rules (check_installer never on your own account) | unit (docs) | `env/Scripts/python.exe -m pytest tests/test_docs_split.py tests/test_menu_regroup.py tests/test_app_name.py -n 0 -q -p no:cacheprovider` + the pre-publish scan | yes | ⬜ pending |
| 21-11-T1 | 11 | 11 | PKG-01..PKG-07 | T-21-42 | full gate, skip budget, tree+history scan, fresh build | gate (tracer) | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history ... && env/Scripts/python.exe scripts/build_installer.py` | yes | ⬜ pending |
| 21-11-T2 | 11 | 11 | PKG-02, PKG-03, PKG-05 | T-21-43 | the owner pushes and starts the dry run; the executor only reads it back | manual (owner) + CI (`release.yml` workflow_dispatch) | — (CI runs check_installer.py and check_installer.py --git-hidden) | n/a | ⬜ pending |
| 21-11-T3 | 11 | 11 | PKG-02, PKG-04 | T-21-44 | hand test in a new local account, never the owner's own | manual (owner, D-05) | — | n/a | ⬜ pending |
| 21-12-T1 | 12 | 12 | PKG-05 | T-21-47 | no v3.0.0 tag or release exists before the decision | read-only pre-flight (tracer) | the pre-flight chain of 21-12 Task 1 (version, pushed main, green dry run, no tag, no release) | n/a | ⬜ pending |
| 21-12-T2 | 12 | 12 | PKG-05 | T-21-45 | publishing is the owner's decision; the owner pushes the tag | manual (owner, checkpoint:decision) | — | n/a | ⬜ pending |
| 21-12-T3 | 12 | 12 | PKG-05, PKG-06 | T-21-46 | live assets match the checksum; the app's release check sees 3.0.0 | read-only live check | the read-back chain of 21-12 Task 3 (gh release view/download, sha256, latest_release) | n/a | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

No separate Wave 0 plan: every plan writes its tests first inside its own tasks (tdd="true"), and every file below is created by the task named.

- [ ] `tests/test_notices.py` (21-01 T2), `tests/test_selftest.py` (21-02 T1), `tests/test_release_check.py` (21-05 T2), `tests/test_main_window_release.py` (21-05 T1), `tests/test_build_installer.py` (21-06 T1), `tests/test_packaging_files.py` (21-06 T2), `tests/test_release_workflow.py` (21-09 T1) — new (see 21-RESEARCH.md § Wave 0 Gaps); also new: `tests/test_version.py`, `tests/test_about.py` (21-01 T1), `tests/test_app_name.py` (21-01 T3), `tests/test_running_marker.py` (21-02 T2), `tests/test_main_window_git_notice.py` (21-04 T1), `tests/test_installer_text.py` (21-07 T2), `tests/test_check_installer.py` (21-09 T2)
- [ ] `tests/conftest.py` — autouse fixtures: `_no_real_running_marker` (21-02 T2), `_no_start_git_check` (21-04 T1), `_no_installed_git` (21-04 T2), `_no_release_network` (21-05 T1)
- [ ] `tests/test_layering.py` entries `_version`, `notices` (21-01 T1), `running_marker` (21-02 T2), `release_check` (21-05 T2); `tests/test_catalog_layering.py` NETWORK_MODULES gains `release_check` (21-05 T2); `tests/test_menu_regroup.py` row for the hidden Help item (21-05 T1)
- [ ] `scripts/check_installer.py` (21-09 T2) and the CI wiring in `.github/workflows/release.yml` (21-09 T1; runs only on the Windows runner, not in the quick suite)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Install, start from the Start menu, first run, scan, User Guide, an import, no console flash, upgrade in place, uninstall keeps settings and the collection, the SmartScreen warning as documented | PKG-02, PKG-04 (D-05) | Needs a real interactive Windows desktop and a fresh profile; the installer must never run on the owner's own account during automated work | Owner, in a new local Windows user account on their PC (Smart App Control is off there), following the release checklist |
| The trimmed build (no `opengl32sw.dll`, no Qt translations) draws normally on a real GPU | PKG-04 | Offscreen runs cannot show it | Part of the D-05 hand test |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
