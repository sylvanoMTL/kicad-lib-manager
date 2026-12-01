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
| 18-xx-xx | xx | x | TBL-03 | T-18-xx | Never writes KiCad's global lists (samefile, kicad_common.json content rule, writer guard) | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py -x -q --tb=short -p no:cacheprovider -n 0` | ❌ W0 | ⬜ pending |
| 18-xx-xx | xx | x | TBL-04 | — | N/A | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_project.py tests/test_main_window_root.py -x -q --tb=short -p no:cacheprovider -n 0` | ❌ W0 | ⬜ pending |
| 18-xx-xx | xx | x | TBL-05 | — | External rows byte-identical | unit + window | `env/Scripts/python.exe -m pytest tests/test_write_tables.py tests/test_table_merge.py -x -q --tb=short -p no:cacheprovider -n 0` | ✅ (extend) | ⬜ pending |
| 18-xx-xx | xx | x | TBL-06 | — | N/A | window + unit | `env/Scripts/python.exe -m pytest tests/test_main_window_project.py tests/test_help_dialog.py -x -q --tb=short -p no:cacheprovider -n 0` | ❌ W0 | ⬜ pending |
| 18-xx-xx | xx | x | TBL-07 | — | Shadow check never blocks Generate | unit + window | `env/Scripts/python.exe -m pytest tests/test_kicad_project.py tests/test_main_window_import.py -x -q --tb=short -p no:cacheprovider -n 0` | ❌ W0 | ⬜ pending |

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
