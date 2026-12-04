---
phase: "19"
slug: "menu-regroup"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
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

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

From `19-RESEARCH.md` (Validation Architecture, Wave 0 gaps):

- [ ] `tests/menu_helpers.py` — `menu_actions(window)` helper that walks the menu bar (menus, items, separators, submenus)
- [ ] `tests/test_menu_regroup.py` — menu order, shortcuts against the CLAUDE.md table, mnemonic uniqueness (MENU-01, MENU-02, MENU-03)
- [ ] `tests/test_path_vars_dialog.py` — the Now / After dialog offscreen: roles, default, Esc, rows, `not set`, elided paths, Already-right and catalog variants
- [ ] `tests/test_main_window_path_vars.py` — the on-demand Settings item and the automatic offers through the new seam
- [ ] `tests/conftest.py` — autouse guard so `PathVarsDialog.exec()` never blocks a test (the existing guard patches only `QMessageBox.exec`)
- [ ] pinned User Guide `(page, h3 anchor)` test generated from `help_outline()` before any guide edit (PITFALLS 32)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| The menu bar and the KiCad Path Variables dialog look right on the owner's screen | MENU-01, MENU-02 | Visual layout (the owner asked for picture-only checks of layout changes) | One off-screen picture of the opened menus and of the dialog, made by the gate plan and shown to the owner; no button pressed |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 180s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
