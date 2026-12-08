---
phase: 22-correcting-parts-and-git
plan: 23
subsystem: release-gate
tags: [gate, full-suite, skip-budget, prepublish-scan, nuitka, nsis, owner-check, phase-gate]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "22-01 to 22-22 (the Git menu, Commit Changes, replace, delete, texts), 22-24 and 22-26 (the User Guide pictures), 22-25 (the window and line-end corrections)"
provides:
  - "The phase gate on the final code: full suite, skip budget and the scan of tree and history are green"
  - "One local installer of that code (self check 11 checks twice, nothing downloaded), with the owner's 14 steps as a file beside it"
  - "The filled verification map of 22-VALIDATION.md (every automated row green, the owner row open)"
affects: [22-verify-work, 21-15]

plan_head_before: 25ee892
plan_head_after: 44dc29bfc039c3b6657f1bb9435d3804f3b083aa

actuals:
  tokens: 15800
  tasks: 1
  commits: 1

key-decisions:
  - "The plan is NOT complete: Task 2 (the owner's check in the installed app, with a real GitHub account) is open, so the status is halted, no requirement is marked complete and ROADMAP progress is not advanced"
  - "A stale pinned position in the slow test tests/test_history.py was corrected (found by the first full run), not worked around: the test now checks History's neighbours in the Git menu"

requirements-completed: []

coverage:
  - id: D1
    description: "The whole phase is green on the final code: full suite, skip budget, scan of tree and history"
    verification:
      - kind: other
        ref: "env/Scripts/python.exe -m pytest --full -q -p no:cacheprovider --junitxml=junit.xml (9119 passed, 5 skipped, 43 deselected)"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 (0 failed, 0 errors)"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history (clean: 975 files, 3166 blobs, 836 commits)"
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

duration: about 1 hour of machine time (two full runs of 8.5 and 9.5 minutes, one scan of each, one build of 5 minutes)
completed: 2026-12-08
status: halted
---

# Phase 22 Plan 23: the phase gate Summary

**Task 1 is green: 9119 tests pass on the final code, the scan of tree and history is clean, and one local installer (24.2 MB, 11-check self check twice, no download) is built with the owner's 14 steps beside it. Task 2, the owner's check in the installed app, is OPEN, so the plan is not complete.**

## Status: the owner check is open

Task 2 (`checkpoint:human-verify`, `gate="blocking"`) has not been run. Nobody has answered it. This SUMMARY records only Task 1. The plan stays open: no requirement is marked complete, ROADMAP progress is not advanced, `nyquist_compliant` stays `false` in 22-VALIDATION.md, and `status: halted` above tells the orchestrator the plan stopped at its designed checkpoint. The executor started no installer, no uninstaller and no normal start of the app; the only start of the compiled app was the build's own `--selftest`. Nothing was pushed, tagged or released.

## Task 1: gate and local build

| Check | Result |
|-------|--------|
| First full run (`pytest --full --junitxml`) | 9118 passed, 5 skipped, **1 failed** (`tests/test_history.py::test_history_from_the_git_menu`), 508 s. Cause and fix below. |
| Full run on the final code (after the fix, commit `44dc29b`) | **9119 passed, 5 skipped, 43 corpus tests deselected (the run printed the count), 5 warnings, 570 s (9 min 30 s)**. Compare 21-14: 7056 passed, 5 skipped, 43 deselected, 5 warnings, 373 s. |
| Skip budget (`--max-skips 10 --min-passed 5300`) | `skip budget: 9119 passed, 5 skipped (max 10), 0 failed, 0 errors` |
| The five skips | Same kind as 21-14: three symlink-privilege skips on this account, the real KiCad config table test (`KICAD_TEST_REAL_CONFIG`) and the manual UAT scratch install (`KICAD_IMPORT_UAT_DIR`). |
| The five warnings | Same as 21-14: a PySide6 deprecation of the `QDragEnterEvent` constructor in one drag test. |
| Pre-publish scan, tree and history, with the owner's deny lists | `prepublish_scan: clean (975 files, 3166 blobs, 836 commits)`, 72 s. Compare 21-14: 809 files, 2376 blobs, 712 commits. |
| Run-level guards | The run printed no line about changed real state. |
| Build precondition (Dependency Walker zip and `build-env/` stamp) | Exit 0: the pinned zip and the stamp matched, so the build could not download. |
| `scripts/build_installer.py` (Nuitka standalone, compiled selftest twice, NSIS, SHA-256) | exit 0 in **308 s** (21-14: 258 s). Nothing was downloaded and nothing installed into `env/` or `build-env/`; `--clean` was not used. |
| Self check lines | `build/selftest-1.txt`: `selftest passed: 11 checks`; `build/selftest-2.txt`: `selftest passed: 11 checks` (the second run reused the first run's saved scan, as the build requires). |
| Installer | `KiCad-Library-Manager-3.0.0-setup.exe`, **25,354,811 bytes (24.2 MB)**, SHA-256 `64514052e9a0adf183b37a66eaf06fb8f66f02ba5229b001af51c250d0d34f72` (`.sha256` file beside it). The app folder `dist/KiCadLibraryManager` is 92 MB. |
| Size against 21-14 | 21-14's last local installer was 24,240,817 bytes (the runner's 24,542,599); this one is **+1.11 MB (+4.6 percent)**. The 31 guide pictures weigh 1.28 MB on disk, so the growth is explained by them. The app folder grew from about 87 MB to 92 MB. |
| Guide pictures in the app folder | `kicad_lib_manager/resources/guide` holds **31 files, the same 31 names as the source folder and byte-identical** (compared one by one); the uninstall list names them. |
| `git status --porcelain -- junit.xml dist build build-env` | prints nothing (all git-ignored) |

