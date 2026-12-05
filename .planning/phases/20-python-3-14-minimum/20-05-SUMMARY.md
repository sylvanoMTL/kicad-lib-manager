---
phase: 20-python-3-14-minimum
plan: 05
subsystem: python-compat
tags: [regression-gate, old-interpreter-check, owner-check]

requires:
  - phase: 20-01
    provides: "kicad_lib_manager/_pyversion.py and the guard call in kicad_lib_manager.py"
  - phase: 20-02
    provides: "the annotation gate and the 3.14 annotation rules"
  - phase: 20-03
    provides: "the pre-3.14 code paths removed"
  - phase: 20-04
    provides: "pyproject requires-python >=3.14 and the docs naming the minimum"
provides:
  - "the whole Phase 20 build green: full suite, skip budget, pre-publish scan of tree and history"
  - "proof on a real older CPython (3.11.3) that the guard files parse, print the one sentence and exit 1, without a box"
  - "the owner's pass on the real box"
affects: []

actuals:
  tokens: 4000
  tasks: 3
  commits: 0
plan_head_before: e9aa91dc7731a60aa36ae5213530a2f6a9bf3f1e
plan_head_after: e9aa91dc7731a60aa36ae5213530a2f6a9bf3f1e

tech-stack:
  added: []
  patterns:
    - "The old-interpreter proof stays outside pytest: a scratch script in the system temp folder loads the entry file by path and injects recorders for the box and the exit"

key-files:
  created: []
  modified:
    - .planning/phases/20-python-3-14-minimum/20-VALIDATION.md

key-decisions:
  - "The old-interpreter run is a scripted check outside pytest, never a skipping test (it would spend the skip budget)"

requirements-completed: [PY-01, PY-02, PY-03]

duration: 40min
completed: 2026-12-05
status: complete
---

# Phase 20 Plan 05: Full gate and old-Python check Summary

**The Phase 20 build is green (6696 passed, 5 skipped, tree and history scan clean), a real Python 3.11.3 runs the guard to the one sentence, a recorded box text and exit code 1, and the owner confirmed the real message box and the console line.**

## Performance

- **Tasks:** 3 of 3
- **Files modified in the repository:** 1 (the validation status rows); no production or test file changed
- **Commits:** none for the tasks (the plan writes no source file); the plan's closing docs commit carries this SUMMARY

## Accomplishments

### Task 1: the full gate

- `pytest --full -q -p no:cacheprovider --junitxml=junit.xml`: **6696 passed, 5 skipped**, 0 failed, 43 corpus tests deselected, 357 s.
- The 5 skips: 3 symlink-privilege skips of this Windows account, the real-KiCad-config corpus skip, and the manual-UAT scratch install skip that needs `KICAD_IMPORT_UAT_DIR`. The quick run of 20-03 had 4 skips; the fifth is reached only by `--full`, so the skip count did not rise.
- `scripts/check_skip_budget.py junit.xml --max-skips 10 --min-passed 5300`: `6696 passed, 5 skipped (max 10), 0 failed, 0 errors`.
- `scripts/prepublish_scan.py --tree --history` with the owner's deny lists: `prepublish_scan: clean (738 files, 2146 blobs, 651 commits)`.
- `junit.xml` stays git-ignored (`git status --porcelain -- junit.xml` prints nothing).

### Task 2: the guard on a real older CPython, no box shown

- Older interpreter found with `py -0p`: **Python 3.11.3** (no path recorded here). The scratch script `old_python_check.py` and `result.txt` live in `<temp>/kicad-libmgr-20-05/`, outside the repository.
- The script (old syntax only) loaded the real `kicad_lib_manager.py` by path under another module name (so `main()` did not run) and called `_pyversion.require(box=..., exit_with=...)` with recorders. Result on 3.11.3:
  - stderr: `KiCad Library Manager needs Python 3.14 or newer. This is Python 3.11.3. Install Python 3.14 from python.org, then start the app again.`
  - `box:` the same sentence, recorded and not shown
  - `exit: [1]`
- No traceback and no box. The automated check passed, and `git status --porcelain --untracked-files=all -- '*old_python_check*' '*result.txt'` is empty.

### Task 3: Owner check

See the next section.

## Owner check

**PASS.** The owner ran `py -3.11 kicad_lib_manager.py` by hand in PowerShell (Python 3.11.3):

- The console showed the one line `KiCad Library Manager needs Python 3.14 or newer. This is Python 3.11.3. Install Python 3.14 from python.org, then start the app again.` and nothing else, with no traceback.
- A box titled `KiCad Library Manager` with a red stop icon showed the same sentence and an OK button; the owner pressed OK.
- Exit code 1 was already confirmed by Task 2's scripted check (`exit: [1]`); the owner did not read the console's `exit code:` line back.

No difference, so no gap is passed on to /gsd-verify-work.

## Deviations from Plan

None - plan executed exactly as written. (The first attempt at writing the scratch script had a broken newline escape; it was rewritten before it ran, so no result came from it.)

## Verification

- Task 1's chained command exited 0 at every step; Task 2's result check and git-status check exited 0.
- 20-VALIDATION.md rows 20-05-T1, 20-05-T2 and 20-05-T3 are set to green.
- The prepublish scan on the files of the closing commit is clean.

## Known Stubs

None.

## Threat Flags

None.

## Self-Check: PASSED

- No task commit exists for this plan (the plan changes no source file); `plan_head_before` equals `plan_head_after` because the plan's own commit is the docs commit.
- `<temp>/kicad-libmgr-20-05/result.txt` holds the sentence, the `box:` line and `exit: [1]`.
