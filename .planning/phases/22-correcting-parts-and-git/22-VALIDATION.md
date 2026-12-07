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

*Filled by the planner. Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_pending.py`, `tests/test_commit_changes_dialog.py`, `tests/test_main_window_commit_button.py`, `tests/test_git_menu.py` (GIT-01, GIT-02)
- [ ] `tests/test_gitsync.py`, `tests/test_gitsync_git.py`, `tests/test_gitsync_pull.py`, `tests/test_remote_dialog.py`, `tests/test_git_step_dialog.py` (GIT-03)
- [ ] `tests/test_gitconfig.py`, `tests/test_history.py` (GIT-04)
- [ ] `tests/test_usage.py`, `tests/test_delete_part.py`, `tests/test_delete_part_dialog.py`, `tests/test_replace_plan.py`, `tests/test_import_dialog_replace.py` (PART-01/02)
- [ ] `tests/test_counts.py`, `tests/test_plain_language.py` (nits, UI-SPEC offscreen check 12)
- [ ] Shared fixtures: an unborn "new collection" repository builder (extend `tests/gitfixtures.py`; `make_superproject`, `advance_remote_main`, `commit_file`, `write_hook` already exist), a bare-remote helper with `allow_file`, a canned-output table for `classify`, a file-lock helper for the restore test (Windows `CreateFileW` with share mode, as used in this research)
- [ ] Framework install: none (already in `requirements-dev.txt`)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Git's sign-in window and the browser open from the installed app, and Push and Pull work after it | GIT-03 | needs a real GitHub account; tests never use the network | Owner, installed build: Git > Remote... with a new empty private repository, Push, sign in in the browser, check the commits on GitHub |
| Cancel during the sign-in leaves no window behind and sends nothing | GIT-03 | same | Press Cancel while the sign-in window is open |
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
