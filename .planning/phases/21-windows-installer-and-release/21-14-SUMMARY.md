---
phase: 21-windows-installer-and-release
plan: 14
subsystem: release
tags: [gate, nuitka, nsis, github-actions, dry-run, hand-test, d-05]

requires:
  - phase: 21-windows-installer-and-release
    provides: "21-01 to 21-13: the version source, the notices, the release check, the running-app marker, the selftest, the Nuitka build, the NSIS installer, the CI installer check, release.yml, the release docs and the hand-test checklist"
provides:
  - "The regression gate over 21-01 to 21-13 (full suite, skip budget, pre-publish scan of tree and history) and a fresh local Nuitka build and installer on the final code"
  - "Three release.yml dry runs on GitHub; the third is green on the pushed commit, with the installer checks passing with and without Git and no release created"
  - "The owner's D-05 hand test: passed for the installer scope, with four product gaps found (for the new Phase 22) and some nits"
affects: [21-15, 22]

plan_head_before: 93740e0ceafd74d25457187e0bf94a294406bf8c
plan_head_after: 37f9dc23086fd5baa82cd535cfb2dc9bee9d3e2b

key-decisions:
  - "2026-12-07: hand test passed; Phase 22 (Git menu, commit later, replace and delete a part) is built before the v3.0.0 release, which waits in plan 21-15"
  - "The two failed dry runs were fixed by two quick tasks (MSVC 14.3 or newer accepted; the app folder dropped from PATH in the compiled app), not by changing this plan's scope"

requirements-completed: [PKG-02]

actuals:
  tokens: 18000
  tasks: 3
  commits: 10

duration: 3 days of elapsed time, mostly waiting on the owner and on GitHub runs (the local gate and build took about 12 minutes of machine time)
completed: 2026-12-07
status: complete
---

# Phase 21 Plan 14: Gate, dry run and owner hand test Summary

**The whole build is green locally (7056 passed, 5 skipped, scan clean, fresh Nuitka installer) and on GitHub (third `release.yml` dry run, with and without Git); the owner's hand test in a second local Windows account passed for the installer, and found four product gaps that become Phase 22, so the v3.0.0 release waits.**

## Performance

- **Tasks:** 3 (a tracer, a decision checkpoint, a human-verify checkpoint), all closed.
- **Files:** none written by this plan's own tasks (`files_modified` is empty). Run output (`junit.xml`, `build/`, `dist/`, `build-env/`) stays git-ignored.
- **Commits:** the `commits: 10` in the frontmatter is measured (`git rev-list --count` from the recorded base to `37f9dc2`). None of them is a task commit of this plan: all ten belong to the two quick tasks that fixed the failed dry runs (see Deviations).

## Task 1: the gate and the local build (green)

Run as one background chain, then the build, on the final code of Phase 21 (before the two dry-run fixes):

| Check | Result |
|-------|--------|
| `pytest --full` with `--junitxml` | 7056 passed, 5 skipped, 43 corpus tests deselected (printed), 5 warnings, 373 s |
| Skip budget (`--max-skips 10 --min-passed 5300`) | `7056 passed, 5 skipped (max 10), 0 failed, 0 errors` |
| Pre-publish scan, tree and history, with the owner's deny lists | `prepublish_scan: clean (809 files, 2376 blobs, 712 commits)`, 55 s |
| `scripts/build_installer.py` (Nuitka standalone, compiled selftest twice, NSIS, SHA-256) | exit 0 in 258 s; installer 23.1 MB; both selftest reports `selftest passed: 11 checks` |

The five skips are the same kind as before (three symlink-privilege skips on this account, the real KiCad config table test and the manual UAT scratch install). The skip count is within the budget of 10 and not higher than Phase 20's. No installer was started on the owner's account. The build was run by the orchestrator on the owner's direct approval (the executor does not run the long build chain itself in this run).

The two fixes below changed the code after this gate; each quick task re-ran its own tests, a local rebuild (selftest 11 checks twice) and the pre-publish scan, and the third dry run on GitHub ran the quick suite again on `37f9dc2`.

## Task 2: the release.yml dry run on GitHub (green on the third run)

Owner decision: push the commits and run the trial (chosen after the orchestrator explained what a trial build is for), then push and rerun twice more after each fix. The pushes and the `gh workflow run` were made by the orchestrator on the owner's direct answers; the executor never pushed or started a workflow.

| Run | Commit | Result |
|-----|--------|--------|
| 1 (`47647936663`) | `93740e0` | Failure at "Build the installer": Nuitka found `cl` 14.5 on the runner, the options pinned `--msvc=14.3`. Fixed by quick task `261206-h3f`. |
| 2 (`47652679913`) | `fb0c181` | Compile passed with MSVC 14.5, then the compiled selftest (run 1 of 2) failed on `folder: a PATH folder of the app holds a DLL`. Fixed by quick task `261206-if5`. |
| 3 (`47656694108`) | `37f9dc2` | Success, event `workflow_dispatch`, build job 11 min 22 s, release job skipped. |

