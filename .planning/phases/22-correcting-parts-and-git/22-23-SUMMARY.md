---
phase: 22-correcting-parts-and-git
plan: 23
subsystem: release-gate
tags: [gate, full-suite, skip-budget, prepublish-scan, nuitka, nsis, owner-check, phase-gate]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "22-01 to 22-22 (the Git menu, Commit Changes, replace, delete, texts), 22-24 and 22-26 (the User Guide pictures), 22-25 (the window and line-end corrections), 22-27 to 22-30 (the review fixes: deletions, Pull undo and cut-off, the windows and reads)"
provides:
  - "The phase gate on the final code (base 061a1dd): full suite, skip budget and the scan of tree and history are green"
  - "One local installer of that code (self check 11 checks twice, nothing downloaded), with the owner's 14 steps as a file beside it"
  - "The filled verification map of 22-VALIDATION.md (every automated row green, the owner row open)"
affects: [22-verify-work, 21-15]

plan_head_before: 25ee892
plan_head_after: 44dc29bfc039c3b6657f1bb9435d3804f3b083aa

actuals:
  tokens: 16500
  tasks: 1
  commits: 1

key-decisions:
  - "The plan is NOT complete: Task 2 (the owner's check in the installed app, with a real GitHub account) is open, so the status is halted, no requirement is marked complete and ROADMAP progress is not advanced"
  - "The first gate and the first installer (made before plans 22-27 to 22-30) are superseded; this SUMMARY describes only the second one, made from the final code"
  - "The stale test found by the first run (tests/test_history.py, commit 44dc29b) is the only code change of this plan; the repeat needed no fix"

requirements-completed: []

coverage:
  - id: D1
    description: "The whole phase is green on the final code: full suite, skip budget, scan of tree and history"
    verification:
      - kind: other
        ref: "env/Scripts/python.exe -m pytest --full --tb=short -q -p no:cacheprovider --junitxml=... (9602 passed, 5 skipped, 43 deselected, 1178 s)"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 (0 failed, 0 errors)"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history (clean: 997 files, 3346 blobs, 859 commits)"
        status: pass
    human_judgment: false
  - id: D2
    description: "One local installer of the final code builds with nothing downloaded and passes both self checks"
    verification:
      - kind: other
        ref: "scripts/build_installer.py (exit 0, build/selftest-1.txt and build/selftest-2.txt: selftest passed: 11 checks)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The owner's 14-step check of the installed app (sign-in, Push, Pull, remote, forgotten parts, replace, delete, guide pictures, no console window)"
    verification: []
    human_judgment: true
    rationale: "Needs a real GitHub account and a real desktop; Research Assumptions A1 and A2 can only be settled by the owner"

duration: about 30 minutes of machine time (one full run of 19.6 minutes, the scan of 79 seconds, one build of about 6 minutes)
completed: 2026-12-08
status: halted
---

# Phase 22 Plan 23: the phase gate Summary

**Task 1 is green on the final code of the phase: 9602 tests pass, the scan of tree and history is clean, and one local installer (24.4 MB, 11-check self check twice, no download) is built from a clean tree at `061a1dd` with the owner's 14 steps beside it. Task 2, the owner's check in the installed app, is OPEN, so the plan is not complete.**

The first gate and the first installer of this plan were made before plans 22-27 to 22-30 changed the code (deletions, the Pull undo and its cut-off case, the windows and reads), so they are superseded; everything below is the second run, on the code the owner will install.

## Status: the owner check is open

Task 2 (`checkpoint:human-verify`, `gate="blocking"`) has not been run. Nobody has answered it. This SUMMARY records only Task 1. The plan stays open: no requirement is marked complete, ROADMAP progress is not advanced (22-23 stays unticked), `nyquist_compliant` stays `false` in 22-VALIDATION.md, and `status: halted` above tells the orchestrator the plan stopped at its designed checkpoint. The executor started no installer, no uninstaller and no normal start of the app; the only start of the compiled app was the build's own `--selftest`. Nothing was pushed, tagged or released.

## Task 1: gate and local build (final code)