The build log holds only the three result lines of the script (no compiler warning, no download line).

### Deviation: a stale pinned test found by the first full run

**1. [Rule 1 - Bug] `tests/test_history.py` pinned History as the third item of the Git menu**
- **Found during:** Task 1 (first full run)
- **Issue:** `test_history_from_the_git_menu` (a slow test, so the quick runs of plans 22-14 to 22-26 never ran it) asserted that the third Git entry was `Git > History...`. Plans 22-14 to 22-17 put Check Remote, Push, Pull and Remote... before it (the pinned menu layout in `tests/test_menu_regroup.py` is right); the app is correct, the test was stale.
- **Fix:** the test now finds the item by name and asserts its real neighbours (a separator before it, `Git > Git Name and Email...` after it). It still proves the item exists, is enabled and sits in the Git menu; nothing was skipped or loosened.
- **Files modified:** `tests/test_history.py`
- **Verification:** the module alone with `--full -n 0` (13 passed), then the whole gate again from the start (the run above).
- **Committed in:** `44dc29b`

**Total deviations:** 1 auto-fixed (1 bug in a test). **Impact:** none on the app; the gate numbers above are those of the second full run on the final code.

### `dist/OWNER-CHECK.md` and the corrections to the steps

The file (LF, git-ignored, never committed, no path of this workstation, the 14 steps, the installer's file name in step 1) is made from the `<how-to-verify>` text of Task 2. Before it was written every button, menu item, window text and number of the 14 steps was compared with the code as it is now (menu texts in `main_window.py` and `gitstate.py`, the Open/New collection windows, the import window's field labels, the Replace box column and tick names, the remote and identity windows, the Delete Part question, the Push cancel sentence, the Check Address answer, the help page names). Everything matched except two statements, which were corrected in the plan and in the file:

1. **Step 2.** The text said a part committed last time (LM358N) is not listed. That holds only in the old test collection; in a new collection (`Test_Parts`, the case the same step names with `(3)`) LM358N is uncommitted and listed. The sentence now says both.
2. **Step 10.** After Check Remote the Git menu shows `Push (1 commit)` greyed out (both sides have news: `gitstate.push_state` keeps Push disabled until the pull) and `Pull (1 commit)` enabled. The step now says Push is greyed out until you have pulled, which is right, so the owner does not read it as a fault.

No other step needed a change. Two points the owner may meet and that are not faults: step 12 deletes the last part of `Atomic_Regulator_Linear` in a new collection, so the Part Deleted window also reports the library file removed; and step 6 may find that Git's credential manager already has a sign-in, in which case the push simply works (the step already says what to write down).

## Owner check

**OPEN. No answer yet.** The 14 steps are in `dist/OWNER-CHECK.md` beside the installer. When the owner answers, record here for each step whether it worked or what was seen instead, and Research Assumptions A1 (Git's sign-in window and the browser open from the installed app) and A2 (Cancel during the sign-in sends nothing and leaves no window behind) as confirmed or as a gap. Every difference becomes a gap for `/gsd-verify-work`; an A1 failure is a blocking gap with the sentence the app showed (the research names the way out: one sign-in from a terminal, then retry).

| Step | Answer |
|------|--------|
| 1 to 14 | open |
| A1 | open |
| A2 | open |

## Files Created/Modified
- `tests/test_history.py` - the History position check found by name (commit `44dc29b`)
- `.planning/phases/22-correcting-parts-and-git/22-VALIDATION.md` - every row of the verification map has a status (58 green, 22-23-02 waiting for the owner), the Wave 0 list and the sign-off list ticked except `nyquist_compliant`
- `.planning/phases/22-correcting-parts-and-git/22-23-PLAN.md` - the two corrected sentences in Task 2's `<how-to-verify>`
- Not committed (git-ignored): `junit.xml`, `build/`, `dist/` (the installer, its `.sha256`, `release-notes.md`, `OWNER-CHECK.md`)

## Decisions Made
- The plan is left open at its checkpoint instead of being ticked complete; see the status section.
- `nyquist_compliant` stays `false` until the one manual row (22-23-02) is answered.

## Issues Encountered
- The stale slow test above. Nothing else: no warning in the build log, no change of real state reported by the guards, no download.

## User Setup Required
**External service configuration is needed for Task 2:** one new empty private GitHub repository (no README, no .gitignore, no licence) at https://github.com/new, created by the owner during step 4. Nothing else; no USER-SETUP.md was generated.

## Next Phase Readiness
- The owner runs Task 2 from `dist/OWNER-CHECK.md` in the other Windows account; the orchestrator puts the file beside the installer.
- After the owner's answer: record it above, close the plan, then `/gsd-verify-work` for the phase; plan 21-15 (the release) runs after that.

## Self-Check: PASSED
- Commit `44dc29b` exists on `main`; `tests/test_history.py`, `22-VALIDATION.md` and `22-23-PLAN.md` hold the edits; `dist/KiCad-Library-Manager-3.0.0-setup.exe`, its `.sha256` and `dist/OWNER-CHECK.md` exist (14 numbered steps, no drive path, checked by the plan's third command).
- `git status --porcelain -- junit.xml dist build build-env` prints nothing.
