---
phase: quick-261206-if5
plan: 01
subsystem: start, selftest, build
tags: [nuitka, path, dll-search, selftest, 8.3-short-names]
requires: [phase 21 plan 21-14 dry-run gap 2]
provides: [procs.app_path_entries, procs.drop_app_dir_from_path, long-form selftest folder check]
key-files:
  modified:
    - kicad_lib_manager/procs.py
    - kicad_lib_manager.py
    - kicad_lib_manager/selftest.py
    - tests/test_procs.py
    - tests/test_python_minimum.py
    - tests/test_compiled_detection.py
    - tests/test_selftest.py
    - CLAUDE.md
decisions:
  - "The app folder is taken off PATH in a compiled build right after the first import of PySide6, compared in long form"
  - "The selftest folder check and the strip share one comparison (procs.app_path_entries)"
status: complete
commits: 5
plan_head_before: fb0c181dfdf8b9032f96af4987fc1c2124389e63
plan_head_after: 466cb69f0eafaa04bd193b8789915218ea94d839
actuals:
  tokens: 45000
  tasks: 3
  commits: 5
---

# Quick 261206-if5: Drop the app folder from PATH in the compiled app

A compiled start now takes the app folder (and any DLL-holding folder inside it) off PATH right after the first PySide6 import, comparing entries in their long form so Windows 8.3 short names are seen; the selftest `folder` check uses the same comparison and can no longer pass falsely.

## Commits

| Task | Hash | Message |
| ---- | ---- | ------- |
| 1 RED | d8f5331 | test(start): failing tests: a compiled start drops the app folder from PATH, short names too |
| 1 GREEN | 6c4ecde | fix(start): drop the app folder Nuitka's PySide6 support puts on PATH (compiled build only) |
| 2 RED | 2d5702a | test(selftest): failing test: the folder check sees a short (8.3) PATH entry of the app |
| 2 GREEN | 15e7921 | fix(selftest): the folder check compares PATH entries in their long form, like the strip |
| 2 DOCS | 466cb69 | docs: CLAUDE.md names the PATH strip of the compiled app and its selftest check |

## Research correction

The 21-08 Nuitka addendum said Nuitka changes no PATH. Nuitka 4.4.1's PySide6 plugin prepends python_runtime_dir (8.3 form where the volume makes short names) at the first import of PySide6 on Windows standalone, so the strip is back, now run after that import and compared in long form.

## Verification

- Quick gate: 6801 passed, 4 skipped (the existing symlink-privilege and real-KiCad-config skips, none new), 43 corpus tests deselected.
- RED runs failed as intended (21 failures in Task 1, the new folder-check test in Task 2) before the GREEN changes.
- prepublish scan: clean on the files of every commit (exit 0).
- Line endings unchanged (CRLF: kicad_lib_manager.py, tests/test_procs.py, CLAUDE.md; LF for the rest).
- Task 3, one local rebuild (nothing installed or downloaded; the build-env stamp and the Dependency Walker zip modification times were unchanged, both hashes matched beforehand), about 4.5 minutes, exit 0:
  - build/selftest-1.txt: `selftest passed: 11 checks`
  - build/selftest-2.txt: `selftest passed: 11 checks`
  - Short names on the build volume: True (the real Nuitka PATH entry was in 8.3 form, so the check ran against the case that failed to be seen before).
- `git status --porcelain` shows only this plan's untracked folder; nothing in .planning/phases changed; nothing pushed, tagged or installed.

## Deviations from Plan

None - plan executed as written.

## Known Stubs

None.

## Self-Check: PASSED

All five commits are ancestors of HEAD; procs.py, kicad_lib_manager.py and selftest.py hold the new functions and calls.
