---
phase: 22-correcting-parts-and-git
plan: 23
subsystem: release-gate
tags: [gate, full-suite, skip-budget, prepublish-scan, nuitka, nsis, owner-check, phase-gate]

requires:
  - phase: 22-correcting-parts-and-git
    provides: "22-01 to 22-22 (the Git menu, Commit Changes, replace, delete, texts), 22-24 and 22-26 (the User Guide pictures), 22-25 (the window and line-end corrections), 22-27 to 22-30 (the review fixes), 22-31 (Undo This Commit in History), 22-32 (the third review: line ends, undo sentences)"
provides:
  - "The phase gate on the final code (base efe851a): full suite, skip budget and the scan of tree and history are green"
  - "One local installer of that code (self check 11 checks twice, nothing downloaded), with the owner's 15 steps as a file beside it"
  - "The filled verification map of 22-VALIDATION.md (every automated row green, the owner row open)"
affects: [22-verify-work, 21-15]

plan_head_before: 25ee892
plan_head_after: 44dc29bfc039c3b6657f1bb9435d3804f3b083aa

actuals:
  tokens: 16500
  tasks: 1
  commits: 1

key-decisions:
  - "The owner passed the second round on 2026-12-09 with the third installer: the plan is complete and GIT-01 to GIT-04, PART-01 and PART-02 are met"
  - "The first and the second gate and installer are superseded; this SUMMARY describes only the third one, made from the final code of the phase (base efe851a)"
  - "The stale test found by the first run (tests/test_history.py, commit 44dc29b) is still the only code change of this plan; the third run needed no fix"

requirements-completed: [GIT-01, GIT-02, GIT-03, GIT-04, PART-01, PART-02]

coverage:
  - id: D1
    description: "The whole phase is green on the final code: full suite, skip budget, scan of tree and history"
    verification:
      - kind: other
        ref: "env/Scripts/python.exe -m pytest --full --tb=short -q -p no:cacheprovider --junitxml=... (9712 passed, 5 skipped, 43 deselected, 1160 s)"
        status: pass
      - kind: other
        ref: "scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300 (0 failed, 0 errors)"
        status: pass
      - kind: other
        ref: "scripts/prepublish_scan.py --tree --history (clean: 1008 files, 3454 blobs, 874 commits)"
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
    description: "The owner's 15-step check of the installed app (sign-in, Push, Pull, remote, forgotten parts, replace, delete, undo of the delete, guide pictures, no console window)"
    verification: []
    human_judgment: true
    rationale: "Needs a real GitHub account and a real desktop; Research Assumptions A1 and A2 can only be settled by the owner"

duration: about 40 minutes of machine time (one full run of 19 min 20 s, the scan of 91 s, one build of 5 min 27 s)
completed: 2026-12-09
status: complete
---

# Phase 22 Plan 23: the phase gate Summary

**Task 1 is green on the final code of the phase: 9712 tests pass, the scan of tree and history is clean, and one local installer (24.5 MB, 11-check self check twice, no download) is built from a clean tree at `efe851a` with the owner's 15 steps beside it. Task 2, the owner's check in the installed app, passed on 2026-12-09, so the plan is complete.**

Two earlier gates and installers of this plan are superseded. The first (built before plans 22-27 to 22-30) was replaced because those plans changed deletions, the Pull undo and the reads. The second (built from `061a1dd`, installer 25,581,761 bytes) was replaced because plans 22-31 (Undo This Commit in the History window, a new picture and a new step for the owner) and 22-32 (the third review: line-end settings, the sentences of the undo, Commit Changes for a Custom on no branch) changed the code again. Everything below is the third run, on the code the owner will install.

## Status: the owner check passed

Task 2 (`checkpoint:human-verify`, `gate="blocking"`) was answered by the owner on 2026-12-09: pass (see Owner check).

## Task 1: gate and local build (final code)

