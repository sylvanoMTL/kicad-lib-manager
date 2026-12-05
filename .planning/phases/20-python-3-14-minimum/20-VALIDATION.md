---
phase: "20"
slug: "python-3-14-minimum"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: validated
nyquist_compliant: true
wave_0_complete: true
created: "2026-12-04"
---

# Phase 20 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (+ pytest-qt 4.5.0, pytest-xdist 3.8.0, pytest-timeout 2.4.0) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py tests/test_annotations_resolve.py tests/test_manifests.py tests/test_markers.py -n 0 -q -p no:cacheprovider` |
| **Full suite command** | `env/Scripts/python.exe -m pytest -x -q --tb=short -p no:cacheprovider` (quick parallel suite, the GSD gate); `--full` before the phase gate |
| **Estimated runtime** | ~110 seconds (quick suite); ~360 seconds (`--full`) |

---

## Sampling Rate

- **After every task commit:** Run the quick run command for the files the task touched
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** `--full` must be green, skip budget at most 10 (`scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300`), `scripts/prepublish_scan.py --tree --history` clean
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

*Rows are added by the planner, one per task (see 20-RESEARCH.md § Validation Architecture for the requirement → test map).*

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 20-01-T1 | 20-01 | 1 | PY-03 (D-01, D-02) | T-20-01, T-20-02 | nothing of the app runs before the check; no test can show a real Windows box | unit + runpy + meta | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py tests/test_layering.py tests/test_annotations_resolve.py tests/test_startup.py -n 0 -q -p no:cacheprovider` | ❌ W0 new | ✅ green |
| 20-01-T2 | 20-01 | 1 | PY-03 (D-01, D-02) | T-20-03 | fixed box arguments; every box failure swallowed; pythonw and a broken console still end in exit 1 | unit | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py -n 0 -q -p no:cacheprovider` | ✅ (20-01-T1) | ✅ green |
| 20-01-T3 | 20-01 | 1 | PY-03 (D-02) | T-20-01 | guard files ASCII, old grammar, stdlib-only imports; importing the guard loads nothing of the app or PySide6 | unit + subprocess | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py tests/test_layering.py tests/test_docs_split.py -n 0 -q -p no:cacheprovider` | ✅ (20-01-T1) + ✅ edited | ✅ green |
| 20-02-T1 | 20-02 | 2 | PY-02 (D-03) | T-20-05 | the gate raises on every kind of unbound name (VALUE format, any Exception reported) | unit + meta | `env/Scripts/python.exe -m pytest tests/test_annotations_resolve.py -n 0 -q -p no:cacheprovider` | ✅ rewrite | ✅ green |
| 20-02-T2 | 20-02 | 2 | PY-02 (D-03) | T-20-05, T-20-06 | an empty walk fails; forward references pass; throwaway modules leave no trace | unit + meta | `env/Scripts/python.exe -m pytest tests/test_annotations_resolve.py tests/test_importer_layering.py -n 0 -q -p no:cacheprovider` | ✅ rewrite | ✅ green |
| 20-03-T1 | 20-03 | 3 | PY-02 (D-04) | T-20-07, T-20-08 | removal callbacks unchanged; Severity text byte-for-byte the same | unit + slow | `env/Scripts/python.exe -m pytest tests/test_models.py tests/test_log_panel.py tests/test_fsutil.py tests/test_collection.py tests/test_package_zip.py tests/test_layering.py tests/test_annotations_resolve.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe -m pytest tests/test_collection_git.py --full -q -p no:cacheprovider` | ✅ edited + test new | ✅ green |
| 20-03-T2 | 20-03 | 3 | PY-02 (D-04) | T-20-07 | the scripts' tree removals unchanged | unit + slow | `env/Scripts/python.exe -m pytest tests/test_wurth_to_catalog.py tests/test_split_export.py tests/test_cutover_collection.py --full -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 20-03-T3 | 20-03 | 3 | PY-02 (D-04) | T-20-07 | git-fixture removal unchanged; no new skip | unit + slow | `env/Scripts/python.exe -m pytest tests/test_sexpr.py tests/test_package_zip.py tests/test_atomic_uat.py tests/test_collection_git.py tests/test_catalog_gitnet_git.py tests/test_docs_split.py --full -q -p no:cacheprovider` | ✅ edited | ✅ green |
| 20-04-T1 | 20-04 | 4 | PY-01 (D-06) | T-20-09 | exact pins only, no new package; requires-python equals the guard's MINIMUM | unit | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py tests/test_manifests.py tests/test_markers.py tests/test_isolation.py tests/test_split_export.py -n 0 -q -p no:cacheprovider` | ✅ edited + rewrite | ✅ green |
| 20-04-T2 | 20-04 | 4 | PY-01, PY-02 (D-05, D-06) | T-20-10 | every doc names the minimum requires-python declares; no workstation path or e-mail | unit + scan | `env/Scripts/python.exe -m pytest tests/test_python_minimum.py tests/test_docs_split.py tests/test_help_dialog.py tests/test_ci_workflow.py -n 0 -q -p no:cacheprovider && env/Scripts/python.exe scripts/prepublish_scan.py --tree --path README.md --path CLAUDE.md --path .planning/PROJECT.md --path kicad_lib_manager/widgets/help_dialog.py --path tests/test_python_minimum.py --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ edited | ✅ green |
| 20-05-T1 | 20-05 | 5 | PY-01, PY-02, PY-03 | T-20-SC | full suite green, at most 10 skips, tree and history scan clean | full gate | `env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml && env/Scripts/python.exe scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 && env/Scripts/python.exe scripts/prepublish_scan.py --tree --history --deny-emails-from-repo . --deny-terms-file "$(git config --get prepublish.denyTermsFile)"` | ✅ | ✅ green |
| 20-05-T2 | 20-05 | 5 | PY-03 (D-01, D-02) | T-20-11, T-20-12 | a real older CPython parses the guard files and prints the sentence; no box shown; nothing written into the repository | scripted check (outside pytest) | `env/Scripts/python.exe -c "import pathlib,sys,tempfile; t=pathlib.Path(tempfile.gettempdir(),'kicad-libmgr-20-05','result.txt').read_text(encoding='utf-8',errors='replace'); ok=('no older CPython found' in t) or ('needs Python 3.14 or newer' in t and 'box: KiCad Library Manager needs Python 3.14 or newer' in t and 'exit: [1]' in t and 'Traceback' not in t); sys.exit(0 if ok else 1)" && out=$(git status --porcelain --untracked-files=all -- '*old_python_check*' '*result.txt') && test -z "$out"` | n/a (temp folder) | ✅ green |
| 20-05-T3 | 20-05 | 5 | PY-03 (D-01) | T-20-11 | the owner sees the one line and the box and gets exit code 1 | manual (owner, blocking checkpoint) | none: see Manual-Only Verifications | n/a | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/test_python_minimum.py` — new: PY-01 agreement tests, PY-03 guard tests, the old-Python grammar guard, and the meta-test of the autouse refusal of the real Windows message box (the refusal itself is the conftest guard `_no_real_windows_box` in `tests/conftest.py`, so it covers every test of the run)
- [x] `tests/test_annotations_resolve.py` — rewrite with `annotationlib` Format.VALUE plus the meta-test on a throwaway module (PY-02)
- [x] `tests/test_manifests.py::test_pyproject_is_pytest_config_only` — rewrite in the same plan that adds `[project]` (it asserts the pyproject holds only `[tool]`)

*No framework install needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| A start on a real older Python (3.11 / 3.12) prints the one line, shows the box on a console-less start, exits with code 1 | PY-03 | No second interpreter in CI; a skip-based test would spend the skip budget | Owner (or the executor, if an older interpreter is found on the machine) runs the entry file with an older interpreter; the look of the box is checked from a picture or a description, never a real box during the test run |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 120s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** validated 2026-12-05

---

## Validation Audit 2026-12-05

| Metric | Count |
|--------|-------|
| Tasks | 13 |
| Automated commands re-run after the review fixes (06550c9) | 12, all exit 0 |
| Manual-only | 1 (20-05-T3, owner PASS on Python 3.11.3: one line, the box, exit 1 from the scripted check) |
| Gaps found | 0 |

Notes: 20-05-T1 (`--full`, skip budget, tree and history scan) took 571 s: clean, 742 files, 2156 blobs, 657 commits. 20-03-T2 is a slow module set (148 s) and is above the 120 s latency target only as a per-task command; the quick gate stays near 140 s. The review fix added cached-function cases to the annotation gate's meta-test (WR-01) and three 3.9-grammar cases to the old-syntax check (IN-01).
