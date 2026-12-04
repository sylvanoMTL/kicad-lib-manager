---
phase: "20"
slug: "python-3-14-minimum"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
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

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_python_minimum.py` — new: PY-01 agreement tests, PY-03 guard tests, the old-Python grammar guard, an autouse fixture that refuses the real Windows message box
- [ ] `tests/test_annotations_resolve.py` — rewrite with `annotationlib` Format.VALUE plus the meta-test on a throwaway module (PY-02)
- [ ] `tests/test_manifests.py::test_pyproject_is_pytest_config_only` — rewrite in the same plan that adds `[project]` (it asserts the pyproject holds only `[tool]`)

*No framework install needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| A start on a real older Python (3.11 / 3.12) prints the one line, shows the box on a console-less start, exits with code 1 | PY-03 | No second interpreter in CI; a skip-based test would spend the skip budget | Owner (or the executor, if an older interpreter is found on the machine) runs the entry file with an older interpreter; the look of the box is checked from a picture or a description, never a real box during the test run |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