| Check | Result |
|-------|--------|
| Code under test | `efe851a` (main), clean tree before the full run, the scan and the build; the commit that records this run changes only files under `.planning/` |
| Full run (`pytest --full --tb=short -q`, one run, with `--junitxml`) | **9712 passed, 5 skipped, 43 corpus tests deselected (the run printed the count), 5 warnings, 1160 s (19 min 20 s)**, exit 0. Nothing failed, so nothing was fixed or rerun. The quick gate of the same code (8927 passed, 4 skipped) is part of this run and was not run again. Earlier: the second run of this plan 9602 passed in 1178 s, the first 9119 in 570 s, and 21-14 7056 in 373 s. The 110 new tests since the second run come from 22-31 and 22-32 (undo of a commit, line-end settings, the undo's sentences), mostly real-git tests. |
| Skip budget (`--max-skips 10 --min-passed 5300`, on the junit file of that run) | `skip budget: 9712 passed, 5 skipped (max 10), 0 failed, 0 errors` |
| The five skips | Same kind as 21-14: three symlink-privilege skips on this account, the real KiCad config table test (`KICAD_TEST_REAL_CONFIG`) and the manual UAT scratch install (`KICAD_IMPORT_UAT_DIR`). |
| The five warnings | Same as 21-14: a PySide6 deprecation of the `QDragEnterEvent` constructor in one drag test. |
| Run-level guards | The run printed no line about changed real state (the log was searched for it). |
| Pre-publish scan, tree and history, with the owner's deny lists | `prepublish_scan: clean (1008 files, 3454 blobs, 874 commits)`, exit 0, 91 s. |
| Build precondition (Dependency Walker zip and `build-env/` stamp) | Exit 0: the pinned zip and the stamp matched, so the build could not download. |
| `scripts/build_installer.py` (Nuitka standalone, compiled selftest twice, NSIS, SHA-256) | exit 0 in 5 min 27 s (second build of this plan about 350 s; 21-14: 258 s). Nothing was downloaded and nothing installed into `env/` or `build-env/`; `--clean` was not used. Built from a clean tree at `efe851a`. |
| Self check lines | `build/selftest-1.txt`: `selftest passed: 11 checks`; `build/selftest-2.txt`: `selftest passed: 11 checks` (the second run reused the first run's saved scan, as the build requires). |
| Installer | `KiCad-Library-Manager-3.0.0-setup.exe`, **25,718,112 bytes (24.5 MB)**, SHA-256 `1c322623d3044e5183499f3417f11d6e15dddbf3ab73721e8ca0725078ac1085` (`.sha256` file beside it). The app folder `dist/KiCadLibraryManager` is 94 MB. |
| Guide pictures in the app folder | `kicad_lib_manager/resources/guide` of the build holds **32 files, the same 32 names as the source folder and the same SHA-256 for every file** (compared by a script); all 32 are `.pic` files. The new one since the second build is `undo-commit.pic`. |
| `git status --porcelain` after the build | prints nothing (`junit.xml`, `build/`, `dist/` and `build-env/` are git-ignored; the tree was clean) |

The build log holds only the three result lines of the script plus the exit code (no compiler warning, no download line).

### The first run of this plan found one stale test (kept)

**1. [Rule 1 - Bug] `tests/test_history.py` pinned History as the third item of the Git menu**
- **Found during:** Task 1 (the first full run)
- **Issue:** `test_history_from_the_git_menu` (a slow test, so the quick runs never ran it) asserted that the third Git entry was `Git > History...`. Plans 22-14 to 22-17 put Check Remote, Push, Pull and Remote... before it; the app was right, the test was stale.
- **Fix:** the test finds the item by name and asserts its real neighbours (a separator before it, `Git > Git Name and Email...` after it). It still proves the item exists, is enabled and sits in the Git menu; nothing was skipped or loosened.
- **Files modified:** `tests/test_history.py`
- **Committed in:** `44dc29b`

**Total deviations:** 1 auto-fixed (1 bug in a test), from the first run; the second and the third run had none. **Impact:** none on the app.

### `dist/OWNER-CHECK.md` against the current code

The file (LF, git-ignored, never committed, no path of this workstation, the plan's third command exits 0) now has the plan's **15 steps**: step 13 (undo of the delete from History) is new, the pictures are step 14 and the console window step 15. Every menu item, button, window title and sentence the 15 steps name was looked up in the code of `efe851a` by a script that takes each bold and backtick phrase of the file and searches the package; the phrases it did not find are the owner's own words (the names of the test repository and collection, the GitHub buttons and the step titles) and two texts the app builds from numbers (`Push (1 commit)`, `Remove {part} from {library}`), which were checked by hand against `gitstate`, `importer/delete_part.py` and `importer/pending.py`. Plans 22-31 and 22-32 changed texts of History, Delete Part, Pull and Commit Changes; none of them is quoted by steps 1 to 12, so **no step 1 to 12 needed a change**. What step 13 relies on: the button `Undo This Commit...` of the History window, the question `Undo this commit?` with its table row `{part} comes back`, the buttons `Undo Commit` and `Keep Commit`, the green result `Undone: {subject}. {part} is back in {library}.`, and the new commit `Undo "{subject}"` (`gittexts.undo_message`), which the History window reads again and selects as the newest. Step 14 now says that the page **Git** holds two pictures in its part **History**, the second one the question of Undo This Commit. `tests/test_owner_steps.py` plays the steps against a local bare repository with real git and passed in the full run above.

Two points the owner may meet and that are not faults: step 12 deletes the last part of `Atomic_Regulator_Linear` in a new collection, so the Part Deleted window also reports the library file removed, and the undo in step 13 brings that file back too; and step 6 may find that Git's credential manager already has a sign-in, in which case the push simply works (the step already says what to write down).

## Owner check

**PASS (2026-12-09).** Second round with the third installer, in the same Windows test account and test collection, from a short list of 10 steps beside it (`SECOND-TEST.md`): the undo of the delete left from the first round; the GitHub sign-in removed in the Windows Credential Manager; Push with Cancel during the sign-in; Push with the sign-in; replace; Pull with changes on both sides and Push; Pull with a change on GitHub only; delete with Keep Part, then Delete Part, its commit, its undo and Push; the User Guide pictures and console windows. The owner's answer: "I completed the tests and everything seems alright." Their screenshots show `Undone: Remove LM324N from Atomic_Amplifier_Operational. LM324N is back in Atomic_Amplifier_Operational.`, Git's own `Connect to GitHub` window over the Push step, then `Cancelled. Nothing was sent.` with that window gone, `Pushed 2 commits to github.com (branch main).` and `Nothing to pull: Custom already has everything from github.com.`. Checked from outside: the installed exe has the SHA-256 of this build's exe, and the Git record of the test collection holds both undos, the replace, the combining Pull and the pushes.

The owner's wishes for a later version: Pull above Push in the Git menu, and branches and merging.

**First round, 2026-12-08, with the superseded first installer (by mistake).** Read from the Git record of the test collection afterwards: the commit of the forgotten parts, the push to a new private repository with a real GitHub sign-in (Research Assumption A1), the replace, a Pull with changes on both sides and the push after it, and the delete with its commit all worked. The owner does not remember whether Cancel ended the sign-in (Assumption A2 stays open). They asked for the undo of a commit, which became plan 22-31 and step 13.

When the owner answers the second round, record here for each step whether it worked or what was seen instead, and Research Assumptions A1 (Git's sign-in window and the browser open from the installed app) and A2 (Cancel during the sign-in sends nothing and leaves no window behind) as confirmed or as a gap. Every difference becomes a gap for `/gsd-verify-work`; an A1 failure is a blocking gap with the sentence the app showed (the research names the way out: one sign-in from a terminal, then retry).

| Step | Answer |
|------|--------|
| 1 to 15 | pass: the second round (10 steps on the final installer) covered steps 1, 6, 7, 9 to 15; steps 2, 3 and 8 were seen working in the first round and their automated tests are green, which the owner accepted on 2026-12-10 |
| A1 | worked in the first round (a real sign-in and a push to a new private repository); the second round confirms it with this build |
| A2 | confirmed in the second round: Cancel during Git's `Connect to GitHub` window closed it and sent nothing (owner's screenshot) |

## Task Commits

1. **Task 1: the gate** - `44dc29b` (test: the stale History position check, found by the first run); the gate itself changes no other file than the record below.

**Plan metadata:** the docs commits of the three runs (the first two superseded) and the commit that wrote this SUMMARY and the verification map for the third run. The frontmatter `commits`, `plan_head_before` and `plan_head_after` measure the one code commit only; the docs commits follow it.

## Files Created/Modified
- `tests/test_history.py` - the History position check found by name (commit `44dc29b`)
- `.planning/phases/22-correcting-parts-and-git/22-VALIDATION.md` - the statuses of plans 22-31 and 22-32 set to green, the footnote with the counts of this run, the undo added to the manual-only row; 22-23-02 stays waiting for the owner, `nyquist_compliant` stays `false`
- Not committed (git-ignored): `build/`, `dist/` (the installer, its `.sha256`, `release-notes.md`, `OWNER-CHECK.md`); the junit file of this run was written to the scratchpad of the session

## Decisions Made
- The plan is left open at its checkpoint instead of being ticked complete; see the status section.
- `nyquist_compliant` stays `false` until the one manual row (22-23-02) is answered.
- Each gate replaces the one before it: only the final code's numbers are the gate.

## Issues Encountered
- None in this run: no failing test, no warning in the build log, no change of real state reported by the guards, no download.

## User Setup Required
**External service configuration is needed for Task 2:** one new empty private GitHub repository (no README, no .gitignore, no licence) at https://github.com/new, created by the owner during step 4. Nothing else; no USER-SETUP.md was generated.

## Next Phase Readiness
- The owner runs Task 2 from `dist/OWNER-CHECK.md` in the other Windows account; the orchestrator puts the file beside the installer.
- After the owner's answer: record it above, close the plan, then `/gsd-verify-work` for the phase; plan 21-15 (the release) runs after that.

## Self-Check: PASSED
- Commit `44dc29b` exists on `main`; `tests/test_history.py` holds the edit; `22-VALIDATION.md` holds the new statuses; `dist/KiCad-Library-Manager-3.0.0-setup.exe`, its `.sha256` and `dist/OWNER-CHECK.md` exist (15 numbered steps, no drive path, checked by the plan's third command).
- `git status --porcelain` printed nothing after the build.
