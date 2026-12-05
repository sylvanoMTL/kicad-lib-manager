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

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_packaging_files.py`, `tests/test_build_installer.py`, `tests/test_release_workflow.py`, `tests/test_release_check.py`, `tests/test_main_window_release.py`, `tests/test_notices.py`, `tests/test_selftest.py` — new (see 21-RESEARCH.md § Wave 0 Gaps)
- [ ] `tests/conftest.py` — autouse fixtures: no network for the release check, a stub for the `find_git` registry and folder fallback
- [ ] `tests/test_layering.py` / `tests/test_catalog_layering.py` entries for the new modules; `tests/test_menu_regroup.py` row for the hidden Help item
- [ ] `scripts/check_installer.py` and the CI wiring (runs only on the Windows runner, not in the quick suite)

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