Run 3 steps: quick test run 13:44:36 to 13:47:32; Install NSIS 13:47:33 to 13:47:42; **Build the installer 13:47:42 to 13:54:29 (6 min 47 s, the Nuitka compile with the runner's MSVC, both selftests and the installer; Assumption A13)**; Check the installer 13:54:29 to 13:55:19; Hide Git; Check the installer without Git 13:55:19 to 13:55:23; the artifact upload passed. The installer on the runner is 23.4 MB (24,542,599 bytes). The build script prints no compiler line, so Assumption A12 rests on MSVC 14.5, which run 2's refusal text named (a `Version C compiler:` line was not printed in the log).

`check_installer.py` printed, on the runner:

- `ok: fresh install`, `ok: installed selftest`, `ok: repair`
- `info: the installer refused with exit code 5 (expected 5)` and `info: the uninstaller refused with exit code 5 (expected 5)`, then `ok: running app` (Assumption A4)
- `info: the older installer refused with exit code 4 (expected 4)`, `ok: downgrade refused`
- `ok: upgrade over an older build` (the upgrade through the old uninstaller, Assumption A16)
- `ok: uninstall keeps settings`
- `--git-hidden`: `ok: fresh install without Git`, `ok: installed selftest without Git`, `ok: uninstall without Git`

`gh release list` was empty after the run: no release exists. For the hand test the first build is the local installer of the quick-task rebuild (24,240,817 bytes) and the second build is the run 3 artifact (24,542,599 bytes); both checksums were verified with `sha256sum -c` before the owner used them.

## Owner hand test

The owner ran the D-05 hand test on 2026-12-07. It ran on an existing second local Windows account on the owner's PC, not on a newly created account. That account had no Git identity (no `user.name` or `user.email`); Git for Windows and KiCad 10.0 are installed machine-wide, and the app found Git. The first build was installed, the second build was used for the upgrade.

**Result: passed for the installer scope.** The owner's answer was a pass with findings; every difference is listed below as a gap for `/gsd-verify-work`.

Passed:

- Install of the first build; the app starts; the first-run window "Set Up Your Library Folder" draws correctly (Use KiCad's Folder is disabled because `KICAD_LIB_GITHUB` is not set there).
- New Library Collection in the account's Documents folder: created and scanned, and the main window drew normally (no blank or black window; this settles Assumption A19 for this GPU and account).
- The second installer run while the app was open showed "KiCad Library Manager is running. Close it, then choose Retry." with Retry and Cancel. After the app was closed, Retry upgraded in place.
- After the upgrade the app opened the same collection and logged "Showing the saved scan from 2026-12-07 09:42: no library file changed since then": settings and the saved scan were kept.
- Import Part: a SnapEDA package (MCP1703T-1202E_CB) into Atomic_Regulator_Linear with the atomic check passed and no warnings; later LM358N_NOPB and LM324N into Atomic_Amplifier_Operational.
- With no Git identity the Commit button was disabled with "Commit unavailable: git does not know who you are: set user.name and user.email, or GIT_AUTHOR_NAME, ..." (the correct refusal). After the owner set a Git identity, the commit of LM358N_NOPB worked (3 files).
- No console window flashed at any time during the imports and the commit (D-09 confirmed by the owner).

Not covered by the hand test (exactly as recorded):

- SmartScreen "Windows protected your PC" was not shown for files copied locally (no Mark of the Web); it is checked against the release wording in plan 21-15.
- Uninstall answering No was not run by hand; `check_installer.py` covers it on CI on every build.
- F1 User Guide in the installed app was not reported.

### Findings from the hand test

Findings 1 to 4 are product gaps the hand test showed. None of them is an installer defect, and none blocks the installer itself. They are recorded as gaps for `/gsd-verify-work` and are built as the new Phase 22.

1. **No way to commit later.** Commit exists only in the Import Result view. After it is closed, the regulator MCP1703T, the op amp LM324N and the new collection's skeleton files stay uncommitted with no in-app way to commit them. The owner could not tell what the LM358N commit included (it held only that part's 3 files).
2. **No Git menu.** There is no commit of pending changes, no remote, no push or pull, no history and no Git identity setting.
3. **No way to replace a part already installed.** Importing it again stops with "Nothing to install: this part is already in {library}".
4. **No way to delete a part from a library.**

Finding 5, nits kept as follow-ups (not gaps for Phase 22's scope):

- "Found 1 symbol libraries, 1 footprint libraries" uses the wrong plural form; the same pattern appears in catalog texts and in the selftest's pinned line.
- "Custom branch: not available" shows on a brand-new collection without a Git identity.
- The "git does not know who you are" message could tell a new user how to fix it.

### Owner decision (2026-12-07)

Findings 1 to 4 are built before v3.0.0 as a new Phase 22; the release (plan 21-15) waits for Phase 22. The planned Git menu holds: Commit changes..., Remote and Push/Pull, History, and Git name and email.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Dry run 1 failed: the runner's MSVC is newer than the options pin**
- **Found during:** Task 2 (run `47647936663` on `93740e0`)
- **Issue:** Nuitka found `cl` 14.5 on the GitHub runner; `packaging/nuitka-options.txt` pinned `--msvc=14.3`, so `build_installer.py` refused.
- **Fix:** quick task `261206-h3f`: the option is now `--msvc=latest` and the preflight accepts MSVC 14.3 or newer; CLAUDE.md and the build docs say Build Tools 2022 or newer.
- **Commits:** `d3c85f8` (test), `56a0a8e`, `1b5a83f`, docs `fb0c181`. A local rebuild passed (MSVC 14.3 locally, 4 min 15 s, selftest 11 checks twice).

**2. [Rule 1 - Bug] Dry run 2 failed: the app folder was on PATH in the compiled app**
- **Found during:** Task 2 (run `47652679913` on `fb0c181`)
- **Issue:** Nuitka 4.4.1's PySide6 support puts the app folder on PATH on Windows standalone builds, in its 8.3 short form. The selftest's folder check compared the long form with the short form, so on the owner's PC (short names on) it passed falsely, while on the runner (no short names) it matched and failed. The research addendum's note that no PATH strip was needed was wrong.
- **Fix:** quick task `261206-if5`: the compiled app drops the app folder from PATH right after PySide6 is first imported, and the selftest's folder check compares the long forms; CLAUDE.md names both.
- **Commits:** `d8f5331` and `2d5702a` (tests), `6c4ecde`, `15e7921`, `466cb69`, docs `37f9dc2`. A local rebuild passed on a volume with short names (selftest 11 checks twice).

**3. [Process] The orchestrator ran the build and the pushes itself**
- The local Nuitka build (Task 1) and the three pushes and dry runs (Task 2) were run by the orchestrator on the owner's direct answers, not by the executor. The executor made no push, no tag, no workflow run and no release, and started no installer or compiled app.

**Total deviations:** 2 auto-fixed through quick tasks (1 blocking, 1 bug), 1 process note. **Impact:** the plan's result is unchanged; both fixes were found only by a real run on GitHub, which is what the dry run is for.

## Requirements

- **PKG-02 (marked complete):** the installer is per-user with a Start menu entry, upgrades in place (the owner's Retry upgrade kept the settings and the saved scan), refuses while the app runs (hand test and CI), refuses a downgrade (CI exit code 4) and uninstalls keeping settings (CI). The hand-test uninstall with No was not run by hand; CI covers it on every build.
- **PKG-01, PKG-03, PKG-04 and PKG-07** were already complete before this plan. This plan's evidence adds to them: the build is green locally and on the runner, the Git-hidden check passes, and the compiled app imported, committed and showed no console window in the hand test.
- **PKG-05 and PKG-06 stay open:** they depend on plan 21-15, which publishes `v3.0.0` and reads the live release back (the tag rule, the checksum file and the release check against the real API). The dry run does not create a release, so they cannot be shown until then.

## Known Stubs

None.

## Threat Flags

None. The pre-publish scan was clean before each push (809 files and 813 files). The hand test ran on a separate local account, not on the owner's main account.

## Next Phase Readiness

- Plan 21-15 (publish v3.0.0 and read the live release back) waits for Phase 22.
- Phase 22 is to be added to the roadmap: the Git menu (Commit changes..., Remote and Push/Pull, History, Git name and email), commit later, replace a part and delete a part (findings 1 to 4). The nits of finding 5 are follow-ups.
- Before the release, the SmartScreen wording is still to be checked against a downloaded release file (a file with the Mark of the Web), and the F1 User Guide in the installed app is still to be seen.

## Self-Check: PASSED

- Records read: the Task 1, Task 2 and Task 3 records (gate counts, run ids, hand-test answer); the SUMMARY's figures are copied from them.
- Commits named above (`93740e0`, `d3c85f8`, `56a0a8e`, `1b5a83f`, `fb0c181`, `d8f5331`, `2d5702a`, `6c4ecde`, `15e7921`, `466cb69`, `37f9dc2`) are in the history of HEAD; the `commits: 10` figure comes from `git rev-list --count 93740e0..HEAD`.
- No code, test or packaging file was changed by this close-out.

---
*Phase: 21-windows-installer-and-release*
*Completed: 2026-12-07*
