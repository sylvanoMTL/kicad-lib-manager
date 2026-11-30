---
phase: "17"
slug: "library-catalog"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-11-27"
---

# Phase 17 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.x + pytest-qt + pytest-xdist + pytest-timeout (`requirements-dev.txt`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `env/Scripts/python.exe -m pytest tests/<module>.py -n 0` (one module); whole quick run `env/Scripts/python.exe -m pytest` |
| **Full suite command** | `env/Scripts/python.exe -m pytest --full` (one slow module: `env/Scripts/python.exe -m pytest tests/<module>.py --full -n 0`) |
| **Estimated runtime** | ~90 seconds (quick), ~7 min (`--full`) |

Real git (`file://` bare repositories) only runs in `@pytest.mark.slow` tests (the conftest tripwire fails any non-slow test that starts `git init` / `git clone`). The quick run covers the catalog logic through pure functions, a `FakeNet` for the add / update / remove / reinstall state machines, recording-starter argv tests for `catalog/gitnet.py`, and real Python child processes for `procs.StreamedProcess`. See `17-RESEARCH.md` § Validation Architecture.

---

## Sampling Rate

- **After every task commit:** Run the task's own test module(s) with `-n 0`
- **After every plan wave:** Run `env/Scripts/python.exe -m pytest` (quick run); after a wave that adds or edits slow modules, also run those modules with `--full -n 0`
- **Before `/gsd-verify-work`:** `env/Scripts/python.exe -m pytest --full` must be green
- **Max feedback latency:** 120 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| (filled from the PLAN files during execution) | | | | | | | | | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

New test modules named in `17-RESEARCH.md` § "Phase Requirements -> Test Map" (`test_catalog_*.py`, `test_gitnet.py`, `test_procs_stream.py`, `test_scan_catalog.py`, `test_wurth_convert.py`, `test_main_window_catalog.py`), the `make_third_party` builder beside `tests/collectionfixtures.make_collection`, the `FakeNet` fixture and the slow `file://` bare-repo builder. New slow modules are added to the "run before every publish" list in `tests/README.md`.

**Addendum 2026-11-30 (D-38 to D-49, KiCad-list libraries the KiCad way):** new quick (non-slow) test modules `tests/test_kicad_pcm.py`, `tests/test_pcm_zip.py`, `tests/test_pcm_download.py`, `tests/test_pcm_ops.py` and `tests/test_scan_addons.py`, built on fake package zips, a fake downloader, a fake KiCad list and an isolated add-on folder (the Documents `3rdparty` folder is isolated per test like KiCad's settings folder); edits to `test_catalog_addons.py`, `test_catalog_status.py`, `test_catalog_ops.py`, `test_catalog_curated.py`, `test_catalog_layering.py`, `test_main_window_catalog.py` and `test_userdirs.py`; the SparkFun test migration (D-44) moves the tests that use SparkFun as a curated sample onto a sample curated entry in the fixtures. No new slow or skipped test. See `17-RESEARCH.md` § Phase Requirements -> Test Map, rows CAT-09 (reworded) to D-44.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real-network clone, scan, 3D paths and path variables of Würth, SparkFun, Alternate-KiCad-Library | CAT-09 | Tests never use the network (D-22, owner-run) | Add each through the real catalog on the owner's machine; record pass/fail and reason |
| Würth conversion rehearsal and live run with the three pass checks | CAT-12 | Touches the owner's main checkout KiCad reads (D-24..D-27) | Rehearsal on a `--no-local` copy with a scratch KiCad config, then the live run behind the rollback tag |
| Git Credential Manager window does not appear for a private URL | CAT-11 | Could open a window on the owner's desktop | Owner runs the command recorded in `17-RESEARCH.md` |
| KiCad-list libraries the KiCad way: the three add-ons KiCad installed read Installed; install, update and remove of a small listed library seen from both the app and KiCad's Plugin and Content Manager; refusal while KiCad runs; pinned and offline cases; the read-only KiCad add-ons group | CAT-09, CAT-10 (D-45) | Writes KiCad's own add-on folder and installed list; needs KiCad's window to confirm | Rehearsal with `--scratch-root` first, then the live run with KiCad closed, following `17-RESEARCH.md` § Owner-run UAT, Addendum 2026-11-30 steps 1-8 |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