| Check | Result |
|-------|--------|
| Code under test | `061a1dd` (main), clean tree before the full run, the scan and the build; the later commit of this plan changes only files under `.planning/` |
| Full run (`pytest --full --tb=short -q`, one run, with `--junitxml`) | **9602 passed, 5 skipped, 43 corpus tests deselected (the run printed the count), 5 warnings, 1178 s (19 min 37 s)**, exit 0. Nothing failed, so nothing was fixed or rerun. Compare the first run of this plan: 9119 passed in 570 s, and 21-14: 7056 passed in 373 s. The 483 new tests since are mostly the review plans' real-git and real-process tests (the cut-off Pull kills a process in a Windows job object), which is also why the run is longer. |
| Skip budget (`--max-skips 10 --min-passed 5300`, on the junit file of that run) | `skip budget: 9602 passed, 5 skipped (max 10), 0 failed, 0 errors` |
| The five skips | Same kind as 21-14: three symlink-privilege skips on this account, the real KiCad config table test (`KICAD_TEST_REAL_CONFIG`) and the manual UAT scratch install (`KICAD_IMPORT_UAT_DIR`). |
| The five warnings | Same as 21-14: a PySide6 deprecation of the `QDragEnterEvent` constructor in one drag test. |
| Run-level guards | The run printed no line about changed real state (the log was searched for it). |
| Pre-publish scan, tree and history, with the owner's deny lists | `prepublish_scan: clean (997 files, 3346 blobs, 859 commits)`, exit 0, 79 s. |
| Build precondition (Dependency Walker zip and `build-env/` stamp) | Exit 0: the pinned zip and the stamp matched, so the build could not download. |
| `scripts/build_installer.py` (Nuitka standalone, compiled selftest twice, NSIS, SHA-256) | exit 0 in about 350 s (21-14: 258 s; the first build of this plan: 308 s). Nothing was downloaded and nothing installed into `env/` or `build-env/`; `--clean` was not used. |
| Self check lines | `build/selftest-1.txt`: `selftest passed: 11 checks`; `build/selftest-2.txt`: `selftest passed: 11 checks` (the second run reused the first run's saved scan, as the build requires). |
| Installer | `KiCad-Library-Manager-3.0.0-setup.exe`, **25,581,761 bytes (24.4 MB)**, SHA-256 `ccea9a462575959446a2664702e955272758bdd1b212e5ca7c576341df61e7b2` (`.sha256` file beside it). The app folder `dist/KiCadLibraryManager` is 93 MB. The first (superseded) installer was 25,354,811 bytes. |
| Guide pictures in the app folder | `kicad_lib_manager/resources/guide` of the build holds **31 files, the same 31 names as the source folder and the same SHA-256 for every file** (compared by a script); the 31 are all `.pic` files. |
| `git status --porcelain -- junit.xml dist build build-env` | prints nothing (all git-ignored); the whole tree was clean after the build |

The build log holds only the three result lines of the script plus the exit code (no compiler warning, no download line).

### The first run of this plan found one stale test (kept, superseded gate)

**1. [Rule 1 - Bug] `tests/test_history.py` pinned History as the third item of the Git menu**
- **Found during:** Task 1 (the first full run, before plans 22-27 to 22-30)
- **Issue:** `test_history_from_the_git_menu` (a slow test, so the quick runs never ran it) asserted that the third Git entry was `Git > History...`. Plans 22-14 to 22-17 put Check Remote, Push, Pull and Remote... before it; the app was right, the test was stale.
- **Fix:** the test finds the item by name and asserts its real neighbours (a separator before it, `Git > Git Name and Email...` after it). It still proves the item exists, is enabled and sits in the Git menu; nothing was skipped or loosened.
- **Files modified:** `tests/test_history.py`
- **Committed in:** `44dc29b`

**Total deviations:** 1 auto-fixed (1 bug in a test), from the first run; the repeat on the final code had none. **Impact:** none on the app.

### `dist/OWNER-CHECK.md` against the current code

The file (LF, git-ignored, never committed, no path of this workstation, the 14 steps, the installer's file name in step 1; the plan's third command exits 0) was checked again against the code of `061a1dd`, because plans 22-27 to 22-30 changed texts and rules. Every menu item, button, window title and sentence the 14 steps name is in the code as written (Commit Changes (n), Git Name and Email... with Save for Custom, History, Remote... with Web address, Save Remote, Remove Remote and Check Address, Push and its `Cancelled. Nothing was sent.`, Replace the installed part with What differs and Replace Part, Delete Part with Keep Part, the User Guide pages Git and Importing Parts). The rules the steps rely on still hold: after Check Remote with news on both sides Push reads `Push (1 commit)` and is greyed out with the pull-first tip while `Pull (1 commit)` is enabled (`gitstate.push_state`, `gitstate.pull_state`; 22-30 made Pull enabled whatever the last answer was, which step 11 needs because it pulls without a check first). `tests/test_owner_steps.py` (plan 22-30) plays steps 5 to 12 against a local bare repository with real git, and it passed in the full run above. **No step needed a change in this repeat.** The two corrections of the first run (step 2: LM358N is listed in a new collection; step 10: Push is greyed out until you have pulled) are already in the file and in the plan.

Two points the owner may meet and that are not faults: step 12 deletes the last part of `Atomic_Regulator_Linear` in a new collection, so the Part Deleted window also reports the library file removed; and step 6 may find that Git's credential manager already has a sign-in, in which case the push simply works (the step already says what to write down).

## Owner check

**OPEN. No answer yet.** The 14 steps are in `dist/OWNER-CHECK.md` beside the installer. When the owner answers, record here for each step whether it worked or what was seen instead, and Research Assumptions A1 (Git's sign-in window and the browser open from the installed app) and A2 (Cancel during the sign-in sends nothing and leaves no window behind) as confirmed or as a gap. Every difference becomes a gap for `/gsd-verify-work`; an A1 failure is a blocking gap with the sentence the app showed (the research names the way out: one sign-in from a terminal, then retry).

| Step | Answer |
|------|--------|
| 1 to 14 | open |
| A1 | open |
| A2 | open |

## Task Commits

1. **Task 1: the gate** - `44dc29b` (test: the stale History position check, found by the first run); the gate itself changes no other file than the record below.

**Plan metadata:** `3cf7605` (the first record, superseded) and the commit that rewrote this SUMMARY and the verification map for the second run (docs). The frontmatter `commits`, `plan_head_before` and `plan_head_after` measure the code commit only; the docs commits follow it.

## Files Created/Modified
- `tests/test_history.py` - the History position check found by name (commit `44dc29b`)
- `.planning/phases/22-correcting-parts-and-git/22-VALIDATION.md` - the statuses of plans 22-28 to 22-30 set to green, the footnote with the counts of this run; 22-23-02 stays waiting for the owner, `nyquist_compliant` stays `false`
- Not committed (git-ignored): `junit.xml`, `build/`, `dist/` (the installer, its `.sha256`, `release-notes.md`, `OWNER-CHECK.md`)

## Decisions Made
- The plan is left open at its checkpoint instead of being ticked complete; see the status section.
- `nyquist_compliant` stays `false` until the one manual row (22-23-02) is answered.
- The first gate is replaced, not kept beside the second: only the final code's numbers are the gate.

## Issues Encountered
- None in the repeat: no failing test, no warning in the build log, no change of real state reported by the guards, no download.

## User Setup Required
**External service configuration is needed for Task 2:** one new empty private GitHub repository (no README, no .gitignore, no licence) at https://github.com/new, created by the owner during step 4. Nothing else; no USER-SETUP.md was generated.

## Next Phase Readiness
- The owner runs Task 2 from `dist/OWNER-CHECK.md` in the other Windows account; the orchestrator puts the file beside the installer.
- After the owner's answer: record it above, close the plan, then `/gsd-verify-work` for the phase; plan 21-15 (the release) runs after that.

## Self-Check: PASSED
- Commit `44dc29b` exists on `main`; `tests/test_history.py` holds the edit; `22-VALIDATION.md` holds the new statuses; `dist/KiCad-Library-Manager-3.0.0-setup.exe`, its `.sha256` and `dist/OWNER-CHECK.md` exist (14 numbered steps, no drive path, checked by the plan's third command).
- `git status --porcelain -- junit.xml dist build build-env` prints nothing.
